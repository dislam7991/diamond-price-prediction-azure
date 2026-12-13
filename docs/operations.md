# Operating the service

## Training and promotion

The [Airflow DAG](../dags/diamonds.py) runs daily in UTC with catchup disabled. Its working directory contains DuckDB, local MLflow metadata and model files. Use one writer per checkout. For distributed execution, move datasets, model artifacts and metadata to shared storage and isolate each run.

Check these artifacts when investigating a release.

| File | Use |
| --- | --- |
| data/processed/validation.json | Raw checksum and cleaning counts |
| dbt/target/run_results.json | SQL build and test results |
| models/mlflow_run.json | Fitted model checksum and candidate run |
| models/metrics.json | Holdout scores |
| models/gate.md | Comparison with models/champion.json |
| models/local-champion.json | Last local promotion through Make |

The reference in Git is separate from your local MLflow registry. A different seed, split or dataset needs a reviewed baseline before comparing candidates. The first promotion creates the champion alias. Subsequent runs keep the alias on a tie. The API resolves the alias on startup. Restart it after promotion.

## Serving without a registry

After successful registration, run `make bundle` once. Set `DIAMOND_MODEL_BUNDLE="$PWD/models/release" make api` to serve the export. Only load artifacts from trusted publishers. The checksum detects corruption and cannot authenticate a publisher. If startup fails, inspect the logs, export path and model checksum. The liveness route remains available while readiness returns 503.

## Monitoring

By default the API writes prediction IDs, inputs, model version, timestamp and price to SQLite. Set DIAMOND_PREDICTION_DB to a writable path with appropriate retention and access controls. AKS pod logs and prediction databases are ephemeral and separate per replica. Use a shared durable store for fleet-wide analysis. The API exposes service counters and latency histograms at /metrics.

The optional Compose stack has its own MLflow store. Stop any local processes using ports 5000 and 8000 first. Run these commands after setup.

```bash
mkdir -p monitoring/state
docker compose up -d --wait mlflow
MLFLOW_TRACKING_URI=http://127.0.0.1:5000 make pipeline
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml --profile monitoring up -d --build
```

Check that the container user can write monitoring/state. Prometheus and Grafana bind to localhost ports 9090 and 3000. After traffic accumulates, run `DIAMOND_PREDICTION_DB=monitoring/state/predictions.sqlite3 .venv/bin/python -m flows.monitor_flow`. Reports appear under monitoring/reports. Stop the services with `docker compose -f docker-compose.yml -f docker-compose.monitoring.yml --profile monitoring down`.

## Incident response

Preserve the model identity, request IDs and error window before making changes. Check readiness and write access to the log. Feature drift can indicate a traffic shift. Confirm prediction quality against delayed actuals joined on prediction ID before retraining.

Run `make recovery-check` in an isolated clone with baseline data. It creates a disposable local registry and DVC remote, records simulated outcomes over HTTP, tests challenger decisions and verifies that rollback restores error on the same observations. It temporarily changes local DVC configuration. Avoid concurrent DVC operations.

For a live Compose registry, inspect the previous_champion tag and confirm its version is healthy. With the correct MLFLOW_TRACKING_URI, `bash scripts/rollback.sh` restores the previous alias, restarts the Compose API and verifies the loaded identity. For immutable AKS releases follow the [Deployment rollback procedure](aks.md#recovery).
