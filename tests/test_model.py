"""Module 2 - Design Information Analyzer: data model and statistics."""

from edaflow.model import Design, Instance, Module, Net, Port, compute_statistics
from edaflow.model.design import parse_src


def test_parse_src():
    assert parse_src("rtl/top.v:12.5-12.20") == ("rtl/top.v", 12)
    assert parse_src("a.v:3.1-15.10|b.v:7.1-7.5") == ("a.v", 3)
    assert parse_src(None) == (None, None)
    assert parse_src("weird") == ("weird", None)


def _toy_design() -> Design:
    leaf = Module("leaf", ports=[Port("i", "input", [2]), Port("o", "output", [3])])
    leaf.nets = {"i": Net("i", [2], is_port=True, direction="input"), "o": Net("o", [3], is_port=True, direction="output")}
    top = Module("top", is_top=True, ports=[Port("a", "input", [2]), Port("y", "output", [4])])
    top.nets = {"a": Net("a", [2], is_port=True, direction="input"), "y": Net("y", [4], is_port=True, direction="output"),
                "t": Net("t", [3]), "$hidden": Net("$hidden", [9], hidden=True)}
    top.instances = [Instance("u1", "leaf", {"i": [2], "o": [3]}, {"i": "input", "o": "output"}),
                     Instance("u2", "leaf", {"i": [3], "o": [4]}, {"i": "input", "o": "output"}),
                     Instance("$buf", "$_BUF_", {"A": [3], "Y": [4]}, {"A": "input", "Y": "output"}, hidden=True)]
    d = Design("toy", modules={"leaf": leaf, "top": top}, top="top")
    return d


def test_module_helpers():
    d = _toy_design()
    top = d.modules["top"]
    assert [p.name for p in top.inputs] == ["a"] and [p.name for p in top.outputs] == ["y"]
    assert [n.name for n in top.internal_nets] == ["t"]  # hidden Yosys net excluded
    assert [i.name for i in top.user_instances] == ["u1", "u2"]
    assert len(top.primitive_cells) == 1
    assert top.instances_by_type() == {"leaf": 2}
    assert top.describe_bit(3) == "t" and top.describe_bit("1") == "1'b1" and top.describe_bit(99) == "<bit 99>"
    assert top.names_of_bit(2) == ["a"]


def test_statistics():
    s = compute_statistics(_toy_design())
    assert s.modules == 2 and s.input_ports == 2 and s.output_ports == 2 and s.ports == 4
    assert s.internal_wires == 1 and s.signals == 5 and s.module_instances == 2 and s.primitive_cells == 1
    assert s.hierarchy_depth == 1 and s.instances_by_type == {"leaf": 2}
    rows = dict(s.summary_rows())
    assert rows["Top-level module"] == "top" and rows["Module instances"] == 2 and rows["  leaf instances"] == 2
    assert s.to_dict()["signals"] == 5


def test_undefined_modules_and_json():
    d = _toy_design()
    d.modules["top"].instances.append(Instance("bb", "ghost", {"x": [2]}))
    assert d.undefined_module_types == {"ghost"}
    data = d.to_dict()
    assert data["undefined_module_types"] == ["ghost"]
    assert data["modules"]["top"]["user_instances"] == ["u1", "u2", "bb"]
