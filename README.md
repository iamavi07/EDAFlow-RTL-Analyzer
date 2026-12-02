# EDAFlow

A small tool that reads Verilog RTL and tells you what's in it, how it's wired together, and where the wiring looks wrong.

I built it to get hands-on with the kind of work EDA tooling does: take a design, turn it into structured data, and run checks on that data. It uses [Yosys](https://github.com/YosysHQ/yosys) to elaborate the Verilog, Python to analyze the resulting netlist, and Streamlit for a dashboard.

![Overview](screenshots/overview.png)

## What it does

Give it one or more `.v` / `.sv` files and it will:

- find the top module and extract every module, port, wire, instance and connection
- print design statistics (port counts, signal bits, flip-flop bits, hierarchy depth, per-module breakdown)
- draw the module hierarchy
- run four structural checks and report each finding with its file and line number
- export the results as HTML, PDF, JSON or CSV

The four checks:

| Check | What it catches | Severity |
|---|---|---|
| Unconnected port | an instance input that is left open (`.b()`) or omitted | warning |
| Undriven net | a signal that is read but never driven | error |
| Multiple drivers | two sources driving the same signal | warning |
| Unused signal | a signal that is declared but never driven or read | warning |

Only undriven nets are errors. The rest are warnings, because things like tri-state buses and intentionally open pins are legitimate in some designs.

## Screenshots

| Hierarchy | Connectivity analysis |
|---|---|
| ![Hierarchy](screenshots/hierarchy.png) | ![Connectivity](screenshots/connectivity.png) |

## Getting started

You need Python 3.11 or 3.12, Yosys and Graphviz.

```bash
# Ubuntu / Debian / WSL2
sudo apt install yosys graphviz

# macOS
brew install yosys graphviz
```

Then:

```bash
git clone https://github.com/<your-username>/EDAFlow.git
cd EDAFlow
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

edaflow check-env     # confirms Yosys and Graphviz are found
pytest -q
```

On Windows I'd recommend WSL2 with Ubuntu, and keeping the project inside the Linux filesystem (for example `~/EDAFlow`) rather than under `/mnt/c`.

## Usage

### Dashboard

```bash
edaflow dashboard
```

Open http://localhost:8501. Upload Verilog files (or pick one of the bundled examples), run the analysis, and use the pages on the left: Overview, Design Hierarchy, Connectivity Analysis and Reports.

### Command line

```bash
edaflow analyze examples/faulty_design.v -v

# multi-file design, explicit top module, all report formats
edaflow analyze examples/riscv_mini/*.v --top riscv_top \
    --html report.html --pdf report.pdf --json result.json

# exit with code 1 if structural errors are found (useful in CI)
edaflow analyze rtl/*.v --fail-on-error
```

### Example

`examples/faulty_design.v` has one defect of each kind. Running it gives:

```
Design hierarchy
top
├── U1 : and_gate
├── U2 : or_gate
└── U3 : missing_cell  [undefined]

Connectivity analysis: 1 structural error(s), 4 warning(s), 1 note(s)
  ERROR    Potential undriven net      top · temp           faulty_design.v:22
  WARNING  Multiple drivers            top · shared         faulty_design.v:23
  WARNING  Unused signal               top · unused_signal  faulty_design.v:24
  WARNING  Unconnected input port      top · U1 · b         faulty_design.v:27
  WARNING  Unconnected input port      top · U2 · b         faulty_design.v:33
  INFO     Undefined module            top · U3             faulty_design.v:48
```

The Yosys `check` pass independently flags the same undriven and multiply-driven nets, and EDAFlow keeps those messages alongside its own findings as a cross-check.

## How it works

1. Yosys reads the Verilog and elaborates it with `read_verilog`, `hierarchy`, `proc`, `insbuf` and `check`, then writes a JSON netlist. I deliberately skip `opt`, `clean` and `flatten`, since they would remove the unused wires and merged nets the checker is looking for. `insbuf` turns `assign` statements into visible buffer cells so every driver shows up as a cell.
2. The JSON is loaded into Python classes (`Design`, `Module`, `Port`, `Net`, `Instance`) that keep per-bit connectivity and the source location of each object.
3. For each module, the checker builds two maps over signal bit ids: who drives each bit (module inputs and cell outputs) and who reads it (module outputs and cell inputs). The checks are set operations on those maps: a read bit with no driver is undriven, a bit with two or more drivers is multiply driven, a bit with neither is unused.
4. The hierarchy is built by following instances from the top module, then drawn with NetworkX and Graphviz.
5. Results go to the Streamlit dashboard or the HTML/PDF report templates.

Because the checks run on the elaborated netlist and not on the Verilog text, parameters, generate blocks and always-blocks are already resolved by the time they run.

A few cases are intentionally not reported to avoid false positives: pins tied to constants, pins of undefined (black-box) modules, assignments to different bit ranges of the same vector, and repeated assignments to one register inside a single `always` block.

More detail is in [`docs/how_it_works.md`](docs/how_it_works.md) and [`docs/checks.md`](docs/checks.md).

## Project layout

```
src/edaflow/
  reader/          runs Yosys, parses the JSON netlist
  model/           design classes and statistics
  checker/         the four connectivity checks
  visualization/   hierarchy and connection graphs
  dashboard/       Streamlit app
  report/          HTML and PDF reports
  pipeline.py      ties the stages together
  cli.py           the `edaflow` command
examples/          simple_top.v, faulty_design.v, riscv_mini/ (7-module RV32I subset)
tests/             pytest suite
docs/              design notes
```

## Testing

```bash
pytest -q
```

The tests cover the Yosys runner and reader, the data model, each check (including the cases that should not be flagged), the visualization output and report generation. `faulty_design.v` acts as the end-to-end test: every defect in it is annotated with the check that has to catch it.

## Limitations

- It runs structural checks only. It does not simulate, synthesize to gates or do timing analysis.
- Findings are hints, not proofs. A multiple-driver warning on a tri-state bus is expected.
- If a module is instantiated but its source isn't provided, its pins can't be checked. EDAFlow reports it as a note and asks for the missing file.
- Input is whatever Yosys's Verilog frontend accepts, so SystemVerilog support is limited to what Yosys supports.

## License

MIT. See [LICENSE](LICENSE).
