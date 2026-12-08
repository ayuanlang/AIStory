# -*- coding: utf-8 -*-
"""One Blender scene per script scene, with every environment and the opening people.

Physical layout renders that scene with people still at the opening boxes.
Shot framing only turns the camera. Staging and storyboard read those pictures.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

_LOOK_VIEW = {"北": "north", "东": "east", "南": "south", "西": "west"}
_CHANGE_RE = re.compile(r"物理建置变=(变|不变)")
_OCCUPY_RE = re.compile(r"占用=([^｜|\n]+)")
_ROOM_GAP = 4.0
_MAX_VIEWS = 4


def _span(boxes: Sequence[Dict[str, Any]]) -> float:
    if not boxes:
        return 0.0
    lo = min(float(box.get("east") or 0) - float(box.get("along_east") or 0.4) / 2 for box in boxes)
    hi = max(float(box.get("east") or 0) + float(box.get("along_east") or 0.4) / 2 for box in boxes)
    return max(0.0, hi - lo)


def _moved(box: Dict[str, Any], east_offset: float) -> Dict[str, Any]:
    copied = dict(box)
    copied["east"] = float(box.get("east") or 0) + float(east_offset)
    return copied


def environment_names(text: str) -> List[str]:
    """Environment names written on 占用, 全场调度, and 开场. The measurement block is not a source."""
    names: List[str] = []

    def add(raw: str) -> None:
        name = re.sub(r"^主环境\s*[:：]\s*", "", str(raw or "").strip())
        name = name.split("｜")[0].split("|")[0].strip()
        if not name or "=" in name or name.startswith("【") or name in names:
            return
        names.append(name)

    for match in _OCCUPY_RE.finditer(str(text or "")):
        add(match.group(1))
    in_block = False
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.startswith("【白模测算】"):
            in_block = True
            continue
        if line.startswith("【/白模测算】"):
            in_block = False
            continue
        if in_block or not line or re.search(r"(?:^|[｜|])(?:具|人|件)=", line):
            continue
        if line.startswith("环境="):
            add(line.split("=", 1)[1])
        elif line.startswith("开场="):
            parts = re.split(r"[｜|]", line)
            if len(parts) >= 2:
                add(parts[1])
    return names


def compose_scene_layout(text: str) -> Tuple[str, Dict[str, float]]:
    """People and props from each beat, shifted so rooms do not share 东0北0. Furniture stays on the environment asset."""
    from app.services.script_analysis_flow.environment_layout import occupant_mass_script

    parts: List[str] = []
    offsets: Dict[str, float] = {}
    cursor = 0.0
    seen = set()
    for plan in beat_physical_plan(text):
        if plan.get("change") == "不变":
            continue
        name = str(plan.get("env") or "").strip() or "环境"
        if name in seen:
            continue
        people = list(plan.get("people") or [])
        props = list(plan.get("props") or [])
        boxes = people + props
        if not boxes:
            continue
        seen.add(name)
        offsets[name] = cursor
        body = occupant_mass_script([_moved(box, cursor) for box in boxes])
        if body:
            parts.append(f"# 环境={name}\n" + body)
        cursor += (_span(boxes) or 4.0) + _ROOM_GAP
    if not parts:
        return "", {}
    return "FOCAL_MM = 35\n" + "\n".join(parts), offsets


def compose_scene_script(text: str) -> str:
    script, _offsets = compose_scene_layout(text)
    return script


def user_message_content(text: str, urls: Sequence[str]) -> Any:
    """Text stays text. Picture urls become image parts the chat call already accepts."""
    clean = [str(url).strip() for url in urls if str(url or "").strip()]
    if not clean:
        return text
    parts: List[Dict[str, Any]] = [{"type": "text", "text": text}]
    for url in clean:
        parts.append({"type": "image_url", "image_url": {"url": url}})
    return parts


def reference_block(record: Dict[str, Any]) -> str:
    opening = str(record.get("opening_url") or "").strip()
    beats = [row for row in (record.get("beats") or []) if isinstance(row, dict) and str(row.get("url") or "").strip()]
    if not opening and not beats:
        return ""
    lines = [
        "【白模参考】",
        "这一场白模含本场全部环境。人在物理编排的开场位置。拍摄编排只转了机位。",
        "建置和分镜用这些图核对这一机位里看得见谁。已锁的米和朝向仍以正文为准。",
    ]
    if opening:
        lines.append(f"开场={opening}")
    for row in beats:
        lines.append(f"{row.get('beat') or ''}｜望={row.get('look') or ''}｜{row.get('url')}")
    lines.append("【/白模参考】")
    return "\n".join(lines)


def clay_image_urls(record: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    opening = str(record.get("opening_url") or "").strip()
    if opening:
        urls.append(opening)
    for row in record.get("beats") or []:
        if not isinstance(row, dict):
            continue
        url = str(row.get("url") or "").strip()
        if url and url not in urls:
            urls.append(url)
        if len(urls) >= 1 + _MAX_VIEWS:
            break
    return urls


def _safe_key(value: Any) -> str:
    token = re.sub(r"[^0-9A-Za-z_\-]+", "_", str(value or "").strip())
    return token[:80] or "scene"


def _record_path(project_id: int, episode_id: int, scene_id: str) -> str:
    from app.core.config import settings

    folder = os.path.join(settings.UPLOAD_DIR, "scene_clay")
    if not os.path.isabs(folder):
        folder = os.path.abspath(folder)
    os.makedirs(folder, exist_ok=True)
    name = f"{int(project_id)}_{int(episode_id)}_{_safe_key(scene_id)}.json"
    return os.path.join(folder, name)


def load_scene_clay(project_id: int, episode_id: int, scene_id: str) -> Dict[str, Any]:
    path = _record_path(project_id, episode_id, scene_id)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_scene_clay(project_id: int, episode_id: int, scene_id: str, record: Dict[str, Any]) -> None:
    path = _record_path(project_id, episode_id, scene_id)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False)


def _upload(binary: bytes, user_id: int, suffix: str = "png", content_type: str = "image/png") -> str:
    from app.services.script_analysis_flow.environment_layout_job import _upload_layout_bytes

    return _upload_layout_bytes(binary, int(user_id or 0), suffix=suffix, content_type=content_type)


def _beat_id(token: str) -> str:
    text = str(token or "").strip()
    if text.isdigit():
        return str(int(text))
    found = re.search(r"(\d+)", text)
    if found and found.group(1).isdigit():
        return str(int(found.group(1)))
    return text


def _occupy_name(body: str) -> str:
    match = _OCCUPY_RE.search(str(body or ""))
    if match is None:
        return ""
    name = re.sub(r"^主环境\s*[:：]\s*", "", match.group(1).strip())
    return name.split("｜")[0].strip()


_NAMED_RE = re.compile(r"CHAR:\[@[^\]]+\]|PROP:\[[^\]]+\]")
_POSE_WORDS = {"站", "坐", "卧", "躺"}
_FACE_WORDS = {"东", "南", "西", "北", "上"}


def _returned_pose_face(fields: Dict[str, str]) -> Tuple[str, str]:
    pose = str(fields.get("姿态") or "").strip()
    if pose not in _POSE_WORDS:
        pose = ""
    elif pose == "躺":
        pose = "卧"
    face = str(fields.get("罗盘朝向") or "").strip()
    if face not in _FACE_WORDS:
        face = str(fields.get("朝向") or "").strip()
    if face not in _FACE_WORDS:
        face = ""
    return pose, face


def _attach_returned_pose(body: str, rows: List[Dict[str, Any]]) -> None:
    """Copy 姿态 and 罗盘朝向 already written on a named line. Do not infer them."""
    from app.services.script_analysis_flow.framing_visibility import _fields

    found: Dict[str, Tuple[str, str]] = {}
    for raw in str(body or "").splitlines():
        name = _NAMED_RE.search(raw)
        if name is None:
            continue
        pose, face = _returned_pose_face(_fields(raw))
        if pose or face:
            found[name.group(0)] = (pose, face)
    for row in rows:
        pose, face = found.get(str(row.get("name") or ""), ("", ""))
        if pose and not str(row.get("pose") or "").strip():
            row["pose"] = pose
        if face and not str(row.get("face") or "").strip():
            row["face"] = face


def _body_boxes(body: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    from app.services.script_analysis_flow.environment_layout_job import _SHAPE_WORDS
    from app.services.script_analysis_flow.framing_visibility import _box_from, _fields

    people: List[Dict[str, Any]] = []
    props: List[Dict[str, Any]] = []
    for raw in str(body or "").splitlines():
        fields = _fields(raw)
        if not fields:
            continue
        state = str(fields.get("在场") or "").strip()
        if state.startswith("待") or ("东" not in fields and "北" not in fields):
            continue
        if "人" in fields:
            box = _box_from("人", fields)
            if box is not None:
                box["face"] = _opening_face(raw)
                _keep_opening(raw, box)
                people.append(box)
        if "件" in fields:
            box = _box_from("件", fields)
            if box is not None:
                box["face"] = _opening_face(raw)
                shape = str(fields.get("形体") or "").strip()
                if shape in _SHAPE_WORDS:
                    box["shape"] = shape
                _keep_opening(raw, box)
                props.append(box)
    return people, props


def _still_present_props(body: str) -> List[str]:
    """Prop names this beat already marked present. The box may have been left off."""
    from app.services.script_analysis_flow.framing_visibility import _fields

    names: List[str] = []
    for raw in str(body or "").splitlines():
        text = raw.strip()
        if not text.startswith("PROP:"):
            continue
        head = text.split("｜")[0].strip()
        state = str(_fields(text).get("在场") or "").strip()
        if state in {"仍在", "开场", "入画"} and head not in names:
            names.append(head)
    return names


def _carry_omitted_props(plans: List[Dict[str, Any]]) -> None:
    """A changed beat that still marks a prop present keeps the last beat's box. No new meters."""
    remembered: Dict[str, Dict[str, Any]] = {}
    for plan in plans:
        if plan.get("change") == "不变":
            continue
        have = {str(box.get("name") or "").strip() for box in plan.get("props") or []}
        for name in _still_present_props(str(plan.get("body") or "")):
            if name in have or name not in remembered:
                continue
            plan["props"].append(dict(remembered[name]))
            have.add(name)
        for box in plan.get("props") or []:
            name = str(box.get("name") or "").strip()
            if name:
                remembered[name] = box


def beat_physical_plan(layout_text: str) -> List[Dict[str, Any]]:
    """One row per beat. People and props come from that beat's lines. 不变 points at the previous beat that changed."""
    from app.services.script_analysis_flow.framing_visibility import _split_beats

    names = environment_names(layout_text)
    sole_env = names[0] if len(names) == 1 else ""
    _header, beats = _split_beats(layout_text)
    plans: List[Dict[str, Any]] = []
    for raw_id, body in beats:
        beat = _beat_id(raw_id)
        if not beat:
            continue
        people, props = _body_boxes(body)
        _attach_returned_pose(body, people)
        _attach_returned_pose(body, props)
        plans.append({
            "beat": beat,
            "body": body,
            "change": (_CHANGE_RE.search(body).group(1) if _CHANGE_RE.search(body) else "变"),
            "env": _occupy_name(body) or sole_env,
            "people": people,
            "props": props,
        })
    last = ""
    for plan in plans:
        if plan["change"] == "不变" and last:
            plan["source"] = last
            continue
        plan["change"] = "变"
        plan["source"] = plan["beat"]
        last = plan["beat"]
    remembered_people: List[Dict[str, Any]] = []
    remembered_props: List[Dict[str, Any]] = []
    for plan in plans:
        if plan["change"] == "不变":
            continue
        if plan["people"] or plan["props"]:
            remembered_people = list(plan["people"])
            remembered_props = list(plan["props"])
            continue
        if remembered_people or remembered_props:
            plan["people"] = [dict(box) for box in remembered_people]
            plan["props"] = [dict(box) for box in remembered_props]
            continue
        remembered_people = list(plan["people"])
        remembered_props = list(plan["props"])
    _carry_omitted_props(plans)
    return plans


def _plan_named(plans: Sequence[Dict[str, Any]], beat_id: str) -> Dict[str, Any]:
    key = _beat_id(beat_id)
    for plan in plans:
        if plan["beat"] == key:
            return plan
    raise ValueError("这一拍不在物理编排里")


def beat_mass_script(
    layout_text: str,
    beat_id: str,
    layout_scripts: Optional[Dict[str, str]] = None,
) -> str:
    """The environment asset is the room. This beat's people and props are added on that room."""
    from app.services.script_analysis_flow.environment_layout import (
        drop_wall_screens,
        merge_occupant_script,
        occupant_mass_script,
        script_without_bodies,
    )
    from app.services.script_analysis_flow.environment_layout_job import apply_returned_forms

    plans = beat_physical_plan(layout_text)
    plan = _plan_named(plans, beat_id)
    source = _plan_named(plans, plan["source"])
    env = str(source.get("env") or plan.get("env") or "")
    stored = str((layout_scripts or {}).get(env) or "").strip()
    people = list(source.get("people") or [])
    props = list(source.get("props") or [])
    occupants = occupant_mass_script([*people, *props])
    forms: Dict[str, Dict[str, str]] = {}
    for box in [*people, *props]:
        label = str(box.get("name") or "").strip()
        if not label:
            continue
        row = forms.setdefault(label, {})
        if str(box.get("shape") or "").strip():
            row["shape"] = str(box.get("shape") or "").strip()
        elif str(box.get("kind") or "") in {"件", "prop", "道具"} and not str(row.get("shape") or "").strip():
            row["shape"] = "体"
        if str(box.get("pose") or "").strip():
            row["pose"] = str(box.get("pose") or "").strip()
        if str(box.get("face") or "").strip():
            row["face"] = str(box.get("face") or "").strip()
    if stored:
        body = drop_wall_screens(merge_occupant_script(script_without_bodies(stored), occupants))
    else:
        body = occupants
    return apply_returned_forms(body, forms)


_FORM_SYSTEM = """你只补白模要画的三样：形体、姿态、朝向。不要写别的。
输入是物理编排成稿。已经写明的形体、姿态、朝向，逐字抄回。朝向是东、南、西、北、上。旧稿写了罗盘朝向，抄罗盘朝向。
没写的，只按这一场这个人怎么用这一具、是站着、坐着还是躺着、脸或使用面朝哪一向来补。
不要因为名字里有椅、桌、床、门、窗、灯、屏这些字就选一个形体。看不出来写无。
每一行：名=注册名｜形体=｜姿态=｜朝向=
形体只许座、榻、案、柜、柱、灯、屏、门、窗、墙、地、顶、坡、体、无。
姿态只许站、坐、卧、无。不是人就写无。
朝向只许东、南、西、北、上、无。"""
_FORM_LINE = re.compile(
    r"名=(?P<name>[^｜|\n]+)[｜|]形体=(?P<shape>[^｜|\n]*)[｜|]姿态=(?P<pose>[^｜|\n]*)[｜|]朝向=(?P<face>[^｜|\n]*)"
)
_MASS_HEAD = re.compile(r'^mass\("(?P<name>[^"]+)",\s*"(?P<kind>[^"]+)"')


def _names_missing_form(script: str) -> List[str]:
    missing: List[str] = []
    for raw in str(script or "").splitlines():
        found = _MASS_HEAD.match(raw.strip())
        if found is None:
            continue
        if found.group("kind") == "person":
            if 'pose="' not in raw:
                missing.append(found.group("name"))
        elif found.group("kind") == "prop":
            continue
        elif 'shape="' not in raw:
            missing.append(found.group("name"))
    return missing


async def fill_form_sheet(
    script: str,
    layout_text: str,
    user_id: int,
    username: str = "",
    project_id: int = 0,
) -> str:
    """One call fills shape, pose and facing the layout did not already write. A failure leaves those blank."""
    from app.services.script_analysis_flow.environment_layout_job import apply_returned_forms

    missing = _names_missing_form(script)
    if not missing or not int(user_id or 0):
        return script
    from app.db.session import SessionLocal
    from app.models.all_models import User
    from app.services.billing_service import billing_service
    from app.services.llm_service import llm_service
    from app.services.model_invocation_billing import (
        _cancel_reservation_quietly,
        _finalize_model_invocation_billing,
    )
    from app.services.script_analysis_llm_config import _resolve_script_analysis_dropdown_llm_config

    names = "、".join(missing[:40])
    messages = [
        {"role": "system", "content": _FORM_SYSTEM},
        {
            "role": "user",
            "content": "这些名字还缺形体、姿态或朝向：" + names + "\n只补这些名字。\n\n" + str(layout_text or "")[:12000],
        },
    ]
    db = SessionLocal()
    reservation = None
    reservation_tx_id = None
    user = None
    provider = ""
    model = ""
    try:
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user is None:
            return script
        llm_config, selected_dropdown_id, _, _ = _resolve_script_analysis_dropdown_llm_config(
            db, int(user_id), "script_analysis", None, context="environment_layout",
        )
        provider = str(llm_config.get("provider") or "").strip()
        model = str(llm_config.get("model") or "").strip()
        if not provider or not model:
            return script
        raw_config = llm_config.get("config")
        api_config = dict(raw_config) if isinstance(raw_config, dict) else {}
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
                    "item": "white_model_form",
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
            billing_service.check_can_proceed(
                user, billing_service.estimate_cost(db, "analysis_character", provider, model)
            )
        call_config = {
            "provider": provider,
            "api_key": str(llm_config.get("api_key") or "").strip() or None,
            "base_url": str(llm_config.get("base_url") or "").strip() or None,
            "model": model,
            "config": {
                **api_config,
                "__resolved_user_id": int(user_id),
                "__resolved_user_name": username,
                "__resolved_project_id": int(project_id or 0),
                "__resolved_action": "白模形体",
                "__selected_system_api_id": selected_dropdown_id,
            },
        }
    except Exception:
        logger.warning("[scene_clay] form sheet skipped", exc_info=True)
        if reservation is not None:
            _cancel_reservation_quietly(db, reservation, reason="form sheet skipped")
        return script
    finally:
        db.close()
    try:
        response = await llm_service.chat_completion_with_fallback(messages, call_config)
    except Exception:
        logger.warning("[scene_clay] form sheet call failed", exc_info=True)
        db = SessionLocal()
        try:
            if reservation is not None:
                _cancel_reservation_quietly(db, reservation, reason="form sheet call failed")
        finally:
            db.close()
        return script
    content = str((response or {}).get("content") or "") if isinstance(response, dict) else ""
    forms: Dict[str, Dict[str, str]] = {}
    allowed = set(missing)
    for found in _FORM_LINE.finditer(content):
        name = found.group("name").strip()
        if name not in allowed:
            continue
        forms[name] = {
            "shape": found.group("shape").strip(),
            "pose": found.group("pose").strip(),
            "face": found.group("face").strip(),
        }
    db = SessionLocal()
    try:
        if user is not None and provider and model:
            _finalize_model_invocation_billing(
                db=db,
                current_user=user,
                task_type="analysis_character",
                provider=provider,
                model=model,
                reservation_tx=reservation,
                reservation_tx_id=reservation_tx_id,
                item="white_model_form",
                usage_payload=(response or {}).get("usage") if isinstance(response, dict) else None,
            )
    except Exception:
        logger.warning("[scene_clay] form sheet billing skipped", exc_info=True)
    finally:
        db.close()
    return apply_returned_forms(script, forms)


def beat_shot_camera(framing_text: str, beat_id: str) -> Dict[str, Any]:
    """This beat's framing camera. One position, not the four-grid."""
    from app.services.script_analysis_flow.framing_visibility import parse_framing

    key = _beat_id(beat_id)
    for shot in (parse_framing(framing_text) or {}).get("shots") or []:
        if _beat_id(str(shot.get("beat") or "")) != key:
            continue
        look = str(shot.get("look") or "")
        if look not in _LOOK_VIEW:
            return {}
        return {
            "east": shot.get("east"),
            "north": shot.get("north"),
            "height": shot.get("height"),
            "look": look,
            "subject": str(shot.get("subject") or ""),
            "field": shot.get("field") or "",
            "shot_size": str(shot.get("shot_size") or ""),
        }
    return {}


def beat_record(record: Dict[str, Any], beat_id: str) -> Dict[str, str]:
    beats = record.get("beats") if isinstance(record.get("beats"), dict) else {}
    row = beats.get(_beat_id(beat_id))
    return dict(row) if isinstance(row, dict) else {}


def stored_physical_script(record: Dict[str, Any], plan: Dict[str, Any]) -> str:
    """The physical plate's room, people, and props. The camera is not in this script."""
    own = str(beat_record(record, str(plan.get("beat") or "")).get("script") or "").strip()
    if own:
        return own
    if str(plan.get("change") or "") == "不变":
        return str(beat_record(record, str(plan.get("source") or "")).get("script") or "").strip()
    return ""


def _clock(moment: Optional[datetime] = None) -> str:
    return (moment or datetime.now()).strftime("%Y-%m-%d %H:%M")


def _write_beat(project_id: int, episode_id: int, scene_id: str, beat_id: str, row: Dict[str, Any]) -> Dict[str, Any]:
    row = dict(row)
    if str(row.get("clay_url") or "").strip() and "clay_at" not in row:
        row["clay_at"] = _clock()
    if str(row.get("physical_url") or "").strip() and "physical_at" not in row:
        row["physical_at"] = _clock()
    if str(row.get("motion_url") or "").strip() and "motion_at" not in row:
        row["motion_at"] = _clock()
    record = load_scene_clay(project_id, episode_id, scene_id)
    beats = record.get("beats") if isinstance(record.get("beats"), dict) else {}
    key = _beat_id(beat_id)
    current = dict(beats.get(key) or {}) if isinstance(beats.get(key), dict) else {}
    current.update(row)
    beats[key] = current
    record["beats"] = beats
    _save_scene_clay(project_id, episode_id, scene_id, record)
    return current


def _render(script: str, view: str, shot: Optional[Dict[str, Any]] = None, describe_out: Optional[List[Dict[str, Any]]] = None) -> bytes:
    from app.services.script_analysis_flow.environment_layout_blender import render_white_model

    return render_white_model(script, view, shot=shot, describe_out=describe_out)


_MOVE_PAIR_RE = re.compile(
    r"(?<!沿)东=\s*(?P<east>-?[\d.]+)\s*[｜|]\s*(?<!沿)北=\s*(?P<north>-?[\d.]+)"
)


def _opening_pair(raw: str):
    """东、北 before 停点 are the opening. The pair after 停点 is the stop."""
    if "停点" not in str(raw or ""):
        return None
    head, _, tail = str(raw).partition("停点")
    opened = _MOVE_PAIR_RE.search(head)
    stopped = _MOVE_PAIR_RE.search(tail)
    if opened is None or stopped is None:
        return None
    return (
        (float(opened.group("east")), float(opened.group("north"))),
        (float(stopped.group("east")), float(stopped.group("north"))),
    )


def _keep_opening(raw: str, box: Dict[str, Any]) -> None:
    pair = _opening_pair(raw)
    if pair is None:
        return
    box["east"], box["north"] = pair[0]


def place_opening(script: str, body: str) -> str:
    """A saved mass that copied the stop is put back on the opening."""
    wanted = {}
    for raw in str(body or "").splitlines():
        named = _NAMED_RE.search(raw)
        pair = _opening_pair(raw)
        if named is None or pair is None:
            continue
        wanted[named.group(0)] = pair[0]
    if not wanted:
        return script
    lines = []
    for raw in str(script or "").splitlines():
        replaced = raw
        for name, (east, north) in wanted.items():
            if f'mass("{name}"' not in raw:
                continue
            replaced = re.sub(r"east=-?[\d.]+", f"east={east:.3f}", replaced, count=1)
            replaced = re.sub(r"north=-?[\d.]+", f"north={north:.3f}", replaced, count=1)
        lines.append(replaced)
    return "\n".join(lines)


def _opening_face(raw: str) -> str:
    """朝向 before 停点 is the opening. A later 朝向 on the same line is the stop."""
    from app.services.script_analysis_flow.framing_visibility import _face_token, _fields

    text = str(raw or "")
    head, sep, _tail = text.partition("停点")
    return _face_token(_fields(head if sep else text))


def _stop_face(raw: str) -> str:
    from app.services.script_analysis_flow.framing_visibility import _face_token, _fields

    _head, sep, tail = str(raw or "").partition("停点")
    if not sep:
        return ""
    return _face_token(_fields(tail))


def _later_face(name: str, beat_id: str, layout_text: str) -> str:
    """The next beat's opening facing is this beat's facing after it stops."""
    if not layout_text or not beat_id:
        return ""
    current = _beat_id(beat_id)
    seen = False
    for plan in beat_physical_plan(layout_text):
        if not seen:
            if plan["beat"] == current:
                seen = True
            continue
        if plan.get("change") == "不变":
            continue
        for line in str(plan.get("body") or "").splitlines():
            named = _NAMED_RE.search(line)
            if named is None or named.group(0) != name:
                continue
            face = _opening_face(line)
            if face:
                return face
        break
    return ""


def _landing_face(name: str, stop: Tuple[float, float], layout_text: str) -> str:
    """全场调度落点，只在东、北就是这一停点时给出朝向。"""
    from app.services.script_analysis_flow.framing_visibility import _face_token, _fields, _num

    for raw in str(layout_text or "").splitlines():
        line = raw.strip()
        if not line.startswith("落点=") or name not in line:
            continue
        fields = _fields(line)
        face = _face_token(fields)
        if not face or "东" not in fields or "北" not in fields:
            continue
        if abs(_num(fields["东"]) - stop[0]) < 0.05 and abs(_num(fields["北"]) - stop[1]) < 0.05:
            return face
    return ""


def walk_motion(body: str, script: str = "", layout_text: str = "", beat_id: str = "") -> str:
    """Locked-camera walk. Opening is the pair before 停点. Stop is the pair after it.

    People who only turn their eyes stay. The lens is not part of this text.
    Facing turns only when the stop facing is already written and differs.
    """
    present = {found.group("name") for found in _MASS_RE.finditer(str(script or ""))}
    moves = []
    for raw in str(body or "").splitlines():
        if "站位变=是" not in raw:
            continue
        named = _NAMED_RE.search(raw)
        pair = _opening_pair(raw)
        if named is None or pair is None:
            continue
        name = named.group(0)
        start, stop = pair
        if abs(start[0] - stop[0]) < 0.01 and abs(start[1] - stop[1]) < 0.01:
            continue
        if name not in present:
            continue
        opening_face = _opening_face(raw)
        stop_face = _stop_face(raw) or _later_face(name, beat_id, layout_text) or _landing_face(name, stop, layout_text) or opening_face
        turn = opening_face if opening_face and stop_face and opening_face != stop_face else ""
        moves.append((name, start, stop, turn, stop_face if turn else ""))
    if not moves:
        return ""
    lines = ["LOCK=shot", "SECONDS=4", "FPS=8"]
    for name, start, stop, opening_face, stop_face in moves:
        start_face = f" face={opening_face}" if opening_face else ""
        end_face = f" face={stop_face}" if stop_face else ""
        lines.append(f'MOVE "{name}" t=0 east={start[0]:.3f} north={start[1]:.3f}{start_face}')
        lines.append(f'MOVE "{name}" t=4 east={stop[0]:.3f} north={stop[1]:.3f}{end_face}')
    return "\n".join(lines)


_LOOK_AXIS = {"北": (0.0, 1.0), "东": (1.0, 0.0), "南": (0.0, -1.0), "西": (-1.0, 0.0)}


def _walk_marks(script: str, body: str) -> List[Tuple[float, float, float, float, float, float]]:
    found = {match.group("name"): match for match in _MASS_RE.finditer(str(script or ""))}
    marks: List[Tuple[float, float, float, float, float, float]] = []
    for raw in str(body or "").splitlines():
        if "站位变=是" not in raw:
            continue
        named = _NAMED_RE.search(raw)
        pair = _opening_pair(raw)
        if named is None or pair is None or named.group(0) not in found:
            continue
        mass = found[named.group(0)]
        bottom = float(mass.group("bottom"))
        top = bottom + float(mass.group("height"))
        half_e = abs(float(mass.group("along_east"))) / 2.0
        half_n = abs(float(mass.group("along_north"))) / 2.0
        for east, north in pair:
            marks.append((east, north, bottom, top, half_e, half_n))
    return marks


def _mark_inside(east: float, north: float, height: float, field: float, look: str, mark: Tuple[float, float, float, float, float, float]) -> bool:
    """Whole body, feet included, inside the locked field. The field itself stays."""
    dx, dy = _LOOK_AXIS[look]
    px, py, bottom, top, half_e, half_n = mark
    depth = (px - east) * dx + (py - north) * dy
    if depth < 0.40:
        return False
    lateral = abs((px - east) * (-dy) + (py - north) * dx)
    half = half_e * abs(dy) + half_n * abs(dx)
    tan_h = math.tan(math.radians(min(120.0, max(float(field), 1.0)) / 2.0))
    tan_v = tan_h * 9.0 / 16.0
    if lateral + half + 0.05 > depth * tan_h:
        return False
    if height - bottom + 0.04 > depth * tan_v:
        return False
    if top + 0.04 - height > depth * tan_v:
        return False
    return True


def frame_walk_camera(camera: Dict[str, Any], script: str, body: str) -> Dict[str, Any]:
    """Keep the locked look, field, and height. Slide until the opening and the stop are in frame.

    Back up against the look, then sideways, and stop at a closed wall or door.
    The field is not opened. People who are not walking stay where they are.
    """
    look = str(camera.get("look") or "")
    if look not in _LOOK_AXIS:
        return camera
    camera = pull_indoors(camera, script)
    marks = _walk_marks(script, body)
    if not marks:
        return camera
    field = float(camera.get("field") or 47)
    height = float(camera.get("height") or 1.6)
    east0 = float(camera.get("east") or 0)
    north0 = float(camera.get("north") or 0)
    dx, dy = _LOOK_AXIS[look]
    solids = [row for row in _mass_rows(script) if row["kind"] in {"furniture", "wall", "door"}]

    def legal(east: float, north: float) -> bool:
        if any(_lens_in_mass(east, north, height, row) for row in solids):
            return False
        stop = _retreat_stop(script, look, east, north)
        if stop is None:
            return True
        along = north if look in {"北", "南"} else east
        if look in {"北", "东"}:
            return along + 1e-3 >= stop
        return along <= stop + 1e-3

    def holds(east: float, north: float) -> bool:
        return legal(east, north) and all(
            _mark_inside(east, north, height, field, look, mark) for mark in marks
        )

    if holds(east0, north0):
        return camera
    sides = [0.0]
    for step in range(1, 81):
        sides.append(step * 0.05)
        sides.append(-step * 0.05)
    found_at: Optional[Tuple[float, float]] = None
    for back_i in range(0, 121):
        back = back_i * 0.05
        for side in sides:
            east = east0 - dx * back - dy * side
            north = north0 - dy * back + dx * side
            if holds(east, north):
                found_at = (east, north)
                break
        if found_at is not None:
            break
    if found_at is None:
        return camera
    fitted = dict(camera)
    fitted["east"] = round(found_at[0], 3)
    fitted["north"] = round(found_at[1], 3)
    fitted["field"] = camera.get("field")
    for key in ("aim_east", "aim_north", "aim_high"):
        fitted.pop(key, None)
    return fitted


async def render_scene_opening(
    *,
    layout_text: str,
    user_id: int,
    project_id: int,
    episode_id: int,
    scene_id: str,
) -> None:
    """Physical layout: one white model of this scene, people included."""
    try:
        script, offsets = compose_scene_layout(layout_text)
        if not script.strip():
            return
        record = load_scene_clay(project_id, episode_id, scene_id)
        record["script"] = script
        record["offsets"] = offsets
        _save_scene_clay(project_id, episode_id, scene_id, record)
        binary = await asyncio.to_thread(_render, script, "")
        record["opening_url"] = _upload(binary, user_id)
        _save_scene_clay(project_id, episode_id, scene_id, record)
    except Exception:
        logger.warning("[scene_clay] opening render skipped scene=%s", scene_id, exc_info=True)


async def render_scene_turns(
    *,
    framing_text: str,
    user_id: int,
    project_id: int,
    episode_id: int,
    scene_id: str,
) -> Tuple[str, List[str]]:
    """Shot framing turns the camera. People stay at the opening boxes."""
    try:
        from app.services.script_analysis_flow.framing_visibility import parse_framing

        record = load_scene_clay(project_id, episode_id, scene_id)
        script = str(record.get("script") or "").strip() or compose_scene_script(framing_text)
        if not script:
            return "", []
        record["script"] = script
        shots = list((parse_framing(framing_text) or {}).get("shots") or [])
        views: List[str] = []
        for shot in shots:
            view = _LOOK_VIEW.get(str(shot.get("look") or ""))
            if view and view not in views:
                views.append(view)
            if len(views) >= _MAX_VIEWS:
                break
        rendered: Dict[str, str] = {}
        for view in views:
            binary = await asyncio.to_thread(_render, script, view)
            rendered[view] = _upload(binary, user_id)
        opening = str(record.get("opening_url") or "").strip()
        beats: List[Dict[str, str]] = []
        for shot in shots:
            look = str(shot.get("look") or "")
            view = _LOOK_VIEW.get(look, "")
            url = rendered.get(view) or opening
            if not url:
                continue
            beats.append({
                "beat": str(shot.get("beat") or ""),
                "look": look,
                "view": view,
                "url": url,
            })
        record["beats"] = beats
        _save_scene_clay(project_id, episode_id, scene_id, record)
        return reference_block(record), clay_image_urls(record)
    except Exception:
        logger.warning("[scene_clay] camera turn skipped scene=%s", scene_id, exc_info=True)
        record = load_scene_clay(project_id, episode_id, scene_id)
        return reference_block(record), clay_image_urls(record)


def read_beat_white_model(project_id: int, episode_id: int, scene_id: str, beat_id: str) -> Dict[str, Any]:
    path = _record_path(project_id, episode_id, scene_id)
    row = beat_record(load_scene_clay(project_id, episode_id, scene_id), beat_id)
    if os.path.isfile(path):
        born = _clock(datetime.fromtimestamp(os.path.getmtime(path)))
        missing = {}
        if str(row.get("clay_url") or "").strip() and not str(row.get("clay_at") or "").strip():
            missing["clay_at"] = born
        if str(row.get("physical_url") or "").strip() and not str(row.get("physical_at") or "").strip():
            missing["physical_at"] = born
        if missing:
            row = _write_beat(project_id, episode_id, scene_id, beat_id, missing)
    return {
        "beat": _beat_id(beat_id),
        "change": str(row.get("change") or ""),
        "env": str(row.get("env") or ""),
        "reused": bool(row.get("reused")),
        "physical_url": str(row.get("physical_url") or ""),
        "clay_url": str(row.get("clay_url") or ""),
        "motion_url": str(row.get("motion_url") or ""),
        "motion_script": str(row.get("motion_script") or ""),
        "physical_at": str(row.get("physical_at") or ""),
        "clay_at": str(row.get("clay_at") or ""),
        "motion_at": str(row.get("motion_at") or ""),
        "physical_blender": str(row.get("physical_blender") or ""),
        "clay_blender": str(row.get("clay_blender") or ""),
    }


def clay_scene_markers(scene_no: str, shot_code: str = "", episode_prefix: str = "") -> List[str]:
    """Script markers that may hold this scene's clay, shot code first."""
    from app.services.scene_no_utils import canonicalize_progress_scene_marker

    found: List[str] = []
    match = re.search(r"(EP\d+_SC\d+)", str(shot_code or ""), flags=re.IGNORECASE)
    if match:
        found.append(match.group(1).upper())
    canonical = canonicalize_progress_scene_marker(
        scene_no,
        episode_prefix=str(episode_prefix or "").strip() or "EP01",
    )
    raw = str(scene_no or "").strip()
    for item in (canonical, raw):
        if item and item not in found:
            found.append(item)
    return found


def _beat_clay_ids(beat_ids: Sequence[Any]) -> List[str]:
    found: List[str] = []
    for raw in beat_ids or []:
        key = _beat_id(str(raw or ""))
        if not key or key in found:
            continue
        found.append(key)
    return found


def beat_clay_view(record: Dict[str, Any], beat_ids: Sequence[Any]) -> Dict[str, Any]:
    """Each merged beat's clay still and walk clip, in shot order.

    `still` stays the first beat's clay, for a single-beat shot.
    A saved merge is reused only when those clip urls are unchanged.
    """
    beats = record.get("beats") if isinstance(record.get("beats"), dict) else {}
    ids = _beat_clay_ids(beat_ids)
    first = ids[0] if ids else ""
    opening = beats.get(first) if isinstance(beats.get(first), dict) else {}
    still_url = str((opening or {}).get("clay_url") or "").strip()
    stills: List[Dict[str, str]] = []
    motions: List[Dict[str, str]] = []
    missing_still: List[str] = []
    missing: List[str] = []
    for key in ids:
        row = beats.get(key) if isinstance(beats.get(key), dict) else {}
        clay = str((row or {}).get("clay_url") or "").strip()
        stills.append({
            "beat": key,
            "url": clay,
            "at": str((row or {}).get("clay_at") or "") if clay else "",
        })
        if not clay:
            missing_still.append(key)
        url = str((row or {}).get("motion_url") or "").strip()
        if url:
            motions.append({
                "beat": key,
                "url": url,
                "at": str((row or {}).get("motion_at") or ""),
            })
        else:
            missing.append(key)
    sources = [item["url"] for item in motions]
    saved = record.get("motion_merges") if isinstance(record.get("motion_merges"), dict) else {}
    cached = saved.get("+".join(item["beat"] for item in motions)) if motions else None
    cached_url = ""
    if isinstance(cached, dict) and list(cached.get("sources") or []) == sources:
        cached_url = str(cached.get("url") or "").strip()
    motion_url = sources[0] if len(sources) == 1 else cached_url
    return {
        "beats": ids,
        "still": {
            "beat": first,
            "url": still_url,
            "at": str((opening or {}).get("clay_at") or ""),
        } if still_url else None,
        "stills": stills,
        "missing_still": missing_still,
        "motions": motions,
        "missing_motion": missing,
        "motion_url": motion_url,
        "merged": len(sources) > 1 and bool(motion_url),
    }


def store_motion_merge(project_id: int, episode_id: int, scene_id: str, motions: Sequence[Dict[str, str]], url: str) -> None:
    record = load_scene_clay(project_id, episode_id, scene_id)
    merges = record.get("motion_merges") if isinstance(record.get("motion_merges"), dict) else {}
    key = "+".join(str(item.get("beat") or "") for item in motions)
    merges[key] = {
        "sources": [str(item.get("url") or "") for item in motions],
        "url": str(url or "").strip(),
    }
    record["motion_merges"] = merges
    _save_scene_clay(project_id, episode_id, scene_id, record)


_MASS_RE = re.compile(
    r'mass\("(?P<name>[^"]+)",\s*"(?P<kind>[^"]+)",\s*'
    r"east=(?P<east>-?[\d.]+),\s*north=(?P<north>-?[\d.]+),\s*"
    r"along_east=(?P<along_east>-?[\d.]+),\s*along_north=(?P<along_north>-?[\d.]+),\s*"
    r"height=(?P<height>-?[\d.]+),\s*bottom=(?P<bottom>-?[\d.]+)"
)
def _mass_people(script: str) -> List[Dict[str, float]]:
    people: List[Dict[str, float]] = []
    for found in _MASS_RE.finditer(str(script or "")):
        if found.group("kind") != "person":
            continue
        row = {key: float(found.group(key)) for key in ("east", "north", "along_east", "along_north", "height", "bottom")}
        row["name"] = found.group("name")
        people.append(row)
    return people


def _subject_clause(script: str, name: str) -> str:
    for raw in str(script or "").splitlines():
        if name and name in raw and raw.strip().startswith("mass("):
            return raw
    return ""


def _quoted_arg(line: str, key: str) -> str:
    found = re.search(rf'{re.escape(key)}="([^"]*)"', str(line or ""))
    return found.group(1) if found else ""


# Pelvis on the cushion: seat to the chest bottom (0.23), center 0.115. Depth 0.22, so 0.11 toward the face.
# The sit mesh uses these same meters.
_PELVIS_ABOVE = 0.115
_PELVIS_HALF = 0.11
_LAP_FULL = 0.53


def sitting_levels(span_h: float) -> Tuple[float, float, float]:
    """Head center, head size, and shoulder, in meters above the seat.

    The same three numbers build the clay sit pose. The chest stays at 0.36
    meters, under a chair back, instead of halfway up the sitting-height box.
    """
    chest_z, chest_h, neck_h, head_m = 0.36, 0.26, 0.07, 0.18
    neck_z = chest_z + chest_h * 0.5 + neck_h * 0.5
    head_z = neck_z + neck_h * 0.5 + head_m * 0.5
    crown = head_z + head_m * 0.5
    cap = max(float(span_h), 0.3) * 0.92
    scale = cap / crown if crown > cap else 1.0
    shoulder = (chest_z + chest_h * 0.5) * scale
    return head_z * scale, head_m * scale, shoulder


def _figure_marks(host: Dict[str, float], pose: str, face: str) -> Tuple[float, float, float, float]:
    """Head front, head half, head top and shoulder, as fractions of this box. Same layout as the clay figure."""
    span_e = float(host["along_east"])
    span_n = float(host["along_north"])
    span_h = max(float(host["height"]), 0.3)
    if face in {"东", "西"}:
        wide, deep = span_n, span_e
    elif face in {"南", "北"}:
        wide, deep = span_e, span_n
    else:
        wide = deep = min(span_e, span_n)
    head = min(wide, deep) * 0.46
    if pose == "坐":
        head_z, head_m, shoulder_m = sitting_levels(span_h)
        top = head_z + head_m / 2.0
        return (
            (head_m / 2.0) / max(deep, 0.05),
            (head_m / 2.0) / max(wide, 0.05),
            (top - span_h / 2.0) / span_h,
            (shoulder_m - span_h / 2.0) / span_h,
        )
    if pose == "卧":
        center = span_h * 0.62
        shoulder = span_h * 0.42
    else:
        center = span_h * 0.90
        shoulder = span_h * 0.82
    top = center + head / 2.0
    return (
        (head / 2.0) / max(deep, 0.05),
        (head / 2.0) / max(wide, 0.05),
        (top - span_h / 2.0) / span_h,
        (shoulder - span_h / 2.0) / span_h,
    )


_WIDE_SHOTS = {"WS", "FS", "ELS", "LS", "全景"}
_WIDER_FIELDS = (84, 107)


def _person_gap(host: Dict[str, float], pose: str, face: str, look: str, field: float, cam_z: float, want_feet: bool) -> Tuple[float, float]:
    """Gap the lens needs from this person's head front, and that front on the look axis."""
    front_frac, half_frac, top_frac, shoulder_frac = _figure_marks(host, pose, face)
    tan_h = math.tan(math.radians(min(120.0, max(field, 1.0)) / 2.0))
    tan_v = tan_h * 9.0 / 16.0
    depth_scale = float(host["along_north"] if look in {"北", "南"} else host["along_east"])
    width_scale = float(host["along_east"] if look in {"北", "南"} else host["along_north"])
    center = float(host["north"] if look in {"北", "南"} else host["east"])
    front = center - front_frac * depth_scale if look in {"北", "东"} else center + front_frac * depth_scale
    origin_z = float(host["bottom"]) + float(host["height"]) / 2.0
    head_top = origin_z + top_frac * float(host["height"])
    shoulder = origin_z + shoulder_frac * float(host["height"])
    lower = float(host["bottom"]) if pose == "坐" else shoulder
    distance = max(
        (half_frac * width_scale * 1.15) / tan_h,
        max(0.0, head_top - cam_z + 0.05) / tan_v,
        max(0.0, cam_z - lower + 0.08) / tan_v,
    )
    if want_feet and pose == "站":
        distance = max(distance, max(0.0, cam_z - float(host["bottom"]) + 0.06) / tan_v)
    return distance, front


def _ahead(look: str, east: float, north: float, person: Dict[str, float]) -> bool:
    if look == "北":
        return float(person["north"]) > north + 0.05
    if look == "南":
        return float(person["north"]) < north - 0.05
    if look == "东":
        return float(person["east"]) > east + 0.05
    return float(person["east"]) < east - 0.05


def _room_center(script: str) -> Tuple[float, float]:
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is not None and found.group("kind") == "floor":
            return float(found.group("east")), float(found.group("north"))
    return 0.0, 0.0


def _boundary_slab(raw: str, found: re.Match) -> bool:
    kind = found.group("kind")
    if kind in {"wall", "window"}:
        return True
    return kind == "door" and _quoted_arg(raw, "state") in {"", "全关"}


def pull_indoors(camera: Dict[str, Any], script: str) -> Dict[str, Any]:
    """Step a lens that sits outside or inside a wall, door, or glass onto the room side.

    The room side is the face toward the floor center. A shot written past the
    glass otherwise stares into that pane and the frame is a blank wall.
    """
    look = str(camera.get("look") or "")
    if look not in {"北", "东", "南", "西"}:
        return camera
    east = float(camera.get("east") or 0)
    north = float(camera.get("north") or 0)
    height = float(camera.get("height") or 1.6)
    center_e, center_n = _room_center(script)
    moved = False
    for _step in range(8):
        pulled = False
        for raw in str(script or "").splitlines():
            found = _MASS_RE.search(raw)
            if found is None or not _boundary_slab(raw, found):
                continue
            bottom = float(found.group("bottom"))
            if not (bottom - 0.05 <= height <= bottom + float(found.group("height")) + 0.05):
                continue
            row_e = float(found.group("east"))
            row_n = float(found.group("north"))
            half_e = abs(float(found.group("along_east"))) / 2.0
            half_n = abs(float(found.group("along_north"))) / 2.0
            if half_e <= half_n:
                if abs(north - row_n) > half_n + 0.3:
                    continue
                inward = 1.0 if center_e >= row_e else -1.0
                inner = row_e + inward * half_e
                if (east - inner) * inward < 0.15:
                    east = inner + inward * 0.20
                    pulled = True
                    break
            else:
                if abs(east - row_e) > half_e + 0.3:
                    continue
                inward = 1.0 if center_n >= row_n else -1.0
                inner = row_n + inward * half_n
                if (north - inner) * inward < 0.15:
                    north = inner + inward * 0.20
                    pulled = True
                    break
        if not pulled:
            break
        moved = True
    if not moved:
        return camera
    fitted = dict(camera)
    fitted["east"] = round(east, 3)
    fitted["north"] = round(north, 3)
    return fitted


def _retreat_stop(script: str, look: str, east: float, north: float) -> Optional[float]:
    """Room side of a closed wall, door, or glass on the retreat side. None when nothing blocks."""
    if look in {"北", "南"}:
        start = north
    else:
        start = east
    limit: Optional[float] = None
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is None or not _boundary_slab(raw, found):
            continue
        row_east = float(found.group("east"))
        row_north = float(found.group("north"))
        half_e = float(found.group("along_east")) / 2.0
        half_n = float(found.group("along_north")) / 2.0
        if look in {"北", "南"}:
            if abs(east - row_east) > half_e + 0.3:
                continue
            face = row_north + half_n if look == "北" else row_north - half_n
            if look == "北" and face > start:
                continue
            if look == "南" and face < start:
                continue
            stop = face + 0.20 if look == "北" else face - 0.20
        else:
            if abs(north - row_north) > half_n + 0.3:
                continue
            face = row_east + half_e if look == "东" else row_east - half_e
            if look == "东" and face > start:
                continue
            if look == "西" and face < start:
                continue
            stop = face + 0.20 if look == "东" else face - 0.20
        if limit is None:
            limit = stop
        elif look in {"北", "东"}:
            limit = max(limit, stop)
        else:
            limit = min(limit, stop)
    return limit


def fit_head_in_frame(camera: Dict[str, Any], script: str) -> Dict[str, Any]:
    """Back up along the look until the head and shoulders are inside the frame.

    A seated person also keeps the seat in the frame, so the hips stay visible on it.

    Uses the pose and facing written on each person in front of the lens.
    Without a pose, that person is left out and the camera stays.
    Stop before the lens enters another person, and before a closed wall or door.
    When that stop still leaves the head or the feet out, the white-model field
    opens to 84 or 107. The locked mirror line is not rewritten.
    The person box itself stays where it is.
    """
    look = str(camera.get("look") or "")
    if look not in {"北", "东", "南", "西"}:
        return camera
    people = _mass_people(script)
    hosts: List[Tuple[Dict[str, float], str, str]] = []
    east0 = float(camera.get("east") or 0)
    north0 = float(camera.get("north") or 0)
    for row in people:
        clause = _subject_clause(script, str(row["name"]))
        pose = _quoted_arg(clause, "pose")
        if pose not in {"站", "坐", "卧"}:
            continue
        if not _ahead(look, east0, north0, row):
            continue
        hosts.append((row, pose, _quoted_arg(clause, "face")))
    if not hosts:
        return camera
    field0 = float(camera.get("field") or 47)
    wide = str(camera.get("shot_size") or "").upper() in _WIDE_SHOTS or field0 >= 60.0
    cam_z = float(camera.get("height") or 1.6)

    def place(field: float) -> Tuple[float, float]:
        east = east0
        north = north0
        for host, pose, face in hosts:
            distance, front = _person_gap(host, pose, face, look, field, cam_z, wide)
            if look == "北":
                north = min(north, front - distance)
            elif look == "南":
                north = max(north, front + distance)
            elif look == "东":
                east = min(east, front - distance)
            else:
                east = max(east, front + distance)
        for other in people:
            if not (float(other["bottom"]) - 0.05 < cam_z < float(other["bottom"]) + float(other["height"]) + 0.05):
                continue
            if look == "北" and float(other["north"]) + float(other["along_north"]) / 2.0 > north0:
                continue
            if look == "南" and float(other["north"]) - float(other["along_north"]) / 2.0 < north0:
                continue
            if look == "东" and float(other["east"]) + float(other["along_east"]) / 2.0 > east0:
                continue
            if look == "西" and float(other["east"]) - float(other["along_east"]) / 2.0 < east0:
                continue
            if look in {"北", "南"} and abs(east - float(other["east"])) > float(other["along_east"]) / 2.0 + 0.05:
                continue
            if look in {"东", "西"} and abs(north - float(other["north"])) > float(other["along_north"]) / 2.0 + 0.05:
                continue
            if look == "北":
                north = max(north, float(other["north"]) + float(other["along_north"]) / 2.0 + 0.12)
            elif look == "南":
                north = min(north, float(other["north"]) - float(other["along_north"]) / 2.0 - 0.12)
            elif look == "东":
                east = max(east, float(other["east"]) + float(other["along_east"]) / 2.0 + 0.12)
            else:
                east = min(east, float(other["east"]) - float(other["along_east"]) / 2.0 - 0.12)
        stop = _retreat_stop(script, look, east0, north0)
        if stop is not None:
            if look == "北":
                north = max(north, stop)
            elif look == "南":
                north = min(north, stop)
            elif look == "东":
                east = max(east, stop)
            else:
                east = min(east, stop)
        return east, north

    def still_short(field: float, east: float, north: float) -> bool:
        for host, pose, face in hosts:
            distance, front = _person_gap(host, pose, face, look, field, cam_z, wide)
            if look in {"北", "南"}:
                actual = abs(front - north)
            else:
                actual = abs(front - east)
            if actual + 0.02 < distance:
                return True
        return False

    field = field0
    east, north = place(field)
    if still_short(field, east, north):
        for wider in _WIDER_FIELDS:
            if wider <= field0:
                continue
            field = float(wider)
            east, north = place(field)
            if not still_short(field, east, north):
                break
    fitted = dict(camera)
    fitted["east"] = round(east, 3)
    fitted["north"] = round(north, 3)
    fitted["field"] = int(round(field))
    return fitted


def _mass_rows(script: str) -> List[Dict[str, float]]:
    rows: List[Dict[str, float]] = []
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is None:
            continue
        rows.append({
            "east": float(found.group("east")),
            "north": float(found.group("north")),
            "along_east": float(found.group("along_east")),
            "along_north": float(found.group("along_north")),
            "height": float(found.group("height")),
            "bottom": float(found.group("bottom")),
            "kind": found.group("kind"),
        })
    return rows


def _lens_in_mass(east: float, north: float, height: float, row: Dict[str, float]) -> bool:
    """A lens sitting in a desk's plan, even just above the top, photographs that surface."""
    if abs(east - row["east"]) > row["along_east"] / 2.0 + 0.02:
        return False
    if abs(north - row["north"]) > row["along_north"] / 2.0 + 0.02:
        return False
    top = row["bottom"] + row["height"]
    if row["kind"] == "furniture" and row["height"] >= 0.3:
        return row["bottom"] - 0.05 <= height <= top + 0.8
    return row["bottom"] - 0.05 <= height <= top + 0.05


def _blocks_seat(raw: str, found: re.Match) -> bool:
    if found.group("kind") != "furniture" or _is_chair(raw, found):
        return False
    shape = _quoted_arg(raw, "shape")
    name = found.group("name")
    return shape in {"案", "台"} or any(token in name for token in ("桌", "案", "台"))


def lift_seated_sight(camera: Dict[str, Any], script: str) -> Dict[str, Any]:
    """Raise the lens and look down when a desk hides a seated person's pelvis.

    Backing up on a level look leaves the seat behind the desktop. The sightline
    to the near edge of the pelvis has to clear that top, and the aim sits on the pelvis.
    """
    look = str(camera.get("look") or "")
    if look not in {"北", "东", "南", "西"}:
        return camera
    east = float(camera.get("east") or 0)
    north = float(camera.get("north") or 0)
    height = float(camera.get("height") or 1.6)
    people = []
    for row in _mass_people(script):
        clause = _subject_clause(script, str(row["name"]))
        if _quoted_arg(clause, "pose") != "坐" or not _ahead(look, east, north, row):
            continue
        people.append(row)
    blockers = []
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is not None and _blocks_seat(raw, found):
            blockers.append(found)
    if not people or not blockers:
        return camera
    # A level backup leaves the seat behind the desktop. Sit just outside the nearest desk and look down.
    near_face: Optional[float] = None
    for found in blockers:
        block_e = float(found.group("east"))
        block_n = float(found.group("north"))
        half_e = float(found.group("along_east")) / 2.0
        half_n = float(found.group("along_north")) / 2.0
        if look == "北":
            face = block_n - half_n
            closer = face > north
        elif look == "南":
            face = block_n + half_n
            closer = face < north
        elif look == "东":
            face = block_e - half_e
            closer = face > east
        else:
            face = block_e + half_e
            closer = face < east
        if not closer:
            continue
        if near_face is None:
            near_face = face
        elif look in {"北", "东"}:
            near_face = min(near_face, face)
        else:
            near_face = max(near_face, face)
    if near_face is not None:
        if look == "北":
            north = max(north, near_face - 0.15)
        elif look == "南":
            north = min(north, near_face + 0.15)
        elif look == "东":
            east = max(east, near_face - 0.15)
        else:
            east = min(east, near_face + 0.15)
    raised = height
    needed = 0.0
    target: Optional[Tuple[float, float, float]] = None
    for person in people:
        seat_e = float(person["east"])
        seat_n = float(person["north"])
        seat_z = float(person["bottom"])
        head_z, head_m, _shoulder = sitting_levels(float(person["height"]))
        crown = seat_z + head_z + head_m / 2.0
        pelvis_high = seat_z + _PELVIS_ABOVE
        for found in blockers:
            block_e = float(found.group("east"))
            block_n = float(found.group("north"))
            half_e = float(found.group("along_east")) / 2.0
            half_n = float(found.group("along_north")) / 2.0
            top = float(found.group("bottom")) + float(found.group("height"))
            if top <= seat_z + 0.02:
                continue
            if look == "北":
                face, cam_along, seat_along = block_n + half_n, north, seat_n - _PELVIS_HALF
                cam_side, seat_side, face_side, half_side = east, seat_e, block_e, half_e
            elif look == "南":
                face, cam_along, seat_along = block_n - half_n, north, seat_n + _PELVIS_HALF
                cam_side, seat_side, face_side, half_side = east, seat_e, block_e, half_e
            elif look == "东":
                face, cam_along, seat_along = block_e + half_e, east, seat_e - _PELVIS_HALF
                cam_side, seat_side, face_side, half_side = north, seat_n, block_n, half_n
            else:
                face, cam_along, seat_along = block_e - half_e, east, seat_e + _PELVIS_HALF
                cam_side, seat_side, face_side, half_side = north, seat_n, block_n, half_n
            span = seat_along - cam_along
            if abs(span) < 1e-4:
                continue
            if look in {"北", "东"} and not (cam_along < face < seat_along):
                continue
            if look in {"南", "西"} and not (seat_along < face < cam_along):
                continue
            tee = (face - cam_along) / span
            if not 0.02 < tee < 0.98:
                continue
            ray_side = cam_side + tee * (seat_side - cam_side)
            if abs(ray_side - face_side) > half_side + 0.02:
                continue
            need = (top + 0.06 - tee * seat_z) / (1.0 - tee)
            raised = max(raised, need)
            if look in {"北", "南"}:
                target = (east, seat_n, pelvis_high)
                dist = abs(seat_n - north)
            else:
                target = (seat_e, north, pelvis_high)
                dist = abs(seat_e - east)
            if dist > 0.05:
                needed = max(needed, math.atan(max(pelvis_high - seat_z, crown - pelvis_high) / dist))
    if target is None:
        return camera
    lifted = dict(camera)
    lifted["east"] = round(east, 3)
    lifted["north"] = round(north, 3)
    lifted["height"] = round(min(raised, 3.0), 3)
    lifted["aim_east"] = round(target[0], 3)
    lifted["aim_north"] = round(target[1], 3)
    lifted["aim_high"] = round(target[2], 3)
    field = float(lifted.get("field") or 47)

    def half_v(value: float) -> float:
        return math.atan(math.tan(math.radians(min(120.0, max(value, 1.0)) / 2.0)) * 9.0 / 16.0)

    if needed > half_v(field) + 0.02:
        for wider in _WIDER_FIELDS:
            if wider <= field:
                continue
            field = float(wider)
            if needed <= half_v(field) + 0.02:
                break
        lifted["field"] = int(round(field))
    return lifted


def clear_shot_camera(camera: Dict[str, Any], script: str) -> Dict[str, Any]:
    """Step the lens out of desks and walls, then back up until the head fits.

    The locked look stays. A point written inside the desktop is not a shot of the room.
    A desk that still hides a seated person's seat raises the lens and aims it down.
    """
    look = str(camera.get("look") or "")
    if look not in {"北", "东", "南", "西"}:
        return camera
    camera = pull_indoors(camera, script)
    east = float(camera.get("east") or 0)
    north = float(camera.get("north") or 0)
    height = float(camera.get("height") or 1.6)
    solids = [row for row in _mass_rows(script) if row["kind"] in {"furniture", "wall", "door", "window"}]
    for _step in range(40):
        blocked = next((row for row in solids if _lens_in_mass(east, north, height, row)), None)
        if blocked is None:
            break
        if look == "北":
            north = blocked["north"] - blocked["along_north"] / 2.0 - 0.15
        elif look == "南":
            north = blocked["north"] + blocked["along_north"] / 2.0 + 0.15
        elif look == "东":
            east = blocked["east"] - blocked["along_east"] / 2.0 - 0.15
        else:
            east = blocked["east"] + blocked["along_east"] / 2.0 + 0.15
    moved = dict(camera)
    moved["east"] = round(east, 3)
    moved["north"] = round(north, 3)
    return lift_seated_sight(fit_head_in_frame(moved, script), script)


def _meter(value: float) -> str:
    text = f"{float(value):.3f}".rstrip("0").rstrip(".")
    return text or "0"


def _set_mass_meter(line: str, key: str, value: float) -> str:
    return re.sub(rf"{key}=-?[\d.]+", f"{key}={_meter(value)}", line, count=1)


def _set_reach(line: str, value: float) -> str:
    text = f"reach={_meter(value)}"
    if re.search(r"reach=-?[\d.]+", line):
        return re.sub(r"reach=-?[\d.]+", text, line, count=1)
    stripped = line.rstrip()
    if stripped.endswith(")"):
        return stripped[:-1] + f", {text})"
    return line


def _desk_reach(person_east: float, person_north: float, face: str, desk: re.Match) -> Optional[float]:
    """Meters from the cushion center along the facing direction to the desk face."""
    step = {"北": (0.0, 1.0), "南": (0.0, -1.0), "东": (1.0, 0.0), "西": (-1.0, 0.0)}.get(face)
    if not step:
        return None
    face_east, face_north = step
    desk_east = float(desk.group("east"))
    desk_north = float(desk.group("north"))
    half_east = float(desk.group("along_east")) / 2.0
    half_north = float(desk.group("along_north")) / 2.0
    if abs(face_east) > 0.5:
        near = desk_east - half_east if face_east > 0 else desk_east + half_east
        if face_east > 0 and near <= person_east:
            return None
        if face_east < 0 and near >= person_east:
            return None
        if abs(person_north - desk_north) > half_north + 0.02:
            return None
        return (near - person_east) / face_east
    near = desk_north - half_north if face_north > 0 else desk_north + half_north
    if face_north > 0 and near <= person_north:
        return None
    if face_north < 0 and near >= person_north:
        return None
    if abs(person_east - desk_east) > half_east + 0.02:
        return None
    return (near - person_north) / face_north


def clip_seated_lap(script: str) -> str:
    """Stop a seated person's thighs at the desk face in front of the cushion."""
    desks = []
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is not None and _blocks_seat(raw, found):
            desks.append(found)
    if not desks:
        return script
    lines: List[str] = []
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is None or found.group("kind") != "person" or _quoted_arg(raw, "pose") != "坐":
            lines.append(raw)
            continue
        seat_z = float(found.group("bottom"))
        person_east = float(found.group("east"))
        person_north = float(found.group("north"))
        best: Optional[float] = None
        for desk in desks:
            if float(desk.group("bottom")) + float(desk.group("height")) <= seat_z + 0.02:
                continue
            dist = _desk_reach(person_east, person_north, _quoted_arg(raw, "face"), desk)
            if dist is None:
                continue
            if best is None or dist < best:
                best = dist
        if best is None or best >= _LAP_FULL:
            lines.append(raw)
            continue
        lines.append(_set_reach(raw, max(_PELVIS_HALF + 0.05, best - 0.02)))
    return "\n".join(lines)


def _seat_point(raw: str) -> Tuple[float, float, float]:
    """Cushion center and seat top. The offset matches the chair mesh in Blender."""
    found = _MASS_RE.search(raw)
    if found is None:
        return 0.0, 0.0, 0.0
    back = {"南": (0.0, 1.0), "北": (0.0, -1.0), "东": (-1.0, 0.0), "西": (1.0, 0.0)}.get(
        _quoted_arg(raw, "face"),
        (0.0, 0.0),
    )
    mid = 0.105
    return (
        float(found.group("east")) + back[0] * mid * float(found.group("along_east")),
        float(found.group("north")) + back[1] * mid * float(found.group("along_north")),
        float(found.group("bottom")) + float(found.group("height")) * 0.42,
    )


def _is_chair(raw: str, found: re.Match) -> bool:
    if found.group("kind") != "furniture":
        return False
    if 'shape="座"' in raw:
        return True
    if "椅" not in found.group("name"):
        return False
    return not any(token in raw for token in ('shape="地"', 'shape="墙"', 'shape="顶"', 'shape="案"', 'shape="门"', 'shape="窗"'))


def seat_on_chair(script: str) -> str:
    """A seated person uses the chair's east, north, and seat top.

    The written north can sit behind the back. The figure then floats above it.
    """
    chairs = []
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is not None and _is_chair(raw, found):
            chairs.append(raw)
    if not chairs:
        return clip_seated_lap(script)
    lines: List[str] = []
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is None or found.group("kind") != "person" or 'pose="坐"' not in raw:
            lines.append(raw)
            continue
        east = float(found.group("east"))
        north = float(found.group("north"))

        def gap(row: str) -> float:
            found_row = _MASS_RE.search(row)
            return abs(float(found_row.group("east")) - east) + abs(float(found_row.group("north")) - north)

        chair = min(chairs, key=gap)
        if len(chairs) > 1 and gap(chair) > 1.5:
            lines.append(raw)
            continue
        seat_east, seat_north, seat_top = _seat_point(chair)
        updated = _set_mass_meter(raw, "east", seat_east)
        updated = _set_mass_meter(updated, "north", seat_north)
        updated = _set_mass_meter(updated, "bottom", seat_top)
        lines.append(updated)
    return clip_seated_lap("\n".join(lines))


def _present_masses(script: str, plan: Dict[str, Any]) -> str:
    """Drop people and props this beat has not put on stage. The room stays."""
    keep = {
        str(box.get("name") or "").strip()
        for box in [*(plan.get("people") or []), *(plan.get("props") or [])]
        if str(box.get("name") or "").strip()
    }
    kept: List[str] = []
    for raw in str(script or "").splitlines():
        found = _MASS_RE.search(raw)
        if found is not None and found.group("kind") in {"person", "prop"} and found.group("name") not in keep:
            continue
        kept.append(raw)
    return "\n".join(kept)


async def generate_beat_white_model(
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    beat_id: str,
    kind: str,
    user_id: int,
    username: str = "",
    layout_text: str,
    framing_text: str = "",
    layout_scripts: Optional[Dict[str, str]] = None,
    layout_plates: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """One beat, for a later manual check.

    Physical adds this beat's people and props onto the asset layout board.
    The room boxes stay that board. The beat white model then shoots that
    scene with the locked framing camera. The look and field stay on that camera.
    """
    chosen = str(kind or "").strip().lower()
    if chosen not in {"physical", "clay"}:
        raise ValueError("只生成物理建置或白模")
    plans = beat_physical_plan(layout_text)
    plan = _plan_named(plans, beat_id)
    key = plan["beat"]
    camera = beat_shot_camera(framing_text, key) or None
    if chosen == "physical":
        logger.info(
            "[scene_clay] occupy board scene=%s beat=%s look=%s east=%s north=%s",
            scene_id,
            key,
            "" if not camera else camera.get("look"),
            "" if not camera else camera.get("east"),
            "" if not camera else camera.get("north"),
        )
    if chosen == "physical" and plan["change"] == "不变":
        previous = beat_record(load_scene_clay(project_id, episode_id, scene_id), plan["source"])
        url = str(previous.get("physical_url") or "").strip()
        previous_script = str(previous.get("script") or "").strip()
        if camera and previous_script:
            from app.services.script_analysis_flow.environment_layout import drop_wall_screens
            from app.services.script_analysis_flow.environment_layout_blender import white_model_source

            previous_script = seat_on_chair(drop_wall_screens(previous_script))
            camera = clear_shot_camera(camera, previous_script)
            url = await _occupy_plate(
                previous_script,
                camera,
                _plate_url(str(plan.get("env") or ""), layout_plates),
                user_id,
            )
            _write_beat(project_id, episode_id, scene_id, key, {
                "change": "不变",
                "env": plan.get("env") or "",
                "source": plan["source"],
                "reused": False,
                "physical_url": url,
                "script": previous_script,
                "physical_blender": white_model_source(previous_script, "overlay", shot=camera),
            })
            return read_beat_white_model(project_id, episode_id, scene_id, key)
        if not url:
            raise ValueError("上一拍的物理建置还没有生成")
        row = _write_beat(project_id, episode_id, scene_id, key, {
            "change": "不变",
            "env": plan.get("env") or "",
            "source": plan["source"],
            "reused": True,
            "physical_url": url,
            "physical_at": str(previous.get("physical_at") or ""),
            "script": previous_script,
            "physical_blender": str(previous.get("physical_blender") or ""),
        })
        return read_beat_white_model(project_id, episode_id, scene_id, key) | {"script_saved": bool(row.get("script"))}
    if chosen == "clay":
        script = place_opening(seat_on_chair(_present_masses(
            stored_physical_script(load_scene_clay(project_id, episode_id, scene_id), plan),
            plan,
        )), str(plan.get("body") or ""))
        if not script.strip():
            raise ValueError("先生成这一拍的物理建置")
        camera = beat_shot_camera(framing_text, key)
        if not camera:
            raise ValueError("这一拍还没有拍摄编排的望向")
        body = str(plan.get("body") or "")
        if walk_motion(body, script, layout_text, key):
            camera = frame_walk_camera(camera, script, body)
        else:
            camera = clear_shot_camera(camera, script)
        binary = await asyncio.to_thread(_render, script, "shot", camera)
        url = _upload(binary, user_id)
        from app.services.script_analysis_flow.environment_layout_blender import white_model_source
        _write_beat(project_id, episode_id, scene_id, key, {
            "change": plan["change"],
            "env": plan.get("env") or "",
            "source": plan["source"],
            "clay_url": url,
            "clay_view": str(camera.get("look") or ""),
            "script": script,
            "clay_blender": white_model_source(script, "shot", shot=camera),
        })
        motion = walk_motion(str(plan.get("body") or ""), script, layout_text, key)
        if motion:
            from app.services.script_analysis_flow.environment_layout_blender import render_white_model

            clip = await asyncio.to_thread(render_white_model, script, "shot", motion, camera)
            _write_beat(project_id, episode_id, scene_id, key, {
                "motion_url": _upload(clip, user_id, suffix="mp4", content_type="video/mp4"),
                "motion_script": motion,
            })
        return read_beat_white_model(project_id, episode_id, scene_id, key)
    script = await fill_form_sheet(
        beat_mass_script(layout_text, plan["source"], layout_scripts),
        layout_text,
        user_id,
        username,
        project_id,
    )
    if not str(script or "").strip():
        raise ValueError("这一拍没有可生成的环境")
    from app.services.script_analysis_flow.environment_layout_blender import white_model_source

    script = seat_on_chair(script)
    if camera:
        camera = clear_shot_camera(camera, script)
    url = await _occupy_plate(script, camera, _plate_url(str(plan.get("env") or ""), layout_plates), user_id)
    _write_beat(project_id, episode_id, scene_id, key, {
        "change": "变",
        "env": plan.get("env") or "",
        "source": key,
        "reused": False,
        "physical_url": url,
        "script": script,
        "physical_blender": white_model_source(script, "overlay", shot=camera),
    })
    return read_beat_white_model(project_id, episode_id, scene_id, key)


_RENDER_LIMIT = 2
_ANGLE_KIND = {"person": "人", "prop": "件", "lamp": "光"}


def load_environment_layout_boards(db: Any, project_id: int, episode_id: int, layout_text: str) -> Dict[str, Dict[str, str]]:
    """Each environment's stored layout script and the layout-board image."""
    from app.services.script_analysis_flow.environment_layout_job import _main_environment_entity

    boards: Dict[str, Dict[str, str]] = {}
    for name in environment_names(layout_text):
        if not name or name in boards:
            continue
        entity = _main_environment_entity(db, int(project_id), int(episode_id), name)
        attrs = getattr(entity, "custom_attributes", None) if entity is not None else None
        attrs = attrs if isinstance(attrs, dict) else {}
        script = str(attrs.get("layout_script") or "").strip()
        plate = str(attrs.get("layout_plate_url") or "").strip()
        if script or plate:
            boards[name] = {"script": script, "plate": plate}
    return boards


def load_environment_layout_scripts(db: Any, project_id: int, episode_id: int, layout_text: str) -> Dict[str, str]:
    """Each environment's stored layout-plate script. The beat plate starts from this room."""
    return {
        name: row["script"]
        for name, row in load_environment_layout_boards(db, project_id, episode_id, layout_text).items()
        if str(row.get("script") or "").strip()
    }


def _plate_url(env: str, plates: Optional[Dict[str, str]]) -> str:
    found = plates or {}
    url = str(found.get(str(env or "").strip()) or "").strip()
    if url:
        return url
    urls = [str(value).strip() for value in found.values() if str(value).strip()]
    if len(urls) == 1:
        return urls[0]
    return ""


def _layout_plate_image(url: str):
    from app.services.script_analysis_flow.layout_style_control import _load_layout_image

    return _load_layout_image(url)


def _clear_blueprint_ground(image):
    """Drop the overlay's blueprint ground so the asset board stays the room."""
    image = image.convert("RGBA")
    pixels = []
    for red, green, blue, alpha in image.getdata():
        if alpha < 8 or (red < 40 and 20 < green < 60 and 50 < blue < 110 and blue > red + 20):
            pixels.append((red, green, blue, 0))
        else:
            pixels.append((red, green, blue, alpha))
    image.putdata(pixels)
    return image


def paste_on_layout_plate(plate, overlay: bytes) -> bytes:
    """People, props, and the camera marker, on the asset layout board."""
    import io

    from PIL import Image

    from app.services.script_analysis_flow.environment_layout_blender import _png_bytes

    base = plate.convert("RGBA") if hasattr(plate, "convert") else Image.open(io.BytesIO(plate)).convert("RGBA")
    over = _clear_blueprint_ground(Image.open(io.BytesIO(overlay)))
    if over.size != base.size:
        over = over.resize(base.size, Image.Resampling.BILINEAR)
    return _png_bytes(Image.alpha_composite(base, over).convert("RGB"))


async def _occupy_plate(script: str, camera: Optional[Dict[str, Any]], plate_url: str, user_id: int) -> str:
    """Add this beat onto the stored layout board. The room boxes are not rendered again."""
    if not str(plate_url or "").strip():
        raise ValueError("这一处还没有环境布局板")
    overlay = await asyncio.to_thread(_render, script, "overlay", camera)
    plate = await asyncio.to_thread(_layout_plate_image, plate_url)
    return _upload(paste_on_layout_plate(plate, overlay), user_id)


def format_angle_block(rows_by_beat: Sequence[Tuple[str, Sequence[Dict[str, Any]]]]) -> str:
    """Name, position, and facing exported from each beat's angle white model."""
    lines = ["【角度白膜】"]
    for beat, rows in rows_by_beat:
        usable = [row for row in rows or [] if str(row.get("name") or "").strip()]
        if not usable:
            continue
        lines.append(f"拍={beat}")
        for row in usable:
            kind = _ANGLE_KIND.get(str(row.get("kind") or ""), "具")
            parts = [
                f"名={row.get('name')}",
                f"种类={kind}",
                f"东={float(row.get('east') or 0):.2f}",
                f"北={float(row.get('north') or 0):.2f}",
                f"底={float(row.get('bottom') or 0):.2f}",
                f"沿东={float(row.get('along_east') or 0):.2f}",
                f"沿北={float(row.get('along_north') or 0):.2f}",
                f"高={float(row.get('height') or 0):.2f}",
            ]
            face = str(row.get("face") or "").strip()
            pose = str(row.get("pose") or "").strip()
            if face:
                parts.append(f"朝向={face}")
            if pose:
                parts.append(f"姿态={pose}")
            lines.append("｜".join(parts))
    if len(lines) == 1:
        return ""
    lines.append("【/角度白膜】")
    return "\n".join(lines)


async def render_beat_plates_without_camera(
    *,
    layout_text: str,
    layout_scripts: Optional[Dict[str, str]],
    user_id: int,
    project_id: int,
    episode_id: int,
    scene_id: str,
    layout_plates: Optional[Dict[str, str]] = None,
) -> None:
    """Add each changed beat's people and props onto the asset layout board. No camera."""
    if int(user_id or 0) <= 0 or not beat_physical_plan(layout_text):
        return
    plans = beat_physical_plan(layout_text)
    changed = [plan for plan in plans if plan.get("change") != "不变"]
    if not changed:
        return
    gate = asyncio.Semaphore(_RENDER_LIMIT)

    async def paint(plan: Dict[str, Any]) -> Tuple[str, str, str]:
        script = beat_mass_script(layout_text, str(plan["beat"]), layout_scripts)
        if not str(script or "").strip():
            return str(plan["beat"]), "", ""
        url = ""
        plate_url = _plate_url(str(plan.get("env") or ""), layout_plates)
        async with gate:
            try:
                if plate_url:
                    url = await _occupy_plate(script, None, plate_url, user_id)
            except Exception:
                logger.warning(
                    "[scene_clay] plate skipped scene=%s beat=%s",
                    scene_id,
                    plan.get("beat"),
                    exc_info=True,
                )
        return str(plan["beat"]), script, url

    try:
        painted = await asyncio.gather(*(paint(plan) for plan in changed))
    except Exception:
        logger.warning("[scene_clay] plates failed scene=%s", scene_id, exc_info=True)
        return
    by_beat = {beat: (script, url) for beat, script, url in painted}
    for plan in changed:
        script, url = by_beat.get(str(plan["beat"]), ("", ""))
        if not script and not url:
            continue
        _write_beat(project_id, episode_id, scene_id, str(plan["beat"]), {
            "change": "变",
            "env": plan.get("env") or "",
            "source": str(plan["beat"]),
            "reused": False,
            "script": script,
            "physical_url": url,
        })
    record = load_scene_clay(project_id, episode_id, scene_id)
    for plan in plans:
        if plan.get("change") != "不变":
            continue
        previous = beat_record(record, str(plan.get("source") or ""))
        _write_beat(project_id, episode_id, scene_id, str(plan["beat"]), {
            "change": "不变",
            "env": plan.get("env") or "",
            "source": str(plan.get("source") or ""),
            "reused": True,
            "script": str(previous.get("script") or ""),
            "physical_url": str(previous.get("physical_url") or ""),
        })


def start_beat_layout_plates(
    *,
    layout_text: str,
    layout_scripts: Optional[Dict[str, str]],
    user_id: int,
    project_id: int,
    episode_id: int,
    scene_id: str,
    layout_plates: Optional[Dict[str, str]] = None,
) -> Optional[asyncio.Task]:
    """Start the no-camera plates while shot framing is still running."""
    if int(user_id or 0) <= 0 or not beat_physical_plan(layout_text):
        return None
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None
    return loop.create_task(render_beat_plates_without_camera(
        layout_text=layout_text,
        layout_scripts=layout_scripts,
        layout_plates=layout_plates,
        user_id=int(user_id),
        project_id=int(project_id),
        episode_id=int(episode_id),
        scene_id=str(scene_id or ""),
    ))


async def _render_angle_rows(
    *,
    layout_text: str,
    framing_text: str,
    layout_scripts: Optional[Dict[str, str]],
    user_id: int,
    project_id: int,
    episode_id: int,
    scene_id: str,
) -> str:
    from app.services.script_analysis_flow.framing_visibility import parse_framing

    shots = list((parse_framing(framing_text) or {}).get("shots") or [])
    if not shots or int(user_id or 0) <= 0:
        return ""
    plans = beat_physical_plan(layout_text)
    record = load_scene_clay(project_id, episode_id, scene_id)
    gate = asyncio.Semaphore(_RENDER_LIMIT)

    async def shoot(shot: Dict[str, Any]) -> Tuple[str, str, List[Dict[str, Any]]]:
        key = _beat_id(str(shot.get("beat") or ""))
        plan = next((item for item in plans if item["beat"] == key), None)
        # The layout plate is the scene. This shot only moves the camera.
        script = stored_physical_script(record, plan) if plan else ""
        if not script and plan is not None:
            script = beat_mass_script(layout_text, plan["source"], layout_scripts)
        camera = beat_shot_camera(framing_text, key)
        if not script or not camera:
            return key, "", []
        described: List[Dict[str, Any]] = []
        url = ""
        async with gate:
            try:
                binary = await asyncio.to_thread(_render, script, "shot", camera, described)
                url = _upload(binary, user_id)
            except Exception:
                logger.warning("[scene_clay] angle skipped scene=%s beat=%s", scene_id, key, exc_info=True)
                return key, "", []
        return key, url, described

    shot_rows = await asyncio.gather(*(shoot(shot) for shot in shots))
    for key, url, _rows in shot_rows:
        if not url:
            continue
        plan = next((item for item in plans if item["beat"] == key), None)
        _write_beat(project_id, episode_id, scene_id, key, {
            "clay_url": url,
            "clay_view": str(beat_shot_camera(framing_text, key).get("look") or ""),
            "env": "" if plan is None else plan.get("env") or "",
        })
    return format_angle_block([(key, rows) for key, _url, rows in shot_rows])


async def angle_text_for_staging(
    *,
    plate_task: Optional[asyncio.Task],
    layout_text: str,
    framing_text: str,
    layout_scripts: Optional[Dict[str, str]],
    user_id: int,
    project_id: int,
    episode_id: int,
    scene_id: str,
) -> str:
    """Wait for the no-camera plates, then shoot each angle and export its coordinates."""
    if plate_task is not None:
        try:
            await plate_task
        except Exception:
            logger.warning("[scene_clay] plates failed scene=%s", scene_id, exc_info=True)
    else:
        await render_beat_plates_without_camera(
            layout_text=layout_text,
            layout_scripts=layout_scripts,
            user_id=user_id,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
        )
    try:
        return await _render_angle_rows(
            layout_text=layout_text,
            framing_text=framing_text,
            layout_scripts=layout_scripts,
            user_id=user_id,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
        )
    except Exception:
        logger.warning("[scene_clay] angle export skipped scene=%s", scene_id, exc_info=True)
        return ""
