# ADR-005 — Definição operacional das métricas das cinco perguntas

- **Status:** aceito (30/11/2026)
- **Requisitos:** RF-12 a RF-17
- **Base:** gold do ADR-003 (`fato_preco_diario`, `dim_produto`, `dim_colecao`, `fato_cambio_diario`)

## Contexto
A página de direcionamentos define as métricas em uma linha cada. Alguns pontos ficam em aberto e mudam o resultado:
o que é "um exemplar de cada carta" quando a carta tem mais de um acabamento, o que fazer quando um produto não tem
preço num dia, e de onde parte o índice base 100 de coleções que começaram a ser coletadas em dias diferentes.

## Decisões comuns
- **Moeda:** toda métrica é calculada em BRL (`market_price_brl`) e em USD (`market_price`); o dashboard alterna.
  Filtros de preço mínimo usam sempre **USD do primeiro dia**, para a lista não mudar com o câmbio.
- **Code Card** fora de P1, P3 e P4 (enunciado). Selados fora de P1, P3, P4 e P5 (são cartas que essas perguntas citam).
- **Preço ausente** não entra em soma, média nem variação, e nunca vira zero.
- **Painel fixo contra o primeiro dia:** índices base 100 comparam, em cada dia, só os itens que têm preço **naquele dia
  e no primeiro dia** da série da coleção. Assim um produto que some ou aparece não cria salto falso no índice.
- **Um exemplar de cada carta:** por `product_id`, o acabamento principal, na ordem `Holofoil` → `Normal` → o primeiro
  outro em ordem alfabética. `Reverse Holofoil` só conta quando é o único acabamento. Evita contar a mesma carta duas vezes.

## Por pergunta
| Pergunta | Métrica |
|---|---|
| P1 | Variação entre o primeiro e o último dia da coleção, por carta × acabamento, com preço > US$ 1 no primeiro dia; decomposta em carta, câmbio e cruzado (ADR-004). Dois rankings de 10. |
| P2 | Índice base 100 de (a) **média** do preço dos selados e (b) **soma** do preço das cartas com `double_rare_ou_acima` (um exemplar cada), ambos em painel fixo. |
| P3 | Valor da coleção no dia = soma de um exemplar de cada carta (sem Code Card), em índice base 100 no **primeiro dia de cada coleção**, em painel fixo; a PTAX de venda entra no mesmo gráfico em índice base 100 no primeiro dia do calendário. |
| P4 | No **último dia de cada coleção**: participação de cada raridade no valor da coleção (um exemplar cada) e menor número de cartas que soma 80% do valor (ordenadas da mais cara para a mais barata). |
| P5 | Por carta × acabamento com preço > US$ 5 no primeiro dia: retorno = último/primeiro − 1; volatilidade = desvio-padrão amostral dos retornos diários (dias consecutivos com preço). Exige ao menos 5 retornos diários. |

## Consequências
- (+) Cada número do dashboard tem regra escrita e pode ser refeito com SQL sobre a gold.
- (−) Coleções com séries de tamanhos diferentes (a PRE tem 28 dias; outras param antes) são comparadas cada uma desde o
  seu primeiro dia: o gráfico de P3 mostra até onde cada série vai, sem completar o que falta.

## Evidência necessária
`tests/unidade/test_perguntas.py` com casos pequenos calculados à mão para cada pergunta.
