"""T-15 — RNF-02: bruto → silver → gold duas vezes produz o mesmo resultado, sem duplicar linhas.

Usa um bruto pequeno em memória (sem rede, sem Docker) e grava a silver numa pasta local, que a gold lê com o
mesmo layout do lake.
"""

import json
from pathlib import Path

import duckdb
import pytest

from gold.construir import carregar_silver, construir_gold, exportar, validar_lote
from silver.construir import construir as construir_silver

pytestmark = pytest.mark.integracao
G = 23821


class Leitor:
    def __init__(self, objetos):
        self.objetos = objetos

    def listar(self, prefixo):
        return sorted(k for k in self.objetos if k.startswith(prefixo))

    def ler(self, chave):
        return self.objetos[chave]


def _bruto():
    tcg = lambda r: json.dumps({"success": True, "errors": [], "results": r}).encode()
    produtos = [{"productId": 1, "name": "Umbreon ex - 161/131", "groupId": G, "imageUrl": "https://i/1.jpg",
                 "url": "https://www.tcgplayer.com/product/1",
                 "extendedData": [{"name": "Number", "value": "161/131"},
                                  {"name": "Rarity", "value": "Special Illustration Rare"}]}]
    objetos = {f"raw/tcgplayer/group_id={G}/data=2026-11-30/groups.json": tcg(
        [{"groupId": G, "name": "SV: Prismatic Evolutions", "abbreviation": "PRE",
          "publishedOn": "2025-01-17T00:00:00"}]),
        f"raw/tcgplayer/group_id={G}/data=2026-11-30/products.json": tcg(produtos)}
    for dia, preco in [("2026-11-27", 1100.0), ("2026-11-28", 1095.0), ("2026-11-29", 1090.0),
                       ("2026-11-30", 1082.37)]:
        fonte = "tcgplayer" if dia == "2026-11-30" else "tcgcsv_archive"
        objetos[f"raw/{fonte}/group_id={G}/data={dia}/prices.json"] = tcg(
            [{"productId": 1, "lowPrice": None, "midPrice": None, "highPrice": None, "marketPrice": preco,
              "directLowPrice": None, "subTypeName": "Holofoil"}])
    objetos[f"raw/bcb_ptax/group_id={G}/data=2026-11-27/cotacao.json"] = json.dumps({"value": [
        {"cotacaoCompra": 5.33, "cotacaoVenda": 5.34, "dataHoraCotacao": "2026-11-27 13:04:00.1",
         "tipoBoletim": "Fechamento PTAX"}]}).encode()
    objetos[f"raw/bcb_cdi/group_id={G}/data=2026-11-30/cdi.json"] = b'[{"data": "27/11/2026", "valor": "0.050788"}]'
    return objetos


def _reprocessar(bruto, pasta: Path) -> tuple[dict, dict[str, bytes]]:
    for chave, (corpo, _) in construir_silver(Leitor(bruto), G, "teste").arquivos.items():
        destino = pasta / chave
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(corpo)
    con = duckdb.connect()
    carregar_silver(con, pasta.as_posix(), G)
    contagem = construir_gold(con)
    assert validar_lote(con) == []
    return contagem, exportar(con, G)


def test_reprocessar_duas_vezes_da_o_mesmo_resultado_sem_duplicar(tmp_path):
    bruto = _bruto()
    contagem1, gold1 = _reprocessar(bruto, tmp_path / "lake")
    contagem2, gold2 = _reprocessar(bruto, tmp_path / "lake")  # mesma pasta: regrava por cima
    assert contagem1 == contagem2
    assert contagem1["fato_preco_diario"] == 4  # 4 dias × 1 carta, nada dobrado
    con = duckdb.connect()
    for chave in gold1:
        (tmp_path / "a.parquet").write_bytes(gold1[chave])
        (tmp_path / "b.parquet").write_bytes(gold2[chave])
        a = con.execute(f"SELECT * FROM '{(tmp_path / 'a.parquet').as_posix()}' ORDER BY ALL").fetchall()
        b = con.execute(f"SELECT * FROM '{(tmp_path / 'b.parquet').as_posix()}' ORDER BY ALL").fetchall()
        assert a == b, chave
