# -*- coding: utf-8 -*-
"""After 现场编排, render one white model per main environment without blocking staging.

The room script is read from the opening. Characters and props from 【白模测算】
are appended at the locked meters. Blender renders that same room; each view
only changes the camera. A text model is the fallback when the opening cannot
be read.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import logging
import math
import os
import re
import uuid
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger(__name__)

_BLOCK_RE = re.compile(r"【白模测算】([\s\S]*?)【/白模测算】")
_COMPASS = {"东", "南", "西", "北", "上"}
_WAIT_TRIES = 24
_WAIT_SECONDS = 5.0


def _compass(fields: Dict[str, str]) -> str:
    for key in ("罗盘朝向", "朝向"):
        token = str(fields.get(key) or "").strip()
        if token in _COMPASS:
            return token
    return ""


def white_model_groups(text: str) -> List[Dict[str, Any]]:
    """Opening boxes for each 环境= block. People and props stay with that room."""
    from app.services.script_analysis_flow.framing_visibility import _box_from, _fields, parse_framing

    groups: List[Dict[str, Any]] = []
    current: Optional[Dict[str, Any]] = None

    def ensure() -> Dict[str, Any]:
        nonlocal current
        if current is None:
            current = {"name": "", "fixtures": [], "people": [], "props": [], "shapes": {}}
            groups.append(current)
        return current

    for block in _BLOCK_RE.findall(str(text or "")):
        for raw in block.splitlines():
            fields = _fields(raw)
            if not fields:
                continue
            for kind in ("具", "人", "件"):
                if kind in fields:
                    continue
                glued = next((key for key in fields if key.endswith(kind)), "")
                if glued:
                    fields[kind] = fields[glued]
            if "环境" in fields and (current is None or str(current.get("name") or "") != str(fields.get("环境") or "").strip()):
                current = {
                    "name": str(fields.get("环境") or "").strip(),
                    "fixtures": [],
                    "people": [],
                    "props": [],
                    "shapes": {},
                }
                groups.append(current)
                if not any(key in fields for key in ("具", "人", "件")):
                    continue
            beat = str(fields.get("拍") or "开场").strip() or "开场"
            for kind, bucket in (("具", "fixtures"), ("人", "people"), ("件", "props")):
                if kind not in fields:
                    continue
                shape_token = ""
                if kind in {"具", "件"}:
                    shape_token = str(fields.get("形体") or "").strip()
                    if shape_token not in _SHAPE_WORDS:
                        shape_token = ""
                    label = str(fields.get(kind) or "").strip()
                    if kind == "具" and label and shape_token:
                        ensure()["shapes"][label] = shape_token
                if kind != "具" and beat not in {"开场", ""}:
                    continue
                box = _box_from(kind, fields)
                if box is None:
                    continue
                box["face"] = _compass(fields)
                if shape_token:
                    box["shape"] = shape_token
                ensure()[bucket].append(box)
    if len(groups) == 1 and not groups[0]["people"] and not groups[0]["props"]:
        parsed = parse_framing(text)
        extra = [
            box
            for box in parsed.get("boxes") or []
            if box.get("kind") in {"人", "件"} and str(box.get("beat") or "开场") in {"开场", ""}
        ]
        if not extra:
            for rows in (parsed.get("beat_boxes") or {}).values():
                extra = [box for box in rows if box.get("kind") in {"人", "件"}]
                if extra:
                    break
        for box in extra:
            bucket = "people" if box.get("kind") == "人" else "props"
            groups[0][bucket].append(box)
    return [
        group
        for group in groups
        if group["name"] or group["fixtures"] or group["people"] or group["props"]
    ]


def _group_name(group: Dict[str, Any], main_names: Sequence[str]) -> str:
    name = str(group.get("name") or "").strip()
    if name:
        return name
    names = [str(item or "").strip() for item in main_names if str(item or "").strip()]
    if len(names) == 1:
        return names[0]
    return ""


def _fixture_opening(fixtures: Sequence[Dict[str, Any]]) -> str:
    lines = ["【白模测算】"]
    for box in fixtures:
        lines.append(
            "具={name}｜东={east}｜北={north}｜底={bottom}｜沿东={along_east}｜沿北={along_north}｜高={height}".format(
                name=box.get("name") or "",
                east=box.get("east") or 0,
                north=box.get("north") or 0,
                bottom=box.get("bottom") or 0,
                along_east=box.get("along_east") or 0.4,
                along_north=box.get("along_north") or 0.4,
                height=box.get("height") or 0.2,
            )
        )
    return "\n".join(lines) if len(lines) > 1 else ""


def schedule_scene_white_model(
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    user_id: int,
    username: str,
    framing_text: str,
    main_names: Sequence[str],
) -> None:
    """Start the white-model job and return. Staging does not wait."""
    if int(project_id or 0) <= 0 or int(user_id or 0) <= 0:
        return
    groups = white_model_groups(framing_text)
    if not groups:
        logger.info("[scene_white_model] skip scene=%s no boxes", scene_id or "-")
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.info("[scene_white_model] skip scene=%s no running loop", scene_id or "-")
        return
    task = loop.create_task(
        run_scene_white_model(
            project_id=int(project_id),
            episode_id=int(episode_id or 0),
            scene_id=str(scene_id or ""),
            user_id=int(user_id),
            username=str(username or ""),
            groups=groups,
            main_names=list(main_names or []),
        )
    )

    def _done(done: asyncio.Task) -> None:
        try:
            exc = done.exception()
        except asyncio.CancelledError:
            return
        if exc:
            logger.warning("[scene_white_model] scene=%s err=%s", scene_id or "-", exc)

    task.add_done_callback(_done)
    logger.info(
        "[scene_white_model] scheduled scene=%s groups=%s",
        scene_id or "-",
        len(groups),
    )


_CELL_BY_ANGLE = {0: "左上", 90: "右上", 180: "左下", 270: "右下"}


def _quad_cell_url(entity: Any, angle: int) -> str:
    if entity is None:
        return ""
    import json

    from app.services.script_analysis_flow.derived_env_ingest import _quad_cell_record
    from app.services.script_analysis_flow.environment_consistency import attrs_of

    record = _quad_cell_record(attrs_of(entity))
    cells = record.get("cells")
    if isinstance(cells, str) and cells.strip():
        try:
            cells = json.loads(cells)
        except json.JSONDecodeError:
            cells = None
    if not isinstance(cells, dict):
        return ""
    value = cells.get(_CELL_BY_ANGLE.get(int(angle), ""))
    if isinstance(value, dict):
        value = value.get("url") or value.get("image_url") or value.get("href")
    return str(value or "").strip()


def _find_named_environment(db: Any, project_id: int, name: str) -> Any:
    from app.models.all_models import Entity
    from app.services.script_analysis_flow.environment_consistency import is_environment_entity
    from app.services.script_analysis_flow.environment_reuse import normalize_environment_name
    from app.services.soft_delete import _active_entity_clause

    key = normalize_environment_name(name)
    if not key:
        return None
    rows = (
        db.query(Entity)
        .filter(Entity.project_id == int(project_id), _active_entity_clause())
        .all()
    )
    found = None
    for row in rows:
        if not is_environment_entity(row):
            continue
        if normalize_environment_name(getattr(row, "name", "")) != key:
            continue
        if str(getattr(row, "image_url", "") or "").strip():
            return row
        found = row
    return found


def derived_environment_image_url(db: Any, project_id: int, name: str, angle: int, main_entity: Any = None) -> str:
    """The picture of this derived view. A cropped cell wins over the four-grid sheet."""
    row = _find_named_environment(db, int(project_id), name)
    cell = _quad_cell_url(row, angle) or _quad_cell_url(main_entity, angle)
    if cell:
        return cell
    return str(getattr(row, "image_url", "") or "").strip() if row is not None else ""


def _find_main_environment(db: Any, project_id: int, name: str) -> Any:
    from app.models.all_models import Entity
    from app.services.script_analysis_flow.environment_consistency import is_main_environment_entity
    from app.services.script_analysis_flow.environment_reuse import normalize_environment_name
    from app.services.soft_delete import _active_entity_clause

    key = normalize_environment_name(name)
    if not key:
        return None
    rows = (
        db.query(Entity)
        .filter(Entity.project_id == int(project_id), _active_entity_clause())
        .all()
    )
    for row in rows:
        if not is_main_environment_entity(row):
            continue
        if normalize_environment_name(getattr(row, "name", "")) == key:
            return row
    return None


async def _wait_opening(project_id: int, name: str) -> tuple[int, str]:
    from app.db.session import SessionLocal
    from app.services.script_analysis_flow.environment_consistency import main_environment_opening_text

    found_id = 0
    opening = ""
    for _ in range(_WAIT_TRIES):
        db = SessionLocal()
        try:
            entity = _find_main_environment(db, project_id, name)
            if entity is not None:
                found_id = int(entity.id)
                opening = str(main_environment_opening_text(entity) or "").strip()
                if opening:
                    return found_id, opening
        finally:
            db.close()
        await asyncio.sleep(_WAIT_SECONDS)
    return found_id, opening


def _upload_layout_bytes(binary: bytes, user_id: int, suffix: str = "png", content_type: str = "image/png") -> str:
    from app.core.config import settings
    from app.services.oss_storage_service import oss_storage_service

    filename = f"env_layout_{uuid.uuid4().hex[:16]}.{suffix}"
    uploaded = oss_storage_service.upload_bytes(
        binary,
        user_id=int(user_id),
        filename=filename,
        content_type=content_type,
        category="generated",
        cache_control="public, max-age=31536000",
    )
    url = str((uploaded or {}).get("url") or "").strip()
    if url:
        return url
    user_dir = os.path.join(settings.UPLOAD_DIR, str(user_id))
    if not os.path.isabs(user_dir):
        user_dir = os.path.abspath(user_dir)
    os.makedirs(user_dir, exist_ok=True)
    with open(os.path.join(user_dir, filename), "wb") as handle:
        handle.write(binary)
    relative = f"/uploads/{user_id}/{filename}"
    external = str(getattr(settings, "RENDER_EXTERNAL_URL", "") or "").rstrip("/")
    return f"{external}{relative}" if external else relative


def _store_layout(
    db: Any,
    entity: Any,
    binary: bytes,
    boxes: Sequence[Any],
    user_id: int,
    script: str = "",
    opening_digest: str = "",
    plate: bytes = b"",
    control: bytes = b"",
    line: bytes = b"",
) -> str:
    from sqlalchemy.orm.attributes import flag_modified

    from app.services.script_analysis_flow.environment_layout import layout_box_records

    url = _upload_layout_bytes(binary, int(user_id))
    attrs = dict(entity.custom_attributes) if isinstance(entity.custom_attributes, dict) else {}
    from app.services.script_analysis_flow.layout_style_control import mark_style_paint

    attrs["layout_image_url"] = url
    attrs["layout_boxes"] = layout_box_records(boxes)
    if plate:
        attrs["layout_plate_url"] = _upload_layout_bytes(plate, int(user_id))
    if control:
        attrs["layout_control_url"] = _upload_layout_bytes(control, int(user_id))
    if line:
        attrs["layout_line_url"] = _upload_layout_bytes(line, int(user_id))
    mark_style_paint(attrs)
    if str(script or "").strip():
        attrs["layout_script"] = str(script).strip()
    if str(opening_digest or "").strip():
        attrs["layout_opening_digest"] = str(opening_digest).strip()
    entity.custom_attributes = attrs
    flag_modified(entity, "custom_attributes")
    db.commit()
    return url


def _fallback_script(fixtures: Sequence[Dict[str, Any]], occupants: str) -> str:
    from app.services.script_analysis_flow.environment_layout import merge_occupant_script

    lines = ["FOCAL_MM = 35"]
    for box in fixtures:
        name = str(box.get("name") or "").strip()
        if not name:
            continue
        lines.append(
            "mass({name}, \"furniture\", east={east}, north={north}, along_east={along_east}, along_north={along_north}, height={height}, bottom={bottom})".format(
                name=json_name(name),
                east=_num(box.get("east")),
                north=_num(box.get("north")),
                along_east=_num(box.get("along_east"), 0.4),
                along_north=_num(box.get("along_north"), 0.4),
                height=_num(box.get("height"), 0.2),
                bottom=_num(box.get("bottom")),
            )
        )
    body = "\n".join(lines)
    if body.count("mass(") == 0 and not str(occupants or "").strip():
        return ""
    return merge_occupant_script(body, occupants)


_SHAPE_WORDS = {"座", "榻", "案", "柜", "柱", "灯", "屏", "门", "窗", "墙", "地", "顶", "坡", "体"}
_POSE_WORDS = {"站", "坐", "卧"}
_FACE_WORDS = {"东", "南", "西", "北", "上"}
_MASS_NAME = re.compile(r"""^mass\(\s*(?P<quote>["'])(?P<name>.*?)(?P=quote)""")


def apply_returned_forms(script: str, forms: Dict[str, Dict[str, str]]) -> str:
    """Stamp shape, pose and facing the layout returned. Match the registered name."""
    import json

    wanted: Dict[str, Dict[str, str]] = {}
    for name, row in (forms or {}).items():
        label = str(name or "").strip()
        if not label or not isinstance(row, dict):
            continue
        kept: Dict[str, str] = {}
        shape = str(row.get("shape") or "").strip()
        pose = str(row.get("pose") or "").strip()
        face = str(row.get("face") or "").strip()
        if pose == "躺":
            pose = "卧"
        if shape in _SHAPE_WORDS:
            kept["shape"] = shape
        if pose in _POSE_WORDS:
            kept["pose"] = pose
        if face in _FACE_WORDS:
            kept["face"] = face
        if kept:
            wanted[label] = kept
    if not wanted:
        return str(script or "")
    lines: List[str] = []
    for raw in str(script or "").splitlines():
        found = _MASS_NAME.match(raw.strip())
        row = wanted.get(found.group("name")) if found else None
        stripped = raw.strip()
        if not row or not stripped.endswith(")"):
            lines.append(raw)
            continue
        extra = []
        for key in ("shape", "pose", "face"):
            token = row.get(key) or ""
            if token and f"{key}=" not in stripped:
                extra.append(f"{key}=" + json.dumps(token, ensure_ascii=False))
        if not extra:
            lines.append(raw)
            continue
        lines.append(stripped[:-1] + ", " + ", ".join(extra) + ")")
    return "\n".join(lines)


def forms_from_fixtures(fixtures: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, str]]:
    """Shape and facing already locked on each fixture. The plate camera reads these, not the registered name."""
    forms: Dict[str, Dict[str, str]] = {}
    for box in fixtures or []:
        label = str(box.get("name") or "").strip()
        if not label:
            continue
        row: Dict[str, str] = {}
        shape = str(box.get("shape") or "").strip()
        face = str(box.get("face") or "").strip()
        if shape:
            row["shape"] = shape
        if face:
            row["face"] = face
        if row:
            forms[label] = row
    return forms


def apply_asset_shapes(script: str) -> str:
    """Stamp the form this line's kind already carries. A shared name does not copy the floor onto the chair."""
    lines: List[str] = []
    for raw in str(script or "").splitlines():
        found = _MASS_KIND.match(raw.strip())
        stripped = raw.strip()
        if found is None or "shape=" in raw or not stripped.endswith(")"):
            lines.append(raw)
            continue
        token = _KIND_FORM.get(found.group("kind")) or ""
        if not token:
            lines.append(raw)
            continue
        lines.append(stripped[:-1] + f', shape="{token}")')
    return "\n".join(lines)


def apply_returned_shapes(script: str, shapes: Dict[str, str]) -> str:
    """Stamp the shape the physical layout already reasoned. Match the registered name, not a word in it."""
    return apply_returned_forms(script, {str(name): {"shape": str(token)} for name, token in (shapes or {}).items()})


_SHAPE_KIND = {
    "案": {"furniture"},
    "座": {"furniture"},
    "榻": {"furniture"},
    "柜": {"furniture"},
    "柱": {"furniture"},
    "灯": {"lamp", "furniture"},
    "屏": {"screen", "furniture"},
    "门": {"door"},
    "窗": {"window"},
    "墙": {"wall"},
    "地": {"floor"},
    "顶": {"ceiling"},
    "坡": {"floor"},
    "体": {"furniture", "prop"},
}
_KIND_FORM = {
    "door": "门",
    "window": "窗",
    "lamp": "灯",
    "screen": "屏",
    "wall": "墙",
    "floor": "地",
    "ceiling": "顶",
}
_MASS_KIND = re.compile(
    r"""^mass\(\s*(?P<q>["'])(?P<name>.*?)(?P=q)\s*,\s*(?P<q2>["'])(?P<kind>[^"']+)(?P=q2)"""
)
_MASS_EAST = re.compile(r"\beast=(-?\d+(?:\.\d+)?)")
_MASS_NORTH = re.compile(r"\bnorth=(-?\d+(?:\.\d+)?)")
_MASS_ALONG_EAST = re.compile(r"\balong_east=(-?\d+(?:\.\d+)?)")
_MASS_ALONG_NORTH = re.compile(r"\balong_north=(-?\d+(?:\.\d+)?)")
_MASS_HEIGHT = re.compile(r"\bheight=(-?\d+(?:\.\d+)?)")
_MASS_BOTTOM = re.compile(r"\bbottom=(-?\d+(?:\.\d+)?)")
_STRUCTURAL_KIND = {"floor", "ceiling", "wall", "door", "window"}


def _mass_number(pattern: re.Pattern, line: str) -> Optional[float]:
    found = pattern.search(line)
    if found is None:
        return None
    try:
        return float(found.group(1))
    except ValueError:
        return None


_PLACE_KEYS = ("east", "north", "along_east", "along_north", "height", "bottom")


def _replace_mass_number(line: str, key: str, value: Any) -> str:
    return re.sub(
        rf"\b{key}=(?:-?\d+(?:\.\d+)?)",
        f"{key}={_num(value)}",
        line,
        count=1,
    )


def apply_fixture_places(script: str, fixtures: Sequence[Dict[str, Any]]) -> str:
    """Move a named mass onto the box 【白模测算】 already locked. The design script keeps the rest.

    A floor, ceiling, wall, door, or window keeps the meters already on its own line.
    A screen sitting on a moved table keeps that offset and moves with the table.
    """
    by_name: Dict[str, Dict[str, Any]] = {}
    for box in fixtures or []:
        label = str(box.get("name") or "").strip()
        if label:
            by_name[label] = box
    if not by_name:
        return str(script or "")
    lines: List[str] = []
    moves: List[Dict[str, float]] = []
    for raw in str(script or "").splitlines():
        found = _MASS_KIND.match(raw.strip())
        if found is None or found.group("name") not in by_name or found.group("kind") in _STRUCTURAL_KIND:
            lines.append(raw)
            continue
        box = by_name[found.group("name")]
        old_east = _mass_number(_MASS_EAST, raw)
        old_north = _mass_number(_MASS_NORTH, raw)
        line = raw
        for key in _PLACE_KEYS:
            if box.get(key) is None:
                continue
            line = _replace_mass_number(line, key, box.get(key))
        face = str(box.get("face") or "").strip()
        if face and re.search(r'\bface="', line):
            line = re.sub(r'\bface="[^"]*"', f'face="{face}"', line, count=1)
        new_east = _mass_number(_MASS_EAST, line)
        new_north = _mass_number(_MASS_NORTH, line)
        if (
            found.group("kind") == "furniture"
            and old_east is not None
            and old_north is not None
            and new_east is not None
            and new_north is not None
            and (abs(new_east - old_east) > 0.001 or abs(new_north - old_north) > 0.001)
        ):
            along_east = _mass_number(_MASS_ALONG_EAST, raw) or 0.0
            along_north = _mass_number(_MASS_ALONG_NORTH, raw) or 0.0
            bottom = _mass_number(_MASS_BOTTOM, raw) or 0.0
            height = _mass_number(_MASS_HEIGHT, raw) or 0.0
            moves.append(
                {
                    "east": old_east,
                    "north": old_north,
                    "along_east": along_east,
                    "along_north": along_north,
                    "top": bottom + height,
                    "de": new_east - old_east,
                    "dn": new_north - old_north,
                }
            )
        lines.append(line)
    if not moves:
        return "\n".join(lines)
    shifted: List[str] = []
    for raw in lines:
        found = _MASS_KIND.match(raw.strip())
        if found is None or found.group("kind") != "screen" or found.group("name") in by_name:
            shifted.append(raw)
            continue
        east = _mass_number(_MASS_EAST, raw)
        north = _mass_number(_MASS_NORTH, raw)
        bottom = _mass_number(_MASS_BOTTOM, raw)
        if east is None or north is None or bottom is None:
            shifted.append(raw)
            continue
        host: Optional[Dict[str, float]] = None
        best = 1e9
        for move in moves:
            if abs(east - move["east"]) > move["along_east"] / 2 + 0.05:
                continue
            if abs(north - move["north"]) > move["along_north"] / 2 + 0.05:
                continue
            gap = abs(bottom - move["top"])
            if gap > 0.2 or gap >= best:
                continue
            best = gap
            host = move
        if host is None:
            shifted.append(raw)
            continue
        line = _replace_mass_number(raw, "east", east + host["de"])
        shifted.append(_replace_mass_number(line, "north", north + host["dn"]))
    return "\n".join(shifted)


def lock_structural_shapes(script: str) -> str:
    """A floor, wall, door, window, or ceiling keeps the form of that kind."""
    lines: List[str] = []
    for raw in str(script or "").splitlines():
        found = _MASS_KIND.match(raw.strip())
        token = _KIND_FORM.get(found.group("kind")) if found else ""
        if not found or found.group("kind") not in _STRUCTURAL_KIND or not token:
            lines.append(raw)
            continue
        line = raw
        if re.search(r'\bshape="', line):
            line = re.sub(r'\bshape="[^"]*"', f'shape="{token}"', line, count=1)
        elif line.strip().endswith(")"):
            line = line.strip()[:-1] + f', shape="{token}")'
        lines.append(line)
    return "\n".join(lines)


def apply_shapes_at_place(script: str, fixtures: Sequence[Dict[str, Any]]) -> str:
    """Stamp a locked 形体 onto the mass at the same place. A door, window, lamp, or screen keeps that form."""
    placed = []
    for box in fixtures or []:
        token = str(box.get("shape") or "").strip()
        if token not in _SHAPE_WORDS:
            continue
        try:
            east = float(box.get("east"))
            north = float(box.get("north"))
        except (TypeError, ValueError):
            continue
        placed.append((len(placed), token, east, north))
    forms: Dict[str, Dict[str, str]] = {}
    rows = []
    for raw in str(script or "").splitlines():
        found = _MASS_KIND.match(raw.strip())
        if found is None or "shape=" in raw:
            continue
        east = _mass_number(_MASS_EAST, raw)
        north = _mass_number(_MASS_NORTH, raw)
        if east is None or north is None:
            continue
        rows.append((found.group("name"), found.group("kind"), east, north))
    used = set()
    pairs = []
    for index, (name, kind, east, north) in enumerate(rows):
        for place, token, fx, fy in placed:
            if kind not in _SHAPE_KIND.get(token, ()):
                continue
            gap = ((east - fx) ** 2 + (north - fy) ** 2) ** 0.5
            if gap <= 0.6:
                pairs.append((gap, index, place, name, token))
    pairs.sort()
    claimed = set()
    for _gap, index, place, name, token in pairs:
        if index in used or place in claimed:
            continue
        used.add(index)
        claimed.add(place)
        forms[name] = {"shape": token}
    for index, (name, kind, _east, _north) in enumerate(rows):
        if index in used or name in forms:
            continue
        token = _KIND_FORM.get(kind) or ""
        if token:
            forms[name] = {"shape": token}
    if not forms:
        return str(script or "")
    return apply_returned_forms(script, forms)


def json_name(name: str) -> str:
    import json

    return json.dumps(name, ensure_ascii=False)


def _num(value: Any, default: float = 0.0) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text or "0"


async def _render_group(
    *,
    project_id: int,
    user_id: int,
    username: str,
    name: str,
    opening: str,
    occupants: str,
    fixtures: Sequence[Dict[str, Any]],
    entity_id: int,
    views: Optional[Sequence[str]] = None,
    view_images: Optional[Dict[str, str]] = None,
    animate_prompt: str = "",
    animate_seconds: float = 4.0,
) -> Dict[str, Any]:
    from app.db.session import SessionLocal
    from app.models.all_models import User
    from app.services.billing_service import billing_service
    from app.services.llm_service import llm_service
    from app.services.model_invocation_billing import (
        _cancel_reservation_quietly,
        _finalize_model_invocation_billing,
    )
    from app.services.script_analysis_flow.environment_layout import (
        LayoutError,
        apply_facing,
        apply_ground_name,
        apply_screens,
        boxes_from_layout_script,
        layout_messages,
        layout_script_from_model_text,
        layout_script_gaps,
        merge_occupant_script,
    )
    from app.services.script_analysis_flow.environment_layout_blender import (
        LayoutRenderError,
        render_layout_bundle,
        render_white_model,
    )
    from app.services.script_analysis_llm_config import _resolve_script_analysis_dropdown_llm_config

    db = SessionLocal()
    reservation_tx_id: Optional[int] = None
    chosen_views = []
    for item in views or []:
        view = str(item or "").strip().lower()
        if view and view not in chosen_views:
            chosen_views.append(view)
    pictures: Dict[str, str] = {}
    for view, url in (view_images or {}).items():
        key = str(view or "").strip().lower()
        link = str(url or "").strip()
        if key and link:
            pictures[key] = link

    def view_picture_list() -> List[str]:
        found: List[str] = []
        for view in chosen_views:
            link = pictures.get(view, "")
            if link and link not in found:
                found.append(link)
        return found
    try:
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user is None:
            logger.info("[scene_white_model] skip name=%s no user", name)
            return {"name": name, "entity_id": int(entity_id), "image_url": "", "error": "没有用户"}
        prebuilt = ""
        if str(opening or "").strip() and not view_picture_list():
            try:
                from app.services.script_analysis_flow.environment_layout import script_from_opening

                prebuilt = script_from_opening(opening)
            except LayoutError:
                prebuilt = ""
        room_text = "" if view_picture_list() else opening
        provider = ""
        model = ""
        selected_dropdown_id = None
        call_config: Dict[str, Any] = {}
        response: Dict[str, Any] = {}
        usage: Dict[str, Any] = {}
        need_model = (not prebuilt) or bool(str(animate_prompt or "").strip())
        if not need_model:
            db.close()
            db = None
        else:
            llm_config, selected_dropdown_id, _, _ = _resolve_script_analysis_dropdown_llm_config(
                db,
                int(user_id),
                "script_analysis",
                None,
                context="environment_layout",
            )
            provider = str(llm_config.get("provider") or "").strip()
            model = str(llm_config.get("model") or "").strip()
            if not provider or not model:
                if not prebuilt:
                    logger.info("[scene_white_model] skip name=%s no model", name)
                    return {"name": name, "entity_id": int(entity_id), "image_url": "", "error": "没有可用模型"}
                need_model = False
                provider = ""
                model = ""
                db.close()
                db = None
            else:
                raw_config = llm_config.get("config")
                api_config = dict(raw_config) if isinstance(raw_config, dict) else {}
                messages = layout_messages(room_text, occupants=occupants, images=view_picture_list())
                call_config = {
                    "provider": provider,
                    "api_key": str(llm_config.get("api_key") or "").strip() or None,
                    "base_url": str(llm_config.get("base_url") or "").strip() or None,
                    "model": model,
                    "config": {
                        **api_config,
                        "__resolved_user_id": int(user_id),
                        "__resolved_user_name": username,
                        "__resolved_project_id": int(project_id),
                        "__resolved_action": "环境布局",
                        "__selected_system_api_id": selected_dropdown_id,
                    },
                }
                if billing_service.is_token_pricing(db, "analysis_character", provider, model):
                    estimate = billing_service.estimate_reserve_tokens_from_messages(messages)
                    est_input = int(estimate.get("input_tokens", 0) or 0)
                    est_output = int(math.ceil(float(est_input) * billing_service.RESERVE_OUTPUT_RATIO)) if est_input > 0 else 0
                    reservation = billing_service.reserve_credits(
                        db,
                        int(user_id),
                        "analysis_character",
                        provider,
                        model,
                        {
                            "item": "environment_layout",
                            "estimation_method": "prompt_tokens_ratio",
                            "estimated_output_ratio": billing_service.RESERVE_OUTPUT_RATIO,
                            "input_tokens": est_input,
                            "output_tokens": est_output,
                            "total_tokens": int(est_input + est_output),
                        },
                    )
                    try:
                        reservation_tx_id = int(getattr(reservation, "id", 0) or 0) or None
                    except Exception:
                        reservation_tx_id = None
                else:
                    cost = billing_service.estimate_cost(db, "analysis_character", provider, model)
                    billing_service.check_can_proceed(user, cost)
                db.close()
                db = None

        def read_layout(content: str) -> tuple[str, list]:
            script_text, layout_boxes = layout_script_from_model_text(content)
            if str(room_text or "").strip():
                gap = layout_script_gaps(room_text, layout_boxes)
                if gap:
                    raise LayoutError(gap)
                script_text = apply_ground_name(
                    apply_screens(apply_facing(script_text, room_text), room_text),
                    room_text,
                )
            elif view_picture_list():
                from app.services.script_analysis_flow.environment_layout import image_room_gaps

                gap = image_room_gaps(layout_boxes)
                if gap:
                    raise LayoutError(gap)
            script_text = merge_occupant_script(script_text, occupants)
            layout_boxes, _meta = boxes_from_layout_script(script_text)
            return script_text, layout_boxes

        if prebuilt:
            script = merge_occupant_script(prebuilt, occupants)
            boxes, _meta = boxes_from_layout_script(script)
        else:
            response = await llm_service.chat_completion_with_fallback(messages, call_config)
            usage = (response or {}).get("usage", {}) if isinstance(response, dict) else {}
            try:
                script, boxes = read_layout(str((response or {}).get("content", "") or ""))
            except LayoutError as first_error:
                try:
                    retry = await llm_service.chat_completion_with_fallback(
                        layout_messages(room_text, str(first_error), occupants=occupants, images=view_picture_list()),
                        call_config,
                    )
                    if isinstance(retry, dict):
                        response = retry
                    script, boxes = read_layout(str((retry or {}).get("content", "") or ""))
                except LayoutError:
                    if view_picture_list():
                        raise
                    script = _fallback_script(fixtures, occupants)
                    if not script:
                        raise
                    boxes = boxes_from_layout_script(script)[0]

        if str(animate_prompt or "").strip():
            from app.services.script_analysis_flow.environment_layout import apply_prompt_room

            script = apply_prompt_room(script, animate_prompt)

        async def motion_for(script_text: str, view: str) -> str:
            from app.services.script_analysis_flow.environment_layout import (
                animation_messages,
                animation_script_from_model_text,
                fallback_motion,
                lock_shot_motion,
                mass_names,
                missing_occupant_moves,
            )

            names = mass_names(script_text)

            async def ask(missing: str = "") -> str:
                reply = await llm_service.chat_completion_with_fallback(
                    animation_messages(
                        animate_prompt,
                        script_text,
                        view,
                        animate_seconds,
                        missing,
                        images=[pictures[view]] if pictures.get(view) else [],
                    ),
                    call_config,
                )
                extra = (reply or {}).get("usage", {}) if isinstance(reply, dict) else {}
                if isinstance(usage, dict) and isinstance(extra, dict):
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens", "input_tokens", "output_tokens"):
                        if key in extra:
                            try:
                                usage[key] = int(usage.get(key, 0) or 0) + int(extra.get(key, 0) or 0)
                            except (TypeError, ValueError):
                                pass
                motion = animation_script_from_model_text(
                    str((reply or {}).get("content", "") or ""),
                    view=view,
                    names=names,
                    seconds=animate_seconds,
                )
                return lock_shot_motion(motion, script_text, animate_prompt, view)

            try:
                motion = await ask()
            except LayoutError:
                return fallback_motion(view, animate_seconds)
            gap = missing_occupant_moves(motion, names)
            if not gap:
                return motion
            try:
                return await ask(gap)
            except LayoutError:
                return motion

        async def paint(script_text: str) -> List[tuple]:
            if not chosen_views:
                from app.services.script_analysis_flow.environment_layout import (
                    script_without_bodies,
                    script_without_occupants,
                )

                bare = script_without_bodies(script_without_occupants(script_text, occupants))
                bare = lock_structural_shapes(apply_asset_shapes(bare))
                binary, plate, control, line = await asyncio.to_thread(render_layout_bundle, bare)
                if not plate:
                    raise LayoutRenderError("布局板没有生成。")
                if not control:
                    raise LayoutRenderError("明暗轮廓没有生成。")
                if not line:
                    raise LayoutRenderError("线稿四宫没有生成。")
                return [("", binary, "image", plate, control, line, bare)]
            frames = []
            for view in chosen_views:
                if str(animate_prompt or "").strip() and call_config:
                    motion = await motion_for(script_text, view)
                    binary = await asyncio.to_thread(render_white_model, script_text, view, motion)
                    frames.append((view, binary, "video"))
                else:
                    binary = await asyncio.to_thread(render_white_model, script_text, view)
                    frames.append((view, binary, "image"))
            return frames

        try:
            frames = await paint(script)
        except LayoutRenderError as render_error:
            if prebuilt:
                raise
            tail = " ".join(str(render_error).split())[:500]
            revised = await llm_service.chat_completion_with_fallback(
                layout_messages(room_text, f"白模渲染报错：{tail}", script, occupants=occupants, images=view_picture_list()),
                call_config,
            )
            if isinstance(revised, dict):
                response = revised
            script, boxes = read_layout(str((revised or {}).get("content", "") or ""))
            if str(animate_prompt or "").strip():
                script = apply_prompt_room(script, animate_prompt)
            frames = await paint(script)

        from app.models.all_models import Entity

        db = SessionLocal()
        if chosen_views:
            sheets = []
            for frame in frames:
                view, binary = frame[0], frame[1]
                kind = frame[2] if len(frame) > 2 else "image"
                if not binary:
                    continue
                if kind == "video":
                    url = _upload_layout_bytes(binary, int(user_id), suffix="mp4", content_type="video/mp4")
                    sheets.append({"view": view, "image_url": url, "video_url": url})
                else:
                    sheets.append({"view": view, "image_url": _upload_layout_bytes(binary, int(user_id))})
            url = str(sheets[0]["image_url"]) if sheets else ""
        else:
            entity = db.query(Entity).filter(Entity.id == int(entity_id)).first()
            if entity is None:
                _cancel_reservation_quietly(db, reservation_tx_id, "entity missing")
                return {"name": name, "entity_id": int(entity_id), "image_url": "", "error": "环境不在库里"}
            binary = frames[0][1]
            plate = frames[0][3] if len(frames[0]) > 3 else b""
            control = frames[0][4] if len(frames[0]) > 4 else b""
            line = frames[0][5] if len(frames[0]) > 5 else b""
            rendered = str(frames[0][6] or "").strip() if len(frames[0]) > 6 else ""
            if rendered:
                script = rendered
                boxes = boxes_from_layout_script(script)[0]
            from app.services.script_analysis_flow.environment_quad_facing import opening_digest

            url = _store_layout(
                db,
                entity,
                binary,
                boxes,
                int(user_id),
                script=script,
                opening_digest=opening_digest(opening),
                plate=plate,
                control=control,
                line=line,
            )
            sheets = []
        fresh_user = db.query(User).filter(User.id == int(user_id)).first()
        if fresh_user is not None and provider and model:
            _finalize_model_invocation_billing(
                db=db,
                current_user=fresh_user,
                task_type="analysis_character",
                provider=provider,
                model=model,
                reservation_tx=None,
                reservation_tx_id=reservation_tx_id,
                item="environment_layout",
                usage_payload=usage if isinstance(usage, dict) else None,
                extra_details={
                    "entity_id": int(entity_id),
                    "project_id": int(project_id),
                    "request_scope": "environment_layout",
                    "box_count": len(boxes),
                },
                routing_payload=response if isinstance(response, dict) else None,
            )
        logger.info("[scene_white_model] stored name=%s entity=%s url=%s", name, entity_id, url[:80])
        return {
            "name": name,
            "entity_id": int(entity_id),
            "image_url": url,
            "box_count": len(boxes),
            "sheets": sheets,
            "script": script,
            "error": "",
        }
    except Exception as exc:
        logger.warning("[scene_white_model] name=%s failed: %s", name, exc)
        cancel_db = db
        opened = False
        if cancel_db is None and reservation_tx_id:
            cancel_db = SessionLocal()
            opened = True
        if cancel_db is not None and reservation_tx_id:
            _cancel_reservation_quietly(cancel_db, reservation_tx_id, str(exc))
        if opened and cancel_db is not None:
            cancel_db.close()
        return {"name": name, "entity_id": int(entity_id), "image_url": "", "error": str(exc)}
    finally:
        if db is not None:
            db.close()


async def run_scene_white_model(
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    user_id: int,
    username: str,
    groups: Sequence[Dict[str, Any]],
    main_names: Sequence[str],
) -> None:
    from app.services.script_analysis_flow.environment_layout import occupant_mass_script

    del episode_id
    for group in groups:
        name = _group_name(group, main_names)
        if not name:
            logger.info("[scene_white_model] skip scene=%s unnamed group", scene_id or "-")
            continue
        occupants = occupant_mass_script([*(group.get("people") or []), *(group.get("props") or [])])
        entity_id, opening = await _wait_opening(project_id, name)
        source = opening or _fixture_opening(group.get("fixtures") or [])
        if entity_id <= 0 or not source:
            logger.info("[scene_white_model] skip scene=%s name=%s no opening", scene_id or "-", name)
            continue
        logger.info(
            "[scene_white_model] render scene=%s name=%s people=%s",
            scene_id or "-",
            name,
            occupants.count("person"),
        )
        await _render_group(
            project_id=project_id,
            user_id=user_id,
            username=username,
            name=name,
            opening=source,
            occupants=occupants,
            fixtures=list(group.get("fixtures") or []),
            entity_id=entity_id,
        )


async def generate_scene_white_model(
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    user_id: int,
    username: str,
    framing_text: str,
) -> Dict[str, Any]:
    """Render this scene's white models now. Characters and props stay on the sheet."""
    from app.db.session import SessionLocal
    from app.services.script_analysis_flow.environment_consistency import main_environment_opening_text
    from app.services.script_analysis_flow.environment_layout import occupant_mass_script

    groups = white_model_groups(framing_text)
    if not groups:
        raise ValueError("现场编排里没有白模盒")
    sheets: List[Dict[str, Any]] = []
    for group in groups:
        name = _group_name(group, [])
        if not name:
            sheets.append({"name": "", "entity_id": 0, "image_url": "", "error": "白模没有环境名"})
            continue
        occupants = occupant_mass_script([*(group.get("people") or []), *(group.get("props") or [])])
        db = SessionLocal()
        try:
            entity = _find_main_environment(db, int(project_id), name)
            entity_id = int(entity.id) if entity is not None else 0
            opening = str(main_environment_opening_text(entity) or "").strip() if entity is not None else ""
        finally:
            db.close()
        source = opening or _fixture_opening(group.get("fixtures") or [])
        if entity_id <= 0:
            sheets.append({"name": name, "entity_id": 0, "image_url": "", "error": "主环境还没有入库"})
            continue
        if not source:
            sheets.append({"name": name, "entity_id": entity_id, "image_url": "", "error": "没有开篇"})
            continue
        sheets.append(
            await _render_group(
                project_id=int(project_id),
                user_id=int(user_id),
                username=str(username or ""),
                name=name,
                opening=source,
                occupants=occupants,
                fixtures=list(group.get("fixtures") or []),
                entity_id=entity_id,
            )
        )
    return {"scene_id": str(scene_id or ""), "episode_id": int(episode_id or 0), "sheets": sheets}


def framing_text_for_scene(
    result_map: Optional[Dict[str, Any]],
    scene_id: str,
    pipeline_rows: Optional[Dict[str, Any]] = None,
) -> str:
    """Framing draft for this scene, including a bare scene number stored under another key."""
    from app.services.script_analysis_flow.analyze_scene_stages import same_scene_result_keys

    mapping = result_map if isinstance(result_map, dict) else {}
    keys: List[str] = []
    for key in [str(scene_id or "").strip(), *same_scene_result_keys(mapping, scene_id)]:
        if key and key not in keys:
            keys.append(key)
    for key in keys:
        steps = mapping.get(key)
        if not isinstance(steps, dict):
            continue
        for name in ("framing", "derived_framing"):
            text = str(steps.get(name) or "").strip()
            if text:
                return text
    rows = pipeline_rows if isinstance(pipeline_rows, dict) else {}
    for key in same_scene_result_keys(rows, scene_id):
        row = rows.get(key)
        block = str((row or {}).get("scene_block") or "").strip() if isinstance(row, dict) else ""
        if "【白模测算】" in block:
            return block
    return ""


def shot_pose_boxes(framing_text: str, beat_ids: Sequence[int]) -> Dict[str, Any]:
    """People and props for this shot. The first listed beat wins; otherwise the opening pose."""
    from app.services.script_analysis_flow.framing_visibility import parse_framing

    groups = white_model_groups(framing_text)
    parsed = parse_framing(framing_text)
    beat_boxes = parsed.get("beat_boxes") or {}
    for beat_id in beat_ids or []:
        key = str(int(beat_id))
        rows = beat_boxes.get(key) or []
        if not rows:
            continue
        return {
            "beat": key,
            "people": [box for box in rows if box.get("kind") == "人"],
            "props": [box for box in rows if box.get("kind") == "件"],
            "fixtures": [box for box in rows if box.get("kind") == "具"],
            "groups": groups,
        }
    return {
        "beat": "开场",
        "people": [box for group in groups for box in group.get("people") or []],
        "props": [box for group in groups for box in group.get("props") or []],
        "fixtures": [box for group in groups for box in group.get("fixtures") or []],
        "groups": groups,
    }


_ENV_TAG_RE = re.compile(r"ENV\s*:\s*\[\s*@?([^\]\n]+?)\s*\]", re.IGNORECASE)
_SHOT_VIEW = {0: "north", 90: "east", 180: "south", 270: "west"}


def shot_white_model_mode(mode: str) -> str:
    """Still is the opening pose. Animation follows the shot prompt."""
    chosen = str(mode or "animation").strip().lower()
    if chosen not in {"animation", "still"}:
        raise ValueError("白模只分动画和静图")
    return chosen


def sheet_white_model_kind(row: Dict[str, Any]) -> str:
    kind = str((row or {}).get("kind") or "").strip().lower()
    if kind in {"animation", "still"}:
        return kind
    if str((row or {}).get("video_url") or "").strip():
        return "animation"
    return "still"


def merge_shot_white_sheets(existing: Any, incoming: Sequence[Dict[str, Any]], kind: str) -> List[Dict[str, Any]]:
    """Replace this mode and keep the other. An older clip without kind stays an animation."""
    kept: List[Dict[str, Any]] = []
    for row in existing or []:
        if isinstance(row, dict) and sheet_white_model_kind(row) != kind:
            kept.append(row)
    return [*kept, *list(incoming or [])]


def shot_derived_targets(hint: str) -> List[Dict[str, Any]]:
    """Derived environments this shot names. Each one is a single camera."""
    from app.services.script_analysis_flow.derived_env_ingest import _angle_from_name, _main_from_name

    found: List[Dict[str, Any]] = []
    seen = set()
    for match in _ENV_TAG_RE.finditer(str(hint or "")):
        name = str(match.group(1) or "").strip()
        if not name or name in seen:
            continue
        angle = _angle_from_name(name)
        if angle not in _SHOT_VIEW:
            continue
        main = str(_main_from_name(name) or "").strip()
        if not main:
            continue
        seen.add(name)
        found.append({
            "name": name,
            "angle": int(angle),
            "view": _SHOT_VIEW[int(angle)],
            "main": main,
        })
    return found


async def generate_shot_white_model(
    *,
    project_id: int,
    shot_id: int,
    user_id: int,
    username: str,
    framing_text: str,
    beat_ids: Sequence[int],
    hint: str,
    prompt: str = "",
    duration: str = "",
    mode: str = "animation",
) -> Dict[str, Any]:
    """One sheet per derived environment.

    Animation moves with this shot's prompt. A still is only the opening
    stance and facing of the people and props on that beat.
    """
    from app.services.script_analysis_flow.environment_layout import shot_anim_seconds

    chosen = shot_white_model_mode(mode)
    story = str(prompt or "").strip()
    if chosen == "animation" and not story:
        raise ValueError("这一镜没有分镜提示词")
    seconds = shot_anim_seconds(duration, story)
    import json

    from app.db.session import SessionLocal
    from app.models.all_models import Shot
    from app.services.script_analysis_flow.environment_layout import occupant_mass_script

    targets = shot_derived_targets(hint)
    if not targets:
        raise ValueError("这一镜没有选定衍生环境")
    pose = shot_pose_boxes(framing_text, beat_ids)
    occupants = occupant_mass_script([*(pose.get("people") or []), *(pose.get("props") or [])])
    if chosen == "still" and not occupants:
        raise ValueError("这一拍没有角色和道具的开场站位")
    by_main: Dict[str, List[Dict[str, Any]]] = {}
    for target in targets:
        by_main.setdefault(str(target["main"]), []).append(target)
    sheets: List[Dict[str, Any]] = []
    errors: List[str] = []
    for main, items in by_main.items():
        views: List[str] = []
        for item in items:
            if item["view"] not in views:
                views.append(str(item["view"]))
        db = SessionLocal()
        try:
            entity = _find_main_environment(db, int(project_id), main)
            entity_id = int(entity.id) if entity is not None else 0
            view_images = {
                str(item["view"]): derived_environment_image_url(
                    db, int(project_id), str(item["name"]), int(item["angle"]), entity,
                )
                for item in items
            }
        finally:
            db.close()
        if not any(str(url or "").strip() for url in view_images.values()):
            errors.append(f"{main}：没有衍生环境图")
            continue
        rendered = await _render_group(
            project_id=int(project_id),
            user_id=int(user_id),
            username=str(username or ""),
            name=main,
            opening="",
            occupants=occupants,
            fixtures=list(pose.get("fixtures") or []),
            entity_id=entity_id,
            views=views,
            view_images=view_images,
            animate_prompt=story if chosen == "animation" else "",
            animate_seconds=seconds if chosen == "animation" else 0,
        )
        by_view = {
            str(row.get("view") or ""): str(row.get("video_url") or row.get("image_url") or "").strip()
            for row in (rendered or {}).get("sheets") or []
        }
        if not by_view:
            errors.append(f"{main}：{str((rendered or {}).get('error') or '白模没有返回图片')}")
            continue
        for item in items:
            url = by_view.get(str(item["view"]) or "")
            if not url:
                errors.append(f"{item['name']}：白模没有返回图片")
                continue
            row = {
                "name": str(item["name"]),
                "angle": int(item["angle"]),
                "kind": chosen,
                "image_url": url,
            }
            if chosen == "animation":
                row["video_url"] = url
            sheets.append(row)
    if not sheets:
        raise ValueError(errors[0] if errors else "白模没有返回图片")
    db = SessionLocal()
    try:
        shot = db.query(Shot).filter(Shot.id == int(shot_id)).first()
        if shot is None:
            raise ValueError("分镜不在库里")
        try:
            notes = json.loads(shot.technical_notes or "{}")
        except json.JSONDecodeError:
            notes = {}
        if not isinstance(notes, dict):
            notes = {}
        notes.pop("white_model_url", None)
        notes["white_model_sheets"] = merge_shot_white_sheets(notes.get("white_model_sheets"), sheets, chosen)
        notes["white_model_beat"] = str(pose.get("beat") or "")
        notes["white_model_mode"] = chosen
        shot.technical_notes = json.dumps(notes, ensure_ascii=False)
        db.commit()
        stored_notes = shot.technical_notes
    finally:
        db.close()
    return {
        "shot_id": int(shot_id),
        "mode": chosen,
        "beat": str(pose.get("beat") or ""),
        "image_url": sheets[0]["image_url"],
        "sheets": sheets,
        "errors": errors,
        "technical_notes": stored_notes,
    }


def _main_environment_entity(db: Any, project_id: int, episode_id: int, name: str) -> Any:
    from app.models.all_models import Entity
    from app.services.script_analysis_flow.environment_consistency import (
        is_derived_environment_entity,
        is_environment_entity,
    )
    from app.services.script_analysis_flow.environment_reuse import normalize_environment_name
    from app.services.soft_delete import _active_entity_clause

    target = normalize_environment_name(name)
    if not target or int(project_id) <= 0 or int(episode_id) <= 0:
        return None
    rows = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(project_id),
            Entity.episode_id == int(episode_id),
            _active_entity_clause(),
        )
        .all()
    )
    for row in rows:
        if not is_environment_entity(row) or is_derived_environment_entity(row):
            continue
        if normalize_environment_name(getattr(row, "name", "")) == target:
            return row
    return None


def stored_white_model_script(attrs: Dict[str, Any], opening: str) -> str:
    """White-model script already rendered for this exact opening.

    Asset-design image generation does not render a new sheet. A consistency
    check does that when the sheet is missing.
    """
    from app.services.script_analysis_flow.environment_quad_facing import opening_digest

    script = str((attrs or {}).get("layout_script") or "").strip()
    digest = str((attrs or {}).get("layout_opening_digest") or "").strip()
    if not script or digest != opening_digest(opening):
        return ""
    return script


_OPENING_POOL = concurrent.futures.ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix="opening-white-model",
)
_OPENING_JOBS: Dict[tuple, concurrent.futures.Future] = {}


def _reference_text(name: str, script: str, rows: Sequence[Dict[str, Any]], *, blender: bool) -> str:
    from app.services.script_analysis_flow.environment_quad_facing import (
        pose_reference_block,
        quad_facing_lock,
    )

    parts = [
        quad_facing_lock(name, script),
        pose_reference_block(name, rows, blender=blender),
    ]
    return "\n\n".join(part for part in parts if str(part or "").strip())


_CAMERA_CELLS = ("左上", "右上", "左下", "右下")
_BLENDER_EXPORT_MARK = "四台相机导出"


def _pose_has_camera_place(pose: Any) -> bool:
    """True when Blender already wrote a screen phrase for each of the four cameras."""
    if not isinstance(pose, list):
        return False
    for row in pose:
        if not isinstance(row, dict):
            continue
        place = row.get("place")
        if not isinstance(place, dict):
            continue
        if all(str(place.get(cell) or "").strip() for cell in _CAMERA_CELLS):
            return True
    return False


def _is_blender_export(text: str) -> bool:
    return _BLENDER_EXPORT_MARK in str(text or "")


def _cached_reference(entity: Any, opening: str, name: str) -> str:
    attrs = dict(entity.custom_attributes) if isinstance(getattr(entity, "custom_attributes", None), dict) else {}
    script = stored_white_model_script(attrs, opening)
    pose = attrs.get("layout_pose_export")
    if not script or not _pose_has_camera_place(pose):
        return ""
    return _reference_text(name, script, pose, blender=True)


def _remember_reference(
    entity: Any,
    *,
    script: str,
    opening_digest: str,
    pose: Sequence[Dict[str, Any]],
    user_id: int,
    images: Optional[tuple] = None,
) -> None:
    from sqlalchemy.orm.attributes import flag_modified

    if images and int(user_id or 0) > 0:
        quad, plate, control, line = images
        from app.services.script_analysis_flow.environment_layout import boxes_from_layout_script

        boxes, _meta = boxes_from_layout_script(script)
        _store_layout(
            entity_db(entity),
            entity,
            quad,
            boxes,
            int(user_id),
            script=script,
            opening_digest=opening_digest,
            plate=plate,
            control=control,
            line=line,
        )
    attrs = dict(entity.custom_attributes) if isinstance(entity.custom_attributes, dict) else {}
    attrs["layout_script"] = str(script or "").strip()
    attrs["layout_opening_digest"] = str(opening_digest or "").strip()
    attrs["layout_pose_export"] = [row for row in pose if isinstance(row, dict)]
    entity.custom_attributes = attrs
    flag_modified(entity, "custom_attributes")


def entity_db(entity: Any) -> Any:
    """Session that loaded this row. _store_layout commits it."""
    from sqlalchemy.orm import object_session

    return object_session(entity)


async def opening_quad_reference(
    *,
    project_id: int,
    episode_id: int,
    user_id: int,
    name: str,
    opening: str,
) -> str:
    """Layout plate plus the four cameras, then the pose block for the quad prompt.

    A sheet already stored for this exact opening is reused. Blender runs when it is missing.
    """
    from app.db.session import SessionLocal
    from app.services.script_analysis_flow.environment_layout import LayoutError, layout_mass_fields, script_from_opening
    from app.services.script_analysis_flow.environment_layout_blender import (
        LayoutRenderError,
        render_opening_reference,
    )
    from app.services.script_analysis_flow.environment_quad_facing import camera_eye_meters, opening_digest

    text = str(opening or "").strip()
    title = str(name or "").strip()
    if not text or not title:
        return ""
    digest = opening_digest(text)
    db = SessionLocal()
    try:
        entity = _main_environment_entity(db, int(project_id), int(episode_id), title)
        if entity is not None:
            cached = _cached_reference(entity, text, title)
            if cached:
                return cached
    finally:
        db.close()
    try:
        script = await asyncio.to_thread(script_from_opening, text)
    except LayoutError as exc:
        logger.info("[quad_white_model] skip name=%s %s", title, exc)
        return ""
    eye = camera_eye_meters(text)
    pose: List[Dict[str, Any]] = []
    images = None
    blender = False
    try:
        quad, plate, control, line, pose = await asyncio.to_thread(render_opening_reference, script, eye)
        images = (quad, plate, control, line)
        blender = bool(pose)
    except (LayoutRenderError, OSError, ValueError) as exc:
        logger.warning("[quad_white_model] blender name=%s %s", title, exc)
    if not pose:
        pose = layout_mass_fields(script)
    db = SessionLocal()
    try:
        entity = _main_environment_entity(db, int(project_id), int(episode_id), title)
        if entity is not None and blender:
            _remember_reference(
                entity,
                script=script,
                opening_digest=digest,
                pose=pose,
                user_id=int(user_id or 0),
                images=images,
            )
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("[quad_white_model] store name=%s", title)
    finally:
        db.close()
    return _reference_text(title, script, pose, blender=blender)


def _run_opening_reference(
    project_id: int,
    episode_id: int,
    user_id: int,
    name: str,
    opening: str,
) -> str:
    """Run one opening reference on a worker thread, off the request loop."""
    return asyncio.run(
        opening_quad_reference(
            project_id=int(project_id),
            episode_id=int(episode_id),
            user_id=int(user_id or 0),
            name=str(name or ""),
            opening=str(opening or ""),
        )
    )


def schedule_opening_blender(
    *,
    project_id: int,
    episode_id: int,
    user_id: int,
    openings: Dict[str, str],
) -> None:
    """Start one Blender job per opening as soon as that opening is stored.

    The job lives on a process thread pool. The environment-design request loop
    closes when that worker returns, and a later quad request has its own loop.
    """
    from app.services.script_analysis_flow.environment_quad_facing import opening_digest

    for name, opening in (openings or {}).items():
        title = str(name or "").strip()
        text = str(opening or "").strip()
        if not title or not text or int(project_id) <= 0 or int(episode_id) <= 0:
            continue
        key = (int(project_id), int(episode_id), title, opening_digest(text))
        task = _OPENING_JOBS.get(key)
        if task is not None and not task.done():
            continue
        _OPENING_JOBS[key] = _OPENING_POOL.submit(
            _run_opening_reference,
            int(project_id),
            int(episode_id),
            int(user_id or 0),
            title,
            text,
        )


def _opening_reference_now(name: str, opening: str) -> str:
    """Facing lock from the opening itself. The quad call does not wait for Blender."""
    from app.services.script_analysis_flow.environment_layout import (
        LayoutError,
        layout_mass_fields,
        script_from_opening,
    )

    try:
        script = script_from_opening(opening)
    except LayoutError as exc:
        logger.info("[quad_white_model] opening lock name=%s %s", name, exc)
        return ""
    except Exception:
        logger.exception("[quad_white_model] opening lock name=%s", name)
        return ""
    return _reference_text(name, script, layout_mass_fields(script), blender=False)


def _ready_opening_job(key: tuple) -> str:
    task = _OPENING_JOBS.get(key)
    if task is None or not task.done():
        return ""
    try:
        return str(task.result() or "").strip()
    except (Exception, asyncio.CancelledError) as exc:
        logger.warning("[quad_white_model] name=%s %s", key[2] if len(key) > 2 else "", exc)
        return ""


async def prepare_quad_facing_locks(
    db: Any,
    *,
    project_id: int,
    episode_id: int,
    source_text: str,
    user_id: int = 0,
) -> str:
    """Facing lock for the quad prompt.

    A stored Blender camera export is reused. When that export is missing, Blender
    starts on its own. This call does not wait for it. Until the export is stored,
    the lock is read from the opening.
    """
    from app.services.script_analysis_flow.derived_env_ingest import (
        extract_named_design_openings,
        list_main_environment_draft_names,
    )
    from app.services.script_analysis_flow.environment_quad_facing import opening_digest

    names = list_main_environment_draft_names(source_text)
    if not names:
        return ""
    openings = extract_named_design_openings(source_text)
    try:
        db.commit()
    except Exception:
        db.rollback()
    blocks: List[str] = []
    pending = 0
    for name in names:
        opening = str(openings.get(str(name).lower()) or "").strip()
        if not opening:
            continue
        title = str(name).strip()
        key = (int(project_id), int(episode_id), title, opening_digest(opening))
        cached = ""
        if int(project_id) > 0 and int(episode_id) > 0:
            try:
                entity = _main_environment_entity(db, int(project_id), int(episode_id), title)
            except Exception:
                logger.exception("[quad_white_model] cache name=%s", title)
                entity = None
            if entity is not None:
                cached = _cached_reference(entity, opening, title)
        if cached:
            blocks.append(cached)
            continue
        finished = _ready_opening_job(key)
        if _is_blender_export(finished):
            blocks.append(finished)
            continue
        task = _OPENING_JOBS.get(key)
        if task is None or task.done():
            try:
                schedule_opening_blender(
                    project_id=int(project_id),
                    episode_id=int(episode_id),
                    user_id=int(user_id or 0),
                    openings={title: opening},
                )
                logger.info("[quad_white_model] start blender name=%s episode_id=%s", title, episode_id)
            except Exception:
                logger.exception("[quad_white_model] schedule name=%s", title)
        pending += 1
        if finished:
            blocks.append(finished)
            continue
        immediate = _opening_reference_now(title, opening)
        if immediate:
            blocks.append(immediate)
    logger.info(
        "[quad_white_model] quad proceeds ready=%s pending=%s episode_id=%s",
        len(blocks),
        pending,
        episode_id,
    )
    try:
        db.expire_all()
    except Exception:
        pass
    return "\n\n".join(blocks)


async def render_environment_white_model(
    *,
    project_id: int,
    user_id: int,
    username: str,
    entity_id: int,
    name: str,
    opening: str,
) -> Dict[str, Any]:
    """Render this main environment's white model for a consistency check."""
    return await _render_group(
        project_id=int(project_id),
        user_id=int(user_id),
        username=str(username or ""),
        name=str(name or ""),
        opening=str(opening or ""),
        occupants="",
        fixtures=[],
        entity_id=int(entity_id),
    )
