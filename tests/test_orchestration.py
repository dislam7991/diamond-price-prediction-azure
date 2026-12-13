"""The flow stops on failure, and scheduled promotion keeps the diamond gate."""

from types import SimpleNamespace

import pytest

from diamond.register import gate


def run(mae=280.0, rmse=520.0, r2=0.99):
    return SimpleNamespace(data=SimpleNamespace(metrics={"mae": mae, "rmse": rmse, "r2": r2}))


@pytest.mark.parametrize(
    ("candidate", "passes"),
    [
        (run(), True),
        (run(rmse=530.0), False),  # tie
        (run(rmse=540.0), False),  # worse RMSE despite better MAE
        (run(mae=295.0), False),  # worse MAE despite better RMSE
        (run(mae=301.0), False),
        (run(r2=0.97), False),
        (run(rmse=float("nan")), False),
        (run(mae=float("nan")), False),
    ],
)
def test_scheduled_gate_keeps_absolute_limits_and_requires_improvement(candidate, passes):
    assert (not gate(candidate, run(mae=290.0, rmse=530.0), require_improvement=True)) == passes


def test_manual_gate_still_allows_ties():
    assert gate(run(), run()) == []


def test_first_champion_requires_finite_rmse():
    assert gate(run(), None, require_improvement=True) == []
    assert gate(run(rmse=float("inf")), None, require_improvement=True)


def test_dbt_export_must_preserve_the_reference_split(monkeypatch, tmp_path):
    import pandas as pd

    from diamond import config, data

    raw = pd.DataFrame({"x": [1, 2, 2, 0], "y": [2] * 4, "z": [1] * 4})
    monkeypatch.setattr(data, "load_raw", lambda: raw)
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    export = tmp_path / "dbt/target/training.csv"
    export.parent.mkdir(parents=True)
    raw.iloc[:2].to_csv(export, index=False)
    pd.testing.assert_frame_equal(data.training_frame(), raw.iloc[:2])
    raw.iloc[[1, 0]].to_csv(export, index=False)
    with pytest.raises(AssertionError):
        data.training_frame()
