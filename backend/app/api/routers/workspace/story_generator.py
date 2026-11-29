# -*- coding: utf-8 -*-
"""Story-generator / market-intel workspace section routes."""
from __future__ import annotations

from app.api.routers.workspace import shared as _shared

router = _shared.router
globals().update(
    {
        k: v
        for k, v in vars(_shared).items()
        if k
        not in {
            "__name__",
            "__file__",
            "__package__",
            "__loader__",
            "__spec__",
            "__doc__",
            "__builtins__",
        }
    }
)

@router.post("/projects/{project_id}/story_generator/global", response_model=ProjectOut)
async def generate_project_story_dna_global(
    project_id: int,
    req: "StoryGeneratorRequest",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    async_mode: str = Query("0"),
):
    if async_mode == "1":
        tid = _submit_async(generate_project_story_dna_global, user_id=current_user.id,
                            kind="story_dna_global", project_id=project_id, req=req, async_mode="0")
        return JSONResponse({"task_id": tid, "async": True})
    project = _require_project_access(db, project_id, current_user)

    gi_existing = dict(project.global_info or {})

    # Force global mode for this endpoint
    episodes_count = req.episodes_count
    if not episodes_count or int(episodes_count) <= 0:
        raise HTTPException(status_code=400, detail="episodes_count is required")

    # Prefer request payload (latest UI state), fall back to saved global_info.
    script_title = (req.script_title or gi_existing.get("script_title") or "").strip()
    project_type = (getattr(req, "type", None) or gi_existing.get("type") or "").strip()
    language = (req.language or gi_existing.get("language") or "").strip()
    base_positioning = (req.base_positioning or gi_existing.get("base_positioning") or "").strip()
    global_style = (req.Global_Style or gi_existing.get("Global_Style") or gi_existing.get("global_style") or "").strip()
    generator_kind = _normalize_generator_kind(req.generator_kind) or "story"

    from app.services.script_mode_helpers import resolve_global_story_framework_prompt  # noqa: E402

    script_mode_for_framework = (getattr(req, "script_mode", None) or "").strip()
    if generator_kind == "promo":
        prompt_filename = "promo_generator_global.txt"
    else:
        prompt_filename = resolve_global_story_framework_prompt(script_mode_for_framework)

    try:
        sys_prompt = _resolve_prompt_text(prompt_filename)
    except FileNotFoundError:
        logger.error("Story generator prompt not found: %s", prompt_filename)
        raise HTTPException(status_code=404, detail=f"Prompt file '{prompt_filename}' not found.")

    user_id = int(current_user.id)
    project_title = str(project.title or "").strip()
    literal_input_title = script_title or project_title

    title_policy_block = (
        "Script Title Generation Policy (Hard Constraint):\n"
        f"- Project title (reference only, do NOT copy literally): {project_title}\n"
        f"- Input script title hint (reference only): {script_title or '(empty)'}\n"
        "- You MUST coin an artistic, euphonic, poster-ready script title that fits this story's theme, core image, and tone.\n"
        "- The title must sound like a real film/drama name (e.g. 暗潮工牌 / 隐秘的角落), NOT a plot synopsis, genre label, or project codename.\n"
        "- Prefer 2–6 Chinese characters (or 1–5 English words if Language is English); readable aloud; metaphorical, not spoiler-y.\n"
        "- In THINKING, list 2–3 candidates and pick one with #片名理据:意象=…｜剧情锚=…｜好听=…｜不泄=…\n"
        "- In §0, keep the same #片名理据 tag after Script Title.\n"
        "- The final Script Title MUST NOT be identical to the project title or the input hint above.\n"
        "- Avoid generic placeholders like 'Untitled', 'Project Title', or 'Episode N'.\n"
        "- Forbidden: Type/genre suffixes (悬疑/言情/穿越记), production-format words (实拍/真人剧/Live Action), "
        "generic padding (纪事/传奇/风云/之战/物语), 角色名+的故事, ending/villain spoilers.\n"
        "- Inside [STORY_DNA_OUTPUT_START]…[STORY_DNA_OUTPUT_END], output a dedicated machine-parseable line: [SCRIPT_TITLE:{title}]\n"
        "- Then also keep the human label: Script Title:{title} · Type:… · Language:…\n"
        "- Do NOT append production-format words (实拍/真人剧/Live Action/Type labels) to the title.\n"
        "- Truncatable markers (hard): wrap Part 1 in [STORY_DNA_THINKING_START]…[STORY_DNA_THINKING_END]; "
        "wrap §0–§9 formal Story DNA in [STORY_DNA_OUTPUT_START]…[STORY_DNA_OUTPUT_END]. "
        "Do not echo the INPUT block into OUTPUT.\n\n"
    )

    from app.services.project_season import format_project_season_prompt  # noqa: E402
    from app.services.script_mode_helpers import (  # noqa: E402
        build_emotion_driven_episode_coverage_block,
        build_story_episode_coverage_block,
        emotion_driven_episode_fill_system,
        is_emotion_driven_script_mode,
        is_global_story_framework_prompt,
    )
    from app.services.series_ip_mode import (  # noqa: E402
        build_series_ip_global_prompt_block,
        is_series_ip_script_mode,
    )

    script_mode_for_ip = script_mode_for_framework
    series_ip = is_series_ip_script_mode(script_mode_for_ip)
    emotion_driven = is_emotion_driven_script_mode(script_mode_for_ip)
    from app.services.story_generator_llm import (  # noqa: E402
        format_outline_registry_block,
        prefill_source_for_outline,
    )

    outline_source = prefill_source_for_outline(req, gi_existing)
    registry_block = format_outline_registry_block(outline_source)
    if generator_kind != "promo":
        sys_prompt = f"{sys_prompt.rstrip()}\n\n{registry_block}\n"
    series_ip_global_block = build_series_ip_global_prompt_block() if series_ip else ""
    if series_ip:
        episode_coverage_block = ""
    elif emotion_driven:
        episode_coverage_block = build_emotion_driven_episode_coverage_block(episodes_count)
    else:
        episode_coverage_block = build_story_episode_coverage_block(episodes_count)
    user_prompt = (
        f"{series_ip_global_block}"
        + wrap_story_dna_input_block(
        f"Mode: global\n"
        f"Project Title: {project_title}\n"
        f"Note: Project Overview / Basic Information and Character Canon may be empty; do not fail, infer sensible defaults and continue.\n"
        f"\n"
        f"{title_policy_block}"
        f"[Project Overview / Basic Information]\n"
        f"Script Title: {script_title}\n"
        f"Type: {project_type}\n"
        f"Language: {language}\n"
        f"Base Positioning: {base_positioning}\n"
        f"Global Style: {global_style}\n"
        f"\n"
        f"{format_project_season_prompt(getattr(req, 'season_occurrence', None), gi_existing)}\n"
        f"Episodes Count: {int(episodes_count)}\n"
        f"{episode_coverage_block}"
        f"Episode Duration (minutes): {_resolve_episode_duration_minutes(getattr(req, 'episode_duration_minutes', None))}\n"
        f"Script Mode: {(getattr(req, 'script_mode', None) or '').strip()}\n"
        f"Target Audience: {(getattr(req, 'target_audience', None) or '').strip()}\n"
        f"\n"
        f"{format_story_creative_input_block(outline_source)}\n"
        f"\n{registry_block}\n"
        )
    )

    if bool(getattr(req, "check_episode_outlines", False)) and (generator_kind == "promo" or series_ip):
        raise HTTPException(status_code=400, detail="分集检查只用于分集大纲。")
    check_outlines = bool(getattr(req, "check_episode_outlines", False))
    outline_for_check = ""
    if check_outlines:
        from app.services.story_episode_coverage import (  # noqa: E402
            complete_episode_blocks,
            drop_incomplete_episode_tail,
            episode_blocks_need_sort,
            missing_episode_numbers,
            order_episode_blocks,
        )

        outline_for_check = drop_incomplete_episode_tail(
            str(getattr(req, "existing_outline_md", None) or gi_existing.get("story_dna_global_md") or "")
        )
        reordered_outline = episode_blocks_need_sort(outline_for_check)
        if reordered_outline:
            outline_for_check = order_episode_blocks(outline_for_check)
        if not complete_episode_blocks(outline_for_check):
            raise HTTPException(status_code=400, detail="分集大纲里没有已闭合的集，请先生成分集大纲。")
        if not missing_episode_numbers(outline_for_check, int(episodes_count)):
            if reordered_outline:
                project = db.merge(project)
                gi = dict(project.global_info or {})
                gi["story_dna_global_md"] = outline_for_check
                gi["story_dna_global_updated_at"] = now_bj_iso()
                project.global_info = gi
                db.add(project)
                db.commit()
                db.refresh(project)
                from app.core.persist_version import (  # noqa: E402
                    STORY_OUTLINE_PERSISTED_AT,
                    safe_stamp_project_persisted_at,
                )

                safe_stamp_project_persisted_at(db, project, STORY_OUTLINE_PERSISTED_AT)
            try:
                project.cover_image = get_project_cover_image(db, project.id)
            except Exception:
                project.cover_image = None
            try:
                project.aspectRatio = project.global_info.get("aspectRatio") if project.global_info else None
            except Exception:
                project.aspectRatio = None
            return project

    if generator_kind == "promo":
        story_log_action = "宣传片框架"
    elif series_ip:
        story_log_action = "全剧信息"
    elif check_outlines:
        story_log_action = "分集检查"
    else:
        story_log_action = "分集大纲"
    llm_config = _resolve_story_generator_script_analysis_llm_config(
        db,
        user_id,
        function_name=(getattr(req, "function_name", None) or "script_analysis"),
        system_api_id=getattr(req, "system_api_id", None),
        context="generate_project_story_dna_global",
        project_global_info=project.global_info,
        user_name=getattr(current_user, "username", None),
        project_id=project_id,
        action_name=story_log_action,
    )
    if not llm_config or not (llm_config.get("api_key") or "").strip():
        raise HTTPException(status_code=400, detail="No valid LLM API key configured in active settings")

    reference_plot_block = ""
    if generator_kind != "promo":
        from app.services.reference_plot_keywords import prepare_reference_plot_submission

        outline_keyword_source = format_story_creative_input_block(outline_source)
        if series_ip:
            outline_keyword_source = "这一次写全剧信息，不拆成各集。关键字服务整体逻辑。\n" + outline_keyword_source
        reference_plot_block, llm_config, _outline_keywords = await prepare_reference_plot_submission(
            db=db,
            user_id=user_id,
            llm_config=llm_config,
            stage="outline",
            source_text=outline_keyword_source,
            billing_item="story_dna_reference_keywords",
        )
        if reference_plot_block:
            user_prompt = f"{user_prompt.rstrip()}\n\n{reference_plot_block}\n"

    occupancy_block = ""
    if generator_kind != "promo":
        try:
            from app.services.space_occupancy_continuity import (  # noqa: E402
                build_outline_occupancy_injection,
            )

            occupancy_block = build_outline_occupancy_injection(db, int(project_id))
        except Exception as occupancy_exc:
            logger.warning("[story_generator] occupancy reference skipped: %s", occupancy_exc)
            occupancy_block = ""
    if occupancy_block:
        user_prompt = f"{user_prompt.rstrip()}\n\n{occupancy_block}\n"
    fill_reference_block = "\n\n".join(
        part for part in (reference_plot_block, occupancy_block) if str(part or "").strip()
    )

    resume_md = None
    if check_outlines:
        resume_md = outline_for_check
    elif getattr(req, "resume_episode_outlines", False) and generator_kind != "promo" and not series_ip:
        from app.services.story_episode_coverage import (  # noqa: E402
            complete_episode_blocks,
            drop_incomplete_episode_tail,
            missing_episode_numbers,
        )

        candidate = drop_incomplete_episode_tail(str(gi_existing.get("story_dna_global_md") or ""))
        if complete_episode_blocks(candidate) and missing_episode_numbers(candidate, int(episodes_count)):
            resume_md = candidate

    provider = llm_config.get("provider") if llm_config else None
    model = llm_config.get("model") if llm_config else None
    reservation_tx = None
    if resume_md is None and billing_service.is_token_pricing(db, "llm_chat", provider, model):
        est = billing_service.estimate_reserve_tokens_from_messages(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        reservation_tx = billing_service.reserve_credits(
            db,
            user_id,
            "llm_chat",
            provider,
            model,
            {
                "item": "story_generator_global",
                "estimation_method": "prompt_tokens_ratio",
                "estimated_output_ratio": billing_service.RESERVE_OUTPUT_RATIO,
                "input_tokens": est.get("input_tokens", 0),
                "output_tokens": est.get("output_tokens", 0),
                "total_tokens": est.get("total_tokens", 0),
            },
        )
    elif resume_md is None:
        billing_service.check_balance(db, current_user.id, "llm_chat", provider, model)

    _release_db_connection(db, "generate_project_story_dna_global_llm_call")

    fill_usage: dict = {}
    try:
        if resume_md is not None:
            from app.services.story_episode_coverage import (  # noqa: E402
                ensure_story_episode_blocks,
                merge_usage,
            )

            generated_md, fill_usage = await ensure_story_episode_blocks(
                resume_md,
                episodes_count=int(episodes_count),
                llm_config=llm_config,
                user_id=user_id,
                fill_system=emotion_driven_episode_fill_system() if emotion_driven else None,
                registry_block=registry_block,
                reference_block=fill_reference_block,
                framework_block=format_story_creative_input_block(outline_source),
                source_user_prompt=user_prompt,
                source_system=sys_prompt,
            )
            generated_payload = {"content": generated_md, "usage": fill_usage}
            fill_usage = merge_usage({}, fill_usage)
        else:
            generated_payload = await generate_markdown_with_retry(
            user_prompt=user_prompt,
            sys_prompt=sys_prompt,
            llm_config=llm_config,
            strict_markdown=False,
            require_h1=False,
            return_meta=True,
            keep_truncated=not series_ip,
            continue_on_incomplete=is_global_story_framework_prompt(prompt_filename),
        )
        generated_md = str((generated_payload or {}).get("content") or "").strip()
        if resume_md is None and generated_md and not series_ip:
            from app.services.story_episode_coverage import (  # noqa: E402
                ensure_story_episode_blocks,
                merge_usage,
            )

            generated_md, fill_usage = await ensure_story_episode_blocks(
                generated_md,
                episodes_count=int(episodes_count),
                llm_config=llm_config,
                user_id=user_id,
                fill_system=emotion_driven_episode_fill_system() if emotion_driven else None,
                registry_block=registry_block,
                reference_block=fill_reference_block,
                framework_block=format_story_creative_input_block(outline_source),
                source_user_prompt=user_prompt,
                source_system=sys_prompt,
            )
            fill_usage = merge_usage({}, fill_usage)
    except Exception as e:
        from app.services.story_episode_coverage import OutlineNotDone  # noqa: E402

        if reservation_tx:
            billing_service.cancel_reservation(db, _reservation_tx_id(reservation_tx), str(e))
        if isinstance(e, OutlineNotDone):
            raise HTTPException(status_code=422, detail=str(e)) from e
        raise
    from app.services.task_manager import abort_if_current_task_canceled  # noqa: E402

    try:
        abort_if_current_task_canceled()
    except RuntimeError:
        if reservation_tx:
            billing_service.cancel_reservation(db, _reservation_tx_id(reservation_tx), "已强制停止")
        raise
    usage = (generated_payload or {}).get("usage") if isinstance(generated_payload, dict) else {}
    if not generated_md:
        raise HTTPException(status_code=500, detail="LLM returned empty content")

    dna_view = extract_story_dna_output_for_validation(generated_md)
    generated_md = normalize_story_dna_markdown_for_persist(generated_md)
    logger.info(
        "[generate_project_story_dna_global] story_dna_markers had_output=%s had_thinking=%s "
        "truncated_thinking=%s persist_len=%s output_len=%s thinking_len=%s",
        bool(dna_view.get("had_output_markers")),
        bool(dna_view.get("had_thinking_markers")),
        bool(dna_view.get("truncated_thinking")),
        len(generated_md),
        len(str(dna_view.get("content") or "")),
        len(str(dna_view.get("thinking") or "")),
    )

    generated_script_title = _strip_stacked_production_title_suffixes(
        _extract_script_title_from_story_dna_markdown(
            str(dna_view.get("content") or generated_md)
        )
    )
    if not generated_script_title:
        generated_script_title = _build_non_literal_script_title(
            seed_title=literal_input_title,
            project_type=project_type,
            global_style=global_style,
            base_positioning=base_positioning,
        )
    literal_input_title_clean = _strip_stacked_production_title_suffixes(literal_input_title)
    if _normalize_title_for_compare(generated_script_title) == _normalize_title_for_compare(literal_input_title_clean):
        generated_script_title = _build_non_literal_script_title(
            seed_title=generated_script_title,
            project_type=project_type,
            global_style=global_style,
            base_positioning=base_positioning,
        )
    generated_script_title = _strip_stacked_production_title_suffixes(generated_script_title)

    if fill_usage:
        from app.services.story_episode_coverage import merge_usage  # noqa: E402

        usage = merge_usage(usage, fill_usage)
    if not usage:
        usage = billing_service.estimate_input_output_tokens_from_messages(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
                {"role": "assistant", "content": generated_md},
            ],
            output_ratio=1.0,
        )
    settle_details = {
        "item": "promo_generator_global" if generator_kind == "promo" else "story_generator_global",
        "prompt_tokens": int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0),
        "completion_tokens": int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0),
        "total_tokens": int(
            usage.get(
                "total_tokens",
                int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
                + int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0),
            )
            or 0
        ),
    }
    settle_details["input_tokens"] = settle_details["prompt_tokens"]
    settle_details["output_tokens"] = settle_details["completion_tokens"]
    _apply_llm_routing_to_billing_details(settle_details, generated_payload)

    if reservation_tx:
        billing_service.settle_reservation(db, _reservation_tx_id(reservation_tx), settle_details)
    else:
        billing_service.deduct_credits(db, user_id, "llm_chat", provider, model, settle_details)

    # Persist both output and the inputs that produced it.
    # This ensures a successful generation is durable across refresh even
    # if the user doesn't click the separate "Save Changes" button.
    from app.schemas.episode_requests import story_generator_payload  # noqa: E402

    story_input = story_generator_payload(req)
    from app.services.story_generator_llm import keep_saved_registry_fields  # noqa: E402

    fresh_project = db.query(Project).filter(Project.id == int(project_id)).first()
    if fresh_project is not None:
        project = fresh_project
    story_input = keep_saved_registry_fields(
        story_input,
        (project.global_info or {}).get("story_generator_global_input"),
    )
    story_input["mode"] = "global"
    generator_kind = _normalize_generator_kind(story_input.get("generator_kind") or req.generator_kind) or "story"
    story_input["generator_kind"] = generator_kind
    generator_kind = _normalize_generator_kind(story_input.get("generator_kind") or req.generator_kind) or "story"
    story_input["generator_kind"] = generator_kind
    story_input["generator_kind"] = generator_kind

    now_iso = now_bj_iso()
    project = db.merge(project)
    gi = dict(project.global_info or {})
    if generator_kind == "promo":
        gi["promo_generator_input"] = story_input
        gi["promo_generator_input_updated_at"] = now_iso
        gi["promo_dna_global_md"] = generated_md
        gi["promo_dna_global_updated_at"] = now_iso
    else:
        gi["story_generator_global_input"] = story_input
        gi["story_dna_global_md"] = generated_md
        gi["story_dna_global_updated_at"] = now_iso
    if generated_script_title:
        gi["script_title"] = generated_script_title
        basic_info = gi.get("basic_information") if isinstance(gi.get("basic_information"), dict) else {}
        basic_info = dict(basic_info)
        basic_info["script_title"] = generated_script_title
        gi["basic_information"] = basic_info
    project.global_info = gi

    db.add(project)
    db.commit()
    db.refresh(project)
    if generator_kind != "promo":
        from app.core.persist_version import (  # noqa: E402
            STORY_OUTLINE_PERSISTED_AT,
            safe_stamp_project_persisted_at,
        )

        safe_stamp_project_persisted_at(db, project, STORY_OUTLINE_PERSISTED_AT)

    # Populate response aliases to match other endpoints
    try:
        project.cover_image = get_project_cover_image(db, project.id)
    except Exception:
        project.cover_image = None
    try:
        project.aspectRatio = project.global_info.get('aspectRatio') if project.global_info else None
    except Exception:
        project.aspectRatio = None
    return project


@router.put("/projects/{project_id}/story_generator/global/input", response_model=ProjectOut)
def save_project_story_generator_global_input(
    project_id: int,
    req: "StoryGeneratorRequest",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Persist Story Generator (Global/Project) draft inputs without calling the LLM."""
    project = _require_project_access(db, project_id, current_user)

    from app.schemas.episode_requests import story_generator_payload  # noqa: E402

    story_input = story_generator_payload(req)
    from app.services.story_generator_llm import keep_saved_registry_fields  # noqa: E402

    saved_story_input = (project.global_info or {}).get("story_generator_global_input")
    story_input = keep_saved_registry_fields(story_input, saved_story_input)
    story_input["mode"] = "global"
    generator_kind = _normalize_generator_kind(story_input.get("generator_kind") or req.generator_kind) or "story"
    story_input["generator_kind"] = generator_kind

    now_iso = now_bj_iso()
    gi = dict(project.global_info or {})
    if generator_kind == "promo":
        gi["promo_generator_input"] = story_input
        gi["promo_generator_input_updated_at"] = now_iso
    else:
        gi["story_generator_global_input"] = story_input
        gi["story_generator_global_input_updated_at"] = now_iso
    project.global_info = gi

    db.add(project)
    db.commit()
    db.refresh(project)

    # Populate response aliases to match other endpoints
    try:
        project.cover_image = get_project_cover_image(db, project.id)
    except Exception:
        project.cover_image = None
    try:
        project.aspectRatio = project.global_info.get('aspectRatio') if project.global_info else None
    except Exception:
        project.aspectRatio = None
    return project


class StoryGeneratorGlobalImportRequest(BaseModel):
    project_overview: Optional[Dict[str, Any]] = None
    basic_information: Optional[Dict[str, Any]] = None
    character_canon_project: Optional[Dict[str, Any]] = None
    story_generator_global_project: Optional[Dict[str, Any]] = None
    story_generator_global_structured: Optional[Dict[str, Any]] = None
    story_generator_global_input: Optional[Dict[str, Any]] = None
    story_dna_global_md: Optional[str] = None


@router.get("/projects/{project_id}/story_generator/global/export", response_model=Dict[str, Any])
def export_project_story_generator_global_package(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _require_project_access(db, project_id, current_user)

    gi = dict(project.global_info or {})
    basic_info_nested = gi.get("basic_information") if isinstance(gi.get("basic_information"), dict) else {}
    e_global_info = gi.get("e_global_info") if isinstance(gi.get("e_global_info"), dict) else {}
    story_input = gi.get("story_generator_global_input") if isinstance(gi.get("story_generator_global_input"), dict) else {}

    def _pick_text(*values):
        for v in values:
            if v is None:
                continue
            s = str(v).strip()
            if s:
                return s
        return ""

    def _pick_dict(*values):
        for v in values:
            if isinstance(v, dict) and len(v) > 0:
                return v
        return {}

    def _pick_list(*values):
        for v in values:
            if isinstance(v, list) and len(v) > 0:
                return v
        return []

    basic_information = {
        "script_title": _pick_text(
            gi.get("script_title"),
            basic_info_nested.get("script_title"),
            e_global_info.get("script_title"),
            story_input.get("script_title"),
            _extract_script_title_from_story_dna_markdown(gi.get("story_dna_global_md") or ""),
        ),
        "series_episode": _pick_text(gi.get("series_episode"), basic_info_nested.get("series_episode"), e_global_info.get("series_episode")),
        "type": _pick_text(gi.get("type"), basic_info_nested.get("type"), e_global_info.get("type"), story_input.get("type")),
        "country_region": _pick_text(gi.get("country_region"), basic_info_nested.get("country_region"), e_global_info.get("country_region"), story_input.get("country_region")),
        "language": _pick_text(gi.get("language"), basic_info_nested.get("language"), e_global_info.get("language"), story_input.get("language")),
        "base_positioning": _pick_text(gi.get("base_positioning"), basic_info_nested.get("base_positioning"), e_global_info.get("base_positioning"), story_input.get("base_positioning")),
        "Global_Style": _pick_text(gi.get("Global_Style"), gi.get("global_style"), basic_info_nested.get("Global_Style"), e_global_info.get("Global_Style"), story_input.get("Global_Style")),
        "tech_params": _pick_dict(gi.get("tech_params"), basic_info_nested.get("tech_params"), e_global_info.get("tech_params")),
        "tone": _pick_text(gi.get("tone"), basic_info_nested.get("tone"), e_global_info.get("tone")),
        "lighting": _pick_text(gi.get("lighting"), basic_info_nested.get("lighting"), e_global_info.get("lighting")),
        "borrowed_films": _pick_list(gi.get("borrowed_films"), basic_info_nested.get("borrowed_films"), e_global_info.get("borrowed_films")),
        "character_relationships": _pick_text(gi.get("character_relationships"), basic_info_nested.get("character_relationships")),
        "notes": _pick_text(gi.get("notes"), basic_info_nested.get("notes"), e_global_info.get("notes")),
    }

    character_canon_project = {
        "character_canon_input": gi.get("character_canon_input") or {},
        "character_canon_md": gi.get("character_canon_md") or "",
        "character_profiles": gi.get("character_profiles") or [],
        "character_canon_tag_categories": gi.get("character_canon_tag_categories") or [],
        "character_canon_identity_categories": gi.get("character_canon_identity_categories") or [],
    }

    def _extract_between(text: str, start_pat: str, end_pat: str) -> str:
        try:
            pattern = rf"{start_pat}(.*?){end_pat}"
            m = re.search(pattern, text, flags=re.S)
            return (m.group(1).strip() if m else "")
        except Exception:
            return ""

    def _extract_story_structured(md: str) -> Dict[str, Any]:
        raw = str(md or "")
        if not raw.strip():
            return {}

        def _first_non_empty(*pairs: tuple[str, str]) -> str:
            for start_pat, end_pat in pairs:
                block = _extract_between(raw, start_pat, end_pat)
                if block:
                    return block
            return ""

        setup_block = _extract_between(raw, r"###\s*A\)", r"###\s*B\)")
        development_block = _first_non_empty(
            (r"###\s*B\)\s*发展", r"###\s*C\)\s*转折"),
            (r"###\s*B\)", r"###\s*C\)"),
        )
        turning_block = _first_non_empty(
            (r"###\s*C\)\s*转折", r"###\s*D\)\s*高潮"),
            (r"###\s*C\)", r"###\s*D\)"),
        )
        climax_block = _first_non_empty(
            (r"###\s*D\)\s*高潮", r"###\s*E\)\s*定局"),
            (r"###\s*D\)", r"###\s*E\)"),
        )
        resolution_block = _first_non_empty(
            (r"###\s*E\)\s*定局", r"##\s*5\)\s*[^\n]*悬念"),
            (r"###\s*E\)", r"##\s*6\)"),
            (r"###\s*E\)", r"##\s*5\)\s*[^\n]*悬念"),
        )
        suspense_block = _first_non_empty(
            (r"##\s*6\)\s*[^\n]*悬念", r"##\s*7\)"),
            (r"##\s*5\)\s*[^\n]*悬念", r"##\s*6\)"),
            (r"##\s*5\)", r"##\s*6\)"),
        )
        foreshadowing_block = _first_non_empty(
            (r"##\s*7\)\s*[^\n]*伏笔", r"##\s*8\)"),
            (r"##\s*6\)\s*[^\n]*伏笔", r"##\s*7\)"),
            (r"##\s*6\)", r"##\s*7\)"),
        )
        background_block = _first_non_empty(
            (r"##\s*2\)\s*[^\n]*核心设定", r"##\s*3\)"),
            (r"##\s*1\)", r"##\s*2\)"),
        )

        hook = ""
        inciting = ""
        point_of_no_return = ""
        hook_keys = ("开场钩子", "开场画面", "Opening Image")
        inciting_keys = ("触发事件", "激励事件", "Inciting Incident", "催化剂", "Catalyst")
        ponr_keys = ("不可回头", "立场选择", "越过边界", "Break into Two")
        for line in (setup_block or "").splitlines():
            s = line.strip()
            if (not hook) and any(k in s for k in hook_keys):
                hook = s
            elif (not inciting) and any(k in s for k in inciting_keys):
                inciting = s
            elif (not point_of_no_return) and any(k in s for k in ponr_keys):
                point_of_no_return = s

        return {
            "script_title": _extract_script_title_from_story_dna_markdown(raw),
            "background": background_block,
            "setup": setup_block,
            "hook": hook,
            "inciting_incident": inciting,
            "point_of_no_return": point_of_no_return,
            "development": development_block,
            "turning_points": turning_block,
            "climax": climax_block,
            "resolution": resolution_block,
            "suspense": suspense_block,
            "foreshadowing": foreshadowing_block,
        }

    story_structured = _extract_story_structured(gi.get("story_dna_global_md") or "")

    def _coalesce_story_input(stored_input: Dict[str, Any], structured: Dict[str, Any]) -> Dict[str, Any]:
        merged = dict(stored_input or {})
        for key in ["background", "setup", "development", "turning_points", "climax", "resolution", "suspense", "foreshadowing"]:
            current = str(merged.get(key) or "").strip()
            if not current:
                merged[key] = structured.get(key) or ""
        return merged

    story_input_export = _coalesce_story_input(story_input, story_structured)

    # Export complete Story Generator (Global/Project) related payload,
    # including draft inputs, outputs and metadata timestamps.
    story_generator_global_project = {
        key: value
        for key, value in gi.items()
        if (
            str(key).startswith("story_generator_global")
            or str(key).startswith("story_dna_global")
        )
    }

    return {
        "schema_version": 1,
        "export_type": "story_generator_global_project",
        "exported_at": now_bj_iso(),
        "source_project": {
            "id": project.id,
            "title": project.title,
        },
        "project_overview": {
            "script_title": basic_information.get("script_title") or "",
            "type": basic_information.get("type") or "",
            "language": basic_information.get("language") or "",
            "base_positioning": basic_information.get("base_positioning") or "",
            "Global_Style": basic_information.get("Global_Style") or "",
        },
        "basic_information": basic_information,
        "character_canon_project": character_canon_project,
        "story_generator_global_project": story_generator_global_project,
        "story_generator_global_structured": story_structured,
        "story_generator_global_input": story_input_export,
        "story_dna_global_md": gi.get("story_dna_global_md") or "",
    }


@router.put("/projects/{project_id}/story_generator/global/import", response_model=ProjectOut)
def import_project_story_generator_global_package(
    project_id: int,
    req: StoryGeneratorGlobalImportRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _require_project_access(db, project_id, current_user)

    now_iso = now_bj_iso()
    gi = dict(project.global_info or {})

    basic_information = req.basic_information or req.project_overview or {}
    if isinstance(basic_information, dict):
        text_fields = [
            "script_title",
            "series_episode",
            "type",
            "language",
            "base_positioning",
            "Global_Style",
            "tone",
            "lighting",
            "character_relationships",
            "notes",
        ]
        for key in text_fields:
            if key in basic_information:
                val = basic_information.get(key)
                gi[key] = "" if val is None else str(val)

        if "tech_params" in basic_information and isinstance(basic_information.get("tech_params"), dict):
            gi["tech_params"] = basic_information.get("tech_params") or {}

        if "borrowed_films" in basic_information:
            borrowed = basic_information.get("borrowed_films")
            gi["borrowed_films"] = borrowed if isinstance(borrowed, list) else []

    canon_payload = req.character_canon_project or {}
    if isinstance(canon_payload, dict):
        if "character_canon_input" in canon_payload and isinstance(canon_payload.get("character_canon_input"), dict):
            gi["character_canon_input"] = canon_payload.get("character_canon_input") or {}
            gi["character_canon_input_updated_at"] = now_iso

        if "character_canon_md" in canon_payload:
            gi["character_canon_md"] = canon_payload.get("character_canon_md") or ""

        if "character_profiles" in canon_payload:
            profiles = canon_payload.get("character_profiles")
            gi["character_profiles"] = profiles if isinstance(profiles, list) else []
            gi["character_profiles_updated_at"] = now_iso

        if "character_canon_tag_categories" in canon_payload:
            tags = canon_payload.get("character_canon_tag_categories")
            gi["character_canon_tag_categories"] = tags if isinstance(tags, list) else []

        if "character_canon_identity_categories" in canon_payload:
            identities = canon_payload.get("character_canon_identity_categories")
            gi["character_canon_identity_categories"] = identities if isinstance(identities, list) else []

    # Full Story Generator (Global/Project) package import (preferred path)
    # Accept all recognized story-global keys and merge into global_info.
    full_story_pkg = req.story_generator_global_project or {}
    if isinstance(full_story_pkg, dict):
        for key, value in full_story_pkg.items():
            k = str(key)
            if (
                k.startswith("story_generator_global")
                or k.startswith("story_dna_global")
            ):
                gi[k] = value

    imported_input = req.story_generator_global_input or {}
    if isinstance(imported_input, dict) and len(imported_input) > 0:
        normalized_input = dict(imported_input)
        normalized_input["mode"] = "global"
        if "episodes_count" in normalized_input:
            try:
                normalized_input["episodes_count"] = int(normalized_input.get("episodes_count") or 0)
            except Exception:
                normalized_input["episodes_count"] = 0
        if "episode_duration_minutes" in normalized_input:
            normalized_input["episode_duration_minutes"] = _resolve_episode_duration_minutes(
                normalized_input.get("episode_duration_minutes")
            )

        structured_input = req.story_generator_global_structured or {}
        if isinstance(structured_input, dict):
            for key in ["background", "setup", "development", "turning_points", "climax", "resolution", "suspense", "foreshadowing"]:
                if not str(normalized_input.get(key) or "").strip() and str(structured_input.get(key) or "").strip():
                    normalized_input[key] = structured_input.get(key)

        gi["story_generator_global_input"] = normalized_input
        gi["story_generator_global_input_updated_at"] = now_iso

    outline_written = req.story_dna_global_md is not None
    if outline_written:
        gi["story_dna_global_md"] = req.story_dna_global_md or ""
        gi["story_dna_global_updated_at"] = now_iso


    project.global_info = gi
    db.add(project)
    db.commit()
    db.refresh(project)
    if outline_written and str(req.story_dna_global_md or "").strip():
        from app.core.persist_version import (  # noqa: E402
            STORY_OUTLINE_PERSISTED_AT,
            safe_stamp_project_persisted_at,
        )

        safe_stamp_project_persisted_at(db, project, STORY_OUTLINE_PERSISTED_AT)

    # Populate response aliases to match other endpoints
    try:
        project.cover_image = get_project_cover_image(db, project.id)
    except Exception:
        project.cover_image = None
    try:
        project.aspectRatio = project.global_info.get('aspectRatio') if project.global_info else None
    except Exception:
        project.aspectRatio = None
    return project


class AnalyzeNovelRequest(BaseModel):
    novel_text: str
    function_name: Optional[str] = None
    system_api_id: Optional[int] = None


class StructureCreativeInputRequest(BaseModel):
    creative_text: str
    script_mode: Optional[str] = None
    target_audience: Optional[str] = None
    type: Optional[str] = None
    language: Optional[str] = None
    season_occurrence: Optional[str] = None
    function_name: Optional[str] = None
    system_api_id: Optional[int] = None



# Story-generator LLM helpers (canonical: app.services.story_generator_llm).
from app.services.story_generator_llm import (  # noqa: E402,F401
    _loads_json5_if_available,
    _CREATIVE_INPUT_STRUCTURE_KEYS,
    _SAVE_THE_CAT_BEAT_KEYS,
    EMOTION_DRIVEN_STRUCTURE_KEYS,
    apply_ai_vfx_from_llm,
    apply_classic_framework_from_llm,
    apply_registry_fields_from_llm,
    ensure_ai_vfx_strategy_filled,
    ensure_classic_framework_filled,
    ensure_registry_fields_filled,
    format_story_creative_input_block,
    rollup_save_the_cat,
    _sanitize_llm_json_text,
    _extract_llm_json_object_from_text,
    _normalize_llm_json_object,
    _normalize_llm_json_object_with_repair,
    _normalize_story_field_map,
    _run_structure_llm_call,
)

def _persist_structure_prefill(db, project, normalized, creative_text: str) -> str:
    """Keep the script framework on the project so the outline prompt can read it."""
    try:
        gi = dict(project.global_info or {})
        existing = gi.get("story_generator_global_input")
        story_input = dict(existing) if isinstance(existing, dict) else {}
        for key, val in (normalized or {}).items():
            if key == "prefill_meta" or not isinstance(val, str):
                continue
            text = val.strip()
            if text:
                story_input[key] = text
        notes = str(creative_text or "").strip()
        if notes:
            story_input["wild_creative_notes"] = notes
        story_input["mode"] = story_input.get("mode") or "global"
        story_input["generator_kind"] = story_input.get("generator_kind") or "story"
        gi["story_generator_global_input"] = story_input
        project.global_info = gi
        db.add(project)
        db.commit()
    except Exception as exc:
        logger.warning("[structure_creative_input] persist prefill failed: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return ""
    from app.core.persist_version import (  # noqa: E402
        STORY_FRAMEWORK_PERSISTED_AT,
        safe_stamp_project_persisted_at,
    )

    return safe_stamp_project_persisted_at(db, project, STORY_FRAMEWORK_PERSISTED_AT)


@router.post("/projects/{project_id}/story_generator/structure_creative_input", response_model=Dict[str, Any])
async def structure_project_creative_input_to_story_fields(
    project_id: int,
    req: StructureCreativeInputRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    async_mode: str = Query("0"),
):
    if async_mode == "1":
        tid = _submit_async(
            structure_project_creative_input_to_story_fields,
            user_id=current_user.id,
            kind="structure_creative_input",
            project_id=project_id,
            req=req,
            async_mode="0",
        )
        return JSONResponse({"task_id": tid, "async": True})
    project = _require_project_access(db, project_id, current_user)

    creative_text = (req.creative_text or "").strip()
    if not creative_text:
        raise HTTPException(status_code=400, detail="creative_text is required")

    gi_existing = dict(project.global_info or {})
    user_id = int(current_user.id)
    user_name = str(getattr(current_user, "username", None) or "")
    project_global_info = gi_existing
    project_title_str = str(project.title or "")
    project_type = (getattr(req, "type", None) or gi_existing.get("type") or "").strip()
    language = (getattr(req, "language", None) or gi_existing.get("language") or "").strip()
    script_mode = (getattr(req, "script_mode", None) or "").strip()
    target_audience = (getattr(req, "target_audience", None) or "").strip()
    basic_information = gi_existing.get("basic_information") if isinstance(gi_existing.get("basic_information"), dict) else {}
    base_positioning = (
        str(basic_information.get("base_positioning") or gi_existing.get("base_positioning") or "").strip()
    )

    from app.services.project_season import format_project_season_prompt

    project_context = (
        f"Project Title: {project_title_str}\n"
        f"Type: {project_type}\n"
        f"Language: {language}\n"
        f"Script Mode: {script_mode}\n"
        f"Base Positioning: {base_positioning}\n"
        f"Target Audience: {target_audience}\n"
        f"{format_project_season_prompt(getattr(req, 'season_occurrence', None), gi_existing)}\n"
    )

    from app.services.script_mode_helpers import (  # noqa: E402
        EMOTION_DRIVEN_STRUCTURE_PROMPT,
        is_emotion_driven_script_mode,
    )

    emotion_driven = is_emotion_driven_script_mode(script_mode)
    structure_prompt_name = (
        EMOTION_DRIVEN_STRUCTURE_PROMPT
        if emotion_driven
        else "story_generator_structure_creative_input.txt"
    )
    try:
        sys_prompt_template = _resolve_prompt_text(structure_prompt_name)
    except FileNotFoundError:
        logger.error("Structure creative input prompt not found: %s", structure_prompt_name)
        raise HTTPException(
            status_code=404,
            detail=f"Prompt file '{structure_prompt_name}' not found.",
        )

    try:
        sys_prompt = sys_prompt_template.format(creative_text=creative_text)
    except Exception:
        sys_prompt = f"{sys_prompt_template}\n\n{creative_text}"

    if emotion_driven:
        user_prompt = (
            f"{project_context}\n"
            f"Wild Creative Brainstorm:\n{creative_text}\n\n"
            "这是情绪驱动类。只按埃格里《编剧的艺术》写结构化预填。"
            "剧情靠角色冲突和解决推动，重点是社会与人性。"
            "八阶是攻击点、反攻、锁死、编排、过渡、危机、证明、结局。禁止输出救猫咪十五拍，禁止改成三幕节拍表。"
            "story_circle 必填：你、需要、出发、寻找、找到、付出、返回、改变，每一步落在某一阶上，不另起情节。"
            "theme 与 egri_premise 同句，core_conflict 与 egri_unity 同句，background 与 egri_social 同句，characters 与 egri_dimensions 同句。"
            "classic_framework 是经典借鉴，与 ai_vfx_strategy、story_circle 一起必填。来源是文学作品、影视、游戏。主框架是用人物冲突证明社会或人性前提的现代或当代作品，辅助至少 5 部，落阶只用 01 到 08。只写整体逻辑，含动作怎么推、对白怎么顶。可以参考原作剧情，必须符合本剧背景和主题，按本剧因果融合，不能硬拼，不抄原句。不锁每一集的基本点。分集大纲按本集场面另定一处，不抄主框架。分集生成按每一场场景再重选，不限于大纲那一部。"
            "优势行写阶=，不写救猫咪拍名。某一阶拿不准房间，就不要写进那一阶。沿用【项目季节 — 必须应用】。"
            "plot_background、story_lines、time_nodes、professional_domains、places_and_props 五键必填，禁止空字符串。"
            "macguffin 同样必填。全剧只锁一件，格式是 `麦格芬｜名=｜类=物|人|消息｜谁要=｜对手要=｜得不到=｜情感=｜真相=｜时限=｜过期=｜首现=｜兑现=`。"
            "名是能交到手里的物、消息的可见载体，或人物里已经登记、正在被寻找的人。首现和兑现写阶号，兑现落在证明。"
            "情感是这件对剧情背景里已经写下的人的那一层具体感受：谁对谁、哪一段关系或伤口。重要、珍贵、爱不算。"
            "真相是这件载体让人看见的一个事实，这个事实已经在那一背景里。名仍是载体。只写秘密或真相不算。"
            "情感从首现就能看见。整句真相到兑现才说破。"
            "时限是拿到这件的截止，写成一段能数的时间，或一个故事里已经有的事件。过期是窗口关上时观众能看见的损失。尽快、不久、随时不算时限。"
            "抽掉双方信念之后，这件、这层情感、这句真相和这截时间都不能单独把故事做成任务。不写外形。禁止无、暂无、待定、本剧无麦格芬。"
            "篇幅不够就缩短八阶，不许漏这五键，也不许漏 macguffin。键名用英文。"
            "剧情背景写公开处境、关系前史、此刻为何非做不可。"
            "故事线至少两条改写同一冲突；只有整剧是单一封闭空间才写线数=1。"
            "时间节点至少写开篇的季节、昼夜、气候。"
            "专业领域写触因、做法和错法；情节不靠规程就写领域=无。"
            "领域必须是实际学科，或已有的技术技巧。举例是物理、化学、法律、哲学、机械、武器、数学、医学（含中医），以及野外生存、工具制作、企业管理这类已有的技术技巧。同类已有学科和技术技巧同样可以，不限于这几门。工具制作符合本剧时代或剧情背景。可以是专业设想或科幻，设想仍守所挂那一门的基础框架。领域名写这门学科或这门技术技巧，不写成脱离这些框架的能力名。"
            "角色、地方、道具的名字在这一阶段取好。分集大纲只沿用这些名字，不另取名，也不改名。场景与道具只登记离了就做不成的空间和物件。空间名是能站进去的地方，功能另写一句。一处一个名字，可以登记多处。同一处不堆主体。一处装不下就另登记一个地方。主体复用和换地方由分集大纲规划。不写陈设和材质。环境和空间只点必要主体的名字和功能。不写方向、朝向、东南西北、左右、前后、哪一侧、面朝、座向、0度基准。这些由环境规划写。跟上面的 Base Positioning，再跟 Script Mode。短剧、电影、通用连续剧不改世界。地方、到达、越过距离、读写、显形、出手用这一模式这一时代会有的：高科技用全息屏和已有通道；修仙用法宝、粒子和已设定术法；时代剧不用电脑、全息、手机，除非明文穿越或该时代已有；普通时代不套同一套办公室，也不升级成全息或法宝；末日不写成全息，除非模式明文是赛博朋克。没有这一下，不加。"
            "这次返回的 JSON 必须包含 plot_background、story_lines、time_nodes、professional_domains、places_and_props、macguffin。少一个键就是无效回答，不要留到后一阶段。\n"
        )
    else:
        user_prompt = (
            f"{project_context}\n"
            f"Wild Creative Brainstorm:\n{creative_text}\n\n"
            "Build the prefill in three layers. Concept (logline, controlling idea, antagonism, three-act value arc, world) comes from the three-act shape and McKee's Story. "
            "Characters and the arc come from Egri's Art of Dramatic Writing: premise, three dimensions, unity of opposites, orchestration, transition. "
            "Plot is the Save the Cat 15-beat sheet, causally chained, not five loose buckets. "
            "If the user message contains 【借鉴剧情检索】, use the model's built-in search in this same request. The keywords are an open way in, not a closed list. Look for newer classics and currently popular works that may be outside the training set, and use them for the overall architecture only. Do not use this search for dialogue lines, action beats, or expressions. Before searching, write one question: why this structure cannot wait. Keep only the work title, the borrowed logic, and the trigger, the block, and the stop. If those three cannot be stated, choose another work. Do not keep original lines, names, or places. Do not wait for a separate evidence packet. "
            "I10 / classic_framework is mandatory and must be non-empty. "
            "Forbidden: omitting the key, \"\", 无, 暂无, N/A, 待定, 推断, or a genre label with no titled work. "
            "I10 must name one primary MODERN/CONTEMPORARY work (literary work / film / TV / game; prefer recent decades) as the PLOT-LOGIC framework, "
            "plus AT LEAST 5 auxiliaries (older classics, including literary works, OK only as auxiliaries; each a different dimension) so the 15 beats are not a remake of the primary. "
            "Literary works are first-class sources, alongside film, TV, and games. "
            "Borrow action logic and dialogue logic, not the original lines. "
            "This I10 is overall logic for the framework, not the episode's finished lines. "
            "The episode outline picks its own base point for that episode's scenes. "
            "Episode writing mainly references works whose scenes match the scene being written, and is not limited to these titles or to the outline's choice. "
            "Referenced plot is allowed when it fits this story's background and theme and is fused into this plot. Do not hard-splice. "
            "Cross-style transfer is required: keep causal/beat/set-piece logic, "
            "transcode genre/skin (e.g. modern workplace engine → ancient palace drama). Do not default a pre-modern classic as the primary spine. "
            "For each work write reusable logic (core plot, set pieces, VFX function, action, dialogue, "
            "and how distance/comms/blocking actually work on screen) and 转译. "
            "Beats 01-15 must be physically shootable: no long-distance conversation without a comms tool or same-space staging. "
            "Do not copy a reference set into a beat just to make a picture. "
            "Beats stay on the event. places_and_props must still be in the JSON you return, with every place the plot fails without. "
            "Do not omit that key for a later node. Restricted rooms need a duty, an escort, a summons, a token, or an intrusion with a cost. "
            "Put the must-have climax inside beat 14, and rhyme beat 15 with beat 01. "
            "Apply 【项目季节 — 必须应用】 to the world and to every beat that does not state a time jump. "
            "ai_vfx_strategy is mandatory: at least two advantage lines tied to beats, plus avoidance rewrites or 劣势回避=本脑洞无高风险互动. "
            "plot_background, story_lines, time_nodes, professional_domains, places_and_props, and macguffin are mandatory non-empty strings. "
            "Use those English JSON keys. If length is tight, shorten the beats; do not omit these keys. "
            "plot_background is the public situation, the relationship history, and why this cannot wait. "
            "story_lines is at least two lines on the same conflict, or 线数=1 only for one closed space. "
            "time_nodes names at least the opening season, day or night, and weather. "
            "professional_domains names the trigger, the right step, and the amateur mistake, or 领域=无. "
            "The domain must be a real discipline or an established technical craft. Examples include physics, chemistry, law, philosophy, mechanics, weapons, mathematics, medicine (including traditional Chinese medicine), wilderness survival, toolmaking that fits the era or the plot, and enterprise management, and other established fields and crafts. The list is not closed. Speculation and science fiction stay inside that field's foundational framework. The domain name is the discipline or the craft, not an ability that leaves those frameworks. "
            "Names of people, places, and props are assigned in this framework. The episode outline copies them and does not assign or rename. places_and_props registers only spaces and objects the plot fails without. "
            "A space name is a place you can stand in; write the function separately. Register each distinct place. Do not stack extra subjects into one place; if it cannot hold the next beat, register another place. Reuse and switching places are planned in the episode outline. No furnishings or materials. Environment and space lines name only the necessary subject and its function. Do not write direction, facing, compass points, left or right, which side, or a 0-degree axis. Those belong to environment planning. "
            "The whole text follows Base Positioning first, then Script Mode. Short drama, feature film, and general series do not change the world. Places, arrivals, how a line crosses distance, reading, reveals, and strikes use what that mode and era would have. High tech reads on a 全息屏. Xianxia uses a 法宝, and that action is 粒子. Period drama uses that era, with no computer, hologram, or phone unless the plot says so. An ordinary era uses what that place would have. Do not add one when the beat does not use it. "
            "macguffin is one concrete thing for the whole work: `麦格芬｜名=｜类=物|人|消息｜谁要=｜对手要=｜得不到=｜情感=｜真相=｜时限=｜过期=｜首现=｜兑现=`. "
            "名 is the object, the visible carrier of a message, or the person already in characters who is being sought. "
            "情感 is one specific feeling this thing carries for the people already in the plot background. 重要 and 爱 are not that feeling. "
            "真相 is one concrete fact this carrier makes visible, already in that background. The name stays the carrier. "
            "The feeling is visible from 首现. The full truth is spoken at 兑现. "
            "时限 is the deadline for getting it, a countable span or an event already in the story. "
            "过期 is the visible loss when that window closes. 尽快, 不久, and 随时 are not a deadline. "
            "首现 is no later than the catalyst. 兑现 is beat 14. Do not write color, material, or size. "
            "Never write 无, 暂无, 待定, or 本剧无麦格芬. "
            "The JSON you return must contain plot_background, story_lines, time_nodes, professional_domains, places_and_props, and macguffin. "
            "A response missing any of these keys is invalid. Do not leave them for a later stage."
        )
    from app.services.series_ip_mode import is_series_ip_script_mode as _is_series_ip_script_mode

    if (not emotion_driven) and _is_series_ip_script_mode(script_mode):
        user_prompt += (
            "\n\n【系列剧 IP 模式】这次预填只服务全剧圣经，不服务逐集大纲。"
            "把笔墨放在世界观、主要角色 IP、基本故事线索，以及 I10 对整体剧本的逻辑借鉴。可以参考原作剧情，必须符合本剧背景和主题并融合，不能硬拼。不锁分集对白和桥段。"
            "救猫咪 15 拍若写，只作为全剧走向，每拍一句方向，禁止写成某一集的场表或分集情节。"
            "不要输出 EP01–EPN。麦格芬仍是全剧一件，不按集另定。\n"
        )
    framework_llm_config = _resolve_story_generator_script_analysis_llm_config(
        db,
        user_id,
        function_name=(getattr(req, "function_name", None) or "script_analysis"),
        system_api_id=getattr(req, "system_api_id", None),
        context="structure_creative_input",
        project_global_info=project_global_info,
        user_name=user_name,
        project_id=project_id,
    )
    from app.services.reference_plot_keywords import prepare_reference_plot_submission

    reference_block, framework_llm_config, reference_keywords = await prepare_reference_plot_submission(
        db=db,
        user_id=user_id,
        llm_config=framework_llm_config,
        stage="framework",
        source_text=creative_text,
        billing_item="structure_creative_input_reference_keywords",
    )
    if reference_block:
        user_prompt = f"{user_prompt.rstrip()}\n\n{reference_block}\n"
    raw = await _run_structure_llm_call(
        db=db,
        user_id=user_id,
        project_global_info=project_global_info,
        req=req,
        sys_prompt=sys_prompt,
        user_prompt=user_prompt,
        billing_item="structure_creative_input",
        llm_context="structure_creative_input",
        user_name=user_name,
        project_id=project_id,
        llm_config=framework_llm_config,
    )

    structure_llm_config = _resolve_story_generator_script_analysis_llm_config(
        db,
        user_id,
        function_name=(getattr(req, "function_name", None) or "script_analysis"),
        system_api_id=getattr(req, "system_api_id", None),
        context="structure_creative_input",
        project_global_info=project_global_info,
        user_name=user_name,
        project_id=project_id,
    )
    data = await _normalize_llm_json_object_with_repair(
        raw,
        context="structure_creative_input",
        llm_config=structure_llm_config,
    )
    structure_keys = EMOTION_DRIVEN_STRUCTURE_KEYS if emotion_driven else _CREATIVE_INPUT_STRUCTURE_KEYS
    normalized = _normalize_story_field_map(data, structure_keys)
    apply_classic_framework_from_llm(normalized, data)
    apply_ai_vfx_from_llm(normalized, data)
    apply_registry_fields_from_llm(normalized, data)
    if emotion_driven:
        for beat_key in _SAVE_THE_CAT_BEAT_KEYS:
            normalized[beat_key] = ""
        normalized["setup"] = ""
        normalized["development"] = ""
        normalized["turning_points"] = ""
        normalized["climax"] = ""
        normalized["resolution"] = ""
    else:
        normalized.update(rollup_save_the_cat(normalized))
    normalized = await ensure_classic_framework_filled(
        db=db,
        user_id=user_id,
        project_global_info=project_global_info,
        req=req,
        normalized=normalized,
        creative_text=creative_text,
        project_context=project_context,
        llm_config=structure_llm_config,
        user_name=user_name,
        project_id=project_id,
    )
    normalized = await ensure_ai_vfx_strategy_filled(
        db=db,
        user_id=user_id,
        project_global_info=project_global_info,
        req=req,
        normalized=normalized,
        creative_text=creative_text,
        project_context=project_context,
        llm_config=structure_llm_config,
        user_name=user_name,
        project_id=project_id,
    )
    normalized = await ensure_registry_fields_filled(
        db=db,
        user_id=user_id,
        project_global_info=project_global_info,
        req=req,
        normalized=normalized,
        creative_text=creative_text,
        project_context=project_context,
        llm_config=structure_llm_config,
        user_name=user_name,
        project_id=project_id,
    )
    normalized["prefill_meta"] = {
        "pipeline": "emotion_driven_structure" if emotion_driven else "structure_fill",
        "key_elements": reference_keywords,
        "search_meta": {
            "mode": "model_search",
            "query_count": len((reference_keywords or {}).get("queries") or []),
            "work_count": len((reference_keywords or {}).get("works") or []),
            "plot_keyword_count": len((reference_keywords or {}).get("plot_keywords") or []),
            "snippet_count": 0,
            "instant_note_count": 0,
            "source_stats": {},
        },
    }
    from app.services.task_manager import abort_if_current_task_canceled  # noqa: E402

    abort_if_current_task_canceled()
    fresh_project = db.query(Project).filter(Project.id == int(project_id)).first()
    if fresh_project is not None:
        project = fresh_project
    framework_persisted_at = _persist_structure_prefill(db, project, normalized, creative_text)
    if framework_persisted_at:
        normalized["story_framework_persisted_at"] = framework_persisted_at
    return normalized


class TrendingAiShortDramasRequest(BaseModel):
    month_label: Optional[str] = None
    limit: Optional[int] = 12
    language: Optional[str] = None
    function_name: Optional[str] = None
    system_api_id: Optional[int] = None



# Market intel ops (canonical: app.services.market_intel_ops).
from app.services.market_intel_ops import (  # noqa: E402,F401
    MarketIntelReport,
    _require_market_intel_model,
    _market_intel_report_to_dict,
    _persist_market_intel_report,
    _seed_market_intel_from_global_info,
    _run_ai_short_drama_market_llm,
    _industry_analysis_section_map,
    _build_industry_analysis_markdown,
    _build_trending_dramas_markdown,
)

@router.post("/projects/{project_id}/story_generator/industry_analysis_ai_short_dramas", response_model=Dict[str, Any])
async def fetch_industry_analysis_ai_short_dramas_report(
    project_id: int,
    req: TrendingAiShortDramasRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    async_mode: str = Query("0"),
):
    if async_mode == "1":
        tid = _submit_async(
            fetch_industry_analysis_ai_short_dramas_report,
            user_id=current_user.id,
            kind="industry_analysis_ai_short_dramas",
            project_id=project_id,
            req=req,
            async_mode="0",
        )
        return JSONResponse({"task_id": tid, "async": True})
    project = _require_project_access(db, project_id, current_user)
    gi_existing = dict(project.global_info or {})
    project_title_str = str(project.title or "")
    language = (req.language or gi_existing.get("language") or "").strip()

    month_label = (req.month_label or current_report_month_label()).strip()
    report_period = current_report_period_label(month_label)

    _release_db_connection(db, "industry_analysis_web_search")
    search_bundle = await collect_industry_analysis_search_snippets(month_label=month_label)
    if not (search_bundle.get("snippets") or search_bundle.get("instant_notes")):
        raise HTTPException(status_code=502, detail="Web search returned no snippets for AI short drama industry analysis")

    try:
        sys_prompt_template = _resolve_prompt_text("story_generator_industry_analysis_ai_short_dramas.txt")
    except FileNotFoundError:
        logger.error("Industry analysis AI short dramas prompt not found")
        raise HTTPException(status_code=404, detail="Prompt file 'story_generator_industry_analysis_ai_short_dramas.txt' not found.")

    search_context = build_industry_analysis_user_prompt(
        search_bundle,
        project_title=project_title_str,
        language=language,
    )
    try:
        sys_prompt = sys_prompt_template.format(search_context=search_context)
    except Exception:
        sys_prompt = f"{sys_prompt_template}\n\n{search_context}"

    user_prompt = (
        f"Compile the {report_period} AI short drama industry analysis from the search snippets below.\n"
        f"Focus on industry-wide trends only; do not rank individual dramas.\n\n"
        f"{search_context}"
    )
    # Reload after web-search release so billing/LLM see an attached project/user.
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    current_user = db.query(User).filter(User.id == int(current_user.id)).first() or current_user

    llm_result = await _run_ai_short_drama_market_llm(
        db=db,
        current_user=current_user,
        project=project,
        req=req,
        sys_prompt=sys_prompt,
        user_prompt=user_prompt,
        billing_item="industry_analysis_ai_short_dramas",
        llm_context="industry_analysis_ai_short_dramas",
    )
    raw = str((llm_result or {}).get("raw") or "").strip()
    _release_db_connection(db, "industry_analysis_json_repair")
    data = await _normalize_llm_json_object_with_repair(
        raw,
        context="industry_analysis_ai_short_dramas",
        llm_config=(llm_result or {}).get("llm_config"),
    )
    industry_analysis = data.get("industry_analysis") if isinstance(data.get("industry_analysis"), dict) else {}
    markdown = str(data.get("markdown") or "").strip()
    summary = str(data.get("summary") or "").strip()
    if not markdown and industry_analysis:
        markdown = _build_industry_analysis_markdown(report_period, summary, industry_analysis)

    result = {
        "report_month": str(data.get("report_month") or month_label),
        "report_period": str(data.get("report_period") or report_period),
        "fetched_at": search_bundle.get("fetched_at"),
        "summary": summary,
        "industry_analysis": industry_analysis,
        "markdown": markdown,
        "disclaimer": str(data.get("disclaimer") or "").strip(),
        "search_meta": {
            "report_kind": "industry_analysis",
            "report_months": search_bundle.get("report_months") or [],
            "query_count": len(search_bundle.get("queries") or []),
            "snippet_count": len(search_bundle.get("snippets") or []),
            "instant_note_count": len(search_bundle.get("instant_notes") or []),
            "source_stats": search_bundle.get("source_stats") or {},
        },
    }
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        return _persist_market_intel_report(
            db,
            project=project,
            report_kind="industry_analysis",
            payload=result,
        )
    except HTTPException:
        raise
    except Exception as persist_err:
        logger.warning("Failed to persist industry analysis report: %s", persist_err)
        return result


@router.post("/projects/{project_id}/story_generator/trending_ai_short_dramas", response_model=Dict[str, Any])
async def fetch_trending_ai_short_dramas_report(
    project_id: int,
    req: TrendingAiShortDramasRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    async_mode: str = Query("0"),
):
    if async_mode == "1":
        tid = _submit_async(
            fetch_trending_ai_short_dramas_report,
            user_id=current_user.id,
            kind="trending_ai_short_dramas",
            project_id=project_id,
            req=req,
            async_mode="0",
        )
        return JSONResponse({"task_id": tid, "async": True})
    project = _require_project_access(db, project_id, current_user)
    gi_existing = dict(project.global_info or {})
    project_title_str = str(project.title or "")
    language = (req.language or gi_existing.get("language") or "").strip()

    month_label = (req.month_label or current_report_month_label()).strip()
    report_period = current_report_period_label(month_label)
    list_limit = 12
    try:
        list_limit = max(3, min(20, int(req.limit or 12)))
    except Exception:
        list_limit = 12

    _release_db_connection(db, "trending_dramas_web_search")
    search_bundle = await collect_trending_dramas_search_snippets(month_label=month_label)
    if not (search_bundle.get("snippets") or search_bundle.get("instant_notes")):
        raise HTTPException(status_code=502, detail="Web search returned no snippets for trending AI short dramas")

    try:
        sys_prompt_template = _resolve_prompt_text("story_generator_trending_ai_short_dramas.txt")
    except FileNotFoundError:
        logger.error("Trending AI short dramas prompt not found")
        raise HTTPException(status_code=404, detail="Prompt file 'story_generator_trending_ai_short_dramas.txt' not found.")

    search_context = build_trending_ai_short_dramas_user_prompt(
        search_bundle,
        project_title=project_title_str,
        language=language,
        limit=list_limit,
    )
    try:
        sys_prompt = sys_prompt_template.format(search_context=search_context)
    except Exception:
        sys_prompt = f"{sys_prompt_template}\n\n{search_context}"

    user_prompt = (
        f"Compile the {report_period} AI short drama hot-list from the search snippets below.\n"
        f"Return up to {list_limit} hot/new dramas only.\n"
        f"For each drama, analyze climax and iconic scenes from visual, dialogue, and action angles.\n\n"
        f"{search_context}"
    )
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    current_user = db.query(User).filter(User.id == int(current_user.id)).first() or current_user

    llm_result = await _run_ai_short_drama_market_llm(
        db=db,
        current_user=current_user,
        project=project,
        req=req,
        sys_prompt=sys_prompt,
        user_prompt=user_prompt,
        billing_item="trending_ai_short_dramas",
        llm_context="trending_ai_short_dramas",
    )
    raw = str((llm_result or {}).get("raw") or "").strip()
    _release_db_connection(db, "trending_dramas_json_repair")
    data = await _normalize_llm_json_object_with_repair(
        raw,
        context="trending_ai_short_dramas",
        llm_config=(llm_result or {}).get("llm_config"),
    )
    dramas = data.get("dramas") if isinstance(data.get("dramas"), list) else []
    markdown = str(data.get("markdown") or "").strip()
    summary = str(data.get("summary") or "").strip()
    if not markdown and dramas:
        markdown = _build_trending_dramas_markdown(report_period, summary, dramas)

    result = {
        "report_month": str(data.get("report_month") or month_label),
        "report_period": str(data.get("report_period") or report_period),
        "fetched_at": search_bundle.get("fetched_at"),
        "summary": summary,
        "markdown": markdown,
        "dramas": dramas,
        "disclaimer": str(data.get("disclaimer") or "").strip(),
        "search_meta": {
            "report_kind": "trending_dramas",
            "report_months": search_bundle.get("report_months") or [],
            "query_count": len(search_bundle.get("queries") or []),
            "snippet_count": len(search_bundle.get("snippets") or []),
            "instant_note_count": len(search_bundle.get("instant_notes") or []),
            "source_stats": search_bundle.get("source_stats") or {},
        },
    }
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")
        return _persist_market_intel_report(
            db,
            project=project,
            report_kind="trending_dramas",
            payload=result,
        )
    except HTTPException:
        raise
    except Exception as persist_err:
        logger.warning("Failed to persist trending dramas report: %s", persist_err)
        return result


@router.get("/projects/{project_id}/market_intel/reports", response_model=Dict[str, Any])
async def list_market_intel_reports(
    project_id: int,
    kind: Optional[str] = Query(None, description="industry_analysis | trending_dramas"),
    month: Optional[str] = Query(None, description="YYYY-MM time index"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    project = _require_project_access(db, project_id, current_user)
    model = _require_market_intel_model()
    try:
        _seed_market_intel_from_global_info(db, project)
    except Exception as seed_err:
        logger.warning("market intel seed skipped: %s", seed_err)

    q = db.query(model).filter(model.project_id == int(project_id))
    kind_norm = str(kind or "").strip()
    if kind_norm:
        q = q.filter(model.report_kind == kind_norm)
    month_norm = str(month or "").strip()
    if month_norm:
        q = q.filter(model.report_month == month_norm)
    rows = q.order_by(model.created_at.desc(), model.id.desc()).limit(int(limit)).all()
    items = [_market_intel_report_to_dict(row, include_payload=False) for row in rows]
    return {"items": items, "total": len(items)}


@router.get("/projects/{project_id}/market_intel/reports/{report_id}", response_model=Dict[str, Any])
async def get_market_intel_report(
    project_id: int,
    report_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_project_access(db, project_id, current_user)
    model = _require_market_intel_model()
    row = (
        db.query(model)
        .filter(model.id == int(report_id), model.project_id == int(project_id))
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Market intel report not found")
    return _market_intel_report_to_dict(row, include_payload=True)


@router.post("/projects/{project_id}/story_generator/analyze_novel", response_model=Dict[str, Any])
async def analyze_project_novel_to_story_generator_fields(
    project_id: int,
    req: AnalyzeNovelRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    async_mode: str = Query("0"),
):
    if async_mode == "1":
        tid = _submit_async(analyze_project_novel_to_story_generator_fields, user_id=current_user.id,
                            kind="analyze_novel", project_id=project_id, req=req, async_mode="0")
        return JSONResponse({"task_id": tid, "async": True})
    project = _require_project_access(db, project_id, current_user)

    novel_text = (req.novel_text or "").strip()
    if not novel_text:
        raise HTTPException(status_code=400, detail="novel_text is required")

    try:
        sys_prompt_template = _resolve_prompt_text("story_generator_analyze_novel.txt")
    except FileNotFoundError:
        logger.error("Analyze novel prompt not found: story_generator_analyze_novel.txt")
        raise HTTPException(status_code=404, detail="Prompt file 'story_generator_analyze_novel.txt' not found.")

    project_title_str = str(project.title or "")
    user_prompt = f"Project Title: {project_title_str}\n\nNovel/Script Text:\n{novel_text}"

    function_name = (getattr(req, "function_name", None) if req else None) or "script_analysis"
    system_api_id = getattr(req, "system_api_id", None) if req else None

    llm_config = _resolve_story_generator_script_analysis_llm_config(
        db,
        int(current_user.id),
        function_name=function_name,
        system_api_id=system_api_id,
        context="analyze_project_novel",
        project_global_info=project.global_info,
        user_name=getattr(current_user, "username", None),
        project_id=project_id,
    )
    if not llm_config or not (llm_config.get("api_key") or "").strip():
        raise HTTPException(status_code=400, detail="No valid LLM API key configured in active settings")
    provider = llm_config.get("provider") if llm_config else None
    model = llm_config.get("model") if llm_config else None
    resolved_id = ((llm_config or {}).get("config") or {}).get("__resolved_setting_id")
    resolved_source = ((llm_config or {}).get("config") or {}).get("__resolved_source")
    logger.info(
        "[analyze_novel] Using LLM config | provider=%s model=%s base_url=%s setting_id=%s source=%s",
        provider,
        model,
        (llm_config or {}).get("base_url"),
        resolved_id,
        resolved_source,
    )
    reservation_tx = None
    if billing_service.is_token_pricing(db, "llm_chat", provider, model):
        est = billing_service.estimate_reserve_tokens_from_messages(
            [
                {"role": "system", "content": sys_prompt_template},
                {"role": "user", "content": user_prompt},
            ],
        )
        reservation_tx = billing_service.reserve_credits(
            db,
            current_user.id,
            "llm_chat",
            provider,
            model,
            {
                "item": "analyze_novel",
                "estimation_method": "prompt_tokens_ratio",
                "estimated_output_ratio": billing_service.RESERVE_OUTPUT_RATIO,
                "input_tokens": est.get("input_tokens", 0),
                "output_tokens": est.get("output_tokens", 0),
                "total_tokens": est.get("total_tokens", 0),
            },
        )
    else:
        billing_service.check_balance(db, current_user.id, "llm_chat", provider, model)

    # Keep compatibility with prompt template variable while still passing text in user prompt.
    try:
        sys_prompt = sys_prompt_template.format(novel_text=novel_text)
    except Exception:
        sys_prompt = sys_prompt_template

    try:
        _release_db_connection(db, "analyze_novel_llm_call")
        resp = await llm_service.generate_content_with_fallback(user_prompt, sys_prompt, llm_config)
    except Exception as e:
        if reservation_tx:
            billing_service.cancel_reservation(db, _reservation_tx_id(reservation_tx), str(e))
        raise

    raw = (resp.get("content") or "").strip()
    if not raw:
        if reservation_tx:
            billing_service.cancel_reservation(db, _reservation_tx_id(reservation_tx), "LLM returned empty content")
        raise HTTPException(status_code=500, detail="LLM returned empty content")

    usage = resp.get("usage") or {}
    if not usage:
        usage = billing_service.estimate_input_output_tokens_from_messages(
            [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
                {"role": "assistant", "content": raw},
            ],
            output_ratio=1.0,
        )
    billing_details = {
        "item": "analyze_novel",
        "prompt_tokens": int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0),
        "completion_tokens": int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0),
        "total_tokens": int(
            usage.get(
                "total_tokens",
                int(usage.get("prompt_tokens", usage.get("input_tokens", 0)) or 0)
                + int(usage.get("completion_tokens", usage.get("output_tokens", 0)) or 0),
            )
            or 0
        ),
    }
    billing_details["input_tokens"] = billing_details["prompt_tokens"]
    billing_details["output_tokens"] = billing_details["completion_tokens"]
    _apply_llm_routing_to_billing_details(billing_details, resp)

    if reservation_tx:
        billing_service.settle_reservation(db, _reservation_tx_id(reservation_tx), billing_details)
    else:
        billing_service.deduct_credits(db, current_user.id, "llm_chat", provider, model, billing_details)

    content = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    content = content.replace("```json", "").replace("```", "").strip()
    start_idx = content.find("{")
    end_idx = content.rfind("}")
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        content = content[start_idx:end_idx + 1]

    try:
        data = json.loads(content)
    except Exception as e:
        logger.error(f"[analyze_novel] JSON parse failed: {e}. Raw len={len(raw)}")
        raise HTTPException(status_code=500, detail="Failed to parse LLM JSON for novel analysis")

    if not isinstance(data, dict):
        raise HTTPException(status_code=500, detail="LLM JSON must be an object")

    required_keys = [
        "background",
        "setup",
        "development",
        "turning_points",
        "climax",
        "resolution",
        "suspense",
        "foreshadowing",
    ]

    normalized: Dict[str, Any] = {}
    for key in required_keys:
        val = data.get(key, "")
        if val is None:
            normalized[key] = ""
        elif isinstance(val, str):
            normalized[key] = val.strip()
        else:
            normalized[key] = str(val).strip()

    return normalized

