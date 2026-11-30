"""T-01 — RNF-03: configuração só por variáveis de ambiente."""

import pytest

from config import ConfigIncompleta, carregar

ENV_OK = {
    "S3_ENDPOINT": "http://localhost:9000",
    "S3_ACCESS_KEY": "usuario",
    "S3_SECRET_KEY": "segredo-de-teste",
    "S3_REGION": "us-east-1",
    "S3_BUCKET": "tcg",
}


def test_carrega_valores_e_padroes_da_colecao():
    cfg = carregar(ENV_OK)
    assert cfg.s3_bucket == "tcg"
    assert cfg.group_id == 23821
    assert cfg.user_agent == "colecao-pre/1.0"


def test_falta_variavel_lista_o_nome_sem_vazar_valores():
    env = {**ENV_OK, "S3_SECRET_KEY": ""}
    with pytest.raises(ConfigIncompleta) as erro:
        carregar(env)
    assert "S3_SECRET_KEY" in str(erro.value)
    assert "segredo-de-teste" not in str(erro.value)


def test_repr_nao_mostra_a_senha():
    assert "segredo-de-teste" not in repr(carregar(ENV_OK))
