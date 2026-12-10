# Objetivos de negócio

| ID | Objetivo | Métrica de sucesso | Perguntas / desafio |
|---|---|---|---|
| OBJ-01 | Construir uma série diária de preços da PRE sem lacunas não declaradas | 1 publicação por dia desde 03/11/2026 até a entrega (03–29/11 e 01–10/12 pelo arquivo histórico do TCGCSV, 30/11 e a partir de 11/12 pela coleta própria — ADR-006); 100% dos dias sem coleta declarados no README; 0 valores inventados | base de todas |
| OBJ-02 | Mostrar o valor em reais de forma auditável, separando efeito da carta e efeito do câmbio | Todo valor em BRL refazível à mão com `market_price`, `cotacao_venda` e `data_ptax`; decomposição fecha (1+r_brl) = (1+r_usd)(1+r_cambio) com erro < 1e-9 | P1, P3 |
| OBJ-03 | Comparar selado com cartas avulsas dentro da PRE | Índices base 100 de selados e de cartas Double Rare+ calculados para todos os dias com preço | P2 |
| OBJ-04 | Comparar a PRE com as coleções da turma e mostrar concentração de valor e risco | Gold lida sobre a silver de todas as coleções disponíveis no lake; P3, P4 e P5 com todas as coleções que seguem o contrato | P3, P4, P5 |
| OBJ-05 | Responder se R$ 1.000 em cartas ou selados teriam rendido mais que dólar ou CDI | 5 carteiras avaliadas por dia pelo valor de liquidação, com e sem taxa de venda; resultado no contrato `gold_turma` | Desafio |
| OBJ-06 | Ser um bom vizinho no lake da turma | Silver 100% no contrato comum (DESCRIBE confere); 0 escritas fora do prefixo `group_id=23821` | P3, P5 da turma |

## Drivers
- **Prazo:** entrega em 12/12/2026, 23h59; mentoria em 05/12/2026. Coleta própria começou tarde (30/11/2026).
- **Continuidade:** a fonte só devolve o preço do dia; dia perdido não se recupera pela fonte diária.
- **Repositório público:** nenhum segredo pode ser versionado.
- **Dependência dos colegas:** P3 e P5 dependem de silvers de terceiros no contrato.

## Restrições
- Fonte principal: TCGCSV (sem chave), User-Agent próprio, ≥ 100 ms entre chamadas, ≤ 10.000 requisições/dia.
- PTAX e CDI pelas APIs públicas do Banco Central.
- Sem AWS; storage é o RustFS da turma (S3, path-style); execução agendada no GitHub Actions.
- Histórico anterior a 30/11/2026 só pelo arquivo diário do TCGCSV, uma vez por data, respeitando as regras de uso.

## Hipóteses (números sem fonte)
- H-01: taxa de venda do marketplace de 15% (parâmetro; sensibilidade avaliada no ATAM).
- H-02: um exemplar de cada carta representa o "valor da coleção" (definição da página de direcionamentos).
