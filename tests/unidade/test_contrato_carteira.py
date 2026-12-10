"""T-21 — RF-19: resultado do desafio no contrato gold_turma e placar da turma."""

from datetime import date

import duckdb
import pandas as pd
import pytest

from carteira.construir import ContratoViolado, conferir_contrato, para_parquet, placar


def _linhas(group_id, retornos, dia=date(2026, 12, 10), taxa=0.15):
    return [{"data": dia, "group_id": group_id, "carteira": c, "valor_brl": 1000 * (1 + r), "retorno_acumulado": r,
             "taxa_venda": taxa, "excesso_cdi": 0.0, "perda_maxima": p, "dias_preco_carregado": 0}
            for c, (r, p) in retornos.items()]


def test_parquet_segue_o_contrato_comum(tmp_path):
    df = pd.DataFrame(_linhas(23821, {"cdi": (0.01, 0.0)}))
    corpo = para_parquet(df)
    conferir_contrato(corpo)
    (tmp_path / "c.parquet").write_bytes(corpo)
    tipos = dict(r[:2] for r in duckdb.sql(f"DESCRIBE SELECT * FROM '{(tmp_path / 'c.parquet').as_posix()}'").fetchall())
    assert tipos["data"] == "DATE" and tipos["group_id"] == "INTEGER" and tipos["taxa_venda"] == "DOUBLE"


def test_conferencia_recusa_tipo_errado():
    import io

    import pyarrow as pa
    import pyarrow.parquet as pq

    buffer = io.BytesIO()
    pq.write_table(pa.table({"data": ["2026-12-10"], "group_id": [1], "carteira": ["cdi"], "valor_brl": [1.0],
                             "retorno_acumulado": [0.0], "taxa_venda": [0.15]}), buffer)
    with pytest.raises(ContratoViolado, match="data"):
        conferir_contrato(buffer.getvalue())


def test_placar_conta_vitorias_e_menor_perda():
    turma = pd.DataFrame(
        _linhas(1, {"selado": (0.05, 0.10), "cdi": (0.01, 0.0), "cesta_raras": (0.02, 0.20), "dolar": (0.03, 0.01)})
        + _linhas(2, {"selado": (-0.05, 0.08), "cdi": (0.01, 0.0), "cesta_raras": (0.04, 0.05), "dolar": (0.03, 0.01)})
        + _linhas(2, {"selado": (0.50, 0.0)}, dia=date(2026, 12, 1))  # dia anterior: ignorado
        + _linhas(2, {"selado": (0.50, 0.0)}, taxa=0.0)  # outra taxa: ignorada
    )
    _, resumo = placar(turma, 0.15)
    assert resumo["colecoes"] == 2
    assert resumo["selado_venceu_cdi"] == 1
    assert resumo["cesta_venceu_dolar"] == 1
    assert resumo["menor_perda_maxima"] == (2, pytest.approx(0.05))


def test_placar_ignora_carteira_que_ficou_so_em_caixa():
    turma = pd.DataFrame(
        _linhas(1, {"selado": (-0.10, -0.12), "cesta_raras": (0.01, 0.0), "cdi": (0.01, 0.0), "dolar": (0.03, 0.0)})
        + _linhas(2, {"selado": (-0.02, -0.04), "cesta_raras": (0.0, -0.06), "cdi": (0.01, 0.0), "dolar": (0.03, 0.0)}))
    _, resumo = placar(turma, 0.15)
    assert resumo["menor_perda_maxima"] == (2, pytest.approx(0.04))  # a cesta da coleção 1 é só caixa
