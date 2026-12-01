"""Connectivity Checker.

Four structural checks, run on the *elaborated* Yosys netlist (not on Verilog text):

  A. Unconnected ports   an instance input pin is left open (`.b()`) or omitted
  B. Undriven nets       a signal is read (by a cell input or an output port) but nothing drives it
  C. Multiple drivers    two or more independent sources drive the same signal bit
  D. Unused signals      a declared signal is neither driven nor read

How it works
------------
Every signal bit in a Yosys module has an integer id. For each module we build two maps:

    drivers[bit] = [ (what, where), ... ]   module input ports, cell output pins
    loads[bit]   = [ (what, where), ... ]   module output ports, cell input pins

`assign` statements were turned into $_BUF_ cells by the Yosys `insbuf` pass, so they appear as
ordinary drivers. Always-blocks became $dff / $mux / ... cells by the `proc` pass. The checks
are then simple set operations over these maps.

Severity policy (from the project specification):
  * undriven net        -> error   (a read of a floating value)
  * everything else     -> warning (legitimate in some designs; flagged for review)

Cases deliberately *not* reported:
  * pins of black-box modules (type not defined in the sources): directions are unknown, so a
    signal that is only driven by such a pin is reported as a note, never as undriven
  * nets driven only partially (some bits) are reported once, naming the undriven bits
  * `inout` ports: multiple drivers are expected
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Optional

from edaflow.model.design import Bit, Design, Instance, Module, is_constant_bit

CHECKS: dict[str, dict[str, str]] = {
    "UNCONNECTED_PORT": {
        "title": "Unconnected input port",
        "severity": "warning",
        "description": "An instance input pin is left open or omitted, so the child module reads an undefined value.",
        "suggestion": "Connect the pin to a signal, or tie it to a constant (e.g. .b(1'b0)) to make the intent explicit.",
    },
    "UNDRIVEN_NET": {
        "title": "Potential undriven net",
        "severity": "error",
        "description": "A signal is read but has no driver: no assign, no always-block, no instance output drives it.",
        "suggestion": "Add the missing assignment or instance output, or remove the read if the signal is obsolete.",
    },
    "MULTIPLE_DRIVERS": {
        "title": "Multiple drivers",
        "severity": "warning",
        "description": "Two or more independent sources drive the same signal bit (e.g. two assigns, or an assign and an instance output).",
        "suggestion": "Keep one driver per net. If a tri-state bus is intended, use explicit enable logic.",
    },
    "UNUSED_SIGNAL": {
        "title": "Unused signal",
        "severity": "warning",
        "description": "A signal is declared but is neither driven nor read anywhere in the module.",
        "suggestion": "Remove the declaration if it is not needed; otherwise connect it.",
    },
    # Supporting notes (severity info): not one of the four checks, but useful context.
    "UNDEFINED_MODULE": {
        "title": "Undefined module (black box)",
        "severity": "info",
        "description": "An instance refers to a module that is not defined in the uploaded files; its pins cannot be checked.",
        "suggestion": "Upload the missing source file so the instance can be analysed.",
    },
    "UNCONNECTED_OUTPUT": {
        "title": "Unconnected output pin",
        "severity": "info",
        "description": "An instance output pin is not connected to anything (often intentional).",
        "suggestion": "Leave as-is if the output is unused on purpose; otherwise connect it.",
    },
}

_UNUSED_HIDDEN_NOTE = "Yosys-internal temporaries are ignored"


@dataclass
class Issue:
    """One detected problem. Mirrors the specification: type, object, module, severity, location, explanation."""

    check: str
    severity: str
    title: str
    module: str
    object: str
    object_type: str  # signal | instance_port | instance
    message: str
    suggestion: str = ""
    file: Optional[str] = None
    line: Optional[int] = None
    details: dict = field(default_factory=dict)

    @property
    def location(self) -> str:
        if self.file and self.line:
            return f"{self.file}:{self.line}"
        return self.file or ""

    def label(self) -> str:
        """Compact form used in the reports: 'Module: top · Signal: temp'."""
        kind = {"signal": "Signal", "instance_port": "Port", "instance": "Instance"}[self.object_type]
        if self.object_type == "instance_port":
            inst, pin = self.object.rsplit(".", 1)
            return f"Module: {self.module} · Instance: {inst} · Port: {pin}"
        return f"Module: {self.module} · {kind}: {self.object}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["location"] = self.location
        return d

    def __str__(self) -> str:
        loc = f" ({self.location})" if self.location else ""
        return f"[{self.severity.upper()}] {self.title}: {self.label()}{loc}"


@dataclass
class _Endpoint:
    kind: str  # port | pin
    name: str  # readable label: port name, "inst.pin", "assign y", "always block (q)"
    key: str = ""  # unique identity of the source (cell name + pin), used to count distinct drivers
    line: Optional[int] = None

    def __post_init__(self) -> None:
        if not self.key:
            self.key = self.name


class ConnectivityChecker:
    def __init__(self, design: Design):
        self.design = design
        self.issues: list[Issue] = []

    # ---- public --------------------------------------------------------------------------------
    def run(self) -> list[Issue]:
        self.issues = []
        for mod in self.design.defined_modules:
            self._check_module(mod)
        order = {"error": 0, "warning": 1, "info": 2}
        self.issues.sort(key=lambda i: (order[i.severity], i.module, i.line or 0, i.check, i.object))
        return self.issues

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def infos(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "info"]

    def counts_by_check(self) -> dict[str, int]:
        out = {k: 0 for k in CHECKS}
        for i in self.issues:
            out[i.check] += 1
        return out

    # ---- helpers -------------------------------------------------------------------------------
    def _emit(self, check: str, mod: Module, obj: str, obj_type: str, message: str, line: Optional[int] = None,
              **details) -> None:
        cfg = CHECKS[check]
        self.issues.append(Issue(check=check, severity=cfg["severity"], title=cfg["title"], module=mod.name,
                                 object=obj, object_type=obj_type, message=message, suggestion=cfg["suggestion"],
                                 file=mod.file, line=line, details=details))

    def _pin_direction(self, inst: Instance, pin: str) -> str:
        d = inst.port_directions.get(pin)
        if d:
            return d
        child = self.design.modules.get(inst.module_type)
        if child is not None:
            p = child.port(pin)
            if p is not None:
                return p.direction
        return "unknown"

    def _endpoint_name(self, mod: Module, inst: Instance, pin: str) -> str:
        """Readable endpoint: 'U1.b' for user instances, 'assign <target>' for insbuf buffers,
        'always block (<Q target>)' for flip-flops, otherwise the primitive type."""
        if inst.is_user_instance:
            return f"{inst.name}.{pin}"
        t = inst.module_type
        if t == "$_BUF_" and inst.name.startswith("$auto$insbuf"):
            target = inst.connections.get("Y", [])
            return f"assign {mod.describe_bit(target[0])}" if target else "assign"
        if t.startswith(("$dff", "$adff", "$sdff", "$dffe", "$adffe", "$sdffe", "$dlatch")):
            q = inst.connections.get("Q", [])
            return f"always block ({mod.describe_bit(q[0])})" if q else "always block"
        return f"{t.strip('$_').lower()} logic"

    def _is_blackbox(self, inst: Instance) -> bool:
        child = self.design.modules.get(inst.module_type)
        return inst.is_user_instance and (child is None or child.blackbox)

    # ---- the checks ----------------------------------------------------------------------------
    def _check_module(self, mod: Module) -> None:
        drivers: dict[Bit, list[_Endpoint]] = defaultdict(list)
        loads: dict[Bit, list[_Endpoint]] = defaultdict(list)
        blackbox_bits: set[Bit] = set()

        for port in mod.ports:
            for b in port.bits:
                if is_constant_bit(b):
                    continue
                if port.direction in ("input", "inout"):
                    drivers[b].append(_Endpoint("port", port.name, port.line))
                if port.direction in ("output", "inout"):
                    loads[b].append(_Endpoint("port", port.name, port.line))

        for inst in mod.instances:
            blackbox = self._is_blackbox(inst)
            if blackbox:
                self._emit("UNDEFINED_MODULE", mod, inst.name, "instance",
                           f"Instance '{inst.name}' uses module '{inst.module_type}', which is not defined in the "
                           f"uploaded sources. Its pins are treated as unknown direction.", inst.line,
                           module_type=inst.module_type)
            for pin, bits in inst.connections.items():
                direction = self._pin_direction(inst, pin)
                ep = _Endpoint("pin", self._endpoint_name(mod, inst, pin), f"{inst.name}.{pin}", inst.line)
                for b in bits:
                    if is_constant_bit(b):
                        continue
                    if blackbox or direction == "unknown":
                        blackbox_bits.add(b)
                        loads[b].append(ep)  # counts as "used"; never as a confirmed driver
                    elif direction == "output":
                        drivers[b].append(ep)
                    elif direction == "input":
                        loads[b].append(ep)
                    else:  # inout
                        drivers[b].append(ep)
                        loads[b].append(ep)
            if inst.is_user_instance and not blackbox:
                self._check_instance_pins(mod, inst)

        self._check_nets(mod, drivers, loads, blackbox_bits)

    # A. Unconnected ports ------------------------------------------------------------------------
    def _check_instance_pins(self, mod: Module, inst: Instance) -> None:
        child = self.design.modules.get(inst.module_type)
        expected = [p.name for p in child.ports] if child else list(inst.port_directions)
        for pin in expected:
            direction = self._pin_direction(inst, pin)
            bits = inst.connections.get(pin)
            if bits is None:
                how = "is not connected (omitted from the instantiation)"
            elif len(bits) == 0:
                how = "is explicitly left open (.{}())".format(pin)
            else:
                continue
            if direction == "input":
                self._emit("UNCONNECTED_PORT", mod, f"{inst.name}.{pin}", "instance_port",
                           f"Input port '{pin}' of instance '{inst.name}' ({inst.module_type}) {how}.", inst.line,
                           module_type=inst.module_type, pin=pin)
            elif direction == "output":
                self._emit("UNCONNECTED_OUTPUT", mod, f"{inst.name}.{pin}", "instance_port",
                           f"Output port '{pin}' of instance '{inst.name}' ({inst.module_type}) {how}.", inst.line,
                           module_type=inst.module_type, pin=pin)

    # B, C, D -----------------------------------------------------------------------------------------
    def _check_nets(self, mod: Module, drivers, loads, blackbox_bits: set[Bit]) -> None:
        for net in mod.visible_nets:
            if net.hidden:
                continue
            real_bits = [b for b in net.bits if not is_constant_bit(b)]
            if not real_bits:
                continue
            # Per-net views: ignore the net's own port endpoint when deciding "driven from inside".
            has_driver = [bool(drivers.get(b)) for b in real_bits]
            has_load = [bool(loads.get(b)) for b in real_bits]
            touched_by_blackbox = any(b in blackbox_bits for b in real_bits)

            # D. Unused: nothing drives it, nothing reads it (ports are always "used" by their boundary).
            if not any(has_driver) and not any(has_load):
                self._emit("UNUSED_SIGNAL", mod, net.name, "signal",
                           f"Signal '{net.name}' is declared but never driven or read.", net.line, width=net.width)
                continue

            # B. Undriven: read somewhere, but no driver on some bit.
            undriven_bits = [i for i, (d, l) in enumerate(zip(has_driver, has_load)) if l and not d]
            if undriven_bits:
                if touched_by_blackbox:
                    continue  # may be driven by the black box: already reported as UNDEFINED_MODULE
                readers = sorted({ep.name for i in undriven_bits for ep in loads[real_bits[i]]})
                bits_txt = "" if len(undriven_bits) == net.width else f" (bits {_fmt_bits(undriven_bits)})"
                self._emit("UNDRIVEN_NET", mod, net.name, "signal",
                           f"Signal '{net.name}'{bits_txt} is read by {', '.join(readers)} but has no driver.",
                           net.line, readers=readers, undriven_bits=undriven_bits)

            # C. Multiple drivers: more than one distinct source on the same bit.
            if net.is_port and net.direction == "inout":
                continue
            multi: dict[int, dict[str, str]] = {}
            for i, b in enumerate(real_bits):
                srcs = {ep.key: ep.name for ep in drivers.get(b, [])}
                if len(srcs) > 1:
                    multi[i] = srcs
            if multi:
                # Report once per net with the union of distinct sources.
                all_srcs: dict[str, str] = {}
                for srcs in multi.values():
                    all_srcs.update(srcs)
                labels = sorted(all_srcs.values())
                bits_txt = "" if len(multi) == net.width else f" on bits {_fmt_bits(sorted(multi))}"
                self._emit("MULTIPLE_DRIVERS", mod, net.name, "signal",
                           f"Signal '{net.name}' is driven by {len(all_srcs)} sources{bits_txt}: "
                           f"{', '.join(_describe_sources(labels))}.", net.line, sources=sorted(all_srcs))

    # ------------------------------------------------------------------------------------------------


def _describe_sources(labels: list[str]) -> list[str]:
    """Collapse repeated labels: ['assign y', 'assign y'] -> ['2 assign statements to y']."""
    counts: dict[str, int] = {}
    for l in labels:
        counts[l] = counts.get(l, 0) + 1
    out = []
    for label, n in counts.items():
        if n == 1:
            out.append(label)
        elif label.startswith("assign "):
            out.append(f"{n} assign statements to {label[7:]}")
        else:
            out.append(f"{n}x {label}")
    return out


def _fmt_bits(idx: list[int]) -> str:
    if not idx:
        return ""
    runs, start, prev = [], idx[0], idx[0]
    for i in idx[1:]:
        if i == prev + 1:
            prev = i
            continue
        runs.append(f"[{prev}:{start}]" if prev != start else f"[{start}]")
        start = prev = i
    runs.append(f"[{prev}:{start}]" if prev != start else f"[{start}]")
    return ", ".join(runs)


def check_design(design: Design) -> list[Issue]:
    return ConnectivityChecker(design).run()
