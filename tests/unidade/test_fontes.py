"""T-03 — RF-01, RF-03, RF-04: endereços e validação das fontes, sem rede."""

from datetime import date

import pytest

from coleta import fontes
from coleta.http import FalhaColeta


def test_urls_do_tcgcsv_seguem_categoria_colecao_produto():
    assert fontes.url_groups() == "https://tcgcsv.com/tcgplayer/3/groups"
    assert fontes.url_products(23821) == "https://tcgcsv.com/tcgplayer/3/23821/products"
    assert fontes.url_prices(23821) == "https://tcgcsv.com/tcgplayer/3/23821/prices"


def test_url_ptax_usa_mes_dia_ano():
    url = fontes.url_ptax(date(2026, 10, 9))
    assert "@dataCotacao='10-09-2026'" in url
    assert "@moeda='USD'" in url


def test_url_cdi_usa_dia_mes_ano_e_janela_de_10_dias():
    url = fontes.url_cdi(date(2026, 11, 30))
    assert "dataInicial=20/11/2026" in url
    assert "dataFinal=30/11/2026" in url


def test_tcgcsv_sem_success_e_recusado():
    with pytest.raises(FalhaColeta):
        fontes.validar_tcgcsv(b'{"success": false, "errors": ["x"], "results": []}', "prices")


def test_tcgcsv_valido_volta_os_mesmos_bytes():
    corpo = b'{"success": true, "errors": [], "results": [{"productId": 1}]}'
    assert fontes.validar_tcgcsv(corpo, "prices") is corpo


def test_ptax_vazia_em_feriado_e_valida():
    corpo = b'{"@odata.context": "x", "value": []}'
    assert fontes.validar_ptax(corpo) is corpo


def test_html_no_lugar_de_json_e_recusado():
    with pytest.raises(FalhaColeta, match="não é JSON"):
        fontes.validar_ptax(b"<html>erro</html>")


def test_cdi_precisa_de_data_e_valor():
    assert fontes.validar_cdi(b'[{"data": "20/10/2026", "valor": "0.050788"}]')
    with pytest.raises(FalhaColeta):
        fontes.validar_cdi(b'{"erro": "x"}')


def test_data_publicacao_le_o_last_updated_em_utc():
    assert fontes.data_publicacao(b"2026-12-10T20:05:21+0000\n") == date(2026, 12, 10)
    assert fontes.data_publicacao(b"2026-12-10T23:30:00-0300") == date(2026, 12, 11)  # convertido para UTC
    with pytest.raises(FalhaColeta):
        fontes.data_publicacao(b"ontem")
