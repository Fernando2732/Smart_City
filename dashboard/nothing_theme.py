from __future__ import annotations

import math

NOMES_CIDADES: dict[str, str] = {
    "recife": "Recife",
    "olinda": "Olinda",
    "jaboatao_dos_guararapes": "Jaboatão dos Guararapes",
    "caruaru": "Caruaru",
    "petrolina": "Petrolina",
    "garanhuns": "Garanhuns",
    "sao_paulo": "São Paulo",
    "rio_de_janeiro": "Rio de Janeiro",
    "brasilia": "Brasília",
}

REGIOES_CIDADES: dict[str, str] = {
    "recife": "PE · Litoral",
    "olinda": "PE · Litoral",
    "jaboatao_dos_guararapes": "PE · Região Metropolitana",
    "caruaru": "PE · Agreste",
    "petrolina": "PE · Sertão",
    "garanhuns": "PE · Agreste Meridional",
    "sao_paulo": "SP · Sudeste",
    "rio_de_janeiro": "RJ · Sudeste",
    "brasilia": "DF · Centro-Oeste",
}

DIAS_SEMANA_PT = ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"]


def nome_cidade(slug: str) -> str:
    return NOMES_CIDADES.get(slug, slug.replace("_", " ").title())


def regiao_cidade(slug: str) -> str:
    return REGIOES_CIDADES.get(slug, "Brasil")


def classificar_condicao(
    temperatura: float | None,
    umidade: float | None,
    chuva: float | None,
) -> tuple[str, str]:
    """Retorna (icone_tipo, rotulo_condicao) com base nas medições tratadas."""
    chuva_val = 0.0 if chuva is None or math.isnan(chuva) else float(chuva)
    umid_val = 50.0 if umidade is None or math.isnan(umidade) else float(umidade)
    temp_val = 25.0 if temperatura is None or math.isnan(temperatura) else float(temperatura)

    if chuva_val >= 2.0:
        return "rain", "CHUVA FORTE"
    if chuva_val > 0.1:
        return "rain", "CHUVA LEVE"
    if umid_val >= 82.0:
        return "cloudy", "NUBLADO"
    if umid_val >= 68.0:
        return "partly_cloudy", "PARCIALMENTE NUBLADO"
    if temp_val >= 32.0:
        return "sun", "SOL INTENSO"
    return "sun", "CÉU LIMPO"


def calcular_indice_calor(temperatura: float | None, umidade: float | None) -> float | None:
    """Estima sensação térmica simples (Heat Index simplificado) em °C."""
    if temperatura is None or math.isnan(temperatura):
        return None
    if umidade is None or math.isnan(umidade):
        return temperatura
    if temperatura < 24.0:
        return temperatura
    return temperatura + 0.04 * (umidade - 50.0)


def classificar_alerta(
    temp_max: float | None,
    chuva_max_hora: float | None,
    chuva_total: float | None,
    umidade_min: float | None,
) -> tuple[str, str, str]:
    """Retorna (mensagem_alerta, valor_badge, rotulo_badge) para o destaque em vermelho."""
    t_max = 0.0 if temp_max is None or math.isnan(temp_max) else float(temp_max)
    c_max = 0.0 if chuva_max_hora is None or math.isnan(chuva_max_hora) else float(chuva_max_hora)
    c_tot = 0.0 if chuva_total is None or math.isnan(chuva_total) else float(chuva_total)
    u_min = 100.0 if umidade_min is None or math.isnan(umidade_min) else float(umidade_min)

    if c_max >= 5.0 or c_tot >= 30.0:
        return (
            f"ALERTA: PICO DE CHUVA DE {c_max:.1f} MM/H (ACUMULADO {c_tot:.1f} MM)",
            f"{c_tot:.0f}",
            "CHUVA ALTA",
        )
    if t_max >= 34.0:
        return (
            f"ALERTA: CALOR INTENSO REGISTRADO — PICO DE {t_max:.1f}°C",
            f"{t_max:.0f}°",
            "CALOR ALTO",
        )
    if u_min <= 35.0:
        return (
            f"ALERTA: BAIXA UMIDADE RELATIVA REGISTRADA ({u_min:.0f}%)",
            f"{u_min:.0f}%",
            "AR SECO",
        )
    if c_tot > 0.5:
        return (
            f"AVISO: CHUVAS ESPARSAS NO PERÍODO ({c_tot:.1f} MM ACUMULADOS)",
            f"{t_max:.0f}°",
            "MODERADO",
        )
    return (
        "CONDIÇÕES CLIMÁTICAS ESTÁVEIS NO PERÍODO SELECIONADO",
        f"{t_max:.0f}°",
        "ESTÁVEL",
    )


def svg_icone_dot_matrix(tipo: str, tamanho: int = 128) -> str:
    """Gera ícone vetorial estilo matriz de pontos (Nothing Weather)."""
    circles: list[str] = []

    if tipo == "sun":
        # Núcleo circular em grade 5x5 + 8 raios periféricos cinza (fiel ao Nothing Weather)
        core = [
            (2, 0), (3, 0), (4, 0),
            (1, 1), (2, 1), (3, 1), (4, 1), (5, 1),
            (1, 2), (2, 2), (3, 2), (4, 2), (5, 2),
            (1, 3), (2, 3), (3, 3), (4, 3), (5, 3),
            (2, 4), (3, 4), (4, 4),
        ]
        for gx, gy in core:
            cx = 20 + gx * 10
            cy = 30 + gy * 10
            circles.append(f'<circle cx="{cx}" cy="{cy}" r="3.9" fill="#F2F2F2"/>')

        # 8 pontos de raio ao redor do centro (50, 50)
        for angulo_deg in range(0, 360, 45):
            rad = math.radians(angulo_deg)
            rx = 50 + 38 * math.cos(rad)
            ry = 50 + 38 * math.sin(rad)
            circles.append(f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="3.4" fill="#4A4A4E"/>')

    elif tipo == "partly_cloudy":
        # Sol discreto no canto superior direito
        sun_dots = [(64, 24), (74, 24), (64, 34), (74, 34), (82, 34)]
        for cx, cy in sun_dots:
            circles.append(f'<circle cx="{cx}" cy="{cy}" r="3.6" fill="#D71921"/>')
        # Nuvem em matriz de pontos
        cloud = [
            (32, 46), (42, 46), (52, 46),
            (22, 56), (32, 56), (42, 56), (52, 56), (62, 56), (72, 56),
            (18, 66), (28, 66), (38, 66), (48, 66), (58, 66), (68, 66), (78, 66),
        ]
        for cx, cy in cloud:
            circles.append(f'<circle cx="{cx}" cy="{cy}" r="3.8" fill="#F2F2F2"/>')

    elif tipo == "cloudy":
        cloud = [
            (36, 36), (46, 36), (56, 36),
            (26, 46), (36, 46), (46, 46), (56, 46), (66, 46),
            (18, 56), (28, 56), (38, 56), (48, 56), (58, 56), (68, 56), (78, 56),
            (22, 66), (32, 66), (42, 66), (52, 66), (62, 66), (72, 66),
        ]
        for cx, cy in cloud:
            circles.append(f'<circle cx="{cx}" cy="{cy}" r="3.8" fill="#E5E5EA"/>')

    else:  # rain
        cloud = [
            (36, 28), (46, 28), (56, 28),
            (26, 38), (36, 38), (46, 38), (56, 38), (66, 38),
            (20, 48), (30, 48), (40, 48), (50, 48), (60, 48), (70, 48), (80, 48),
        ]
        for cx, cy in cloud:
            circles.append(f'<circle cx="{cx}" cy="{cy}" r="3.7" fill="#F2F2F2"/>')
        drops = [
            (30, 62, "#D71921"), (46, 62, "#FFFFFF"), (62, 62, "#D71921"),
            (26, 74, "#FFFFFF"), (42, 74, "#D71921"), (58, 74, "#FFFFFF"),
            (38, 86, "#D71921"), (54, 86, "#D71921"),
        ]
        for cx, cy, cor in drops:
            circles.append(f'<circle cx="{cx}" cy="{cy}" r="3.2" fill="{cor}"/>')

    conteudo = "".join(circles)
    return (
        f'<svg width="{tamanho}" height="{tamanho}" viewBox="0 0 100 100" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{tipo}">'
        f"{conteudo}</svg>"
    )


NOTHING_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DotGothic16&family=Inter:wght@300;400;500;600;700&family=Space+Mono:wght@400;700&display=swap');

:root {
    --nw-bg: #000000;
    --nw-surface: #141416;
    --nw-surface-alt: #1C1C1F;
    --nw-border: #26262A;
    --nw-text: #F5F5F7;
    --nw-muted: #8E8E93;
    --nw-red: #D71921;
    --nw-white: #F2F2F2;
}

html, body, [data-testid="stAppViewContainer"], [data-testid="stApp"] {
    background-color: var(--nw-bg) !important;
    color: var(--nw-text) !important;
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
}

[data-testid="stHeader"] {
    background: rgba(0, 0, 0, 0.85) !important;
    border-bottom: 1px solid #18181A;
}

[data-testid="stSidebar"] {
    background-color: #0B0B0C !important;
    border-right: 1px solid #1E1E22 !important;
}

[data-testid="stSidebar"] * {
    color: var(--nw-text);
}

[data-testid="stMain"] #Main,
[data-testid="stMain"] [data-testid="stMainBlockContainer"],
div[data-testid="stMainBlockContainer"].block-container,
.stMainBlockContainer,
.block-container {
    max-width: 96vw !important;
    width: 100% !important;
    padding-top: 1.2rem !important;
    padding-left: 2.2rem !important;
    padding-right: 2.2rem !important;
    padding-bottom: 2.5rem !important;
}

[data-testid="stMain"] #Main {
    padding: 0 !important;
    max-width: 100% !important;
}

/* Tipografia Nothing */
.nw-dot {
    font-family: 'DotGothic16', 'Space Mono', monospace !important;
    letter-spacing: 0.12em;
    text-transform: uppercase;
}

.nw-mono {
    font-family: 'Space Mono', monospace !important;
    letter-spacing: 0.08em;
    text-transform: uppercase;
}

/* Cabeçalho superior */
.nw-topbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.25rem 0 0.85rem 0;
    border-bottom: 1px solid #1C1C1F;
    margin-bottom: 1rem;
}

.nw-brand {
    font-family: 'DotGothic16', monospace;
    font-size: 0.95rem;
    letter-spacing: 0.16em;
    color: #F5F5F7;
    text-transform: uppercase;
}

.nw-status-pill {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    background: #141416;
    border: 1px solid #26262A;
    border-radius: 999px;
    padding: 5px 14px;
    font-family: 'DotGothic16', monospace;
    font-size: 0.72rem;
    letter-spacing: 0.12em;
    color: #C7C7CC;
}

.nw-red-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--nw-red);
    display: inline-block;
    box-shadow: 0 0 8px rgba(215, 25, 33, 0.75);
}

/* Hero Card */
.nw-hero {
    background: linear-gradient(180deg, #161618 0%, #09090A 100%);
    border: 1px solid #222226;
    border-radius: 26px;
    padding: 1.55rem 1.85rem 1.3rem 1.85rem;
    height: 100%;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}

.nw-hero-header {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 5px;
    margin-bottom: 0.8rem;
}

.nw-city-name {
    font-family: 'DotGothic16', monospace;
    font-size: 1.2rem;
    letter-spacing: 0.22em;
    color: #FFFFFF;
    text-transform: uppercase;
}

.nw-city-region {
    font-family: 'Space Mono', monospace;
    font-size: 0.72rem;
    letter-spacing: 0.14em;
    color: var(--nw-muted);
    text-transform: uppercase;
}

.nw-dots-nav {
    display: flex;
    gap: 7px;
    align-items: center;
    margin-top: 3px;
}

.nw-nav-dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #3A3A3E;
}

.nw-nav-dot.active {
    background: var(--nw-red);
    width: 8px;
    height: 8px;
}

.nw-hero-main {
    display: flex;
    align-items: center;
    justify-content: space-around;
    flex-wrap: wrap;
    gap: 1.2rem;
    padding: 0.5rem 0 1rem 0;
}

.nw-hero-icon-block {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
}

.nw-condition-label {
    font-family: 'DotGothic16', monospace;
    font-size: 0.88rem;
    letter-spacing: 0.18em;
    color: #E5E5EA;
    text-transform: uppercase;
}

.nw-hero-temp-block {
    display: flex;
    flex-direction: column;
    align-items: center;
    text-align: center;
}

.nw-temp-big {
    font-family: 'Inter', sans-serif;
    font-weight: 500;
    font-size: 5rem;
    line-height: 0.95;
    letter-spacing: -0.04em;
    color: #FFFFFF;
}

.nw-feels-like {
    font-family: 'DotGothic16', monospace;
    font-size: 0.82rem;
    letter-spacing: 0.14em;
    color: #A1A1A6;
    margin-top: 8px;
    text-transform: uppercase;
}

.nw-alert-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    border-top: 1px solid #242428;
    padding: 0.65rem 0.2rem 0 0.2rem;
    margin-top: 0.4rem;
}

.nw-alert-left {
    display: flex;
    align-items: center;
    gap: 8px;
    font-family: 'DotGothic16', monospace;
    font-size: 0.74rem;
    letter-spacing: 0.1em;
    color: #D1D1D6;
    text-transform: uppercase;
}

.nw-alert-tri {
    color: var(--nw-red);
    font-size: 0.85rem;
}

.nw-alert-tag {
    font-family: 'Space Mono', monospace;
    font-size: 0.66rem;
    color: var(--nw-muted);
    white-space: nowrap;
}

/* Grid de círculos Nothing (lado direito do Hero) */
.nw-circles-panel {
    background: #0D0D0F;
    border: 1px solid #1E1E22;
    border-radius: 26px;
    padding: 1.35rem 1.4rem;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
}

.nw-circles-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(96px, 138px));
    justify-content: center;
    align-content: center;
    gap: 16px;
    width: 100%;
}

@media (max-width: 900px) {
    .nw-circles-grid {
        grid-template-columns: repeat(2, minmax(105px, 145px));
    }
}

.nw-circle {
    aspect-ratio: 1 / 1;
    border-radius: 50%;
    background: #1C1C1F;
    border: 1px solid #2A2A2E;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 10px;
    transition: transform 0.15s ease, border-color 0.15s ease;
}

.nw-circle:hover {
    transform: translateY(-2px);
    border-color: #48484D;
}

.nw-circle.white {
    background: var(--nw-white);
    border-color: var(--nw-white);
    color: #000000;
}

.nw-circle.red {
    background: var(--nw-red);
    border-color: var(--nw-red);
    color: #FFFFFF;
}

.nw-circle-label {
    font-family: 'DotGothic16', monospace;
    font-size: 0.66rem;
    letter-spacing: 0.13em;
    color: #9A9AA0;
    text-transform: uppercase;
    margin-bottom: 3px;
}

.nw-circle.white .nw-circle-label {
    color: #3A3A3C;
}

.nw-circle.red .nw-circle-label {
    color: rgba(255, 255, 255, 0.85);
}

.nw-circle-value {
    font-family: 'Inter', sans-serif;
    font-weight: 600;
    font-size: 1.7rem;
    line-height: 1.1;
    color: #FFFFFF;
}

.nw-circle.white .nw-circle-value {
    color: #000000;
    font-size: 1.18rem;
}

.nw-circle-divider {
    width: 56%;
    border-top: 1px dashed #6E6E73;
    margin: 4px 0;
}

.nw-circle-unit {
    font-family: 'DotGothic16', monospace;
    font-size: 0.62rem;
    letter-spacing: 0.11em;
    color: #8E8E93;
    margin-top: 3px;
    text-transform: uppercase;
}

.nw-circle.red .nw-circle-unit {
    color: rgba(255, 255, 255, 0.9);
}

/* Seções e Faixas Arredondadas (Hourly & Daily) */
.nw-section-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin: 1.15rem 0 0.55rem 0;
}

.nw-section-title {
    font-family: 'DotGothic16', monospace;
    font-size: 0.84rem;
    letter-spacing: 0.15em;
    color: #D1D1D6;
    text-transform: uppercase;
}

.nw-section-meta {
    font-family: 'Space Mono', monospace;
    font-size: 0.68rem;
    color: var(--nw-muted);
    letter-spacing: 0.08em;
}

.nw-strip-card {
    background: var(--nw-surface);
    border: 1px solid var(--nw-border);
    border-radius: 22px;
    padding: 0.95rem 0.9rem;
    overflow-x: auto;
}

.nw-strip-row {
    display: flex;
    gap: 6px;
    justify-content: space-between;
    width: 100%;
}

.nw-slot {
    flex: 1 1 0;
    min-width: 54px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 6px;
    padding: 8px 4px;
    border-radius: 14px;
}

.nw-slot.daily {
    min-width: 76px;
}

.nw-slot.highlight {
    background: rgba(215, 25, 33, 0.12);
    border: 1px solid rgba(215, 25, 33, 0.4);
}

.nw-slot-time {
    font-family: 'DotGothic16', monospace;
    font-size: 0.68rem;
    letter-spacing: 0.08em;
    color: #8E8E93;
    white-space: nowrap;
}

.nw-slot.highlight .nw-slot-time {
    color: var(--nw-red);
}

.nw-slot-temp {
    font-family: 'Inter', sans-serif;
    font-weight: 600;
    font-size: 0.95rem;
    color: #FFFFFF;
    white-space: nowrap;
}

.nw-slot-sub {
    font-family: 'Space Mono', monospace;
    font-size: 0.64rem;
    color: #8E8E93;
    white-space: nowrap;
}

/* Cards de comparação entre cidades */
.nw-city-cards {
    display: grid;
    grid-template-columns: repeat(3, minmax(150px, 1fr));
    gap: 10px;
    margin-top: 0.25rem;
}

@media (max-width: 1100px) {
    .nw-city-cards {
        grid-template-columns: repeat(2, minmax(150px, 1fr));
    }
}

.nw-city-card {
    background: var(--nw-surface);
    border: 1px solid var(--nw-border);
    border-radius: 18px;
    padding: 0.85rem 1rem;
}

.nw-city-card.selected {
    border-color: var(--nw-red);
    background: rgba(215, 25, 33, 0.06);
}

.nw-city-card-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 6px;
}

.nw-city-card-name {
    font-family: 'DotGothic16', monospace;
    font-size: 0.78rem;
    letter-spacing: 0.1em;
    color: #FFFFFF;
    text-transform: uppercase;
}

.nw-city-card-temp {
    font-family: 'Inter', sans-serif;
    font-weight: 600;
    font-size: 1.5rem;
    color: #FFFFFF;
}

.nw-city-card-meta {
    font-family: 'Space Mono', monospace;
    font-size: 0.66rem;
    color: #8E8E93;
    margin-top: 4px;
}

/* Ajustes nos controles do Streamlit para combinar com Nothing OS */
div[data-baseweb="select"] > div,
div[data-baseweb="input"] > div {
    background-color: #141416 !important;
    border-color: #2A2A2E !important;
    border-radius: 14px !important;
    color: #F5F5F7 !important;
}

.stButton > button, .stDownloadButton > button {
    background-color: #18181B !important;
    color: #F5F5F7 !important;
    border: 1px solid #2E2E33 !important;
    border-radius: 999px !important;
    font-family: 'DotGothic16', monospace !important;
    letter-spacing: 0.12em !important;
    text-transform: uppercase !important;
    padding: 0.45rem 1.15rem !important;
}

.stButton > button:hover, .stDownloadButton > button:hover {
    border-color: var(--nw-red) !important;
    color: #FFFFFF !important;
}

.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    border-bottom: 1px solid #222226;
}

.stTabs [data-baseweb="tab"] {
    background-color: transparent !important;
    color: #8E8E93 !important;
    font-family: 'DotGothic16', monospace !important;
    letter-spacing: 0.12em !important;
    text-transform: uppercase !important;
}

.stTabs [aria-selected="true"] {
    color: #FFFFFF !important;
    border-bottom-color: var(--nw-red) !important;
}

/* Card do Assistente de Dados */
.nw-ai-answer {
    background: #141416;
    border: 1px solid #26262A;
    border-left: 3px solid var(--nw-red);
    border-radius: 18px;
    padding: 1.15rem 1.35rem;
    margin-top: 0.75rem;
    margin-bottom: 0.65rem;
}

.nw-ai-answer-label {
    font-family: 'DotGothic16', monospace;
    font-size: 0.72rem;
    letter-spacing: 0.14em;
    color: var(--nw-red);
    text-transform: uppercase;
    margin-bottom: 6px;
}

.nw-ai-answer-text {
    font-family: 'Inter', sans-serif;
    font-size: 1rem;
    line-height: 1.55;
    color: #F5F5F7;
}

[data-testid="stExpander"] {
    background: #111113 !important;
    border: 1px solid #242428 !important;
    border-radius: 16px !important;
}

[data-testid="stForm"] {
    background: #111113 !important;
    border: 1px solid #242428 !important;
    border-radius: 18px !important;
    padding: 0.75rem 0.9rem !important;
}
</style>
"""
