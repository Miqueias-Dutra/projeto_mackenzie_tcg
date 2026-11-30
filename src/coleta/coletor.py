"""Coleta do dia (T-05, RF-01..RF-04, RNF-01, RNF-05).

Uso:
    uv run python -m coleta.coletor              # dia = data UTC de hoje
    uv run python -m coleta.coletor --data 2026-11-30

Para cada fonte: se todas as chaves do dia já existem, não chama a fonte (idempotente e econômico);
senão busca, valida e grava só as chaves que faltam. Falha numa fonte não impede as outras.
Código de saída 1 se alguma fonte falhou (o dia vira lacuna declarada; nada é inventado).
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime

from coleta import fontes
from coleta.gravador_raw import GravadorRaw, SobrescritaRecusada, chave_raw
from coleta.http import ClienteHTTP, FalhaColeta

log = logging.getLogger("coletor")

GRAVADO, JA_EXISTE, FALHA = "gravado", "ja_existe", "falha"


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


def coletar_dia(cliente: ClienteHTTP, gravador: GravadorRaw, group_id: int, dia: date,
                hoje: date | None = None) -> dict[str, str]:
    def k(fonte: str, nome: str) -> str:
        return chave_raw(fonte, group_id, dia, nome)

    resultado: dict[str, str] = {}
    if dia == (hoje or datetime.now(UTC).date()):
        resultado |= _coletar_fonte(
            gravador,
            {n: k("tcgplayer", f"{n}.json") for n in ("groups", "products", "prices")},
            lambda: fontes.buscar_tcgcsv(cliente, group_id),
        )
    else:  # RF-01: o TCGCSV só entrega o preço de hoje; gravar com data passada seria dado inventado
        log.info("dia %s não é hoje: TCGCSV pulado (histórico vem do arquivo, RF-05); só PTAX e CDI", dia)
    resultado |= _coletar_fonte(gravador, {"cotacao": k("bcb_ptax", "cotacao.json")},
                                lambda: {"cotacao": fontes.buscar_ptax(cliente, dia)})
    resultado |= _coletar_fonte(gravador, {"cdi": k("bcb_cdi", "cdi.json")},
                                lambda: {"cdi": fontes.buscar_cdi(cliente, dia)})
    return resultado


def main(argv: list[str] | None = None) -> int:
    from coleta.gravador_raw import cliente_s3
    from config import carregar

    parser = argparse.ArgumentParser(description="Coleta diária da coleção para o bruto do lake")
    parser.add_argument("--data", type=date.fromisoformat, default=datetime.now(UTC).date(),
                        help="dia da coleta (AAAA-MM-DD); padrão: hoje em UTC")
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
    log.info("resumo %s: %s | requisições HTTP: %d", args.data, contagem, cliente.chamadas)
    return 1 if contagem[FALHA] else 0


if __name__ == "__main__":
    sys.exit(main())
