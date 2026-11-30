# Primeira execução do workflow "Coleta diária" (T-06)

- Disparo: manual (`workflow_dispatch`), sem data → dia UTC 2026-11-30
- Início: 2026-11-30T22:57:46Z
- Resultado: **success**
- Execução: https://github.com/Miqueias-Dutra/projeto_mackenzie_tcg/actions/runs/46532155698
- Esperado: as 5 chaves do dia já existiam (coleta manual + coletor local), então `ja_existe` em todas e nenhuma gravação.
- O que prova: os 5 *repository secrets* estão corretos e o job lê e lista o bucket `tcg` com eles (RNF-03).

Coleta agendada a partir de 01/12/2026: 22h00 UTC, com segunda chance às 23h30 UTC.
