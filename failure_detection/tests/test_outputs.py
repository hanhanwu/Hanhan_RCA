import json

import pytest

from failure_detection.outputs import write_results


@pytest.mark.parametrize("suffix", [".jsonl", ".pretty.json"])
def test_collision_stops_before_inference(tmp_path, suffix):
    existing = tmp_path / ("run" + suffix)
    existing.write_text("saved")

    def rows():
        pytest.fail("Started inference before reserving outputs")
        yield

    with pytest.raises(FileExistsError):
        write_results(tmp_path / "run.jsonl", rows())
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_text() == "saved"


def test_paired_results_match(tmp_path):
    rows = [{"case": "a"}, {"case": "b", "evaluation_error": "missing evidence"}]
    path = tmp_path / "run.1.jsonl"
    assert write_results(path, iter(rows)) == rows
    assert list(map(json.loads, path.read_text().splitlines())) == rows
    assert json.loads((tmp_path / "run.1.pretty.json").read_text()) == rows
