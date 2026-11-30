# Projeto Mackenzie TCG — Cartas Pokémon como ativo de coleção

Projeto final individual de **Data Collection and Storage** (MBA Engenharia de Dados, Mackenzie, 2026).

## Coleção escolhida
| Sigla | Coleção | groupId | Lançamento |
|---|---|---|---|
| **PRE** | SV: Prismatic Evolutions | **23821** | 17/01/2025 |

Reservada no RustFS da turma em 30/11/2026, por volta das 22h35 UTC, depois de conferir que `tcg/raw/tcgplayer/group_id=23821/` não existia.

## O que o pipeline faz
1. **Coleta** (1x por dia, 22h UTC, GitHub Actions): produtos e preços da PRE no TCGCSV, PTAX do dólar e CDI do Banco Central.
2. **Bruto**: resposta original gravada sem alteração em `tcg/raw/...`, sem sobrescrita.
3. **Silver**: Parquet tipado e validado com Pydantic no contrato comum da turma.
4. **Gold**: esquema estrela no DuckDB sobre a silver de todas as coleções.
5. **Dashboard**: Streamlit com as cinco perguntas em reais e o desafio da carteira.

Documentação do método (SDD): [`AGENTS.md`](AGENTS.md), [`docs/`](docs/) e [`specs/`](specs/).

## Como rodar
> Em construção: os comandos serão completados a cada fase.

```bash
cp .env.example .env      # preencha S3_ACCESS_KEY e S3_SECRET_KEY
uv sync
uv run python -m coleta.coletor   # coleta do dia (idempotente)
uv run pytest
```

## Série de coleta
| Data (UTC) | Como | Observação |
|---|---|---|
| 30/11/2026 | manual (curl), produtos e preços | primeira coleta e reserva da coleção; ver `docs/evidencias/coleta_manual_2026-11-30.md`. PTAX e CDI do dia gravados pelo coletor. |

### Dias sem coleta
Nenhum até agora. Todo dia sem coleta será listado aqui com a data e o motivo; nenhum valor é inventado ou interpolado.

## Limites do dado
O `market_price` do TCGplayer vem de vendas recentes nos EUA, em dólar, sem separar condição, sem frete e sem taxas.
A PTAX é taxa de referência (sem spread nem IOF). A série é curta: descreve o período, não prevê preço nem recomenda compra.
