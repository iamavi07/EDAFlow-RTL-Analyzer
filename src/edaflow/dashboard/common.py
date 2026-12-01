"""Shared helpers for the dashboard pages."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

import streamlit as st

from edaflow import __version__
from edaflow.pipeline import AnalysisResult

UPLOAD_DIR = Path(tempfile.gettempdir()) / "edaflow_uploads"
EXAMPLES = Path(__file__).resolve().parents[3] / "examples"

EXAMPLE_SETS = {
    "simple_top.v (specification example, clean)": [EXAMPLES / "simple_top.v"],
    "faulty_design.v (all four defect types)": [EXAMPLES / "faulty_design.v"],
    "riscv_mini (7-module RISC-V subset)": sorted((EXAMPLES / "riscv_mini").glob("*.v")),
}


def page_setup(title: str) -> None:
    st.set_page_config(page_title=f"EDAFlow – {title}", page_icon="🔬", layout="wide")
    st.markdown("""<style>.block-container{padding-top:1.4rem}
        div[data-testid="stMetricValue"]{font-size:1.7rem}</style>""", unsafe_allow_html=True)
    with st.sidebar:
        st.markdown(f"**EDAFlow** `v{__version__}`")
        r = current()
        if r is None:
            st.caption("No design loaded. Start on **Overview**.")
        else:
            st.caption(f"Design **{r.design.name}** · top `{r.design.top}`")
            st.caption(f"{len(r.errors)} errors · {len(r.warnings)} warnings · {len(r.infos)} notes")


def current() -> Optional[AnalysisResult]:
    return st.session_state.get("result")


def require_result() -> AnalysisResult:
    r = current()
    if r is None:
        st.info("No design loaded yet. Go to **Overview**, upload Verilog files (or pick an example) and run the analysis.")
        st.stop()
    return r


def save_uploads(files) -> list[Path]:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for f in files or []:
        p = UPLOAD_DIR / Path(f.name).name
        p.write_bytes(f.getbuffer())
        out.append(p)
    return out


def issues_table(result: AnalysisResult) -> list[dict]:
    return [{"severity": i.severity, "check": i.title, "module": i.module, "object": i.object,
             "line": i.line, "message": i.message} for i in result.issues]
