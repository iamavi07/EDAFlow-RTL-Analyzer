"""Module 5 - Reports, CLI and dashboard pages."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from edaflow.pipeline import run_analysis
from edaflow.report import PDF_AVAILABLE, build_pdf, render_html, write_html_report

ROOT = Path(__file__).resolve().parents[1]


def test_html_report_contains_real_numbers(examples):
    r = run_analysis([examples / "faulty_design.v"])
    html = render_html(r)
    assert "EDAFlow – Design Analysis" in html and "structural errors found" in html
    assert '<div class="v err">1</div>' in html and '<div class="v warn">4</div>' in html
    assert "Potential undriven net" in html and "Module: top · Signal: temp" in html
    assert "Module: top · Instance: U1 · Port: b" in html
    assert "U3 : missing_cell  [undefined]" in html
    assert "<svg" in html  # Graphviz hierarchy embedded


def test_clean_report(examples, tmp_path):
    r = run_analysis([examples / "simple_top.v"])
    out = write_html_report(r, tmp_path / "r.html")
    html = out.read_text()
    assert "No connectivity issues detected" in html and "no issues found" in html
    assert "<td>Unconnected instance ports</td><td>0</td>" in html


@pytest.mark.skipif(not PDF_AVAILABLE, reason="reportlab not installed")
def test_pdf_report(examples):
    r = run_analysis([examples / "faulty_design.v"])
    pdf = build_pdf(r)
    assert pdf[:4] == b"%PDF" and len(pdf) > 3000


def _cli(*args):
    return subprocess.run([sys.executable, "-m", "edaflow.cli", *args], capture_output=True, text=True, cwd=ROOT)


def test_cli_analyze_outputs(tmp_path, examples):
    js, html = tmp_path / "a.json", tmp_path / "a.html"
    cp = _cli("analyze", str(examples / "faulty_design.v"), "--json", str(js), "--html", str(html), "--fail-on-error")
    assert cp.returncode == 1, cp.stderr  # errors present + --fail-on-error
    assert "Potential undriven net" in cp.stdout and "Module: top · Signal: temp" in cp.stdout
    data = json.loads(js.read_text())
    assert data["summary"]["errors"] == 1 and data["summary"]["warnings"] == 4
    assert data["design"]["top"] == "top" and html.exists()


def test_cli_clean_design_exit_zero(examples):
    files = [str(p) for p in sorted((examples / "riscv_mini").glob("*.v"))]
    cp = _cli("analyze", *files, "--top", "riscv_top", "--fail-on-error")
    assert cp.returncode == 0, cp.stderr
    assert "riscv_top" in cp.stdout and "0 structural error(s)" in cp.stdout


def test_cli_errors_are_messages_not_tracebacks(tmp_path):
    cp = _cli("analyze", "nope.v")
    assert cp.returncode == 2 and "not found" in cp.stderr and "Traceback" not in cp.stderr
    bad = tmp_path / "bad.v"
    bad.write_text("module bad(input a, output y); assign y = a &; endmodule")
    cp = _cli("analyze", str(bad))
    assert cp.returncode == 2 and "syntax error" in cp.stderr.lower() and "Traceback" not in cp.stderr


def test_cli_check_env():
    cp = _cli("check-env")
    assert cp.returncode == 0 and "Yosys" in cp.stdout


@pytest.mark.parametrize("page", sorted((ROOT / "src/edaflow/dashboard/pages").glob("*.py")), ids=lambda p: p.name)
@pytest.mark.parametrize("loaded", [False, True])
def test_dashboard_pages_render(page, loaded, examples):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(page), default_timeout=90)
    if loaded:
        at.session_state["result"] = run_analysis([examples / "faulty_design.v"])
    at.run()
    assert not at.exception, [e.value for e in at.exception]
