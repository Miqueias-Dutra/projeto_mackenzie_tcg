"""T-13 — RF-10 (ADR-004): conversão pela última PTAX conhecida, nunca posterior.

Semana de 08/10 a 13/10/2026: 10/10 sábado, 11/10 domingo, 12/10 feriado nacional (sem boletim).
PTAX existe só em 09/10 e 13/10. O preço de 08/10 é anterior a qualquer PTAX: BRL nulo, não inventado.
"""

from datetime import date

import duckdb
import pytest

from gold.construir import carregar_silver, construir_gold

G = 23821
SEMANA = [date(2026, 10, d) for d in range(8, 14)]


@pytest.fixture
def fato(silver_local):
    s = silver_local
    s.colecao(G, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.produto(G, 1, "Umbreon ex - 161/131", raridade="Special Illustration Rare", numero="161/131")
    for d in SEMANA:
        s.preco(G, 1, d, 100.0, "Holofoil")
    s.ptax(G, date(2026, 10, 9), 5.00, 5.01)
    s.ptax(G, date(2026, 10, 13), 5.20, 5.21)
    s.gravar()
    con = duckdb.connect()
    carregar_silver(con, s.base, G)
    construir_gold(con)
    return {r[0]: r[1:] for r in con.execute(
        "SELECT data, data_ptax, cotacao_venda, market_price_brl FROM fato_preco_diario ORDER BY data").fetchall()}


def test_preco_anterior_a_qualquer_ptax_fica_sem_brl(fato):
    assert fato[date(2026, 10, 8)] == (None, None, None)


def test_dia_util_usa_a_propria_ptax(fato):
    assert fato[date(2026, 10, 9)] == (date(2026, 10, 9), 5.01, pytest.approx(501.0))
    assert fato[date(2026, 10, 13)] == (date(2026, 10, 13), 5.21, pytest.approx(521.0))


@pytest.mark.parametrize("dia", [date(2026, 10, 10), date(2026, 10, 11), date(2026, 10, 12)])
def test_fim_de_semana_e_feriado_usam_a_ptax_de_sexta_09_10(dia, fato):
    data_ptax, venda, brl = fato[dia]
    assert data_ptax == date(2026, 10, 9)
    assert venda == 5.01
    assert brl == pytest.approx(501.0)


def test_nunca_usa_cotacao_posterior(fato):
    assert all(v[0] is None or v[0] <= d for d, v in fato.items())
