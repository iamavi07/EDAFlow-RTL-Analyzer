"""Regenerate every EDAFlow output for the bundled examples and check it against known-good values.

    python scripts/verify_outputs.py              # extraction, checks, hierarchy, statistics, reports, CLI
    python scripts/verify_outputs.py --dashboard  # + render the four dashboard pages

Exit code 0 means every check passed. The expectations are the ones in docs/verification.md.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
OUT = ROOT / "reports" / "verify"
OUT.mkdir(parents=True, exist_ok=True)
RESULTS: list[tuple[bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((bool(ok), name))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "edaflow.cli", *args], capture_output=True, text=True, cwd=ROOT)


def main() -> int:
    from edaflow.pipeline import run_analysis
    from edaflow.reader import find_yosys
    from edaflow.report import PDF_AVAILABLE, build_pdf, render_html
    from edaflow.visualization import build_hierarchy_tree

    print(f"EDAFlow verification (root {ROOT})")
    print("\n== 1. Environment")
    check("yosys found", find_yosys() is not None, find_yosys() or "missing")
    if not find_yosys():
        return 1

    print("\n== 2. RTL extraction (specification example)")
    r = run_analysis([EX / "simple_top.v"])
    top = r.design.modules["top"]
    check("top-level module = top", r.design.top == "top")
    check("top inputs a,b,c", [p.name for p in top.inputs] == ["a", "b", "c"])
    check("top output y", [p.name for p in top.outputs] == ["y"])
    check("internal wire temp", [n.name for n in top.internal_nets] == ["temp"])
    check("instances U1=and_gate U2=or_gate",
          [(i.name, i.module_type) for i in top.user_instances] == [("U1", "and_gate"), ("U2", "or_gate")])
    check("1 AND + 1 OR instance", top.instances_by_type() == {"and_gate": 1, "or_gate": 1})
    tb = top.nets["temp"].bits
    check("U1.y -> temp -> U2.a share one bit", top.instance("U1").connections["y"] == tb == top.instance("U2").connections["a"])
    check("no issues on spec example", r.issues == [] and r.counts_by_check["UNCONNECTED_PORT"] == 0)
    check("hierarchy text", r.hierarchy_text == "top\n├── U1 : and_gate\n└── U2 : or_gate")

    print("\n== 3. Connectivity checks (faulty design)")
    f = run_analysis([EX / "faulty_design.v"])
    got = (len(f.errors), len(f.warnings), len(f.infos))
    check("totals 1 error / 4 warnings / 1 note", got == (1, 4, 1), str(got))
    found = {(i.check, i.object, i.line) for i in f.issues}
    for exp in [("UNDRIVEN_NET", "temp", 22), ("MULTIPLE_DRIVERS", "shared", 23), ("UNUSED_SIGNAL", "unused_signal", 24),
                ("UNCONNECTED_PORT", "U1.b", 27), ("UNCONNECTED_PORT", "U2.b", 33), ("UNDEFINED_MODULE", "U3", 48)]:
        check(f"{exp[0]} on {exp[1]} at line {exp[2]}", exp in found)
    sev = {i.check: i.severity for i in f.issues}
    check("undriven is error, others warning/info", sev["UNDRIVEN_NET"] == "error" and sev["MULTIPLE_DRIVERS"] == "warning"
          and sev["UNUSED_SIGNAL"] == "warning" and sev["UNCONNECTED_PORT"] == "warning" and sev["UNDEFINED_MODULE"] == "info")
    check("every issue has module/file/line/message/suggestion",
          all(i.module and i.file and i.line and i.message and i.suggestion for i in f.issues))
    yc = " ".join(f.design.yosys_check)
    check("Yosys check agrees: temp undriven", "temp" in yc and "no driver" in yc)
    check("Yosys check agrees: shared conflicting drivers", "shared" in yc and "conflicting" in yc)
    check("label format 'Module: top · Signal: temp'", [i for i in f.issues if i.object == "temp"][0].label() == "Module: top · Signal: temp")

    print("\n== 4. Hierarchy and statistics (riscv_mini)")
    rv = run_analysis(sorted((EX / "riscv_mini").glob("*.v")))
    tree = build_hierarchy_tree(rv.design)
    check("top = riscv_top", rv.design.top == "riscv_top")
    check("7 children", len(tree.children) == 7, str(len(tree.children)))
    check("children are the 7 units",
          {c.module for c in tree.children} == {"alu", "regfile", "control_unit", "imm_gen", "imem", "dmem", "pc_reg"})
    check("8 modules, depth 1", rv.statistics.modules == 8 and rv.statistics.hierarchy_depth == 1)
    check("riscv_mini has no issues", rv.issues == [], f"{len(rv.issues)} found")
    check("alu result port is 32 bits", rv.design.modules["alu"].port("result").width == 32)
    check("registers counted (>= 32 for the PC)", rv.statistics.registers >= 32, str(rv.statistics.registers))
    # Cross-check flip-flop bits against the raw Yosys netlist (independent of the statistics code)
    raw = sum(len(c["connections"].get("Q", [])) for m in rv.yosys.netlist["modules"].values()
              for c in m["cells"].values() if "dff" in c["type"] or "dlatch" in c["type"])
    check("registers == dff Q bits in raw Yosys JSON", raw == rv.statistics.registers, f"{raw} vs {rv.statistics.registers}")
    per_mod = {m.name: sum(len(c.connections.get("Q", [])) for c in m.primitive_cells if "dff" in c.module_type)
               for m in rv.design.defined_modules}
    check("pc_reg holds a 32-bit register", per_mod.get("pc_reg") == 32, str(per_mod))
    check("registers total 173 (32 pc + 69 regfile port + 72 dmem port)", rv.statistics.registers == 173)
    check("undefined module shown in faulty hierarchy", "U3 : missing_cell  [undefined]" in f.hierarchy_text)

    print("\n== 5. Reports and CLI")
    html = render_html(f)
    check("HTML error/warning cards match", '<div class="v err">1</div>' in html and '<div class="v warn">4</div>' in html)
    check("HTML lists every issue title", all(i.title in html for i in f.issues))
    check("HTML embeds Graphviz SVG", "<svg" in html)
    (OUT / "faulty.html").write_text(html)
    if PDF_AVAILABLE:
        pdf = build_pdf(f)
        check("PDF generated", pdf[:4] == b"%PDF" and len(pdf) > 3000, f"{len(pdf)} bytes")
        (OUT / "faulty.pdf").write_bytes(pdf)
    cp = cli("analyze", str(EX / "faulty_design.v"), "--json", str(OUT / "faulty.json"), "--fail-on-error")
    check("CLI --fail-on-error exits 1 on faulty design", cp.returncode == 1)
    data = json.loads((OUT / "faulty.json").read_text())
    check("CLI JSON summary 1/4", data["summary"]["errors"] == 1 and data["summary"]["warnings"] == 4)
    cp = cli("analyze", *[str(p) for p in sorted((EX / "riscv_mini").glob("*.v"))], "--top", "riscv_top", "--fail-on-error")
    check("CLI exits 0 on clean riscv_mini", cp.returncode == 0, cp.stderr[-200:])
    cp = cli("analyze", "missing.v")
    check("CLI missing file -> exit 2, no traceback", cp.returncode == 2 and "Traceback" not in cp.stderr)
    bad = OUT / "bad.v"
    bad.write_text("module bad(input a, output y); assign y = a &; endmodule")
    cp = cli("analyze", str(bad))
    check("CLI syntax error -> Yosys message, no traceback", cp.returncode == 2 and "syntax error" in cp.stderr.lower()
          and "Traceback" not in cp.stderr)

    if "--dashboard" in sys.argv:
        print("\n== 6. Dashboard pages")
        from streamlit.testing.v1 import AppTest

        for page in sorted((ROOT / "src/edaflow/dashboard/pages").glob("*.py")):
            for loaded in (False, True):
                at = AppTest.from_file(str(page), default_timeout=90)
                if loaded:
                    at.session_state["result"] = f
                at.run()
                errs = [e.value for e in at.exception]
                check(f"{page.name} renders (loaded={loaded})", not errs, errs[0][:100] if errs else "")

    passed = sum(ok for ok, _ in RESULTS)
    print(f"\n{passed}/{len(RESULTS)} checks passed; outputs in {OUT}")
    failed = [n for ok, n in RESULTS if not ok]
    if failed:
        print("FAILED:\n  " + "\n  ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
