"""Streamlit entry point.

Provides the UI (project name + prompt text area + "Generate Analysis"
button), orchestrates the LLM call, validates/parses the JSON response, and
generates a downloadable PDF - the complete end-to-end workflow.

This module only implements presentation (layout/CSS/UX). All backend
behavior - the LLM call, JSON schema/validation, and document generation -
is unchanged and delegated to the existing modules (llm.py, models.py,
lh_docx_generator.py, docx_to_pdf.py, excel_generator.py).
"""

from __future__ import annotations

import os
import shutil
from html import escape as html_escape

import streamlit as st

from llm import LLMError, generate_response
from models import AnalysisResult, ModelValidationError, parse_llm_response
from lh_docx_generator import LHDocumentGenerationError, generate_lastenheft_docx
from docx_to_pdf import DocxToPdfError, convert_docx_to_pdf
from excel_generator import (
    ExcelGenerationError,
    build_excel_filename,
    generate_test_case_excel,
    save_excel_to_output,
)
from prompts import build_user_prompt

st.set_page_config(
    page_title="BGSW POC DOCUMENT GENERATOR",
    page_icon="\u2726",
    layout="wide",
    initial_sidebar_state="expanded",
)

_PRIORITY_CLASSES = {"high": "badge-high", "medium": "badge-medium", "low": "badge-low"}
_RISK_CLASSES = {"high": "badge-high", "medium": "badge-medium", "low": "badge-low"}
_TEST_TYPE_CLASSES = {
    "positive": "badge-positive",
    "negative": "badge-negative",
    "edge": "badge-edge",
    "edge case": "badge-edge",
}

_EXAMPLE_PROMPTS = [
    (
        "Feature requirement",
        "Allow employees to cancel an approved leave request before the leave "
        "start date, and automatically restore the cancelled days to their "
        "leave balance.",
    ),
    (
        "New application idea",
        "A lightweight internal tool for tracking hardware lab equipment "
        "bookings across teams, with approval workflow and utilization "
        "reports.",
    ),
    (
        "System enhancement",
        "Add multi-factor authentication to the existing customer portal "
        "login flow without breaking single sign-on for enterprise "
        "customers.",
    ),
    (
        "Technical requirement",
        "The reporting service must export large datasets (500k+ rows) as "
        "CSV without timing out or exhausting server memory.",
    ),
    (
        "Business problem",
        "Sales reps currently track quotes in spreadsheets, causing version "
        "conflicts and lost revisions. We need a shared way to manage quote "
        "drafts and approvals.",
    ),
    (
        "Existing system improvement",
        "The current order search screen is slow with large result sets and "
        "does not support filtering by date range or status.",
    ),
]

_GENERATION_STAGES = [
    "Understanding project context",
    "Extracting requirements",
    "Building impact analysis",
    "Generating test cases",
    "Preparing document",
]


def _esc(value: object) -> str:
    """HTML-escape a value before interpolating it into custom markup.

    Every field rendered below originates from the LLM response, so escaping
    is required to prevent HTML/script injection since these snippets are
    rendered with unsafe_allow_html=True.
    """
    return html_escape(str(value), quote=True)


def _badge(label: str, classes: dict[str, str]) -> str:
    css_class = classes.get(str(label).strip().lower(), "badge-neutral")
    return f'<span class="badge {css_class}">{_esc(label)}</span>'


def _check_local_ai_status() -> bool:
    """Best-effort, read-only check of local AI availability for the status
    indicator only. Does not alter how the LLM is invoked (see llm.py)."""
    try:
        return shutil.which("ollama") is not None and bool(os.environ.get("OLLAMA_MODEL", "").strip())
    except Exception:
        return False


def _inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        html, body, [class*="css"] { font-family: 'Inter', -apple-system, sans-serif; }

        :root {
            --bg-app: #0A0E1A;
            --bg-card: #10162A;
            --bg-card-alt: #151C33;
            --border-subtle: #262F4A;
            --accent: #3B82F6;
            --accent-soft: rgba(59, 130, 246, 0.14);
            --accent-blue: #3B82F6;
            --accent-cyan: #22D3EE;
            --accent-purple: #A855F7;
            --accent-pink: #EC4899;
            --gradient-primary: linear-gradient(135deg, #3B82F6 0%, #A855F7 100%);
            --gradient-export: linear-gradient(135deg, #22D3EE 0%, #3B82F6 100%);
            --text-main: #F1F5F9;
            --text-muted: #93A0B8;
            --success: #22C55E;
            --error: #EF4444;
        }

        .stApp { background: var(--bg-app); }
        section[data-testid="stSidebar"] {
            background: #0A0C0F;
            border-right: 1px solid var(--border-subtle);
        }
        header[data-testid="stHeader"] { background: transparent; }
        #MainMenu, footer { visibility: hidden; }

        h1, h2, h3, h4, h5, h6, p, span, label, div { color: var(--text-main); }

        /* ---------- Top header ---------- */
        .app-header {
            position: relative;
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0.9rem 1.4rem;
            margin-bottom: 1.1rem;
            background: var(--bg-card);
            border: 1px solid var(--border-subtle);
            border-radius: 14px;
            overflow: hidden;
        }
        .app-header::before {
            content: "";
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 3px;
            background: linear-gradient(90deg, var(--accent-blue), var(--accent-cyan), var(--accent-purple));
        }
        .app-header .brand { display: flex; flex-direction: column; }
        .app-header .brand-title {
            font-size: 1.28rem;
            font-weight: 800;
            letter-spacing: -0.01em;
            color: var(--text-main);
        }
        .app-header .brand-subtitle {
            font-size: 0.82rem;
            color: var(--text-muted);
            margin-top: 0.1rem;
        }
        .status-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            padding: 0.35rem 0.85rem;
            border-radius: 999px;
            border: 1px solid var(--border-subtle);
            background: var(--bg-card-alt);
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.03em;
            color: var(--text-muted);
        }
        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            display: inline-block;
        }
        .status-dot.online { background: var(--success); box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.18), 0 0 8px rgba(34, 197, 94, 0.55); }
        .status-dot.offline { background: var(--error); box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.18), 0 0 8px rgba(239, 68, 68, 0.5); }

        /* ---------- Hero ---------- */
        .hero-section {
            padding: 1.8rem 2rem;
            margin-bottom: 1.6rem;
            border-radius: 16px;
            border: 1px solid var(--border-subtle);
            background:
                radial-gradient(900px 260px at 0% 0%, rgba(59, 130, 246, 0.14), transparent 60%),
                radial-gradient(800px 260px at 100% 0%, rgba(168, 85, 247, 0.12), transparent 60%),
                var(--bg-card);
        }
        .hero-section h1 {
            font-size: 1.9rem;
            font-weight: 800;
            letter-spacing: -0.015em;
            margin: 0 0 0.55rem 0;
            line-height: 1.25;
            background: linear-gradient(90deg, #F1F5F9 0%, var(--accent-cyan) 55%, var(--accent-purple) 100%);
            -webkit-background-clip: text;
            background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .hero-section p {
            font-size: 0.98rem;
            color: var(--text-muted);
            max-width: 780px;
            margin: 0;
            line-height: 1.55;
        }

        /* ---------- Cards ---------- */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 14px !important;
            border-color: var(--border-subtle) !important;
            background: var(--bg-card);
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }
        div[data-testid="stVerticalBlockBorderWrapper"]:hover {
            border-color: rgba(59, 130, 246, 0.4) !important;
            box-shadow: 0 8px 28px -12px rgba(59, 130, 246, 0.35);
        }
        .section-title {
            font-size: 1.05rem;
            font-weight: 700;
            color: var(--text-main);
            margin: 0 0 0.2rem 0;
        }
        .section-caption {
            font-size: 0.83rem;
            color: var(--text-muted);
            margin: 0 0 1rem 0;
        }

        /* ---------- Inputs ---------- */
        .stTextInput input, .stTextArea textarea {
            background: var(--bg-card-alt) !important;
            border: 1px solid var(--border-subtle) !important;
            border-radius: 10px !important;
            color: var(--text-main) !important;
        }
        .stTextInput input:focus, .stTextArea textarea:focus {
            border-color: var(--accent-cyan) !important;
            box-shadow: 0 0 0 1px var(--accent-cyan), 0 0 12px rgba(34, 211, 238, 0.25) !important;
        }
        .char-counter {
            text-align: right;
            font-size: 0.75rem;
            color: var(--text-muted);
            margin-top: -0.6rem;
        }

        /* ---------- Buttons ---------- */
        .stButton > button, .stDownloadButton > button {
            border-radius: 10px;
            font-weight: 600;
            border: 1px solid var(--border-subtle);
            transition: transform 0.14s ease, border-color 0.14s ease, box-shadow 0.14s ease;
        }
        .stButton > button:hover, .stDownloadButton > button:hover {
            transform: translateY(-1px);
            border-color: var(--accent-cyan);
            box-shadow: 0 6px 18px -6px rgba(34, 211, 238, 0.35);
        }
        .stButton > button[kind="primary"] {
            background: var(--gradient-primary) !important;
            border-color: transparent !important;
            color: #FFFFFF !important;
            box-shadow: 0 6px 20px -6px rgba(139, 92, 246, 0.55);
        }
        .stButton > button[kind="primary"]:hover {
            box-shadow: 0 10px 28px -6px rgba(139, 92, 246, 0.7);
            border-color: transparent !important;
        }
        .stDownloadButton > button[kind="primary"] {
            background: var(--gradient-export) !important;
            border-color: transparent !important;
            color: #06121C !important;
            box-shadow: 0 6px 20px -6px rgba(34, 211, 238, 0.55);
        }
        .stDownloadButton > button[kind="primary"]:hover {
            box-shadow: 0 10px 28px -6px rgba(34, 211, 238, 0.7);
            border-color: transparent !important;
        }

        /* ---------- Badges ---------- */
        .badge {
            display: inline-block;
            padding: 0.15rem 0.65rem;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.02em;
            margin-right: 0.35rem;
            border: 1px solid transparent;
        }
        .badge-high, .badge-negative { background: rgba(239, 68, 68, 0.12); color: #FCA5A5; border-color: rgba(239, 68, 68, 0.32); }
        .badge-medium { background: rgba(236, 72, 153, 0.12); color: #F3A8CE; border-color: rgba(236, 72, 153, 0.3); }
        .badge-low, .badge-positive { background: rgba(34, 197, 94, 0.12); color: #6EE7A0; border-color: rgba(34, 197, 94, 0.32); }
        .badge-neutral, .badge-edge { background: var(--accent-soft); color: var(--accent-cyan); border-color: rgba(34, 211, 238, 0.32); }

        /* ---------- Item cards ---------- */
        .item-card {
            border: 1px solid var(--border-subtle);
            background: var(--bg-card-alt);
            border-radius: 12px;
            padding: 1.05rem 1.3rem;
            margin-bottom: 0.9rem;
            transition: border-color 0.15s ease, box-shadow 0.15s ease, transform 0.15s ease;
        }
        .item-card:hover {
            transform: translateY(-1px);
            border-color: rgba(59, 130, 246, 0.4);
            box-shadow: 0 8px 22px -12px rgba(59, 130, 246, 0.4);
        }
        .item-card h4 { margin: 0 0 0.5rem 0; font-size: 1.0rem; color: var(--text-main); }
        .item-card p { margin: 0.35rem 0; color: var(--text-main); font-size: 0.92rem; word-wrap: break-word; }
        .item-card ul, .item-card ol { margin: 0.35rem 0 0 0; padding-left: 1.2rem; }
        .item-card li { margin-bottom: 0.2rem; font-size: 0.9rem; color: var(--text-main); }
        .item-card .muted { color: var(--text-muted); }
        .item-card .id-tag {
            font-size: 0.72rem;
            font-weight: 700;
            color: var(--accent-cyan);
            letter-spacing: 0.04em;
            text-transform: uppercase;
        }
        .item-card .id-tag.id-tag-req { color: var(--accent-blue); }
        .item-card .id-tag.id-tag-impact { color: var(--accent-purple); }
        .item-card .id-tag.id-tag-test { color: var(--accent-cyan); }

        /* ---------- Metric cards ---------- */
        .metric-card {
            position: relative;
            overflow: hidden;
            background: var(--bg-card-alt);
            border: 1px solid var(--border-subtle);
            border-radius: 14px;
            padding: 1.1rem 1.2rem;
            transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
        }
        .metric-card::before {
            content: "";
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 3px;
            background: var(--metric-accent, var(--accent-blue));
        }
        .metric-card:hover {
            transform: translateY(-2px);
            border-color: var(--metric-accent, var(--accent-blue));
            box-shadow: 0 10px 26px -14px var(--metric-accent, var(--accent-blue));
        }
        .metric-card .metric-icon { font-size: 0.8rem; margin-bottom: 0.45rem; }
        .metric-card .metric-label {
            font-size: 0.82rem;
            color: var(--text-muted);
            font-weight: 600;
            margin: 0 0 0.3rem 0;
        }
        .metric-card .metric-value {
            font-size: 1.9rem;
            font-weight: 800;
            color: var(--text-main);
            margin: 0;
        }

        /* ---------- Tabs ---------- */
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.4rem;
            border-bottom: 1px solid var(--border-subtle);
        }
        .stTabs [data-baseweb="tab"] {
            background: transparent;
            border-radius: 8px 8px 0 0;
            color: var(--text-muted);
            font-weight: 600;
            padding: 0.5rem 1rem;
        }
        .stTabs [aria-selected="true"] {
            color: var(--text-main) !important;
            background: linear-gradient(180deg, rgba(59, 130, 246, 0.14), rgba(168, 85, 247, 0.06)) !important;
            border-bottom: 2px solid transparent !important;
            border-image: linear-gradient(90deg, var(--accent-blue), var(--accent-purple)) 1;
        }

        /* ---------- Expanders ---------- */
        div[data-testid="stExpander"] {
            border: 1px solid var(--border-subtle);
            border-radius: 10px;
            background: var(--bg-card-alt);
        }

        /* ---------- Alerts / status cards ---------- */
        .status-card {
            border-radius: 12px;
            padding: 1rem 1.2rem;
            margin: 0.6rem 0 1rem 0;
            border: 1px solid;
        }
        .status-card.error {
            background: rgba(229, 72, 77, 0.08);
            border-color: rgba(229, 72, 77, 0.35);
        }
        .status-card.success {
            background: rgba(47, 191, 113, 0.08);
            border-color: rgba(47, 191, 113, 0.35);
        }
        .status-card h4 { margin: 0 0 0.3rem 0; font-size: 0.98rem; }
        .status-card p { margin: 0; font-size: 0.86rem; color: var(--text-muted); }
        .status-card.error h4 { color: var(--error); }
        .status-card.success h4 { color: var(--success); }

        /* ---------- Sidebar ---------- */
        .sidebar-brand {
            font-size: 1.05rem;
            font-weight: 800;
            color: var(--text-main);
            margin-bottom: 0.2rem;
        }
        .sidebar-caption {
            font-size: 0.78rem;
            color: var(--text-muted);
            margin-bottom: 1.1rem;
        }
        .sidebar-divider { border-top: 1px solid var(--border-subtle); margin: 1.1rem 0; }

        /* ---------- Sidebar navigation buttons ---------- */
        section[data-testid="stSidebar"] .stButton > button {
            width: 100%;
            display: flex;
            justify-content: flex-start;
            text-align: left;
            background: transparent !important;
            border: 1px solid transparent !important;
            border-left: 3px solid transparent !important;
            color: var(--text-muted) !important;
            font-size: 0.86rem;
            font-weight: 600;
            padding: 0.45rem 0.6rem !important;
            border-radius: 8px !important;
            box-shadow: none !important;
            transform: none !important;
            margin-bottom: 0.15rem;
        }
        section[data-testid="stSidebar"] .stButton > button:hover {
            background: var(--bg-card-alt) !important;
            color: var(--text-main) !important;
            border-color: var(--border-subtle) !important;
            border-left-color: var(--border-subtle) !important;
            box-shadow: none !important;
            transform: none !important;
        }
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] {
            background: var(--bg-card-alt) !important;
            color: var(--text-main) !important;
            border-color: var(--border-subtle) !important;
            box-shadow: none !important;
        }
        .st-key-nav_overview button[kind="primary"] { border-left-color: var(--accent-blue) !important; }
        .st-key-nav_requirements button[kind="primary"] {
            border-left-color: var(--accent-blue) !important;
            color: var(--accent-blue) !important;
            background: rgba(59, 130, 246, 0.12) !important;
        }
        .st-key-nav_impact button[kind="primary"] {
            border-left-color: var(--accent-purple) !important;
            color: var(--accent-purple) !important;
            background: rgba(168, 85, 247, 0.12) !important;
        }
        .st-key-nav_tests button[kind="primary"] {
            border-left-color: var(--accent-cyan) !important;
            color: var(--accent-cyan) !important;
            background: rgba(34, 211, 238, 0.12) !important;
        }
        .st-key-nav_export button[kind="primary"] {
            border-left-color: var(--accent-pink) !important;
            color: var(--accent-pink) !important;
            background: rgba(236, 72, 153, 0.12) !important;
        }

        /* ---------- Results header ---------- */
        .results-heading h2 { font-size: 1.35rem; font-weight: 800; margin: 0 0 0.2rem 0; }
        .results-heading p { font-size: 0.9rem; color: var(--text-muted); margin: 0 0 1rem 0; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _init_session_state() -> None:
    st.session_state.setdefault("analysis_result", None)
    st.session_state.setdefault("lastenheft_pdf_bytes", None)
    st.session_state.setdefault("lastenheft_pdf_filename", None)
    st.session_state.setdefault("lastenheft_docx_bytes", None)
    st.session_state.setdefault("lastenheft_docx_filename", None)
    st.session_state.setdefault("test_case_excel_bytes", None)
    st.session_state.setdefault("test_case_excel_filename", None)
    st.session_state.setdefault("generation_error", None)
    st.session_state.setdefault("export_error", None)
    st.session_state.setdefault("project_name_input", "")
    st.session_state.setdefault("project_prompt_input", "")
    st.session_state.setdefault("active_section", "Overview")


def _render_header(ai_online: bool) -> None:
    dot_class = "online" if ai_online else "offline"
    label = "LOCAL AI" if ai_online else "LOCAL AI OFFLINE"
    st.markdown(
        f"""
        <div class="app-header">
            <div class="brand">
                <span class="brand-title">BGSW POC DOCUMENT GENERATOR</span>
                <span class="brand-subtitle">Requirement &amp; Test Document Generator</span>
            </div>
            <div class="status-pill">
                <span class="status-dot {dot_class}"></span>{label}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_hero() -> None:
    st.markdown(
        """
        <div class="hero-section">
            <h1>Turn ideas into engineering-ready documentation</h1>
            <p>Transform any software requirement or project description into structured
            requirements, impact analysis, test cases, and a downloadable LH document.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_sidebar(ai_online: bool) -> None:
    with st.sidebar:
        st.markdown('<div class="sidebar-brand">BGSW POC DOCUMENT GENERATOR</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="sidebar-caption">Enterprise AI documentation workspace</div>',
            unsafe_allow_html=True,
        )

        active_section = st.session_state.active_section
        nav_items = [
            ("overview", "\u25FB", "Overview"),
            ("requirements", "\U0001F535", "Requirements"),
            ("impact", "\U0001F7E3", "Impact Analysis"),
            ("tests", "\U0001F7E2", "Test Cases"),
            ("export", "\U0001FA77", "Export"),
        ]
        for slug, icon, label in nav_items:
            is_active = active_section == label
            if st.button(
                f"{icon}  {label}",
                key=f"nav_{slug}",
                width="stretch",
                type="primary" if is_active else "secondary",
            ):
                st.session_state.active_section = label

        st.markdown('<div class="sidebar-divider"></div>', unsafe_allow_html=True)

        dot_class = "online" if ai_online else "offline"
        st.markdown(
            f"""
            <div class="status-pill" style="width: fit-content;">
                <span class="status-dot {dot_class}"></span>Local AI
            </div>
            <div class="sidebar-caption" style="margin-top:0.5rem;">Ollama</div>
            """,
            unsafe_allow_html=True,
        )


def _render_error_card(title: str, message: str, technical_detail: str | None = None) -> None:
    st.markdown(
        f"""
        <div class="status-card error">
            <h4>{_esc(title)}</h4>
            <p>{_esc(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if technical_detail:
        with st.expander("Technical details"):
            st.code(technical_detail)


def _handle_clear() -> None:
    st.session_state.project_name_input = ""
    st.session_state.project_prompt_input = ""
    st.session_state.analysis_result = None
    st.session_state.lastenheft_pdf_bytes = None
    st.session_state.lastenheft_pdf_filename = None
    st.session_state.lastenheft_docx_bytes = None
    st.session_state.lastenheft_docx_filename = None
    st.session_state.test_case_excel_bytes = None
    st.session_state.test_case_excel_filename = None
    st.session_state.generation_error = None
    st.session_state.export_error = None


def _render_input_section() -> tuple[bool, str, str]:
    with st.container(border=True):
        st.markdown('<p class="section-title">Project Input</p>', unsafe_allow_html=True)
        st.markdown(
            '<p class="section-caption">Describe any software or project idea in plain '
            "language - the AI will structure it into requirements, impact analysis, and "
            "test cases.</p>",
            unsafe_allow_html=True,
        )

        st.text_input(
            "Project Name (optional)",
            placeholder="e.g. Employee Leave Management",
            key="project_name_input",
        )

        st.text_area(
            "Project / Requirement Description",
            height=220,
            placeholder=(
                "Describe your project, feature, problem statement, technical requirement, "
                "or any software-related request..."
            ),
            key="project_prompt_input",
        )

        char_count = len(st.session_state.project_prompt_input or "")
        st.markdown(f'<p class="char-counter">{char_count} characters</p>', unsafe_allow_html=True)

        with st.expander("Example prompts"):
            for label, example in _EXAMPLE_PROMPTS:
                st.markdown(f"**{label}**")
                st.caption(example)

        col_clear, col_generate = st.columns([1, 3])
        with col_clear:
            st.button("Clear", width="stretch", on_click=_handle_clear)
        with col_generate:
            generate_clicked = st.button(
                "\u2726 Generate Analysis",
                type="primary",
                width="stretch",
            )

    return generate_clicked, st.session_state.project_name_input, st.session_state.project_prompt_input


def _handle_generate(project_name: str, project_prompt: str) -> None:
    """Run the full LLM -> validation -> document pipeline and update session state."""
    st.session_state.analysis_result = None
    st.session_state.lastenheft_pdf_bytes = None
    st.session_state.lastenheft_pdf_filename = None
    st.session_state.lastenheft_docx_bytes = None
    st.session_state.lastenheft_docx_filename = None
    st.session_state.test_case_excel_bytes = None
    st.session_state.test_case_excel_filename = None
    st.session_state.generation_error = None
    st.session_state.export_error = None

    with st.status("Analyzing your request", expanded=True) as status:
        st.write(f"\u2713 {_GENERATION_STAGES[0]}")
        try:
            user_message = build_user_prompt(project_name, project_prompt)
            raw_response = generate_response(user_message)
        except ValueError as exc:
            status.update(label="Generation failed", state="error", expanded=False)
            _render_error_card(
                "Generation failed",
                "Unable to generate the analysis. Please check your input and try again.",
                str(exc),
            )
            return
        except LLMError as exc:
            status.update(label="Generation failed", state="error", expanded=False)
            st.session_state.generation_error = str(exc)
            _render_error_card(
                "Generation failed",
                "Unable to generate the analysis. Please verify that the local AI service "
                "is running and try again.",
                str(exc),
            )
            return

        st.write(f"\u2713 {_GENERATION_STAGES[1]}")
        try:
            result = parse_llm_response(raw_response)
        except ModelValidationError as exc:
            status.update(label="Generation failed", state="error", expanded=False)
            st.session_state.generation_error = str(exc)
            _render_error_card(
                "Generation failed",
                "Unable to generate the analysis. Please verify that the local AI service "
                "is running and try again.",
                str(exc),
            )
            return

        st.write(f"\u2713 {_GENERATION_STAGES[2]}")
        st.write(f"\u2713 {_GENERATION_STAGES[3]}")
        st.session_state.analysis_result = result

        st.write(f"\u2713 {_GENERATION_STAGES[4]}")
        try:
            effective_name = result.project.name or project_name

            docx_path = generate_lastenheft_docx(result)
            pdf_path = docx_path.with_suffix(".pdf")
            convert_docx_to_pdf(docx_path, pdf_path)

            lastenheft_docx_bytes = docx_path.read_bytes()
            lastenheft_docx_filename = docx_path.name
            lastenheft_pdf_bytes = pdf_path.read_bytes()
            lastenheft_pdf_filename = pdf_path.name
        except LHDocumentGenerationError as exc:
            status.update(label="Document preparation failed", state="error", expanded=False)
            st.session_state.export_error = str(exc)
            return
        except DocxToPdfError as exc:
            status.update(label="Document preparation failed", state="error", expanded=False)
            st.session_state.export_error = str(exc)
            return

        try:
            test_case_bytes = generate_test_case_excel(result)
            test_case_filename = build_excel_filename(effective_name, "TestCases")
            save_excel_to_output(test_case_bytes, test_case_filename)
        except ExcelGenerationError as exc:
            status.update(label="Document preparation failed", state="error", expanded=False)
            st.session_state.export_error = str(exc)
            return

        status.update(label="Analysis complete", state="complete", expanded=False)

    st.session_state.lastenheft_pdf_bytes = lastenheft_pdf_bytes
    st.session_state.lastenheft_pdf_filename = lastenheft_pdf_filename
    st.session_state.lastenheft_docx_bytes = lastenheft_docx_bytes
    st.session_state.lastenheft_docx_filename = lastenheft_docx_filename
    st.session_state.test_case_excel_bytes = test_case_bytes
    st.session_state.test_case_excel_filename = test_case_filename

    if st.session_state.export_error:
        _render_error_card(
            "Document preparation failed",
            "The analysis was generated, but the exportable document could not be "
            "prepared. You can still review the results below.",
            st.session_state.export_error,
        )


def _render_metric_card(label: str, value: int, accent_var: str, icon: str) -> None:
    st.markdown(
        f"""
        <div class="metric-card" style="--metric-accent: var({accent_var});">
            <div class="metric-icon">{icon}</div>
            <p class="metric-label">{_esc(label)}</p>
            <p class="metric-value">{value}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_results_header(result: AnalysisResult) -> None:
    st.markdown(
        """
        <div class="results-heading">
            <h2>Analysis Complete</h2>
            <p>Your engineering documentation is ready.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    col1, col2, col3 = st.columns(3)
    with col1:
        _render_metric_card("Requirements", len(result.requirements), "--accent-blue", "\U0001F535")
    with col2:
        _render_metric_card("Impact Areas", len(result.impact_analysis), "--accent-purple", "\U0001F7E3")
    with col3:
        _render_metric_card("Test Cases", len(result.test_cases), "--accent-cyan", "\U0001F7E2")


def _render_requirements_tab(result: AnalysisResult) -> None:
    if not result.requirements:
        st.info("No requirements were generated from the provided input.")
        return
    for req in result.requirements:
        ac_html = "".join(f"<li>{_esc(ac)}</li>" for ac in req.acceptance_criteria)
        if not ac_html:
            ac_html = "<li>Not specified</li>"
        st.markdown(
            f"""
            <div class="item-card">
                <div class="id-tag id-tag-req">{_esc(req.id)}</div>
                <h4>{_esc(req.type)}</h4>
                <p>{_badge(req.priority, _PRIORITY_CLASSES)}
                   <span class="muted">Source: {_esc(req.source)}</span></p>
                <p><strong>Description</strong><br>{_esc(req.description)}</p>
                <p style="margin-bottom:0;"><strong>Acceptance Criteria</strong></p>
                <ul>{ac_html}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_impact_tab(result: AnalysisResult) -> None:
    if not result.impact_analysis:
        st.info("The provided input did not contain enough information to determine impact.")
        return
    for item in result.impact_analysis:
        st.markdown(
            f"""
            <div class="item-card">
                <div class="id-tag id-tag-impact">{_esc(item.id)}</div>
                <h4>{_esc(item.area)}</h4>
                <p>{_badge(item.impact_type, {})} {_badge(item.risk, _RISK_CLASSES)}</p>
                <p><strong>Description</strong><br>{_esc(item.description)}</p>
                <p><strong>Recommended Action</strong><br>{_esc(item.recommended_action)}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_tests_tab(result: AnalysisResult) -> None:
    if not result.test_cases:
        st.info("No test cases were generated.")
        return
    for tc in result.test_cases:
        preconditions_block = ""
        if tc.preconditions:
            items = "".join(f"<li>{_esc(p)}</li>" for p in tc.preconditions)
            preconditions_block = (
                f'<p style="margin-bottom:0;"><strong>Preconditions</strong></p><ul>{items}</ul>'
            )

        steps_block = ""
        if tc.steps:
            items = "".join(f"<li>{_esc(s)}</li>" for s in tc.steps)
            steps_block = f'<p style="margin-bottom:0;"><strong>Steps</strong></p><ol>{items}</ol>'

        with st.expander(f"{tc.id}  \u2022  {tc.feature}", expanded=False):
            st.markdown(
                f"""
                <div class="item-card" style="margin-bottom:0;">
                    <div class="id-tag id-tag-test">{_esc(tc.id)}</div>
                    <p><span class="muted">Requirement:</span> {_esc(tc.requirement_id)}
                       &nbsp;{_badge(tc.test_type, _TEST_TYPE_CLASSES)}</p>
                    <p><strong>Scenario</strong><br>{_esc(tc.scenario)}</p>
                    {preconditions_block}
                    {steps_block}
                    <p><strong>Expected Result</strong><br>{_esc(tc.expected_result)}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_section_heading(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="results-heading">
            <h2>{_esc(title)}</h2>
            <p>{_esc(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_export_section() -> None:
    with st.container(border=True):
        st.markdown('<p class="section-title">Documentation Ready</p>', unsafe_allow_html=True)
        st.markdown(
            '<p class="section-caption">Export the complete analysis as an LH document.</p>',
            unsafe_allow_html=True,
        )

        if st.session_state.lastenheft_pdf_bytes is not None:
            st.markdown(
                """
                <div class="status-card success">
                    <h4>\u2713 LH document generated successfully</h4>
                    <p>Your LH document, DOCX source, and test case spreadsheet are ready to download.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            dl_col1, dl_col2, dl_col3 = st.columns(3)
            with dl_col1:
                st.download_button(
                    label="\u2193 Export LH Document",
                    data=st.session_state.lastenheft_pdf_bytes,
                    file_name=st.session_state.lastenheft_pdf_filename or "lastenheft.pdf",
                    mime="application/pdf",
                    type="primary",
                    width="stretch",
                )
            with dl_col2:
                st.download_button(
                    label="\u2193 Download LH DOCX",
                    data=st.session_state.lastenheft_docx_bytes,
                    file_name=st.session_state.lastenheft_docx_filename or "lastenheft.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    width="stretch",
                )
            with dl_col3:
                st.download_button(
                    label="\u2193 Download Test Cases (Excel)",
                    data=st.session_state.test_case_excel_bytes,
                    file_name=st.session_state.test_case_excel_filename or "test_cases.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    width="stretch",
                )
        elif st.session_state.export_error:
            _render_error_card(
                "PDF generation failed",
                "The analysis was generated, but the LH document could not be prepared.",
                st.session_state.export_error,
            )
        else:
            st.caption("Generate an analysis to enable document export.")


def main() -> None:
    _init_session_state()
    _inject_custom_css()

    ai_online = _check_local_ai_status()

    _render_header(ai_online)
    _render_sidebar(ai_online)

    active_section = st.session_state.active_section
    result = st.session_state.analysis_result

    if active_section == "Overview":
        _render_hero()

        generate_clicked, project_name, project_prompt = _render_input_section()

        if generate_clicked:
            if not project_prompt or not project_prompt.strip():
                _render_error_card(
                    "Missing input",
                    "Please enter a project or requirement description before generating an analysis.",
                )
            else:
                _handle_generate(project_name, project_prompt)
                result = st.session_state.analysis_result

        if result is not None:
            _render_results_header(result)
        elif st.session_state.generation_error:
            _render_error_card(
                "Generation failed",
                "Unable to generate the analysis. Please verify that the local AI service is "
                "running and try again.",
                st.session_state.generation_error,
            )

    elif active_section == "Requirements":
        _render_section_heading("Requirements", "All requirements generated from your input.")
        if result is not None:
            _render_requirements_tab(result)
        else:
            st.info("Generate an analysis first to view requirements.")

    elif active_section == "Impact Analysis":
        _render_section_heading("Impact Analysis", "Areas of the system affected by this change.")
        if result is not None:
            _render_impact_tab(result)
        else:
            st.info("Generate an analysis first to view impact analysis.")

    elif active_section == "Test Cases":
        _render_section_heading("Test Cases", "Test coverage generated for the requirements above.")
        if result is not None:
            _render_tests_tab(result)
        else:
            st.info("Generate an analysis first to view test cases.")

    elif active_section == "Export":
        _render_section_heading("Export", "Download the complete LH documentation package.")
        if result is None:
            st.info("Generate an analysis first to enable document export.")
        else:
            _render_export_section()

    st.markdown(
        '<p style="text-align:center; color:#6B7280; font-size:0.78rem; margin-top:2.2rem;">'
        "AI Requirement Studio &middot; Local AI &middot; Enterprise Document Generator</p>",
        unsafe_allow_html=True,
    )


main()
