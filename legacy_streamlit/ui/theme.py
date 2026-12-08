"""Единая безопасная визуальная тема Research Lab.

Содержимое из пользовательских данных никогда не вставляется в HTML без escape.
Статистические вычисления и хранение проектных данных не зависят от этого файла.
"""
from __future__ import annotations

from html import escape



PALETTE = {
    "primary": "#117C75",
    "primary_hover": "#0F625D",
    "ink": "#1F2937",
    "muted": "#64748B",
    "surface": "#FFFFFF",
    "canvas": "#F5F7FA",
    "border": "#E2E8F0",
}

# CSS влияет на общий визуальный слой, но НЕ меняет логику/ключи виджетов.
# Базовые цвета заданы штатным config.toml. Здесь только размещение и детали.
STYLES = r"""
<style>
:root { --so-teal: #117C75; --so-text: #1F2937; --so-muted: #64748B;
        --so-border: #E2E8F0; --so-background: #F5F7FA; }
[data-testid="stAppViewContainer"] { background: var(--so-background); }
[data-testid="stHeader"] { background: rgba(245,247,250,.95); }
[data-testid="stSidebar"] { background: #FFFFFF; border-right: 1px solid var(--so-border); }
[data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top: 1.3rem; }
.block-container { padding-top: 1.8rem; padding-bottom: 4rem; max-width: 1440px; }
h1, h2, h3 { letter-spacing: -.025em; color: var(--so-text); }
h1 { font-weight: 740; }
[data-testid="stMetric"] { background: #FFFFFF; border: 1px solid var(--so-border);
    border-radius: 14px; padding: 14px 16px; min-height: 98px; }
[data-testid="stMetricLabel"] { color: var(--so-muted); }
[data-testid="stVerticalBlockBorderWrapper"] > div { border-radius: 14px; }
[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: 5px; overflow-x: auto; padding-bottom: 4px; }
[data-testid="stTabs"] [data-baseweb="tab"] { white-space: nowrap; border-radius: 10px 10px 0 0; }
[data-testid="stDataFrame"] { border-radius: 10px; overflow: hidden; }
[data-testid="stAlert"] { border-radius: 11px; }
[data-testid="stButton"] button, [data-testid="stFormSubmitButton"] button { border-radius: 10px; }
[data-testid="stSidebar"] [data-testid="stButton"] button { width: 100%; }
.so-eyebrow { color: #117C75; font-weight: 700; letter-spacing: .12em;
    text-transform: uppercase; font-size: .72rem; margin-bottom: .25rem; }
.so-lead { color: #64748B; margin-top: -.5rem; font-size: 1rem; max-width: 800px; }
.so-brand { display: flex; align-items: center; gap: 11px; margin-bottom: 10px; }
.so-logo { display: grid; place-items: center; width: 38px; height: 38px;
    border-radius: 11px; color: white; background: #117C75; font-weight: 800; font-size: 1.1rem; }
.so-brand-title { font-size: 1.05rem; font-weight: 760; color: #1F2937; line-height: 1.15; }
.so-brand-subtitle { font-size: .70rem; color: #64748B; line-height: 1.25; }
.so-divider { border-top: 1px solid #E2E8F0; margin: .65rem 0 1rem; }
.so-chip { display: inline-block; font-size: .78rem; font-weight: 600;
    color: #0F625D; background: #E1F2EF; padding: 5px 9px; border-radius: 999px; }
.so-card-label { font-size: .73rem; color: #64748B; text-transform: uppercase;
    font-weight: 650; letter-spacing: .075em; margin-bottom: 8px; }
.so-kicker { color: #64748B; font-size: .88rem; }
.so-data-title { font-size: 1.06rem; font-weight: 700; color: #1F2937; }
.so-quiet { color: #64748B; font-size: .82rem; }
@media (max-width: 680px) {
  .block-container { padding: 1rem .8rem 2rem; }
  h1 { font-size: 1.7rem; }
  [data-testid="stMetric"] { min-height: 80px; padding: 10px; }
}
</style>
"""


def inject_theme() -> None:
    """Вставить один раз сразу после st.set_page_config."""
    import streamlit as st
    st.markdown(STYLES, unsafe_allow_html=True)


def brand_html() -> str:
    return ("<div class='so-brand'><div class='so-logo'>S</div>"
            "<div><div class='so-brand-title'>Stat_obr</div>"
            "<div class='so-brand-subtitle'>Research Workspace</div></div></div>")


def source_label(name: str, version: int) -> str:
    """Короткая безопасная подпись источника для HTML-фрагментов."""
    return f"<span class='so-chip'>{escape(name)} · v{int(version)}</span>"
