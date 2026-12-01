"""T-17 — RF-12..RF-16 (ADR-005): cada pergunta num caso pequeno calculado à mão."""

from datetime import date, timedelta

import duckdb
import pandas as pd
import pytest

from gold import perguntas as q
from gold.construir import carregar_silver, construir_gold

PRE, DRI = 23821, 24269
DIAS = [date(2026, 11, 2) + timedelta(days=i) for i in range(7)]  # 02/11 (seg) a 08/11 (dom)
D0, DN = pd.Timestamp(DIAS[0]), pd.Timestamp(DIAS[-1])  # o pandas devolve datas como Timestamp


@pytest.fixture
def con(silver_local):
    s = silver_local
    s.colecao(PRE, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.colecao(DRI, "SV10: Destined Rivals", "DRI", date(2025, 5, 30))
    # PRE: SIR (Holofoil 100→150), Common (Normal 2 e Reverse 4, constantes), ETB 50→40, Code Card
    s.produto(PRE, 1, "Umbreon ex - 161/131", raridade="Special Illustration Rare", numero="161/131")
    s.produto(PRE, 2, "Eevee - 074/131", raridade="Common", numero="074/131")
    s.produto(PRE, 3, "Prismatic Evolutions Elite Trainer Box", tipo="selado")
    s.produto(PRE, 4, "Code Card - X", raridade="Code Card")
    s.produto(DRI, 9, "Carta DRI - 001/182", raridade="Double Rare", numero="001/182")
    precos_sir = [100, 110, 90, 120, 130, 140, 150]
    for i, d in enumerate(DIAS):
        s.preco(PRE, 1, d, float(precos_sir[i]), "Holofoil")
        s.preco(PRE, 2, d, 2.0, "Normal")
        s.preco(PRE, 2, d, 4.0, "Reverse Holofoil")
        s.preco(PRE, 3, d, 50.0 - i * (10 / 6))
        s.preco(PRE, 4, d, 9.0)
        s.preco(DRI, 9, d, 10.0)
    for d in DIAS[:5]:  # PTAX constante nos dias úteis
        s.ptax(PRE, d, 4.99, 5.00)
    s.gravar()
    c = duckdb.connect()
    carregar_silver(c, s.base, PRE)
    construir_gold(c)
    q.preparar(c)
    return c


def test_um_exemplar_por_carta_prefere_holofoil_depois_normal(con):
    principal = dict(con.execute("SELECT product_id, acabamento FROM acabamento_principal").fetchall())
    assert principal[1] == "Holofoil"
    assert principal[2] == "Normal"  # Reverse só quando é o único


def test_p1_altas_e_baixas_com_filtro_de_us_1(con):
    altas, baixas = q.p1_rankings(con, PRE, "BRL")
    assert altas.iloc[0]["product_id"] == 1
    assert altas.iloc[0]["variacao"] == pytest.approx(0.5)  # 100→150, câmbio constante
    assert set(altas["product_id"]) == {1, 2}  # SIR e as duas versões da Eevee (US$ 2 e 4 > US$ 1)
    assert 3 not in set(altas["product_id"]) and 4 not in set(altas["product_id"])  # selado e Code Card fora
    assert baixas.iloc[0]["product_id"] == 2 and baixas.iloc[0]["variacao"] == pytest.approx(0)


def test_p2_indices_base_100(con):
    df = q.p2_selado_vs_avulso(con, PRE, "USD")
    sel = df[df.serie == "Selados (média)"].set_index("data")["indice"]
    rar = df[df.serie == "Cartas Double Rare+ (soma)"].set_index("data")["indice"]
    assert sel[D0] == pytest.approx(100) and sel[DN] == pytest.approx(80)    # 50 → 40
    assert rar[D0] == pytest.approx(100) and rar[DN] == pytest.approx(150)   # só a SIR (Common fora)


def test_p3_indice_por_colecao_e_ptax(con):
    df = q.p3_colecoes(con, "USD")
    pre = df[df.serie == "PRE"].set_index("data")["indice"]
    # valor PRE = SIR + Eevee Normal (sem Code Card, sem Reverse): 102 → 152
    assert pre[DN] == pytest.approx(100 * 152 / 102)
    assert df[df.serie == "DRI"]["indice"].round(6).unique().tolist() == [100.0]
    ptax = df[df.serie == "PTAX (dólar)"]
    assert ptax["indice"].iloc[0] == pytest.approx(100)


def test_p4_participacao_e_cartas_que_somam_80(con):
    part, oitenta = q.p4_concentracao(con, "USD")
    pre = part[part.sigla == "PRE"].set_index("raridade")["participacao"]
    assert pre["Special Illustration Rare"] == pytest.approx(150 / 152)
    assert pre["Common"] == pytest.approx(2 / 152)
    assert "Code Card" not in pre.index
    assert oitenta.set_index("sigla").loc["PRE", "cartas_80"] == 1


def test_p5_risco_retorno_exige_us_5_e_5_retornos(con):
    df = q.p5_risco_retorno(con, "USD")
    assert df["product_id"].tolist() == [1, 9]  # Eevee (US$ 2) fora; DRI a US$ 10 entra
    sir = df.set_index("product_id").loc[1]
    assert sir["retorno"] == pytest.approx(0.5)
    assert sir["retornos_diarios"] == 6
    retornos = [b / a - 1 for a, b in zip([100, 110, 90, 120, 130, 140], [110, 90, 120, 130, 140, 150], strict=True)]
    media = sum(retornos) / 6
    dp = (sum((r - media) ** 2 for r in retornos) / 5) ** 0.5
    assert sir["volatilidade"] == pytest.approx(dp)


def test_moeda_invalida():
    with pytest.raises(ValueError):
        q._coluna("EUR")
