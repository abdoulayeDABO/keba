from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import threading
import uuid
from datetime import UTC, datetime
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
    """Stockage SQLite des avis sur les réponses, persistant sur disque."""
    DB_PATH = Path("data/feedback.db")

    def __init__(self, db_path: str | Path | None = None) -> None:
        """Initialise la connexion SQLite et crée la table si nécessaire."""
        self._db_path = Path(db_path) if db_path is not None else self.DB_PATH
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS feedback ("
                "feedback_id TEXT PRIMARY KEY, "
                "answer_id TEXT NOT NULL, "
                "rating TEXT NOT NULL, "
                "created_at TEXT NOT NULL)"
            )

    def add(self, request: FeedbackRequest) -> Feedback:
        """Enregistre un nouvel avis et le retourne avec son identifiant."""
        feedback = Feedback(
            feedback_id=str(uuid.uuid4()),
            answer_id=request.answer_id,
            rating=request.rating,
            created_at=datetime.now(UTC),
        )
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO feedback (feedback_id, answer_id, rating, created_at) VALUES (?, ?, ?, ?)",
                (
                    feedback.feedback_id,
                    feedback.answer_id,
                    feedback.rating,
                    feedback.created_at.isoformat(),
                ),
            )
        return feedback

    def all(self) -> list[Feedback]:
        """Retourne la liste des avis enregistrés."""
        with self._lock:
            cursor = self._conn.execute(
                "SELECT feedback_id, answer_id, rating, created_at FROM feedback"
            )
            rows = cursor.fetchall()
        return [
            Feedback(
                feedback_id=row[0],
                answer_id=row[1],
                rating=row[2],
                created_at=datetime.fromisoformat(row[3]),
            )
            for row in rows
        ]


class IngestService:
    """Service lançant le script d'ingestion et rapportant son résultat."""
    def __init__(
        self,
        *,
        raw_dir: str | Path = "data/raw",
        out_dir: str | Path = "data/processed",
        engine: str = "auto",
    ) -> None:
        """Initialise le service avec les répertoires et le moteur d'ingestion."""
        self._raw_dir = Path(raw_dir)
        self._out_dir = Path(out_dir)
        self._engine = engine
        self._lock = threading.Lock()

    def run(self, *, force: bool = False, documents: list[str] | None = None) -> IngestReport:
        """Exécute l'ingestion de façon exclusive et retourne un rapport agrégé."""
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("Une ingestion est déjà en cours.")
        try:
            started_at = datetime.now(UTC)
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
            finished_at = datetime.now(UTC)

            states = load_state(self._out_dir / "ingestion_state.json")
            selected = set(documents or [])
            done = [
                state
                for state in states.values()
                if state.status == "done" and (not selected or state.document_id in selected)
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
    """Service calculant les métriques d'évaluation de la recherche."""
    def run(self, request: EvalRequest) -> EvalReport:
        """Évalue le jeu de données demandé et retourne un rapport de métriques."""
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
            created_at=datetime.now(UTC),
            config_snapshot={"dataset": request.dataset, "k": request.k},
            hit_at_k=hit_at_k_values,
            mrr=sum(mrr_values) / len(mrr_values) if mrr_values else 0.0,
            ndcg_at_k=ndcg_at_k_values,
        )
