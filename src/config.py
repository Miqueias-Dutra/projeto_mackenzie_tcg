"""Configuração lida de variáveis de ambiente (T-01, RNF-03).

Nenhum segredo fica no código: as credenciais vêm do `.env` local ou dos secrets do GitHub Actions.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

OBRIGATORIAS = ("S3_ENDPOINT", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_REGION", "S3_BUCKET")


class ConfigIncompleta(RuntimeError):
    """Falta alguma variável obrigatória."""


@dataclass(frozen=True)
class Config:
    s3_endpoint: str
    s3_access_key: str
    s3_secret_key: str = field(repr=False)
    s3_region: str
    s3_bucket: str
    group_id: int = 23821
    user_agent: str = "colecao-pre/1.0"
    responsavel: str = "Miqueias Dutra"


def carregar(env: Mapping[str, str] | None = None, usar_dotenv: bool = True) -> Config:
    """Monta a Config a partir do ambiente. Lança ConfigIncompleta com os NOMES que faltam (nunca valores)."""
    if env is None:
        if usar_dotenv:
            from dotenv import load_dotenv

            load_dotenv()
        env = os.environ
    faltando = [nome for nome in OBRIGATORIAS if not env.get(nome, "").strip()]
    if faltando:
        raise ConfigIncompleta(f"variáveis ausentes: {', '.join(faltando)}")
    return Config(
        s3_endpoint=env["S3_ENDPOINT"].strip(),
        s3_access_key=env["S3_ACCESS_KEY"].strip(),
        s3_secret_key=env["S3_SECRET_KEY"].strip(),
        s3_region=env["S3_REGION"].strip(),
        s3_bucket=env["S3_BUCKET"].strip(),
        group_id=int(env.get("GROUP_ID", "23821")),
        user_agent=env.get("USER_AGENT", "colecao-pre/1.0").strip(),
        responsavel=env.get("RESPONSAVEL", "Miqueias Dutra").strip(),
    )
