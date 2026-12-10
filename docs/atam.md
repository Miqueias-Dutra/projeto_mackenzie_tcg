# Validação ATAM — Pipeline PRE (group_id 23821)

Avaliação da arquitetura construída (coleta → bruto → silver → gold → dashboard e desafio), confrontando as decisões
(ADR-001 a ADR-009) com cenários de qualidade da persona (`docs/00_persona.md`) e dos objetivos
(`docs/01_objetivos_negocio.md`). Números medidos até 10/12/2026.

## 1. Drivers de negócio
| Driver | Pressão sobre a arquitetura |
|---|---|
| Prazo | Entrega em 12/12/2026; coleta própria começou em 30/11 → histórico precisou vir do arquivo do TCGCSV |
| Continuidade | A fonte só entrega a publicação do dia; dia perdido só se recupera pelo arquivo histórico |
| Repositório público | Nenhuma credencial pode ir para código ou histórico (limitador de nota) |
| Lake compartilhado | Não se apaga objeto; escrever fora do próprio prefixo ou fora do contrato prejudica a turma |
| Dependência dos colegas | P3, P5 e o placar dependem das silvers e da `gold_turma` de outras coleções |
| Custo | Sem servidor próprio: GitHub Actions + RustFS da turma + DuckDB em processo |

## 2. Utility tree
| Atributo | Refinamento | Cenário | Imp. × Dif. |
|---|---|---|---|
| Disponibilidade | Continuidade da série | C-01: TCGCSV responde 503 na execução diária | Alta × Média |
| Disponibilidade | Agendador | C-06: execução agendada atrasa horas (ocorreu em 01–10/12) | Alta × Alta |
| Integridade | Idempotência | C-02: coleta roda duas vezes no mesmo dia | Alta × Baixa |
| Integridade | Reprocessamento | C-07: regra muda e o histórico precisa ser refeito | Alta × Média |
| Segurança | Segredos | C-03: chave do RustFS aparece num commit | Alta × Média |
| Interoperabilidade | Contrato da silver | C-04: colega grava `market_price` como texto / lê nossa gold | Alta × Média |
| Exatidão | Câmbio | C-05: preço de sábado convertido com PTAX de segunda | Alta × Média |
| Exatidão | Desafio | C-08: composição da carteira usa preço de dia posterior | Alta × Média |
| Exatidão | Sensibilidade | C-09: hipótese de taxa de venda muda o vencedor do desafio | Média × Baixa |

## 3. Cenários de seis partes

### C-01 — continuidade da série (TCGCSV fora do ar)
- **Fonte:** agendador · **Estímulo:** TCGCSV responde 503 · **Artefato:** coletor diário · **Ambiente:** operação normal
- **Resposta:** repete com espera crescente (1, 2, 4, 8 s; 5 tentativas), registra a falha e sai com código ≠ 0; as
  execuções seguintes do dia tentam de novo (4 horários)
- **Medida:** a publicação do dia é gravada ou o dia vira lacuna declarada; 0 linhas inventadas
- **Evidência:** `test_http.py::test_esgota_tentativas_e_lanca_falha_sem_resposta_inventada`,
  `test_coletor.py::test_falha_no_tcgcsv_nao_grava_nada_inventado_e_nao_impede_bcb`

### C-02 — coleta repetida
- **Fonte:** reexecução manual ou agendada · **Estímulo:** coletor roda de novo para a mesma publicação · **Artefato:**
  gravador do bruto · **Ambiente:** bruto do dia já gravado
- **Resposta:** só lê `last-updated.txt`, vê a chave existente e não grava; se tentar, `HEAD` + `If-None-Match` recusam
- **Medida:** 0 objetos alterados (ETag igual), 1 requisição HTTP
- **Evidência:** `tests/integracao/test_gravador_raw.py::test_recusa_sobrescrita` (MinIO real),
  `test_coletor.py::test_segunda_coleta_da_mesma_publicacao_so_le_last_updated_e_nao_altera_nada`,
  `docs/evidencias/coleta_2026-11-30_segunda_execucao.log`

### C-03 — segredo versionado
- **Fonte:** aluno ou agente · **Estímulo:** credencial do RustFS colada em código, teste ou log · **Artefato:** repositório
  público · **Ambiente:** desenvolvimento
- **Resposta:** credenciais só por variável de ambiente (`config.carregar`), `.env` ignorado, secrets no Actions,
  mensagens de erro listam só os nomes das variáveis; busca no histórico antes da entrega
- **Medida:** 0 ocorrências da senha em `git log -p --all`
- **Evidência:** `test_config.py::test_falta_variavel_lista_o_nome_sem_vazar_valores`, `docs/evidencias/busca_segredos_2026-12-10.txt`

### C-04 — interoperabilidade com a turma
- **Fonte:** colega · **Estímulo:** lê nossa silver/gold, ou grava a dele com tipos diferentes · **Artefato:** silver,
  gold · **Ambiente:** lake compartilhado
- **Resposta:** silver conferida com `DESCRIBE` antes de gravar; leitura da turma com `union_by_name` e
  `hive_partitioning=false`; duplicata de colega não dobra na gold
- **Medida:** 100% das colunas do contrato com nome e tipo corretos; lote da gold aprovado com 13 coleções
- **Evidência:** `test_contrato_silver.py::test_toda_tabela_sai_com_nomes_e_tipos_do_contrato`,
  `test_lote.py::test_duplicata_na_silver_de_um_colega_nao_chega_dobrada_na_gold`, `docs/evidencias/silver_turma_2026-11-30.txt`

### C-05 — câmbio em fim de semana e feriado
- **Fonte:** calendário · **Estímulo:** preço de 10, 11 ou 12/10/2026 (sáb, dom, feriado) · **Artefato:** gold
  (`fato_preco_diario`) · **Ambiente:** reprocessamento
- **Resposta:** ASOF JOIN usa a PTAX de fechamento do último dia útil anterior (09/10); preço sem PTAX anterior fica sem BRL
- **Medida:** 0 linhas com `data_ptax > data`; BRL refazível à mão
- **Evidência:** `test_asof.py` (semana de 08 a 13/10), teste sobre o lote "PTAX posterior ao dia do preço"

### C-06 — agendador atrasado (ocorreu em 01–10/12/2026)
- **Fonte:** GitHub Actions · **Estímulo:** execução das 22h UTC roda horas depois, antes da publicação do dia seguinte ·
  **Artefato:** coletor · **Ambiente:** operação normal
- **Resposta:** a data da chave vem da publicação do TCGCSV (`last-updated.txt`, gravado como prova); PTAX do dia só é
  gravada com o boletim de fechamento
- **Medida:** 0 arquivos com data diferente da publicação a partir de 11/12; teste sobre o lote reprova dois dias seguidos
  idênticos na própria coleção
- **Evidência:** ADR-006, `test_coletor.py::test_execucao_atrasada_no_dia_seguinte_grava_com_a_data_da_publicacao`,
  `docs/evidencias/correcao_dezembro_2026-12-10.md`

### C-07 — reprocessamento após mudança de regra
- **Fonte:** aluno · **Estímulo:** regra muda (ex.: ADR-006 passou a preferir o arquivo histórico) · **Artefato:** silver,
  gold, `gold_turma` · **Ambiente:** histórico de 38 dias
- **Resposta:** `lakehouse.reprocessar` reconstrói tudo a partir do bruto, valida e regrava
- **Medida:** um comando; duas execuções produzem os mesmos dados; 0 duplicatas
- **Evidência:** ADR-002, `tests/integracao/test_reprocessar.py`, `docs/evidencias/reprocessar_correcao_2026-12-10.log`

### C-08 — desafio sem informação do futuro
- **Fonte:** cálculo da carteira · **Estímulo:** dias posteriores entram na silver · **Artefato:** `carteira.desafio` ·
  **Ambiente:** série crescendo todo dia
- **Resposta:** composição só com preços e PTAX de venda de 03/11; dias seguintes só avaliam
- **Medida:** composição idêntica com e sem dias posteriores
- **Evidência:** `test_carteira.py::test_sem_informacao_do_futuro`; ADR-007 commitado antes do cálculo (`55f147c`)

### C-09 — sensibilidade à taxa de venda
- **Fonte:** hipótese H-01 · **Estímulo:** taxa de venda do marketplace muda de 15% para 0% · **Artefato:** desafio e
  dashboard · **Ambiente:** resultado de 10/12/2026
- **Resposta:** resultado calculado e exibido com as duas taxas
- **Medida:** ver ponto de sensibilidade S-01
- **Evidência:** `docs/evidencias/desafio_carteira_2026-12-10.log`, aba "Desafio" do dashboard

## 4. Descobertas

### Pontos de sensibilidade
| ID | Decisão | Atributo | Observação |
|---|---|---|---|
| S-01 | Taxa de venda de 15% (H-01) | Exatidão do desafio | Própria: −10,8% com taxa × −1,8% sem; selado: −17,5% × −6,4%. A taxa explica a maior parte da perda; o ranking (dólar > CDI = cesta > própria > selado) não muda |
| S-02 | Data da chave do bruto (ADR-001 → ADR-006) | Exatidão / continuidade | Usar o relógio do agendador deslocou 9 de 10 dias em dezembro; usar a data da publicação elimina o problema |
| S-03 | Painel fixo contra o 1º dia nos índices (ADR-005) | Exatidão de P2/P3 | Sem o painel, produtos que entram ou saem criariam saltos falsos no índice |
| S-04 | `hive_partitioning=false` na leitura | Interoperabilidade | Com a detecção automática, o DuckDB troca o `group_id` de todas as linhas da gold pelo da pasta (bug encontrado e coberto por teste) |
| S-05 | Regra da cesta (R$ 100 por carta) | Significado do desafio | Na PRE nenhuma das 10 cartas mais caras cabe em R$ 100: a cesta vira CDI |

### Pontos de trade-off
| ID | Decisão | Melhora | Piora |
|---|---|---|---|
| T-01 | Reconstrução total a cada execução (ADR-002) | Corrigibilidade, idempotência | Custo cresce com a série |
| T-02 | Bruto imutável + não poder apagar (ADR-001) | Auditoria, rastreabilidade | Arquivos com data errada ficam no bruto para sempre (documentados, fora da silver) |
| T-03 | 4 execuções por dia (ADR-006/008) | Continuidade apesar do atraso | 4× mais execuções (3 delas só leem `last-updated.txt`) |
| T-04 | "Maior selado que cabe em R$ 1.000" (ADR-007) | Desafio com significado na PRE | Desvio documentado da regra literal |
| T-05 | Gold sobre a silver de toda a turma | P3, P5 e placar | Qualidade depende dos colegas (séries curtas ou paradas) |

### Riscos
| ID | Risco | Situação |
|---|---|---|
| R-01 | Colega para de coletar ou grava fora do contrato → P3/P5 incompletas | Ocorre (ex.: DRI parou em 15/11); a P3 mostra até onde cada série vai, sem completar |
| R-02 | `last-updated.txt` indisponível → sem data confiável | Mitigado: o dia vira lacuna, nada é gravado (teste) |
| R-03 | Arquivos com data errada no bruto confundirem quem ler o `raw/` direto | Mitigado: documentados no README, ADR-006 e evidências; a silver os ignora |
| R-04 | Credencial da turma é única e compartilhada; um vazamento dá acesso de escrita ao bucket | Aceito (decisão do professor); fora do nosso controle |
| R-05 | Volume do Railway apagado depois do semestre | Mitigado: backup local do bruto da PRE (`docs/evidencias/backup_raw_*.txt`) |

### Não-riscos
- Sobrescrita do bruto: recusada pelo código e pelo servidor (C-02, testado com MinIO real).
- Duplicação na silver/gold: reprocessamento determinístico e teste de chave repetida (C-07).
- Cotação do futuro: teste sobre o lote (C-05).

### Temas de risco
1. **Dependência de terceiros fora do nosso controle** (agendador do GitHub, colegas, disponibilidade do TCGCSV): a
   resposta foi sempre a mesma — detectar, não inventar, declarar a lacuna.
2. **Tempo como dado:** data da publicação, dia útil da PTAX e do CDI e "primeiro dia" do desafio concentraram os
   defeitos mais sérios do projeto.

## 5. Riscos aceitos e próximos experimentos
- Aceitos: R-04 (credencial única), T-02 (arquivos errados no bruto), séries curtas dos colegas.
- Experimentos possíveis: medir a taxa de venda real do TCGplayer por faixa de preço (refinar H-01); preço por condição
  (SKU) se a fonte passar a publicar; alertar quando uma coleção da turma parar de crescer.
