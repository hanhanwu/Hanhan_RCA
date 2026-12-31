import pytest

from rca import anomalies, lambdamart as lm


def row(eid, feature):
    return dict(event_id=eid, feature=feature, evidence=[eid], reason=feature,
                factors=dict(evidence=.8, impact=.4))


def test_event_grouping_features_and_numeric_ties():
    rows = [row("E10", "other"), row("E2", "draft_contradiction"),
            row("E2", "extra"), row("E11", "other"), row("E12", "other")]
    stats = {"features": {"extra": {"score": .7}}}

    class Tied:
        def predict(self, matrix, num_threads):
            assert matrix.shape == (4, len(lm.FEATURES))
            return lm.np.zeros(4)

    ranked = lm.rank(rows, stats, Tied())
    assert [s["location"] for s in ranked] == ["E2", "E10", "E11"]
    assert all(s["tied"] for s in ranked)
    first = ranked[0]["lambdamart"]
    assert first["first"] == first["contradiction"] == 1
    assert first["ochiai"] == .7
    assert ranked[1]["lambdamart"]["ochiai"] == 0
    assert lm.rank([], stats, Tied()) == []


def fixture_data():
    families = {str(i): str(i % 3) for i in range(60)}
    data = {k: dict(execution_id=k, extractor_version=anomalies.VERSION,
                    anomalies=[row("E1", family), row("E2", "common")])
            for k, family in families.items()}
    return data, dict.fromkeys(data, "failed"), families, dict.fromkeys(data, ["E1"])


def test_inner_ochiai_excludes_entire_family_and_outer_test(monkeypatch):
    data, outcomes, families, labels = fixture_data()
    original = lm.train
    calls = []

    def checked_train(partition, outcomes, families, labels):
        assert len(partition) == 40
        model, summary = original(partition, outcomes, families, labels)
        calls.append(summary)
        return model, summary

    build = lm.matrix

    def checked_matrix(items):
        assert items[0]["lambdamart"]["ochiai"] == 0
        assert items[1]["lambdamart"]["ochiai"] == 1
        return build(items)

    monkeypatch.setattr(lm, "train", checked_train)
    monkeypatch.setattr(lm, "matrix", checked_matrix)
    results = lm.validate(data, outcomes, families, labels)
    assert calls == [dict(groups=40, candidates=80, positives=40)] * 3
    assert sum(r["top1_hits"] for r in results.values()) == 60


def test_no_pair_groups_excluded_and_saved_model_replays(tmp_path):
    data, outcomes, families, labels = fixture_data()
    labels["0"] = []
    labels["1"] = ["E1", "E2"]
    model, summary = lm.train(data, outcomes, families, labels)
    assert summary["groups"] == 58
    path = tmp_path / "model.txt"
    model.save_model(str(path))
    restored = lm.lgb.Booster(model_file=str(path))
    stats = lm.statistical.fit(data.values(), outcomes)
    rows = data["0"]["anomalies"]
    assert lm.rank(rows, stats, model) == lm.rank(rows, stats, restored)
    with pytest.raises(ValueError, match="competing"):
        lm.train(data, outcomes, families, dict.fromkeys(data, []))
