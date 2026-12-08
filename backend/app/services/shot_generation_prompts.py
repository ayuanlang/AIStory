# -*- coding: utf-8 -*-
"""Shot-generation prompt building, validation, and staging persist helpers."""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.entity_token import (
    normalize_entity_token,
    subject_compare_key,
    subject_compare_key_variants,
)
from app.core.prompt_injection import wrap_injection_section
from app.services.script_analysis_flow.shot_locked_extract import (
    format_shot_locked_injection,
    load_shot_locked_body,
    shot_locked_has_guidance,
    strip_guidance_lines,
)
from app.core.prompts.shot_generation_feature_skills import (
    get_shot_generation_feature_catalog,
    render_shot_generation_routed_prompt,
    resolve_shot_generation_feature_bundle,
)
from app.core.time_utils import now_bj_iso
from app.models.all_models import Entity, Episode, Project, Scene
from app.api.settings import get_scene_analysis_system_config
from app.services.llm_markdown_sanitize import (
    sanitize_llm_markdown_output,
    sanitize_subject_index_text,
)
from app.services.prompt_resolve import _resolve_prompt_text
from app.services.scene_no_utils import _scene_no_lookup_keys, canonicalize_progress_scene_marker
from app.services.scene_subject_helpers import _normalize_subject_entity_type
from app.services.shot_markdown import (
    _is_provider_moderation_block_response,
    _pick_shot_cell,
    _validate_shot_rows_for_apply_with_tolerance,
    _validate_shot_rows_or_raise,
    collect_shot_generation_completeness_errors,
    format_shot_generation_incomplete_detail,
    parse_shots_markdown_table,
    sanitize_shots_markdown_table_text,
    stabilize_merged_beats_in_shot_rows,
    stabilize_shot_logic_merged_beats,
)
from app.services.script_analysis_flow.derived_env_ingest import (
    DEGREE_NAME_PATTERN,
    compose_derived_view_prompt,
)
from app.services.soft_delete import _active_episode_clause, _active_entity_clause, _active_scene_clause

logger = logging.getLogger("api_logger")

DEFAULT_MAX_SHOT_SECONDS = 15
MIN_SHOT_DURATION_SECONDS = 4
DEFAULT_SHOT_PREFERENCE = "短镜头 / Short Take"


def _parse_max_shot_seconds(raw: Any) -> int:
    """Resolve 分镜最长秒数; missing/invalid → 15. Floor is 4s (shot minimum)."""
    text = str(raw or "").strip()
    if not text:
        return DEFAULT_MAX_SHOT_SECONDS
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return DEFAULT_MAX_SHOT_SECONDS
    try:
        value = int(round(float(match.group(1))))
    except Exception:
        return DEFAULT_MAX_SHOT_SECONDS
    if value <= 0:
        return DEFAULT_MAX_SHOT_SECONDS
    return max(MIN_SHOT_DURATION_SECONDS, value)


def _is_long_take_preference(raw: Any) -> bool:
    """Only an explicit 长镜头 / Long Take is long. Empty stays short."""
    text = str(raw or "")
    folded = text.lower()
    if ("短镜头" in text) or ("short take" in folded):
        return False
    return ("长镜头" in text) or ("long take" in folded)


def _is_short_take_preference(raw: Any) -> bool:
    """Default is short. Empty, 短镜头, and Short Take are short."""
    return not _is_long_take_preference(raw)


def _shot_merge_gate_line(raw: Any) -> str:
    """Short takes split same-main viewpoint changes and keep montage across mains."""
    if _is_short_take_preference(raw):
        return (
            "【短镜头闸·最高】镜头偏好=短镜头。另起只认同一主环境的不同视角："
            "剥掉度数和状态后缀后主名段相同，而【建置】当前环境完整名不同"
            "（0度与180度、90度与270度、切角、反打、正反打、看与被看、OTS、仰天、同主状态后缀），"
            "必须在该拍另起一镜，写未继续合并说明:镜头偏好=短镜头，同一主环境不同视角。"
            "反打不是合镜理由。0度与180度主名段相同，必须拆成两镜。"
            "合镜Beat把这两拍写成一镜，或只点了其中一张环境名，失败生成，整段重写，禁止出表。"
            "拆开的每一镜只点自己这一拍的环境，写背景参考图为，不写背景切换到参考图，不写同一空间变化观察角度。"
            "禁止因同主、不是换场景、对戏、正反打、转身、时长未过门槛、将超时、切角必须合，"
            "把同一主环境的不同衍生环境并进同一Shot，"
            "也禁止用「背景切换到参考图」把这两张视角图接回同一镜。"
            "蒙太奇类、主名段完全不同的相邻拍必须合进同一镜："
            "写背景切换到参考图，并抄该拍建置；禁止按短镜头把这条链拆开。"
            "不是蒙太奇的换主不按这条另起，走时长门槛。"
            "同一视角、当前环境逐字相同，才按时长门槛合。"
            "下文若写「名字有任何差异必须另起」「一镜只许一个衍生环境」「换主必须另起」，"
            "短镜头不执行；只拆同一主环境的不同视角。"
        )
    return (
        "合镜不认主环境：相邻Beat默认合镜，只按时长门槛封口；"
        "衍生ENV名变只写转换运镜（切角过程/闪回胶片/门槛），禁止因跨主或闪回拆镜。"
    )


def _strip_ai_shots_reasoning_prefix_lines(response_content: Any, *, context: str) -> str:
    reasoning_prefix_terms = [
        "i will",
        "let me",
        "let's",
        "analysis",
        "reasoning",
        "thought process",
        "分析",
        "思路",
        "推理",
        "我将",
        "我认为",
        "我認為",
    ]
    try:
        escaped_terms = [re.escape(term) for term in reasoning_prefix_terms if str(term or "").strip()]
        reasoning_line_re = re.compile(
            r"^\s*(?:" + "|".join(escaped_terms) + r")\b",
            flags=re.IGNORECASE,
        )
    except re.error as re_err:
        logger.warning("[%s] reasoning regex compile failed, fallback used: %s", context, re_err)
        reasoning_line_re = re.compile(r"^\s*(?:analysis|reasoning)\b", flags=re.IGNORECASE)

    cleaned_lines = []
    for line in str(response_content or "").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("|") and reasoning_line_re.match(stripped):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()


def _build_ai_shots_response_validator(
    *,
    context: str,
    scene_id: int,
    user_id: int,
    source_label: str,
    strip_reasoning_prefixes: bool = False,
    validate_regenerate_markers: bool = False,
):
    def _validator(response_dict: Dict[str, Any], candidate_config: Dict[str, Any]):
        provider = str((candidate_config or {}).get("provider") or "").strip()
        model = str((candidate_config or {}).get("model") or "").strip()
        response_content_raw = response_dict.get("content", "") if isinstance(response_dict, dict) else ""
        raw_str = str(response_content_raw or "").strip()
        route_label = f"{provider}/{model}" if provider or model else "unknown provider"

        if str(response_content_raw).startswith("Error:"):
            return False, str(response_content_raw), None
        if not raw_str:
            return False, "LLM returned empty response", None

        response_content = sanitize_llm_markdown_output(response_content_raw)
        if _is_provider_moderation_block_response(raw_str, response_content):
            return False, f"Provider moderation blocked {source_label.lower()} (PROHIBITED_CONTENT)", None

        if strip_reasoning_prefixes:
            response_content = _strip_ai_shots_reasoning_prefix_lines(response_content, context=context)

        response_content = sanitize_shots_markdown_table_text(response_content)
        if not response_content:
            return False, "LLM response became empty after sanitize", None

        headers, rows, table_line_count = parse_shots_markdown_table(response_content)
        if not rows:
            raw_preview = response_content.replace("\n", " ")[:300]
            return False, f"{source_label} returned 0 parsed rows; raw preview: {raw_preview}", None
        if table_line_count >= 4 and len(rows) > 0 and (len(rows) * 2) <= table_line_count:
            return False, f"{source_label} output may have lost rows during markdown parsing", None

        diagnostics = (response_dict or {}).get("extraction_diagnostics") if isinstance(response_dict, dict) else {}
        if not isinstance(diagnostics, dict):
            diagnostics = {}
        completeness_errors = collect_shot_generation_completeness_errors(
            markdown_text=response_content,
            raw_text=str(response_content_raw or ""),
            rows=rows,
            finish_reason=(response_dict or {}).get("finish_reason") if isinstance(response_dict, dict) else None,
            continuation_stopped_by_max_segments=bool(
                (response_dict or {}).get("continuation_stopped_by_max_segments")
                if isinstance(response_dict, dict)
                else False
            ) or bool(diagnostics.get("continuation_stopped_by_max_segments")),
        )
        if completeness_errors:
            return False, format_shot_generation_incomplete_detail(
                completeness_errors,
                source_label=source_label,
            ), None

        # Require at least one structurally applyable row (Video Content present).
        # Without this, Logic-only / column-shifted tables pass parse and only fail
        # later in execute_ai_generate_shots — skipping LLM fallback retries.
        try:
            applyable_rows, apply_skipped = _validate_shot_rows_for_apply_with_tolerance(
                rows,
                source_label=source_label,
                status_code=502,
            )
        except HTTPException as exc:
            return False, str(exc.detail or f"{source_label} failed structural validation"), None
        if apply_skipped:
            logger.warning(
                "[%s] draft structural warnings scene_id=%s skipped=%s details=%s",
                context,
                scene_id,
                len(apply_skipped),
                apply_skipped[:5],
            )
        rows = applyable_rows

        validated_rows = rows
        if validate_regenerate_markers:
            try:
                validated_rows = _validate_shot_rows_or_raise(
                    rows,
                    source_label="Regenerated shot diff table",
                    status_code=502,
                )
            except HTTPException as exc:
                return False, str(exc.detail or "Regenerated shot diff table validation failed"), None

            marker_errors: List[str] = []
            for idx, row in enumerate(validated_rows, start=1):
                shot_id = _pick_shot_cell(row, ["Shot ID", "shot_id", "镜头ID"], "")
                shot_logic = _pick_shot_cell(row, ["Shot Logic (CN)", "shot_logic_cn", "镜头逻辑", "镜头逻辑（中文）"], "")
                marker_mode, _ = _extract_shot_regenerate_marker(shot_logic)
                if marker_mode not in {"update", "add"}:
                    marker_errors.append(f"row {idx} ({shot_id or 'unknown shot'}) missing required Shot Logic marker")
                    continue
                if marker_mode == "add" and not re.search(r"_\d+$", str(shot_id or "")):
                    marker_errors.append(f"row {idx} ({shot_id or 'unknown shot'}) add-shot id must use _1/_2 style suffix")

            if marker_errors:
                detail = "; ".join(marker_errors[:5])
                if len(marker_errors) > 5:
                    detail += f"; and {len(marker_errors) - 5} more rows"
                return False, f"Regenerated shot diff failed marker validation: {detail}", None

        logger.info(
            "[%s] postprocess validation passed scene_id=%s user_id=%s route=%s parsed_rows=%s",
            context,
            scene_id,
            user_id,
            route_label,
            len(validated_rows),
        )
        return True, "", {
            "raw_text_original": str(response_content_raw or ""),
            "response_content": response_content,
            "headers": headers,
            "rows": validated_rows,
            "table_line_count": table_line_count,
        }

    return _validator

def _map_shared_prompt_mode_to_shot_generation_mode(raw_mode: Any) -> Optional[str]:
    normalized = str(raw_mode or "").strip().lower().replace("-", "_")
    aliases = {
        "original": "classic",
        "base": "classic",
        "classic": "classic",
        "routed": "routed",
        "feature_stack": "routed",
        "decision_engine": "routed",
        "decisionengine": "routed",
        "skills": "routed",
        "skill_engine": "routed",
        "skillengine": "routed",
    }
    return aliases.get(normalized)


def _resolve_effective_shot_generation_mode(
    db: Session,
    *,
    requested_mode: Optional[str] = None,
    project_metadata: Optional[Dict[str, Any]] = None,
    log_context: str = "shot-generation",
) -> Optional[str]:
    explicit_mode = _map_shared_prompt_mode_to_shot_generation_mode(requested_mode)
    if explicit_mode:
        return explicit_mode

    try:
        shared_system_mode = _map_shared_prompt_mode_to_shot_generation_mode(
            get_scene_analysis_system_config(db).get("default_mode")
        )
        if shared_system_mode:
            return shared_system_mode
    except Exception as config_err:
        logger.warning("[%s] failed to read shared scene-analysis mode for shot generation: %s", log_context, config_err)

    metadata = project_metadata if isinstance(project_metadata, dict) else {}
    for key in ("shot_generation_mode", "shot_prompt_mode", "prompt_mode", "default_mode"):
        candidate = _map_shared_prompt_mode_to_shot_generation_mode(metadata.get(key))
        if candidate:
            return candidate

    return None


def _build_project_prompt_context(
    project_info_input: Any,
    *,
    shot_controls: bool = True,
    image_runtime: bool = True,
) -> Dict[str, Any]:
    project_info = project_info_input or {}
    if isinstance(project_info, str):
        try:
            project_info = json.loads(project_info)
        except Exception:
            project_info = {}
    if not isinstance(project_info, dict):
        project_info = {}

    basic_info_nested = project_info.get("basic_information") if isinstance(project_info.get("basic_information"), dict) else {}
    e_global_info = project_info.get("e_global_info") if isinstance(project_info.get("e_global_info"), dict) else {}
    story_input = project_info.get("story_generator_global_input") if isinstance(project_info.get("story_generator_global_input"), dict) else {}
    context_sources = [project_info, basic_info_nested, e_global_info, story_input]

    def _norm_key(key: Any) -> str:
        return str(key or "").strip().lower().replace("-", "_").replace(" ", "_")

    def _normalize_dict_keys(d: Any) -> Dict[str, Any]:
        if not isinstance(d, dict):
            return {}
        return {_norm_key(k): v for k, v in d.items()}

    context_sources_norm = [_normalize_dict_keys(src) for src in context_sources]

    def _clean_text(value: Any) -> str:
        return str(value or "").strip()

    def get_context_val(keys, allow_structured: bool = False):
        if isinstance(keys, str):
            keys = [keys]
        search_keys = [_norm_key(k) for k in keys]
        for src_norm in context_sources_norm:
            for sk in search_keys:
                if sk not in src_norm:
                    continue
                value = src_norm.get(sk)
                if allow_structured:
                    if isinstance(value, (dict, list)) and value:
                        return value
                    text = _clean_text(value)
                    if text:
                        return value
                else:
                    if isinstance(value, (dict, list)):
                        continue
                    text = _clean_text(value)
                    if text:
                        return text
        return {} if allow_structured else ""

    def get_context_list(keys) -> List[str]:
        value = get_context_val(keys, allow_structured=True)
        if isinstance(value, list):
            return [str(v or "").strip() for v in value if str(v or "").strip()]
        if isinstance(value, str):
            return [p.strip() for p in re.split(r"[,，;；\n]", value) if p and p.strip()]
        return []

    tech_params = get_context_val(["tech_params"], allow_structured=True)
    if not isinstance(tech_params, dict):
        tech_params = {}
    visual_standard = tech_params.get("visual_standard") or tech_params.get("visual standard") or {}
    if not isinstance(visual_standard, dict):
        visual_standard = {}
    visual_standard_norm = _normalize_dict_keys(visual_standard)

    def get_visual_val(keys) -> str:
        if isinstance(keys, str):
            keys = [keys]
        search_keys = [_norm_key(k) for k in keys]
        for sk in search_keys:
            if sk in visual_standard_norm:
                value = visual_standard_norm.get(sk)
                if isinstance(value, (dict, list)):
                    continue
                text = _clean_text(value)
                if text:
                    return text
        return get_context_val(keys)

    style_mode = get_context_val(["style_mode", "styleMode", "style_template", "Style Mode", "基础风格模式", "风格模版", "剧本模式"])
    global_style = get_context_val(["global_style", "Global_Style", "Global Style", "Style"]) or "Cinematic"
    borrowed_films = get_context_list(["borrowed_films", "borrowedFilms", "reference_films", "referenceFilms"])

    title = get_context_val(["script_title", "title"])
    episode_label = get_context_val(["series_episode", "episode"])
    project_type = get_context_val(["type", "genre", "category", "film_type"])
    base_positioning = get_context_val(["base_positioning", "剧本模式"])
    try:
        from app.core.style_mode_catalog import resolve_style_mode
        style_mode = resolve_style_mode(style_mode, base_positioning)
        base_positioning = resolve_style_mode(base_positioning, style_mode) or base_positioning
    except Exception:
        style_mode = style_mode or base_positioning
    project_language = get_context_val(["language", "project_language", "lang"])
    tone = get_context_val(["tone", "mood", "atmosphere"])
    lighting = get_context_val(["lighting", "light_style", "light"])
    color_spectrum = get_context_val(["color_spectrum", "colorSpectrum", "色系光谱", "color_temperature_direction"])
    color_palette = get_context_val(["color_palette", "colorPalette", "palette", "色卡", "色系", "色谱"])
    music_recommendation = get_context_val(["music_recommendation", "score_recommendation", "配乐推荐"])
    character_relationships = get_context_val(["character_relationships"])
    project_notes = get_context_val(["notes"])
    region_culture = get_context_val(["region_culture", "region", "country", "culture", "country_region"])
    era_setting = get_context_val(["era", "era_setting", "period", "time_setting"])
    season_occurrence = get_context_val([
        "season_occurrence",
        "season",
        "季节",
        "发生季节",
        "Season",
        "Season Occurrence",
    ])
    default_time_of_day = get_context_val([
        "time_of_day",
        "default_time_of_day",
        "时段",
        "默认时段",
        "Time of Day",
    ])
    climate_weather = get_context_val([
        "climate",
        "weather",
        "气候",
        "天气",
        "Climate",
        "Weather",
    ])
    shot_preference = get_context_val(["shot_preference", "lens_preference", "camera_preference"])
    max_shot_seconds = _parse_max_shot_seconds(get_context_val([
        "分镜最长秒数",
        "max_shot_seconds",
        "max_shot_duration",
        "shot_max_seconds",
        "maxShotSeconds",
        "拍摄最长时间",
        "分镜最长时间",
    ]))
    broadcast_security_level = get_context_val([
        "broadcast_security_level",
        "broadcast_safety_level",
        "safety_broadcast_level",
        "safety_level",
        "broadcast_safety",
        "compliance_level",
    ])
    expected_model_family = get_context_val(["expected_model_family", "expected_model", "target_model", "model_family"])
    generation_workflow = get_context_val(["generation_workflow", "workflow", "pipeline"])
    continuity_priority = get_context_val(["continuity_priority", "continuity", "continuity_mode"])
    prompt_mode = get_context_val(["shot_generation_mode", "shot_prompt_mode", "prompt_mode"])

    field_mappings = {
        "Type": ["Type", "Genre", "Category", "Film Type"],
        "Tone": ["Tone", "Color Tone", "Mood", "Atmosphere"],
        "Language": ["Language", "Lang"],
        "Lighting": ["Lighting", "Light Style"],
        "Quality": ["Quality", "Production Quality"],
    }
    context_lines = []
    for field, keys in field_mappings.items():
        val = get_context_val(keys)
        if val:
            context_lines.append(f"{field}: {val}")
    additional_context = "\n".join(context_lines) if context_lines else ""

    project_context_lines = [
        "# Project Context",
        "[Basic Info]",
    ]
    if title:
        project_context_lines.append(f"Title: {title}")
    if episode_label:
        project_context_lines.append(f"Episode: {episode_label}")
    if project_type:
        project_context_lines.append(f"Type: {project_type}")
    if base_positioning:
        project_context_lines.append(f"Base Positioning: {base_positioning}")
    if project_language:
        project_context_lines.append(f"Language: {project_language}")
    else:
        project_context_lines.append("Language: (empty)")
    if style_mode:
        project_context_lines.append(f"Style Mode (基础风格模式): {style_mode}")
        try:
            from app.core.style_mode_catalog import format_style_mode_injection
            spec = format_style_mode_injection(style_mode)
            if spec:
                project_context_lines.append(spec)
        except Exception:
            pass
    if global_style:
        project_context_lines.append(f"Global Style: {global_style}")
    if tone:
        project_context_lines.append(f"Tone / Atmosphere (氛围): {tone}")
    if lighting:
        project_context_lines.append(f"Lighting: {lighting}")
    if color_palette:
        project_context_lines.append(f"Color Palette: {color_palette}")
    if color_spectrum:
        project_context_lines.append(f"Color Spectrum: {color_spectrum}")
    if music_recommendation:
        project_context_lines.append(f"Music Recommendation: {music_recommendation}")
    if era_setting:
        project_context_lines.append(f"Era / Period (年代): {era_setting}")
    if season_occurrence:
        project_context_lines.append(f"Season Occurrence (发生季节): {season_occurrence}")
    if default_time_of_day:
        project_context_lines.append(f"Time of Day (默认时段): {default_time_of_day}")
    if climate_weather:
        project_context_lines.append(f"Climate / Weather (气候天气): {climate_weather}")
    if region_culture:
        project_context_lines.append(f"Region / Country (国家地域): {region_culture}")
    if not shot_preference:
        shot_preference = DEFAULT_SHOT_PREFERENCE
    if shot_controls:
        project_context_lines.append(f"Shot / Lens Preference (镜头偏好): {shot_preference}")
        project_context_lines.append(f"Max Shot Seconds (分镜最长秒数): {max_shot_seconds}")
    if broadcast_security_level:
        project_context_lines.append(f"Broadcast Safety Level (播出安全等级): {broadcast_security_level}")
    if borrowed_films:
        project_context_lines.append(f"Borrowed Films: {', '.join(borrowed_films)}")
    if character_relationships:
        project_context_lines.append(f"Character Relationships: {character_relationships}")
    if project_notes:
        project_context_lines.append(f"Project Notes: {project_notes}")

    try:
        from app.services.promo_context import (
            collect_promo_brief,
            format_promo_injection_body,
            is_promo_project,
        )

        if is_promo_project(project_info):
            promo_body = format_promo_injection_body(collect_promo_brief(project_info))
            if promo_body:
                project_context_lines.append("[商业宣传片]")
                project_context_lines.extend(promo_body.splitlines())
    except Exception:
        pass

    aspect_ratio = get_visual_val(["aspect_ratio", "aspectRatio"])
    image_size = get_visual_val(["image_size", "imageSize"])
    horizontal_resolution = get_visual_val(["horizontal_resolution", "horizontalResolution", "h_resolution", "width"])
    vertical_resolution = get_visual_val(["vertical_resolution", "verticalResolution", "v_resolution", "height"])
    frame_rate = get_visual_val(["frame_rate", "frameRate", "fps"])
    quality = get_visual_val(["quality"])
    technical_lines = []
    if aspect_ratio:
        technical_lines.append(f"Aspect Ratio: {aspect_ratio}")
    if image_runtime:
        if image_size:
            technical_lines.append(f"Image Size: {image_size}")
        if horizontal_resolution:
            technical_lines.append(f"Horizontal Resolution: {horizontal_resolution}")
        if vertical_resolution:
            technical_lines.append(f"Vertical Resolution: {vertical_resolution}")
        if frame_rate:
            technical_lines.append(f"Frame Rate: {frame_rate}")
        if quality:
            technical_lines.append(f"Quality: {quality}")
        if expected_model_family:
            technical_lines.append(f"Expected Model Family: {expected_model_family}")
        if generation_workflow:
            technical_lines.append(f"Generation Workflow: {generation_workflow}")
        if continuity_priority:
            technical_lines.append(f"Continuity Priority: {continuity_priority}")
    if technical_lines:
        project_context_lines.append("[Technical & Visual Parameters]")
        project_context_lines.extend(technical_lines)
    project_context_section = wrap_injection_section("项目信息", "\n".join(project_context_lines))

    metadata = {
        "title": title,
        "episode": episode_label,
        "project_type": project_type,
        "type": project_type,
        "base_positioning": base_positioning,
        "style_mode": style_mode,
        "project_language": project_language,
        "language": project_language,
        "global_style": global_style,
        "tone": tone,
        "lighting": lighting,
        "color_spectrum": color_spectrum,
        "color_palette": color_palette,
        "music_recommendation": music_recommendation,
        "region_culture": region_culture,
        "era_setting": era_setting,
        "season_occurrence": season_occurrence,
        "time_of_day": default_time_of_day,
        "climate": climate_weather,
        "broadcast_security_level": broadcast_security_level,
        "broadcast_safety_level": broadcast_security_level,
        "safety_broadcast_level": broadcast_security_level,
        "expected_model_family": expected_model_family,
        "generation_workflow": generation_workflow,
        "continuity_priority": continuity_priority,
        "shot_generation_mode": prompt_mode,
        "shot_prompt_mode": prompt_mode,
        "prompt_mode": prompt_mode,
        "max_shot_seconds": max_shot_seconds,
        "分镜最长秒数": max_shot_seconds,
        "shot_preference": shot_preference,
        "lens_preference": shot_preference,
        "镜头偏好": shot_preference,
    }

    return {
        "project_info": project_info,
        "global_style": global_style,
        "additional_context": additional_context,
        "project_context_section": project_context_section,
        "borrowed_films": borrowed_films,
        "metadata": metadata,
    }


def _build_shot_generation_project_context(project: Project) -> Dict[str, Any]:
    return _build_project_prompt_context(project.global_info)


_COLOR_PLAN_LINE = re.compile(r"色光规划\s*=\s*([^\r\n]+)")


def _scene_environment_color_plan_block(
    environment_entities: List[Any],
    main_names: List[str],
) -> str:
    """Pull only each used main environment's 色光规划 line for shot color."""
    by_key: Dict[str, Any] = {}
    for ent in environment_entities or []:
        for alias in (getattr(ent, "name", None), getattr(ent, "name_en", None)):
            key = subject_compare_key(str(alias or ""))
            if key:
                by_key[key] = ent
    lines: List[str] = []
    seen: set = set()
    for main_name in main_names:
        cleaned = str(main_name or "").strip()
        key = subject_compare_key(cleaned)
        if not cleaned or not key or key in seen:
            continue
        seen.add(key)
        ent = by_key.get(key)
        if ent is None:
            continue
        match = _COLOR_PLAN_LINE.search(str(getattr(ent, "generation_prompt_cn", None) or ""))
        if not match:
            continue
        plan = match.group(1).strip().rstrip("。")
        if not plan:
            continue
        lines.append(f"ENV:[{cleaned}]｜色光规划={plan}")
    if not lines:
        return ""
    return (
        "【本场环境色光】\n"
        "只抽主环境成稿里的色光规划一行。不注入该环境其余提示词、四壁或四宫格。\n"
        + "\n".join(lines)
        + "\n"
    )


def _coerce_quad_angle(raw: Any) -> Optional[int]:
    if raw is None or raw == "":
        return None
    try:
        angle = int(float(raw))
    except (TypeError, ValueError):
        return None
    if angle in {0, 90, 180, 270}:
        return angle
    return None


def _derived_view_angle(ent: Any) -> Optional[int]:
    attrs = getattr(ent, "custom_attributes", None)
    if not isinstance(attrs, dict):
        attrs = {}
    for raw in (attrs.get("view_angle_from_main"), attrs.get("angle")):
        angle = _coerce_quad_angle(raw)
        if angle is not None:
            return angle
    name = str(getattr(ent, "name", None) or getattr(ent, "name_en", None) or "").strip()
    match = DEGREE_NAME_PATTERN.match(name)
    if match:
        return _coerce_quad_angle(match.group(1))
    return None


def _any_yaw(ent: Any) -> Optional[int]:
    attrs = getattr(ent, "custom_attributes", None)
    if not isinstance(attrs, dict):
        attrs = {}
    for raw in (attrs.get("view_angle_from_main"), attrs.get("angle")):
        try:
            return int(raw) % 360
        except (TypeError, ValueError):
            continue
    name = str(getattr(ent, "name", None) or getattr(ent, "name_en", None) or "").strip()
    match = DEGREE_NAME_PATTERN.match(name)
    if not match:
        return None
    try:
        return int(match.group(1)) % 360
    except (TypeError, ValueError):
        return None


_QUAD_CORNER_BADGE_RE = re.compile(
    r"角标\s*=\s*(?:(?:0|90|180|270)\s*度\s*[·•．.]\s*望[北东南西]|[^。；\n|]{0,16})"
)


def _drop_quad_corner_badges(cell: str) -> str:
    """Drop 四宫方向角标 from the cell shown to shot generation.

    The cell title stays so the model can tell which panel it is reading.
    ``角标=0度·望北`` and the same three other bearings are picture labels,
    and must not be available to copy into the video prompt.
    """
    kept = []
    for line in str(cell or "").splitlines():
        if re.match(r"^\s*角标\s*=", line):
            continue
        cleaned = _QUAD_CORNER_BADGE_RE.sub("", line).strip()
        if cleaned:
            kept.append(cleaned)
    return "\n".join(kept).strip()


def _quad_cell_from_main_prompt(prompt: str, angle: Optional[int]) -> str:
    if angle is None:
        return ""
    cell = compose_derived_view_prompt(prompt, angle)
    return _drop_quad_corner_badges(cell)


def _shot_derived_env_cell_block(rows: List[Dict[str, Any]]) -> str:
    """One block per used derivative: the matching cell of its main quad, not its own prompt."""
    chunks: List[str] = []
    seen: set = set()
    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name or name in seen:
            continue
        main = str(row.get("main") or "").strip()
        cell = str(row.get("cell") or "").strip()
        if not main and not cell:
            continue
        seen.add(name)
        parts = [f"ENV:[{name}]"]
        if main:
            parts.append(f"所属主环境=ENV:[{main}]")
        angle = row.get("angle")
        if angle is not None:
            parts.append(f"view_angle_from_main={angle}")
        chunk = "｜".join(parts)
        if cell:
            chunk = f"{chunk}\n{cell}"
        chunks.append(chunk)
    if not chunks:
        return ""
    return (
        "【衍生环境信息】\n"
        "每一条是两段：先是四宫坐标系，再是这一拍读的格子。"
        "正角只读对应的一格。斜角读参考正角点名的两格，结构以这一机位粘土为准，镜头背后的格不读。"
        "方向角标已去掉。"
        "坐标系和格标题只用来认这一格，禁止抄成画面里的轴，格标题禁止抄进 Video。"
        "不是该衍生环境自己的提示词。\n"
        + "\n\n".join(chunks)
    )


def _build_scene_subject_image_prompts_cn_section(
    project_entities: List[Any],
    subject_match_keys: set,
    *,
    scene_id: Optional[int] = None,
) -> str:
    """Inject each used derivative from its main 【四向拼图】.

    An orthogonal camera reads one cell. An oblique camera reads the two
    neighbouring cells named by 参考正角, and its structure stays on this
    camera's clay. Do not inject the cell behind the camera, the derivative's
    own generation_prompt_cn, or the rest of the main prompt. CHAR/PROP image
    prompts stay excluded.
    """
    if not subject_match_keys:
        return ""

    def _entity_matches_subject_keys(ent: Any) -> bool:
        aliases = [getattr(ent, "name", None), getattr(ent, "name_en", None)]
        for alias in aliases:
            alias_text = str(alias or "").strip()
            if not alias_text:
                continue
            if subject_compare_key(alias_text) in subject_match_keys:
                return True
            if subject_match_keys.intersection(subject_compare_key_variants(alias_text)):
                return True
        return False

    environment_entities = [
        ent for ent in (project_entities or [])
        if not bool(getattr(ent, "is_deleted", False))
        and _normalize_subject_entity_type(getattr(ent, "type", None)) == "environment"
    ]
    matched_entities = [
        ent for ent in environment_entities
        if _entity_matches_subject_keys(ent)
    ]
    matched_entities.sort(key=lambda ent: int(getattr(ent, "id", 0) or 0))

    def _entity_name_keys(ent: Any) -> set:
        keys: set = set()
        for value in (getattr(ent, "name", None), getattr(ent, "name_en", None)):
            keys.update(subject_compare_key_variants(value))
        return keys

    def _dependency_names(value: Any) -> List[str]:
        """Extract ENV names from stored dependency references without guessing."""
        names: List[str] = []
        if isinstance(value, str):
            cleaned = normalize_entity_token(value)
            if cleaned:
                tagged = re.match(r"(?i)^ENV\s*:\s*\[\s*(.+?)\s*\]$", cleaned)
                names.append((tagged.group(1) if tagged else cleaned).strip())
        elif isinstance(value, dict):
            for key in (
                "name",
                "name_zh",
                "name_en",
                "entity_name",
                "reference_env",
                "base_name",
                "main_environment",
                "derivative_base_zh",
                "derivative_base_en",
            ):
                if value.get(key):
                    names.extend(_dependency_names(value[key]))
        elif isinstance(value, (list, tuple, set)):
            for item in value:
                names.extend(_dependency_names(item))
        return names

    def _find_main_environment(ent: Any) -> Optional[Any]:
        """Resolve an ENV derivative's declared main ENV from its dependency fields."""
        candidates = _dependency_names(getattr(ent, "visual_dependencies", None))
        candidates.extend(_dependency_names(getattr(ent, "base_name_en", None)))
        strategy = getattr(ent, "dependency_strategy", None)
        candidates.extend(_dependency_names(strategy))
        custom_attributes = getattr(ent, "custom_attributes", None)
        candidates.extend(_dependency_names(custom_attributes))
        for candidate in candidates:
            candidate_keys = subject_compare_key_variants(candidate)
            if not candidate_keys:
                continue
            for possible_main in environment_entities:
                if possible_main is ent:
                    continue
                if candidate_keys.intersection(_entity_name_keys(possible_main)):
                    return possible_main
        return None

    derived_degree = re.compile(r"^\d+\s*度")

    def _is_scene_derived(ent: Any, resolved_main: Optional[Any]) -> bool:
        name = str(getattr(ent, "name", None) or getattr(ent, "name_en", None) or "").strip()
        attrs = getattr(ent, "custom_attributes", None)
        if not isinstance(attrs, dict):
            attrs = {}
        if str(attrs.get("main_environment") or attrs.get("所属主环境") or "").strip():
            return True
        if attrs.get("view_angle_from_main") is not None:
            return True
        if derived_degree.match(name):
            return True
        return resolved_main is not None and resolved_main is not ent

    def _named_environment(raw_name: str) -> Optional[Any]:
        keys = subject_compare_key_variants(raw_name)
        if not keys:
            return None
        for possible in environment_entities:
            if keys.intersection(_entity_name_keys(possible)):
                return possible
        return None

    def _environment_label(ent: Any) -> str:
        return str(getattr(ent, "name", None) or getattr(ent, "name_en", None) or "").strip()

    def _quad_owner_and_cell(ent: Any, resolved_main: Optional[Any]) -> Tuple[str, str]:
        """Slice this angle from a main 【四向拼图】. Never read the derivative prompt."""
        angle = _derived_view_angle(ent)
        attrs = getattr(ent, "custom_attributes", None)
        if not isinstance(attrs, dict):
            attrs = {}
        owners: List[Any] = []
        seen_ids: set = set()

        def _add(candidate: Optional[Any]) -> None:
            if candidate is None or candidate is ent:
                return
            ident = id(candidate)
            if ident in seen_ids:
                return
            if DEGREE_NAME_PATTERN.match(_environment_label(candidate)):
                return
            seen_ids.add(ident)
            owners.append(candidate)

        label_name = _environment_label(ent)
        stripped_name = re.sub(r"^(?:\d+)\s*度\s*", "", label_name).strip()
        if stripped_name and stripped_name != label_name:
            exact_owner = _named_environment(stripped_name)
            if exact_owner is not None and not DEGREE_NAME_PATTERN.match(_environment_label(exact_owner)):
                return (
                    _environment_label(exact_owner),
                    _quad_cell_from_main_prompt(
                        str(getattr(exact_owner, "generation_prompt_cn", None) or ""),
                        angle,
                    ),
                )
            suffix = stripped_name.rsplit("_", 1)[-1] if "_" in stripped_name else ""
            if suffix and suffix not in {"仰天", "变形", "屋顶"}:
                return stripped_name, ""

        derived_main_name = str(attrs.get("derived_main_environment") or "").strip()
        source_name = str(attrs.get("source_main_environment") or "").strip()
        declared_main = str(attrs.get("main_environment") or attrs.get("所属主环境") or "").strip()
        state_crop = (
            bool(attrs.get("derived_from_state"))
            or bool(derived_main_name)
            or bool(source_name and declared_main and declared_main != source_name)
        )

        def _names_match(candidate: Optional[Any], raw_name: str) -> bool:
            if candidate is None or not str(raw_name or "").strip():
                return False
            return bool(
                subject_compare_key_variants(raw_name).intersection(_entity_name_keys(candidate))
            )

        if state_crop:
            # Angle crops of a derived main read that derived main's quad.
            # The original main is only the derived main's own reference.
            owner = _named_environment(derived_main_name)
            if owner is None and declared_main and declared_main != source_name:
                owner = _named_environment(declared_main)
            if (
                owner is None
                and resolved_main is not None
                and not _names_match(resolved_main, source_name)
                and not DEGREE_NAME_PATTERN.match(_environment_label(resolved_main))
            ):
                owner = resolved_main
            label = _environment_label(owner) if owner is not None else derived_main_name
            if not label:
                label = str(attrs.get("main_environment") or "").strip()
            cell = ""
            if owner is not None:
                cell = _quad_cell_from_main_prompt(
                    str(getattr(owner, "generation_prompt_cn", None) or ""),
                    angle,
                )
            return label, cell

        _add(resolved_main)
        for key in ("main_environment", "所属主环境"):
            _add(_named_environment(str(attrs.get(key) or "")))
        for owner in owners:
            cell = _quad_cell_from_main_prompt(
                str(getattr(owner, "generation_prompt_cn", None) or ""),
                angle,
            )
            if cell:
                return _environment_label(owner), cell
        fallback = ""
        if resolved_main is not None and resolved_main is not ent:
            fallback = _environment_label(resolved_main)
        if not fallback:
            fallback = str(
                attrs.get("main_environment") or attrs.get("所属主环境") or ""
            ).strip()
        return fallback, ""

    derived_ents: List[Any] = []
    derived_rows: List[Dict[str, Any]] = []
    main_by_name: Dict[str, str] = {}
    seen_refs: set = set()
    for ent in matched_entities:
        used_env_name = str(getattr(ent, "name", None) or getattr(ent, "name_en", None) or "").strip()
        if not used_env_name:
            continue
        used_env_ref = f"ENV:[{used_env_name}]"
        if used_env_ref in seen_refs:
            continue
        seen_refs.add(used_env_ref)
        resolved_main = _find_main_environment(ent)
        if not _is_scene_derived(ent, resolved_main):
            continue
        owner_name, cell = _quad_owner_and_cell(ent, resolved_main)
        yaw = _any_yaw(ent)
        attrs = getattr(ent, "custom_attributes", None)
        if not isinstance(attrs, dict):
            attrs = {}
        from app.services.script_analysis_flow.layout_style_control import orthogonal_cell_texts
        from app.services.script_analysis_flow.layout_view_reference import is_orthogonal_yaw

        if yaw is not None and (str(attrs.get("derived_kind") or "") == "oblique" or not is_orthogonal_yaw(yaw)):
            owner = _named_environment(owner_name) if owner_name else None
            main_prompt = str(getattr(owner, "generation_prompt_cn", None) or "") if owner is not None else ""
            pieces = orthogonal_cell_texts(main_prompt, yaw, _quad_cell_from_main_prompt)
            labels = "、".join(label for label, _text in pieces) or str(attrs.get("reference_views") or "")
            body = "\n\n".join(f"{label}\n{text}" for label, text in pieces)
            cell = f"结构=这一机位粘土。参考正角={labels}。\n{body}".strip()
        derived_ents.append(ent)
        derived_rows.append(
            {
                "name": used_env_name,
                "main": owner_name,
                "angle": yaw if yaw is not None else _derived_view_angle(ent),
                "cell": cell,
            }
        )
        main_by_name[used_env_name] = owner_name
    derived_info_block = _shot_derived_env_cell_block(derived_rows)
    if not derived_info_block:
        logger.info(
            "[_build_shot_prompts] no scene derived-env info matched scene_id=%s keys=%s",
            scene_id,
            len(subject_match_keys),
        )
        return ""

    color_block = _scene_environment_color_plan_block(
        environment_entities,
        list(main_by_name.values()),
    )

    body = (
        "# Scene Subject Image Prompts (CN)\n"
        "本场只注入用到的衍生环境信息。正角每一条正文是所属主环境【四向拼图】里与这一度对应的那一格，"
        "例如 90 度对应 [90度格-右上·东]。斜角注入参考正角点名的两格，结构以这一机位粘土为准。"
        "方向角标已去掉，禁止把格标题或方向角标抄进 Video。\n"
        "不是该衍生环境自己的 generation_prompt_cn。"
        "不注入主环境整份 generation_prompt_cn，不注入开篇世界锁。正角不注入另外三格。斜角只注入点名的两格，镜头背后的格不注入。\n"
        "【衍生环境信息】只供脑内核对这一角的正面、左侧面、右侧面、中部。"
        "禁止把这一格扩写成环境导游，禁止把未注入的格子、开篇四壁或光句补进本段。\n"
        "【本场环境色光】只在主环境成稿里已经写了 `色光规划=` 时出现，并且只抽这一行。"
        "色温、光比、柔硬逐字跟本拍所属主环境这一行的主冷暖、光比、柔硬。这一拍不改这三档。没有光比或柔硬时，才跟主冷暖和光质。\n"
        "Video 只点名本场衍生环境名。角色与道具落位照建置抄。\n"
        "Do NOT expect CHAR/PROP prompts or the main-environment plate here. "
        "Entity naming authority remains Scene Subject Index. "
        "Do not replace the used derivative with its main ENV name in shot output.\n\n"
        f"{derived_info_block}\n"
        f"{color_block}"
    )
    logger.info(
        "[_build_shot_prompts] injected scene ENV image prompts scene_id=%s keys=%s rows=%s",
        scene_id,
        len(subject_match_keys),
        len(derived_ents),
    )
    return wrap_injection_section("实体中文生图提示词", body)


def _authoritative_episode_and_scene_ids(db: Session, scene: Scene) -> Tuple[str, str]:
    """Episode ID / Scene ID for the shot table. Scene.scene_no is often only \"1\"."""
    from app.services.script_analysis_flow import resolve_episode_scene_id_prefix

    episode = (
        db.query(Episode)
        .filter(Episode.id == getattr(scene, "episode_id", None), _active_episode_clause())
        .first()
    )
    prefix = resolve_episode_scene_id_prefix(episode, fallback_number=1)
    scene_public_id = canonicalize_progress_scene_marker(
        getattr(scene, "scene_no", None),
        episode_prefix=prefix,
    )
    episode_public_id = str(prefix or "EP01").strip().upper() or "EP01"
    embedded = re.fullmatch(
        r"(EP\d+)_SC\d+[A-Za-z]*",
        str(scene_public_id or ""),
        flags=re.IGNORECASE,
    )
    if embedded:
        episode_public_id = embedded.group(1).upper()
    return episode_public_id, str(scene_public_id or "").strip()


def _build_shot_prompts(
    db: Session,
    scene: Scene,
    project: Project,
    *,
    mode: Optional[str] = None,
    explicit_features: Optional[Dict[str, Any]] = None,
    only_beat_ids: Optional[List[int]] = None,
    single_shot_id: Optional[str] = None,
):
    # 2. Gather Data
    # Global Style & Context
    project_context = _build_shot_generation_project_context(project)
    effective_mode = _resolve_effective_shot_generation_mode(
        db,
        requested_mode=mode,
        project_metadata=project_context.get("metadata"),
        log_context="_build_shot_prompts",
    )
    project_info = project_context.get("project_info") if isinstance(project_context.get("project_info"), dict) else {}
    global_style = str(project_context.get("global_style") or "Cinematic")
    additional_context = str(project_context.get("additional_context") or "")
    project_context_section = str(project_context.get("project_context_section") or "")

    # Scene Info
    project_entities = (
        db.query(Entity)
        .filter(Entity.project_id == project.id, _active_entity_clause())
        .order_by(Entity.id.asc())
        .all()
    )
    
    def _scene_subject_compare_key(value: Any) -> str:
        return subject_compare_key(value)

    def _scene_subject_compare_keys(value: Any) -> set:
        return subject_compare_key_variants(value)

    # Identify relevant entity names from scene editor fields only:
    # environment anchor + linked characters (comma-separated) + key props.
    relevant_names: set = set()
    relevant_name_keys: set = set()

    def _clean_br(s):
        return normalize_entity_token(s)

    def _split_scene_editor_subjects(raw_value: Any) -> List[str]:
        values: List[str] = []
        for part in re.split(r"[,，、;；\n]+", str(raw_value or "")):
            cleaned = _clean_br(part)
            if not cleaned:
                continue
            values.append(cleaned)
        return values

    def _extract_tagged_scene_subjects(raw_value: Any) -> List[str]:
        """Extract only scene-related CHAR/PROP/ENV tags (never EXTRA/COVER/poster)."""
        values: List[str] = []
        text = str(raw_value or "")
        for match in re.finditer(r"(?i)\b(?:CHAR|PROP|ENV)\s*:\s*\[\s*@?([^\]\n]+?)\s*\]", text):
            cleaned = _clean_br(match.group(1))
            if cleaned:
                values.append(cleaned)
        return values

    def _extract_scene_subjects_from_markdown_rows(raw_value: Any) -> List[str]:
        values: List[str] = []
        text = str(raw_value or "")
        if not text.strip():
            return values
        row_patterns = [
            r"(?im)^\s*\|\s*(?:\*\*)?\s*(?:Environment\s*Anchor|环境锚点|Environment\s*Name|环境名)\s*(?:\*\*)?\s*\|\s*(.*?)\s*\|\s*$",
            r"(?im)^\s*\|\s*(?:\*\*)?\s*(?:Linked\s*Characters|关联角色)\s*(?:\*\*)?\s*\|\s*(.*?)\s*\|\s*$",
            r"(?im)^\s*\|\s*(?:\*\*)?\s*(?:Key\s*Props|关键道具)\s*(?:\*\*)?\s*\|\s*(.*?)\s*\|\s*$",
        ]
        for pattern in row_patterns:
            for match in re.finditer(pattern, text):
                cell_value = str(match.group(1) or "").strip()
                if not cell_value:
                    continue
                values.extend(_split_scene_editor_subjects(cell_value))
                values.extend(_extract_tagged_scene_subjects(cell_value))
        return values

    def _extract_environment_context_from_text(raw_value: Any) -> str:
        text = str(raw_value or "")
        if not text.strip():
            return ""

        row_patterns = [
            r"(?im)^\s*\|\s*(?:\*\*)?\s*(?:Environment\s*Context|环境上下文|环境描述)\s*(?:\*\*)?\s*\|\s*(.*?)\s*\|\s*$",
        ]
        for pattern in row_patterns:
            match = re.search(pattern, text)
            if match:
                cell_value = str(match.group(1) or "").strip()
                if cell_value and cell_value.upper() != "N/A":
                    return cell_value

        block_patterns = [
            r"(?im)\*\*\{Environment\s*Context\}\*\*\s*[:：]\s*(.+?)(?=\n\s*(?:-\s*\*\*\{|\*\*\{|\|))",
            r"(?im)\{Environment\s*Context\}\s*[:：]\s*(.+?)(?=\n\s*(?:-\s*\*\*\{|\*\*\{|\|))",
        ]
        for pattern in block_patterns:
            match = re.search(pattern, text, flags=re.DOTALL)
            if match:
                block_value = str(match.group(1) or "").strip()
                if block_value:
                    return block_value
        return ""

    def _register_scene_subject_candidate(raw_value: Any) -> None:
        text = str(raw_value or "").strip()
        if not text:
            return
        relevant_names.add(text)
        for key in _scene_subject_compare_keys(text):
            if key:
                relevant_name_keys.add(key)

    scene_editor_fields = [scene.environment_name, scene.linked_characters, scene.key_props]
    for raw_field_value in scene_editor_fields:
        for part in _split_scene_editor_subjects(raw_field_value):
            _register_scene_subject_candidate(part)
        for part in _extract_tagged_scene_subjects(raw_field_value):
            _register_scene_subject_candidate(part)
    # Compatibility: if scene content includes markdown rows for these fields,
    # parse them as additional candidates.
    for part in _extract_scene_subjects_from_markdown_rows(scene.core_scene_info):
        _register_scene_subject_candidate(part)
    # Tagged subjects from scene body / original script grounding (CHAR/PROP/ENV only).
    for source_text in (scene.core_scene_info, getattr(scene, "original_script_text", None)):
        for part in _extract_tagged_scene_subjects(source_text):
            _register_scene_subject_candidate(part)

    logger.info(
        "[_build_shot_prompts] scene subject candidates merged scene_id=%s names=%s keys=%s",
        getattr(scene, "id", None),
        len(relevant_names),
        len(relevant_name_keys),
    )

    def _add_scene_subject_candidate(value: Any, target: set) -> None:
        for key in _scene_subject_compare_keys(value):
            if key:
                target.add(key)

    def _extract_scene_subject_candidates() -> set:
        candidates: set = set()
        for value in scene_editor_fields:
            for part in _split_scene_editor_subjects(value):
                _add_scene_subject_candidate(part, candidates)
            for part in _extract_tagged_scene_subjects(value):
                _add_scene_subject_candidate(part, candidates)
        for part in _extract_scene_subjects_from_markdown_rows(scene.core_scene_info):
            _add_scene_subject_candidate(part, candidates)
        for source_text in (scene.core_scene_info, getattr(scene, "original_script_text", None)):
            for part in _extract_tagged_scene_subjects(source_text):
                _add_scene_subject_candidate(part, candidates)
        return candidates

    def _normalize_subject_index_row_type(raw_type: Any) -> str:
        value = str(raw_type or "").strip().lower()
        value = re.sub(r"[\s_\-]+", "", value)
        mapping = {
            "character": "character",
            "characters": "character",
            "角色": "character",
            "char": "character",
            "prop": "prop",
            "props": "prop",
            "道具": "prop",
            "environment": "environment",
            "environments": "environment",
            "env": "environment",
            "场景": "environment",
            "环境": "environment",
            "poster": "poster",
            "posters": "poster",
            "海报": "poster",
            "cover": "cover",
            "covers": "cover",
            "封面": "cover",
            "coverposter": "cover",
            "封面海报": "cover",
        }
        return mapping.get(value, "")

    def _is_subject_index_row(parts: List[str], normalized_line: str) -> bool:
        if len(parts) < 4:
            return False
        if not re.match(r"^S\d+\b", normalized_line, flags=re.IGNORECASE):
            return False
        row_type = _normalize_subject_index_row_type(parts[1] if len(parts) > 1 else "")
        return bool(row_type)

    def _build_filtered_scene_subject_index(scene_subject_keys: set) -> Tuple[str, set]:
        """
        Inject only Subject Index rows that match this scene's related entities
        (environment / linked characters / key props, plus tagged names in Core Scene Info).
        Never inject the full episode Subject Index.
        """
        episode = (
            db.query(Episode)
            .filter(Episode.id == scene.episode_id, _active_episode_clause())
            .first()
        )
        subject_index_text = sanitize_subject_index_text(
            getattr(episode, "ai_scene_analysis_subject_index", None) if episode else ""
        )
        if not subject_index_text:
            return "", set()

        if not scene_subject_keys:
            logger.info(
                "[_build_shot_prompts] skip subject index injection: no scene-linked entity candidates "
                "scene_id=%s env=%s chars=%s props=%s",
                getattr(scene, "id", None),
                bool(str(getattr(scene, "environment_name", "") or "").strip()),
                bool(str(getattr(scene, "linked_characters", "") or "").strip()),
                bool(str(getattr(scene, "key_props", "") or "").strip()),
            )
            return "", set()

        header_lines: List[str] = []
        separator_lines: List[str] = []
        kept_rows: List[str] = []
        seen_rows: set = set()
        index_subject_keys: set = set()
        allowed_row_types = {"character", "prop", "environment"}

        def _row_matches_scene_subjects(parts: List[str]) -> bool:
            # Match by display names only (zh/en). Do not keep rows merely because
            # scene candidates are empty, and do not match on subject_no alone.
            name_cells = []
            if len(parts) > 2:
                name_cells.append(parts[2])
            if len(parts) > 3:
                name_cells.append(parts[3])
            for candidate in name_cells:
                candidate_text = str(candidate or "").strip()
                if not candidate_text:
                    continue
                primary = _scene_subject_compare_key(candidate_text)
                if primary and primary in scene_subject_keys:
                    return True
                variants = _scene_subject_compare_keys(candidate_text)
                if variants and scene_subject_keys.intersection(variants):
                    return True
            return False

        for raw_line in str(subject_index_text).splitlines():
            line = str(raw_line or "")
            stripped = line.strip()
            if not stripped:
                continue

            normalized_line = stripped.strip("|").strip()
            parts = [part.strip() for part in normalized_line.split("|")]
            is_subject_row = _is_subject_index_row(parts, normalized_line)
            if is_subject_row:
                row_type = _normalize_subject_index_row_type(parts[1] if len(parts) > 1 else "")
                if row_type not in allowed_row_types:
                    continue
                if not _row_matches_scene_subjects(parts):
                    continue
                row_key = re.sub(r"\s+", "", stripped).lower()
                if row_key in seen_rows:
                    continue
                kept_rows.append(line)
                seen_rows.add(row_key)
                for candidate in [parts[2] if len(parts) > 2 else "", parts[3] if len(parts) > 3 else ""]:
                    key = _scene_subject_compare_key(candidate)
                    if key:
                        index_subject_keys.add(key)
                continue

            is_table_header = "|" in stripped and re.search(r"(?i)subject_no|subject_type|subject_name|name_zh|name_en", stripped)
            is_table_separator = bool(re.match(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$", stripped))
            if is_table_header:
                header_lines = [line]
                continue
            if is_table_separator:
                separator_lines = [line]

        if not kept_rows:
            logger.info(
                "[_build_shot_prompts] filtered scene subject index has no matching rows "
                "(full index will NOT be injected) scene_id=%s candidate_count=%s",
                getattr(scene, "id", None),
                len(scene_subject_keys),
            )
            return "", set()

        lines = [
            "# Scene Subject Index",
            "Authoritative filtered Subject Index for this scene only "
            "(environment / linked characters / key props). "
            "Use subject_no/subject_type/subject_name fields as the sole entity naming source; "
            "do not infer subjects outside this list. "
            "Same-main-environment matching identifies the main ENV family for naming and optics only. "
            "env_role / reference_env / derivative_base_zh|en / base_name may prove the same main family; "
            "that match does not authorize putting different derived-environment names into one shot. "
            "Shot merge follows 镜头偏好: a short take splits only when the main environment stays the same and the derived viewpoint changes. "
            "Montage beats whose main environments are completely different must stay in one shot.",
        ]
        lines.extend(header_lines)
        lines.extend(separator_lines if header_lines else [])
        lines.extend(kept_rows)
        logger.info(
            "[_build_shot_prompts] injected filtered scene subject index scene_id=%s candidates=%s rows=%s",
            getattr(scene, "id", None),
            len(scene_subject_keys),
            len(kept_rows),
        )
        return wrap_injection_section("Subject Index", "\n".join(lines).strip() + "\n"), index_subject_keys

    env_narrative = _extract_environment_context_from_text(scene.core_scene_info).strip()
    if env_narrative:
        logger.info(
            "[_build_shot_prompts] using Environment Context from core_scene_info scene_id=%s",
            getattr(scene, "id", None),
        )

    scene_subject_keys = _extract_scene_subject_candidates()
    scene_subject_index_section, index_subject_keys = _build_filtered_scene_subject_index(scene_subject_keys)
    subject_match_keys = set(scene_subject_keys) | set(index_subject_keys)
    scene_subject_image_prompts_section = _build_scene_subject_image_prompts_cn_section(
        project_entities,
        subject_match_keys,
        scene_id=getattr(scene, "id", None),
    )
    # 3. Prepare System Prompt
    system_prompt = ""
    try:
        core_goal_text = scene.core_scene_info or ''
        feature_bundle = resolve_shot_generation_feature_bundle(
            project_metadata=project_context.get("metadata"),
            explicit_features=explicit_features,
            script_text=core_goal_text,
            mode=effective_mode,
        )
        base_prompt_file = str(feature_bundle.get("base_prompt_file") or "skills/shot_generation.md")
        system_prompt = _resolve_prompt_text(base_prompt_file)
        if feature_bundle.get("enabled"):
            system_prompt = render_shot_generation_routed_prompt(system_prompt, feature_bundle)
        project_metadata = project_context.get("metadata") or {}
        max_shot_seconds = _parse_max_shot_seconds(project_metadata.get("max_shot_seconds"))
        shot_preference = project_metadata.get("shot_preference") or DEFAULT_SHOT_PREFERENCE
        merge_gate = _shot_merge_gate_line(shot_preference)
        system_prompt = (
            f"【本场时长上限】MaxShotSeconds={max_shot_seconds}"
            f"（# Project Context「分镜最长秒数」；未注入则默认 {DEFAULT_MAX_SHOT_SECONDS}）。"
            f"鼓励合并门槛=MaxShotSeconds-6={max(0, max_shot_seconds - 6)}。"
            f"合并实际时长上限=MaxShotSeconds+3={max_shot_seconds + 3}。这条只加长已经允许合并的累计，不改短镜头闸：同一主环境不同视角仍先拆；同一视角、蒙太奇、不是蒙太奇的换主仍按原闸进入累计。进入累计后，并入后实际≤该上限也必须并入，即使已过门槛。实际>MaxShotSeconds时表列Duration=MaxShotSeconds，禁止写成16/17/18。未超过最大时长时12、13、14留下。"
            f"镜头偏好={shot_preference}。镜头偏好只决定同一主环境换视角拆不拆镜，不改运镜。另起的镜从该拍建置起笔，不写从上一张转过来；这一拍自己的推、拉、跟、环绕照景别差和情感写。已经合进同一镜的名变才写顺时针、逆时针或反打。不因短镜头改成Static，不因长镜头改成斯坦尼康。"
            f"{merge_gate}"
            f"合镜完成后必须评估每一对上下镜如何合理衔接：转镜运镜与转镜其他要求拆成转出/转入两半，分别写入上镜末P与下镜P1；禁止只写Logic衔接、禁止只改一侧、禁止下镜P1重开Wide。"
            f"进出场不得压成一句：须落地在场者反应、已锁景别跨档与运镜衬托（反应近用Soft Push/Rack，入画出画过程用Follow/Pull Reveal）；上游无反应标upstream_missing_entry_reaction，禁止自造众人震惊，禁止为衬托另选景别。重要角色关键入场（这一拍首次入画，且该人是这一拍的关键人物、入场锚或卖点重点对象）过程改用Slow Follow或Slow Push，24fps+Slow Motion+Speed Ramp，只慢过口到落定；龙套和开场已经在场的人不放慢。"
            f"符合合并逻辑时须一直累计；当前≤门槛必须并入；已过门槛但下一拍并入后实际≤MaxShotSeconds+3也继续并入，超过该上限才封口。短镜头下同一主环境的不同视角不属于合并逻辑，先拆，不进入这条累计；蒙太奇类完全不同的主环境必须进入这条累计，禁止先拆；"
            f"若基准已>MaxShotSeconds，表列Duration强制=MaxShotSeconds，禁止写成超过最大时长的秒数，禁止超时拆镜。未超过最大时长时12、13、14留下。表列Duration小于4时写成4，单拍、合镜一样；不把各拍先补到4再相加，不把单次过幅拉长。单纯高速（语言=0、急飞或直飞、没有追逃也没有绕障）最小4秒；追逐、绕障、贴檐穿楼、穿峡谷、躲障、竞速变线等复杂高速最小8秒。两档都用多几栋楼、几座山或回环把节点合计做到该档，表列Duration不低于该档，不超过最大时长；禁止用停顿把大约两栋的1秒写成4或8秒；禁止各拍先补到4或8再相加。"
            f"镜末语言延续：本镜最后一个Beat为语言类（有非空台词的对白/OS/V.O./旁白/自白等）时，Duration在Duration0之后固定+1s（不参与封口判定，不得被下浮吃掉）；Video末秒须写说完后余韵定格，禁止卡音节切断。"
            f"合镜计时：Beat小计=建置串行+并行核Max(语言/动作/微表情/特效/运镜/音效)，禁止七类分项全额相加灌到MaxShotSeconds；同一衍生环境的后续P环境起幅计0s，不写当前环境、环境保持、仍在该环境、背景参考图；机位和透视与上一P相同的不再写，变了只写变化；该拍进入视频的角色和道具按合拍成片只写还没写过或已经变化的位置、朝向、姿势，再写该拍入戏；已经写过且没有变化的不重抄；跨P同一连续运镜只计一次；ENV微动/窗雨/雨丝/配乐特效=0s。无对白且无复杂动作且无宏大特效的建立/凝视合镜Duration落5–8（~可到9），禁止无撑满内容却填MaxShotSeconds。"
            f"景别构图与镜头角度：镜首与ENV名变Pn抄该拍【建置】拍摄键进Logic与Video。建置有荷兰角=是时，Video写出地平线向已旋的画面左低或画面右低沉下，倾度轻或重、回正落幅或保持照抄，不改机高、俯仰、景别。未锁不另加倾斜。口型、快问快答、双人交付上锁了荷兰角则就地改正。同一衍生环境合镜的后续P，和上一P已经写出的机位、俯仰、视角、透视、构图相同就不再写，只写变了的档和接到新机位的运镜。景别每一P都写该拍建置的那一档，闭集EWS、WS、FS、MS、MCU、CU、ECU，相同也不省。禁止本层另选锁档。建置没有景别，或缺了这一档，就地改正，禁止写成MS。"
            f"上下拍景别与本拍情感：每一拍动笔前先对上一拍、本拍、下一拍的已锁景别（EWS>WS>FS>MS>MCU>CU>ECU），这一步定推还是拉，镜头偏好不参与。本拍更近，同镜Push In或Soft Push，跨两档及以上写出从远到近，禁止Static跳档，跨镜起幅直接是本拍近档；本拍更远，同镜Pull Back或Crane Reveal，落幅停在已锁更远档，跨镜起幅直接是本拍远档；景别相同不推不拉假装换档。再按本拍【改编指导】、卖点、峰谷、叙事、-/~定快慢和光。机位锚、侧、距不挪，只在这一机位上补运镜。焦距、景深、帧率、快门、光和这一景别差写在同一P：收近则格内更窄、景深更浅、光收到脸上；拉开则格内更广、景深更深、光铺开；压迫和砸点压暗并留轮廓光，温情和交付柔光托起，交代不全程慢放。已有重点、收拍、地面追赶手持、硬约束20或运镜参考时不另加第二套。运镜参考落点：推近=Push In或Soft Push，同拍读道具才Crash Zoom；拉开=Pull Back或Crane Reveal；跟随=地面手持前跟或手持背跟，空中和载具Distance Lock Follow；停留=Hold，不占高级配额；环绕=Arc。希区柯克不顶推近。快问快答和双人同框交付不推成只剩一张脸。口型主拍只做同一档微推或拉焦。Video只写技法名和效果，不写景别差、情感这些词。"
            f"影视语言：焦距/视角°/光学/运镜/构图/镜头位置/跟焦/帧率/快门速度/曝光三角/光比/色温/柔硬/色调须可回指Video；每项技术动作点名后须接§四.0该档执行效果（47°标准人眼=日常叙事对话全景纪实无畸变画面自然；84°广角=人物+环境融合近身动作透视自然扩张；107°超广角=大场景灾难宏大环境沉浸式空间感；29°中长焦=人物近景情绪特写背景柔和虚化；18°长焦=五官细节微表情极致压缩景深；8°超长焦=远距离观察偷窥画面扁平化；压迫光影=仅保留轮廓光高光勾勒层次，面部沉入压暗阴影；运镜/构图/机位距侧同样参数+效果）。只把本拍这一档写入该拍，不把其余档的说明句写进同一拍。光学须点名快门速度1/Xs（与帧率同核：24fps冻结=1/96s、微拖=1/48s；48fps冻结=1/192s、微拖=1/96s；60fps冻结=1/240s、微拖=1/120s），允许写1/48s等EXIF速度，禁止只写冻结/微拖不写速度。高速追逐/飙车/急飞须点§四.4B技巧词：光学≥2（Background Motion Blur/Strong Parallax/Speed Tunnel/Ground Rush/Light Streak等）＋运镜≥2（Distance Lock Follow＋Follow/Lead/Car Mount/Hood Mount/Pursuit Cam/Drone Chase/Bank Follow/FPV Dive）＋构图落地≥1（灭点吸力/速度隧道框/运动前留白/追逃同轴/垂直层位叠，只实现已锁构图）；禁止只写Follow或背景糊了。打斗/仙攻/魔法须点§四.4C技巧词：光学≥2（Impact Flash/Dust Burst/Aura Attachment/Particle Lattice/Spatial Warp/Cast Glow/Rune Circle/Spell Beam Volume/Elemental Wash等）＋运镜≥2（Handheld Combat/Attack Axis Track/Whip/Crash Zoom/Bullet Time/Speed Ramp/Scale Contrast/Impact Shake/Orbit Cast/Follow Beam）＋构图落地≥1（攻击同轴/攻防同框/体量对比框/阵形满幅/阵盘铺地/咒束引导线，只实现已锁构图）；快相48/60fps，升格24fps+Ramp；禁止只写快速打斗/金光爆发/放了个魔法。"
            f"来光侧等于光质在这一格的来向，高于项目 Lighting、Tone。光句不写灯、窗、幕墙的登记名。光类照抄建置的阳光、天光或灯光，不另选。光比、主冷暖、柔硬逐字跟色光规划=，译成 Soft Light 或 Hard Light 或混合、Cool 或 Warm 或 Mixed 或 Neutral、High Contrast 或 Medium Contrast 或 Low Contrast。高光色落在打亮的那一块，暗部色落在暗面，点缀只带在高光上，过渡只写在被照到的邻近表面。没有这一行，才用项目 Lighting。光句不写眼神光，不写瞳孔高光，不写 Catchlight。本拍建置或入戏已经点名、并且这一拍在用它发光的道具，主光句后另写这件 PROP 的光打在它照得到的那一块，不新造道具，不改主光来向、射向、打在和三档，不写这件的颜色、形状、大小、材质、纹样。"
            f"最终提示词镜头语言：Video四段须中英专业词并列点名（MCU/OTS/Eye-level/47°标准人眼/29°中长焦/Shallow DOF/Follow Focus/24fps/Key/Fill/Soft Light/Medium Contrast/Cool等）并接§四.0该档执行效果，禁止只点名mm/DOF/Freeze/三分/一臂/技法名不写效果，禁止口语冲淡（有光/推近一点/背景糊了/电影感）。光学视场闭集8°/18°/29°/47°/84°/107°必须写入Video，禁止把ENV名180度当视角档。"
            f"P段描述逻辑：先按合并逻辑把该并的Beat并进同一镜，再写Video。一般一P对应一Beat，必须按播放时间序一一对应（时序不可变，禁止因卖点/高潮倒排Pn，禁止同一Shot把一Beat拆成多个P）；每个Pn必须标本镜内起止秒，写法=(Pn 0s–4s)，P1从0s起、相邻P首尾相接、末P止秒=本镜Duration，禁止只写(P1)无秒；同拍内CHAR/PROP按上游【卖点综合】【情绪峰谷综合】【叙事综合】的重点对象/峰谷承载/关键人物优先写到建置句序、主拍与Associated Entities前列，只覆盖该拍建置已写入的可见角色与道具；该拍暂不可见的不写入这一 Pn，换衍生环境后建置重新写入的才从对应 P 提及；Video以运镜与动作流起笔（禁以ENV或全局风格起笔）；开镜不写「当前环境=」，不写「全程空间锁位」。建置之后写一次背景参考图。同一衍生环境只在开镜写环境建置和背景参考图。后续同衍生环境的P不再写当前环境、空间结构、环境保持、仍在该环境、前环境、背景参考图。机位、俯仰、视角、透视、构图与上一P相同的不再写，只写变了的档。景别每一P都写该拍建置的那一档，相同也不省，缺了不写成MS。合镜不把各拍建置和入戏首尾粘上。按初始建置、运镜、行动、结束建置写成一条：P1写第一拍建置作为初始建置，后拍只写运镜变化和该拍新发生的行动，以及相对上一拍终态变了的位置、朝向、姿势；最后一拍行动之后只补行动没写完的终态。已经写过且没变的不重抄，也不写成仍在原位。这一镜还没写下位置、朝向、姿势的人和道具，必须按本拍建置写下这三项，只写眼睛看着、视线、目光或听到不算。上一拍场记暂不可见、镜头后、景别外或遮挡的人，不写进那一拍，也不把后拍才看得见的听声、转眼、对视提前写进前一拍；本拍建置把他写进画面，先写位置、朝向、姿势再写行动。他在上一拍没挪、没转，也不算已经写过。双人同框建置写了的人，每个人都要建置，不能只留下有动作的那一个。禁止只看合镜第一拍把后拍变化丢掉。建置已写背面朝着镜头、且镜头句不是正前的角色，必须抄位置、朝向、姿势，不把他当成在镜头后面删掉。同一句背面朝着镜头又离他正前，改成正面朝着镜头再抄。建置没有这个人，不补。镜头句写了越过谁的肩，这个人必须有落位和朝向；没有就删掉越过肩。已锁视场照抄，禁止把47改成84。已锁机位距照抄，禁止把三步改成两步。停在椅前、座前、沿的一端不写几步。只有望南才把沿画面左边外沿、从画面右边走向画面左边，改成从远离镜头走向靠近镜头，并把北端或椅前的远离镜头改成靠近镜头这一侧。望东不改这一条。望东、沿东沿从南到北若写成沿着画面左边、从远离镜头向靠近镜头，改回远离镜头的那一条外沿，从画面右边向画面左边，停点留在远离镜头这一侧。90度、坐北朝南写成离他正前、对面的人在靠近镜头且背面朝着镜头，改成镜头对着这张台的窄头，离坐着的人右侧、右侧面朝着镜头；站着的人改到画面右边、左侧面朝着镜头。递接改成沿台面从画面右边到画面左边。入画再写从哪一侧进入，出画写裁出画缘或走出画面，禁止凭空出现或直接消失。ENV名变的P整句抄该拍建置，并写背景切换到参考图ENV:[新]，落幅后背景保持参考图ENV:[新]。不写「因为这一拍当前环境是」。禁止写不再使用上一张环境。禁止写参考@Image，禁止在CHAR/ENV/PROP后写括号锚点（简要特征、外形、尺寸、英文描点）；这些只在提交视频模型时注入，不进页面成稿。四宫方向角标不进Video：角标=、0度·望北、90度·望东、180度·望南、270度·望西、格标题[N度格-左上·北]、四宫度数=、罗盘标都是拼图角标，禁止抄进视频提示词，禁止生成到画面上。ENV的{{N}}度名字和镜头47°/84°留下。合拍后P1先写初始建置再写这一拍行动。后续同环境P不把该拍建置全文再贴一遍，只写变了的项和这一拍行动。不把后拍建置收进前拍入戏，不把多拍揉进同一个P。禁止把两拍建置揉成一句，禁止用承上掩盖入戏里的变化；成稿顺序=运镜与动作流→两光影段→全局动态风格→品质收束；禁止另起物理文字段。画面轴、沿X线、沿Y线、Z和不画成线都不进Video。位置只用人话里的画面左、画面右、靠近镜头、远离镜头。抄建置时删掉不出画、不把四格拼成全景、光学距=、两手空着、身上没有佩戴、正是某位、和该位离镜头一样远、入画盖不到的门的开合方向、跨距=、用时=、时速=。全局动态风格只写一句制式、可见气质和帧率。光线连动弧光不重抄上一段已经写下的来向、射向、光类、三档、颊缘、高光色、暗部色、Fill、阴影和快门。各拍都没变，只写与上段相同。变了只写变了的那一项，不把整句光再写一遍。不写情绪判词。品质收束不写高清细节丰富，不写名牌规则长句，不写坐标禁令。"
            f"合拍逐拍带上建置ENV：出表前按本镜合镜Beat叙事序逐拍核对。每一拍读该拍【建置】首句当前环境=的完整名。删掉「当前环境=」这个键时，环境名仍留下。本镜第一拍，以及这一拍的名和上一拍逐字不同的拍，对应P的Video必须可检索ENV:[这一拍完整名]：镜首写背景参考图为，名变写背景切换到参考图和落幅后背景保持。和上一拍逐字相同的拍，这一名已经写在本镜前一段，后续P不再重写背景参考图；Logic的ENV:与Associated Entities仍须有这一名。同环境后拍省掉环境套话，也省掉已经写过且没有变化的位置、朝向、姿势。变了的项，以及这一镜还没写下位置、朝向、姿势的人和道具，必须留下。只写眼睛看着、视线或听到不算留下。上一拍镜头后、本拍建置写进画面的人，必须在该拍行动前写下这三项。环境名不省。这一镜里某个用到的角色或道具，位置、朝向或姿势一次都没出现，或变了却没写，或只写了眼神，这一镜失败生成。任一拍的完整名没有留在本镜Video对应段、Logic ENV:或实体列，这一镜失败生成，整镜重写，禁止出表。"
            f"合镜清点写入镜头逻辑：合镜Beat含+时，Video写完后在Shot Logic写建置清点和环境清点，不写进Video。建置清点按叙事序逐个角色、逐件道具写CHAR或PROP、落在哪一P、已建置。已建置表示该P视频句已经写下位置、朝向、姿势。只写眼睛看着、视线或听到不能标已建置。没进视频的人不进这条。环境清点每个不同环境写一次：镜首是点名=背景参考图为、转场=镜首；名变是点名=背景切换到参考图、转场=视频里已经写下的那一式运镜。同名不重写。少一人、少一件、少一个环境，或名变没有转场运镜，失败生成，整镜重写，禁止出表。单拍不写这两条。短镜头同一主环境不同视角仍然先拆，不靠环境清点留在同一镜。"
            f"音效：上游【音效】在<>内，嵌在对应动作或运镜句上并保持原符号，与配合=同一瞬间同拍同频；禁止堆到段末或光影段；禁止把音效改写成{{}}。"
            f"配乐：不写入 Video。禁止写配乐起、配乐续、配乐变、配乐收、（听感）和配乐响亮可闻。品质收束「无背景音乐」按字面执行，视频模型不生成配乐。Logic 写配乐:出声=后期｜一条｜各P的态与音量；听感、乐器、质量、混响留在上游【配乐】，不进 Logic，不进 Video。宣传片音量只抄进 Logic，不写进 Video。"
            f"名牌从文戏【名牌前后标签】按标准行截取。进视频=是或出字=模型直出：主标和副标写进对应P一次，画幅在人物下方叠出、画幅顶部中央叠出或画幅在道具下方叠出，写上字体、样式、字色、字级，句末名牌出字=模型直出。不写落位=，不写须清晰可读，不写禁大字占幅。禁止写名牌字样，禁止写本P禁止生成该名牌字形。进视频=否，或出字=烧制、后期烧录、后期烧制（未写也按这一路）：Video 不写主标、副标、字体、样式、字色、画面打出、名牌字样，Logic 也不写名牌:，不写禁止生成名牌的句子。整段名牌不进入视频提示词，不提交给模型。已锁模型直出不得改成后期烧录。已锁后期烧录不得改成模型直出。禁止另起物理文字段；品质收束不写名牌规则，也不再抄主标、副标或花字「文案」；无字幕=禁对白硬字幕，不删已经进 Video 的名牌与花字。禁止写名牌出字=烧制，禁止写烧录=libass、手写=禁、文案=。非常规道具和宣传片产品只在进视频=是时抄上游已写的种类=道具且上屏=待落。"
            f"花字逐字上屏：引号内每个字单独成形。印章不压字：印=句外旁侧｜压字=禁｜替字=禁，印面不得盖住任一笔画，不得占一个字的格子。出字=后期烧录或烧录=libass时禁止写画幅叠出片内图形花字，禁止视频模型描这些字。出字=模型直出时由视频模型画字，禁止写烧录=libass，诗眼下必须叠出联系行「热线原文」，「地址原文」，落位=句下，字级=小，须清晰可读，逐字照抄，禁止写本P禁止生成热线，禁止省略热线或地址。出字=舍则该P不写花字。未写明出字时默认出字=模型直出，由视频模型画字，禁止写烧录=libass。出字=后期烧录才走字卡专镜并写烧录=libass｜手写=禁：场景底只出画面，禁止视频模型描这些字，印章另层不进字盒，联系行写 CTA=「热线原文｜地址原文」｜字级=小｜落位=句下。字卡不是CHAR/PROP/ENV。有旁白的P不出花字。配套热线/英文字级=小。联系行不算第二条花字，禁止替换诗眼，禁止只留号码丢掉地址，禁止改成垂询热线；上游没给热线与地址则不自造。"
            f"光影两段（动态连续光影/焦点、光线连动弧光）不得省略。完整光句只写在动态连续光影/焦点，只写一次。光线连动弧光不得把这一句再写一遍。没变只写与上段相同。"
            f"上游放大应答：凡上游指导/峰值放大/低点放大/构图综合/运镜参考等要求下游加强放大的项，覆盖镜头须在已锁构图、运镜、俯仰视角三轴同时给出可核销应答（Logic填上游放大应答，Video有P段落点）；禁止为放大改锁档、禁止运镜参考推近却全程Static。"
            f"情节升格：是否升格认上游节奏(-/~)与情节源，以及硬约束20场景库。对上的那一下必须24fps+Slow Motion+Speed Ramp，局部慢0.9–2.7s，只钉这一下。本质是这一下把在场、局势、胜负、归属、生死或收场落成不可逆的新状态，只慢这一下落定；场景库是例子，同类同此处理。前置不对上不进库：vip入场落定=关键人物、入场锚或重点对象，身形从门口或画外过口直到站定｜重大改写落地=这一拍已锁转折或剧情重大推进，选择、身份、关系或筹码在这一下写完｜决胜命中受力=这一下改写胜负，打中、挡住、对撞、炸开或破防的接触｜关键离手落点=这一下交出筹码或证物，东西离开手，落到对方或面上｜生死临界接坠=这一下决定生死，离缘、坠到弧顶、将触地，或手刚好接住｜收场终局定格=收场前最后一击、最后一步或最后一次交付，然后停住。入场用Slow Follow或Slow Push，改写用Slow Push或Slow Dolly。重大剧情只认这一拍已锁的转折、剧情重大推进落点，或救猫咪的Inciting、Midpoint、BreakTwo、BreakThree、AllIsLost、Finale并且这一拍正在改写选择、揭示、身份、关系或筹码。已锁收拍、重点、地面追赶跑动、打斗命中不另加第二套运镜，只放慢落幅。对上本质的同类同一处理；普通进出和普通对白仍不放慢。禁止60fps冒充升格。禁止把关键人物、入场锚、转折、剧情重大推进和场景库标签写进Video。"
            f"高级运镜：已有重点、收拍、地面追赶手持、硬约束20或运镜参考时，那一招就是本场高级，不另点希区柯克。这些都空着，才在高潮/弧光/卖点揭示按景别差的方向从§四.5点名一处；更近选推近一类，更远选拉开一类，景别相同才用希区柯克（机位与变焦反向，脸幅近似不变，须写起落视角）。口型主拍、快问快答、双人同框交付不挂变焦、环绕、航拍、子弹时间。荷兰角不从高级运镜另择，只执行建置已锁的那一拍，不改机高、俯仰、景别。升降揭示、航拍、贴地、主观可按这一拍揭示合理改机高、俯仰或过程景别，落幅写明改到哪一档，不把建置已经是这一档当成才能点名的条件；机位锚、侧、距留下。禁止Crash与Dolly Zoom同相，禁止无锚堆名，禁止镜头偏好改运镜名。选运镜前先读该拍建置串场借鉴，只确认这一拍落在整场景别和构图变化的哪一步，不从这场里选运镜。Logic写串场=沿用。再读拍法借鉴。有这一键且对上已锁景别差、重点、收拍、手持、运镜参考的，沿用这一拍法，写拍法=沿用。对不上可以另选一部可核验的院线或经典影视，只借运镜，写拍法=另选，并写编排=拍法借鉴的作品和场面，不改景别、机位、拍法、构图。没有拍法借鉴时，这一镜特别对得上才写拍法=适用，否则不写拍法，不自造作品。作品名和场面只留在Logic运镜，不进Video，不代替技法名和效果。缺串场借鉴标upstream_missing_scene_ref，不自造作品，也不改已锁机位。"
            f"打斗帧率节奏：近身连击/缠斗/追逐等常速快相位须按场面抬到48/60fps高帧率（决战优先60；Video点名fps，动作更密更利落）；命中升格与对峙仍24fps电影帧+升格钉点。高帧率不等于升格。禁止快打全程24fps发糊，禁止升格段写成60fps快放。"
            f"下文合镜封口、Duration钳制、未继续合并说明一律用该值，禁止回退写死 15（除非本场即默认 15）。\n\n"
            + system_prompt
        )
    except Exception as e:
        logger.error(f"Failed to load shot generation prompt stack: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Shot generation prompt stack could not be loaded: {str(e)}")

    # Environment Context is now a separate field in the table

    episode_public_id, scene_public_id = _authoritative_episode_and_scene_ids(db, scene)
    logger.info(
        "[_build_shot_prompts] injected shot ids scene_row=%s episode_id=%s scene_id=%s scene_no=%s",
        getattr(scene, "id", None),
        episode_public_id,
        scene_public_id,
        getattr(scene, "scene_no", None),
    )
    locked_body = load_shot_locked_body(db, int(getattr(scene, "episode_id", 0) or 0), scene_public_id)
    from app.services.shot_derived_subject_check import (
        filter_shot_locked_to_beats,
        slice_core_scene_to_beats,
    )

    had_guidance = shot_locked_has_guidance(locked_body)
    if only_beat_ids:
        locked_body = filter_shot_locked_to_beats(locked_body, only_beat_ids)
    locked_section = format_shot_locked_injection(locked_body)
    core_goal_for_shot = core_goal_text
    if only_beat_ids:
        core_goal_for_shot = slice_core_scene_to_beats(core_goal_for_shot, only_beat_ids)
    if had_guidance:
        core_goal_for_shot = strip_guidance_lines(core_goal_for_shot)
    from app.services.flower_text_ass import strip_burn_nameplates_for_llm

    core_goal_for_shot = strip_burn_nameplates_for_llm(core_goal_for_shot)
    locked_section = strip_burn_nameplates_for_llm(locked_section)
    core_scene_info_block = wrap_injection_section(
        "Core Scene Info",
        f"""| Field | Value |
| :--- | :--- |
| **Episode ID** | {episode_public_id} |
| **Scene ID** | {scene_public_id} |
| **Scene No** | {scene.scene_no or ''} |
| **Scene Name** | {scene.scene_name or ''} |
| **Environment Anchor** | {scene.environment_name or ''} |
| **Environment Context** | {env_narrative or 'N/A'} |
| **Linked Characters** | {scene.linked_characters or ''} |
| **Key Props** | {scene.key_props or ''} |
| **Core Goal** | {core_goal_for_shot} |""",
    )

    if only_beat_ids:
        beat_label = "+".join(f"Beat{num}" for num in only_beat_ids)
        shot_id_label = str(single_shot_id or "").strip() or f"{scene_public_id}_SHxx"
        instruction = f"""# Instruction
本次只重写一镜，只覆盖 {beat_label}。Core Scene Info 里只有这些拍。项目信息、分镜锁定里的场级条目、Subject Index、衍生环境宫格与整场分镜生成相同。
1. Output exactly one Shot List markdown table row. Shot ID is fixed as `{shot_id_label}`. Scene ID is `{scene_public_id}`.
2. Beat-Shot映射 first segment must be `合镜Beat={beat_label}`. Do not add other beats. Do not write `单Beat=` or `合镜=`.
"""
    else:
        instruction = f"""# Instruction
1. Analyze `# Core Scene Info` Beats and break them down into shots per §三.3.
2. Output exactly one Shot List markdown table. Do not copy prompt example/template rows (e.g. `{{Scene ID}}_SHzz` or a second header).
3. Scene opening / OT- / 吸睛 must be P segments inside the Shot that covers Beat 1 — never an extra Shot outside Beat-Shot mapping.
4. Every Beat must appear in some row's `Beat-Shot映射`; do not invent unmapped opening shots. The first segment of that field is always `合镜Beat=BeatN` or `合镜Beat=BeatN+BeatM+...` (no spaces, narrative order, same n as upstream `[BEAT_START:n]`). Single-beat shots use the same key. Do not write `单Beat=` or `合镜=蒙太奇链` in place of the beat list. Montage may add `｜链=蒙太奇` after the list.
5. Episode ID and Scene ID in `# Core Scene Info` are authoritative. Copy Scene ID `{scene_public_id}` onto every row. Shot ID is `{scene_public_id}_SHzz` (zz zero-padded from 01). Do not refuse because Scene No is numeric, and do not invent a different EP/SC from Scene No.
6. Every named environment subject, opening, wall, door, window, and light in Video or Logic must already appear in the matching derived-environment cell under 【衍生环境信息】. A name that is not in that cell is an error. CHAR and PROP tags are not environment subjects. Do not invent a window.
"""
    user_input = f"""{project_context_section}

{locked_section}
{core_scene_info_block}

{scene_subject_index_section}
{scene_subject_image_prompts_section}
{instruction}
"""
    
    return system_prompt, user_input


def _extract_shot_regenerate_marker(raw_logic: str) -> Tuple[Optional[str], str]:
    text = str(raw_logic or "").strip()
    if not text:
        return None, ""

    if re.search(r"=更新分镜\s*$", text):
        return "update", re.sub(r"\s*=更新分镜\s*$", "", text).strip()
    if re.search(r"=补充分镜\s*$", text):
        return "add", re.sub(r"\s*=补充分镜\s*$", "", text).strip()
    return None, text


def _build_shot_regenerate_prompts(
    db: Session,
    scene: Scene,
    project: Project,
    *,
    staged_markdown: str,
    additional_instructions: str,
    mode: Optional[str],
    explicit_features: Optional[Dict[str, Any]],
) -> Tuple[str, str]:
    system_prompt, base_user_prompt = _build_shot_prompts(
        db,
        scene,
        project,
        mode=mode,
        explicit_features=explicit_features,
    )

    safe_markdown = str(staged_markdown or "").strip()
    safe_instructions = str(additional_instructions or "").strip() or "(none)"

    runtime_rules = (
        "# Runtime Regeneration Rules\n"
        "You are not generating a full fresh shot list. You are producing a selective supplement/update diff against the current staged shot markdown.\n"
        "Return a markdown table only. Do not add prose before or after the table.\n"
        "Only include rows that need to change or be newly inserted. Omit unchanged rows entirely.\n"
        "For an existing shot that should be modified, preserve its existing Shot ID exactly and append '=更新分镜' to the end of 'Shot Logic (CN)'.\n"
        "For a newly inserted shot, create a Shot ID derived from its neighboring base shot using an underscore numeric suffix such as '_1', '_2', and append '=补充分镜' to the end of 'Shot Logic (CN)'.\n"
        "Every returned row must include a valid marker in 'Shot Logic (CN)' so downstream import can distinguish updates from additions.\n"
        "Do not rewrite or renumber unaffected shots.\n"
        "Keep the table schema compatible with the staged shot markdown table.\n"
    )

    user_prompt = (
        "# Scene Context Reference\n"
        "The following block is the authoritative current scene context, including project context, scene text, and subject index.\n\n"
        f"{str(base_user_prompt or '').strip()}\n\n"
        f"{runtime_rules}\n"
        "# Current Staged Shot Markdown (Authoritative Baseline)\n"
        "Use this markdown table as the source of truth for current shot order, existing Shot IDs, and current content.\n\n"
        f"{safe_markdown}\n\n"
        "# User Supplement Instructions\n"
        f"{safe_instructions}\n"
    )
    return system_prompt, user_prompt


def _resolve_scene_for_shot_persist(
    db: Session,
    *,
    scene_id: int,
    episode_id: Optional[int] = None,
    scene_no: Optional[str] = None,
) -> Tuple[Any, Optional[int]]:
    """
    Resolve the workspace scene row to persist shot markdown onto.

    During script-analysis orchestration, a purge+reimport can replace the row
    while ai_generate_shots LLM is in flight. Prefer the original id when still
    active; if missing or soft-deleted, fall back to the active scene in the same
    episode with the same scene_no.
    Returns (scene, remapped_from_scene_id|None).
    """
    from app.services.deletion_ops import _is_soft_deleted

    scene = db.query(Scene).filter(Scene.id == int(scene_id)).first()
    if scene is not None and not _is_soft_deleted(scene):
        return scene, None

    ep_id = int(episode_id or getattr(scene, "episode_id", None) or 0)
    resolve_scene_no = scene_no or (getattr(scene, "scene_no", None) if scene is not None else None)
    keys = [
        str(k or "").strip()
        for k in _scene_no_lookup_keys(resolve_scene_no, scene_id=resolve_scene_no)
        if str(k or "").strip()
    ]
    if ep_id <= 0 or not keys:
        return None, None

    candidates = (
        db.query(Scene)
        .filter(Scene.episode_id == ep_id, _active_scene_clause())
        .order_by(Scene.id.desc())
        .all()
    )
    key_set = {k.upper() for k in keys}
    for row in candidates:
        row_keys = {
            str(k or "").strip().upper()
            for k in _scene_no_lookup_keys(getattr(row, "scene_no", None), scene_id=getattr(row, "scene_no", None))
            if str(k or "").strip()
        }
        if row_keys & key_set:
            return row, int(scene_id)
    return None, None


def _persist_scene_shot_generation_result(
    *,
    db: Session,
    scene_id: int,
    raw_text: str,
    markdown_text: str,
    rows: List[Dict[str, Any]],
    usage: Optional[Dict[str, Any]] = None,
    episode_id: Optional[int] = None,
    scene_no: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Persist LLM shot-generation output to scene staging storage only.
    This method does NOT import into Shot table.
    """
    markdown_text = stabilize_shot_logic_merged_beats(str(markdown_text or ""))
    stabilize_merged_beats_in_shot_rows(rows)
    result_wrapper = {
        "timestamp": now_bj_iso(),
        "raw_text": str(raw_text or ""),
        "content": list(rows or []),
        "usage": usage or {},
        "warnings": [],
    }
    # The original ORM instance may be detached after _release_db_connection;
    # reload a session-bound instance before applying updates.
    scene, remapped_from = _resolve_scene_for_shot_persist(
        db,
        scene_id=int(scene_id),
        episode_id=episode_id,
        scene_no=scene_no,
    )
    if not scene:
        raise HTTPException(status_code=404, detail="Scene not found")
    persist_scene_id = int(getattr(scene, "id", 0) or 0)
    if remapped_from is not None:
        warning = (
            f"Original scene_id={remapped_from} was replaced during generation; "
            f"persisted to active scene_id={persist_scene_id} scene_no={getattr(scene, 'scene_no', '')}"
        )
        result_wrapper["warnings"].append(warning)
        result_wrapper["remapped_scene_id"] = persist_scene_id
        result_wrapper["requested_scene_id"] = int(remapped_from)
        logger.warning("[shot_generation.persist] %s", warning)
    scene.ai_shots_result = str(markdown_text or "")
    db.commit()
    logger.info(
        "[shot_generation.persist] saved scene_id=%s markdown_len=%s rows=%s remapped_from=%s",
        persist_scene_id,
        len(scene.ai_shots_result or ""),
        len(result_wrapper.get("content") or []),
        remapped_from,
    )
    return result_wrapper
