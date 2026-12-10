# ADR-001 — Bruto imutável com chave determinística e coleta resiliente

- **Status:** aceito (30/11/2026); **a regra da data `D` da chave foi substituída pelo ADR-006 (10/12/2026)** — o resto continua válido
- **Requisitos:** RF-01, RF-02, RF-03, RF-04, RNF-01, RNF-04, RNF-05, RNF-07
- **Cenários ATAM:** C-01 (continuidade da série), C-02 (coleta repetida no mesmo dia)

## Contexto e forças
A fonte devolve só o preço do dia; a série histórica nasce da gravação diária. O bucket da turma não permite apagar objetos,
e uma coleta repetida (retry manual, reexecução do job) não pode duplicar nem alterar o dia. O TCGCSV pede User-Agent próprio,
≥ 100 ms entre chamadas e ≤ 10.000 requisições por dia; o proxy pode devolver 429/5xx.

## Alternativas
1. Chave com timestamp da execução (`.../products_2026-11-30T22-01-03.json`): nunca colide, mas cada repetição cria um arquivo novo e a série duplica sem erro visível. **Descartada.**
2. Chave determinística por coleção + data, com sobrescrita livre: idempotente no conteúdo, mas permite que uma execução tardia (após mudança da fonte) troque o dado já gravado. **Descartada.**
3. **Chave determinística por coleção + data + nome fixo, com gravação condicional (verifica existência; `If-None-Match: *`)**. **Escolhida.**

## Decisão
- Chaves: `raw/tcgplayer/group_id=23821/data=AAAA-MM-DD/{products,prices}.json`, `raw/bcb_ptax/group_id=23821/data=.../cotacao.json`, `raw/bcb_cdi/group_id=23821/data=.../cdi.json`.
- O gravador faz `HEAD` na chave; se existir, recusa e registra "já existe". Se não existir, grava os bytes recebidos sem alteração, com `If-None-Match: *` como segunda barreira.
- O gravador recusa chaves cujo `group_id` não seja o da coleção do projeto.
- Cliente HTTP: User-Agent `colecao-pre/1.0`, pausa ≥ 100 ms, até 5 tentativas com espera exponencial (1, 2, 4, 8 s) para timeout, 429 e 5xx.
- ~~A data `D` da chave é a data UTC da execução; o job roda às 22h UTC, depois da atualização diária do TCGCSV.~~
  **Substituído pelo ADR-006:** `D` é a data da publicação do TCGCSV (`last-updated.txt`), porque o agendador atrasou
  execuções para depois da meia-noite UTC e antes da publicação seguinte.

## Consequências
- (+) Repetir a coleta é seguro; a série não duplica; o bruto é auditável (`chave_raw` na silver aponta para o arquivo).
- (+) Gravação errada não se corrige sobrescrevendo o bruto; corrige-se na silver/gold, que são derivadas.
- (−) Se a primeira gravação do dia vier corrompida, o bruto do dia fica assim; mitigação: validar JSON (`success: true`) antes de gravar.
- (−) Janela entre `HEAD` e `PUT` (corrida) só é fechada se o RustFS respeitar `If-None-Match`; risco baixo com um único job por coleção.

## Evidência necessária
`tests/integracao/test_gravador_raw.py::test_recusa_sobrescrita` (Testcontainers) e log de uma segunda execução no mesmo dia.

## Condição de revisão
Se a fonte passar a atualizar mais de uma vez por dia ou se o professor liberar exclusão no bucket.
