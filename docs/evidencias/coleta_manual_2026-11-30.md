# Coleta manual de 30/11/2026 (reserva da coleção)

Executada antes do coletor automático para reservar a coleção, conforme a página de direcionamentos
("liste o prefixo `tcg/raw/tcgplayer/` ... se a pasta `group_id=` da coleção já existir, a escolha precisa mudar").

1. Listagem de `tcg/raw/tcgplayer/` às 22h32 UTC: coleções existentes 23237, 23651, 24269, 24325, 24380, 24541, 24688, 24722. **23821 ausente** (KeyCount 0).
2. `https://tcgcsv.com/last-updated.txt` → `2026-11-30T20:06:14+0000` (dados do dia já publicados).
3. Download com User-Agent `colecao-pre/1.0` e pausa de 200 ms entre chamadas:
   - `groups` → confirma groupId 23821 = "SV: Prismatic Evolutions", PRE, publishedOn 2025-01-17.
   - `23821/products` → `success: true`, 398 produtos.
   - `23821/prices` → `success: true`, 497 linhas de preço.
4. Gravação com verificação prévia (`HEAD` → 404) e `If-None-Match: *`:

| Chave | HEAD antes | PUT | Tamanho |
|---|---|---|---|
| `raw/tcgplayer/group_id=23821/data=2026-11-30/products.json` | 404 | 200 | 468.691 bytes |
| `raw/tcgplayer/group_id=23821/data=2026-11-30/prices.json` | 404 | 200 | 75.778 bytes |

Os bytes gravados são os recebidos, sem alteração. PTAX e CDI de 30/11 ficam para a primeira execução do coletor.
