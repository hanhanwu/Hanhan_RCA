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


@dataclass
class Execution:
    execution_id: str
    turns: list[TurnRecord]
