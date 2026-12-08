# -*- coding: utf-8 -*-
"""Keep English names unique without merging different registered names."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.all_models import Entity
from app.services.soft_delete import _active_entity_clause


def _label(value: Optional[str]) -> str:
    return str(value or "").strip()


def _key(value: Optional[str]) -> str:
    return _label(value).lower()


def name_en_taken(
    db: Session,
    *,
    project_id: int,
    episode_id: Optional[int],
    entity_type: str,
    name_en: str,
    exclude_id: Optional[int] = None,
) -> bool:
    """True when another active row in this project, episode, and type already uses this English name."""
    key = _key(name_en)
    if not key:
        return False
    query = db.query(Entity.id).filter(
        Entity.project_id == int(project_id),
        _active_entity_clause(),
        func.lower(func.trim(func.coalesce(Entity.type, ""))) == _key(entity_type),
        func.lower(func.trim(func.coalesce(Entity.name_en, ""))) == key,
    )
    if episode_id is None:
        query = query.filter(Entity.episode_id.is_(None))
    else:
        query = query.filter(Entity.episode_id == int(episode_id))
    if exclude_id is not None:
        query = query.filter(Entity.id != int(exclude_id))
    return query.first() is not None


def reserve_unique_name_en(
    db: Session,
    *,
    project_id: int,
    episode_id: Optional[int],
    entity_type: str,
    name: str,
    name_en: str,
    exclude_id: Optional[int] = None,
) -> str:
    """Return name_en. If another registered name already holds it, append this Chinese name."""
    raw = _label(name_en)
    if not raw:
        return ""
    zh = _label(name)
    scope = dict(
        project_id=project_id,
        episode_id=episode_id,
        entity_type=entity_type,
        exclude_id=exclude_id,
    )
    if not name_en_taken(db, name_en=raw, **scope):
        return raw
    stamped = f"{raw} {zh}".strip() if zh and _key(zh) not in _key(raw) else raw
    candidate = stamped
    serial = 2
    while name_en_taken(db, name_en=candidate, **scope):
        candidate = f"{stamped} {serial}".strip()
        serial += 1
        if serial > 30:
            break
    return candidate
