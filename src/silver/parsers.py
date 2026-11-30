"""Bruto → registros da silver (T-09, RF-06, RF-08).

Cada parser recebe os bytes originais do bruto e a chave de onde vieram, monta os dicionários no formato
do contrato e valida com o modelo (quarentena para o que falhar). Nenhum valor é inventado:
preço ausente fica nulo; dia sem boletim de fechamento simplesmente não gera linha de câmbio.
"""

from __future__ import annotations

import json
from datetime import date, datetime

from silver.modelos import CambioDiario, CdiDiario, Colecao, PrecoDiario, Produto
from silver.quarentena import Lote, rejeitar, validar

RARIDADE_CODE_CARD = "Code Card"


def _extended(produto: dict) -> dict[str, str]:
    return {d.get("name"): d.get("value") for d in produto.get("extendedData") or []}


def tipo_produto(produto: dict) -> str:
    """Carta: tem número de carta, ou é Code Card (carta digital). Selado: o resto (ETB, bundle, tin, blister...)."""
    ext = _extended(produto)
    if ext.get("Number") or ext.get("Rarity") == RARIDADE_CODE_CARD:
        return "carta"
    return "selado"


def parse_colecao(corpo: bytes, group_id: int, responsavel: str, chave_raw: str) -> Lote:
    grupos = [g for g in json.loads(corpo)["results"] if g.get("groupId") == group_id]
    registros = [{
        "group_id": g["groupId"],
        "nome": g.get("name"),
        "sigla": g.get("abbreviation"),
        "data_lancamento": (g.get("publishedOn") or "")[:10] or None,
        "responsavel": responsavel,
    } for g in grupos]
    return validar("colecao", Colecao, registros, chave_raw)


def parse_produtos(corpo: bytes, group_id: int, chave_raw: str) -> Lote:
    registros = []
    for p in json.loads(corpo)["results"]:
        ext = _extended(p)
        tipo = tipo_produto(p)
        registros.append({
            "product_id": p.get("productId"),
            "group_id": p.get("groupId", group_id),
            "nome": p.get("name"),
            "tipo_produto": tipo,
            "raridade": ext.get("Rarity") if tipo == "carta" else None,
            "numero": ext.get("Number") if tipo == "carta" else None,
            "image_url": p.get("imageUrl") or None,
            "url": p.get("url") or None,
        })
    return validar("produto", Produto, registros, chave_raw)


def parse_precos(corpo: bytes, group_id: int, dia: date, chave_raw: str, fonte: str = "tcgcsv") -> Lote:
    """Um registro por produto e acabamento no dia. Duplicata do mesmo (produto, acabamento) vai para a quarentena."""
    registros = [{
        "data": dia,
        "product_id": r.get("productId"),
        "group_id": group_id,
        "acabamento": r.get("subTypeName"),
        "market_price": r.get("marketPrice"),
        "low_price": r.get("lowPrice"),
        "mid_price": r.get("midPrice"),
        "high_price": r.get("highPrice"),
        "moeda": "USD",
        "fonte": fonte,
        "chave_raw": chave_raw,
    } for r in json.loads(corpo)["results"]]
    lote = validar("preco_diario", PrecoDiario, registros, chave_raw)
    vistos: set[tuple[int, str]] = set()
    unicos = []
    for preco in lote.validos:
        chave = (preco.product_id, preco.acabamento)
        if chave in vistos:
            rejeitar(lote, "preco_diario", "duplicado: mesmo produto e acabamento no dia",
                     preco.model_dump(mode="json"), chave_raw)
            continue
        vistos.add(chave)
        unicos.append(preco)
    lote.validos = unicos
    return lote


def parse_ptax(corpo: bytes, chave_raw: str) -> Lote:
    """Só o boletim de fechamento. A API o chama de 'Fechamento PTAX'; o contrato pede 'Fechamento'."""
    fechamentos = [b for b in json.loads(corpo).get("value", [])
                   if str(b.get("tipoBoletim", "")).startswith("Fechamento")]
    registros = []
    for b in fechamentos:
        momento = datetime.fromisoformat(b["dataHoraCotacao"]) if b.get("dataHoraCotacao") else None
        registros.append({
            "data": momento.date() if momento else None,
            "cotacao_compra": b.get("cotacaoCompra"),
            "cotacao_venda": b.get("cotacaoVenda"),
            "data_hora_cotacao": momento,
            "boletim": "Fechamento",
            "chave_raw": chave_raw,
        })
    lote = validar("cambio_diario", CambioDiario, registros, chave_raw)
    if len(lote.validos) > 1:  # mais de um fechamento no mesmo dia: ambíguo, nenhum entra
        for c in lote.validos:
            rejeitar(lote, "cambio_diario", "mais de um boletim de fechamento no dia", c.model_dump(mode="json"),
                     chave_raw)
        lote.validos = []
    return lote


def parse_cdi(corpo: bytes, chave_raw: str) -> Lote:
    registros = []
    for x in json.loads(corpo):
        try:
            dia = datetime.strptime(x.get("data", ""), "%d/%m/%Y").date()
        except ValueError:
            dia = None
        registros.append({"data": dia, "taxa_dia": x.get("valor"), "chave_raw": chave_raw})
    return validar("cdi_diario", CdiDiario, registros, chave_raw)
