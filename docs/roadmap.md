# Scope and roadmap

## Scope (frozen)

| Feature | Decision | Status |
|---|---|---|
| Verilog processing using Yosys | include | done |
| JSON extraction using Python | include | done |
| Design statistics | include | done |
| Module hierarchy | include | done |
| Unconnected-port detection | include | done |
| Undriven-net detection | include | done |
| Multiple-driver detection | include | done |
| Unused-signal detection | include | done |
| Streamlit dashboard (4 sections) | include | done |
| HTML / PDF reports | include | done |
| Pytest validation | include | done (53 tests) |
| Custom Verilog parser | do not build | — |
| Liberty parser | exclude | — |
| LEF / DEF parser | exclude | — |
| SDC parser | exclude | — |
| AI integration | exclude | — |
| Commercial-grade synthesis, physical design | exclude | — |

The excluded formats are nice-to-haves, not requirements. Doing one thing properly beats ten
things superficially.

## Development history (matches the planned roadmap)

| Phase | Deliverable |
|---|---|
| 1. Environment | Python 3.11 venv, Yosys, Graphviz, `edaflow check-env` |
| 2. RTL information extraction | `edaflow.reader`: Yosys runner + JSON → `Design` model |
| 3. Connectivity analysis | `edaflow.checker`: four checks, tested on `examples/faulty_design.v` |
| 4. Visualization | `edaflow.visualization`: NetworkX + Graphviz hierarchy and module graphs |
| 5. Dashboard | `edaflow.dashboard`: Overview, Design Hierarchy, Connectivity Analysis, Reports |
| 6. Testing and documentation | 53 pytest cases, README, docs/, `scripts/verify_outputs.py` |

## Possible later extensions (not started)

- Read synthesized netlists (Yosys `synth` output) with the same reader for gate-level statistics.
- Waiver file so known, accepted warnings can be suppressed per module/signal.
- Baseline comparison: report only findings new since a previous run.

## Interview questions this project answers

1. What is RTL / Verilog? — behaviour described at the register-transfer level; Verilog is the HDL.
2. What is a module, port, wire, instance? — see `edaflow/model/design.py` docstrings.
3. What is a netlist, and what does Yosys do? — `docs/how_it_works.md` §1–2.
4. Why JSON? — a stable, documented Yosys export that Python reads natively.
5. How do you detect an undriven net / multiple drivers? — per-bit driver and load maps, `docs/how_it_works.md` §3.
6. How is the hierarchy a graph? — user instances form the edges of a tree rooted at the top module (NetworkX DiGraph).
7. How did you test correctness? — `docs/verification.md`: annotated faulty design, clean designs, Yosys `check` agreement, 53 unit tests.
