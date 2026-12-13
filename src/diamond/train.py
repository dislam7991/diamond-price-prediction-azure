"""Fit the configured pipeline on the training partition and record it in MLflow."""

from __future__ import annotations

import argparse

import joblib
import mlflow
import mlflow.sklearn
from mlflow.models import infer_signature
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.model_selection import cross_val_score
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeRegressor

from .config import MODEL_DIR, MODEL_PATH, load_params
from .data import training_frame
from .preprocess import build_preprocessor, split
from .tracking import lineage_tags, run_params, use_experiment, write_run_info


def candidate_models(seed: int) -> dict:
    """Candidate estimators. build_model applies configured hyperparameters."""
    models = {
        "LinearRegression": LinearRegression(),
        "Ridge": Ridge(random_state=seed),
        "DecisionTree": DecisionTreeRegressor(random_state=seed),
        "RandomForest": RandomForestRegressor(n_estimators=100, random_state=seed, n_jobs=-1),
        "GradientBoosting": GradientBoostingRegressor(random_state=seed),
        # Histogram-based GBM: fast on 50k+ rows, and serializes to <1 MB where
        # an equivalent RandomForest hit 684 MB.
        "HistGradientBoosting": HistGradientBoostingRegressor(random_state=seed),
        "KNN": KNeighborsRegressor(),
    }
    try:  # XGBoost is optional; include it if installed
        from xgboost import XGBRegressor

        models["XGBoost"] = XGBRegressor(random_state=seed, n_jobs=-1, verbosity=0)
    except ImportError:
        pass
    return models


def build_model(name: str, seed: int, hyperparams: dict | None = None):
    """Instantiate one candidate and apply its configured hyperparameters."""
    roster = candidate_models(seed)
    if name not in roster:
        raise KeyError(
            f"Unknown model {name!r}. params.yaml model.name must be one of: "
            + ", ".join(sorted(roster))
        )
    model = roster[name]
    if hyperparams:
        model.set_params(**hyperparams)
    return model


def make_pipeline(model) -> Pipeline:
    return Pipeline([("prep", build_preprocessor()), ("model", model)])


def bakeoff(X, y, seed: int) -> None:
    print("Cross-validated bake-off (neg RMSE, 3-fold):")
    for name, model in candidate_models(seed).items():
        pipe = make_pipeline(model)
        scores = cross_val_score(pipe, X, y, cv=3, scoring="neg_root_mean_squared_error", n_jobs=-1)
        print(f"  {name:22s} RMSE = {-scores.mean():8.2f}  (+/- {scores.std():.2f})")


# MLflow 3 saves scikit-learn models with skops, which refuses to load object
# types that could run unsafe code from a tampered file. These types come only
# from our own roster in candidate_models(). We trust them because we trained the
# model ourselves. Never add a type from a file someone else gave you.
SKOPS_TRUSTED_TYPES = [
    "sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor",
    "sklearn.tree._tree.Tree",
    "sklearn.neighbors._kd_tree.KDTree",
    "sklearn.metrics._dist_metrics.EuclideanDistance64",
]


def log_training_run(pipe: Pipeline, params: dict, name: str, hyperparams, X_train) -> str:
    """Record one training run in MLflow and return its run ID."""
    use_experiment()
    with mlflow.start_run(run_name=name) as run:
        mlflow.log_params(run_params(params["seed"], params["test_size"], name, hyperparams))
        mlflow.set_tags(lineage_tags())
        # The signature is the input and output schema saved with the model.
        example = X_train.head(5)
        info = mlflow.sklearn.log_model(
            pipe,
            name="model",
            signature=infer_signature(example, pipe.predict(example)),
            input_example=example,
            skops_trusted_types=SKOPS_TRUSTED_TYPES,
        )
        mlflow.set_tag("model_uri", info.model_uri)
    write_run_info(run.info.run_id, info.model_uri)
    print(f"MLflow run {run.info.run_id} logged {info.model_uri}")
    return run.info.run_id


def train(model_name: str | None = None) -> Pipeline:
    """Train the configured model on the training split and save the pipeline.

    model_name=None means 'use params.yaml' -- the normal path.
    """
    params = load_params()
    seed = params["seed"]
    model_cfg = params.get("model", {}) or {}
    name = model_name or model_cfg.get("name")
    if not name:
        raise KeyError("No model configured: set model.name in params.yaml or pass --model.")
    # Hyperparameters only apply when training the model params.yaml describes.
    hyperparams = model_cfg.get("params") if name == model_cfg.get("name") else None

    df = training_frame()
    # Training never touches the holdout; evaluate.py re-derives it from the same seed.
    X_train, _, y_train, _ = split(df)
    pipe = make_pipeline(build_model(name, seed, hyperparams))
    pipe.fit(X_train, y_train)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, MODEL_PATH)
    shown = hyperparams or "library defaults"
    print(f"Trained {name} ({shown}) on {len(X_train):,} rows -> {MODEL_PATH}")
    log_training_run(pipe, params, name, hyperparams, X_train)
    return pipe


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--bakeoff", action="store_true", help="run cross-validated model comparison")
    ap.add_argument("--model", default=None, help="override params.yaml model.name for this run")
    args = ap.parse_args()
    if args.bakeoff:
        p = load_params()
        d = training_frame()
        Xtr, Xte, ytr, yte = split(d)
        bakeoff(Xtr, ytr, p["seed"])
    else:
        train(args.model)
