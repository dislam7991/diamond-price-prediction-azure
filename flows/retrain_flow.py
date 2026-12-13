"""Pull versioned data, validate once, train, compare, and record a gated decision."""

import argparse
import subprocess
import sys
import time
from pathlib import Path

import mlflow
import pandas as pd

from diamond.config import CHAMPION_ALIAS, PROJECT_ROOT, REGISTERED_MODEL
from diamond.data import load_raw
from diamond.retraining import compare, fit_challenger, prepare_data, promote
from diamond.tracking import use_experiment
from diamond.validate import validate_frame


def pull_data(recent: str, remote: str, delays=(10, 30, 90)) -> None:
    """Retry only failed DVC transfers, never deterministic validation errors."""
    for delay in delays:
        try:
            return _pull(recent, remote)
        except subprocess.CalledProcessError:
            time.sleep(delay)
    _pull(recent, remote)


def _pull(recent: str, remote: str) -> None:
    """The named remote is a DVC store; the offline drill uses a local DVC remote."""
    subprocess.run(
        [
            sys.executable,
            "-m",
            "dvc",
            "pull",
            "-r",
            remote,
            "data/raw/diamonds.csv.dvc",
            recent + ".dvc",
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


def validate_data(recent: str) -> dict:
    # Bad data fails the same way every time.
    return prepare_data(validate_frame(load_raw()), pd.read_csv(recent))


def train_model(data: dict, model_name: str, recent: str) -> dict:
    candidate = fit_challenger(data, model_name, Path(recent))
    return candidate


def evaluate_model(data: dict, candidate: dict, champion_version: str) -> dict:
    return compare(data, candidate, champion_version)


def promote_model(decision: dict, output: str) -> dict:
    return promote(decision, Path(output))


def retrain_flow(
    recent: str = "data/recent/labeled.csv",
    remote: str = "recovery-local",
    model_name: str = "HistGradientBoosting",
    output: str = "docs/decisions",
) -> dict:
    use_experiment()
    champion = mlflow.MlflowClient().get_model_version_by_alias(REGISTERED_MODEL, CHAMPION_ALIAS)
    pull_data(recent, remote)
    data = validate_data(recent)
    candidate = train_model(data, model_name, recent)
    decision = evaluate_model(data, candidate, str(champion.version))
    result = promote_model(decision, output)
    print(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recent", default="data/recent/labeled.csv")
    parser.add_argument("--remote", default="recovery-local")
    parser.add_argument("--model", default="HistGradientBoosting")
    parser.add_argument("--output", default="docs/decisions")
    args = parser.parse_args()
    retrain_flow(args.recent, args.remote, args.model, args.output)
