"""Convert a Yosys JSON netlist into the EDAFlow design model.

Yosys JSON layout (``write_json``)::

    {"creator": "Yosys 0.x",
     "modules": {
        "<module>": {
           "attributes": {"top": "...1", "src": "file.v:3.1-15.10"},
           "ports":    {"<port>": {"direction": "input", "bits": [2, 3]}},
           "cells":    {"<inst>": {"type": "<module or $prim>", "port_directions": {...},
                                   "connections": {"<pin>": [bits]}, "parameters": {...},
                                   "attributes": {"src": "..."}, "hide_name": 0}},
           "netnames": {"<net>": {"bits": [..], "hide_name": 0, "attributes": {"src": "..."}}}}}}

Bits are integers; constants are the strings "0", "1", "x", "z".
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Sequence, Union

from edaflow.model.design import Design, Instance, Module, Net, Port, parse_src
from edaflow.reader.yosys_runner import YosysResult, run_yosys

PathLike = Union[str, Path]

_TOP_FLAG = {"00000000000000000000000000000001", "1", 1}


def _module_from_json(name: str, data: dict) -> Module:
    attrs = data.get("attributes", {})
    file, line = parse_src(attrs.get("src"))
    mod = Module(name=name, is_top=attrs.get("top") in _TOP_FLAG,
                 blackbox=attrs.get("blackbox") in _TOP_FLAG or attrs.get("whitebox") in _TOP_FLAG,
                 file=file, line=line)

    for pname, pdata in data.get("ports", {}).items():
        mod.ports.append(Port(name=pname, direction=pdata.get("direction", "input"), bits=list(pdata.get("bits", []))))

    for nname, ndata in data.get("netnames", {}).items():
        nfile, nline = parse_src(ndata.get("attributes", {}).get("src"))
        port = mod.port(nname)
        net = Net(name=nname, bits=list(ndata.get("bits", [])), hidden=bool(ndata.get("hide_name", 0)),
                  is_port=port is not None, direction=port.direction if port else None, file=nfile, line=nline)
        mod.nets[nname] = net
        if port is not None:
            port.file, port.line = nfile, nline

    for cname, cdata in data.get("cells", {}).items():
        cfile, cline = parse_src(cdata.get("attributes", {}).get("src"))
        params = {k: (str(v) if not isinstance(v, str) else v) for k, v in cdata.get("parameters", {}).items()}
        mod.instances.append(Instance(
            name=cname, module_type=cdata.get("type", "?"),
            connections={pin: list(bits) for pin, bits in cdata.get("connections", {}).items()},
            port_directions=dict(cdata.get("port_directions", {})), parameters=params,
            hidden=bool(cdata.get("hide_name", 0)), file=cfile, line=cline))
    return mod


def load_design_from_json(netlist: dict, name: str = "design", source_files: Sequence[PathLike] = ()) -> Design:
    design = Design(name=name, source_files=[str(f) for f in source_files],
                    yosys_version=str(netlist.get("creator", "")))
    for mname, mdata in netlist.get("modules", {}).items():
        design.modules[mname] = _module_from_json(mname, mdata)

    # Resolve pin directions of user instances from the child module definition when Yosys did
    # not emit them (it omits port_directions for cells whose type is not defined).
    for mod in design.modules.values():
        for inst in mod.user_instances:
            child = design.modules.get(inst.module_type)
            if child is not None and not inst.port_directions:
                inst.port_directions = {p.name: p.direction for p in child.ports}

    tops = [m.name for m in design.modules.values() if m.is_top]
    if tops:
        design.top = tops[0]
    else:
        used = {i.module_type for m in design.modules.values() for i in m.user_instances}
        roots = [m.name for m in design.defined_modules if m.name not in used]
        design.top = roots[0] if len(roots) == 1 else (roots[0] if roots else next(iter(design.modules), None))
        if design.top:
            design.modules[design.top].is_top = True
    return design


def read_design(files: Sequence[PathLike], top: Optional[str] = None, name: Optional[str] = None,
                defines: Optional[dict[str, str]] = None) -> tuple[Design, YosysResult]:
    """Run Yosys on ``files`` and build the Design. Returns (design, yosys_result)."""
    result = run_yosys(files, top=top, defines=defines)
    files = [Path(f) for f in files]
    design = load_design_from_json(result.netlist, name=name or files[0].stem, source_files=files)
    design.yosys_warnings = result.warnings
    design.yosys_check = result.check_warnings
    design.yosys_version = result.version or design.yosys_version
    return design, result


def read_design_from_json_file(path: PathLike, name: Optional[str] = None) -> Design:
    """Load a netlist JSON that was produced earlier (``yosys ... write_json``)."""
    p = Path(path)
    return load_design_from_json(json.loads(p.read_text()), name=name or p.stem, source_files=[p])
