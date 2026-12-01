"""Fixtures compartilhadas: uma silver local no mesmo layout do lake, gerada pelos modelos do contrato."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import pytest

from silver.contrato import caminho
from silver.escrita import para_parquet
from silver.modelos import CambioDiario, CdiDiario, Colecao, PrecoDiario, Produto


class SilverLocal:
    def __init__(self, raiz: Path):
        self.raiz = raiz
        self.tabelas: dict[tuple, list] = defaultdict(list)

    @property
    def base(self) -> str:
        return self.raiz.as_posix()

    def colecao(self, g, nome, sigla, lancamento):
        self.tabelas[("colecao", g, None)].append(Colecao(group_id=g, nome=nome, sigla=sigla,
                                                          data_lancamento=lancamento, responsavel="teste"))

    def produto(self, g, pid, nome, tipo="carta", raridade=None, numero=None):
        self.tabelas[("produto", g, None)].append(Produto(
            product_id=pid, group_id=g, nome=nome, tipo_produto=tipo, raridade=raridade, numero=numero,
            image_url=f"https://img/{pid}.jpg", url=f"https://www.tcgplayer.com/product/{pid}"))

    def preco(self, g, pid, dia, market, acabamento="Normal"):
        self.tabelas[("preco_diario", g, dia)].append(PrecoDiario(
            data=dia, product_id=pid, group_id=g, acabamento=acabamento, market_price=market, low_price=None,
            mid_price=None, high_price=None, moeda="USD", fonte="tcgcsv",
            chave_raw=f"raw/tcgplayer/group_id={g}/data={dia}/prices.json"))

    def ptax(self, g, dia, compra, venda):
        self.tabelas[("cambio_diario", g, None)].append(CambioDiario(
            data=dia, cotacao_compra=compra, cotacao_venda=venda,
            data_hora_cotacao=datetime(dia.year, dia.month, dia.day, 13, 10), boletim="Fechamento",
            chave_raw=f"raw/bcb_ptax/group_id={g}/data={dia}/cotacao.json"))

    def cdi(self, g, dia, taxa):
        self.tabelas[("cdi_diario", g, None)].append(CdiDiario(
            data=dia, taxa_dia=taxa, chave_raw=f"raw/bcb_cdi/group_id={g}/data={dia}/cdi.json"))

    def gravar(self) -> SilverLocal:
        for (tabela, g, dia), registros in self.tabelas.items():
            destino = self.raiz / caminho(tabela, g, dia)
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(para_parquet(tabela, registros))
        return self


@pytest.fixture
def silver_local(tmp_path) -> SilverLocal:
    return SilverLocal(tmp_path / "lake")


__all__ = ["SilverLocal", "date"]
