.DEFAULT_GOAL := help
PY := .venv/bin/python
AF := .airflow-env/bin/airflow
export AIRFLOW_HOME := $(CURDIR)/.airflow
export AIRFLOW__CORE__DAGS_FOLDER := $(CURDIR)/dags
export AIRFLOW__CORE__LOAD_EXAMPLES := False
export DBT_SEND_ANONYMOUS_USAGE_STATS := false
export OMP_NUM_THREADS := 1
export OPENBLAS_NUM_THREADS := 1
export MKL_NUM_THREADS := 1
export LOKY_MAX_CPU_COUNT := 2
export DVC_SITE_CACHE_DIR ?= $(CURDIR)/.dvc/tmp/site-cache
export DIAMOND_CHAMPION_RECORD ?= $(CURDIR)/models/local-champion.json
API_PORT ?= 8000
BUNDLE ?= models/release
IMAGE ?= diamond-api:local
RELEASE ?= diamond-api:release
REVISION := $(shell git rev-parse --verify HEAD 2>/dev/null || echo unknown)

.PHONY: help install orchestration-install setup data validate dbt-build transform train evaluate gate register pipeline flow airflow api test lint bundle image release aks-check deploy monitoring-check recovery-check
help:
	@echo 'make setup -> make pipeline (or make flow) -> make api'
	@echo 'Checks: make lint test monitoring-check aks-check'

install:
	python3.12 -m venv .venv
	$(PY) -m pip install --require-hashes -r requirements.txt
	$(PY) -m pip install --no-build-isolation --no-deps -e .
	$(PY) -m pip check
	python3.12 -m venv .dbt-env
	.dbt-env/bin/python -m pip install --require-hashes -r requirements-dbt.txt

orchestration-install:
	python3.12 -m venv .airflow-env
	.airflow-env/bin/python -m pip install --require-hashes -r requirements-airflow.txt

setup: install orchestration-install
	$(MAKE) data

data:
	@test -s data/raw/diamonds.csv || $(PY) scripts/bootstrap_data.py

validate: data
	$(PY) -m diamond.validate

dbt-build:
	cd dbt && ../.dbt-env/bin/dbt build --profiles-dir . && ../.dbt-env/bin/python export.py

transform: validate
	$(MAKE) dbt-build

train: transform
	$(PY) -m diamond.train
	$(MAKE) evaluate

evaluate:
	$(PY) -m diamond.evaluate

gate:
	$(PY) scripts/quality_gate.py --champion models/champion.json --markdown models/gate.md

register:
	$(PY) -m diamond.register --scheduled

pipeline: train
	$(MAKE) gate
	$(MAKE) register

flow:
	$(AF) db migrate
	$(AF) dags test diamond_training

airflow:
	$(AF) standalone

api:
	$(PY) -m uvicorn api.app:app --host 127.0.0.1 --port $(API_PORT)

test: data
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check src api dags flows scripts tests dbt/export.py
	$(PY) -m black --check src api dags flows scripts tests dbt/export.py

bundle:
	$(PY) scripts/export_model.py "$(BUNDLE)"

image:
	docker build --platform linux/amd64 --build-arg GIT_REVISION=$(REVISION) -t "$(IMAGE)" .

release: image
	docker build --platform linux/amd64 -f docker/release.Dockerfile --build-arg BASE_IMAGE="$(IMAGE)" \
		--build-arg MODEL_VERSION=$$($(PY) -c "import json; print(json.load(open('$(BUNDLE)/model.json'))['model_version'])") \
		-t "$(RELEASE)" "$(BUNDLE)"

aks-check:
	@$(PY) scripts/render_aks.py example.azurecr.io/diamond-api@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa

deploy:
	bash scripts/deploy_aks.sh

monitoring-check:
	$(PY) scripts/check_monitoring.py

recovery-check:
	$(PY) -m scripts.check_retraining

.PHONY: serving-check
serving-check:
	$(PY) scripts/check_serving.py

.PHONY: mlflow
mlflow:
	.venv/bin/mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000
