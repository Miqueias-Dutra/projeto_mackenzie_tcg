# ADR-009 — Fonte de preços: TCGCSV (espelho do TCGplayer), e não o TCGplayer direto

- **Status:** aceito (30/11/2026; registrado em 11/12/2026)
- **Requisitos:** RF-01, RF-05, RNF-04
- **Objetivos:** OBJ-01, OBJ-04

## Contexto
O enunciado pede os preços do TCGplayer. Há três caminhos: a API oficial, o site e o TCGCSV, que exporta uma vez por dia
as respostas da API oficial (`groups`, `products`, `prices`) e mantém um arquivo diário imutável desde 08/02/2024.

## Alternativas
| Caminho | Situação | Decisão |
|---|---|---|
| API oficial do TCGplayer | exige chave de desenvolvedor; o TCGplayer não libera chaves novas (enunciado: "só para quem já tiver chave") | descartada |
| Site `tcgplayer.com` (scraping) | só vale se robots.txt e termos permitirem (enunciado); páginas montadas por JavaScript; troca de fonte no meio da série criaria saltos falsos | descartada |
| **TCGCSV** | público, sem chave, mesmos campos da API, "fonte principal recomendada" no enunciado e usada por toda a turma | **escolhida** |

## Decisão
- Coleta diária: `https://tcgcsv.com/tcgplayer/3/{groups | 23821/products | 23821/prices}` e `last-updated.txt`
  (ADR-006), com User-Agent `colecao-pre/1.0`, ≥ 100 ms entre chamadas, ≤ 7 requisições por execução.
- Histórico e correção: arquivo diário `https://tcgcsv.com/archive/tcgplayer/prices-AAAA-MM-DD.ppmd.7z`, uma única vez
  por data (registro versionado), conforme as regras de https://tcgcsv.com/docs.

## Consequências
- (+) Os números são os do TCGplayer, com a mesma fonte da turma (P3 e P5 comparáveis).
- (+) Histórico consistente: coleta própria e arquivo vêm do mesmo processo de exportação (conferido byte a byte em
  `docs/evidencias/correcao_dezembro_hashes.txt`).
- (−) Preço do instante da exportação (~20h UTC), não ao vivo; sem preço por condição/idioma (SKU), sem frete e taxas —
  declarado em "Limites do dado" (README e dashboard).
