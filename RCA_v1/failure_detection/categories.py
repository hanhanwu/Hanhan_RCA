"""Observed discrepancies, independent of suspected root causes."""

from typing import Literal

Category = Literal[
    "planning", "instruction", "retrieval", "memory", "reasoning",
    "tool_selection", "tool_argument", "tool_execution", "tool_result",
    "coordination", "state_management", "verification", "generation", "termination",
]
