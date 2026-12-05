from __future__ import annotations

import sys
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))

import html as html_lib
import importlib
import os
import altair as alt
import pandas as pd
import psycopg
import streamlit as st
from dotenv import load_dotenv

from dashboard import nothing_theme
from src import config as app_config
from src.assistente import AssistenteGPT
from src.banco import BancoComLimite

importlib.reload(nothing_theme)

from dashboard.nothing_theme import (
    DIAS_SEMANA_PT,
    NOTHING_CSS,
    calcular_indice_calor,
    classificar_alerta,
    classificar_condicao,
    nome_cidade,
    regiao_cidade,
    svg_icone_dot_matrix,
)
from src.config import NEON_DATABASE_URL


@st.cache_data(ttl=600)
def carregar_dados() -> pd.DataFrame:
    with psycopg.connect(NEON_DATABASE_URL) as conexao:
        with conexao.cursor() as cursor:
            cursor.execute(
                "SELECT cidade, data_hora, temperatura, umidade, chuva "
                "FROM historico_clima ORDER BY data_hora"
            )
            registros = cursor.fetchall()

    df = pd.DataFrame(
        registros,
        columns=["cidade", "data_hora", "temperatura", "umidade", "chuva"],
    )
    if df.empty:
        return df

    df["data_hora"] = pd.to_datetime(df["data_hora"])
    for coluna in ["temperatura", "umidade", "chuva"]:
        df[coluna] = pd.to_numeric(df[coluna], errors="coerce")
    return df


def formatar_num(valor: float | None, casas: int = 1, sufixo: str = "") -> str:
    if valor is None or pd.isna(valor):
        return "--"
    return f"{valor:.{casas}f}{sufixo}"


def render_html(html: str) -> None:
    """Remove recuos e linhas em branco para evitar que o Markdown interprete HTML como código."""
    limpo = "\n".join(linha.strip() for linha in html.splitlines() if linha.strip())
    st.markdown(limpo, unsafe_allow_html=True)


def estilizar_grafico(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure(background="#141416", padding={"left": 10, "right": 14, "top": 12, "bottom": 10})
        .configure_view(strokeWidth=0, fill="#141416")
        .configure_axis(
            gridColor="#222226",
            gridDash=[2, 4],
            domainColor="#2A2A2E",
            tickColor="#2A2A2E",
            labelColor="#8E8E93",
            titleColor="#A1A1A6",
            labelFont="Space Mono, monospace",
            titleFont="DotGothic16, monospace",
            labelFontSize=11,
            titleFontSize=11,
        )
        .configure_legend(
            labelColor="#D1D1D6",
            titleColor="#8E8E93",
            labelFont="Space Mono, monospace",
            titleFont="DotGothic16, monospace",
        )
    )


def render_hero(
    cidade: str,
    cidades_disponiveis: list[str],
    filtro: pd.DataFrame,
) -> None:
    temp_media = filtro["temperatura"].mean()
    temp_max = filtro["temperatura"].max()
    temp_min = filtro["temperatura"].min()
    umid_media = filtro["umidade"].mean()
    umid_min = filtro["umidade"].min()
    chuva_total = filtro["chuva"].sum(min_count=1)
    chuva_max_hora = filtro["chuva"].max()
    ultima_linha = filtro.dropna(subset=["temperatura"]).tail(1)
    temp_destaque = (
        float(ultima_linha["temperatura"].iloc[0])
        if not ultima_linha.empty
        else (None if pd.isna(temp_media) else float(temp_media))
    )
    umid_destaque = (
        float(ultima_linha["umidade"].iloc[0])
        if not ultima_linha.empty and not pd.isna(ultima_linha["umidade"].iloc[0])
        else (None if pd.isna(umid_media) else float(umid_media))
    )
    chuva_destaque = (
        float(ultima_linha["chuva"].iloc[0])
        if not ultima_linha.empty and not pd.isna(ultima_linha["chuva"].iloc[0])
        else 0.0
    )

    sensacao = calcular_indice_calor(temp_destaque, umid_destaque)
    icone_tipo, condicao = classificar_condicao(
        temp_destaque, umid_destaque, chuva_destaque if chuva_destaque > 0 else (chuva_max_hora if not pd.isna(chuva_max_hora) and chuva_max_hora >= 2.0 else 0.0)
    )
    alerta_msg, badge_val, badge_label = classificar_alerta(
        temp_max, chuva_max_hora, chuva_total, umid_min
    )

    dots_html = "".join(
        f'<span class="nw-nav-dot {"active" if c == cidade else ""}"></span>'
        for c in cidades_disponiveis
    )

    horas_com_chuva = int((filtro["chuva"].fillna(0) > 0).sum())
    amplitude = (
        float(temp_max - temp_min)
        if not pd.isna(temp_max) and not pd.isna(temp_min)
        else None
    )
    medicoes_total = len(filtro)
    ultima_hora_str = (
        filtro["data_hora"].max().strftime("%d/%m %H:%M")
        if not filtro.empty
        else "--"
    )

    col_hero, col_circles = st.columns([1.05, 1.15], gap="medium")
    with col_hero:
        render_html(
            f"""
            <div class="nw-hero">
                <div class="nw-hero-header">
                    <div class="nw-city-name">{nome_cidade(cidade)}</div>
                    <div class="nw-city-region">{regiao_cidade(cidade)}</div>
                    <div class="nw-dots-nav">{dots_html}</div>
                </div>
                <div class="nw-hero-main">
                    <div class="nw-hero-icon-block">
                        {svg_icone_dot_matrix(icone_tipo, tamanho=126)}
                        <div class="nw-condition-label">{condicao}</div>
                    </div>
                    <div class="nw-hero-temp-block">
                        <div class="nw-temp-big">{formatar_num(temp_destaque, 0, "°")}</div>
                        <div class="nw-feels-like">SENSAÇÃO {formatar_num(sensacao, 0, "°")} · MÉDIA {formatar_num(temp_media, 1, "°C")}</div>
                    </div>
                </div>
                <div class="nw-alert-bar">
                    <div class="nw-alert-left">
                        <span class="nw-alert-tri">▲</span>
                        <span>{alerta_msg}</span>
                    </div>
                    <div class="nw-alert-tag">ÚLT. {ultima_hora_str}</div>
                </div>
            </div>
            """
        )

    with col_circles:
        render_html(
            f"""
            <div class="nw-circles-panel">
                <div class="nw-circles-grid">
                    <div class="nw-circle white">
                        <div class="nw-circle-value">↑ {formatar_num(temp_max, 1, "°")}</div>
                        <div class="nw-circle-divider"></div>
                        <div class="nw-circle-value">↓ {formatar_num(temp_min, 1, "°")}</div>
                    </div>
                    <div class="nw-circle">
                        <div class="nw-circle-label">UMIDADE</div>
                        <div class="nw-circle-value">{formatar_num(umid_media, 0)}</div>
                        <div class="nw-circle-unit">% MÉDIA</div>
                    </div>
                    <div class="nw-circle">
                        <div class="nw-circle-label">CHUVA</div>
                        <div class="nw-circle-value">{formatar_num(chuva_total, 1)}</div>
                        <div class="nw-circle-unit">MM TOTAL</div>
                    </div>
                    <div class="nw-circle red">
                        <div class="nw-circle-label">STATUS</div>
                        <div class="nw-circle-value">{badge_val}</div>
                        <div class="nw-circle-unit">{badge_label}</div>
                    </div>
                    <div class="nw-circle">
                        <div class="nw-circle-label">HORAS CHUVA</div>
                        <div class="nw-circle-value">{horas_com_chuva}</div>
                        <div class="nw-circle-unit">DE {medicoes_total}H</div>
                    </div>
                    <div class="nw-circle">
                        <div class="nw-circle-label">AMPLITUDE</div>
                        <div class="nw-circle-value">{formatar_num(amplitude, 1, "°")}</div>
                        <div class="nw-circle-unit">VARIAÇÃO</div>
                    </div>
                    <div class="nw-circle">
                        <div class="nw-circle-label">PICO CHUVA</div>
                        <div class="nw-circle-value">{formatar_num(chuva_max_hora, 1)}</div>
                        <div class="nw-circle-unit">MM / HORA</div>
                    </div>
                    <div class="nw-circle">
                        <div class="nw-circle-label">MEDIÇÕES</div>
                        <div class="nw-circle-value">{medicoes_total}</div>
                        <div class="nw-circle-unit">NEON PRATA</div>
                    </div>
                </div>
            </div>
            """
        )


def render_faixa_horaria(filtro: pd.DataFrame) -> None:
    ultimas_24 = filtro.tail(12).reset_index(drop=True)
    slots: list[str] = []
    idx_pico = (
        int(ultimas_24["temperatura"].idxmax())
        if not ultimas_24["temperatura"].isna().all()
        else 0
    )

    for idx, row in ultimas_24.iterrows():
        icone, _ = classificar_condicao(row["temperatura"], row["umidade"], row["chuva"])
        hora_lbl = "PICO" if idx == idx_pico else row["data_hora"].strftime("%Hh")
        chuva_val = 0.0 if pd.isna(row["chuva"]) else float(row["chuva"])
        sub_txt = f"{chuva_val:.1f}mm" if chuva_val > 0 else f"{formatar_num(row['umidade'], 0)}%"
        cls = "nw-slot highlight" if idx == idx_pico else "nw-slot"
        slots.append(
            f"""
            <div class="{cls}">
                <div class="nw-slot-time">{hora_lbl}</div>
                {svg_icone_dot_matrix(icone, tamanho=30)}
                <div class="nw-slot-temp">{formatar_num(row["temperatura"], 0, "°")}</div>
                <div class="nw-slot-sub">{sub_txt}</div>
            </div>
            """
        )

    render_html(
        f"""
        <div class="nw-section-header">
            <div class="nw-section-title">ÚLTIMAS 12 HORAS DO PERÍODO</div>
            <div class="nw-section-meta">HORÁRIO AMERICA/SAO_PAULO</div>
        </div>
        <div class="nw-strip-card">
            <div class="nw-strip-row">{"".join(slots)}</div>
        </div>
        """
    )


def render_faixa_diaria(filtro: pd.DataFrame) -> None:
    diario = (
        filtro.assign(dia=filtro["data_hora"].dt.date)
        .groupby("dia", as_index=False)
        .agg(
            temp_max=("temperatura", "max"),
            temp_min=("temperatura", "min"),
            temp_media=("temperatura", "mean"),
            umid_media=("umidade", "mean"),
            chuva_total=("chuva", "sum"),
        )
        .sort_values("dia")
        .reset_index(drop=True)
    )

    slots: list[str] = []
    for idx, row in diario.iterrows():
        icone, _ = classificar_condicao(
            row["temp_media"], row["umid_media"], row["chuva_total"] / 6.0
        )
        dia_dt = pd.Timestamp(row["dia"])
        dia_nome = f"{DIAS_SEMANA_PT[dia_dt.weekday()]} {dia_dt.strftime('%d/%m')}"
        cls = "nw-slot daily highlight" if idx == len(diario) - 1 else "nw-slot daily"
        slots.append(
            f"""
            <div class="{cls}">
                <div class="nw-slot-time">{dia_nome}</div>
                {svg_icone_dot_matrix(icone, tamanho=28)}
                <div class="nw-slot-temp">{formatar_num(row["temp_max"], 0, "°")} / {formatar_num(row["temp_min"], 0, "°")}</div>
                <div class="nw-slot-sub">{formatar_num(row["chuva_total"], 1)}mm · {formatar_num(row["umid_media"], 0)}%</div>
            </div>
            """
        )

    render_html(
        f"""
        <div class="nw-section-header">
            <div class="nw-section-title">RESUMO DIÁRIO ({len(diario)} DIAS)</div>
            <div class="nw-section-meta">MÁX / MÍN · CHUVA · UMIDADE</div>
        </div>
        <div class="nw-strip-card">
            <div class="nw-strip-row">{"".join(slots)}</div>
        </div>
        """
    )


def render_graficos_cidade(filtro: pd.DataFrame) -> None:
    render_html(
        """
        <div class="nw-section-header">
            <div class="nw-section-title">SÉRIES HISTÓRICAS</div>
            <div class="nw-section-meta">TEMPERATURA · UMIDADE · PRECIPITAÇÃO</div>
        </div>
        """
    )

    tab_temp, tab_umid, tab_chuva = st.tabs(
        ["TEMPERATURA (°C)", "UMIDADE (%)", "CHUVA (MM)"]
    )

    with tab_temp:
        base = alt.Chart(filtro).encode(
            x=alt.X("data_hora:T", title="DATA / HORA"),
            y=alt.Y("temperatura:Q", title="°C", scale=alt.Scale(zero=False)),
            tooltip=[
                alt.Tooltip("data_hora:T", title="Data/Hora", format="%d/%m/%Y %H:%M"),
                alt.Tooltip("temperatura:Q", title="Temp (°C)", format=".1f"),
                alt.Tooltip("umidade:Q", title="Umidade (%)", format=".0f"),
                alt.Tooltip("chuva:Q", title="Chuva (mm)", format=".1f"),
            ],
        )
        linha = base.mark_line(color="#FFFFFF", strokeWidth=2.2)
        area = base.mark_area(
            line=False,
            color=alt.Gradient(
                gradient="linear",
                stops=[
                    alt.GradientStop(color="rgba(215, 25, 33, 0.28)", offset=0),
                    alt.GradientStop(color="rgba(215, 25, 33, 0.0)", offset=1),
                ],
                x1=1,
                x2=1,
                y1=0,
                y2=1,
            ),
        )
        pontos = base.mark_circle(color="#D71921", size=24, opacity=0.8)
        st.altair_chart(
            estilizar_grafico((area + linha + pontos).properties(height=280)),
            width="stretch",
        )

    with tab_umid:
        umid_chart = (
            alt.Chart(filtro)
            .mark_line(color="#E5E5EA", strokeWidth=2)
            .encode(
                x=alt.X("data_hora:T", title="DATA / HORA"),
                y=alt.Y("umidade:Q", title="UMIDADE (%)", scale=alt.Scale(domain=[0, 100])),
                tooltip=[
                    alt.Tooltip("data_hora:T", title="Data/Hora", format="%d/%m/%Y %H:%M"),
                    alt.Tooltip("umidade:Q", title="Umidade (%)", format=".0f"),
                ],
            )
            .properties(height=260)
        )
        st.altair_chart(estilizar_grafico(umid_chart), width="stretch")

    with tab_chuva:
        chuva_chart = (
            alt.Chart(filtro)
            .mark_bar(color="#D71921", cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("data_hora:T", title="DATA / HORA"),
                y=alt.Y("chuva:Q", title="CHUVA (MM)"),
                tooltip=[
                    alt.Tooltip("data_hora:T", title="Data/Hora", format="%d/%m/%Y %H:%M"),
                    alt.Tooltip("chuva:Q", title="Chuva (mm)", format=".2f"),
                ],
            )
            .properties(height=260)
        )
        st.altair_chart(estilizar_grafico(chuva_chart), width="stretch")


def render_comparativo_cidades(
    dados: pd.DataFrame,
    cidade_selecionada: str,
    periodo: tuple,
) -> None:
    cidades = sorted(dados["cidade"].unique())
    if len(cidades) < 2:
        return

    recorte = dados[dados["data_hora"].dt.date.between(*periodo)].copy()
    if recorte.empty:
        return

    resumo = (
        recorte.groupby("cidade", as_index=False)
        .agg(
            temp_media=("temperatura", "mean"),
            temp_max=("temperatura", "max"),
            temp_min=("temperatura", "min"),
            umid_media=("umidade", "mean"),
            chuva_total=("chuva", "sum"),
        )
        .sort_values("temp_media", ascending=False)
    )

    cards_html: list[str] = []
    for _, row in resumo.iterrows():
        slug = row["cidade"]
        icone, _ = classificar_condicao(
            row["temp_media"], row["umid_media"], row["chuva_total"] / 24.0
        )
        selected_cls = "selected" if slug == cidade_selecionada else ""
        cards_html.append(
            f"""
            <div class="nw-city-card {selected_cls}">
                <div class="nw-city-card-top">
                    <div class="nw-city-card-name">{nome_cidade(slug)}</div>
                    {svg_icone_dot_matrix(icone, tamanho=28)}
                </div>
                <div class="nw-city-card-temp">{formatar_num(row["temp_media"], 1, "°C")}</div>
                <div class="nw-city-card-meta">↑{formatar_num(row["temp_max"], 0, "°")} ↓{formatar_num(row["temp_min"], 0, "°")} · {formatar_num(row["chuva_total"], 1)}mm · {formatar_num(row["umid_media"], 0)}%</div>
            </div>
            """
        )

    render_html(
        f"""
        <div class="nw-section-header">
            <div class="nw-section-title">COMPARATIVO ENTRE CIDADES ({len(cidades)})</div>
            <div class="nw-section-meta">MESMO PERÍODO · NEONDB</div>
        </div>
        <div class="nw-city-cards">{"".join(cards_html)}</div>
        """
    )

    render_html("<div style='height: 14px;'></div>")
    recorte["cidade_nome"] = recorte["cidade"].map(nome_cidade)
    paleta = ["#D71921", "#FFFFFF", "#A1A1A6", "#FF6961", "#636366", "#E5E5EA", "#FF9F0A"]
    comp_chart = (
        alt.Chart(recorte)
        .mark_line(strokeWidth=2)
        .encode(
            x=alt.X("data_hora:T", title="DATA / HORA"),
            y=alt.Y("temperatura:Q", title="TEMPERATURA (°C)", scale=alt.Scale(zero=False)),
            color=alt.Color(
                "cidade_nome:N",
                title="CIDADE",
                scale=alt.Scale(range=paleta[: len(cidades)]),
            ),
            tooltip=[
                alt.Tooltip("cidade_nome:N", title="Cidade"),
                alt.Tooltip("data_hora:T", title="Data/Hora", format="%d/%m/%Y %H:%M"),
                alt.Tooltip("temperatura:Q", title="Temp (°C)", format=".1f"),
            ],
        )
        .properties(height=215)
    )
    st.altair_chart(estilizar_grafico(comp_chart), width="stretch")


def render_assistente_dados() -> None:
    load_dotenv(app_config.arquivo_env, override=True)
    chave_ia = (os.getenv("GPT") or os.getenv("OPENAI_API_KEY") or "").strip()
    modelo_ia = (os.getenv("MODELO") or "").strip() or "gpt-6-luna"
    base_url_ia = (os.getenv("OPENAI_BASE_URL") or "").strip() or "https://api.openai.com/v1"
    neon_url = os.getenv("NEON_DATABASE_URL") or os.getenv("DATABASE_URL") or NEON_DATABASE_URL

    render_html(
        f"""
        <div class="nw-section-header">
            <div class="nw-section-title">PERGUNTE AOS DADOS · AI</div>
            <div class="nw-section-meta">NEONDB SOMENTE LEITURA · {html_lib.escape(modelo_ia)}</div>
        </div>
        """
    )

    if not chave_ia:
        st.info(
            "Assistente desativado: adicione `GPT`, `MODELO` e `OPENAI_BASE_URL` no arquivo `.env` "
            "para fazer perguntas em português sobre o banco NeonDB."
        )
        return

    sugestoes = [
        "Qual cidade teve a maior chuva acumulada?",
        "Qual foi a menor temperatura registrada em Garanhuns?",
        "Compare a temperatura média de todas as cidades",
        "Qual cidade teve a maior temperatura máxima e em qual horário?",
    ]

    cols_sug = st.columns(len(sugestoes), gap="small")
    for idx, sugestao in enumerate(sugestoes):
        with cols_sug[idx]:
            if st.button(sugestao, key=f"nw_sug_{idx}", width="stretch"):
                st.session_state["nw_pergunta_input"] = sugestao
                st.session_state["nw_executar_pergunta"] = sugestao

    with st.form("nw_form_pergunta", clear_on_submit=False):
        col_input, col_btn = st.columns([5.2, 1.0], gap="small")
        with col_input:
            pergunta_digitada = st.text_input(
                "PERGUNTA SOBRE OS DADOS DO NEONDB",
                key="nw_pergunta_input",
                placeholder="Ex.: Qual cidade teve mais horas de chuva no período?",
                label_visibility="collapsed",
            )
        with col_btn:
            enviado = st.form_submit_button("PERGUNTAR", width="stretch")

    pergunta_ativa = None
    if enviado and pergunta_digitada.strip():
        pergunta_ativa = pergunta_digitada.strip()
    elif st.session_state.get("nw_executar_pergunta"):
        pergunta_ativa = st.session_state.pop("nw_executar_pergunta")

    if pergunta_ativa:
        with st.spinner("Consultando o NeonDB e formulando resposta..."):
            try:
                banco = BancoComLimite(neon_url)
                assistente = AssistenteGPT(
                    chave_api=chave_ia,
                    modelo=modelo_ia,
                    base_url=base_url_ia,
                )
                esquema = banco.esquema_completo()
                consulta_sql = assistente.gerar_sql(pergunta_ativa, esquema)
                linhas = banco.consultar(consulta_sql)
                resposta = assistente.explicar_resultado(pergunta_ativa, linhas)
                st.session_state["nw_ultimo_resultado"] = {
                    "pergunta": pergunta_ativa,
                    "sql": consulta_sql,
                    "dados": linhas,
                    "resposta": resposta,
                }
            except ValueError as erro:
                st.warning(f"A consulta gerada não passou na validação de segurança: {erro}")
            except Exception as erro:
                st.error(
                    f"Não foi possível consultar o assistente ({type(erro).__name__}). "
                    "Verifique o modelo, a chave e o endpoint configurados no `.env`."
                )

    resultado = st.session_state.get("nw_ultimo_resultado")
    if resultado:
        resposta_segura = html_lib.escape(resultado["resposta"]).replace("\n", "<br>")
        pergunta_segura = html_lib.escape(resultado["pergunta"])
        render_html(
            f"""
            <div class="nw-ai-answer">
                <div class="nw-ai-answer-label">RESPOSTA · {pergunta_segura}</div>
                <div class="nw-ai-answer-text">{resposta_segura}</div>
            </div>
            """
        )
        with st.expander("VER SQL GERADO E DADOS RETORNADOS DO NEONDB"):
            st.code(resultado["sql"], language="sql")
            if resultado["dados"]:
                st.dataframe(pd.DataFrame(resultado["dados"]), hide_index=True, width="stretch")
            else:
                st.caption("A consulta não retornou linhas.")


def main() -> None:
    st.set_page_config(
        page_title="Smart City · Nothing Weather",
        page_icon="●",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    render_html(NOTHING_CSS)

    render_html(
        """
        <div class="nw-topbar">
            <div class="nw-brand">SMART CITY · WEATHER(1)</div>
            <div class="nw-status-pill"><span class="nw-red-dot"></span>NEONDB · PRATA</div>
        </div>
        """
    )

    if not NEON_DATABASE_URL:
        st.error("Configure NEON_DATABASE_URL (ou DATABASE_URL) no arquivo .env.")
        st.stop()

    try:
        dados = carregar_dados()
    except psycopg.Error:
        st.error(
            "Não foi possível ler os dados do Neon. Confira a conexão e execute o pipeline antes de abrir o dashboard."
        )
        st.stop()

    if dados.empty:
        st.info("Ainda não há medições. Execute `python run_etl.py --pernambuco` para carregar os dados.")
        st.stop()

    cidades_disponiveis = sorted(dados["cidade"].unique())

    # Barra de filtros enxuta no topo
    col_cidade, col_periodo, col_refresh = st.columns([2.2, 2.2, 1.0])
    with col_cidade:
        indice_padrao = (
            cidades_disponiveis.index("recife")
            if "recife" in cidades_disponiveis
            else 0
        )
        cidade = st.selectbox(
            "CIDADE",
            cidades_disponiveis,
            index=indice_padrao,
            format_func=lambda c: f"{nome_cidade(c)} ({regiao_cidade(c)})",
        )

    dados_cidade = dados[dados["cidade"] == cidade]
    data_minima = dados_cidade["data_hora"].min().date()
    data_maxima = dados_cidade["data_hora"].max().date()

    with col_periodo:
        periodo = st.date_input(
            "PERÍODO",
            value=(data_minima, data_maxima),
            min_value=data_minima,
            max_value=data_maxima,
            format="DD/MM/YYYY",
            key=f"periodo_{cidade}",
        )

    with col_refresh:
        render_html("<div style='height: 28px;'></div>")
        if st.button("ATUALIZAR", width="stretch"):
            carregar_dados.clear()
            st.rerun()

    if len(periodo) != 2:
        st.info("Selecione a data inicial e a data final.")
        st.stop()

    filtro = dados_cidade[dados_cidade["data_hora"].dt.date.between(*periodo)].copy()
    if filtro.empty:
        st.info("Não há medições no período selecionado.")
        st.stop()

    render_hero(cidade, cidades_disponiveis, filtro)

    col_hourly, col_daily = st.columns([1.15, 1.0], gap="medium")
    with col_hourly:
        render_faixa_horaria(filtro)
    with col_daily:
        render_faixa_diaria(filtro)

    if len(cidades_disponiveis) >= 2:
        col_charts, col_comp = st.columns([1.05, 1.0], gap="medium")
        with col_charts:
            render_graficos_cidade(filtro)
        with col_comp:
            render_comparativo_cidades(dados, cidade, periodo)
    else:
        render_graficos_cidade(filtro)

    render_assistente_dados()

    render_html(
        """
        <div class="nw-section-header">
            <div class="nw-section-title">MEDIÇÕES DO PERÍODO</div>
            <div class="nw-section-meta">TABELA TRATADA · NEONDB</div>
        </div>
        """
    )
    tabela_exibicao = filtro.assign(
        cidade=filtro["cidade"].map(nome_cidade)
    ).rename(
        columns={
            "cidade": "Cidade",
            "data_hora": "Data / Hora",
            "temperatura": "Temp (°C)",
            "umidade": "Umidade (%)",
            "chuva": "Chuva (mm)",
        }
    )
    st.dataframe(tabela_exibicao, hide_index=True, width="stretch")

    csv_bytes = tabela_exibicao.to_csv(index=False).encode("utf-8")
    col_dl, col_note = st.columns([1.4, 3.6])
    with col_dl:
        st.download_button(
            "BAIXAR CSV",
            data=csv_bytes,
            file_name=f"clima_{cidade}_{periodo[0]}_{periodo[1]}.csv",
            mime="text/csv",
        )
    with col_note:
        st.caption(
            "Dados coletados da API Open-Meteo → MongoDB Atlas (Bronze) → NeonDB (Prata). "
            "Valores ausentes preservados como nulos. Cache de 10 minutos."
        )


if __name__ == "__main__":
    main()
