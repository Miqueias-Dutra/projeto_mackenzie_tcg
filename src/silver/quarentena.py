"""Validação em lote com quarentena (T-10, RF-07).

Cada registro passa pelo modelo Pydantic da tabela. O que falha vai para a quarentena com o motivo e a
origem (chave do bruto e posição), e não entra na silver. Nada é corrigido nem inventado aqui.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError


@dataclass
class Rejeitado:
    tabela: str
    motivo: str
    chave_raw: str | None
    posicao: int | None
    registro: dict[str, Any]

    def como_json(self) -> str:
        return json.dumps(self.__dict__, ensure_ascii=False, default=str)


@dataclass
class Lote:
    validos: list[BaseModel] = field(default_factory=list)
    rejeitados: list[Rejeitado] = field(default_factory=list)

    def juntar(self, outro: Lote) -> Lote:
        self.validos.extend(outro.validos)
        self.rejeitados.extend(outro.rejeitados)
        return self


def _motivo(erro: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or '-'}: {e['msg']}" for e in erro.errors())


def validar(tabela: str, modelo: type[BaseModel], registros: Iterable[dict[str, Any]],
            chave_raw: str | None = None) -> Lote:
    lote = Lote()
    for posicao, registro in enumerate(registros):
        try:
            lote.validos.append(modelo(**registro))
        except ValidationError as erro:
            lote.rejeitados.append(Rejeitado(tabela, _motivo(erro), chave_raw, posicao, registro))
    return lote


def rejeitar(lote: Lote, tabela: str, motivo: str, registro: dict[str, Any],
             chave_raw: str | None = None, posicao: int | None = None) -> None:
    """Quarentena por regra de negócio (ex.: duplicata), além das falhas de tipo."""
    lote.rejeitados.append(Rejeitado(tabela, motivo, chave_raw, posicao, registro))
