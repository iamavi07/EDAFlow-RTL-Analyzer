# Generating the outputs and verifying they are correct

```bash
cd EDAFlow && source .venv/bin/activate
```

The quickest full check is the script that regenerates every output and compares it with the
expectations below:

```bash
python scripts/verify_outputs.py             # 50+ checks; exit 0 means all passed
python scripts/verify_outputs.py --dashboard # also renders the four dashboard pages
pytest -q                                    # 53 unit tests
```

The rest of this file explains what is being verified and how to do it by hand.

---

## 1. Environment

```bash
edaflow check-env
```

Expected: `Yosys /path/to/yosys  Yosys 0.x`, `Graphviz /path/to/dot`, and every package listed.
If Yosys is "NOT FOUND", nothing else will work; install it first.

---

## 2. RTL extraction — the specification example

```bash
edaflow analyze examples/simple_top.v --json reports/simple.json --netlist-json reports/simple_netlist.json
```

### Expected

The project description's table, section 2:

| Design parameter | Expected | Where to see it |
|---|---|---|
| Top-level module | `top` | first table row / `design.top` in the JSON |
| Input ports (of `top`) | 3 (`a b c`) | per-module table, row `top` → inputs |
| Output ports (of `top`) | 1 (`y`) | per-module table |
| Internal wires | 1 (`temp`) | `Internal wires` row (only `top` declares one) |
| Module instances | 2 | `Module instances` |
| AND gate instances | 1 | `and_gate instances` |
| OR gate instances | 1 | `or_gate instances` |
| Unconnected instance ports | 0 | last row |

The CLI's `Input ports 7 / Output ports 3` rows are design-wide (3+2+2 and 1+1+1), which is
why the per-module table exists.

### Verify the connection was understood

`U1.y` must drive `temp`, and `temp` must feed `U2.a`. In Yosys's JSON this means the three share
one bit id:

```bash
python - <<'EOF'
import json
n = json.load(open("reports/simple_netlist.json"))["modules"]["top"]
temp = n["netnames"]["temp"]["bits"]
assert n["cells"]["U1"]["connections"]["y"] == temp == n["cells"]["U2"]["connections"]["a"]
print("U1.y -> temp -> U2.a confirmed; bit id", temp)
EOF
```

### Independent check

Yosys itself is the reference for parsing. The same command EDAFlow runs, by hand:

```bash
yosys -q -p "read_verilog -sv examples/simple_top.v; hierarchy -auto-top; proc; check; stat"
```

Expected: no warnings from `check`, and `stat` lists `top` with 2 cells (`and_gate`, `or_gate`)
plus the two leaf modules. Those are the same numbers EDAFlow prints.

---

## 3. Connectivity checks — the faulty design

```bash
edaflow analyze examples/faulty_design.v -v
```

### Expected

`examples/faulty_design.v` is annotated: every defect has a comment naming the check. Totals:
**1 error, 4 warnings, 1 note**.

| Line | Construct | Check | Severity |
|---|---|---|---|
| 22 | `wire temp;` read by `assign y = temp;`, never driven | Potential undriven net | error |
| 23, 39–40 | `assign shared = a; assign shared = b;` | Multiple drivers | warning |
| 24 | `wire unused_signal;` | Unused signal | warning |
| 27 | `U1 ... .b()` | Unconnected input port (explicitly open) | warning |
| 33 | `U2` without `.b(...)` | Unconnected input port (omitted) | warning |
| 48 | `missing_cell U3` | Undefined module (black box) | info |

Each finding must show `Module: top`, the signal/instance/port name and
`examples/faulty_design.v:<line>` with the line numbers above. Open the file and confirm the
line numbers land on the declarations.

### Independent check: Yosys `check`

Yosys's own `check` pass sees the same netlist. It reports the two problems it knows about:

```bash
yosys -q -p "read_verilog -sv examples/faulty_design.v; hierarchy -auto-top; proc; check" 2>&1 | grep Warning
```

Expected output contains:

```
Warning: multiple conflicting drivers for top.\shared:
Warning: Wire top.\temp is used but has no driver.
```

EDAFlow shows these under "Yosys check cross-reference" (`-v`, Overview page, HTML report). The
signal names must match EDAFlow's `MULTIPLE_DRIVERS` and `UNDRIVEN_NET` findings. Yosys does
not report unconnected ports or unused wires, so those two checks are validated by the annotated
source and by the unit tests instead.

### No false positives

Clean designs must produce zero findings:

```bash
edaflow analyze examples/simple_top.v | grep "Connectivity analysis"
edaflow analyze examples/riscv_mini/*.v | grep "Connectivity analysis"
# both: Connectivity analysis: 0 structural error(s), 0 warning(s), 0 note(s)
```

`riscv_mini` is the strong probe: 7 modules, 980 signal bits, 173 flip-flop bits, part-selects
(`instr[6:0]`, `pc[9:2]`), case statements, memories, a register written under a condition.
None of that may trip a check.

Legal patterns that the unit tests confirm are **not** reported:

```verilog
assign y[3:0] = a; assign y[7:4] = b;   // disjoint bits: not multiple drivers
always @(posedge clk) begin q <= a; if (b) q <= 0; end   // one block: one driver
c u(.a(p), .b(1'b0), .y(q));            // constant tie-off: not unconnected
wire t; assign t = a;                   // driven but unread: not "unused"
```

---

## 4. Design hierarchy

```bash
edaflow analyze examples/riscv_mini/*.v --dot reports/riscv.dot
dot -Tpng reports/riscv.dot -o reports/riscv.png && open reports/riscv.png
```

Expected text tree (order is the instantiation order in `riscv_top.v`):

```
riscv_top
├── u_alu : alu
├── u_control : control_unit
├── u_dmem : dmem
├── u_imem : imem
├── u_immgen : imm_gen
├── u_pc : pc_reg
└── u_regfile : regfile
```

Verify against the source: `riscv_top.v` instantiates exactly these seven modules; `Hierarchy
depth 1` because none of them instantiates anything else. For `faulty_design.v` the tree must
mark `U3 : missing_cell  [undefined]` and the PNG shows it in red.

---

## 5. Statistics

Hand-check a few numbers for `riscv_mini`:

| Statistic | Expected | Why |
|---|---|---|
| Modules | 8 | riscv_top + 7 children |
| Module instances | 7 | one of each child |
| Registers (flip-flop bits) | 173 | `pc_reg`: one 32-bit `$adff` = 32. `regfile` and `dmem` use Verilog memories (`reg [31:0] regs [31:0]`): Yosys `proc` keeps the array as a `$mem` and registers the clocked write port as `$dff` cells for ADDR/DATA/EN = 5+32+32 (regfile) and 8+32+32 (dmem). 32 + 69 + 72 = 173 |
| Hierarchy depth | 1 | see §4 |

For an exact cross-check of the register count, sum the flip-flop cells in the raw Yosys netlist,
independently of EDAFlow's statistics code:

```bash
edaflow analyze examples/riscv_mini/*.v --netlist-json reports/riscv_netlist.json > /dev/null
python -c "
import json
n = json.load(open('reports/riscv_netlist.json'))['modules']
total = 0
for mod, m in n.items():
    for c in m['cells'].values():
        if 'dff' in c['type']:
            q = len(c['connections']['Q']); total += q; print(mod, c['type'], q)
print('total flip-flop bits:', total)   # expected 173
"
```

---

## 6. Reports

```bash
edaflow analyze examples/faulty_design.v --html reports/faulty.html --pdf reports/faulty.pdf --json reports/faulty.json
open reports/faulty.html reports/faulty.pdf
```

Verify that the report numbers are the analysis numbers, not template text:

```bash
python - <<'EOF'
import json
d = json.load(open("reports/faulty.json")); html = open("reports/faulty.html").read()
e, w = d["summary"]["errors"], d["summary"]["warnings"]
assert f'<div class="v err">{e}</div>' in html and f'<div class="v warn">{w}</div>' in html
assert all(i["title"] in html for i in d["issues"])
assert open("reports/faulty.pdf", "rb").read(4) == b"%PDF"
print(f"HTML and PDF consistent with JSON: {e} errors, {w} warnings, {len(d['issues'])} issues listed")
EOF
```

In the HTML/PDF, check by eye: the status banner says "structural errors found", the six cards
match the CLI, the hierarchy block equals the CLI tree, every issue block shows
`Module: … · Signal/Instance/Port: …` and a file:line, and the footer notes that these are
structural checks.

---

## 7. Dashboard

```bash
edaflow dashboard
```

| Section | Do | Expect |
|---|---|---|
| Overview | choose `faulty_design.v`, Run analysis | red status; cards Modules 3 · Ports 13 · Signals 18 · Instances 3 · Structural errors 1 · Warnings 4 |
| Overview | expand "Yosys details" | the exact `yosys -q -l … -p "read_verilog …"` command and the two `check` warnings |
| Design Hierarchy | Module hierarchy tab | tree with `U3 : missing_cell [undefined]`, red node in the graph |
| Design Hierarchy | Module connections, module `top` | `temp`, `shared`, `unused_signal` outlined red (they have findings) |
| Connectivity Analysis | filter Severity = error | exactly one card: Potential undriven net, Module: top · Signal: temp, with a code snippet whose `>` marker is on line 22 |
| Reports | Generate HTML, Generate PDF | both download; the preview shows the same six numbers as Overview |
| Overview | choose `riscv_mini`, Run analysis | green status, 0 errors, 0 warnings, 7 children in the hierarchy |
| Overview | upload a file with a syntax error | a red error box with the Yosys message and an expandable log, no Python traceback |

Automated: `python scripts/verify_outputs.py --dashboard` renders every page with and without
a loaded design and fails on any exception.

---

## 8. When a result looks wrong

| Symptom | Likely cause | Check |
|---|---|---|
| A net you believe is driven is reported undriven | the driver is in a module you did not upload | look for an `UNDEFINED_MODULE` note; upload the file |
| Nothing is reported for a wire you left dangling | it is driven but unread, which is not "unused" by definition (§3) | see the module's signal table in Design Hierarchy |
| Port count seems too high | counts are design-wide across all modules | use the per-module table |
| Analysis fails | Yosys could not parse the file | read the Yosys log (`-v` or the Overview expander); the line number is Yosys's |
| Wrong top module | several modules are never instantiated | pass `--top` / fill the Top-level module box |
