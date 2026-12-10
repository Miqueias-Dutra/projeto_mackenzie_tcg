# Projeto Mackenzie TCG — Cartas Pokémon como ativo de coleção

Projeto final individual de **Data Collection and Storage** (MBA Engenharia de Dados, Mackenzie, 2026), feito em
Spec-Driven Development. Persona: um colecionador no Brasil que compra cartas e selados em dólar e quer saber onde o
dinheiro rende mais — em reais, separando o que veio da carta e o que veio do câmbio.

## Coleção escolhida
| Sigla | Coleção | groupId | Lançamento |
|---|---|---|---|
| **PRE** | SV: Prismatic Evolutions | **23821** | 17/01/2025 |

Reservada no RustFS da turma em 30/11/2026, por volta das 22h35 UTC, depois de conferir que
`tcg/raw/tcgplayer/group_id=23821/` não existia (`docs/evidencias/coleta_manual_2026-11-30.md`).

## O que o pipeline faz
```
TCGCSV (TCGplayer) ─┐                                    ┌─> silver/  (contrato comum da turma, Pydantic + quarentena)
BCB PTAX e CDI ─────┼─> coletor diário ─> raw/ (imutável) ┤
arquivo do TCGCSV ──┘   (GitHub Actions)                 └─> gold/    (esquema estrela no DuckDB, sobre a silver da turma)
                                                              └─> gold_turma/carteira/ (desafio)  ─> dashboard Streamlit
```
1. **Coleta** — 4 execuções por dia no GitHub Actions; a data vem da publicação do TCGCSV (`last-updated.txt`). Produtos e
   preços da PRE, PTAX de fechamento e CDI. User-Agent próprio, pausa entre chamadas, repetição com espera crescente.
2. **Bruto** — resposta original sem alteração em `tcg/raw/<fonte>/group_id=23821/data=AAAA-MM-DD/`; o gravador recusa
   sobrescrita (verificação + `If-None-Match`).
3. **Silver** — `colecao`, `produto`, `preco_diario`, `cambio_diario`, `cdi_diario` no contrato comum, conferidas com
   `DESCRIBE` antes de gravar; inválidos em `silver/quarentena/group_id=23821/quarentena.parquet`.
4. **Gold** — `fato_preco_diario`, `fato_cambio_diario`, `dim_produto`, `dim_colecao`, `dim_data`, `dim_acabamento`;
   reais pela última PTAX conhecida (ASOF JOIN); testes sobre o lote antes de publicar.
5. **Desafio** — cinco carteiras de R$ 1.000 em `gold_turma/carteira/group_id=23821/carteira.parquet`.
6. **Dashboard** — as cinco perguntas, o desafio e o placar da turma, em reais ou dólar.

## Como rodar do zero
Pré-requisitos: **Python 3.12+**, **[uv](https://docs.astral.sh/uv/)** e **Git**. Os testes de integração com
Testcontainers precisam de **Docker** (o GitHub Codespaces já tem; sem Docker eles são pulados com o motivo).

```bash
git clone https://github.com/Miqueias-Dutra/projeto_mackenzie_tcg.git
cd projeto_mackenzie_tcg
cp .env.example .env        # preencha S3_ACCESS_KEY e S3_SECRET_KEY com o par da turma (página da disciplina)
uv sync                     # instala as dependências travadas no uv.lock (e o Python 3.12, se faltar)
```

**1. Coletar a publicação do dia** (idempotente: rodar de novo não altera nada)
```bash
uv run python -m coleta.coletor
```
**2. Reconstruir silver, gold e desafio a partir do bruto** (um comando; `--seco` valida sem gravar)
```bash
uv run python -m lakehouse.reprocessar --seco
uv run python -m lakehouse.reprocessar
```
**3. Abrir o dashboard**
```bash
uv run python -m gold.snapshot                                  # copia a gold e a gold_turma para dados_locais/
uv run streamlit run dashboard/app.py -- --base dados_locais    # abre em http://localhost:8501
```
(`uv run streamlit run dashboard/app.py`, sem `--base`, lê direto do lake.)

**4. Rodar os testes**
```bash
uv run ruff check .
uv run pytest -rs
```

### Outros comandos
| Comando | Para quê |
|---|---|
| `uv run python -m coleta.coletor --data AAAA-MM-DD` | PTAX e CDI de um dia passado (não consulta o TCGCSV, que só tem a publicação atual) |
| `uv run python -m coleta.arquivo_tcgcsv --inicio … --fim … [--corrigir] [--seco]` | histórico pelo arquivo do TCGCSV, **uma única vez por data** (registro em `docs/evidencias/arquivo_tcgcsv_registro.csv`) |
| `uv run python -m silver.construir [--seco]` · `gold.construir` · `carteira.construir` | cada etapa do reprocessamento separada |
| `uv run python -m lakehouse.backup` | cópia local do bruto em `backup_raw/` (fora do Git) e listagem em `docs/evidencias/` |

### Agendamento
`.github/workflows/coleta_diaria.yml` roda às 21h, 23h, 02h e 05h UTC: coleta e `lakehouse.reprocessar`. Também roda à
mão em *Actions → Coleta diária → Run workflow*. Credenciais só nos *repository secrets* `S3_ENDPOINT`, `S3_ACCESS_KEY`,
`S3_SECRET_KEY`, `S3_REGION`, `S3_BUCKET` (ADR-008). `.github/workflows/testes.yml` roda `ruff` e `pytest` a cada push.

> **Ao ler a gold ou a silver pelo DuckDB**, use `hive_partitioning=false`: as pastas `group_id=<g>/` fazem o DuckDB
> substituir a coluna `group_id` pelo valor do caminho (na gold, que tem todas as coleções, isso troca o `group_id` de
> todas as linhas).

## Dashboard
Abas: (1) altas e baixas com a decomposição carta × câmbio × cruzado e o **rastreio de um número até a `chave_raw`**,
(2) selado × avulso, (3) coleções da turma com a PTAX, (4) concentração do valor por raridade, (5) risco × retorno,
(6) desafio da carteira com o placar da turma. Chave BRL/USD na barra lateral; filtros de preço mínimo sempre em US$.
Métricas definidas no [ADR-005](docs/adr/ADR-005-definicao-das-metricas-das-perguntas.md).

## Desafio da carteira
Regras no [ADR-007](docs/adr/ADR-007-regras-do-desafio-da-carteira.md), commitado antes do primeiro cálculo. Carteira
própria (opção A): R$ 200 em cada uma das 5 Special Illustration Rare mais baratas acima de US$ 20 em 03/11/2026.
Resultado de 03/11 a 10/12/2026, taxa de venda 15% (sem taxa entre parênteses): dólar parado +4,4% · CDI +1,3% ·
cesta de raras +1,3% (nenhuma das 10 cartas mais caras custava menos de R$ 100: ficou em caixa) · própria −10,8%
(−1,8%) · selado −17,5% (−6,4%). Detalhes em `docs/evidencias/desafio_carteira_2026-12-10.log`.

## Série de coleta
| Data (UTC) | Como | Observação |
|---|---|---|
| 03/11 a 29/11/2026 | arquivo diário do TCGCSV | histórico anterior à coleta própria: só os preços da PRE, bytes originais, em `raw/tcgcsv_archive/`; cada data baixada uma única vez. PTAX e CDI desses dias pelo coletor (`--data`). |
| 30/11/2026 | manual (curl) + coletor local | reserva da coleção (`docs/evidencias/coleta_manual_2026-11-30.md`); segunda execução não alterou nada (`docs/evidencias/coleta_2026-11-30_*.log`). |
| 01/12 a 10/12/2026 | arquivo diário do TCGCSV (`--corrigir`) | **correção (ADR-006):** as coletas agendadas rodaram atrasadas e gravaram a publicação da véspera com a data do dia; a silver usa o arquivo histórico de cada data. As coletas com data errada continuam no bruto (`raw/tcgplayer/.../data=2026-12-01…10`), fora da silver. PTAX sem fechamento de 01, 04, 07, 08, 09 e 10/12 completada em `cotacao_fechamento.json`. Detalhes: `docs/evidencias/correcao_dezembro_2026-12-10.md`. |
| a partir de 11/12/2026 | GitHub Actions, 4 horários por dia | data pela publicação do TCGCSV (`last_updated.txt` gravado junto) |

### Dias sem coleta
Nenhum: a série vai de 03/11 a 10/12/2026 sem lacuna (02/12, não capturado pela coleta agendada, veio do arquivo
histórico). Todo dia sem coleta será listado aqui com a data e o motivo; nenhum valor é inventado ou interpolado.

## Documentação (SDD)
| Artefato | Arquivo |
|---|---|
| Regras do agente | [`AGENTS.md`](AGENTS.md) |
| Persona e objetivos | [`docs/00_persona.md`](docs/00_persona.md), [`docs/01_objetivos_negocio.md`](docs/01_objetivos_negocio.md) |
| Especificação, plano (C4) e tarefas | [`specs/spec.md`](specs/spec.md), [`specs/plan.md`](specs/plan.md), [`specs/tasks.md`](specs/tasks.md) |
| ATAM e decisões | [`docs/atam.md`](docs/atam.md), [`docs/adr/`](docs/adr/) (ADR-001 a ADR-009) |
| Rastreabilidade | [`docs/rastreabilidade.md`](docs/rastreabilidade.md) |
| Autoauditoria e pendências | [`docs/auditoria_final.md`](docs/auditoria_final.md), [`docs/pendencias_aula08.md`](docs/pendencias_aula08.md) |
| Histórico de prompts | [`docs/prompts.md`](docs/prompts.md) |
| Evidências | [`docs/evidencias/`](docs/evidencias/) |

## Limites do dado
O `market_price` do TCGplayer vem de vendas recentes nos EUA, em dólar, sem separar condição, sem frete e sem taxas.
A PTAX é taxa de referência (sem spread nem IOF). A série é curta: descreve o período, não prevê preço nem recomenda compra.
