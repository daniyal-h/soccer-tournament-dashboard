import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.api.v1.repositories import cache as cache_repo


def get_cache(db: Session, key: str) -> dict | None:
    entry = cache_repo.get_cache_entry(db, key)

    if not entry or entry.expires_at < datetime.now(UTC):
        return None

    return json.loads(entry.payload)


JsonPayload = dict[str, Any] | list[Any]


def set_cache(db: Session, key: str, payload: JsonPayload, expires_at: datetime) -> None:
    cache_repo.set_cache_entry(db, key, json.dumps(payload), expires_at)


def invalidate_cache(db: Session, key: str) -> None:
    cache_repo.invalidate_cache_entry(db, key)


def invalidate_cache_keys(db: Session, keys: list[str]) -> None:
    cache_repo.invalidate_cache_entries(db, keys)


# clear every entry whose key starts with the prefix, such as team_profile:{tournament_id}:
def invalidate_cache_prefix(db: Session, prefix: str) -> None:
    cache_repo.invalidate_cache_prefix(db, prefix)
