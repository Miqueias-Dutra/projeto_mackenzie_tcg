"""Coleta do dia (T-05, RF-01..RF-04, RNF-01, RNF-05).

Uso:
    uv run python -m coleta.coletor                     # publicação atual do TCGCSV (data pela last-updated.txt)
    uv run python -m coleta.coletor --data 2026-11-30   # só PTAX e CDI de um dia passado

Para cada fonte: se todas as chaves do dia já existem, não chama a fonte (idempotente e econômico);
senão busca, valida e grava só as chaves que faltam. Falha numa fonte não impede as outras.
Código de saída 1 se alguma fonte falhou (o dia vira lacuna declarada; nada é inventado).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable
from datetime import date

from coleta import fontes
from coleta.gravador_raw import GravadorRaw, SobrescritaRecusada, chave_raw
from coleta.http import ClienteHTTP, FalhaColeta

log = logging.getLogger("coletor")

GRAVADO, JA_EXISTE, FALHA, PENDENTE = "gravado", "ja_existe", "falha", "pendente"


def _coletar_fonte(gravador: GravadorRaw, chaves: dict[str, str],
                   buscar: Callable[[], dict[str, bytes]]) -> dict[str, str]:
    faltando = {nome: chave for nome, chave in chaves.items() if not gravador.existe(chave)}
    resultado = {chave: JA_EXISTE for nome, chave in chaves.items() if nome not in faltando}
    if not faltando:
        return resultado
    try:
        corpos = buscar()
    except FalhaColeta as erro:
        log.error("falha na fonte: %s", erro)
        return resultado | {chave: f"{FALHA}: {erro}" for chave in faltando.values()}
    for nome, chave in faltando.items():
        try:
            gravador.gravar(chave, corpos[nome])
            resultado[chave] = GRAVADO
        except SobrescritaRecusada:
            resultado[chave] = JA_EXISTE
    return resultado


def _coletar_tcgcsv(cliente: ClienteHTTP, gravador: GravadorRaw, group_id: int) -> tuple[date, dict[str, str]]:
    """ADR-006: a data da chave é a da publicação do TCGCSV (last-updated.txt), não a do relógio do agendador."""
    dia, marca = fontes.buscar_publicacao(cliente)
    chaves = {n: chave_raw("tcgplayer", group_id, dia, f"{n}.json") for n in ("groups", "products", "prices")}
    chaves["last_updated"] = chave_raw("tcgplayer", group_id, dia, "last_updated.txt")
    if gravador.existe(chaves["prices"]):  # a publicação D já está no bruto: nada a fazer (nem a prova sozinha)
        return dia, {chave: JA_EXISTE for chave in chaves.values()}

    def buscar() -> dict[str, bytes]:
        corpos = fontes.buscar_tcgcsv(cliente, group_id)
        _, marca_depois = fontes.buscar_publicacao(cliente)
        if marca_depois != marca:  # a fonte publicou no meio da coleta: não dá para saber de que dia é cada arquivo
            raise FalhaColeta(f"TCGCSV publicou durante a coleta ({marca!r} → {marca_depois!r}); tente de novo")
        return corpos | {"last_updated": marca}

    return dia, _coletar_fonte(gravador, chaves, buscar)


def _hoje_brasilia() -> date:
    from datetime import UTC, datetime, timedelta, timezone

    return datetime.now(UTC).astimezone(timezone(timedelta(hours=-3))).date()  # Brasília, sem horário de verão


def _tem_fechamento(corpo: bytes) -> bool:
    return any(str(b.get("tipoBoletim", "")).startswith("Fechamento") for b in json.loads(corpo).get("value", []))


def _coletar_ptax(cliente: ClienteHTTP, gravador: GravadorRaw, group_id: int, dia: date,
                  hoje: date) -> dict[str, str]:
    """ADR-006: não grava a PTAX do próprio dia sem o boletim de fechamento; completa um cotacao.json sem fechamento
    gravando a consulta nova em cotacao_fechamento.json (o bruto não é sobrescrito)."""
    chaves = [chave_raw("bcb_ptax", group_id, dia, n) for n in ("cotacao.json", "cotacao_fechamento.json")]
    existentes = [c for c in chaves if gravador.existe(c)]
    if any(_tem_fechamento(gravador.ler(c)) for c in existentes) or len(existentes) == len(chaves):
        return {c: JA_EXISTE for c in existentes}
    try:
        corpo = fontes.buscar_ptax(cliente, dia)
    except FalhaColeta as erro:
        log.error("falha na PTAX de %s: %s", dia, erro)
        return {chaves[len(existentes)]: f"{FALHA}: {erro}"}
    if not _tem_fechamento(corpo) and (dia >= hoje or existentes):
        # dia ainda aberto (o fechamento sai ~13h de Brasília) ou consulta que nada acrescenta: tenta depois
        log.info("PTAX de %s sem boletim de fechamento: nada gravado", dia)
        return {chaves[0]: JA_EXISTE} if existentes else {chaves[0]: PENDENTE}
    destino = chaves[len(existentes)]
    gravador.gravar(destino, corpo)
    return {c: JA_EXISTE for c in existentes} | {destino: GRAVADO}


def coletar_dia(cliente: ClienteHTTP, gravador: GravadorRaw, group_id: int,
                dia: date | None = None, hoje_brasilia: date | None = None) -> dict[str, str]:
    """Sem `dia`: coleta a publicação atual do TCGCSV e PTAX/CDI da mesma data.
    Com `dia` (preenchimento): só PTAX e CDI daquele dia — o TCGCSV só entrega a publicação atual."""
    resultado: dict[str, str] = {}
    if dia is None:
        try:
            dia, resultado = _coletar_tcgcsv(cliente, gravador, group_id)
        except FalhaColeta as erro:  # sem last-updated não há data confiável: lacuna, nada gravado
            log.error("falha ao ler a publicação do TCGCSV: %s", erro)
            return {"raw/tcgplayer (publicação desconhecida)": f"{FALHA}: {erro}"}
    else:
        log.info("dia %s pedido: TCGCSV pulado (histórico vem do arquivo, RF-05); só PTAX e CDI", dia)

    def k(fonte: str, nome: str) -> str:
        return chave_raw(fonte, group_id, dia, nome)

    resultado |= _coletar_ptax(cliente, gravador, group_id, dia, hoje_brasilia or _hoje_brasilia())
    resultado |= _coletar_fonte(gravador, {"cdi": k("bcb_cdi", "cdi.json")},
                                lambda: {"cdi": fontes.buscar_cdi(cliente, dia)})
    return resultado


def main(argv: list[str] | None = None) -> int:
    from coleta.gravador_raw import cliente_s3
    from config import carregar

    parser = argparse.ArgumentParser(description="Coleta diária da coleção para o bruto do lake")
    parser.add_argument("--data", type=date.fromisoformat, default=None,
                        help="preenche só PTAX e CDI deste dia (AAAA-MM-DD); padrão: publicação atual do TCGCSV")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = carregar()
    cliente = ClienteHTTP(cfg.user_agent)
    gravador = GravadorRaw(cliente_s3(cfg), cfg.s3_bucket, cfg.group_id)
    try:
        resultado = coletar_dia(cliente, gravador, cfg.group_id, args.data)
    finally:
        cliente.fechar()

    for chave, estado in resultado.items():
        log.info("%-10s %s", estado.split(":")[0], chave)
    contagem = {e: sum(1 for v in resultado.values() if v.startswith(e)) for e in (GRAVADO, JA_EXISTE, FALHA)}
    log.info("resumo %s: %s | requisições HTTP: %d", args.data or "publicação atual", contagem, cliente.chamadas)
    return 1 if contagem[FALHA] else 0


if __name__ == "__main__":
    sys.exit(main())
