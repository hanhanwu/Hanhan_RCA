"""Per-turn contracts. Resolve citations against the same blinded case before scoring."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from .categories import Category

Text = Annotated[str, Field(min_length=1, pattern=r"\S")]
Path = Annotated[str, Field(pattern=r"^[a-zA-Z_]\w*(\[\d+\])*(\.[a-zA-Z_]\w*(\[\d+\])*)*$")]


def check_metadata(value):
    """Guard open JSON fields as well as the structured contract."""
    if isinstance(value, dict):
        forbidden = {"scenario", "scenario_name", "expected_origin", "expected_diagnosis",
                     "expected_faults", "injection", "injection_metadata", "injected_fault",
                     "scenario_id", "raw_trace", "trace_id"}
        if forbidden.intersection(value):
            raise ValueError("Private benchmark metadata")
        for item in value.values():
            check_metadata(item)
    elif isinstance(value, list):
        for item in value:
            check_metadata(item)


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class NodeReference(Contract):
    source_type: Literal["execution_node"] = "execution_node"
    node_id: Text
    field_path: Path | None = None


class EdgeReference(Contract):
    source_type: Literal["execution_edge"] = "execution_edge"
    from_id: Text
    to_id: Text
    kind: Text


class ExternalReference(Contract):
    source_type: Literal["external_reference"] = "external_reference"
    reference_key: Text
    version: Text
    snapshot: Text
    field_path: Path | None = None


EvidenceReference = Annotated[
    NodeReference | EdgeReference | ExternalReference, Field(discriminator="source_type")
]


class Expectation(Contract):
    expectation_id: Text
    subject: Text
    description: Text
    expected_value: JsonValue = None
    source_type: Literal["user_intent", "instruction", "business_rule", "tool_contract",
                         "state_transition", "authoritative_reference"]
    justification: Text | None = None
    confidence: Literal["high", "medium", "low"] | None = None
    contradictory_evidence: list[EvidenceReference] = Field(default_factory=list)
    evidence_refs: list[EvidenceReference] = Field(default_factory=list)
    status: Literal["established", "conflicting", "unavailable"]
    missing_information: list[Text] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_source(self):
        check_metadata(self.expected_value)
        if self.status == "established" and not self.evidence_refs:
            raise ValueError("An established expectation requires evidence")
        if self.status != "established" and self.expected_value is not None:
            raise ValueError("Cannot select a value for an unresolved expectation")
        return self


class Finding(Contract):
    finding_id: Text
    judgment_id: Text | None = None
    category: Category
    expectation_id: Text
    description: Text
    expected_value: JsonValue = None
    observed_value: JsonValue = None
    supporting_evidence: list[EvidenceReference] = Field(default_factory=list)
    contradictory_evidence: list[EvidenceReference] = Field(default_factory=list)
    missing_information: list[Text] = Field(default_factory=list)
    impact: Literal["intermediate", "user_visible", "unknown"]
    confidence: Literal["high", "medium", "low"]
    status: Literal["detected", "unresolved"]

    @model_validator(mode="after")
    def check_support(self):
        check_metadata(self.expected_value)
        check_metadata(self.observed_value)
        if self.status == "detected" and not self.supporting_evidence:
            raise ValueError("A detected discrepancy requires supporting evidence")
        return self


class TaskAssessment(Contract):
    answer_correct: Annotated[bool, Field(strict=True)] | None
    outcome: Literal["successful", "recovered", "degraded", "failed", "unresolved"]
    finding_ids: list[Text] = Field(default_factory=list)
    recovery_evidence: list[EvidenceReference] = Field(default_factory=list)
    summary: Text
    missing_information: list[Text] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_outcome(self):
        if self.outcome in ("successful", "recovered") and self.answer_correct is False:
            raise ValueError("An incorrect reply cannot establish success or recovery")
        if self.outcome == "recovered" and not self.recovery_evidence:
            raise ValueError("Recovery requires evidence of correction")
        return self


class ExpectationSet(Contract):
    expectations: list[Expectation]

    @model_validator(mode="after")
    def unique_ids(self):
        if len({item.expectation_id for item in self.expectations}) != len(self.expectations):
            raise ValueError("Duplicate expectation or finding ID")
        return self

    def citations(self):
        for expectation in self.expectations:
            yield from expectation.evidence_refs
            yield from expectation.contradictory_evidence

    def validate_evidence(self, case: dict) -> None:
        """Missing records are allowed. Only claimed links must resolve."""
        check_metadata(case)
        graph = case.get("graph") or {}
        reference = case.get("reference") or {}
        records = reference.get("references") or []
        for expectation in self.expectations:
            if expectation.source_type == "authoritative_reference" and expectation.status == "established":
                if reference.get("status") != "available" or not any(
                    isinstance(ref, ExternalReference) for ref in expectation.evidence_refs
                ):
                    raise ValueError("Established catalog expectations require an available snapshot")
        nodes = {node["id"]: node for node in graph.get("nodes", [])}
        if len(nodes) != len(graph.get("nodes", [])):
            raise ValueError("Ambiguous node IDs")
        for ref in self.citations():
            if isinstance(ref, EdgeReference):
                edge = {"from": ref.from_id, "to": ref.to_id, "kind": ref.kind}
                if (ref.from_id not in nodes or ref.to_id not in nodes
                        or edge not in graph.get("edges", [])):
                    raise ValueError(f"Unknown edge {edge}")
                continue
            if isinstance(ref, NodeReference):
                if ref.node_id not in nodes:
                    raise ValueError(f"Unknown node {ref.node_id}")
                record = nodes[ref.node_id]
            else:
                matches = [r for r in records if r.get("key") == ref.reference_key
                           and r.get("version") == ref.version and r.get("snapshot") == ref.snapshot]
                if len(matches) != 1:
                    raise ValueError(f"Missing or ambiguous reference {ref.reference_key}")
                record = matches[0]
            if ref.field_path:
                try:
                    for key, index in re.findall(r"([a-zA-Z_]\w*)|\[(\d+)\]", ref.field_path):
                        if index and not isinstance(record, list):
                            raise TypeError
                        record = record[int(index) if index else key]
                except (KeyError, IndexError, TypeError) as exc:
                    raise ValueError(f"Unknown field {ref.field_path}") from exc


class ExplainedExpectations(ExpectationSet):
    """Require explanations on new runs while keeping historical rows readable."""

    @model_validator(mode="after")
    def explained(self):
        if not self.expectations:
            raise ValueError("Empty extraction")
        for item in self.expectations:
            if not item.justification or not item.confidence:
                raise ValueError("Missing expectation explanation")
            if item.status != "established" and not item.missing_information:
                raise ValueError("Unresolved expectation needs a gap")
        return self


class Judgment(Contract):
    judgment_id: Text
    expectation_id: Text
    category: Category
    comparison_basis: Text
    expected_value: JsonValue
    observed_value: JsonValue
    decision: Literal["PASS", "FAIL", "SKIP", "GAP"]
    justification: Text
    confidence: Literal["high", "medium", "low"]
    impact: Literal["intermediate", "user_visible", "unknown"] = "unknown"
    supporting_evidence: list[EvidenceReference] = Field(min_length=1)
    contradictory_evidence: list[EvidenceReference] = Field(default_factory=list)
    missing_information: list[Text] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_decision(self):
        check_metadata(self.expected_value)
        check_metadata(self.observed_value)
        if self.decision == "GAP" and not self.missing_information:
            raise ValueError("GAP requires missing information")
        return self

    def finding(self, expectation):
        """Project the model's decision without reassessing it."""
        if self.decision in ("PASS", "SKIP"):
            return None
        return Finding(
            finding_id=f"finding-{self.judgment_id}", judgment_id=self.judgment_id,
            expectation_id=self.expectation_id, category=self.category,
            status="detected" if self.decision == "FAIL" else "unresolved",
            description=self.justification, expected_value=expectation.expected_value,
            observed_value=self.observed_value, confidence=self.confidence, impact=self.impact,
            supporting_evidence=self.supporting_evidence,
            contradictory_evidence=self.contradictory_evidence,
            missing_information=self.missing_information,
        )


class JudgmentResponse(Contract):
    judgments: list[Judgment] = Field(min_length=1)

    def project(self, expectations):
        by_id = {e.expectation_id: e for e in expectations}
        findings = []
        for item in self.judgments:
            if item.expectation_id not in by_id:
                raise ValueError("Unknown expectation ID")
            finding = item.finding(by_id[item.expectation_id])
            if finding:
                findings.append(finding)
        return findings


class FindingSet(ExpectationSet):
    """Step 3 links observed discrepancies to the supplied expectations."""

    findings: list[Finding]
    judgments: list[Judgment] | None = None

    @model_validator(mode="after")
    def check_links(self):
        expectations = {e.expectation_id: e for e in self.expectations}
        if self.judgments is not None:
            response = JudgmentResponse(judgments=self.judgments)
            if len({j.judgment_id for j in self.judgments}) != len(self.judgments):
                raise ValueError("Duplicate judgment ID")
            if response.project(self.expectations) != self.findings:
                raise ValueError("Findings disagree with judgments")
        elif any(f.judgment_id for f in self.findings):
            raise ValueError("Missing linked judgments")
        ids = {f.finding_id for f in self.findings}
        if len(ids) != len(self.findings):
            raise ValueError("Duplicate expectation or finding ID")
        for finding in self.findings:
            expectation = expectations.get(finding.expectation_id)
            if expectation is None:
                raise ValueError("Unknown expectation ID")
            if finding.status == "detected" and expectation.status != "established":
                raise ValueError("Detection requires an established expectation")
            if finding.expected_value is not None and finding.expected_value != expectation.expected_value:
                raise ValueError("Finding disagrees with its expectation")
        return self

    def citations(self):
        yield from super().citations()
        for judgment in self.judgments or []:
            yield from judgment.supporting_evidence
            yield from judgment.contradictory_evidence
        for finding in self.findings:
            yield from finding.supporting_evidence
            yield from finding.contradictory_evidence


class DetectionResult(FindingSet):
    """One complete assessment with local identifiers scoped to a single execution."""

    assessment: TaskAssessment

    @model_validator(mode="after")
    def check_assessment(self):
        ids = {f.finding_id for f in self.findings}
        linked = self.assessment.finding_ids
        if ids != set(linked) or len(ids) != len(linked):
            raise ValueError("Assessment must link every finding exactly once")
        if self.assessment.outcome == "recovered" and not any(
            f.status == "detected" for f in self.findings
        ):
            raise ValueError("Recovery requires an earlier detected failure")
        return self

    def citations(self):
        yield from super().citations()
        yield from self.assessment.recovery_evidence

    def prediction(self, case: dict) -> dict:
        self.validate_evidence(case)
        return {
            "correct": self.assessment.answer_correct,
            "outcome": self.assessment.outcome,
            "faults": sorted({f.category for f in self.findings if f.status == "detected"}),
        }


class VerdictEvidence(Contract):
    comparison_basis: Text
    justification: Text
    confidence: Literal["high", "medium", "low"]
    supporting_evidence: list[EvidenceReference] = Field(min_length=1)
    contradictory_evidence: list[EvidenceReference] = Field(default_factory=list)
    judgment_ids: list[Text] = Field(min_length=1)
    finding_ids: list[Text] = Field(default_factory=list)
    missing_information: list[Text] = Field(default_factory=list)


class ExplainedAssessment(TaskAssessment):
    answer: VerdictEvidence
    execution: VerdictEvidence

    @model_validator(mode="after")
    def check_verdicts(self):
        if self.answer_correct is False and self.outcome != "failed":
            raise ValueError("Incorrect answer requires failed outcome")
        if self.outcome in ("successful", "recovered") and self.answer_correct is not True:
            raise ValueError("Successful completion requires a verified answer")
        if self.answer_correct is None and not self.answer.missing_information:
            raise ValueError("Unknown correctness requires an evidence gap")
        if self.outcome == "unresolved" and not self.execution.missing_information:
            raise ValueError("Unresolved outcome requires an evidence gap")
        if self.recovery_evidence and self.outcome != "recovered":
            raise ValueError("Recovery evidence requires a recovered outcome")
        return self


class AssessedTurn(DetectionResult):
    """Strict Step 4 contract. DetectionResult remains usable for legacy rows."""

    assessment: ExplainedAssessment

    @model_validator(mode="after")
    def check_verdict_links(self):
        judgments = {j.judgment_id for j in self.judgments or []}
        findings = {f.finding_id for f in self.findings}
        for verdict in (self.assessment.answer, self.assessment.execution):
            for links, known in ((verdict.judgment_ids, judgments), (verdict.finding_ids, findings)):
                if len(set(links)) != len(links) or not set(links) <= known:
                    raise ValueError("Unknown or duplicate verdict link")
        if set(self.assessment.execution.finding_ids) != findings:
            raise ValueError("Execution verdict must account for all findings")
        detected = [f for f in self.findings if f.status == "detected"]
        if self.assessment.outcome == "successful" and detected:
            raise ValueError("Successful outcome conflicts with detected failure")
        if self.assessment.outcome == "recovered":
            if not any(f.judgment_id in self.assessment.execution.judgment_ids for f in detected):
                raise ValueError("Recovery must link the earlier failure")
            nodes = {ref.node_id for ref in self.assessment.recovery_evidence
                     if isinstance(ref, NodeReference)}
            if len(nodes) < 2:
                raise ValueError("Cite the correction and corrected result")
        return self

    def citations(self):
        yield from super().citations()
        for verdict in (self.assessment.answer, self.assessment.execution):
            yield from verdict.supporting_evidence
            yield from verdict.contradictory_evidence


class ReviewDecision(Contract):
    passed: Annotated[bool, Field(strict=True)]
    justification: Text
    node_ids: list[Text] = Field(min_length=1)


class ExplanationReview(Contract):
    evidence_support: ReviewDecision
    logic: ReviewDecision
    completeness: ReviewDecision
    contradictions: ReviewDecision
    groundedness: ReviewDecision
    traceability: ReviewDecision

    def validate_nodes(self, case):
        ids = {n["id"] for n in case["graph"]["nodes"]}
        for name in type(self).model_fields:
            if not set(getattr(self, name).node_ids) <= ids:
                raise ValueError("Unknown reviewer citation")
