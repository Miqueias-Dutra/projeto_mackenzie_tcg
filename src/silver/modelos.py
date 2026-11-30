"""Modelos Pydantic das 5 tabelas do contrato comum da silver (T-08, RF-06, RF-07).

Os nomes dos campos são exatamente os do contrato da turma. Um registro que falha aqui vai para a quarentena.
Nulo é permitido nos preços (RF-08): preço ausente fica None, nunca 0.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_PRECO = Field(default=None, ge=0, le=1_000_000)


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)


class Colecao(_Base):
    group_id: int = Field(gt=0)
    nome: str = Field(min_length=1)
    sigla: str = Field(min_length=1)
    data_lancamento: date
    responsavel: str = Field(min_length=1)


class Produto(_Base):
    product_id: int = Field(gt=0)
    group_id: int = Field(gt=0)
    nome: str = Field(min_length=1)
    tipo_produto: Literal["carta", "selado"]
    raridade: str | None = None
    numero: str | None = None
    image_url: str | None = None
    url: str | None = None

    @field_validator("image_url", "url")
    @classmethod
    def _http(cls, valor: str | None) -> str | None:
        if valor is not None and not valor.startswith(("http://", "https://")):
            raise ValueError("URL precisa começar com http(s)://")
        return valor


class PrecoDiario(_Base):
    data: date
    product_id: int = Field(gt=0)
    group_id: int = Field(gt=0)
    acabamento: str = Field(min_length=1)
    market_price: float | None = _PRECO
    low_price: float | None = _PRECO
    mid_price: float | None = _PRECO
    high_price: float | None = _PRECO
    moeda: Literal["USD"]
    fonte: Literal["tcgcsv", "tcgcsv_archive"]
    chave_raw: str = Field(pattern=r"^raw/")


class CambioDiario(_Base):
    data: date
    cotacao_compra: float = Field(gt=1, lt=20)   # faixa de plausibilidade do USD/BRL
    cotacao_venda: float = Field(gt=1, lt=20)
    data_hora_cotacao: datetime
    boletim: Literal["Fechamento"]
    chave_raw: str = Field(pattern=r"^raw/")

    @field_validator("cotacao_venda")
    @classmethod
    def _venda_maior_ou_igual(cls, venda: float, info) -> float:
        compra = info.data.get("cotacao_compra")
        if compra is not None and venda < compra:
            raise ValueError("cotação de venda menor que a de compra")
        return venda


class CdiDiario(_Base):
    data: date
    taxa_dia: float = Field(ge=0, lt=1)  # % ao dia, como publicada (ex.: 0.050788)
    chave_raw: str = Field(pattern=r"^raw/")


TABELAS: dict[str, type[_Base]] = {
    "colecao": Colecao,
    "produto": Produto,
    "preco_diario": PrecoDiario,
    "cambio_diario": CambioDiario,
    "cdi_diario": CdiDiario,
}
