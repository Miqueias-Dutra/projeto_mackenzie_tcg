"""T-14 — RF-11: decomposição do retorno em reais (carta × câmbio × cruzado)."""

from datetime import date

import duckdb
import pytest

from gold.construir import carregar_silver, construir_gold
from gold.metricas import decompor, variacao_cartas

G = 23821


def test_exemplo_da_pagina_do_projeto():
    """US$ 100 → 110 (+10%) com PTAX 5,00 → 5,25 (+5%): R$ 500 → 577,50 (+15,5%)."""
    d = decompor(100, 110, 5.00, 5.25)
    assert d.r_brl == pytest.approx(0.155)
    assert d.carta == pytest.approx(0.10)
    assert d.cambio == pytest.approx(0.05)
    assert d.cruzado == pytest.approx(0.005)
    assert (1 + d.r_brl) == pytest.approx((1 + d.carta) * (1 + d.cambio), abs=1e-12)


def test_alta_em_reais_pode_ser_queda_em_dolar():
    d = decompor(100, 98, 5.00, 5.25)  # carta caiu 2%, dólar subiu 5%
    assert d.r_brl > 0 > d.carta


def test_preco_inicial_zero_e_recusado():
    with pytest.raises(ValueError):
        decompor(0, 1, 5, 5)


def test_variacao_na_gold_bate_com_a_funcao_e_aplica_os_filtros(silver_local):
    s = silver_local
    d0, d1 = date(2026, 11, 3), date(2026, 11, 30)
    s.colecao(G, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.produto(G, 1, "Umbreon ex - 161/131", raridade="Special Illustration Rare", numero="161/131")
    s.produto(G, 2, "Eevee - 074/131", raridade="Common", numero="074/131")
    s.produto(G, 3, "Code Card - X", raridade="Code Card")
    s.produto(G, 4, "Prismatic Evolutions Elite Trainer Box", tipo="selado")
    for pid, p0, p1 in [(1, 1178.25, 1082.37), (2, 0.10, 0.30), (3, 5.0, 6.0), (4, 90.0, 99.0)]:
        s.preco(G, pid, d0, p0)
        s.preco(G, pid, d1, p1)
    s.ptax(G, d0, 5.33, 5.34)
    s.ptax(G, d1, 5.40, 5.41)
    s.gravar()
    con = duckdb.connect()
    carregar_silver(con, s.base, G)
    construir_gold(con)

    df = variacao_cartas(con, G, minimo_usd=1.0)
    assert df["product_id"].tolist() == [1]  # Eevee abaixo de US$ 1; Code Card e selado fora
    esperado = decompor(1178.25, 1082.37, 5.34, 5.41)
    linha = df.iloc[0]
    assert linha["r_brl"] == pytest.approx(esperado.r_brl)
    assert linha["efeito_carta"] == pytest.approx(esperado.carta)
    assert linha["efeito_cambio"] == pytest.approx(esperado.cambio)
    assert linha["efeito_cruzado"] == pytest.approx(esperado.cruzado)
