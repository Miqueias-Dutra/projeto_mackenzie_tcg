"""Reprocessamento em um comando: bruto → silver → gold (T-15, RNF-02).

Uso:
    uv run python -m lakehouse.reprocessar          # reconstrói e grava silver e gold da coleção
    uv run python -m lakehouse.reprocessar --seco   # reconstrói e valida tudo, sem gravar

Silver e gold são derivadas: cada execução as reconstrói inteiras a partir do bruto (que nunca muda), então
duas execuções sobre o mesmo bruto produzem os mesmos arquivos, sem linhas duplicadas.
"""

from __future__ import annotations

import argparse
import logging
import sys

from gold import construir as gold
from silver import construir as silver

log = logging.getLogger("reprocessar")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconstrói silver e gold a partir do bruto")
    parser.add_argument("--seco", action="store_true", help="não grava; só reconstrói e valida")
    args = parser.parse_args(argv)
    extra = ["--seco"] if args.seco else []
    if silver.main(extra) != 0:
        return 1
    return gold.main(extra)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    sys.exit(main())
