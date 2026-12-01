# ADR-004 — Conversão para reais pela última PTAX conhecida (ASOF JOIN)

- **Status:** aceito (30/11/2026)
- **Requisitos:** RF-10, RF-11
- **Cenário ATAM:** C-05 (preço de sábado convertido com a PTAX de segunda)

## Contexto e forças
O TCGplayer publica preço todos os dias; a PTAX só existe em dia útil. Na série da PRE faltam PTAX em 9 dias
(fins de semana e o feriado de 20/11/2026). O colecionador, no dia D, só conhecia cotações publicadas até D.

## Alternativas
1. Descartar os dias sem PTAX: perde ~30% da série e esconde o efeito de fim de semana. **Descartada.**
2. Interpolar entre a PTAX anterior e a seguinte: usa informação do futuro. **Descartada.**
3. Usar a PTAX do dia útil seguinte: informação do futuro. **Descartada.**
4. **Última cotação conhecida: boletim de fechamento de D ou do dia útil anterior mais próximo.** **Escolhida.**

## Decisão
```sql
SELECT p.*, c.data AS data_ptax, c.cotacao_venda, p.market_price * c.cotacao_venda AS market_price_brl
FROM preco p ASOF LEFT JOIN cambio c ON p.data >= c.data
```
- `LEFT`: preço sem nenhuma PTAX anterior fica com BRL nulo (não inventado).
- O fato guarda `data_ptax` e `cotacao_venda` para qualquer valor em BRL ser refeito à mão.
- Preço de compra usa a PTAX de **venda** (o colecionador compra dólar); valor de liquidação na carteira usa a de
  **compra** (RF-18).
- Decomposição: (1 + r_brl) = (1 + r_usd) × (1 + r_cambio); efeito cruzado = r_brl − r_usd − r_cambio.

## Consequências
- (+) Nunca usa cotação posterior ao dia do preço.
- (+) Fins de semana e feriados herdam a cotação de sexta/véspera, como o colecionador veria.
- (−) Em feriados longos o câmbio fica "parado" vários dias; aceito, é a informação disponível.

## Evidência necessária
`tests/unidade/test_asof.py` com a semana de 09/10 a 13/10/2026 (sábado, domingo e o feriado de 12/10) e um preço
anterior à primeira PTAX.
