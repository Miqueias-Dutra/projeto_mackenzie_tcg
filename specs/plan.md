# Plano de arquitetura

## C4 — Nível 1: contexto

```mermaid
flowchart LR
  persona["Colecionador (persona)"]
  sist["Pipeline PRE<br/>(coletor, lakehouse, dashboard)"]
  tcg["TCGCSV<br/>(espelho do TCGplayer)"]
  bcb["Banco Central<br/>(PTAX e SGS/CDI)"]
  lake["RustFS da turma<br/>(bucket tcg, S3)"]
  colegas["Silvers dos colegas<br/>(outras coleções)"]
  gha["GitHub Actions<br/>(agendador)"]
  persona -->|"consulta o dashboard"| sist
  gha -->|"dispara 1x/dia"| sist
  sist -->|"HTTP GET JSON"| tcg
  sist -->|"HTTP GET JSON"| bcb
  sist -->|"grava raw/silver/gold da PRE"| lake
  colegas -->|"gravam as próprias partições"| lake
  sist -->|"lê silver da turma"| lake
```

## C4 — Nível 2: contêineres

```mermaid
flowchart TB
  subgraph gh["GitHub Actions (21h, 23h, 02h e 05h UTC)"]
    col["Coletor<br/>src/coleta"]
    rep["Reprocessamento<br/>src/lakehouse"]
  end
  subgraph local["Codespace / máquina do aluno"]
    dash["Dashboard Streamlit<br/>dashboard/app.py"]
    duck["DuckDB + httpfs<br/>(em processo)"]
  end
  subgraph lake["RustFS da turma — bucket tcg"]
    raw[("raw/ — imutável")]
    q[("silver/quarentena/")]
    silver[("silver/ — contrato comum")]
    gold[("gold/group_id=23821/")]
    gt[("gold_turma/carteira/")]
  end
  tcg["TCGCSV"] --> col
  bcb["BCB PTAX / SGS"] --> col
  col -->|"put se não existe"| raw
  raw --> rep
  rep -->|"inválidos"| q
  rep -->|"Parquet tipado"| silver
  silver -->|"curinga s3://tcg/silver/*"| rep
  rep --> gold
  rep --> gt
  dash --> duck
  duck --> gold
  duck --> silver
  duck --> gt
```

## Decisões principais

| Decisão | Requisitos | Tática | ADR |
|---|---|---|---|
| Chave do bruto determinada por coleção + data + nome fixo; gravação condicional (verifica existência e envia `If-None-Match: *`) | RF-02, RNF-01, RNF-07 | Idempotência; recusa de sobrescrita | ADR-001 |
| Repetição com espera crescente e pausa mínima entre chamadas | RF-01, RNF-04, RNF-05 | Retry com backoff; limitação de taxa | ADR-001 |
| Silver e gold derivadas, reconstruídas do bruto por um comando | RNF-02 | Separar fonte de verdade de visões derivadas | ADR-002 |
| Esquema estrela no DuckDB com fato de preço diário | RF-09..RF-17 | Modelagem dimensional | ADR-003 |
| ASOF JOIN para a última PTAX conhecida | RF-10 | Sem informação do futuro | ADR-004 |
| Definição operacional das métricas P1–P5 (painel fixo, um exemplar por carta) | RF-12..RF-17 | Regras explícitas e testáveis | ADR-005 |
| Data do bruto pela publicação da fonte; 4 horários por dia; correção de 01–10/12 pelo arquivo histórico | RF-01, RF-05 | Idempotência pela chave da publicação | ADR-006 |
| Agendamento no GitHub Actions; segredos em *repository secrets* | RF-01, RNF-03 | Vínculo em tempo de configuração | ADR-008 |
| Fonte: TCGCSV (espelho da API do TCGplayer), não a API oficial nem o site | RF-01, RF-05 | Fonte pública e estável, comum à turma | ADR-009 |
| Regras do desafio e carteira própria | RF-18, RF-19 | Composição só com o 1º dia | ADR-007 |
| Streaming (fila) fora do escopo | — | Persona consulta 1x/dia; fonte muda 1x/dia | — |

## Estrutura do código

```
src/
  config.py            # lê variáveis de ambiente (sem segredos no código)
  coleta/
    http.py            # cliente HTTP: User-Agent, pausa, retry com backoff
    fontes.py          # URLs e funções de busca TCGCSV / PTAX / CDI
    gravador_raw.py    # chave do bruto e gravação sem sobrescrita
    coletor.py         # orquestra a coleta do dia (CLI)
  silver/              # modelos Pydantic e construção da silver
  gold/                # SQL do esquema estrela e métricas
  carteira/            # desafio da carteira
  lakehouse/reprocessar.py
dashboard/app.py
tests/unidade/  tests/integracao/  tests/cassettes/
```

## Agendamento
Crons `0 21`, `0 23`, `0 2` e `0 5` (UTC): o GitHub atrasa o `schedule`, então o job roda várias vezes e grava a publicação do dia uma única vez (data pela `last-updated.txt` do TCGCSV, ADR-006).
O CDI de D só sai na manhã de D+1, por isso a janela de 10 dias: a coleta de D+1 traz o CDI de D.
