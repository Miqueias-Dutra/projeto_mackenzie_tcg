"""Escrita da silver em Parquet tipado, conferência do contrato e gravação no lake (T-11, RF-06, RNF-07).

Silver, gold e quarentena são derivadas do bruto: podem ser regravadas (reprocessamento), mas só nos
prefixos da própria coleção.
"""

from __future__ import annotations

import io
import re
import tempfile
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel

from silver.contrato import esquema, tipos_duckdb


class ContratoViolado(RuntimeError):
    """O Parquet gerado não bate com o contrato comum da turma."""


def para_parquet(tabela: str, registros: list[BaseModel]) -> bytes:
    linhas = [r.model_dump() for r in registros]
    schema = esquema(tabela)
    colunas = {nome: [linha.get(nome) for linha in linhas] for nome in schema.names}
    buffer = io.BytesIO()
    pq.write_table(pa.table(colunas, schema=schema), buffer)
    return buffer.getvalue()


def quarentena_parquet(rejeitados: list) -> bytes:
    """Rejeitados de todas as tabelas num Parquet: tabela, motivo, chave_raw e o registro original (JSON) em conteudo."""
    import json

    from silver.contrato import QUARENTENA

    linhas = {
        "tabela": [r.tabela for r in rejeitados],
        "motivo": [r.motivo if r.posicao is None else f"posição {r.posicao}: {r.motivo}" for r in rejeitados],
        "chave_raw": [r.chave_raw for r in rejeitados],
        "conteudo": [json.dumps(r.registro, ensure_ascii=False, default=str) for r in rejeitados],
    }
    buffer = io.BytesIO()
    pq.write_table(pa.table(linhas, schema=QUARENTENA), buffer)
    return buffer.getvalue()


def conferir_contrato(tabela: str, corpo: bytes) -> None:
    """Lê o Parquet com o DuckDB e compara o DESCRIBE com o contrato (nome e tipo de cada coluna mínima)."""
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "t.parquet"
        arquivo.write_bytes(corpo)
        descricao = duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{arquivo.as_posix()}')").fetchall()
    obtido = {linha[0]: linha[1] for linha in descricao}
    esperado = tipos_duckdb(tabela)
    divergencias = [f"{c}: esperado {t}, obtido {obtido.get(c, 'ausente')}"
                    for c, t in esperado.items() if obtido.get(c) != t]
    if divergencias:
        raise ContratoViolado(f"{tabela}: " + "; ".join(divergencias))


class GravadorDerivado:
    """Grava silver/gold/quarentena da própria coleção; recusa qualquer outro prefixo."""

    def __init__(self, s3, bucket: str, group_id: int) -> None:
        self.s3, self.bucket, self.group_id = s3, bucket, group_id
        g = group_id
        # A quarentena fica em silver/quarentena/group_id=G/ (coberta pelo primeiro padrão); nada na raiz do bucket.
        self._permitidos = re.compile(
            rf"^(silver/[a-z_]+/group_id={g}/|gold/group_id={g}/|gold_turma/carteira/group_id={g}/)"
        )

    def gravar(self, chave: str, corpo: bytes, content_type: str) -> None:
        if not self._permitidos.match(chave):
            raise PermissionError(f"prefixo não permitido para group_id={self.group_id}: {chave}")
        self.s3.put_object(Bucket=self.bucket, Key=chave, Body=corpo, ContentType=content_type)
