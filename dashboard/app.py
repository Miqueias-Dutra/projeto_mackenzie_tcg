"""Dashboard do colecionador (T-18, RF-12..RF-17).

Rodar:
    uv run streamlit run dashboard/app.py                      # lê a gold no lake (.env com as credenciais)
    uv run streamlit run dashboard/app.py -- --base dados_locais   # lê uma cópia local (gold.snapshot)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gold import perguntas as q

# Paleta categórica validada (ordem fixa; a cor segue a coleção, nunca o ranking).
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
# Sequencial (um matiz, claro → escuro), a partir do passo 250 para manter contraste com a superfície clara.
AZUL_SEQ = ["#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf", "#184f95", "#0d366b"]
TINTA, TINTA_2, MUDO, GRADE, EIXO, SUPERFICIE = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"
NEUTRO = "#898781"
GROUP_ID = 23821

st.set_page_config(page_title="Arquivo do colecionador — PRE", page_icon="🃏", layout="wide")


def _args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=None, help="pasta local com gold/group_id=<g>/ (sem credenciais)")
    return p.parse_args(sys.argv[1:])


@st.cache_resource(show_spinner="Lendo a gold…")
def conexao(base: str | None):
    import duckdb

    if base:
        con = duckdb.connect()
        raiz = Path(base).resolve().as_posix()
    else:
        from config import carregar
        from gold.conexao import conectar

        cfg = carregar()
        con = conectar(cfg)
        raiz = f"s3://{cfg.s3_bucket}"
    from gold.conexao import carregar_gold

    carregar_gold(con, raiz, GROUP_ID)
    q.preparar(con)
    # Desafio (T-21): resultado da turma no contrato gold_turma e a composição da própria carteira.
    # Só o arquivo do contrato (carteira.parquet): colegas podem deixar cópias antigas na própria pasta.
    for tabela, caminho in (("turma_carteira", f"{raiz}/gold_turma/carteira/*/carteira.parquet"),
                            ("carteira_composicao", f"{raiz}/gold/group_id={GROUP_ID}/carteira_composicao.parquet")):
        try:
            con.execute(f"CREATE OR REPLACE TABLE {tabela} AS SELECT * FROM "
                        f"read_parquet('{caminho}', union_by_name=true, hive_partitioning=false)")
        except duckdb.Error:
            pass  # desafio ainda não calculado: a aba avisa
    return con


def dinheiro(valor: float | None, moeda: str) -> str:
    if valor is None or pd.isna(valor):
        return "—"
    if moeda == "BRL":
        return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"US$ {valor:,.2f}"


def pct(valor: float | None) -> str:
    return "—" if valor is None or pd.isna(valor) else f"{valor:+.1%}".replace(".", ",")


def taxa(valor: float | None) -> str:
    return "—" if valor is None or pd.isna(valor) else f"{valor:.1%}".replace(".", ",")


def layout(fig: go.Figure, titulo_y: str, altura: int = 420) -> go.Figure:
    fig.update_layout(
        height=altura, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor=SUPERFICIE, plot_bgcolor=SUPERFICIE,
        font=dict(color=TINTA_2, size=13), hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=TINTA_2)),
        hoverlabel=dict(bgcolor="#ffffff", font_color=TINTA),
    )
    fig.update_xaxes(showgrid=False, linecolor=EIXO, tickfont=dict(color=MUDO))
    fig.update_yaxes(title=titulo_y, gridcolor=GRADE, zeroline=False, linecolor=EIXO, tickfont=dict(color=MUDO),
                     title_font=dict(color=MUDO))
    return fig


def cores_colecoes(con) -> dict[str, str]:
    """Cor fixa por coleção: a PRE (do aluno) no slot 1; as demais por group_id, sempre na mesma ordem."""
    siglas = [r[0] for r in con.execute(
        "SELECT sigla FROM dim_colecao ORDER BY group_id <> ?, group_id", [GROUP_ID]).fetchall()]
    return {s: SERIES[i % len(SERIES)] for i, s in enumerate(siglas)}


args = _args()
try:
    con = conexao(args.base)
except Exception as erro:  # noqa: BLE001 — mostra o motivo na tela em vez de um traceback
    st.error(f"Não consegui ler a gold: {erro}. Confira o .env ou rode `uv run python -m gold.snapshot` e use "
             "`-- --base dados_locais`.")
    st.stop()

colecao = con.execute("SELECT nome, sigla, data_lancamento FROM dim_colecao WHERE group_id = ?",
                      [GROUP_ID]).fetchone()
inicio, fim, dias = con.execute("SELECT min(data), max(data), count(DISTINCT data) FROM fato_preco_diario "
                                "WHERE group_id = ?", [GROUP_ID]).fetchone()
ptax = con.execute("SELECT data_ptax, cotacao_venda FROM fato_cambio_diario WHERE cotacao_venda IS NOT NULL "
                   "ORDER BY data DESC LIMIT 1").fetchone()
n_colecoes = con.execute("SELECT count(*) FROM dim_colecao").fetchone()[0]
CORES = cores_colecoes(con)

with st.sidebar:
    st.header("Filtros")
    moeda = st.radio("Moeda", ["BRL", "USD"], horizontal=True,
                     help="Valores em reais usam a PTAX de venda do dia (ou do último dia útil anterior).")
    minimo_p1 = st.number_input("P1 · preço mínimo no 1º dia (US$)", 0.0, 1000.0, 1.0, 0.5,
                                help="Filtro sempre em dólar, para a lista não mudar com o câmbio.")
    minimo_p5 = st.number_input("P5 · preço mínimo no 1º dia (US$)", 0.0, 1000.0, 5.0, 1.0)
    st.caption(f"Fonte: TCGplayer via TCGCSV · PTAX e CDI do Banco Central · gold "
               f"{'local' if args.base else 'do lake da turma'}.")

st.title(f"{colecao[0]} ({colecao[1]})")
st.caption("Cartas Pokémon como ativo de coleção · evidência do período, não previsão nem recomendação de compra.")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Série de preços", f"{dias} dias", f"{inicio:%d/%m} a {fim:%d/%m/%Y}", delta_color="off")
c2.metric("PTAX de venda", dinheiro(ptax[1], "BRL"), f"boletim de {ptax[0]:%d/%m/%Y}", delta_color="off")
c3.metric("Coleções da turma", n_colecoes)
c4.metric("Lançamento da coleção", f"{colecao[2]:%d/%m/%Y}", f"{(fim - colecao[2]).days} dias até {fim:%d/%m}",
          delta_color="off")

abas = st.tabs(["1 · Altas e baixas", "2 · Selado × avulso", "3 · Coleções da turma", "4 · Onde está o valor",
                "5 · Risco × retorno", "6 · Desafio da carteira", "Sobre os dados"])

# ---------------------------------------------------------------- P1
with abas[0]:
    st.subheader("Quais cartas da minha coleção mais valorizaram e mais desvalorizaram desde o início da coleta?")
    altas, baixas = q.p1_rankings(con, GROUP_ID, moeda, 10, minimo_p1)
    st.caption(f"Variação {'em reais' if moeda == 'BRL' else 'em dólar'} entre "
               f"{inicio:%d/%m} e {fim:%d/%m}, por carta e acabamento, só cartas acima de US$ {minimo_p1:g} no "
               "1º dia. Em reais, a variação é dividida em efeito da carta, do câmbio e cruzado.")
    ini, fim_col = ("brl_inicial", "brl_final") if moeda == "BRL" else ("usd_inicial", "usd_final")

    def tabela_p1(df: pd.DataFrame) -> None:
        mostrar = pd.DataFrame({
            "Carta": df["image_url"], "Nome": df["nome"], "Acabamento": df["acabamento"],
            "Inicial": df[ini].map(lambda v: dinheiro(v, moeda)), "Atual": df[fim_col].map(lambda v: dinheiro(v, moeda)),
            "Variação": df["variacao"].map(pct),
            "Carta (US$)": df["efeito_carta"].map(pct), "Câmbio": df["efeito_cambio"].map(pct),
            "Cruzado": df["efeito_cruzado"].map(pct), "TCGplayer": df["url"],
        })
        if moeda == "USD":
            mostrar = mostrar.drop(columns=["Carta (US$)", "Câmbio", "Cruzado"])
        st.dataframe(mostrar, hide_index=True, width="stretch", row_height=64, column_config={
            "Carta": st.column_config.ImageColumn("Carta", width="small"),
            "TCGplayer": st.column_config.LinkColumn("Página", display_text="abrir"),
        })

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**10 maiores altas**")
        tabela_p1(altas)
    with col_b:
        st.markdown("**10 maiores quedas**")
        tabela_p1(baixas)

    if moeda == "BRL":
        st.markdown("**De onde veio a variação em reais** (pontos percentuais)")
        dec = pd.concat([altas.head(5), baixas.head(5)]).drop_duplicates(["product_id", "acabamento"])
        rotulos = dec["nome"].str.slice(0, 32) + " · " + dec["acabamento"]
        fig = go.Figure()
        for coluna, nome, cor in [("efeito_carta", "Carta (preço em dólar)", SERIES[0]),
                                  ("efeito_cambio", "Câmbio (dólar)", SERIES[1]),
                                  ("efeito_cruzado", "Cruzado", SERIES[2])]:
            fig.add_bar(y=rotulos, x=dec[coluna] * 100, name=nome, orientation="h", marker_color=cor,
                        marker_line=dict(color=SUPERFICIE, width=2),
                        hovertemplate="%{y}<br>" + nome + ": %{x:+.2f} p.p.<extra></extra>")
        fig.update_layout(barmode="relative")
        layout(fig, "", altura=420).update_layout(hovermode="closest")
        fig.update_xaxes(title="p.p.", showgrid=True, gridcolor=GRADE, zeroline=True, zerolinecolor=EIXO)
        fig.update_yaxes(autorange="reversed", title=None)
        st.plotly_chart(fig, width="stretch")

    with st.expander("Rastrear um número até o arquivo bruto"):
        st.caption("Escolha uma carta dos rankings: aparecem as duas linhas da `fato_preco_diario` usadas na variação, "
                   "com a cotação aplicada e a `chave_raw` do arquivo original no lake.")
        rastreaveis = pd.concat([altas, baixas]).drop_duplicates(["product_id", "acabamento"]).reset_index(drop=True)
        if not rastreaveis.empty:
            escolha = st.selectbox("Carta", range(len(rastreaveis)), key="rastreio",
                                   format_func=lambda i, r=rastreaveis: f"{r.loc[i, 'nome']} · {r.loc[i, 'acabamento']} "
                                                         f"({pct(r.loc[i, 'variacao'])})")
            alvo = rastreaveis.loc[escolha]
            sql = (f"SELECT data, market_price, data_ptax, cotacao_venda, market_price_brl, fonte, chave_raw\n"
                   f"FROM fato_preco_diario\nWHERE group_id = {GROUP_ID} AND product_id = {int(alvo['product_id'])} "
                   f"AND acabamento = '{alvo['acabamento']}'\n  AND data IN ('{alvo['data_inicial']:%Y-%m-%d}', "
                   f"'{alvo['data_final']:%Y-%m-%d}')\nORDER BY data")
            linhas = con.execute(sql).df()
            st.dataframe(linhas, hide_index=True, width="stretch")
            if len(linhas) == 2:
                p0, p1 = linhas["market_price"]
                b0, b1 = linhas["market_price_brl"]
                st.markdown(f"Variação em reais = {b1:,.2f} ÷ {b0:,.2f} − 1 = **{pct(b1 / b0 - 1)}** · "
                            f"em dólar = {p1:,.2f} ÷ {p0:,.2f} − 1 = {pct(p1 / p0 - 1)}. "
                            "Cada `chave_raw` é o arquivo do dia em `tcg/` no RustFS da turma.")
            st.code(sql, language="sql")

# ---------------------------------------------------------------- P2
with abas[1]:
    st.subheader("Na minha coleção, o produto selado guardou valor melhor que as cartas avulsas?")
    df2 = q.p2_selado_vs_avulso(con, GROUP_ID, moeda)
    st.caption("Índice base 100 no primeiro dia: média do preço dos selados × soma do preço das cartas Double Rare "
               "em diante (um exemplar de cada). Cada dia compara só os itens com preço também no 1º dia.")
    fig = go.Figure()
    for i, (serie, g) in enumerate(df2.groupby("serie", sort=False)):
        fig.add_scatter(x=g["data"], y=g["indice"], name=serie, mode="lines", line=dict(width=2, color=SERIES[i]),
                        customdata=g["itens"], hovertemplate="%{y:.1f} (%{customdata} itens)<extra>" + serie + "</extra>")
        fig.add_annotation(x=g["data"].iloc[-1], y=g["indice"].iloc[-1], text=f"{g['indice'].iloc[-1]:.1f}",
                           showarrow=False, xanchor="left", xshift=6, font=dict(color=TINTA_2))
    fig.add_hline(y=100, line=dict(color=EIXO, width=1, dash="dot"))
    st.plotly_chart(layout(fig, "índice (1º dia = 100)"), width="stretch")
    ultimo = df2.sort_values("data").groupby("serie").tail(1).set_index("serie")["indice"]
    if len(ultimo) == 2:
        sel, rar = ultimo.get("Selados (média)"), ultimo.get("Cartas Double Rare+ (soma)")
        melhor = "os selados" if sel > rar else "as cartas Double Rare+"
        st.info(f"No período, **{melhor}** guardaram valor melhor: selados {pct(sel / 100 - 1)} × cartas "
                f"{pct(rar / 100 - 1)} ({'em reais' if moeda == 'BRL' else 'em dólar'}).")

# ---------------------------------------------------------------- P3
with abas[2]:
    st.subheader("Qual coleção da turma valorizou mais no período?")
    df3 = q.p3_colecoes(con, moeda)
    st.caption("Valor da coleção = soma de um exemplar de cada carta (sem Code Card), em índice base 100 no primeiro "
               "dia de cada coleção. A linha tracejada é a PTAX em índice. Cada série vai até onde o colega coletou.")
    fig = go.Figure()
    for serie, g in df3.groupby("serie", sort=False):
        e_ptax, e_minha = serie == "PTAX (dólar)", serie == colecao[1]
        fig.add_scatter(
            x=g["data"], y=g["indice"], name=serie + (" (minha)" if e_minha else ""), mode="lines",
            line=dict(width=3 if e_minha else (1.5 if e_ptax else 2), dash="dash" if e_ptax else "solid",
                      color=NEUTRO if e_ptax else CORES.get(serie, NEUTRO)),
            opacity=1 if (e_minha or e_ptax) else 0.75,
            hovertemplate="%{y:.1f}<extra>" + serie + "</extra>")
    fig.add_hline(y=100, line=dict(color=EIXO, width=1, dash="dot"))
    st.plotly_chart(layout(fig, "índice (1º dia de cada coleção = 100)", 460), width="stretch")
    resumo = (df3[df3.serie != "PTAX (dólar)"].sort_values("data").groupby("serie")
              .agg(primeiro=("data", "min"), ultimo=("data", "max"), indice=("indice", "last")).reset_index())
    resumo = resumo.sort_values("indice", ascending=False)
    st.dataframe(pd.DataFrame({
        "Coleção": resumo["serie"], "Desde": resumo["primeiro"].dt.strftime("%d/%m"),
        "Até": resumo["ultimo"].dt.strftime("%d/%m"), "Variação": (resumo["indice"] / 100 - 1).map(pct),
    }), hide_index=True, width="content")

# ---------------------------------------------------------------- P4
with abas[3]:
    st.subheader("Onde está concentrado o valor de cada coleção?")
    part, oitenta = q.p4_concentracao(con, moeda)
    st.caption("Último dia de cada coleção: participação de cada raridade no valor total (um exemplar de cada carta, "
               "sem Code Card) e quantas cartas somam 80% do valor.")
    # Raridades agrupadas nos 8 níveis do ADR-003: um tom sequencial por nível (claro = comum, escuro = rara).
    nomes_nivel = {1: "Common", 2: "Uncommon", 3: "Rare", 4: "Double Rare / ACE SPEC", 5: "Illustration Rare",
                   6: "Ultra Rare e similares", 7: "Special Illustration Rare", 8: "Hyper Rare"}
    part = part.assign(nivel=part["nivel_raridade"].fillna(0).astype(int),
                       grupo=part["nivel_raridade"].map(nomes_nivel).fillna("Sem raridade"))
    detalhe = part.groupby(["sigla", "nivel"])["raridade"].apply(lambda r: ", ".join(r)).rename("detalhe")
    agrupado = part.groupby(["sigla", "nivel", "grupo"], as_index=False)["participacao"].sum().join(
        detalhe, on=["sigla", "nivel"])
    siglas = sorted(part["sigla"].unique(), key=lambda s: (s != colecao[1], s))
    fig = go.Figure()
    for nivel, grupo in sorted(agrupado[["nivel", "grupo"]].drop_duplicates().itertuples(index=False)):
        g = agrupado[agrupado.nivel == nivel].set_index("sigla").reindex(siglas)
        cor = NEUTRO if nivel == 0 else AZUL_SEQ[nivel - 1]
        fig.add_bar(x=siglas, y=g["participacao"].fillna(0) * 100,  # sem a raridade = 0 (NaN quebra o empilhamento)
                    name=grupo, marker_color=cor, marker_line=dict(color=SUPERFICIE, width=2),
                    customdata=g["detalhe"].fillna("—"),
                    hovertemplate="%{x} · " + grupo + ": %{y:.1f}%<br>%{customdata}<extra></extra>")
    fig.update_layout(barmode="stack")
    layout(fig, "% do valor da coleção", 480).update_layout(hovermode="closest", legend=dict(traceorder="reversed"))
    col_g, col_t = st.columns([3, 1])
    with col_g:
        st.plotly_chart(fig, width="stretch")
    with col_t:
        st.markdown("**Cartas que somam 80% do valor**")
        st.dataframe(pd.DataFrame({
            "Coleção": oitenta["sigla"], "Cartas": oitenta["cartas_80"].astype(str) + " de " + oitenta["cartas"].astype(str),
            "Valor total": oitenta["valor_total"].map(lambda v: dinheiro(v, moeda)),
        }), hide_index=True, width="stretch")

# ---------------------------------------------------------------- P5
with abas[4]:
    st.subheader("Quais cartas da turma deram mais retorno para o risco assumido?")
    df5 = q.p5_risco_retorno(con, moeda, minimo_p5)
    st.caption(f"Cartas acima de US$ {minimo_p5:g} no 1º dia da coleção. Retorno no período × volatilidade "
               "(desvio-padrão dos retornos diários). Passe o cursor num ponto ou escolha a carta abaixo do gráfico.")
    fig = go.Figure()
    for sigla, g in df5.groupby("sigla", sort=False):
        fig.add_scatter(
            x=g["volatilidade"] * 100, y=g["retorno"] * 100, mode="markers", name=sigla,
            marker=dict(size=10 if sigla == colecao[1] else 8, color=CORES.get(sigla, NEUTRO),
                        line=dict(color=SUPERFICIE, width=2)),
            customdata=g[["nome", "acabamento", "product_id"]].values,
            hovertemplate="%{customdata[0]} · %{customdata[1]}<br>retorno %{y:+.1f}% · volatilidade %{x:.1f}%"
                          "<extra>" + sigla + "</extra>")
    fig.add_hline(y=0, line=dict(color=EIXO, width=1))
    layout(fig, "retorno no período (%)", 520).update_layout(hovermode="closest")
    fig.update_xaxes(title="volatilidade diária (%)", title_font=dict(color=MUDO))
    st.plotly_chart(fig, width="stretch")
    if not df5.empty:
        opcoes = df5.sort_values("retorno", ascending=False).reset_index(drop=True)
        rotulos = (opcoes["nome"] + " · " + opcoes["acabamento"] + " · " + opcoes["sigla"] + " (" +
                   opcoes["retorno"].map(pct) + ")").tolist()
        escolha = st.selectbox("Ver carta", range(len(opcoes)), format_func=lambda i: rotulos[i])
        carta = opcoes.iloc[escolha]
        a, b = st.columns([1, 4])
        a.image(carta["image_url"], width=140)
        b.markdown(f"**{carta['nome']}** · {carta['acabamento']} · {carta['sigla']}  \n"
                   f"Retorno {pct(carta['retorno'])} · volatilidade {taxa(carta['volatilidade'])}  \n"
                   f"[Abrir no TCGplayer]({carta['url']})")
    with st.expander("Tabela (com imagens)"):
        st.dataframe(pd.DataFrame({
            "Carta": df5["image_url"], "Nome": df5["nome"], "Coleção": df5["sigla"], "Acabamento": df5["acabamento"],
            "Retorno": df5["retorno"].map(pct), "Volatilidade": df5["volatilidade"].map(taxa),
            "TCGplayer": df5["url"],
        }), hide_index=True, width="stretch", row_height=64, column_config={
            "Carta": st.column_config.ImageColumn("Carta", width="small"),
            "TCGplayer": st.column_config.LinkColumn("Página", display_text="abrir")})

# ---------------------------------------------------------------- Sobre
with abas[5]:
    st.subheader("Com R$ 1.000 em 03/11, onde o colecionador teria terminado com mais dinheiro?")
    tem_desafio = bool(con.execute("SELECT count(*) FROM duckdb_tables() WHERE table_name = 'turma_carteira'"
                                   ).fetchone()[0])
    if not tem_desafio:
        st.warning("O desafio ainda não foi calculado. Rode `uv run python -m carteira.construir` e atualize a cópia.")
    else:
        taxa = st.radio("Taxa de venda do marketplace", [0.15, 0.0], horizontal=True,
                        format_func=lambda t: f"{t:.0%}".replace(".", ","),
                        help="Hipótese de 15% (ADR-007). A diferença entre as duas é ponto de sensibilidade no ATAM.")
        serie = con.execute("SELECT * FROM turma_carteira WHERE group_id = ? AND round(taxa_venda, 4) = ? "
                            "ORDER BY data", [GROUP_ID, round(taxa, 4)]).df()
        nomes = {"selado": "Selado", "cesta_raras": "Cesta de raras", "propria": "Própria (5 SIR)",
                 "dolar": "Dólar parado", "cdi": "CDI"}
        st.caption("Valor de liquidação em reais: o que o colecionador receberia vendendo tudo no dia (preço × "
                   "(1 − taxa) × PTAX de compra), com a sobra em caixa rendendo CDI. Composição só com os preços "
                   "de 03/11 (ADR-007).")
        fig = go.Figure()
        for i, (chave, nome) in enumerate(nomes.items()):
            g = serie[serie.carteira == chave]
            fig.add_scatter(x=g["data"], y=g["valor_brl"], name=nome, mode="lines",
                            line=dict(width=2.5 if chave == "propria" else 2, color=SERIES[i]),
                            hovertemplate="R$ %{y:,.2f}<extra>" + nome + "</extra>")
        fig.add_hline(y=1000, line=dict(color=EIXO, width=1, dash="dot"))
        st.plotly_chart(layout(fig, "valor de liquidação (R$)", 440), width="stretch")
        final = serie[serie.data == serie.data.max()].set_index("carteira").reindex(list(nomes))
        st.dataframe(pd.DataFrame({
            "Carteira": [nomes[c] for c in final.index],
            "Valor final": final["valor_brl"].map(lambda v: dinheiro(v, "BRL")).values,
            "Retorno": final["retorno_acumulado"].map(pct).values,
            "Excesso sobre o CDI": final["excesso_cdi"].map(pct).values,
            "Perda máxima": final["perda_maxima"].map(lambda v: pct(v) if v else "0,0%").values,
            "Dias com preço carregado": final["dias_preco_carregado"].astype(int).values,
        }), hide_index=True, width="stretch")
        melhor = final["retorno_acumulado"].idxmax()
        st.info(f"Até {serie.data.max():%d/%m/%Y}, com taxa de {taxa:.0%}, a melhor carteira foi **{nomes[melhor]}** "
                f"({pct(final.loc[melhor, 'retorno_acumulado'])}).".replace(".0%", "%"))

        st.markdown("**O que cada carteira comprou em 03/11**")
        comp = con.execute("SELECT * FROM carteira_composicao").df()
        itens = comp[comp["nome"].notna()]
        st.dataframe(pd.DataFrame({
            "Carteira": itens["carteira"].map(nomes), "Produto": itens["image_url"], "Nome": itens["nome"],
            "Preço (US$)": itens["preco_usd"].map(lambda v: dinheiro(v, "USD")),
            "Preço (R$)": itens["preco_brl"].map(lambda v: dinheiro(v, "BRL")),
            "Unidades": itens["unidades"].astype(int), "TCGplayer": itens["url"],
        }), hide_index=True, width="stretch", row_height=56, column_config={
            "Produto": st.column_config.ImageColumn("Produto", width="small"),
            "TCGplayer": st.column_config.LinkColumn("Página", display_text="abrir")})
        caixas = comp.drop_duplicates("carteira").set_index("carteira")["caixa_brl"]
        st.caption("Sobra em caixa no 1º dia: " + " · ".join(
            f"{nomes[c]} {dinheiro(v, 'BRL')}" for c, v in caixas.items() if c in ("selado", "cesta_raras", "propria"))
            + ". Na cesta de raras, nenhuma das 10 cartas mais caras custava menos de R$ 100: tudo ficou em caixa.")

        st.markdown("**Placar da turma** (último dia de cada coleção)")
        from carteira.construir import placar

        turma = con.execute("SELECT * FROM turma_carteira").df()
        tabela, resumo = placar(turma, taxa)
        siglas = dict(con.execute("SELECT group_id, sigla FROM dim_colecao").fetchall())
        a, b, c = st.columns(3)
        a.metric("Selado ganhou do CDI", f"{resumo['selado_venceu_cdi']} de {resumo['colecoes']} coleções")
        b.metric("Cesta de raras ganhou do dólar", f"{resumo['cesta_venceu_dolar']} de {resumo['colecoes']} coleções")
        menor = resumo.get("menor_perda_maxima")
        c.metric("Menor perda máxima (carteira com produtos)",
                 f"{siglas.get(menor[0], menor[0])} · {pct(-menor[1])}" if menor else "—")
        st.dataframe(pd.DataFrame({
            "Coleção": tabela["group_id"].map(lambda g: siglas.get(g, str(g))),
            **{nomes[k]: tabela[k].map(pct) for k in nomes if k in tabela},
        }), hide_index=True, width="stretch")

with abas[6]:
    st.markdown("""
**Limites do dado**
- O `market_price` do TCGplayer vem de vendas recentes nos EUA, em dólar, sem separar a condição da carta, sem frete
  e sem taxas. Uma alta no painel indica que o preço de venda subiu no marketplace, não quanto o colecionador ganharia.
- A PTAX é taxa de referência do Banco Central: quem paga com cartão paga outra cotação (spread e IOF).
- Fins de semana e feriados usam a PTAX do último dia útil anterior; nunca uma cotação posterior.
- A série cobre poucas semanas: descreve o período, não prevê preço nem recomenda compra.
- Histórico de 03/11 a 29/11/2026 vem do arquivo diário do TCGCSV; a partir de 30/11, da coleta diária própria.
""")
