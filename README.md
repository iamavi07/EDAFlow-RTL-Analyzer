# EDAFlow – RTL Design Structure & Connectivity Analyzer

[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)](https://www.python.org/)
[![Yosys](https://img.shields.io/badge/powered%20by-Yosys-orange)](https://github.com/YosysHQ/yosys)
[![Dashboard](https://img.shields.io/badge/dashboard-Streamlit-red)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

EDAFlow is a small, open-source **EDA analysis tool written in Python**. You give it Verilog RTL;
it uses **Yosys** to elaborate the design into a JSON netlist, extracts the design structure
(modules, ports, wires, instances, connections), runs **four structural connectivity checks**, and
presents the results in an interactive **Streamlit dashboard** and in downloadable **HTML / PDF**
reports.

```
Verilog files ──▶ Yosys (elaborate → JSON netlist) ──▶ Python extraction ──▶ connectivity checks
                                                              │
                                              statistics + hierarchy ──▶ dashboard / HTML / PDF
```

> **Why this exists:** as RTL grows to dozens of modules, tracing connections by hand does not
> scale. EDAFlow answers, automatically: *what is in this design, how is it connected, and is
> anything structurally suspicious?*

---

## Table of contents

- [Features](#features)
- [Screenshots](#screenshots)
- [How it works](#how-it-works)
- [The four connectivity checks](#the-four-connectivity-checks)
- [Installation](#installation)
- [Usage](#usage)
- [Example output](#example-output)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Design decisions and limitations](#design-decisions-and-limitations)
- [Scope](#scope)
- [License](#license)

---

## Features

- **Verilog / SystemVerilog input through Yosys.** No custom parser. Parameters, generate blocks,
  part-selects and always-blocks are resolved by Yosys before any check runs.
- **Structural extraction.** Modules, input/output ports, internal wires, signal widths, module
  instances and the connections between them.
- **Design statistics.** Module, port, wire, instance, register (flip-flop bit) and primitive-cell
  counts, hierarchy depth, and a per-module breakdown.
- **Four connectivity checks.** Unconnected ports, undriven nets, multiple drivers, unused signals.
  Each finding has a severity, module, signal/instance name, source file and line, an explanation
  and a suggested action.
- **Hierarchy visualization.** Parent–child tree (ASCII and Graphviz) built with NetworkX, plus
  per-module connection graphs with problem signals highlighted.
- **Black-box awareness.** Modules that are instantiated but not defined in the uploaded files are
  flagged as informational notes instead of producing false errors.
- **Streamlit dashboard** with four sections: Overview, Design Hierarchy, Connectivity Analysis,
  Reports.
- **Reports.** HTML, PDF, JSON and CSV exports.
- **Command-line interface**, suitable for CI (`--fail-on-error` returns a non-zero exit code).
- **Pytest suite** (53 tests) covering the reader, model, checks, visualization and reports.

---

## Screenshots

> Screenshots are stored in the `screenshots/` folder.

| Overview | Design hierarchy |
|---|---|
| ![Overview](screenshots/overview.png) | ![Hierarchy](screenshots/hierarchy.png) |

| Connectivity analysis | Reports |
|---|---|
| ![Connectivity](screenshots/connectivity.png) | ![Reports](screenshots/reports.png) |

---

## How it works

1. **Verilog input.** One or more `.v` / `.sv` files are passed to Yosys.
2. **Yosys elaboration.** EDAFlow runs a deliberately small Yosys script:

   ```
   read_verilog -sv <files>   # parse the RTL
   hierarchy -top <top>       # elaborate (or -auto-top to detect the top module)
   proc                       # always-blocks -> $dff / $mux cells
   insbuf                     # assign statements -> $_BUF_ cells, so every driver is a visible cell
   check                      # Yosys's own structural check, kept as a cross-reference
   write_json <out>           # the netlist EDAFlow analyses
   ```

   No `opt`, `clean` or `flatten` pass is run. Those would delete unused wires and merge nets,
   which is exactly the information the checker needs.
3. **Python extraction.** The JSON is converted into `Design → Module → Port / Net / Instance`
   objects, keeping per-bit connectivity and the source file/line from Yosys `src` attributes.
4. **Connectivity analysis.** For every module, two maps are built over signal-bit ids:

   ```
   drivers[bit] = { module input ports, cell output pins }
   loads[bit]   = { module output ports, cell input pins }
   ```

   The four checks are then set operations on these maps.
5. **Statistics and hierarchy.** Counts are computed and the module hierarchy is built by following
   user instances from the top module.
6. **Dashboard and reports.** Results are shown in Streamlit and exported as HTML / PDF / JSON / CSV.

Because the checks run on the **elaborated netlist** rather than on Verilog text, they are not
fooled by formatting, parameters or generate blocks.

---

## The four connectivity checks

| Check | What it finds | Severity |
|---|---|---|
| **A. Unconnected ports** | an instance *input* left open (`.b()`) or omitted | warning |
| **B. Undriven nets** | a signal that is read but has no driver | **error** |
| **C. Multiple drivers** | two independent sources driving the same signal bit | warning |
| **D. Unused signals** | a declared signal that is never driven and never read | warning |

Findings that can be legitimate in some designs (tri-state buses, resolved nets, intentionally open
pins) are reported as **warnings**, not definite errors. Additional *info* notes cover undefined
modules (black boxes) and unconnected instance outputs.

**Deliberately not reported** (to avoid false positives):

- pins tied to constants, e.g. `.b(1'b0)`
- pins of black-box modules (their directions are unknown)
- assignments to disjoint bit ranges of one vector (`y[3:0] = a; y[7:4] = b;`)
- multiple assignments to the same register inside one `always` block (that is a single driver)
- `inout` ports, module ports that are unused internally, and hidden Yosys temporaries

See [`docs/checks.md`](docs/checks.md) for the full rules.

---

## Installation

Everything is open source. No commercial EDA tools or licenses are needed.

| Software | Purpose | Required |
|---|---|---|
| Python 3.11 / 3.12 | main application | yes |
| Yosys | Verilog elaboration and JSON netlist | yes |
| Graphviz (`dot` binary) | hierarchy diagrams | yes |
| Git | version control | yes |
| Streamlit, NetworkX, Graphviz (Python), Jinja2 | installed by `pip` | yes |
| Pytest | tests | yes (dev) |
| ReportLab | PDF reports | optional |
| Pandas | dashboard tables | optional |

### 1. System packages

```bash
# Ubuntu / Debian (also Windows + WSL2 Ubuntu, which is recommended on Windows)
sudo apt update
sudo apt install -y yosys graphviz git

# macOS
brew install python@3.11 yosys graphviz git
```

> **Windows users:** use **WSL2 Ubuntu** and keep the project inside the Linux filesystem
> (for example `~/EDAFlow`) rather than under `/mnt/c` or `/mnt/d`. This avoids path and
> file-permission problems.

### 2. Python environment

```bash
git clone <your-repo-url> EDAFlow
cd EDAFlow

python3.12 -m venv .venv          # Python 3.11 or 3.12
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"          # streamlit, networkx, graphviz, jinja2, pytest, reportlab, pandas
```

If your system Python is newer than 3.12, [`uv`](https://github.com/astral-sh/uv) can provide one:

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

### 3. Verify

```bash
edaflow check-env      # confirms Yosys, Graphviz and the Python packages are found
pytest -q              # runs the test suite
```

If Yosys is installed in a non-standard location, point to it with `export YOSYS=/path/to/yosys`.

---

## Usage

### Dashboard

```bash
edaflow dashboard
```

Open <http://localhost:8501>. (Fallback: `streamlit run src/edaflow/dashboard/app.py`.)

| Section | What it shows |
|---|---|
| **Overview** | Upload `.v` / `.sv` files or pick an example, optionally set the top module, run the analysis. Shows totals (modules, ports, signals, instances, errors, warnings), the design-parameter table, a per-module table and Yosys details. |
| **Design Hierarchy** | Parent–child module tree (text + Graphviz diagram), module usage table, and per-module connection graphs. |
| **Connectivity Analysis** | All errors, warnings and notes with severity / check / module filters, the source snippet for each finding, and a suggested action. |
| **Reports** | Generate and download HTML and PDF reports, the analysis JSON and an issues CSV. |

### Command line

```bash
# Analyze a single file
edaflow analyze examples/faulty_design.v -v

# Multi-file design with an explicit top, writing all report formats
edaflow analyze examples/riscv_mini/*.v --top riscv_top \
    --html report.html --pdf report.pdf --json result.json

# CI usage: exit code 1 if structural errors are found
edaflow analyze rtl/*.v --fail-on-error

# Keep the raw Yosys netlist as well
edaflow analyze rtl/*.v --netlist-json net.json
```

### Python API

```python
from edaflow.pipeline import run_analysis
from edaflow.report import write_html_report

result = run_analysis(["examples/faulty_design.v"])
print(result.status, result.statistics.modules, len(result.errors))

for issue in result.issues:
    print(issue.severity, issue.title, issue.label(), issue.line)

write_html_report(result, "report.html")
```

---

## Example output

For the intentionally faulty design `examples/faulty_design.v` (one defect of each type):

```
$ edaflow analyze examples/faulty_design.v -v
EDAFlow 1.0.0 – Design Analysis  (Yosys 0.52)
Analysis complete - structural errors found

Design hierarchy
top
├── U1 : and_gate
├── U2 : or_gate
└── U3 : missing_cell  [undefined]

Connectivity analysis: 1 structural error(s), 4 warning(s), 1 note(s)
  ERROR    Potential undriven net
           Module: top · Signal: temp · examples/faulty_design.v:22
  WARNING  Multiple drivers
           Module: top · Signal: shared · examples/faulty_design.v:23
  WARNING  Unused signal
           Module: top · Signal: unused_signal · examples/faulty_design.v:24
  WARNING  Unconnected input port
           Module: top · Instance: U1 · Port: b · examples/faulty_design.v:27
  WARNING  Unconnected input port
           Module: top · Instance: U2 · Port: b · examples/faulty_design.v:33
  INFO     Undefined module (black box)
           Module: top · Instance: U3 · examples/faulty_design.v:48
```

The Yosys `check` pass independently reports the same undriven and multiply-driven nets, and
EDAFlow keeps those messages as a cross-reference.

---

## Project structure

```
EDAFlow/
├── src/edaflow/
│   ├── reader/          # Module 1 – run Yosys, load and parse the JSON netlist
│   ├── model/           # Module 2 – Design / Module / Port / Net / Instance, statistics
│   ├── checker/         # Module 3 – the four connectivity checks
│   ├── visualization/   # Module 4 – NetworkX graphs, Graphviz DOT, ASCII tree
│   ├── dashboard/       # Module 5 – Streamlit app and pages
│   ├── report/          # Module 5 – Jinja2 HTML and ReportLab PDF reports
│   ├── pipeline.py      # run_analysis(): chains the modules together
│   └── cli.py           # `edaflow` command-line interface
├── examples/
│   ├── simple_top.v     # small AND/OR example, no issues
│   ├── faulty_design.v  # one of each defect, annotated
│   └── riscv_mini/      # 7-module single-cycle RV32I subset, no issues
├── tests/               # pytest suite
├── docs/                # how_it_works, checks, verification, roadmap
├── scripts/verify_outputs.py
├── pyproject.toml
└── requirements.txt
```

| Module | Package | Responsibility |
|---|---|---|
| 1. RTL Design Reader | `edaflow.reader` | Runs Yosys and extracts modules, ports, wires, instances, connections and widths from the JSON netlist. |
| 2. Design Information Analyzer | `edaflow.model` | Structured Python classes plus `compute_statistics()`. |
| 3. Connectivity Checker | `edaflow.checker` | Driver/load analysis; produces `Issue` objects with type, name, module, severity, location and explanation. |
| 4. Design Visualization | `edaflow.visualization` | Hierarchy and connectivity graphs. |
| 5. Dashboard and Report Generator | `edaflow.dashboard`, `edaflow.report` | Streamlit interface and HTML/PDF reporting. |

---

## Testing

```bash
pytest -q
```

The suite covers the Yosys runner and netlist reader, the data model and statistics, each
connectivity check (including the cases that must **not** be flagged), hierarchy visualization,
and report/CLI generation. The intentionally faulty example is the end-to-end oracle: every defect
in it is labelled with the check that must catch it. See [`docs/verification.md`](docs/verification.md)
for how to regenerate and confirm every output.

---

## Design decisions and limitations

- **Why Yosys instead of a custom parser?** A correct Verilog elaborator is a large project on its
  own. Yosys already resolves parameters, generate blocks and always-blocks, so EDAFlow focuses on
  analysis rather than parsing.
- **Why JSON?** Yosys's JSON netlist is a stable, structured, tool-independent format that maps
  naturally onto Python dictionaries and classes, with integer bit ids that make connectivity checks
  simple set operations.
- **Findings are structural hints, not proofs.** Tri-state buses and resolved nets are legitimate in
  some designs, so multiple-driver and unconnected-port findings are warnings.
- **Black boxes.** If a module is instantiated but its source is not uploaded, its pin directions are
  unknown and its pins are not checked. Upload the missing file to analyse it.
- **No optimisation or synthesis.** Only elaboration is performed; this is an analysis tool, not a
  synthesis flow.

---

## Scope

**Built:** Verilog input via Yosys, JSON extraction, module / port / wire / instance analysis, four
connectivity checks, hierarchy visualization, Streamlit dashboard, HTML / PDF reporting, Pytest
validation.

**Intentionally not built:** a custom Verilog parser, Liberty / LEF / DEF / SDC parsers, AI
assistance, synthesis beyond Yosys elaboration, physical design. See
[`docs/roadmap.md`](docs/roadmap.md) for the reasoning.

---

## License

Released under the [MIT License](LICENSE).
