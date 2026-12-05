import copy
import json
import os
from pathlib import Path

import numpy as np
import pytest

from churn_pipeline.artifacts import run_identity, verify_artifacts
from churn_pipeline.config import load_config
from churn_pipeline.data import load_data
from churn_pipeline.evaluation import evaluate
from churn_pipeline.pipeline import run_pipeline
from churn_pipeline.preprocessing import preprocess
from churn_pipeline.training import train_baseline

ROOT = Path(__file__).resolve().parents[1]


def test_run_identity_separates_os_python_and_package_versions(monkeypatch):
    config, root = load_config(ROOT / "config.json")
    original = {"platform": "Windows", "python": "3.13.2", "packages": {"xgboost": "3.4.1"}}
    monkeypatch.setattr("churn_pipeline.artifacts.environment", lambda: original)
    initial = run_identity(config, "input", root)[0]
    for field, value in (("platform", "Linux"), ("python", "3.13.18"), ("packages", {"xgboost": "3.4.2"})):
        changed = {**original, field: value}
        monkeypatch.setattr("churn_pipeline.artifacts.environment", lambda: changed)
        assert run_identity(config, "input", root)[0] != initial


def test_baseline_preprocessing_uses_train_and_threshold_uses_validation():
    config, root = load_config(ROOT / "config.json")
    frame, _ = load_data(config, root)
    parts = preprocess(frame, config)
    baseline = train_baseline(parts["train"], config)
    np.testing.assert_allclose(baseline.named_steps["imputer"].statistics_,
                               parts["train"][config["features"]].median().to_numpy())
    imputed = baseline.named_steps["imputer"].transform(parts["train"][config["features"]])
    np.testing.assert_allclose(baseline.named_steps["scaler"].mean_, imputed.mean(axis=0))
    before, _ = evaluate(baseline, parts, config)
    changed = copy.deepcopy(parts)
    changed["test"]["churn_proxy"] = 1 - changed["test"]["churn_proxy"]
    after, _ = evaluate(baseline, changed, config)
    assert before["threshold"] == after["threshold"]
    assert before["validation"] == after["validation"]
    assert before["test"] != after["test"]


def test_quality_gate_keeps_last_successful_run(tmp_path, monkeypatch):
    result = run_pipeline(ROOT / "config.json", output=tmp_path)
    pointer = (tmp_path / "latest.json").read_bytes()
    original = evaluate

    def bad_validation(*args, **kwargs):
        metrics, predictions = original(*args, **kwargs)
        metrics["validation"]["roc_auc"] = 0.49
        return metrics, predictions

    monkeypatch.setattr("churn_pipeline.pipeline.evaluate", bad_validation)
    with pytest.raises(ValueError, match="Quality gate"):
        run_pipeline(ROOT / "config.json", output=tmp_path, rebuild=True)
    assert (tmp_path / "latest.json").read_bytes() == pointer
    verify_artifacts(result["path"])


def test_report_and_baseline_are_covered_by_manifest(tmp_path):
    result = run_pipeline(ROOT / "config.json", output=tmp_path)
    run = Path(result["path"])
    eda = json.loads((run / "eda.json").read_text(encoding="utf-8"))
    assert eda["eda_population"] == "train only"
    assert eda["splits"]["train"]["rows"] == 3600
    html = (run / "report.html").read_text(encoding="utf-8")
    assert "LogisticRegression" in html and "XGBoost" in html
    (run / "report.html").write_text("corrupted", encoding="utf-8")
    with pytest.raises(ValueError, match="report.html"):
        verify_artifacts(run)


@pytest.mark.integration
@pytest.mark.skipif(os.environ.get("RUN_DB_TESTS") != "1", reason="Requires disposable Compose PostgreSQL")
def test_database_publication_is_atomic_and_idempotent(tmp_path, monkeypatch):
    import psycopg
    from churn_pipeline import database

    # Уникальная семантическая конфигурация, не затрагивающая запуски демонстрации.
    import uuid
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    config["seed"] = uuid.uuid4().int % (2**31)
    config["data"]["demo"]["path"] = str(ROOT / config["data"]["demo"]["path"])
    (tmp_path / "data").mkdir()
    (tmp_path / "data/provenance.json").write_bytes((ROOT / "data/provenance.json").read_bytes())
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    result = run_pipeline(config_path, output=tmp_path / "output")
    original_read = database.pd.read_csv

    def invalid_predictions(*args, **kwargs):
        frame = original_read(*args, **kwargs)
        frame.loc[0, "probability"] = 2.0
        return frame

    try:
        with monkeypatch.context() as m:
            m.setattr(database.pd, "read_csv", invalid_predictions)
            with pytest.raises(psycopg.errors.CheckViolation):
                database.publish_run(result["path"])
        with database.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM model_runs WHERE run_id=%s", (result["run_id"],))
            assert cur.fetchone()[0] == 0
        assert database.publish_run(result["path"]) is True
        assert database.publish_run(result["path"]) is False
        with database.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM predictions WHERE run_id=%s", (result["run_id"],))
            assert cur.fetchone()[0] == 1200
    finally:
        with database.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM predictions WHERE run_id=%s", (result["run_id"],))
            cur.execute("DELETE FROM model_runs WHERE run_id=%s", (result["run_id"],))
