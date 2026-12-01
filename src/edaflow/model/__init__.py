"""Module 2 - Design Information Analyzer: structured design objects and statistics."""

from edaflow.model.design import CONST_BITS, Design, Instance, Module, Net, Port, is_constant_bit
from edaflow.model.statistics import DesignStatistics, compute_statistics

__all__ = ["CONST_BITS", "Design", "DesignStatistics", "Instance", "Module", "Net", "Port",
           "compute_statistics", "is_constant_bit"]
