"""T-09 — RF-06, RF-08: bruto → silver, com exemplos no formato real das fontes (sem rede)."""

import json
from datetime import date, datetime

import pytest

from silver import parsers

CHAVE_P = "raw/tcgplayer/group_id=23821/data=2026-11-30/products.json"
CHAVE_PR = "raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json"


def produtos(*itens):
    return json.dumps({"success": True, "errors": [], "results": list(itens)}).encode()


CARTA = {"productId": 610509, "name": "Umbreon ex - 161/131", "groupId": 23821,
         "imageUrl": "https://tcgplayer-cdn.tcgplayer.com/product/610509_200w.jpg",
         "url": "https://www.tcgplayer.com/product/610509",
         "extendedData": [{"name": "Number", "value": "161/131"},
                          {"name": "Rarity", "value": "Special Illustration Rare"}]}
SELADO = {"productId": 593355, "name": "Prismatic Evolutions Elite Trainer Box", "groupId": 23821,
          "imageUrl": "https://tcgplayer-cdn.tcgplayer.com/product/593355_200w.jpg",
          "url": "https://www.tcgplayer.com/product/593355", "extendedData": [{"name": "UPC", "value": "1"}]}
CODE = {"productId": 600001, "name": "Code Card - Prismatic Evolutions Booster Pack", "groupId": 23821,
        "imageUrl": "", "url": "https://www.tcgplayer.com/product/600001",
        "extendedData": [{"name": "Rarity", "value": "Code Card"}]}


def test_produtos_classifica_carta_selado_e_code_card():
    lote = parsers.parse_produtos(produtos(CARTA, SELADO, CODE), 23821, CHAVE_P)
    por_id = {p.product_id: p for p in lote.validos}
    assert por_id[610509].tipo_produto == "carta"
    assert por_id[610509].raridade == "Special Illustration Rare"
    assert por_id[610509].numero == "161/131"
    assert por_id[593355].tipo_produto == "selado"
    assert por_id[593355].raridade is None
    assert por_id[600001].tipo_produto == "carta"
    assert por_id[600001].raridade == "Code Card"
    assert por_id[600001].image_url is None  # string vazia vira nulo, não URL inválida
    assert lote.rejeitados == []


def precos(*linhas):
    return json.dumps({"success": True, "errors": [], "results": list(linhas)}).encode()


def linha(pid, sub, market=1.0):
    return {"productId": pid, "lowPrice": 0.5, "midPrice": 1.2, "highPrice": 9.0, "marketPrice": market,
            "directLowPrice": None, "subTypeName": sub}


def test_precos_um_registro_por_produto_e_acabamento_com_chave_raw():
    lote = parsers.parse_precos(precos(linha(1, "Normal"), linha(1, "Reverse Holofoil")), 23821,
                                date(2026, 11, 30), CHAVE_PR)
    assert [(p.product_id, p.acabamento) for p in lote.validos] == [(1, "Normal"), (1, "Reverse Holofoil")]
    assert all(p.chave_raw == CHAVE_PR and p.moeda == "USD" and p.data == date(2026, 11, 30)
               for p in lote.validos)


def test_market_price_ausente_fica_nulo():
    lote = parsers.parse_precos(precos(linha(1, "Holofoil", market=None)), 23821, date(2026, 11, 30), CHAVE_PR)
    assert lote.validos[0].market_price is None


def test_duplicata_vai_para_quarentena():
    lote = parsers.parse_precos(precos(linha(1, "Normal", 1.0), linha(1, "Normal", 2.0)), 23821,
                                date(2026, 11, 30), CHAVE_PR)
    assert len(lote.validos) == 1
    assert lote.validos[0].market_price == 1.0
    assert "duplicado" in lote.rejeitados[0].motivo


PTAX_20_10 = json.dumps({"value": [
    {"cotacaoCompra": 5.0212, "cotacaoVenda": 5.0218, "dataHoraCotacao": "2026-10-20 10:05:10.000801",
     "tipoBoletim": "Abertura"},
    {"cotacaoCompra": 5.0134, "cotacaoVenda": 5.0140, "dataHoraCotacao": "2026-10-20 13:09:36.250006",
     "tipoBoletim": "Fechamento PTAX"},
]}).encode()


def test_ptax_pega_so_o_fechamento_e_normaliza_o_nome():
    lote = parsers.parse_ptax(PTAX_20_10, "raw/bcb_ptax/group_id=23821/data=2026-10-20/cotacao.json")
    assert len(lote.validos) == 1
    c = lote.validos[0]
    assert (c.data, c.cotacao_compra, c.cotacao_venda, c.boletim) == (date(2026, 10, 20), 5.0134, 5.0140,
                                                                      "Fechamento")
    assert c.data_hora_cotacao == datetime(2026, 10, 20, 13, 9, 36, 250006)


def test_ptax_de_feriado_nao_gera_linha_nem_quarentena():
    lote = parsers.parse_ptax(b'{"value": []}', "raw/bcb_ptax/group_id=23821/data=2026-10-12/cotacao.json")
    assert lote.validos == [] and lote.rejeitados == []


def test_cdi_converte_data_e_texto_da_taxa():
    corpo = b'[{"data": "19/10/2026", "valor": "0.050788"}, {"data": "20/10/2026", "valor": "0.050788"}]'
    lote = parsers.parse_cdi(corpo, "raw/bcb_cdi/group_id=23821/data=2026-10-21/cdi.json")
    assert [(c.data, c.taxa_dia) for c in lote.validos] == [(date(2026, 10, 19), pytest.approx(0.050788)),
                                                            (date(2026, 10, 20), pytest.approx(0.050788))]


def test_colecao_vem_do_groups():
    corpo = json.dumps({"success": True, "results": [
        {"groupId": 23821, "name": "SV: Prismatic Evolutions", "abbreviation": "PRE",
         "publishedOn": "2025-01-17T00:00:00"},
        {"groupId": 1, "name": "Outra", "abbreviation": "X", "publishedOn": "2020-01-01T00:00:00"}]}).encode()
    lote = parsers.parse_colecao(corpo, 23821, "Miqueias Dutra",
                                 "raw/tcgplayer/group_id=23821/data=2026-11-30/groups.json")
    assert [(c.sigla, c.data_lancamento) for c in lote.validos] == [("PRE", date(2025, 1, 17))]
