"""T-18 — RF-12..RF-17: o dashboard renderiza as cinco perguntas sem erro, em BRL e em USD (sem rede)."""

import sys
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest
from streamlit.testing.v1 import AppTest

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
    return destino


@pytest.mark.parametrize("moeda", ["BRL", "USD"])
def test_dashboard_renderiza_as_cinco_perguntas(base_gold, monkeypatch, moeda):
    monkeypatch.setattr(sys, "argv", ["app.py", "--base", str(base_gold)])
    app = AppTest.from_file(str(APP), default_timeout=120).run()
    if moeda == "USD":
        app.radio[0].set_value("USD").run()
    assert not app.exception, [e.value for e in app.exception]
    assert app.title[0].value == "SV: Prismatic Evolutions (PRE)"
    assert len(app.subheader) == 5
    assert app.selectbox[0].label == "Ver carta"
    assert any("Abrir no TCGplayer" in m.value for m in app.markdown)
