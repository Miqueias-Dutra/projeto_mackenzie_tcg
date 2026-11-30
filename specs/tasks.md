# Tarefas

Cada tarefa é pequena, atende um requisito e tem o teste que a verifica. Estado: ☐ a fazer · ◐ em andamento · ☑ feita.

## Fase 1 — Coleta e bruto
| ID | Tarefa | Requisito | Verificação | Estado |
|---|---|---|---|---|
| T-01 | Esqueleto do projeto: `pyproject.toml` (uv), `src/config.py` lendo variáveis de ambiente | RNF-03, RNF-08 | `tests/unidade/test_config.py` | ☑ |
| T-02 | Cliente HTTP com User-Agent, pausa ≥ 100 ms e retry com espera crescente | RF-01, RNF-04, RNF-05 | `tests/unidade/test_http.py` (dublê do transporte, relógio injetado) | ☑ |
| T-03 | Funções de busca TCGCSV (groups, products, prices), PTAX do dia e CDI em janela | RF-01, RF-03, RF-04 | `tests/integracao/test_fontes_vcr.py` (VCR) e `tests/unidade/test_fontes.py` (URLs) | ☑ |
| T-04 | Chave do bruto e gravador que recusa sobrescrita e chaves de outra coleção | RF-02, RNF-01, RNF-07 | `tests/unidade/test_gravador_raw.py` e `tests/integracao/test_gravador_raw.py::test_recusa_sobrescrita` (Testcontainers) | ◐ (integração roda no CI/Codespaces) |
| T-05 | CLI do coletor diário (`python -m coleta.coletor`), log de gravado/já existe/falha, código de saída | RF-01..RF-04, RNF-05 | `tests/unidade/test_coletor.py` | ☑ |
| T-06 | Workflow agendado no GitHub Actions com secrets | RF-01, RNF-03 | primeira execução registrada em `docs/evidencias/` | ◐ (aguarda 1ª execução agendada) |
| T-07 | Preenchimento do histórico pelo arquivo do TCGCSV (uma vez por data) | RF-05 | `tests/unidade/test_arquivo_tcgcsv.py` | ☐ |

## Fase 2 — Silver
| ID | Tarefa | Requisito | Verificação | Estado |
|---|---|---|---|---|
| T-08 | Modelos Pydantic das 5 tabelas do contrato | RF-06, RF-07 | `tests/unidade/test_modelos.py` | ☐ |
| T-09 | Parsers bruto → silver (produto: carta/selado, raridade, número; preço por acabamento; PTAX fechamento; CDI) | RF-06, RF-08 | `tests/unidade/test_parsers.py` | ☐ |
| T-10 | Quarentena com motivo e contagem no log | RF-07 | `tests/unidade/test_quarentena.py` | ☐ |
| T-11 | Gravação Parquet tipado e conferência do contrato com DESCRIBE | RF-06 | `tests/unidade/test_contrato_silver.py` | ☐ |

## Fase 3 — Gold
| ID | Tarefa | Requisito | Verificação | Estado |
|---|---|---|---|---|
| T-12 | Esquema estrela no DuckDB sobre a silver da turma | RF-09 | `tests/unidade/test_gold.py` | ☐ |
| T-13 | Conversão ASOF com teste da semana 09/10–13/10/2026 | RF-10 | `tests/unidade/test_asof.py` | ☐ |
| T-14 | Decomposição carta × câmbio × cruzado | RF-11 | `tests/unidade/test_decomposicao.py` | ☐ |
| T-15 | Comando único de reprocessamento sem duplicatas | RNF-02 | `tests/integracao/test_reprocessar.py` | ☐ |
| T-16 | Testes sobre o lote antes de publicar a gold (unicidade, consistência) | RF-09 | `tests/unidade/test_lote.py` | ☐ |

## Fase 4 — Dashboard e desafio
| ID | Tarefa | Requisito | Verificação | Estado |
|---|---|---|---|---|
| T-17 | Consultas das perguntas P1–P5 | RF-12..RF-16 | `tests/unidade/test_perguntas.py` | ☐ |
| T-18 | Dashboard Streamlit com BRL/USD, imagens e links | RF-12..RF-17 | captura em `docs/evidencias/` | ☐ |
| T-19 | ADR da carteira própria (commit antes do cálculo) | RF-18 | `git log` | ☐ |
| T-20 | Cinco carteiras e métricas (retorno, excesso sobre CDI, perda máxima, dias com preço carregado) | RF-18 | `tests/unidade/test_carteira.py` (inclui teste de "sem futuro") | ☐ |
| T-21 | Gravação em `gold_turma` e placar da turma | RF-19 | `tests/unidade/test_contrato_carteira.py` | ☐ |

## Fase 5 — Fechamento
| ID | Tarefa | Requisito | Verificação | Estado |
|---|---|---|---|---|
| T-22 | ATAM, ADRs restantes e matriz de rastreabilidade | todos | revisão | ☐ |
| T-23 | README do zero (clone limpo), lacunas declaradas, busca de segredos, backup do bruto | RNF-03, RNF-08 | `docs/evidencias/` | ☐ |
