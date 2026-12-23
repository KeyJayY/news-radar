SHELL := /bin/bash
PYTHON ?= python3.13
VENV ?= .venv313
PY := $(VENV)/bin/python
PORT ?= 8080

.PHONY: setup build dev test e2e check demo import login up down cloud-test proxy status plan
setup:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install -r requirements-dev.txt
	cd web && npm ci --no-fund --no-audit

build:
	cd web && npm run build

dev: build
	AUTO_IMPORT=1 $(PY) -m uvicorn api.main:app --host 127.0.0.1 --port $(PORT)

test:
	$(PY) -m pytest -q

e2e: build
	cd web && npm run e2e

check: test e2e

demo: build
	$(PY) -m uvicorn api.main:app --host 127.0.0.1 --port $(PORT)

import:
	$(PY) -c 'from api.main import Collector, open_store; print(Collector(open_store()).collect())'

login up down cloud-test proxy status plan:
	@bash scripts/cloud.sh $@

