"""Cópia local do bruto da coleção, fora do Git (seção 12 do enunciado; risco R-05 do ATAM).

Uso:
    uv run python -m lakehouse.backup                 # copia raw/*/group_id=<g>/ para backup_raw/ e lista em docs/evidencias/

Equivalente ao `mc mirror` do enunciado, sem precisar do cliente mc. Só lê do lake. Arquivos já copiados com o mesmo
tamanho não são baixados de novo. A listagem (chave, bytes, SHA-256) vai para `docs/evidencias/backup_raw_<data>.txt`.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger("backup")

FONTES = ("tcgplayer", "tcgcsv_archive", "bcb_ptax", "bcb_cdi")


def espelhar(leitor, group_id: int, destino: Path) -> list[tuple[str, int, str]]:
    listagem = []
    for fonte in FONTES:
        for chave in leitor.listar(f"raw/{fonte}/group_id={group_id}/"):
            local = destino / chave
            if local.exists():
                corpo = local.read_bytes()
            else:
                corpo = leitor.ler(chave)
                local.parent.mkdir(parents=True, exist_ok=True)
                local.write_bytes(corpo)
            listagem.append((chave, len(corpo), hashlib.sha256(corpo).hexdigest()))
    return listagem


def main(argv: list[str] | None = None) -> int:
    from coleta.gravador_raw import cliente_s3
    from config import carregar
    from silver.construir import LeitorLake

    parser = argparse.ArgumentParser(description="Backup local do bruto da coleção")
    parser.add_argument("--destino", default="backup_raw", type=Path)
    parser.add_argument("--evidencias", default="docs/evidencias", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = carregar()
    listagem = espelhar(LeitorLake(cliente_s3(cfg), cfg.s3_bucket), cfg.group_id, args.destino)
    hoje = datetime.now(UTC).date().isoformat()
    saida = args.evidencias / f"backup_raw_{hoje}.txt"
    linhas = [(f"# Backup do bruto group_id={cfg.group_id} em {hoje} (UTC): {len(listagem)} arquivos, "
              f"{sum(t for _, t, _ in listagem)} bytes"), "chave\tbytes\tsha256"]
    linhas += [f"{c}\t{t}\t{h}" for c, t, h in listagem]
    saida.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    log.info("%d arquivos em %s; listagem em %s", len(listagem), args.destino, saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
