"""T-05 — RF-01..RF-04, RNF-01, RNF-05: orquestração da coleta do dia, sem rede e sem S3 real."""

import json
from datetime import date

import httpx
from botocore.exceptions import ClientError

from coleta.coletor import FALHA, GRAVADO, JA_EXISTE, coletar_dia
from coleta.gravador_raw import GravadorRaw
from coleta.http import ClienteHTTP


class S3:
    """Dublê mínimo do S3 em memória."""

    def __init__(self):
        self.objetos = {}

    def head_object(self, Bucket, Key):
        if Key not in self.objetos:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def put_object(self, Bucket, Key, Body, ContentType, IfNoneMatch=None):
        self.objetos[Key] = Body


TCG_OK = json.dumps({"success": True, "errors": [], "results": [{"groupId": 23821}]}).encode()
PTAX_OK = b'{"value": [{"cotacaoVenda": 5.3, "tipoBoletim": "Fechamento PTAX"}]}'
CDI_OK = b'[{"data": "27/11/2026", "valor": "0.055131"}]'


def montar(falhar_tcgcsv=False):
    chamadas = []

    def handler(req: httpx.Request) -> httpx.Response:
        chamadas.append(str(req.url))
        if "tcgcsv" in req.url.host:
            return httpx.Response(503) if falhar_tcgcsv else httpx.Response(200, content=TCG_OK)
        if "olinda" in req.url.host:
            return httpx.Response(200, content=PTAX_OK)
        return httpx.Response(200, content=CDI_OK)

    cliente = ClienteHTTP("colecao-pre/1.0", transport=httpx.MockTransport(handler),
                          tentativas=2, dormir=lambda s: None)
    s3 = S3()
    return cliente, GravadorRaw(s3, "tcg", 23821), s3, chamadas


DIA = date(2026, 11, 30)


def test_primeira_coleta_grava_as_cinco_chaves_com_os_bytes_originais():
    cliente, gravador, s3, chamadas = montar()
    resultado = coletar_dia(cliente, gravador, 23821, DIA, hoje=DIA)
    assert set(resultado.values()) == {GRAVADO}
    assert len(resultado) == 5
    assert s3.objetos["raw/bcb_ptax/group_id=23821/data=2026-11-30/cotacao.json"] == PTAX_OK
    assert len(chamadas) == 5  # 3 TCGCSV + PTAX + CDI (RNF-04)


def test_segunda_coleta_no_mesmo_dia_nao_chama_fontes_nem_altera_nada():
    cliente, gravador, s3, chamadas = montar()
    coletar_dia(cliente, gravador, 23821, DIA, hoje=DIA)
    antes = dict(s3.objetos)
    chamadas.clear()
    resultado = coletar_dia(cliente, gravador, 23821, DIA, hoje=DIA)
    assert set(resultado.values()) == {JA_EXISTE}
    assert chamadas == []
    assert s3.objetos == antes


def test_completa_so_o_que_falta_quando_parte_do_dia_ja_existe():
    cliente, gravador, s3, _ = montar()
    s3.objetos["raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json"] = b"manual"
    resultado = coletar_dia(cliente, gravador, 23821, DIA, hoje=DIA)
    assert resultado["raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json"] == JA_EXISTE
    assert resultado["raw/tcgplayer/group_id=23821/data=2026-11-30/products.json"] == GRAVADO
    assert s3.objetos["raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json"] == b"manual"


def test_falha_no_tcgcsv_nao_grava_nada_inventado_e_nao_impede_bcb():
    cliente, gravador, s3, _ = montar(falhar_tcgcsv=True)
    resultado = coletar_dia(cliente, gravador, 23821, DIA, hoje=DIA)
    tcg = {k: v for k, v in resultado.items() if "/tcgplayer/" in k}
    assert all(v.startswith(FALHA) for v in tcg.values())
    assert not any("/tcgplayer/" in k for k in s3.objetos)
    assert resultado["raw/bcb_cdi/group_id=23821/data=2026-11-30/cdi.json"] == GRAVADO


def test_dia_passado_nao_consulta_tcgcsv_e_so_coleta_bcb():
    """RF-01: o TCGCSV só entrega o preço de hoje; gravá-lo com data passada seria dado inventado."""
    cliente, gravador, s3, chamadas = montar()
    resultado = coletar_dia(cliente, gravador, 23821, date(2026, 11, 3), hoje=DIA)
    assert not any("tcgcsv" in url for url in chamadas)
    assert not any("/tcgplayer/" in k for k in s3.objetos)
    assert set(resultado) == {"raw/bcb_ptax/group_id=23821/data=2026-11-03/cotacao.json",
                              "raw/bcb_cdi/group_id=23821/data=2026-11-03/cdi.json"}
