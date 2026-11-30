# AGENTS.md — regras para agentes de código neste repositório

## Escopo
Pipeline de dados do projeto final de Data Collection and Storage (MBA Engenharia de Dados, Mackenzie):
coleta diária da coleção **SV: Prismatic Evolutions (PRE, group_id 23821)** no TCGCSV, PTAX e CDI do Banco Central,
gravação no RustFS da turma (bucket `tcg`), silver no contrato comum, gold dimensional no DuckDB e dashboard em Streamlit.

O agente trabalha **somente** dentro deste repositório e, no data lake, **somente** nos prefixos da própria coleção:
- escreve em `raw/*/group_id=23821/`, `silver/*/group_id=23821/`, `gold/group_id=23821/`, `gold_turma/carteira/group_id=23821/` (a quarentena fica em `silver/quarentena/group_id=23821/`, como a dos colegas);
- nunca cria pastas novas na raiz do bucket;
- pode **ler** qualquer prefixo do bucket `tcg` (silver dos colegas);
- nunca escreve no prefixo de outra coleção.

## Comandos permitidos
- `uv sync`, `uv run pytest`, `uv run ruff check .`, `uv run python -m ...` dos módulos de `src/`
- `uv run streamlit run dashboard/app.py`
- `git status`, `git diff`, `git log`, `git add`, `git commit`
- Leitura do lake (listar/ler) com as credenciais do `.env`

Pedem confirmação humana: `git push`, qualquer gravação manual no lake fora do coletor, mudanças em `.github/workflows/`.
Proibido: apagar objetos do lake, sobrescrever qualquer objeto em `raw/`, `git push --force`, reescrever histórico.

## Política de segredos
- Credenciais do RustFS da turma (`S3_ACCESS_KEY`, `S3_SECRET_KEY`) ficam **só** no `.env` local (ignorado pelo Git) e nos *secrets* do GitHub Actions.
- Nunca colocar segredo em código, teste, prompt registrado, log, captura de tela, issue ou commit.
- `.env.example` contém apenas nomes de variáveis e valores não secretos.
- Antes de cada entrega: rodar a busca de segredos da seção 12 do enunciado.

## Gates de cada etapa (SDD)
1. Persona (`docs/00_persona.md`) revisada antes dos objetivos.
2. Objetivos (`docs/01_objetivos_negocio.md`) revisados antes da spec.
3. Spec (`specs/spec.md`) com RF/RNF em Dado/Quando/Então antes do plano.
4. Plano (`specs/plan.md`) com C4 em Mermaid antes das tarefas.
5. Tarefas (`specs/tasks.md`) com requisito e teste antes de qualquer código.
6. Implementação: uma tarefa por vez, teste junto, commit citando a tarefa.
7. ATAM (`docs/atam.md`), ADRs (`docs/adr/`) e matriz (`docs/rastreabilidade.md`) atualizados ao fim.

Código que não está ligado a uma tarefa de `specs/tasks.md` não entra.

## Regras de dado
- `raw/` é imutável: o gravador confere se a chave existe e recusa a sobrescrita.
- Nulo não é zero. Nenhum valor é inventado ou interpolado na silver.
- Nenhuma cotação posterior ao dia do preço é usada.
- Silver segue exatamente os nomes e tipos do contrato comum da turma.

## Convenção de commits
`tipo(T-xx): descrição [RF-yy]` — tipos: `feat`, `fix`, `test`, `docs`, `chore`, `refactor`.
Artefatos SDD: `docs(sdd): ...`. Um commit faz uma coisa só.
Cada prompt enviado ao agente é registrado em `docs/prompts.md`.
