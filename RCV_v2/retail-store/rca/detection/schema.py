from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["pass", "fail", "unverifiable", "not_applicable"]
    reason: str = Field(min_length=1)
    evidence: list[str]


class Check(Finding):
    check: str


class Judgment(Finding):
    status: Literal["pass", "fail", "unverifiable", "not_applicable", "no_need"]
    criterion: Literal["intent_understanding", "intermediate_errors", "response_correctness",
                       "policy_compliance", "recovery"]


class Turn(BaseModel):
    turn_id: int
    judgments: list[Judgment]


class Verdicts(BaseModel):
    turns: list[Turn]
