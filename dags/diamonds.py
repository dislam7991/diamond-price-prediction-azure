"""Single-host scheduled training. Each task invokes its own locked environment."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

ROOT = Path(__file__).resolve().parents[1]

with DAG(
    dag_id="diamond_training",
    schedule="@daily",
    start_date=datetime(2026, 1, 1, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
) as dag:

    def stage(name, command, retries=0):
        return BashOperator(
            task_id=name,
            cwd=str(ROOT),
            bash_command=command,
            retries=retries,
            retry_delay=timedelta(seconds=15),
            do_xcom_push=False,
        )

    snapshot = stage("wait_for_snapshot", "make data", retries=2)
    validate = stage("validate", "make validate")
    transform = stage("transform", "make dbt-build")
    fit = stage("train", ".venv/bin/python -m diamond.train")
    score = stage("evaluate", "make evaluate")
    gate = stage("gate", "make gate")
    register = stage("register", "make register")
    snapshot >> validate >> transform >> fit >> score >> gate >> register
