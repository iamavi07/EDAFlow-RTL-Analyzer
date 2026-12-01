"""Design hierarchy and connectivity graphs.

* ``hierarchy_graph``  : NetworkX DiGraph of the instance tree under the top module
* ``hierarchy_dot``    : Graphviz DOT for the same tree (rendered in the dashboard / HTML report)
* ``hierarchy_text``   : ASCII tree, e.g.

        riscv_top
        ├── u_pc : pc_reg
        ├── u_alu : alu
        └── u_regfile : regfile

* ``connectivity_graph`` / ``connectivity_dot`` : instances and signals of one module with
  driver -> signal -> load edges.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import networkx as nx

from edaflow.model.design import Design, Module, is_constant_bit


@dataclass
class HierarchyNode:
    instance: str
    module: str
    path: str
    depth: int
    defined: bool = True
    children: list["HierarchyNode"] = field(default_factory=list)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


def build_hierarchy_tree(design: Design, top: Optional[str] = None, max_depth: int = 32) -> Optional[HierarchyNode]:
    top = top or design.top
    if not top or top not in design.modules:
        return None

    def rec(inst: str, mod: str, path: str, depth: int, stack: frozenset[str]) -> HierarchyNode:
        m = design.modules.get(mod)
        node = HierarchyNode(inst, mod, path, depth, defined=m is not None and not m.blackbox)
        if m is None or m.blackbox or depth >= max_depth or mod in stack:
            return node
        for child in m.user_instances:
            node.children.append(rec(child.name, child.module_type, f"{path}/{child.name}", depth + 1, stack | {mod}))
        return node

    return rec(top, top, top, 0, frozenset())


def hierarchy_graph(design: Design, top: Optional[str] = None) -> nx.DiGraph:
    g = nx.DiGraph()
    tree = build_hierarchy_tree(design, top)
    if tree is None:
        return g
    for n in tree.walk():
        g.add_node(n.path, instance=n.instance, module=n.module, depth=n.depth, defined=n.defined)
        for c in n.children:
            g.add_edge(n.path, c.path)
    return g


def hierarchy_text(design: Design, top: Optional[str] = None) -> str:
    tree = build_hierarchy_tree(design, top)
    if tree is None:
        return "(no top module)"
    lines: list[str] = [tree.module]

    def rec(node: HierarchyNode, prefix: str) -> None:
        for i, c in enumerate(node.children):
            last = i == len(node.children) - 1
            label = f"{c.instance} : {c.module}" + ("  [undefined]" if not c.defined else "")
            lines.append(f"{prefix}{'└── ' if last else '├── '}{label}")
            rec(c, prefix + ("    " if last else "│   "))

    rec(tree, "")
    return "\n".join(lines)


def hierarchy_dot(design: Design, top: Optional[str] = None, rankdir: str = "TB") -> str:
    g = hierarchy_graph(design, top)
    out = [f'digraph hierarchy {{ rankdir={rankdir}; node [shape=box, style="rounded,filled", fontname="Helvetica", '
           'fontsize=11]; edge [color="#64748b"];']
    for n, a in g.nodes(data=True):
        if a["depth"] == 0:
            label, fill = a["module"], "#bfdbfe"
        else:
            label = f"{a['instance']}\\n({a['module']})"
            fill = "#fee2e2" if not a["defined"] else "#f1f5f9"
        out.append(f'  "{n}" [label="{label}", fillcolor="{fill}"];')
    for u, v in g.edges():
        out.append(f'  "{u}" -> "{v}";')
    out.append("}")
    return "\n".join(out)


def module_usage(design: Design) -> list[dict]:
    """How many times each module appears directly and in the flattened tree under top."""
    tree = build_hierarchy_tree(design)
    flat: dict[str, int] = {}
    if tree:
        for n in tree.walk():
            flat[n.module] = flat.get(n.module, 0) + 1
    names = sorted(set(design.modules) | design.undefined_module_types)
    return [{
        "module": name,
        "defined": name in design.modules and not design.modules[name].blackbox,
        "direct_instances": sum(1 for m in design.modules.values() for i in m.user_instances if i.module_type == name),
        "flattened_count": flat.get(name, 0),
        "children": ", ".join(design.modules[name].child_module_types) if name in design.modules else "",
    } for name in names]


# ---- connectivity graph of one module ----------------------------------------------------------------
def connectivity_graph(mod: Module, include_primitives: bool = False) -> nx.DiGraph:
    """Nodes: ports, user instances, named signals. Edges: driver -> signal -> load.

    Yosys primitive cells (from assigns / always blocks) are folded into 'logic' nodes unless
    ``include_primitives`` is set, which keeps the picture readable.
    """
    g = nx.DiGraph()
    bit_to_sig: dict = {}
    for net in mod.visible_nets:
        node = f"sig:{net.name}"
        kind = "port" if net.is_port else "signal"
        g.add_node(node, kind=kind, label=net.name if net.width == 1 else f"{net.name}[{net.width - 1}:0]",
                   direction=net.direction or "")
        for b in net.bits:
            if not is_constant_bit(b):
                bit_to_sig.setdefault(b, node)

    def sig_of(bit):
        return None if is_constant_bit(bit) else bit_to_sig.get(bit)

    for inst in mod.instances:
        if inst.is_primitive and not include_primitives:
            node = "logic"
            if node not in g:
                g.add_node(node, kind="logic", label="assign / always\nlogic")
        else:
            node = f"inst:{inst.name}"
            g.add_node(node, kind="instance", label=f"{inst.name}\n{inst.module_type}")
        for pin, bits in inst.connections.items():
            direction = inst.port_directions.get(pin, "unknown")
            for b in bits:
                s = sig_of(b)
                if s is None:
                    continue
                if direction == "output":
                    g.add_edge(node, s, pin=pin)
                elif direction == "input":
                    g.add_edge(s, node, pin=pin)
                else:
                    g.add_edge(s, node, pin=pin, style="dashed")
    return g


def connectivity_dot(mod: Module, highlight: Optional[set[str]] = None, rankdir: str = "LR",
                     include_primitives: bool = False) -> str:
    g = connectivity_graph(mod, include_primitives)
    highlight = highlight or set()
    out = [f'digraph "{mod.name}" {{ rankdir={rankdir}; fontname="Helvetica"; node [fontname="Helvetica", fontsize=10, '
           'style=filled]; edge [fontsize=8, fontname="Helvetica", color="#64748b"];']
    shapes = {"port": "cds", "instance": "box", "signal": "ellipse", "logic": "diamond"}
    fills = {"port": "#dbeafe", "instance": "#fef3c7", "signal": "#f8fafc", "logic": "#dcfce7"}
    for n, a in g.nodes(data=True):
        kind = a["kind"]
        name = n.split(":", 1)[-1]
        extra = ', color="#dc2626", penwidth=2.5' if name in highlight else ""
        out.append(f'  "{n}" [label="{a["label"]}", shape={shapes[kind]}, fillcolor="{fills[kind]}"{extra}];')
    for u, v, a in g.edges(data=True):
        attrs = []
        if a.get("pin") and not (u == "logic" or v == "logic"):
            attrs.append(f'label="{a["pin"]}"')
        if a.get("style"):
            attrs.append(f'style={a["style"]}')
        out.append(f'  "{u}" -> "{v}"' + (f' [{", ".join(attrs)}]' if attrs else "") + ";")
    out.append("}")
    return "\n".join(out)
