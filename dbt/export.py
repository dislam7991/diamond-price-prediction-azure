"""Publish the tested table in source order for the isolated Python environment."""

from pathlib import Path

import duckdb

target = Path("target/training.csv")
with duckdb.connect("diamonds.duckdb", read_only=True) as connection:
    connection.sql(
        "select * exclude (source_row) from training_diamonds order by source_row"
    ).write_csv(str(target.with_suffix(".tmp")), header=True)
target.with_suffix(".tmp").replace(target)
