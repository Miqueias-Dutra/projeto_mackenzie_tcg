"""Endereços e busca das fontes (T-03, RF-01, RF-03, RF-04).

As funções devolvem os BYTES originais da resposta, para o bruto ser gravado sem alteração (RF-02).
A validação só confere se a resposta é o que se espera; ela não modifica nada.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

from coleta.http import ClienteHTTP, FalhaColeta

TCGCSV_BASE = "https://tcgcsv.com/tcgplayer/3"  # categoria 3 = Pokémon
PTAX_BASE = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata"
SGS_CDI_BASE = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados"
JANELA_CDI_DIAS = 10


URL_PUBLICACAO = "https://tcgcsv.com/last-updated.txt"


def data_publicacao(corpo: bytes) -> date:
    """Data UTC da publicação a partir do last-updated.txt (ex.: '2026-12-10T20:05:21+0000')."""
    from datetime import UTC, datetime

    texto = corpo.decode("utf-8", errors="replace").strip()
    try:
        return datetime.strptime(texto, "%Y-%m-%dT%H:%M:%S%z").astimezone(UTC).date()
    except ValueError as erro:
        raise FalhaColeta(f"last-updated.txt fora do formato esperado: {texto[:40]!r}") from erro


def buscar_publicacao(cliente: ClienteHTTP) -> tuple[date, bytes]:
    corpo = cliente.get(URL_PUBLICACAO).content
    return data_publicacao(corpo), corpo


def url_groups() -> str:
    return f"{TCGCSV_BASE}/groups"


def url_products(group_id: int) -> str:
    return f"{TCGCSV_BASE}/{group_id}/products"


def url_prices(group_id: int) -> str:
    return f"{TCGCSV_BASE}/{group_id}/prices"


def url_ptax(dia: date) -> str:
    """Todos os boletins do dólar no dia (a API pede a data em MM-DD-AAAA)."""
    return (
        f"{PTAX_BASE}/CotacaoMoedaDia(moeda=@moeda,dataCotacao=@dataCotacao)"
        f"?@moeda='USD'&@dataCotacao='{dia:%m-%d-%Y}'&$format=json"
    )


def url_cdi(dia: date, janela: int = JANELA_CDI_DIAS) -> str:
    """Taxa DI diária (SGS 12) na janela [dia - janela, dia]; a API pede DD/MM/AAAA."""
    inicio = dia - timedelta(days=janela)
    return f"{SGS_CDI_BASE}?formato=json&dataInicial={inicio:%d/%m/%Y}&dataFinal={dia:%d/%m/%Y}"


def _json(corpo: bytes, origem: str):
    try:
        return json.loads(corpo)
    except ValueError as erro:
        raise FalhaColeta(f"{origem}: resposta não é JSON ({erro})") from erro


def validar_tcgcsv(corpo: bytes, origem: str) -> bytes:
    dados = _json(corpo, origem)
    if not isinstance(dados, dict) or dados.get("success") is not True or "results" not in dados:
        raise FalhaColeta(f"{origem}: TCGCSV sem success=true/results")
    return corpo


def validar_ptax(corpo: bytes, origem: str = "ptax") -> bytes:
    dados = _json(corpo, origem)
    if not isinstance(dados, dict) or not isinstance(dados.get("value"), list):
        raise FalhaColeta(f"{origem}: PTAX sem lista 'value'")
    return corpo  # lista vazia é resposta válida (fim de semana/feriado)


def validar_cdi(corpo: bytes, origem: str = "cdi") -> bytes:
    dados = _json(corpo, origem)
    if not isinstance(dados, list) or not all(isinstance(x, dict) and {"data", "valor"} <= x.keys()
                                              for x in dados):
        raise FalhaColeta(f"{origem}: SGS sem lista de {{data, valor}}")
    return corpo


def buscar_tcgcsv(cliente: ClienteHTTP, group_id: int) -> dict[str, bytes]:
    """groups, products e prices da coleção: 3 chamadas (RNF-04)."""
    corpos = {
        "groups": validar_tcgcsv(cliente.get(url_groups()).content, "groups"),
        "products": validar_tcgcsv(cliente.get(url_products(group_id)).content, "products"),
        "prices": validar_tcgcsv(cliente.get(url_prices(group_id)).content, "prices"),
    }
    grupos = json.loads(corpos["groups"])["results"]
    if not any(g.get("groupId") == group_id for g in grupos):
        raise FalhaColeta(f"groupId {group_id} não está na lista de coleções do TCGCSV")
    return corpos


def buscar_ptax(cliente: ClienteHTTP, dia: date) -> bytes:
    return validar_ptax(cliente.get(url_ptax(dia)).content)


def buscar_cdi(cliente: ClienteHTTP, dia: date) -> bytes:
    return validar_cdi(cliente.get(url_cdi(dia)).content)
