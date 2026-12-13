"""Load raw observations and the tested dbt training table."""

from __future__ import annotations

import pandas as pd

from .config import DATA_RAW


def load_raw() -> pd.DataFrame:
    """Load the raw diamonds dataset from the versioned CSV."""
    if not DATA_RAW.exists():
        raise FileNotFoundError(f"Raw data not found at {DATA_RAW}. Run make data.")
    return pd.read_csv(DATA_RAW)


def training_frame() -> pd.DataFrame:
    """Use the tested dbt export. The fixed split requires exact source order."""
    from .config import PROJECT_ROOT
    from .preprocess import clean

    export = PROJECT_ROOT / "dbt/target/training.csv"
    if not export.is_file():
        raise FileNotFoundError("No tested training table. Run make transform.")
    actual = pd.read_csv(export)
    pd.testing.assert_frame_equal(actual, clean(load_raw()), check_exact=True)
    return actual
