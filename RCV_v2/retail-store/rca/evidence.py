"""Shared checks for capture and detection inputs."""
import json


EVALUATION_FIELDS = {
    "expected_outcome", "expected_reply", "expected_origin", "ground_truth",
    "fixture_checks", "scenario", "scenario_name", "scenario_id", "tool_eta",
    "expected_checks", "expected_judgments", "injected_fault", "injected_failure",
}


def check_evidence(value):
    """Reject evaluation metadata, including JSON encoded in span attributes."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key.lower().replace("-", "_").split(".")[-1] in EVALUATION_FIELDS:
                raise ValueError(f"Evaluation field in evidence: {key}")
            check_evidence(item)
    elif isinstance(value, list):
        for item in value:
            check_evidence(item)
    elif isinstance(value, str) and value.lstrip().startswith(("{", "[", '"')):
        try:
            decoded = json.loads(value)
        except json.JSONDecodeError:
            return
        check_evidence(decoded)
