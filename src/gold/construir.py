"""Gold: esquema estrela no DuckDB sobre a silver da turma (T-12, T-13, T-16; RF-09, RF-10; ADR-003, ADR-004).

Uso:
    uv run python -m gold.construir --seco   # constrói, roda os testes sobre o lote, não grava
    uv run python -m gold.construir          # grava em gold/group_id=<g>/

`base` é `s3://<bucket>` em produção ou uma pasta local nos testes (mesmo layout da silver).
"""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from pathlib import Path

import duckdb

log = logging.getLogger("gold")

TABELAS = ("dim_colecao", "dim_produto", "dim_acabamento", "dim_data", "fato_cambio_diario", "fato_preco_diario")

# ADR-003: ordem de raridade. Desconhecida fica nula (registrada, não inventada).
NIVEL_RARIDADE = {
    "Common": 1, "Uncommon": 2, "Rare": 3, "Double Rare": 4, "ACE SPEC Rare": 4, "Illustration Rare": 5,
    "Ultra Rare": 6, "Black White Rare": 6, "Mega Attack Rare": 6, "Special Illustration Rare": 7,
    "Hyper Rare": 8, "Mega Hyper Rare": 8,
}

# ADR-003: categoria do selado por padrão no nome (a primeira que casar).
CATEGORIAS_SELADO = [
    ("case", "% case%"), ("booster_box", "%booster box%"), ("etb", "%elite trainer box%"),
    ("booster_bundle", "%booster bundle%"), ("display", "%display%"), ("blister", "%blister%"),
    ("tin", "% tin%"), ("booster_pack", "%booster pack%"), ("colecao_especial", "%collection%"),
    ("colecao_especial", "%surprise box%"),
]


class LoteReprovado(RuntimeError):
    """A gold não passou nos testes sobre o lote e não deve ser publicada."""


def _ler(base: str, padrao: str) -> str:
    return f"read_parquet('{base}/{padrao}', union_by_name=true, hive_partitioning=false)"


def carregar_silver(con: duckdb.DuckDBPyConnection, base: str, group_id: int) -> None:
    """Views sobre a silver: preço, produto e coleção da TURMA; câmbio e CDI da própria partição."""
    con.execute(f"CREATE OR REPLACE VIEW s_preco AS SELECT * FROM {_ler(base, 'silver/preco_diario/*/*/*.parquet')}")
    con.execute(f"CREATE OR REPLACE VIEW s_produto AS SELECT * FROM {_ler(base, 'silver/produto/*/*.parquet')}")
    con.execute(f"CREATE OR REPLACE VIEW s_colecao AS SELECT * FROM {_ler(base, 'silver/colecao/*/*.parquet')}")
    vazias = {  # se a partição ainda não existe, a view fica vazia (BRL nulo / CDI 0), sem derrubar a gold
        "s_cambio": "SELECT NULL::DATE AS data, NULL::DOUBLE AS cotacao_compra, NULL::DOUBLE AS cotacao_venda "
                    "WHERE false",
        "s_cdi": "SELECT NULL::DATE AS data, NULL::DOUBLE AS taxa_dia WHERE false",
    }
    for view, tabela in (("s_cambio", "cambio_diario"), ("s_cdi", "cdi_diario")):
        try:
            con.execute(f"CREATE OR REPLACE VIEW {view} AS SELECT * FROM "
                        f"{_ler(base, f'silver/{tabela}/group_id={group_id}/*.parquet')}")
            con.execute(f"SELECT 1 FROM {view} LIMIT 0")
        except duckdb.IOException:
            log.warning("silver/%s/group_id=%s ausente: %s vazia", tabela, group_id, view)
            con.execute(f"CREATE OR REPLACE VIEW {view} AS {vazias[view]}")


def construir_gold(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    niveis = " ".join(f"WHEN '{r}' THEN {n}" for r, n in NIVEL_RARIDADE.items())
    categorias = " ".join(f"WHEN lower(nome) LIKE '{p}' THEN '{c}'" for c, p in CATEGORIAS_SELADO)

    con.execute("""
        CREATE OR REPLACE TABLE dim_colecao AS
        SELECT DISTINCT ON (group_id)
               group_id::INTEGER AS group_id, nome, sigla,
               CASE WHEN nome LIKE 'ME%' THEN 'Mega Evolution'
                    WHEN nome LIKE 'SV%' THEN 'Scarlet & Violet' ELSE 'outra' END AS serie,
               data_lancamento::DATE AS data_lancamento, responsavel
        FROM s_colecao ORDER BY group_id""")

    con.execute(f"""
        CREATE OR REPLACE TABLE dim_produto AS
        SELECT DISTINCT ON (product_id)
               product_id::INTEGER AS product_id, group_id::INTEGER AS group_id, nome, tipo_produto,
               CASE WHEN tipo_produto = 'selado' THEN CASE {categorias} ELSE 'outro' END END AS categoria_selado,
               raridade,
               CASE raridade {niveis} END::INTEGER AS nivel_raridade,
               coalesce((CASE raridade {niveis} END) >= 4, false) AS double_rare_ou_acima,
               coalesce(raridade = 'Code Card', false) AS code_card,
               numero, image_url, url
        FROM s_produto ORDER BY product_id""")

    con.execute("""
        CREATE OR REPLACE TABLE dim_acabamento AS
        SELECT DISTINCT acabamento FROM s_preco WHERE acabamento IS NOT NULL ORDER BY 1""")

    # Câmbio por dia de calendário: última PTAX conhecida (ASOF) e CDI do dia (0 sem taxa) — ADR-004.
    con.execute("""
        CREATE OR REPLACE TABLE fato_cambio_diario AS
        WITH cal AS (
            SELECT d::DATE AS data
            FROM range((SELECT min(data) FROM s_preco)::DATE,
                       ((SELECT max(data) FROM s_preco) + INTERVAL 1 DAY)::DATE, INTERVAL 1 DAY) t(d)
        ),
        cambio AS (SELECT data::DATE AS data, cotacao_compra, cotacao_venda FROM s_cambio)
        SELECT cal.data, c.data AS data_ptax, c.cotacao_compra, c.cotacao_venda,
               coalesce(k.taxa_dia, 0.0) AS taxa_cdi_dia, k.taxa_dia IS NOT NULL AS dia_util_cdi
        FROM cal
        ASOF LEFT JOIN cambio c ON cal.data >= c.data
        LEFT JOIN (SELECT DISTINCT ON (data) data::DATE AS data, taxa_dia FROM s_cdi ORDER BY data) k
               ON k.data = cal.data
        ORDER BY cal.data""")

    con.execute("""
        CREATE OR REPLACE TABLE dim_data AS
        SELECT data, isodow(data)::INTEGER AS dia_semana, dayname(data) AS nome_dia,
               weekofyear(data)::INTEGER AS semana, month(data)::INTEGER AS mes, year(data)::INTEGER AS ano
        FROM fato_cambio_diario ORDER BY data""")

    # Fato de preço: uma linha por (data, coleção, produto, acabamento); BRL pela última PTAX conhecida.
    con.execute("""
        CREATE OR REPLACE TABLE fato_preco_diario AS
        WITH preco AS (
            SELECT DISTINCT ON (data, group_id, product_id, acabamento)
                   data::DATE AS data, group_id::INTEGER AS group_id, product_id::INTEGER AS product_id,
                   acabamento, market_price, low_price, mid_price, high_price, fonte, chave_raw
            FROM s_preco
            ORDER BY data, group_id, product_id, acabamento, market_price IS NULL, chave_raw
        ),
        cambio AS (SELECT data::DATE AS data, cotacao_venda FROM s_cambio)
        SELECT p.data, p.group_id, p.product_id, p.acabamento,
               p.market_price, p.low_price, p.mid_price, p.high_price,
               c.data AS data_ptax, c.cotacao_venda,
               p.market_price * c.cotacao_venda AS market_price_brl,
               p.fonte, p.chave_raw
        FROM preco p
        ASOF LEFT JOIN cambio c ON p.data >= c.data
        ORDER BY p.data, p.group_id, p.product_id, p.acabamento""")

    return {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABELAS}


def validar_lote(con: duckdb.DuckDBPyConnection, group_id: int | None = None) -> list[str]:
    """T-16: testes sobre o lote antes de publicar (unicidade, consistência, sem futuro).

    Com `group_id`, também reprova dois dias seguidos com todos os preços iguais na própria coleção (ADR-006):
    sinal de publicação gravada com a data errada.
    """
    checagens = {}
    if group_id is not None:
        checagens["dia com preços idênticos ao anterior na própria coleção"] = f"""
            WITH d AS (
                SELECT data, md5(string_agg(product_id || '|' || acabamento || '|' || coalesce(market_price::VARCHAR, ''),
                                            ',' ORDER BY product_id, acabamento)) AS h
                FROM fato_preco_diario WHERE group_id = {int(group_id)} GROUP BY data
            )
            SELECT count(*) FROM (SELECT h, lag(h) OVER (ORDER BY data) AS anterior FROM d) WHERE h = anterior"""
    checagens |= {
        "chave repetida na fato_preco_diario": """
            SELECT count(*) FROM (SELECT 1 FROM fato_preco_diario
            GROUP BY data, group_id, product_id, acabamento HAVING count(*) > 1)""",
        "preço negativo": """
            SELECT count(*) FROM fato_preco_diario
            WHERE least(market_price, low_price, mid_price, high_price) < 0""",
        "PTAX posterior ao dia do preço": "SELECT count(*) FROM fato_preco_diario WHERE data_ptax > data",
        "market_price_brl diferente de market_price × cotacao_venda": """
            SELECT count(*) FROM fato_preco_diario
            WHERE abs(market_price_brl - market_price * cotacao_venda) > 1e-9""",
        "dia repetido no fato_cambio_diario": """
            SELECT count(*) - count(DISTINCT data) FROM fato_cambio_diario""",
        "preço de produto sem dim_produto": """
            SELECT count(*) FROM fato_preco_diario f ANTI JOIN dim_produto p USING (product_id)
            WHERE f.group_id IN (SELECT group_id FROM dim_produto)""",
    }
    return [f"{nome}: {n}" for nome, sql in checagens.items() if (n := con.execute(sql).fetchone()[0])]


def exportar(con: duckdb.DuckDBPyConnection, group_id: int) -> dict[str, bytes]:
    arquivos: dict[str, bytes] = {}
    with tempfile.TemporaryDirectory() as pasta:
        for tabela in TABELAS:
            local = Path(pasta) / f"{tabela}.parquet"
            con.execute(f"COPY {tabela} TO '{local.as_posix()}' (FORMAT parquet)")
            arquivos[f"gold/group_id={group_id}/{tabela}.parquet"] = local.read_bytes()
    return arquivos


def main(argv: list[str] | None = None) -> int:
    from coleta.gravador_raw import cliente_s3
    from config import carregar
    from gold.conexao import conectar
    from silver.escrita import GravadorDerivado

    parser = argparse.ArgumentParser(description="Constrói a gold (esquema estrela) sobre a silver da turma")
    parser.add_argument("--seco", action="store_true", help="não grava; só constrói e valida")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = carregar()
    con = conectar(cfg)
    carregar_silver(con, f"s3://{cfg.s3_bucket}", cfg.group_id)
    contagem = construir_gold(con)
    log.info("linhas por tabela: %s", contagem)
    problemas = validar_lote(con, cfg.group_id)
    if problemas:
        for p in problemas:
            log.error("lote reprovado: %s", p)
        raise LoteReprovado("; ".join(problemas))
    log.info("testes sobre o lote: aprovados")
    if args.seco:
        return 0
    gravador = GravadorDerivado(cliente_s3(cfg), cfg.s3_bucket, cfg.group_id)
    for chave, corpo in exportar(con, cfg.group_id).items():
        gravador.gravar(chave, corpo, "application/vnd.apache.parquet")
        log.info("gravado %s (%d bytes)", chave, len(corpo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
