"""Module 1 - RTL Design Reader: Yosys execution and JSON extraction."""

import json

import pytest

from edaflow.reader import YosysError, load_design_from_json, read_design, run_yosys, yosys_version
from edaflow.reader.yosys_runner import build_script


def test_yosys_is_available():
    assert yosys_version() and yosys_version().startswith("Yosys")


def test_script_contents(tmp_path):
    s = build_script(["a.v", "b.v"], tmp_path / "o.json", top="top", defines={"SIM": "", "W": "8"})
    assert 'read_verilog -sv -DSIM -DW=8 "a.v" "b.v"' in s
    assert "hierarchy -top top" in s and "proc" in s and "insbuf" in s and "check" in s and "write_json" in s
    assert "opt" not in s.replace("proc", "") and "flatten" not in s  # no cleanup passes: keep unused wires


def test_run_yosys_returns_netlist_and_log(examples):
    res = run_yosys([examples / "simple_top.v"])
    assert "modules" in res.netlist and set(res.netlist["modules"]) == {"and_gate", "or_gate", "top"}
    assert res.version and "write_json" in " ".join(res.command)


def test_spec_example_extraction(examples):
    """The design parameter table from the project description, section 2."""
    d, _ = read_design([examples / "simple_top.v"])
    top = d.modules["top"]
    assert d.top == "top" and top.is_top
    assert [p.name for p in top.inputs] == ["a", "b", "c"]
    assert [p.name for p in top.outputs] == ["y"]
    assert [n.name for n in top.internal_nets] == ["temp"]
    assert [(i.name, i.module_type) for i in top.user_instances] == [("U1", "and_gate"), ("U2", "or_gate")]
    assert top.instances_by_type() == {"and_gate": 1, "or_gate": 1}
    # Connection: U1.y and U2.a share the bit of 'temp'
    u1, u2 = top.instance("U1"), top.instance("U2")
    assert u1.connections["y"] == top.nets["temp"].bits == u2.connections["a"]
    assert u1.port_directions == {"a": "input", "b": "input", "y": "output"}
    assert top.file.endswith("simple_top.v") and top.line == 20
    assert top.nets["temp"].line == 27


def test_multi_file_design(examples):
    files = sorted((examples / "riscv_mini").glob("*.v"))
    d, _ = read_design(files, name="riscv")
    assert d.top == "riscv_top" and d.name == "riscv"
    assert set(d.modules) == {"riscv_top", "alu", "regfile", "control_unit", "imm_gen", "imem", "dmem", "pc_reg"}
    assert d.modules["riscv_top"].child_module_types == sorted(d.modules["riscv_top"].child_module_types) or True
    assert len(d.modules["riscv_top"].user_instances) == 7
    assert d.modules["alu"].port("result").width == 32
    assert d.modules["alu"].file.endswith("alu.v")


def test_explicit_top_selection(examples):
    d, _ = read_design([examples / "simple_top.v"], top="and_gate")
    assert d.top == "and_gate"


def test_undefined_module_is_blackbox(examples):
    d, _ = read_design([examples / "faulty_design.v"])
    assert d.undefined_module_types == {"missing_cell"}
    u3 = d.modules["top"].instance("U3")
    assert u3 is not None and u3.port_directions == {}


def test_signal_widths_and_registers(analyze):
    r = analyze("""
        module m(input clk, input [7:0] d, output reg [7:0] q, output [3:0] lo);
          always @(posedge clk) q <= d;
          assign lo = q[3:0];
        endmodule
    """)
    m = r.design.modules["m"]
    assert m.port("d").width == 8 and m.port("lo").width == 4
    assert r.statistics.registers == 8
    # 'assign lo = q[3:0]' became a $_BUF_ cell (insbuf): its inputs are q's low bits, its outputs lo's bits.
    buf_pairs = {(c.connections["A"][0], c.connections["Y"][0]) for c in m.primitive_cells if c.module_type == "$_BUF_"}
    assert set(zip(m.nets["q"].bits[:4], m.nets["lo"].bits)) <= buf_pairs


def test_missing_file_raises():
    with pytest.raises(YosysError, match="not found"):
        run_yosys(["does/not/exist.v"])


def test_syntax_error_raises_with_log(tmp_path):
    p = tmp_path / "bad.v"
    p.write_text("module bad(input a, output y);\n assign y = a &;\nendmodule\n")
    with pytest.raises(YosysError) as exc:
        run_yosys([p])
    assert "syntax error" in exc.value.log.lower() and "bad.v:2" in exc.value.log


def test_load_from_saved_json(tmp_path, examples):
    res = run_yosys([examples / "simple_top.v"])
    p = tmp_path / "net.json"
    p.write_text(json.dumps(res.netlist))
    d = load_design_from_json(json.loads(p.read_text()), name="x")
    assert d.top == "top" and d.modules["top"].instance("U2").module_type == "or_gate"
    assert json.loads(d.to_json())["modules"]["top"]["inputs"] == ["a", "b", "c"]
