"""Testes para dashboard.theme."""

import matplotlib

matplotlib.use("Agg")  # backend nao-interativo para CI/headless

import matplotlib.pyplot as plt  # noqa: E402

from dashboard.theme import STREAMLIT_SURFACE, apply_dark_theme  # noqa: E402


def test_apply_dark_theme_define_surface():
    """Figura e eixos passam a usar a surface do Streamlit, nao o branco."""
    with plt.rc_context():
        apply_dark_theme()

        assert plt.rcParams["figure.facecolor"] == STREAMLIT_SURFACE
        assert plt.rcParams["axes.facecolor"] == STREAMLIT_SURFACE
        assert plt.rcParams["savefig.facecolor"] == STREAMLIT_SURFACE


def test_apply_dark_theme_aumenta_a_fonte_base():
    """Fonte maior compensa o downscale do st.pyplot em coluna dupla."""
    with plt.rc_context():
        padrao = plt.rcParams["font.size"]
        apply_dark_theme()

        assert plt.rcParams["font.size"] > padrao
