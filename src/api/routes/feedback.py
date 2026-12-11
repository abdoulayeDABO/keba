"""Route de feedback."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from api.deps import get_feedback_store
from api.schemas import Feedback, FeedbackRequest
from api.services import FeedbackStore

router = APIRouter(tags=["feedback"])


@router.post("/feedback", response_model=Feedback, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackRequest,
    store: FeedbackStore = Depends(get_feedback_store),
) -> Feedback:
    """Enregistre l'avis envoyé et retourne l'avis créé."""
    return store.add(payload)
