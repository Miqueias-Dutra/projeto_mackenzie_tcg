# ADR-008 — Agendamento no GitHub Actions com segredos em repository secrets

- **Status:** aceito (30/11/2026; registrado em 11/12/2026); horários revistos pelo ADR-006
- **Requisitos:** RF-01, RNF-03, RNF-05
- **Cenários ATAM:** C-03 (segredo versionado), C-06 (agendador atrasado)

## Contexto
A coleta precisa rodar uma vez por dia, depois da publicação do TCGCSV (~20h06 UTC), sem depender do computador do
aluno. O repositório é público: nenhuma credencial do RustFS da turma pode ir para o código ou para o histórico.
O enunciado aceita Railway ou GitHub Actions.

## Alternativas
1. **Cron no computador do aluno:** depende da máquina ligada; não é verificável pelo professor. **Descartada.**
2. **Railway (cron job):** consome o crédito do trial e adiciona um serviço a operar. **Descartada.**
3. **GitHub Actions (`schedule` + `workflow_dispatch`)**, credenciais em *repository secrets*. **Escolhida.**

## Decisão
- `.github/workflows/coleta_diaria.yml`: coleta (`coleta.coletor`) e reprocessamento (`lakehouse.reprocessar`), com
  `permissions: contents: read` e `concurrency` para não haver duas execuções ao mesmo tempo.
- Horários: 21h, 23h, 02h e 05h UTC (ADR-006: o `schedule` do GitHub atrasa; a idempotência pela data de publicação
  torna as execuções extras inofensivas).
- Segredos: `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION`, `S3_BUCKET` como *repository secrets*,
  expostos só como variáveis de ambiente do passo; o código lê de `config.carregar()` (tática "vínculo em tempo de
  configuração"). `.env` está no `.gitignore`; `.env.example` só tem nomes.
- `.github/workflows/testes.yml`: `ruff` e `pytest` (unidade, VCR e Testcontainers — o runner tem Docker) em todo push.

## Consequências
- (+) Execução verificável (histórico de runs público), sem custo, sem servidor.
- (+) Nenhum segredo no repositório (busca no histórico em `docs/evidencias/busca_segredos_*.txt`).
- (−) O horário do `schedule` não é garantido (até 14 h de atraso em 12/2026) — tratado no ADR-006.
- (−) Workflows agendados de repositórios sem atividade por 60 dias são pausados pelo GitHub; após a disciplina, a coleta
  para. Aceito: o escopo vai até a entrega.
