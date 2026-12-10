# Especificação — Pipeline PRE (group_id 23821)

Formato dos critérios: **Dado / Quando / Então**. Cada requisito aponta para um objetivo de `docs/01_objetivos_negocio.md`.

## Requisitos funcionais

### Coleta e bruto
**RF-01 — Coleta diária do TCGCSV** (OBJ-01)
Dado o job agendado várias vezes por dia (o GitHub Actions pode atrasar o horário),
Quando ele executa,
Então lê `last-updated.txt` do TCGCSV, usa a **data de publicação** como data `D` da chave (ADR-006), grava o `last_updated.txt` junto e, se a publicação `D` ainda não estiver no bruto, busca `groups`, `{groupId}/products` e `{groupId}/prices` da categoria 3 com User-Agent `colecao-pre/1.0`, pausa ≥ 100 ms entre chamadas e repete falhas (timeout, 429, 5xx) com espera crescente, no máximo 5 tentativas.
E PTAX e CDI são coletados para o mesmo dia `D`. Se for pedido um dia diferente da publicação atual (`--data`), **não** consulta o TCGCSV (ele só entrega o preço de hoje; gravar com data passada seria dado inventado) e coleta apenas PTAX e CDI daquele dia.

**RF-02 — Bruto imutável** (OBJ-01, OBJ-06)
Dado uma resposta recebida no dia D,
Quando o gravador grava em `raw/tcgplayer/group_id=23821/data=D/{groups|products|prices}.json` (`groups.json` alimenta `silver/colecao` com nome, sigla e data de lançamento),
Então os bytes gravados são idênticos aos recebidos; e, se a chave já existir, o gravador **recusa** a gravação, registra "já existe" no log e não altera o objeto.

**RF-03 — PTAX no bruto** (OBJ-02)
Dado o dia D,
Quando o coletor consulta `CotacaoMoedaDia` (USD) da PTAX,
Então grava a resposta original com todos os boletins em `raw/bcb_ptax/group_id=23821/data=D/cotacao.json`, com a mesma regra de não sobrescrita. Se a resposta do próprio dia ainda não tem o boletim de fechamento (consulta antes das ~13h de Brasília), nada é gravado e a próxima execução tenta de novo; se a resposta já gravada não tem o fechamento de um dia útil, a consulta nova é gravada em `cotacao_fechamento.json`, ao lado (ADR-006). A API chama o boletim de fechamento de `"Fechamento PTAX"`; a silver o normaliza para `Fechamento`, como pede o contrato.

**RF-04 — CDI no bruto** (OBJ-05)
Dado o dia D,
Quando o coletor consulta a série SGS 12 na janela de D−10 a D,
Então grava a resposta original em `raw/bcb_cdi/group_id=23821/data=D/cdi.json`, com a mesma regra de não sobrescrita.

**RF-05 — Histórico anterior pelo arquivo do TCGCSV** (OBJ-01)
Dado uma data passada sem coleta própria e coberta pelo arquivo diário do TCGCSV,
Quando o script de preenchimento roda,
Então baixa `https://tcgcsv.com/archive/tcgplayer/prices-D.ppmd.7z` **uma única vez** (registro versionado em `docs/evidencias/arquivo_tcgcsv_registro.csv` com data, tamanho e SHA-256; o script recusa baixar de novo uma data registrada), extrai apenas o arquivo `prices` da categoria 3 e do group 23821, sem alterar os bytes, e grava em `raw/tcgcsv_archive/group_id=23821/data=D/prices.json`, marcado como fonte `tcgcsv_archive` na silver.
E não baixa datas que já têm coleta própria (`raw/tcgplayer/.../data=D/prices.json`) nem datas já gravadas em `raw/tcgcsv_archive/`.
E, quando existem para a mesma data o arquivo histórico e a coleta própria, a silver usa o arquivo histórico (corrige coletas gravadas com a data errada, ADR-006); um arquivo de preços idêntico ao do dia anterior vai para a quarentena com o motivo.

### Silver
**RF-06 — Silver no contrato comum** (OBJ-06)
Dado o bruto da coleção,
Quando a silver é construída,
Então existem `colecao`, `produto`, `preco_diario`, `cambio_diario` e `cdi_diario` em Parquet, nos caminhos e com as colunas e tipos mínimos do contrato comum, e o `DESCRIBE` no DuckDB confere nome e tipo de cada coluna.

**RF-07 — Validação e quarentena** (OBJ-01)
Dado um registro do bruto,
Quando ele falha no modelo Pydantic da tabela,
Então vai para `silver/quarentena/group_id=23821/quarentena.parquet` (colunas `tabela`, `motivo`, `chave_raw`, `conteudo`, no mesmo formato usado pelos colegas), não entra na silver, e a contagem aparece no log da execução.

**RF-08 — Nulo não é zero** (OBJ-02)
Dado um preço ausente na fonte,
Quando a silver é gravada,
Então o campo fica nulo e não entra em médias nem em variações.

### Gold
**RF-09 — Esquema estrela** (OBJ-04)
Dado a silver de todas as coleções do lake,
Quando a gold é construída no DuckDB,
Então existem `fato_preco_diario`, `dim_produto`, `dim_colecao`, `dim_data`, `dim_acabamento` e `fato_cambio_diario`, lidas com curinga sobre `silver/*/*`, gravadas em `gold/group_id=23821/`, com a ordem de raridade e a categoria de selado do ADR-003; e um teste sobre o lote reprova a publicação se a fato tiver chave (data, coleção, produto, acabamento) repetida, preço negativo, `data_ptax` posterior à data ou `market_price_brl` diferente de `market_price × cotacao_venda`.

**RF-10 — Conversão para reais sem futuro** (OBJ-02)
Dado um preço do dia D,
Quando é convertido para BRL,
Então usa a PTAX de fechamento de D ou do último dia útil anterior (ASOF JOIN), nunca posterior; o fato guarda `market_price_brl`, `cotacao_venda` e `data_ptax`.

**RF-11 — Decomposição do retorno** (OBJ-02)
Dado preços e cotações em dois dias,
Quando a variação em BRL é calculada,
Então é decomposta em efeito da carta, efeito do câmbio e efeito cruzado, com (1+r_brl) = (1+r_usd)(1+r_cambio).

### Dashboard
**RF-12 — P1: maiores altas e baixas** (OBJ-02) — Então mostra dois rankings de 10 cartas (> US$ 1 no primeiro dia, sem Code Card), com imagem, preço inicial/atual em BRL e a decomposição.
**RF-13 — P2: selado contra avulso** (OBJ-03) — Então mostra índices base 100 da média dos selados e da soma das cartas Double Rare+.
**RF-14 — P3: coleções da turma** (OBJ-04) — Então mostra o índice base 100 do valor de cada coleção, destacando a PRE, com a PTAX em índice no mesmo gráfico.
**RF-15 — P4: concentração de valor** (OBJ-04) — Então mostra barras 100% por raridade por coleção no último dia e o número de cartas que somam 80% do valor.
**RF-16 — P5: risco × retorno** (OBJ-04) — Então mostra dispersão retorno × volatilidade para cartas > US$ 5, cor por coleção, imagem no cursor.
**RF-17 — Chave BRL/USD, imagem e link** (OBJ-02) — Então cada painel alterna BRL/USD (filtros de preço mínimo sempre em USD), mostra as imagens e abre a página do produto no TCGplayer.

### Desafio
**RF-18 — Cinco carteiras** (OBJ-05)
Dado R$ 1.000 no primeiro dia de série,
Quando as carteiras `selado`, `cesta_raras`, `propria`, `dolar` e `cdi` são montadas e avaliadas,
Então usam unidades inteiras, PTAX de venda na compra e de compra na venda, taxa de venda parametrizada (padrão 15%), sobra em caixa rendendo CDI só em dia útil, último preço observado quando faltar preço (dia marcado), composição escolhida só com dados do primeiro dia.

**RF-19 — Resultado no contrato da turma** (OBJ-05, OBJ-06)
Então grava `gold_turma/carteira/group_id=23821/carteira.parquet` com `data DATE, group_id INTEGER, carteira VARCHAR, valor_brl DOUBLE, retorno_acumulado DOUBLE, taxa_venda DOUBLE`.

## Requisitos não funcionais

**RNF-01 — Idempotência da coleta** (OBJ-01): Dado que a coleta do dia já ocorreu, Quando roda de novo, Então nenhum objeto do bruto muda e a série não ganha duplicatas.
**RNF-02 — Reprocessamento** (OBJ-01): Dado o bruto, Quando `reprocessar` roda, Então silver e gold são reconstruídas com um único comando, e duas execuções produzem as mesmas contagens.
**RNF-03 — Segredos** (OBJ-06): Dado o repositório público, Quando qualquer commit é inspecionado, Então nenhuma credencial aparece; credenciais vêm só de variáveis de ambiente.
**RNF-04 — Respeito à fonte**: Dado uma execução diária, Então faz ≤ 10 requisições ao TCGCSV, com ≥ 100 ms entre elas.
**RNF-05 — Continuidade** (OBJ-01): Dado que a fonte responde 5xx, Quando o coletor esgota as tentativas, Então registra a falha com código de saída ≠ 0 e não grava nada inventado; o dia vira lacuna declarada.
**RNF-06 — Testabilidade**: Testes de unidade rodam sem rede; integração usa VCR para HTTP e Testcontainers (MinIO) para o storage.
**RNF-07 — Isolamento no lake** (OBJ-06): Dado qualquer gravação, Então a chave contém `group_id=23821`; o gravador recusa chaves de outra coleção.
**RNF-08 — Reprodutibilidade**: Dado um clone limpo com `.env` preenchido, Quando se seguem os comandos do README, Então a coleta chega ao dashboard e `pytest` passa.
