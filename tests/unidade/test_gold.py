"""T-12 — RF-09 (ADR-003): esquema estrela sobre a silver de duas coleções."""

from datetime import date

import duckdb
import pytest

from gold.construir import carregar_silver, construir_gold

PRE, DRI = 23821, 24269
D1, D2 = date(2026, 11, 6), date(2026, 11, 7)  # sexta e sábado


@pytest.fixture
def gold(silver_local):
    s = silver_local
    s.colecao(PRE, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.colecao(DRI, "SV10: Destined Rivals", "DRI", date(2025, 5, 30))
    s.produto(PRE, 1, "Umbreon ex - 161/131", raridade="Special Illustration Rare", numero="161/131")
    s.produto(PRE, 2, "Eevee - 074/131", raridade="Common", numero="074/131")
    s.produto(PRE, 3, "Code Card - Prismatic Evolutions Booster Pack", raridade="Code Card")
    s.produto(PRE, 4, "Prismatic Evolutions Elite Trainer Box", tipo="selado")
    s.produto(PRE, 5, "Prismatic Evolutions Elite Trainer Box Case", tipo="selado")
    s.produto(DRI, 6, "Destined Rivals Booster Box", tipo="selado")
    s.produto(DRI, 7, "Raridade Nova - 001/182", raridade="Rara Inexistente", numero="001/182")
    for d in (D1, D2):
        s.preco(PRE, 1, d, 1000.0, "Holofoil")
        s.preco(PRE, 2, d, 0.1)
        s.preco(PRE, 2, d, 0.5, "Reverse Holofoil")
        s.preco(DRI, 6, d, 250.0)
    s.ptax(PRE, D1, 5.30, 5.31)
    s.cdi(PRE, D1, 0.050788)
    s.gravar()
    con = duckdb.connect()
    carregar_silver(con, s.base, PRE)
    contagem = construir_gold(con)
    return con, contagem


def test_contagens_por_tabela(gold):
    _, contagem = gold
    assert contagem == {"dim_colecao": 2, "dim_produto": 7, "dim_acabamento": 3, "dim_data": 2,
                        "fato_cambio_diario": 2, "fato_preco_diario": 8}


def test_dim_produto_raridade_categoria_e_code_card(gold):
    con, _ = gold
    linhas = {r[0]: r[1:] for r in con.execute(
        "SELECT product_id, nivel_raridade, double_rare_ou_acima, code_card, categoria_selado FROM dim_produto"
    ).fetchall()}
    assert linhas[1] == (7, True, False, None)       # SIR
    assert linhas[2] == (1, False, False, None)      # Common
    assert linhas[3] == (None, False, True, None)    # Code Card marcado, sem nível
    assert linhas[4][3] == "etb"
    assert linhas[5][3] == "case"                    # "Case" vence "Elite Trainer Box"
    assert linhas[6][3] == "booster_box"
    assert linhas[7][0] is None                      # raridade desconhecida: nível nulo, não inventado


def test_dim_colecao_serie(gold):
    con, _ = gold
    assert con.execute("SELECT sigla, serie FROM dim_colecao ORDER BY 1").fetchall() == [
        ("DRI", "Scarlet & Violet"), ("PRE", "Scarlet & Violet")]


def test_cambio_de_sabado_herda_sexta_e_cdi_zero_sem_taxa(gold):
    con, _ = gold
    assert con.execute("SELECT data, data_ptax, taxa_cdi_dia, dia_util_cdi FROM fato_cambio_diario ORDER BY 1"
                       ).fetchall() == [(D1, D1, 0.050788, True), (D2, D1, 0.0, False)]


def test_fato_traz_as_duas_colecoes_com_brl(gold):
    con, _ = gold
    assert con.execute("SELECT DISTINCT group_id FROM fato_preco_diario ORDER BY 1").fetchall() == [(PRE,), (DRI,)]
    brl = con.execute("SELECT market_price_brl FROM fato_preco_diario WHERE product_id=6 AND data=?", [D2]).fetchone()
    assert brl[0] == pytest.approx(250.0 * 5.31)


def test_gold_lida_da_pasta_group_id_mantem_o_group_id_de_cada_colecao(gold, tmp_path):
    """Regressão: com detecção hive, o DuckDB trocava group_id de todas as linhas pelo valor da pasta."""
    from gold.conexao import carregar_gold
    from gold.construir import exportar

    con, _ = gold
    for chave, corpo in exportar(con, PRE).items():
        destino = tmp_path / chave
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(corpo)
    leitura = duckdb.connect()
    carregar_gold(leitura, tmp_path.as_posix(), PRE)
    assert leitura.execute("SELECT DISTINCT group_id FROM fato_preco_diario ORDER BY 1").fetchall() == [(PRE,), (DRI,)]
    assert leitura.execute("SELECT sigla FROM dim_colecao WHERE group_id = ?", [PRE]).fetchone() == ("PRE",)
