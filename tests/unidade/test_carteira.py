"""T-20 — RF-18 (ADR-007): cinco carteiras, unidades inteiras, liquidação, CDI em dia útil e sem informação do futuro."""

from datetime import date, timedelta

import duckdb
import pandas as pd
import pytest

from carteira.desafio import avaliar
from gold.construir import carregar_silver, construir_gold

G = 23821
D0 = date(2026, 11, 6)  # sexta
DIAS = [D0 + timedelta(days=i) for i in range(4)]  # sex, sáb, dom, seg
SIR = "Special Illustration Rare"


def montar(silver_local, dias_extra=None, preco_extra=None):
    s = silver_local
    s.colecao(G, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.produto(G, 1, "Umbreon ex - 161/131", raridade=SIR, numero="161/131")     # cara: US$ 1.000
    for pid, preco in [(2, 21.0), (3, 22.0), (4, 23.0), (5, 24.0), (6, 25.0), (7, 19.0)]:
        s.produto(G, pid, f"SIR {pid}", raridade=SIR, numero=f"{pid}/131")
    s.produto(G, 8, "Prismatic Evolutions Elite Trainer Box", tipo="selado")   # US$ 90  → cabe
    s.produto(G, 9, "Prismatic Evolutions Booster Bundle Case", tipo="selado")  # US$ 900 → não cabe
    precos = {1: 1000.0, 2: 21.0, 3: 22.0, 4: 23.0, 5: 24.0, 6: 25.0, 7: 19.0, 8: 90.0, 9: 900.0}
    for d in DIAS:
        for pid, p in precos.items():
            if pid == 2 and d == DIAS[2]:
                continue  # domingo sem preço da SIR 2: usa o último observado
            s.preco(G, pid, d, p * (1.1 if d == DIAS[-1] and pid == 8 else 1.0), "Holofoil" if pid < 8 else "Normal")
    for d in dias_extra or []:
        for pid in precos:
            s.preco(G, pid, d, preco_extra, "Holofoil" if pid < 8 else "Normal")
    s.ptax(G, DIAS[0], 4.90, 5.00)
    s.ptax(G, DIAS[3], 5.40, 5.50)
    s.cdi(G, DIAS[0], 0.05)
    s.cdi(G, DIAS[3], 0.05)
    s.gravar()
    con = duckdb.connect()
    carregar_silver(con, s.base, G)
    construir_gold(con)
    return con


def _valor(df, carteira, dia, taxa=0.15):
    linha = df[(df.carteira == carteira) & (df.data == dia) & (df.taxa_venda == taxa)]
    return linha.iloc[0]


def test_composicoes_do_primeiro_dia(silver_local):
    _, comp = avaliar(montar(silver_local), G)
    sel = comp["selado"].itens
    assert sel["product_id"].tolist() == [8] and sel["unidades"].tolist() == [2]  # ETB a R$ 450: 2 unidades
    assert comp["selado"].caixa == pytest.approx(100.0)
    assert comp["cesta_raras"].itens.set_index("product_id").loc[1, "unidades"] == 0  # R$ 5.000 > R$ 100
    propria = comp["propria"].itens
    assert propria["product_id"].tolist() == [2, 3, 4, 5, 6]  # SIR 7 (US$ 19) fora: abaixo de US$ 20
    assert propria["unidades"].tolist() == [1, 1, 1, 1, 1]  # R$ 105 a R$ 125 cada, R$ 200 por carta
    assert comp["propria"].caixa == pytest.approx(1000 - 5 * (21 + 22 + 23 + 24 + 25))


def test_liquidacao_com_taxa_e_ptax_de_compra(silver_local):
    df, _ = avaliar(montar(silver_local), G)
    seg = DIAS[3]
    fator = 1.0005  # um dia útil (sexta) de CDI até segunda
    esperado = 2 * 99.0 * (1 - 0.15) * 5.40 + 100.0 * fator  # ETB +10% na segunda, PTAX de compra 5,40
    assert _valor(df, "selado", seg)["valor_brl"] == pytest.approx(esperado)
    assert _valor(df, "selado", seg, taxa=0.0)["valor_brl"] == pytest.approx(2 * 99.0 * 5.40 + 100.0 * fator)


def test_dolar_e_cdi_so_rende_em_dia_util(silver_local):
    df, _ = avaliar(montar(silver_local), G)
    assert _valor(df, "dolar", DIAS[3])["valor_brl"] == pytest.approx(1000 / 5.00 * 5.40)
    cdi = [_valor(df, "cdi", d)["valor_brl"] for d in DIAS]
    assert cdi[0] == pytest.approx(1000)
    assert cdi[1] == cdi[2] == cdi[3] == pytest.approx(1000 * 1.0005)  # sáb e dom não rendem; seg recebe a de sexta


def test_preco_carregado_e_contado_sem_inventar(silver_local):
    df, _ = avaliar(montar(silver_local), G)
    assert _valor(df, "propria", DIAS[2])["dias_preco_carregado"] == 1
    assert _valor(df, "selado", DIAS[3])["dias_preco_carregado"] == 0


def test_cesta_compra_so_o_que_cabe_em_r_100_por_carta(silver_local):
    _, comp = avaliar(montar(silver_local), G)
    unidades = comp["cesta_raras"].itens.set_index("product_id")["unidades"].to_dict()
    assert unidades[1] == 0 and unidades[7] == 1  # R$ 5.000 não cabe; R$ 95 cabe uma vez
    assert all(unidades[p] == 0 for p in (2, 3, 4, 5, 6))  # R$ 105 a R$ 125 > R$ 100
    assert comp["cesta_raras"].caixa == pytest.approx(1000 - 95.0)


def test_sem_informacao_do_futuro(silver_local, tmp_path):
    """Acrescentar dias posteriores (com preços absurdos) não muda a composição."""
    _, antes = avaliar(montar(silver_local), G)
    outra = type(silver_local)(tmp_path / "lake2")
    _, depois = avaliar(montar(outra, dias_extra=[date(2026, 11, 20), date(2026, 11, 21)], preco_extra=0.5), G)
    for nome in antes:
        pd.testing.assert_frame_equal(antes[nome].itens.reset_index(drop=True), depois[nome].itens.reset_index(drop=True))
        assert antes[nome].caixa == pytest.approx(depois[nome].caixa)


def test_perda_maxima(silver_local):
    df, _ = avaliar(montar(silver_local), G)
    dolar = df[(df.carteira == "dolar") & (df.taxa_venda == 0.15)]
    assert (dolar["perda_maxima"] <= 0).all()  # negativa, convenção da turma
    assert dolar["perda_maxima"].iloc[-1] == pytest.approx(0)  # dólar subiu: sem queda
