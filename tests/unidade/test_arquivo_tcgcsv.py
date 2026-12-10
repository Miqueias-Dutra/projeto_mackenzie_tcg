"""T-07 — RF-05: histórico pelo arquivo do TCGCSV, sem rede (7z montado no teste) e sem S3 real."""

import io
import json
from datetime import date

import httpx
import py7zr
import pytest
from botocore.exceptions import ClientError

from coleta import arquivo_tcgcsv as arq
from coleta.gravador_raw import GravadorRaw
from coleta.http import ClienteHTTP, FalhaColeta

G = 23821
PRICES_PRE = json.dumps({"success": True, "errors": [], "results": [
    {"productId": 610509, "lowPrice": 1000.0, "midPrice": 1100.0, "highPrice": 1500.0, "marketPrice": 1050.0,
     "directLowPrice": None, "subTypeName": "Holofoil"}]}).encode()


def montar_7z(dia: date, conteudo: bytes = PRICES_PRE, group_id: int = G) -> bytes:
    buffer = io.BytesIO()
    with py7zr.SevenZipFile(buffer, "w") as z:
        z.writestr(conteudo, f"{dia.isoformat()}/3/{group_id}/prices")
        z.writestr(b'{"success": true, "results": []}', f"{dia.isoformat()}/1/1/prices")  # outra categoria
    return buffer.getvalue()


class S3:
    def __init__(self):
        self.objetos = {}

    def head_object(self, Bucket, Key):
        if Key not in self.objetos:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def put_object(self, Bucket, Key, Body, ContentType, IfNoneMatch=None):
        self.objetos[Key] = Body


def cliente_que_serve(arquivos: dict[str, bytes], chamadas: list):
    def handler(req):
        chamadas.append(str(req.url))
        nome = str(req.url).rsplit("/", 1)[-1]
        return httpx.Response(200, content=arquivos[nome]) if nome in arquivos else httpx.Response(404)
    return ClienteHTTP("colecao-pre/1.0", transport=httpx.MockTransport(handler), dormir=lambda s: None)


D1, D2 = date(2026, 11, 3), date(2026, 11, 4)


def test_extrai_so_o_prices_da_colecao_com_os_bytes_originais():
    assert arq.extrair_prices(montar_7z(D1), G) == PRICES_PRE


def test_colecao_ausente_no_arquivo_e_falha_e_nada_e_inventado():
    with pytest.raises(FalhaColeta, match="achei 0"):
        arq.extrair_prices(montar_7z(D1, group_id=999), G)


def test_preenche_grava_no_bruto_do_arquivo_e_anota_o_registro(tmp_path):
    import hashlib

    chamadas = []
    arquivo = montar_7z(D1)  # gerado uma vez: o .7z guarda horário, então dois arquivos diferem em bytes
    cliente = cliente_que_serve({f"prices-{D1}.ppmd.7z": arquivo}, chamadas)
    s3 = S3()
    resultado = arq.preencher(cliente, GravadorRaw(s3, "tcg", G), G, [D1],
                              cache=tmp_path / "cache", registro=tmp_path / "registro.csv")
    chave = f"raw/tcgcsv_archive/group_id={G}/data=2026-11-03/prices.json"
    assert resultado == {chave: "gravado"}
    assert s3.objetos[chave] == PRICES_PRE
    anotado = arq.ler_registro(tmp_path / "registro.csv")["2026-11-03"]
    assert anotado["bytes"] == str(len(arquivo))
    assert anotado["sha256"] == hashlib.sha256(arquivo).hexdigest()


def test_nao_baixa_de_novo_uma_data_registrada(tmp_path):
    chamadas = []
    cliente = cliente_que_serve({f"prices-{D1}.ppmd.7z": montar_7z(D1)}, chamadas)
    cache, registro = tmp_path / "cache", tmp_path / "registro.csv"
    arq.obter_arquivo(cliente, D1, cache, registro)
    arq.obter_arquivo(cliente, D1, cache, registro)  # segunda vez: vem do cache
    assert len(chamadas) == 1
    (cache / f"prices-{D1}.ppmd.7z").unlink()  # cache perdido (ex.: clone novo)
    with pytest.raises(arq.JaBaixado):
        arq.obter_arquivo(cliente, D1, cache, registro)
    assert len(chamadas) == 1


def test_pula_datas_com_coleta_propria_ou_ja_gravadas(tmp_path):
    chamadas = []
    cliente = cliente_que_serve({}, chamadas)
    s3 = S3()
    s3.objetos[f"raw/tcgplayer/group_id={G}/data=2026-11-03/prices.json"] = b"coleta propria"
    s3.objetos[f"raw/tcgcsv_archive/group_id={G}/data=2026-11-04/prices.json"] = b"ja gravado"
    resultado = arq.preencher(cliente, GravadorRaw(s3, "tcg", G), G, [D1, D2],
                              cache=tmp_path / "c", registro=tmp_path / "r.csv")
    assert resultado == {}
    assert chamadas == []


def test_datas_inclui_inicio_e_fim():
    assert arq.datas(D1, D2) == [D1, D2]


def test_corrigir_baixa_data_com_coleta_propria_mas_nunca_uma_ja_gravada_do_arquivo(tmp_path):
    s3 = S3()
    s3.objetos[f"raw/tcgplayer/group_id={G}/data=2026-11-03/prices.json"] = b"coleta com data errada"
    s3.objetos[f"raw/tcgcsv_archive/group_id={G}/data=2026-11-04/prices.json"] = b"ja gravado"
    gravador = GravadorRaw(s3, "tcg", G)
    assert arq.planejar(gravador, G, [D1, D2]) == []
    assert arq.planejar(gravador, G, [D1, D2], corrigir=True) == [D1]
