"""T-10 — RF-07: inválido vai para a quarentena com motivo e origem; válido segue."""

import json
from datetime import date

from silver.modelos import PrecoDiario
from silver.quarentena import validar

CHAVE = "raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json"
BASE = {"data": date(2026, 11, 30), "group_id": 23821, "acabamento": "Normal", "low_price": None, "mid_price": None,
            "high_price": None, "moeda": "USD", "fonte": "tcgcsv", "chave_raw": CHAVE}


def test_separa_validos_e_rejeitados_com_motivo_e_posicao():
    registros = [
        {**BASE, "product_id": 1, "market_price": 10.0},
        {**BASE, "product_id": 2, "market_price": -3.0},     # inválido
        {**BASE, "product_id": 3, "market_price": None},     # nulo é válido
    ]
    lote = validar("preco_diario", PrecoDiario, registros, CHAVE)
    assert [p.product_id for p in lote.validos] == [1, 3]
    assert len(lote.rejeitados) == 1
    rejeitado = lote.rejeitados[0]
    assert rejeitado.posicao == 1
    assert rejeitado.chave_raw == CHAVE
    assert "market_price" in rejeitado.motivo


def test_rejeitado_serializa_em_json_com_o_registro_original():
    lote = validar("preco_diario", PrecoDiario, [{**BASE, "product_id": "x", "market_price": 1.0}], CHAVE)
    linha = json.loads(lote.rejeitados[0].como_json())
    assert linha["tabela"] == "preco_diario"
    assert linha["registro"]["product_id"] == "x"
