# -*- coding: utf-8 -*-
"""Layout control for the style sheet and later cameras.

The four-grid skill still writes the paint prompt. This module only decides
which clay and which painted cells the image call may see.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.services.script_analysis_flow.layout_view_reference import (
    is_orthogonal_yaw,
    reference_orthogonals,
)

PAINT_FROM_CLAY = "参考白模"
PAINT_THEN_CORRECT = "先生成再改"
_CLAY_LOCK = (
    "白模锁定方向、大小和位置：每一格里每一具哪一面朝向镜头，长边还是短边朝外，"
    "门在哪一面墙上、开着还是关着，各具的长宽高和落点都照这一张。"
    "不抄白模的具体块体。"
    "外形按后面的文字画成这一类的常规形体。"
    "桌是台面，椅是座加靠背，床是床面。"
)
_CELL_BY_LABEL = {"望北": "左上", "望东": "右上", "望南": "左下", "望西": "右下"}
_WEAK_CLAY_NOTE = re.compile(
    r"(?:弱参考：|朝向参考：)?第一张参考图"
    r"(?:是同一处的白模|是这一处的白模全景|是这一处的白模四宫|是这一处的白模线稿四宫|只锁定每一格里哪一面朝向镜头)"
    r"[\s\S]*?(?=\n\n|$)"
)


def plate_reuse_key(environment: str, state: str, yaw: int) -> str:
    name = str(environment or "").strip() or "未名"
    stamp = str(state or "").strip() or "无"
    return f"{name}|{stamp}|{int(yaw) % 360}"


def motion_plate(camera_moves: bool) -> Dict[str, Any]:
    """A still camera keeps one clean plate and draws the path on a copy."""
    if camera_moves:
        return {"plates": 2, "overlay": False, "write_back": False}
    return {"plates": 1, "overlay": True, "write_back": False}


def style_paint_request(
    *,
    clay_url: str,
    style_url: str = "",
    requested: str = "",
    control_url: str = "",
    line_url: str = "",
) -> Dict[str, Any]:
    """The paint base is the line sheet. Contour and clay are only the fallback."""
    line = str(line_url or "").strip()
    clay = str(clay_url or "").strip()
    control = str(control_url or "").strip()
    guide = line or control or clay
    style = str(style_url or "").strip()
    mode = str(requested or "").strip()
    # An explicit clay paint stays on the line sheet. An older sheet must not
    # become the first image, or the model keeps the layout that missed the clay.
    if style and guide and mode != PAINT_FROM_CLAY:
        mode = PAINT_THEN_CORRECT
    elif mode not in {PAINT_FROM_CLAY, PAINT_THEN_CORRECT}:
        mode = PAINT_FROM_CLAY
    if not guide:
        return {"mode": mode, "refs": [], "prefix": "", "exclusive": True}
    if mode == PAINT_THEN_CORRECT and style:
        if line:
            onto = "后一张是白模线稿，核对方向、大小和位置。黑线不画进成图。"
        elif control:
            onto = "后一张白模核对方向、大小和位置，灰阶不是材质。"
        else:
            onto = "后一张白模核对方向、大小和位置。"
        return {
            "mode": mode,
            "refs": [style, guide],
            "prefix": f"先保留第一张成图的材质和笔触。{onto}{_CLAY_LOCK}人不画进这张图。",
            "exclusive": True,
        }
    if line:
        prefix = (
            "底图是这张白模线稿四宫。左上望北，右上望东，左下望南，右下望西。"
            "线只标每一具的外轮廓，核对方向、大小和位置。"
            f"{_CLAY_LOCK}黑线不画进成图。人不画进这张图。"
        )
    elif control:
        prefix = f"底图是净板机位的明暗轮廓，核对方向、大小和位置。灰阶不是材质。{_CLAY_LOCK}人不画进这张图。"
    else:
        prefix = f"底图是这张白模四宫，核对方向、大小和位置。{_CLAY_LOCK}人不画进这张图。"
    return {
        "mode": PAINT_FROM_CLAY,
        "refs": [guide],
        "prefix": prefix,
        "exclusive": True,
    }


def _attrs(entity: Any) -> Dict[str, Any]:
    raw = getattr(entity, "custom_attributes", None)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = {}
    return dict(raw) if isinstance(raw, dict) else {}


def _cell_urls(attrs: Dict[str, Any]) -> Dict[str, str]:
    record = attrs.get("quad_cell_images")
    if isinstance(record, str) and record.strip():
        try:
            record = json.loads(record)
        except json.JSONDecodeError:
            record = {}
    if not isinstance(record, dict):
        return {}
    cells = record.get("cells")
    if isinstance(cells, str) and cells.strip():
        try:
            cells = json.loads(cells)
        except json.JSONDecodeError:
            cells = {}
    if not isinstance(cells, dict):
        return {}
    saved: Dict[str, str] = {}
    for position, value in cells.items():
        if isinstance(value, dict):
            value = value.get("url") or value.get("image_url") or value.get("href")
        text = str(value or "").strip()
        if text:
            saved[str(position)] = text
    return saved


def oblique_reference_urls(main_attrs: Dict[str, Any], labels: Sequence[str]) -> List[str]:
    """Clay first, then the painted cells the camera can see."""
    refs: List[str] = []
    clay = str(main_attrs.get("layout_image_url") or "").strip()
    if clay:
        refs.append(clay)
    cells = _cell_urls(main_attrs)
    for label in labels:
        url = cells.get(_CELL_BY_LABEL.get(str(label), ""))
        if url and url not in refs:
            refs.append(url)
    return refs


def _drop_weak_clay_note(text: str) -> str:
    """The facing-only note tells the model to ignore the sheet it must color."""
    return _WEAK_CLAY_NOTE.sub("", str(text or "")).strip()


def _merge_refs(current: Any, extra: Sequence[str]) -> Any:
    found: List[str] = []
    if isinstance(current, list):
        found.extend(str(item).strip() for item in current if str(item).strip())
    elif str(current or "").strip():
        found.append(str(current).strip())
    for url in extra:
        if url and url not in found:
            found.append(url)
    if not found:
        return current
    return found


def _caller_ref_urls(refs: Any) -> List[str]:
    found: List[str] = []
    if isinstance(refs, list):
        found.extend(str(item).strip() for item in refs if str(item).strip())
    elif str(refs or "").strip():
        found.append(str(refs).strip())
    ordered: List[str] = []
    for url in found:
        if url not in ordered:
            ordered.append(url)
    return ordered


def keep_edit_source_refs(entity: Any, refs: Any) -> List[str]:
    """An edit of the current picture keeps that picture, then one white-model sheet.

    A fresh paint from clay replaces the caller list with the line sheet alone.
    This path is the consistency edit: the first image is the picture being
    changed, and the second is the white model that locks facing.
    """
    attrs = _attrs(entity)
    layout = [
        str(attrs.get(key) or "").strip()
        for key in (
            "layout_line_url",
            "layout_control_url",
            "layout_image_url",
            "layout_plate_url",
            "layout_adjust_url",
        )
    ]
    layout_urls = {url for url in layout if url}
    guide = next((url for url in layout[:3] if url), "")
    caller = _caller_ref_urls(refs)
    source = next((url for url in caller if url not in layout_urls), "")
    if not source:
        ordered = list(caller)
        if guide and guide not in ordered:
            ordered.append(guide)
        return ordered
    ordered = [source]
    second = guide or next((url for url in caller if url != source), "")
    if second and second not in ordered:
        ordered.append(second)
    return ordered


def apply_environment_style_refs(
    entity: Any,
    prompt: str,
    refs: Any,
    db: Any = None,
    keep_source: bool = False,
) -> Tuple[str, Any]:
    """Attach clay, or the visible style cells, before an environment image call."""
    from app.services.script_analysis_flow.environment_consistency import (
        is_derived_environment_entity,
        is_derived_main_environment_entity,
        is_environment_entity,
        is_main_environment_entity,
    )

    if entity is None or not is_environment_entity(entity):
        return prompt, refs
    if keep_source:
        return prompt, keep_edit_source_refs(entity, refs)
    attrs = _attrs(entity)
    text = str(prompt or "")
    # A derived main is painted from the parent four-grid the caller already
    # attached. It has no clay of its own, and the main paint plan is exclusive:
    # with no guide it replaces that reference with an empty list.
    if is_derived_main_environment_entity(entity):
        return prompt, refs
    if is_main_environment_entity(entity) and not is_derived_environment_entity(entity):
        plan = style_paint_request(
            clay_url=str(attrs.get("layout_image_url") or ""),
            style_url=str(getattr(entity, "image_url", "") or ""),
            requested=str(attrs.get("style_paint") or ""),
            control_url=str(attrs.get("layout_control_url") or ""),
            line_url=str(attrs.get("layout_line_url") or ""),
        )
        if plan["prefix"]:
            text = _drop_weak_clay_note(text)
            if plan["prefix"] not in text:
                text = f"{plan['prefix']}\n{text}" if text else plan["prefix"]
        if plan.get("exclusive"):
            return text, list(plan["refs"])
        return text, _merge_refs(refs, plan["refs"])
    if str(attrs.get("derived_kind") or "") != "oblique":
        return prompt, refs
    try:
        yaw = int(attrs.get("view_angle_from_main"))
    except (TypeError, ValueError):
        return prompt, refs
    labels = reference_orthogonals(yaw)["labels"]
    if is_orthogonal_yaw(yaw):
        return prompt, refs
    main_attrs = _load_main_attrs(db, entity, str(attrs.get("main_environment") or ""))
    extra = oblique_reference_urls(main_attrs, labels)
    yaw_plate = str(attrs.get("layout_image_url") or "").strip()
    if yaw_plate:
        extra = [yaw_plate, *[url for url in extra if url != yaw_plate]]
    note = (
        f"粘土锁定这一机位的朝向、大小和位置，不抄具体块体。"
        f"参考正角={'、'.join(labels)}。镜头背后的正角不参考。"
    )
    if note not in text:
        text = f"{note}\n{text}" if text else note
    return text, _merge_refs(refs, extra)


def _load_main_attrs(db: Any, entity: Any, main_name: str) -> Dict[str, Any]:
    if db is None or not main_name:
        return {}
    from app.models.all_models import Entity
    from app.services.script_analysis_flow.environment_consistency import is_main_environment_entity
    from app.services.script_analysis_flow.environment_reuse import normalize_environment_name
    from app.services.soft_delete import _active_entity_clause

    key = normalize_environment_name(main_name)
    project_id = int(getattr(entity, "project_id", 0) or 0)
    if not key or project_id <= 0:
        return {}
    exact = (
        db.query(Entity)
        .filter(Entity.project_id == project_id, Entity.name == main_name, _active_entity_clause())
        .all()
    )
    for row in exact:
        if is_main_environment_entity(row):
            return _attrs(row)
    rows = (
        db.query(Entity)
        .filter(Entity.project_id == project_id, Entity.type.ilike("%env%"), _active_entity_clause())
        .all()
    )
    for row in rows:
        if not is_main_environment_entity(row):
            continue
        if normalize_environment_name(getattr(row, "name", "")) == key:
            return _attrs(row)
    return {}


def orthogonal_cell_texts(main_prompt: str, yaw: int, slice_cell) -> List[Tuple[str, str]]:
    """(label, cell text) for the cells this yaw may read. Orthogonal is one cell."""
    chosen = reference_orthogonals(int(yaw))
    rows: List[Tuple[str, str]] = []
    for angle, label in zip(chosen["angles"], chosen["labels"]):
        cell = str(slice_cell(main_prompt, angle) or "").strip()
        if cell:
            rows.append((label, cell))
    return rows


def ensure_layout_line(entity: Any, db: Any, user_id: int) -> str:
    """Turn a stored contour sheet into the line sheet the image call may see."""
    attrs = _attrs(entity)
    saved = str(attrs.get("layout_line_url") or "").strip()
    if saved or db is None:
        return saved
    control = str(attrs.get("layout_control_url") or "").strip()
    if not control:
        return ""
    try:
        from PIL import Image

        from app.services.script_analysis_flow.environment_layout_blender import (
            _png_bytes,
            orientation_lines,
        )
        from app.services.script_analysis_flow.environment_layout_job import _upload_layout_bytes

        image = _load_layout_image(control)
        if not isinstance(image, Image.Image):
            return ""
        url = _upload_layout_bytes(_png_bytes(orientation_lines(image.convert("RGB"))), int(user_id or 0))
    except Exception:
        return ""
    if not url:
        return ""
    from sqlalchemy.orm.attributes import flag_modified

    attrs["layout_line_url"] = url
    entity.custom_attributes = attrs
    flag_modified(entity, "custom_attributes")
    db.commit()
    return url


def _load_layout_image(url: str):
    import io
    from urllib.parse import urlparse

    import requests
    from PIL import Image

    from app.core.config import settings

    raw = str(url or "").strip()
    parsed = urlparse(raw)
    path_part = parsed.path or raw
    if "/uploads/" in path_part:
        relative = path_part.split("/uploads/", 1)[1]
        local_path = os.path.join(settings.UPLOAD_DIR, relative.replace("/", os.sep))
        if os.path.isfile(local_path):
            return Image.open(local_path)
    if parsed.scheme in {"http", "https"}:
        response = requests.get(raw, timeout=30)
        response.raise_for_status()
        return Image.open(io.BytesIO(response.content))
    candidate = raw if os.path.isabs(raw) else os.path.join(settings.UPLOAD_DIR, raw.lstrip("/\\"))
    if os.path.isfile(candidate):
        return Image.open(candidate)
    raise FileNotFoundError(raw)


def mark_style_paint(attrs: Dict[str, Any]) -> Dict[str, Any]:
    """A new clay sheet waits to be painted from the clay."""
    if str(attrs.get("style_paint") or "").strip() not in {PAINT_FROM_CLAY, PAINT_THEN_CORRECT}:
        attrs["style_paint"] = PAINT_FROM_CLAY
    return attrs


_LAYOUT_PICTURE_KEYS = (
    "layout_image_url",
    "layout_plate_url",
    "layout_control_url",
    "layout_line_url",
    "layout_script",
    "layout_boxes",
    "layout_opening_digest",
    "layout_pose_export",
)


_LAYOUT_POSE_KEYS = (
    "layout_script",
    "layout_opening_digest",
    "layout_pose_export",
)


def drop_layout_pictures(attrs: Dict[str, Any], opening: str = "") -> Dict[str, Any]:
    """Picture urls belong to the previous sheet.

    The pose lock stays when this opening is still the one Blender measured.
    """
    keep_pose = _pose_matches_opening(attrs, opening)
    for key in _LAYOUT_PICTURE_KEYS:
        if keep_pose and key in _LAYOUT_POSE_KEYS:
            continue
        attrs.pop(key, None)
    return attrs


def _pose_matches_opening(attrs: Dict[str, Any], opening: str) -> bool:
    text = str(opening or "").strip()
    digest = str(attrs.get("layout_opening_digest") or "").strip()
    if not text or not digest:
        return False
    from app.services.script_analysis_flow.environment_quad_facing import opening_digest

    return digest == opening_digest(text)


def ensure_yaw_clay(entity: Any, db: Any, user_id: int) -> str:
    """Render this oblique camera's gray plate once, from the main environment's mass script."""
    if entity is None or db is None:
        return ""
    attrs = _attrs(entity)
    if str(attrs.get("derived_kind") or "") != "oblique":
        return ""
    cached = str(attrs.get("layout_image_url") or "").strip()
    if cached:
        return cached
    try:
        yaw = int(attrs.get("view_angle_from_main")) % 360
    except (TypeError, ValueError):
        return ""
    if is_orthogonal_yaw(yaw):
        return ""
    script = str(_load_main_attrs(db, entity, str(attrs.get("main_environment") or "")).get("layout_script") or "").strip()
    if not script:
        return ""
    from app.services.script_analysis_flow.environment_layout import script_without_bodies
    from app.services.script_analysis_flow.environment_layout_blender import render_white_model
    from app.services.script_analysis_flow.environment_layout_job import _upload_layout_bytes

    binary = render_white_model(script_without_bodies(script), view=str(yaw))
    url = _upload_layout_bytes(binary, int(user_id))
    attrs["layout_image_url"] = url
    entity.custom_attributes = attrs
    try:
        from sqlalchemy.orm.attributes import flag_modified

        flag_modified(entity, "custom_attributes")
    except Exception:
        pass
    return url


def reused_plate_url(entity: Any, db: Any) -> str:
    """An empty oblique plate reuses the image already painted for the same key."""
    if entity is None or db is None:
        return ""
    if str(getattr(entity, "image_url", "") or "").strip():
        return ""
    key = str(_attrs(entity).get("plate_reuse_key") or "").strip()
    project_id = int(getattr(entity, "project_id", 0) or 0)
    if not key or project_id <= 0:
        return ""
    from app.models.all_models import Entity
    from app.services.soft_delete import _active_entity_clause

    entity_id = int(getattr(entity, "id", 0) or 0)
    rows = (
        db.query(Entity)
        .filter(Entity.project_id == project_id, Entity.type.ilike("%env%"), _active_entity_clause())
        .all()
    )
    for row in rows:
        if int(getattr(row, "id", 0) or 0) == entity_id:
            continue
        if str(_attrs(row).get("plate_reuse_key") or "").strip() != key:
            continue
        url = str(getattr(row, "image_url", "") or "").strip()
        if url:
            return url
    return ""


def split_quad_image(image: Any) -> Dict[str, Any]:
    """Cut a 2×2 style sheet into 望北、望东、望南、望西."""
    width, height = image.size
    half_w, half_h = width // 2, height // 2
    boxes = {
        "左上": (0, 0, half_w, half_h),
        "右上": (half_w, 0, width, half_h),
        "左下": (0, half_h, half_w, height),
        "右下": (half_w, half_h, width, height),
    }
    return {name: image.crop(box) for name, box in boxes.items()}


def _edge_points(image: Any, size: Tuple[int, int] = (160, 90)) -> set:
    gray = image.convert("L").resize(size)
    pixels = gray.load()
    width, height = gray.size
    found = set()
    for y in range(height - 1):
        for x in range(width - 1):
            here = pixels[x, y]
            if abs(int(here) - int(pixels[x + 1, y])) >= 28 or abs(int(here) - int(pixels[x, y + 1])) >= 28:
                found.add((x, y))
    return found


def contours_hold(clay: Any, painted: Any) -> bool:
    """The painted sheet still meets the clay edges. A blank clay does not fail the paint."""
    clay_edges = _edge_points(clay)
    if len(clay_edges) < 40:
        return True
    painted_edges = _edge_points(painted)
    near = set()
    for x, y in painted_edges:
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                near.add((x + dx, y + dy))
    hit = sum(1 for point in clay_edges if point in near)
    return hit / len(clay_edges) >= 0.28


def local_upload_file(url: str, upload_dir: str) -> str:
    text = str(url or "").strip().split("?", 1)[0]
    marker = "/uploads/"
    if marker in text:
        relative = text.split(marker, 1)[1]
    elif text.startswith("uploads/"):
        relative = text[len("uploads/") :]
    else:
        return ""
    if not upload_dir or not relative:
        return ""
    root = os.path.normpath(upload_dir)
    path = os.path.normpath(os.path.join(root, relative.replace("/", os.sep)))
    if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
        return ""
    return path
