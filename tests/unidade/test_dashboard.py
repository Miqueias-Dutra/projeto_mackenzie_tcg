"""T-18 — RF-12..RF-17: o dashboard renderiza as cinco perguntas sem erro, em BRL e em USD (sem rede)."""

import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

from carteira.construir import para_parquet
from carteira.desafio import avaliar, composicao_tabela
from gold.construir import carregar_silver, construir_gold, exportar

PRE, DRI = 23821, 24269
APP = Path(__file__).resolve().parents[2] / "dashboard" / "app.py"


@pytest.fixture
def base_gold(silver_local, tmp_path):
    s = silver_local
    s.colecao(PRE, "SV: Prismatic Evolutions", "PRE", date(2025, 1, 17))
    s.colecao(DRI, "SV10: Destined Rivals", "DRI", date(2025, 5, 30))
    s.produto(PRE, 1, "Umbreon ex - 161/131", raridade="Special Illustration Rare", numero="161/131")
    s.produto(PRE, 2, "Eevee - 074/131", raridade="Common", numero="074/131")
    s.produto(PRE, 3, "Prismatic Evolutions Elite Trainer Box", tipo="selado")
    s.produto(DRI, 9, "Carta DRI - 001/182", raridade="Double Rare", numero="001/182")
    for i in range(8):
        d = date(2026, 11, 2) + timedelta(days=i)
        s.preco(PRE, 1, d, 100.0 + i * 3, "Holofoil")
        s.preco(PRE, 2, d, 2.0 + (i % 2))
        s.preco(PRE, 3, d, 50.0 - i)
        s.preco(DRI, 9, d, 10.0 + (i % 3))
        if d.weekday() < 5:
            s.ptax(PRE, d, 5.30 + i / 100, 5.31 + i / 100)
    s.gravar()
    con = duckdb.connect()
    carregar_silver(con, s.base, PRE)
    construir_gold(con)
    destino = tmp_path / "copia"
    for chave, corpo in exportar(con, PRE).items():
        (destino / chave).parent.mkdir(parents=True, exist_ok=True)
        (destino / chave).write_bytes(corpo)
    serie, composicoes = avaliar(con, PRE)  # desafio (T-21), como o carteira.construir grava
    turma = destino / f"gold_turma/carteira/group_id={PRE}/carteira.parquet"
    turma.parent.mkdir(parents=True, exist_ok=True)
    turma.write_bytes(para_parquet(serie))
    copia_antiga = destino / "gold_turma/carteira/group_id=23473/carteira-2026-12-02.parquet"  # fora do contrato
    copia_antiga.parent.mkdir(parents=True, exist_ok=True)
    copia_antiga.write_bytes(para_parquet(serie.assign(group_id=23473)))
    composicao_tabela(composicoes).to_parquet(destino / f"gold/group_id={PRE}/carteira_composicao.parquet", index=False)
    return destino


@pytest.mark.parametrize("moeda", ["BRL", "USD"])
def test_dashboard_renderiza_as_cinco_perguntas(base_gold, monkeypatch, moeda):
    monkeypatch.setattr(sys, "argv", ["app.py", "--base", str(base_gold)])
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    if moeda == "USD":
        next(r for r in app.radio if r.label == "Moeda").set_value("USD").run()
    assert not app.exception, [e.value for e in app.exception]
    assert app.title[0].value == "SV: Prismatic Evolutions (PRE)"
    assert len(app.subheader) == 6
    assert not app.warning  # desafio calculado
    placar = next(m for m in app.metric if m.label == "Selado ganhou do CDI")
    assert placar.value.endswith("de 1 coleções")  # a cópia antiga do colega (fora do contrato) não entra
    assert any(sb.label == "Ver carta" for sb in app.selectbox)
    assert any("chave_raw" in c.value for c in app.code)  # rastreio até o arquivo bruto
    assert any("Abrir no TCGplayer" in m.value for m in app.markdown)
