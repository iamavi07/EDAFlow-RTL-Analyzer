"""Module 1 - RTL Design Reader: run Yosys on Verilog files and load the JSON netlist."""

from edaflow.reader.netlist_reader import load_design_from_json, read_design
from edaflow.reader.yosys_runner import YosysError, YosysResult, find_yosys, run_yosys, yosys_version

__all__ = ["YosysError", "YosysResult", "find_yosys", "load_design_from_json", "read_design", "run_yosys",
           "yosys_version"]
