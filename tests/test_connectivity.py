"""Module 3 - Connectivity Checker: every intended defect is found, legitimate designs stay clean."""

from conftest import issues

from edaflow.pipeline import run_analysis


# ---- clean designs ---------------------------------------------------------------------------------
def test_spec_example_has_no_issues(examples):
    r = run_analysis([examples / "simple_top.v"])
    assert r.issues == [] and r.counts_by_check["UNCONNECTED_PORT"] == 0
    assert r.status == "Analysis complete - no issues found"


def test_riscv_mini_has_no_issues(examples):
    r = run_analysis(sorted((examples / "riscv_mini").glob("*.v")))
    assert r.errors == [] and r.warnings == [], [str(i) for i in r.issues]


# ---- the faulty example, defect by defect -----------------------------------------------------------
def test_faulty_design_reports_every_defect(examples):
    r = run_analysis([examples / "faulty_design.v"])
    assert len(r.errors) == 1 and len(r.warnings) == 4 and len(r.infos) == 1
    assert issues(r, "UNDRIVEN_NET", "temp")[0].severity == "error"
    assert issues(r, "MULTIPLE_DRIVERS", "shared")[0].severity == "warning"
    assert issues(r, "UNUSED_SIGNAL", "unused_signal")[0].severity == "warning"
    assert {i.object for i in issues(r, "UNCONNECTED_PORT")} == {"U1.b", "U2.b"}
    assert issues(r, "UNDEFINED_MODULE", "U3")[0].severity == "info"
    # Every finding carries module, location and an explanation (spec, module 3)
    for i in r.issues:
        assert i.module == "top" and i.file.endswith("faulty_design.v") and i.line and i.message and i.suggestion
    assert issues(r, "UNDRIVEN_NET")[0].line == 22
    assert issues(r, "UNCONNECTED_PORT", "U1.b")[0].line == 27
    # Yosys's own check agrees on the two problems it covers
    yc = " ".join(r.design.yosys_check)
    assert "temp" in yc and "shared" in yc


def test_issue_labels_match_report_format(examples):
    r = run_analysis([examples / "faulty_design.v"])
    assert issues(r, "UNDRIVEN_NET")[0].label() == "Module: top · Signal: temp"
    assert issues(r, "UNCONNECTED_PORT", "U1.b")[0].label() == "Module: top · Instance: U1 · Port: b"
    assert str(issues(r, "UNDRIVEN_NET")[0]).startswith("[ERROR] Potential undriven net: Module: top · Signal: temp")


# ---- A. unconnected ports -----------------------------------------------------------------------------
def test_unconnected_port_open_vs_omitted(analyze):
    r = analyze("""
        module c(input a, input b, output y); assign y = a & b; endmodule
        module top(input p, output q, output r);
          c u1(.a(p), .b(), .y(q));   // explicit open
          c u2(.a(p), .y(r));         // omitted
          c u3(.a(p), .b(p));         // output left open -> info only
        endmodule
    """)
    unc = issues(r, "UNCONNECTED_PORT")
    assert {i.object for i in unc} == {"u1.b", "u2.b"}
    assert any("explicitly" in i.message for i in unc) and any("omitted" in i.message for i in unc)
    assert [i.object for i in issues(r, "UNCONNECTED_OUTPUT")] == ["u3.y"]
    assert not r.errors


def test_constant_tie_off_is_not_unconnected(analyze):
    r = analyze("""
        module c(input a, input b, output y); assign y = a & b; endmodule
        module top(input p, output q); c u(.a(p), .b(1'b0), .y(q)); endmodule
    """)
    assert issues(r, "UNCONNECTED_PORT") == []


# ---- B. undriven nets -------------------------------------------------------------------------------------
def test_undriven_net_and_output(analyze):
    r = analyze("""
        module top(input a, output y, output z);
          wire w;
          assign y = w & a;
        endmodule
    """)
    assert issues(r, "UNDRIVEN_NET", "w") and issues(r, "UNDRIVEN_NET", "w")[0].severity == "error"
    assert "and logic" in issues(r, "UNDRIVEN_NET", "w")[0].message  # the reader is the '&' expression
    assert issues(r, "UNDRIVEN_NET", "z"), "an output port nothing drives is undriven too"


def test_partially_undriven_vector_names_bits(analyze):
    r = analyze("""
        module top(input [3:0] a, output [7:0] y);
          wire [7:0] v;
          assign v[3:0] = a;
          assign y = v;
        endmodule
    """)
    i = issues(r, "UNDRIVEN_NET", "v")
    assert i and "bits [7:4]" in i[0].message and i[0].details["undriven_bits"] == [4, 5, 6, 7]


def test_blackbox_output_is_not_reported_undriven(analyze):
    r = analyze("""
        module top(input a, output y);
          wire w;
          external_ip u(.i(a), .o(w));
          assign y = w;
        endmodule
    """)
    assert issues(r, "UNDRIVEN_NET") == []
    assert issues(r, "UNDEFINED_MODULE", "u")


# ---- C. multiple drivers ------------------------------------------------------------------------------------
def test_two_assigns_are_multiple_drivers(analyze):
    r = analyze("""
        module top(input a, input b, output y);
          wire t;
          assign t = a;
          assign t = b;
          assign y = t;
        endmodule
    """)
    i = issues(r, "MULTIPLE_DRIVERS", "t")
    assert i and i[0].severity == "warning" and "2 sources" in i[0].message


def test_assign_plus_instance_output_is_multiple_drivers(analyze):
    r = analyze("""
        module inv(input a, output y); assign y = ~a; endmodule
        module top(input a, output y);
          wire t;
          inv u(.a(a), .y(t));
          assign t = a;
          assign y = t;
        endmodule
    """)
    i = issues(r, "MULTIPLE_DRIVERS", "t")
    assert i and "u.y" in i[0].message and "assign" in i[0].message


def test_disjoint_bit_drivers_are_legal(analyze):
    r = analyze("""
        module top(input [3:0] a, input [3:0] b, output [7:0] y);
          assign y[3:0] = a;
          assign y[7:4] = b;
        endmodule
    """)
    assert issues(r, "MULTIPLE_DRIVERS") == [] and issues(r, "UNDRIVEN_NET") == []


def test_single_always_block_with_several_assignments_is_fine(analyze):
    r = analyze("""
        module top(input clk, input a, input b, output reg q);
          always @(posedge clk) begin
            q <= a;
            if (b) q <= 1'b0;
          end
        endmodule
    """)
    assert r.issues == []


def test_inout_port_is_not_flagged(analyze):
    r = analyze("""
        module top(inout io, input a, input en);
          assign io = en ? a : 1'bz;
        endmodule
    """)
    assert issues(r, "MULTIPLE_DRIVERS") == []


# ---- D. unused signals -----------------------------------------------------------------------------------------
def test_unused_signal(analyze):
    r = analyze("""
        module top(input a, output y);
          wire unused_signal;
          wire [7:0] unused_bus;
          assign y = a;
        endmodule
    """)
    assert {i.object for i in issues(r, "UNUSED_SIGNAL")} == {"unused_signal", "unused_bus"}
    assert issues(r, "UNUSED_SIGNAL")[0].severity == "warning"


def test_driven_but_unread_signal_is_not_unused(analyze):
    r = analyze("""
        module top(input a, output y);
          wire t;
          assign t = a;   // driven, never read: not 'unused' by the spec's definition
          assign y = a;
        endmodule
    """)
    assert issues(r, "UNUSED_SIGNAL") == [] and r.errors == []


def test_unused_input_port_is_not_an_unused_signal(analyze):
    # Ports are part of the module interface; the check targets declared internal signals.
    r = analyze("module top(input a, input unused_in, output y); assign y = a; endmodule")
    assert issues(r, "UNUSED_SIGNAL") == []


# ---- ordering / summary ------------------------------------------------------------------------------------------
def test_issues_sorted_errors_first_and_counts(examples):
    r = run_analysis([examples / "faulty_design.v"])
    sev = [i.severity for i in r.issues]
    assert sev == sorted(sev, key={"error": 0, "warning": 1, "info": 2}.get)
    assert r.counts_by_check == {"UNCONNECTED_PORT": 2, "UNDRIVEN_NET": 1, "MULTIPLE_DRIVERS": 1,
                                 "UNUSED_SIGNAL": 1, "UNDEFINED_MODULE": 1, "UNCONNECTED_OUTPUT": 0}
