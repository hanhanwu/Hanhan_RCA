"""Step 1 evidence. A scenario may span several sessions."""
from dataclasses import dataclass


@dataclass
class TurnRecord:
    turn_id: int
    task: str
    expected_outcome: str
    session_id: str
    trace_id: str
    raw_trace: str
    timeline: list[dict]
    final_response: list[str]
    actual_outcome: dict
    operations: list[dict]
    rule_lifecycle: dict
    runtime_decisions: list[dict]
    resource_usage: dict
    execution_summary: dict


@dataclass
class Execution:
    execution_id: str
    turns: list[TurnRecord]
