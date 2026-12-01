"""Design data model.

Plain Python classes that hold what was extracted from the Yosys JSON netlist. Every signal
bit in a Yosys module is identified by an integer *bit id*; a constant bit is the string
"0", "1", "x" or "z". Ports, nets and instance pins all refer to bit ids, which is what lets
the connectivity checker reason about drivers and loads without re-parsing Verilog.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Optional, Union

Bit = Union[int, str]
CONST_BITS = {"0", "1", "x", "z"}

_SRC_RE = re.compile(r"^(.*?):(\d+)\.\d+-\d+\.\d+$")


def is_constant_bit(bit: Bit) -> bool:
    return isinstance(bit, str)


def parse_src(src: Optional[str]) -> tuple[Optional[str], Optional[int]]:
    """Split a Yosys ``src`` attribute ("file.v:12.5-12.20") into (file, line)."""
    if not src:
        return None, None
    first = src.split("|")[0]  # several locations may be joined with '|'
    m = _SRC_RE.match(first)
    if not m:
        return first, None
    return m.group(1), int(m.group(2))


@dataclass
class Port:
    name: str
    direction: str  # input / output / inout
    bits: list[Bit]
    file: Optional[str] = None
    line: Optional[int] = None

    @property
    def width(self) -> int:
        return len(self.bits)


@dataclass
class Net:
    """A named signal (wire or reg). ``hidden`` nets are Yosys-internal temporaries."""

    name: str
    bits: list[Bit]
    hidden: bool = False
    is_port: bool = False
    direction: Optional[str] = None
    file: Optional[str] = None
    line: Optional[int] = None

    @property
    def width(self) -> int:
        return len(self.bits)


@dataclass
class Instance:
    """A cell in the Yosys netlist: either a user module instance or a Yosys primitive ($and, $dff...)."""

    name: str
    module_type: str
    connections: dict[str, list[Bit]]
    port_directions: dict[str, str] = field(default_factory=dict)
    parameters: dict[str, str] = field(default_factory=dict)
    hidden: bool = False
    file: Optional[str] = None
    line: Optional[int] = None

    @property
    def is_primitive(self) -> bool:
        """Yosys internal cell types start with '$' ($and, $dff, $_BUF_ ...)."""
        return self.module_type.startswith("$")

    @property
    def is_user_instance(self) -> bool:
        return not self.is_primitive


@dataclass
class Module:
    name: str
    ports: list[Port] = field(default_factory=list)
    nets: dict[str, Net] = field(default_factory=dict)
    instances: list[Instance] = field(default_factory=list)
    is_top: bool = False
    blackbox: bool = False
    file: Optional[str] = None
    line: Optional[int] = None

    # ---- lookups ------------------------------------------------------------------------------
    def port(self, name: str) -> Optional[Port]:
        return next((p for p in self.ports if p.name == name), None)

    def instance(self, name: str) -> Optional[Instance]:
        return next((i for i in self.instances if i.name == name), None)

    @property
    def inputs(self) -> list[Port]:
        return [p for p in self.ports if p.direction == "input"]

    @property
    def outputs(self) -> list[Port]:
        return [p for p in self.ports if p.direction == "output"]

    @property
    def inouts(self) -> list[Port]:
        return [p for p in self.ports if p.direction == "inout"]

    @property
    def visible_nets(self) -> list[Net]:
        return [n for n in self.nets.values() if not n.hidden]

    @property
    def internal_nets(self) -> list[Net]:
        """User-declared signals that are not ports (wires and regs)."""
        return [n for n in self.visible_nets if not n.is_port]

    @property
    def user_instances(self) -> list[Instance]:
        return [i for i in self.instances if i.is_user_instance]

    @property
    def primitive_cells(self) -> list[Instance]:
        return [i for i in self.instances if i.is_primitive]

    @property
    def child_module_types(self) -> list[str]:
        seen: list[str] = []
        for i in self.user_instances:
            if i.module_type not in seen:
                seen.append(i.module_type)
        return seen

    def instances_by_type(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for i in self.user_instances:
            counts[i.module_type] = counts.get(i.module_type, 0) + 1
        return counts

    def names_of_bit(self, bit: Bit) -> list[str]:
        """Visible net names that contain this bit (several names alias when connected by assign)."""
        if is_constant_bit(bit):
            return [f"1'b{bit}"]
        return [n.name for n in self.visible_nets if bit in n.bits]

    def describe_bit(self, bit: Bit) -> str:
        """Best human-readable name for a bit: 'sig' or 'sig[3]' or a hidden Yosys name."""
        if is_constant_bit(bit):
            return f"1'b{bit}"
        for net in self.visible_nets:
            if bit in net.bits:
                return net.name if net.width == 1 else f"{net.name}[{net.bits.index(bit)}]"
        for net in self.nets.values():
            if bit in net.bits:
                return net.name if net.width == 1 else f"{net.name}[{net.bits.index(bit)}]"
        return f"<bit {bit}>"


@dataclass
class Design:
    name: str
    modules: dict[str, Module] = field(default_factory=dict)
    top: Optional[str] = None
    source_files: list[str] = field(default_factory=list)
    yosys_version: str = ""
    yosys_warnings: list[str] = field(default_factory=list)
    yosys_check: list[str] = field(default_factory=list, metadata={"doc": "Warnings from the Yosys 'check' pass"})

    def module(self, name: str) -> Optional[Module]:
        return self.modules.get(name)

    @property
    def top_module(self) -> Optional[Module]:
        return self.modules.get(self.top) if self.top else None

    @property
    def defined_modules(self) -> list[Module]:
        return [m for m in self.modules.values() if not m.blackbox]

    @property
    def undefined_module_types(self) -> set[str]:
        """Module types that are instantiated but not defined in the sources (black boxes)."""
        used = {i.module_type for m in self.modules.values() for i in m.user_instances}
        return {t for t in used if t not in self.modules or self.modules[t].blackbox}

    # ---- serialization --------------------------------------------------------------------------
    def to_dict(self) -> dict:
        data = asdict(self)
        for mname, mod in self.modules.items():
            md = data["modules"][mname]
            md["inputs"] = [p.name for p in mod.inputs]
            md["outputs"] = [p.name for p in mod.outputs]
            md["internal_nets"] = [n.name for n in mod.internal_nets]
            md["user_instances"] = [i.name for i in mod.user_instances]
            md["instances_by_type"] = mod.instances_by_type()
        data["undefined_module_types"] = sorted(self.undefined_module_types)
        return data

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)
