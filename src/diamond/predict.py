"""Score a single record with the configured MLflow model URI."""

from __future__ import annotations

import argparse
import json
import os

import mlflow
import mlflow.sklearn
import pandas as pd

from .config import CHAMPION_ALIAS, MLFLOW_TRACKING_URI, REGISTERED_MODEL

MODEL_URI = os.environ.get("DIAMOND_MODEL_URI", f"models:/{REGISTERED_MODEL}@{CHAMPION_ALIAS}")

_model = None


def _get_model():
    global _model
    if _model is None:
        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
        # The sklearn flavor returns the fitted Pipeline itself, so missing or
        # unknown columns fail with the same scikit-learn errors as other callers.
        _model = mlflow.sklearn.load_model(MODEL_URI)
    return _model


def predict_one(record: dict) -> float:
    """Predict the price for a single diamond given a feature dict."""
    df = pd.DataFrame([record])
    return float(_get_model().predict(df)[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Predict a price from a JSON feature record.")
    parser.add_argument("record", help="JSON object with the nine diamond features")
    args = parser.parse_args()
    print(json.dumps({"prediction": predict_one(json.loads(args.record)), "model_uri": MODEL_URI}))
