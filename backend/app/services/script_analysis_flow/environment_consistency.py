# -*- coding: utf-8 -*-
"""Compare environment grids and derived assets with the main-environment opening.

A cell is consistent when it is a reasonable view of the opening's physical
four directions: the same subjects, facing turned for that view, with the
central subjects checked first. The picture must match both the opening and
that cell. When the opening and a cell disagree, the opening wins.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.models.all_models import Entity
from app.services.script_analysis_flow.derived_env_ingest import (
    MAIN_ENVIRONMENT_OPENING_ATTR,
    PENDING_DERIVED_PROMPT,
    SOURCE_FLAG,
    PANEL_TITLE_PATTERN,
    environment_opening_to_keep,
    extract_grid_cell_prompt,
    quad_cells_prompt_ready,
    strip_main_environment_draft_wrapper,
)
from app.services.script_analysis_flow.environment_quad_facing import facing_how, quad_facing_lock
from app.services.soft_delete import _active_entity_clause

LAST_SUBMITTED_PROMPT_ATTR = "last_submitted_image_prompt"
LAST_SUBMITTED_KIND_ATTR = "last_submitted_image_prompt_kind"
STUB_MARKERS = ("只切割", "不要重切宫格")


class ConsistencyApplyError(ValueError):
    """The model reply cannot be written back without breaking the prompt contract."""


def attrs_of(entity: Any) -> Dict[str, Any]:
    raw = getattr(entity, "custom_attributes", None)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except Exception:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return dict(raw) if isinstance(raw, dict) else {}


def is_environment_entity(entity: Any) -> bool:
    raw = str(getattr(entity, "type", "") or "").strip().lower()
    return any(token in raw for token in ("env", "环境", "scene", "场景"))


def is_derived_main_environment_entity(entity: Any) -> bool:
    """A new main environment generated from another main's four-grid."""
    if not is_environment_entity(entity):
        return False
    return str(attrs_of(entity).get("derived_kind") or "").strip() == "derived_main"


def is_derived_environment_entity(entity: Any) -> bool:
    if not is_environment_entity(entity):
        return False
    if is_derived_main_environment_entity(entity):
        return False
    attrs = attrs_of(entity)
    if attrs.get("derived_kind") or attrs.get("source") == SOURCE_FLAG:
        return True
    name = str(getattr(entity, "name", "") or "").strip()
    return bool(re.match(r"^\d+\s*度", name))


def is_main_environment_entity(entity: Any) -> bool:
    if is_derived_main_environment_entity(entity):
        return True
    return is_environment_entity(entity) and not is_derived_environment_entity(entity)


def is_stub_prompt(text: str) -> bool:
    raw = str(text or "")
    return any(marker in raw for marker in STUB_MARKERS)


def is_pending_derived_prompt(text: str) -> bool:
    return str(text or "").strip() == PENDING_DERIVED_PROMPT


def resolve_checked_prompt(entity: Any, override: Optional[str] = None) -> str:
    given = str(override or "").strip()
    if given:
        return given
    saved = str(attrs_of(entity).get(LAST_SUBMITTED_PROMPT_ATTR) or "").strip()
    if saved:
        return saved
    return str(getattr(entity, "generation_prompt_cn", "") or "").strip()


def _is_single_cell_check(entity: Any, text: str, derived_kind: str) -> bool:
    """Angle derivatives are checked as one cropped cell, never as the whole four-grid."""
    if derived_kind == "camera_raise":
        return False
    if derived_kind in {"first_cut", "special"}:
        return True
    blob = f"{text}\n{getattr(entity, 'generation_prompt_cn', '') or ''}"
    if "不要重切" in blob:
        return False
    if "只切割" in blob or "截取宫格=" in blob or "angle_key=" in blob:
        return True
    return derived_view_angle(entity) is not None


def classify_checked_prompt(entity: Any, prompt: str) -> str:
    """main | derived_main | cell | crop | regen | derived."""
    if is_derived_main_environment_entity(entity):
        return "derived_main"
    if is_main_environment_entity(entity):
        return "main"
    text = str(prompt or "")
    attrs = attrs_of(entity)
    derived_kind = str(attrs.get("derived_kind") or "").strip()
    if derived_kind == "state" or "不要重切宫格" in text or "以已切割的同角衍生" in text or "以同角衍生「" in text:
        return "derived"
    generation = str(getattr(entity, "generation_prompt_cn", "") or "").strip()
    regen = str(attrs.get("grid_regen_prompt") or "").strip()
    saved_kind = str(attrs.get(LAST_SUBMITTED_KIND_ATTR) or "").strip()
    if saved_kind == "regen" or (regen and text == regen) or (is_stub_prompt(generation) and text and text != generation):
        return "regen"
    if _is_single_cell_check(entity, text, derived_kind):
        return "cell"
    if is_stub_prompt(text):
        return "crop"
    return "derived"


def derived_view_angle(entity: Any) -> Optional[int]:
    attrs = attrs_of(entity)
    try:
        angle = int(attrs.get("view_angle_from_main"))
    except (TypeError, ValueError):
        angle = None
    if angle in (0, 90, 180, 270):
        return angle
    prompt = str(getattr(entity, "generation_prompt_cn", "") or "")
    key = re.search(r"angle_key=[^|\n｜]*[|｜]\s*(0|90|180|270)", prompt)
    if key:
        return int(key.group(1))
    token = re.search(r"截取宫格=\s*(?:左上|右上|左下|右下)?\s*(0|90|180|270)", prompt)
    if token:
        return int(token.group(1))
    name = re.search(r"(?:^|[^\d])(0|90|180|270)\s*度", str(getattr(entity, "name", "") or ""))
    if name:
        return int(name.group(1))
    return None


def _clean_name(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^(?:ENV|CHAR|PROP)\s*[:：]\s*", "", text, flags=re.IGNORECASE)
    return text.strip("[]").strip()


def owning_main_names(entity: Any) -> List[str]:
    attrs = attrs_of(entity)
    names: List[str] = []
    for key in ("main_environment", "main_environment_name", "所属主环境", "owning_main_environment"):
        value = _clean_name(attrs.get(key))
        if value:
            names.append(value)
    prompt = str(getattr(entity, "generation_prompt_cn", "") or "")
    match = re.search(r"所属主环境\s*=\s*([^。\n｜|]+)", prompt)
    if match:
        value = _clean_name(match.group(1))
        if value:
            names.append(value)
    name = str(getattr(entity, "name", "") or "").strip()
    stripped = re.sub(r"^(?:\d+)\s*度\s*", "", name).strip()
    if stripped and stripped != name:
        names.append(stripped)
    seen = set()
    ordered: List[str] = []
    for item in names:
        key = item.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        ordered.append(item.strip())
    return ordered


def find_owning_main_environment(db: Session, entity: Any) -> Optional[Entity]:
    if is_main_environment_entity(entity):
        return entity
    wanted = {name.lower() for name in owning_main_names(entity)}
    if not wanted or getattr(entity, "project_id", None) is None:
        return None
    rows = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(entity.project_id),
            _active_entity_clause(),
        )
        .all()
    )
    episode_id = getattr(entity, "episode_id", None)

    def _score(row: Entity) -> int:
        score = 0
        if episode_id is not None and getattr(row, "episode_id", None) == episode_id:
            score += 4
        if str(getattr(row, "generation_prompt_cn", "") or "").strip():
            score += 2
        if str(getattr(row, "image_url", "") or "").strip():
            score += 1
        return score

    def _row_names(row: Entity) -> set:
        names = {
            _clean_name(getattr(row, "name", "")).lower(),
            _clean_name(getattr(row, "name_en", "")).lower(),
        }
        names.discard("")
        return names

    def _is_angled_environment(row: Entity) -> bool:
        name = str(getattr(row, "name", "") or "").strip()
        name_en = str(getattr(row, "name_en", "") or "").strip()
        return bool(re.match(r"^\d+\s*度", name) or re.match(r"^\d+\s*度", name_en))

    raw_name = str(getattr(entity, "name", "") or "").strip()
    stripped = re.sub(r"^(?:\d+)\s*度\s*", "", raw_name).strip()
    if stripped and stripped != raw_name:
        exact = [
            row
            for row in rows
            if int(getattr(row, "id", 0) or 0) != int(getattr(entity, "id", 0) or 0)
            and is_environment_entity(row)
            and not _is_angled_environment(row)
            and stripped.lower() in _row_names(row)
        ]
        if exact:
            exact.sort(key=_score, reverse=True)
            return exact[0]
        suffix = stripped.rsplit("_", 1)[-1] if "_" in stripped else ""
        if suffix and suffix not in {"仰天", "变形", "屋顶"}:
            return None

    matches = []
    for row in rows:
        if int(getattr(row, "id", 0) or 0) == int(getattr(entity, "id", 0) or 0):
            continue
        if not is_main_environment_entity(row):
            continue
        if wanted & _row_names(row):
            matches.append(row)
    if not matches:
        return None
    matches.sort(key=_score, reverse=True)
    return matches[0]


def find_depended_main_environment(db: Session, entity: Any) -> Optional[Entity]:
    """The main environment a derived main was generated from."""
    attrs = attrs_of(entity)
    wanted = []
    for key in ("source_main_environment", "main_environment"):
        value = _clean_name(attrs.get(key))
        if value:
            wanted.append(value)
    raw_deps = getattr(entity, "visual_dependencies", None) or []
    if isinstance(raw_deps, str):
        raw_deps = [part.strip() for part in raw_deps.split(",") if part.strip()]
    if isinstance(raw_deps, list):
        for item in raw_deps:
            value = _clean_name(item)
            if value:
                wanted.append(value)
    self_name = _clean_name(getattr(entity, "name", "")).lower()
    wanted_keys = {name.lower() for name in wanted if name.lower() and name.lower() != self_name}
    if not wanted_keys or getattr(entity, "project_id", None) is None:
        return None
    rows = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(entity.project_id),
            _active_entity_clause(),
        )
        .all()
    )
    matches = []
    self_id = int(getattr(entity, "id", 0) or 0)
    for row in rows:
        if int(getattr(row, "id", 0) or 0) == self_id:
            continue
        if not is_main_environment_entity(row) or is_derived_main_environment_entity(row):
            continue
        row_names = {
            _clean_name(getattr(row, "name", "")).lower(),
            _clean_name(getattr(row, "name_en", "")).lower(),
        }
        row_names.discard("")
        if wanted_keys & row_names:
            matches.append(row)
    if not matches:
        return None
    episode_id = getattr(entity, "episode_id", None)

    def _score(row: Entity) -> int:
        score = 0
        if episode_id is not None and getattr(row, "episode_id", None) == episode_id:
            score += 4
        if str(getattr(row, "generation_prompt_cn", "") or "").strip():
            score += 2
        if str(getattr(row, "image_url", "") or "").strip():
            score += 1
        return score

    matches.sort(key=_score, reverse=True)
    return matches[0]


def _extract_json_object(text: str) -> Optional[dict]:
    raw = str(text or "")
    decoder = json.JSONDecoder()
    for idx, char in enumerate(raw):
        if char != "{":
            continue
        try:
            obj, _end = decoder.raw_decode(raw[idx:])
        except Exception:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def _blank_to_none(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    if not text or text.lower() in {"null", "none"}:
        return None
    return text


_CHECK_STATUS_RULE = (
    "status 只写无法核对、完全匹配、需要修改里的一个。\n"
    "参考图或白模打不开、下载失败、看不清时，按已经给出的文字继续核对：开篇、宫格正文、衍生提示词、Delta。\n"
    "文字对上则 status=完全匹配。文字要改则 status=需要修改，把改后的正文写入 revised_cell、revised_prompt 或 revised_main_prompt。\n"
    "图没有打开时，image_edit_instruction 为 null。summary 写明图没有打开，这次只核对了文字。\n"
    "不要因为图打不开就写 status=无法核对，也不要直接返回失败。\n"
    "只有开篇和宫格这些文字也缺失、没法对照时，才写 status=无法核对，consistent 为 false，改写和改图指令都为 null。\n"
    "正文和参考图都对上时，status=完全匹配。\n"
    "要改正文或要改图时，status=需要修改，并在对应字段写明改什么。\n"
)
_IMAGE_VERDICT_RULE = (
    "已生成图是这次的主核对对象。第一张是已生成图。有第二张时，第二张是白模。开篇是文字权威。\n"
    "先看已生成图的每一格，再对开篇里这一格该看见的主体个数、朝向、位置、光源、光线。"
    "有白模或朝向锁时，再对白模同一格的长短边、宽面窄面、门的正对或只见厚、开闭。\n"
    "不许先写正文一致，再写图片完全符合。\n"
    "已生成图和开篇对不上，或和白模同一格、朝向锁对不上，就是不一致。"
    "status=需要修改，consistent=false。"
    "image_edit_instruction 写清哪一格、哪一具、这一格改成什么样。"
    "个数、位置、光源、光线改成开篇这一格该看见的。朝向改成白模这一格或朝向锁看见的。"
    "summary 点到的每一处都要写进改图指令。\n"
    "只有每一格都对上，才写 status=完全匹配，consistent=true，改写和改图指令都为 null。"
    "这时 summary 必须写出已生成图里每一格中部主体靠近镜头的是宽的一面还是窄的一面。"
    "有门再写正对还是只见向里的厚、开着还是关着。"
    "写不出看见的那一面，就不是完全匹配。\n"
    "禁止把「主体个数、朝向、位置、光源及光线均与开篇及白模完全符合」这类话当作结论。"
    "这句没有写出看见的那一面。\n"
)
_SEEN_FACING_MARKS = (
    "宽的一面",
    "窄的一面",
    "只见向里",
    "正对",
    "长边朝",
    "长边从",
    "短边朝",
    "屏面朝",
    "全关",
    "全开",
    "半开",
    "不画这具",
)
_UNREADABLE_IMAGE_MARKERS = (
    "未能正常打开",
    "无法打开",
    "打不开",
    "未能打开",
    "图片无法读取",
    "无法读取图片",
    "参考图无法读取",
    "参考图未能打开",
    "参考图无法打开",
    "参考图打不开",
    "无法下载",
    "下载失败",
    "无法加载图片",
    "图片无法加载",
    "看不到参考图",
    "没有看到参考图",
    "图片无效",
    "无法获取图片",
    "图片无法获取",
    "参考图均未",
)
_STATUS_HALT = {"无法核对", "错误", "error", "unreadable", "failed"}
_STATUS_MATCH = {"完全匹配", "一致", "match"}
_STATUS_EDIT = {"需要修改", "已明确修改", "修改", "revise"}
_CHANGE_FIELDS = ("revised_cell", "revised_prompt", "revised_main_prompt", "image_edit_instruction")


def _payload_has_change(payload: Dict[str, Any]) -> bool:
    return any(_blank_to_none(payload.get(key)) for key in _CHANGE_FIELDS)


def _summary_says_image_unreadable(summary: str) -> bool:
    text = str(summary or "")
    return any(marker in text for marker in _UNREADABLE_IMAGE_MARKERS)


def image_match_lacks_evidence(payload: Dict[str, Any]) -> bool:
    """A picture match that never says which face was seen in the generated image."""
    if not payload.get("consistent") or _payload_has_change(payload):
        return False
    declared = str(payload.get("status") or "").strip()
    if declared and declared not in _STATUS_MATCH:
        return False
    summary = str(payload.get("summary") or "")
    if _summary_says_image_unreadable(summary):
        return False
    if any(mark in summary for mark in _SEEN_FACING_MARKS):
        return False
    claims_picture = "图片" in summary or "白模" in summary
    blanket = "完全符合" in summary or "完全一致" in summary or "均与" in summary
    return claims_picture and blanket


def reject_unevidenced_image_match(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Do not keep a match that never compared the generated image cell by cell."""
    if not image_match_lacks_evidence(payload):
        return payload
    return {
        "consistent": False,
        "status": "无法核对",
        "summary": "已生成图没有逐格写出和开篇、白模对上的那一面，不能记成完全匹配。",
        "revised_prompt": None,
        "revised_main_prompt": None,
        "revised_cell": None,
        "image_edit_instruction": None,
    }


def blank_image_match_retry_note() -> str:
    return (
        "上一轮写成了完全匹配，summary 只写图片与开篇及白模符合，没有写出已生成图每一格实际看见的朝向。"
        "这一轮不许再这么写。\n"
        "先看第一张已生成图。有第二张就再看白模同一格。有朝向锁就按朝向锁核朝向。\n"
        "已生成图某一格的主体个数、朝向、位置、光源或光线和开篇这一格对不上，"
        "或长短边、宽面窄面、门的正对或只见厚、开闭和白模同一格或朝向锁对不上，"
        "status=需要修改，consistent=false，image_edit_instruction 写清哪一格、哪一具、改成什么样。\n"
        "只有每一格都对上，才写完全匹配。"
        "这时 summary 写出每一格中部主体靠近镜头的是宽的一面还是窄的一面。"
        "写不出看见的那一面，就不是完全匹配。"
    )


def append_consistency_note(messages: List[Dict[str, Any]], note: str) -> List[Dict[str, Any]]:
    extra = str(note or "").strip()
    copied: List[Dict[str, Any]] = []
    for message in messages:
        item = dict(message)
        content = item.get("content")
        if item.get("role") == "user" and isinstance(content, list) and extra:
            parts = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    text = str(part.get("text") or "").rstrip()
                    parts.append({**part, "text": f"{text}\n{extra}"})
                else:
                    parts.append(part)
            item["content"] = parts
        copied.append(item)
    return copied


def _text_only_when_image_unreadable(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Drop a picture edit when the reference never opened. Keep the text verdict."""
    if not _summary_says_image_unreadable(str(payload.get("summary") or "")):
        return payload
    copied = dict(payload)
    copied["image_edit_instruction"] = None
    return copied


def consistency_verdict(payload: Dict[str, Any]) -> str:
    """Closed status the program uses to stop or continue.

    无法核对 stops the flow. 完全匹配 and 需要修改 are explicit outcomes.
    An unreadable image does not cancel a text verdict. A picture edit written
    without seeing the image is removed before this judgment.
    """
    summary = str(payload.get("summary") or "")
    declared = str(payload.get("status") or "").strip()
    has_change = _payload_has_change(payload)
    image_blocked = _summary_says_image_unreadable(summary)
    text_judged = bool(payload.get("consistent")) or has_change or declared in _STATUS_MATCH
    if declared in _STATUS_HALT and not (image_blocked and text_judged):
        return "无法核对"
    if declared in _STATUS_MATCH and not has_change:
        return "完全匹配"
    if declared in _STATUS_EDIT or has_change:
        if not has_change:
            return "无法核对"
        return "需要修改"
    if payload.get("consistent"):
        return "完全匹配"
    return "无法核对"


def _stopped_check_plan(kind: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    summary = str(payload.get("summary") or "").strip() or "参考图无法核对，一致性检查已停止。"
    return {
        "consistent": False,
        "halt": True,
        "status": "无法核对",
        "kind": kind,
        "summary": summary,
        "writes": [],
        "updated_targets": [],
        "image_edit_instruction": None,
    }


def parse_consistency_payload(text: str) -> Dict[str, Any]:
    content = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.DOTALL | re.IGNORECASE).strip()
    content = re.sub(r"^```(?:json)?\s*", "", content, flags=re.IGNORECASE)
    content = re.sub(r"\s*```$", "", content).strip()
    data = _extract_json_object(content)
    if not isinstance(data, dict):
        raise ConsistencyApplyError("一致性检查没有返回可用的 JSON。")
    consistent = data.get("consistent")
    if isinstance(consistent, str):
        consistent = consistent.strip().lower() in {"true", "1", "yes", "y", "是", "一致"}
    return {
        "consistent": bool(consistent),
        "status": str(data.get("status") or "").strip(),
        "summary": str(data.get("summary") or "").strip(),
        "revised_prompt": _blank_to_none(data.get("revised_prompt")),
        "revised_main_prompt": _blank_to_none(data.get("revised_main_prompt")),
        "revised_cell": _blank_to_none(data.get("revised_cell")),
        "image_edit_instruction": _blank_to_none(data.get("image_edit_instruction")),
    }


QUAD_MARK = "【四向拼图】"
OPENING_ERROR_PREFIX = "开篇有误"
PIECE_COUNT_PREFIX = "件数核销未通过"
_CELL_HEAD = re.compile(r"\[(0|90|180|270)度格")
_EDIT_CELL = re.compile(r"(0|90|180|270)度格")
_QUAD_POS_ORDER = ("左上", "左下", "右上", "右下")
_ANGLE_POS = {"0": "左上", "90": "右上", "180": "左下", "270": "右下"}
_CELL_TOKEN = re.compile(
    r"(?P<pos>左上|右上|左下|右下)\s*(?P<angle>0|90|180|270)\s*度格"
    r"|(?P<angle_only>0|90|180|270)\s*度格"
    r"|(?P<pos_only>左上|右上|左下|右下)格"
)
_NEXT_CELL = re.compile(
    r"[，,]+\s*((?:再|然后|接着)?改(?=左上|左下|右上|右下))"
)
_LEADING_LINK = re.compile(r"^(?:再|然后|接着)")
_INLINE_LOCK = re.compile(
    r"[，,]?\s*只改这一格里点名的这一处。?"
    r"|[，,]?\s*只改[^。]*?里点名的这几处。?"
)
_CELL_EDIT_LOCK = (
    "只改这一格里点名的这一处。"
    "另外三格、格线、没有点名的主体、光色和构图都保持原图不动。"
    "不要重画整张四宫。"
)
_CORNER_LABEL_CLAUSE = re.compile(
    r"[，,；;]?\s*"
    r"(?:不要|不|禁止|别)?"
    r"(?:补画|再画|画上|画出|画成|写上|加上|留下|保留|生成)?"
    r"(?:东[、,，]南[、,，]西[、,，]北)?"
    r"(?:方向)?"
    r"角标"
    r"(?:\s*=\s*[^。；;\n]*)?"
    r"[。！？]?"
)
_FACE_HEAD = re.compile(r"(正面|左侧面|右侧面|中部|上)：")
_SUBJECT_CODE = re.compile(r"\[@[^\]]+\]（([^）]+)）")
_LEDGER_FACE = re.compile(
    r"(正面|左侧面|右侧面|中部|上)点名=(\d+)开篇=(\d+)划出=(\d+)"
    r"(?:改入=(\d+))?(?:划出名=([^｜。\n]*))?"
)
_FACE_ORDER = ("正面", "左侧面", "右侧面", "中部", "上")


def _unique_codes(chunk: str) -> List[str]:
    seen = []
    for match in _SUBJECT_CODE.finditer(chunk or ""):
        code = match.group(1).strip()
        if code and code not in seen:
            seen.append(code)
    return seen


_CROSS_FACE_PREFIX = re.compile(
    r"(?:一端接到|顶接到|底接到|背靠|交接|接到)\s*$"
)


def _visible_face_text(chunk: str) -> str:
    visible = []
    for sentence in re.split(r"。", chunk or ""):
        if "镜后" in sentence or "不入画" in sentence:
            continue
        visible.append(sentence)
    return "。".join(visible)


def _mention_is_cross_face(text: str, start: int, end: int) -> bool:
    """A code used only to cite another face's subject, not to introduce one here.

    接到 names the piece this one meets. 与…左右对齐 and 与…同一纵深 name the
    origin already counted on its own face. 在…的面上 and 在…的画面 name the
    host or the seam reference.
    """
    prefix = text[max(0, start - 8):start].rstrip()
    suffix = text[end:end + 8].lstrip()
    if _CROSS_FACE_PREFIX.search(prefix):
        return True
    if prefix.endswith("和") and suffix.startswith("一样远"):
        return True
    if prefix.endswith(("与", "和", "跟")) and suffix.startswith(("左右对齐", "同一纵深")):
        return True
    if prefix.endswith("在") and suffix.startswith(("的面上", "的画面")):
        return True
    return False


def _face_code_roles(chunk: str) -> Dict[str, bool]:
    """Code -> whether this face introduces it, not only cites another face."""
    text = _visible_face_text(chunk)
    roles: Dict[str, bool] = {}
    for match in _SUBJECT_CODE.finditer(text):
        code = match.group(1).strip()
        if not code:
            continue
        primary = not _mention_is_cross_face(text, match.start(), match.end())
        roles[code] = roles.get(code, False) or primary
    return roles


def _owned_codes(
    roles: Dict[str, bool],
    primary_owners: Dict[str, List[str]],
    face: str,
) -> List[str]:
    """Subjects of this face. A neighbor or the ceiling cited by 接到 stays on its own face."""
    owned = []
    for code, is_primary in roles.items():
        owners = [name for name in primary_owners.get(code, []) if name != face]
        if is_primary or not owners:
            owned.append(code)
    return owned


def _named_codes(chunk: str) -> List[str]:
    """Codes written as visible subjects. A 镜后 sentence does not count as 点名."""
    return _unique_codes(_visible_face_text(chunk))


def _ledger_names(raw: Optional[str]) -> List[str]:
    text = str(raw or "").strip()
    if not text or text == "无":
        return []
    return _unique_codes(text)


def audit_piece_count_reconciliation(text: str) -> List[str]:
    """Confirm each cell's 件数核销 against the subjects that belong to that face.

    A code only cited by 一端接到、顶接到、底接到、背靠、和另一具一样远、与原点左右对齐、
    同一纵深、在宿主面上 or 在参照的画面一侧 belongs to the face that introduces it.
    Arithmetic alone does not pass. 划出 greater than
    zero must name the omitted codes, and a center subject named in any cell stays
    named in the other cells.
    """
    raw = str(text or "")
    if "件数核销" not in raw and "件数=" not in raw:
        return []
    cells = []
    for part in re.split(r"(?=\[[0-9]+度格)", raw):
        head = _CELL_HEAD.search(part)
        if head:
            cells.append((head.group(1), part))
    if not cells:
        return []

    issues: List[str] = []
    center_codes: Dict[str, List[str]] = {}
    center_counts: Dict[str, int] = {}
    center_struck: Dict[str, List[str]] = {}
    center_moved: Dict[str, int] = {}
    wall_struck: Dict[str, int] = {}
    for angle, body in cells:
        ledger_at = body.find("件数核销")
        if ledger_at < 0:
            issues.append(f"{angle}度格缺少件数核销。")
            continue
        faces_blob = body[:ledger_at]
        ledger = body[ledger_at:].split("\n", 1)[0]
        face_marks = list(_FACE_HEAD.finditer(faces_blob))
        face_chunks: Dict[str, str] = {}
        for index, mark in enumerate(face_marks):
            end = face_marks[index + 1].start() if index + 1 < len(face_marks) else len(faces_blob)
            face_chunks[mark.group(1)] = faces_blob[mark.end():end]
        face_roles = {name: _face_code_roles(chunk) for name, chunk in face_chunks.items()}
        primary_owners: Dict[str, List[str]] = {}
        for name, roles in face_roles.items():
            for code, is_primary in roles.items():
                if is_primary and name not in primary_owners.get(code, []):
                    primary_owners.setdefault(code, []).append(name)
        face_codes = {
            name: _owned_codes(roles, primary_owners, name)
            for name, roles in face_roles.items()
        }
        declared_counts: Dict[str, int] = {}
        for name, chunk in face_chunks.items():
            codes = face_codes.get(name, [])
            declared = re.match(r"\s*件数=(\d+)", chunk)
            if declared:
                declared_counts[name] = int(declared.group(1))
                if declared_counts[name] != len(codes):
                    issues.append(
                        f"{angle}度格{name}件数={declared.group(1)}，正文点名{len(codes)}件。"
                    )
            if name == "中部":
                center_counts[angle] = declared_counts.get(name, len(codes))
        center_codes[angle] = face_codes.get("中部", [])
        if angle not in center_counts:
            center_counts[angle] = len(center_codes[angle])
        parsed = {match.group(1): match for match in _LEDGER_FACE.finditer(ledger)}
        for face in _FACE_ORDER:
            codes = face_codes.get(face, [])
            row = parsed.get(face)
            if row is None:
                issues.append(f"{angle}度格件数核销缺少{face}。")
                continue
            named = int(row.group(2))
            opening = int(row.group(3))
            struck = int(row.group(4))
            moved_in = int(row.group(5) or 0)
            struck_codes = _ledger_names(row.group(6))
            if named != len(codes) and declared_counts.get(face) != named:
                issues.append(
                    f"{angle}度格{face}点名={named}，正文是{len(codes)}件。"
                )
            expected = named + struck - (moved_in if face == "中部" else 0)
            if expected != opening:
                issues.append(
                    f"{angle}度格{face}点名+划出与开篇对不上。"
                )
            if struck > 0 and len(struck_codes) != struck:
                issues.append(
                    f"{angle}度格{face}划出={struck}，划出名没有逐件列出。"
                )
            overlap = [code for code in struck_codes if code in codes]
            if overlap:
                issues.append(
                    f"{angle}度格{face}划出名仍写在正文里。"
                )
            if face == "中部":
                center_struck[angle] = struck_codes
                center_moved[angle] = moved_in
            elif face != "上":
                wall_struck[angle] = wall_struck.get(angle, 0) + struck
    if len(center_codes) >= 2:
        union = []
        for codes in center_codes.values():
            for code in codes:
                if code not in union:
                    union.append(code)
        for angle, codes in center_codes.items():
            missing = [code for code in union if code not in codes]
            struck_here = center_struck.get(angle, [])
            unexplained = [code for code in missing if code not in struck_here]
            if unexplained:
                issues.append(
                    f"{angle}度格中部少了{'、'.join(unexplained)}，邻格已经点名，不能划出。"
                )
    if len(set(center_counts.values())) > 1:
        max_count = max(center_counts.values())
        unexplained_angles = [
            angle
            for angle, count in center_counts.items()
            if max_count - count > 0 and len(center_struck.get(angle, [])) < max_count - count
        ]
        if unexplained_angles:
            detail = "、".join(f"{angle}度={count}" for angle, count in center_counts.items())
            issues.append(f"四格中部件数不一致：{detail}。")
    for angle, moved in center_moved.items():
        if moved > 0 and wall_struck.get(angle, 0) <= 0:
            issues.append(f"{angle}度格中部改入={moved}，壁上没有划出。")
    return issues


def audit_street_end_phrases(text: str) -> List[str]:
    """Long-street cells must keep end monuments as equal-distance ends.

    Runs only when a cell uses the along-street sentence. A room without that
    sentence is left alone. 短头 and 没有实墙 are rejected in every cell.
    """
    raw = str(text or "")
    cells = []
    for part in re.split(r"(?=\[(?:0|90|180|270)度格)", raw):
        head = _CELL_HEAD.search(part)
        if head:
            cells.append((head.group(1), part))
    if not cells:
        return []
    issues: List[str] = []
    along = []
    cross = []
    for angle, body in cells:
        if "短头" in body:
            issues.append(f"{angle}度格写了短头。靠近镜头这一头是路面短边，不是一扇门。")
        if "没有实墙" in body:
            issues.append(f"{angle}度格写了没有实墙。街端写成远处那一整面。")
        chunks = _face_chunks(body)
        if "沿长侧" in body:
            along.append((angle, chunks))
        else:
            cross.append((angle, chunks))
    if not along:
        return issues
    ends: List[str] = []
    for _angle, chunks in along:
        for code in _named_codes(chunks.get("正面", "")):
            if code not in ends:
                ends.append(code)
    for angle, chunks in cross:
        for side in ("左侧面", "右侧面"):
            chunk = chunks.get(side, "")
            for part in re.split(r"(?=\[@)", chunk):
                if "一头近" not in part and "从靠近镜头伸向远离镜头" not in part:
                    continue
                for code in _named_codes(part):
                    if code in ends:
                        issues.append(
                            f"{angle}度格{side}把街端{code}写成一头近。沿短边只写在画面端，两端一样远。"
                        )
        for part in re.split(r"(?=\[@)", chunks.get("正面", "")):
            codes = _unique_codes(part)
            if codes and re.search(r"中心在画布原点的画面[左右]", part) and "从画面左铺到画面右" in part:
                issues.append(f"{angle}度格正面{codes[0]}盖住长街，中心要左右对齐。")
    return issues


def audit_wall_corner_span(text: str) -> List[str]:
    """A front wall must stop at an invisible side and must not be drawn in front of itself.

    Face-on 「从画面左铺到画面右」 plus a gate written 「一头近」 splits the corner.
    The measurable failures are a full-span front beside an invisible side, and
    「贴在正面墙前」. A long street's cross view may keep the shop row full-width
    while the street ends are invisible.
    """
    raw = str(text or "")
    cells = []
    for part in re.split(r"(?=\[(?:0|90|180|270)度格)", raw):
        head = _CELL_HEAD.search(part)
        if head:
            cells.append((head.group(1), part))
    street = any("沿长侧" in body for _angle, body in cells)
    issues: List[str] = []
    for angle, part in cells:
        if "贴在正面墙前" in part or "贴在这一面墙前" in part or "贴在墙前" in part:
            issues.append(f"{angle}度格写了贴在墙前。墙身保持连续，邻件写在墙朝向镜头的一侧。")
        if street and "沿长侧" not in part:
            continue
        chunks = _face_chunks(part)
        front = chunks.get("正面", "")
        if "从画面左铺到画面右" not in front:
            continue
        for side in ("左侧面", "右侧面"):
            if (chunks.get(side) or "").strip().startswith("不可见"):
                issues.append(
                    f"{angle}度格{side}不可见，正面仍写从画面左铺到画面右。墙收到可见端为止。"
                )
    return issues


_LATERAL_METER = re.compile(r"画面(?:左|右)\s*(\d+(?:\.\d+)?)\s*米")
_FRONT_DEPTH_METER = re.compile(r"远离镜头\s*(\d+(?:\.\d+)?)\s*米")


def audit_front_double(text: str) -> List[str]:
    """Each side is compared with the front depth, not with the other side.

    A subject whose lateral distance is more than twice the front depth is
    outside this cell. Equal left and right distances do not keep both.
    Cells without a front depth in meters are skipped.
    """
    raw = str(text or "")
    issues: List[str] = []
    for part in re.split(r"(?=\[(?:0|90|180|270)度格)", raw):
        head = _CELL_HEAD.search(part)
        if not head:
            continue
        angle = head.group(1)
        chunks = _face_chunks(part)
        depths = [float(item) for item in _FRONT_DEPTH_METER.findall(chunks.get("正面", ""))]
        if not depths:
            continue
        front = max(depths)
        limit = front * 2
        for side in ("左侧面", "右侧面", "正面"):
            chunk = chunks.get(side, "")
            if side != "正面" and chunk.strip().startswith("不可见"):
                continue
            for span in re.split(r"(?=\[@)", chunk):
                laterals = [float(item) for item in _LATERAL_METER.findall(span)]
                if not laterals:
                    continue
                distance = max(laterals)
                if distance <= limit:
                    continue
                codes = _named_codes(span)
                label = codes[0] if codes else "该侧"
                if side == "正面":
                    issues.append(
                        f"{angle}度格正面{label}左右距离超出正面纵深的 2 倍，不写入这一格。"
                    )
                else:
                    issues.append(
                        f"{angle}度格{side}{label}左右距离超出正面纵深的 2 倍，这一侧只写不可见。"
                    )
    return issues


def _face_chunks(body: str) -> Dict[str, str]:
    ledger_at = body.find("件数核销")
    faces_blob = body[:ledger_at] if ledger_at >= 0 else body
    marks = list(_FACE_HEAD.finditer(faces_blob))
    chunks: Dict[str, str] = {}
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(faces_blob)
        chunks[mark.group(1)] = faces_blob[mark.end():end]
    return chunks


_TEXT_CONSISTENT_CLAIM = re.compile(
    r"(?:四向)?正文(?:已经)?与开篇一致[。；]?|正文已经对齐开篇[，。]?|宫格和衍生环境与主环境开篇一致[。；]?"
)


def piece_count_block(summary: str, issues: List[str]) -> str:
    detail = "；".join(issues)
    prefix = f"{PIECE_COUNT_PREFIX}：{detail}"
    rest = str(summary or "").strip()
    if not rest or rest.startswith(PIECE_COUNT_PREFIX):
        return prefix
    return f"{prefix}。{rest}"


def audit_blocked_summary(summary: str, issues: List[str], prefix: str, *, edit_image: bool = False) -> str:
    """Text audit failed, so drop the claim that the grid text already matches.

    A picture-only instruction still goes out. Without one, picture notes stay as a report.
    """
    rest = _TEXT_CONSISTENT_CLAIM.sub("", str(summary or ""))
    rest = re.sub(r"^[。；\s]+", "", rest).strip()
    rest = re.sub(r"。{2,}", "。", rest).strip("。").strip()
    if rest:
        if edit_image:
            rest = f"正文未通过，图片仍按指令修改。{rest}"
        else:
            rest = f"图片另报，正文未通过，这次不改图。{rest}"
    return piece_count_block(rest, issues).replace(PIECE_COUNT_PREFIX, prefix, 1)


def split_opening_and_quad(text: str) -> tuple:
    raw = str(text or "")
    index = raw.find(QUAD_MARK)
    if index < 0:
        return raw, ""
    return raw[:index], raw[index:]


def opening_error_claimed(summary: str) -> bool:
    """True when the checker says the opening contradicts itself."""
    return str(summary or "").strip().startswith(OPENING_ERROR_PREFIX)


def _stored_opening(text: str) -> str:
    opening, _quad = split_opening_and_quad(text)
    return strip_main_environment_draft_wrapper(opening)


_CELL_ORDER = (0, 90, 180, 270)
_CANON_CELL_PREFIX = {
    0: "[0度格-左上",
    90: "[90度格-右上",
    180: "[180度格-左下",
    270: "[270度格-右下",
}
_GRID_TITLE_VARIANT = re.compile(
    r"[\[［【]\s*(0|90|180|270)\s*度格\s*[-－—–·•．.、 \t]\s*(左上|右上|右下|左下)[\]］】]?"
)
_OPENING_HINTS = ("【定位】", "【主体外形】", "【六面一次】", "【北壁】", "【构图】", "占地=", "竖边=")
_INNER_FENCE = re.compile(
    r"^```(?:json|markdown|text|md)?\s*\n(.*)\n```\s*$",
    re.DOTALL | re.IGNORECASE,
)


def _unwrap_revised_prompt(text: str) -> str:
    raw = strip_main_environment_draft_wrapper(text)
    fenced = _INNER_FENCE.match(raw)
    if fenced:
        raw = fenced.group(1).strip()
    return raw


def _normalize_grid_titles(text: str) -> str:
    """Fold fullwidth brackets and dot separators into the stored cell-title prefix."""

    def repl(match: re.Match) -> str:
        return f"[{match.group(1)}度格-{match.group(2)}"

    return _GRID_TITLE_VARIANT.sub(repl, str(text or ""))


def _canonicalize_cell_title(angle: int, cell: str) -> str:
    prefix = _CANON_CELL_PREFIX[int(angle)]
    body = str(cell or "").strip()
    if body.startswith(prefix):
        return body
    return re.sub(
        r"^\[(?:0|90|180|270)度格-(?:左上|右上|右下|左下)",
        prefix,
        body,
        count=1,
    )


def _indexed_cells(text: str) -> Dict[int, str]:
    body = _normalize_grid_titles(text)
    matches = list(PANEL_TITLE_PATTERN.finditer(body))
    found: Dict[int, str] = {}
    for index, match in enumerate(matches):
        angle = int(match.group("angle"))
        if angle in found:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        found[angle] = _canonicalize_cell_title(angle, body[match.start():end])
    return found


def _quad_preamble(text: str) -> str:
    body = _normalize_grid_titles(text)
    quad_at = body.find(QUAD_MARK)
    if quad_at < 0:
        return ""
    rest = body[quad_at + len(QUAD_MARK):]
    match = PANEL_TITLE_PATTERN.search(rest)
    if not match:
        return ""
    return rest[:match.start()].strip()


def _revised_opening_usable(opening: str) -> bool:
    text = str(opening or "").strip()
    return len(text) >= 8 and any(hint in text for hint in _OPENING_HINTS)


def complete_revised_quad(original: str, revised: str, *, keep_revised_opening: bool) -> str:
    """Fill a partial grid rewrite from the stored prompt.

    A checker may omit the opening, the 【四向拼图】 heading, or any cell it did
    not change, and may write the cell title with fullwidth brackets. Cells it
    did return stay. Missing cells and a missing opening come back from the
    stored prompt. A rewrite that names no cell is still rejected.
    """
    source = _unwrap_revised_prompt(original)
    target = _normalize_grid_titles(_unwrap_revised_prompt(revised))
    revised_cells = _indexed_cells(target)
    if not revised_cells:
        raise ConsistencyApplyError("改写结果缺少四个宫格标题。")
    source_cells = _indexed_cells(source)
    source_opening = _stored_opening(source)
    if QUAD_MARK in target:
        revised_opening = _stored_opening(target)
    else:
        first = PANEL_TITLE_PATTERN.search(target)
        revised_opening = strip_main_environment_draft_wrapper(
            target[:first.start()] if first else ""
        )
    if keep_revised_opening and _revised_opening_usable(revised_opening):
        opening = revised_opening
    else:
        opening = source_opening
    preamble = _quad_preamble(target) or _quad_preamble(source)
    quad_parts = [QUAD_MARK]
    if preamble:
        quad_parts.append(preamble)
    for angle in _CELL_ORDER:
        cell = revised_cells.get(angle) or source_cells.get(angle) or ""
        if cell:
            quad_parts.append(cell.strip())
    chunks = [part for part in (opening.strip(), "\n".join(quad_parts).strip()) if part]
    return "\n".join(chunks).strip()


def graft_quad_onto_opening(original: str, revised: str) -> str:
    """Keep a stored opening when the asset still has one, and take only the rewritten grids.

    The asset Chinese prompt is the four cells. An older row may still have the
    opening in front; that opening stays. A cells-only row is replaced with the cells.
    Unchanged cells omitted from the rewrite are copied back from the stored prompt.
    """
    opening = _stored_opening(original)
    if QUAD_MARK not in str(original or ""):
        raise ConsistencyApplyError("主环境提示词没有可保留的开篇。")
    grafted = complete_revised_quad(original, revised, keep_revised_opening=False)
    problem = _prompt_keeps_world_lock(original, grafted)
    if problem:
        raise ConsistencyApplyError(problem)
    kept, _quad = split_opening_and_quad(grafted)
    if opening.strip() and kept.strip() != opening.strip():
        raise ConsistencyApplyError("开篇被改动了。")
    return grafted


def accept_revised_main_prompt(original: str, revised: str) -> str:
    """Keep an opening correction the checker explicitly marked as 开篇有误.

    A correction that never actually includes an opening falls back to the
    stored opening. Omitted cells are copied back from the stored prompt.
    """
    source = str(original or "")
    if QUAD_MARK not in source:
        raise ConsistencyApplyError("主环境提示词没有可保留的开篇。")
    target = complete_revised_quad(source, revised, keep_revised_opening=True)
    problem = _prompt_keeps_world_lock(source, target)
    if problem:
        raise ConsistencyApplyError(problem)
    return target


def _prompt_keeps_world_lock(original: str, revised: str) -> Optional[str]:
    source = str(original or "")
    target = str(revised or "")
    if len(target) < max(80, int(len(source) * 0.45)):
        return "改写结果过短，没有保留原提示词。"
    source_opening = _stored_opening(source)
    missing_opening = bool(source_opening.strip()) and not _stored_opening(target).strip()
    missing_cells = not quad_cells_prompt_ready(target)
    if missing_opening:
        return "改写结果缺少开篇或四个宫格标题。"
    if missing_cells:
        return "改写结果缺少四个宫格标题。"
    for key in ("占地=", "竖边="):
        if key in source and key not in target:
            return f"改写结果丢掉了开篇的{key.rstrip('=')}。"
    return None


def _token_pos(match: re.Match) -> str:
    if match.group("pos"):
        return match.group("pos")
    if match.group("angle_only"):
        return _ANGLE_POS[match.group("angle_only")]
    return str(match.group("pos_only") or "")


def _positions_in(text: str) -> List[str]:
    found: List[str] = []
    for match in _CELL_TOKEN.finditer(text or ""):
        pos = _token_pos(match)
        if pos and pos not in found:
            found.append(pos)
    return found


def _strip_corner_labels(text: Optional[str]) -> str:
    """Drop corner-label talk. The source quad has none, and naming them draws them."""
    raw = str(text or "")
    if "角标" not in raw:
        return raw.strip()
    kept = []
    for piece in re.split(r"(?<=。)", raw):
        if "角标" not in piece:
            kept.append(piece)
            continue
        if not re.search(r"改(?:左上|左下|右上|右下|\d+度)格", piece):
            continue
        cleaned = _CORNER_LABEL_CLAUSE.sub("", piece).strip("，,；; \n")
        if not cleaned:
            continue
        if cleaned[-1] not in "。！？":
            cleaned += "。"
        kept.append(cleaned)
    return "".join(kept).strip("，,；; \n")


def _ensure_period(sentence: str) -> str:
    sentence = str(sentence or "").strip()
    if not sentence:
        return ""
    if sentence[-1] not in "。！？":
        sentence += "。"
    return sentence


def _pure_lock_sentence(sentence: str) -> bool:
    if re.search(r"改(?:左上|左下|右上|右下)格的", sentence):
        return False
    return (
        "保持原图不动" in sentence
        or "不要重画整张四宫" in sentence
        or "只改这一格" in sentence
        or ("只改" in sentence and "里点名" in sentence)
    )


def order_quad_edit_clauses(text: str) -> str:
    """Name cells as 左上格、左下格、右上格、右下格 and describe them in that order."""
    raw = _strip_corner_labels(text)
    if not raw:
        return ""
    normalized = _CELL_TOKEN.sub(lambda match: _token_pos(match) + "格", raw)
    normalized = _NEXT_CELL.sub(r"。\1", normalized)
    body: List[str] = []
    for part in re.split(r"(?<=。)", normalized):
        sentence = _INLINE_LOCK.sub("", part).strip()
        sentence = _ensure_period(sentence)
        if not sentence or _pure_lock_sentence(sentence):
            continue
        body.append(sentence)
    chunks: List[tuple] = []
    current_pos: Optional[str] = None
    current: List[str] = []

    def flush() -> None:
        nonlocal current_pos, current
        if current:
            chunks.append((current_pos, current))
        current_pos = None
        current = []

    for sentence in body:
        positions = _positions_in(sentence)
        if len(positions) == 1 and positions[0] != current_pos:
            flush()
            current_pos = positions[0]
            current = [_ensure_period(_LEADING_LINK.sub("", sentence).lstrip("，, "))]
            continue
        if not current:
            current_pos = positions[0] if len(positions) == 1 else None
        current.append(sentence)
    flush()

    preamble: List[str] = []
    buckets = {pos: [] for pos in _QUAD_POS_ORDER}
    trailing: List[str] = []
    seen_pos = False
    for pos, sentences in chunks:
        if pos in buckets:
            seen_pos = True
            buckets[pos].extend(sentences)
        elif not seen_pos:
            preamble.extend(sentences)
        else:
            trailing.extend(sentences)
    ordered: List[str] = []
    for pos in _QUAD_POS_ORDER:
        ordered.extend(buckets[pos])
    return "".join(preamble + ordered + trailing).strip()


def seal_cell_edit_instruction(text: Optional[str], *, quad_positions: bool = False) -> Optional[str]:
    """Pin the rest of the quad to the current image.

    A four-grid edit names cells as 左上格、左下格、右上格、右下格, in that order.
    A single cropped frame keeps the degree names the checker wrote.
    """
    raw = _strip_corner_labels(text)
    if not raw:
        return None
    if quad_positions:
        raw = order_quad_edit_clauses(raw)
        if not raw:
            return None
        ordered = [pos for pos in _QUAD_POS_ORDER if pos in _positions_in(raw)]
        if not raw.endswith("。"):
            raw += "。"
        if len(ordered) > 1:
            named = "、".join(f"{pos}格" for pos in ordered)
            raw += (
                f"只改{named}里点名的这几处。"
                "其余格子、格线、没有点名的主体、光色和构图都保持原图不动。"
                "不要重画整张四宫。"
            )
            return raw
        if "只改这一格里点名的这一处" not in raw:
            raw += _CELL_EDIT_LOCK
        return raw
    angles: List[str] = []
    for match in _EDIT_CELL.finditer(raw):
        angle = match.group(1)
        if angle not in angles:
            angles.append(angle)
    if "保持原图不动" in raw and "不要重画整张四宫" in raw:
        return raw
    if not raw.endswith("。"):
        raw += "。"
    if len(angles) > 1:
        named = "、".join(f"{angle}度格" for angle in angles)
        raw += f"只改{named}里点名的这几处。其余格子、格线、没有点名的主体、光色和构图都保持原图不动。不要重画整张四宫。"
        return raw
    if "只改这一格里点名的这一处" not in raw:
        raw += _CELL_EDIT_LOCK
    return raw


_HOW_MARK = (
    "长边",
    "短边",
    "宽的一面",
    "窄的一面",
    "只见",
    "正对",
    "屏面",
    "朝上",
    "全关",
    "全开",
    "半开",
    "不画这具",
    "一头近一头远",
)
_VAGUE_FACING = (
    "第一张是要改的原图",
    "第二张是同一处的白模",
    "第二张是这一处的白模",
    "主体朝向按白模",
    "长短边等朝向与白模不一致",
    "长边朝哪",
    "都跟对应格",
    "都跟这一格",
    "白模的白底",
    "按白模对应格",
    "按白模这一格",
    "按白模里",
    "每一具的朝向",
    "左上望北",
    "颜色、材质、纹样、光线仍按原图",
)
_FACING_EDIT = re.compile(
    r"改(?:(?P<pos>左上|左下|右上|右下)格|(?P<angle>0|90|180|270)度格)的(?P<subject>[^。]{1,40})。"
)


def drop_vague_facing_sentences(text: Optional[str]) -> str:
    """Drop the generic white-model paragraph. It never says which subject changes how."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    kept: List[str] = []
    for part in re.split(r"(?<=。)", raw):
        sentence = part.strip()
        if not sentence:
            continue
        if sentence[-1] not in "。！？":
            sentence += "。"
        vague = any(mark in sentence for mark in _VAGUE_FACING)
        named = _FACING_EDIT.search(sentence)
        has_how = any(mark in sentence for mark in _HOW_MARK)
        if vague and named and has_how:
            kept.append(sentence)
            continue
        if vague and named:
            kept.append(named.group(0))
            continue
        if vague:
            continue
        kept.append(sentence)
    return "".join(kept).strip()


def specify_facing_edits(text: Optional[str], script: str) -> str:
    """After each named cell and subject, write that white-model cell's facing."""
    raw = str(text or "")
    if not raw or not str(script or "").strip():
        return raw
    matches = list(_FACING_EDIT.finditer(raw))
    if not matches:
        return raw
    pieces: List[str] = []
    cursor = 0
    for index, match in enumerate(matches):
        pieces.append(raw[cursor:match.end()])
        next_start = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
        gap = raw[match.end():next_start]
        if not any(mark in gap for mark in _HOW_MARK):
            pos = match.group("pos") or _ANGLE_POS.get(match.group("angle") or "", "")
            how = facing_how(script, pos, match.group("subject") or "")
            if how:
                pieces.append(how)
        pieces.append(gap)
        cursor = next_start
    return "".join(pieces).strip()


def _layout_script(*entities: Any) -> str:
    for entity in entities:
        if entity is None:
            continue
        script = str(attrs_of(entity).get("layout_script") or "").strip()
        if script:
            return script
    return ""


def _prepare_facing_edit(text: Optional[str], script: str) -> Optional[str]:
    cleaned = drop_vague_facing_sentences(_strip_corner_labels(text))
    return _blank_to_none(specify_facing_edits(cleaned, script))


_HIDDEN_WALL_BY_ANGLE = {0: "南壁", 90: "西壁", 180: "北壁", 270: "东壁"}
_OPENING_SECTION_RE = re.compile(
    r"【(定位|主体外形|六面一次|北壁|东壁|南壁|西壁|中区|光学说明|色彩说明|构图|四向拼图)】"
)
_FIELD_AT = re.compile(
    r"(?:^|\n|。|｜|\|)([ \t]*[-•·]?[ \t]*)((?:北壁|东壁|南壁|西壁|下|上|中))\s*="
)
_OPENING_GRID_RELATION = (
    "开篇与宫格的关系：宫格是开篇按本角度转出的画面。"
    "下=进宫格中部的地面，用痕迹和使用痕迹留在这块地面上。"
    "中=进宫格中部。中=点名的主体留在中部。"
    "中=里的舞台范围、舞台大小、动线用来核对这一具还在。"
    "上=进宫格上。"
    "三面可见的壁转到正面、左侧面、右侧面。"
    "0度望北，正面是北壁，左是西壁，右是东壁，镜头后是南壁。"
    "90度望东，正面是东壁，左是北壁，右是南壁，镜头后是西壁。"
    "180度望南，正面是南壁，左是东壁，右是西壁，镜头后是北壁。"
    "270度望西，正面是西壁，左是南壁，右是北壁，镜头后是东壁。"
    "对位例子：开篇写用痕迹=战备靴痕与推车轮迹，上=外露重型通风管道与电缆桥架顶棚，中=中置指挥台。"
    "宫格中部要有这块地面、战备靴痕、推车轮迹和中置指挥台，宫格上要有外露重型通风管道与电缆桥架顶棚。"
    "例子只说明键怎么对到格子，这一场以注入的开篇为准。\n"
    "注入的是开篇全文，并去掉镜头后面那一壁。"
    "用户消息写明这一壁的名字。本次一致性检查该壁不可见，不用检查，也不要求图片里出现这一壁。"
    "开篇其余句子仍可能点到这一壁的名字，仍不用检查这一壁。"
    "中=、下=、用痕迹、上=和另外三壁都要核对。\n"
)
_LIGHT_RULES = (
    "光源与光线：主光、辅光、点缀是哪一具，画内还是镜头后，光线从哪一侧来，射向哪一侧，影子投向哪一侧，按四宫技能换算。这里不另写旋轴。\n"
    "镜头后的光学段以光源不可见起句。无日且出光口是天空：写从天空漫射下来。世界射向是下时影子向下。\n"
    "光源是哪一具、画内还是镜头后、光线从、射向、影子投向，不算细差。\n"
    "图片的光和这一格光学段相反，或和开篇旋出的结果相反，就是光线不一致。"
    "summary 点明哪一格的光源或光线错了，改图指令就改这一处的光。"
    "镜头后的改图句不点光源名字。不写米，不写东南西北。"
    "没点名的格子，光色仍保持原图不动。\n"
)


def hidden_wall_for_angle(angle: Optional[int]) -> str:
    """The wall behind the camera. 0 looks north, so the south wall is hidden."""
    try:
        value = int(angle)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return ""
    return _HIDDEN_WALL_BY_ANGLE.get(value, "")


def hidden_wall_notice(angle: Optional[int]) -> str:
    wall = hidden_wall_for_angle(angle)
    if wall:
        return f"本次一致性检查，{wall}在镜头后面，不可见，不用检查。"
    return "未能识别角度，开篇四壁都保留。"


def _drop_bracket_section(text: str, name: str) -> str:
    body = str(text or "")
    marks = list(_OPENING_SECTION_RE.finditer(body))
    for index, match in enumerate(marks):
        if match.group(1) != name:
            continue
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        return body[:match.start()] + body[end:]
    return body


def _drop_named_field(text: str, key: str) -> str:
    """Drop one opening field such as 南壁=, including a piped or sentence-joined value."""
    matches = list(_FIELD_AT.finditer(text))
    if not any(match.group(2) == key for match in matches):
        return text
    pieces: List[str] = []
    cursor = 0
    for index, match in enumerate(matches):
        if match.group(2) != key:
            continue
        has_next = index + 1 < len(matches)
        cut = match.start() if has_next else match.start(2)
        next_at = matches[index + 1].start() if has_next else len(text)
        pieces.append(text[cursor:cut])
        cursor = next_at
    pieces.append(text[cursor:])
    return "".join(pieces)


def opening_without_hidden_wall(opening: str, angle: Optional[int]) -> str:
    """Full opening, with the wall behind this camera removed when it can be found."""
    wall = hidden_wall_for_angle(angle)
    body = str(opening or "").strip()
    if not wall or not body:
        return body
    body = _drop_named_field(_drop_bracket_section(body, wall), wall)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def replace_grid_cell(main_prompt: str, angle: int, revised_cell: str) -> str:
    """Swap one four-grid cell and leave the opening and the other three cells."""
    extracted = extract_grid_cell_prompt(main_prompt, int(angle))
    old = str(extracted.get("cell_prompt") or "").strip()
    if not old:
        raise ConsistencyApplyError("主环境提示词里没有这一格。")
    new = str(revised_cell or "").strip()
    if not new:
        raise ConsistencyApplyError("没有返回改写后的宫格。")
    new = _canonicalize_cell_title(int(angle), _normalize_grid_titles(new))
    title = old.splitlines()[0].strip()
    first = new.splitlines()[0].strip() if new else ""
    canon = _CANON_CELL_PREFIX.get(int(angle), "")
    if title not in new:
        if first.startswith("[") and not (canon and first.startswith(canon)):
            raise ConsistencyApplyError("改写的宫格标题和这一格对不上。")
        if not first.startswith("["):
            new = f"{title}\n{new}".strip()
    if old not in str(main_prompt or ""):
        raise ConsistencyApplyError("主环境提示词里对不上这一格原文。")
    updated = str(main_prompt or "").replace(old, new, 1)
    for marker in ("[0度格-左上", "[90度格-右上", "[180度格-左下", "[270度格-右下"):
        if marker in str(main_prompt or "") and marker not in updated:
            raise ConsistencyApplyError("改写结果丢掉了其他宫格。")
    return updated


def _plan_cell_consistency_writes(
    entity: Any,
    main_entity: Optional[Any],
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """First-cut check: rewrite this grid cell and the single reference image together."""
    summary = str(payload.get("summary") or "").strip()
    image_edit_instruction = _prepare_facing_edit(
        payload.get("image_edit_instruction"),
        _layout_script(main_entity, entity),
    )
    revised_cell = _blank_to_none(payload.get("revised_cell"))
    revised_prompt = _blank_to_none(payload.get("revised_prompt"))
    angle = derived_view_angle(entity)
    main_prompt = str(getattr(main_entity, "generation_prompt_cn", "") or "") if main_entity is not None else ""
    current_cell = ""
    if angle is not None and main_prompt:
        current_cell = str(extract_grid_cell_prompt(main_prompt, angle).get("cell_prompt") or "").strip()
    writes: List[Dict[str, Any]] = []
    targets: List[str] = []
    entity_id = int(getattr(entity, "id", 0) or 0)
    main_id = int(getattr(main_entity, "id", 0) or 0) if main_entity is not None else 0
    stored_prompt = str(getattr(entity, "generation_prompt_cn", "") or "").strip()
    grid_changed = False
    audit_blocked = False
    if revised_cell and not payload.get("consistent"):
        if not current_cell:
            revised_cell = None
        elif main_entity is None or main_id <= 0 or angle is None:
            raise ConsistencyApplyError("找不到这一格所属的主环境，无法改正宫格。")
        else:
            try:
                grafted = replace_grid_cell(main_prompt, angle, revised_cell)
            except ConsistencyApplyError:
                if not image_edit_instruction:
                    raise
                revised_cell = None
                grafted = ""
            if revised_cell:
                piece_issues = audit_piece_count_reconciliation(grafted)
                street_issues = audit_street_end_phrases(grafted)
                wall_issues = audit_wall_corner_span(grafted)
                front_issues = audit_front_double(grafted)
                issues = piece_issues + street_issues + wall_issues + front_issues
            else:
                issues = []
            if issues:
                prefix = PIECE_COUNT_PREFIX if piece_issues else "宫格改写未通过"
                summary = audit_blocked_summary(
                    summary, issues, prefix, edit_image=bool(image_edit_instruction)
                )
                revised_cell = None
                audit_blocked = True
            elif grafted.strip() != main_prompt.strip():
                writes.append({
                    "entity_id": main_id,
                    "field": "generation_prompt_cn",
                    "value": grafted,
                    "kind": "main",
                })
                targets.append("宫格")
                grid_changed = True
                current_cell = str(extract_grid_cell_prompt(grafted, angle).get("cell_prompt") or "").strip()
    prompt_blank = not stored_prompt or is_pending_derived_prompt(stored_prompt) or is_stub_prompt(stored_prompt)
    prompt_to_store = revised_prompt or (current_cell if grid_changed or prompt_blank else "")
    if prompt_to_store and prompt_to_store.strip() != stored_prompt and entity_id > 0:
        writes.append({
            "entity_id": entity_id,
            "field": "generation_prompt_cn",
            "value": prompt_to_store.strip(),
            "kind": "cell",
        })
        writes.append({
            "entity_id": entity_id,
            "field": LAST_SUBMITTED_PROMPT_ATTR,
            "value": prompt_to_store.strip(),
            "kind": "cell",
        })
        targets.append("衍生环境提示词")
    both_clear = not grid_changed and not image_edit_instruction and not audit_blocked
    if both_clear and not writes:
        return {
            "consistent": True,
            "kind": "cell",
            "summary": summary or "这一格和参考图都与开篇可见壁一致。",
            "writes": [],
            "updated_targets": [],
            "image_edit_instruction": None,
        }
    return {
        "consistent": both_clear,
        "kind": "cell",
        "summary": summary or "已按开篇可见壁改正宫格或参考图。",
        "writes": writes,
        "updated_targets": targets,
        "image_edit_instruction": image_edit_instruction,
    }


def _plan_derived_main_consistency_writes(entity: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Derived main: keep the source main, and only revise this four-grid's own prompt or image."""
    summary = str(payload.get("summary") or "").strip()
    image_edit_instruction = _prepare_facing_edit(
        payload.get("image_edit_instruction"),
        _layout_script(entity),
    )
    if image_edit_instruction:
        image_edit_instruction = order_quad_edit_clauses(image_edit_instruction) or None
    if image_edit_instruction and "四格一起改" not in image_edit_instruction:
        image_edit_instruction = (
            f"{image_edit_instruction.rstrip('。')}。"
            "同一主体的相关内容在四格里一起改，不要只改一格。"
        )
    revised = _blank_to_none(payload.get("revised_prompt"))
    stored = str(getattr(entity, "generation_prompt_cn", "") or "").strip()
    writes: List[Dict[str, Any]] = []
    targets: List[str] = []
    entity_id = int(getattr(entity, "id", 0) or 0)
    if payload.get("consistent") and not image_edit_instruction:
        return {
            "consistent": True,
            "kind": "derived_main",
            "summary": summary or "衍生主环境的四格与被依赖主环境和状态Delta一致。",
            "writes": [],
            "updated_targets": [],
            "image_edit_instruction": None,
        }
    if not payload.get("consistent") and not revised and not image_edit_instruction:
        raise ConsistencyApplyError("衍生主环境和被依赖主环境不一致，但没有返回改图指令或改写后的提示词。")
    if revised and revised.strip() != stored and entity_id > 0:
        writes.append({
            "entity_id": entity_id,
            "field": "generation_prompt_cn",
            "value": revised.strip(),
            "kind": "derived_main",
        })
        writes.append({
            "entity_id": entity_id,
            "field": LAST_SUBMITTED_PROMPT_ATTR,
            "value": revised.strip(),
            "kind": "derived_main",
        })
        targets.append("衍生主环境提示词")
    return {
        "consistent": False,
        "kind": "derived_main",
        "summary": summary or "已按被依赖主环境和状态Delta核对衍生主环境。",
        "writes": writes,
        "updated_targets": targets,
        "image_edit_instruction": image_edit_instruction,
    }


def _returned_quad_text(kind: str, revised: Optional[str], revised_main: Optional[str]) -> str:
    """The four-grid this check would write. A derived prompt is not that grid."""
    if kind not in {"main", "crop"}:
        return ""
    primary = revised_main if kind == "crop" else revised
    secondary = revised if kind == "crop" else revised_main
    primary = str(primary or "").strip()
    if primary:
        return primary
    secondary = str(secondary or "").strip()
    normalized = _normalize_grid_titles(secondary)
    if _indexed_cells(normalized) or "件数核销" in normalized or "件数=" in normalized:
        return secondary
    return ""


def _quad_text_to_audit(source: str, incoming: str, summary: str) -> str:
    """Audit the quad this return leaves, not the previous stored copy.

    Unchanged cells omitted from the return are copied back first. A return
    that cannot be grafted is audited as itself, so a passing latest grid is
    not replaced by the previous failure. With no returned grid, the stored
    prompt is the text under check.
    """
    stored = str(source or "")
    revised = str(incoming or "").strip()
    if not revised:
        return stored
    try:
        if QUAD_MARK in stored:
            if opening_error_claimed(summary):
                return accept_revised_main_prompt(stored, revised)
            return graft_quad_onto_opening(stored, revised)
        if _indexed_cells(stored) or _indexed_cells(_normalize_grid_titles(revised)):
            return complete_revised_quad(
                stored,
                revised,
                keep_revised_opening=opening_error_claimed(summary),
            )
    except ConsistencyApplyError:
        pass
    return _normalize_grid_titles(revised)


def plan_consistency_writes(
    entity: Any,
    main_entity: Optional[Any],
    checked_prompt: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    """Decide which stored prompts to replace. Does not touch the database.

    The main-environment opening is kept verbatim unless the summary starts
    with 开篇有误, meaning the opening contradicts itself. A main or crop
    check then keeps that corrected opening together with the grids. Otherwise
    it replaces only the four grid cells. A derived or regen check replaces
    that derived asset's prompt and does not write the main environment.
    """
    kind = classify_checked_prompt(entity, checked_prompt)
    payload = _text_only_when_image_unreadable(payload)
    if consistency_verdict(payload) == "无法核对":
        return _stopped_check_plan(kind, payload)
    if kind == "cell":
        return _plan_cell_consistency_writes(entity, main_entity, payload)
    if kind == "derived_main":
        return _plan_derived_main_consistency_writes(entity, payload)
    summary = str(payload.get("summary") or "").strip()
    image_edit_instruction = seal_cell_edit_instruction(
        _prepare_facing_edit(
            payload.get("image_edit_instruction"),
            _layout_script(entity, main_entity),
        ),
        quad_positions=(kind == "main"),
    )
    main_prompt = str(getattr(main_entity, "generation_prompt_cn", "") or "") if main_entity is not None else ""
    source_quad = main_prompt or checked_prompt
    revised = _blank_to_none(payload.get("revised_prompt"))
    revised_main = _blank_to_none(payload.get("revised_main_prompt"))
    piece_issues: List[str] = []
    street_issues: List[str] = []
    wall_issues: List[str] = []
    front_issues: List[str] = []
    if kind in {"main", "crop"}:
        audit_target = _quad_text_to_audit(
            source_quad,
            _returned_quad_text(kind, revised, revised_main),
            summary,
        )
        piece_issues = audit_piece_count_reconciliation(audit_target)
        street_issues = audit_street_end_phrases(audit_target)
        wall_issues = audit_wall_corner_span(audit_target)
        front_issues = audit_front_double(audit_target)
    if piece_issues or street_issues or wall_issues or front_issues:
        if piece_issues:
            prefix = PIECE_COUNT_PREFIX
        elif street_issues:
            prefix = "长街两端未通过"
        elif wall_issues:
            prefix = "城墙衔接未通过"
        else:
            prefix = "正面两倍未通过"
        return {
            "consistent": False,
            "kind": kind,
            "summary": audit_blocked_summary(
                summary,
                piece_issues + street_issues + wall_issues + front_issues,
                prefix,
                edit_image=bool(image_edit_instruction),
            ),
            "writes": [],
            "updated_targets": [],
            "image_edit_instruction": image_edit_instruction,
        }
    if payload.get("consistent"):
        return {
            "consistent": True,
            "kind": kind,
            "summary": summary or "宫格和衍生环境与主环境开篇一致。",
            "writes": [],
            "updated_targets": [],
            "image_edit_instruction": image_edit_instruction,
        }

    writes: List[Dict[str, Any]] = []
    targets: List[str] = []
    prompt_skipped = False
    entity_id = int(getattr(entity, "id", 0) or 0)
    main_id = int(getattr(main_entity, "id", 0) or 0) if main_entity is not None else 0

    def _skip_prompt_write() -> None:
        nonlocal prompt_skipped
        prompt_skipped = True

    def _add_grids(source_prompt: str, revised_text: str, remember_submitted: bool) -> None:
        if main_entity is None or main_id <= 0:
            raise ConsistencyApplyError("找不到所属主环境，无法按开篇改正宫格。")
        try:
            if opening_error_claimed(summary):
                grafted = accept_revised_main_prompt(source_prompt, revised_text)
            else:
                grafted = graft_quad_onto_opening(source_prompt, revised_text)
        except ConsistencyApplyError:
            if image_edit_instruction:
                _skip_prompt_write()
                return
            raise
        if grafted.strip() == source_prompt.strip():
            return
        writes.append({
            "entity_id": main_id,
            "field": "generation_prompt_cn",
            "value": grafted,
            "kind": "main",
        })
        if remember_submitted:
            writes.append({
                "entity_id": main_id,
                "field": LAST_SUBMITTED_PROMPT_ATTR,
                "value": grafted,
                "kind": "main",
            })
        if "四向拼图" not in targets:
            targets.append("四向拼图")

    if kind == "main":
        if not revised:
            if image_edit_instruction:
                _skip_prompt_write()
            else:
                raise ConsistencyApplyError("宫格和开篇不一致，但没有返回改写后的四向拼图。")
        else:
            _add_grids(main_prompt or checked_prompt, revised, True)
    elif kind == "crop":
        if not revised_main:
            if image_edit_instruction:
                _skip_prompt_write()
            else:
                raise ConsistencyApplyError("切割图对应的宫格和开篇不一致，但没有返回改写后的四向拼图。")
        else:
            _add_grids(main_prompt, revised_main, False)
    else:
        field_name = "grid_regen_prompt" if kind == "regen" else "generation_prompt_cn"
        label = "重生修正提示词" if kind == "regen" else "衍生环境提示词"
        if not revised or revised.strip() == str(checked_prompt or "").strip():
            if image_edit_instruction:
                _skip_prompt_write()
            else:
                raise ConsistencyApplyError("衍生环境和开篇不一致，但没有返回改写后的衍生提示词。")
        elif field_name == "generation_prompt_cn" and is_stub_prompt(getattr(entity, "generation_prompt_cn", "")):
            if image_edit_instruction:
                _skip_prompt_write()
            else:
                raise ConsistencyApplyError("切割提示词不能改成场景描写。")
        else:
            writes.append({
                "entity_id": entity_id,
                "field": field_name,
                "value": revised,
                "kind": kind,
            })
            writes.append({
                "entity_id": entity_id,
                "field": LAST_SUBMITTED_PROMPT_ATTR,
                "value": revised,
                "kind": kind,
            })
            targets.append(label)

    if prompt_skipped and image_edit_instruction and not writes:
        return {
            "consistent": False,
            "kind": kind,
            "summary": summary or "提示词未改，已返回改图指令。",
            "writes": [],
            "updated_targets": [],
            "image_edit_instruction": image_edit_instruction,
        }
    if not writes:
        return {
            "consistent": True,
            "kind": kind,
            "summary": summary or "宫格已与主环境开篇一致。",
            "writes": [],
            "updated_targets": [],
            "image_edit_instruction": image_edit_instruction,
        }
    return {
        "consistent": False,
        "kind": kind,
        "summary": summary or "已按主环境开篇更新宫格或衍生提示词。",
        "writes": writes,
        "updated_targets": targets,
        "image_edit_instruction": image_edit_instruction,
    }


def apply_consistency_writes(entities_by_id: Dict[int, Any], writes: List[Dict[str, Any]]) -> List[int]:
    from sqlalchemy.orm.attributes import flag_modified

    touched: List[int] = []
    for write in writes:
        entity_id = int(write["entity_id"])
        entity = entities_by_id[entity_id]
        field = str(write["field"])
        value = str(write["value"])
        if field == "generation_prompt_cn":
            entity.generation_prompt_cn = value
        else:
            attrs = attrs_of(entity)
            attrs[field] = value
            if field == LAST_SUBMITTED_PROMPT_ATTR and write.get("kind"):
                attrs[LAST_SUBMITTED_KIND_ATTR] = write["kind"]
            entity.custom_attributes = attrs
            flag_modified(entity, "custom_attributes")
        if entity_id not in touched:
            touched.append(entity_id)
    return touched


def main_environment_opening_text(entity: Any) -> str:
    """The world-lock opening, even when the Chinese prompt only kept the four cells."""
    if entity is None:
        return ""
    attrs = attrs_of(entity)
    return environment_opening_to_keep(
        str(getattr(entity, "generation_prompt_cn", "") or ""),
        str(attrs.get(MAIN_ENVIRONMENT_OPENING_ATTR) or ""),
        str(getattr(entity, "description", "") or ""),
    )


def entity_consistency_payload(entity: Any) -> Dict[str, Any]:
    return {
        "id": int(getattr(entity, "id", 0) or 0),
        "generation_prompt_cn": str(getattr(entity, "generation_prompt_cn", "") or ""),
        "description": str(getattr(entity, "description", "") or ""),
        "custom_attributes": attrs_of(entity),
    }


def remote_vision_image_link(url: str) -> str:
    """Public http(s) address a vision model can fetch itself.

    Consistency checks pass this link instead of a base64 data URL. Inlining the
    image makes the request body large enough to hit the stream write timeout.
    """
    raw = str(url or "").strip()
    if not raw or raw.lower().startswith("data:"):
        return ""
    if not raw.startswith(("http://", "https://")):
        return ""
    host = (urlparse(raw).hostname or "").strip().lower()
    if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        return ""
    return raw


_WHITE_MODEL_CELL = {0: "左上", 90: "右上", 180: "左下", 270: "右下"}


def layout_image_url(entity: Any) -> str:
    if entity is None:
        return ""
    return str(attrs_of(entity).get("layout_image_url") or "").strip()


_WHITE_MODEL_EDIT_SHAPE = (
    "朝向不符时，image_edit_instruction 每一处单独成句，写清三样：哪一格、哪一具、这一格改成什么样。\n"
    "句式：改{格}的{主体名}。后面写白模这一格里这一具看得见的朝向。"
    "长边朝画面左、画面右、靠近镜头或远离镜头里的哪一向，短边朝哪一向，靠近镜头的是宽的一面还是窄的一面。"
    "门再写这一格是正对还是只见向里的厚，开着还是关着。\n"
    "只写白模这一格里这一具实际看见的那一面。"
    "不写「每一具」，不写「都跟对应格」，不写「与白模保持一致」，不写「按白模对应格」。"
    "不把「第一张是要改的原图」和「第二张是同一处的白模四宫」抄进改图指令。\n"
    "只写「改某一格的某一具。」就结束，不能停在主体名。后面必须有这一格这一具的长边、短边、宽面或窄面。\n"
    "白模的白底、黑线和没有明暗的表面不画进成图。颜色、材质、纹样、光线仍按原图。"
    "这句可以写在改图指令最后，不能代替朝向句。\n"
)


def white_model_facing_clause(scope: str, position: str = "") -> str:
    """Facing rules used only when a white-model image is attached."""
    if str(scope or "").strip() == "sheet":
        cell = f"{position}格" if str(position or "").strip() in _WHITE_MODEL_CELL.values() else "这一格"
        return (
            "另附白模图。用户消息第一张是待查原图，第二张是这一处的白模四宫。左上望北，右上望东，左下望南，右下望西。\n"
            f"原图是已经裁出的{cell}。只拿白模里同一格的主体朝向和这一张原图对。"
            "不要因为原图没有另外三格就判少件。\n"
            "白模只锁主体朝向，含长短边。台、床、柜、门、沙发是长边朝哪、短边朝哪、"
            "宽面朝哪、窄面朝哪、哪一面朝外、侧面还是背面，门在哪一面墙上、开着还是关着，都照白模这一格。\n"
            "原图的长短边等朝向和这一格里这一具不一致，就是朝向不一致。\n"
            "颜色、材质、纹样、光线、光比不跟白模对。白模的白底、黑线和没有明暗的表面不是成图内容。\n"
            f"image_edit_instruction 只改这一张已经裁出的原图。句式从改{cell}的主体名写起。不要把另外三格画回来。\n"
            + _WHITE_MODEL_EDIT_SHAPE
            + "开篇和宫格的文字仍按原有规则，不按白模改开篇。\n"
        )
    return (
        "另附白模图。用户消息第一张是待查原图，第二张是同一处的白模四宫。左上望北，右上望东，左下望南，右下望西。\n"
        "白模只锁主体朝向，含长短边。原图每一格跟白模同一格对。\n"
        "原图仍是四宫：左上望北，右上望东，左下望南，右下望西。\n"
        "台、床、柜、门、沙发在白模这一格里是长边朝哪、短边朝哪、宽面朝哪、窄面朝哪、哪一面朝外、侧面还是背面，"
        "门在哪一面墙上、开着还是关着，都照这一格。\n"
        "原图某一格的长短边等朝向和白模同一格里这一具不一致，就是朝向不一致。\n"
        "颜色、材质、纹样、光线、光比不跟白模对。白模的白底、黑线和没有明暗的表面不是成图内容。\n"
        + _WHITE_MODEL_EDIT_SHAPE
        + "开篇和宫格的文字仍按原有规则，不按白模改开篇。\n"
    )


def consistency_white_model_owner(
    entity: Any,
    main_entity: Optional[Any],
    depended_entity: Optional[Any],
    kind: str,
) -> Any:
    """Main environment whose white model this check should render or reuse.

    Angle cells are not owners. A derived main is, and falls back to the
    environment it was cut from when that derived main has no opening.
    """
    if kind == "main":
        ordered = [entity]
    elif kind == "derived_main":
        ordered = [entity, depended_entity]
    else:
        ordered = [main_entity, depended_entity, entity]
    for row in ordered:
        if row is None or is_derived_environment_entity(row):
            continue
        if main_environment_opening_text(row):
            return row
    return None


def resolve_consistency_white_model(
    entity: Any,
    main_entity: Optional[Any],
    depended_entity: Optional[Any] = None,
    *,
    kind: str,
    checked_image_url: str = "",
    requested_url: str = "",
    requested_scope: str = "",
    requested_position: str = "",
) -> Dict[str, str]:
    """Pick the white-model sheet, if one is already stored on this environment."""
    url = (
        str(requested_url or "").strip()
        or layout_image_url(entity)
        or layout_image_url(main_entity)
        or layout_image_url(depended_entity)
    )
    checked = str(checked_image_url or "").strip()
    if url and checked and url == checked:
        url = ""
    scope = str(requested_scope or "").strip()
    if scope not in {"quad", "sheet"}:
        scope = "quad" if kind in {"main", "derived_main"} else "sheet"
    position = str(requested_position or "").strip()
    if position not in _WHITE_MODEL_CELL.values():
        position = _WHITE_MODEL_CELL.get(derived_view_angle(entity) or -1, "")
    if not url:
        return {"url": "", "scope": "", "position": ""}
    return {"url": url, "scope": scope, "position": position if scope == "sheet" else ""}


def consistency_facing_lock(*entities: Any) -> str:
    """White-model facing written out, so the picture check is not only a second image."""
    script = _layout_script(*entities)
    if not script:
        return ""
    name = ""
    for entity in entities:
        if entity is None:
            continue
        name = str(getattr(entity, "name", "") or "").strip()
        if name:
            break
    return quad_facing_lock(name, script)


def _finish_consistency_messages(
    system_prompt: str,
    parts: List[str],
    image_url: str,
    *,
    white_model_url: str = "",
    white_model_scope: str = "",
    white_model_position: str = "",
    facing_lock: str = "",
) -> List[Dict[str, Any]]:
    checked = str(image_url or "").strip()
    white = str(white_model_url or "").strip()
    if white and white == checked:
        white = ""
    text_parts = list(parts)
    prompt = system_prompt
    marker = "只返回 JSON"
    gate = _IMAGE_VERDICT_RULE
    if white:
        gate = white_model_facing_clause(white_model_scope, white_model_position) + gate
        text_parts.append(
            "第二张图是白模。朝向含长短边按白模同一格核。"
            "主体个数、位置、光源、光线按开篇核，不按白模的白底和黑线核。"
        )
    lock = str(facing_lock or "").strip()
    if lock:
        text_parts.append(
            "朝向锁来自白模。已生成图每一格的朝向按这一锁核。对不上不得写完全匹配。\n"
            + lock
        )
    prompt = prompt.replace(marker, gate + marker, 1) if marker in prompt else prompt + gate
    content: List[Dict[str, Any]] = [
        {"type": "text", "text": "\n".join(text_parts)},
        {"type": "image_url", "image_url": {"url": checked}},
    ]
    if white:
        content.append({"type": "image_url", "image_url": {"url": white}})
    return [
        {"role": "system", "content": prompt},
        {"role": "user", "content": content},
    ]


def _build_derived_main_consistency_messages(
    *,
    image_url: str,
    entity: Any,
    main_entity: Optional[Any],
    note: str = "",
    white_model_url: str = "",
    white_model_scope: str = "",
    white_model_position: str = "",
) -> List[Dict[str, Any]]:
    attrs = attrs_of(entity)
    delta = str(attrs.get("state_delta") or "").strip()
    source_prompt = str(getattr(main_entity, "generation_prompt_cn", "") or "").strip() if main_entity is not None else ""
    source_name = str(getattr(main_entity, "name", "") or attrs.get("source_main_environment") or "").strip()
    own_prompt = str(getattr(entity, "generation_prompt_cn", "") or "").strip()
    system_prompt = (
        "你是衍生主环境一致性校对。这张图是基于被依赖主环境生成的一块新主环境，仍然是四格拼图。\n"
        "四壁都核对。北壁、东壁、南壁、西壁各自在它转到正面、左侧面或右侧面的那一格里检查。\n"
        "一致的要点：四格是被依赖主环境物理世界四向的视角合理转换，主体匹配，朝向按望向合理转换，重点核对中部，并核对光源与光线。"
        "图片必须与被依赖主环境、对应宫格和 Delta 一致。Delta 没写到的，宫格与被依赖主环境不一致时，以被依赖主环境为准，改这一份四格或改图，不改被依赖主环境。\n"
        "下面的光源与光线，开篇指被依赖主环境提示词里的【光学说明】；没有这一节时，用它四格里已经写成的光学段。"
        "Delta 没写光，光源和光线保持被依赖主环境。Delta 写了破洞进光、灯灭或天光灌入，只改点到的那一处。"
        "光线按每一格自己的望向写，画面来向可以不同，旋回之后必须相同。已经转对的格子不改来向。\n"
        + _LIGHT_RULES
        +
        "注入只有两部分：被依赖主环境的完整提示词，以及这份衍生Delta。用这两部分一起核对。\n"
        "四格必须对同一主体的相关内容一起改。某一格改了、另一格同一主体还是原样，就不一致。\n"
        "未写入 Delta 的实体保持被依赖主环境的样子。不要把 Delta 写回被依赖主环境。revised_main_prompt 必须为 null。\n"
        "Delta 写明是一个洞时，只改这一处，不要画成整间崩塌。写明整体崩碎时，点名的主体一起碎，不要只留一条缝。\n"
        "图片要改就写 image_edit_instruction，同一主体在每一格里都改到它在该格出现的那一面。不要写成只改一格，不要写不要重画整张四宫。\n"
        "要改的宫格按左上格、左下格、右上格、右下格的顺序写。左上格是0度格，左下格是180度格，右上格是90度格，右下格是270度格。每一格单独成句。\n"
        "衍生主环境自己的提示词需要改 Delta 表述时，把改后的全文写进 revised_prompt。提示词不用改则为 null。\n"
        "四格都符合被依赖主环境和 Delta 时，consistent 为 true，revised_prompt 和 image_edit_instruction 都为 null。\n"
        + _CHECK_STATUS_RULE
        + "只返回 JSON 对象，第一个字符是 {，最后一个字符是 }。不要 Markdown，不要解释。\n"
        '{"status": "无法核对或完全匹配或需要修改", "consistent": true或false, "summary": "一两句中文", "revised_prompt": null或衍生主环境提示词, "revised_main_prompt": null, "image_edit_instruction": null或改图指令}'
    )
    parts = [
        f"检查对象=衍生主环境。主体={getattr(entity, 'name', '')}。被依赖主环境={source_name or '未知'}。",
        "被依赖主环境提示词：",
        source_prompt or "（没有找到被依赖主环境的提示词）",
        "衍生Delta：",
        delta or "（没有状态Delta）",
        "当前衍生主环境提示词：",
        own_prompt or "（空）",
    ]
    extra = str(note or "").strip()
    if extra:
        parts.append("用户补充，这次要特别处理：")
        parts.append(extra)
    return _finish_consistency_messages(
        system_prompt,
        parts,
        image_url,
        white_model_url=white_model_url,
        white_model_scope=white_model_scope or "quad",
        white_model_position=white_model_position,
        facing_lock=consistency_facing_lock(main_entity, entity),
    )


def _cell_wall_and_grid(source: Optional[Any], angle: Optional[int]) -> tuple:
    opening = main_environment_opening_text(source)
    main_prompt = str(getattr(source, "generation_prompt_cn", "") or "").strip() if source is not None else ""
    cell = ""
    if angle is not None and main_prompt:
        cell = str(extract_grid_cell_prompt(main_prompt, angle).get("cell_prompt") or "").strip()
    return opening_without_hidden_wall(opening, angle), cell


def _build_cell_consistency_messages(
    *,
    image_url: str,
    entity: Any,
    main_entity: Optional[Any],
    note: str = "",
    depended_entity: Optional[Any] = None,
    white_model_url: str = "",
    white_model_scope: str = "",
    white_model_position: str = "",
) -> List[Dict[str, Any]]:
    angle = derived_view_angle(entity)
    from_derived_main = is_derived_main_environment_entity(main_entity)
    if from_derived_main:
        face_source = main_entity if main_environment_opening_text(main_entity).strip() else depended_entity
        faces = _cell_wall_and_grid(face_source, angle)[0]
        cell = _cell_wall_and_grid(main_entity, angle)[1]
    else:
        faces, cell = _cell_wall_and_grid(main_entity, angle)
    stored = str(getattr(entity, "generation_prompt_cn", "") or "").strip()
    if is_pending_derived_prompt(stored):
        stored = ""
    delta = ""
    if from_derived_main:
        delta = str(attrs_of(main_entity).get("state_delta") or attrs_of(entity).get("state_delta") or "").strip()
    if from_derived_main:
        system_prompt = (
            "你是衍生主环境名下这一角的一致性校对。这次只核对本角度的一张已经裁出的单格参考图。\n"
            "这一格必须是开篇物理世界四向转到本角度后的合理视角转换，主体匹配，朝向按望向合理转换，重点核对中部。"
            "图片必须同时符合开篇里本次要检查的内容、这一格正文和 Delta。Delta 没写到的，判断以开篇为准：正文不符只写进 summary，不改这一格；图片按开篇和 Delta 改。\n"
            + _OPENING_GRID_RELATION
            + "注入三部分：去掉镜头后那一壁的开篇，衍生主环境四宫里这一格的正文，以及衍生Delta。"
            "这一格正文取自衍生主环境，不取被依赖的原来主环境。\n"
            "做两件核对，两件都要有结论：\n"
            "1. 这一格正文与开篇里本次要检查的内容，在个数、朝向、位置、光源和光线上是否一致。镜头后那一壁不用对。Delta 不改这一格正文。不符就在 summary 里写明。revised_cell 必须为 null。\n"
            "2. 参考图是否同时符合这一格正文、这些开篇内容，以及 Delta，含光源和光线。镜头后那一壁不用对。Delta 写到的变化必须出现在这一张图上。Delta 没写的保持这一格原样。不符就写改这一张图的指令。\n"
            "出光口落在用户消息点名的镜头后那一壁，这一格写成光源不可见。不因为开篇拿掉了这一壁，就改成没有光。\n"
            + _LIGHT_RULES
            +
            "不要把 Delta 写回被依赖主环境，也不要改另外三格。revised_main_prompt 必须为 null。\n"
            "revised_prompt 是写进这个衍生环境、之后用来生图的提示词。只保留这一格正文里仍然成立的句子，并写上 Delta 在这一格的可见变化。不要写切割。\n"
            "image_edit_instruction 只改这一张单格图。不写米，不写东南西北，不写另外三格，不写不要重画整张四宫。\n"
            "两件都相符时 consistent 为 true，revised_prompt 和 image_edit_instruction 都为 null，revised_cell 仍为 null。\n"
            + _CHECK_STATUS_RULE
            + "只返回 JSON 对象，第一个字符是 {，最后一个字符是 }。不要 Markdown，不要解释。\n"
            '{"status": "无法核对或完全匹配或需要修改", "consistent": true或false, "summary": "一两句中文", "revised_cell": null, "revised_prompt": null或衍生环境提示词, "revised_main_prompt": null, "image_edit_instruction": null或改图指令}'
        )
    else:
        system_prompt = (
            "你是衍生环境一致性校对。这次只核对本角度的一张已经裁出的单格参考图。\n"
            "这一格必须是开篇物理世界四向转到本角度后的合理视角转换，主体匹配，朝向按望向合理转换，重点核对中部。"
            "图片必须与开篇里本次要检查的内容以及这一格正文一致。开篇与宫格不一致时，以开篇为准，改这一格，不改开篇。\n"
            + _OPENING_GRID_RELATION
            + "注入两部分：去掉镜头后那一壁的开篇，以及这一格的四宫格正文。\n"
            "做两件核对，两件都要有结论：\n"
            "1. 四宫格这一格的正文，与开篇里本次要检查的内容在个数、朝向、位置、光源和光线上是否一致。镜头后那一壁不用对。不符就改这一格正文。\n"
            "2. 参考图是否同时符合这一格正文和这些开篇内容，含光源和光线。镜头后那一壁不用对。不符就写改这一张图的指令。\n"
            "出光口落在用户消息点名的镜头后那一壁，这一格写成光源不可见。不因为开篇拿掉了这一壁，就改成没有光。\n"
            + _LIGHT_RULES
            +
            "两件可以同时不符。宫格要改就给 revised_cell。图片要改就给 image_edit_instruction。两件都要改就两个都给。\n"
            "revised_prompt 是写进这个衍生环境、之后用来生图的提示词。"
            "宫格改了，就用改后的这一格；宫格没改而衍生提示词还空，就用当前这一格正文。"
            "不要写切割，不要写另外三格，不要写只切割。\n"
            "开篇不改。另外三格不改。revised_main_prompt 必须为 null。\n"
            "image_edit_instruction 只改这一张单格图。不写米，不写东南西北，不写另外三格，不写不要重画整张四宫。\n"
            "两件都相符时 consistent 为 true，revised_cell、revised_prompt、image_edit_instruction 都为 null。\n"
            + _CHECK_STATUS_RULE
            + "只返回 JSON 对象，第一个字符是 {，最后一个字符是 }。不要 Markdown，不要解释。\n"
            '{"status": "无法核对或完全匹配或需要修改", "consistent": true或false, "summary": "一两句中文", "revised_cell": null或这一格全文, "revised_prompt": null或衍生环境提示词, "revised_main_prompt": null, "image_edit_instruction": null或改图指令}'
        )
    parts = [
        f"检查对象=衍生环境单格。主体={getattr(entity, 'name', '')}。角度={angle if angle is not None else '未知'}。",
        hidden_wall_notice(angle),
        "开篇：" if not from_derived_main else "被依赖主环境开篇：",
        faces or "（主环境没有开篇）",
        f"对应宫格={angle if angle is not None else ''}度格：",
        cell or "（主环境提示词里没有这一格）",
    ]
    if from_derived_main:
        parts.append("衍生Delta：")
        parts.append(delta or "（没有状态Delta）")
    parts.extend([
        "当前衍生环境提示词：",
        stored or "（空。检查后用这一格正文填上，供之后生图使用。）",
    ])
    extra = str(note or "").strip()
    if extra:
        parts.append("用户补充，这次要特别处理：")
        parts.append(extra)
    return _finish_consistency_messages(
        system_prompt,
        parts,
        image_url,
        white_model_url=white_model_url,
        white_model_scope=white_model_scope or "sheet",
        white_model_position=white_model_position,
        facing_lock=consistency_facing_lock(main_entity, depended_entity, entity),
    )


def build_consistency_messages(
    *,
    image_url: str,
    entity: Any,
    main_entity: Optional[Any],
    checked_prompt: str,
    kind: str,
    note: str = "",
    depended_entity: Optional[Any] = None,
    white_model_url: str = "",
    white_model_scope: str = "",
    white_model_position: str = "",
) -> List[Dict[str, Any]]:
    if kind == "derived_main":
        return _build_derived_main_consistency_messages(
            image_url=image_url,
            entity=entity,
            main_entity=main_entity,
            note=note,
            white_model_url=white_model_url,
            white_model_scope=white_model_scope,
            white_model_position=white_model_position,
        )
    if kind == "cell":
        return _build_cell_consistency_messages(
            image_url=image_url,
            entity=entity,
            main_entity=main_entity,
            note=note,
            depended_entity=depended_entity,
            white_model_url=white_model_url,
            white_model_scope=white_model_scope,
            white_model_position=white_model_position,
        )
    system_prompt = (
        "你是环境资产一致性校对。主环境开篇在【四向拼图】之前，是权威。\n"
        "核对只问四格能不能由开篇已有的键换算出来。开篇没有的朝向、开闭、大小，不在四格里补。\n"
        "一致的要点：各宫格是开篇物理世界四向的视角合理转换，主体匹配，朝向按望向合理转换，重点核对中部，并核对光源与光线。"
        "图片必须与开篇以及对应宫格一致。开篇与宫格不一致时，以开篇为准，改宫格或衍生，不改开篇。\n"
        "按这个要点核对四个宫格正文，以及图片里同一格的主体个数、朝向、位置、光源、光线。中部主体优先。\n"
        "图片对格：左上是0度格望北，右上是90度格望东，左下是180度格望南，右下是270度格望西。"
        "衍生图、切割图、重生图只核对自己的那一个角度。\n"
        "个数：开篇点名并且这一格该看见的主体，正文写一次，图片里出现一次。"
        "多一件、少一件、同一个名字变成两个身体，都不一致。"
        "开篇写了镜后不入画的，这一格正文不点名，图片里也不出现。\n"
        "件数核销：正文写了件数核销或件数=时，每一格的正面、左侧面、右侧面、中部、上都要核对。两处都没有时，不因为缺核销判不一致，按一行一件核对看得见的主体。成稿可以是五行短句。没有画布坐标、纵深光层、镜后整包，不因此判不一致。"
        "件数=和点名=只数本面自己的主体。"
        "开在、贴在、凹进、悬挂在所点的墙计入本面。"
        "一端接到、顶接到、底接到、背靠、接到邻壁、和另一具一样远，点到的是另一面的主体，不计入本面，也不算图片里多一件。"
        "点名+划出等于开篇；中部再减去改入。算式对上还不够。"
        "划出大于 0 必须写划出名，逐个列出本面没有的主体，个数等于划出。"
        "只写划出数字、没有划出名，就是不一致。"
        "镜头脚停在原点主体靠近镜头那一侧外沿之外。两端都大于脚深的，这一格划出，划出名写它。"
        "一端仍在脚前的书桌、椅子、屏幕不整具划出。"
        "望北写在远离镜头、仍在脚前的公案和椅，望南必须写成靠近镜头并点名。"
        "四格中部点名除掉各格脚后划出的，是同一批。划出名没有这具却少了它，就不一致。"
        "中区原有的件禁止用改入配平。改入大于 0 时，某一壁必须同时划出。"
        "心点重合的地面和台上的台各自点名，台不铺满。\n"
        "街端、禁止一头近、正面两倍、城墙衔接、贴在正面墙前、朝向、位置：换算正文只在四宫技能。"
        "这里只核格子里的画面句能不能由开篇已有的键换算出来。不在这里再写第二套窄头、屏面或两倍。"
        "换算反了就是朝向或位置不一致。\n"
        "一致：每一格都是开篇物理世界四向转到这一望向后的合理画面，主体与开篇该看见的主体匹配，朝向按望向转对。"
        "中部主体的个数、朝向和位置优先对上。光源与光线按开篇旋出的结果对上。图片里的同一格也与开篇和这一格正文相同。\n"
        + _LIGHT_RULES
        + "正文已经是开篇的合理视角转换、只有图片画错时，提示词保持对齐开篇，revised_prompt 和 revised_main_prompt 都为 null。"
        "这时正文仍算一致，summary 写明哪一格的图片错在主体、朝向、中部位置、光源或光线，image_edit_instruction 仍要写出怎么改这张图，改到与开篇和对应宫格一致。"
        "summary 里点名的每一处画面错误都要写进 image_edit_instruction，不能摘要写两格、指令只改一格。"
        "正文还有错误时，不要写「四向正文与开篇一致」。\n"
        "不一致：宫格不是开篇四向的合理视角转换；同一件的宫格长边或朝向和开篇竖边旋出的画面轴相反；件数和开篇不同；"
        "中部主体没转到这一望向该在的画面侧；左右或远近和开篇心点、在桌侧旋出的结果相反；"
        "图片与开篇或对应宫格的主体、朝向不一致；光学段的光源或光线和开篇旋出的结果相反；"
        "图片里的亮口、来向或影子和这一格光学段相反；衍生正文和开篇不是同一处空间。\n"
        "修改：只改宫格或衍生里和开篇不符的句子，保留主体名字。不要新造第二套房间。\n"
        "开篇默认保持原句，东南西北、占地、竖边、心点和朝向保持原值。"
        "只有开篇内部互相矛盾时才改开篇：同一件写出两个相反的竖边；"
        "竖边是东西走向而两端写成北端和南端；主体编号表的件数和正文点名的件数不同；椅面朝向和在桌侧相反。"
        "图片或宫格和开篇不同，保持开篇，改宫格或衍生。"
        "开篇内部矛盾时，consistent 为 false，summary 以「开篇有误：」开头。"
        "主环境图把改过的宫格写进 revised_prompt；切割图写进 revised_main_prompt。"
        "开篇有误时，再把改正后的开篇写在格子前面。开篇里只改正互相矛盾的那几句。"
        "summary 不以「开篇有误：」开头时，不要重抄开篇，改过的开篇会被丢掉。\n"
        "四向拼图标题写成 [0度格-左上、[90度格-右上、[180度格-左下、[270度格-右下。"
        "没改的格子可以不写，程序从当前提示词补回。"
        "写成【0度格-左上】或［0度格·左上］也可以。"
        "漏写【四向拼图】四个字时，程序会补在第一格前面。"
        "开篇或四个宫格标题仍然写不全时，revised_prompt 与 revised_main_prompt 置 null。"
        "这时只要 image_edit_instruction 写清要改的格子即可。\n"
        "桌、案、床的走向句按四宫技能，不在改写里另写一套。"
        "放在它们面上的件只写在那一具面上。\n"
        "含「只切割」或「不要重切宫格」的提示词不要改成场景描写。这类图若宫格和开篇不符，"
        "只在 revised_main_prompt 里给出改过的宫格，没改的格子可以不写，revised_prompt 必须为 null。\n"
        "状态衍生上的临时变化，例如沙尘、天气、破损，留在衍生正文里，不要写回主环境。\n"
        "重生修正或衍生描写和开篇不符时，只改这份衍生提示词，revised_main_prompt 必须为 null。\n"
        "一致时 revised_prompt 和 revised_main_prompt 都必须为 null。\n"
        "改图指令和 summary 说的是同一批画面错误。summary 点了哪一格的哪一件，指令里就改那一格的那一件。"
        "两格都错就两格都写，不能只留最严重的一格。"
        "image_edit_instruction 只写给改图模型，不重写环境提示词，不写米，不写东南西北。"
        "桌、案、床、榻、沙发的改图句只抄四宫技能里这一望向已经规定的那一句。不写横在，不写不要把长边画成。"
        "单张角度图的句式：改{0|90|180|270}度格的{主体名}。后面必须写这一格这一具怎么改："
        "长边朝画面左、画面右、靠近镜头或远离镜头里的哪一向，短边朝哪一向，靠近镜头的是宽的一面还是窄的一面。"
        "门写这一格是正对还是只见向里的厚，开着还是关着。不能停在主体名。"
        "四宫格图要改的宫格按左上格、左下格、右上格、右下格这个顺序写。"
        "左上格是0度格，左下格是180度格，右上格是90度格，右下格是270度格。"
        "四宫格句式：改{左上|左下|右上|右下}格的{主体名}。后面必须写这一格这一具怎么改："
        "长边朝画面左、画面右、靠近镜头或远离镜头里的哪一向，短边朝哪一向，靠近镜头的是宽的一面还是窄的一面。"
        "门写这一格是正对还是只见向里的厚，开着还是关着。不能停在主体名。"
        "多格要改时，每一格单独成句，顺序固定为左上格、左下格、右上格、右下格。没改的格子不写。"
        "只改一格时，句尾是：只改这一格里点名的这一处。另外三格、格线、没有点名的主体、光色和构图都保持原图不动。不要重画整张四宫。"
        "改了多格时，句尾按左上格、左下格、右上格、右下格列出这些格，其余格子保持原图不动。不要重画整张四宫。"
        "图片已经相符、又没有用户补充点名的画面差异时，image_edit_instruction 必须为 null。\n"
        "用户补充：用户消息里出现「用户补充」时，那是这次额外要改或要提示的点。"
        "先按开篇完成核对，再处理补充里点名的画面和句子。"
        "补充点名的画面差异写入 image_edit_instruction，一次仍只改一格。"
        "补充写了多格时，只改补充里先写到的那一格。"
        "补充点名的宫格句子，在不违背开篇时写入改后提示词。"
        "没有「用户补充」就只按开篇。"
        "补充不能新造开篇没有的主体，也不能改掉已锁的东南西北、占地、竖边。\n"
        + _CHECK_STATUS_RULE
        + "只返回 JSON 对象，第一个字符是 {，最后一个字符是 }。不要 Markdown，不要解释。\n"
        '{"status": "无法核对或完全匹配或需要修改", "consistent": true或false, "summary": "一两句中文", "revised_prompt": null或改过的提示词, "revised_main_prompt": null或改过的主环境提示词, "image_edit_instruction": null或改图指令}'
    )
    parts = [
        f"检查对象={kind}。主体={getattr(entity, 'name', '')}。",
        "下面是生成这张图时使用的提示词：",
        str(checked_prompt or "").strip(),
    ]
    if kind != "main" and main_entity is not None:
        angle = derived_view_angle(entity)
        main_prompt = str(getattr(main_entity, "generation_prompt_cn", "") or "").strip()
        opening = main_environment_opening_text(main_entity)
        cell = ""
        if angle is not None and main_prompt:
            cell = str(extract_grid_cell_prompt(main_prompt, angle).get("cell_prompt") or "").strip()
        parts.append(f"所属主环境={getattr(main_entity, 'name', '')}。")
        parts.append("开篇：")
        parts.append(opening or "（主环境没有开篇）")
        if angle is None:
            parts.append("对应宫格：未能从衍生环境识别角度。")
        else:
            parts.append(f"对应宫格={angle}度格：")
            parts.append(cell or "（主环境提示词里没有这一格）")
        parts.append("主环境完整提示词：")
        parts.append(main_prompt or "（空）")
        if kind == "crop":
            parts.append(
                "这次生成用的是切割提示词。不要改写切割提示词。"
                "这一格是开篇物理世界四向转到本角度后的视角转换。只对照上面的开篇和对应宫格，核对该角度图片的主体个数、件数核销、朝向、位置、光源、光线，重点核对中部。"
                "图片必须与开篇及对应宫格一致。开篇与宫格不一致时，以开篇为准。"
                "和开篇不符时，把改过的宫格写进 revised_main_prompt。没改的格子可以不写。"
                "只有开篇内部互相矛盾时，summary 以「开篇有误：」开头，并在 revised_main_prompt 里把改正后的开篇写在格子前面。"
            )
        else:
            parts.append(
                "这一格是开篇物理世界四向转到本角度后的视角转换。"
                "只对照上面的开篇和对应宫格，核对该角度图片和这份衍生正文的主体个数、件数核销、朝向、位置、光源、光线，重点核对中部。"
                "图片必须与开篇及对应宫格一致。开篇与宫格不一致时，以开篇为准，改这份衍生提示词。"
                "和开篇不符时，把对齐开篇后的完整衍生提示词写进 revised_prompt。revised_main_prompt 置 null。"
                "重生和衍生检查不改开篇，也不改主环境。"
            )
    else:
        parts.append(
            "这是主环境四宫格图。各宫格是开篇物理世界四向的视角转换：左上0度望北、右上90度望东、左下180度望南、右下270度望西。"
            "四壁都核对。北壁、东壁、南壁、西壁各自在它转到正面、左侧面或右侧面的那一格里检查。"
            "逐格核对正文和图片的主体个数、件数核销、朝向、位置、光源、光线，重点核对中部。图片必须与开篇及对应宫格一致。开篇与宫格不一致时，以开篇为准。"
            "和开篇不符时，把改过的宫格写进 revised_prompt。没改的格子可以不写。不要重抄开篇。revised_main_prompt 置 null。"
            "只有开篇内部互相矛盾时，summary 以「开篇有误：」开头，并在 revised_prompt 里把改正后的开篇写在格子前面。"
            "核对完成后，image_edit_instruction 按左上格、左下格、右上格、右下格描述要改的宫格。"
        )
    extra = str(note or "").strip()
    if extra:
        parts.append("用户补充，这次要特别处理：")
        parts.append(extra)
        parts.append(
            "先完成开篇核对，再处理这段补充。"
            "补充点名的画面差异写进 image_edit_instruction，一次只改一格。"
            "补充点名的宫格句子，在不违背开篇的前提下写进改后的提示词。"
            "补充没有写到的，不要另造。"
        )
    return _finish_consistency_messages(
        system_prompt,
        parts,
        image_url,
        white_model_url=white_model_url,
        white_model_scope=white_model_scope or ("quad" if kind in {"main", "derived_main"} else "sheet"),
        white_model_position=white_model_position,
        facing_lock=consistency_facing_lock(main_entity, depended_entity, entity),
    )

