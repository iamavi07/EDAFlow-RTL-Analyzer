"""Run Yosys to elaborate Verilog sources and export a JSON netlist.

The Yosys script used is deliberately small::

    read_verilog -sv <files>     parse the RTL
    hierarchy -top <top>         elaborate the hierarchy (or -auto-top to find the top module)
    proc                         turn always-blocks into cells (write_json cannot emit processes)
    insbuf                       turn 'assign' statements into $_BUF_ cells so every driver stays visible
    check                        Yosys's own structural check (kept as a cross-reference)
    write_json <out>             the netlist we analyse

No optimisation passes are run (``opt``, ``clean``, ``flatten`` ...). They would remove unused
wires and merge nets, which is exactly the information the connectivity checker needs.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence, Union

PathLike = Union[str, Path]


class YosysError(RuntimeError):
    """Yosys is missing or failed. ``log`` carries the Yosys output for the user."""

    def __init__(self, message: str, log: str = "", command: Optional[list[str]] = None):
        super().__init__(message)
        self.log = log
        self.command = command or []


@dataclass
class YosysResult:
    netlist: dict
    log: str
    command: list[str]
    warnings: list[str] = field(default_factory=list)
    check_warnings: list[str] = field(default_factory=list)
    version: str = ""


def find_yosys() -> Optional[str]:
    """Path to the yosys binary (honours $YOSYS), or None."""
    env = os.environ.get("YOSYS")
    if env and Path(env).exists():
        return env
    return shutil.which("yosys")


def yosys_version() -> Optional[str]:
    exe = find_yosys()
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-V"], capture_output=True, text=True, timeout=30).stdout.strip()
        return out.splitlines()[0] if out else "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return None


_WARNING_RE = re.compile(r"^(?:Warning|WARNING):\s*(.*)$", re.MULTILINE)
_ERROR_RE = re.compile(r"^ERROR:\s*(.*)$", re.MULTILINE)


def build_script(files: Sequence[PathLike], out_json: PathLike, top: Optional[str] = None,
                 defines: Optional[dict[str, str]] = None, systemverilog: bool = True) -> str:
    defs = " ".join(f"-D{k}={v}" if v != "" else f"-D{k}" for k, v in (defines or {}).items())
    read = " ".join(filter(None, ["read_verilog", "-sv" if systemverilog else "", defs,
                                  *(f'"{Path(f)}"' for f in files)]))
    hier = f"hierarchy -top {top}" if top else "hierarchy -auto-top"
    return "; ".join([read, hier, "proc", "insbuf", "check", f'write_json "{Path(out_json)}"'])


def run_yosys(files: Sequence[PathLike], top: Optional[str] = None, defines: Optional[dict[str, str]] = None,
              timeout: int = 300) -> YosysResult:
    """Elaborate ``files`` with Yosys and return the parsed JSON netlist plus the log."""
    exe = find_yosys()
    if exe is None:
        raise YosysError("Yosys was not found on PATH. Install it (brew install yosys / apt install yosys) "
                         "or set the YOSYS environment variable to the binary.")
    files = [Path(f) for f in files]
    missing = [str(f) for f in files if not f.is_file()]
    if missing:
        raise YosysError(f"Verilog file(s) not found: {', '.join(missing)}")
    if not files:
        raise YosysError("No Verilog files given.")

    with tempfile.TemporaryDirectory(prefix="edaflow_yosys_") as td:
        out_json = Path(td) / "netlist.json"
        script = build_script(files, out_json, top, defines)
        cmd = [exe, "-q", "-l", str(Path(td) / "yosys.log"), "-p", script]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise YosysError(f"Yosys timed out after {timeout}s", command=cmd) from exc
        log_file = Path(td) / "yosys.log"
        log = log_file.read_text(errors="replace") if log_file.exists() else ""
        log = (log + "\n" + proc.stdout + "\n" + proc.stderr).strip()
        if proc.returncode != 0 or not out_json.exists():
            errors = _ERROR_RE.findall(log)
            message = errors[-1] if errors else f"Yosys exited with code {proc.returncode}"
            raise YosysError(f"Yosys failed: {message}", log=log, command=cmd)
        netlist = json.loads(out_json.read_text())

    warnings = [w.strip() for w in _WARNING_RE.findall(log)]
    # 'check' prints its findings as Warning lines too; the ones it owns mention module.\signal paths.
    check_warnings = [w for w in warnings if re.search(r"\b(driver|no driver|used but has no|multiple conflicting|"
                                                       r"undriven|logic loop)", w, re.IGNORECASE)]
    version = str(netlist.get("creator", "")).replace("Yosys ", "").strip()
    return YosysResult(netlist=netlist, log=log, command=cmd, warnings=warnings, check_warnings=check_warnings,
                       version=version)
