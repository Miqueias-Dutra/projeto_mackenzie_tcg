"""Chave do bruto e gravação sem sobrescrita (T-04, RF-02, RNF-01, RNF-07, ADR-001)."""

from __future__ import annotations

import logging
import re
from datetime import date

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import ClientError

from config import Config

log = logging.getLogger(__name__)

FONTES = frozenset({"tcgplayer", "bcb_ptax", "bcb_cdi", "tcgcsv_archive"})
_PADRAO_CHAVE = re.compile(r"^raw/(?P<fonte>[a-z_]+)/group_id=(?P<gid>\d+)/data=\d{4}-\d{2}-\d{2}/[\w.-]+$")


class SobrescritaRecusada(RuntimeError):
    """A chave já existe no bruto; o bruto é imutável."""


class ChaveInvalida(ValueError):
    """Chave fora do padrão ou de outra coleção."""


def chave_raw(fonte: str, group_id: int, dia: date, nome: str) -> str:
    if fonte not in FONTES:
        raise ChaveInvalida(f"fonte desconhecida: {fonte}")
    return f"raw/{fonte}/group_id={group_id}/data={dia.isoformat()}/{nome}"


def cliente_s3(cfg: Config):
    return boto3.client(
        "s3",
        endpoint_url=cfg.s3_endpoint,
        aws_access_key_id=cfg.s3_access_key,
        aws_secret_access_key=cfg.s3_secret_key,
        region_name=cfg.s3_region,
        config=BotoConfig(
            s3={"addressing_style": "path"},
            retries={"max_attempts": 5, "mode": "standard"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


class GravadorRaw:
    def __init__(self, s3, bucket: str, group_id: int) -> None:
        self.s3 = s3
        self.bucket = bucket
        self.group_id = group_id

    def _validar(self, chave: str) -> None:
        m = _PADRAO_CHAVE.match(chave)
        if not m or m["fonte"] not in FONTES:
            raise ChaveInvalida(f"chave fora do padrão do bruto: {chave}")
        if int(m["gid"]) != self.group_id:
            raise ChaveInvalida(f"chave de outra coleção ({m['gid']}); só escrevo em group_id={self.group_id}")

    def existe(self, chave: str) -> bool:
        try:
            self.s3.head_object(Bucket=self.bucket, Key=chave)
            return True
        except ClientError as erro:
            if erro.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise

    def ler(self, chave: str) -> bytes:
        return self.s3.get_object(Bucket=self.bucket, Key=chave)["Body"].read()

    def gravar(self, chave: str, corpo: bytes, content_type: str | None = None) -> None:
        """Grava os bytes sem alteração. Recusa se a chave já existir (verificação + If-None-Match)."""
        self._validar(chave)
        content_type = content_type or ("text/plain" if chave.endswith(".txt") else "application/json")
        if self.existe(chave):
            raise SobrescritaRecusada(chave)
        try:
            self.s3.put_object(Bucket=self.bucket, Key=chave, Body=corpo,
                               ContentType=content_type, IfNoneMatch="*")
        except ClientError as erro:
            if erro.response.get("Error", {}).get("Code") in {"PreconditionFailed", "412"}:
                raise SobrescritaRecusada(chave) from erro
            raise
        log.info("gravado %s (%d bytes)", chave, len(corpo))
