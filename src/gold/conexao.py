"""Conexão DuckDB com o lake (httpfs + secret S3 path-style), sem segredo no código."""

from __future__ import annotations

from urllib.parse import urlparse

import duckdb

from config import Config


def conectar(cfg: Config | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    if cfg is not None:
        url = urlparse(cfg.s3_endpoint)
        con.execute("INSTALL httpfs; LOAD httpfs;")
        con.execute(
            "CREATE OR REPLACE SECRET lake (TYPE s3, KEY_ID ?, SECRET ?, ENDPOINT ?, URL_STYLE 'path', "
            "USE_SSL ?, REGION ?)",
            [cfg.s3_access_key, cfg.s3_secret_key, url.netloc, url.scheme == "https", cfg.s3_region],
        )
    return con


TABELAS_GOLD = ("dim_colecao", "dim_produto", "dim_data", "dim_acabamento", "fato_cambio_diario",
                "fato_preco_diario")


def carregar_gold(con: duckdb.DuckDBPyConnection, raiz: str, group_id: int) -> None:
    """Carrega a gold de `raiz` (s3://bucket ou pasta local) em tabelas da conexão.

    hive_partitioning=false é obrigatório: a gold fica em `gold/group_id=<g>/`, e com a detecção automática o
    DuckDB substitui a coluna group_id (que tem todas as coleções da turma) pelo valor do caminho.
    """
    for tabela in TABELAS_GOLD:
        con.execute(f"CREATE OR REPLACE TABLE {tabela} AS SELECT * FROM "
                    f"read_parquet('{raiz}/gold/group_id={group_id}/{tabela}.parquet', hive_partitioning=false)")
