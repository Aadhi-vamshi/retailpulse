PYTHON ?= python
VENV ?= .venv
ifeq ($(OS),Windows_NT)
	PY := $(VENV)/Scripts/python.exe
	RUFF := $(VENV)/Scripts/ruff.exe
else
	PY := $(VENV)/bin/python
	RUFF := $(VENV)/bin/ruff
endif

.PHONY: help venv install pipeline test lint format app docker-build docker-run docker-stop docs clean

help:
	@echo "RetailPulse targets"
	@echo "  venv          Create the local virtual environment"
	@echo "  install       Install runtime and development dependencies"
	@echo "  pipeline      Rebuild DuckDB models, artifacts, anomalies and benchmark"
	@echo "  test          Run the pytest suite"
	@echo "  lint          Run Ruff"
	@echo "  format        Auto-fix Ruff findings"
	@echo "  app           Launch the Streamlit app"
	@echo "  docker-build  Build the container image"
	@echo "  docker-run    Run the container on port 8501"
	@echo "  docs          Regenerate diagrams and the executive PDF"
	@echo "  clean         Remove caches (never touches raw data)"

venv:
	$(PYTHON) -m venv $(VENV)

install: venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements-dev.txt

pipeline:
	$(PY) -m retailpulse.pipeline

test:
	$(PY) -m pytest -q

lint:
	$(RUFF) check src app tests

format:
	$(RUFF) check src app tests --fix

app:
	$(PY) -m streamlit run app/streamlit_app.py

docker-build:
	docker build -t retailpulse:1.0.0 .

docker-run:
	docker run --rm -p 8501:8501 --name retailpulse retailpulse:1.0.0

docker-stop:
	docker stop retailpulse

docs:
	$(PY) docs/build_docs.py

clean:
	$(PY) -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in map(pathlib.Path, ['.pytest_cache', '.ruff_cache', 'src/retailpulse/__pycache__', 'tests/__pycache__', 'app/__pycache__'])]"
