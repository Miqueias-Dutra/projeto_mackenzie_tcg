"""T-16 — RF-09: testes sobre o lote da gold antes de publicar (unicidade, consistência, sem futuro)."""

from datetime import date

import duckdb
import pytest

from gold.construir import carregar_silver, construir_gold, validar_lote

G, OUTRA = 23821, 24269
D1, D2 = date(2026, 11, 3), date(2026, 11, 4)


@pytest.fixture
def con(silver_local):
    s = silver_local
    s.colecao(G, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.produto(G, 1, "Umbreon ex - 161/131", raridade="Special Illustration Rare", numero="161/131")
    for d in (D1, D2):
        s.preco(G, 1, d, 1000.0, "Holofoil")
    s.ptax(G, D1, 5.33, 5.34)
    s.gravar()
    c = duckdb.connect()
    carregar_silver(c, s.base, G)
    construir_gold(c)
    return c


def test_lote_correto_e_aprovado(con):
    assert validar_lote(con) == []


def test_chave_repetida_reprova(con):
    con.execute("INSERT INTO fato_preco_diario SELECT * FROM fato_preco_diario LIMIT 1")
    assert any("chave repetida" in p for p in validar_lote(con))


def test_preco_negativo_reprova(con):
    con.execute("UPDATE fato_preco_diario SET market_price = -1, market_price_brl = -1 * cotacao_venda")
    assert any("preço negativo" in p for p in validar_lote(con))


def test_ptax_do_futuro_reprova(con):
    con.execute("UPDATE fato_preco_diario SET data_ptax = DATE '2026-12-31'")
    assert any("PTAX posterior" in p for p in validar_lote(con))


def test_brl_inconsistente_reprova(con):
    con.execute("UPDATE fato_preco_diario SET market_price_brl = market_price_brl + 1")
    assert any("market_price_brl" in p for p in validar_lote(con))


def test_duplicata_na_silver_de_um_colega_nao_chega_dobrada_na_gold(silver_local):
    s = silver_local
    s.colecao(G, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.produto(OUTRA, 9, "Carta do colega - 001/182", raridade="Rare", numero="001/182")
    s.preco(OUTRA, 9, D1, 2.0)
    s.preco(OUTRA, 9, D1, 2.0)  # colega gravou a mesma linha duas vezes
    s.ptax(G, D1, 5.33, 5.34)
    s.gravar()
    c = duckdb.connect()
    carregar_silver(c, s.base, G)
    construir_gold(c)
    assert c.execute("SELECT count(*) FROM fato_preco_diario WHERE group_id = ?", [OUTRA]).fetchone()[0] == 1
    assert validar_lote(c) == []


def test_dia_identico_ao_anterior_na_propria_colecao_reprova(silver_local):
    s = silver_local
    s.colecao(G, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.produto(G, 1, "Umbreon ex - 161/131", raridade="Special Illustration Rare", numero="161/131")
    s.produto(G, 2, "Eevee - 074/131", raridade="Common", numero="074/131")
    for d in (D1, D2):  # 04/11 repete exatamente 03/11: publicação gravada com a data errada
        s.preco(G, 1, d, 1000.0, "Holofoil")
        s.preco(G, 2, d, 0.5)
    s.ptax(G, D1, 5.33, 5.34)
    s.gravar()
    c = duckdb.connect()
    carregar_silver(c, s.base, G)
    construir_gold(c)
    assert any("idênticos ao anterior" in p for p in validar_lote(c, G))
    assert validar_lote(c) == []  # sem group_id a checagem não se aplica (colegas)
