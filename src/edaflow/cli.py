"""EDAFlow command-line interface.

    edaflow analyze examples/faulty_design.v
    edaflow analyze examples/riscv_mini/*.v --top riscv_top --html report.html --pdf report.pdf --json out.json
    edaflow dashboard
    edaflow check-env
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from edaflow import __version__


def cmd_analyze(args: argparse.Namespace) -> int:
    from edaflow.pipeline import run_analysis
    from edaflow.reader import YosysError

    defines = {}
    for item in args.define or []:
        k, _, v = item.partition("=")
        defines[k] = v
    try:
        r = run_analysis(args.files, top=args.top, name=args.name, defines=defines)
    except YosysError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if exc.log and args.verbose:
            print(exc.log[-3000:], file=sys.stderr)
        elif exc.log:
            errs = [l for l in exc.log.splitlines() if l.startswith("ERROR") or "error" in l.lower()][:5]
            for l in errs:
                print("  " + l, file=sys.stderr)
            print("  (run with -v for the full Yosys log)", file=sys.stderr)
        return 2

    d, s = r.design, r.statistics
    print(f"EDAFlow {__version__} – Design Analysis  (Yosys {d.yosys_version.split(' ')[0]})")
    print(r.status)
    print()
    print(f"{'Design parameter':42s} Result")
    for k, v in s.summary_rows():
        print(f"{k:42s} {v}")
    print(f"{'Unconnected instance ports':42s} {r.counts_by_check.get('UNCONNECTED_PORT', 0)}")
    print("\nDesign hierarchy")
    print(r.hierarchy_text)
    print(f"\nConnectivity analysis: {len(r.errors)} structural error(s), {len(r.warnings)} warning(s), "
          f"{len(r.infos)} note(s)")
    for i in r.issues:
        print(f"  {i.severity.upper():8s} {i.title}")
        print(f"           {i.label()}" + (f" · {i.location}" if i.location else ""))
        print(f"           {i.message}")
        if args.verbose:
            print(f"           -> {i.suggestion}")
    if d.yosys_check and args.verbose:
        print("\nYosys check cross-reference:")
        for w in dict.fromkeys(d.yosys_check):
            print("  " + w)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(r.to_dict(), indent=2, default=str))
        print(f"\nJSON written to {args.json}")
    if args.netlist_json and r.yosys:
        Path(args.netlist_json).write_text(json.dumps(r.yosys.netlist, indent=1))
        print(f"Yosys netlist written to {args.netlist_json}")
    if args.html:
        from edaflow.report import write_html_report

        print(f"HTML report written to {write_html_report(r, args.html)}")
    if args.pdf:
        from edaflow.report import PDF_AVAILABLE, write_pdf_report

        if PDF_AVAILABLE:
            print(f"PDF report written to {write_pdf_report(r, args.pdf)}")
        else:
            print("PDF skipped: ReportLab is not installed (pip install reportlab)", file=sys.stderr)
    if args.dot:
        from edaflow.visualization import hierarchy_dot

        Path(args.dot).write_text(hierarchy_dot(d))
        print(f"Graphviz hierarchy written to {args.dot}")
    return 1 if (args.fail_on_error and r.errors) else 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    import subprocess

    app = Path(__file__).parent / "dashboard" / "app.py"
    cmd = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(args.port),
           "--server.address", args.address, "--browser.gatherUsageStats", "false"]
    if args.headless:
        cmd += ["--server.headless", "true"]
    return subprocess.call(cmd)


def cmd_check_env(args: argparse.Namespace) -> int:
    import shutil

    from edaflow.reader import find_yosys, yosys_version

    print(f"EDAFlow {__version__}")
    print(f"Python      {sys.version.split()[0]}")
    y = find_yosys()
    print(f"Yosys       {y or 'NOT FOUND'}  {yosys_version() or ''}")
    print(f"Graphviz    {shutil.which('dot') or 'not found (hierarchy diagrams will be text-only)'}")
    for mod in ("streamlit", "networkx", "graphviz", "jinja2", "pytest", "pandas", "reportlab"):
        try:
            m = __import__(mod)
            print(f"{mod:11s} {getattr(m, '__version__', 'ok')}")
        except ImportError:
            opt = " (optional)" if mod in ("pandas", "reportlab") else ""
            print(f"{mod:11s} missing{opt}")
    return 0 if y else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="edaflow", description="EDAFlow – RTL Design Structure & Connectivity Analyzer")
    p.add_argument("--version", action="version", version=f"edaflow {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("analyze", help="Analyse Verilog files with Yosys and report structure + connectivity issues")
    a.add_argument("files", nargs="+", help="Verilog source files")
    a.add_argument("--top", help="Top-level module (auto-detected when omitted)")
    a.add_argument("--name", help="Design name for the reports")
    a.add_argument("-D", "--define", action="append", help="Verilog define NAME or NAME=VALUE")
    a.add_argument("--json", help="Write the full analysis as JSON")
    a.add_argument("--netlist-json", help="Also save the raw Yosys JSON netlist")
    a.add_argument("--html", help="Write an HTML report")
    a.add_argument("--pdf", help="Write a PDF report (needs ReportLab)")
    a.add_argument("--dot", help="Write the hierarchy as Graphviz .dot")
    a.add_argument("-v", "--verbose", action="store_true", help="Show suggestions and the Yosys log on failure")
    a.add_argument("--fail-on-error", action="store_true", help="Exit code 1 when structural errors are found")
    a.set_defaults(func=cmd_analyze)

    db = sub.add_parser("dashboard", help="Launch the Streamlit dashboard")
    db.add_argument("--port", type=int, default=8501)
    db.add_argument("--address", default="127.0.0.1")
    db.add_argument("--headless", action="store_true")
    db.set_defaults(func=cmd_dashboard)

    ce = sub.add_parser("check-env", help="Verify Yosys, Graphviz and Python packages are available")
    ce.set_defaults(func=cmd_check_env)
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
