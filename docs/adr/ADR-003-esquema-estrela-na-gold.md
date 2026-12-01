# ADR-003 — Esquema estrela no DuckDB sobre a silver da turma

- **Status:** aceito (30/11/2026)
- **Requisitos:** RF-09, RF-12 a RF-17, RNF-02
- **Perguntas atendidas:** P1 a P5 e o desafio da carteira

## Contexto e forças
As cinco perguntas são agregações do preço diário por alguma dimensão: por carta (P1, P5), por tipo de produto
(P2), por coleção (P3) e por raridade (P4). P3 e P5 exigem a silver de toda a turma, lida com curinga no lake.
A persona consulta uma vez por dia; o volume é pequeno (~500 linhas por coleção por dia).
A silver dos colegas segue o contrato, mas com valores livres em `fonte` e conjuntos de raridade diferentes por coleção.

## Alternativas
1. **Tabelão desnormalizado** (preço + produto + coleção numa tabela): simples de consultar, mas repete nome, imagem
   e raridade em cada dia e mistura atributos de grãos diferentes. **Descartada.**
2. **ClickHouse com views materializadas** (Aula 05): adequado a ingestão contínua; aqui seria um serviço a mais no
   Railway para dados que mudam uma vez por dia. **Descartada** (custo e operação sem ganho para a persona).
3. **Esquema estrela em Parquet, construído e lido pelo DuckDB com httpfs**. **Escolhida.**

## Decisão
Gold em `gold/group_id=23821/`, reconstruída a partir da silver de todas as coleções:

| Tabela | Grão | Colunas principais |
|---|---|---|
| `fato_preco_diario` | produto × acabamento × dia | data, product_id, group_id, acabamento, market/low/mid/high_price (USD), data_ptax, cotacao_venda, market_price_brl, fonte, chave_raw |
| `fato_cambio_diario` | dia de calendário | data, data_ptax, cotacao_compra, cotacao_venda, taxa_cdi_dia (0 sem taxa), dia_util_cdi |
| `dim_produto` | produto | product_id, group_id, nome, tipo_produto, categoria_selado, raridade, nivel_raridade, double_rare_ou_acima, code_card, numero, image_url, url |
| `dim_colecao` | coleção | group_id, nome, sigla, serie (Scarlet & Violet / Mega Evolution), data_lancamento, responsavel |
| `dim_data` | dia | data, dia_semana, semana, mes, ano |
| `dim_acabamento` | acabamento | acabamento (Normal, Holofoil, Reverse Holofoil e outros da fonte) |

- **Dias desde o lançamento** não ficam em dimensão: calculados na consulta (`data - data_lancamento`).
- **Ordem de raridade** (`nivel_raridade`), usada em P2 ("Double Rare em diante") e P4:
  Common 1 · Uncommon 2 · Rare 3 · Double Rare 4 · ACE SPEC Rare 4 · Illustration Rare 5 · Ultra Rare 6 ·
  Black White Rare 6 · Mega Attack Rare 6 · Special Illustration Rare 7 · Hyper Rare 8 · Mega Hyper Rare 8.
  Raridade desconhecida fica com nível nulo e fora de P2 (registrada, não inventada). Code Card fica marcado
  (`code_card`) e fora de P1, P3 e P4, como manda o enunciado.
- **Categoria do selado** por padrão no nome, na ordem: `case`, `booster_box` (inclui half/enhanced), `etb`,
  `booster_bundle`, `display`, `blister`, `tin`, `booster_pack`, `colecao_especial` (collection/surprise box), `outro`.
- **Duplicatas na silver da turma** (mesma data, coleção, produto e acabamento) não entram em dobro: a gold mantém uma
  linha e o teste sobre o lote (T-16) reprova se a fato tiver chave repetida.

## Consequências
- (+) Cada pergunta é um `GROUP BY` da fato por uma dimensão; todo valor em BRL pode ser refeito à mão.
- (+) Sem servidor: o dashboard abre o DuckDB em processo e lê Parquet do lake.
- (−) A gold depende da qualidade da silver dos colegas; uma partição fora do contrato quebra a leitura.
  Mitigação: leitura com `union_by_name` e conferência das colunas mínimas antes de construir.
- (−) A classificação de selados por nome é heurística; nomes novos caem em `outro` até a regra ser ampliada.

## Evidência necessária
`tests/unidade/test_gold.py` (contagens e grão), `tests/unidade/test_lote.py` (unicidade), gold no lake.

## Condição de revisão
Se a turma passar a coletar várias vezes por dia, ou se o volume tornar a leitura por curinga lenta (> 30 s).
