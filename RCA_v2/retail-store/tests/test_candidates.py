import pytest

from rca import runs
from rca.experiments.agent import digest
from rca.repairs.candidates import LOCALIZER, candidates


def attempt(run, name="execution_02/attempt_1", outcome="passed"):
    root = run / runs.EXPERIMENTS / LOCALIZER
    folder = root / name
    (folder / "regression").mkdir(parents=True)
    proposal = dict(stage="Policy retrieval", location="E2", proposal="Select latest revision")
    frozen = digest(proposal)
    manifest = root / "manifest.json"
    meta = runs.read(manifest) if manifest.exists() else dict(
        source_run=run.name, localizer=LOCALIZER, complete=True, frozen={}
    )
    meta["frozen"][name + "/proposal.json"] = frozen
    runs.write(manifest, meta)
    runs.write(folder / "proposal.json", proposal)
    runs.write(folder / "correction.json", dict(proposal, proposal_digest=frozen, source="query"))
    runs.write(folder / "audit.json", dict(operations=[dict(stage=proposal["stage"])]))
    control = dict(passed=True, outcome="passed", errors={}, unsupported=False, unverifiable=[])
    runs.write(folder / "regression/result.json", control)
    runs.write(folder / "result.json", dict(control, outcome=outcome, passed=outcome == "passed",
                                            regression=True, no_effect=False))
    return folder


def test_group_attempts_without_selecting_or_writing(tmp_path):
    attempt(tmp_path, "execution_03/attempt_1", "recovered")
    attempt(tmp_path, "execution_04/attempt_1", "failed")
    attempt(tmp_path, "execution_02/attempt_2", "failed")
    attempt(tmp_path, "execution_02/iteration_02/attempt_1")
    attempt(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    rows = candidates(tmp_path)
    assert [(r["execution_id"], r["status"]) for r in rows] == [
        ("execution_02", "eligible"), ("execution_03", "review"), ("execution_04", "excluded")
    ]
    assert [a["attempt"] for a in rows[0]["attempts"] if a["status"] == "eligible"] == [
        "execution_02/attempt_1", "execution_02/iteration_02/attempt_1"
    ]
    assert "Recovery" in rows[1]["reason"]
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


@pytest.mark.parametrize("file,patch", [
    ("audit.json", {"operations": []}),
    ("proposal.json", {"proposal": "changed"}),
    ("correction.json", {"location": "E3"}),
    ("result.json", {"no_effect": True}),
    ("result.json", {"regression": False}),
    ("result.json", {"unverifiable": ["E2"]}),
    ("regression/result.json", {"passed": False}),
    ("result.json", None),
])
def test_invalid_evidence_needs_review(tmp_path, file, patch):
    path = attempt(tmp_path) / file
    if patch is None:
        path.unlink()
    else:
        runs.write(path, runs.read(path) | patch)
    assert candidates(tmp_path)[0]["status"] == "review"


@pytest.mark.parametrize("patch", [{"complete": False}, {"source_run": "other"},
                                    {"localizer": "model1_llm"}, {"frozen": {"../bad": ""}}])
def test_reject_invalid_manifest(tmp_path, patch):
    manifest = attempt(tmp_path).parents[1] / "manifest.json"
    runs.write(manifest, runs.read(manifest) | patch)
    with pytest.raises(ValueError):
        candidates(tmp_path)
