"""Module 4 - Design Visualization."""

import networkx as nx

from edaflow.pipeline import run_analysis
from edaflow.visualization import (
    build_hierarchy_tree,
    connectivity_dot,
    connectivity_graph,
    hierarchy_dot,
    hierarchy_graph,
    hierarchy_text,
    module_usage,
)


def test_hierarchy_text_spec_example(examples):
    r = run_analysis([examples / "simple_top.v"])
    assert r.hierarchy_text == "top\n├── U1 : and_gate\n└── U2 : or_gate"


def test_hierarchy_riscv(examples):
    r = run_analysis(sorted((examples / "riscv_mini").glob("*.v")))
    tree = build_hierarchy_tree(r.design)
    assert tree.module == "riscv_top" and len(tree.children) == 7
    assert {c.module for c in tree.children} == {"alu", "regfile", "control_unit", "imm_gen", "imem", "dmem", "pc_reg"}
    g = hierarchy_graph(r.design)
    assert nx.is_arborescence(g) and g.number_of_nodes() == 8
    usage = {u["module"]: u for u in module_usage(r.design)}
    assert usage["alu"]["flattened_count"] == 1 and usage["riscv_top"]["children"].count(",") == 6


def test_undefined_module_marked(examples):
    r = run_analysis([examples / "faulty_design.v"])
    assert "U3 : missing_cell  [undefined]" in r.hierarchy_text
    dot = hierarchy_dot(r.design)
    assert '"top/U3"' in dot and "#fee2e2" in dot


def test_hierarchy_dot_renders_with_graphviz(examples):
    import graphviz

    r = run_analysis([examples / "simple_top.v"])
    svg = graphviz.Source(hierarchy_dot(r.design)).pipe(format="svg")
    assert b"<svg" in svg and b"and_gate" in svg


def test_connectivity_graph_edges(examples):
    r = run_analysis([examples / "simple_top.v"])
    g = connectivity_graph(r.design.modules["top"])
    assert g.has_edge("sig:a", "inst:U1") and g.has_edge("inst:U1", "sig:temp")
    assert g.has_edge("sig:temp", "inst:U2") and g.has_edge("inst:U2", "sig:y")
    dot = connectivity_dot(r.design.modules["top"], highlight={"temp"})
    assert '"sig:temp"' in dot and "#dc2626" in dot
