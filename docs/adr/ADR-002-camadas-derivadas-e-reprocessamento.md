# ADR-002 — Silver e gold como camadas derivadas, reconstruídas do bruto por um comando

- **Status:** aceito (30/11/2026; registrado em 11/12/2026 — a decisão já estava no `plan.md` e no código desde a T-11/T-15)
- **Requisitos:** RNF-02, RF-06, RF-09, RF-19
- **Cenário ATAM:** C-07 (reprocessamento após correção)

## Contexto
O bruto é a única fonte de verdade e não pode ser alterado (ADR-001). Erros de transformação, mudanças de regra
(ADR-005, ADR-006, ADR-007) e correções de data precisam chegar à silver, à gold e ao `gold_turma` sem tocar no bruto.
O bucket da turma não permite apagar objetos.

## Alternativas
1. **Incremental** (processar só o dia novo e anexar): barato, mas uma correção de regra exige migrar o passado à mão
   e uma execução repetida pode duplicar linhas. **Descartada.**
2. **Reconstrução total a cada execução**: lê todo o bruto da coleção e regrava silver, gold e desafio. **Escolhida.**

## Decisão
- `uv run python -m lakehouse.reprocessar` executa, em ordem, `silver.construir` → `gold.construir` →
  `carteira.construir`; `--seco` constrói e valida sem gravar. O workflow diário roda o mesmo comando.
- Cada etapa é determinística: o mesmo bruto produz os mesmos arquivos (teste `test_construir_duas_vezes_gera_os_mesmos_bytes`
  e `test_reprocessar_duas_vezes_da_o_mesmo_resultado_sem_duplicar`).
- Antes de gravar: contrato da silver conferido com `DESCRIBE`; testes sobre o lote da gold; contrato do `gold_turma`.
  Se algum falha, nada é publicado.
- Partição de preço que existia e não sai mais da construção é regravada vazia (o bucket não deixa apagar).

## Consequências
- (+) Qualquer correção de regra se aplica ao histórico inteiro com um comando; não há migração manual.
- (+) Duas execuções não duplicam linhas (RNF-02).
- (−) Custo cresce com a série (hoje ~40 dias, segundos); aceitável até milhares de dias.
- (−) A gold depende da silver dos colegas no momento da execução; uma partição deles fora do contrato quebra a leitura
  (mitigação: `union_by_name` e testes sobre o lote).

## Evidência
`tests/integracao/test_reprocessar.py`, `tests/unidade/test_contrato_silver.py`, `docs/evidencias/reprocessar_correcao_2026-12-10.log`.
