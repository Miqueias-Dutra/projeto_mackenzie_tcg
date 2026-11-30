"""T-08 — RF-06, RF-07, RF-08: modelos do contrato aceitam o válido e recusam o inválido."""

from datetime import date, datetime

import pytest
from pydantic import ValidationError

from silver.modelos import CambioDiario, CdiDiario, Colecao, PrecoDiario, Produto

PRECO_OK = {"data": date(2026, 11, 30), "product_id": 593294, "group_id": 23821, "acabamento": "Normal",
                "market_price": 13.18, "low_price": 12.4, "mid_price": 14.98, "high_price": 124.09, "moeda": "USD",
                "fonte": "tcgcsv", "chave_raw": "raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json"}


def test_preco_valido():
    assert PrecoDiario(**PRECO_OK).market_price == 13.18


def test_preco_ausente_fica_nulo_e_nao_zero():
    preco = PrecoDiario(**{**PRECO_OK, "market_price": None})
    assert preco.market_price is None


@pytest.mark.parametrize("campo,valor", [
    ("market_price", -1.0),        # preço negativo
    ("market_price", "abc"),       # texto no lugar de número
    ("moeda", "BRL"),              # a fonte publica em dólar
    ("acabamento", "  "),          # vazio depois do strip
    ("product_id", 0),
])
def test_preco_invalido_e_recusado(campo, valor):
    with pytest.raises(ValidationError):
        PrecoDiario(**{**PRECO_OK, campo: valor})


def test_campo_extra_e_recusado_para_nao_vazar_coluna_fora_do_contrato():
    with pytest.raises(ValidationError):
        PrecoDiario(**{**PRECO_OK, "preco_brl": 70.0})


def test_produto_so_aceita_carta_ou_selado():
    base = {"product_id": 1, "group_id": 23821, "nome": "X", "raridade": None, "numero": None,
                "image_url": "https://img/x.jpg", "url": "https://www.tcgplayer.com/product/1"}
    assert Produto(**base, tipo_produto="selado").tipo_produto == "selado"
    with pytest.raises(ValidationError):
        Produto(**base, tipo_produto="booster")


def test_cambio_exige_boletim_fechamento_e_venda_maior_que_compra():
    base = {"data": date(2026, 10, 20), "data_hora_cotacao": datetime(2026, 10, 20, 13, 9, 36),
                "chave_raw": "raw/bcb_ptax/group_id=23821/data=2026-10-20/cotacao.json"}
    assert CambioDiario(**base, cotacao_compra=5.0134, cotacao_venda=5.0140, boletim="Fechamento")
    with pytest.raises(ValidationError):
        CambioDiario(**base, cotacao_compra=5.0134, cotacao_venda=5.0140, boletim="Abertura")
    with pytest.raises(ValidationError):
        CambioDiario(**base, cotacao_compra=5.02, cotacao_venda=5.01, boletim="Fechamento")


def test_cdi_em_percentual_ao_dia():
    chave = "raw/bcb_cdi/group_id=23821/data=2026-10-21/cdi.json"
    assert CdiDiario(data=date(2026, 10, 20), taxa_dia=0.050788, chave_raw=chave)
    with pytest.raises(ValidationError):
        CdiDiario(data=date(2026, 10, 20), taxa_dia=5.0788, chave_raw=chave)  # escala errada


def test_colecao_valida():
    assert Colecao(group_id=23821, nome="SV: Prismatic Evolutions", sigla="PRE",
                   data_lancamento=date(2025, 1, 17), responsavel="Miqueias Dutra").sigla == "PRE"
