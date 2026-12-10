"""T-11 — RF-06, RF-07, RNF-02, RNF-07: Parquet no contrato (DESCRIBE), construção a partir do bruto e prefixos."""

import io
import json
from datetime import date

import duckdb
import pyarrow.parquet as pq
import pytest

from silver.construir import construir
from silver.contrato import COLUNAS, caminho
from silver.escrita import ContratoViolado, GravadorDerivado, conferir_contrato, para_parquet
from silver.modelos import PrecoDiario

G = 23821


class LeitorFalso:
    def __init__(self, objetos: dict[str, bytes]):
        self.objetos = objetos

    def listar(self, prefixo):
        return sorted(k for k in self.objetos if k.startswith(prefixo))

    def ler(self, chave):
        return self.objetos[chave]


def _tcg(results):
    return json.dumps({"success": True, "errors": [], "results": results}).encode()


def bruto_dois_dias():
    p = lambda pid, sub, m: {"productId": pid, "lowPrice": 1.0, "midPrice": 2.0, "highPrice": 3.0,
                             "marketPrice": m, "directLowPrice": None, "subTypeName": sub}
    prod = [{"productId": 1, "name": "Eevee - 074/131", "groupId": G, "imageUrl": "https://img/1.jpg",
             "url": "https://www.tcgplayer.com/product/1",
             "extendedData": [{"name": "Number", "value": "074/131"}, {"name": "Rarity", "value": "Common"}]},
            {"productId": 2, "name": "Prismatic Evolutions Elite Trainer Box", "groupId": G,
             "imageUrl": "https://img/2.jpg", "url": "https://www.tcgplayer.com/product/2", "extendedData": []}]
    base = f"raw/tcgplayer/group_id={G}"
    return {
        f"{base}/data=2026-11-30/groups.json": _tcg([{"groupId": G, "name": "SV: Prismatic Evolutions",
                                                      "abbreviation": "PRE", "publishedOn": "2025-01-17T00:00:00"}]),
        f"{base}/data=2026-11-30/products.json": _tcg(prod),
        f"{base}/data=2026-11-30/prices.json": _tcg([p(1, "Normal", 0.5), p(2, "Normal", 90.0)]),
        f"{base}/data=2026-12-01/products.json": _tcg(prod),
        f"{base}/data=2026-12-01/prices.json": _tcg([p(1, "Normal", None), p(2, "Normal", -5.0)]),
        f"raw/bcb_ptax/group_id={G}/data=2026-11-30/cotacao.json": json.dumps({"value": [
            {"cotacaoCompra": 5.33, "cotacaoVenda": 5.34, "dataHoraCotacao": "2026-11-30 13:05:00.1",
             "tipoBoletim": "Fechamento PTAX"}]}).encode(),
        f"raw/bcb_cdi/group_id={G}/data=2026-11-30/cdi.json": b'[{"data": "27/11/2026", "valor": "0.055131"}]',
        f"raw/bcb_cdi/group_id={G}/data=2026-12-01/cdi.json":
            b'[{"data": "27/11/2026", "valor": "0.055131"}, {"data": "30/11/2026", "valor": "0.055131"}]',
    }


def _describe(corpo: bytes, tmp_path) -> dict[str, str]:
    arquivo = tmp_path / "x.parquet"
    arquivo.write_bytes(corpo)
    return {c[0]: c[1] for c in duckdb.sql(f"DESCRIBE SELECT * FROM '{arquivo.as_posix()}'").fetchall()}


def test_toda_tabela_sai_com_nomes_e_tipos_do_contrato(tmp_path):
    silver = construir(LeitorFalso(bruto_dois_dias()), G, "Miqueias Dutra")
    for tabela in COLUNAS:
        chaves = [k for k in silver.arquivos if k.startswith(f"silver/{tabela}/")]
        assert chaves, tabela
        for chave in chaves:
            esperado = {c: t for c, (_, t) in COLUNAS[tabela].items()}
            assert _describe(silver.arquivos[chave][0], tmp_path) == esperado


def test_precos_por_dia_nulo_preservado_e_negativo_na_quarentena():
    silver = construir(LeitorFalso(bruto_dois_dias()), G, "Miqueias Dutra")
    dia2 = pq.read_table(io.BytesIO(silver.arquivos[caminho("preco_diario", G, date(2026, 12, 1))][0])).to_pylist()
    assert [(r["product_id"], r["market_price"]) for r in dia2] == [(1, None)]
    assert silver.quarentena["preco_diario"] == 1
    quarentena = pq.read_table(io.BytesIO(silver.arquivos[f"silver/quarentena/group_id={G}/quarentena.parquet"][0]))
    assert quarentena.schema.names == ["tabela", "motivo", "chave_raw", "conteudo"]  # formato dos colegas
    linha = quarentena.to_pylist()[0]
    assert linha["tabela"] == "preco_diario"
    assert "market_price" in linha["motivo"]
    assert linha["chave_raw"].endswith("data=2026-12-01/prices.json")
    assert '"market_price": -5.0' in linha["conteudo"]


def test_nada_e_gravado_na_raiz_do_bucket():
    silver = construir(LeitorFalso(bruto_dois_dias()), G, "Miqueias Dutra")
    assert all(chave.startswith("silver/") for chave in silver.arquivos)


def test_quarentena_sem_rejeitados_e_um_parquet_vazio_com_as_colunas(tmp_path):
    objetos = {k: v for k, v in bruto_dois_dias().items() if "data=2026-12-01/prices" not in k}
    silver = construir(LeitorFalso(objetos), G, "Miqueias Dutra")
    corpo = silver.arquivos[f"silver/quarentena/group_id={G}/quarentena.parquet"][0]
    assert pq.read_table(io.BytesIO(corpo)).num_rows == 0
    assert _describe(corpo, tmp_path) == {"tabela": "VARCHAR", "motivo": "VARCHAR", "chave_raw": "VARCHAR",
                                          "conteudo": "VARCHAR"}


def test_cdi_repetido_em_janelas_diferentes_nao_duplica():
    silver = construir(LeitorFalso(bruto_dois_dias()), G, "Miqueias Dutra")
    cdi = pq.read_table(io.BytesIO(silver.arquivos[caminho("cdi_diario", G)][0])).to_pylist()
    assert [r["data"] for r in cdi] == [date(2026, 11, 27), date(2026, 11, 30)]
    assert cdi[0]["chave_raw"].endswith("data=2026-11-30/cdi.json")  # primeira vez em que apareceu


def test_construir_duas_vezes_gera_os_mesmos_bytes():
    objetos = bruto_dois_dias()
    a = construir(LeitorFalso(objetos), G, "Miqueias Dutra").arquivos
    b = construir(LeitorFalso(objetos), G, "Miqueias Dutra").arquivos
    assert a.keys() == b.keys()
    assert all(a[k][0] == b[k][0] for k in a)


def test_conferencia_recusa_tipo_errado():
    import pyarrow as pa

    buffer = io.BytesIO()
    pq.write_table(pa.table({"data": ["2026-11-30"], "taxa_dia": ["0.05"], "chave_raw": ["raw/x"]}), buffer)
    with pytest.raises(ContratoViolado, match="taxa_dia"):
        conferir_contrato("cdi_diario", buffer.getvalue())


def test_para_parquet_de_lista_vazia_mantem_o_esquema(tmp_path):
    assert _describe(para_parquet("preco_diario", []), tmp_path)["market_price"] == "DOUBLE"
    assert PrecoDiario  # import usado pelo contrato


@pytest.mark.parametrize("chave", [
    "silver/preco_diario/group_id=24269/data=2026-11-30/preco.parquet",
    "raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json",
    "gold_turma/carteira/group_id=1/carteira.parquet",
    "quarentena/group_id=23821/silver_produto.jsonl",  # pasta na raiz do bucket
])
def test_gravador_derivado_recusa_prefixo_de_outra_colecao_ou_o_bruto(chave):
    with pytest.raises(PermissionError):
        GravadorDerivado(object(), "tcg", G).gravar(chave, b"x", "application/octet-stream")


def test_arquivo_historico_prevalece_sobre_coleta_com_data_errada():
    """ADR-006: para a mesma data, o arquivo histórico é a publicação do dia; a coleta própria é ignorada."""
    objetos = bruto_dois_dias()
    p = lambda m: _tcg([{"productId": 1, "lowPrice": None, "midPrice": None, "highPrice": None,
                         "marketPrice": m, "directLowPrice": None, "subTypeName": "Normal"}])
    objetos[f"raw/tcgcsv_archive/group_id={G}/data=2026-12-01/prices.json"] = p(0.77)
    silver = construir(LeitorFalso(objetos), G, "Miqueias Dutra")
    dia2 = pq.read_table(io.BytesIO(silver.arquivos[caminho("preco_diario", G, date(2026, 12, 1))][0])).to_pylist()
    assert [(r["market_price"], r["fonte"]) for r in dia2] == [(0.77, "tcgcsv_archive")]
    assert silver.substituidos == [f"raw/tcgplayer/group_id={G}/data=2026-12-01/prices.json"]


def test_coleta_identica_ao_dia_anterior_vai_para_a_quarentena():
    objetos = bruto_dois_dias()
    objetos[f"raw/tcgplayer/group_id={G}/data=2026-12-01/prices.json"] = \
        objetos[f"raw/tcgplayer/group_id={G}/data=2026-11-30/prices.json"]
    silver = construir(LeitorFalso(objetos), G, "Miqueias Dutra")
    assert caminho("preco_diario", G, date(2026, 12, 1)) not in silver.arquivos
    quarentena = pq.read_table(io.BytesIO(silver.arquivos[f"silver/quarentena/group_id={G}/quarentena.parquet"][0]))
    assert any("dia anterior" in m for m in quarentena.column("motivo").to_pylist())
