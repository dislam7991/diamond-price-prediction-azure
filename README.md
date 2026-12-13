# Diamond Price Prediction

Estimate a diamond’s price in US dollars from nine physical and grading attributes. The project includes a versioned dataset, tested SQL transformations, reproducible Python training, a model registry, and a FastAPI service for single and batch predictions.

[API contract](#prediction-api) · [Model results](#model-results) · [AKS deployment](docs/aks.md) · [Operations](docs/operations.md)

## Quick start

Requires Python 3.12 with venv, Git and GNU Make on Linux or WSL2. Run commands at the repository root. The bundled data supports a local run without Azure credentials.

```bash
git clone https://github.com/dislam7991/diamond-price-prediction-azure-stack.git
cd diamond-price-prediction-azure-stack
make setup
make flow
make api
```

The first run creates isolated environments for the application, dbt and Airflow. The DAG validates and transforms the input, trains and evaluates a model, and registers the approved version. The API loads it once at startup.

In another terminal, from the same directory, send a request.

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS -H 'Content-Type: application/json' \
  --data-binary @examples/diamond.json http://127.0.0.1:8000/predict
```

The reference model estimates **$525.60** for [the sample record](examples/diamond.json). The response includes a unique prediction ID and the loaded model version. Interactive API documentation is available at [localhost:8000/docs](http://127.0.0.1:8000/docs).

## Data and model pipeline

```mermaid
flowchart LR
  subgraph Airflow
    A[CSV snapshot] --> B[Python validation]
    B --> C[dbt on DuckDB]
    C --> D[scikit-learn training]
    D --> E[Holdout evaluation]
    E --> F[Quality gate]
  end
  F --> G[MLflow champion]
  G --> H[Local FastAPI]
  G --> I[Model export and Docker image]
  I --> J[Azure Container Registry]
  J --> K[Private API on AKS]
```

The [baseline CSV](data/baseline/diamonds.csv) contains 53,940 historical observations. The bootstrap script verifies its checksum against the DVC pointer before copying it to the working directory. See [the diamonds data dictionary](https://ggplot2.tidyverse.org/reference/diamonds.html) for field definitions.

Pandera rejects invalid input before filtering. [dbt](dbt/models) removes duplicates and zero dimensions, retaining the first source position of each observation. The ordered export contains 53,775 rows. Python checks exact parity against the reference cleaning logic before fitting. The preprocessing pipeline learns scaling parameters on the training partition only.

## Model results

The default estimator is scikit-learn’s HistGradientBoostingRegressor. [Configuration](params.yaml) fixes the seed at 42 and holds out 20% of the cleaned rows.

| Holdout metric | Gradient boosting | Linear baseline |
| --- | ---: | ---: |
| Mean absolute error | $279.29 | $802.16 |
| Root mean squared error | $524.92 | $1,212.21 |
| R² | 0.98256 | 0.90702 |

These [results](models/metrics.json) cover 10,755 held-out diamonds. For the 1,015 priced above $10,000, mean absolute error rises to $935.51. The dataset reflects historical prices. Current market valuation requires recent labeled observations and a new evaluation.

The quality gate requires MAE at most $300, R² at least 0.98 and no MAE regression against the checked-in reference on the same holdout. Scheduled promotion also requires a lower RMSE than the current registry champion. A tie keeps the existing version.

## Prediction API

| Method | Route | Response |
| --- | --- | --- |
| GET | `/live` | Process liveness |
| GET | `/health` | Readiness of the loaded model and prediction log |
| GET | `/model-info` | Model version, run ID, alias and source |
| POST | `/predict` | One prediction in USD |
| POST | `/predict/batch` | An ordered list for 1–1,000 records |
| GET | `/metrics` | Prometheus metrics |

The request body for a single prediction is a JSON object. Batch requests accept an array of the same objects.

```json
{
  "carat": 0.23,
  "cut": "Ideal",
  "color": "E",
  "clarity": "SI2",
  "depth": 61.5,
  "table": 55.0,
  "x": 3.95,
  "y": 3.98,
  "z": 2.43
}
```

Numeric inputs must be positive finite numbers. Dimensions x, y and z are millimeters. Use the exact grading labels in [the schema](api/schema.py). Invalid records, additional fields and an empty batch return HTTP 422. An unavailable model or prediction log returns HTTP 503 on prediction requests.

For CSV scoring, use the nine feature columns in [examples/diamonds.csv](examples/diamonds.csv). The scorer validates the entire file and replaces the output atomically.

```bash
.venv/bin/python scripts/batch_score.py examples/diamonds.csv models/predictions.csv
```

## Commands

| Command | Purpose |
| --- | --- |
| `make install` then `make pipeline` | Run the same training stages directly without installing Airflow |
| `make transform` | Validate raw rows, build both dbt models and run six data tests |
| `make flow` | Execute one Airflow DAG test after setup |
| `make airflow` | Start the local scheduler and UI. Enable diamond_training for daily runs |
| `make mlflow` | Inspect local runs and model versions on localhost port 5000 |
| `make lint test` | Run style checks, unit tests and integration tests |
| `make serving-check` | Verify registry and offline inference plus 50,000-row CSV scoring |
| `make monitoring-check` | Compare normal and shifted input distributions |
| `make recovery-check` | Verify retraining and rollback in a disposable registry |
| `make aks-check` | Render private AKS manifests offline with a sample digest |

The Airflow DAG uses a single machine with one active run and shared files. Avoid overlapping manual and scheduled writes in one checkout. The API can run independently from an exported model. See [operations](docs/operations.md) for packaging, model identity and recovery.
