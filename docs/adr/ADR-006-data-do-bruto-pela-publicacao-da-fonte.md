# ADR-006 — Data do bruto pela publicação da fonte, não pelo relógio do agendador

- **Status:** aceito (10/12/2026); complementa o ADR-001
- **Requisitos:** RF-01, RF-02, RF-05, RNF-01, RNF-05
- **Cenário ATAM:** C-06 (agendador atrasado)

## Contexto
O ADR-001 definia a data `D` da chave do bruto como a data UTC da execução, supondo que o job rodasse às 22h UTC,
depois da publicação diária do TCGCSV (~20h06 UTC). O GitHub Actions não garante o horário do `schedule`: entre
01/12 e 10/12/2026 as execuções atrasaram de 1 a 14 horas, e 9 de 10 rodaram **antes** da publicação do dia.

Comparando os arquivos gravados (SHA-256):

| Chave no lake | Execução (UTC) | Conteúdo é a publicação de |
|---|---|---|
| data=2026-12-01 | 01/12 11:59 | 30/11 (idêntico ao de 30/11) |
| data=2026-12-02 | 02/12 17:05 | 01/12 |
| data=2026-12-03 | 03/12 21:15 | 03/12 (correto) |
| data=2026-12-04 | 04/12 10:51 | 03/12 (idêntico ao de 03/12) |
| data=2026-12-05 … 2026-12-10 | 02:51 a 10:03 | dia anterior |

A publicação de 02/12 não foi capturada. Não houve valor inventado, mas a data estava errada, o que distorce
variações, a conversão pela PTAX do dia e o desafio da carteira.

## Alternativas
1. Só mudar o horário do cron: o atraso do GitHub continua imprevisível. **Descartada.**
2. Sobrescrever as chaves erradas: o bucket não permite e o bruto é imutável (ADR-001). **Descartada.**
3. **Data pela publicação da fonte + correção pelo arquivo histórico.** **Escolhida.**

## Decisão
- O coletor lê `https://tcgcsv.com/last-updated.txt` antes de tudo; a data de publicação (UTC) é a data `D` da chave
  dos arquivos do TCGCSV, e o próprio `last_updated.txt` é gravado junto, como prova. PTAX e CDI são coletados para o
  mesmo `D`. Rodar atrasado ou várias vezes não importa: se a publicação `D` já está no bruto, nada é gravado.
- O workflow roda em quatro horários (21h, 23h, 02h e 05h UTC); a primeira execução depois da publicação grava.
- **Correção de 01/12 a 10/12:** os preços desses dias vêm do arquivo diário do TCGCSV (`raw/tcgcsv_archive/`),
  baixado uma única vez por data (RF-05). A silver passa a **preferir o arquivo histórico quando existem os dois**
  para a mesma data; os arquivos de coleta com data errada continuam no bruto (imutável) e saem da silver.
- **Checagem nova:** na silver, um arquivo de preços byte a byte idêntico ao do dia anterior vai para a quarentena
  ("mesmo conteúdo do dia anterior"); na gold, a própria coleção não pode ter dois dias seguidos com todos os preços
  iguais (teste sobre o lote).

### PTAX consultada antes do fechamento
As mesmas execuções atrasadas consultaram a PTAX de manhã, antes do boletim de fechamento (~13h de Brasília): os
arquivos de 01, 04, 07, 08, 09 e 10/12 têm a lista de boletins vazia, embora sejam dias úteis. Decisão:
- o coletor não grava a PTAX do próprio dia (horário de Brasília) enquanto ela não tiver o boletim de fechamento;
  lista vazia só é gravada para dia já encerrado (fim de semana ou feriado);
- quando o `cotacao.json` gravado não tem fechamento, a consulta nova vai para `cotacao_fechamento.json` na mesma
  partição (o bruto não é sobrescrito); a silver lê os dois e fica com o boletim de fechamento.

## Consequências
- (+) A data do bruto passa a significar "dia em que a fonte publicou", independentemente do agendador.
- (+) A série de 03/11 a 10/12 fica com uma publicação por dia, sem lacuna (02/12 recuperado).
- (−) 10 arquivos de coleta com data errada permanecem no bruto; ficam documentados aqui e no README.
- (−) Depende de `last-updated.txt` existir; se faltar, a coleta do TCGCSV falha no dia (lacuna declarada), sem
  gravar nada com data suposta.

## Evidência necessária
`tests/unidade/test_coletor.py` (execução antes/depois da publicação, atraso), `tests/unidade/test_contrato_silver.py`
(preferência pelo arquivo e quarentena de dia repetido), `docs/evidencias/correcao_dezembro_2026-12-10.md`.
