# ADR-007 — Regras do desafio da carteira (inclui a carteira "própria")

- **Status:** aceito (10/12/2026), **commitado antes do primeiro cálculo de qualquer carteira**
- **Requisitos:** RF-18, RF-19
- **Hipótese:** H-01 (taxa de venda de 15%)

## Contexto
O desafio compara R$ 1.000,00 aplicados no primeiro dia da série da PRE (03/11/2026) em cinco carteiras, avaliadas
todo dia pelo valor de liquidação. A PRE tem duas particularidades que afetam as regras do enunciado:
- não existe Booster Box na coleção, e os selados mais caros (cases e displays) custam entre R$ 7 mil e R$ 15 mil;
- as 10 cartas de maior `market_price` custam todas mais de R$ 100 no primeiro dia (a mais cara, Umbreon ex SIR,
  US$ 1.178,25 ≈ R$ 6.473).

## Regras comuns (todas as carteiras de produtos)
- **Composição só com dados do primeiro dia** (03/11/2026): preços e PTAX de venda desse dia. Acrescentar dias à silver
  não muda a composição (teste "sem futuro").
- **Compra:** `unidades = floor(orçamento / (market_price × PTAX de venda do 1º dia))`; unidades inteiras; a sobra fica
  em caixa.
- **Valor de liquidação no dia t:** `Σ unidades × market_price × (1 − taxa_venda) × PTAX de compra` + caixa.
  PTAX de compra pela última cotação conhecida (ASOF, ADR-004).
- **Preço ausente** no dia: usa o último preço observado do item; o dia é contado em "dias com preço carregado".
  Nada é gravado na silver.
- **Caixa e carteira `cdi`** rendem o CDI de cada dia útil, juros compostos: o valor no dia t acumula
  `(1 + taxa_dia/100)` dos dias úteis d com 03/11 ≤ d < t (a taxa DI de d remunera de d para o dia útil seguinte).
  Sábado, domingo e feriado não acrescentam juros.
- **Taxa de venda:** parâmetro; 15% como hipótese (H-01). O resultado é gravado e mostrado com 15% e com 0%; a
  diferença entra no ATAM como ponto de sensibilidade.

## As cinco carteiras
| Carteira | Regra |
|---|---|
| `selado` | A PRE não tem Booster Box. Regra do enunciado: "o selado de maior preço com preço". Como o selado mais caro custa mais de R$ 1.000 e compraria zero unidades, usamos **o selado de maior preço que caiba em R$ 1.000** (≥ 1 unidade), em unidades inteiras. |
| `cesta_raras` | R$ 100,00 em cada uma das dez cartas (sem Code Card) de maior `market_price` no primeiro dia, em unidades inteiras — **regra do enunciado mantida**. Na PRE, nenhuma das dez custa menos de R$ 100, então nenhuma unidade é comprada e os R$ 1.000 ficam em caixa rendendo CDI. Registrado como resultado, não corrigido. |
| `propria` | **Regra escolhida pelo aluno (opção A):** R$ 200,00 em cada uma das **5 cartas Special Illustration Rare mais baratas com `market_price` acima de US$ 20** no primeiro dia, em unidades inteiras; sobra em caixa. Ideia: expor a carteira à raridade que concentra ~83% do valor da coleção sem depender de uma única carta cara. |
| `dolar` | R$ 1.000,00 ÷ PTAX de venda do primeiro dia, guardados em dólar; valor = dólares × PTAX de compra do dia. Sem taxa de venda. |
| `cdi` | R$ 1.000,00 corrigidos pelo CDI de cada dia útil (regra comum acima). Sem taxa de venda. |

## Saída (contrato `gold_turma`)
`gold_turma/carteira/group_id=23821/carteira.parquet` com as colunas do contrato comum
`data DATE, group_id INTEGER, carteira VARCHAR, valor_brl DOUBLE, retorno_acumulado DOUBLE, taxa_venda DOUBLE`,
uma linha por dia, carteira e taxa (0,15 e 0,0), mais as colunas extras usadas pelos colegas
`excesso_cdi DOUBLE, perda_maxima DOUBLE, dias_preco_carregado INTEGER` (acumuladas até a data).

## Métricas
- Retorno acumulado = valor de liquidação ÷ 1.000 − 1.
- Excesso sobre o CDI = retorno acumulado − retorno acumulado da carteira `cdi` (mesma data e taxa).
- Perda máxima = maior queda, em %, entre um pico do valor e o ponto mais baixo depois dele (até a data), gravada como
  número negativo, a convenção já usada pelos colegas na `gold_turma` (−0,08 = queda de 8%).
- Dias com preço carregado = dias em que algum item da carteira usou o último preço observado.

## Consequências
- (+) Regras escritas antes do cálculo; a composição pode ser refeita à mão com os preços de 03/11.
- (−) `cesta_raras` vira, na prática, CDI na PRE; o resultado diz algo sobre a coleção (cartas caras demais para
  R$ 100), não sobre a estratégia em geral.
- (−) A escolha "maior selado que caiba em R$ 1.000" é um desvio documentado da regra literal.
