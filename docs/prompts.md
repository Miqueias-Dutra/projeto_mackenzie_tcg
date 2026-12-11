# Histórico de prompts

Agente: Claude Code (Claude Opus 5.5), na máquina do aluno. Registro em ordem, com o resultado de cada prompt.
Os prompts abaixo são os que foram de fato enviados; os que não seguiram o formato CREATE estão marcados assim.

| # | Data | Prompt (resumo fiel) | Formato | Resultado |
|---|---|---|---|---|
| 1 | 30/11/2026 | "Analise o trabalho que preciso apresentar, desenvolva um plano para construirmos o projeto" + link da página de direcionamentos | livre (não CREATE) | Plano em fases com datas até 12/12 |
| 2 | 30/11/2026 | "Quais são as dependências do projeto? Ferramentas, o que vamos usar?" | livre | Lista de bibliotecas e serviços |
| 3 | 30/11/2026 | "Analise tudo" + link da página da disciplina | livre | Leitura das Aulas 01, 07 e 08; pesos e limitadores; situação do bucket; plano revisado |
| 4 | 30/11/2026 | "Quais são as decisões que preciso tomar para você começar?" | livre | 6 decisões listadas |
| 5 | 30/11/2026 | Decisões: PRE; repositório `projeto_mackenzie_tcg`; GitHub Actions; preencher histórico; carteira própria depois; testes no Codespaces | livre | Escopo fechado |
| 6 | 30/11/2026 | "Antes de tudo quero reservar a minha coleção no rustfs" | livre | Coleta manual e reserva (ver `docs/evidencias/coleta_manual_2026-11-30.md`) |
| 7 | 30/11/2026 | "Secrets criadas" (autoriza início) | livre | Artefatos SDD (commit `02d7f30`) antes do código; depois T-01 a T-05 com testes, um commit por tarefa; coletor rodado duas vezes no lake (idempotência); workflows de coleta e testes (T-06) |
| 8 | 30/11/2026 | "Pode fazer o push" / "Pode enviar" | livre | Push; CI revelou imagem `minio/minio` removida do Docker Hub → troca pela imagem coolLabs fixada; CI verde com Testcontainers |
| 9 | 30/11/2026 | "Pode começar" (silver) | livre | Inspeção do bruto e da silver dos colegas (DESCRIBE); T-08, T-10, T-09, T-11, um commit por tarefa; silver da PRE gravada e lida pelo curinga da turma (`docs/evidencias/silver_*`) |
| 10 | 30/11/2026 | Questiona a pasta `quarentena/` criada na raiz do bucket; pede para mantê-la e depois movê-la para dentro da silver "igual os demais" | livre | Quarentena passa a ser `silver/quarentena/group_id=23821/quarentena.parquet` no formato do colega (tabela, motivo, chave_raw, conteudo); gravador recusa a raiz; os 5 arquivos vazios antigos não puderam ser apagados (403 AccessDenied) e dependem do professor |
| 11 | 30/11/2026 | "Siga, o que impede para a gold?" / "Pode baixar" | livre | Regras do arquivo lidas em tcgcsv.com/docs; correção do coletor para dia passado; T-07; 27 arquivos baixados uma vez (27 requisições); PTAX/CDI de 27 dias; silver com 28 dias (13.925 preços) |
| 12 | 30/11/2026 | "Pode enviar e seguir" (gold) | livre | ADR-003 e ADR-004 antes do código; T-12, T-13 (teste 09–13/10), T-14, T-16, T-15; gold no lake com 7 coleções e 37.336 preços, lote aprovado; prévia da P1 (`docs/evidencias/gold_previa_p1_2026-11-30.txt`) |
| 13 | 30/11/2026 | "Pode enviar e seguir" (dashboard) | livre | Teste instável do .7z corrigido; ADR-005; T-17 (consultas P1–P5) e T-18 (Streamlit); no navegador: leitura da gold trocava o group_id pelo da pasta (corrigido com `hive_partitioning=false` + teste de regressão) e barras da P4 não somavam 100% (NaN no empilhamento); seleção por clique trocada por lista "Ver carta" |
| 14 | 07/12/2026 | "Verifique o projeto e vamos retomar" | livre | Diagnóstico: execuções agendadas atrasadas gravaram a publicação da véspera com a data do dia (01–10/12) e PTAX sem fechamento |
| 15 | 10/12/2026 | "Corrija e me dê um plano do que falta" | livre | ADR-006; coletor pela data de publicação, 4 horários; silver prefere arquivo histórico; 10 arquivos de dezembro baixados com `--corrigir`; PTAX completada; série de 38 dias sem lacuna |
| 16 | 10/12/2026 | "Opção A" (carteira própria: 5 SIR mais baratas acima de US$ 20) | livre | ADR-007 commitado antes do cálculo; T-20 (cinco carteiras) e T-21 (gold_turma, placar, aba do desafio); perda máxima negativa e placar sem carteiras só em caixa, para seguir a convenção da turma |
| 17 | 10/12/2026 | "Me resuma o que o trabalho pede … analise novamente o portal" | livre | Portal sem alteração desde 28/11 (commits do repositório do professor); 5 lacunas identificadas |
| 18 | 10/12/2026 | "Crie um plano para cobrir todas nossas pendências, aplique ele e depois faça a mesma análise" | livre | ADR-002/008/009; ATAM completo; rastreio até a `chave_raw` no dashboard; README do zero; backup; clone limpo; busca de segredos |
| 19 | 10/12/2026 | Prompt **CREATE 11.2** do enunciado (matriz de rastreabilidade), executado pelo agente dentro do pedido nº 18 | CREATE | `docs/rastreabilidade.md` (27 linhas, 71 testes citados, todos existentes no `--collect-only`) |
| 20 | 10/12/2026 | Prompt **CREATE 11.1** do enunciado (autoauditoria), executado pelo agente dentro do pedido nº 18 | CREATE | `docs/auditoria_final.md` (14 itens cumpridos, nenhuma lacuna com limitador) |
| 21 | 10/12/2026 | "Ficou alguma micropendência antes do commit final?" | livre | ADR-001 marcado como parcialmente substituído pelo ADR-006; diagrama C4 e OBJ-01 atualizados |
| 22 | 10/12/2026 | Dúvidas sobre o `.env` e o comando `uv` no terminal do aluno | livre | `.env` criado pelo aluno e validado (sem exibir a senha); `uv` reinstalado pelo aluno com `pip install --user uv` |
| 23 | 10/12/2026 | "Pode corrigir" (placar) | livre | Dashboard lê só `gold_turma/carteira/*/carteira.parquet`, ignorando cópias antigas de colegas; teste cobrindo o caso |
| 24 | 10/12/2026 | "Criar entrega final" | livre | Tag anotada `entrega-final` no commit de fechamento do `main` |

Próximos prompts seguirão o formato CREATE da Aula 01 (personagem, pedido, exemplos, ajustes, tipo de saída, extras).
