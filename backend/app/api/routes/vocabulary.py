"""
Controlled vocabulary API: suggested brand merges and label groups, and
reviewer-approved brand aliases.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import require_role
from app.core.database import get_database
from app.models.user import Role, UserPublic
from app.services import vocabulary_store
from app.services.repository import PRODUCTS_COLLECTION
from app.services.vocabulary import brand_merge_suggestions, company_key, label_groups

router = APIRouter(prefix="/api/vocabulary", tags=["vocabulary"])

# Suggestions read identity and attribute labels only.
_PROJECTION = {"_id": 0, "identity.brand_name": 1, "identity.manufacturer_name": 1, "attributes.label": 1}


class AliasRequest(BaseModel):
    alias: str = Field(min_length=1, max_length=200, description="Spelling to replace, e.g. 'BlueRidge'")
    canonical: str = Field(min_length=1, max_length=200, description="Approved name, e.g. 'BlueRidge Pumps'")


def _database_or_503() -> Any:
    try:
        return get_database()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Database is not connected.") from exc


@router.get("/suggestions")
async def suggestions() -> dict[str, Any]:
    """Brand spellings that probably mean the same brand, and label spellings that were standardized."""
    database = _database_or_503()
    docs = [doc async for doc in database[PRODUCTS_COLLECTION].find({}, _PROJECTION)]
    approved = {a["alias_key"] for a in await _approved_keys()}
    brands = []
    for suggestion in brand_merge_suggestions(docs):
        pending = [v for v in suggestion.variants if v != suggestion.suggested and company_key(v) not in approved]
        if pending:
            brands.append({**suggestion.as_dict(), "pending_aliases": pending})
    return {"products_scanned": len(docs), "brands": brands, "labels": label_groups(docs)}


async def _approved_keys() -> list[dict[str, Any]]:
    cursor = get_database()[vocabulary_store.VOCABULARY_COLLECTION].find({"kind": "brand"}, {"_id": 0, "alias_key": 1})
    return [doc async for doc in cursor]


@router.get("/brands")
async def approved_brands() -> list[dict[str, Any]]:
    """Approved brand aliases, applied to every new run."""
    _database_or_503()
    return [{k: v for k, v in alias.items() if k != "alias_key"} for alias in await vocabulary_store.list_brand_aliases()]


@router.post("/brands", status_code=201)
async def approve_brand(
    request: AliasRequest,
    user: UserPublic | None = Depends(require_role(Role.REVIEWER)),
) -> dict[str, Any]:
    """Approve ``alias -> canonical``; stored products with that brand are updated and get a warning."""
    _database_or_503()
    try:
        return await vocabulary_store.approve_brand_alias(request.alias, request.canonical, user.email if user else None)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
