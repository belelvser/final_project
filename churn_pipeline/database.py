"""Транзакционная публикация результатов в PostgreSQL с ограниченными повторами."""
import json
import logging
import os
from pathlib import Path
import time

import pandas as pd

from .artifacts import verify_artifacts

LOG = logging.getLogger(__name__)


def connect():
    import psycopg
    return psycopg.connect(host=os.environ.get("PGHOST", "db"),
                           port=int(os.environ.get("PGPORT", "5432")),
                           dbname=os.environ.get("PGDATABASE", "churn"),
                           user=os.environ.get("PGUSER", "churn"),
                           password=os.environ["PGPASSWORD"], connect_timeout=10)


def publish_run(directory, attempts=3):
    import psycopg
    from psycopg.types.json import Jsonb

    directory = Path(directory)
    metrics = verify_artifacts(directory)
    eda = json.loads((directory / "eda.json").read_text(encoding="utf-8"))
    evidence = json.loads((directory / "provenance.json").read_text(encoding="utf-8"))
    predictions = pd.read_csv(directory / "predictions.csv")
    run_id = directory.name
    for attempt in range(attempts):
        try:
            with connect() as conn, conn.cursor() as cur:
                cur.execute("""CREATE TABLE IF NOT EXISTS model_runs (
                    run_id TEXT PRIMARY KEY, mode TEXT NOT NULL, metrics JSONB NOT NULL,
                    eda JSONB NOT NULL, environment JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
                cur.execute("""CREATE TABLE IF NOT EXISTS predictions (
                    run_id TEXT REFERENCES model_runs(run_id), subscriber_key TEXT NOT NULL,
                    churn_proxy SMALLINT CHECK (churn_proxy IN (0,1)),
                    probability DOUBLE PRECISION CHECK (probability BETWEEN 0 AND 1),
                    prediction SMALLINT CHECK (prediction IN (0,1)),
                    PRIMARY KEY (run_id, subscriber_key))""")
                cur.execute("""INSERT INTO model_runs(run_id, mode, metrics, eda, environment)
                    VALUES (%s,%s,%s,%s,%s) ON CONFLICT (run_id) DO NOTHING RETURNING run_id""",
                            (run_id, metrics["mode"], Jsonb(metrics), Jsonb(eda), Jsonb(evidence["environment"])))
                if cur.fetchone() is None:
                    cur.execute("SELECT metrics FROM model_runs WHERE run_id=%s", (run_id,))
                    if cur.fetchone()[0] != metrics:
                        raise ValueError("В БД уже есть этот run_id с другими метриками")
                    cur.execute("SELECT COUNT(*) FROM predictions WHERE run_id=%s", (run_id,))
                    if cur.fetchone()[0] != len(predictions):
                        raise ValueError("Неполный набор прогнозов в БД")
                    LOG.info("DB_CACHE_HIT: %s", run_id)
                    return False
                with cur.copy("COPY predictions (run_id, subscriber_key, churn_proxy, probability, prediction) FROM STDIN") as copy:
                    for key, target, probability, prediction in predictions.itertuples(index=False, name=None):
                        copy.write_row((run_id, key, int(target), float(probability), int(prediction)))
            LOG.info("DB_PUBLISHED: %s, predictions=%d", run_id, len(predictions))
            return True
        except psycopg.OperationalError:
            if attempt + 1 == attempts:
                raise
            LOG.warning("PostgreSQL недоступен, повтор %d/%d", attempt + 2, attempts)
            time.sleep(2 ** attempt)


def main():
    from .pipeline import run_pipeline
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    result = run_pipeline(mode=os.environ.get("PIPELINE_MODE", "full"),
                          output=os.environ.get("OUTPUT_DIR", "/outputs"),
                          rebuild=os.environ.get("PIPELINE_REBUILD", "0") == "1")
    publish_run(result["path"])
    print(json.dumps({"run_id": result["run_id"], "cached": result["cached"],
                      "database": "published", "test": result["metrics"]["test"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
