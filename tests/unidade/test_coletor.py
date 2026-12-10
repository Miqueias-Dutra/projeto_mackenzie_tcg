"""T-05 — RF-01..RF-04, RNF-01, RNF-05, ADR-006: coleta pela data de publicação do TCGCSV, sem rede e sem S3 real."""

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

    def get_object(self, Bucket, Key):
        import io

        return {"Body": io.BytesIO(self.objetos[Key])}


TCG_OK = json.dumps({"success": True, "errors": [], "results": [{"groupId": 23821}]}).encode()
PTAX_OK = b'{"value": [{"cotacaoVenda": 5.3, "tipoBoletim": "Fechamento PTAX"}]}'
CDI_OK = b'[{"data": "27/11/2026", "valor": "0.055131"}]'
PUB_30_11 = b"2026-11-30T20:06:14+0000"
BASE = "raw/tcgplayer/group_id=23821/data=2026-11-30"


def montar(falhar_tcgcsv=False, publicacoes=None):
    chamadas = []
    publicacoes = list(publicacoes or [])

    def handler(req: httpx.Request) -> httpx.Response:
        chamadas.append(str(req.url))
        if req.url.path == "/last-updated.txt":
            return httpx.Response(200, content=publicacoes.pop(0) if publicacoes else PUB_30_11)
        if "tcgcsv" in req.url.host:
            return httpx.Response(503) if falhar_tcgcsv else httpx.Response(200, content=TCG_OK)
        if "olinda" in req.url.host:
            return httpx.Response(200, content=PTAX_OK)
        return httpx.Response(200, content=CDI_OK)

    cliente = ClienteHTTP("colecao-pre/1.0", transport=httpx.MockTransport(handler),
                          tentativas=2, dormir=lambda s: None)
    s3 = S3()
    return cliente, GravadorRaw(s3, "tcg", 23821), s3, chamadas


def test_primeira_coleta_grava_a_publicacao_com_a_data_da_fonte_e_a_prova():
    cliente, gravador, s3, chamadas = montar()
    resultado = coletar_dia(cliente, gravador, 23821)
    assert set(resultado.values()) == {GRAVADO}
    assert set(resultado) == {f"{BASE}/groups.json", f"{BASE}/products.json", f"{BASE}/prices.json",
                              f"{BASE}/last_updated.txt",
                              "raw/bcb_ptax/group_id=23821/data=2026-11-30/cotacao.json",
                              "raw/bcb_cdi/group_id=23821/data=2026-11-30/cdi.json"}
    assert s3.objetos[f"{BASE}/last_updated.txt"] == PUB_30_11
    assert len(chamadas) == 7  # last-updated antes e depois + 3 TCGCSV + PTAX + CDI (RNF-04)


def test_execucao_atrasada_no_dia_seguinte_grava_com_a_data_da_publicacao():
    """O agendador rodou em 01/12 de manhã, antes da publicação de 01/12: os dados são de 30/11 (ADR-006)."""
    cliente, gravador, s3, _ = montar()
    coletar_dia(cliente, gravador, 23821)
    assert not any("data=2026-12-01" in k for k in s3.objetos)
    assert f"{BASE}/prices.json" in s3.objetos


def test_segunda_coleta_da_mesma_publicacao_so_le_last_updated_e_nao_altera_nada():
    cliente, gravador, s3, chamadas = montar()
    coletar_dia(cliente, gravador, 23821)
    antes = dict(s3.objetos)
    chamadas.clear()
    resultado = coletar_dia(cliente, gravador, 23821)
    assert set(resultado.values()) == {JA_EXISTE}
    assert chamadas == ["https://tcgcsv.com/last-updated.txt"]
    assert s3.objetos == antes


def test_precos_ja_gravados_nao_ganham_prova_avulsa():
    """Chave de preços já ocupada (ex.: coleta antiga com data errada): não grava last_updated.txt ao lado."""
    cliente, gravador, s3, _ = montar()
    s3.objetos[f"{BASE}/prices.json"] = b"antigo"
    resultado = coletar_dia(cliente, gravador, 23821)
    assert resultado[f"{BASE}/last_updated.txt"] == JA_EXISTE
    assert f"{BASE}/last_updated.txt" not in s3.objetos
    assert s3.objetos[f"{BASE}/prices.json"] == b"antigo"


def test_fonte_publica_no_meio_da_coleta_nao_grava_nada_do_tcgcsv():
    cliente, gravador, s3, _ = montar(publicacoes=[PUB_30_11, b"2026-12-01T20:06:00+0000"])
    resultado = coletar_dia(cliente, gravador, 23821)
    assert all(v.startswith(FALHA) for k, v in resultado.items() if "/tcgplayer/" in k)
    assert not any("/tcgplayer/" in k for k in s3.objetos)


def test_falha_no_tcgcsv_nao_grava_nada_inventado_e_nao_impede_bcb():
    cliente, gravador, s3, _ = montar(falhar_tcgcsv=True)
    resultado = coletar_dia(cliente, gravador, 23821)
    tcg = {k: v for k, v in resultado.items() if "/tcgplayer/" in k}
    assert tcg and all(v.startswith(FALHA) for v in tcg.values())
    assert not any("/tcgplayer/" in k for k in s3.objetos)
    assert resultado["raw/bcb_cdi/group_id=23821/data=2026-11-30/cdi.json"] == GRAVADO


def test_last_updated_ilegivel_vira_lacuna_sem_gravar_nada():
    cliente, gravador, s3, _ = montar(publicacoes=[b"<html>erro</html>"])
    resultado = coletar_dia(cliente, gravador, 23821)
    assert all(v.startswith(FALHA) for v in resultado.values())
    assert s3.objetos == {}


def test_dia_passado_nao_consulta_tcgcsv_e_so_coleta_bcb():
    """RF-01: o TCGCSV só entrega a publicação atual; gravá-la com data passada seria dado inventado."""
    cliente, gravador, s3, chamadas = montar()
    resultado = coletar_dia(cliente, gravador, 23821, date(2026, 11, 3))
    assert not any("tcgcsv" in url for url in chamadas)
    assert not any("/tcgplayer/" in k for k in s3.objetos)
    assert set(resultado) == {"raw/bcb_ptax/group_id=23821/data=2026-11-03/cotacao.json",
                              "raw/bcb_cdi/group_id=23821/data=2026-11-03/cdi.json"}


def _so_ptax(corpo):
    chamadas = []

    def handler(req):
        chamadas.append(str(req.url))
        return httpx.Response(200, content=corpo) if "olinda" in req.url.host else httpx.Response(200, content=CDI_OK)

    cliente = ClienteHTTP("colecao-pre/1.0", transport=httpx.MockTransport(handler), dormir=lambda s: None)
    s3 = S3()
    return cliente, GravadorRaw(s3, "tcg", 23821), s3


PTAX_SEM_FECHAMENTO = b'{"value": [{"cotacaoVenda": 5.3, "tipoBoletim": "Abertura"}]}'
PTAX_VAZIA = b'{"value": []}'
K_PTAX = "raw/bcb_ptax/group_id=23821/data=2026-12-08"


def test_ptax_do_proprio_dia_sem_fechamento_nao_e_gravada():
    for corpo in (PTAX_VAZIA, PTAX_SEM_FECHAMENTO):
        cliente, gravador, s3 = _so_ptax(corpo)
        resultado = coletar_dia(cliente, gravador, 23821, date(2026, 12, 8), hoje_brasilia=date(2026, 12, 8))
        assert resultado[f"{K_PTAX}/cotacao.json"] == "pendente"
        assert not any("bcb_ptax" in k for k in s3.objetos)


def test_dia_encerrado_sem_boletim_e_gravado_como_resposta_vazia():
    cliente, gravador, s3 = _so_ptax(PTAX_VAZIA)  # sábado ou feriado
    coletar_dia(cliente, gravador, 23821, date(2026, 12, 5), hoje_brasilia=date(2026, 12, 8))
    assert s3.objetos["raw/bcb_ptax/group_id=23821/data=2026-12-05/cotacao.json"] == PTAX_VAZIA


def test_cotacao_gravada_sem_fechamento_e_completada_em_arquivo_ao_lado():
    cliente, gravador, s3 = _so_ptax(PTAX_OK)
    s3.objetos[f"{K_PTAX}/cotacao.json"] = PTAX_VAZIA  # consultada antes das 13h (ADR-006)
    resultado = coletar_dia(cliente, gravador, 23821, date(2026, 12, 8), hoje_brasilia=date(2026, 12, 10))
    assert resultado[f"{K_PTAX}/cotacao_fechamento.json"] == GRAVADO
    assert s3.objetos[f"{K_PTAX}/cotacao.json"] == PTAX_VAZIA  # o original não é tocado
    assert s3.objetos[f"{K_PTAX}/cotacao_fechamento.json"] == PTAX_OK
    segunda = coletar_dia(cliente, gravador, 23821, date(2026, 12, 8), hoje_brasilia=date(2026, 12, 10))
    assert {v for k, v in segunda.items() if "bcb_ptax" in k} == {JA_EXISTE}
