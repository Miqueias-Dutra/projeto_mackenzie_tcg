"""T-04 — RF-02, RNF-01: recusa de sobrescrita contra um MinIO real em contêiner (Testcontainers).

Precisa de Docker (rode no GitHub Codespaces). Sem Docker, o teste é pulado com o motivo.
"""

from datetime import date

import pytest

from coleta.gravador_raw import GravadorRaw, SobrescritaRecusada, chave_raw

pytestmark = pytest.mark.integracao

IMAGEM_MINIO = "ghcr.io/coollabsio/minio:RELEASE.2025-10-15T17-29-55Z"


def _docker_disponivel() -> bool:
    try:
        import docker

        docker.from_env().ping()
        return True
    except Exception:  # noqa: BLE001 — qualquer falha ao falar com o Docker significa "indisponível"
        return False


@pytest.fixture(scope="module")
def s3_minio():
    if not _docker_disponivel():
        pytest.skip("Docker indisponível: rode no Codespaces")
    import boto3
    from botocore.config import Config as BotoConfig
    from testcontainers.minio import MinioContainer

    # A imagem padrão (minio/minio) saiu do Docker Hub; usamos a mesma imagem fixada da Aula 01 (coolLabs).
    with MinioContainer(image=IMAGEM_MINIO) as minio:
        cfg = minio.get_config()
        s3 = boto3.client(
            "s3",
            endpoint_url=f"http://{cfg['endpoint']}",
            aws_access_key_id=cfg["access_key"],
            aws_secret_access_key=cfg["secret_key"],
            region_name="us-east-1",
            config=BotoConfig(s3={"addressing_style": "path"}),
        )
        s3.create_bucket(Bucket="tcg")
        yield s3


def test_recusa_sobrescrita(s3_minio):
    gravador = GravadorRaw(s3_minio, "tcg", 23821)
    chave = chave_raw("tcgplayer", 23821, date(2026, 11, 30), "prices.json")
    gravador.gravar(chave, b'{"success":true,"results":[]}')
    etag_antes = s3_minio.head_object(Bucket="tcg", Key=chave)["ETag"]

    with pytest.raises(SobrescritaRecusada):
        gravador.gravar(chave, b'{"success":true,"results":[{"alterado":1}]}')

    assert s3_minio.head_object(Bucket="tcg", Key=chave)["ETag"] == etag_antes
    assert s3_minio.get_object(Bucket="tcg", Key=chave)["Body"].read() == b'{"success":true,"results":[]}'


def test_put_condicional_do_servidor_recusa_mesmo_sem_head(s3_minio):
    """Segunda barreira: o próprio servidor recusa If-None-Match quando a chave existe."""
    gravador = GravadorRaw(s3_minio, "tcg", 23821)
    chave = chave_raw("bcb_ptax", 23821, date(2026, 11, 30), "cotacao.json")
    gravador.gravar(chave, b'{"value":[]}')
    gravador.existe = lambda c: False
    with pytest.raises(SobrescritaRecusada):
        gravador.gravar(chave, b'{"value":[1]}')
