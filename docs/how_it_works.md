# How EDAFlow works

## 1. Why Yosys

Writing a correct Verilog parser and elaborator is a large project on its own. Yosys already
does it: it reads Verilog, resolves parameters and `generate` blocks, expands always-blocks into
cells, and can write the result as JSON. EDAFlow drives Yosys and analyses that JSON.

The exact Yosys script (see `edaflow/reader/yosys_runner.py`):

```
read_verilog -sv <files>   # parse
hierarchy -top <top>       # elaborate; -auto-top picks the un-instantiated module when --top is omitted
proc                       # always-blocks -> $dff / $mux / ... cells (write_json cannot emit processes)
insbuf                     # assign statements -> $_BUF_ cells, so every driver is a visible cell
check                      # Yosys's own structural check, kept as a cross-reference
write_json <out>           # the netlist EDAFlow analyses
```

No `opt`, `clean` or `flatten`: those would delete unused wires and merge nets, which is exactly
what the checker has to see.

## 2. The JSON netlist

```json
{"creator": "Yosys 0.71",
 "modules": {
   "top": {
     "attributes": {"top": "00000000000000000000000000000001", "src": "top.v:3.1-15.10"},
     "ports":    {"a": {"direction": "input",  "bits": [2]},
                  "y": {"direction": "output", "bits": [5]}},
     "cells":    {"U1": {"type": "and_gate",
                         "port_directions": {"a": "input", "b": "input", "y": "output"},
                         "connections":     {"a": [2], "b": [3], "y": [6]},
                         "attributes": {"src": "top.v:8.12-8.35"}}},
     "netnames": {"temp": {"bits": [6], "hide_name": 0, "attributes": {"src": "top.v:7.8-7.12"}}}}}}
```

Every signal bit in a module has an integer **bit id**. Ports, named nets and cell pins all list
the bit ids they touch. Two names that list the same bit are the same wire. Constants appear as
the strings `"0"`, `"1"`, `"x"`, `"z"`.

`edaflow/reader/netlist_reader.py` turns this into `Design → Module → Port / Net / Instance`
objects (`edaflow/model/design.py`), keeping the bit ids and the `src` file:line.

## 3. Drivers and loads

For every module the checker builds two maps over bit ids:

```
drivers[bit] = { module input ports, cell output pins }
loads[bit]   = { module output ports, cell input pins }
```

A cell pin's direction comes from the cell's `port_directions`, or from the child module's port
list when Yosys omitted it. Cells whose module is not defined anywhere (black boxes) have
unknown directions: their pins count as *loads* only, and a note `UNDEFINED_MODULE` is emitted.

The four checks are then set operations:

| Check | Condition on a named, visible net |
|---|---|
| **Unused signal** | no bit has a driver **and** no bit has a load |
| **Undriven net** | some bit has a load but no driver (reported once per net, listing the undriven bits) |
| **Multiple drivers** | some bit has ≥ 2 drivers from *different* cells/ports |
| **Unconnected port** | a user-instance **input** pin is missing from `connections` or has an empty bit list |

Because `assign` became `$_BUF_` cells and `always` became `$dff` cells, those statements are
drivers like any instance output. Hidden Yosys temporaries (`hide_name: 1`) are never reported.

## 4. Statistics and hierarchy

`compute_statistics()` counts ports, internal wires, signal bits, user instances (cell types not
starting with `$`), Yosys primitive cells, and flip-flop bits (`$dff`-family `Q` widths), and
computes the hierarchy depth. The hierarchy tree is built by following user instances from the
top module; NetworkX holds the graph and Graphviz draws it.

## 5. Output

`run_analysis()` returns an `AnalysisResult` (design, statistics, issues, hierarchy text, Yosys
log). The CLI prints it, the Streamlit dashboard shows it in four sections, and the Jinja2 HTML /
ReportLab PDF reports render the same object, so all three always agree.
