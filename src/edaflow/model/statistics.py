"""Design statistics computed from the design model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from edaflow.model.design import Design


@dataclass
class DesignStatistics:
    design: str
    top_module: Optional[str]
    source_files: int
    modules: int
    undefined_modules: int
    input_ports: int
    output_ports: int
    inout_ports: int
    internal_wires: int
    signal_bits: int
    module_instances: int
    primitive_cells: int
    registers: int
    hierarchy_depth: int
    instances_by_type: dict[str, int] = field(default_factory=dict)
    per_module: list[dict] = field(default_factory=list)

    @property
    def ports(self) -> int:
        return self.input_ports + self.output_ports + self.inout_ports

    @property
    def signals(self) -> int:
        """Ports + internal wires: every user-visible signal."""
        return self.ports + self.internal_wires

    def to_dict(self) -> dict:
        d = asdict(self)
        d["ports"] = self.ports
        d["signals"] = self.signals
        return d

    def summary_rows(self) -> list[tuple[str, object]]:
        """Rows for the 'Design parameter / Result' table shown in the dashboard and reports."""
        rows: list[tuple[str, object]] = [
            ("Top-level module", self.top_module or "n/a"),
            ("Modules", self.modules),
            ("Input ports", self.input_ports),
            ("Output ports", self.output_ports),
        ]
        if self.inout_ports:
            rows.append(("Inout ports", self.inout_ports))
        rows += [
            ("Internal wires", self.internal_wires),
            ("Signal bits", self.signal_bits),
            ("Module instances", self.module_instances),
        ]
        for mtype, count in sorted(self.instances_by_type.items()):
            rows.append((f"  {mtype} instances", count))
        rows += [
            ("Registers (flip-flop bits)", self.registers),
            ("Yosys primitive cells", self.primitive_cells),
            ("Hierarchy depth", self.hierarchy_depth),
        ]
        if self.undefined_modules:
            rows.append(("Undefined (black-box) modules", self.undefined_modules))
        return rows


def _depth(design: Design, name: str, stack: frozenset[str]) -> int:
    mod = design.modules.get(name)
    if mod is None or mod.blackbox or name in stack:
        return 0
    stack = stack | {name}
    return max((1 + _depth(design, i.module_type, stack) for i in mod.user_instances), default=0)


def _register_bits(mod) -> int:
    total = 0
    for cell in mod.primitive_cells:
        t = cell.module_type
        if t.startswith(("$dff", "$adff", "$sdff", "$dffe", "$adffe", "$sdffe", "$dlatch", "$_DFF", "$_SDFF",
                         "$_DFFE", "$_ALDFF", "$_DLATCH")):
            total += len(cell.connections.get("Q", []))
    return total


def compute_statistics(design: Design) -> DesignStatistics:
    mods = design.defined_modules
    per_module = []
    by_type: dict[str, int] = {}
    for m in mods:
        for t, c in m.instances_by_type().items():
            by_type[t] = by_type.get(t, 0) + c
        per_module.append({
            "module": m.name,
            "inputs": len(m.inputs),
            "outputs": len(m.outputs),
            "internal_wires": len(m.internal_nets),
            "instances": len(m.user_instances),
            "primitive_cells": len(m.primitive_cells),
            "registers": _register_bits(m),
            "children": ", ".join(m.child_module_types),
        })
    return DesignStatistics(
        design=design.name,
        top_module=design.top,
        source_files=len(design.source_files),
        modules=len(mods),
        undefined_modules=len(design.undefined_module_types),
        input_ports=sum(len(m.inputs) for m in mods),
        output_ports=sum(len(m.outputs) for m in mods),
        inout_ports=sum(len(m.inouts) for m in mods),
        internal_wires=sum(len(m.internal_nets) for m in mods),
        signal_bits=sum(n.width for m in mods for n in m.visible_nets),
        module_instances=sum(len(m.user_instances) for m in mods),
        primitive_cells=sum(len(m.primitive_cells) for m in mods),
        registers=sum(_register_bits(m) for m in mods),
        hierarchy_depth=_depth(design, design.top, frozenset()) if design.top else 0,
        instances_by_type=by_type,
        per_module=per_module,
    )
