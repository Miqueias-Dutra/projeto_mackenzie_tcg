"""T-04 — RF-02, RNF-01, RNF-07: chave do bruto e recusa de sobrescrita, com dublê do S3 (sem rede)."""

from datetime import date

import pytest
from botocore.exceptions import ClientError

from coleta.gravador_raw import ChaveInvalida, GravadorRaw, SobrescritaRecusada, chave_raw


class S3Falso:
    """Dublê mínimo do S3: guarda objetos num dicionário e respeita If-None-Match."""

    def __init__(self):
        self.objetos: dict[str, bytes] = {}
        self.puts = 0

    def head_object(self, Bucket, Key):
        if Key not in self.objetos:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {}

    def put_object(self, Bucket, Key, Body, ContentType, IfNoneMatch=None):
        self.puts += 1
        if IfNoneMatch == "*" and Key in self.objetos:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.objetos[Key] = Body


CHAVE = "raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json"


def test_chave_segue_colecao_e_data():
    assert chave_raw("tcgplayer", 23821, date(2026, 11, 30), "prices.json") == CHAVE
    assert chave_raw("bcb_ptax", 23821, date(2026, 11, 30), "cotacao.json") == \
        "raw/bcb_ptax/group_id=23821/data=2026-11-30/cotacao.json"


def test_grava_os_bytes_sem_alteracao():
    s3 = S3Falso()
    corpo = '{"success":true,"results":[{"nome":"Eevee ★"}]}'.encode()
    GravadorRaw(s3, "tcg", 23821).gravar(CHAVE, corpo)
    assert s3.objetos[CHAVE] == corpo


def test_segunda_gravacao_na_mesma_chave_e_recusada_e_nao_altera_o_objeto():
    s3 = S3Falso()
    gravador = GravadorRaw(s3, "tcg", 23821)
    gravador.gravar(CHAVE, b"original")
    with pytest.raises(SobrescritaRecusada):
        gravador.gravar(CHAVE, b"outro conteudo")
    assert s3.objetos[CHAVE] == b"original"
    assert s3.puts == 1


def test_corrida_entre_head_e_put_tambem_e_recusada():
    s3 = S3Falso()
    gravador = GravadorRaw(s3, "tcg", 23821)
    gravador.existe = lambda chave: False  # simula outro processo gravando entre HEAD e PUT
    s3.objetos[CHAVE] = b"original"
    with pytest.raises(SobrescritaRecusada):
        gravador.gravar(CHAVE, b"novo")
    assert s3.objetos[CHAVE] == b"original"


@pytest.mark.parametrize("chave", [
    "raw/tcgplayer/group_id=24269/data=2026-11-30/prices.json",  # outra coleção
    "silver/preco_diario/group_id=23821/data=2026-11-30/preco.parquet",  # fora do raw
    "raw/desconhecida/group_id=23821/data=2026-11-30/x.json",  # fonte desconhecida
])
def test_recusa_chave_de_outra_colecao_ou_fora_do_padrao(chave):
    s3 = S3Falso()
    with pytest.raises(ChaveInvalida):
        GravadorRaw(s3, "tcg", 23821).gravar(chave, b"x")
    assert s3.objetos == {}
