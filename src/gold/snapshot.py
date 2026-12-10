"""Cópia local da gold para o dashboard rodar sem credenciais (ex.: na mentoria, sem rede) — T-18.

Uso:
    uv run python -m gold.snapshot                 # baixa gold/group_id=<g>/*.parquet para dados_locais/
    uv run streamlit run dashboard/app.py -- --base dados_locais   # dashboard lendo a cópia local
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

log = logging.getLogger("snapshot")


def main(argv: list[str] | None = None) -> int:
    from coleta.gravador_raw import cliente_s3
    from config import carregar
    from silver.construir import LeitorLake

    parser = argparse.ArgumentParser(description="Copia a gold do lake para uma pasta local")
    parser.add_argument("--destino", default="dados_locais", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = carregar()
    leitor = LeitorLake(cliente_s3(cfg), cfg.s3_bucket)
    chaves = leitor.listar(f"gold/group_id={cfg.group_id}/") + leitor.listar("gold_turma/carteira/")  # placar
    for chave in chaves:
        destino = args.destino / chave
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(leitor.ler(chave))
        log.info("copiado %s", destino)
    return 0


if __name__ == "__main__":
    sys.exit(main())
