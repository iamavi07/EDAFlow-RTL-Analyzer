"""EDAFlow dashboard entry point: ``edaflow dashboard`` or ``streamlit run src/edaflow/dashboard/app.py``."""

from pathlib import Path

import streamlit as st

PAGES = Path(__file__).parent / "pages"

nav = st.navigation([
    st.Page(str(PAGES / "1_overview.py"), title="Overview", icon="🏠", default=True),
    st.Page(str(PAGES / "2_hierarchy.py"), title="Design Hierarchy", icon="🌳"),
    st.Page(str(PAGES / "3_connectivity.py"), title="Connectivity Analysis", icon="🔌"),
    st.Page(str(PAGES / "4_reports.py"), title="Reports", icon="📑"),
])
nav.run()
