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
> Em construção: silver, gold e dashboard entram nas próximas fases.

Pré-requisitos: Python 3.12+ e [uv](https://docs.astral.sh/uv/). Testes de integração com Testcontainers precisam de Docker (Codespaces).

```bash
cp .env.example .env               # preencha S3_ACCESS_KEY e S3_SECRET_KEY (valores na página da disciplina)
uv sync                            # instala as dependências travadas no uv.lock
uv run python -m coleta.coletor    # coleta do dia (UTC) para o bruto; rodar de novo não altera nada
uv run python -m coleta.coletor --data 2026-11-03   # dia passado: só PTAX e CDI (o TCGCSV só tem o dia atual)
uv run python -m coleta.arquivo_tcgcsv --inicio 2026-11-03 --fim 2026-11-29 --seco   # histórico: plano
uv run python -m coleta.arquivo_tcgcsv --inicio 2026-11-03 --fim 2026-11-29         # baixa só datas novas
uv run python -m silver.construir --seco            # constrói a silver e confere o contrato, sem gravar
uv run python -m silver.construir                   # reconstrói a silver da PRE a partir do bruto
uv run python -m gold.construir --seco              # gold (esquema estrela) + testes sobre o lote, sem gravar
uv run python -m lakehouse.reprocessar              # um comando: bruto → silver → gold (regrava, sem duplicar)
uv run pytest -rs                  # unidade + integração (VCR; Testcontainers se houver Docker)
```

### Dashboard
```bash
uv run streamlit run dashboard/app.py                              # lê a gold no lake (precisa do .env)
uv run python -m gold.snapshot                                     # copia a gold para dados_locais/
uv run streamlit run dashboard/app.py -- --base dados_locais       # lê a cópia local (sem credenciais)
```
### Desafio da carteira
`uv run python -m carteira.construir` calcula as cinco carteiras (regras no [ADR-007](docs/adr/ADR-007-regras-do-desafio-da-carteira.md),
commitado antes do primeiro cálculo) e grava `gold_turma/carteira/group_id=23821/carteira.parquet` no contrato comum,
com taxa de venda de 15% e de 0%. Também roda dentro de `lakehouse.reprocessar`. Resultado até 10/12/2026, taxa 15%:
dólar parado +4,4% · CDI +1,3% · cesta de raras +1,3% (nenhuma das 10 cartas mais caras custava menos de R$ 100: ficou
em caixa) · própria (5 SIR) −10,8% · selado −17,5%. Detalhes em `docs/evidencias/desafio_carteira_2026-12-10.log`.

Abas: (1) altas e baixas com a decomposição carta × câmbio × cruzado, (2) selado × avulso, (3) coleções da turma
com a PTAX, (4) concentração do valor por raridade, (5) risco × retorno, (6) desafio da carteira com o placar da turma. Chave BRL/USD na barra lateral; filtros de
preço mínimo sempre em US$. Definições das métricas no [ADR-005](docs/adr/ADR-005-definicao-das-metricas-das-perguntas.md).

> **Ao ler a gold ou a silver pelo DuckDB**, use `hive_partitioning=false`: as pastas `group_id=<g>/` fazem o
> DuckDB substituir a coluna `group_id` pelo valor do caminho (na gold, que tem todas as coleções, isso troca o
> `group_id` de todas as linhas).

A silver é derivada: cada execução lê todo o bruto da coleção e regrava as 5 tabelas do contrato comum
(`colecao`, `produto`, `preco_diario`, `cambio_diario`, `cdi_diario`). Antes de gravar, cada Parquet é lido com o
DuckDB e o `DESCRIBE` é comparado com o contrato. Registros inválidos vão para
`silver/quarentena/group_id=23821/quarentena.parquet` (colunas `tabela`, `motivo`, `chave_raw`, `conteudo`).

### Agendamento
`.github/workflows/coleta_diaria.yml` roda às 22h UTC e de novo às 23h30 UTC (segunda chance; idempotente):
coleta o dia e, em seguida, reconstrói silver e gold (`lakehouse.reprocessar`).
Também pode ser disparado à mão em *Actions → Coleta diária → Run workflow*, com uma data opcional.
As credenciais vêm dos *repository secrets* `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION`, `S3_BUCKET`.

## Série de coleta
| Data (UTC) | Como | Observação |
|---|---|---|
| 03/11 a 29/11/2026 | arquivo diário do TCGCSV (`uv run python -m coleta.arquivo_tcgcsv`) | histórico anterior à coleta própria: só os preços da PRE, bytes originais, em `raw/tcgcsv_archive/`; cada data baixada uma única vez (registro em `docs/evidencias/arquivo_tcgcsv_registro.csv`). PTAX e CDI desses dias pelo coletor (`--data`, que não consulta o TCGCSV para dias passados). |
| 30/11/2026 | manual (curl) + coletor local | produtos e preços gravados à mão na reserva (`docs/evidencias/coleta_manual_2026-11-30.md`); groups, PTAX e CDI pelo coletor; segunda execução não alterou nada (`docs/evidencias/coleta_2026-11-30_*.log`). |
| 01/12 a 10/12/2026 | arquivo diário do TCGCSV (`--corrigir`) | **correção (ADR-006):** as coletas agendadas desses dias rodaram atrasadas e gravaram a publicação da véspera com a data do dia; a silver usa o arquivo histórico de cada data. As coletas com data errada continuam no bruto (`raw/tcgplayer/.../data=2026-12-01…10`), fora da silver. PTAX sem fechamento de 01, 04, 07, 08, 09 e 10/12 completada em `cotacao_fechamento.json`. Detalhes: `docs/evidencias/correcao_dezembro_2026-12-10.md`. |
| a partir de 11/12/2026 | GitHub Actions, 4 horários por dia | data pela publicação do TCGCSV (`last_updated.txt` gravado junto) |

### Dias sem coleta
Nenhum: a série vai de 03/11 a 10/12/2026 sem lacuna (02/12, não capturado pela coleta agendada, veio do arquivo histórico). Todo dia sem coleta será listado aqui com a data e o motivo; nenhum valor é inventado ou interpolado.

## Limites do dado
O `market_price` do TCGplayer vem de vendas recentes nos EUA, em dólar, sem separar condição, sem frete e sem taxas.
A PTAX é taxa de referência (sem spread nem IOF). A série é curta: descreve o período, não prevê preço nem recomenda compra.
