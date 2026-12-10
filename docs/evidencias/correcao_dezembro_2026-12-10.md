# Correção das coletas de 01/12 a 10/12/2026 (ADR-006)

## Problema
O GitHub Actions executou o `schedule` das 22h UTC com 1 a 14 horas de atraso. O coletor usava a data da execução
como data da chave; 9 de 10 execuções rodaram antes da publicação diária do TCGCSV (~20h06 UTC) e gravaram a
publicação da véspera com a data do dia. As mesmas execuções consultaram a PTAX antes do boletim de fechamento.

## Diagnóstico (SHA-256, `correcao_dezembro_hashes.txt`)
Cada coleta `data=D+1` é byte a byte idêntica ao arquivo histórico do TCGCSV do dia `D`:
01/12 = 30/11 · 02/12 = arquivo de 01/12 · 04/12 = 03/12 · 05/12 = arquivo de 04/12 · … · 10/12 = arquivo de 09/12.
A publicação de 02/12 não tinha sido capturada. PTAX de 01, 04, 07, 08, 09 e 10/12 gravada com a lista de boletins vazia.

## Correção
1. Coletor passa a datar pela publicação (`last-updated.txt`), grava a prova e roda 4 vezes por dia (commits `d37b0b1`,
   `685946b`).
2. Arquivo histórico de 01/12 a 10/12 baixado uma vez por data com `--corrigir` (`arquivo_tcgcsv_correcao_2026-12-10.log`,
   registro em `arquivo_tcgcsv_registro.csv`).
3. Silver prefere o arquivo histórico quando há os dois para a mesma data; coleta idêntica à anterior vai para a
   quarentena; gold reprova dois dias seguidos idênticos na própria coleção (`76d395c`).
4. PTAX sem fechamento: não é gravada no próprio dia; os 6 dias foram completados em `cotacao_fechamento.json`
   (`ptax_fechamento_correcao_2026-12-10.log`, commit `e2a55ff`).
5. Reprocessamento (`reprocessar_correcao_2026-12-10.log`): lote aprovado.

## Resultado (`serie_corrigida_2026-12-10.txt`)
- Série da PRE: **38 dias, de 03/11 a 10/12/2026, sem lacuna**; 03/11–29/11 e 01/12–10/12 pelo arquivo histórico,
  30/11 pela coleta própria.
- PTAX de fechamento em 27 dias úteis; fins de semana e feriados herdam o último dia útil.
- As 10 coletas com data errada continuam em `raw/tcgplayer/group_id=23821/data=2026-12-01 … 2026-12-10/` (o bucket não
  permite apagar) e não entram na silver (log: "coletas substituídas pelo arquivo histórico").
