# Validação ATAM

> Em construção: preenchido ao fim de cada fase. Cenários iniciais registrados para guiar a implementação.

## Drivers de negócio
Prazo curto (entrega 12/12/2026), série que só cresce com coleta diária, repositório público, dependência das silvers da turma.

## Utility tree (inicial)
| Atributo | Refinamento | Cenário | Imp. × Dif. |
|---|---|---|---|
| Disponibilidade | Continuidade da série | C-01: TCGCSV responde 503 na execução diária | Alta × Média |
| Integridade | Idempotência | C-02: coleta roda duas vezes no mesmo dia | Alta × Baixa |
| Segurança | Segredos | C-03: chave do RustFS aparece num commit | Alta × Média |
| Interoperabilidade | Contrato da silver | C-04: colega grava `market_price` como texto | Alta × Média |
| Exatidão | Câmbio | C-05: preço de sábado convertido com PTAX de segunda | Alta × Média |

## Cenário C-06 — agendador atrasado (ocorreu em 01–10/12/2026)
- **Fonte:** GitHub Actions (`schedule`)
- **Estímulo:** a execução marcada para 22h UTC roda horas depois, antes da publicação do dia seguinte
- **Artefato:** coletor diário
- **Ambiente:** operação normal
- **Resposta:** a data da chave vem da publicação do TCGCSV (`last-updated.txt`); se a publicação já está no bruto, nada é gravado
- **Medida:** 0 arquivos com data diferente da publicação; teste sobre o lote reprova dois dias seguidos idênticos (ADR-006)

## Cenário C-01 — continuidade da série
- **Fonte:** agendador do job
- **Estímulo:** o TCGCSV responde 503 na execução das 22h UTC
- **Artefato:** coletor diário
- **Ambiente:** operação normal
- **Resposta:** o coletor repete com espera crescente (até 5 tentativas) e registra a falha
- **Medida:** a coleta do dia é gravada até 23h59 UTC ou o dia aparece como lacuna no log e no README; nenhuma linha é inventada

## Cenário C-02 — coleta repetida
- **Fonte:** aluno ou reexecução manual do workflow
- **Estímulo:** o coletor roda de novo no mesmo dia
- **Artefato:** gravador do bruto
- **Ambiente:** bruto do dia já gravado
- **Resposta:** recusa a sobrescrita e registra "já existe"
- **Medida:** 0 objetos alterados (ETag igual antes e depois); 0 linhas duplicadas na silver
