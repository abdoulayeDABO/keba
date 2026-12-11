"""Route du catalogue des codes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from api.deps import get_catalog
from api.schemas import CodeInfo

router = APIRouter(tags=["catalog"])


@router.get("/codes", response_model=list[CodeInfo])
def list_codes(catalog: list[CodeInfo] = Depends(get_catalog)) -> list[CodeInfo]:
    """Retourne le catalogue des codes juridiques disponibles."""
    return catalog
