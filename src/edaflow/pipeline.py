"""End-to-end analysis: Verilog files in, AnalysisResult out. Shared by CLI, dashboard and reports."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence, Union

from edaflow.checker import ConnectivityChecker, Issue
from edaflow.model import Design, DesignStatistics, compute_statistics
from edaflow.reader import YosysResult, read_design
from edaflow.visualization import hierarchy_text

PathLike = Union[str, Path]


@dataclass
class AnalysisResult:
    design: Design
    statistics: DesignStatistics
    issues: list[Issue]
    hierarchy_text: str
    yosys: Optional[YosysResult] = None
    counts_by_check: dict[str, int] = field(default_factory=dict)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def infos(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "info"]

    @property
    def status(self) -> str:
        if self.errors:
            return "Analysis complete - structural errors found"
        if self.warnings:
            return "Analysis complete - warnings found"
        return "Analysis complete - no issues found"

    def to_dict(self) -> dict:
        return {
            "design": self.design.to_dict(),
            "statistics": self.statistics.to_dict(),
            "hierarchy": self.hierarchy_text,
            "issues": [i.to_dict() for i in self.issues],
            "summary": {"errors": len(self.errors), "warnings": len(self.warnings), "infos": len(self.infos),
                        "by_check": self.counts_by_check, "status": self.status},
            "yosys": {"version": self.design.yosys_version, "check_warnings": self.design.yosys_check,
                      "command": self.yosys.command if self.yosys else []},
        }


def run_analysis(files: Sequence[PathLike], top: Optional[str] = None, name: Optional[str] = None,
                 defines: Optional[dict[str, str]] = None) -> AnalysisResult:
    """Steps 1-5 of the workflow: Yosys -> extraction -> connectivity checks -> statistics -> hierarchy."""
    design, yosys = read_design(files, top=top, name=name, defines=defines)
    checker = ConnectivityChecker(design)
    issues = checker.run()
    return AnalysisResult(design=design, statistics=compute_statistics(design), issues=issues,
                          hierarchy_text=hierarchy_text(design), yosys=yosys,
                          counts_by_check=checker.counts_by_check())
