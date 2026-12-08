# -*- coding: utf-8 -*-
"""Per-scene Stage-1 subskill orchestration."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.all_models import Episode, LLMCallLog, Project, ScriptProgressPipelineNode, User
from app.schemas.agent import AnalyzeSceneRequest
from app.schemas.user_auth import (
    USER_ACTIVE_LEVEL_DEFAULT,
    resolve_user_batch_parallel_limit,
)
from app.services.db_session_utils import _release_db_connection, _snapshot_user_principal
from app.services.scene_markdown_orchestration import _extract_analysis_text_from_result
from app.core.prompt_injection import strip_injection_section, wrap_injection_section
from app.services.script_analysis_flow import (
    COMPREHENSIVE_INFO_PATTERN,
    SCENES_BLOCK_END_TOKEN,
    SCENES_BLOCK_START_TOKEN,
    SPECIAL_SCENE_ANALYSIS_PATTERN,
    SceneMarkerParseError,
    build_scene_box_measure_injection,
    build_scene_entity_token_brief,
    build_scene_subskill_task_payloads,
    coerce_target_scene_ids_for_orchestration,
    extract_env_block_from_scene_text,
    parse_scene_units_from_markers,
    parse_special_scene_analysis_blocks,
    load_scene_subskill_results_map,
    load_stage1_output_text,
    lookup_persisted_scene_subskill_steps,
    persist_scene_subskill_named_step,
    clear_scene_subskill_step_results,
    persist_script_optimization_stage,
    upsert_pipeline_node_status,
    upsert_workspace_scene_from_staging,
)
from app.services.script_analysis_flow.framing_visibility import prepend_visibility_range
from app.services.script_analysis_flow.derived_env_ingest import (
    DERIVED_ENV_EXTRACT_BLOCK_PATTERN,
    DERIVED_ENV_TAG_PATTERN,
    build_derived_env_frame_anchor_injection,
    collapse_duplicate_derived_environment_sections,
    ingest_derived_environments_from_framing,
)
from app.core.time_utils import now_bj_iso
from app.services.script_analysis_flow.environment_reuse import (
    SCENE_ENV_IDENT_PATTERN,
    build_reused_main_environment_injection,
    build_reused_environment_patch,
    collect_episode_env_blocks_by_name,
    collect_project_main_environment_catalog,
    extract_scene_env_ident_block,
    parse_scene_env_ident_items,
    script_has_environment_plan_payload,
)
from app.services.soft_delete import _active_episode_clause
from app.services.subject_index_resolve import (
    build_project_visual_backfill_readonly_injection,
    extract_project_visual_backfill_object,
    merge_project_visual_backfill_into_result_text,
    strip_project_visual_backfill_sections,
)

logger = logging.getLogger("api_logger")


def _rollback_after_db_error(db: Session, label: str) -> None:
    """A swallowed DB error aborts the Postgres transaction until rollback."""
    try:
        db.rollback()
    except Exception:
        logger.warning("[scene_subskill_pipeline] rollback failed after %s", label, exc_info=True)


def _commit_scene_subskill_status(
    task_db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    status: str,
    progress_percent: float,
    runtime_meta: Dict[str, Any],
    error_code: Optional[str],
    error_message: Optional[str],
) -> None:
    """Write a terminal scene status even if the raising statement aborted the transaction.

    Leaving the row on running is what disables every rerun button for that scene.
    """
    def _write(db: Session) -> None:
        upsert_pipeline_node_status(
            db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            script_id=f"episode:{int(episode_id)}",
            node_name="scene_subskill_scene",
            scene_id=str(scene_id or ""),
            status=status,
            progress_percent=float(progress_percent),
            runtime_meta=dict(runtime_meta or {}),
            error_code=error_code,
            error_message=error_message,
        )
        if str(status or "").strip().lower() == "failed":
            _fail_open_scene_rerun_locks(
                db,
                project_id=int(project_id),
                episode_id=int(episode_id),
                scene_id=str(scene_id or ""),
                error_code=error_code,
                error_message=error_message,
            )
        db.commit()

    try:
        task_db.rollback()
    except Exception:
        pass
    try:
        _write(task_db)
        return
    except Exception:
        logger.exception(
            "[scene_subskill_pipeline] scene status write failed scene=%s status=%s",
            scene_id,
            status,
        )
        try:
            task_db.rollback()
        except Exception:
            pass
    fresh = SessionLocal()
    try:
        _write(fresh)
    except Exception:
        logger.exception(
            "[scene_subskill_pipeline] fresh scene status write failed scene=%s status=%s",
            scene_id,
            status,
        )
        try:
            fresh.rollback()
        except Exception:
            pass
    finally:
        _release_db_connection(fresh)


class SceneSubskillCancelled(Exception):
    """Parent analysis task was canceled; do not start the next scene step."""


def _raise_if_parent_task_cancelled() -> None:
    from app.services.task_manager import is_current_task_cancel_requested

    if is_current_task_cancel_requested():
        raise SceneSubskillCancelled()

DRAMA_PROMPT = "skills/scene_analysis_feature_stack/scene_planning_1_subskill_drama_standardization.md"
COMBAT_PROMPT = "skills/scene_analysis_feature_stack/scene_planning_1_subskill_combat.md"
WORLD_LAYOUT_PROMPT = "skills/scene_analysis_feature_stack/scene_planning_1_subskill_world_layout.md"
FRAMING_PROMPT = "skills/scene_analysis_feature_stack/scene_planning_1_subskill_derived_framing.md"
STAGING_PROMPT = "skills/scene_analysis_feature_stack/scene_planning_1_subskill_staging_env.md"
# Hard contract: after enhance + main-env splice, these LLM steps are serial and complete.
PIPELINE_CONTRACT_VERSION = "world-then-camera-v7"
SCENE_SUBSKILL_POST_ENV_STEPS: Tuple[Tuple[str, str], ...] = (
    ("world_layout", WORLD_LAYOUT_PROMPT),
    ("derived_framing", FRAMING_PROMPT),
    ("staging", STAGING_PROMPT),
)

_SUBSKILL_ACTION_LABELS = {
    DRAMA_PROMPT: "文戏增强",
    COMBAT_PROMPT: "武戏增强",
    WORLD_LAYOUT_PROMPT: "物理编排",
    FRAMING_PROMPT: "拍摄编排",
    STAGING_PROMPT: "建置与入戏",
}
_SUBSKILL_FUNCTION_NAMES = {
    DRAMA_PROMPT: "script_analysis_scene_subskill_drama",
    COMBAT_PROMPT: "script_analysis_scene_subskill_combat",
    WORLD_LAYOUT_PROMPT: "script_analysis_scene_subskill_world_layout",
    FRAMING_PROMPT: "script_analysis_scene_subskill_derived_framing",
    STAGING_PROMPT: "script_analysis_scene_subskill_staging",
}
_SUBSKILL_STEP_PROGRESS = {
    "drama": 12.0,
    "combat": 34.0,
    "vfx": 34.0,
    "xian": 34.0,
    "wait_env": 48.0,
    "world_layout": 54.0,
    "derived_framing": 66.0,
    "wait_env_asset": 70.0,
    "staging": 82.0,
}
_BEAT_FRAMING_PLAN_PATTERN = re.compile(r"【Beat景别构图方案】")
_BEAT_PLACEMENT_PATTERN = re.compile(r"【(?:Beat主体定位|角色道具世界分布图|角色道具宫格分布图)】")
_LEGACY_COMBAT_PROMPTS = {
    "skills/scene_analysis_feature_stack/scene_planning_1_subskill_vfx.md": COMBAT_PROMPT,
    "skills/scene_analysis_feature_stack/scene_planning_1_subskill_xian_attack.md": COMBAT_PROMPT,
}
_COMBAT_COMPLETION_MARKERS = (
    "[COMBAT_SUBSKILL_OUTPUT_END]",
    "[VFX_SUBSKILL_OUTPUT_END]",
    "[XIAN_ATTACK_OUTPUT_END]",
)
_SUBSKILL_COMPLETION_MARKERS = {
    DRAMA_PROMPT: "[DRAMA_STANDARDIZATION_OUTPUT_END]",
    COMBAT_PROMPT: "[COMBAT_SUBSKILL_OUTPUT_END]",
    WORLD_LAYOUT_PROMPT: "[WORLD_LAYOUT_OUTPUT_END]",
    FRAMING_PROMPT: "[DERIVED_FRAMING_OUTPUT_END]",
    STAGING_PROMPT: "[STAGING_ENV_OUTPUT_END]",
}
for _legacy_prompt, _combat_prompt in _LEGACY_COMBAT_PROMPTS.items():
    _SUBSKILL_ACTION_LABELS[_legacy_prompt] = _SUBSKILL_ACTION_LABELS[_combat_prompt]
    _SUBSKILL_FUNCTION_NAMES[_legacy_prompt] = _SUBSKILL_FUNCTION_NAMES[_combat_prompt]
    _SUBSKILL_COMPLETION_MARKERS[_legacy_prompt] = _SUBSKILL_COMPLETION_MARKERS[_combat_prompt]
_ENV_BLOCK_WITH_COVERAGE_PATTERN = re.compile(
    r"\s*`?\[ENV_BLOCK_START(?:\:[^\]]+)?\]`?.*?"
    r"`?\[ENV_BLOCK_END(?:\:[^\]]+)?\]`?"
    r"(?:\s*【Beat→衍生ENV剧情覆盖矩阵】.*?【ENV覆盖综合】[^\r\n]*)?",
    re.IGNORECASE | re.DOTALL,
)
_DERIVED_ENV_EXTRACT_ANY = re.compile(
    r"`?\[DERIVED_ENV_EXTRACT_START(?::[^\]]+)?\]`?.*?"
    r"`?\[DERIVED_ENV_EXTRACT_END(?::[^\]]+)?\]`?",
    re.IGNORECASE | re.DOTALL,
)
_DERIVED_ENV_EXTRACT_UNCLOSED = re.compile(
    r"`?\[DERIVED_ENV_EXTRACT_START(?::[^\]]+)?\]`?.*?"
    r"(?=(?:\r?\n\[BEAT_STREAM)|(?:\r?\n\[SCENE_CONTENT)|(?:\r?\n\[SCENE_END)|(?:\r?\n\[SCENES_BLOCK_END)|$)",
    re.IGNORECASE | re.DOTALL,
)
_ENV_PLAN_WAIT_SECONDS = 1200.0
_ENV_PLAN_POLL_SECONDS = 1.5
_ENV_PLAN_EMPTY_GRACE_POLLS = 3
# A previous run leaves environment_plan on failed. The next analysis marks
# that node running a moment later. Aborting on the first poll freezes every
# scene on STAGING_ENVIRONMENT_PLAN_FAILED and the cell never leaves it.
_ENV_PLAN_STALE_FAILED_GRACE_POLLS = 8
_SUBSKILL_START_ALIASES = {
    "drama": "drama",
    "drama_opt": "drama",
    "combat": "combat",
    "combat_opt": "combat",
    "vfx": "combat",
    "xian": "combat",
    "layout": "layout",
    "layout_opt": "layout",
    "world_layout": "layout",
    "framing": "framing",
    "framing_opt": "framing",
    "derived_framing": "framing",
    "wait_env": "layout",
    "wait_env_asset": "staging",
    "staging": "staging",
    "staging_opt": "staging",
    "staging_env": "staging",
}


def _subskill_action_label(prompt_file: str) -> str:
    return _SUBSKILL_ACTION_LABELS.get(prompt_file, "逐场子技能")


def resolve_subskill_start_group(raw_payload: Optional[Dict[str, Any]] = None) -> str:
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    raw = str(
        payload.get("start_from_step")
        or payload.get("target_subskill")
        or payload.get("subskill_group")
        or "drama"
    ).strip().lower()
    return _SUBSKILL_START_ALIASES.get(raw, "drama")


def payload_has_explicit_subskill_start(raw_payload: Optional[Dict[str, Any]] = None) -> bool:
    payload = raw_payload if isinstance(raw_payload, dict) else {}
    return bool(
        str(payload.get("start_from_step") or "").strip()
        or str(payload.get("target_subskill") or "").strip()
        or str(payload.get("subskill_group") or "").strip()
    )


@dataclass(frozen=True)
class SceneSubskillResume:
    start_group: str
    current_block: str
    called: Tuple[str, ...]
    skipped_reason: str = ""


_PERSISTED_STEP_MARKERS = {
    "drama": ("[DRAMA_STANDARDIZATION_OUTPUT_END]",),
    "combat": (
        "[COMBAT_SUBSKILL_OUTPUT_END]",
        "[VFX_SUBSKILL_OUTPUT_END]",
        "[XIAN_ATTACK_OUTPUT_END]",
    ),
    "layout": ("[WORLD_LAYOUT_OUTPUT_END]",),
    "framing": ("[DERIVED_FRAMING_OUTPUT_END]",),
    "staging": ("[STAGING_ENV_OUTPUT_END]",),
}


_SUBSKILL_STEP_ORDER = ("drama", "combat", "layout", "framing", "staging")
_SUBSKILL_START_BUSINESS = {
    "drama": "文戏优化",
    "combat": "武戏增强",
    "layout": "物理编排",
    "framing": "拍摄编排",
    "staging": "建置入戏",
}
_SUBSKILL_OUTPUT_BUSINESS = {
    "drama": "文戏优化稿",
    "combat": "武戏增强稿",
    "layout": "物理编排稿",
    "framing": "拍摄编排稿",
    "staging": "建置入戏稿",
}


def scene_subskill_rerun_downstream_steps(start_group: str) -> List[str]:
    group = str(start_group or "").strip() or "drama"
    if group not in _SUBSKILL_STEP_ORDER:
        return ["staging"]
    return list(_SUBSKILL_STEP_ORDER[_SUBSKILL_STEP_ORDER.index(group) :])


def scene_subskill_rerun_cleanup_plan(start_group: str) -> Dict[str, Any]:
    steps = scene_subskill_rerun_downstream_steps(start_group)
    return {
        "start_group": str(start_group or "").strip() or "drama",
        "start_label": _SUBSKILL_START_BUSINESS.get(start_group, "逐场优化"),
        "steps": steps,
        "output_labels": [_SUBSKILL_OUTPUT_BUSINESS[key] for key in steps if key in _SUBSKILL_OUTPUT_BUSINESS],
        "clear_derived_env": str(start_group or "") in {"drama", "combat", "layout", "framing"},
        "clear_workspace_scene": False,
        "clear_shots": True,
    }


def _derived_env_names_from_framing_text(text: str) -> List[str]:
    from app.services.script_analysis_flow.derived_env_ingest import DERIVED_ENV_TAG_PATTERN

    names = []
    for match in DERIVED_ENV_TAG_PATTERN.finditer(str(text or "")):
        name = str(match.group(1) or "").strip()
        if name:
            names.append(name)
    return list(dict.fromkeys(names))


def _soft_delete_workspace_for_scene_rerun(
    db: Session,
    *,
    episode_id: int,
    scene_id: str,
) -> Dict[str, int]:
    from app.services.deletion_ops import _soft_delete_shots
    from app.services.scene_no_utils import _find_active_scene_by_scene_no

    scene = _find_active_scene_by_scene_no(
        db,
        episode_id=int(episode_id),
        scene_no=scene_id,
        scene_id=scene_id,
    )
    if scene is None:
        return {"scenes": 0, "shots": 0, "workspace_scene_id": 0}
    scene_pk = int(getattr(scene, "id", 0) or 0)
    deleted_shots = _soft_delete_shots(db, scene_id=scene_pk) if scene_pk > 0 else 0
    scene.core_scene_info = None
    scene.ai_shots_result = None
    return {
        "scenes": 0,
        "shots": int(deleted_shots or 0),
        "workspace_scene_id": scene_pk,
        "core_scene_info_cleared": True,
        "ai_shots_result_cleared": True,
    }


def _soft_delete_derived_env_named(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    names: List[str],
) -> int:
    from app.models.all_models import Entity
    from app.services.deletion_ops import _soft_delete_entities
    from app.services.script_analysis_flow.derived_env_ingest import _is_derived_environment_entity
    from app.services.soft_delete import _active_entity_clause

    wanted = {str(name or "").strip() for name in (names or []) if str(name or "").strip()}
    if not wanted or int(project_id or 0) <= 0:
        return 0
    rows = (
        db.query(Entity)
        .filter(
            Entity.project_id == int(project_id),
            Entity.episode_id == int(episode_id),
            _active_entity_clause(),
        )
        .all()
    )
    scoped_ids = [
        int(row.id)
        for row in rows
        if _is_derived_environment_entity(row) and str(getattr(row, "name", "") or "").strip() in wanted
    ]
    if not scoped_ids:
        return 0
    return int(_soft_delete_entities(db, entity_ids=scoped_ids) or 0)


def blank_cleared_steps_in_scene_block(block: str, step_keys: List[str]) -> str:
    """Remove node text that this rerun will write again. Keep the scene markers."""
    keys = {str(key or "").strip() for key in (step_keys or []) if str(key or "").strip()}
    text = str(block or "")
    if not text or not keys:
        return text
    if "drama" in keys:
        match = re.search(
            r"(\[SCENE_START:[^\]]+\])([\s\S]*?)(\[SCENE_END:[^\]]+\])",
            text,
            flags=re.IGNORECASE,
        )
        if not match:
            return ""
        return f"{text[: match.start()]}{match.group(1)}\n{match.group(3)}{text[match.end() :]}".strip()
    if "framing" in keys or "layout" in keys:
        text = strip_prior_derived_environment_sections(text)
    if "staging" in keys:
        text = strip_prior_staging_draft(text)
    return text


def rewrite_script_clearing_scene_steps(script: str, scene_id: str, step_keys: List[str]) -> str:
    """Drop this scene's rerun node text from a combined script. Other scenes stay."""
    text = str(script or "").strip()
    sid = str(scene_id or "").strip()
    keys = [str(key or "").strip() for key in (step_keys or []) if str(key or "").strip()]
    if not text or not sid or not keys:
        return text
    try:
        tasks = build_scene_subskill_task_payloads(text)
    except Exception:
        return text
    if not tasks:
        return text
    id_map = {
        str(task.get("scene_id") or "").strip(): task
        for task in tasks
        if str(task.get("scene_id") or "").strip()
    }
    from app.services.script_analysis_flow.analyze_scene_stages import same_scene_result_keys

    matched = same_scene_result_keys(id_map, sid)
    if not matched:
        matched = [
            key for key in id_map
            if _task_matches_target_scene({"scene_id": key}, [sid])
        ]
    if not matched:
        return text
    updates = [
        {
            "scene_id": key,
            "failed": False,
            "scene_block": blank_cleared_steps_in_scene_block(
                str(id_map[key].get("scene_block") or ""),
                keys,
            ),
        }
        for key in matched
    ]
    return merge_scene_blocks_into_script(text, updates)


def _persist_cleared_scene_script_caches(
    db: Session,
    *,
    episode_id: int,
    scene_id: str,
    step_keys: List[str],
) -> List[str]:
    """Blank this scene's rerun text in the combined script caches before the model runs."""
    from app.services.script_analysis_flow.analyze_scene_stages import (
        _dump_stage_outputs_obj,
        _ensure_stage_outputs,
        _get_stage_output_patch_lock,
        _load_stage_outputs_obj,
    )
    from app.services.soft_delete import _active_episode_clause

    eid = int(episode_id or 0)
    if eid <= 0:
        return []
    notes: List[str] = []
    lock = _get_stage_output_patch_lock(eid)
    with lock:
        episode = (
            db.query(Episode)
            .filter(Episode.id == eid, _active_episode_clause())
            .populate_existing()
            .first()
        )
        if episode is None:
            return []
        obj = _load_stage_outputs_obj(episode)
        outputs = _ensure_stage_outputs(obj, "stage1")
        changed = False
        for key in ("scene_subskills", "adapted_script"):
            slot = outputs.get(key) if isinstance(outputs.get(key), dict) else {}
            content = str(slot.get("content") or "")
            if not content.strip():
                continue
            rewritten = rewrite_script_clearing_scene_steps(content, scene_id, step_keys)
            if rewritten == content.strip():
                continue
            outputs[key] = {
                **slot,
                "key": key,
                "kind": slot.get("kind") or "markdown",
                "title": slot.get("title") or key,
                "content": rewritten,
            }
            changed = True
            notes.append(key)
        adaptation = str(getattr(episode, "ai_scene_analysis_adaptation", "") or "")
        if adaptation.strip():
            rewritten_adapt = rewrite_script_clearing_scene_steps(adaptation, scene_id, step_keys)
            if rewritten_adapt != adaptation.strip():
                episode.ai_scene_analysis_adaptation = rewritten_adapt
                changed = True
                notes.append("adaptation")
        if changed:
            _dump_stage_outputs_obj(episode, obj)
            db.commit()
    return notes


def _blank_alias_pipeline_node_caches(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    step_keys: List[str],
) -> None:
    """The canonical node is reset separately. Alias scene ids keep the old block unless cleared too."""
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return
    from sqlalchemy.orm.attributes import flag_modified

    from app.services.script_analysis_flow.analyze_scene_stages import same_scene_result_keys

    rows = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.project_id == int(project_id),
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name.in_(("scene_subskill_scene", "storyboard_generation")),
        )
        .all()
    )
    grouped: Dict[str, List[Any]] = {}
    for row in rows:
        sid = str(getattr(row, "scene_id", "") or "").strip()
        if sid:
            grouped.setdefault(sid, []).append(row)
    wanted = str(scene_id or "").strip()
    for key in same_scene_result_keys(grouped, wanted):
        if key.lower() == wanted.lower():
            continue
        for row in grouped.get(key) or []:
            meta = dict(getattr(row, "runtime_meta", None) or {})
            meta["scene_block"] = ""
            meta["called_subskills"] = []
            meta["rerun_cleared"] = True
            meta["cleared_steps"] = list(step_keys or [])
            row.runtime_meta = meta
            flag_modified(row, "runtime_meta")
            node_name = str(getattr(row, "node_name", "") or "")
            row.status = "running" if node_name == "scene_subskill_scene" else "queued"


def prepare_explicit_scene_subskill_rerun(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    start_group: str,
) -> Dict[str, Any]:
    """Clear drafts, mark workspace rows deleted, and reset runtime before an explicit rerun."""
    plan = scene_subskill_rerun_cleanup_plan(start_group)
    sid = str(scene_id or "").strip()
    persist_steps = lookup_persisted_scene_subskill_steps(
        load_scene_subskill_results_map(db, episode_id),
        sid,
    )
    framing_text = str((persist_steps or {}).get("framing") or "")
    derived_names = _derived_env_names_from_framing_text(framing_text) if plan["clear_derived_env"] else []

    cleared = clear_scene_subskill_step_results(
        db=db,
        episode_id=episode_id,
        scene_id=sid,
        step_keys=plan["steps"],
    )
    _persist_cleared_scene_script_caches(
        db,
        episode_id=episode_id,
        scene_id=sid,
        step_keys=plan["steps"],
    )
    sanitized_outputs = _sanitize_upstream_subskill_persist(
        db,
        episode_id=episode_id,
        scene_id=sid,
        persist_steps=persist_steps,
        cleared_keys=plan["steps"],
    )
    workspace = _soft_delete_workspace_for_scene_rerun(db, episode_id=episode_id, scene_id=sid)
    derived_deleted = (
        _soft_delete_derived_env_named(
            db,
            project_id=project_id,
            episode_id=episode_id,
            names=derived_names,
        )
        if plan["clear_derived_env"]
        else 0
    )
    removed_outputs = [
        _SUBSKILL_OUTPUT_BUSINESS[key]
        for key in (cleared.get("removed") or [])
        if key in _SUBSKILL_OUTPUT_BUSINESS
    ]
    account = format_scene_rerun_account(
        scene_id=sid,
        plan=plan,
        persist_steps=persist_steps,
        removed_outputs=removed_outputs,
        sanitized_outputs=sanitized_outputs,
        workspace=workspace,
        derived_deleted=derived_deleted,
    )

    upsert_pipeline_node_status(
        db,
        project_id=int(project_id or 0),
        episode_id=int(episode_id),
        script_id=f"episode:{int(episode_id)}",
        node_name="scene_subskill_scene",
        scene_id=sid,
        status="running",
        progress_percent=5.0,
        error_code=None,
        error_message=None,
        runtime_meta={
            "business_event": "started",
            "current_step": plan["start_group"],
            "called_subskills": [],
            "scene_block": "",
            "rerun_cleared": True,
            "cleared_steps": list(plan["steps"]),
            "rerun_account": account,
        },
    )
    upsert_pipeline_node_status(
        db,
        project_id=int(project_id or 0),
        episode_id=int(episode_id),
        script_id=f"episode:{int(episode_id)}",
        node_name="storyboard_generation",
        scene_id=sid,
        status="queued",
        progress_percent=0.0,
        error_code=None,
        error_message=None,
        runtime_meta={"business_event": "queued", "rerun_cleared": True, "cleared_steps": ["storyboard"]},
    )
    _blank_alias_pipeline_node_caches(
        db,
        project_id=int(project_id or 0),
        episode_id=int(episode_id),
        scene_id=sid,
        step_keys=plan["steps"],
    )

    for line in account:
        logger.warning("[重跑清理] %s", line)
    return {
        "scene_id": sid,
        "plan": plan,
        "removed_outputs": removed_outputs,
        "sanitized_outputs": sanitized_outputs,
        "workspace": workspace,
        "derived_deleted": derived_deleted,
        "account": account,
    }


def format_scene_rerun_account(
    *,
    scene_id: str,
    plan: Dict[str, Any],
    persist_steps: Optional[Dict[str, str]] = None,
    removed_outputs: Optional[List[str]] = None,
    sanitized_outputs: Optional[List[str]] = None,
    workspace: Optional[Dict[str, Any]] = None,
    derived_deleted: int = 0,
) -> List[str]:
    """Business-language inventory of every store this scene rerun touches."""
    sid = str(scene_id or "").strip() or "-"
    start_label = str((plan or {}).get("start_label") or "逐场优化")
    steps = [str(key or "").strip() for key in ((plan or {}).get("steps") or []) if str(key or "").strip()]
    persist = persist_steps if isinstance(persist_steps, dict) else {}
    cleared = list(removed_outputs or []) or [
        _SUBSKILL_OUTPUT_BUSINESS[key] for key in steps if key in _SUBSKILL_OUTPUT_BUSINESS
    ]
    kept: List[str] = []
    missing: List[str] = []
    for key, label in _SUBSKILL_OUTPUT_BUSINESS.items():
        if key in steps:
            continue
        if str(persist.get(key) or "").strip():
            kept.append(label)
        else:
            missing.append(label)
    shot_n = int((workspace or {}).get("shots") or 0)
    derived_n = int(derived_deleted or 0)
    lines = [f"场次 {sid} 从「{start_label}」起重跑，该场信息如下："]
    lines.append(
        f"过程产出：清空 { '、'.join(cleared) if cleared else '该场起点及后续稿件（原无成稿）' }。"
    )
    if kept:
        lines.append(f"过程产出：保留 { '、'.join(kept) }；若掺上轮现场编排会先剔除拍内图再写回。")
    if missing:
        lines.append(f"过程产出：上游无成稿 { '、'.join(missing) }。")
    if sanitized_outputs:
        lines.append(f"上游稿已剔除上轮拍内图：{'、'.join(sanitized_outputs)}。")
    lines.append("整场合成稿：本场将重跑的节点已从合成稿和改编稿清掉，本轮结束后写入新稿，其他场不动。")
    if shot_n > 0:
        lines.append(f"数据库：该场分镜 {shot_n} 条已标删；工作区场景行保留，该场建置正文和分镜成稿已清空。")
    else:
        lines.append("数据库：该场暂无分镜可标删；工作区场景行保留，该场建置正文和分镜成稿已清空。")
    if (plan or {}).get("clear_derived_env"):
        if derived_n > 0:
            lines.append(f"数据库：该场由现场编排生成的衍生环境 {derived_n} 条已标删。")
        else:
            lines.append("数据库：该场暂无由现场编排生成的衍生环境可标删。")
    else:
        lines.append("数据库：衍生环境资产不改（本次不重跑现场编排）。")
    lines.append("运行状态：该场逐场优化节点已重置为运行中；该场分镜节点已重置为排队。")
    lines.append("不改：全局统筹、环境规划、其他场过程产出、已入库的角色/道具/环境设计。")
    return lines


def _sanitize_upstream_subskill_persist(
    db: Session,
    *,
    episode_id: int,
    scene_id: str,
    persist_steps: Optional[Dict[str, str]],
    cleared_keys: List[str],
) -> List[str]:
    """If kept drama/combat drafts mixed in last 现场编排, strip those beat maps in place."""
    cleared = {str(key or "").strip() for key in (cleared_keys or [])}
    notes: List[str] = []
    for key, label in (("drama", "文戏稿"), ("combat", "武戏稿")):
        if key in cleared:
            continue
        text = str((persist_steps or {}).get(key) or "").strip()
        if not text:
            continue
        cleaned = strip_prior_derived_environment_sections(text)
        if cleaned == text:
            continue
        if not _saved_subskill_slot_body(key, cleaned):
            clear_scene_subskill_step_results(
                db=db,
                episode_id=episode_id,
                scene_id=scene_id,
                step_keys=[key],
            )
            notes.append(f"{label}（已清空，正文无法恢复）")
            continue
        persist_scene_subskill_named_step(
            db=db,
            episode_id=episode_id,
            scene_id=scene_id,
            step_name=key,
            result_text=cleaned,
        )
        notes.append(label)
    return notes


def seed_scene_block_for_start(
    *,
    start_group: str,
    raw_scene_block: str,
    persist_steps: Optional[Dict[str, str]] = None,
) -> str:
    """Pick the correct upstream body for an explicit scene rerun.

    Aggregate ``scene_subskills`` is the last staging draft. Seeding framing or
    staging from that text makes 现场编排 / 建置 keep the previous run.
    """
    steps = persist_steps if isinstance(persist_steps, dict) else {}
    raw = str(raw_scene_block or "").strip()
    group = str(start_group or "").strip() or "drama"

    def _usable(key: str) -> str:
        text = str(steps.get(key) or "").strip()
        return text if _saved_subskill_slot_body(key, text) else ""

    if group == "storyboard":
        return _usable("staging") or raw
    if group == "staging":
        return _usable("framing") or raw
    if group == "framing":
        body = _usable("layout") or _usable("combat") or _usable("drama") or raw
        return strip_environment_planning_sections(body)
    if group == "layout":
        body = _usable("combat") or _usable("drama") or raw
        return strip_environment_planning_sections(body)
    if group == "combat":
        body = _usable("drama") or raw
        return strip_environment_planning_sections(body)
    return strip_environment_planning_sections(raw)


def staging_import_body_ready(text: str) -> bool:
    """True only when the block can be imported and turned into a storyboard.

    A success row or a long scene-split body is not enough. Continue used to
    treat any 40-character success block as done, so the other scenes never
    started while the parent node completed in a couple of seconds.
    """
    body = str(text or "")
    if len(body.strip()) <= 100:
        return False
    return bool(
        re.search(r"【\s*建置\s*】", body)
        and re.search(r"【\s*入戏\s*】", body)
    )


def _step_return_tag_present(step_key: str, body: str) -> bool:
    markers = _PERSISTED_STEP_MARKERS.get(str(step_key or "").strip()) or ()
    return any(marker in body for marker in markers)


def _persisted_drama_body(body: str) -> bool:
    """Drama 落库去掉结束标签后，仍须留下文戏自己的场核，不能是分场原文。"""
    if (
        "【角色道具世界分布图】" in body
        or "【角色道具宫格分布图】" in body
        or "【建置】" in body
        or "【入戏】" in body
    ):
        return False
    return any(hint in body for hint in _DRAMA_OUTPUT_HINTS if hint != "[DRAMA_STANDARDIZATION_OUTPUT_END]")


def _persisted_combat_body(body: str) -> bool:
    """Combat 落库是去掉结束标签后的场正文。后环的编排/建置不能倒算成武戏。"""
    if staging_import_body_ready(body) or _framing_has_plan_and_extract(body):
        return False
    return bool(
        re.search(r"\[SCENE_START", body, re.IGNORECASE)
        or re.search(r"\[BEAT_STREAM_START", body, re.IGNORECASE)
    )


def _layout_body_ready(body: str) -> bool:
    """Physical layout is the world map, without a derived-environment extract."""
    text = str(body or "")
    if "[DERIVED_ENV" in text or "【本场衍生环境名】" in text:
        return False
    return "【全场调度】" in text and (
        "【角色道具世界分布图】" in text or "【角色道具宫格分布图】" in text
    )


def persisted_subskill_step_usable(step_key: str, text: str) -> bool:
    """完成 = 该节点返回标签仍在，或落库正文就是该节点写出的那一版。"""
    body = str(text or "").strip()
    if len(body) <= 100:
        return False
    key = str(step_key or "").strip()
    if _step_return_tag_present(key, body):
        return True
    if key == "drama":
        return _persisted_drama_body(body)
    if key == "combat":
        return _persisted_combat_body(body)
    if key == "layout":
        return _layout_body_ready(body)
    if key == "framing":
        return _framing_has_plan_and_extract(body)
    if key == "staging":
        return staging_import_body_ready(body)
    return False


def _saved_subskill_slot_body(step_key: str, text: str) -> bool:
    """续跑选上游稿时，该步槽位里的场正文仍可用，即使结束标签已被去掉。"""
    if persisted_subskill_step_usable(step_key, text):
        return True
    body = str(text or "").strip()
    if len(body) <= 100:
        return False
    return bool(
        re.search(r"\[SCENE_START", body, re.IGNORECASE)
        or re.search(r"\[BEAT_STREAM_START", body, re.IGNORECASE)
    )


_DRAMA_OUTPUT_HINTS = (
    "[DRAMA_STANDARDIZATION_OUTPUT_END]",
    "[SPECIAL_SCENE_ANALYSIS",
    "【场景综合】",
    "节拍=",
)


def _looks_like_completed_drama(text: str) -> bool:
    body = str(text or "")
    if not persisted_subskill_step_usable("drama", body):
        return False
    if (
        "【角色道具世界分布图】" in body
        or "【角色道具宫格分布图】" in body
        or "【建置】" in body
        or "【入戏】" in body
    ):
        return False
    return any(hint in body for hint in _DRAMA_OUTPUT_HINTS)


def extract_scene_block_from_script(script_text: str, scene_id: str) -> str:
    sid = str(scene_id or "").strip()
    source = str(script_text or "").strip()
    if not sid or not source:
        return ""
    try:
        units = parse_scene_units_from_markers(source)
    except SceneMarkerParseError:
        return ""
    matches = [unit for unit in units if str(unit.scene_id).lower() == sid.lower()]
    if len(matches) != 1:
        return ""
    unit = matches[0]
    return "\n".join(
        part
        for part in (
            str(getattr(unit, "special_analysis_text", "") or "").strip(),
            unit.marker_start_token,
            unit.scene_text,
            unit.marker_end_token,
        )
        if str(part or "").strip()
    )


def hydrate_persisted_subskill_steps(
    scene_id: str,
    steps: Optional[Dict[str, str]] = None,
    *scripts: str,
) -> Dict[str, str]:
    """Fill missing drama/framing from the last saved scene script when step slots were wiped."""
    hydrated = {
        str(key): str(value or "")
        for key, value in (steps or {}).items()
        if str(key or "").strip()
    }
    if _looks_like_completed_drama(hydrated.get("drama")):
        return hydrated
    for script in scripts:
        block = extract_scene_block_from_script(script, scene_id)
        if not block:
            continue
        if persisted_subskill_step_usable("framing", block) and not persisted_subskill_step_usable(
            "framing", hydrated.get("framing")
        ):
            hydrated["framing"] = block
        if _looks_like_completed_drama(block):
            hydrated["drama"] = strip_prior_derived_environment_sections(block)
            break
    return hydrated


def load_scene_markers_with_persisted_shots(db: Session, episode_id: int) -> set[str]:
    """Scene markers whose workspace row already has shot rows. That is 分镜落库."""
    from app.models.all_models import Scene, Shot
    from app.services.soft_delete import _active_scene_clause, _active_shot_clause

    eid = int(episode_id or 0)
    if eid <= 0:
        return set()
    scenes = (
        db.query(Scene)
        .filter(Scene.episode_id == eid, _active_scene_clause())
        .all()
    )
    id_to_markers: Dict[int, List[str]] = {}
    for scene in scenes:
        sid = int(getattr(scene, "id", 0) or 0)
        if sid <= 0:
            continue
        markers: List[str] = []
        for raw in (
            getattr(scene, "scene_no", ""),
            getattr(scene, "scene_id", ""),
            getattr(scene, "scene_code", ""),
        ):
            text = str(raw or "").strip()
            if not text:
                continue
            markers.append(text)
            markers.append(text.lower())
        id_to_markers[sid] = markers
    if not id_to_markers:
        return set()
    hit_ids = {
        int(row[0])
        for row in (
            db.query(Shot.scene_id)
            .filter(Shot.scene_id.in_(list(id_to_markers)), _active_shot_clause())
            .distinct()
            .all()
        )
        if row and row[0]
    }
    ready: set[str] = set()
    for sid in hit_ids:
        ready.update(id_to_markers.get(sid) or [])
    return ready


def resolve_scene_subskill_resume(
    *,
    scene_id: str,
    steps: Optional[Dict[str, str]] = None,
    pipeline_status: str = "",
    pipeline_scene_block: str = "",
    failed_step: str = "",
    call_vfx: bool = False,
    call_xian: bool = False,
    storyboard_ready: bool = False,
) -> SceneSubskillResume:
    """Pick the first unfinished step for one scene. Completed LLM steps are reused."""
    sid = str(scene_id or "").strip()
    scene_steps = dict(steps) if isinstance(steps, dict) else {}
    status = str(pipeline_status or "").strip().lower()
    node_block = str(pipeline_scene_block or "").strip()
    # A thrown error saves the draft that failed. That draft must not count as
    # finished, or the next run skips the node and the row can never be rerun.
    if status in {"failed", "blocked"}:
        node_block = ""
        failed_group = failed_resume_group(failed_step)
        if failed_group == "drama":
            scene_steps["drama"] = ""
            scene_steps["combat"] = ""
            scene_steps["layout"] = ""
            scene_steps["framing"] = ""
            scene_steps["staging"] = ""
        elif failed_group == "combat":
            scene_steps["combat"] = ""
            scene_steps["layout"] = ""
            scene_steps["framing"] = ""
            scene_steps["staging"] = ""
        elif failed_group == "layout":
            scene_steps["layout"] = ""
            scene_steps["framing"] = ""
            scene_steps["staging"] = ""
        elif failed_group == "framing":
            scene_steps["framing"] = ""
            scene_steps["staging"] = ""
        elif failed_group == "staging":
            scene_steps["staging"] = ""
    drama = str(scene_steps.get("drama") or "").strip()
    combat = str(scene_steps.get("combat") or "").strip()
    framing = str(scene_steps.get("framing") or "").strip()
    layout = str(scene_steps.get("layout") or "").strip()
    staging = str(scene_steps.get("staging") or "").strip()
    # Scene-split input often has no SPECIAL_SCENE_ANALYSIS yet. After drama,
    # read the persisted block so combat is not skipped on continue/resume.
    # Staging ready is not the end of the scene. 分镜 is the same kind of step:
    # done only when this scene's shots are already in the workspace.
    ready_block = staging if staging_import_body_ready(staging) else ""
    if not ready_block and staging_import_body_ready(node_block):
        ready_block = node_block
    if ready_block and storyboard_ready:
        return SceneSubskillResume(
            start_group="done",
            current_block=ready_block,
            called=("drama", "world_layout", "derived_framing", "staging", "storyboard"),
            skipped_reason="storyboard_persisted",
        )
    if ready_block:
        return SceneSubskillResume(
            start_group="storyboard",
            current_block=ready_block,
            called=("drama", "world_layout", "derived_framing", "staging"),
            skipped_reason="resume_storyboard",
        )

    framing_ready = persisted_subskill_step_usable("framing", framing)
    if framing_ready:
        try:
            framing = assert_derived_framing_ready_for_staging(framing, sid)
        except Exception:
            framing_ready = False
    if framing_ready:
        return SceneSubskillResume(
            start_group="staging",
            current_block=framing,
            called=("drama", "world_layout", "derived_framing"),
            skipped_reason="resume_staging",
        )

    needs_combat = _combat_route_needed(
        sid,
        drama,
        combat,
        node_block,
        call_vfx=call_vfx,
        call_xian=call_xian,
    )
    combat_ready = persisted_subskill_step_usable("combat", combat)
    drama_ready = persisted_subskill_step_usable("drama", drama)
    layout_ready = persisted_subskill_step_usable("layout", layout)
    if drama_ready and (combat_ready or not needs_combat):
        called = ["drama"]
        if combat_ready:
            called.append("combat")
        if layout_ready:
            called.append("world_layout")
            return SceneSubskillResume(
                start_group="framing",
                current_block=layout,
                called=tuple(called),
                skipped_reason="resume_framing",
            )
        return SceneSubskillResume(
            start_group="layout",
            current_block=combat if combat_ready else drama,
            called=tuple(called),
            skipped_reason="resume_layout",
        )
    if drama_ready and needs_combat:
        return SceneSubskillResume(
            start_group="combat",
            current_block=drama,
            called=("drama",),
            skipped_reason="resume_combat",
        )
    return SceneSubskillResume(
        start_group="drama",
        current_block="",
        called=(),
        skipped_reason="start_drama",
    )


def _load_scene_pipeline_rows(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
) -> Dict[str, Dict[str, str]]:
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return {}
    rows = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.project_id == int(project_id),
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name == "scene_subskill_scene",
        )
        .all()
    )
    out: Dict[str, Dict[str, str]] = {}
    for row in rows:
        sid = str(getattr(row, "scene_id", "") or "").strip()
        if not sid:
            continue
        meta = getattr(row, "runtime_meta", None)
        if not isinstance(meta, dict):
            meta = {}
        out[sid] = {
            "status": str(getattr(row, "status", "") or "").strip().lower(),
            "scene_block": str(meta.get("scene_block") or ""),
            "current_step": str(meta.get("current_step") or "").strip(),
        }
        out[sid.lower()] = out[sid]
    return out


def _lookup_scene_pipeline_row(
    rows: Dict[str, Dict[str, str]],
    scene_id: str,
) -> Dict[str, str]:
    sid = str(scene_id or "").strip()
    if not sid:
        return {}
    return rows.get(sid) or rows.get(sid.lower()) or {}


def _task_matches_target_scene(task: Dict[str, Any], target_ids: List[str]) -> bool:
    sid = str(task.get("scene_id") or "").strip().lower()
    if not sid:
        return False
    for raw in target_ids or []:
        wanted = str(raw or "").strip().lower()
        if not wanted:
            continue
        if sid == wanted:
            return True
        if sid.endswith(f"_{wanted}") or wanted.endswith(f"_{sid}"):
            return True
        sid_tail = sid.split("_")[-1]
        wanted_tail = wanted.split("_")[-1]
        if sid_tail and sid_tail == wanted_tail and sid_tail.startswith("sc"):
            return True
    return False


def filter_subskill_tasks_by_target_ids(
    tasks: List[Dict[str, Any]],
    target_ids: List[str],
) -> List[Dict[str, Any]]:
    requested = [str(item or "").strip() for item in (target_ids or []) if str(item or "").strip()]
    if not requested:
        return list(tasks or [])
    matched = [task for task in (tasks or []) if _task_matches_target_scene(task, requested)]
    return matched


def merge_scene_blocks_into_script(
    base_script: str,
    updated_items: List[Dict[str, Any]],
) -> str:
    """Replace matching Scene blocks in an existing Stage-1 script; keep other scenes."""
    updates: Dict[str, Tuple[str, str]] = {}
    for item in updated_items or []:
        if item.get("failed"):
            continue
        sid = str(item.get("scene_id") or "").strip()
        block = str(item.get("scene_block") or "").strip()
        if sid and block:
            updates[sid.lower()] = (sid, block)
    if not updates:
        return str(base_script or "").strip()
    try:
        tasks = build_scene_subskill_task_payloads(base_script) if str(base_script or "").strip() else []
    except Exception:
        tasks = []
    if not tasks:
        parts = [SCENES_BLOCK_START_TOKEN]
        parts.extend(block for _sid, block in updates.values())
        parts.append(SCENES_BLOCK_END_TOKEN)
        return "\n".join(parts)
    comprehensive = str(tasks[0].get("comprehensive_info") or "").strip()
    project_tail = _extract_project_tail(base_script)
    used: set[str] = set()
    parts = [SCENES_BLOCK_START_TOKEN]
    if comprehensive:
        parts.append(comprehensive)
    for task in tasks:
        sid = str(task.get("scene_id") or "").strip()
        key = sid.lower()
        if key in updates:
            parts.append(updates[key][1])
            used.add(key)
        else:
            parts.append(str(task.get("scene_block") or "").strip())
    for key, (_sid, block) in updates.items():
        if key not in used:
            parts.append(block)
    parts.append(SCENES_BLOCK_END_TOKEN)
    if project_tail:
        parts.append(project_tail)
    return "\n".join(part for part in parts if part)


_GRID_MAP_HEADING = "【角色道具世界分布图】"
_GRID_MAP_HEADING_ALIASES = (
    "【角色道具世界分布图】",
    "【角色道具宫格分布图】",
)
_GRID_MAP_REQUIRED_FIELDS = ("当前环境=", "景别=")
_FRAMING_LOCK_HEADING = "【取景锁定】"
_FRAMING_LOCK_REQUIRED_FIELDS = ("当前环境=", "景别=", "构图=", "镜头角度=")
_FRAMING_EVIDENCE_FIELD = "选择证据="


def _iter_beat_bodies(source: str) -> List[Tuple[str, str]]:
    text = str(source or "")
    starts = list(_BEAT_START_RE.finditer(text))
    bodies: List[Tuple[str, str]] = []
    for idx, start_match in enumerate(starts):
        beat_id = str(start_match.group(1) or idx + 1).strip() or str(idx + 1)
        next_start = starts[idx + 1].start() if idx + 1 < len(starts) else len(text)
        end_match = _BEAT_END_RE.search(text, start_match.end())
        if end_match and end_match.start() <= next_start:
            body = text[start_match.end() : end_match.start()]
        else:
            body = text[start_match.end() : next_start]
        bodies.append((beat_id, body))
    return bodies


def _beat_has_framing_lock(body: str) -> bool:
    text = str(body or "")
    compact = text.replace(" ", "").replace("＝", "=")
    if any(heading in text for heading in _GRID_MAP_HEADING_ALIASES):
        return all(field in compact for field in _GRID_MAP_REQUIRED_FIELDS)
    if _FRAMING_LOCK_HEADING not in text:
        return False
    return all(field in compact for field in _FRAMING_LOCK_REQUIRED_FIELDS) and (
        _FRAMING_EVIDENCE_FIELD in compact
    )


def _normalize_beat_id(raw: str) -> str:
    text = str(raw or "").strip()
    text = re.sub(r"^[Bb](?=\d)", "", text)
    text = text.lstrip("0")
    return text or "0"


def _framing_lock_bodies_by_id(source: str) -> Dict[str, Tuple[str, str]]:
    """Last copy of each beat wins so echoed drama beats do not shadow locks."""
    found: Dict[str, Tuple[str, str]] = {}
    for beat_id, body in _iter_beat_bodies(source):
        found[_normalize_beat_id(beat_id)] = (beat_id, body)
    return found


_FRAMING_PLAN_HEADINGS = (
    "【角色道具世界分布图】",
    "【角色道具宫格分布图】",
    "【主体定位方案】",
    "【宫格草稿】",
    "【Beat主体定位】",
)


def _last_beat_stream_block(text: str) -> str:
    starts = list(_BEAT_STREAM_START_RE.finditer(text))
    if not starts:
        return ""
    start = starts[-1]
    end_match = _BEAT_STREAM_END_RE.search(text, start.end())
    end = end_match.end() if end_match else len(text)
    return text[start.start() : end].strip()


def _locked_beat_stream_from_text(text: str) -> str:
    stream = _last_beat_stream_block(text)
    if stream and (
        any(heading in stream for heading in _GRID_MAP_HEADING_ALIASES)
        or _FRAMING_LOCK_HEADING in stream
    ):
        return stream
    chunks = [
        f"[BEAT_START:{beat_id}]\n{body.strip()}\n[BEAT_END:{beat_id}]"
        for beat_id, body in _iter_beat_bodies(text)
        if _beat_has_framing_lock(body)
    ]
    if not chunks:
        return ""
    return "[BEAT_STREAM_START]\n" + "\n".join(chunks) + "\n[BEAT_STREAM_END]"


def _framing_plan_block(text: str) -> str:
    source = str(text or "")
    starts = [source.find(heading) for heading in _FRAMING_PLAN_HEADINGS if heading in source]
    if not starts:
        return ""
    rest = source[min(starts) :]
    end_at = len(rest)
    for pattern in (
        _BEAT_STREAM_START_RE,
        re.compile(r"`?\[SCENE_END", re.IGNORECASE),
        re.compile(r"`?\[SCENES_BLOCK_END", re.IGNORECASE),
    ):
        match = pattern.search(rest)
        if match:
            end_at = min(end_at, match.start())
    return rest[:end_at].strip()


def _trailing_text_after_scene_end(raw_text: str, scene_id: str = "") -> str:
    """Only the suffix after this scene's last SCENE_END; ignore echoed prefix extract."""
    raw = str(raw_text or "")
    sid = str(scene_id or "").strip()
    pattern = (
        re.compile(rf"`?\[SCENE_END:{re.escape(sid)}\]`?", re.IGNORECASE)
        if sid
        else re.compile(r"`?\[SCENE_END(?::[^\]]+)?\]`?", re.IGNORECASE)
    )
    last = None
    for match in pattern.finditer(raw):
        last = match
    if last is None:
        return ""
    return raw[last.end() :]


def _splice_trailing_framing_payload(raw_text: str, scene_text: str, scene_id: str = "") -> str:
    """Keep plan/extract/locks the model wrote after SCENE_END or SCENES_BLOCK_END."""
    raw = str(raw_text or "")
    scene = str(scene_text or "").strip()
    if not raw.strip():
        return scene
    extras: List[str] = []
    trailing = _trailing_text_after_scene_end(raw, scene_id)
    if not any(heading in scene for heading in _FRAMING_PLAN_HEADINGS):
        plan = _framing_plan_block(trailing)
        if plan:
            extras.append(plan)
    if not (
        _DERIVED_ENV_EXTRACT_ANY.search(scene)
        or DERIVED_ENV_TAG_PATTERN.search(scene)
    ):
        extract = _DERIVED_ENV_EXTRACT_ANY.search(trailing)
        if extract:
            extras.append(str(extract.group(0) or "").strip())
    scene_has_lock = any(_beat_has_framing_lock(body) for _, body in _iter_beat_bodies(scene))
    if not scene_has_lock and (
        any(heading in trailing for heading in _GRID_MAP_HEADING_ALIASES)
        or _FRAMING_LOCK_HEADING in trailing
    ):
        locked_stream = _locked_beat_stream_from_text(trailing)
        if locked_stream and locked_stream not in scene:
            extras.append(locked_stream)
    if not extras:
        return scene
    logger.info(
        "[scene_subskill_pipeline] spliced framing payload written outside SCENE_END chunks=%s",
        len(extras),
    )
    return "\n\n".join(part for part in (scene, *extras) if part)


def _framing_has_plan_and_extract(source: str) -> bool:
    text = str(source or "")
    has_plan = bool(
        _BEAT_PLACEMENT_PATTERN.search(text)
        or _FRAMING_LOCK_HEADING in text
        or _BEAT_FRAMING_PLAN_PATTERN.search(text)
        or "【角色道具世界分布图】" in text
        or "【角色道具宫格分布图】" in text
        or "【主体定位方案】" in text
        or "【宫格草稿】" in text
    )
    has_extract = bool(
        DERIVED_ENV_EXTRACT_BLOCK_PATTERN.search(text)
        or DERIVED_ENV_TAG_PATTERN.search(text)
        or "[DERIVED_ENV]" in text
    )
    return has_plan and has_extract


def assert_world_layout_ready(text: str, scene_id: str = "") -> str:
    """Physical layout must carry the world schedule and at least one placement map."""
    source = str(text or "").strip()
    sid = str(scene_id or "").strip()
    has_map = "【角色道具世界分布图】" in source or "【角色道具宫格分布图】" in source
    if not source or "【全场调度】" not in source or not has_map:
        raise HTTPException(status_code=422, detail=f"FRAMING_BLOCKED_LAYOUT_EMPTY:{sid}")
    return source


def assert_derived_framing_ready_for_staging(text: str, scene_id: str = "") -> str:
    """Keep the framing draft. Only an empty body blocks the next step."""
    source = collapse_duplicate_derived_environment_sections(str(text or "")).strip()
    sid = str(scene_id or "").strip()
    if not source:
        raise HTTPException(status_code=422, detail=f"STAGING_BLOCKED_FRAMING_EMPTY:{sid}")
    return source


_CHAR_REF_RE = re.compile(r"CHAR:\[@[^\]]+\]")
_SUBJECT_REF_RE = re.compile(r"(?:CHAR:\[@[^\]]+\])|(?:PROP:\[[^\]]+\])")
_INVISIBLE_CHAR_RE = re.compile(
    r"本拍主体=((?:CHAR:\[@[^\]]+\])|(?:PROP:\[[^\]]+\]))[^\n]*可见=暂不可见"
)
_VISIBLE_SUBJECT_RE = re.compile(
    r"本拍主体=((?:CHAR:\[@[^\]]+\])|(?:PROP:\[[^\]]+\]))[^\n]*可见=画内"
)
_SILENCE_SPLIT_RE = re.compile(r"[|｜]\s*闭嘴\s*[|｜]")
_BEAT_SPAN_RE = re.compile(r"\[BEAT_START:\d+\].*?\[BEAT_END:\d+\]", re.DOTALL)
_FACE_TOKEN_RE = re.compile(
    r"(面朝着|面向着|面向|朝着|眼睛看着|看着)\s*((?:CHAR:\[@[^\]]+\])|(?:PROP:\[[^\]]+\]))"
)
_GAZE_AT_RE = re.compile(r"眼神在([^，。；\n]{1,24})上")
_HOLD_RE = re.compile(r"(?:拿着|拈着|举着|握着|捧着)([^，。；\n]{0,16})")
_BRACED_RE = re.compile(r"(\{[^}]*\})")


def _silence_side_without_invisible(side: str, invisible: set[str]) -> str:
    """Drop 暂不可见 listeners from one 闭嘴 side. Empty side becomes 无."""
    kept: List[str] = []
    for part in re.split(r"[，,]", side):
        tokens = _CHAR_REF_RE.findall(part)
        if tokens and all(token in invisible for token in tokens):
            continue
        if tokens:
            piece = _CHAR_REF_RE.sub(lambda match: "" if match.group(0) in invisible else match.group(0), part)
            piece = piece.strip(" ：:\t")
            if piece and piece != "画内全员":
                kept.append(piece)
            continue
        text = part.strip()
        if text:
            kept.append(text)
    result = "，".join(kept).strip(" ，,")
    if result in {"", "无", "其他人", "无其他画内角色"}:
        return "其他人均闭嘴"
    return result


def _map_outside_braces(text: str, rewrite) -> str:
    parts = _BRACED_RE.split(text)
    return "".join(part if part.startswith("{") and part.endswith("}") else rewrite(part) for part in parts)


def _rewrite_invisible_facing(text: str, invisible: set[str]) -> str:
    def repl(match: re.Match) -> str:
        if match.group(2) not in invisible:
            return match.group(0)
        if match.group(1) in ("眼睛看着", "看着"):
            return "看向镜头"
        return "面对镜头"

    rewritten = _map_outside_braces(text, lambda part: _FACE_TOKEN_RE.sub(repl, part))
    rewritten = rewritten.replace("面对镜头，身体正面朝着镜头", "面对镜头")
    rewritten = rewritten.replace("身体正面朝着镜头，面对镜头", "面对镜头")
    return rewritten


def _rewrite_offscreen_gaze(text: str, visible: set[str]) -> str:
    holds = " ".join(_HOLD_RE.findall(text))

    def repl(match: re.Match) -> str:
        target = match.group(1).strip()
        if any(token in target for token in visible):
            return match.group(0)
        if target and target in holds:
            return match.group(0)
        return "眼神看向镜头"

    return _map_outside_braces(text, lambda part: _GAZE_AT_RE.sub(repl, part))


def _rewrite_beat_silence(beat: str) -> str:
    note_at = beat.find("────【场记分析】────")
    prose = beat if note_at < 0 else beat[:note_at]
    tail = "" if note_at < 0 else beat[note_at:]
    ledger = tail or beat
    invisible = set(_INVISIBLE_CHAR_RE.findall(ledger))
    visible = set(_VISIBLE_SUBJECT_RE.findall(ledger))
    visible |= set(_SUBJECT_REF_RE.findall(prose)) - invisible
    if not invisible:
        return beat
    prose = _rewrite_offscreen_gaze(prose, visible)
    lines: List[str] = []
    for line in prose.splitlines(keepends=True):
        ending = line[len(line.rstrip("\r\n")) :]
        body = line[: len(line) - len(ending)]
        pieces = _SILENCE_SPLIT_RE.split(body, maxsplit=1)
        if len(pieces) == 2:
            separator = _SILENCE_SPLIT_RE.search(body)
            mark = separator.group(0) if separator else "| 闭嘴 |"
            head = _rewrite_invisible_facing(pieces[0], invisible).rstrip()
            body = head + " " + mark + " " + _silence_side_without_invisible(pieces[1], invisible)
        else:
            body = _rewrite_invisible_facing(body, invisible)
        lines.append(body + ending)
    return "".join(lines) + tail


def strip_invisible_silence_listeners(text: str) -> str:
    """Omit 闭嘴 names that the same beat's 场记 marks 可见=暂不可见."""
    body = str(text or "")
    if "[BEAT_START:" in body:
        return _BEAT_SPAN_RE.sub(lambda match: _rewrite_beat_silence(match.group(0)), body)
    return _rewrite_beat_silence(body)


def assert_staging_output_complete(text: str, scene_id: str = "") -> str:
    """Keep the staging draft. Only an empty body is incomplete."""
    body = str(text or "").strip()
    sid = str(scene_id or "").strip() or "-"
    if not body:
        raise HTTPException(status_code=422, detail=f"STAGING_OUTPUT_INCOMPLETE:{sid}")
    return body


def _coerce_ready_framing_block(extracted: str, candidate: str, scene_id: str) -> str:
    """Accept extracted scene, spliced trailing payload, or the raw LLM body."""
    sources = []
    extracted_text = str(extracted or "").strip()
    candidate_text = str(candidate or "").strip()
    if extracted_text:
        sources.append(extracted_text)
        if candidate_text:
            sources.append(_splice_trailing_framing_payload(candidate_text, extracted_text, scene_id))
    if candidate_text:
        sources.append(candidate_text)
        recovered = _try_extract_subskill_scene_block(candidate_text, scene_id, "")
        if recovered:
            sources.append(recovered)
    best = ""
    for source in sources:
        key = source.strip()
        if len(key) > len(best):
            best = key
    return best


def _text_from_stored_llm_response(raw: Any) -> str:
    text = str(raw or "")
    if not text.strip():
        return ""
    try:
        parsed = json.loads(text)
    except Exception:
        return text
    if isinstance(parsed, dict):
        for key in ("content", "result", "text", "response"):
            value = parsed.get(key)
            if isinstance(value, str) and value.strip():
                return value
        inner = parsed.get("data")
        if isinstance(inner, dict):
            for key in ("content", "result", "text"):
                value = inner.get(key)
                if isinstance(value, str) and value.strip():
                    return value
    if isinstance(parsed, str) and parsed.strip():
        return parsed
    return text


def _load_latest_subskill_llm_text(
    db: Session,
    *,
    project_id: int,
    scene_id: str,
    prompt_file: str,
    not_before: str = "",
) -> str:
    if int(project_id or 0) <= 0 or not str(scene_id or "").strip():
        return ""
    action_name = f"{_subskill_action_label(prompt_file)} · {scene_id}"
    try:
        query = (
            db.query(LLMCallLog)
            .filter(
                LLMCallLog.project_id == int(project_id),
                LLMCallLog.tag == "LLM_RESPONSE",
                LLMCallLog.action == action_name,
            )
        )
        started = str(not_before or "").strip()
        if started:
            query = query.filter(LLMCallLog.timestamp >= started)
        row = query.order_by(LLMCallLog.id.desc()).first()
    except Exception:
        _rollback_after_db_error(db, "load subskill llm log")
        return ""
    if row is None:
        return ""
    return _text_from_stored_llm_response(getattr(row, "response_json", ""))


def _accepted_subskill_output(
    text: str,
    prompt_file: str,
    scene_id: str,
    fallback_special: str = "",
    previous_block: str = "",
) -> str:
    """Return a usable scene block when this attempt's LLM log already succeeded."""
    from app.services.script_analysis_flow_runner import scoped_node_body_usable

    cleaned = strip_injection_section(
        strip_project_visual_backfill_sections(str(text or "")),
        "项目视觉回填",
    ).strip()
    stripped = _strip_subskill_completion_marker(cleaned, prompt_file) if cleaned else ""
    if not cleaned or not _subskill_marker_present(cleaned, prompt_file):
        return ""
    if not scoped_node_body_usable(stripped):
        return ""
    extracted = _try_extract_subskill_scene_block(
        stripped,
        scene_id,
        fallback_special,
        previous_block=previous_block,
    )
    if prompt_file == FRAMING_PROMPT:
        return _coerce_ready_framing_block(extracted, stripped, scene_id)
    return extracted if extracted else ""


def should_recover_framing_from_llm_log(plan: SceneSubskillResume, persist_drama: str) -> bool:
    """Reuse a prior framing LLM only when this-run drama is already persisted.

    Recovering on ``start_group=drama`` skipped 文戏增强 after 重新分析, because
    leftover project logs for the same ``EP01_SCxx`` still looked ready.
    """
    if plan is None or str(getattr(plan, "start_group", "") or "") != "framing":
        return False
    return persisted_subskill_step_usable("drama", persist_drama)


def _recover_ready_framing_from_llm_log(
    db: Session,
    *,
    project_id: int,
    scene_id: str,
) -> str:
    raw = _load_latest_subskill_llm_text(
        db,
        project_id=project_id,
        scene_id=scene_id,
        prompt_file=FRAMING_PROMPT,
    )
    if not raw.strip():
        return ""
    cleaned = strip_injection_section(
        strip_project_visual_backfill_sections(raw),
        "项目视觉回填",
    ).strip()
    stripped = _strip_subskill_completion_marker(cleaned, FRAMING_PROMPT) if cleaned else ""
    from app.services.script_analysis_flow_runner import scoped_node_body_usable

    candidate = stripped if scoped_node_body_usable(stripped) else ""
    extracted = _try_extract_subskill_scene_block(candidate, scene_id, "") if candidate else ""
    ready = _coerce_ready_framing_block(extracted, candidate, scene_id)
    if ready:
        logger.info(
            "[scene_subskill_pipeline] recovered framing from llm log scene=%s chars=%s",
            scene_id,
            len(ready),
        )
    return ready


def _mark_scene_subskill_step(
    task_db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    step_name: str,
    step_label: str,
    status: str = "running",
    progress_percent: Optional[float] = None,
    extra_meta: Optional[Dict[str, Any]] = None,
) -> None:
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return
    if str(status or "").strip().lower() == "running":
        _raise_if_parent_task_cancelled()
    meta = {
        "business_event": "step",
        "current_step": step_name,
        "current_step_label": step_label,
    }
    if extra_meta:
        meta.update(extra_meta)
    if "called_subskills" not in meta:
        scene_id_norm = str(scene_id or "").strip() or None
        existing = (
            task_db.query(ScriptProgressPipelineNode)
            .filter(
                ScriptProgressPipelineNode.project_id == int(project_id),
                ScriptProgressPipelineNode.episode_id == int(episode_id),
                ScriptProgressPipelineNode.node_name == "scene_subskill_scene",
                ScriptProgressPipelineNode.scene_id == scene_id_norm,
            )
            .first()
        )
        prev_meta = (
            dict(existing.runtime_meta)
            if existing is not None and isinstance(getattr(existing, "runtime_meta", None), dict)
            else {}
        )
        prev_called = [
            str(item).strip()
            for item in (prev_meta.get("called_subskills") or [])
            if str(item or "").strip()
        ]
        if prev_called:
            meta["called_subskills"] = prev_called
    upsert_pipeline_node_status(
        task_db,
        project_id=int(project_id),
        episode_id=int(episode_id),
        script_id=f"episode:{episode_id}",
        node_name="scene_subskill_scene",
        scene_id=str(scene_id or ""),
        status=status,
        progress_percent=float(
            progress_percent
            if progress_percent is not None
            else _SUBSKILL_STEP_PROGRESS.get(step_name, 15.0)
        ),
        runtime_meta=meta,
    )
    _touch_running_pipeline_node(
        task_db,
        project_id=int(project_id),
        episode_id=int(episode_id),
        node_name="scene_subskill_pipeline",
    )
    task_db.commit()


def _touch_running_pipeline_node(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    node_name: str,
    scene_id: Optional[str] = None,
    extra_meta: Optional[Dict[str, Any]] = None,
) -> None:
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return
    scene_id_norm = str(scene_id or "").strip() or None
    row = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.project_id == int(project_id),
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name == str(node_name or "").strip(),
            ScriptProgressPipelineNode.scene_id == scene_id_norm,
        )
        .first()
    )
    if row is None:
        return
    if str(getattr(row, "status", "") or "").strip().lower() not in {"running", "queued"}:
        return
    if extra_meta:
        meta = dict(row.runtime_meta or {}) if isinstance(getattr(row, "runtime_meta", None), dict) else {}
        meta.update(extra_meta)
        row.runtime_meta = meta
    row.updated_at = now_bj_iso()


def _remember_scene_subskill_block(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    scene_block: str,
    step_name: str = "",
    called: Optional[List[str]] = None,
) -> None:
    extra = {"scene_block": str(scene_block or "").strip()}
    if str(step_name or "").strip():
        extra["current_step"] = str(step_name).strip()
    if isinstance(called, list) and called:
        extra["called_subskills"] = [str(item).strip() for item in called if str(item or "").strip()]
    _touch_running_pipeline_node(
        db,
        project_id=int(project_id or 0),
        episode_id=int(episode_id or 0),
        node_name="scene_subskill_scene",
        scene_id=str(scene_id or "").strip() or None,
        extra_meta=extra,
    )
    try:
        db.commit()
    except Exception:
        db.rollback()


def _heartbeat_environment_wait(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_ids: Optional[List[str]] = None,
) -> None:
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return
    _touch_running_pipeline_node(
        db,
        project_id=int(project_id),
        episode_id=int(episode_id),
        node_name="scene_subskill_pipeline",
    )
    for raw_sid in scene_ids or []:
        sid = str(raw_sid or "").strip()
        if not sid:
            continue
        row = (
            db.query(ScriptProgressPipelineNode)
            .filter(
                ScriptProgressPipelineNode.project_id == int(project_id),
                ScriptProgressPipelineNode.episode_id == int(episode_id),
                ScriptProgressPipelineNode.node_name == "scene_subskill_scene",
                ScriptProgressPipelineNode.scene_id == sid,
            )
            .first()
        )
        if row is None:
            continue
        meta = dict(row.runtime_meta or {}) if isinstance(getattr(row, "runtime_meta", None), dict) else {}
        step_name = str(meta.get("current_step") or "").strip()
        if step_name not in {"wait_env", "wait_env_asset"}:
            continue
        _mark_scene_subskill_step(
            db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_id=sid,
            step_name=step_name,
            step_label="等待环境资产四宫格" if step_name == "wait_env_asset" else "等待主环境注入",
        )


def _slim_derived_env_ingest_meta(ingest_meta: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not ingest_meta:
        return None
    return {
        "group_count": ingest_meta.get("group_count"),
        "created": ingest_meta.get("created"),
        "updated": ingest_meta.get("updated"),
        "kept": ingest_meta.get("kept"),
        "entity_ids": list(ingest_meta.get("entity_ids") or []),
    }


def _ingest_derived_environments_after_framing(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_text: str,
    scene_id: str = "",
    phase: str = "after_framing",
) -> Optional[Dict[str, Any]]:
    """Extract derived ENV + write crop prompts into the asset library as soon as framing is valid."""
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return None
    try:
        ingest_meta = ingest_derived_environments_from_framing(
            db=db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_text=scene_text,
        )
        logger.info(
            "[scene_subskill_pipeline] derived env ingest phase=%s scene=%s mains=%s created=%s updated=%s episode_id=%s",
            phase,
            scene_id or "-",
            ingest_meta.get("group_count"),
            ingest_meta.get("created"),
            ingest_meta.get("updated"),
            episode_id,
        )
        return ingest_meta
    except Exception as ingest_exc:
        logger.warning(
            "[scene_subskill_pipeline] derived env ingest failed phase=%s scene=%s episode_id=%s err=%s",
            phase,
            scene_id or "-",
            episode_id,
            ingest_exc,
        )
        _rollback_after_db_error(db, "derived env ingest")
        return None


def _exception_detail_text(exc: Any) -> str:
    detail = getattr(exc, "detail", None)
    return str(detail if detail is not None else exc or "")


def is_environment_asset_wait_error(exc: Any) -> bool:
    """Quad grid is not ready yet. That wait is not a scene-analysis failure.

    Scene analysis only depends on the main environment. Missing four-cell
    prompts block 建置与入戏; they do not fail a scene whose own draft is done.
    """
    text = _exception_detail_text(exc)
    return (
        "STAGING_ENVIRONMENT_ASSET_EMPTY" in text
        or "STAGING_ENVIRONMENT_ASSET_TIMEOUT" in text
    )


def is_timeout_like_error(exc: Any) -> bool:
    """True for an LLM/transport deadline. Asset and plan waits are not LLM timeouts."""
    text = _exception_detail_text(exc)
    upper = text.upper()
    if "STAGING_ENVIRONMENT_ASSET_" in upper or "STAGING_ENVIRONMENT_PLAN_" in upper:
        return False
    if isinstance(exc, TimeoutError):
        return True
    lowered = text.lower()
    return (
        "timed out" in lowered
        or "timeout" in lowered
        or "read timeout" in lowered
        or "wall-clock" in lowered
    )


def describe_scene_subskill_batch_failure(result: Any) -> Dict[str, str]:
    """Parent-node failure text. Say timeout only when that scene's LLM call timed out."""
    outputs = []
    if isinstance(result, dict):
        raw_outputs = result.get("per_scene_outputs") or []
        if isinstance(raw_outputs, list):
            outputs = [item for item in raw_outputs if isinstance(item, dict) and item.get("failed")]
    failed_ids = []
    if isinstance(result, dict):
        failed_ids = [
            str(item or "").strip()
            for item in (result.get("failed_scene_ids") or [])
            if str(item or "").strip()
        ]
    if not failed_ids:
        failed_ids = [
            str(item.get("scene_id") or "").strip()
            for item in outputs
            if str(item.get("scene_id") or "").strip()
        ]
    by_id = {str(item.get("scene_id") or "").strip(): item for item in outputs}
    timed_out_ids = [
        sid
        for sid in failed_ids
        if bool((by_id.get(sid) or {}).get("timed_out"))
    ]
    details: List[str] = []
    for sid in failed_ids:
        item = by_id.get(sid) or {}
        err = str(item.get("error") or "").strip()
        if item.get("timed_out"):
            details.append(f"{sid} 调用超时" + (f"：{err}" if err else ""))
        elif err:
            details.append(f"{sid}：{err}")
        else:
            details.append(f"{sid} 未完成")
    scene_count = int(result.get("scene_count") or 0) if isinstance(result, dict) else 0
    all_failed = bool(failed_ids) and (scene_count <= 0 or scene_count <= len(failed_ids))
    all_timeout = bool(failed_ids) and len(timed_out_ids) == len(failed_ids)
    if all_timeout:
        error_code = "SCENE_SUBSKILL_TIMEOUT"
    elif all_failed:
        error_code = "SCENE_SUBSKILL_ALL_FAILED"
    elif failed_ids:
        error_code = "SCENE_SUBSKILL_PARTIAL_FAILURE"
    else:
        error_code = ""
    return {
        "error_code": error_code,
        "error_message": "；".join(details),
    }


_FAILED_STEP_TO_GROUP = {
    "drama": "drama",
    "combat": "combat",
    "vfx": "combat",
    "xian": "combat",
    "world_layout": "layout",
    "layout": "layout",
    "derived_framing": "framing",
    "framing": "framing",
    "wait_env": "layout",
    "staging": "staging",
    "wait_env_asset": "staging",
    "storyboard": "storyboard",
}


def failed_resume_group(marked_step: str) -> str:
    """Map a failed scene's current_step back to the group a rerun must re-enter."""
    return _FAILED_STEP_TO_GROUP.get(str(marked_step or "").strip().lower(), "")


def scene_failure_current_step(
    *,
    marked_step: str = "",
    called: Optional[List[str]] = None,
    asset_gate: bool = False,
) -> str:
    """Pin a failed scene to the step that was running.

    ``called`` only grows after a step succeeds. A 拍摄编排 failure used
    to inherit the previous entry, usually 武戏增强, and the matrix painted
    that cell red.
    """
    if asset_gate:
        return "wait_env_asset"
    marked = str(marked_step or "").strip()
    if marked:
        return marked
    items = [str(item).strip() for item in (called or []) if str(item or "").strip()]
    return items[-1] if items else ""


def _staging_asset_unmatched_tail(text: str) -> str:
    """The comparison after ``CODE:scene_id:``."""
    marker = "STAGING_ENVIRONMENT_ASSET_UNMATCHED:"
    idx = text.find(marker)
    if idx < 0:
        return ""
    rest = text[idx + len(marker):].split("\n", 1)[0].strip().strip(")'\"")
    _sid, sep, detail = rest.partition(":")
    return detail.strip() if sep else ""


def _scene_subskill_failure_reason(exc: Exception) -> str:
    detail = getattr(exc, "detail", None)
    text = str(detail if detail is not None else exc or "")
    if "STAGING_ENVIRONMENT_ASSET_TIMEOUT" in text:
        return "等待环境资产四宫格超时，不能进入建置与入戏"
    if "STAGING_ENVIRONMENT_ASSET_FAILED" in text:
        return "环境资产四宫格失败，不能进入建置与入戏"
    if "STAGING_ENVIRONMENT_ASSET_UNMATCHED" in text:
        base = "四宫格已完成，但本场主环境名称对不上已有四宫格，不能进入建置与入戏"
        tail = _staging_asset_unmatched_tail(text)
        return f"{base}：{tail}" if tail else base
    if "STAGING_ENVIRONMENT_ASSET_EMPTY" in text:
        return "环境资产四宫格未齐，不能进入建置与入戏"
    if "STAGING_ENVIRONMENT_ASSET_NAMES_MISSING" in text or "STAGING_ENVIRONMENT_ASSET_MISSING" in text:
        return "本场缺少主环境四宫格，不能进入建置与入戏"
    if "STAGING_ENVIRONMENT_PLAN_TIMEOUT" in text:
        return "等待本轮环境规划超时，不能进入现场编排"
    if is_timeout_like_error(exc):
        return "节点超时，已标记失败并将自动补跑"
    if "COMPLETION_MARKER_MISSING" in text:
        return "子技能输出不完整，自动重试后仍缺少结束标签"
    if "OUTPUT_PARSE_FAILED" in text:
        if "SCENE_MARKER_BLOCK_MISSING" in text:
            return "子技能只返回了环境矩阵等片段，缺少场景分割符"
        return "子技能返回的场景结构无法解析"
    if "OUTPUT_SCENE_MISMATCH" in text:
        return "子技能返回了错误的场景编号"
    if "STAGING_BLOCKED_FRAMING_BEAT_LOCK" in text:
        beat_ids = ""
        marker = "STAGING_BLOCKED_FRAMING_BEAT_LOCK:"
        if marker in text:
            rest = text.split(marker, 1)[1]
            parts = rest.split(":", 1)
            beat_ids = parts[1].split()[0].rstrip(")'\"") if len(parts) > 1 else ""
        if beat_ids:
            return f"拍摄编排已返回，但拍 {beat_ids} 缺少宫格分布图，不能进入建置与入戏"
        return "拍摄编排已返回，但部分拍缺少宫格分布图，不能进入建置与入戏"
    if "STAGING_BLOCKED_FRAMING_INCOMPLETE" in text:
        return "拍摄编排已返回，但缺少主体定位或衍生环境提取，不能进入建置与入戏"
    if "STAGING_BLOCKED_ILLEGAL_DERIVED_ENV" in text:
        return "拍摄编排衍生环境名不合法，不能进入建置与入戏"
    if "STAGING_OUTPUT_INCOMPLETE" in text:
        return "建置与入戏未完整返回，已中断，未进入分镜"
    if "STAGING_BLOCKED_FRAMING" in text:
        return "拍摄编排未完成，不能进入建置与入戏"
    if "ROUTING_MISSING" in text:
        return "文戏增强未产出特效宽松评估"
    if "NO_SCENES" in text:
        return "未解析到可执行的场景"
    if "STAGING_ENVIRONMENT_PLAN_EMPTY" in text:
        return "环境规划节点已完成，但本轮主环境稿缺失，不能进入现场编排"
    if "STAGING_ENVIRONMENT_PLAN_FAILED" in text:
        return "本轮环境规划失败，不能进入现场编排"
    if "STAGING_ENV_SCENE_MISSING" in text:
        return "本场缺少主环境注入，不能进入现场编排"
    storyboard_reason = _storyboard_step_failure_reason(text)
    if storyboard_reason:
        return storyboard_reason
    return "逐场子技能执行失败"


def _persist_storyboard_step_failure(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_marker: str,
    exc: BaseException,
) -> None:
    """Leave the storyboard node failed with the real reason, so a later poll does not start another call."""
    from app.services.script_analysis_flow import mark_storyboard_generation_failed

    detail = _exception_detail_text(exc).strip() or str(exc)
    reason = _storyboard_step_failure_reason(detail) or _scene_subskill_failure_reason(exc)
    code = "STORYBOARD_GENERATION_FAILED"
    if "SHOT_GENERATION_INCOMPLETE" in detail:
        code = "SHOT_GENERATION_INCOMPLETE"
    elif "STORYBOARD_" in detail:
        code = detail.split(":", 1)[0].strip() or code
    try:
        mark_storyboard_generation_failed(
            db,
            project_id=int(project_id or 0),
            episode_id=int(episode_id or 0),
            scene_marker=str(scene_marker or ""),
            error_message=reason or detail,
            error_code=code,
        )
        db.commit()
    except Exception:
        logger.warning(
            "[scene_subskill_pipeline] failed to persist storyboard error scene=%s",
            scene_marker,
            exc_info=True,
        )
        _rollback_after_db_error(db, "persist storyboard error")


def _storyboard_step_failure_reason(text: str) -> str:
    """Keep the shot-table rejection text. A generic scene-step label hides it."""
    cleaned = str(text or "").strip()
    if cleaned.lower().startswith("error:"):
        cleaned = cleaned.split(":", 1)[1].strip()
    markers = (
        "SHOT_GENERATION_INCOMPLETE",
        "STORYBOARD_",
        "Generate Shots",
        "Generated shot table",
        "LLM response became empty after sanitize",
        "LLM returned empty response",
        "PROHIBITED_CONTENT",
    )
    if "storyboard_generation_already_running" in cleaned:
        return "分镜生成已在进行中，等待结束后仍未写入镜头"
    if not any(marker in cleaned for marker in markers):
        return ""
    if len(cleaned) > 420:
        cleaned = cleaned[:420].rstrip() + "…"
    if cleaned.startswith("SHOT_GENERATION_INCOMPLETE"):
        return f"分镜表未通过完整性校验：{cleaned}"
    if cleaned.startswith("STORYBOARD_"):
        return f"分镜未能落库：{cleaned}"
    return f"分镜生成未通过校验：{cleaned}"


def _completion_marker_pattern(marker: str):
    return re.compile(rf"`?{re.escape(marker)}`?", re.IGNORECASE)


def _subskill_marker_present(text: str, prompt_file: str) -> bool:
    source = str(text or "")
    if not source:
        return False
    markers = [_SUBSKILL_COMPLETION_MARKERS.get(prompt_file) or ""]
    if (
        prompt_file in _LEGACY_COMBAT_PROMPTS
        or prompt_file == COMBAT_PROMPT
        or "subskill_vfx" in prompt_file
        or "subskill_xian" in prompt_file
        or "subskill_combat" in prompt_file
    ):
        markers.extend(_COMBAT_COMPLETION_MARKERS)
    seen = set()
    for marker in markers:
        key = str(marker or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        if _completion_marker_pattern(key).search(source):
            return True
    return False


def _strip_subskill_completion_marker(text: str, prompt_file: str) -> str:
    source = str(text or "").replace("\r\n", "\n").strip()
    if not source:
        return ""
    markers = [_SUBSKILL_COMPLETION_MARKERS.get(prompt_file) or ""]
    if (
        prompt_file in _LEGACY_COMBAT_PROMPTS
        or prompt_file == COMBAT_PROMPT
        or "subskill_vfx" in prompt_file
        or "subskill_xian" in prompt_file
        or "subskill_combat" in prompt_file
    ):
        markers.extend(_COMBAT_COMPLETION_MARKERS)
    seen = set()
    for marker in markers:
        key = str(marker or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        matches = list(_completion_marker_pattern(key).finditer(source))
        if matches:
            return source[: matches[-1].start()].rstrip()
    return ""


def _try_extract_subskill_scene_block(
    result_text: str,
    scene_id: str,
    fallback_special: str,
    previous_block: str = "",
) -> str:
    try:
        return _extract_single_scene_block(
            result_text,
            scene_id,
            fallback_special,
            previous_block=previous_block,
        )
    except HTTPException:
        return ""


def _extract_project_tail(script_text: str) -> str:
    source = str(script_text or "").strip()
    match = re.search(r"`?\[SCENES_BLOCK_END\]`?", source, flags=re.IGNORECASE)
    if not match:
        return ""
    return strip_project_visual_backfill_sections(source[match.end():]).strip()


_ASPECT_RATIO_LINE_RE = re.compile(r"Aspect Ratio:\s*([^\n]+)", re.IGNORECASE)


def _pick_aspect_ratio_from_mapping(src: Any) -> str:
    if not isinstance(src, dict):
        return ""
    for key in ("aspect_ratio", "aspectRatio"):
        value = str(src.get(key) or "").strip()
        if value:
            return value
    tech = src.get("tech_params") if isinstance(src.get("tech_params"), dict) else {}
    visual = tech.get("visual_standard") if isinstance(tech.get("visual_standard"), dict) else {}
    for key in ("aspect_ratio", "aspectRatio"):
        value = str(visual.get(key) or "").strip()
        if value:
            return value
    defaults = src.get("project_generation_defaults") if isinstance(src.get("project_generation_defaults"), dict) else {}
    for key in ("aspect_ratio", "aspectRatio"):
        value = str(defaults.get(key) or "").strip()
        if value:
            return value
    return ""


def _classify_aspect_strategy(ratio: str) -> str:
    text = str(ratio or "").strip().lower().replace("：", ":")
    match = re.match(r"(\d+(?:\.\d+)?)\s*[:/x×]\s*(\d+(?:\.\d+)?)", text)
    if match:
        width = float(match.group(1))
        height = float(match.group(2))
        if height > 0 and width / height <= 1.0:
            return "竖屏"
        return "横屏"
    if any(token in text for token in ("9:16", "3:4", "4:5", "竖")):
        return "竖屏"
    return "横屏"


def _subskill_aspect_ratio_injection(
    script_text: str,
    db: Optional[Session] = None,
    project_id: int = 0,
) -> str:
    ratio = ""
    match = _ASPECT_RATIO_LINE_RE.search(str(script_text or ""))
    if match:
        ratio = str(match.group(1) or "").strip()
    if not ratio and db is not None and int(project_id or 0) > 0:
        try:
            row = db.query(Project).filter(Project.id == int(project_id)).first()
            info = row.global_info if row and isinstance(row.global_info, dict) else {}
            ratio = _pick_aspect_ratio_from_mapping(info)
        except Exception:
            ratio = ""
    if not ratio:
        return ""
    strategy = _classify_aspect_strategy(ratio)
    return wrap_injection_section(
        "项目画幅",
        f"Aspect Ratio: {ratio}\n策略={strategy}",
    )


def _subskill_visual_backfill_injection(
    script_text: str,
    db: Optional[Session] = None,
    episode_id: int = 0,
    *,
    keys: Optional[tuple] = None,
) -> str:
    persisted = ""
    if db is not None and int(episode_id or 0) > 0:
        try:
            persisted = load_stage1_output_text(db, int(episode_id), "project_visual_backfill")
        except Exception:
            persisted = ""
    obj = extract_project_visual_backfill_object(persisted) or extract_project_visual_backfill_object(
        script_text
    )
    return build_project_visual_backfill_readonly_injection(obj, keys=keys)


def _scene_has_comprehensive(scene_block: str) -> bool:
    return "【场景综合】" in str(scene_block or "")


def _comprehensive_for_scene(scene_block: str, comprehensive_info: str) -> str:
    if _scene_has_comprehensive(scene_block):
        return ""
    return str(comprehensive_info or "").strip()


def _downstream_project_tail(
    scene_block: str,
    brief: str,
    tail_parts: Dict[str, str],
    *,
    keep_nameplate: bool = True,
    keep_director: bool = False,
) -> str:
    """Nameplate and episode summary only when this scene does not already carry them.

    Director style is injected only for framing. Drama must not receive the name.
    """
    parts: List[str] = []
    blob = f"{brief}\n{scene_block}"
    nameplate = str((tail_parts or {}).get("nameplate") or "").strip()
    comprehensive = str((tail_parts or {}).get("comprehensive") or "").strip()
    director = str((tail_parts or {}).get("director") or "").strip()
    leftover = str((tail_parts or {}).get("leftover") or "").strip()
    if keep_nameplate and nameplate and "【名牌展现】" not in blob:
        parts.append(nameplate)
    if comprehensive and not _scene_has_comprehensive(scene_block):
        parts.append(comprehensive)
    if (
        keep_director
        and director
        and "导演借鉴" not in blob
        and "director_style" not in blob
    ):
        parts.append(director)
    if leftover:
        parts.append(leftover)
    return "\n\n".join(parts)


def _framing_only_tail(project_tail: str) -> str:
    """Framing reads aspect ratio. Style, music and plot already sit in the scene."""
    match = re.search(
        r"\[项目画幅开始\].*?\[项目画幅结束\]",
        str(project_tail or ""),
        flags=re.DOTALL,
    )
    return match.group(0).strip() if match else ""


_PLACEHOLDER_ENV_BLOCK_RE = re.compile(
    r"`?\[ENV_BLOCK_START(?:\:[^\]]+)?\]`?"
    r"(?P<body>.*?)"
    r"`?\[ENV_BLOCK_END(?:\:[^\]]+)?\]`?",
    re.IGNORECASE | re.DOTALL,
)


def strip_placeholder_env_blocks(scene_text: str) -> str:
    """Drop an ENV block whose 【主环境】 line is only a section rule."""

    def _keep(match: re.Match) -> str:
        body = str(match.group("body") or "")
        header = re.search(r"【主环境】[ \t]*([^\n]*)", body)
        if not header:
            return match.group(0)
        name = _clean_staging_env_name(header.group(1))
        if name:
            return match.group(0)
        return ""

    stripped = _PLACEHOLDER_ENV_BLOCK_RE.sub(_keep, str(scene_text or ""))
    return re.sub(r"\n{3,}", "\n\n", stripped).strip()


_FRAMING_HEADER_NAMES = (
    "本场服化道",
    "场景衔接",
    "声画综合",
    "本场时地",
    "本场风格",
    "闪回分档",
    "空镜规划",
    "场号配对",
    "多线编排",
    "叙事综合",
    "场景综合",
    "艺术衔拍",
    "Beat增改确认",
    "Beat切分确认",
    "卖点综合",
    "情绪峰谷综合",
    "道具身份",
    "本场姿势",
    "本场主体确认",
    "本场角色",
    "本场道具",
    "本场道具身份",
)
_FRAMING_DROP_HEADERS = {
    "本场服化道",
    "场景衔接",
    "声画综合",
    "本场时地",
    "本场风格",
    "闪回分档",
    "场号配对",
    "多线编排",
    "叙事综合",
    "场景综合",
    "艺术衔拍",
    "Beat增改确认",
    "Beat切分确认",
}
_FRAMING_HEADER_RE = re.compile(
    r"【(" + "|".join(sorted(_FRAMING_HEADER_NAMES, key=len, reverse=True)) + r")】"
)
_FRAMING_STRUCT_RE = re.compile(
    r"\[(?:BEAT_|SCENE_|ENV_|SPECIAL_|SCENES_)",
    re.IGNORECASE,
)


def strip_framing_unused_headers(scene_text: str) -> str:
    """Drop scene-header blocks framing does not read. Beat text stays whole."""
    source = str(scene_text or "")
    split_at = None
    for token in ("[BEAT_STREAM_START]", "[BEAT_START:"):
        idx = source.find(token)
        if idx >= 0 and (split_at is None or idx < split_at):
            split_at = idx
    if split_at is None:
        header, tail = source, ""
    else:
        header, tail = source[:split_at], source[split_at:]
    marks = [
        (match.start(), match.group(1))
        for match in _FRAMING_HEADER_RE.finditer(header)
    ]
    marks.extend((match.start(), "") for match in _FRAMING_STRUCT_RE.finditer(header))
    marks.sort(key=lambda item: item[0])
    kept: List[str] = []
    cursor = 0
    index = 0
    while index < len(marks):
        start, name = marks[index]
        if name in _FRAMING_DROP_HEADERS:
            next_start = marks[index + 1][0] if index + 1 < len(marks) else len(header)
            if cursor < start:
                kept.append(header[cursor:start])
            cursor = next_start
        index += 1
    kept.append(header[cursor:])
    cleaned = re.sub(r"\n{3,}", "\n\n", "".join(kept)).strip()
    if tail:
        return f"{cleaned}\n{tail.lstrip()}" if cleaned else tail.lstrip()
    return cleaned


def _wrap_single_scene_input(
    scene_block: str,
    comprehensive_info: str,
    project_tail: str,
    entity_token_brief: str = "",
    *,
    keep_audiovisual: bool = False,
) -> str:
    from app.services.audiovisual_ledger import (
        strip_audiovisual_passthrough,
        strip_nameplate_instructions,
    )

    block = str(scene_block or "").strip()
    brief = str(entity_token_brief or "").strip()
    if not keep_audiovisual:
        block = strip_audiovisual_passthrough(block)
        brief = strip_nameplate_instructions(brief)
    parts = [SCENES_BLOCK_START_TOKEN]
    if brief:
        parts.append(brief)
    if str(comprehensive_info or "").strip():
        parts.append(str(comprehensive_info).strip())
    parts.append(block)
    parts.append(SCENES_BLOCK_END_TOKEN)
    if str(project_tail or "").strip():
        parts.append(str(project_tail).strip())
    return "\n".join(part for part in parts if part)


def _with_derived_env_frame_anchors(scene_input: str, scene_block: str) -> str:
    anchor_block = build_derived_env_frame_anchor_injection(scene_block)
    if not anchor_block:
        return scene_input
    return f"{anchor_block}\n\n{scene_input}"


_BEAT_STREAM_START_RE = re.compile(r"`?\[BEAT_STREAM_START\]`?", re.IGNORECASE)
_BEAT_STREAM_END_RE = re.compile(r"`?\[BEAT_STREAM_END\]`?", re.IGNORECASE)
_BEAT_START_RE = re.compile(r"`?\[BEAT_START:([^\s\]]+)\]`?", re.IGNORECASE)
_BEAT_END_RE = re.compile(r"`?\[BEAT_END:([^\s\]]+)\]`?", re.IGNORECASE)
_STAGING_SECTION_HEADINGS = (
    "【实体覆盖】",
    "【位置规划综合】",
    "【角色位置】",
    "【未落实体位置】",
    "【观察视角与空间建置】",
    "【动作空间综合】",
    "【露脸冲突】",
)


def _has_recoverable_beat_body(text: str) -> bool:
    source = str(text or "")
    if _BEAT_STREAM_START_RE.search(source) and _BEAT_STREAM_END_RE.search(source):
        return bool(_BEAT_START_RE.search(source))
    return bool(_BEAT_START_RE.search(source) and _BEAT_END_RE.search(source))


def _split_header_and_beats(text: str) -> tuple[str, str]:
    source = str(text or "").replace("\r\n", "\n")
    stream = _BEAT_STREAM_START_RE.search(source)
    if stream:
        return source[: stream.start()].rstrip(), source[stream.start() :].strip()
    beat = _BEAT_START_RE.search(source)
    if beat:
        return source[: beat.start()].rstrip(), source[beat.start() :].strip()
    return source.strip(), ""


def _is_staging_section_heading(line: str) -> bool:
    stripped = str(line or "").strip()
    return any(stripped == heading or stripped.startswith(heading) for heading in _STAGING_SECTION_HEADINGS)


def _strip_staging_sections(header: str) -> str:
    kept: List[str] = []
    skipping = False
    for line in str(header or "").replace("\r\n", "\n").splitlines():
        stripped = line.strip()
        if _is_staging_section_heading(stripped):
            skipping = True
            continue
        if skipping:
            if stripped.startswith("[") or (
                stripped.startswith("【") and not _is_staging_section_heading(stripped)
            ):
                skipping = False
                kept.append(line)
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def _wrap_recovered_scene(scene_id: str, scene_text: str) -> str:
    return "\n".join(
        (
            SCENES_BLOCK_START_TOKEN,
            f"[SCENE_START:{scene_id}]",
            str(scene_text or "").strip(),
            f"[SCENE_END:{scene_id}]",
            SCENES_BLOCK_END_TOKEN,
        )
    )


def _previous_scene_text(previous_block: str, scene_id: str) -> str:
    source = str(previous_block or "").strip()
    if not source:
        return ""
    sanitized = SPECIAL_SCENE_ANALYSIS_PATTERN.sub("", source)
    sanitized = COMPREHENSIVE_INFO_PATTERN.sub("", sanitized).strip()
    if not sanitized:
        return ""
    try:
        units = parse_scene_units_from_markers(sanitized)
    except SceneMarkerParseError:
        return ""
    matches = [unit for unit in units if str(unit.scene_id).lower() == str(scene_id).lower()]
    if len(matches) != 1:
        return ""
    return str(matches[0].scene_text or "").strip()


def _recover_markerless_scene_fragment(
    fragment: str,
    scene_id: str,
    previous_block: str,
) -> str:
    source = str(fragment or "").strip()
    if not _has_recoverable_beat_body(source):
        return ""
    new_header, new_beats = _split_header_and_beats(source)
    if not new_beats:
        return ""
    previous_scene_text = _previous_scene_text(previous_block, scene_id)
    if previous_scene_text:
        old_header, _old_beats = _split_header_and_beats(previous_scene_text)
        merged = "\n\n".join(
            part
            for part in (
                strip_prior_derived_environment_sections(_strip_staging_sections(old_header)),
                new_header,
                new_beats,
            )
            if str(part or "").strip()
        )
        logger.info(
            "[scene_subskill_pipeline] recovered markerless scene=%s via previous header",
            scene_id,
        )
        return _wrap_recovered_scene(scene_id, merged)
    logger.info(
        "[scene_subskill_pipeline] recovered markerless scene=%s via wrap",
        scene_id,
    )
    return _wrap_recovered_scene(scene_id, source)


def _special_block_from_text(text: str, scene_id: str) -> str:
    try:
        parsed = parse_special_scene_analysis_blocks(text)
    except SceneMarkerParseError:
        return ""
    sid = str(scene_id or "").strip().lower()
    for key, value in parsed.items():
        if str(key).strip().lower() == sid:
            return str(value.get("block_text") or "").strip()
    return ""


_LOOSE_COMBAT_ROUTE_HIT = re.compile(
    r"\[(VFX|XIAN)\][^\n]*命中\s*=\s*是",
    re.IGNORECASE,
)


def _routes_from_special_text(special: str, scene_id: str) -> Tuple[bool, bool]:
    text = str(special or "").strip()
    if not text:
        return False, False
    routes: Dict[str, Any] = {}
    try:
        parsed = parse_special_scene_analysis_blocks(text)
    except SceneMarkerParseError:
        parsed = {}
    sid = str(scene_id or "").strip().lower()
    for key, value in parsed.items():
        if str(key).strip().lower() == sid:
            routes = dict(value.get("routes") or {})
            break
    if not routes and parsed:
        routes = dict(next(iter(parsed.values())).get("routes") or {})
    call_vfx = bool((routes.get("VFX") or {}).get("hit"))
    call_xian = bool((routes.get("XIAN") or {}).get("hit"))
    if call_vfx or call_xian:
        return call_vfx, call_xian
    loose = {str(match.group(1) or "").strip().upper() for match in _LOOSE_COMBAT_ROUTE_HIT.finditer(text)}
    return "VFX" in loose, "XIAN" in loose


def _combat_route_needed(
    scene_id: str,
    *texts: str,
    call_vfx: bool = False,
    call_xian: bool = False,
) -> bool:
    if call_vfx or call_xian:
        return True
    for raw in texts:
        routed_vfx, routed_xian = _routes_from_special_text(str(raw or ""), scene_id)
        if routed_vfx or routed_xian:
            return True
    return False


def _extract_single_scene_block(
    result_text: str,
    scene_id: str,
    fallback_special: str,
    previous_block: str = "",
) -> str:
    text = str(result_text or "").strip()
    # COMPREHENSIVE_INFO is read-only global metadata and must not stay in the
    # per-scene block. SPECIAL_SCENE_ANALYSIS is authoritative from fallback
    # (武戏增强 after 文戏增强) or, when fallback is empty, from this output
    # (文戏增强 newly wrote the loose combat routing).
    sanitized_text = SPECIAL_SCENE_ANALYSIS_PATTERN.sub("", text)
    sanitized_text = COMPREHENSIVE_INFO_PATTERN.sub("", sanitized_text)
    sanitized_text = strip_injection_section(sanitized_text, "本场角色道具白名单")
    try:
        units = parse_scene_units_from_markers(sanitized_text)
    except SceneMarkerParseError as exc:
        recovered = _recover_markerless_scene_fragment(
            sanitized_text,
            scene_id,
            previous_block,
        )
        if not recovered:
            raise HTTPException(
                status_code=422,
                detail=f"SCENE_SUBSKILL_OUTPUT_PARSE_FAILED:{scene_id}:{exc.code}",
            ) from exc
        try:
            units = parse_scene_units_from_markers(recovered)
        except SceneMarkerParseError as recover_exc:
            raise HTTPException(
                status_code=422,
                detail=f"SCENE_SUBSKILL_OUTPUT_PARSE_FAILED:{scene_id}:{recover_exc.code}",
            ) from recover_exc
    matches = [unit for unit in units if str(unit.scene_id).lower() == str(scene_id).lower()]
    if len(matches) != 1:
        raise HTTPException(
            status_code=422,
            detail=f"SCENE_SUBSKILL_OUTPUT_SCENE_MISMATCH:{scene_id}",
        )
    unit = matches[0]
    special = str(fallback_special or "").strip() or _special_block_from_text(text, scene_id)
    scene_text = _splice_trailing_framing_payload(sanitized_text, unit.scene_text, scene_id)
    return "\n".join(
        part
        for part in (
            special,
            unit.marker_start_token,
            scene_text,
            unit.marker_end_token,
        )
        if str(part or "").strip()
    )


def script_has_environment_blocks(script_text: str) -> bool:
    """Reuse-only scenes may persist IDENT + inherited 【主环境】 without a new ENV_BLOCK."""
    return script_has_environment_plan_payload(script_text)


def environment_plan_ready_for_framing(status: str, persisted_text: str) -> bool:
    """Framing may start only after this run's environment_plan node succeeded."""
    return str(status or "").strip().lower() in {"success", "warning"} and script_has_environment_blocks(
        persisted_text
    )


def environment_plan_terminal_without_payload(
    status: str,
    persisted_text: str,
    explicit_text: str = "",
) -> bool:
    """True when this-run environment_plan finished but left nothing framing can consume."""
    if str(status or "").strip().lower() not in {"success", "warning"}:
        return False
    return not (
        script_has_environment_blocks(persisted_text) or script_has_environment_blocks(explicit_text)
    )


def choose_environment_plan_text(persisted_text: str, explicit_text: str = "") -> str:
    """Framing reads the saved environment plan. A client copy is not a source.

    The saved slot is whatever the environment-plan node persisted. Downstream
    nodes must not replace it with an in-memory copy, even when that copy
    lists extra names.
    """
    persisted = str(persisted_text or "").strip()
    if script_has_environment_blocks(persisted):
        return persisted
    explicit = str(explicit_text or "").strip()
    if script_has_environment_blocks(explicit):
        return explicit
    return ""


def persisted_environment_plan_for_scene_rerun(
    persisted_text: str,
    explicit_text: str = "",
) -> str:
    """Saved main-env script for a scene-only rerun.

    That rerun does not execute environment_plan. The stored plan is the
    injection source. A stale running or queued node must not park the scene
    on 等待主环境注入. The client copy is used only when nothing has been saved.
    """
    return choose_environment_plan_text(persisted_text, explicit_text)


def _ensure_reused_main_env_block(
    env_scene: str,
    scene_id: str,
    catalog: Optional[List[Dict[str, Any]]] = None,
) -> str:
    source = str(env_scene or "").strip()
    if not source or "[ENV_BLOCK_START" in source.upper():
        return source
    items = parse_scene_env_ident_items(source, scene_id)
    reused = [item for item in items if item.get("reuse")]
    if not reused:
        return source
    patch = build_reused_environment_patch(scene_id, reused, catalog or [])
    env_block = extract_env_block_from_scene_text(patch)
    if not env_block:
        return source
    ident_end = re.search(
        rf"`?\[SCENE_ENV_IDENT_END:{re.escape(str(scene_id or ''))}\]`?",
        source,
        flags=re.IGNORECASE,
    )
    if ident_end:
        return f"{source[:ident_end.end()]}\n{env_block}{source[ident_end.end():]}"
    return f"{source}\n{env_block}"


_DERIVED_ENV_IN_ENV_BLOCK = re.compile(
    r"\n?────【衍生环境】────.*?(?=────【|\[ENV_BLOCK_END|$)",
    re.DOTALL,
)
_PRIOR_DERIVED_ENV_HEADER = re.compile(r"^(?:────)?【衍生环境】(?:────)?$")
_PRIOR_DERIVED_ENV_NAMES_LINE = re.compile(r"(?:\r?\n)?【本场衍生环境名】[^\r\n]*")
_PRIOR_DERIVED_ENV_COVERAGE = re.compile(
    r"(?:\r?\n)?【Beat→衍生ENV剧情覆盖矩阵】.*?(?=【ENV覆盖综合】|$)",
    re.DOTALL,
)
_PRIOR_ENV_COVERAGE_SUMMARY = re.compile(r"(?:\r?\n)?【ENV覆盖综合】[^\r\n]*")
_PRIOR_DERIVED_ENV_LINE = re.compile(r"(?:\r?\n)?\[DERIVED_ENV\][^\r\n]*")
_PRIOR_FRAMING_PLAN_TITLES = (
    "角色道具世界分布图",
    "角色道具宫格分布图",
    "取景锁定",
    "Beat主体定位",
    "主体定位方案",
    "宫格草稿",
    "Beat景别构图方案",
)
_PRIOR_FRAMING_PLAN_BLOCK = re.compile(
    r"(?:\r?\n)?[ \t]*(?:`{1,3}|\*{1,2}|#{1,6}[ \t]*)?"
    r"【?(?:角色道具世界分布图|角色道具宫格分布图|取景锁定|Beat主体定位|主体定位方案|宫格草稿|Beat景别构图方案)】?"
    r"(?:`{1,3}|\*{1,2})?[ \t]*"
    r".*?"
    r"(?=(?:\r?\n[ \t]*(?:`{1,3}|\*{1,2}|#{1,6}[ \t]*)?【?(?:角色道具世界分布图|角色道具宫格分布图|取景锁定|Beat主体定位|主体定位方案|宫格草稿|Beat景别构图方案|建置|入戏|场记分析)】?)"
    r"|(?:\r?\n\[BEAT_END)"
    r"|(?:\r?\n\[BEAT_START)"
    r"|(?:\r?\n\[BEAT_STREAM_END)"
    r"|(?:\r?\n\[SCENE_CONTENT)"
    r"|(?:\r?\n\[SCENE_END)"
    r"|$)",
    re.DOTALL,
)
_BEAT_OR_SCENE_BOUNDARY = re.compile(
    r"^\[(?:BEAT_(?:START|END)|BEAT_STREAM_(?:START|END)|SCENE_(?:CONTENT_)?(?:START|END))",
    re.IGNORECASE,
)
_ORPHAN_GRID_MAP_ROW = re.compile(
    r"^(?:CHAR|PROP):\[[^\]]+\]\s*｜.*(?:宫格=|方式=)"
)
_GRID_MAP_BODY_PREFIXES = (
    "基准=主环境",
    "机位=",
    "可见=",
    "覆盖=",
    "当前环境=",
    "选择证据=",
    "轴线=",
    "构图=",
    "镜头角度=",
    "机运=",
    "机位锚=",
    "机位侧=",
    "机位距=",
    "机位变=",
    "机位变因=",
    "关联同格同可见=",
    "关联同锚同可见=",
    "纵深推=",
    "载具档=",
    "人载同向=",
    "ENV变=",
    "表情换环境评=",
    "过肩配对=",
    "拍摄借鉴=",
    "串场借鉴=",
    "拍法借鉴=",
    "框主=",
    "看=",
    "[DERIVED_ENV:",
)


_WORLD_MAP_PLAN_TITLES = (
    "角色道具世界分布图",
    "角色道具宫格分布图",
)


def _framing_plan_block_pattern(*, keep_world_map: bool) -> re.Pattern:
    """Drop leftover camera plans. Physical layout keeps its own placement map."""
    if not keep_world_map:
        return _PRIOR_FRAMING_PLAN_BLOCK
    start = "|".join(
        title for title in _PRIOR_FRAMING_PLAN_TITLES if title not in _WORLD_MAP_PLAN_TITLES
    )
    stop = "|".join((*_PRIOR_FRAMING_PLAN_TITLES, "建置", "入戏", "场记分析"))
    return re.compile(
        r"(?:\r?\n)?[ \t]*(?:`{1,3}|\*{1,2}|#{1,6}[ \t]*)?"
        + rf"【?(?:{start})】?"
        + r"(?:`{1,3}|\*{1,2})?[ \t]*"
        + r".*?"
        + r"(?=(?:\r?\n[ \t]*(?:`{1,3}|\*{1,2}|#{1,6}[ \t]*)?"
        + rf"【?(?:{stop})】?)"
        + r"|(?:\r?\n\[BEAT_END)"
        + r"|(?:\r?\n\[BEAT_START)"
        + r"|(?:\r?\n\[BEAT_STREAM_END)"
        + r"|(?:\r?\n\[SCENE_CONTENT)"
        + r"|(?:\r?\n\[SCENE_END)"
        + r"|$)",
        re.DOTALL,
    )


def _is_prior_framing_plan_heading(line: str, *, keep_world_map: bool = False) -> bool:
    compact = re.sub(r"[`#*\s【】\[\]]+", "", str(line or "").strip())
    titles = _PRIOR_FRAMING_PLAN_TITLES
    if keep_world_map:
        titles = tuple(title for title in titles if title not in _WORLD_MAP_PLAN_TITLES)
    return any(compact == title or compact.startswith(title) for title in titles)


def _is_prior_grid_map_body_line(line: str) -> bool:
    text = str(line or "").strip()
    if not text:
        return True
    if _ORPHAN_GRID_MAP_ROW.match(text):
        return True
    if text.startswith(_GRID_MAP_BODY_PREFIXES):
        return True
    return (
        "宫格=" in text
        or "方式=相对" in text
        or "方式=绝对" in text
        or "方式=封闭" in text
        or "方式=配饰" in text
    ) and "｜" in text
_COVERAGE_AFTER_ENV = re.compile(
    r"(?:\s*【Beat→衍生ENV剧情覆盖矩阵】.*?【ENV覆盖综合】[^\r\n]*)",
    re.DOTALL,
)


def extract_environment_planning_sections(scene_text: str) -> str:
    source = str(scene_text or "")
    ident = extract_scene_env_ident_block(source)
    from app.services.script_analysis_flow.environment_asset_brief import (
        extract_main_environment_block,
    )

    env = extract_main_environment_block(source).strip()
    if not env:
        env = extract_env_block_from_scene_text(source).strip()
    if not env:
        match = _ENV_BLOCK_WITH_COVERAGE_PATTERN.search(source)
        env = str(match.group(0) or "").strip() if match else ""
    return "\n".join(part for part in (ident, env) if str(part or "").strip())


def _main_env_for_staging(env_scene_block: str) -> str:
    """Main-env + unplaced only; framing output no longer 透传 these."""
    sections = extract_environment_planning_sections(env_scene_block)
    if not sections:
        return ""
    from app.services.script_analysis_flow.environment_plan_crop import (
        crop_environment_plan_text,
    )

    cleaned = _DERIVED_ENV_IN_ENV_BLOCK.sub("", sections)
    cleaned = _DERIVED_ENV_EXTRACT_ANY.sub("", cleaned)
    cleaned = _DERIVED_ENV_EXTRACT_UNCLOSED.sub("", cleaned)
    cleaned = _COVERAGE_AFTER_ENV.sub("", cleaned)
    cleaned = strip_prior_derived_environment_sections(cleaned)
    return crop_environment_plan_text(cleaned, "staging")


def strip_env_block_sections(scene_text: str) -> str:
    """Drop `[ENV_BLOCK_START]`…`[ENV_BLOCK_END]`. Staging does not read this block."""
    stripped = _ENV_BLOCK_WITH_COVERAGE_PATTERN.sub("", str(scene_text or ""))
    stripped = re.sub(
        r"`?\[ENV_BLOCK_START(?:\:[^\]]+)?\]`?.*?"
        r"`?\[ENV_BLOCK_END(?:\:[^\]]+)?\]`?",
        "",
        stripped,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return re.sub(r"\n{3,}", "\n\n", stripped).strip()


_PRIOR_STAGING_DRAFT = re.compile(
    r"(?:\r?\n)?[ \t]*(?:─{2,})?[ \t]*【(?:建置|入戏|场记分析)】[ \t]*(?:─{2,})?[ \t]*"
    r".*?"
    r"(?=(?:\r?\n[ \t]*`?\[BEAT_(?:END|START|STREAM_END))|(?:\r?\n[ \t]*`?\[SCENE_END)|$)",
    re.DOTALL,
)


def strip_prior_staging_draft(scene_text: str) -> str:
    """Drop a previous 建置/入戏/场记 so a rerun cannot hand that draft back to the model."""
    stripped = _PRIOR_STAGING_DRAFT.sub("", str(scene_text or ""))
    return re.sub(r"\n{3,}", "\n\n", stripped).strip()


def compose_staging_scene_text(current_block: str, env_scene: str = "") -> str:
    """Framing text for 建置与入戏, without the environment-plan `[ENV_BLOCK]`."""
    scene = strip_prior_staging_draft(strip_env_block_sections(current_block))
    planned = strip_env_block_sections(_main_env_for_staging(env_scene))
    if planned and "[SCENE_ENV_IDENT_START" not in scene.upper() and planned not in scene:
        scene = f"{planned}\n\n{scene}".strip()
    return scene


def _layout_boards_for_plates(db: Session, *, project_id: int, episode_id: int, layout_text: str):
    try:
        from app.services.script_analysis_flow.scene_clay import load_environment_layout_boards

        boards = load_environment_layout_boards(db, project_id, episode_id, layout_text)
    except Exception as exc:
        logger.warning("[scene_subskill_pipeline] layout scripts skipped: %s", exc)
        return {}, {}
    scripts = {name: str(row.get("script") or "") for name, row in boards.items() if str(row.get("script") or "").strip()}
    plates = {name: str(row.get("plate") or "") for name, row in boards.items() if str(row.get("plate") or "").strip()}
    return scripts, plates


def _layout_scripts_for_plates(db: Session, *, project_id: int, episode_id: int, layout_text: str) -> Dict[str, str]:
    scripts, _plates = _layout_boards_for_plates(
        db, project_id=project_id, episode_id=episode_id, layout_text=layout_text,
    )
    return scripts


def _start_beat_layout_plates(
    *,
    layout_text: str,
    layout_scripts: Dict[str, str],
    user_id: int,
    project_id: int,
    episode_id: int,
    scene_id: str,
    layout_plates: Optional[Dict[str, str]] = None,
):
    try:
        from app.services.script_analysis_flow.scene_clay import start_beat_layout_plates

        return start_beat_layout_plates(
            layout_text=layout_text,
            layout_scripts=layout_scripts,
            layout_plates=layout_plates,
            user_id=user_id,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
        )
    except Exception as exc:
        logger.warning("[scene_subskill_pipeline] beat plates skipped: %s", exc)
        return None


async def _angle_text_before_staging(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    user_id: int,
    layout_text: str,
    framing_text: str,
    plate_task,
    layout_scripts: Optional[Dict[str, str]],
) -> str:
    """Shoot each angle white model and export coordinates before staging starts."""
    scripts = layout_scripts
    if scripts is None:
        scripts = _layout_scripts_for_plates(
            db, project_id=project_id, episode_id=episode_id, layout_text=layout_text,
        )
    try:
        from app.services.script_analysis_flow.scene_clay import angle_text_for_staging

        return await angle_text_for_staging(
            plate_task=plate_task,
            layout_text=layout_text,
            framing_text=framing_text,
            layout_scripts=scripts,
            user_id=user_id,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
        )
    except Exception as exc:
        logger.warning("[scene_subskill_pipeline] angle white model skipped: %s", exc)
        return ""


def staging_scene_with_visibility(current_block: str, env_scene: str = "", angle_text: str = "") -> str:
    """Staging input plus the measured visible range. The stored framing draft stays unchanged.

    angle_text is consumed only while measuring. The prompt does not receive those meters.
    """
    scene = compose_staging_scene_text(current_block, env_scene)
    try:
        if angle_text:
            return prepend_visibility_range(scene, current_block, env_scene, angle_text)
        return prepend_visibility_range(scene, current_block, env_scene)
    except Exception as exc:
        logger.warning("[scene_subskill_pipeline] visibility range skipped: %s", exc)
        return scene


def strip_prior_derived_environment_sections(
    scene_text: str,
    *,
    keep_world_map: bool = False,
) -> str:
    """Drop leftover 现场编排 derived-env tables so this run cannot copy them.

    Physical layout's own 【角色道具世界分布图】 stays when ``keep_world_map`` is set.
    Drama, combat, and a layout rerun seed still clear an older map.
    """
    stripped = _DERIVED_ENV_EXTRACT_ANY.sub("", str(scene_text or ""))
    stripped = _DERIVED_ENV_EXTRACT_UNCLOSED.sub("", stripped)
    stripped = _PRIOR_DERIVED_ENV_NAMES_LINE.sub("", stripped)
    stripped = _PRIOR_DERIVED_ENV_COVERAGE.sub("", stripped)
    stripped = _PRIOR_ENV_COVERAGE_SUMMARY.sub("", stripped)
    stripped = _PRIOR_DERIVED_ENV_LINE.sub("", stripped)
    stripped = _framing_plan_block_pattern(keep_world_map=keep_world_map).sub("", stripped)
    kept: List[str] = []
    skipping = False
    skipping_plan = False
    for line in stripped.replace("\r\n", "\n").splitlines():
        heading = line.strip()
        if _is_prior_framing_plan_heading(heading, keep_world_map=keep_world_map):
            skipping_plan = True
            continue
        if skipping_plan:
            if _BEAT_OR_SCENE_BOUNDARY.match(heading) or heading.startswith("────【") or heading.startswith("【本场"):
                skipping_plan = False
            elif _is_prior_grid_map_body_line(heading):
                continue
            else:
                skipping_plan = False
        if skipping_plan:
            continue
        if not keep_world_map and _ORPHAN_GRID_MAP_ROW.match(heading):
            continue
        if _PRIOR_DERIVED_ENV_HEADER.match(heading):
            skipping = True
            continue
        if skipping:
            if (
                not heading
                or heading.startswith("-")
                or heading.startswith("*")
                or heading.startswith("`")
                or heading.startswith("[DERIVED_ENV")
            ):
                continue
            skipping = False
        kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def strip_environment_planning_sections(scene_text: str) -> str:
    stripped = SCENE_ENV_IDENT_PATTERN.sub("", str(scene_text or ""))
    return strip_prior_derived_environment_sections(strip_env_block_sections(stripped))


def splice_environment_and_enhance_scene(
    scene_id: str,
    env_scene_block: str,
    enhance_scene_block: str,
    special_analysis: str = "",
) -> str:
    """Join env-plan main-env sections with drama/VFX/Xian output for framing."""
    sid = str(scene_id or "").strip()
    env_sections = _main_env_for_staging(env_scene_block)
    if not env_sections:
        raise HTTPException(status_code=422, detail=f"STAGING_ENV_SCENE_MISSING:{sid}")
    enhance = strip_environment_planning_sections(enhance_scene_block)
    if not enhance:
        raise HTTPException(status_code=422, detail=f"STAGING_ENHANCE_SCENE_MISSING:{sid}")

    content_marker = re.search(
        rf"`?\[SCENE_CONTENT_START:{re.escape(sid)}\]`?",
        enhance,
        flags=re.IGNORECASE,
    )
    ident_end = re.search(
        rf"`?\[SCENE_ENV_IDENT_END:{re.escape(sid)}\]`?",
        enhance,
        flags=re.IGNORECASE,
    )
    name_line = re.search(r"^【场景名称】[^\n]*\n?", enhance, flags=re.MULTILINE)
    scene_start = re.search(
        rf"`?\[SCENE_START:{re.escape(sid)}\]`?",
        enhance,
        flags=re.IGNORECASE,
    )
    if content_marker:
        spliced = (
            f"{enhance[:content_marker.start()].rstrip()}\n"
            f"{env_sections}\n"
            f"{enhance[content_marker.start():].lstrip()}"
        )
    elif ident_end:
        spliced = (
            f"{enhance[:ident_end.end()]}\n"
            f"{env_sections}\n"
            f"{enhance[ident_end.end():].lstrip()}"
        )
    elif name_line:
        spliced = (
            f"{enhance[:name_line.end()].rstrip()}\n"
            f"{env_sections}\n"
            f"{enhance[name_line.end():].lstrip()}"
        )
    elif scene_start:
        spliced = (
            f"{enhance[:scene_start.end()]}\n"
            f"{env_sections}\n"
            f"{enhance[scene_start.end():].lstrip()}"
        )
    else:
        spliced = f"{env_sections}\n\n{enhance}"

    special = str(special_analysis or "").strip()
    if special and special not in spliced:
        spliced = f"{special}\n{spliced}"
    return spliced.strip()


def _scene_block_from_script(script_text: str, scene_id: str) -> str:
    sid = str(scene_id or "").strip().lower()
    if not sid:
        return ""
    try:
        for task in build_scene_subskill_task_payloads(script_text):
            if str(task.get("scene_id") or "").strip().lower() == sid:
                return str(task.get("scene_block") or "").strip()
    except Exception:
        return ""
    return ""


def _attach_scene_environment_patches(env_script: str, scene_id: str, env_scene: str) -> str:
    """Keep a flashback host that asset design already reads from a leftover patch."""
    from app.services.script_analysis_flow.environment_asset_brief import (
        _iter_env_scene_patches,
    )

    sid = str(scene_id or "").strip().lower()
    extras = [
        str(body or "").strip()
        for patch_id, body in _iter_env_scene_patches(env_script)
        if str(patch_id or "").strip().lower() == sid and str(body or "").strip()
    ]
    base = str(env_scene or "").strip()
    if not extras:
        return base
    return "\n\n".join([base, *extras]).strip() if base else "\n\n".join(extras)


def resolve_env_scene_for_staging(
    env_script: str,
    scene_id: str,
    env_catalog: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Environment-plan scene block required before 建置与入戏.

    Staging-only reruns must read this block from the environment plan.
    The framing draft no longer carries 【主环境】, so using it as the env
    source makes the asset-quad gate fail immediately. A leftover
    ENV_SCENE_PATCH for this scene is part of that plan: asset design already
    harvests it, and framing must see the same new main environments.
    """
    sid = str(scene_id or "").strip()
    env_scene = _ensure_reused_main_env_block(
        _attach_scene_environment_patches(
            env_script,
            sid,
            _scene_block_from_script(env_script, sid),
        ),
        sid,
        env_catalog,
    )
    if not env_scene or not extract_environment_planning_sections(env_scene):
        raise HTTPException(
            status_code=422,
            detail=f"STAGING_ENV_SCENE_MISSING:{sid}",
        )
    return env_scene


def load_environment_planned_script(db: Session, episode_id: int) -> str:
    if int(episode_id or 0) <= 0:
        return ""
    for key in ("environment_plan", "adapted_script"):
        try:
            content = load_stage1_output_text(db, int(episode_id), key)
        except Exception:
            content = ""
        if script_has_environment_blocks(content):
            return content.strip()
    episode = (
        db.query(Episode)
        .filter(Episode.id == int(episode_id), _active_episode_clause())
        .populate_existing()
        .first()
    )
    if episode is None:
        return ""
    adaptation = str(getattr(episode, "ai_scene_analysis_adaptation", "") or "")
    if script_has_environment_blocks(adaptation):
        return adaptation.strip()
    return ""


def _environment_plan_node_status(db: Session, episode_id: int) -> str:
    status, _updated_at = _environment_plan_node_observation(db, episode_id)
    return status


def _environment_plan_node_observation(db: Session, episode_id: int) -> Tuple[str, str]:
    from app.models.all_models import ScriptProgressPipelineNode

    row = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name == "environment_plan",
            ScriptProgressPipelineNode.scene_id.is_(None),
        )
        .first()
    )
    if row is None:
        return "", ""
    return (
        str(getattr(row, "status", "") or "").strip().lower(),
        str(getattr(row, "updated_at", "") or "").strip(),
    )


def _pipeline_timestamp_key(value: str) -> str:
    return str(value or "").strip().replace(" ", "T")


def environment_plan_failure_blocks_wait(
    status: str,
    updated_at: str = "",
    *,
    wait_started_at: str = "",
    seen_live: bool = False,
) -> bool:
    """True when environment_plan failed during this wait, not the previous run.

    A failed row still sitting there from the last analysis must not abort
    framing before this run marks the node queued or running. A failure
    written after the wait started, or after this wait has already seen the
    node live, belongs to this run.
    """
    if str(status or "").strip().lower() not in {"failed", "blocked"}:
        return False
    if seen_live:
        return True
    updated = _pipeline_timestamp_key(updated_at)
    started = _pipeline_timestamp_key(wait_started_at)
    return bool(updated and started and updated > started)


async def await_environment_planned_script(
    *,
    episode_id: int,
    explicit_text: str = "",
    fallback_text: str = "",
    timeout_seconds: float = _ENV_PLAN_WAIT_SECONDS,
    project_id: int = 0,
    scene_ids: Optional[List[str]] = None,
    reuse_persisted: bool = False,
) -> str:
    """Wait for the environment_plan node of this episode, then return its merged script.

    A full analysis still waits for this run's environment_plan success. Scene-split
    leftovers and previous-run adaptation must not unlock framing in that case.
    A scene-only rerun sets ``reuse_persisted`` and uses the saved plan immediately.
    ``fallback_text`` is ignored for readiness; it is kept only for call-site compat.
    """
    del fallback_text
    explicit = str(explicit_text or "").strip()
    if reuse_persisted and int(episode_id or 0) > 0:
        poll_db = SessionLocal()
        try:
            persisted = load_environment_planned_script(poll_db, int(episode_id))
            resolved = persisted_environment_plan_for_scene_rerun(persisted, explicit)
            if resolved:
                logger.info(
                    "[scene_subskill_pipeline] scene rerun reuses saved environment plan episode_id=%s chars=%s",
                    episode_id,
                    len(resolved),
                )
                return resolved
            last_status = _environment_plan_node_status(poll_db, int(episode_id))
        finally:
            _release_db_connection(poll_db)
        raise HTTPException(
            status_code=422,
            detail=f"STAGING_ENVIRONMENT_PLAN_EMPTY:{last_status or 'missing'}",
        )
    if int(episode_id or 0) <= 0:
        if script_has_environment_blocks(explicit):
            return explicit
        raise HTTPException(status_code=422, detail="STAGING_ENVIRONMENT_PLAN_MISSING")

    deadline = time.monotonic() + float(timeout_seconds)
    last_status = ""
    empty_polls = 0
    stale_failed_polls = 0
    seen_plan_live = False
    wait_started_at = now_bj_iso()
    logger.info(
        "[scene_subskill_pipeline] waiting for environment_plan before framing episode_id=%s",
        episode_id,
    )
    while time.monotonic() < deadline:
        _raise_if_parent_task_cancelled()
        poll_db = SessionLocal()
        try:
            last_status, plan_updated_at = _environment_plan_node_observation(poll_db, int(episode_id))
            if last_status in {"queued", "running", "pending"}:
                seen_plan_live = True
                stale_failed_polls = 0
            if last_status in {"failed", "blocked"}:
                if environment_plan_failure_blocks_wait(
                    last_status,
                    plan_updated_at,
                    wait_started_at=wait_started_at,
                    seen_live=seen_plan_live,
                ):
                    raise HTTPException(
                        status_code=422,
                        detail=f"STAGING_ENVIRONMENT_PLAN_FAILED:{last_status}",
                    )
                stale_failed_polls += 1
                if stale_failed_polls >= _ENV_PLAN_STALE_FAILED_GRACE_POLLS:
                    raise HTTPException(
                        status_code=422,
                        detail=f"STAGING_ENVIRONMENT_PLAN_FAILED:{last_status}",
                    )
                logger.info(
                    "[scene_subskill_pipeline] ignoring stale environment_plan failure episode_id=%s status=%s updated_at=%s poll=%s",
                    episode_id,
                    last_status,
                    plan_updated_at,
                    stale_failed_polls,
                )
            persisted = load_environment_planned_script(poll_db, int(episode_id))
            if last_status in {"success", "warning"}:
                resolved = choose_environment_plan_text(persisted, explicit)
                if resolved:
                    logger.info(
                        "[scene_subskill_pipeline] environment_plan ready for framing episode_id=%s status=%s source=%s",
                        episode_id,
                        last_status,
                        "explicit" if resolved == explicit and resolved != persisted else "persisted",
                    )
                    return resolved
            if environment_plan_ready_for_framing(last_status, persisted):
                logger.info(
                    "[scene_subskill_pipeline] environment_plan ready for framing episode_id=%s status=%s",
                    episode_id,
                    last_status,
                )
                return persisted
            if environment_plan_terminal_without_payload(last_status, persisted, explicit):
                empty_polls += 1
                if empty_polls >= _ENV_PLAN_EMPTY_GRACE_POLLS:
                    raise HTTPException(
                        status_code=422,
                        detail=f"STAGING_ENVIRONMENT_PLAN_EMPTY:{last_status}",
                    )
            else:
                empty_polls = 0
            _heartbeat_environment_wait(
                poll_db,
                project_id=int(project_id or 0),
                episode_id=int(episode_id),
                scene_ids=scene_ids,
            )
            if int(project_id or 0) > 0:
                poll_db.commit()
        finally:
            _release_db_connection(poll_db)
        await asyncio.sleep(_ENV_PLAN_POLL_SECONDS)
    raise HTTPException(
        status_code=422,
        detail=f"STAGING_ENVIRONMENT_PLAN_TIMEOUT:{last_status or 'pending'}",
    )


_QUAD_CELL_MARKERS = (
    "【四向拼图】",
    "[0度格-左上",
    "[90度格-右上",
    "[180度格-左下",
    "[270度格-右下",
)
_MAIN_ENV_NAME_LINE_RE = re.compile(r"^[ \t]*【主环境】[ \t]*(.+?)\s*$", re.MULTILINE)
_DEGREE_ENV_NAME_RE = re.compile(r"^\d+\s*度")


def environment_asset_quad_ready(prompt: str) -> bool:
    """True when a main-env generation_prompt_cn still carries the locked four cells."""
    text = str(prompt or "")
    return all(marker in text for marker in _QUAD_CELL_MARKERS)


_SECTION_RULE_CHARS_RE = re.compile(r"^[─—－\-_=*\s.。·]+$")
_FIELD_PAIR_RE = re.compile(r"^[^=＝:：]{1,12}[=＝:：]")


def _finish_staging_env_name(raw: Any) -> str:
    text = str(raw or "").strip().strip("`\"'“”‘’")
    text = re.sub(r"^(?:ENV\s*[:=＝]\s*)", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"^\[+|\]+$", "", text).strip()
    text = re.sub(r"^[─—－\-_=*]+", "", text)
    text = re.sub(r"[─—－\-_=*]+$", "", text).strip()
    if not text or text in {"无", "空", "N/A", "n/a", "none", "None", "-"}:
        return ""
    if _SECTION_RULE_CHARS_RE.match(text) or _FIELD_PAIR_RE.match(text):
        return ""
    if _DEGREE_ENV_NAME_RE.match(text):
        return ""
    return text


def _clean_staging_env_name(raw: Any) -> str:
    """First real main-env name on a 【主环境】 line.

    A section rule such as 【主环境】──── is not a name. When that rule sits in
    the first field, the name may be the next field.
    """
    raw_text = str(raw or "").strip()
    for segment in re.split(r"[｜|]", raw_text):
        cleaned = _finish_staging_env_name(segment)
        if cleaned:
            return cleaned
    return ""


def collect_staging_main_environment_names(env_scene: str) -> List[str]:
    """Main-env names this scene must match to an asset-design quad.

    A scene nickname that IDENT already matches onto another main environment
    does not need its own four-grid. The quad lives on the matched main.
    """
    from app.services.script_analysis_flow.environment_reuse import (
        normalize_environment_name,
        parse_scene_env_ident_items,
    )

    names: List[str] = []
    seen: set = set()
    alias_to_main: Dict[str, str] = {}

    def add(raw: Any) -> None:
        text = _clean_staging_env_name(raw)
        if not text:
            return
        key = normalize_environment_name(text)
        if not key or key in seen:
            return
        seen.add(key)
        names.append(text)

    for match in _MAIN_ENV_NAME_LINE_RE.finditer(str(env_scene or "")):
        add(match.group(1))
    for item in parse_scene_env_ident_items(str(env_scene or "")):
        local = _clean_staging_env_name(item.get("name"))
        matched = _clean_staging_env_name(item.get("matched_name"))
        if matched:
            add(matched)
            local_key = normalize_environment_name(local)
            matched_key = normalize_environment_name(matched)
            if local_key and matched_key and local_key != matched_key:
                alias_to_main[local_key] = matched_key
        else:
            add(local)
    if not alias_to_main:
        return names
    kept: List[str] = []
    for name in names:
        target = alias_to_main.get(normalize_environment_name(name))
        if target and target in seen and target != normalize_environment_name(name):
            continue
        kept.append(name)
    return kept


def _quad_collage_for_staging(prompt: str) -> str:
    """The locked four-cell collage. Staging does not receive the opening world lock."""
    text = str(prompt or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    quad_at = text.find("【四向拼图】")
    if quad_at < 0:
        return ""
    return text[quad_at:].strip()


def build_environment_asset_quad_injection(prompts_by_name: Dict[str, str]) -> str:
    """Wrap each main-env 【四向拼图】 so staging can read one cell per beat."""
    blocks: List[str] = []
    for name, prompt in prompts_by_name.items():
        full = str(prompt or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if not environment_asset_quad_ready(full):
            continue
        body = _quad_collage_for_staging(full)
        if not environment_asset_quad_ready(body):
            continue
        blocks.append(f"【主环境四宫格】{name}\n{body}\n【/主环境四宫格】")
    if not blocks:
        return ""
    intro = (
        "以下是环境资产设计已锁定的主环境【四向拼图】。"
        "每个 Beat 只读本拍望向那一格。"
        "0度望北，正面是北，左侧面是西，右侧面是东；"
        "90度望东，正面是东，左侧面是北，右侧面是南；"
        "180度望南，正面是南，左侧面是东，右侧面是西；"
        "270度望西，正面是西，左侧面是南，右侧面是北。"
        "落点落在这一格已经写好的件旁。禁止改用邻格。禁止把格内环境句子抄进建置或入戏。"
    )
    return wrap_injection_section("环境资产四宫格", intro + "\n\n" + "\n\n".join(blocks))


def _pipeline_node_status(db: Session, episode_id: int, node_name: str) -> str:
    rows = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name == node_name,
        )
        .all()
    )
    statuses = [str(getattr(row, "status", "") or "").strip().lower() for row in rows]
    if any(status in {"success", "warning"} for status in statuses):
        return "success"
    if any(status in {"failed", "blocked"} for status in statuses):
        return "failed"
    if any(status == "running" for status in statuses):
        return "running"
    return statuses[0] if statuses else ""


def _asset_design_environment_status(db: Session, episode_id: int) -> str:
    """Staging waits on the four-grid node. Design-only success is not quad-ready."""
    quad_status = _pipeline_node_status(db, episode_id, "asset_design_environment_quad")
    if quad_status:
        return quad_status
    design_status = _pipeline_node_status(db, episode_id, "asset_design_environment")
    if design_status in {"failed", "blocked"}:
        return design_status
    return ""


def match_ready_environment_asset_quads(
    loaded: Dict[str, str],
    main_names: List[str],
) -> Dict[str, str]:
    """Pair each scene main-env with a stored four-cell prompt.

    Asset rows and the environment plan can differ by spaces or a fullwidth bar.
    A ready prompt under the same normalized name still unlocks staging.
    """
    from app.services.script_analysis_flow.environment_reuse import normalize_environment_name

    folded = {str(key).lower(): value for key, value in (loaded or {}).items()}
    by_norm: Dict[str, str] = {}
    for key, value in (loaded or {}).items():
        norm = normalize_environment_name(key)
        prompt = str(value or "")
        if norm and environment_asset_quad_ready(prompt) and norm not in by_norm:
            by_norm[norm] = prompt
    ready: Dict[str, str] = {}
    for name in main_names:
        prompt = str((loaded or {}).get(name) or "")
        if not environment_asset_quad_ready(prompt):
            prompt = str(folded.get(str(name).lower()) or "")
        if not environment_asset_quad_ready(prompt):
            prompt = str(by_norm.get(normalize_environment_name(name)) or "")
        if environment_asset_quad_ready(prompt):
            ready[name] = prompt
    return ready


def _clip_name_list(names: List[str], limit: int = 8) -> str:
    shown = [str(name).strip() for name in names if str(name or "").strip()]
    if not shown:
        return "无"
    head = shown[:limit]
    text = "、".join(head)
    if len(shown) > limit:
        text += f"等{len(shown)}个"
    return text


def describe_unmatched_environment_asset_quads(
    loaded: Dict[str, str],
    main_names: List[str],
) -> str:
    """Name the scene mains that missed a stored four-grid, and the grids on file.

    A settled quad node used to fail with only "names do not match". The scene
    side and the library side both have to be in the log.
    """
    from app.services.script_analysis_flow.environment_reuse import normalize_environment_name

    ready = match_ready_environment_asset_quads(loaded, main_names)
    matched = [name for name in main_names if name in ready]
    missing = [name for name in main_names if name not in ready]
    by_norm_key: Dict[str, str] = {}
    for key in (loaded or {}):
        norm = normalize_environment_name(key)
        label = str(key or "").strip()
        if norm and label and norm not in by_norm_key:
            by_norm_key[norm] = label

    missing_bits: List[str] = []
    for name in missing:
        stored = by_norm_key.get(normalize_environment_name(name)) or ""
        if stored:
            same = stored == name
            registered = "" if same else f"，登记名={stored}"
            missing_bits.append(f"{name}（同名稿在，四宫未齐{registered}）")
        else:
            missing_bits.append(f"{name}（名字不在已有四宫格里）")

    ready_labels: List[str] = []
    incomplete_labels: List[str] = []
    seen_ready: set = set()
    seen_incomplete: set = set()
    for key, prompt in (loaded or {}).items():
        label = str(key or "").strip()
        if not label:
            continue
        signature = str(prompt or "")[:240]
        if environment_asset_quad_ready(prompt):
            if signature in seen_ready:
                continue
            seen_ready.add(signature)
            ready_labels.append(label)
        else:
            if signature in seen_incomplete:
                continue
            seen_incomplete.add(signature)
            incomplete_labels.append(label)

    parts = [f"本场未对上：{'、'.join(missing_bits) or '无'}"]
    if matched:
        parts.append(f"已对上：{'、'.join(matched)}")
    parts.append(f"库中四宫格：{_clip_name_list(ready_labels)}")
    if incomplete_labels:
        parts.append(f"库中有稿但四宫未齐：{_clip_name_list(incomplete_labels)}")
    return "；".join(parts)


def environment_asset_quad_job_still_open(status: str) -> bool:
    """True while the four-grid node can still write prompts.

    Success, warning, and failure are settled. An empty status means the node
    has not been recorded yet, so a full-episode run may still be about to start it.
    """
    return str(status or "").strip().lower() in {"", "queued", "running", "pending"}


def _load_ready_environment_asset_quads(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    main_names: List[str],
) -> Dict[str, str]:
    from app.services.script_analysis_flow.derived_env_ingest import load_all_main_environment_prompts

    loaded = load_all_main_environment_prompts(
        db,
        project_id=int(project_id),
        episode_id=int(episode_id),
    )
    return match_ready_environment_asset_quads(loaded, main_names)


def _fail_open_scene_rerun_locks(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    scene_id: str,
    error_code: Optional[str],
    error_message: Optional[str],
) -> None:
    """Close alias and storyboard rows an explicit rerun left on running or queued.

    prepare_explicit marks this scene running and storyboard_generation queued
    before the step runs. A thrown error that only fails the canonical scene
    row leaves those locks up, and every rerun click for the scene is ignored.
    """
    from app.services.script_analysis_flow.analyze_scene_stages import same_scene_result_keys

    wanted = str(scene_id or "").strip()
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0 or not wanted:
        return
    rows = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.project_id == int(project_id),
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name.in_(("scene_subskill_scene", "storyboard_generation")),
            ScriptProgressPipelineNode.status.in_(("running", "queued")),
        )
        .all()
    )
    grouped: Dict[str, List[Any]] = {}
    for row in rows:
        sid = str(getattr(row, "scene_id", "") or "").strip()
        if sid:
            grouped.setdefault(sid, []).append(row)
    keys = {item.strip() for item in same_scene_result_keys(grouped, wanted) if str(item or "").strip()}
    keys.add(wanted)
    folded = {item.lower() for item in keys}
    reason = str(error_message or "").strip() or "逐场优化中断"
    code = str(error_code or "").strip() or "SCENE_SUBSKILL_SCENE_FAILED"
    for row in rows:
        sid = str(getattr(row, "scene_id", "") or "").strip()
        if sid.lower() not in folded:
            continue
        name = str(getattr(row, "node_name", "") or "")
        meta = dict(row.runtime_meta or {}) if isinstance(getattr(row, "runtime_meta", None), dict) else {}
        meta["business_event"] = "failed"
        meta["business_reason"] = reason
        upsert_pipeline_node_status(
            db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            script_id=f"episode:{int(episode_id)}",
            node_name=name,
            scene_id=sid,
            status="failed",
            progress_percent=100.0 if name == "scene_subskill_scene" else 0.0,
            runtime_meta=meta,
            error_code=code,
            error_message=reason,
        )


def fail_open_scene_subskill_nodes(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    error_code: str,
    error_message: str,
    scene_ids: Optional[List[str]] = None,
) -> int:
    """Close scene rows still running after the pipeline itself threw.

    A request that dies in the parent handler used to mark only the episode
    node failed and leave each scene on running, which disables rerun.
    """
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return 0
    wanted = [str(item or "").strip() for item in (scene_ids or []) if str(item or "").strip()]
    rows = (
        db.query(ScriptProgressPipelineNode)
        .filter(
            ScriptProgressPipelineNode.project_id == int(project_id),
            ScriptProgressPipelineNode.episode_id == int(episode_id),
            ScriptProgressPipelineNode.node_name == "scene_subskill_scene",
            ScriptProgressPipelineNode.status.in_(("running", "queued")),
        )
        .all()
    )
    closed = 0
    reason = str(error_message or "").strip() or "逐场优化中断"
    for row in rows:
        sid = str(getattr(row, "scene_id", "") or "").strip()
        if wanted and not _task_matches_target_scene({"scene_id": sid}, wanted):
            continue
        meta = dict(row.runtime_meta or {}) if isinstance(getattr(row, "runtime_meta", None), dict) else {}
        meta["business_event"] = "failed"
        meta["business_reason"] = reason
        upsert_pipeline_node_status(
            db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            script_id=f"episode:{int(episode_id)}",
            node_name="scene_subskill_scene",
            scene_id=sid,
            status="failed",
            progress_percent=100.0,
            runtime_meta=meta,
            error_code=str(error_code or "SCENE_SUBSKILL_SCENE_FAILED"),
            error_message=reason,
        )
        _fail_open_scene_rerun_locks(
            db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_id=sid,
            error_code=error_code,
            error_message=reason,
        )
        closed += 1
    return closed


def cancel_running_pipeline_nodes(db: Session, *, episode_id: int) -> int:
    """Close every running or queued node on this episode.

    Stop has to cover 文戏、环境、四宫格、建置等待 and 分镜. A finished task id
    does not clear a row that was left on running.
    """
    if int(episode_id or 0) <= 0:
        return 0
    rows = (
        db.query(ScriptProgressPipelineNode)
        .filter(ScriptProgressPipelineNode.episode_id == int(episode_id))
        .all()
    )
    now_iso = now_bj_iso()
    closed = 0
    for row in rows:
        status = str(getattr(row, "status", "") or "").strip().lower()
        if status not in {"running", "queued"}:
            continue
        meta = dict(row.runtime_meta or {}) if isinstance(getattr(row, "runtime_meta", None), dict) else {}
        meta["business_event"] = "cancelled"
        meta["business_reason"] = "用户已停止，已取消"
        row.status = "failed"
        row.last_error_code = "ANALYSIS_CANCELLED"
        row.last_error_message = "analysis cancelled by user"
        row.runtime_meta = meta
        row.ended_at = now_iso
        row.updated_at = now_iso
        closed += 1
    return closed


def cancel_running_scene_subskill_nodes(db: Session, *, episode_id: int) -> int:
    """Backward-compatible name. Stop closes every in-flight node, not one kind."""
    return cancel_running_pipeline_nodes(db, episode_id=episode_id)


def lookup_ready_environment_asset_quad_injection(
    db: Session,
    *,
    project_id: int,
    episode_id: int,
    env_scene: str,
    explicit_text: str = "",
) -> str:
    """Injection text when every scene main already has a stored four-grid. Empty if not."""
    explicit = str(explicit_text or "").strip()
    if explicit and (
        "环境资产四宫格开始" in explicit or environment_asset_quad_ready(explicit)
    ):
        if "环境资产四宫格开始" in explicit:
            return explicit
        return build_environment_asset_quad_injection({"本场主环境": explicit})
    main_names = collect_staging_main_environment_names(env_scene)
    if not main_names or int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        return ""
    ready = _load_ready_environment_asset_quads(
        db,
        project_id=int(project_id),
        episode_id=int(episode_id),
        main_names=main_names,
    )
    if len(ready) != len(main_names):
        return ""
    return build_environment_asset_quad_injection(ready)


async def await_environment_asset_quad_injection(
    *,
    project_id: int,
    episode_id: int,
    env_scene: str,
    scene_id: str = "",
    explicit_text: str = "",
    timeout_seconds: float = _ENV_PLAN_WAIT_SECONDS,
) -> str:
    """Block staging until each scene main-env has an asset-design four-cell prompt.

    A four-grid that is already stored is returned on the first read. Waiting is
    only for a quad node that is still going to write. Once that node has settled
    and the stored prompts still do not cover this scene's mains, stop instead of
    parking 建置 on 等待环境.
    """
    explicit = str(explicit_text or "").strip()
    if explicit and (
        "环境资产四宫格开始" in explicit or environment_asset_quad_ready(explicit)
    ):
        if "环境资产四宫格开始" in explicit:
            return explicit
        return build_environment_asset_quad_injection({"本场主环境": explicit})

    main_names = collect_staging_main_environment_names(env_scene)
    sid = str(scene_id or "").strip()
    if not main_names:
        raise HTTPException(
            status_code=422,
            detail=f"STAGING_ENVIRONMENT_ASSET_NAMES_MISSING:{sid}",
        )
    if int(project_id or 0) <= 0 or int(episode_id or 0) <= 0:
        raise HTTPException(
            status_code=422,
            detail=f"STAGING_ENVIRONMENT_ASSET_MISSING:{sid}",
        )

    deadline = time.monotonic() + float(timeout_seconds)
    last_status = ""
    settled_misses = 0
    logger.info(
        "[scene_subskill_pipeline] waiting for environment asset quads before staging scene=%s mains=%s",
        sid,
        main_names,
    )
    while time.monotonic() < deadline:
        _raise_if_parent_task_cancelled()
        poll_db = SessionLocal()
        try:
            last_status = _asset_design_environment_status(poll_db, int(episode_id))
            ready = _load_ready_environment_asset_quads(
                poll_db,
                project_id=int(project_id),
                episode_id=int(episode_id),
                main_names=main_names,
            )
            if len(ready) == len(main_names):
                logger.info(
                    "[scene_subskill_pipeline] environment asset quads ready scene=%s mains=%s status=%s",
                    sid,
                    list(ready),
                    last_status or "prompt_ready",
                )
                return build_environment_asset_quad_injection(ready)
            if last_status == "failed":
                raise HTTPException(
                    status_code=422,
                    detail=f"STAGING_ENVIRONMENT_ASSET_FAILED:{sid}:{last_status}",
                )
            if environment_asset_quad_job_still_open(last_status):
                settled_misses = 0
            else:
                # The node already finished. A few polls cover a prompt commit that
                # lands just after the status flip. After that the stored quads will
                # not appear, so another twenty minutes of 等待环境 cannot help.
                settled_misses += 1
                if settled_misses >= _ENV_PLAN_EMPTY_GRACE_POLLS:
                    from app.services.script_analysis_flow.derived_env_ingest import (
                        load_all_main_environment_prompts,
                    )

                    loaded = load_all_main_environment_prompts(
                        poll_db,
                        project_id=int(project_id),
                        episode_id=int(episode_id),
                    )
                    mismatch = describe_unmatched_environment_asset_quads(loaded, main_names)
                    logger.warning(
                        "[scene_subskill_pipeline] environment asset quads unmatched scene=%s status=%s %s",
                        sid,
                        last_status or "settled",
                        mismatch,
                    )
                    raise HTTPException(
                        status_code=422,
                        detail=f"STAGING_ENVIRONMENT_ASSET_UNMATCHED:{sid}:{mismatch}",
                    )
            _heartbeat_environment_wait(
                poll_db,
                project_id=int(project_id or 0),
                episode_id=int(episode_id),
                scene_ids=[sid] if sid else None,
            )
            if int(project_id or 0) > 0:
                poll_db.commit()
        finally:
            _release_db_connection(poll_db)
        await asyncio.sleep(_ENV_PLAN_POLL_SECONDS)
    raise HTTPException(
        status_code=422,
        detail=f"STAGING_ENVIRONMENT_ASSET_TIMEOUT:{sid}:{last_status or 'pending'}",
    )


async def _attach_environment_asset_quads(
    staging_input: str,
    *,
    task_db: Session,
    project_id: int,
    episode_id: int,
    scene_id: str,
    env_scene: str,
    explicit_text: str = "",
) -> str:
    """Staging prerequisite: inject the asset-design quad before the staging LLM.

    Stored four-grids are injected immediately. The waiting step is published
    only when this scene's mains are not in the library yet.
    """
    peek_db = SessionLocal()
    try:
        quad = lookup_ready_environment_asset_quad_injection(
            peek_db,
            project_id=project_id,
            episode_id=episode_id,
            env_scene=env_scene,
            explicit_text=explicit_text,
        )
    finally:
        _release_db_connection(peek_db)
    if not quad:
        _mark_scene_subskill_step(
            task_db,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
            step_name="wait_env_asset",
            step_label="等待环境资产四宫格",
        )
        quad = await await_environment_asset_quad_injection(
            project_id=project_id,
            episode_id=episode_id,
            env_scene=env_scene,
            scene_id=scene_id,
            explicit_text=explicit_text,
        )
    if quad and quad not in staging_input:
        return f"{quad}\n\n{staging_input}"
    return staging_input


def _subskill_parse_failure_code(exc: HTTPException) -> str:
    detail = str(getattr(exc, "detail", "") or "")
    if "OUTPUT_PARSE_FAILED" in detail or "OUTPUT_SCENE_MISMATCH" in detail:
        return detail.split(":", 1)[0]
    return ""


def _clean_subskill_llm_config(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    cleaned = dict(raw)
    cfg = dict(cleaned.get("config") or {}) if isinstance(cleaned.get("config"), dict) else {}
    cfg.pop("__resolved_action", None)
    cleaned["config"] = cfg
    return cleaned


_BEAT_CONTINUATION_PROMPTS = frozenset(
    {DRAMA_PROMPT, COMBAT_PROMPT, WORLD_LAYOUT_PROMPT, FRAMING_PROMPT, STAGING_PROMPT}
)
_BEAT_CONTINUATION_ROUNDS = 3
_BEAT_STREAM_END_TOKEN = "[BEAT_STREAM_END]"
_SCENE_END_RE = re.compile(r"`?\[SCENE_END(?::[^\]]+)?\]`?", re.IGNORECASE)
_SCENES_BLOCK_END_RE = re.compile(r"`?\[SCENES_BLOCK_END\]`?", re.IGNORECASE)


def _beat_content_complete(body: str, prompt_file: str) -> bool:
    return bool(str(body or "").strip())


def _ordered_beat_pieces(text: str, prompt_file: str) -> List[Tuple[str, str, bool]]:
    """Each beat as (id, raw span with markers, complete). Later holes stay in order."""
    source = str(text or "")
    starts = list(_BEAT_START_RE.finditer(source))
    pieces: List[Tuple[str, str, bool]] = []
    for idx, start_match in enumerate(starts):
        beat_id = str(start_match.group(1) or idx + 1).strip() or str(idx + 1)
        next_start = starts[idx + 1].start() if idx + 1 < len(starts) else len(source)
        end_match = _BEAT_END_RE.search(source, start_match.end())
        closed = bool(end_match and end_match.start() <= next_start)
        if closed:
            raw = source[start_match.start() : end_match.end()].strip()
            body = source[start_match.end() : end_match.start()]
        else:
            raw = source[start_match.start() : next_start].strip()
            body = source[start_match.end() : next_start]
        pieces.append((beat_id, raw, closed and _beat_content_complete(body, prompt_file)))
    return pieces


def _complete_beat_prefix(pieces: List[Tuple[str, str, bool]]) -> List[Tuple[str, str]]:
    kept: List[Tuple[str, str]] = []
    for beat_id, raw, complete in pieces:
        if not complete:
            break
        kept.append((beat_id, raw))
    return kept


def _resume_beat_id(pieces: List[Tuple[str, str, bool]]) -> str:
    for beat_id, _raw, complete in pieces:
        if not complete:
            return beat_id
    if not pieces:
        return "1"
    last = _normalize_beat_id(pieces[-1][0])
    if last.isdigit():
        return str(int(last) + 1)
    return "下一拍"


def append_missing_beat_envelope(text: str, prompt_file: str, scene_id: str) -> str:
    """Close a finished beat stream locally. Do not ask the model for only the end tags."""
    source = str(text or "").rstrip()
    if not source:
        return source
    lines: List[str] = []
    if _BEAT_STREAM_START_RE.search(source) and not _BEAT_STREAM_END_RE.search(source):
        lines.append(_BEAT_STREAM_END_TOKEN)
    if "[SCENE_START:" in source and not _SCENE_END_RE.search(source):
        scene = str(scene_id or "").strip()
        lines.append(f"[SCENE_END:{scene}]" if scene else "[SCENE_END]")
    if "[SCENES_BLOCK_START]" in source and not _SCENES_BLOCK_END_RE.search(source):
        lines.append("[SCENES_BLOCK_END]")
    marker = _SUBSKILL_COMPLETION_MARKERS.get(prompt_file) or ""
    if marker and not _completion_marker_pattern(marker).search(source):
        lines.append(marker)
    if not lines:
        return source
    return f"{source}\n" + "\n".join(lines)


def _continuation_closers(text: str, prompt_file: str) -> str:
    source = str(text or "")
    chunks: List[str] = []
    for pattern in (_BEAT_STREAM_END_RE, _SCENE_END_RE, _SCENES_BLOCK_END_RE):
        match = None
        for found in pattern.finditer(source):
            match = found
        if match:
            chunks.append(match.group(0))
    marker = _SUBSKILL_COMPLETION_MARKERS.get(prompt_file) or ""
    if marker and _completion_marker_pattern(marker).search(source):
        chunks.append(marker)
    seen = set()
    ordered: List[str] = []
    for chunk in chunks:
        key = chunk.strip()
        if not key or key in seen:
            continue
        seen.add(key)
        ordered.append(key)
    return "\n".join(ordered)


def merge_beat_continuation(base: str, continuation: str, prompt_file: str) -> str:
    """Keep the finished beat prefix and append new beats from the continuation."""
    source = str(base or "").replace("\r\n", "\n")
    starts = list(_BEAT_START_RE.finditer(source))
    if not starts:
        return source.strip()
    kept = _complete_beat_prefix(_ordered_beat_pieces(source, prompt_file))
    if not kept:
        return source.strip()
    header = source[: starts[0].start()].rstrip()
    kept_ids = {_normalize_beat_id(beat_id) for beat_id, _raw in kept}
    added: List[str] = []
    for beat_id, raw, complete in _ordered_beat_pieces(continuation, prompt_file):
        norm = _normalize_beat_id(beat_id)
        if norm in kept_ids:
            continue
        if not complete:
            break
        added.append(raw)
        kept_ids.add(norm)
    body = "\n".join(raw for _beat_id, raw in kept)
    if added:
        body = body + "\n" + "\n".join(added)
    merged = f"{header}\n{body}" if header else body
    closers = _continuation_closers(continuation, prompt_file)
    if "[BEAT_STREAM_START]" in header and _BEAT_STREAM_END_TOKEN not in closers:
        closers = f"{_BEAT_STREAM_END_TOKEN}\n{closers}".strip()
    if closers:
        merged = f"{merged.rstrip()}\n{closers}"
    return merged.strip()


def beat_continuation_progressed(before: str, after: str, prompt_file: str) -> bool:
    if str(after or "").strip() == str(before or "").strip():
        return False
    before_pieces = _ordered_beat_pieces(before, prompt_file)
    after_pieces = _ordered_beat_pieces(after, prompt_file)
    before_count = len(_complete_beat_prefix(before_pieces))
    after_count = len(_complete_beat_prefix(after_pieces))
    if after_count > before_count:
        return True
    return (not _subskill_marker_present(before, prompt_file)) and _subskill_marker_present(
        after, prompt_file
    )


def build_beat_continuation_input(
    scene_input: str,
    kept: List[Tuple[str, str]],
    resume_beat_id: str,
    prompt_file: str,
) -> str:
    label = _subskill_action_label(prompt_file)
    marker = _SUBSKILL_COMPLETION_MARKERS[prompt_file]
    shown = "\n\n".join(raw for _beat_id, raw in kept)
    task = (
        f"从 Beat {resume_beat_id} 接着写，不要重复下面这些拍，也不要改写已经完成的拍。"
        f"按原格式只返回后续 Beat，每拍用 [BEAT_START:n] 到 [BEAT_END:n]。"
        f"本场写完后补上结束标签 {marker}。"
    )
    from app.services.continuation_prompt import append_previous_output

    return append_previous_output(
        scene_input,
        shown,
        detail=(
            f"上一次{label}没有写完。下面是已经写完的全部 {len(kept)} 个 Beat。\n"
            f"{task}\n"
            "只返回续写，不要重写场头。"
        ),
    )


def _beat_output_finished(
    text: str,
    prompt_file: str,
    scene_id: str,
    fallback_special: str,
    previous_block: str,
) -> bool:
    if not _subskill_marker_present(text, prompt_file):
        return False
    stripped = _strip_subskill_completion_marker(text, prompt_file)
    from app.services.script_analysis_flow_runner import scoped_node_body_usable

    if not scoped_node_body_usable(stripped):
        return False
    pieces = _ordered_beat_pieces(stripped, prompt_file)
    if pieces and len(_complete_beat_prefix(pieces)) != len(pieces):
        return False
    if prompt_file == FRAMING_PROMPT:
        extracted = _try_extract_subskill_scene_block(
            stripped,
            scene_id,
            fallback_special,
            previous_block=previous_block,
        )
        return bool(_coerce_ready_framing_block(extracted, stripped, scene_id))
    return True


def _staging_beats_ready(text: str) -> bool:
    source = str(text or "")
    pieces = _ordered_beat_pieces(source, STAGING_PROMPT)
    if not pieces:
        return True
    return len(_complete_beat_prefix(pieces)) == len(pieces)


async def _resume_incomplete_beats(
    *,
    task_db: Session,
    current_user: User,
    base_payload: Dict[str, Any],
    prompt_file: str,
    scene_input: str,
    scene_id: str,
    text: str,
    system_api_id: Any,
    node_advanced_spec: str,
    fallback_special: str,
    previous_block: str,
) -> str:
    """Continue a truncated beat stream from its last three finished beats."""
    from app.api.routers.prompts.analyze_scene import analyze_scene  # noqa: WPS433

    current = str(text or "").strip()
    if prompt_file not in _BEAT_CONTINUATION_PROMPTS or not current:
        return current
    if _beat_output_finished(current, prompt_file, scene_id, fallback_special, previous_block):
        return current
    if not _complete_beat_prefix(_ordered_beat_pieces(current, prompt_file)):
        return current
    for round_index in range(1, _BEAT_CONTINUATION_ROUNDS + 1):
        if _beat_output_finished(current, prompt_file, scene_id, fallback_special, previous_block):
            return current
        pieces = _ordered_beat_pieces(current, prompt_file)
        kept = _complete_beat_prefix(pieces)
        if not kept:
            return current
        resume_id = _resume_beat_id(pieces)
        if len(kept) == len(pieces):
            if not _subskill_marker_present(current, prompt_file):
                return current
            return append_missing_beat_envelope(current, prompt_file, scene_id)
        continuation_input = build_beat_continuation_input(
            scene_input,
            kept,
            resume_id,
            prompt_file,
        )
        logger.info(
            "[scene_subskill_pipeline] beat continuation scene=%s prompt=%s round=%s resume_beat=%s kept=%s",
            scene_id,
            prompt_file,
            round_index,
            resume_id,
            len(kept),
        )
        project_id = int(base_payload.get("project_id") or 0)
        episode_id = int(base_payload.get("episode_id") or 0)
        if project_id > 0 and episode_id > 0:
            upsert_pipeline_node_status(
                task_db,
                project_id=project_id,
                episode_id=episode_id,
                script_id=f"episode:{episode_id}",
                node_name="scene_subskill_pipeline",
                status="running",
                progress_percent=15.0,
                runtime_meta={
                    "business_event": "retry",
                    "business_reason": f"{_subskill_action_label(prompt_file)}按 Beat 续写",
                    "scene_id": scene_id,
                },
            )
            task_db.commit()
        request = _build_subskill_request(
            base_payload,
            prompt_file=prompt_file,
            scene_input=continuation_input,
            scene_id=scene_id,
            system_api_id=system_api_id,
            node_advanced_spec=node_advanced_spec,
        )
        try:
            result = await analyze_scene(
                request,
                current_user=current_user,
                db=task_db,
                async_mode="0",
            )
        except Exception as call_exc:
            logger.warning(
                "[scene_subskill_pipeline] beat continuation failed scene=%s prompt=%s round=%s err=%s",
                scene_id,
                prompt_file,
                round_index,
                call_exc,
            )
            return current
        continued = strip_project_visual_backfill_sections(
            _extract_analysis_text_from_result(result)
        ).strip()
        continued = strip_injection_section(continued, "项目视觉回填")
        continued = _prepare_subskill_llm_text(continued)
        merged = merge_beat_continuation(current, continued, prompt_file)
        if not beat_continuation_progressed(current, merged, prompt_file):
            logger.info(
                "[scene_subskill_pipeline] beat continuation made no progress scene=%s prompt=%s round=%s",
                scene_id,
                prompt_file,
                round_index,
            )
            return current
        current = merged
    return current


def _with_framing_visible_opening(prompt_file: str, scene_input: str) -> str:
    """输出起笔合同在现场编排技能里，用户消息不再重复。"""
    return str(scene_input or "")


def _prepare_subskill_llm_text(text: str) -> str:
    from app.services.llm_service import (
        promote_think_draft_when_visible_is_end_shell,
        strip_closed_think_blocks,
    )

    promoted = promote_think_draft_when_visible_is_end_shell(str(text or ""))
    return strip_closed_think_blocks(promoted).strip()


def _subskill_output_is_end_shell(text: str) -> bool:
    from app.services.llm_service import visible_text_is_end_shell

    source = str(text or "").strip()
    if not source:
        return False
    return visible_text_is_end_shell(source)


def _end_shell_retry_note(prompt_file: str, scene_id: str) -> str:
    marker = _SUBSKILL_COMPLETION_MARKERS.get(prompt_file) or ""
    label = _subskill_action_label(prompt_file)
    scene = str(scene_id or "").strip()
    if prompt_file == FRAMING_PROMPT:
        return (
            f"上一次{label}只返回了结束标签，没有衍生环境、全场调度和节拍。"
            f"这次从 [SCENES_BLOCK_START] 写起，先写 [DERIVED_ENV_EXTRACT_START] 和【全场调度】，"
            f"再按输入逐拍写 [BEAT_START]。场号用 {scene}。"
            "禁止只输出 [BEAT_STREAM_END]、[SCENE_END]、[SCENES_BLOCK_END]、"
            f"{marker}。"
        )
    return (
        f"上一次{label}没有正文，只返回了结束标签。"
        f"这次按原格式写完整正文，写完再补 {marker}。"
        "禁止只输出结束标签。"
    )


def _build_subskill_request(
    base_payload: Dict[str, Any],
    *,
    prompt_file: str,
    scene_input: str,
    scene_id: str,
    system_api_id: Any = None,
    node_advanced_spec: str = "",
    reference_image_urls: Optional[List[str]] = None,
) -> AnalyzeSceneRequest:
    """Build a fresh request so parent node prompt/action cannot leak into this step."""
    action_name = f"{_subskill_action_label(prompt_file)} · {scene_id}"
    return AnalyzeSceneRequest(
        text=scene_input,
        project_id=base_payload.get("project_id"),
        episode_id=base_payload.get("episode_id"),
        llm_config=_clean_subskill_llm_config(base_payload.get("llm_config")),
        prompt_file=prompt_file,
        system_prompt=None,
        project_metadata=base_payload.get("project_metadata"),
        scene_analysis_mode="classic",
        scene_analysis_features=None,
        analysis_attention_notes=base_payload.get("analysis_attention_notes"),
        reuse_subject_assets=base_payload.get("reuse_subject_assets"),
        include_negative_prompt=True,
        function_name=_SUBSKILL_FUNCTION_NAMES.get(prompt_file, "script_analysis_scene_subskill"),
        system_api_id=system_api_id if system_api_id is not None else base_payload.get("system_api_id"),
        action_name=action_name,
        analysis_trace_id=base_payload.get("analysis_trace_id"),
        skip_episode_persist=True,
        subject_index_text=base_payload.get("subject_index_text"),
        node_advanced_spec=str(node_advanced_spec or "").strip() or None,
        reference_image_urls=list(reference_image_urls or []) or None,
    )


async def _call_scene_subskill(
    *,
    task_db: Session,
    current_user: User,
    base_payload: Dict[str, Any],
    prompt_file: str,
    scene_input: str,
    scene_id: str,
    fallback_special: str = "",
    previous_block: str = "",
    reference_image_urls: Optional[List[str]] = None,
) -> str:
    from app.api.routers.prompts.analyze_scene import analyze_scene  # noqa: WPS433
    from app.services.script_analysis_flow_runner import build_script_analysis_retry_api_attempts

    _raise_if_parent_task_cancelled()

    prompt_file = _LEGACY_COMBAT_PROMPTS.get(str(prompt_file or "").replace("\\", "/"), prompt_file)

    _original_api_id, api_attempts = build_script_analysis_retry_api_attempts(
        task_db,
        base_payload.get("function_name") or "script_analysis",
        base_payload.get("system_api_id"),
        node_key="scene_subskill",
    )
    completion_marker = _SUBSKILL_COMPLETION_MARKERS[prompt_file]
    max_attempts = len(api_attempts)
    logger.info(
        "[scene_subskill_pipeline] llm_step contract=%s prompt=%s scene=%s attempts=%s",
        PIPELINE_CONTRACT_VERSION,
        prompt_file,
        scene_id,
        max_attempts,
    )
    from app.services.script_analysis_flow.node_advanced_spec import load_subskill_advanced_spec

    node_advanced_spec = load_subskill_advanced_spec(
        task_db,
        base_payload.get("episode_id"),
        prompt_file,
        scene_id,
    )
    retry_note = ""
    previous_output = ""
    for attempt, api_id in enumerate(api_attempts, start=1):
        request_input = _with_framing_visible_opening(prompt_file, scene_input)
        if str(previous_output or "").strip():
            from app.services.continuation_prompt import append_previous_output

            request_input = append_previous_output(
                scene_input,
                previous_output,
                detail=retry_note or "上一次这一场没有写完。下面是已生成的全文。从断处补完，不要另起一套。",
            )
        elif retry_note:
            request_input = f"{scene_input.rstrip()}\n\n{retry_note}"
        request = _build_subskill_request(
            base_payload,
            prompt_file=prompt_file,
            scene_input=request_input,
            scene_id=scene_id,
            system_api_id=api_id or base_payload.get("system_api_id"),
            node_advanced_spec=node_advanced_spec,
            reference_image_urls=reference_image_urls,
        )
        from app.core.time_utils import now_bj_iso

        attempt_started = now_bj_iso()
        try:
            result = await analyze_scene(
                request,
                current_user=current_user,
                db=task_db,
                async_mode="0",
            )
        except Exception as call_exc:
            if is_timeout_like_error(call_exc):
                recovered = _accepted_subskill_output(
                    _load_latest_subskill_llm_text(
                        task_db,
                        project_id=int(base_payload.get("project_id") or 0),
                        scene_id=scene_id,
                        prompt_file=prompt_file,
                        not_before=attempt_started,
                    ),
                    prompt_file,
                    scene_id,
                    fallback_special,
                    previous_block,
                )
                if recovered:
                    logger.info(
                        "[scene_subskill_pipeline] llm already succeeded scene=%s prompt=%s chars=%s; ignoring timeout",
                        scene_id,
                        prompt_file,
                        len(recovered),
                    )
                    return recovered
            if is_timeout_like_error(call_exc) and attempt < max_attempts:
                logger.warning(
                    "[scene_subskill_pipeline] timeout retry scene=%s prompt=%s attempt=%s/%s err=%s",
                    scene_id,
                    prompt_file,
                    attempt,
                    max_attempts,
                    call_exc,
                )
                project_id = int(base_payload.get("project_id") or 0)
                episode_id = int(base_payload.get("episode_id") or 0)
                if project_id > 0 and episode_id > 0:
                    upsert_pipeline_node_status(
                        task_db,
                        project_id=project_id,
                        episode_id=episode_id,
                        script_id=f"episode:{episode_id}",
                        node_name="scene_subskill_scene",
                        scene_id=scene_id,
                        status="running",
                        progress_percent=15.0,
                        retry_count=attempt,
                        runtime_meta={
                            "business_event": "retry",
                            "business_reason": f"{_subskill_action_label(prompt_file)}超时，正在重试",
                            "current_step_label": _subskill_action_label(prompt_file),
                        },
                        error_code="SCENE_SUBSKILL_TIMEOUT",
                        error_message=str(call_exc),
                    )
                    task_db.commit()
                continue
            raise
        text = strip_project_visual_backfill_sections(
            _extract_analysis_text_from_result(result)
        ).strip()
        text = strip_injection_section(text, "项目视觉回填")
        text = _prepare_subskill_llm_text(text)
        text = await _resume_incomplete_beats(
            task_db=task_db,
            current_user=current_user,
            base_payload=base_payload,
            prompt_file=prompt_file,
            scene_input=scene_input,
            scene_id=scene_id,
            text=text,
            system_api_id=api_id or base_payload.get("system_api_id"),
            node_advanced_spec=node_advanced_spec,
            fallback_special=fallback_special,
            previous_block=previous_block,
        )
        from app.services.script_analysis_flow_runner import scoped_node_body_usable

        stripped = _strip_subskill_completion_marker(text, prompt_file) if text else ""
        marker_present = _subskill_marker_present(text, prompt_file)
        body_usable = scoped_node_body_usable(stripped)
        candidate = stripped if body_usable else ""
        extracted = (
            _try_extract_subskill_scene_block(
                candidate,
                scene_id,
                fallback_special,
                previous_block=previous_block,
            )
            if candidate
            else ""
        )
        if marker_present and prompt_file == FRAMING_PROMPT:
            ready = _coerce_ready_framing_block(extracted, candidate, scene_id) if candidate else ""
            if ready and body_usable:
                return ready
        elif marker_present and prompt_file == STAGING_PROMPT:
            if extracted and body_usable and _staging_beats_ready(candidate):
                return extracted
        elif marker_present and extracted and body_usable:
            return extracted
        if not text:
            failure_code = "SCENE_SUBSKILL_EMPTY_OUTPUT"
        elif not marker_present:
            failure_code = "SCENE_SUBSKILL_COMPLETION_MARKER_MISSING"
        elif not body_usable:
            failure_code = "SCENE_SUBSKILL_OUTPUT_TOO_SHORT"
        else:
            try:
                _extract_single_scene_block(
                    stripped,
                    scene_id,
                    fallback_special,
                    previous_block=previous_block,
                )
            except HTTPException as parse_exc:
                failure_code = _subskill_parse_failure_code(parse_exc)
                if not failure_code:
                    raise
            else:
                failure_code = "SCENE_SUBSKILL_OUTPUT_INVALID"
        end_shell = (not text) or _subskill_output_is_end_shell(text)
        retry_note = _end_shell_retry_note(prompt_file, scene_id) if end_shell else ""
        previous_output = text if str(text or "").strip() else ""
        retry_reason = (
            f"{_subskill_action_label(prompt_file)}只返回了结束标签"
            if end_shell
            else f"{_subskill_action_label(prompt_file)}返回不完整"
        )
        logger.warning(
            "[scene_subskill_pipeline] incomplete output scene=%s prompt=%s attempt=%s/%s code=%s body_chars=%s expected_marker=%s",
            scene_id,
            prompt_file,
            attempt,
            max_attempts,
            failure_code,
            len(stripped or ""),
            completion_marker,
        )
        project_id = int(base_payload.get("project_id") or 0)
        episode_id = int(base_payload.get("episode_id") or 0)
        if project_id > 0 and episode_id > 0 and attempt < max_attempts:
            upsert_pipeline_node_status(
                task_db,
                project_id=project_id,
                episode_id=episode_id,
                script_id=f"episode:{episode_id}",
                node_name="scene_subskill_pipeline",
                status="running",
                progress_percent=15.0,
                retry_count=attempt,
                runtime_meta={
                    "business_event": "retry",
                    "business_reason": retry_reason,
                    "scene_id": scene_id,
                },
                error_code=failure_code,
                error_message=f"{failure_code}; retrying scene subskill",
            )
            task_db.commit()
        if attempt >= max_attempts:
            raise HTTPException(
                status_code=422,
                detail=f"{failure_code}:{scene_id}:{completion_marker}",
            )
    raise HTTPException(status_code=422, detail=f"SCENE_SUBSKILL_OUTPUT_INVALID:{scene_id}")


async def _run_derived_framing_then_staging(
    *,
    task_db: Session,
    user_principal: User,
    raw_payload: Dict[str, Any],
    project_id: int,
    episode_id: int,
    scene_id: str,
    special: str,
    comprehensive_info: str,
    project_tail: str,
    tail_parts: Optional[Dict[str, str]] = None,
    env_script: str,
    env_scene: str,
    enhance_block: str,
    env_catalog: List[Dict[str, Any]],
    called: List[str],
    skip_framing: bool = False,
    skip_layout: bool = False,
    entity_token_brief: str = "",
    reused_character_names: Optional[List[str]] = None,
) -> str:
    """Framing LLM must succeed before staging LLM is allowed to start."""
    parts = tail_parts or {}
    aspect_tail = str(parts.get("aspect") or "").strip() or _framing_only_tail(project_tail)

    def _scene_tail(scene_block: str, brief: str) -> str:
        if parts:
            return _downstream_project_tail(
                scene_block,
                brief,
                parts,
                keep_nameplate=False,
                keep_director=True,
            )
        return str(project_tail or "")

    if str(env_script or "").strip():
        refreshed = build_scene_entity_token_brief(
            env_script,
            scene_id,
            env_scene or "",
            reused_character_names=reused_character_names,
        )
        if refreshed:
            entity_token_brief = refreshed
    if skip_framing:
        current_block = assert_derived_framing_ready_for_staging(enhance_block, scene_id)
        if "derived_framing" not in called:
            called.append("derived_framing")
        angle_text = await _angle_text_before_staging(
            task_db,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
            user_id=int(getattr(user_principal, "id", 0) or 0),
            layout_text=current_block,
            framing_text=current_block,
            plate_task=None,
            layout_scripts=None,
        )
        staging_scene = staging_scene_with_visibility(current_block, env_scene, angle_text)
        current_input = _with_derived_env_frame_anchors(
            _wrap_single_scene_input(
                staging_scene,
                _comprehensive_for_scene(staging_scene, comprehensive_info),
                _scene_tail(staging_scene, entity_token_brief),
                entity_token_brief,
            ),
            current_block,
        )
        prompt_file = STAGING_PROMPT
        _mark_scene_subskill_step(
            task_db,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
            step_name="staging",
            step_label=_subskill_action_label(prompt_file),
        )
        logger.info(
            "[scene_subskill_pipeline] start staging scene=%s contract=%s skip_framing=1",
            scene_id,
            PIPELINE_CONTRACT_VERSION,
        )
        current_block = assert_staging_output_complete(
            await _call_scene_subskill(
                task_db=task_db,
                current_user=user_principal,
                base_payload=raw_payload,
                prompt_file=prompt_file,
                scene_input=current_input,
                scene_id=scene_id,
                fallback_special=special,
                previous_block=current_block,
            ),
            scene_id,
        )
        from app.services.audiovisual_ledger import strip_audiovisual_passthrough

        current_block = strip_audiovisual_passthrough(current_block)
        called.append("staging")
        persist_scene_subskill_named_step(
            db=task_db,
            episode_id=episode_id,
            scene_id=scene_id,
            step_name="staging",
            result_text=current_block,
        )
        _remember_scene_subskill_block(
            task_db,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
            scene_block=current_block,
            step_name="staging",
            called=called,
        )
        return current_block

    framing_block = strip_framing_unused_headers(
        strip_placeholder_env_blocks(
            splice_environment_and_enhance_scene(
                scene_id,
                env_scene,
                enhance_block,
                special,
            )
        )
    )
    episode_env_blocks = {
        name: strip_prior_derived_environment_sections(
            _DERIVED_ENV_IN_ENV_BLOCK.sub("", block)
        )
        for name, block in collect_episode_env_blocks_by_name(env_script).items()
    }
    ident_items = parse_scene_env_ident_items(env_scene or framing_block, scene_id)
    main_env_block = build_reused_main_environment_injection(
        ident_items,
        env_catalog,
        episode_env_blocks=episode_env_blocks,
        already_present_in=framing_block,
    )
    framing_token_brief = build_scene_entity_token_brief(
        env_script,
        scene_id,
        framing_block,
        reused_character_names=reused_character_names,
        for_framing=True,
    )
    framing_input = _wrap_single_scene_input(
        framing_block,
        _comprehensive_for_scene(framing_block, comprehensive_info),
        aspect_tail,
        framing_token_brief,
    )
    if main_env_block:
        framing_input = f"{main_env_block}\n\n{framing_input}"
    if "空间占用参考" not in framing_input:
        try:
            from app.services.space_occupancy_continuity import (
                build_framing_occupancy_injection,
            )

            occupancy_block = build_framing_occupancy_injection(
                task_db,
                project_id=int(project_id or 0),
                episode_id=int(episode_id or 0),
                scene_id=str(scene_id or ""),
                scene_text="\n".join(
                    part
                    for part in (main_env_block, framing_block)
                    if str(part or "").strip()
                ),
            )
        except Exception as occupancy_exc:
            logger.warning(
                "[scene_subskill_pipeline] occupancy reference skipped scene=%s: %s",
                scene_id,
                occupancy_exc,
            )
            occupancy_block = ""
        if occupancy_block:
            framing_input = f"{occupancy_block}\n\n{framing_input}"
    if not skip_layout:
        box_block = build_scene_box_measure_injection(env_script, scene_id, framing_block)
        if box_block:
            framing_input = f"{box_block}\n\n{framing_input}"
    first_step, first_prompt = SCENE_SUBSKILL_POST_ENV_STEPS[0]
    if first_step != "world_layout" or first_prompt != WORLD_LAYOUT_PROMPT:
        raise HTTPException(status_code=500, detail="SCENE_SUBSKILL_CONTRACT_INVALID")
    post_steps = SCENE_SUBSKILL_POST_ENV_STEPS
    if skip_layout:
        post_steps = tuple(item for item in post_steps if item[0] != "world_layout")
    current_block = framing_block
    current_input = framing_input
    plate_task = None
    layout_for_angles = ""
    layout_scripts: Dict[str, str] = {}
    for step_name, prompt_file in post_steps:
        if step_name == "derived_framing" and plate_task is None:
            layout_for_angles = current_block
            layout_scripts, layout_plates = _layout_boards_for_plates(
                task_db,
                project_id=project_id,
                episode_id=episode_id,
                layout_text=layout_for_angles,
            )
            plate_task = _start_beat_layout_plates(
                layout_text=layout_for_angles,
                layout_scripts=layout_scripts,
                layout_plates=layout_plates,
                user_id=int(getattr(user_principal, "id", 0) or 0),
                project_id=project_id,
                episode_id=episode_id,
                scene_id=scene_id,
            )
        if step_name == "staging" and "derived_framing" not in called:
            raise HTTPException(
                status_code=422,
                detail=f"STAGING_BLOCKED_FRAMING_NOT_CALLED:{scene_id}",
            )
        if step_name == "staging":
            current_block = assert_derived_framing_ready_for_staging(current_block, scene_id)
            layout_source = layout_for_angles if "【白模测算】" in layout_for_angles else current_block
            angle_text = await _angle_text_before_staging(
                task_db,
                project_id=project_id,
                episode_id=episode_id,
                scene_id=scene_id,
                user_id=int(getattr(user_principal, "id", 0) or 0),
                layout_text=layout_source,
                framing_text=current_block,
                plate_task=plate_task,
                layout_scripts=layout_scripts,
            )
            staging_scene = staging_scene_with_visibility(
                current_block,
                env_scene or framing_block,
                angle_text,
            )
            current_input = _with_derived_env_frame_anchors(
                _wrap_single_scene_input(
                    staging_scene,
                    _comprehensive_for_scene(staging_scene, comprehensive_info),
                    _scene_tail(staging_scene, entity_token_brief),
                    entity_token_brief,
                ),
                current_block,
            )
        _mark_scene_subskill_step(
            task_db,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
            step_name=step_name,
            step_label=_subskill_action_label(prompt_file),
        )
        logger.info(
            "[scene_subskill_pipeline] start %s scene=%s contract=%s",
            step_name,
            scene_id,
            PIPELINE_CONTRACT_VERSION,
        )
        current_block = await _call_scene_subskill(
            task_db=task_db,
            current_user=user_principal,
            base_payload=raw_payload,
            prompt_file=prompt_file,
            scene_input=current_input,
            scene_id=scene_id,
            fallback_special=special,
            previous_block=current_block,
        )
        if step_name == "staging":
            current_block = assert_staging_output_complete(current_block, scene_id)
        if step_name == "world_layout":
            current_block = assert_world_layout_ready(current_block, scene_id)
            current_block = strip_prior_derived_environment_sections(
                current_block,
                keep_world_map=True,
            )
            from app.services.audiovisual_ledger import strip_audiovisual_passthrough

            current_block = strip_audiovisual_passthrough(current_block)
            current_input = _wrap_single_scene_input(
                current_block,
                _comprehensive_for_scene(current_block, comprehensive_info),
                aspect_tail,
                framing_token_brief,
            )
            if main_env_block:
                current_input = f"{main_env_block}\n\n{current_input}"
        if step_name == "derived_framing":
            current_block = assert_derived_framing_ready_for_staging(current_block, scene_id)
            ingest_meta = _ingest_derived_environments_after_framing(
                task_db,
                project_id=project_id,
                episode_id=episode_id,
                scene_text=current_block,
                scene_id=scene_id,
            )
            if ingest_meta:
                _mark_scene_subskill_step(
                    task_db,
                    project_id=project_id,
                    episode_id=episode_id,
                    scene_id=scene_id,
                    step_name=step_name,
                    step_label=_subskill_action_label(FRAMING_PROMPT),
                    extra_meta={"derived_env_ingest": _slim_derived_env_ingest_meta(ingest_meta)},
                )
            from app.services.audiovisual_ledger import strip_audiovisual_passthrough

            current_block = strip_audiovisual_passthrough(current_block)
            current_input = _with_derived_env_frame_anchors(
                _wrap_single_scene_input(
                    current_block,
                    _comprehensive_for_scene(current_block, comprehensive_info),
                    _scene_tail(current_block, entity_token_brief),
                    entity_token_brief,
                ),
                current_block,
            )
        if step_name == "staging":
            from app.services.audiovisual_ledger import strip_audiovisual_passthrough

            current_block = strip_audiovisual_passthrough(current_block)
        persist_scene_subskill_named_step(
            db=task_db,
            episode_id=episode_id,
            scene_id=scene_id,
            step_name=step_name,
            result_text=current_block,
        )
        called.append(step_name)
        _remember_scene_subskill_block(
            task_db,
            project_id=project_id,
            episode_id=episode_id,
            scene_id=scene_id,
            scene_block=current_block,
            step_name=step_name,
            called=called,
        )
        if step_name == "derived_framing":
            from app.services.script_analysis_flow.environment_layout_job import (
                schedule_scene_white_model,
            )

            schedule_scene_white_model(
                project_id=int(project_id or 0),
                episode_id=int(episode_id or 0),
                scene_id=str(scene_id or ""),
                user_id=int(getattr(user_principal, "id", 0) or 0),
                username=str(getattr(user_principal, "username", "") or ""),
                framing_text=current_block,
                main_names=collect_staging_main_environment_names(env_scene),
            )
    return current_block


async def _run_scene_storyboard_step(
    task_db: Session,
    *,
    user_principal: Any,
    raw_payload: Dict[str, Any],
    project_id: int,
    episode_id: int,
    scene_id: str,
    staging_text: str,
    scene_order: int,
    guidance_text: str = "",
) -> int:
    """Generate and import this scene's shots. Completion is shot rows, same as other steps' 落库."""
    from app.api.routers.workspace.shot_ai_generation import AIShotGenRequest
    from app.models.all_models import Episode as EpisodeModel
    from app.models.all_models import Project as ProjectModel
    from app.models.all_models import Scene as SceneModel
    from app.services.scene_no_utils import _find_active_scene_by_scene_no
    from app.services.script_analysis_flow import (
        mark_storyboard_generation_applied,
        mark_storyboard_generation_started,
    )
    from app.services.script_analysis_flow.workspace_scene_from_staging import (
        upsert_workspace_scene_from_staging,
    )
    from app.services.shot_ai_generation_ops import _count_active_shots, execute_ai_generate_shots
    from app.services.shot_import_ops import _import_scene_shot_rows_to_db

    from app.services.audiovisual_ledger import restore_audiovisual_for_storyboard

    staging_text = restore_audiovisual_for_storyboard(
        task_db,
        episode_id=int(episode_id),
        scene_id=scene_id,
        staging_text=staging_text,
    )
    if staging_import_body_ready(staging_text):
        upsert_workspace_scene_from_staging(
            task_db,
            episode_id=int(episode_id),
            scene_id=scene_id,
            staging_text=staging_text,
            scene_order=int(scene_order or 0) or None,
            name_source_text=guidance_text,
        )
        task_db.commit()
    scene = _find_active_scene_by_scene_no(
        task_db,
        episode_id=int(episode_id),
        scene_no=scene_id,
        scene_id=scene_id,
    )
    if scene is None:
        raise HTTPException(status_code=422, detail=f"STORYBOARD_SCENE_NOT_IMPORTED:{scene_id}")
    db_scene_id = int(getattr(scene, "id", 0) or 0)
    existing = _count_active_shots(task_db, db_scene_id)
    if existing > 0:
        mark_storyboard_generation_applied(
            task_db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene=scene,
            scene_marker=scene_id,
            shot_count=existing,
        )
        task_db.commit()
        return existing

    mark_storyboard_generation_started(
        task_db,
        project_id=int(project_id),
        episode_id=int(episode_id),
        scene=scene,
        scene_marker=scene_id,
    )
    task_db.commit()
    system_api_id = raw_payload.get("system_api_id")
    try:
        system_api_id = int(system_api_id) if system_api_id not in (None, "") else None
    except (TypeError, ValueError):
        system_api_id = None
    try:
        result = await execute_ai_generate_shots(
            scene_id=db_scene_id,
            req=AIShotGenRequest(
                function_name=str(raw_payload.get("function_name") or "script_analysis"),
                system_api_id=system_api_id,
            ),
            db=task_db,
            current_user=user_principal,
        )
    except HTTPException as exc:
        if int(getattr(exc, "status_code", 0) or 0) != 409:
            _persist_storyboard_step_failure(
                task_db,
                project_id=int(project_id),
                episode_id=int(episode_id),
                scene_marker=scene_id,
                exc=exc,
            )
            raise
        for _ in range(120):
            await asyncio.sleep(5)
            existing = _count_active_shots(task_db, db_scene_id)
            if existing > 0:
                mark_storyboard_generation_applied(
                    task_db,
                    project_id=int(project_id),
                    episode_id=int(episode_id),
                    scene_marker=scene_id,
                    shot_count=existing,
                )
                task_db.commit()
                return existing
        _persist_storyboard_step_failure(
            task_db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_marker=scene_id,
            exc=exc,
        )
        raise
    except Exception as exc:
        _persist_storyboard_step_failure(
            task_db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_marker=scene_id,
            exc=exc,
        )
        raise
    if isinstance(result, dict) and result.get("skipped_existing"):
        kept = int(result.get("existing_shot_count") or 0)
        mark_storyboard_generation_applied(
            task_db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_marker=scene_id,
            shot_count=kept,
        )
        task_db.commit()
        return kept
    rows = list((result or {}).get("content") or []) if isinstance(result, dict) else []
    if not rows:
        empty_exc = HTTPException(status_code=422, detail=f"STORYBOARD_EMPTY:{scene_id}")
        _persist_storyboard_step_failure(
            task_db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_marker=scene_id,
            exc=empty_exc,
        )
        raise empty_exc
    apply_scene_id = int((result or {}).get("remapped_scene_id") or db_scene_id) if isinstance(result, dict) else db_scene_id
    episode = task_db.query(EpisodeModel).filter(EpisodeModel.id == int(episode_id)).first()
    project = (
        task_db.query(ProjectModel).filter(ProjectModel.id == int(getattr(episode, "project_id", 0) or 0)).first()
        if episode is not None
        else None
    )
    scene_row = task_db.query(SceneModel).filter(SceneModel.id == apply_scene_id).first()
    if episode is None or project is None or scene_row is None:
        missing_exc = HTTPException(status_code=422, detail=f"STORYBOARD_SCENE_NOT_IMPORTED:{scene_id}")
        _persist_storyboard_step_failure(
            task_db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_marker=scene_id,
            exc=missing_exc,
        )
        raise missing_exc
    _import_scene_shot_rows_to_db(
        scene_id=apply_scene_id,
        db=task_db,
        scene=scene_row,
        episode=episode,
        project=project,
        shots_data=rows,
        replace_existing=False,
    )
    task_db.commit()
    written = _count_active_shots(task_db, apply_scene_id)
    if written <= 0:
        persist_exc = HTTPException(status_code=422, detail=f"STORYBOARD_NOT_PERSISTED:{scene_id}")
        _persist_storyboard_step_failure(
            task_db,
            project_id=int(project_id),
            episode_id=int(episode_id),
            scene_marker=scene_id,
            exc=persist_exc,
        )
        raise persist_exc
    mark_storyboard_generation_applied(
        task_db,
        project_id=int(project_id),
        episode_id=int(episode_id),
        scene=scene_row,
        scene_marker=scene_id,
        shot_count=written,
    )
    task_db.commit()
    return written


async def run_scene_subskill_pipeline(
    *,
    raw_payload: Dict[str, Any],
    current_user: User,
    db: Session,
    node_episode_id: int,
) -> Dict[str, Any]:
    """Drama then combat from scene-split; framing then staging after main-env splice."""
    script_text = str(raw_payload.get("text") or "").strip()
    start_group = resolve_subskill_start_group(raw_payload)
    explicit_start = payload_has_explicit_subskill_start(raw_payload)
    # Payload targets only. Do not scan the episode script for a single-scene
    # instruction; continue must fan out every unfinished scene.
    target_scene_ids = coerce_target_scene_ids_for_orchestration(raw_payload, "")
    logger.warning(
        "[scene_subskill_pipeline] start contract=%s post_env_steps=%s start_from=%s explicit=%s targets=%s",
        PIPELINE_CONTRACT_VERSION,
        [step for step, _ in SCENE_SUBSKILL_POST_ENV_STEPS],
        start_group,
        explicit_start,
        target_scene_ids,
    )
    tasks = build_scene_subskill_task_payloads(script_text)
    if not tasks:
        raise HTTPException(status_code=422, detail="SCENE_SUBSKILL_NO_SCENES")
    if target_scene_ids:
        tasks = filter_subskill_tasks_by_target_ids(tasks, target_scene_ids)
        if not tasks:
            raise HTTPException(
                status_code=422,
                detail=f"SCENE_SUBSKILL_TARGET_SCENE_NOT_FOUND:{','.join(target_scene_ids)}",
            )
    max_concurrency = resolve_user_batch_parallel_limit(
        getattr(current_user, "is_active", USER_ACTIVE_LEVEL_DEFAULT),
    )
    project_id = int(raw_payload.get("project_id") or 0)
    if project_id > 0:
        try:
            from app.services.script_analysis_flow.character_asset_brief import (
                collect_reused_character_name_keys,
            )

            reused_character_names = collect_reused_character_name_keys(
                db,
                project_id=project_id,
                episode_id=int(node_episode_id or 0),
            )
        except Exception as reuse_exc:
            logger.warning(
                "[scene_subskill_pipeline] failed to load reused characters: %s",
                reuse_exc,
            )
            _rollback_after_db_error(db, "load reused characters")
            reused_character_names = set()
        if reused_character_names:
            for task in tasks:
                scene_id = str(task.get("scene_id") or "")
                task["reused_character_names"] = sorted(reused_character_names)
                task["entity_token_brief"] = build_scene_entity_token_brief(
                    script_text,
                    scene_id,
                    str(task.get("scene_text") or ""),
                    reused_character_names=reused_character_names,
                )
    persist_map: Dict[str, Dict[str, str]] = {}
    pipeline_rows: Dict[str, Dict[str, str]] = {}
    fallback_scripts: List[str] = []
    if explicit_start and node_episode_id > 0:
        for task in tasks:
            scene_id = str(task.get("scene_id") or "").strip()
            if not scene_id:
                continue
            prepare_explicit_scene_subskill_rerun(
                db,
                project_id=project_id,
                episode_id=node_episode_id,
                scene_id=scene_id,
                start_group=start_group,
            )
        db.commit()
    if node_episode_id > 0:
        persist_map = load_scene_subskill_results_map(db, node_episode_id)
        if not explicit_start:
            pipeline_rows = _load_scene_pipeline_rows(
                db,
                project_id=project_id,
                episode_id=node_episode_id,
            )
            resume_episode = (
                db.query(Episode)
                .filter(Episode.id == int(node_episode_id), _active_episode_clause())
                .populate_existing()
                .first()
            )
            fallback_scripts = [
                load_stage1_output_text(db, node_episode_id, "scene_subskills"),
                str(getattr(resume_episode, "ai_scene_analysis_adaptation", "") or ""),
            ]
    resume_plans: Dict[str, SceneSubskillResume] = {}
    shot_markers = load_scene_markers_with_persisted_shots(db, node_episode_id) if node_episode_id > 0 else set()
    if not explicit_start:
        for task in tasks:
            scene_id = str(task.get("scene_id") or "").strip()
            node_row = _lookup_scene_pipeline_row(pipeline_rows, scene_id)
            raw_steps = lookup_persisted_scene_subskill_steps(persist_map, scene_id) or {}
            has_persisted_step = any(
                str(raw_steps.get(key) or "").strip()
                for key in ("drama", "combat", "layout", "framing", "staging")
            )
            persist_steps = (
                hydrate_persisted_subskill_steps(
                    scene_id,
                    raw_steps,
                    str((_lookup_scene_pipeline_row(pipeline_rows, scene_id) or {}).get("scene_block") or ""),
                    *fallback_scripts,
                )
                if has_persisted_step
                else raw_steps
            )
            persist_drama = str((persist_steps or {}).get("drama") or "")
            persist_combat = str((persist_steps or {}).get("combat") or "")
            needs_combat = _combat_route_needed(
                scene_id,
                str(task.get("special_analysis") or ""),
                persist_drama,
                persist_combat,
                str(node_row.get("scene_block") or ""),
                call_vfx=bool(task.get("call_vfx")),
                call_xian=bool(task.get("call_xian")),
            )
            plan = resolve_scene_subskill_resume(
                scene_id=scene_id,
                steps=persist_steps,
                pipeline_status=str(node_row.get("status") or ""),
                pipeline_scene_block=str(node_row.get("scene_block") or ""),
                failed_step=str(node_row.get("current_step") or ""),
                call_vfx=needs_combat or bool(task.get("call_vfx")),
                call_xian=bool(task.get("call_xian")),
                storyboard_ready=scene_id in shot_markers or scene_id.lower() in shot_markers,
            )
            if should_recover_framing_from_llm_log(plan, persist_drama):
                recovered = _recover_ready_framing_from_llm_log(
                    db,
                    project_id=int(project_id or 0),
                    scene_id=scene_id,
                )
                if recovered:
                    persist_scene_subskill_named_step(
                        db=db,
                        episode_id=int(node_episode_id),
                        scene_id=scene_id,
                        step_name="derived_framing",
                        result_text=recovered,
                    )
                    persist_steps["framing"] = recovered
                    plan = SceneSubskillResume(
                        start_group="staging",
                        current_block=recovered,
                        called=("drama", "derived_framing"),
                        skipped_reason="resume_staging_from_llm_log",
                    )
            resume_plans[scene_id] = plan
            resume_plans[scene_id.lower()] = plan
            logger.info(
                "[scene_subskill_pipeline] resume scene=%s from=%s reason=%s steps=%s drama=%s framing=%s",
                scene_id,
                plan.start_group,
                plan.skipped_reason,
                sorted(str(key) for key in (persist_steps or {}) if persist_steps.get(key)),
                persisted_subskill_step_usable("drama", persist_drama),
                persisted_subskill_step_usable("framing", str((persist_steps or {}).get("framing") or "")),
            )
    resume_step_name = {
        "drama": "drama",
        "combat": "combat",
        "layout": "world_layout",
        "framing": "derived_framing",
        "staging": "staging",
        "storyboard": "storyboard",
    }
    resume_step_label = {
        "drama": "文戏增强",
        "combat": "武戏增强",
        "layout": "物理编排",
        "framing": "拍摄编排",
        "staging": "建置与入戏",
        "storyboard": "分镜生成",
    }
    if project_id > 0 and node_episode_id > 0:
        queued_scene_ids: List[str] = []
        for task in tasks:
            scene_id = str(task.get("scene_id") or "").strip()
            if (
                explicit_start
                and target_scene_ids
                and not _task_matches_target_scene(task, target_scene_ids)
            ):
                continue
            plan = resume_plans.get(scene_id)
            if plan and plan.start_group == "done":
                continue
            start_name = str(
                getattr(plan, "start_group", "") or start_group or "drama"
            ).strip() or "drama"
            step_name = resume_step_name.get(start_name, "drama")
            # Rows are independent. Queue every scene that still has work;
            # only the scene that takes a concurrency slot is marked running.
            upsert_pipeline_node_status(
                db,
                project_id=project_id,
                episode_id=node_episode_id,
                script_id=f"episode:{node_episode_id}",
                node_name="scene_subskill_scene",
                scene_id=scene_id,
                status="queued",
                progress_percent=0.0,
                runtime_meta={
                    "business_event": "queued",
                    "current_step": step_name,
                    "current_step_label": resume_step_label.get(start_name, "文戏增强"),
                },
                error_code=None,
                error_message=None,
            )
            queued_scene_ids.append(scene_id)
        db.commit()
        logger.warning(
            "[scene_subskill_pipeline] fan-out scenes=%s ids=%s concurrency=%s",
            len(queued_scene_ids),
            queued_scene_ids,
            max_concurrency,
        )
    semaphore = asyncio.Semaphore(max(1, int(max_concurrency or 1)))
    leftover_tail = _extract_project_tail(script_text)
    tail_parts = {
        "aspect": _subskill_aspect_ratio_injection(script_text, db, project_id),
        "nameplate": _subskill_visual_backfill_injection(
            script_text,
            db,
            node_episode_id,
            keys=("nameplate_style",),
        ),
        "comprehensive": _subskill_visual_backfill_injection(
            script_text,
            db,
            node_episode_id,
            keys=("comprehensive_plot", "comprehensive_assets"),
        ),
        "director": _subskill_visual_backfill_injection(
            script_text,
            db,
            node_episode_id,
            keys=("director_style",),
        ),
        "leftover": leftover_tail,
    }
    user_principal = _snapshot_user_principal(current_user)
    env_catalog = []
    if project_id > 0:
        try:
            env_catalog = collect_project_main_environment_catalog(
                db,
                project_id=int(project_id),
                current_episode_id=int(node_episode_id or 0),
            )
        except Exception as catalog_exc:
            logger.warning("[scene_subskill_pipeline] failed to load env catalog: %s", catalog_exc)
            _rollback_after_db_error(db, "load env catalog")
    env_plan_task = asyncio.create_task(
        await_environment_planned_script(
            episode_id=int(node_episode_id or 0),
            explicit_text=str(raw_payload.get("environment_planned_text") or ""),
            project_id=int(project_id or 0),
            scene_ids=[str(task.get("scene_id") or "") for task in tasks],
            reuse_persisted=bool(explicit_start),
        )
    )

    async def _run_one(task: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        async with semaphore:
            scene_id = str(task.get("scene_id") or "")
            scene_resume = resume_plans.get(scene_id) or resume_plans.get(scene_id.lower())
            scene_start = scene_resume.start_group if scene_resume else start_group
            if scene_start == "done":
                done_block = str(
                    scene_resume.current_block if scene_resume else task.get("scene_block") or ""
                ).strip()
                project_id_done = int(raw_payload.get("project_id") or 0)
                if (
                    project_id_done > 0
                    and node_episode_id > 0
                    and staging_import_body_ready(done_block)
                ):
                    done_db = SessionLocal()
                    try:
                        upsert_pipeline_node_status(
                            done_db,
                            project_id=project_id_done,
                            episode_id=node_episode_id,
                            script_id=f"episode:{node_episode_id}",
                            node_name="scene_subskill_scene",
                            scene_id=scene_id,
                            status="success",
                            progress_percent=100.0,
                            runtime_meta={
                                "business_event": "completed",
                                "scene_block": done_block,
                                "called_subskills": list(scene_resume.called) if scene_resume else ["staging"],
                                "routes": task.get("routes") or {},
                            },
                        )
                        done_db.commit()
                    finally:
                        _release_db_connection(done_db)
                return int(task.get("scene_order") or 0), {
                    "scene_id": scene_id,
                    "scene_order": int(task.get("scene_order") or 0),
                    "scene_block": done_block,
                    "called_subskills": list(scene_resume.called) if scene_resume else [],
                    "routes": task.get("routes") or {},
                    "skipped": True,
                    "resume_from": "done",
                }
            task_db = SessionLocal()
            try:
                _raise_if_parent_task_cancelled()
                project_id = int(raw_payload.get("project_id") or 0)
                if project_id > 0 and node_episode_id > 0:
                    upsert_pipeline_node_status(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        script_id=f"episode:{node_episode_id}",
                        node_name="scene_subskill_scene",
                        scene_id=scene_id,
                        status="running",
                        progress_percent=5.0,
                        runtime_meta={"business_event": "started"},
                    )
                    task_db.commit()
                special = str(task.get("special_analysis") or "")
                raw_scene_block = str(task.get("scene_block") or "")
                persist_steps = lookup_persisted_scene_subskill_steps(persist_map, scene_id)
                resume_block = str(scene_resume.current_block or "").strip() if scene_resume else ""
                if resume_block:
                    current_block = resume_block
                else:
                    current_block = seed_scene_block_for_start(
                        start_group=scene_start,
                        raw_scene_block=raw_scene_block,
                        persist_steps=persist_steps,
                    )
                    logger.info(
                        "[scene_subskill_pipeline] seed scene=%s start=%s persist=%s chars=%s",
                        scene_id,
                        scene_start,
                        sorted(key for key in persist_steps if str(persist_steps.get(key) or "").strip()),
                        len(current_block),
                    )
                if special and special not in current_block:
                    current_block = "\n".join(part for part in (special, current_block) if part)
                called: List[str] = list(scene_resume.called) if scene_resume else []
                if scene_start == "storyboard":
                    shot_count = await _run_scene_storyboard_step(
                        task_db,
                        user_principal=user_principal,
                        raw_payload=raw_payload,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        scene_id=scene_id,
                        staging_text=str(
                            (scene_resume.current_block if scene_resume else "")
                            or task.get("scene_block")
                            or ""
                        ),
                        scene_order=int(task.get("scene_order") or 0),
                        guidance_text=str(
                            persist_steps.get("framing")
                            or persist_steps.get("drama")
                            or ""
                        ),
                    )
                    called.append("storyboard")
                    upsert_pipeline_node_status(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        script_id=f"episode:{node_episode_id}",
                        node_name="scene_subskill_scene",
                        scene_id=scene_id,
                        status="success",
                        progress_percent=100.0,
                        runtime_meta={
                            "business_event": "completed",
                            "current_step": "storyboard",
                            "current_step_label": "分镜生成",
                            "scene_block": str(scene_resume.current_block if scene_resume else ""),
                            "called_subskills": called,
                            "shot_count": int(shot_count or 0),
                        },
                    )
                    task_db.commit()
                    return int(task.get("scene_order") or 0), {
                        "scene_id": scene_id,
                        "scene_order": int(task.get("scene_order") or 0),
                        "scene_block": str(scene_resume.current_block if scene_resume else ""),
                        "called_subskills": called,
                        "routes": task.get("routes") or {},
                        "shot_count": int(shot_count or 0),
                    }
                call_vfx = bool(task.get("call_vfx"))
                call_xian = bool(task.get("call_xian"))
                if explicit_start:
                    await env_plan_task

                async def _run_enhance_step(prompt_file: str, step_name: str) -> None:
                    nonlocal current_block
                    current_block = strip_prior_derived_environment_sections(current_block)
                    _mark_scene_subskill_step(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        scene_id=scene_id,
                        step_name=step_name,
                        step_label=_subskill_action_label(prompt_file),
                    )
                    entity_brief = str(task.get("entity_token_brief") or "")
                    keep_audiovisual = step_name == "drama"
                    scene_input = _wrap_single_scene_input(
                        current_block,
                        _comprehensive_for_scene(
                            current_block,
                            str(task.get("comprehensive_info") or ""),
                        ),
                        _downstream_project_tail(
                            current_block,
                            entity_brief,
                            tail_parts,
                            keep_nameplate=keep_audiovisual,
                        ),
                        entity_brief,
                        keep_audiovisual=keep_audiovisual,
                    )
                    current_block = await _call_scene_subskill(
                        task_db=task_db,
                        current_user=user_principal,
                        base_payload=raw_payload,
                        prompt_file=prompt_file,
                        scene_input=scene_input,
                        scene_id=scene_id,
                        fallback_special=special,
                        previous_block=current_block,
                    )
                    if step_name in {"drama", "combat"}:
                        current_block = strip_prior_derived_environment_sections(current_block)
                    if step_name != "drama":
                        from app.services.audiovisual_ledger import strip_audiovisual_passthrough

                        current_block = strip_audiovisual_passthrough(current_block)
                    called.append(step_name)
                    persist_scene_subskill_named_step(
                        db=task_db,
                        episode_id=node_episode_id,
                        scene_id=scene_id,
                        step_name=step_name,
                        result_text=current_block,
                    )
                    _remember_scene_subskill_block(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        scene_id=scene_id,
                        scene_block=current_block,
                        step_name=step_name,
                        called=called,
                    )

                if scene_start not in {"combat", "layout", "framing", "staging", "storyboard"}:
                    await _run_enhance_step(DRAMA_PROMPT, "drama")
                    special = _special_block_from_text(current_block, scene_id) or special
                    call_vfx, call_xian = _routes_from_special_text(special, scene_id)
                    task["special_analysis"] = special
                    task["call_vfx"] = call_vfx
                    task["call_xian"] = call_xian
                    if special:
                        try:
                            parsed_routes = parse_special_scene_analysis_blocks(special)
                            for key, value in parsed_routes.items():
                                if str(key).strip().lower() == scene_id.lower():
                                    task["routes"] = value.get("routes") or {}
                                    break
                        except SceneMarkerParseError:
                            pass
                    if not special:
                        raise HTTPException(
                            status_code=422,
                            detail=f"SCENE_SUBSKILL_ROUTING_MISSING:{scene_id}",
                        )
                else:
                    special = special or _special_block_from_text(current_block, scene_id)
                    routed_vfx, routed_xian = _routes_from_special_text(special, scene_id)
                    if routed_vfx or routed_xian:
                        call_vfx, call_xian = routed_vfx, routed_xian
                if scene_start == "combat":
                    special = special or _special_block_from_text(current_block, scene_id)
                    if not call_vfx and not call_xian:
                        call_vfx, call_xian = _routes_from_special_text(
                            special or current_block,
                            scene_id,
                        )
                if scene_start not in {"layout", "framing", "staging"}:
                    run_combat = bool(
                        call_vfx
                        or call_xian
                        or scene_start == "combat"
                        or _combat_route_needed(scene_id, special, current_block)
                    )
                    logger.info(
                        "[scene_subskill_pipeline] combat_gate scene=%s start=%s vfx=%s xian=%s run=%s",
                        scene_id,
                        scene_start,
                        call_vfx,
                        call_xian,
                        run_combat,
                    )
                    if run_combat:
                        await _run_enhance_step(COMBAT_PROMPT, "combat")

                env_script = ""
                if scene_start == "staging":
                    try:
                        env_script = load_environment_planned_script(
                            task_db, int(node_episode_id or 0)
                        )
                    except Exception:
                        env_script = ""
                    if not str(env_script or "").strip():
                        env_script = await env_plan_task
                else:
                    if not env_plan_task.done():
                        _mark_scene_subskill_step(
                            task_db,
                            project_id=project_id,
                            episode_id=node_episode_id,
                            scene_id=scene_id,
                            step_name="wait_env",
                            step_label="等待主环境注入",
                        )
                    env_script = await env_plan_task
                env_scene = resolve_env_scene_for_staging(
                    env_script,
                    scene_id,
                    env_catalog,
                )
                name_source_text = current_block
                current_block = await _run_derived_framing_then_staging(
                    task_db=task_db,
                    user_principal=user_principal,
                    raw_payload=raw_payload,
                    project_id=project_id,
                    episode_id=node_episode_id,
                    scene_id=scene_id,
                    special=special,
                    comprehensive_info=str(task.get("comprehensive_info") or ""),
                    project_tail="",
                    tail_parts=tail_parts,
                    env_script=env_script,
                    env_scene=env_scene,
                    enhance_block=current_block,
                    env_catalog=env_catalog,
                    called=called,
                    skip_framing=scene_start == "staging",
                    skip_layout=scene_start == "framing" and "【全场调度】" in str(current_block or ""),
                    entity_token_brief=str(task.get("entity_token_brief") or ""),
                    reused_character_names=list(task.get("reused_character_names") or []),
                )
                current_block = assert_staging_output_complete(current_block, scene_id)
                _raise_if_parent_task_cancelled()
                if project_id > 0 and node_episode_id > 0:
                    workspace_import = {}
                    try:
                        workspace_import = upsert_workspace_scene_from_staging(
                            task_db,
                            episode_id=node_episode_id,
                            scene_id=scene_id,
                            staging_text=current_block,
                            scene_order=int(task.get("scene_order") or 0) or None,
                            name_source_text=name_source_text,
                        )
                    except Exception as import_exc:
                        logger.warning(
                            "[scene_subskill] workspace scene import failed scene_id=%s err=%s",
                            scene_id,
                            import_exc,
                        )
                    upsert_pipeline_node_status(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        script_id=f"episode:{node_episode_id}",
                        node_name="scene_subskill_scene",
                        scene_id=scene_id,
                        status="success",
                        progress_percent=100.0,
                        runtime_meta={
                            "business_event": "completed",
                            "scene_block": current_block,
                            "called_subskills": called,
                            "routes": task.get("routes") or {},
                            "workspace_import": workspace_import,
                        },
                    )
                    task_db.commit()
                return int(task.get("scene_order") or 0), {
                    "scene_id": scene_id,
                    "scene_order": int(task.get("scene_order") or 0),
                    "scene_block": current_block,
                    "called_subskills": called,
                    "routes": task.get("routes") or {},
                }
            except (asyncio.CancelledError, SceneSubskillCancelled):
                project_id = int(raw_payload.get("project_id") or 0)
                if project_id > 0 and node_episode_id > 0:
                    _commit_scene_subskill_status(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        scene_id=scene_id,
                        status="failed",
                        progress_percent=100.0,
                        runtime_meta={
                            "business_event": "cancelled",
                            "business_reason": "任务被取消，已退出进行中状态",
                        },
                        error_code="SCENE_SUBSKILL_CANCELLED",
                        error_message="scene subskill cancelled",
                    )
                raise
            except Exception as exc:
                try:
                    task_db.rollback()
                except Exception:
                    pass
                project_id = int(raw_payload.get("project_id") or 0)
                timed_out = is_timeout_like_error(exc)
                error_text = _exception_detail_text(exc).strip() or str(exc)
                called_now = locals().get("called") if isinstance(locals().get("called"), list) else []
                scene_block_now = str(locals().get("current_block") or task.get("scene_block") or "")
                asset_gate = "STAGING_ENVIRONMENT_ASSET_" in error_text.upper()
                # ``called`` lists steps that already finished. The cell that
                # was running is the current_step written before the LLM call.
                marked_step = ""
                if project_id > 0 and node_episode_id > 0:
                    try:
                        existing_node = (
                            task_db.query(ScriptProgressPipelineNode)
                            .filter(
                                ScriptProgressPipelineNode.project_id == project_id,
                                ScriptProgressPipelineNode.episode_id == node_episode_id,
                                ScriptProgressPipelineNode.node_name == "scene_subskill_scene",
                                ScriptProgressPipelineNode.scene_id == scene_id,
                            )
                            .first()
                        )
                        existing_meta = (
                            existing_node.runtime_meta
                            if existing_node is not None
                            and isinstance(getattr(existing_node, "runtime_meta", None), dict)
                            else {}
                        )
                        marked_step = str(existing_meta.get("current_step") or "").strip()
                    except Exception:
                        logger.exception(
                            "[scene_subskill_pipeline] failed to read current step scene=%s",
                            scene_id,
                        )
                        try:
                            task_db.rollback()
                        except Exception:
                            pass
                current_step = scene_failure_current_step(
                    marked_step=marked_step,
                    called=called_now,
                    asset_gate=asset_gate,
                )
                if project_id > 0 and node_episode_id > 0 and is_environment_asset_wait_error(exc):
                    upsert_pipeline_node_status(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        script_id=f"episode:{node_episode_id}",
                        node_name="scene_subskill_scene",
                        scene_id=scene_id,
                        status="running",
                        progress_percent=70.0,
                        runtime_meta={
                            "business_event": "waiting",
                            "business_reason": "等待环境资产四宫格",
                            "current_step": "wait_env_asset",
                            "current_step_label": "等待环境资产四宫格",
                            "scene_block": scene_block_now,
                            "called_subskills": called_now,
                        },
                        error_code=None,
                        error_message=None,
                    )
                    task_db.commit()
                    return int(task.get("scene_order") or 0), {
                        "scene_id": scene_id,
                        "scene_order": int(task.get("scene_order") or 0),
                        "scene_block": scene_block_now,
                        "called_subskills": called_now,
                        "routes": task.get("routes") or {},
                        "failed": False,
                        "waiting_asset": True,
                        "timed_out": False,
                        "error": "",
                    }
                if project_id > 0 and node_episode_id > 0:
                    _commit_scene_subskill_status(
                        task_db,
                        project_id=project_id,
                        episode_id=node_episode_id,
                        scene_id=scene_id,
                        status="failed",
                        progress_percent=100.0,
                        runtime_meta={
                            "business_event": "timeout" if timed_out else "failed",
                            "business_reason": _scene_subskill_failure_reason(exc),
                            "scene_block": scene_block_now,
                            "current_step": current_step,
                            "called_subskills": called_now,
                        },
                        error_code="SCENE_SUBSKILL_TIMEOUT" if timed_out else "SCENE_SUBSKILL_SCENE_FAILED",
                        error_message=error_text,
                    )
                return int(task.get("scene_order") or 0), {
                    "scene_id": scene_id,
                    "scene_order": int(task.get("scene_order") or 0),
                    "scene_block": scene_block_now,
                    "called_subskills": called_now,
                    "routes": task.get("routes") or {},
                    "failed": True,
                    "timed_out": timed_out,
                    "error": error_text,
                }
            finally:
                _release_db_connection(task_db)

    try:
        results = list(await asyncio.gather(*(_run_one(task) for task in tasks)))
        timeout_retry_tasks = [
            task for task, (_order, item) in zip(tasks, results)
            if isinstance(item, dict) and item.get("timed_out")
        ]
        if timeout_retry_tasks:
            logger.warning(
                "[scene_subskill_pipeline] retrying timed-out scenes once count=%s ids=%s",
                len(timeout_retry_tasks),
                [str(task.get("scene_id") or "") for task in timeout_retry_tasks],
            )
            refresh_db = SessionLocal()
            try:
                persist_map = load_scene_subskill_results_map(refresh_db, node_episode_id)
                pipeline_rows = _load_scene_pipeline_rows(
                    refresh_db,
                    project_id=project_id,
                    episode_id=node_episode_id,
                )
                shot_markers = load_scene_markers_with_persisted_shots(refresh_db, node_episode_id)
            finally:
                _release_db_connection(refresh_db)
            for task in timeout_retry_tasks:
                scene_id = str(task.get("scene_id") or "").strip()
                node_row = _lookup_scene_pipeline_row(pipeline_rows, scene_id)
                plan = resolve_scene_subskill_resume(
                    scene_id=scene_id,
                    steps=lookup_persisted_scene_subskill_steps(persist_map, scene_id),
                    pipeline_status=str(node_row.get("status") or ""),
                    pipeline_scene_block=str(node_row.get("scene_block") or ""),
                    failed_step=str(node_row.get("current_step") or ""),
                    call_vfx=bool(task.get("call_vfx")),
                    call_xian=bool(task.get("call_xian")),
                    storyboard_ready=scene_id in shot_markers or scene_id.lower() in shot_markers,
                )
                resume_plans[scene_id] = plan
                resume_plans[scene_id.lower()] = plan
            retry_results = await asyncio.gather(*(_run_one(task) for task in timeout_retry_tasks))
            retry_by_id = {
                str(item.get("scene_id") or "").strip().lower(): (order, item)
                for order, item in retry_results
                if isinstance(item, dict)
            }
            next_results = []
            for task, pair in zip(tasks, results):
                sid = str(task.get("scene_id") or "").strip().lower()
                next_results.append(retry_by_id.get(sid) or pair)
            results = next_results
    finally:
        if not env_plan_task.done():
            env_plan_task.cancel()
    ordered = [item for _, item in sorted(results, key=lambda pair: pair[0])]
    comprehensive = str(tasks[0].get("comprehensive_info") or "").strip()
    aggregate_parts = [SCENES_BLOCK_START_TOKEN]
    if comprehensive:
        aggregate_parts.append(comprehensive)
    aggregate_parts.extend(str(item.get("scene_block") or "").strip() for item in ordered)
    aggregate_parts.append(SCENES_BLOCK_END_TOKEN)
    aggregate_text = "\n".join(part for part in aggregate_parts if part)

    if node_episode_id > 0:
        # The request session stays open while each scene writes 建置 on its own
        # session. expire_on_commit is off, so this identity map still holds the
        # pre-rerun stage outputs. Commit and expire before the final write, or
        # that write puts the old 建置稿 back over the one just saved.
        try:
            db.commit()
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass
        expire_all = getattr(db, "expire_all", None)
        if callable(expire_all):
            expire_all()
        episode = (
            db.query(Episode)
            .filter(Episode.id == int(node_episode_id), _active_episode_clause())
            .populate_existing()
            .first()
        )
        if episode is not None:
            persist_text = aggregate_text
            if target_scene_ids:
                base_script = str(getattr(episode, "ai_scene_analysis_adaptation", "") or "").strip()
                if not base_script:
                    base_script = load_environment_planned_script(db, int(node_episode_id)) or script_text
                persist_text = merge_scene_blocks_into_script(base_script, ordered)
            backfill_obj = extract_project_visual_backfill_object(
                load_stage1_output_text(db, int(node_episode_id), "project_visual_backfill")
            ) or extract_project_visual_backfill_object(script_text)
            if backfill_obj:
                persist_text = merge_project_visual_backfill_into_result_text(
                    persist_text,
                    backfill_obj,
                )
            persist_script_optimization_stage(
                db=db,
                episode=episode,
                result_content=persist_text,
                node_output_key="scene_subskills",
            )
            _ingest_derived_environments_after_framing(
                db,
                project_id=int(raw_payload.get("project_id") or 0),
                episode_id=int(node_episode_id),
                scene_text=persist_text,
                phase="after_all_scenes",
            )
            aggregate_text = persist_text

    failed_ids = [
        str(item.get("scene_id") or "").strip()
        for item in ordered
        if item.get("failed") and str(item.get("scene_id") or "").strip()
    ]
    waiting_ids = [
        str(item.get("scene_id") or "").strip()
        for item in ordered
        if item.get("waiting_asset") and str(item.get("scene_id") or "").strip()
    ]
    logger.info(
        "[scene_subskill_pipeline] completed scenes=%s failed=%s waiting_asset=%s concurrency=%s episode_id=%s",
        len(ordered),
        failed_ids,
        waiting_ids,
        max_concurrency,
        node_episode_id,
    )
    return {
        "content": aggregate_text,
        "adapted_script": aggregate_text,
        "per_scene_parallel": True,
        "per_scene_outputs": ordered,
        "scene_count": len(ordered),
        "partial_failure": bool(failed_ids),
        "failed_scene_ids": failed_ids,
        "waiting_scene_ids": waiting_ids,
    }
