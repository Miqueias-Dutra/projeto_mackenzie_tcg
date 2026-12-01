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
