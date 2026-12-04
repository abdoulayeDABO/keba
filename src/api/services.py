"""Services d'administration : feedback, ingestion, évaluation."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from api.schemas import (
    EvalReport,
    EvalRequest,
    Feedback,
    FeedbackRequest,
    IngestReport,
)
from evaluation.retrieval_eval import hit_at_k, ndcg_at_k, reciprocal_rank
from ingestion.state import load_state


class FeedbackStore:
    def __init__(self) -> None:
        self._items: list[Feedback] = []
        self._lock = threading.Lock()

    def add(self, request: FeedbackRequest) -> Feedback:
        feedback = Feedback(
            feedback_id=str(uuid.uuid4()),
            answer_id=request.answer_id,
            rating=request.rating,
            created_at=datetime.now(timezone.utc),
        )
        with self._lock:
            self._items.append(feedback)
        return feedback

    def all(self) -> list[Feedback]:
        with self._lock:
            return list(self._items)


class IngestService:
    def __init__(
        self,
        *,
        raw_dir: str | Path = "data/raw",
        out_dir: str | Path = "data/processed",
        engine: str = "auto",
    ) -> None:
        self._raw_dir = Path(raw_dir)
        self._out_dir = Path(out_dir)
        self._engine = engine
        self._lock = threading.Lock()

    def run(self, *, force: bool = False, documents: list[str] | None = None) -> IngestReport:
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("Une ingestion est déjà en cours.")
        try:
            started_at = datetime.now(timezone.utc)
            command = [
                sys.executable,
                "scripts/build_index.py",
                "--engine",
                self._engine,
            ]
            if force:
                command.append("--force")
            environment = {**os.environ, "PYTHONPATH": "src"}
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                env=environment,
                check=False,
            )
            finished_at = datetime.now(timezone.utc)

            states = load_state(self._out_dir / "ingestion_state.json")
            selected = set(documents or [])
            done = [
                state
                for name, state in states.items()
                if state.status == "done" and (not selected or name in selected)
            ]
            errors: list[dict[str, str]] = []
            if result.returncode != 0:
                message = (result.stderr or result.stdout or "échec inconnu")[-500:]
                errors.append({"document": "*", "message": message})

            return IngestReport(
                started_at=started_at,
                finished_at=finished_at,
                documents_processed=len(done),
                documents_skipped=len(states) - len(done),
                articles=sum(state.articles for state in done),
                chunks=sum(state.chunks for state in done),
                errors=errors,
            )
        finally:
            self._lock.release()


class EvalService:
    def run(self, request: EvalRequest) -> EvalReport:
        path = Path(request.dataset)
        rows: list[dict[str, Any]] = []
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rows.append(json.loads(line))

        hit_at_k_values: dict[str, float] = {}
        ndcg_at_k_values: dict[str, float] = {}
        mrr_values: list[float] = []
        if rows:
            for k in request.k:
                hits = [
                    hit_at_k(row.get("relevant", []), row.get("retrieved", []), k)
                    for row in rows
                ]
                ndcg = [
                    ndcg_at_k(row.get("relevant", []), row.get("retrieved", []), k)
                    for row in rows
                ]
                hit_at_k_values[str(k)] = sum(hits) / len(hits)
                ndcg_at_k_values[str(k)] = sum(ndcg) / len(ndcg)
            mrr_values = [
                reciprocal_rank(row.get("relevant", []), row.get("retrieved", []))
                for row in rows
            ]

        return EvalReport(
            run_id=str(uuid.uuid4()),
            created_at=datetime.now(timezone.utc),
            config_snapshot={"dataset": request.dataset, "k": request.k},
            hit_at_k=hit_at_k_values,
            mrr=sum(mrr_values) / len(mrr_values) if mrr_values else 0.0,
            ndcg_at_k=ndcg_at_k_values,
        )
