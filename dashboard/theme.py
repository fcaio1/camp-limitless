"""Cromo escuro do matplotlib para o dashboard.

Vive em `dashboard/` e nao em `limitless/` de proposito: e config do frontend.
As funcoes `analysis.plot_*` seguem agnosticas de tema — as cores das series
funcionam nos dois fundos, so o cromo (surface, tinta, grid) muda por modo.
"""

from __future__ import annotations

import matplotlib.pyplot as plt

# Medidos do proprio Streamlit em runtime (getComputedStyle da .stApp no tema
# escuro) — hardcodar o default do matplotlib deixaria um retangulo branco no
# meio da pagina.
STREAMLIT_SURFACE = "#0e1117"
STREAMLIT_INK = "#fafafa"

DARK_RCPARAMS = {
    "figure.facecolor": STREAMLIT_SURFACE,
    "axes.facecolor": STREAMLIT_SURFACE,
    "savefig.facecolor": STREAMLIT_SURFACE,
    "text.color": STREAMLIT_INK,
    "axes.titlecolor": STREAMLIT_INK,
    "axes.labelcolor": "#c3c2b7",
    "xtick.color": "#898781",
    "ytick.color": "#898781",
    "axes.edgecolor": "#383835",
    # Grid recessivo: hairline solido um tom acima da surface, atras das marcas.
    "axes.grid": True,
    "axes.grid.axis": "x",
    "axes.axisbelow": True,
    "grid.color": "#2c2c2a",
    "grid.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
    # Boxplot desenha as linhas em preto por default — invisivel na surface.
    "boxplot.boxprops.color": "#c3c2b7",
    "boxplot.whiskerprops.color": "#c3c2b7",
    "boxplot.capprops.color": "#c3c2b7",
    "boxplot.medianprops.color": STREAMLIT_INK,
    "boxplot.flierprops.markeredgecolor": "#898781",
    # st.pyplot encolhe o PNG ate a largura da coluna; fonte maior compensa.
    "font.size": 11,
    "axes.titlesize": 13,
    "legend.facecolor": STREAMLIT_SURFACE,
    "legend.edgecolor": "#383835",
    "legend.labelcolor": "#c3c2b7",
}


def apply_dark_theme() -> None:
    """Aplica o cromo escuro ao matplotlib do processo do Streamlit."""
    plt.rcParams.update(DARK_RCPARAMS)
