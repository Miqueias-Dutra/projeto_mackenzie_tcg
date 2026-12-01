"""Métricas sobre a gold (T-14, RF-11; base das perguntas P1–P5).

Decomposição do retorno em reais (ADR-004):
    (1 + r_brl) = (1 + r_usd) × (1 + r_cambio)
    efeito da carta = r_usd · efeito do câmbio = r_cambio · efeito cruzado = r_brl − r_usd − r_cambio
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb


@dataclass(frozen=True)
class Decomposicao:
    r_brl: float
    carta: float
    cambio: float
    cruzado: float


def decompor(preco0: float, preco1: float, cambio0: float, cambio1: float) -> Decomposicao:
    if min(preco0, cambio0) <= 0:
        raise ValueError("preço e câmbio iniciais precisam ser positivos")
    r_usd = preco1 / preco0 - 1
    r_cambio = cambio1 / cambio0 - 1
    r_brl = (preco1 * cambio1) / (preco0 * cambio0) - 1
    return Decomposicao(r_brl=r_brl, carta=r_usd, cambio=r_cambio, cruzado=r_brl - r_usd - r_cambio)


SQL_VARIACAO = """
-- Variação de cada carta × acabamento entre o primeiro e o último dia com preço e câmbio na janela.
WITH f AS (
    SELECT f.*, p.nome, p.raridade, p.image_url, p.url
    FROM fato_preco_diario f JOIN dim_produto p USING (product_id)
    WHERE f.group_id = $group_id AND p.tipo_produto = 'carta' AND NOT p.code_card
      AND f.market_price IS NOT NULL AND f.cotacao_venda IS NOT NULL
),
limites AS (SELECT min(data) AS d0, max(data) AS d1 FROM f),
ini AS (SELECT f.* FROM f, limites WHERE f.data = limites.d0),
fim AS (SELECT f.* FROM f, limites WHERE f.data = limites.d1)
SELECT ini.product_id, ini.acabamento, ini.nome, ini.raridade, ini.image_url, ini.url,
       ini.data AS data_inicial, fim.data AS data_final,
       ini.market_price AS usd_inicial, fim.market_price AS usd_final,
       ini.market_price_brl AS brl_inicial, fim.market_price_brl AS brl_final,
       fim.market_price_brl / ini.market_price_brl - 1 AS r_brl,
       fim.market_price / ini.market_price - 1 AS efeito_carta,
       fim.cotacao_venda / ini.cotacao_venda - 1 AS efeito_cambio,
       (fim.market_price_brl / ini.market_price_brl - 1)
         - (fim.market_price / ini.market_price - 1)
         - (fim.cotacao_venda / ini.cotacao_venda - 1) AS efeito_cruzado
FROM ini JOIN fim USING (product_id, acabamento)
WHERE ini.market_price > $minimo_usd
"""


def variacao_cartas(con: duckdb.DuckDBPyConnection, group_id: int, minimo_usd: float = 1.0):
    """P1: variação em BRL do primeiro ao último dia, decomposta, só cartas acima de `minimo_usd` no 1º dia."""
    return con.execute(SQL_VARIACAO, {"group_id": group_id, "minimo_usd": minimo_usd}).df()
