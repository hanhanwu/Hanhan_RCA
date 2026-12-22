"""Trace records use the same turn-local references as Layer 2."""
from typing import Literal

from pydantic import Field, model_validator

from failure_detection.schemas import (
    Contract, EdgeReference, EvidenceReference, Expectation, ExpectationSet,
    Judgment, NodeReference, Text,
)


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


class Hypothesis(Contract):
    hypothesis_id: Text
    finding_ids: list[Text] = Field(min_length=1)
    component: Text
    hypothesis: Text
    explanation: Text
    supporting_evidence: list[EvidenceReference]
    contradictory_evidence: list[EvidenceReference]
    missing_information: list[Text]

    @model_validator(mode="after")
    def check_links(self):
        if len(set(self.finding_ids)) != len(self.finding_ids):
            raise ValueError("Duplicate finding link")
        if not self.supporting_evidence and not self.contradictory_evidence:
            raise ValueError("Every alternative needs observed evidence for or against it")
        return self


class Alternatives(Contract):
    hypotheses: list[Hypothesis] = Field(min_length=2)

    def validate_for(self, case, finding_ids):
        ids, claims = set(), set()
        counts = dict.fromkeys(finding_ids, 0)
        refs = []
        for item in self.hypotheses:
            claim = " ".join(item.hypothesis.casefold().split())
            if item.hypothesis_id in ids or claim in claims:
                raise ValueError("Duplicate hypothesis ID or claim")
            ids.add(item.hypothesis_id)
            claims.add(claim)
            for key in item.finding_ids:
                if key not in counts:
                    raise ValueError(f"Unknown finding {key}")
                counts[key] += 1
            refs.extend(item.supporting_evidence)
            refs.extend(item.contradictory_evidence)
        if any(n < 2 for n in counts.values()):
            raise ValueError("Each finding needs competing hypotheses")
        CitationSet(expectations=[], references=refs).validate_evidence(case)


class CitationSet(ExpectationSet):
    """Use the shared graph and catalog resolver for both evidence directions."""

    references: list[EvidenceReference]

    def citations(self):
        yield from self.references


class RankingEvidence(NodeReference):
    direction: Literal["supports", "against", "context"]
    observation: Text


class Assessment(Contract):
    hypothesis_id: Text
    rank: int | None = Field(ge=1, strict=True)
    decision: Literal["retained", "unresolved", "rejected"]
    confidence: Literal["high", "medium", "low"]
    evidence: list[RankingEvidence] = Field(min_length=1)
    reasons: list[Text] = Field(min_length=1)
    gap: Text
    next_test: Text
    prediction: Text


class Assessments(Contract):
    assessments: list[Assessment]
