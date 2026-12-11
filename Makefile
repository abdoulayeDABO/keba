.PHONY: install test lint format typecheck pre-commit ingest index bm25 vectors eval eval-bm25 eval-generation eval-generation-judge serve serve-hybrid docker-test docker-prod docker-down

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

bm25:
	PYTHONPATH=src python scripts/build_index.py --bm25

vectors:
	PYTHONPATH=src python scripts/build_index.py --embed --store chroma --bm25

eval:
	PYTHONPATH=src python scripts/run_eval.py --dataset evaluation/dataset.jsonl --retriever hybrid --top-k 20

eval-bm25:
	PYTHONPATH=src python scripts/run_eval.py --dataset evaluation/dataset.jsonl --retriever bm25 --top-k 20

eval-generation:
	PYTHONPATH=src python scripts/run_generation_eval.py

eval-generation-judge:
	PYTHONPATH=src python scripts/run_generation_eval.py --judge --judge-model $${JUDGE_MODEL:?definir JUDGE_MODEL}

serve:
	APP_ENV=test PYTHONPATH=src python -m uvicorn api.app:app --reload --port 8000

serve-hybrid:
	APP_ENV=test RETRIEVAL_MODE=hybrid PYTHONPATH=src python -m uvicorn api.app:app --reload --port 8000

docker-test:
	docker compose --env-file .env up --build

docker-prod:
	docker compose -f compose.yml -f compose.prod.yml --env-file .env.prod up -d --build

docker-down:
	docker compose --env-file .env down
