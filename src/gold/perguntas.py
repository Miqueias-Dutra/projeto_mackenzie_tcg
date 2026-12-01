"""Consultas das cinco perguntas sobre a gold (T-17, RF-12..RF-16, ADR-005).

Todas aceitam `moeda` = "BRL" (market_price_brl) ou "USD" (market_price) e devolvem DataFrames prontos para o
dashboard. Filtros de preço mínimo usam sempre USD do primeiro dia (ADR-005).
"""

from __future__ import annotations

import duckdb
import pandas as pd

from gold.metricas import variacao_cartas

ORDEM_ACABAMENTO = ("CASE acabamento WHEN 'Holofoil' THEN 1 WHEN 'Normal' THEN 2 "
                    "WHEN 'Reverse Holofoil' THEN 4 ELSE 3 END")


def _coluna(moeda: str) -> str:
    if moeda not in ("BRL", "USD"):
        raise ValueError("moeda deve ser BRL ou USD")
    return "market_price_brl" if moeda == "BRL" else "market_price"


def preparar(con: duckdb.DuckDBPyConnection) -> None:
    """Views auxiliares: `item` (fato + produto + coleção) e `exemplar` (um acabamento principal por carta)."""
    con.execute("""
        CREATE OR REPLACE VIEW item AS
        SELECT f.*, p.nome, p.tipo_produto, p.categoria_selado, p.raridade, p.nivel_raridade,
               p.double_rare_ou_acima, p.code_card, p.image_url, p.url, c.sigla, c.nome AS colecao,
               min(f.data) OVER (PARTITION BY f.group_id) AS primeiro_dia,
               max(f.data) OVER (PARTITION BY f.group_id) AS ultimo_dia
        FROM fato_preco_diario f
        JOIN dim_produto p USING (product_id)
        LEFT JOIN dim_colecao c ON c.group_id = f.group_id""")
    con.execute(f"""
        CREATE OR REPLACE VIEW acabamento_principal AS
        SELECT product_id, acabamento FROM (SELECT DISTINCT product_id, acabamento FROM fato_preco_diario)
        QUALIFY row_number() OVER (PARTITION BY product_id ORDER BY {ORDEM_ACABAMENTO}, acabamento) = 1""")
    con.execute("""
        CREATE OR REPLACE VIEW exemplar AS
        SELECT i.* FROM item i JOIN acabamento_principal a USING (product_id, acabamento)""")


def p1_rankings(con, group_id: int, moeda: str = "BRL", n: int = 10,
                minimo_usd: float = 1.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    """P1: (altas, baixas) desde o início da coleta, com decomposição carta × câmbio × cruzado."""
    df = variacao_cartas(con, group_id, minimo_usd)
    chave = "r_brl" if moeda == "BRL" else "efeito_carta"
    df = df.assign(variacao=df[chave])
    altas = df.sort_values("variacao", ascending=False).head(n).reset_index(drop=True)
    baixas = df.sort_values("variacao", ascending=True).head(n).reset_index(drop=True)
    return altas, baixas


def p2_selado_vs_avulso(con, group_id: int, moeda: str = "BRL") -> pd.DataFrame:
    """P2: índice base 100 — média dos selados × soma das cartas Double Rare+ (um exemplar), painel fixo."""
    v = _coluna(moeda)
    return con.execute(f"""
        WITH sel AS (
            SELECT data, product_id, acabamento, {v} AS v, primeiro_dia FROM item
            WHERE group_id = $g AND tipo_produto = 'selado' AND {v} IS NOT NULL
        ),
        rar AS (
            SELECT data, product_id, acabamento, {v} AS v, primeiro_dia FROM exemplar
            WHERE group_id = $g AND tipo_produto = 'carta' AND double_rare_ou_acima AND {v} IS NOT NULL
        ),
        sel_par AS (SELECT t.data, t.v, b.v AS v0 FROM sel t JOIN sel b
                    ON b.product_id = t.product_id AND b.acabamento = t.acabamento AND b.data = t.primeiro_dia),
        rar_par AS (SELECT t.data, t.v, b.v AS v0 FROM rar t JOIN rar b
                    ON b.product_id = t.product_id AND b.acabamento = t.acabamento AND b.data = t.primeiro_dia)
        SELECT data, 'Selados (média)' AS serie, 100 * avg(v) / avg(v0) AS indice, count(*) AS itens
        FROM sel_par GROUP BY data
        UNION ALL
        SELECT data, 'Cartas Double Rare+ (soma)', 100 * sum(v) / sum(v0), count(*) FROM rar_par GROUP BY data
        ORDER BY serie, data""", {"g": group_id}).df()


def p3_colecoes(con, moeda: str = "BRL") -> pd.DataFrame:
    """P3: valor de cada coleção (um exemplar por carta) em índice base 100 no 1º dia dela + PTAX em índice."""
    v = _coluna(moeda)
    return con.execute(f"""
        WITH c AS (
            SELECT group_id, sigla, data, product_id, {v} AS v, primeiro_dia FROM exemplar
            WHERE tipo_produto = 'carta' AND NOT code_card AND {v} IS NOT NULL
        ),
        par AS (SELECT t.group_id, t.sigla, t.data, t.v, b.v AS v0 FROM c t JOIN c b
                ON b.group_id = t.group_id AND b.product_id = t.product_id AND b.data = t.primeiro_dia)
        SELECT data, sigla AS serie, group_id, 100 * sum(v) / sum(v0) AS indice, sum(v) AS valor
        FROM par GROUP BY data, sigla, group_id
        UNION ALL
        SELECT data, 'PTAX (dólar)', NULL,
               100 * cotacao_venda / first_value(cotacao_venda) OVER (ORDER BY data), cotacao_venda
        FROM fato_cambio_diario WHERE cotacao_venda IS NOT NULL
        ORDER BY serie, data""").df()


def p4_concentracao(con, moeda: str = "BRL") -> tuple[pd.DataFrame, pd.DataFrame]:
    """P4: (participação por raridade, cartas que somam 80%) no último dia de cada coleção."""
    v = _coluna(moeda)
    base = f"""
        SELECT group_id, sigla, product_id, coalesce(raridade, 'Sem raridade') AS raridade, nivel_raridade,
               {v} AS v
        FROM exemplar
        WHERE tipo_produto = 'carta' AND NOT code_card AND data = ultimo_dia AND {v} IS NOT NULL"""
    participacao = con.execute(f"""
        WITH b AS ({base})
        SELECT sigla, raridade, min(nivel_raridade) AS nivel_raridade, sum(v) AS valor,
               sum(v) / sum(sum(v)) OVER (PARTITION BY sigla) AS participacao
        FROM b GROUP BY sigla, raridade ORDER BY sigla, nivel_raridade NULLS FIRST""").df()
    oitenta = con.execute(f"""
        WITH b AS ({base}),
        o AS (SELECT sigla, v, sum(v) OVER (PARTITION BY sigla ORDER BY v DESC, product_id
                                            ROWS UNBOUNDED PRECEDING) - v AS antes,
                     sum(v) OVER (PARTITION BY sigla) AS total
              FROM b)
        SELECT sigla, count(*) FILTER (WHERE antes < 0.8 * total) AS cartas_80, count(*) AS cartas,
               any_value(total) AS valor_total
        FROM o GROUP BY sigla ORDER BY sigla""").df()
    return participacao, oitenta


def p5_risco_retorno(con, moeda: str = "BRL", minimo_usd: float = 5.0, minimo_retornos: int = 5) -> pd.DataFrame:
    """P5: retorno no período × volatilidade dos retornos diários, cartas > US$ 5 no 1º dia da coleção."""
    v = _coluna(moeda)
    return con.execute(f"""
        WITH s AS (
            SELECT group_id, sigla, product_id, acabamento, nome, image_url, url, data, primeiro_dia,
                   market_price AS usd, {v} AS v
            FROM item WHERE tipo_produto = 'carta' AND NOT code_card AND {v} IS NOT NULL
        ),
        elegiveis AS (SELECT group_id, product_id, acabamento FROM s WHERE data = primeiro_dia AND usd > $minimo),
        r AS (
            SELECT s.*, v / lag(v) OVER (PARTITION BY s.group_id, s.product_id, s.acabamento ORDER BY data) - 1 AS ret
            FROM s JOIN elegiveis USING (group_id, product_id, acabamento)
        )
        SELECT group_id, sigla, product_id, acabamento, any_value(nome) AS nome, any_value(image_url) AS image_url,
               any_value(url) AS url,
               last(v ORDER BY data) / first(v ORDER BY data) - 1 AS retorno,
               stddev_samp(ret) AS volatilidade, count(ret) AS retornos_diarios,
               first(usd ORDER BY data) AS usd_inicial
        FROM r GROUP BY group_id, sigla, product_id, acabamento
        HAVING count(ret) >= $minimo_retornos
        ORDER BY retorno DESC""", {"minimo": minimo_usd, "minimo_retornos": minimo_retornos}).df()
