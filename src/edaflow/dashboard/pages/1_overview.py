import streamlit as st

from edaflow.dashboard.common import EXAMPLE_SETS, current, page_setup, save_uploads
from edaflow.pipeline import run_analysis
from edaflow.reader import YosysError, find_yosys

page_setup("Overview")
st.title("EDAFlow – RTL Design Structure & Connectivity Analyzer")
st.caption("Upload Verilog RTL. Yosys elaborates it into a netlist; EDAFlow extracts the structure, checks "
           "connectivity and builds the report.")

if not find_yosys():
    st.error("Yosys was not found on PATH. Install it (`brew install yosys` / `apt install yosys`) and restart.")

with st.form("upload"):
    c1, c2 = st.columns([2, 1])
    with c1:
        files = st.file_uploader("Verilog files (.v / .sv)", type=["v", "sv", "vh"], accept_multiple_files=True)
        example = st.selectbox("…or choose an example design", ["(none)", *EXAMPLE_SETS])
    with c2:
        top = st.text_input("Top-level module (blank = auto-detect)")
        name = st.text_input("Design name", value=st.session_state.get("design_name", ""))
    run = st.form_submit_button("Run analysis", type="primary", width="stretch")

if run:
    paths = save_uploads(files)
    if example != "(none)":
        paths = EXAMPLE_SETS[example]
    if not paths:
        st.error("Upload at least one Verilog file or choose an example.")
    else:
        try:
            with st.spinner("Running Yosys and analysing the design…"):
                result = run_analysis(paths, top=top or None, name=name or None)
            st.session_state["result"] = result
            st.session_state["design_name"] = result.design.name
            st.session_state.pop("html_report", None)
            st.session_state.pop("pdf_report", None)
            st.success(result.status)
        except YosysError as exc:
            st.error(f"Yosys could not process the design: {exc}")
            if exc.log:
                with st.expander("Yosys log"):
                    st.code(exc.log[-6000:], language=None)
        except Exception as exc:  # noqa: BLE001 - never show a traceback page to the user
            st.error(f"Analysis failed: {exc}")

r = current()
if r is None:
    st.stop()

d, s = r.design, r.statistics
st.divider()
st.subheader("Analysis summary")
(st.error if r.errors else st.warning if r.warnings else st.success)(r.status)
c = st.columns(6)
c[0].metric("Modules", s.modules)
c[1].metric("Ports", s.ports)
c[2].metric("Signals", s.signals)
c[3].metric("Instances", s.module_instances)
c[4].metric("Structural errors", len(r.errors))
c[5].metric("Warnings", len(r.warnings))

left, right = st.columns([1, 1])
with left:
    st.markdown("**Design parameters**")
    rows = [{"Design parameter": k, "Result": str(v)} for k, v in s.summary_rows()]
    rows.append({"Design parameter": "Unconnected instance ports",
                 "Result": str(r.counts_by_check.get("UNCONNECTED_PORT", 0))})
    st.dataframe(rows, hide_index=True, width="stretch", height=min(40 + 36 * len(rows), 600))
with right:
    st.markdown("**Uploaded files**")
    for f in d.source_files:
        st.code(f, language=None)
    st.markdown("**Per module**")
    st.dataframe(s.per_module, hide_index=True, width="stretch")
    if d.undefined_module_types:
        st.warning("Modules used but not defined (black boxes): " + ", ".join(sorted(d.undefined_module_types)))

if r.yosys:
    with st.expander("Yosys details"):
        st.code(" ".join(r.yosys.command), language="bash")
        st.caption(f"Yosys {d.yosys_version}")
        if d.yosys_check:
            st.markdown("**Yosys `check` warnings** (independent cross-reference for the connectivity checks)")
            for w in dict.fromkeys(d.yosys_check):
                st.write("• " + w)
        with st.expander("Full Yosys log"):
            st.code(r.yosys.log[-8000:], language=None)
