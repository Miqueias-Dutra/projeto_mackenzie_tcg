# Autoauditoria final contra o enunciado (prompt 11.1)

Executada em 10/12/2026, 23h30 UTC, sobre o HEAD `6ef3b03` do `main` local, com o prompt 11.1 do enunciado (registro em
`docs/prompts.md`). Fontes: arquivos do repositório, `git log`, `pytest`, `DESCRIBE` no DuckDB e leitura (somente
leitura) da partição `group_id=23821` no lake. Linhas citadas conferidas com `grep -n`.

| # | Item | Estado | Evidência | Lacuna |
|---|------|--------|-----------|--------|
| 1 | Artefatos SDD | cumprido | `AGENTS.md`; `docs/00_persona.md`; `docs/01_objetivos_negocio.md`; `specs/spec.md` (RF/RNF em Dado/Quando/Então); `specs/plan.md` (C4 nível 1 e 2 em Mermaid); `specs/tasks.md`; `docs/atam.md`; `docs/adr/ADR-001…009`; `docs/rastreabilidade.md`; `docs/prompts.md` | prompts registrados como "livre" (não CREATE) até o nº 16 — ver Suposições |
| 2 | Coleta: User-Agent, pausa, retry | cumprido | `src/coleta/http.py:49` (User-Agent), `:55` (pausa mínima), `:81` (espera exponencial); `.github/workflows/coleta_diaria.yml:7` (agendamento) | — |
| 3 | Bruto: chave, recusa de sobrescrita, teste | cumprido | `src/coleta/gravador_raw.py:29` (chave `raw/<fonte>/group_id=…/data=…/`), `:80` (verifica existência), `:84` (`IfNoneMatch="*"`); `tests/integracao/test_gravador_raw.py:50` (`test_recusa_sobrescrita`, MinIO em Testcontainers, verde no CI) | — |
| 4 | Silver: contrato, Pydantic, quarentena, nulo | cumprido | `src/silver/contrato.py:20` (colunas e tipos); `src/silver/modelos.py:47` (`PrecoDiario`), `:14` (preço opcional, nunca 0); `src/silver/escrita.py:52` (`conferir_contrato` com DESCRIBE); `src/silver/construir.py:141` (quarentena em `silver/quarentena/group_id=23821/`) | — |
| 5 | Gold: estrela sobre a turma + ADR | cumprido | `src/gold/construir.py:122` (`fato_preco_diario`), `:143` (testes sobre o lote); `docs/adr/ADR-003-esquema-estrela-na-gold.md`; lote aprovado com 13 coleções (`docs/evidencias/clone_limpo_2026-12-10.txt`) | — |
| 6 | Reprocessamento em um comando, sem duplicar | cumprido | `src/lakehouse/reprocessar.py:24`; `README.md:51`; `tests/integracao/test_reprocessar.py` (`test_reprocessar_duas_vezes_da_o_mesmo_resultado_sem_duplicar`) | — |
| 7 | Dashboard: cinco perguntas, imagem, link | cumprido | `dashboard/app.py:163` (`ImageColumn`), `:164` (`LinkColumn`), `:192` (rastreio até a `chave_raw`); `tests/unidade/test_dashboard.py` (BRL e USD) | imagens sem asserção automática (RF-17 parcial na matriz) |
| 8 | Testes: unidade sem rede, VCR, Testcontainers | cumprido | `tests/integracao/test_fontes_vcr.py:30` (cassetes VCR); `tests/integracao/test_gravador_raw.py:50` (Testcontainers); 128 aprovados + 2 pulados localmente (sem Docker), todos verdes no CI | — |
| 9 | Rastreabilidade: matriz e commits | cumprido | `docs/rastreabilidade.md` (27 linhas, 71 testes citados, todos existentes); 54 de 56 commits citam `T-xx` ou `docs(sdd)` | 2 commits de documentação sem `T-xx` (`docs: registra a mudança da quarentena…`, `docs(ADR-006): evidências…`) — só documentação |
| 10 | Ordem SDD | cumprido | `02d7f30` (spec, plano e tarefas, 30/11 19:41) antes de `84554ed` (primeiro código, 19:42); ADR-007 `55f147c` (10/12 19:59) antes de `9cc81f2` (cálculo das carteiras, 20:02); ADR-006 `2c37419` antes de `d37b0b1` (correção do coletor) | — |
| 11 | Segredos | cumprido | `.gitignore:2` (`.env`); `.github/workflows/coleta_diaria.yml:44` (`secrets.S3_SECRET_KEY`); `docs/evidencias/busca_segredos_2026-12-10.txt`: 0 `.env` versionado, 0 ocorrências da senha da turma em 56 commits | — |
| 12 | Lacunas da série no README | cumprido | `README.md:104` ("Dias sem coleta": nenhum; 03/11 a 10/12 sem lacuna); tabela "Série de coleta" declara a origem de cada período e a correção de 01–10/12 | — |
| 13 | Câmbio: PTAX/CDI no bruto, ASOF, teste fim de semana/feriado | cumprido | `src/coleta/coletor.py:78` (PTAX só com fechamento); `src/gold/construir.py:137` (`ASOF LEFT JOIN … p.data >= c.data`); `tests/unidade/test_asof.py:45` (10, 11 e 12/10/2026) | — |
| 14 | Desafio: unidades inteiras, PTAX compra/venda, taxa, 1º dia, gold_turma | cumprido | `src/carteira/desafio.py:48` (`math.floor`), `:52` (`compor` só com o 1º dia), `:96` (PTAX de compra na liquidação); `src/carteira/construir.py:106` (`gold_turma/carteira/group_id=…`); `tests/unidade/test_carteira.py:94` (`test_sem_informacao_do_futuro`) | — |

## Lacunas, por impacto
**Nenhuma aciona limitador** (pipeline roda do zero pelo README — `docs/evidencias/clone_limpo_2026-12-10.txt`; nenhum
segredo versionado; silver no contrato; nada inventado; especificação antes do código; a explicação do projeto depende do
aluno).

Lacunas sem limitador:
1. **Prompts não CREATE** (`docs/prompts.md`, 16 registros "livre"): os pedidos foram feitos em linguagem livre ao agente.
   O registro é fiel (é o histórico real, que o enunciado pede); os prompts 11.1 e 11.2 desta etapa seguem o CREATE.
2. **RF-17 parcial:** imagens das cartas sem asserção automática.
3. **2 commits de documentação sem `T-xx`.**
4. **Arquivos fora do nosso controle no lake:** 5 arquivos vazios em `tcg/quarentena/group_id=23821/` (raiz do bucket,
   antigos; o usuário da turma não pode apagar — pedido ao professor pendente) e 10 coletas com data errada em
   `raw/tcgplayer/group_id=23821/data=2026-12-01…10/` (imutáveis, documentadas no ADR-006 e fora da silver).
5. **Mentoria de 05/12:** não há registro de pendências do atendimento (`docs/pendencias_aula08.md` lista as pendências
   da autoauditoria e deixa a seção do atendimento para o aluno preencher).

## Suposições
- A data de corte desta auditoria é 10/12/2026; a coleta agendada continua depois dela (4 horários por dia).
- "Unidade sem rede" vale para `tests/unidade/`: os testes usam dublês de transporte HTTP e de S3; `tests/integracao/`
  usa VCR (sem rede depois de gravado) e Docker.
- Os 2 testes pulados localmente (sem Docker) foram considerados cumpridos pela execução verde no GitHub Actions.
