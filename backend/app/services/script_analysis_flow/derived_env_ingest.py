# -*- coding: utf-8 -*-
"""Programmatic derived-environment JSON + asset-library ingest (no LLM)."""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.entity_token import strip_bilingual_name_aliases
from app.models.all_models import Entity, Episode, ScriptProgressPipelineNode
from app.services.script_analysis_flow.layout_style_control import plate_reuse_key
from app.services.script_analysis_flow.layout_view_reference import (
    is_orthogonal_yaw,
    reference_orthogonals,
)
from app.services.soft_delete import _active_entity_clause, _active_episode_clause

logger = logging.getLogger("api_logger")

DERIVED_ENV_TAG_PATTERN = re.compile(r"\[DERIVED_ENV:([^\]]+)\]")
DERIVED_ENV_EXTRACT_BLOCK_PATTERN = re.compile(
    r"`?\[DERIVED_ENV_EXTRACT_START\]`?(.*?)`?\[DERIVED_ENV_EXTRACT_END\]`?",
    re.IGNORECASE | re.DOTALL,
)
DERIVED_ENV_LINE_PATTERN = re.compile(
    r"^\s*\[DERIVED_ENV\]\s*(.+?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
DEGREE_NAME_PATTERN = re.compile(
    r"^(\d+)\s*(?:度|deg(?:rees?)?|°)",
    re.IGNORECASE,
)
EVIDENCE_NAME_PATTERN = re.compile(
    r"(?:文戏|Beat|原文)\s*[:：]",
    re.IGNORECASE,
)
FRAMING_ENV_FIELD_PATTERN = re.compile(
    r"【(?:Beat景别构图方案|取景锁定|Beat主体定位|角色道具世界分布图|角色道具宫格分布图)】(.*?)(?:"
    r"【(?:景别构图综合|主体定位方案|取景锁定|Beat主体定位|角色道具世界分布图|角色道具宫格分布图|实体覆盖)】|"
    r"\[DERIVED_ENV_EXTRACT_START\]|\[BEAT_STREAM_START\])",
    re.IGNORECASE | re.DOTALL,
)
PLAN_ENV_NAME_PATTERN = re.compile(
    r"(?:ENV\s*[:=＝]\s*`?([^｜|\r\n`\[\]]+)`?|`(\d+\s*度[^`]+)`)",
    re.IGNORECASE,
)

GRID_BY_ANGLE = {
    0: "左上0度格",
    90: "右上90度格",
    180: "左下180度格",
    270: "右下270度格",
}
QUAD_POS_ORDER = ("左上", "右上", "左下", "右下")
LOCKED_QUAD_DEGREES = {
    "左上": 0,
    "右上": 90,
    "左下": 180,
    "右下": 270,
}
QUAD_DEGREE_CONTRACT = "四宫度数=左上0度｜右上90度｜左下180度｜右下270度"
_EN_SHEET = (
    "One 16:9 sheet, a 2x2 grid of four equal panels split by a center cross. "
    "Do not draw a single room photo. Do not enlarge the top-left panel. No black bars. "
)
QUAD_SHEET_SENTENCE = (
    _EN_SHEET
    + "同一张16:9图，必须画成2×2四宫格，四格一样大。"
    "正中一条横线、一条竖线分成四格。"
    "四格外缘贴着这张16:9的四边，上下左右不留黑边。"
    "格与格之间只有正中那一条横线和一条竖线。"
    "左上、右上、左下、右下都要画满。"
    "不许只画其中一格，不许画成单张全景，不许留空格。"
    "不要把左上格放大成整张房间照片。不要留上下黑边。"
    + QUAD_DEGREE_CONTRACT
    + "。左上望北，右上望东，左下望南，右下望西。"
    "四格是同一处的四个方向，材质与开闭相同。"
    "东、南、西、北和望北、望东、望南、望西不画成字，不画角标。"
    "只画各格已经点名的主体。"
)
_CELL_QUARTER = {
    "[0度格-左上·北]": "这一格只画在左上四分之一。下缘停在正中横线，右缘停在正中竖线。不铺满整张图。",
    "[90度格-右上·东]": "这一格只画在右上四分之一。下缘停在正中横线，左缘停在正中竖线。不铺满整张图。",
    "[180度格-左下·南]": "这一格只画在左下四分之一。上缘停在正中横线，右缘停在正中竖线。不铺满整张图。",
    "[270度格-右下·西]": "这一格只画在右下四分之一。上缘停在正中横线，左缘停在正中竖线。不铺满整张图。",
}
_SHEET_ECHO_RE = re.compile(
    r"(?:One 16:9 sheet, a 2x2 grid[\s\S]*?No black bars\. )?"
    r"同一张16:9图，必须画成2×2四宫格[\s\S]*?不画角标。"
    r"(?:只画各格已经点名的主体。(?:[\s\S]*?第二道门。)?)?"
    r"(?:门只画点到的那一扇。[\s\S]*?走廊。)?"
    r"(?:窗外、门外按这一格已经写下的开闭、透、洞外和已经点名的远景画。)?"
)
_MATERIAL_LEGEND = (
    "外形、材质、纹样、颜色只供四格对号上色。"
    "某一格没点到的具不画。"
    "纹样不增加件数，也不改哪一面看得见。"
    "格子写了只见向里的厚或见侧沿，不画这一面的门、显示面和图谱。"
    "格子写了单扇，拼接、模块、分块仍是这一扇上的纹，中间不画对缝。"
    "格子写了两端不到画面边缘，多门和百叶不铺满该壁。"
    "窄面格不画台面上的图。窄面格的桌只画左右窄、往后长的那一面，不画成左右宽的正对桌面。"
    "玻璃外画这一格已经点名的远景。没有远景名时，这一口已有外界就写这一句，没有才写室外。"
    "四格各占四分之一。不把左上格放大成整张图。"
)
_DEPTH_CLAUSE_RE = re.compile(r"(?:纵深色层|前景=|中部=|背景=)[^｜\n]*")
QUAD_CELL_POSITIONS = ("左上", "右上", "左下", "右下")


def _media_identity(url: Any) -> str:
    text = str(url or "").strip()
    if not text:
        return ""
    base = text.split("#", 1)[0].split("?", 1)[0]
    try:
        from urllib.parse import unquote, urlparse

        path = unquote(urlparse(base).path or "")
        return path or base
    except Exception:
        return base


def _same_media_url(left: Any, right: Any) -> bool:
    a = str(left or "").strip()
    b = str(right or "").strip()
    if not a or not b:
        return False
    if a == b:
        return True
    left_path = _media_identity(a)
    right_path = _media_identity(b)
    return bool(left_path) and left_path == right_path


def _entity_attr_dict(entity: Any) -> Dict[str, Any]:
    raw = getattr(entity, "custom_attributes", None)
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except Exception:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _quad_cell_record(attrs: Dict[str, Any]) -> Dict[str, Any]:
    record = attrs.get("quad_cell_images")
    if isinstance(record, str) and record.strip():
        try:
            record = json.loads(record)
        except Exception:
            record = None
    return record if isinstance(record, dict) else {}


def quad_cell_image_urls(entity: Any) -> List[str]:
    record = _quad_cell_record(_entity_attr_dict(entity))
    cells = record.get("cells")
    if isinstance(cells, str) and cells.strip():
        try:
            cells = json.loads(cells)
        except Exception:
            cells = None
    if not isinstance(cells, dict):
        return []
    urls: List[str] = []
    for position in QUAD_CELL_POSITIONS:
        value = cells.get(position)
        if isinstance(value, dict):
            value = value.get("url") or value.get("image_url") or value.get("href")
        text = str(value or "").strip()
        if text:
            urls.append(text)
    return urls


def quad_sheet_image_url(entity: Any) -> str:
    attrs = _entity_attr_dict(entity)
    record = _quad_cell_record(attrs)
    return str(
        record.get("source_url")
        or record.get("sourceUrl")
        or attrs.get("quad_sheet_image_url")
        or ""
    ).strip()


def retain_quad_sheet_image_url(entity: Any, proposed_url: Any) -> str:
    """Keep the original four-grid when a cropped cell is written back as the portrait."""
    proposed = str(proposed_url or "").strip()
    if not proposed:
        return proposed
    cells = quad_cell_image_urls(entity)
    if not any(_same_media_url(proposed, cell) for cell in cells):
        return proposed
    current = str(getattr(entity, "image_url", None) or "").strip()
    for candidate in (quad_sheet_image_url(entity), current):
        if candidate and not any(_same_media_url(candidate, cell) for cell in cells):
            logger.info(
                "[QuadSheetKeep] entity_id=%s kept_sheet=%s rejected_cell=%s",
                getattr(entity, "id", None),
                candidate,
                proposed,
            )
            return candidate
    return proposed
QUAD_DEGREE_LINE_PATTERN = re.compile(r"四宫度数\s*[=：:]\s*(?P<body>[^。\n]+)")
QUAD_DEGREE_PAIR_PATTERN = re.compile(
    r"(?P<pos>左上|右上|左下|右下)\s*[=：:]?\s*(?P<deg>0|90|180|270)\s*度"
)
PANEL_TITLE_PATTERN = re.compile(
    r"\[(?P<angle>0|90|180|270)度格-(?P<pos>左上|右上|右下|左下)"
)

LOOK_BY_ANGLE = {
    0: "正北",
    90: "正东",
    180: "正南",
    270: "正西",
}
LENS_FOCAL = {
    "Wide": "24mm广角",
    "Standard": "50mm标准",
}

# Banana sometimes leaves the 2×2 intact. Name the kept half-planes
# before any scene noun, and repeat the single-panel check at the end.
CROP_REGION = {
    "左上": {
        "plane": "竖中线以左、横中线以上，只占参考图左半边和上半边",
        "box": "从左往右取横向0%到50%，从上往下取纵向0%到50%",
        "drop": "右上、左下、右下",
        "en": "top-left quadrant only, the left half and the top half",
    },
    "右上": {
        "plane": "竖中线以右、横中线以上，只占参考图右半边和上半边",
        "box": "从左往右取横向50%到100%，从上往下取纵向0%到50%",
        "drop": "左上、左下、右下",
        "en": "top-right quadrant only, the right half and the top half",
    },
    "左下": {
        "plane": "竖中线以左、横中线以下，只占参考图左半边和下半边",
        "box": "从左往右取横向0%到50%，从上往下取纵向50%到100%",
        "drop": "左上、右上、右下",
        "en": "bottom-left quadrant only, the left half and the bottom half",
    },
    "右下": {
        "plane": "竖中线以右、横中线以下，只占参考图右半边和下半边",
        "box": "从左往右取横向50%到100%，从上往下取纵向50%到100%",
        "drop": "左上、右上、左下",
        "en": "bottom-right quadrant only, the right half and the bottom half",
    },
}
FIRST_CUT_PROMPT = (
    "参考图是一张2×2四宫格，正中一条横线和一条竖线分成四格。"
    "只保留{grid}：{plane}。范围={box}。"
    "另外三格（{drop}）整块删除，成稿里不得再看见这三格的任何画面。"
    "把留下的这一格放大到铺满整张16:9，四边贴满，不留黑边，不留另外三格。"
    "格内原样放大：禁止重画、禁止补细节、禁止换物体、禁止改朝向、禁止左右对调。"
    "Crop only the {en}. Discard the other three quadrants completely. "
    "Scale that single quadrant to fill the entire 16:9 frame edge to edge. Do not redraw."
    "成稿是单张镜头，不得留下横线、竖线、宫格边框、格标、角标、十字拼缝。"
    "所属主环境={main}。angle_key={main}|{angle}。"
    "{quad_line}。截取宫格={token}。"
    "{camera}"
    "远锚和焦距只用来核对这一格，禁止按这些名字重画，禁止把四格留在同一张图里。"
    "再确认一次：成稿只有{grid}这一格铺满整张16:9，{drop}三格不在画面里。"
    "只切割，不要改画。"
)
DERIVED_MAIN_PROMPT = (
    "衍生主环境={name}。被依赖主环境={source}。"
    "参考图是「{source}」已经生成的四格拼图，左上0度、右上90度、左下180度、右下270度。"
    "在这张四格拼图上，对同一主体的相关内容四格一起改。每一格只改该格里已经出现的那一面，四格仍是同一处空间。"
    "状态Delta={delta}。"
    "按状态Delta写明的范围改。范围是一个洞：只在点名的那一具上开这一处，其余墙、梁、天花、地面和家具保持参考图原样。"
    "范围是整体崩碎：点名的那些具一起碎或塌，没点名的保持原样。"
    "不要把一个洞画成整间崩塌，也不要把整体崩碎画成只裂一条缝。原文破损句只用来对准这一处的样子。"
    "未写入状态Delta的实体保持参考图原样。不要拆成单格，不要另造房间。"
)
CAMERA_RAISE_PROMPT = (
    "所属主环境={main}。同角切割父={parent}。"
    "触发=抬镜。镜头沿这一度的望向往前移，靠近桌的这条长边，直到长边外沿以外的地面露出。"
    "眼高与同角切割父相同。这一格已经点名的具留在画内。本拍可见主体仍在画内，不补人。"
    "桌与地面不改。这一格里已经出现的其余面保持参考图原样。"
    "不要另造房间。"
)
FIRST_CUT_NEGATIVE = (
    "people, person, human, dutch angle, tilted horizon, looking into a room corner, "
    "re-described furniture layout, rewritten furniture orientation, left-right furniture swap, "
    "sector flip, mirrored room, four-panel grid lines, 2x2 collage seams, "
    "panel borders, quadrant labels, split-screen divider, "
    "uncropped 2x2, all four quadrants visible, contact sheet, four views in one frame"
)
PENDING_DERIVED_PROMPT = "待生成"
STATE_CUT_NEGATIVE = (
    "people, person, human, dutch angle, recropped four-panel, wrong camera angle, mirrored room, "
    "four-panel grid lines, 2x2 collage seams, panel borders, quadrant labels, split-screen divider"
)
SPECIAL_CUT_PROMPT = (
    "所属主环境={main}。angle_key={main}|{angle}。"
    "{quad_line}。截取宫格={token}。"
    "{camera}"
    "以对应主环境「{main}」四向拼图参考图的{grid}为空间与实体基准，继承该格陈设与材质，禁止另造房间。"
    "禁止只做平视宫格原样切割。"
    "必须按现场编排特别形态改画：特别表述={note}。"
    "成稿为单张16:9完整镜头，高分辨率；机位俯仰与透视服从特别表述；"
    "禁止保留四向拼图的宫格分割线、宫格边框、格标/角标、十字拼缝或任何拼图装配痕迹。"
    "不得另造未声明实体，不得把未改实体写成新陈设。"
)
SPECIAL_STATE_INJECT = "特别表述={note}。按该表述改俯仰或透视；仍以同角切割图为空间基准。"
DEFAULT_LOOK_UP_NOTE = "仰天:机位仰视，画面主体为该宫格已写天空/天花/屋顶，地面仅近端截断"
DEFAULT_WARP_NOTE = "变形:按现场编排特别表述改透视"
SOURCE_FLAG = "programmatic_derived_framing"
SPECIAL_KIND_PREFIXES = ("仰天", "屋顶", "变形")


def format_camera_switch_line(
    *,
    angle: int,
    far_anchor: str = "",
    lens_profile: str = "",
) -> str:
    look = LOOK_BY_ANGLE.get(int(angle), "正北")
    far = str(far_anchor or "").strip() or "该向后景最远可见主体"
    focal = LENS_FOCAL.get(str(lens_profile or "").strip(), "")
    focal_part = f"｜焦距={focal}" if focal else ""
    return (
        f"机位=望向={look}｜远锚={far}{focal_part}｜禁以画外主体定位。"
        "禁止重写桌椅朝向、左右对调、扇区换边。"
    )


def format_quad_degree_line(pos_to_angle: Optional[Dict[str, int]] = None) -> str:
    mapping = pos_to_angle or LOCKED_QUAD_DEGREES
    return (
        "四宫度数="
        + "｜".join(f"{pos}{int(mapping[pos])}度" for pos in QUAD_POS_ORDER)
    )


def _grid_label(position: str, angle: int) -> str:
    return f"{position}{int(angle)}度格"


def _token_label(position: str, angle: int) -> str:
    return f"{position}{int(angle)}度"


def parse_quad_degrees_from_prompt(prompt: str) -> Dict[str, int]:
    """Extract 左上/右上/左下/右下 → 度数 from a main-env generation_prompt_cn.

    Accepts both the locked reading-order line and older clockwise listings.
    """
    text = str(prompt or "")
    line = QUAD_DEGREE_LINE_PATTERN.search(text)
    if line:
        mapping = {
            match.group("pos"): int(match.group("deg"))
            for match in QUAD_DEGREE_PAIR_PATTERN.finditer(line.group("body"))
        }
        if set(mapping) == set(QUAD_POS_ORDER) and set(mapping.values()) == {0, 90, 180, 270}:
            return mapping
    from_titles: Dict[str, int] = {}
    for match in PANEL_TITLE_PATTERN.finditer(text):
        from_titles[match.group("pos")] = int(match.group("angle"))
    if set(from_titles) == set(QUAD_POS_ORDER) and set(from_titles.values()) == {0, 90, 180, 270}:
        return from_titles
    return dict(LOCKED_QUAD_DEGREES)


def resolve_grid_for_angle(angle: int, main_prompt: str = "") -> Dict[str, str]:
    """Resolve crop cell for N° from an existing main-env prompt, else the locked contract."""
    mapping = parse_quad_degrees_from_prompt(main_prompt) if main_prompt else dict(LOCKED_QUAD_DEGREES)
    angle_to_pos = {deg: pos for pos, deg in mapping.items()}
    resolved = int(angle) if int(angle) in GRID_BY_ANGLE else 0
    position = angle_to_pos.get(resolved) or next(
        pos for pos, deg in LOCKED_QUAD_DEGREES.items() if deg == resolved
    )
    return {
        "grid": _grid_label(position, resolved),
        "token": _token_label(position, resolved),
        "quad_line": format_quad_degree_line(mapping),
        "position": position,
        "angle": str(resolved),
    }


def extract_grid_cell_prompt(main_prompt: str, angle: int) -> Dict[str, str]:
    """Slice the four-grid cell whose degree matches ``angle``.

    Crop position follows ``resolve_grid_for_angle``. ``cell_prompt`` is empty
    when that cell title is absent. The slice runs from the matching panel
    title up to the next panel title.
    """
    crop = resolve_grid_for_angle(int(angle), main_prompt or "")
    text = str(main_prompt or "")
    matches = list(PANEL_TITLE_PATTERN.finditer(text))
    target_angle = int(crop["angle"])
    target_pos = str(crop["position"])
    chosen = next(
        (
            match
            for match in matches
            if int(match.group("angle")) == target_angle and match.group("pos") == target_pos
        ),
        None,
    )
    if chosen is None:
        chosen = next(
            (match for match in matches if int(match.group("angle")) == target_angle),
            None,
        )
    cell = ""
    if chosen is not None:
        start = chosen.start()
        later = [item.start() for item in matches if item.start() > start]
        end = min(later) if later else len(text)
        cell = text[start:end].strip()
    return {**crop, "cell_prompt": cell}


QUAD_AXIS_SENTENCE = (
    "坐标系：X线从画面左到画面右，正方向在画面右。"
    "Y线从靠近镜头到远离镜头，正方向在远离镜头。"
    "Z向上。四格同一套。X线、Y线和Z不画成线，不画成字。"
)
_QUAD_AXIS_LINE_RE = re.compile(r"坐标系：[^\n]+")


def extract_quad_axis_line(prompt: str) -> str:
    """The shared screen axis published once before the four cells.

    Older quads omit the line. Callers that show one cell still prepend this
    default so X stays left-right and Y stays near-far.
    """
    match = _QUAD_AXIS_LINE_RE.search(str(prompt or ""))
    if match:
        return match.group(0).strip()
    return QUAD_AXIS_SENTENCE


def compose_derived_view_prompt(main_prompt: str, angle: int) -> str:
    """Derived-view text is the shared axis plus that degree's raw cell.

    ``cell_prompt`` itself stays the raw slice so grid replacement can match
    it inside the main prompt.
    """
    cell = str(extract_grid_cell_prompt(main_prompt, angle).get("cell_prompt") or "").strip()
    if not cell:
        return ""
    axis = extract_quad_axis_line(main_prompt)
    if cell.startswith("坐标系："):
        return cell
    return f"{axis}\n{cell}"


def load_main_environment_prompts(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    names: Sequence[str],
) -> Dict[str, str]:
    """Existing main-env generation_prompt_cn keyed by registered name."""
    wanted = {_clean(name) for name in names if _clean(name)}
    if not wanted or int(project_id or 0) <= 0:
        return {}
    keys = {value.lower() for value in wanted}
    name_expr = func.lower(func.trim(func.coalesce(Entity.name, "")))
    name_en_expr = func.lower(func.trim(func.coalesce(Entity.name_en, "")))
    rows = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(project_id),
            _active_entity_clause(),
            func.lower(func.trim(func.coalesce(Entity.type, ""))) == "environment",
            or_(name_expr.in_(keys), name_en_expr.in_(keys)),
        )
        .all()
    )
    by_name: Dict[str, str] = {}

    def _consider(entity: Entity) -> None:
        if _is_derived_environment_entity(entity):
            return
        prompt = _clean(getattr(entity, "generation_prompt_cn", None))
        if not prompt:
            return
        for raw in (getattr(entity, "name", None), getattr(entity, "name_en", None)):
            key = _clean(raw)
            if key and key.lower() in keys and key not in by_name:
                by_name[key] = prompt
                wanted_match = next((name for name in wanted if name.lower() == key.lower()), key)
                by_name[wanted_match] = prompt

    episode_rows = [row for row in rows if int(getattr(row, "episode_id", 0) or 0) == int(episode_id or 0)]
    for row in episode_rows:
        _consider(row)
    for row in rows:
        _consider(row)
    return by_name


def load_all_main_environment_prompts(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
) -> Dict[str, str]:
    """Every non-derived main-env prompt in this project, keyed by registered name.

    Staging matches these with spacing and fullwidth-bar folding. An exact SQL
    name filter drops a stored quad whose registered name is not the scene's
    spelling, and the gate then waits even though the four-grid is already written.
    Episode rows win over the same name on another episode.
    """
    if int(project_id or 0) <= 0:
        return {}
    rows = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(project_id),
            _active_entity_clause(),
            func.lower(func.trim(func.coalesce(Entity.type, ""))) == "environment",
        )
        .all()
    )
    by_name: Dict[str, str] = {}

    def _consider(entity: Entity) -> None:
        if _is_derived_environment_entity(entity):
            return
        prompt = _clean(getattr(entity, "generation_prompt_cn", None))
        if not prompt:
            return
        for raw in (getattr(entity, "name", None), getattr(entity, "name_en", None)):
            key = _clean(raw)
            if key and key not in by_name:
                by_name[key] = prompt

    episode_rows = [row for row in rows if int(getattr(row, "episode_id", 0) or 0) == int(episode_id or 0)]
    for row in episode_rows:
        _consider(row)
    for row in rows:
        _consider(row)
    return by_name


LOOK_UP_SUFFIXES = {"仰天", "仰视", "屋顶"}
USAGE_MERGE_TOKENS = (
    "反打", "近景", "远景", "特写", "乙侧", "覆盖", "过肩", "空镜",
    "全景", "中景", "大远景", "大特写", "收紧", "再收", "再近", "再远",
    "再广", "再特写", "insert", "ews", "ws", "fs",
    "ms", "mcu", "cu", "ecu",
)
_EMPTY_FIELD_MARKERS = {"", "无", "n/a", "na", "none", "-"}
_INHERIT_FIELD_MARKERS = {"继承项目库", "继承", "同上", "见上", "略"}
_XOR_ANCHOR_PATTERN = re.compile(r"(?:^|[｜|\s])锚\s*=\s*([^｜|\r\n]+)")
_MAIN_ENV_BLOCK_PATTERN = re.compile(
    r"【主环境】\s*(?P<name>[^｜\|\r\n]+).*?(?=【主环境】|【未落清单】|【未落环境实体清单】|────【|$)",
    re.DOTALL,
)
_DEGREE_SLOT_PATTERN = re.compile(
    r"(?:^|[｜|\s;；:：])(?P<angle>0|90|180|270)\s*度(?!轴)\s*[=：]\s*",
)
_DEGREE_SLOT_STOP = re.compile(
    r"[｜|]\s*(?:(?:0|90|180|270)\s*度(?!轴)\s*[=：]|中心\s*[=：]|固定清单|"
    r"0度轴|地面\s*[=：]|空中\s*[=：]|屋顶\s*[=：]|天花\s*[=：]|背景微动件|活动空间)"
)
_SKY_SLOT_PATTERN = re.compile(
    r"(?:空中|屋顶|天花)\s*[=：]\s*([^｜\|\r\n]+)",
)
_CENTER_SLOT_PATTERN = re.compile(
    r"(?:^|[｜|\s])中心\s*=\s*([^｜\|\r\n]+)",
)
_ANGLE_CONTRACT_KEYS = {
    "扇型", "开闭", "开向", "门轴", "把手", "通行扇", "材质", "可见面",
    "所属楼层", "左扇开闭", "右扇开闭", "门轴世界", "左扇", "右扇",
}
_TYPED_SUBJECT_PATTERN = re.compile(r"(?:CHAR|PROP)\s*:\s*|\[@", re.IGNORECASE)
_CHAR_TOKEN_NAME_PATTERN = re.compile(
    r"CHAR\s*:\s*\[\s*@?\s*([^\]\r\n]+)\s*\]",
    re.IGNORECASE,
)
_PROP_TOKEN_NAME_PATTERN = re.compile(
    r"PROP\s*:\s*\[\s*([^\]\r\n]+)\s*\]",
    re.IGNORECASE,
)


def _clean(value: Any) -> str:
    return str(value or "").strip().strip("`\"'“”‘’[]")


def collect_subject_names_from_text(text: str) -> Set[str]:
    """CHAR / PROP display names that must never enter derived-env anchors."""
    names: Set[str] = set()
    blob = str(text or "")
    for match in _CHAR_TOKEN_NAME_PATTERN.finditer(blob):
        name = _clean(match.group(1))
        if name:
            names.add(name)
    for match in _PROP_TOKEN_NAME_PATTERN.finditer(blob):
        name = _clean(match.group(1))
        if name:
            names.add(name)
    return names


def _is_env_fixture_name(name: str, forbidden: Optional[Set[str]] = None) -> bool:
    text = _clean(name)
    if not text or text.lower() in _EMPTY_FIELD_MARKERS:
        return False
    if _TYPED_SUBJECT_PATTERN.search(text):
        return False
    for bad in forbidden or ():
        if bad and len(bad) >= 2 and bad in text:
            return False
    return True


def _anchor_slot(value: Any, forbidden: Optional[Set[str]] = None) -> str:
    text = _clean(value)
    if text.lower() in _EMPTY_FIELD_MARKERS:
        return ""
    return text if _is_env_fixture_name(text, forbidden) else ""


def _split_named_objects(*values: Any, forbidden: Optional[Set[str]] = None) -> List[str]:
    names: List[str] = []
    seen: Set[str] = set()
    for raw in values:
        text = _clean(raw)
        if not text or text.lower() in _EMPTY_FIELD_MARKERS:
            continue
        for part in re.split(r"[,，、+/＋]|以及|和", text):
            name = _clean(part)
            if not name or name.lower() in _EMPTY_FIELD_MARKERS:
                continue
            if not _is_env_fixture_name(name, forbidden):
                continue
            if name not in seen:
                seen.add(name)
                names.append(name)
    return names


def collect_reference_objects_from_text(
    text: str,
    forbidden: Optional[Set[str]] = None,
) -> List[str]:
    """Named XOR 参照物 (`锚=`) from framing / 主体定位; fixtures only."""
    blob = str(text or "")
    blocked = set(forbidden or ()) | collect_subject_names_from_text(blob)
    names: List[str] = []
    seen: Set[str] = set()
    for match in _XOR_ANCHOR_PATTERN.finditer(blob):
        for name in _split_named_objects(match.group(1), forbidden=blocked):
            if name not in seen:
                seen.add(name)
                names.append(name)
    return names


def _subjects_from_angle_value(value: Any) -> str:
    """Keep named fixtures from a 四向 slot; drop 开闭/门轴 contracts. Never '无'."""
    text = _clean(value)
    if not text or text.lower() in _EMPTY_FIELD_MARKERS:
        return ""
    if text in _INHERIT_FIELD_MARKERS:
        return ""
    kept: List[str] = []
    for part in re.split(r"[｜|]", text):
        piece = _clean(part)
        if not piece or piece.lower() in _EMPTY_FIELD_MARKERS:
            continue
        if piece in _INHERIT_FIELD_MARKERS:
            continue
        if "=" in piece:
            key = _clean(piece.split("=", 1)[0])
            if (
                key in _ANGLE_CONTRACT_KEYS
                or key.endswith("开闭")
                or key.endswith("门轴")
                or key.endswith("把手")
            ):
                continue
        kept.append(piece)
    return "、".join(kept)


def parse_main_environment_angle_subjects(text: str) -> Dict[str, Dict[str, str]]:
    """主环境名 → {0/90/180/270/空中} 该向已点名主体（逐字，不含合同键）。"""
    source = str(text or "")
    result: Dict[str, Dict[str, str]] = {}
    for match in _MAIN_ENV_BLOCK_PATTERN.finditer(source):
        name = _clean(match.group("name"))
        body = str(match.group(0) or "")
        if not name:
            continue
        slots: Dict[str, str] = {}
        for slot_match in _DEGREE_SLOT_PATTERN.finditer(body):
            try:
                angle = int(slot_match.group("angle"))
            except (TypeError, ValueError):
                continue
            raw = body[slot_match.end():]
            stop = _DEGREE_SLOT_STOP.search("｜" + raw)
            chunk = raw[: stop.start() - 1] if stop else raw
            subjects = _subjects_from_angle_value(chunk.split("\n", 1)[0])
            if subjects:
                slots[str(angle)] = subjects
        sky_match = _SKY_SLOT_PATTERN.search(body)
        if sky_match:
            sky = _subjects_from_angle_value(sky_match.group(1))
            if sky:
                slots["空中"] = sky
        center_match = _CENTER_SLOT_PATTERN.search(body)
        if center_match:
            center = _subjects_from_angle_value(center_match.group(1))
            if center:
                slots["中心"] = center
        if slots:
            result[name] = slots
    return result


_HANG_FALL_TO_ANGLE = {"北": 0, "东": 90, "南": 180, "西": 270}
_STAGE_ANCHOR_KEYS = ("整体环境锚点", "挂靠锚点", "锚点落")
_STAGE_ANCHOR_FIELD_PATTERN = re.compile(
    r"(?:^|[｜|\s;；:：【】])(?P<key>整体环境锚点|挂靠锚点|锚点落)\s*[=：]\s*(?P<value>[^｜|\r\n]+)"
)


def parse_main_environment_stage_anchors(text: str) -> Dict[str, Dict[str, str]]:
    """主环境名 → 整体环境锚点 / 挂靠锚点 / 锚点落（规划【活动空间】）。"""
    source = str(text or "")
    result: Dict[str, Dict[str, str]] = {}
    for match in _MAIN_ENV_BLOCK_PATTERN.finditer(source):
        name = _clean(match.group("name"))
        body = str(match.group(0) or "")
        if not name:
            continue
        row: Dict[str, str] = {}
        for field in _STAGE_ANCHOR_FIELD_PATTERN.finditer(body):
            key = _clean(field.group("key"))
            value = _clean(field.group("value"))
            if key and value and value.lower() not in _EMPTY_FIELD_MARKERS:
                row[key] = value
        if row:
            result[name] = row
    return result


def hang_visible_in_derived(
    hang_fall: str,
    angle: int,
    *,
    look_up: bool = False,
) -> bool:
    """锚点落=北|东|南|西 → 仅该向正向可见；中 → 四向可见。仰天/屋顶不当正向。"""
    fall = _clean(hang_fall)
    if fall in {"中", "中部"}:
        return True
    if look_up:
        return False
    expected = _HANG_FALL_TO_ANGLE.get(fall)
    if expected is None:
        return False
    try:
        resolved = int(angle)
    except (TypeError, ValueError):
        return False
    return resolved == expected


def derived_frame_anchors_from_main(
    main: str,
    angle: int,
    mains: Optional[Dict[str, Dict[str, str]]] = None,
    *,
    look_up: bool = False,
) -> Dict[str, str]:
    """Copy 背景/画左/画右/画外 from the matching main-env sector. No invention, no 无."""
    sectors = (mains or {}).get(_clean(main)) or {}
    if not sectors:
        return {}
    resolved = int(angle) if angle in GRID_BY_ANGLE else 0
    background = ""
    if look_up and sectors.get("空中"):
        background = sectors["空中"]
    else:
        background = sectors.get(str(resolved), "")
    return {
        "background": background,
        "frame_left": sectors.get(str((resolved + 270) % 360), ""),
        "frame_right": sectors.get(str((resolved + 90) % 360), ""),
        "offscreen": sectors.get(str((resolved + 180) % 360), ""),
        "center": sectors.get("中心", ""),
    }


_OFFSCREEN_MARK = "（不可见）"


def _strip_offscreen_mark(value: Any) -> str:
    text = _clean(value)
    for mark in ("（不可见）", "(不可见)", "｜可见=否", "|可见=否"):
        text = text.replace(mark, "")
    return _clean(text)


def format_offscreen_anchor(value: Any, forbidden: Optional[Set[str]] = None) -> str:
    text = _anchor_slot(_strip_offscreen_mark(value), forbidden)
    if not text:
        return ""
    if "不可见" in text:
        return text
    return f"{text}{_OFFSCREEN_MARK}"


_FRONT_FEATURE_SPLIT = re.compile(r"[,，、+/＋]|以及|和|与")


def _brief_feature_names(
    value: Any,
    forbidden: Optional[Set[str]] = None,
    limit: Optional[int] = None,
) -> List[str]:
    """Short environment-subject names in a frame slot. No appearance, no people."""
    text = _strip_offscreen_mark(value)
    if not text or text.lower() in _EMPTY_FIELD_MARKERS:
        return []
    blocked = set(forbidden or ()) | collect_subject_names_from_text(text)
    features: List[str] = []
    seen: Set[str] = set()
    for part in _FRONT_FEATURE_SPLIT.split(text):
        name = _strip_offscreen_mark(part)
        if not name or name.lower() in _EMPTY_FIELD_MARKERS or "=" in name:
            continue
        if not _is_env_fixture_name(name, blocked):
            continue
        if name in seen:
            continue
        seen.add(name)
        features.append(name)
        if limit is not None and len(features) >= limit:
            break
    return features


_HIDDEN_FACE_LABEL = "机位后不可见"
_FACE_LABEL_PATTERN = re.compile(
    r"^(.+?)（(正面|左侧面|右侧面|机位后不可见)）$"
)


def _names_match_subject(name: str, other: str) -> bool:
    left = _clean(name)
    right = _clean(other)
    if not left or not right:
        return False
    if left == right:
        return True
    shorter, longer = (left, right) if len(left) <= len(right) else (right, left)
    return len(shorter) >= 2 and shorter in longer


def _offscreen_subject_names(
    offscreen: Any,
    forbidden: Optional[Set[str]] = None,
) -> List[str]:
    names = _brief_feature_names(offscreen, forbidden)
    whole = _strip_offscreen_mark(offscreen)
    if (
        whole
        and whole.lower() not in _EMPTY_FIELD_MARKERS
        and "=" not in whole
        and whole not in names
    ):
        names.append(whole)
    return names


def drop_invisible_anchor_features(text: str, *, offscreen: str = "") -> str:
    """描点只留名称。镜后主体整条删掉，正面、左侧面、右侧面这类特征也删掉。"""
    raw = _clean(text)
    if not raw:
        return ""
    if raw.startswith("简要特征="):
        raw = raw[len("简要特征="):]
    hidden = _offscreen_subject_names(offscreen)
    kept: List[str] = []
    for part in re.split(r"[,，、]", raw):
        piece = _clean(part)
        if not piece:
            continue
        match = _FACE_LABEL_PATTERN.fullmatch(piece)
        name = _clean(match.group(1)) if match else piece
        label = match.group(2) if match else ""
        if label == _HIDDEN_FACE_LABEL:
            continue
        if any(_names_match_subject(name, other) for other in hidden):
            continue
        if name and name not in kept:
            kept.append(name)
    if not kept:
        return ""
    return "，".join(kept)


_BEAT_BLOCK_PATTERN = re.compile(
    r"\[BEAT_START:[^\]]*\](.*?)\[BEAT_END:[^\]]*\]",
    re.DOTALL,
)
_CAMERA_ANCHOR_PATTERN = re.compile(r"机位锚\s*=\s*([^｜|\r\n]+)")
# `站位=锚=` is the staging form. `=` is a delimiter here; 机位锚/距锚/挂靠锚点
# still fail because the character before 锚 is not a delimiter.
_STAGING_ANCHOR_PATTERN = re.compile(r"(?:^|[｜|\s=])锚\s*=\s*([^｜|\r\n]+)")
_ANCHOR_NAME_SPLIT = re.compile(r"[+＋]")
_GLUED_ANCHOR_FIELD = re.compile(r"(?:距锚|侧|辅|偏|层|距种)\s*=.*$")
_NOT_REFERENCE_SUBJECT = re.compile(
    r"^(?:原点|无|承上|同上|见上|东|南|西|北|贴身|一臂|两步|三步|五步|"
    r"主位|客位|床头|床尾|近门一侧|远门一侧|近窗一侧|里侧|客侧|固着侧|"
    r"[东西南北](?:面|侧)?(?:偏[东西南北])?(?:[\d.]+米)?)$"
)


def _reference_subject_names(value: Any, forbidden: Optional[Set[str]] = None) -> List[str]:
    """Environment fixtures explicitly named as 参考主体. Drop people, props, origin."""
    text = unwrap_typed_environment_name(_clean(value))
    if not text or text.lower() in _EMPTY_FIELD_MARKERS:
        return []
    names: List[str] = []
    seen: Set[str] = set()
    for part in _ANCHOR_NAME_SPLIT.split(text):
        name = unwrap_typed_environment_name(_clean(_GLUED_ANCHOR_FIELD.sub("", part)))
        if not name or name.lower() in _EMPTY_FIELD_MARKERS or "=" in name:
            continue
        if _NOT_REFERENCE_SUBJECT.match(name):
            continue
        if not _is_env_fixture_name(name, forbidden):
            continue
        if name not in seen:
            seen.add(name)
            names.append(name)
    return names


def _derived_env_names_in_text(blob: str) -> List[str]:
    names: List[str] = []
    seen: Set[str] = set()
    for match in DERIVED_ENV_TAG_PATTERN.finditer(blob):
        name = canonicalize_derived_environment_name(match.group(1))
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    if names:
        return names
    for match in _CURRENT_ENV_FIELD_PATTERN.finditer(blob):
        name = canonicalize_derived_environment_name(match.group(2))
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    return names


def _remember_reference_subjects(
    bucket: Dict[str, List[str]],
    env_names: Sequence[str],
    subjects: Sequence[str],
) -> None:
    for env_name in env_names:
        chosen = bucket.setdefault(env_name, [])
        for subject in subjects:
            if subject not in chosen:
                chosen.append(subject)


def _subjects_in_blob(blob: str, forbidden: Optional[Set[str]] = None) -> List[str]:
    names: List[str] = []
    seen: Set[str] = set()
    for pattern in (_STAGING_ANCHOR_PATTERN, _CAMERA_ANCHOR_PATTERN):
        for match in pattern.finditer(blob):
            for name in _reference_subject_names(match.group(1), forbidden):
                if name not in seen:
                    seen.add(name)
                    names.append(name)
    return names


def collect_chosen_reference_subjects(text: str) -> Dict[str, List[str]]:
    """Env subjects used as 参考主体 on beats that selected each derived environment."""
    source = str(text or "")
    forbidden = collect_subject_names_from_text(source)
    chosen: Dict[str, List[str]] = {}
    covered: List[Tuple[int, int]] = []
    for match in _BEAT_BLOCK_PATTERN.finditer(source):
        covered.append(match.span())
        block = match.group(1) or ""
        _remember_reference_subjects(
            chosen,
            _derived_env_names_in_text(block),
            _subjects_in_blob(block, forbidden),
        )
    extract_spans = [match.span() for match in DERIVED_ENV_EXTRACT_BLOCK_PATTERN.finditer(source)]

    def _inside(spans: Sequence[Tuple[int, int]], index: int) -> bool:
        return any(start <= index < end for start, end in spans)

    for line_match in re.finditer(r"^.*$", source, re.MULTILINE):
        if _inside(covered, line_match.start()) or _inside(extract_spans, line_match.start()):
            continue
        line = line_match.group(0)
        if "[DERIVED_ENV:" not in line and "当前环境=" not in line:
            continue
        _remember_reference_subjects(
            chosen,
            _derived_env_names_in_text(line),
            _subjects_in_blob(line, forbidden),
        )
    return chosen


def _matches_any_subject(name: str, others: Sequence[str]) -> bool:
    return any(_names_match_subject(name, other) for other in others)


def format_derived_anchor_description(
    *,
    background: str = "",
    frame_left: str = "",
    frame_right: str = "",
    offscreen: str = "",
    references: Optional[Sequence[str]] = None,
    forbidden: Optional[Set[str]] = None,
    world_anchor: str = "",
    hang_anchor: str = "",
    hang_visible: bool = False,
    chosen_references: Optional[Sequence[str]] = None,
    center: str = "",
) -> str:
    """只列环境整体说明、望向壁名称和中部实体名称。不写镜后主体，不写左右侧壁，不写特征。"""
    del references, hang_anchor, hang_visible
    offscreen_names = _offscreen_subject_names(offscreen, forbidden)
    side_names = (
        _offscreen_subject_names(frame_left, forbidden)
        + _offscreen_subject_names(frame_right, forbidden)
    )
    facing = [
        name
        for name in _brief_feature_names(background, forbidden)
        if not _matches_any_subject(name, offscreen_names)
    ]
    center_names = [
        name
        for name in _brief_feature_names(center, forbidden)
        if not _matches_any_subject(name, offscreen_names)
        and not _matches_any_subject(name, side_names)
    ]
    for raw in chosen_references or ():
        for name in _reference_subject_names(raw, forbidden):
            if _matches_any_subject(name, offscreen_names) or _matches_any_subject(name, side_names):
                continue
            if _matches_any_subject(name, facing) or _matches_any_subject(name, center_names):
                continue
            center_names.append(name)
    overall = re.sub(r"^整体环境锚点\s*[=：]\s*", "", _clean(world_anchor)).strip()
    if overall.lower() in _EMPTY_FIELD_MARKERS:
        overall = ""
    parts: List[str] = []
    seen: Set[str] = set()
    if overall:
        parts.append(overall)
        seen.add(overall)
    for name in facing + center_names:
        if not name or name in seen:
            continue
        seen.add(name)
        parts.append(name)
    return "，".join(parts)


def _parse_field_line(raw: str) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    for part in re.split(r"[｜|]", str(raw or "")):
        piece = part.strip()
        if not piece or "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        fields[_clean(key)] = _clean(value)
    return fields


def _split_degree_prefix(name: str) -> Tuple[Optional[int], str]:
    text = _clean(name)
    match = DEGREE_NAME_PATTERN.match(text)
    if not match:
        return None, text
    try:
        angle = int(match.group(1))
    except (TypeError, ValueError):
        return None, text
    return angle, text[match.end():].strip()


def _angle_from_name(name: str) -> Optional[int]:
    angle, _ = _split_degree_prefix(name)
    return angle


def _is_evidence_or_beat_title(name: str) -> bool:
    return bool(EVIDENCE_NAME_PATTERN.search(_clean(name)))


def _strip_usage_comma_tail(name: str) -> str:
    text = _clean(name)
    if not text:
        return text
    head, *tail = re.split(r"[,，、]", text, maxsplit=1)
    if tail and _is_usage_suffix(tail[0]):
        return head.strip()
    return text


def _normalize_angle(value: Any, name: str = "") -> int:
    text = _clean(value)
    named = _angle_from_name(name)
    if text.isdigit():
        angle = int(text) % 360
        if angle in GRID_BY_ANGLE:
            return angle
        if named is not None and int(named) % 360 in GRID_BY_ANGLE:
            return int(named) % 360
        return angle
    if named is not None:
        return int(named) % 360
    return 0


def _main_from_name(name: str) -> str:
    angle, rest = _split_degree_prefix(name)
    text = _strip_usage_comma_tail(rest if angle is not None else _clean(name))
    text = strip_bilingual_name_aliases(text)
    if _is_evidence_or_beat_title(text):
        return ""
    if "_" in text:
        text = text.split("_", 1)[0].strip()
    return text


def _state_suffix(name: str, main_name: str) -> str:
    text = _clean(name)
    prefix = f"{_angle_from_name(text) if _angle_from_name(text) is not None else ''}度{main_name}"
    if text.startswith(prefix) and len(text) > len(prefix):
        rest = text[len(prefix):]
        return rest[1:] if rest.startswith("_") else rest.lstrip("_")
    if "_" in text:
        return text.rsplit("_", 1)[-1].strip()
    return ""


def _same_angle_parent(name: str, main_name: str, angle: int) -> str:
    return f"{int(angle)}度{main_name}"


def _row_looks_up(row: Dict[str, Any]) -> bool:
    name = _clean(row.get("name"))
    suffix = _state_suffix(name, _clean(row.get("main") or row.get("所属主环境")))
    kind = _clean(row.get("kind") or row.get("类型") or row.get("special_kind"))
    note = _clean(row.get("special_note") or row.get("特别表述"))
    return (
        suffix in LOOK_UP_SUFFIXES
        or kind in LOOK_UP_SUFFIXES
        or any(token in note for token in LOOK_UP_SUFFIXES)
    )


_TYPED_ENV_NAME_PATTERN = re.compile(
    r"^(?:ENV\s*:\s*)?\[([^\[\]]+)\]$",
    re.IGNORECASE,
)
_TYPED_ENV_NAME_IN_TEXT_PATTERN = re.compile(
    r"ENV\s*:\s*\[([^\[\]]+)\]",
    re.IGNORECASE,
)


def unwrap_typed_environment_name(name: str) -> str:
    text = str(name or "").strip()
    match = _TYPED_ENV_NAME_PATTERN.fullmatch(text)
    if match:
        return str(match.group(1) or "").strip()
    return text


def canonicalize_derived_environment_name(
    name: str,
    extra: Optional[Dict[str, Any]] = None,
) -> str:
    """Merge same-direction usage/shot-size suffixes into `{N}度{主}`.

    Keep look-up specials as `{N}度{主}_仰天`, explicit warp as `_变形`,
    and marked state rows as `{N}度{主}_{状态}`.
    Drop Beat:/文戏:/原文: evidence titles that leaked into ENV names.
    """
    extra = extra or {}
    clean_name = strip_bilingual_name_aliases(unwrap_typed_environment_name(name))
    angle, rest = _split_degree_prefix(clean_name)
    main = strip_bilingual_name_aliases(_clean(extra.get("main") or extra.get("所属主环境")))
    if _is_evidence_or_beat_title(clean_name) or _is_evidence_or_beat_title(rest):
        if not main:
            return ""
        resolved_angle = angle if angle in GRID_BY_ANGLE else 0
        return f"{int(resolved_angle)}度{main}"
    if angle is None:
        return clean_name
    rest = _strip_usage_comma_tail(rest)
    clean_name = f"{int(angle)}度{rest}" if rest else f"{int(angle)}度"
    main = main or _main_from_name(clean_name)
    if not main:
        return clean_name
    suffix = _state_suffix(clean_name, main)
    kind = extra.get("kind") or extra.get("类型") or ""
    special_kind, _ = _parse_special_note(
        extra.get("special_note") or extra.get("特别表述")
    )
    state_delta = _clean(extra.get("state_delta") or extra.get("状态Delta"))
    if suffix in LOOK_UP_SUFFIXES or special_kind in {"仰天", "屋顶"}:
        return f"{int(angle)}度{main}_仰天"
    if suffix == "变形" or special_kind == "变形":
        return f"{int(angle)}度{main}_变形"
    row = {
        **extra,
        "name": clean_name,
        "main": main,
        "kind": kind,
        "state_delta": state_delta,
    }
    if suffix and (
        _is_state_row(row)
        or (state_delta and state_delta.lower() not in _EMPTY_FIELD_MARKERS)
    ):
        return f"{int(angle)}度{main}_{suffix}"
    if not suffix:
        return f"{int(angle)}度{main}"
    kind_text = _clean(kind).lower()
    if _is_usage_suffix(suffix) or kind_text in {"第一刀", "first_cut", "first-cut", "视角衍生"}:
        return f"{int(angle)}度{main}"
    return clean_name


def _is_usage_suffix(suffix: str) -> bool:
    text = _clean(suffix).lower()
    return any(token in text for token in USAGE_MERGE_TOKENS)


def _parse_special_note(raw: Any) -> Tuple[str, str]:
    """Return (kind, sentence). kind ∈ 仰天/屋顶/变形 or empty; sentence is the inject text."""
    text = _clean(raw)
    if text.lower() in _EMPTY_FIELD_MARKERS:
        return "", ""
    for prefix in SPECIAL_KIND_PREFIXES:
        for sep in (":", "："):
            if text.startswith(prefix + sep):
                body = text.split(sep, 1)[1].strip()
                return prefix, (f"{prefix}:{body}" if body else text)
    if any(token in text for token in ("荷兰", "倾斜", "扭曲", "变形", "dutch")):
        return "变形", text
    if any(token in text for token in ("屋顶", "天花", "梁架", "吊顶")):
        return "屋顶", text
    if any(token in text for token in ("仰天", "天空", "看天")):
        return "仰天", text
    return "", text


def _is_special_kind(kind: str) -> bool:
    text = _clean(kind).lower()
    return text in {"特别", "special", "仰天", "屋顶", "变形"}


def _is_special_row(item: Dict[str, Any]) -> bool:
    name = _clean(item.get("name"))
    main = _clean(item.get("main") or item.get("所属主环境"))
    suffix = _state_suffix(name, main)
    row_kind = _clean(item.get("kind") or item.get("类型") or item.get("special_kind"))
    special_kind, _ = _parse_special_note(item.get("special_note") or item.get("特别表述"))
    return (
        suffix in LOOK_UP_SUFFIXES
        or suffix == "变形"
        or _is_special_kind(row_kind)
        or special_kind in {"仰天", "屋顶", "变形"}
        or _row_looks_up(item)
    )


def _infer_special(item: Dict[str, Any], name: str = "", main: str = "") -> Tuple[str, str]:
    special_kind, special_note = _parse_special_note(
        item.get("special_note") or item.get("特别表述")
    )
    suffix = _state_suffix(
        name or _clean(item.get("name")),
        main or _clean(item.get("main") or item.get("所属主环境")),
    )
    if special_kind:
        return special_kind, _expand_special_note(special_kind, special_note)
    if suffix in LOOK_UP_SUFFIXES:
        return "仰天", _expand_special_note("仰天", special_note)
    if suffix == "变形":
        return "变形", _expand_special_note("变形", special_note)
    if _is_special_kind(item.get("kind") or item.get("类型") or ""):
        kind = "仰天" if suffix in LOOK_UP_SUFFIXES else (suffix or "仰天")
        return kind, _expand_special_note(kind, special_note or suffix)
    return "", special_note


def _expand_special_note(kind: str, note: str) -> str:
    text = _clean(note)
    if kind in {"仰天", "屋顶"} and text.lower() in {"", "仰天", "仰视", "屋顶"}:
        return DEFAULT_LOOK_UP_NOTE
    if kind == "变形" and text.lower() in {"", "变形"}:
        return DEFAULT_WARP_NOTE
    return text


def _is_camera_raise(item: Dict[str, Any]) -> bool:
    trigger = _clean(item.get("trigger") or item.get("触发"))
    if trigger == "抬镜":
        return True
    name = _clean(item.get("name"))
    main = _clean(item.get("main") or item.get("所属主环境")) or _main_from_name(name)
    return _state_suffix(name, main) == "抬镜"


def _is_state_row(item: Dict[str, Any]) -> bool:
    if _is_camera_raise(item):
        return False
    if _is_special_row(item):
        return False
    kind = _clean(item.get("kind") or item.get("类型")).lower()
    if _is_special_kind(kind):
        return False
    if kind in {"第一刀", "first_cut", "first-cut", "视角衍生"}:
        return False
    if kind in {"衍生的衍生", "state", "delta"}:
        return True
    parent = _clean(item.get("parent") or item.get("同角切割父"))
    if parent and parent not in {"无", "n/a", "none", "-"}:
        return True
    delta = _clean(item.get("state_delta") or item.get("状态Delta"))
    return bool(delta and delta not in {"无", "n/a", "none", "-"})


def parse_derived_env_extract_items(text: str) -> List[Dict[str, Any]]:
    """Parse [DERIVED_ENV:…] tags and the extract block from framing output."""
    source = str(text or "")
    by_name: Dict[str, Dict[str, Any]] = {}

    def _upsert(name: str, extra: Optional[Dict[str, Any]] = None) -> None:
        fields = extra or {}
        clean_name = canonicalize_derived_environment_name(name, fields)
        if not clean_name or not re.match(r"^\d+\s*度", clean_name):
            return
        row = by_name.get(clean_name) or {"name": clean_name}
        if extra:
            for key, value in extra.items():
                if _clean(value):
                    row[key] = value
        if not _clean(row.get("main") or row.get("所属主环境")):
            row["main"] = _main_from_name(clean_name)
        row["angle"] = _normalize_angle(row.get("angle") or row.get("view_angle_from_main"), clean_name)
        by_name[clean_name] = row

    for match in DERIVED_ENV_EXTRACT_BLOCK_PATTERN.finditer(source):
        block = str(match.group(1) or "")
        for line_match in DERIVED_ENV_LINE_PATTERN.finditer(block):
            fields = _parse_field_line(line_match.group(1))
            name = fields.get("名称") or fields.get("name") or ""
            _upsert(
                name,
                {
                    "main": fields.get("所属主环境") or fields.get("main"),
                    "angle": fields.get("view_angle_from_main") or fields.get("angle"),
                    "kind": fields.get("类型") or fields.get("kind"),
                    "trigger": fields.get("触发") or fields.get("trigger"),
                    "lens_profile": fields.get("lens_profile"),
                    "axis_crossing": fields.get("axis_crossing"),
                    "spatial_axis": fields.get("spatial_axis"),
                    "parent": fields.get("同角切割父") or fields.get("parent"),
                    "state_delta": fields.get("状态Delta") or fields.get("state_delta"),
                    "special_note": fields.get("特别表述") or fields.get("special_note"),
                    "gen_prompt": fields.get("生成提示") or fields.get("gen_prompt"),
                    "empty_view_delta": fields.get("empty_view_delta") or fields.get("空镜差值"),
                    "visible_bound": fields.get("可见边界") or fields.get("visible_bound"),
                    "activity": fields.get("活动适配") or fields.get("activity"),
                    "visible_whitelist": fields.get("可见内容白名单") or fields.get("visible_whitelist"),
                    "opposite": fields.get("对向位") or fields.get("opposite"),
                    "invisible": fields.get("不可见内容") or fields.get("invisible"),
                    "background": fields.get("背景") or fields.get("background"),
                    "frame_left": fields.get("画左") or fields.get("frame_left"),
                    "frame_right": fields.get("画右") or fields.get("frame_right"),
                    "offscreen": _strip_offscreen_mark(
                        fields.get("画外") or fields.get("offscreen")
                    ),
                    "center": fields.get("中心") or fields.get("中部") or fields.get("center"),
                    "references": fields.get("参照物") or fields.get("references"),
                    "reference_views": fields.get("参考正角") or fields.get("reference_views"),
                },
            )

    for match in DERIVED_ENV_TAG_PATTERN.finditer(source):
        _upsert(match.group(1))

    for plan_match in FRAMING_ENV_FIELD_PATTERN.finditer(source):
        for env_match in PLAN_ENV_NAME_PATTERN.finditer(plan_match.group(1) or ""):
            _upsert(env_match.group(1) or env_match.group(2))

    forbidden = collect_subject_names_from_text(source)
    mains = parse_main_environment_angle_subjects(source)
    stage_anchors = parse_main_environment_stage_anchors(source)
    for row in by_name.values():
        main = _clean(row.get("main") or row.get("所属主环境")) or _main_from_name(row.get("name") or "")
        angle = _normalize_angle(row.get("angle") or row.get("view_angle_from_main"), row.get("name") or "")
        stage = stage_anchors.get(main) or {}
        if stage.get("整体环境锚点"):
            row["world_anchor"] = stage["整体环境锚点"]
        if stage.get("挂靠锚点"):
            row["hang_anchor"] = stage["挂靠锚点"]
        if stage.get("锚点落"):
            row["hang_fall"] = stage["锚点落"]
        copied = derived_frame_anchors_from_main(
            main,
            angle,
            mains,
            look_up=_row_looks_up(row),
        )
        if copied:
            if copied.get("background"):
                row["background"] = copied["background"]
            if copied.get("frame_left"):
                row["frame_left"] = copied["frame_left"]
            if copied.get("frame_right"):
                row["frame_right"] = copied["frame_right"]
            if copied.get("offscreen"):
                row["offscreen"] = copied["offscreen"]
            if copied.get("center"):
                row["center"] = copied["center"]
            row["references"] = ""
        row["background"] = _anchor_slot(row.get("background"), forbidden)
        row["frame_left"] = _anchor_slot(row.get("frame_left"), forbidden)
        row["frame_right"] = _anchor_slot(row.get("frame_right"), forbidden)
        row["offscreen"] = _strip_offscreen_mark(_anchor_slot(row.get("offscreen"), forbidden))
        row["center"] = _anchor_slot(row.get("center"), forbidden)
        if "references" in row:
            row["references"] = ""

    chosen_by_env = collect_chosen_reference_subjects(source)
    for row in by_name.values():
        name = canonicalize_derived_environment_name(
            _clean(row.get("name")),
            row,
        )
        row["chosen_references"] = list(chosen_by_env.get(name) or [])

    return list(by_name.values())


def build_derived_environment_item(
    item: Dict[str, Any],
    *,
    main_prompt: str = "",
) -> Dict[str, Any]:
    raw_item = dict(item or {})
    main = _clean(raw_item.get("main") or raw_item.get("所属主环境"))
    name = canonicalize_derived_environment_name(raw_item.get("name"), {**raw_item, "main": main})
    main = main or _main_from_name(name)
    angle = _normalize_angle(item.get("angle") or item.get("view_angle_from_main"), name)
    oblique = not is_orthogonal_yaw(angle)
    view_ref = reference_orthogonals(angle)
    crop = resolve_grid_for_angle(angle, main_prompt or _clean(raw_item.get("main_prompt")))
    grid = crop["grid"]
    token = crop["token"]
    quad_line = crop["quad_line"]
    resolved = {**raw_item, "name": name, "main": main, "angle": angle}
    is_state = _is_state_row(resolved)
    lens = _clean(item.get("lens_profile")) or ("Wide" if angle == 0 else "Standard")
    axis_crossing = _clean(item.get("axis_crossing")) or "None"
    spatial_axis = _clean(item.get("spatial_axis")) or "继承主环境"
    trigger = _clean(item.get("trigger") or item.get("触发")) or ("Master" if angle == 0 else "复用/剧情覆盖")
    delta = _clean(item.get("state_delta") or item.get("状态Delta"))
    if delta.lower() in _EMPTY_FIELD_MARKERS:
        delta = ""
    special_kind, special_note = _infer_special(resolved, name, main)
    suffix = _state_suffix(name, main)
    name_en = f"{angle}deg {main}" + (f" {suffix}" if suffix else "")
    reference_main = main
    background = _clean(item.get("background") or item.get("背景"))
    frame_left = _clean(item.get("frame_left") or item.get("画左"))
    frame_right = _clean(item.get("frame_right") or item.get("画右"))
    offscreen = _strip_offscreen_mark(item.get("offscreen") or item.get("画外"))
    center = _clean(item.get("center") or item.get("中心") or item.get("中部"))
    forbidden = collect_subject_names_from_text(
        "｜".join(
            [
                background,
                frame_left,
                frame_right,
                offscreen,
                str(item.get("references") or item.get("参照物") or ""),
                center,
                str(item.get("name") or ""),
            ]
        )
    )
    background = _anchor_slot(background, forbidden)
    frame_left = _anchor_slot(frame_left, forbidden)
    frame_right = _anchor_slot(frame_right, forbidden)
    offscreen = _strip_offscreen_mark(_anchor_slot(offscreen, forbidden))
    center = _anchor_slot(center, forbidden)
    references = _split_named_objects(
        item.get("references") or item.get("参照物"),
        forbidden=forbidden,
    )
    world_anchor = _clean(raw_item.get("world_anchor") or raw_item.get("整体环境锚点"))
    hang_anchor = _clean(raw_item.get("hang_anchor") or raw_item.get("挂靠锚点"))
    hang_fall = _clean(raw_item.get("hang_fall") or raw_item.get("锚点落"))
    hang_visible = hang_visible_in_derived(
        hang_fall,
        angle,
        look_up=_row_looks_up(resolved),
    )
    chosen_references = [
        _clean(name)
        for name in (raw_item.get("chosen_references") or [])
        if _clean(name)
    ]
    anchor = format_derived_anchor_description(
        background=background,
        frame_left=frame_left,
        frame_right=frame_right,
        offscreen=offscreen,
        references=references,
        forbidden=forbidden | collect_subject_names_from_text("｜".join(chosen_references)),
        world_anchor=world_anchor,
        hang_anchor=hang_anchor,
        hang_visible=hang_visible,
        chosen_references=chosen_references,
        center=center,
    )
    camera = format_camera_switch_line(
        angle=angle,
        far_anchor=background,
        lens_profile=lens,
    )
    derived_main_name = ""
    source_main_name = ""
    camera_raise = _is_camera_raise(resolved)
    if camera_raise:
        is_state = False
        parent = _clean(raw_item.get("parent") or raw_item.get("同角切割父"))
        if not parent or parent.lower() in _EMPTY_FIELD_MARKERS:
            parent = f"{int(angle)}度{main}"
        prompt = CAMERA_RAISE_PROMPT.format(main=main, parent=parent)
        logic = (
            f"spatial_axis={spatial_axis}；lens_profile={lens}；axis_crossing={axis_crossing}。"
            f"所属主环境={main}。触发=抬镜。同角切割父={parent}。"
            "镜头沿望向往前移。本拍可见主体仍在画内。桌与地面不改。"
        )
        deps = [f"ENV:[{parent}]"]
        reference_main = main
        negative = FIRST_CUT_NEGATIVE
        atmosphere = f"Raised camera from {parent}"
        visual_params = f"{lens}/Derived/CameraRaise/{angle}"
        suffix = "抬镜"
    elif is_state:
        suffix = _state_suffix(name, main) or "状态"
        derived_main_name = f"{main}_{suffix}"
        source_main_name = main
        prompt = PENDING_DERIVED_PROMPT
        logic = (
            f"spatial_axis={spatial_axis}；lens_profile={lens}；axis_crossing={axis_crossing}。"
            f"所属主环境={derived_main_name}。被依赖主环境={main}。angle_key={derived_main_name}|{angle}。"
            f"{quad_line}。截取宫格={grid}。{camera}触发={trigger}。"
            f"状态Delta={delta or '无'}。衍生主环境={derived_main_name}。四格已在衍生主环境里一起改过。"
        )
        if special_note:
            logic = f"{logic}特别表述={special_note}。"
        deps = [f"ENV:[{derived_main_name}]"]
        reference_main = derived_main_name
        negative = FIRST_CUT_NEGATIVE
        atmosphere = f"Crop of derived main {derived_main_name}"
        visual_params = f"{lens}/Derived/{angle}"
    elif special_note:
        prompt = SPECIAL_CUT_PROMPT.format(
            main=main,
            angle=angle,
            grid=grid,
            token=token,
            quad_line=quad_line,
            camera=camera,
            note=special_note,
        )
        empty_delta = _clean(resolved.get("empty_view_delta") or resolved.get("空镜差值"))
        if empty_delta.lower() not in _EMPTY_FIELD_MARKERS:
            prompt = f"{prompt}空镜差值={empty_delta}。"
        if special_kind in {"仰天", "屋顶"} and background:
            prompt = f"{prompt}画面主体={background}。"
        logic = (
            f"spatial_axis={spatial_axis}；lens_profile={lens}；axis_crossing={axis_crossing}。"
            f"所属主环境={main}。angle_key={main}|{angle}。{quad_line}。截取宫格={grid}。{camera}触发={trigger}。特别表述={special_note}。"
        )
        deps = [f"ENV:[{main}]"]
        negative = FIRST_CUT_NEGATIVE
        atmosphere = f"Special {special_kind or 'plate'} from {grid}"
        visual_params = f"{lens}/Derived/Special/{special_kind or angle}"
    elif oblique:
        labels = "、".join(view_ref["labels"])
        prompt = (
            f"所属主环境={main}。机位={angle}度。结构=这一机位粘土。"
            f"参考正角={labels}。材质和笔触只取这些正角的风格图。不截取单一宫格。"
        )
        logic = (
            f"spatial_axis={spatial_axis}；lens_profile={lens}；axis_crossing={axis_crossing}。"
            f"所属主环境={main}。angle_key={main}|{angle}。类型=斜角机位。"
            f"结构=这一机位粘土。参考正角={labels}。{camera}触发={trigger}。"
        )
        deps = [f"ENV:[{main}]"]
        negative = FIRST_CUT_NEGATIVE
        atmosphere = f"Oblique plate {angle} from {labels}"
        visual_params = f"{lens}/Derived/Oblique/{angle}"
    else:
        prompt = PENDING_DERIVED_PROMPT
        logic = (
            f"spatial_axis={spatial_axis}；lens_profile={lens}；axis_crossing={axis_crossing}。"
            f"所属主环境={main}。{quad_line}。截取宫格={grid}。{camera}触发={trigger}。"
        )
        deps = [f"ENV:[{main}]"]
        negative = FIRST_CUT_NEGATIVE
        atmosphere = f"{'Master' if angle == 0 else 'Angle'} empty plate crop"
        visual_params = f"{lens}/Derived/{angle}"
    gen_hint = _clean(item.get("gen_prompt") or item.get("生成提示"))
    if (
        (not is_state)
        and not camera_raise
        and prompt
        and prompt != PENDING_DERIVED_PROMPT
        and gen_hint
        and gen_hint.lower() not in _EMPTY_FIELD_MARKERS
        and gen_hint not in prompt
    ):
        prompt = f"{prompt}生成提示={gen_hint}。"
    if special_kind == "变形":
        negative = negative.replace("dutch angle, tilted horizon, ", "").replace("dutch angle, ", "")
    return {
        "name": name,
        "name_en": name_en,
        "base_name_en": reference_main,
        "atmosphere": atmosphere,
        "visual_params": visual_params,
        "description_cn": "",
        "generation_prompt_cn": prompt,
        "generation_prompt_en": "",
        "negative_prompt_en": negative,
        "anchor_description": anchor,
        "visual_dependencies": deps,
        "dependency_strategy": {
            "type": "Type A",
            "logic": logic,
        },
        "custom_attributes": {
            "source": SOURCE_FLAG,
            "main_environment": derived_main_name or main,
            "source_main_environment": source_main_name,
            "derived_main_environment": derived_main_name,
            "state_delta": delta if is_state else "",
            "derived_from_state": bool(is_state),
            "view_angle_from_main": angle,
            "grid_cell": grid,
            "grid_token": token,
            "quad_degree_line": quad_line,
            "derived_kind": (
                "camera_raise"
                if camera_raise
                else "special"
                if special_note and not is_state
                else "oblique"
                if oblique and not is_state
                else "first_cut"
            ),
            "reference_views": "、".join(view_ref["labels"]) if oblique and not is_state else "",
            "reference_mode": view_ref["mode"] if oblique and not is_state else "crop",
            "plate_reuse_key": plate_reuse_key(
                reference_main or main,
                "抬镜" if camera_raise else (suffix if is_state else "无"),
                angle,
            ),
            "special_kind": special_kind,
            "special_note": special_note,
            "negative_prompt_en": negative,
            "background": background,
            "frame_left": frame_left,
            "frame_right": frame_right,
            "offscreen": offscreen,
            "references": "、".join(references),
            "world_anchor": world_anchor,
            "hang_anchor": hang_anchor,
            "hang_fall": hang_fall,
            "hang_visible": hang_visible,
            "chosen_references": "、".join(chosen_references),
        },
    }


def _entity_custom_attributes(entity: Any) -> Dict[str, Any]:
    raw = getattr(entity, "custom_attributes", None)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = {}
    return dict(raw) if isinstance(raw, dict) else {}


def _name_match_keys(value: Any) -> List[str]:
    text = _clean(value)
    if not text:
        return []
    keys = [text.lower()]
    head = text.split("｜")[0].split("|")[0].strip().lower()
    if head and head not in keys:
        keys.append(head)
    return keys


def entity_is_derived_main(entity: Any) -> bool:
    if str(_entity_custom_attributes(entity).get("derived_kind") or "").strip() != "derived_main":
        return False
    name = _clean(getattr(entity, "name", ""))
    if not name or DEGREE_NAME_PATTERN.match(name):
        return False
    return True


def match_derived_main_entity(entities: Sequence[Any], names: Sequence[str]) -> Any:
    """Exact library row for this derived main. The source main's name does not match."""
    wanted: Set[str] = set()
    for raw in names or []:
        wanted.update(_name_match_keys(raw))
    if not wanted:
        return None
    hits = []
    for entity in entities or []:
        if not entity_is_derived_main(entity):
            continue
        keys = set(_name_match_keys(getattr(entity, "name", "")))
        keys.update(_name_match_keys(getattr(entity, "name_en", "")))
        if keys & wanted:
            hits.append(entity)
    if len(hits) == 1:
        return hits[0]
    return None


_DERIVED_MAIN_FIELD_RE = {
    "delta": re.compile(r"状态Delta\s*[=＝:：]\s*(?P<value>[^。\n]+)"),
    "source": re.compile(r"被依赖主环境\s*[=＝:：]\s*(?P<value>[^。\n]+)"),
    "name": re.compile(r"衍生主环境\s*[=＝:：]\s*(?P<value>[^。\n]+)"),
}


def _labeled_derived_main_field(kind: str, text: str) -> str:
    match = _DERIVED_MAIN_FIELD_RE[kind].search(str(text or ""))
    if not match:
        return ""
    value = _clean(match.group("value"))
    if value.lower() in _EMPTY_FIELD_MARKERS:
        return ""
    return value


def _entity_logic_text(entity: Any) -> str:
    raw = getattr(entity, "dependency_strategy", None)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = {}
    if isinstance(raw, dict):
        return str(raw.get("logic") or "")
    return ""


def _environment_rows(entities: Sequence[Any]) -> List[Any]:
    rows = []
    for entity in entities or []:
        kind = str(getattr(entity, "type", "") or "").strip().lower()
        if kind in {"environment", "env"} or "environment" in kind or "环境" in kind:
            rows.append(entity)
    return rows


def _join_unique_deltas(values: Sequence[Any]) -> str:
    found: List[str] = []
    for raw in values:
        text = _clean(raw)
        if not text or text.lower() in _EMPTY_FIELD_MARKERS or text in found:
            continue
        found.append(text)
    return "；".join(found)


def _source_from_derived_name(name: str, main_names: Sequence[str]) -> str:
    text = _clean(name)
    best = ""
    for raw in main_names:
        main_name = _clean(raw)
        if not main_name or main_name == text:
            continue
        if text.startswith(f"{main_name}_") and len(text) > len(main_name) + 1 and len(main_name) > len(best):
            best = main_name
    return best


def _reusable_main_names(entities: Sequence[Any]) -> List[str]:
    names: List[str] = []
    for entity in _environment_rows(entities):
        if entity_is_derived_main(entity):
            continue
        for label in (getattr(entity, "name", ""), getattr(entity, "name_en", "")):
            text = _clean(label)
            if not text or DEGREE_NAME_PATTERN.match(text) or text in names:
                continue
            names.append(text)
    return names


def _candidate_environment_names(names: Sequence[str]) -> List[str]:
    found: List[str] = []
    for raw in names or []:
        text = _clean(raw)
        if not text:
            continue
        head = text.split("｜")[0].split("|")[0].strip()
        for item in (text, head):
            if item and not DEGREE_NAME_PATTERN.match(item) and item not in found:
                found.append(item)
    return found


def _entity_named(entities: Sequence[Any], name: str) -> Any:
    wanted = set(_name_match_keys(name))
    if not wanted:
        return None
    hits = []
    for entity in _environment_rows(entities):
        keys = set(_name_match_keys(getattr(entity, "name", "")))
        keys.update(_name_match_keys(getattr(entity, "name_en", "")))
        if keys & wanted:
            hits.append(entity)
    if len(hits) == 1:
        return hits[0]
    return None


def derived_main_state_from_framing(texts: Sequence[str], derived_name: str) -> Tuple[str, str]:
    """Source main and joined 状态Delta for `{主环境}_{状态}` from framing extract."""
    wanted = _clean(derived_name).lower()
    if not wanted:
        return "", ""
    sources: List[str] = []
    deltas: List[str] = []
    for text in texts or []:
        for item in parse_derived_env_extract_items(str(text or "")):
            if not _is_state_row(item):
                continue
            main = _clean(item.get("main") or item.get("所属主环境")) or _main_from_name(_clean(item.get("name")))
            suffix = _state_suffix(_clean(item.get("name")), main) or "状态"
            if f"{main}_{suffix}".lower() != wanted:
                continue
            if main and main not in sources:
                sources.append(main)
            delta = _clean(item.get("state_delta") or item.get("状态Delta"))
            if delta and delta.lower() not in _EMPTY_FIELD_MARKERS and delta not in deltas:
                deltas.append(delta)
    source = sources[0] if len(sources) == 1 else ""
    return source, "；".join(deltas)


def _state_from_angle_children(entities: Sequence[Any], derived_name: str) -> Tuple[str, str]:
    wanted = _clean(derived_name)
    if not wanted:
        return "", ""
    sources: List[str] = []
    deltas: List[str] = []
    for entity in _environment_rows(entities):
        attrs = _entity_custom_attributes(entity)
        if _clean(attrs.get("derived_main_environment")) != wanted:
            continue
        child_name = _clean(getattr(entity, "name", ""))
        if not DEGREE_NAME_PATTERN.match(child_name) and not attrs.get("derived_from_state"):
            continue
        source = _clean(attrs.get("source_main_environment")) or _labeled_derived_main_field(
            "source",
            _entity_logic_text(entity),
        )
        if source and source not in sources:
            sources.append(source)
        delta = _clean(attrs.get("state_delta")) or _labeled_derived_main_field("delta", _entity_logic_text(entity))
        if delta and delta not in deltas:
            deltas.append(delta)
    source = sources[0] if len(sources) == 1 else ""
    return source, "；".join(deltas)


def derived_main_design_subjects(
    entity: Any = None,
    *,
    name: str = "",
    source: str = "",
    delta: str = "",
) -> Optional[Dict[str, Any]]:
    """Design payload for one derived main: delta prompt only, derived name kept.

    The depended-on main's full prompt is not copied here. That copy belongs to
    the consistency check. visual_dependencies points at the source main, whose
    image is the four-grid.
    """
    attrs = _entity_custom_attributes(entity) if entity is not None else {}
    clean_name = _clean(name) or _clean(getattr(entity, "name", "") if entity is not None else "")
    clean_source = _clean(source) or _clean(attrs.get("source_main_environment"))
    main_env = _clean(attrs.get("main_environment"))
    if not clean_source and main_env and main_env != clean_name:
        clean_source = main_env
    if clean_source == clean_name:
        clean_source = ""
    clean_delta = _clean(delta) or _clean(attrs.get("state_delta")) or "无"
    if not clean_name or not clean_source:
        return None
    item = build_derived_main_environment_item(name=clean_name, source=clean_source, delta=clean_delta)
    merged = dict(attrs)
    merged.update(item.get("custom_attributes") or {})
    item["custom_attributes"] = merged
    return {
        "characters": [],
        "props": [],
        "environments": [item],
        "covers": [],
        "posters": [],
    }


def resolve_derived_main_design_payload(
    entities: Sequence[Any],
    names: Sequence[str],
    *,
    framing_texts: Sequence[str] = (),
    hinted_source: str = "",
    hinted_delta: str = "",
) -> Optional[Dict[str, Any]]:
    """Delta-only design for one derived main, even after a previous run copied the source.

    A real main environment name is not rewritten. Confirmation is the derived-main
    mark, a framing state row, an angle child of that derived main, an explicit
    hint, or the name `{已有主环境}_{状态}`.
    """
    candidates = _candidate_environment_names(names)
    if not candidates:
        return None
    mains = _reusable_main_names(entities)
    hint_source = _clean(hinted_source)
    hint_delta = _clean(hinted_delta)
    marked = match_derived_main_entity(entities, candidates)
    chosen = ""
    source = ""
    delta = ""
    if marked is not None:
        chosen = _clean(getattr(marked, "name", ""))
        attrs = _entity_custom_attributes(marked)
        prompt = str(getattr(marked, "generation_prompt_cn", "") or "")
        logic = _entity_logic_text(marked)
        source = (
            hint_source
            or _clean(attrs.get("source_main_environment"))
            or _labeled_derived_main_field("source", prompt)
            or _labeled_derived_main_field("source", logic)
        )
        main_env = _clean(attrs.get("main_environment"))
        if not source and main_env and main_env != chosen:
            source = main_env
        frame_source, frame_delta = derived_main_state_from_framing(framing_texts, chosen)
        child_source, child_delta = _state_from_angle_children(entities, chosen)
        source = source or frame_source or child_source or _source_from_derived_name(chosen, mains)
        delta = _join_unique_deltas([
            hint_delta,
            attrs.get("state_delta"),
            _labeled_derived_main_field("delta", prompt),
            _labeled_derived_main_field("delta", logic),
            frame_delta,
            child_delta,
        ])
    if not chosen:
        for name in candidates:
            frame_source, frame_delta = derived_main_state_from_framing(framing_texts, name)
            child_source, child_delta = _state_from_angle_children(entities, name)
            prefix = _source_from_derived_name(name, mains)
            hinted = hint_source if hint_source and name.startswith(f"{hint_source}_") else ""
            same = _entity_named(entities, name)
            prompt = str(getattr(same, "generation_prompt_cn", "") or "") if same is not None else ""
            logic = _entity_logic_text(same) if same is not None else ""
            marked_source = _labeled_derived_main_field("source", prompt) or _labeled_derived_main_field("source", logic)
            picked = hinted or frame_source or child_source or marked_source or prefix
            listed_as_main = any(_clean(main).lower() == name.lower() for main in mains)
            if listed_as_main and not prefix and not (frame_source or child_source or hinted or marked_source):
                continue
            if not picked or picked == name:
                continue
            chosen = name
            source = picked
            delta = _join_unique_deltas([
                hint_delta,
                frame_delta,
                child_delta,
                _labeled_derived_main_field("delta", prompt),
                _labeled_derived_main_field("delta", logic),
                _entity_custom_attributes(same).get("state_delta") if same is not None else "",
            ])
            break
    if not chosen or not source or source == chosen:
        return None
    entity = marked if marked is not None and _clean(getattr(marked, "name", "")) == chosen else _entity_named(entities, chosen)
    if entity is not None and _clean(getattr(entity, "name", "")) == source and source != chosen:
        entity = None
    return derived_main_design_subjects(entity, name=chosen, source=source, delta=delta)


def build_derived_main_environment_item(
    *,
    name: str,
    source: str,
    delta: str,
) -> Dict[str, Any]:
    """One new main environment, generated from another main's four-grid."""
    clean_name = _clean(name)
    clean_source = _clean(source)
    clean_delta = _clean(delta) or "无"
    prompt = DERIVED_MAIN_PROMPT.format(name=clean_name, source=clean_source, delta=clean_delta)
    return {
        "name": clean_name,
        "name_en": clean_name,
        "base_name_en": clean_source,
        "atmosphere": f"Derived main from {clean_source}",
        "visual_params": "DerivedMain/Quad",
        "description_cn": "",
        "generation_prompt_cn": prompt,
        "generation_prompt_en": "",
        "negative_prompt_en": (
            "people, person, human, single quadrant only, cropped one cell, "
            "different room per cell, inconsistent change across panels"
        ),
        "anchor_description": "",
        "visual_dependencies": [f"ENV:[{clean_source}]"],
        "dependency_strategy": {
            "type": "Type A",
            "logic": (
                f"衍生主环境={clean_name}。被依赖主环境={clean_source}。"
                f"状态Delta={clean_delta}。四格对同一主体的相关内容一起改。"
            ),
        },
        "custom_attributes": {
            "source": SOURCE_FLAG,
            "derived_kind": "derived_main",
            "main_environment": clean_source,
            "source_main_environment": clean_source,
            "derived_main_environment": clean_name,
            "state_delta": clean_delta if clean_delta != "无" else "",
        },
    }


def group_derived_environment_jsons(
    items: Sequence[Dict[str, Any]],
    *,
    main_prompts: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    """One JSON string per main environment, environments[] = derived rows only."""
    prompts = main_prompts or {}
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    pending_derived_mains: Dict[str, Dict[str, Any]] = {}

    def _prompt_for(name: str) -> str:
        if not name:
            return ""
        if name in prompts:
            return prompts[name]
        lowered = name.lower()
        for key, value in prompts.items():
            if _clean(key).lower() == lowered:
                return value
        return ""

    for item in items or []:
        raw = item or {}
        main_name = _clean(raw.get("main") or raw.get("所属主环境")) or _main_from_name(_clean(raw.get("name")))
        payload = build_derived_environment_item(item, main_prompt=_prompt_for(main_name))
        attrs_for_group = payload.get("custom_attributes") or {}
        if attrs_for_group.get("derived_from_state"):
            main = _clean(attrs_for_group.get("source_main_environment"))
        else:
            main = ""
        main = main or _clean(payload.get("base_name_en")) or _clean(attrs_for_group.get("main_environment"))
        if not main or not payload.get("name"):
            continue
        bucket = grouped.setdefault(main, [])
        if any(_clean(existing.get("name")) == _clean(payload.get("name")) for existing in bucket):
            continue
        bucket.append(payload)
        attrs = payload.get("custom_attributes") or {}
        derived_name = _clean(attrs.get("derived_main_environment"))
        if attrs.get("derived_from_state") and derived_name:
            slot = pending_derived_mains.setdefault(
                derived_name,
                {
                    "name": derived_name,
                    "source": _clean(attrs.get("source_main_environment")) or main,
                    "group": main,
                    "deltas": [],
                },
            )
            delta = _clean(attrs.get("state_delta"))
            if delta and delta not in slot["deltas"]:
                slot["deltas"].append(delta)
    for derived_name, slot in pending_derived_mains.items():
        bucket = grouped.setdefault(slot["group"], [])
        if any(_clean(existing.get("name")) == derived_name for existing in bucket):
            continue
        bucket.append(
            build_derived_main_environment_item(
                name=derived_name,
                source=slot["source"],
                delta="；".join(slot["deltas"]),
            )
        )
    result: List[Dict[str, Any]] = []
    for main, rows in grouped.items():
        rows.sort(key=lambda row: (
            int((row.get("custom_attributes") or {}).get("view_angle_from_main") or 0),
            _clean(row.get("name")),
        ))
        body = {"environments": rows}
        result.append(
            {
                "main_environment": main,
                "count": len(rows),
                "json": json.dumps(body, ensure_ascii=False, indent=2),
                "payload": body,
            }
        )
    return result


def collect_derived_environment_jsons(
    text: str,
    *,
    main_prompts: Optional[Dict[str, str]] = None,
) -> List[Dict[str, Any]]:
    return group_derived_environment_jsons(
        parse_derived_env_extract_items(text),
        main_prompts=main_prompts,
    )


def _angle_text(value: Any) -> str:
    if value is None or value == "":
        return ""
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return str(value).strip()


def format_derived_env_info_line(
    name: str,
    *,
    main: str = "",
    background: str = "",
    frame_left: str = "",
    frame_right: str = "",
    offscreen: str = "",
    view_angle: Any = None,
    visible_whitelist: str = "",
    invisible: str = "",
) -> str:
    """One derived-ENV row: visible subjects + offscreen subjects for staging."""
    parts = [f"ENV:[{_clean(name)}]"]
    main_name = _clean(main)
    if main_name:
        parts.append(f"所属主环境=ENV:[{main_name}]")
    angle = _angle_text(view_angle)
    if angle:
        parts.append(f"view_angle_from_main={angle}")
    if _clean(background):
        parts.append(f"背景={_clean(background)}")
    if _clean(frame_left):
        parts.append(f"画左={_clean(frame_left)}")
    if _clean(frame_right):
        parts.append(f"画右={_clean(frame_right)}")
    whitelist = _clean(visible_whitelist)
    if whitelist:
        parts.append(f"可见内容白名单={whitelist}")
    off = format_offscreen_anchor(offscreen)
    if off:
        parts.append(f"画外={off}")
    hidden = _clean(invisible)
    if hidden:
        parts.append(f"不可见内容={hidden}")
    return "｜".join(parts)


def derived_env_info_fields_from_mapping(item: Dict[str, Any]) -> Dict[str, Any]:
    view_angle = item.get("view_angle_from_main")
    if view_angle is None:
        view_angle = item.get("angle")
    if view_angle is None:
        view_angle = item.get("view_angle")
    return {
        "name": _clean(item.get("name")),
        "main": _clean(item.get("main") or item.get("所属主环境") or item.get("main_environment")),
        "background": _clean(item.get("background") or item.get("背景")),
        "frame_left": _clean(item.get("frame_left") or item.get("画左")),
        "frame_right": _clean(item.get("frame_right") or item.get("画右")),
        "offscreen": _strip_offscreen_mark(item.get("offscreen") or item.get("画外")),
        "visible_whitelist": _clean(
            item.get("visible_whitelist") or item.get("可见内容白名单")
        ),
        "invisible": _clean(item.get("invisible") or item.get("不可见内容")),
        "view_angle": view_angle,
    }


def derived_env_info_fields_from_entity(ent: Any, *, fallback_main: str = "") -> Dict[str, Any]:
    attrs = getattr(ent, "custom_attributes", None)
    if not isinstance(attrs, dict):
        attrs = {}
    return {
        "name": _clean(getattr(ent, "name", None) or getattr(ent, "name_en", None)),
        "main": _clean(
            attrs.get("main_environment")
            or attrs.get("所属主环境")
            or getattr(ent, "base_name_en", None)
            or fallback_main
        ),
        "background": _clean(attrs.get("background") or attrs.get("背景")),
        "frame_left": _clean(attrs.get("frame_left") or attrs.get("画左")),
        "frame_right": _clean(attrs.get("frame_right") or attrs.get("画右")),
        "offscreen": _strip_offscreen_mark(attrs.get("offscreen") or attrs.get("画外")),
        "visible_whitelist": _clean(
            attrs.get("visible_whitelist") or attrs.get("可见内容白名单")
        ),
        "invisible": _clean(attrs.get("invisible") or attrs.get("不可见内容")),
        "view_angle": attrs.get("view_angle_from_main"),
    }


def build_derived_env_info_block(
    rows: Sequence[Dict[str, Any]],
    *,
    heading: str = "【衍生环境信息】",
) -> str:
    lines: List[str] = []
    seen: Set[str] = set()
    for row in rows:
        fields = derived_env_info_fields_from_mapping(row)
        name = _clean(fields.get("name"))
        if not name or name in seen:
            continue
        main = _clean(fields.get("main"))
        background = _clean(fields.get("background"))
        frame_left = _clean(fields.get("frame_left"))
        frame_right = _clean(fields.get("frame_right"))
        offscreen = _clean(fields.get("offscreen"))
        whitelist = _clean(fields.get("visible_whitelist"))
        invisible = _clean(fields.get("invisible"))
        if not (main or background or frame_left or frame_right or offscreen or whitelist or invisible):
            continue
        seen.add(name)
        lines.append(
            format_derived_env_info_line(
                name,
                main=main,
                background=background,
                frame_left=frame_left,
                frame_right=frame_right,
                offscreen=offscreen,
                view_angle=fields.get("view_angle"),
                visible_whitelist=whitelist,
                invisible=invisible,
            )
        )
    if not lines:
        return ""
    return (
        f"{heading}\n"
        "本块由现场编排 [DERIVED_ENV_EXTRACT_START] 裁出，供建置与入戏判断本角可见性。切角须改查新 ENV。\n"
        "可见环境主体=该行背景、画左、画右、可见内容白名单。不可见环境主体=该行画外、不可见内容。\n"
        "挂靠的角色与道具：锚落在不可见环境主体上，且距锚为贴身或一臂 → 暂不可见，不进建置，不改锚。"
        "离挂靠较远或体量伸出仍可见，锚名仍用原具名。"
        "挂靠改到另一具，只当该角色明确移动离开上一具挂靠物。切角或挂靠不可见都不改锚。"
        "角色目光或身体朝向落在不可见主体上，建置写成面向镜头，不改锚。所对主体仍可见则仍写该主体名。\n"
        + "\n".join(lines)
    )


def build_derived_env_frame_anchor_injection(text: str) -> str:
    """Compact derived-ENV table for staging: 所属主环境 + 背景/画左/画右 + 画外（不可见）."""
    return build_derived_env_info_block(
        parse_derived_env_extract_items(text),
        heading="【衍生环境画幅锚】",
    )


def build_derived_env_info_injection_from_entities(
    entities: Sequence[Any],
    *,
    main_by_name: Optional[Dict[str, str]] = None,
    heading: str = "【衍生环境信息】",
) -> str:
    """Same contract as framing extract, built from persisted ENV entities."""
    rows: List[Dict[str, Any]] = []
    for ent in entities:
        name = _clean(getattr(ent, "name", None) or getattr(ent, "name_en", None))
        fallback = ""
        if main_by_name and name:
            fallback = _clean(main_by_name.get(name))
        rows.append(derived_env_info_fields_from_entity(ent, fallback_main=fallback))
    return build_derived_env_info_block(rows, heading=heading)


_DERIVED_ENV_SECTION_PATTERN = re.compile(
    r"(?:\r?\n)?────【衍生环境】────(?P<body>.*?)(?=(?:\r?\n\[ENV_BLOCK_END)|(?:\r?\n────【)|$)",
    re.DOTALL,
)
_DERIVED_ENV_BACKTICK_NAME_PATTERN = re.compile(r"`([^`\n]+)`")
_DERIVED_ENV_DEGREE_LINE_PATTERN = re.compile(
    r"^\s*[-*]\s*(\d+\s*度[^\s`：:｜|,，]+)",
    re.MULTILINE,
)
_MAIN_ENV_LINE_PATTERN = re.compile(r"(?m)^[ \t]*【主环境】[ \t]*(.+?)\s*$")
_OWNING_MAIN_ENV_PATTERN = re.compile(r"所属主环境\s*=\s*([^\s｜|\r\n]+)")
_DERIVED_ENV_NAME_PATTERN = re.compile(r"^\d+\s*度")
_SCENE_DERIVED_ENV_HEADER_PATTERN = re.compile(
    r"【本场衍生环境名】\s*([^\r\n]+)"
)
_DERIVED_ENV_SIGNAL_PATTERN = re.compile(
    r"\[DERIVED_ENV|【本场衍生环境名】|────【衍生环境】────",
    re.IGNORECASE,
)
_DUPLICATE_DERIVED_ENV_BULLET = re.compile(
    r"^[ \t]*[-*][ \t]+`?\d+\s*度[^:\n：]*[`：:].+$",
    re.MULTILINE,
)


def collapse_duplicate_derived_environment_sections(text: str) -> str:
    """Keep the extract block as the only derived-env body; drop the old bullet table."""
    source = str(text or "")
    if not source.strip():
        return source
    has_extract = bool(
        DERIVED_ENV_EXTRACT_BLOCK_PATTERN.search(source)
        or re.search(r"^\s*\[DERIVED_ENV\]\s+", source, re.MULTILINE)
    )
    if not has_extract:
        return source
    cleaned = _DUPLICATE_DERIVED_ENV_BULLET.sub("", source)
    return re.sub(r"\n{3,}", "\n\n", cleaned)


def _normalize_env_name_key(value: str) -> str:
    return re.sub(r"[\s_*`'\"“”‘’]+", "", str(value or "")).lower()


def _main_environment_name_keys(text: str) -> Set[str]:
    keys: Set[str] = set()
    for match in _MAIN_ENV_LINE_PATTERN.finditer(text):
        cleaned = _clean(re.split(r"[｜|]", match.group(1) or "", maxsplit=1)[0])
        key = _normalize_env_name_key(cleaned)
        if key:
            keys.add(key)
    for match in _OWNING_MAIN_ENV_PATTERN.finditer(text):
        key = _normalize_env_name_key(match.group(1) or "")
        if key:
            keys.add(key)
    return keys


def extract_derived_environment_names_from_scene_text(scene_text: str) -> str:
    """Collect this scene's derived ENV names only (never bare main-environment names).

    Sources: 【本场衍生环境名】 / [DERIVED_ENV:…] / extract block / 【衍生环境】 bullets.
    Names are joined with Chinese comma `，`.
    """
    text = str(scene_text or "")
    if not text.strip():
        return ""

    names: List[str] = []
    seen: Set[str] = set()
    main_keys = _main_environment_name_keys(text)

    def _add(raw_name: str) -> None:
        cleaned = unwrap_typed_environment_name(raw_name)
        cleaned = re.split(r"[｜|]", cleaned, maxsplit=1)[0].strip()
        cleaned = re.sub(r"^(名称|环境名|环境|ENV)\s*[=：:]\s*", "", cleaned).strip()
        cleaned = strip_bilingual_name_aliases(unwrap_typed_environment_name(cleaned))
        if not cleaned or cleaned.startswith("─") or cleaned.startswith("-"):
            return
        if not _DERIVED_ENV_NAME_PATTERN.match(cleaned):
            return
        cleaned = canonicalize_derived_environment_name(cleaned)
        normalized = _normalize_env_name_key(cleaned)
        if normalized in {"none", "null", "nil", "n/a", "na", "无", "空"}:
            return
        if normalized in main_keys:
            return
        if not cleaned or normalized in seen:
            return
        seen.add(normalized)
        names.append(cleaned)

    for item in parse_derived_env_extract_items(text):
        _add(item.get("name"))

    header_match = _SCENE_DERIVED_ENV_HEADER_PATTERN.search(text)
    if header_match:
        for part in re.split(r"[,，;；、/／]+", header_match.group(1) or ""):
            _add(part)

    section = _DERIVED_ENV_SECTION_PATTERN.search(text)
    if section:
        body = str(section.group("body") or "")
        for match in _DERIVED_ENV_BACKTICK_NAME_PATTERN.finditer(body):
            _add(match.group(1))
        for match in _DERIVED_ENV_DEGREE_LINE_PATTERN.finditer(body):
            _add(match.group(1))

    return "，".join(names)


_DERIVED_NAME_TOKEN_PATTERN = re.compile(r"\d+\s*度[^\s`：:｜|,，\[\]\r\n]+")
_ENGLISH_BEAT_ENV_TOKEN_PATTERN = re.compile(
    r"\d+\s*deg(?:rees?)?\s+(?:Beat|文戏|原文)\s*[:：][^`｜|\r\n\[\]]+",
    re.IGNORECASE,
)
_CURRENT_ENV_FIELD_PATTERN = re.compile(r"(当前环境=)([^｜|\r\n]+)")
_PLAN_ENV_FIELD_PATTERN = re.compile(
    r"(?<!选择证据=)(?<!选择证据＝)(\bENV\s*[:：=＝]\s*)([^｜|\r\n`\[\]]+)"
)


_MAIN_ENV_INLINE_PATTERN = re.compile(r"【主环境】[ \t]*([^｜|\r\n─]+)")


def _scene_main_names(text: str) -> List[str]:
    names: List[str] = []
    seen: Set[str] = set()
    for pattern in (_MAIN_ENV_LINE_PATTERN, _MAIN_ENV_INLINE_PATTERN):
        for match in pattern.finditer(text):
            cleaned = _clean(re.split(r"[｜|]", match.group(1) or "", maxsplit=1)[0])
            key = _normalize_env_name_key(cleaned)
            if cleaned and key not in seen:
                seen.add(key)
                names.append(cleaned)
    for match in _OWNING_MAIN_ENV_PATTERN.finditer(text):
        cleaned = _clean(match.group(1) or "")
        key = _normalize_env_name_key(cleaned)
        if cleaned and key not in seen:
            seen.add(key)
            names.append(cleaned)
    return names


def rewrite_merged_derived_environment_names(text: str) -> str:
    """Rewrite usage/shot-size aliases and leaked Beat: titles to `{N}度{主}`."""
    source = str(text or "")
    if not source.strip():
        return source
    default_main = (_scene_main_names(source) or [""])[0]

    def _canon(raw: str, line_main: str = "") -> str:
        extra = {"main": line_main or default_main}
        canonical = canonicalize_derived_environment_name(raw, extra)
        if canonical:
            return canonical
        angle, rest = _split_degree_prefix(raw)
        if (line_main or default_main) and (
            _is_evidence_or_beat_title(raw) or _is_evidence_or_beat_title(rest)
        ):
            resolved = angle if angle in GRID_BY_ANGLE else 0
            return f"{int(resolved)}度{line_main or default_main}"
        return raw

    def _repl_extract_line(match: re.Match) -> str:
        raw_line = match.group(0)
        fields = _parse_field_line(match.group(1))
        name = fields.get("名称") or fields.get("name") or ""
        main = fields.get("所属主环境") or fields.get("main") or default_main
        canon = _canon(name, main)
        if name and canon and canon != name:
            return raw_line.replace(name, canon, 1)
        return raw_line

    source = DERIVED_ENV_LINE_PATTERN.sub(_repl_extract_line, source)
    source = DERIVED_ENV_TAG_PATTERN.sub(
        lambda match: f"[DERIVED_ENV:{_canon(match.group(1))}]",
        source,
    )
    def _repl_current_env(match: re.Match) -> str:
        raw = str(match.group(2) or "").strip()
        wrapped = bool(re.match(r"ENV\s*:\s*\[", raw, re.IGNORECASE))
        canon = _canon(raw)
        if wrapped and canon and not re.match(r"ENV\s*:", canon, re.IGNORECASE):
            return f"{match.group(1)}ENV:[{canon}]"
        return f"{match.group(1)}{canon}"

    source = _CURRENT_ENV_FIELD_PATTERN.sub(_repl_current_env, source)
    source = _PLAN_ENV_FIELD_PATTERN.sub(
        lambda match: f"{match.group(1)}{_canon(match.group(2))}",
        source,
    )
    source = _TYPED_ENV_NAME_IN_TEXT_PATTERN.sub(
        lambda match: f"ENV:[{_canon(match.group(1))}]",
        source,
    )

    replacements: Dict[str, str] = {}
    for pattern in (_DERIVED_NAME_TOKEN_PATTERN, _ENGLISH_BEAT_ENV_TOKEN_PATTERN):
        for match in pattern.finditer(source):
            raw = _clean(match.group(0))
            if not raw:
                continue
            canonical = _canon(raw)
            if canonical and canonical != raw:
                replacements[raw] = canonical
    for raw in sorted(replacements, key=len, reverse=True):
        source = source.replace(raw, replacements[raw])
    return source


_QUAD_FINAL_MARKERS = (
    "【六面一次】",
    "【四向拼图】",
    "[0度格-左上",
    "[90度格-右上",
    "[180度格-左下",
    "[270度格-右下",
)


_QUAD_CELL_MARKERS = (
    "【四向拼图】",
    "[0度格-左上",
    "[90度格-右上",
    "[180度格-左下",
    "[270度格-右下",
)


def missing_quad_cell_markers(prompt: str) -> List[str]:
    """Markers the four-grid image prompt still lacks. The opening is not one of them."""
    text = str(prompt or "")
    return [marker for marker in _QUAD_CELL_MARKERS if marker not in text]


def quad_cells_prompt_ready(prompt: str) -> bool:
    """True when the skill output is the four canvas cells, with or without the opening."""
    text = str(prompt or "")
    if quad_prompt_cut_off(text):
        return False
    return not missing_quad_cell_markers(text)


_UNCLOSED_SUBJECT_REF_RE = re.compile(r"\[@[^\]]*$")


def quad_prompt_cut_off(prompt: str) -> bool:
    """The four-grid text stopped inside a subject name, before the closing bracket."""
    return bool(_UNCLOSED_SUBJECT_REF_RE.search(str(prompt or "").rstrip()))


def _quad_response_body(text: str) -> str:
    """Fence body when the model wrapped the JSON, including a fence that never closed."""
    source = re.sub(r"<think>[\s\S]*?</think>", "", str(text or ""), flags=re.IGNORECASE).strip()
    if "```" not in source:
        return source
    positions: List[int] = []
    cursor = 0
    while True:
        found = source.find("```", cursor)
        if found < 0:
            break
        positions.append(found)
        cursor = found + 3
    if not positions:
        return source
    if len(positions) % 2 == 0:
        body = source[positions[-2] + 3 : positions[-1]]
    else:
        body = source[positions[-1] + 3 :]
    return re.sub(r"^\s*json\b", "", body, count=1, flags=re.IGNORECASE).strip()


def _json_envelope_unclosed(text: str) -> bool:
    """True when a JSON object was started and a string or brace is still open."""
    source = str(text or "")
    start = source.find("{")
    if start < 0:
        return False
    depth = 0
    in_str = False
    escape = False
    for ch in source[start:]:
        if in_str:
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
    return in_str or depth != 0


def quad_response_cut_off(text: str) -> bool:
    """True when this four-grid answer stopped before its envelope closed.

    Appending the next tokens can finish it. A closed JSON object whose prompt
    was already cut inside a name is not this case: nothing appended after the
    final brace repairs that name.
    """
    body = _quad_response_body(text).rstrip()
    if not body:
        return False
    started = (
        "【四向拼图】" in body
        or '"environments"' in body
        or "[0度格-左上" in body
    )
    if not started:
        return False
    if _json_envelope_unclosed(body):
        return True
    # A finished JSON object ends on } or ]. A name cut inside that object is
    # repaired by rejecting the item, not by writing more after the brace.
    if body.endswith("}") or body.endswith("]"):
        return False
    return quad_prompt_cut_off(body)


def missing_main_environment_quad_markers(prompt: str) -> List[str]:
    """Markers a stored main-env prompt still lacks. Storage keeps the opening plus the cells."""
    text = str(prompt or "")
    return [marker for marker in _QUAD_FINAL_MARKERS if marker not in text]


def main_environment_quad_prompt_ready(prompt: str) -> bool:
    """True when a stored main-env prompt keeps the opening and the four grid cells."""
    return not missing_main_environment_quad_markers(prompt)


_DRAFT_WRAPPER_RE = re.compile(r"^【/?主环境设计稿】[^\n]*\n?", re.MULTILINE)


def strip_main_environment_draft_wrapper(text: str) -> str:
    """Drop the quad-skill input label if a model echoed it into the stored prompt."""
    return _DRAFT_WRAPPER_RE.sub("", str(text or "")).strip()


MAIN_ENVIRONMENT_OPENING_ATTR = "main_environment_opening"
_OPENING_MARKS = ("【定位】", "【六面一次】", "【构图】", "【北壁】")
_DESIGN_BLOCK_RE = re.compile(
    r"【主环境设计稿】([^\n]+)\n(.*?)【/主环境设计稿】",
    re.DOTALL,
)


_KEEP_IN_CHINESE_PROMPT = ("主体外形", "色彩说明")
_SECTION_RE = re.compile(
    r"【(定位|主体外形|六面一次|北壁|东壁|南壁|西壁|中区|光学说明|色彩说明|构图|四向拼图)】"
)


def _quad_only_prompt(prompt: str) -> str:
    """The four cells, without any opening echoed in front."""
    text = strip_main_environment_draft_wrapper(prompt)
    quad_at = text.find("【四向拼图】")
    if quad_at < 0:
        return ""
    return text[quad_at:].strip()


def _marked_section(text: str, name: str) -> str:
    """One bracket section, from its title up to the next known section."""
    body = strip_main_environment_draft_wrapper(text)
    marks = list(_SECTION_RE.finditer(body))
    for index, match in enumerate(marks):
        if match.group(1) != name:
            continue
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        return body[match.start():end].strip()
    return ""


def _looks_like_environment_opening(text: str) -> bool:
    body = strip_main_environment_draft_wrapper(text)
    quad_at = body.find("【四向拼图】")
    if quad_at >= 0:
        body = body[:quad_at]
    body = body.strip()
    return bool(body) and any(mark in body for mark in _OPENING_MARKS)


def _opening_body(text: str) -> str:
    body = strip_main_environment_draft_wrapper(text)
    quad_at = body.find("【四向拼图】")
    if quad_at >= 0:
        body = body[:quad_at]
    return body.strip()


_FULL_OPENING_MARKS = ("【六面一次】", "【北壁】", "【光学说明】", "【构图】")


def _full_opening_body(text: str) -> str:
    """Design draft through 【构图】. A 定位/主体外形 prefix is not this opening."""
    body = _opening_body(text)
    if body and any(mark in body for mark in _FULL_OPENING_MARKS):
        return body
    return ""


def environment_opening_to_keep(
    existing_prompt: str,
    saved_opening: str = "",
    named_opening: str = "",
) -> str:
    """Keep one world-lock opening for the next four-grid run and for Description.

    A stored Chinese prompt that only still has 定位 and 主体外形 must not replace
    the design draft. A new prompt that itself is a full opening replaces the
    opening saved from the previous draft.
    """
    named_full = _full_opening_body(named_opening)
    if named_full:
        return named_full
    prompt_full = _full_opening_body(existing_prompt)
    saved_full = _full_opening_body(saved_opening)
    if prompt_full and prompt_full != saved_full:
        return prompt_full
    if saved_full:
        return saved_full
    if prompt_full:
        return prompt_full
    for candidate in (named_opening, existing_prompt, saved_opening):
        if _looks_like_environment_opening(candidate):
            return _opening_body(candidate)
    return ""


def extract_named_design_openings(source_text: str) -> Dict[str, str]:
    """Name → opening from the quad skill's input blocks."""
    found: Dict[str, str] = {}
    for match in _DESIGN_BLOCK_RE.finditer(str(source_text or "")):
        name = _clean(match.group(1))
        body = _opening_body(match.group(2))
        if name and _looks_like_environment_opening(body):
            found[name.lower()] = body
    return found


def list_main_environment_draft_names(source_text: str) -> List[str]:
    """Original names of every 【主环境设计稿】 block, in order."""
    names: List[str] = []
    seen: Set[str] = set()
    for match in _DESIGN_BLOCK_RE.finditer(str(source_text or "")):
        name = _clean(match.group(1))
        key = name.lower()
        if not name or key in seen:
            continue
        seen.add(key)
        names.append(name)
    return names


def _environment_name_fold(value: Any) -> str:
    from app.services.script_analysis_flow.environment_reuse import normalize_environment_name

    return normalize_environment_name(value)


def align_returned_quad_rows(
    source_text: str,
    rows: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Ready four-grid rows, named as the requested design drafts.

    A batch still needs each draft's own name, ignoring spaces and a fullwidth bar.
    One requested draft and one ready prompt are the same environment: the model
    may rename it, add a bar suffix, or prefix a degree, and the prompt still
    belongs on that one library row.
    """
    requested = list_main_environment_draft_names(source_text)
    ready: List[Dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        name = _clean(row.get("name"))
        if not name or not quad_cells_prompt_ready(row.get("generation_prompt_cn")):
            continue
        ready.append(row)
    if not requested:
        return [
            row for row in ready
            if not DEGREE_NAME_PATTERN.match(_clean(row.get("name")))
        ]

    by_fold: Dict[str, Dict[str, Any]] = {}
    for row in ready:
        name = _clean(row.get("name"))
        if DEGREE_NAME_PATTERN.match(name):
            continue
        fold = _environment_name_fold(name)
        if fold and fold not in by_fold:
            by_fold[fold] = row

    aligned: List[Dict[str, Any]] = []
    for name in requested:
        row = by_fold.get(_environment_name_fold(name))
        if row is None:
            continue
        copied = dict(row)
        copied["name"] = name
        aligned.append(copied)
    if len(requested) == 1 and len(ready) == 1 and not aligned:
        copied = dict(ready[0])
        copied["name"] = requested[0]
        aligned.append(copied)
    return aligned


def missing_requested_quad_drafts(
    source_text: str,
    rows: Sequence[Dict[str, Any]],
) -> List[str]:
    """Drafts in the request whose four-grid prompt is absent from this result."""
    covered = {_clean(row.get("name")) for row in align_returned_quad_rows(source_text, rows)}
    return [
        name for name in list_main_environment_draft_names(source_text)
        if name not in covered
    ]


def _pin_cell_quarters(quad: str) -> str:
    """Keep each cell inside its own quarter so the image model cannot enlarge the first cell."""
    lines = str(quad or "").splitlines()
    pinned: List[str] = []
    for index, line in enumerate(lines):
        pinned.append(line)
        sentence = _CELL_QUARTER.get(line.strip())
        if not sentence:
            continue
        nxt = ""
        for later in lines[index + 1:]:
            if later.strip():
                nxt = later.strip()
                break
        if "四分之一" not in nxt:
            pinned.append(sentence)
    text = "\n".join(pinned)

    def _keep_composition_inside(match: re.Match) -> str:
        sentence = match.group(1)
        if "每一格内部" in sentence:
            return sentence
        return sentence[:-1] + "。方法只在每一格内部，不把一座主体放到整张图正中。"

    return re.sub(r"(构图：方法=[^。\n]*。)", _keep_composition_inside, text, count=1)


def _strip_sheet_echo(text: str) -> str:
    cleaned = _SHEET_ECHO_RE.sub("", str(text or ""))
    return re.sub(r"\n{3,}", "\n\n", cleaned).strip()


def _with_material_legend(section: str) -> str:
    body = str(section or "").strip()
    if not body or _MATERIAL_LEGEND in body:
        return body
    title = "【主体外形】"
    if body.startswith(title):
        rest = body[len(title):].lstrip("\n")
        return f"{title}\n{_MATERIAL_LEGEND}\n{rest}".rstrip()
    return f"{title}\n{_MATERIAL_LEGEND}\n{body}"


_COLOR_LEAK_WORDS = ("全息屏", "指示灯", "绿植", "盆栽", "台灯", "笔筒", "笔记本电脑", "笔记本", "电脑")


def _strip_depth_clauses(section: str) -> str:
    body = str(section or "")
    cleaned = _DEPTH_CLAUSE_RE.sub("", body)
    cleaned = re.sub(r"[｜]{2,}", "｜", cleaned)
    cleaned = re.sub(r"｜\s*(?=\n|$)", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _strip_unlisted_color_props(section: str, subjects: str) -> str:
    """Drop color-note names the image model draws when they are not registered subjects."""
    text = str(section or "")
    listed = str(subjects or "")

    def _at_name(match: re.Match) -> str:
        name = match.group(1)
        return match.group(0) if name and name in listed else ""

    text = re.sub(r"@([^\s｜，。；]+)", _at_name, text)
    for word in _COLOR_LEAK_WORDS:
        if word not in listed:
            text = text.replace(word, "")
    text = re.sub(r"[与和]{2,}", "与", text)
    text = re.sub(r"＠", "", text)
    return text.strip()


def compose_stored_quad_prompt(
    existing_prompt: str,
    returned_prompt: str,
    named_opening: str = "",
) -> str:
    """Image prompt is the fill sentence, the four cells, then the material sheet and color.

    【定位】 stays in the design draft and does not enter this prompt. Depth-layer
    clauses stay out of 【色彩说明】. Wall sections stay out. Appearance is copied
    from the design draft, not rewritten from the four cells.
    """
    draft_sources = (named_opening, existing_prompt)
    sections: Dict[str, str] = {}
    for name in _KEEP_IN_CHINESE_PROMPT:
        section = ""
        for source in draft_sources:
            section = _marked_section(source, name)
            if section:
                break
        if not section:
            section = _marked_section(returned_prompt, name)
        if name == "主体外形":
            section = _with_material_legend(section)
        elif name == "色彩说明":
            section = _strip_depth_clauses(section)
        if section:
            sections[name] = section
    subjects = sections.get("主体外形", "").replace(_MATERIAL_LEGEND, "")
    if sections.get("色彩说明"):
        sections["色彩说明"] = _strip_unlisted_color_props(sections["色彩说明"], subjects)
    quad = _pin_cell_quarters(_strip_sheet_echo(_quad_only_prompt(returned_prompt)))
    parts: List[str] = []
    if quad:
        parts.append(quad)
    for name in _KEEP_IN_CHINESE_PROMPT:
        if sections.get(name):
            parts.append(sections[name])
    text = "\n\n".join(parts).strip()
    if not text:
        return ""
    if text.startswith(QUAD_SHEET_SENTENCE):
        return text
    return f"{QUAD_SHEET_SENTENCE}\n\n{text}"


def format_main_environment_quad_apply_failure(
    named_rows: Sequence[Dict[str, Any]],
    applied: Optional[Dict[str, Any]] = None,
) -> str:
    """One readable report: which main env failed, and whether the prompt or the library row is the gap."""
    rows = [row for row in (named_rows or []) if isinstance(row, dict)]
    if not rows:
        return "四宫格未写回：结果里没有可写回的主环境。"
    applied = applied if isinstance(applied, dict) else {}
    incomplete: List[str] = []
    ready_count = 0
    for row in rows:
        name = _clean(row.get("name")) or "(未命名)"
        missing_markers = missing_quad_cell_markers(row.get("generation_prompt_cn"))
        if not missing_markers:
            ready_count += 1
            continue
        incomplete.append(f"{name}缺{'、'.join(missing_markers)}")
    updated = [str(item).strip() for item in (applied.get("updated") or []) if str(item).strip()]
    missing_entities = [str(item).strip() for item in (applied.get("missing") or []) if str(item).strip()]
    skipped = [str(item).strip() for item in (applied.get("skipped") or []) if str(item).strip()]
    parts = [
        f"四宫格未写回全部主环境。主环境{len(rows)}条，提示词合格{ready_count}条，已写入{len(updated)}条。"
    ]
    if incomplete:
        shown = incomplete[:8]
        tail = f"；另有{len(incomplete) - len(shown)}条" if len(incomplete) > len(shown) else ""
        parts.append(f"提示词缺标记：{'；'.join(shown)}{tail}。")
    if missing_entities:
        shown_names = missing_entities[:8]
        tail = f"等{len(missing_entities)}条" if len(missing_entities) > len(shown_names) else ""
        parts.append(f"库中无同名环境：{'、'.join(shown_names)}{tail}。")
    if skipped:
        shown_skipped = skipped[:8]
        tail = f"等{len(skipped)}条" if len(skipped) > len(shown_skipped) else ""
        parts.append(f"已找到但未写入：{'、'.join(shown_skipped)}{tail}。")
    return "".join(parts)


def _opening_for_quad_name(openings: Optional[Dict[str, str]], name: str) -> str:
    if not isinstance(openings, dict):
        return ""
    direct = str(openings.get(_clean(name).lower()) or "").strip()
    if direct:
        return direct
    wanted = _environment_name_fold(name)
    if not wanted:
        return ""
    for key, value in openings.items():
        body = str(value or "").strip()
        if body and _environment_name_fold(key) == wanted:
            return body
    return ""


def _match_quad_environment_entity(entities: Sequence[Any], name: str) -> Any:
    """Library main environment for this draft.

    Exact spelling wins. Otherwise one row whose name folds the same way as
    staging (spaces and a fullwidth bar) is the same place. Two folded hits
    stay unmatched so a batch cannot guess.
    """
    wanted_exact = _clean(name).lower()
    wanted_fold = _environment_name_fold(name)
    exact: List[Any] = []
    folded: List[Any] = []
    for entity in entities or []:
        labels = [
            _clean(getattr(entity, "name", "")),
            _clean(getattr(entity, "name_en", "")),
        ]
        if any(DEGREE_NAME_PATTERN.match(label) for label in labels if label):
            continue
        if wanted_exact and any(label.lower() == wanted_exact for label in labels if label):
            exact.append(entity)
            continue
        if wanted_fold and any(_environment_name_fold(label) == wanted_fold for label in labels if label):
            folded.append(entity)
    if exact:
        return exact[0]
    if len(folded) == 1:
        return folded[0]
    return None


def apply_main_environment_quad_prompts(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    rows: Sequence[Dict[str, Any]],
    openings: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Write the final four-grid prompt onto existing main-environment rows."""
    updated: List[str] = []
    missing: List[str] = []
    skipped: List[str] = []
    candidates = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(project_id),
            Entity.episode_id == int(episode_id),
            _active_entity_clause(),
            func.lower(func.trim(func.coalesce(Entity.type, ""))) == "environment",
        )
        .all()
    )
    claimed: Set[int] = set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        name = _clean(row.get("name"))
        prompt = str(row.get("generation_prompt_cn") or "").strip()
        if not name:
            continue
        if DEGREE_NAME_PATTERN.match(name) or not quad_cells_prompt_ready(prompt):
            skipped.append(name or "")
            continue
        existing = _match_quad_environment_entity(
            [entity for entity in candidates if id(entity) not in claimed],
            name,
        )
        if existing is None:
            missing.append(name)
            continue
        attrs = dict(existing.custom_attributes) if isinstance(existing.custom_attributes, dict) else {}
        if resolve_derived_main_design_payload(candidates, [name]) is not None:
            skipped.append(name)
            continue
        named_opening = _opening_for_quad_name(openings, name)
        stored = compose_stored_quad_prompt(existing.generation_prompt_cn, prompt, named_opening)
        if not quad_cells_prompt_ready(stored):
            skipped.append(name)
            continue
        opening = environment_opening_to_keep(
            existing.generation_prompt_cn,
            str(attrs.get(MAIN_ENVIRONMENT_OPENING_ATTR) or ""),
            named_opening,
        )
        previous_prompt = str(existing.generation_prompt_cn or "")
        previous_opening = str(attrs.get(MAIN_ENVIRONMENT_OPENING_ATTR) or "")
        if opening:
            attrs[MAIN_ENVIRONMENT_OPENING_ATTR] = opening
            existing.description = opening
        if stored != previous_prompt or str(attrs.get(MAIN_ENVIRONMENT_OPENING_ATTR) or "") != previous_opening:
            from app.services.script_analysis_flow.layout_style_control import drop_layout_pictures

            drop_layout_pictures(attrs, opening=opening or previous_opening)
            if opening:
                attrs[MAIN_ENVIRONMENT_OPENING_ATTR] = opening
        existing.custom_attributes = attrs
        existing.generation_prompt_cn = stored
        claimed.add(id(existing))
        updated.append(str(getattr(existing, "name", "") or "").strip() or name)
    return {"updated": updated, "missing": missing, "skipped": skipped}


def _upsert_environment_entity(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    payload: Dict[str, Any],
    force_overwrite: bool = False,
) -> Tuple[str, int]:
    name = _clean(payload.get("name"))
    name_en = _clean(payload.get("name_en"))
    candidates = {value.lower() for value in (name, name_en) if value}
    if not candidates:
        return "skipped", 0
    name_expr = func.lower(func.trim(func.coalesce(Entity.name, "")))
    name_en_expr = func.lower(func.trim(func.coalesce(Entity.name_en, "")))
    existing = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(project_id),
            Entity.episode_id == int(episode_id),
            _active_entity_clause(),
            func.lower(func.trim(func.coalesce(Entity.type, ""))) == "environment",
            or_(name_expr.in_(candidates), name_en_expr.in_(candidates)),
        )
        .first()
    )
    attrs = dict(payload.get("custom_attributes") or {})
    from app.services.promo_context import drop_promo_source_images_from_derived_env_attrs

    attrs = drop_promo_source_images_from_derived_env_attrs(attrs)
    prompt = _clean(payload.get("generation_prompt_cn"))
    deps = list(payload.get("visual_dependencies") or [])
    strategy = payload.get("dependency_strategy") or {}
    if existing is None:
        entity = Entity(
            project_id=int(project_id),
            episode_id=int(episode_id),
            name=name,
            type="environment",
            description=prompt,
            generation_prompt_cn=prompt,
            generation_prompt_en=_clean(payload.get("generation_prompt_en")),
            anchor_description=_clean(payload.get("anchor_description")),
            name_en=name_en,
            base_name_en=_clean(payload.get("base_name_en")),
            atmosphere=_clean(payload.get("atmosphere")),
            visual_params=_clean(payload.get("visual_params")),
            narrative_description=prompt,
            visual_dependencies=deps,
            dependency_strategy=strategy,
            custom_attributes=attrs,
        )
        db.add(entity)
        db.flush()
        return "created", int(entity.id)
    existing_attrs = dict(existing.custom_attributes or {}) if isinstance(existing.custom_attributes, dict) else {}
    existing_prompt = _clean(existing.generation_prompt_cn)
    can_overwrite = (
        bool(force_overwrite)
        or (not existing_prompt)
        or existing_attrs.get("source") == SOURCE_FLAG
    )
    if can_overwrite:
        existing.generation_prompt_cn = prompt
        existing.description = prompt or existing.description
        existing.narrative_description = prompt or existing.narrative_description
        existing.generation_prompt_en = _clean(payload.get("generation_prompt_en")) or existing.generation_prompt_en
        existing.anchor_description = _clean(payload.get("anchor_description")) or existing.anchor_description
        existing.name_en = name_en or existing.name_en
        existing.base_name_en = _clean(payload.get("base_name_en")) or existing.base_name_en
        existing.atmosphere = _clean(payload.get("atmosphere")) or existing.atmosphere
        existing.visual_params = _clean(payload.get("visual_params")) or existing.visual_params
        existing.visual_dependencies = deps or existing.visual_dependencies
        existing.dependency_strategy = strategy or existing.dependency_strategy
        existing_attrs.update(attrs)
        if prompt and prompt != existing_prompt:
            from app.services.script_analysis_flow.layout_style_control import drop_layout_pictures

            drop_layout_pictures(
                existing_attrs,
                opening=str(existing_attrs.get("main_environment_opening") or ""),
            )
        existing.custom_attributes = drop_promo_source_images_from_derived_env_attrs(existing_attrs)
    return "updated" if can_overwrite else "kept", int(existing.id)


def _environments_from_group(group: Dict[str, Any]) -> List[Dict[str, Any]]:
    payload = group.get("payload")
    if isinstance(payload, dict):
        rows = payload.get("environments")
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
    raw_json = group.get("json")
    if isinstance(raw_json, str) and raw_json.strip():
        try:
            parsed = json.loads(raw_json)
        except Exception:
            parsed = None
        if isinstance(parsed, dict):
            rows = parsed.get("environments")
            if isinstance(rows, list):
                return [row for row in rows if isinstance(row, dict)]
    return []


def merge_derived_environment_groups(
    existing: Sequence[Dict[str, Any]],
    incoming: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Merge by main_environment; same-name rows in a main take the incoming copy."""
    by_main: Dict[str, Dict[str, Dict[str, Any]]] = {}
    order: List[str] = []

    def _absorb(groups: Sequence[Dict[str, Any]]) -> None:
        for group in groups or []:
            if not isinstance(group, dict):
                continue
            main = _clean(group.get("main_environment"))
            if not main:
                continue
            if main not in by_main:
                by_main[main] = {}
                order.append(main)
            bucket = by_main[main]
            for row in _environments_from_group(group):
                name = _clean(row.get("name"))
                if name:
                    bucket[name] = row

    _absorb(existing)
    _absorb(incoming)
    result: List[Dict[str, Any]] = []
    for main in order:
        rows = list(by_main[main].values())
        rows.sort(
            key=lambda row: (
                int((row.get("custom_attributes") or {}).get("view_angle_from_main") or 0),
                _clean(row.get("name")),
            )
        )
        body = {"environments": rows}
        result.append(
            {
                "main_environment": main,
                "count": len(rows),
                "json": json.dumps(body, ensure_ascii=False, indent=2),
                "payload": body,
            }
        )
    return result


def persist_derived_environment_jsons(
    episode: Episode,
    groups: Sequence[Dict[str, Any]],
    *,
    replace_existing: bool = False,
) -> None:
    raw = str(getattr(episode, "ai_stage_outputs", "") or "").strip()
    try:
        obj = json.loads(raw) if raw else {"version": 1, "stages": {}}
        if not isinstance(obj, dict):
            obj = {"version": 1, "stages": {}}
    except Exception:
        obj = {"version": 1, "stages": {}}
    stages = obj.setdefault("stages", {})
    if not isinstance(stages, dict):
        stages = {}
        obj["stages"] = stages
    stage1 = stages.setdefault("stage1", {"key": "stage1", "outputs": {}})
    if not isinstance(stage1, dict):
        stage1 = {"key": "stage1", "outputs": {}}
        stages["stage1"] = stage1
    outputs = stage1.setdefault("outputs", {})
    if not isinstance(outputs, dict):
        outputs = {}
        stage1["outputs"] = outputs
    existing_groups: List[Dict[str, Any]] = []
    existing_blob = outputs.get("derived_environment_jsons")
    if (not replace_existing) and isinstance(existing_blob, dict):
        raw_content = existing_blob.get("content")
        try:
            parsed = (
                json.loads(raw_content)
                if isinstance(raw_content, str) and raw_content.strip()
                else raw_content
            )
        except Exception:
            parsed = []
        if isinstance(parsed, list):
            existing_groups = [item for item in parsed if isinstance(item, dict)]
    merged = merge_derived_environment_groups(existing_groups, groups)
    slim_groups = [
        {
            "main_environment": group.get("main_environment"),
            "count": group.get("count"),
            "json": group.get("json"),
        }
        for group in merged
    ]
    outputs["derived_environment_jsons"] = {
        "key": "derived_environment_jsons",
        "kind": "json",
        "title": "按主环境切割的衍生环境 JSON",
        "content": json.dumps(slim_groups, ensure_ascii=False, indent=2),
    }
    episode.ai_stage_outputs = json.dumps(obj, ensure_ascii=False, indent=2)


def ingest_derived_environments_from_framing(
    *,
    db: Session,
    project_id: int,
    episode_id: int,
    scene_text: str,
    force_overwrite: bool = False,
    replace_existing_groups: bool = False,
    commit: bool = True,
) -> Dict[str, Any]:
    parsed_items = parse_derived_env_extract_items(scene_text)
    main_names = {
        _clean(item.get("main") or item.get("所属主环境"))
        for item in parsed_items
        if _clean(item.get("main") or item.get("所属主环境"))
    }
    main_prompts = load_main_environment_prompts(
        db,
        project_id=int(project_id or 0),
        episode_id=int(episode_id or 0),
        names=sorted(main_names),
    )
    groups = group_derived_environment_jsons(parsed_items, main_prompts=main_prompts)
    created = 0
    updated = 0
    kept = 0
    entity_ids: List[int] = []
    if int(project_id or 0) > 0 and int(episode_id or 0) > 0:
        for group in groups:
            for row in (group.get("payload") or {}).get("environments") or []:
                action, entity_id = _upsert_environment_entity(
                    db,
                    project_id=int(project_id),
                    episode_id=int(episode_id),
                    payload=row,
                    force_overwrite=force_overwrite,
                )
                if entity_id:
                    entity_ids.append(entity_id)
                if action == "created":
                    created += 1
                elif action == "updated":
                    updated += 1
                elif action == "kept":
                    kept += 1
        episode = (
            db.query(Episode)
            .filter(Episode.id == int(episode_id), _active_episode_clause())
            .first()
        )
        if episode is not None:
            persist_derived_environment_jsons(
                episode,
                groups,
                replace_existing=replace_existing_groups,
            )
        if commit:
            db.commit()
    logger.info(
        "[derived_env_ingest] mains=%s created=%s updated=%s kept=%s episode_id=%s",
        len(groups),
        created,
        updated,
        kept,
        episode_id,
    )
    return {
        "group_count": len(groups),
        "created": created,
        "updated": updated,
        "kept": kept,
        "entity_ids": entity_ids,
        "groups": [
            {"main_environment": group.get("main_environment"), "count": group.get("count"), "json": group.get("json")}
            for group in groups
        ],
    }


def has_derived_env_signals(text: str) -> bool:
    return bool(_DERIVED_ENV_SIGNAL_PATTERN.search(str(text or "")))


def load_scene_subskill_results_map(episode: Episode) -> Dict[str, Any]:
    raw = str(getattr(episode, "ai_stage_outputs", "") or "").strip()
    try:
        obj = json.loads(raw) if raw else {}
    except Exception:
        obj = {}
    stages = obj.get("stages") if isinstance(obj, dict) else {}
    stage1 = stages.get("stage1") if isinstance(stages, dict) else {}
    outputs = stage1.get("outputs") if isinstance(stage1, dict) else {}
    slot = outputs.get("scene_subskill_results") if isinstance(outputs, dict) else {}
    content = slot.get("content") if isinstance(slot, dict) else slot
    if isinstance(content, dict):
        return content
    if isinstance(content, str) and content.strip():
        try:
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}
    return {}


def collect_framing_texts_from_results_map(
    result_map: Any,
    scene_ids: Optional[Sequence[str]] = None,
) -> List[Dict[str, str]]:
    wanted = {str(item or "").strip() for item in (scene_ids or []) if str(item or "").strip()}
    rows: List[Dict[str, str]] = []
    if not isinstance(result_map, dict):
        return rows
    for scene_id, scene_map in result_map.items():
        sid = str(scene_id or "").strip()
        if not sid or not isinstance(scene_map, dict):
            continue
        if wanted and sid not in wanted:
            continue
        framing = str(scene_map.get("framing") or "").strip()
        staging = str(scene_map.get("staging") or "").strip()
        if framing:
            rows.append({"scene_id": sid, "source": "framing", "text": framing})
        elif has_derived_env_signals(staging):
            rows.append({"scene_id": sid, "source": "staging", "text": staging})
    return rows


def _pipeline_scene_blocks(db: Session, episode_id: int) -> Dict[str, str]:
    rows = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name == "scene_subskill_scene",
        )
        .all()
    )
    result: Dict[str, str] = {}
    for row in rows:
        sid = str(getattr(row, "scene_id", "") or "").strip()
        meta = row.runtime_meta if isinstance(row.runtime_meta, dict) else {}
        block = str(meta.get("scene_block") or "").strip()
        if sid and block:
            result[sid] = block
    return result


def collect_framing_texts_for_episode(
    db: Session,
    episode: Episode,
    scene_ids: Optional[Sequence[str]] = None,
) -> List[Dict[str, str]]:
    wanted = {str(item or "").strip() for item in (scene_ids or []) if str(item or "").strip()}
    sources = collect_framing_texts_from_results_map(
        load_scene_subskill_results_map(episode),
        scene_ids,
    )
    have = {row["scene_id"] for row in sources}
    for sid, block in _pipeline_scene_blocks(db, int(episode.id)).items():
        if wanted and sid not in wanted:
            continue
        if sid in have:
            continue
        if has_derived_env_signals(block):
            sources.append({"scene_id": sid, "source": "pipeline_scene_block", "text": block})
            have.add(sid)
    return sources


def _is_derived_environment_entity(entity: Entity) -> bool:
    if str(getattr(entity, "type", "") or "").strip().lower() != "environment":
        return False
    attrs = getattr(entity, "custom_attributes", None)
    attrs = attrs if isinstance(attrs, dict) else {}
    if attrs.get("source") == SOURCE_FLAG:
        return True
    if attrs.get("derived_kind"):
        return True
    name = str(getattr(entity, "name", "") or "").strip()
    return bool(_DERIVED_ENV_NAME_PATTERN.match(name))


def purge_derived_environment_entities(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
) -> int:
    from app.services.deletion_ops import _soft_delete_entities

    env_rows = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(project_id),
            Entity.episode_id == int(episode_id),
            _active_entity_clause(),
            func.lower(func.trim(func.coalesce(Entity.type, ""))) == "environment",
        )
        .all()
    )
    scoped_ids = [int(row.id) for row in env_rows if _is_derived_environment_entity(row)]
    if not scoped_ids:
        return 0
    return _soft_delete_entities(db, entity_ids=scoped_ids)


def regen_derived_environments_from_framing(
    *,
    db: Session,
    project_id: int,
    episode_id: int,
    scene_ids: Optional[Sequence[str]] = None,
    purge_existing: bool = True,
) -> Dict[str, Any]:
    """Rebuild derived ENV assets from persisted 场景现场编排 output. No LLM."""
    episode = (
        db.query(Episode)
        .filter(
            Episode.id == int(episode_id),
            Episode.project_id == int(project_id),
            _active_episode_clause(),
        )
        .first()
    )
    if episode is None:
        return {
            "ok": False,
            "reason": "episode_missing",
            "scene_count": 0,
            "purged": 0,
            "created": 0,
            "updated": 0,
            "kept": 0,
            "group_count": 0,
            "entity_ids": [],
            "groups": [],
            "scenes": [],
        }
    sources = collect_framing_texts_for_episode(db, episode, scene_ids)
    if not sources:
        return {
            "ok": False,
            "reason": "no_framing_output",
            "scene_count": 0,
            "purged": 0,
            "created": 0,
            "updated": 0,
            "kept": 0,
            "group_count": 0,
            "entity_ids": [],
            "groups": [],
            "scenes": [],
        }
    purged = 0
    if purge_existing:
        purged = purge_derived_environment_entities(
            db,
            project_id=int(project_id),
            episode_id=int(episode_id),
        )
    combined = "\n\n".join(row["text"] for row in sources)
    ingest_meta = ingest_derived_environments_from_framing(
        db=db,
        project_id=int(project_id),
        episode_id=int(episode_id),
        scene_text=combined,
        force_overwrite=True,
        replace_existing_groups=True,
        commit=True,
    )
    logger.info(
        "[derived_env_ingest] regen scenes=%s purged=%s created=%s updated=%s episode_id=%s",
        len(sources),
        purged,
        ingest_meta.get("created"),
        ingest_meta.get("updated"),
        episode_id,
    )
    return {
        "ok": True,
        "reason": "",
        "scene_count": len(sources),
        "purged": purged,
        **ingest_meta,
        "scenes": [
            {"scene_id": row["scene_id"], "source": row["source"]}
            for row in sources
        ],
    }
