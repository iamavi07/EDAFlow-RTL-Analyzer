import streamlit as st

from edaflow.checker import CHECKS
from edaflow.dashboard.common import issues_table, page_setup, require_result

page_setup("Connectivity Analysis")
r = require_result()
st.title("Connectivity Analysis")
st.caption("Structural checks on the Yosys-elaborated netlist. Undriven nets are errors; other findings are "
           "warnings because they can be legitimate in some designs.")

c = st.columns(6)
c[0].metric("Structural errors", len(r.errors))
c[1].metric("Warnings", len(r.warnings))
c[2].metric("Unconnected ports", r.counts_by_check.get("UNCONNECTED_PORT", 0))
c[3].metric("Undriven nets", r.counts_by_check.get("UNDRIVEN_NET", 0))
c[4].metric("Multiple drivers", r.counts_by_check.get("MULTIPLE_DRIVERS", 0))
c[5].metric("Unused signals", r.counts_by_check.get("UNUSED_SIGNAL", 0))

if not r.issues:
    st.success("No connectivity issues detected.")
    st.stop()

f1, f2, f3 = st.columns(3)
sev = f1.multiselect("Severity", ["error", "warning", "info"], default=["error", "warning", "info"])
checks = f2.multiselect("Check", [CHECKS[k]["title"] for k in CHECKS])
mods = f3.multiselect("Module", sorted({i.module for i in r.issues}))

view = [i for i in r.issues if i.severity in sev and (not checks or i.title in checks)
        and (not mods or i.module in mods)]

st.subheader(f"Detected issues ({len(view)})")
for i in view:
    box = st.error if i.severity == "error" else st.warning if i.severity == "warning" else st.info
    with st.container(border=True):
        box(f"**{i.severity.capitalize()} · {i.title}**  \n{i.label()}" + (f" · `{i.location}`" if i.location else ""))
        st.write(i.message)
        st.caption("Suggested action: " + i.suggestion)
        if i.file and i.line:
            try:
                lines = open(i.file, encoding="utf-8", errors="replace").read().splitlines()
                lo, hi = max(0, i.line - 3), min(len(lines), i.line + 2)
                st.code("\n".join(f"{n + 1:4d}{'>' if n + 1 == i.line else ' '} {lines[n]}" for n in range(lo, hi)),
                        language="verilog")
            except OSError:
                pass

with st.expander("All issues as a table"):
    st.dataframe(issues_table(r), hide_index=True, width="stretch")
with st.expander("What each check means"):
    for k, v in CHECKS.items():
        st.markdown(f"**{v['title']}** ({v['severity']}) — {v['description']}")
if r.design.yosys_check:
    with st.expander("Yosys `check` cross-reference"):
        for w in dict.fromkeys(r.design.yosys_check):
            st.write("• " + w)
