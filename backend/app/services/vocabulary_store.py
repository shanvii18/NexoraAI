"""
Approved brand aliases in MongoDB (collection ``vocabulary``).

One document per alias: ``{kind: "brand", alias, alias_key, canonical,
approved_by, approved_at}``. The pipeline loads the map at the start of each
run; approving an alias also updates products already stored.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.database import get_database
from app.services.repository import PRODUCTS_COLLECTION
from app.services.vocabulary import company_key

VOCABULARY_COLLECTION = "vocabulary"


async def ensure_vocabulary_indexes() -> None:
    await get_database()[VOCABULARY_COLLECTION].create_index([("kind", 1), ("alias_key", 1)], unique=True)


async def load_brand_aliases() -> dict[str, str]:
    """``company_key(alias)`` -> canonical brand, for :func:`apply_brand_aliases`."""
    cursor = get_database()[VOCABULARY_COLLECTION].find({"kind": "brand"}, {"_id": 0, "alias_key": 1, "canonical": 1})
    return {doc["alias_key"]: doc["canonical"] async for doc in cursor}


async def list_brand_aliases() -> list[dict[str, Any]]:
    cursor = get_database()[VOCABULARY_COLLECTION].find({"kind": "brand"}, {"_id": 0}).sort("alias", 1)
    return [doc async for doc in cursor]


async def approve_brand_alias(alias: str, canonical: str, approved_by: str | None) -> dict[str, Any]:
    """
    Record ``alias -> canonical`` and apply it to stored products whose brand
    has the same comparison key. Returns the alias record and how many
    products changed.
    """
    alias, canonical = alias.strip(), canonical.strip()
    key = company_key(alias)
    if not key or not canonical:
        raise ValueError("Both the alias and the canonical brand are required.")
    if key == company_key(canonical) and alias == canonical:
        raise ValueError("The alias and the canonical brand are the same.")
    record = {
        "kind": "brand",
        "alias": alias,
        "alias_key": key,
        "canonical": canonical,
        "approved_by": approved_by,
        "approved_at": datetime.now(timezone.utc),
    }
    database = get_database()
    await database[VOCABULARY_COLLECTION].replace_one({"kind": "brand", "alias_key": key}, record, upsert=True)

    products = database[PRODUCTS_COLLECTION]
    updated = 0
    async for doc in products.find({"identity.brand_name": {"$nin": [None, "", canonical]}}, {"product_id": 1, "identity.brand_name": 1}):
        brand = doc["identity"]["brand_name"]
        if company_key(brand) != key:
            continue
        note = f"Brand '{brand}' standardized to '{canonical}' (approved vocabulary)"
        result = await products.update_one(
            {"product_id": doc["product_id"]},
            {"$set": {"identity.brand_name": canonical}, "$addToSet": {"quality.warnings": note}},
        )
        updated += result.modified_count
    record.pop("alias_key")
    return {"alias": record, "products_updated": updated}
