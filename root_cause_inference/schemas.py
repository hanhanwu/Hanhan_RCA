"""Trace records use the same turn-local references as Layer 2."""
from typing import Literal

from failure_detection.schemas import Contract, EdgeReference, Expectation, Judgment, NodeReference, Text


class Divergence(Contract):
    finding_id: Text
    checked_at: Text
    first_observed: NodeReference
    judgment: Judgment
    explanation: Text


class Checkpoint(Contract):
    node_id: Text
    action: Literal["accepted", "rejected", "unknown"]
    judgment: Judgment
    review_status: Literal["missed", "caught", "passed_local_check", "unassessed"]
    upstream_findings: list[Text]


class SymptomTrace(Contract):
    kind: Literal["incorrect_reply", "unverified_reply", "failure", "evidence_gap"]
    node_id: Text | None
    finding_id: Text | None
    explanation: Text
    upstream_nodes: list[Text]
    backward_paths: dict[Text, list[Text]]
    first_divergences: list[Text]
    gaps: list[Text]


class TraceResult(Contract):
    outcome: Text
    expectations: list[Expectation]
    traces: list[SymptomTrace]
    divergences: list[Divergence]
    first_divergences: list[Text]
    evidence_gaps: list[Judgment]
    checkpoints: list[Checkpoint]
    recovery_nodes: list[Text]
    nodes: list[dict]
    edges: list[EdgeReference]
    limitations: list[Text]
