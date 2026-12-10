"""Grava o desafio no contrato comum da turma e calcula o placar (T-21, RF-19, ADR-007).

Uso:
    uv run python -m carteira.construir --seco   # calcula e confere o contrato, sem gravar
    uv run python -m carteira.construir          # grava gold_turma/carteira/group_id=<g>/carteira.parquet
"""

from __future__ import annotations

import argparse
import io
import logging
import sys
import tempfile
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

log = logging.getLogger("carteira")

# Contrato comum (página do projeto) + colunas extras já usadas pelos colegas.
ESQUEMA = pa.schema([
    ("data", pa.date32()), ("group_id", pa.int32()), ("carteira", pa.string()), ("valor_brl", pa.float64()),
    ("retorno_acumulado", pa.float64()), ("taxa_venda", pa.float64()),
    ("excesso_cdi", pa.float64()), ("perda_maxima", pa.float64()), ("dias_preco_carregado", pa.int32()),
])
CONTRATO = {"data": "DATE", "group_id": "INTEGER", "carteira": "VARCHAR", "valor_brl": "DOUBLE",
            "retorno_acumulado": "DOUBLE", "taxa_venda": "DOUBLE"}


class ContratoViolado(RuntimeError):
    pass


def para_parquet(df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    pq.write_table(pa.Table.from_pandas(df[ESQUEMA.names], schema=ESQUEMA, preserve_index=False), buffer)
    return buffer.getvalue()


def conferir_contrato(corpo: bytes) -> None:
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "c.parquet"
        arquivo.write_bytes(corpo)
        obtido = {r[0]: r[1] for r in duckdb.sql(f"DESCRIBE SELECT * FROM '{arquivo.as_posix()}'").fetchall()}
    erros = [f"{c}: esperado {t}, obtido {obtido.get(c)}" for c, t in CONTRATO.items() if obtido.get(c) != t]
    if erros:
        raise ContratoViolado("; ".join(erros))


def placar(turma: pd.DataFrame, taxa: float = 0.15) -> tuple[pd.DataFrame, dict]:
    """Último dia de cada coleção, com a taxa dada: retorno por carteira e as três perguntas do placar."""
    t = turma[(turma["taxa_venda"].round(4) == round(taxa, 4))
              & turma["carteira"].isin(["selado", "cesta_raras", "propria", "dolar", "cdi"])]
    ultimo = t[t["data"] == t.groupby("group_id")["data"].transform("max")]
    tabela = ultimo.pivot_table(index="group_id", columns="carteira", values="retorno_acumulado", aggfunc="first")
    perdas = ultimo.pivot_table(index="group_id", columns="carteira", values="perda_maxima", aggfunc="first") \
        if "perda_maxima" in ultimo else pd.DataFrame()
    resumo = {
        "colecoes": len(tabela),
        "selado_venceu_cdi": int((tabela.get("selado") > tabela.get("cdi")).sum()) if {"selado", "cdi"} <= set(tabela) else 0,
        "cesta_venceu_dolar": int((tabela.get("cesta_raras") > tabela.get("dolar")).sum())
        if {"cesta_raras", "dolar"} <= set(tabela) else 0,
    }
    if not perdas.empty:
        # compara pelo tamanho da queda: a turma grava a perda como negativa, mas o sinal pode variar entre colegas
        candidatas = perdas.drop(columns=["cdi", "dolar"], errors="ignore")
        if "cdi" in tabela:  # carteira que ficou só em caixa (retorno igual ao CDI) não conta: não tem como cair
            so_caixa = tabela[candidatas.columns].sub(tabela["cdi"], axis=0).abs() < 1e-9
            candidatas = candidatas.mask(so_caixa)
        tamanho = candidatas.abs().min(axis=1)
        resumo["menor_perda_maxima"] = (int(tamanho.idxmin()), float(tamanho.min())) if tamanho.notna().any() else None
    return tabela.reset_index(), resumo


def main(argv: list[str] | None = None) -> int:
    from carteira.desafio import avaliar, composicao_tabela
    from coleta.gravador_raw import cliente_s3
    from config import carregar
    from gold.conexao import carregar_gold, conectar
    from silver.escrita import GravadorDerivado

    parser = argparse.ArgumentParser(description="Desafio da carteira no contrato gold_turma")
    parser.add_argument("--seco", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = carregar()
    con = conectar(cfg)
    carregar_gold(con, f"s3://{cfg.s3_bucket}", cfg.group_id)
    serie, composicoes = avaliar(con, cfg.group_id)
    corpo = para_parquet(serie)
    conferir_contrato(corpo)
    final = serie[serie["data"] == serie["data"].max()]
    for linha in final.itertuples():
        log.info("%s taxa %.0f%%: R$ %.2f (%+.2f%%)", linha.carteira, linha.taxa_venda * 100, linha.valor_brl,
                 linha.retorno_acumulado * 100)
    composicao = composicao_tabela(composicoes)
    if args.seco:
        log.info("modo seco: %d linhas no contrato, nada gravado", len(serie))
        return 0
    gravador = GravadorDerivado(cliente_s3(cfg), cfg.s3_bucket, cfg.group_id)
    gravador.gravar(f"gold_turma/carteira/group_id={cfg.group_id}/carteira.parquet", corpo,
                    "application/vnd.apache.parquet")
    buffer = io.BytesIO()
    composicao.astype({c: "string" for c in ("acabamento", "nome", "image_url", "url") if c in composicao}) \
        .to_parquet(buffer, index=False)
    gravador.gravar(f"gold/group_id={cfg.group_id}/carteira_composicao.parquet", buffer.getvalue(),
                    "application/vnd.apache.parquet")
    log.info("gravado gold_turma/carteira/group_id=%s/carteira.parquet (%d linhas) e a composição", cfg.group_id,
             len(serie))
    return 0


if __name__ == "__main__":
    sys.exit(main())
