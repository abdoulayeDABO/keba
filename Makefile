.PHONY: install test lint format typecheck pre-commit ingest index eval

install:
	python -m pip install -r requirements.txt

test:
	PYTHONPATH=src python -m pytest

lint:
	ruff check .
	mypy --ignore-missing-imports src evaluation

format:
	ruff format .
	ruff check --fix .

typecheck:
	mypy --ignore-missing-imports src evaluation

pre-commit:
	pre-commit run --all-files

ingest:
	bash scripts/ingest_documents.sh

index:
	PYTHONPATH=src python scripts/build_index.py

eval:
	PYTHONPATH=src python scripts/run_eval.py
