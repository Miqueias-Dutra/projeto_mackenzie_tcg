"""Contrato comum da silver: caminhos, esquemas Arrow e tipos esperados no DuckDB (T-11, RF-06).

As colunas mínimas, nomes e tipos são os da página de direcionamentos do projeto. Não mudar sem a turma.
"""

from __future__ import annotations

from datetime import date

import pyarrow as pa

# coluna -> (tipo Arrow, tipo esperado no DESCRIBE do DuckDB)
_I, _S, _D, _F, _T = (pa.int32(), "INTEGER"), (pa.string(), "VARCHAR"), (pa.date32(), "DATE"), \
    (pa.float64(), "DOUBLE"), (pa.timestamp("us"), "TIMESTAMP")

COLUNAS: dict[str, dict[str, tuple[pa.DataType, str]]] = {
    "colecao": {"group_id": _I, "nome": _S, "sigla": _S, "data_lancamento": _D, "responsavel": _S},
    "produto": {"product_id": _I, "group_id": _I, "nome": _S, "tipo_produto": _S, "raridade": _S,
                "numero": _S, "image_url": _S, "url": _S},
    "preco_diario": {"data": _D, "product_id": _I, "group_id": _I, "acabamento": _S, "market_price": _F,
                     "low_price": _F, "mid_price": _F, "high_price": _F, "moeda": _S, "fonte": _S,
                     "chave_raw": _S},
    "cambio_diario": {"data": _D, "cotacao_compra": _F, "cotacao_venda": _F, "data_hora_cotacao": _T,
                      "boletim": _S, "chave_raw": _S},
    "cdi_diario": {"data": _D, "taxa_dia": _F, "chave_raw": _S},
}


def esquema(tabela: str) -> pa.Schema:
    return pa.schema([(nome, tipo) for nome, (tipo, _) in COLUNAS[tabela].items()])


def tipos_duckdb(tabela: str) -> dict[str, str]:
    return {nome: tipo for nome, (_, tipo) in COLUNAS[tabela].items()}


def caminho(tabela: str, group_id: int, dia: date | None = None) -> str:
    if tabela == "preco_diario":
        if dia is None:
            raise ValueError("preco_diario é particionada por data")
        return f"silver/preco_diario/group_id={group_id}/data={dia.isoformat()}/preco.parquet"
    arquivo = {"colecao": "colecao", "produto": "produto", "cambio_diario": "cambio", "cdi_diario": "cdi"}[tabela]
    return f"silver/{tabela}/group_id={group_id}/{arquivo}.parquet"


def caminho_quarentena(group_id: int) -> str:
    """Dentro da árvore da silver, como a quarentena dos colegas (nunca uma pasta nova na raiz do bucket)."""
    return f"silver/quarentena/group_id={group_id}/quarentena.parquet"


QUARENTENA = pa.schema([("tabela", pa.string()), ("motivo", pa.string()), ("chave_raw", pa.string()),
                        ("conteudo", pa.string())])
