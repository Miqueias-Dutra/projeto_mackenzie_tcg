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

Próximos prompts seguirão o formato CREATE da Aula 01 (personagem, pedido, exemplos, ajustes, tipo de saída, extras).
