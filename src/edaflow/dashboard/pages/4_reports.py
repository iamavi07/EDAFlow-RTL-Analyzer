import json

import streamlit as st

from edaflow.dashboard.common import issues_table, page_setup, require_result
from edaflow.report import PDF_AVAILABLE, build_pdf, render_html

page_setup("Reports")
r = require_result()
st.title("Reports")
st.caption("Download the analysis as an engineering report.")
base = f"edaflow_{r.design.name}"

c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("**HTML report**")
    if st.button("Generate HTML", width="stretch"):
        with st.spinner("Rendering…"):
            st.session_state["html_report"] = render_html(r)
    if "html_report" in st.session_state:
        st.download_button("Download HTML", st.session_state["html_report"], f"{base}.html", "text/html",
                           width="stretch")
with c2:
    st.markdown("**PDF report**")
    if not PDF_AVAILABLE:
        st.caption("Install ReportLab to enable: `pip install reportlab`")
    elif st.button("Generate PDF", width="stretch"):
        with st.spinner("Rendering…"):
            st.session_state["pdf_report"] = build_pdf(r)
    if "pdf_report" in st.session_state:
        st.download_button("Download PDF", st.session_state["pdf_report"], f"{base}.pdf", "application/pdf",
                           width="stretch")
with c3:
    st.markdown("**Data export**")
    st.download_button("Download analysis JSON", json.dumps(r.to_dict(), indent=2, default=str), f"{base}.json",
                       "application/json", width="stretch")
    rows = issues_table(r)
    csv = "severity,check,module,object,line,message\n" + "\n".join(
        ",".join('"' + str(row[k]).replace('"', '""') + '"' for k in ("severity", "check", "module", "object", "line",
                                                                      "message")) for row in rows)
    st.download_button("Download issues CSV", csv, f"{base}_issues.csv", "text/csv", width="stretch")

if "html_report" in st.session_state:
    st.subheader("Preview")
    st.components.v1.html(st.session_state["html_report"], height=900, scrolling=True)
