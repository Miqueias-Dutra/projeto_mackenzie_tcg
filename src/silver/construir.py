"""Constrói a silver inteira a partir do bruto da coleção (T-11, RF-06, RF-07, RNF-02).

Uso:
    uv run python -m silver.construir          # lê o bruto do lake, grava a silver e a quarentena
    uv run python -m silver.construir --seco   # só constrói e confere o contrato, sem gravar

Determinístico: o mesmo bruto gera a mesma silver, então rodar duas vezes não duplica nada.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel

from silver import parsers
from silver.contrato import caminho, caminho_quarentena
from silver.escrita import conferir_contrato, para_parquet, quarentena_parquet
from silver.quarentena import Lote, rejeitar

log = logging.getLogger("silver")

_DATA = re.compile(r"/data=(\d{4}-\d{2}-\d{2})/")


def _dia(chave: str) -> date:
    return date.fromisoformat(_DATA.search(chave).group(1))


class LeitorLake:
    """Lista e lê objetos do bucket (só leitura)."""

    def __init__(self, s3, bucket: str) -> None:
        self.s3, self.bucket = s3, bucket

    def listar(self, prefixo: str) -> list[str]:
        chaves: list[str] = []
        for pagina in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefixo):
            chaves.extend(o["Key"] for o in pagina.get("Contents", []))
        return sorted(chaves)

    def ler(self, chave: str) -> bytes:
        return self.s3.get_object(Bucket=self.bucket, Key=chave)["Body"].read()


@dataclass
class Silver:
    """Resultado em memória: arquivos (chave -> bytes) e contagens para o log."""

    arquivos: dict[str, tuple[bytes, str]] = field(default_factory=dict)
    contagem: dict[str, int] = field(default_factory=dict)
    quarentena: dict[str, int] = field(default_factory=dict)
    substituidos: list[str] = field(default_factory=list)  # coletas trocadas pelo arquivo histórico (ADR-006)


def _por_nome(chaves: list[str], nome: str) -> list[str]:
    return [c for c in chaves if c.endswith("/" + nome)]


def _deduplicar_por_data(lote: Lote, tabela: str, campo_valor: str) -> list[BaseModel]:
    """Mantém a primeira ocorrência de cada data (chave de bruto mais antiga). Valor divergente vai para a quarentena."""
    primeiro: dict[date, BaseModel] = {}
    for item in sorted(lote.validos, key=lambda r: r.chave_raw):
        atual = primeiro.get(item.data)
        if atual is None:
            primeiro[item.data] = item
        elif getattr(atual, campo_valor) != getattr(item, campo_valor):
            rejeitar(lote, tabela, f"conflito: {campo_valor} diferente de {atual.chave_raw}",
                     item.model_dump(mode="json"), item.chave_raw)
    return [primeiro[d] for d in sorted(primeiro)]


def construir(leitor: LeitorLake, group_id: int, responsavel: str) -> Silver:
    g = group_id
    tcg = leitor.listar(f"raw/tcgplayer/group_id={g}/")
    arquivo = leitor.listar(f"raw/tcgcsv_archive/group_id={g}/")
    ptax = [c for c in leitor.listar(f"raw/bcb_ptax/group_id={g}/")
            if c.endswith(("/cotacao.json", "/cotacao_fechamento.json"))]  # ADR-006
    cdi = _por_nome(leitor.listar(f"raw/bcb_cdi/group_id={g}/"), "cdi.json")

    lotes: dict[str, Lote] = defaultdict(Lote)
    silver = Silver()

    grupos = _por_nome(tcg, "groups.json")
    if grupos:  # a lista de coleções mais recente
        lotes["colecao"].juntar(parsers.parse_colecao(leitor.ler(grupos[-1]), g, responsavel, grupos[-1]))

    produtos: dict[int, BaseModel] = {}
    for chave in _por_nome(tcg, "products.json"):  # em ordem de data: o mais recente prevalece
        lote = parsers.parse_produtos(leitor.ler(chave), g, chave)
        lotes["produto"].rejeitados.extend(lote.rejeitados)
        produtos.update({p.product_id: p for p in lote.validos})
    lotes["produto"].validos = [produtos[k] for k in sorted(produtos)]

    # ADR-006: o arquivo histórico é a publicação de cada dia; quando existe, prevalece sobre a coleta própria
    # (corrige coletas gravadas com a data da execução atrasada). Coleta idêntica à anterior vai para a quarentena.
    precos_por_dia: dict[date, Lote] = {}
    for chave in _por_nome(arquivo, "prices.json"):
        precos_por_dia[_dia(chave)] = parsers.parse_precos(leitor.ler(chave), g, _dia(chave), chave, "tcgcsv_archive")
    rejeitados_extra = Lote()
    anterior: bytes | None = None
    for chave in _por_nome(tcg, "prices.json"):
        corpo = leitor.ler(chave)
        repetido, anterior = corpo == anterior, corpo
        if _dia(chave) in precos_por_dia:
            silver.substituidos.append(chave)
            continue
        if repetido:
            rejeitar(rejeitados_extra, "preco_diario",
                     "mesmo conteúdo do dia anterior: data provavelmente errada (ADR-006)", {"chave": chave}, chave)
            continue
        precos_por_dia[_dia(chave)] = parsers.parse_precos(corpo, g, _dia(chave), chave, "tcgcsv")

    for chave in ptax:
        lotes["cambio_diario"].juntar(parsers.parse_ptax(leitor.ler(chave), chave))
    lotes["cambio_diario"].validos = _deduplicar_por_data(lotes["cambio_diario"], "cambio_diario",
                                                          "cotacao_venda")
    for chave in cdi:
        lotes["cdi_diario"].juntar(parsers.parse_cdi(leitor.ler(chave), chave))
    lotes["cdi_diario"].validos = _deduplicar_por_data(lotes["cdi_diario"], "cdi_diario", "taxa_dia")

    for tabela in ("colecao", "produto", "cambio_diario", "cdi_diario"):
        _adicionar(silver, tabela, caminho(tabela, g), lotes[tabela].validos)
    rejeitados_preco = list(rejeitados_extra.rejeitados)
    for dia, lote in sorted(precos_por_dia.items()):
        _adicionar(silver, "preco_diario", caminho("preco_diario", g, dia), lote.validos)
        rejeitados_preco.extend(lote.rejeitados)
    lotes["preco_diario"].rejeitados = rejeitados_preco

    todos_rejeitados = []
    for tabela in ("colecao", "produto", "preco_diario", "cambio_diario", "cdi_diario"):
        todos_rejeitados.extend(lotes[tabela].rejeitados)
        silver.quarentena[tabela] = len(lotes[tabela].rejeitados)
    # Um arquivo só, gravado sempre (também vazio), no mesmo formato da quarentena dos colegas.
    silver.arquivos[caminho_quarentena(g)] = (quarentena_parquet(todos_rejeitados), "application/vnd.apache.parquet")
    return silver


def _adicionar(silver: Silver, tabela: str, chave: str, registros: list[BaseModel]) -> None:
    corpo = para_parquet(tabela, registros)
    conferir_contrato(tabela, corpo)  # nada sai daqui fora do contrato
    silver.arquivos[chave] = (corpo, "application/vnd.apache.parquet")
    silver.contagem[tabela] = silver.contagem.get(tabela, 0) + len(registros)


def main(argv: list[str] | None = None) -> int:
    from coleta.gravador_raw import cliente_s3
    from config import carregar
    from silver.escrita import GravadorDerivado

    parser = argparse.ArgumentParser(description="Constrói a silver a partir do bruto")
    parser.add_argument("--seco", action="store_true", help="não grava; só constrói e confere o contrato")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = carregar()
    s3 = cliente_s3(cfg)
    silver = construir(LeitorLake(s3, cfg.s3_bucket), cfg.group_id, cfg.responsavel)
    log.info("linhas por tabela: %s", silver.contagem)
    log.info("quarentena por tabela: %s", silver.quarentena)
    if silver.substituidos:
        log.info("coletas substituídas pelo arquivo histórico (ADR-006): %s",
                 ", ".join(_dia(c).isoformat() for c in silver.substituidos))
    if args.seco:
        log.info("modo seco: %d arquivos construídos e conferidos, nada gravado", len(silver.arquivos))
        return 0
    gravador = GravadorDerivado(s3, cfg.s3_bucket, cfg.group_id)
    # Partição de preço que existia e não sai mais desta construção (ex.: dia descartado): esvazia, porque o bucket
    # não deixa apagar e um arquivo antigo com data errada seria lido pela gold e pelos colegas.
    for chave in LeitorLake(s3, cfg.s3_bucket).listar(f"silver/preco_diario/group_id={cfg.group_id}/"):
        if chave not in silver.arquivos:
            silver.arquivos[chave] = (para_parquet("preco_diario", []), "application/vnd.apache.parquet")
            log.warning("partição sem dado válido nesta construção, esvaziada: %s", chave)
    for chave, (corpo, tipo) in sorted(silver.arquivos.items()):
        gravador.gravar(chave, corpo, tipo)
        log.info("gravado %s (%d bytes)", chave, len(corpo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
