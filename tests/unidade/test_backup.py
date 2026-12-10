"""T-23 — RNF-08 / risco R-05: cópia local do bruto, sem baixar de novo o que já existe."""

import hashlib

from lakehouse.backup import espelhar


class Leitor:
    def __init__(self, objetos):
        self.objetos, self.lidos = objetos, []

    def listar(self, prefixo):
        return sorted(k for k in self.objetos if k.startswith(prefixo))

    def ler(self, chave):
        self.lidos.append(chave)
        return self.objetos[chave]


def test_espelha_so_o_bruto_da_colecao_e_lista_com_sha256(tmp_path):
    objetos = {"raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json": b"a",
               "raw/bcb_ptax/group_id=23821/data=2026-11-30/cotacao.json": b"bb",
               "raw/tcgplayer/group_id=24269/data=2026-11-30/prices.json": b"outra colecao",
               "silver/preco_diario/group_id=23821/data=2026-11-30/preco.parquet": b"derivado"}
    leitor = Leitor(objetos)
    listagem = espelhar(leitor, 23821, tmp_path)
    assert {c for c, _, _ in listagem} == {"raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json",
                                          "raw/bcb_ptax/group_id=23821/data=2026-11-30/cotacao.json"}
    assert (tmp_path / "raw/bcb_ptax/group_id=23821/data=2026-11-30/cotacao.json").read_bytes() == b"bb"
    assert ("raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json", 1, hashlib.sha256(b"a").hexdigest()) in listagem
    leitor.lidos.clear()
    espelhar(leitor, 23821, tmp_path)  # segunda vez: nada é baixado de novo
    assert leitor.lidos == []
