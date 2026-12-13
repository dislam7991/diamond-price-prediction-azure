"""Evaluate the fitted pipeline and a linear baseline on identical held-out observations."""

from __future__ import annotations

import json

import joblib
import mlflow
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline

from .config import METRICS_PATH, MODEL_PATH, load_params
from .data import training_frame
from .preprocess import build_preprocessor, split
from .tracking import lineage_tags, read_run_info, use_experiment
from .train import candidate_models


def _score(y_true, preds) -> dict:
    return {
        "mae": float(mean_absolute_error(y_true, preds)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, preds))),
        "r2": float(r2_score(y_true, preds)),
    }


def _model_name(pipe: Pipeline) -> str:
    """Report what is actually in the artifact, using the same names as
    params.yaml and the bake-off roster.

    Deliberately a reverse lookup against candidate_models() rather than string
    surgery on the class name: sklearn's class names do not match our roster
    keys (KNN is KNeighborsRegressor, XGBoost is XGBRegressor), so stripping a
    'Regressor' suffix would silently emit a name params.yaml can never match.
    """
    estimator_type = type(pipe.named_steps["model"])
    for name, candidate in candidate_models(seed=0).items():
        if type(candidate) is estimator_type:
            return name
    return estimator_type.__name__  # unknown estimator: report it honestly


def log_evaluation(metrics: dict) -> None:
    """Add holdout metrics to the training run of the saved pipeline.

    If that run is unknown, record a separate evaluation-only run. It has no
    model, so register.py can never promote it.
    """
    use_experiment()
    info = read_run_info()
    run_id = info["run_id"] if info else None
    with mlflow.start_run(run_id=run_id, run_name=None if run_id else "evaluation-only"):
        if run_id is None:
            mlflow.set_tags({**lineage_tags(), "evaluation_only": "true"})
            print("No MLflow training run matches this model file; logged evaluation only.")
        flat = {
            "mae": metrics["mae"],
            "rmse": metrics["rmse"],
            "r2": metrics["r2"],
            "baseline_mae": metrics["baseline"]["mae"],
            "n_test": metrics["n_test"],
        }
        if metrics["above_10000_usd"]["mae"] is not None:
            flat["mae_above_10000_usd"] = metrics["above_10000_usd"]["mae"]
        mlflow.log_metrics(flat)
        mlflow.log_artifact(str(METRICS_PATH))


def evaluate() -> dict:
    params = load_params()
    pipe = joblib.load(MODEL_PATH)
    df = training_frame()
    X_train, X_test, y_train, y_test = split(df)

    metrics = {"model": _model_name(pipe)}
    metrics.update(_score(y_test, pipe.predict(X_test)))

    # Baseline: the simplest defensible model, same preprocessing, same split.
    baseline = Pipeline([("prep", build_preprocessor()), ("model", LinearRegression())])
    baseline.fit(X_train, y_train)
    metrics["baseline"] = {"model": "LinearRegression"}
    metrics["baseline"].update(_score(y_test, baseline.predict(X_test)))

    metrics["n_test"] = int(len(y_test))
    metrics["seed"] = params["seed"]

    # Report errors separately on expensive stones.
    high_value = y_test > 10_000
    metrics["above_10000_usd"] = {"n_test": int(high_value.sum()), "mae": None}
    if high_value.any():
        metrics["above_10000_usd"]["mae"] = float(
            mean_absolute_error(y_test[high_value], pipe.predict(X_test.loc[high_value]))
        )

    METRICS_PATH.write_text(json.dumps(metrics, indent=2))
    print("Holdout metrics:", json.dumps(metrics, indent=2))
    log_evaluation(metrics)
    return metrics


if __name__ == "__main__":
    evaluate()
