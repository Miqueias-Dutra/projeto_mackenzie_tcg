"""T-03 — RF-01, RF-03, RF-04: as fontes reais respondem no formato esperado.

Usa VCR: na primeira execução grava as respostas em tests/cassettes/; depois roda sem rede.
As requisições não levam segredo (TCGCSV e BCB são públicos).
"""

from datetime import date
from pathlib import Path

import pytest
import vcr

from coleta import fontes
from coleta.http import ClienteHTTP

pytestmark = pytest.mark.integracao

CASSETTES = Path(__file__).parent.parent / "cassettes"
gravador = vcr.VCR(cassette_library_dir=str(CASSETTES), record_mode="once",
                   decode_compressed_response=True)


@pytest.fixture
def cliente():
    c = ClienteHTTP("colecao-pre/1.0", dormir=lambda s: None)
    yield c
    c.fechar()


@gravador.use_cassette("tcgcsv_prices_23821.yaml")
def test_prices_da_pre_tem_preco_por_acabamento(cliente):
    import json

    corpo = fontes.validar_tcgcsv(cliente.get(fontes.url_prices(23821)).content, "prices")
    linhas = json.loads(corpo)["results"]
    assert linhas
    assert {"productId", "marketPrice", "subTypeName"} <= linhas[0].keys()


@gravador.use_cassette("bcb_ptax_2026-10-20.yaml")
def test_ptax_de_20_10_tem_boletim_de_fechamento(cliente):
    import json

    valor = json.loads(fontes.buscar_ptax(cliente, date(2026, 10, 20)))["value"]
    # A API publica "Fechamento PTAX"; a silver normaliza para "Fechamento" (contrato comum).
    fechamento = [b for b in valor if b["tipoBoletim"].startswith("Fechamento")]
    assert len(fechamento) == 1
    assert fechamento[0]["cotacaoVenda"] == pytest.approx(5.0140)


@gravador.use_cassette("bcb_ptax_2026-10-12_feriado.yaml")
def test_ptax_no_feriado_vem_vazia(cliente):
    import json

    assert json.loads(fontes.buscar_ptax(cliente, date(2026, 10, 12)))["value"] == []


@gravador.use_cassette("bcb_cdi_2026-10-20.yaml")
def test_cdi_na_janela_traz_a_taxa_de_20_10(cliente):
    import json

    serie = {x["data"]: x["valor"] for x in json.loads(fontes.buscar_cdi(cliente, date(2026, 10, 21)))}
    assert serie["20/10/2026"] == "0.050788"
