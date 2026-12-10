"""Desafio da carteira do colecionador (T-20, RF-18, ADR-007).

R$ 1.000,00 no primeiro dia da série, em cinco carteiras, avaliadas todo dia pelo valor de liquidação.
A composição usa só o primeiro dia; o resto da série serve apenas para avaliar.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import duckdb
import pandas as pd

ORCAMENTO = 1000.0
TAXAS = (0.15, 0.0)
CARTEIRAS = ("selado", "cesta_raras", "propria", "dolar", "cdi")
SIR = "Special Illustration Rare"


@dataclass
class Composicao:
    carteira: str
    itens: pd.DataFrame  # product_id, acabamento, nome, preco_usd, preco_brl, unidades
    caixa: float
    regra: str
    extras: dict = field(default_factory=dict)


def _carregar(con: duckdb.DuckDBPyConnection, group_id: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    precos = con.execute("""
        SELECT f.data, f.product_id, f.acabamento, f.market_price, p.nome, p.tipo_produto, p.raridade, p.code_card,
               p.image_url, p.url
        FROM fato_preco_diario f JOIN dim_produto p USING (product_id)
        WHERE f.group_id = ? ORDER BY f.data, f.product_id, f.acabamento""", [group_id]).df()
    cambio = con.execute("""
        SELECT data, cotacao_compra, cotacao_venda, taxa_cdi_dia, dia_util_cdi
        FROM fato_cambio_diario ORDER BY data""").df()
    for df in (precos, cambio):
        df["data"] = pd.to_datetime(df["data"])
    return precos, cambio


def _comprar(candidatos: pd.DataFrame, orcamento_por_item: float, venda: float) -> pd.DataFrame:
    itens = candidatos[["product_id", "acabamento", "nome", "market_price", "image_url", "url"]].copy()
    itens = itens.rename(columns={"market_price": "preco_usd"})
    itens["preco_brl"] = itens["preco_usd"] * venda
    itens["unidades"] = [math.floor(orcamento_por_item / p) if p > 0 else 0 for p in itens["preco_brl"]]
    return itens.reset_index(drop=True)


def compor(precos: pd.DataFrame, venda0: float, dia0: pd.Timestamp) -> dict[str, Composicao]:
    """Composições do ADR-007 com os preços do primeiro dia e a PTAX de venda desse dia (sem informação do futuro)."""
    d0 = precos[(precos["data"] == dia0) & precos["market_price"].notna()]
    cartas = d0[(d0["tipo_produto"] == "carta") & ~d0["code_card"]]
    selados = d0[d0["tipo_produto"] == "selado"].assign(preco_brl=lambda d: d["market_price"] * venda0)

    cabem = selados[selados["preco_brl"] <= ORCAMENTO].sort_values(["market_price", "product_id"], ascending=[False, True])
    sel = _comprar(cabem.head(1), ORCAMENTO, venda0)
    cesta = _comprar(cartas.sort_values(["market_price", "product_id"], ascending=[False, True]).head(10), 100.0, venda0)
    propria = _comprar(cartas[(cartas["raridade"] == SIR) & (cartas["market_price"] > 20)]
                       .sort_values(["market_price", "product_id"]).head(5), 200.0, venda0)

    def caixa(itens: pd.DataFrame) -> float:
        return ORCAMENTO - float((itens["unidades"] * itens["preco_brl"]).sum())

    vazio = pd.DataFrame(columns=["product_id", "acabamento", "nome", "preco_usd", "preco_brl", "unidades"])
    return {
        "selado": Composicao("selado", sel, caixa(sel), "selado de maior preço que cabe em R$ 1.000 (PRE sem Booster Box)"),
        "cesta_raras": Composicao("cesta_raras", cesta, caixa(cesta), "R$ 100 em cada uma das 10 cartas mais caras"),
        "propria": Composicao("propria", propria, caixa(propria),
                              "R$ 200 em cada uma das 5 SIR mais baratas acima de US$ 20 (opção A)"),
        "dolar": Composicao("dolar", vazio, 0.0, "R$ 1.000 em dólar pela PTAX de venda do 1º dia",
                            {"dolares": ORCAMENTO / venda0}),
        "cdi": Composicao("cdi", vazio, ORCAMENTO, "R$ 1.000 corrigidos pelo CDI de cada dia útil"),
    }


def _perda_maxima(valores: pd.Series) -> pd.Series:
    """Maior queda desde um pico, até a data, como número negativo (convenção já usada na gold_turma da turma)."""
    pico = valores.cummax()
    return (valores / pico - 1).cummin()


def avaliar(con: duckdb.DuckDBPyConnection, group_id: int) -> tuple[pd.DataFrame, dict[str, Composicao]]:
    """Série diária das cinco carteiras, com taxa de venda de 15% e de 0% (contrato gold_turma + extras)."""
    precos, cambio = _carregar(con, group_id)
    precos_validos = precos[precos["market_price"].notna()]
    dia0, dia_n = precos_validos["data"].min(), precos["data"].max()
    cal = cambio[(cambio["data"] >= dia0) & (cambio["data"] <= dia_n)].set_index("data")
    venda0 = float(cal.loc[dia0, "cotacao_venda"])
    composicoes = compor(precos, venda0, dia0)

    crescimento = 1 + cal["taxa_cdi_dia"].where(cal["dia_util_cdi"], 0.0) / 100
    fator_cdi = crescimento.cumprod().shift(1, fill_value=1.0)  # taxa do dia d remunera de d para o dia seguinte
    compra = cal["cotacao_compra"]

    linhas = []
    for taxa in TAXAS:
        valores: dict[str, pd.Series] = {}
        carregado: dict[str, pd.Series] = {}
        for nome in CARTEIRAS:
            comp = composicoes[nome]
            if nome == "dolar":
                valores[nome] = comp.extras["dolares"] * compra
                carregado[nome] = pd.Series(False, index=cal.index)
                continue
            valor_itens = pd.Series(0.0, index=cal.index)
            usou_carregado = pd.Series(False, index=cal.index)
            for item in comp.itens[comp.itens["unidades"] > 0].itertuples():
                serie = (precos_validos[(precos_validos["product_id"] == item.product_id)
                                        & (precos_validos["acabamento"] == item.acabamento)]
                         .set_index("data")["market_price"].reindex(cal.index))
                usou_carregado |= serie.isna()
                valor_itens += item.unidades * serie.ffill() * (1 - taxa) * compra
            valores[nome] = valor_itens + comp.caixa * fator_cdi
            carregado[nome] = usou_carregado
        for nome in CARTEIRAS:
            retorno = valores[nome] / ORCAMENTO - 1
            linhas.append(pd.DataFrame({
                "data": cal.index.date, "group_id": group_id, "carteira": nome, "valor_brl": valores[nome].values,
                "retorno_acumulado": retorno.values, "taxa_venda": taxa,
                "excesso_cdi": (retorno - (valores["cdi"] / ORCAMENTO - 1)).values,
                "perda_maxima": _perda_maxima(valores[nome]).values,
                "dias_preco_carregado": carregado[nome].cumsum().astype("int32").values,
            }))
    return pd.concat(linhas, ignore_index=True), composicoes


def composicao_tabela(composicoes: dict[str, Composicao]) -> pd.DataFrame:
    """Tabela plana da composição (para a gold e o dashboard)."""
    partes = []
    for comp in composicoes.values():
        itens = comp.itens.assign(carteira=comp.carteira, regra=comp.regra, caixa_brl=comp.caixa)
        if itens.empty:
            itens = pd.DataFrame([{"carteira": comp.carteira, "regra": comp.regra, "caixa_brl": comp.caixa}])
        partes.append(itens)
    return pd.concat(partes, ignore_index=True)
