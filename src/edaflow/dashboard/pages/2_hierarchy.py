import streamlit as st

from edaflow.dashboard.common import page_setup, require_result
from edaflow.visualization import connectivity_dot, connectivity_graph, hierarchy_dot, module_usage

page_setup("Design Hierarchy")
r = require_result()
d = r.design
st.title("Design Hierarchy")

tab_tree, tab_conn = st.tabs(["Module hierarchy", "Module connections"])

with tab_tree:
    c1, c2 = st.columns([1, 2])
    with c1:
        st.markdown("**Parent–child relationships**")
        st.code(r.hierarchy_text, language=None)
        st.markdown("**Module usage**")
        st.dataframe(module_usage(d), hide_index=True, width="stretch")
    with c2:
        st.graphviz_chart(hierarchy_dot(d), width="stretch")
        st.caption("Blue: top module · grey: defined module instance · red: instance of an undefined module.")

with tab_conn:
    names = [m.name for m in d.defined_modules]
    sel = st.selectbox("Module", names, index=names.index(d.top) if d.top in names else 0)
    m = d.modules[sel]
    show_prims = st.checkbox("Show Yosys primitive cells individually", value=False,
                             help="Off: all assign/always logic is folded into one node to keep the picture readable.")
    g = connectivity_graph(m, include_primitives=show_prims)
    c = st.columns(4)
    c[0].metric("Ports", len(m.ports))
    c[1].metric("Internal signals", len(m.internal_nets))
    c[2].metric("Instances", len(m.user_instances))
    c[3].metric("Graph edges", g.number_of_edges())
    highlight = {i.object for i in r.issues if i.module == sel and i.object_type == "signal"}
    if g.number_of_nodes() > 300:
        st.warning(f"{g.number_of_nodes()} nodes: rendering may be slow.")
    st.graphviz_chart(connectivity_dot(m, highlight, include_primitives=show_prims), width="stretch")
    st.caption("Ports: blue tabs · instances: yellow boxes · signals: ellipses · assign/always logic: green diamond. "
               "Signals with connectivity findings are outlined in red.")
    with st.expander("Ports and signals of this module"):
        st.dataframe([{"port": p.name, "direction": p.direction, "width": p.width, "line": p.line} for p in m.ports],
                     hide_index=True, width="stretch")
        st.dataframe([{"signal": n.name, "width": n.width, "line": n.line} for n in m.internal_nets],
                     hide_index=True, width="stretch")
    with st.expander("Instances of this module"):
        st.dataframe([{"instance": i.name, "module": i.module_type, "line": i.line,
                       "connections": " ".join(f".{pin}({m.describe_bit(b[0]) if b else ''})"
                                              for pin, b in i.connections.items())}
                      for i in m.user_instances], hide_index=True, width="stretch")
