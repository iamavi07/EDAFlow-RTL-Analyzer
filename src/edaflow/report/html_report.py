"""HTML report rendered with Jinja2 from report/templates/report.html."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from jinja2 import Environment, FileSystemLoader, select_autoescape

from edaflow import __version__
from edaflow.pipeline import AnalysisResult
from edaflow.visualization import hierarchy_dot, module_usage

_TEMPLATES = Path(__file__).parent / "templates"


def _hierarchy_svg(result: AnalysisResult) -> Optional[str]:
    """Inline SVG of the hierarchy, or None when the Graphviz binary is not installed."""
    try:
        import graphviz

        svg = graphviz.Source(hierarchy_dot(result.design)).pipe(format="svg").decode("utf-8")
        idx = svg.find("<svg")
        return svg[idx:] if idx >= 0 else None
    except Exception:  # noqa: BLE001 - graphviz 'dot' missing or failed; report still renders
        return None


def render_html(result: AnalysisResult, include_graph: bool = True) -> str:
    env = Environment(loader=FileSystemLoader(str(_TEMPLATES)), autoescape=select_autoescape(["html"]))
    tpl = env.get_template("report.html")
    return tpl.render(
        r=result, design=result.design, stats=result.statistics, issues=result.issues,
        summary_rows=result.statistics.summary_rows(), usage=module_usage(result.design),
        hierarchy_svg=_hierarchy_svg(result) if include_graph else None,
        generated=datetime.now().strftime("%Y-%m-%d %H:%M"), version=__version__,
    )


def write_html_report(result: AnalysisResult, path: Union[str, Path]) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(result), encoding="utf-8")
    return out
