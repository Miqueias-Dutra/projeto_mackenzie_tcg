"""Histórico anterior à coleta própria pelo arquivo diário do TCGCSV (T-07, RF-05).

Regras do TCGCSV (https://tcgcsv.com/docs): cada arquivo diário é imutável (~4 MB, todas as categorias) e
**não pode ser baixado de novo**. Por isso:
- o registro versionado `docs/evidencias/arquivo_tcgcsv_registro.csv` guarda data, tamanho e SHA-256 de cada
  arquivo baixado, e o script recusa baixar de novo uma data registrada (mesmo num clone limpo);
- o arquivo fica num cache local fora do Git (`dados_locais/arquivo_tcgcsv/`);
- datas com coleta própria ou já gravadas no bruto não são baixadas.

Do arquivo, só o `prices` da categoria 3 / group da coleção é gravado, com os bytes originais, em
`raw/tcgcsv_archive/group_id=<g>/data=<D>/prices.json`.

Uso:
    uv run python -m coleta.arquivo_tcgcsv --inicio 2026-11-03 --fim 2026-11-29 --seco   # só mostra o plano
    uv run python -m coleta.arquivo_tcgcsv --inicio 2026-11-03 --fim 2026-11-29
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import logging
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

from coleta.fontes import validar_tcgcsv
from coleta.gravador_raw import GravadorRaw, chave_raw
from coleta.http import ClienteHTTP, FalhaColeta

log = logging.getLogger("arquivo_tcgcsv")

URL_ARQUIVO = "https://tcgcsv.com/archive/tcgplayer/prices-{dia}.ppmd.7z"
RAIZ = Path(__file__).resolve().parents[2]
REGISTRO_PADRAO = RAIZ / "docs" / "evidencias" / "arquivo_tcgcsv_registro.csv"
CACHE_PADRAO = RAIZ / "dados_locais" / "arquivo_tcgcsv"
CAMPOS = ("data", "bytes", "sha256")


class JaBaixado(RuntimeError):
    """A data já foi baixada antes e o arquivo não está no cache: o TCGCSV pede para não baixar de novo."""


def url_arquivo(dia: date) -> str:
    return URL_ARQUIVO.format(dia=dia.isoformat())


def ler_registro(caminho: Path) -> dict[str, dict[str, str]]:
    if not caminho.exists():
        return {}
    with caminho.open(encoding="utf-8", newline="") as f:
        return {linha["data"]: linha for linha in csv.DictReader(f)}


def _anotar(caminho: Path, dia: date, conteudo: bytes) -> None:
    novo = not caminho.exists()
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("a", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=CAMPOS, lineterminator="\n")
        if novo:
            escritor.writeheader()
        escritor.writerow({"data": dia.isoformat(), "bytes": len(conteudo),
                           "sha256": hashlib.sha256(conteudo).hexdigest()})


def obter_arquivo(cliente: ClienteHTTP, dia: date, cache: Path, registro: Path) -> bytes:
    """Devolve o .7z do dia: do cache se já baixado; baixa só se a data nunca foi baixada."""
    local = cache / f"prices-{dia.isoformat()}.ppmd.7z"
    anotado = ler_registro(registro).get(dia.isoformat())
    if anotado:
        if not local.exists():
            raise JaBaixado(f"{dia} já foi baixado ({anotado['sha256'][:12]}…) e não está no cache; não baixo de novo")
        conteudo = local.read_bytes()
        if hashlib.sha256(conteudo).hexdigest() != anotado["sha256"]:
            raise FalhaColeta(f"cache de {dia} não confere com o SHA-256 do registro")
        return conteudo
    conteudo = cliente.get(url_arquivo(dia)).content
    cache.mkdir(parents=True, exist_ok=True)
    local.write_bytes(conteudo)
    _anotar(registro, dia, conteudo)
    log.info("baixado %s (%d bytes)", url_arquivo(dia), len(conteudo))
    return conteudo


def extrair_prices(conteudo_7z: bytes, group_id: int, categoria: int = 3) -> bytes:
    """Bytes originais do arquivo `prices` da categoria/group dentro do .7z (sem alterar nada)."""
    import io

    import py7zr

    sufixo = f"/{categoria}/{group_id}/prices"
    with py7zr.SevenZipFile(io.BytesIO(conteudo_7z)) as z:
        alvos = [n for n in z.getnames() if n.endswith(sufixo)]
        if len(alvos) != 1:
            raise FalhaColeta(f"esperava 1 arquivo terminando em {sufixo}, achei {len(alvos)}")
        with tempfile.TemporaryDirectory() as pasta:  # pasta nova e vazia para o conteúdo baixado
            z.extract(path=pasta, targets=alvos)
            corpo = (Path(pasta) / alvos[0]).read_bytes()
    return validar_tcgcsv(corpo, f"arquivo {alvos[0]}")


def datas(inicio: date, fim: date) -> list[date]:
    return [inicio + timedelta(days=i) for i in range((fim - inicio).days + 1)]


def planejar(gravador: GravadorRaw, group_id: int, dias: list[date], corrigir: bool = False) -> list[date]:
    """Datas ainda não gravadas a partir do arquivo. Sem `corrigir`, também pula as que têm coleta própria;
    com `corrigir` (ADR-006), baixa mesmo assim, para substituir coletas gravadas com a data errada."""
    return [d for d in dias
            if (corrigir or not gravador.existe(chave_raw("tcgplayer", group_id, d, "prices.json")))
            and not gravador.existe(chave_raw("tcgcsv_archive", group_id, d, "prices.json"))]


def preencher(cliente: ClienteHTTP, gravador: GravadorRaw, group_id: int, dias: list[date],
              cache: Path = CACHE_PADRAO, registro: Path = REGISTRO_PADRAO, corrigir: bool = False) -> dict[str, str]:
    resultado: dict[str, str] = {}
    for dia in planejar(gravador, group_id, dias, corrigir):
        chave = chave_raw("tcgcsv_archive", group_id, dia, "prices.json")
        try:
            corpo = extrair_prices(obter_arquivo(cliente, dia, cache, registro), group_id)
            gravador.gravar(chave, corpo)
            resultado[chave] = "gravado"
        except (FalhaColeta, JaBaixado) as erro:
            log.error("%s: %s", dia, erro)
            resultado[chave] = f"falha: {erro}"
    return resultado


def main(argv: list[str] | None = None) -> int:
    from coleta.gravador_raw import cliente_s3
    from config import carregar

    parser = argparse.ArgumentParser(description="Histórico de preços pelo arquivo diário do TCGCSV")
    parser.add_argument("--inicio", type=date.fromisoformat, required=True)
    parser.add_argument("--fim", type=date.fromisoformat, required=True)
    parser.add_argument("--seco", action="store_true", help="só mostra quais datas seriam baixadas")
    parser.add_argument("--corrigir", action="store_true",
                        help="baixa também datas com coleta própria (substitui coletas com data errada, ADR-006)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = carregar()
    gravador = GravadorRaw(cliente_s3(cfg), cfg.s3_bucket, cfg.group_id)
    dias = datas(args.inicio, args.fim)
    if args.seco:
        plano = planejar(gravador, cfg.group_id, dias, args.corrigir)
        log.info("datas a baixar (%d): %s", len(plano), ", ".join(d.isoformat() for d in plano))
        return 0
    cliente = ClienteHTTP(cfg.user_agent)
    try:
        resultado = preencher(cliente, gravador, cfg.group_id, dias, corrigir=args.corrigir)
    finally:
        cliente.fechar()
    falhas = sum(1 for v in resultado.values() if v.startswith("falha"))
    log.info("gravados %d, falhas %d, requisições HTTP %d", len(resultado) - falhas, falhas, cliente.chamadas)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
