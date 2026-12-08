# -*- coding: utf-8 -*-
from app.services.scene_subskill_pipeline_runner import (
    _classify_aspect_strategy,
    _pick_aspect_ratio_from_mapping,
    _subskill_aspect_ratio_injection,
    filter_subskill_tasks_by_target_ids,
    blank_cleared_steps_in_scene_block,
    format_scene_rerun_account,
    rewrite_script_clearing_scene_steps,
    is_timeout_like_error,
    merge_scene_blocks_into_script,
    payload_has_explicit_subskill_start,
    persisted_subskill_step_usable,
    resolve_scene_subskill_resume,
    resolve_subskill_start_group,
    scene_failure_current_step,
    scene_subskill_rerun_cleanup_plan,
    scene_subskill_rerun_downstream_steps,
    seed_scene_block_for_start,
    should_recover_framing_from_llm_log,
)


BASE_SCRIPT = """[SCENES_BLOCK_START]
[COMPREHENSIVE_INFO_START]
全局上下文
[COMPREHENSIVE_INFO_END]
[SPECIAL_SCENE_ANALYSIS_START:EP01_SC01]
[VFX] 命中=否｜类型=无｜证据=无
[XIAN] 命中=否｜类型=无｜证据=无
[SPECIAL_SCENE_ANALYSIS_END:EP01_SC01]
[SCENE_START:EP01_SC01]
【场景名称】旧茶馆｜日·内
SC01旧正文
[SCENE_END:EP01_SC01]
[SPECIAL_SCENE_ANALYSIS_START:EP01_SC02]
[VFX] 命中=是｜类型=爆炸｜证据=炸
[XIAN] 命中=否｜类型=无｜证据=无
[SPECIAL_SCENE_ANALYSIS_END:EP01_SC02]
[SCENE_START:EP01_SC02]
【场景名称】街口｜夜·外
SC02旧正文
[SCENE_END:EP01_SC02]
[SCENES_BLOCK_END]

### 第三部分：Project Visual Backfill
{"keep": true}
"""

NEW_SC02 = """[SPECIAL_SCENE_ANALYSIS_START:EP01_SC02]
[VFX] 命中=是｜类型=爆炸｜证据=炸
[XIAN] 命中=否｜类型=无｜证据=无
[SPECIAL_SCENE_ANALYSIS_END:EP01_SC02]
[SCENE_START:EP01_SC02]
【场景名称】街口｜夜·外
SC02新正文
[SCENE_END:EP01_SC02]"""


DRAMA_OK = (
    "[SCENE_START:EP01_SC01]\n"
    "文戏增强已完成的正文，足够长以便续跑时识别为可用落库，长度须超过一百字门槛，不得当成空壳。\n"
    "[DRAMA_STANDARDIZATION_OUTPUT_END]\n"
    "[SCENE_END:EP01_SC01]"
)
DRAMA_STRIPPED = (
    "[SCENE_START:EP01_SC01]\n"
    "【场景综合】文戏增强已完成并已去掉结束标签的正文，续跑仍应识别为可用落库，长度须超过一百字门槛，不得当成空壳跳过本场文戏。\n"
    "- Beat 1：节拍=铺垫\n"
    "[SCENE_END:EP01_SC01]"
)
FRAMING_STRIPPED = (
    "[SCENE_START:EP01_SC01]\n"
    "【Beat主体定位】B1=甲=可见性=V｜组=无\n"
    "【取景锁定】当前环境=主环境 景别=MS 构图=中景 镜头角度=平视 选择证据=原文对峙\n"
    "[DERIVED_ENV:0度沙漠]\n"
    "现场编排已去掉结束标签，续跑仍应识别为可用落库，长度须超过一百字门槛。\n"
    "[SCENE_END:EP01_SC01]"
)
STAGING_OK = (
    "[SCENE_START:EP01_SC01]\n"
    "建置与入戏已完成的正文，足够长以便跳过整场，长度须超过一百字门槛。\n"
    "[STAGING_ENV_OUTPUT_END]\n"
    "[SCENE_END:EP01_SC01]"
)
STAGING_STRIPPED = (
    "[SCENE_START:EP01_SC01]\n"
    "【建置】堂心空台 【入戏】入戏状态=站立 出场状态=离开 ENV氛围微=风沙灯影\n"
    "建置稿已去掉结束标签，续跑仍应识别为可用落库，长度须超过一百字门槛，不得当成空壳跳过。\n"
    "[SCENE_END:EP01_SC01]"
)
STAGING_BEAT_STREAM_ONLY = (
    "[BEAT_STREAM_START]\n"
    "[BEAT_START:1]\n"
    "────【建置】────\n"
    "当前环境=ENV:[0度旧茶馆]｜景别=MS｜构图=中心｜镜头角度=平视\n"
    "CHAR:[@掌柜] 位于八仙桌近镜头侧旁，坐，面向镜头，正面可见，目光平，手持=无，佩戴=无\n"
    "────【入戏】────\n"
    "CHAR:[@掌柜] 拨动算盘珠。\n"
    "ENV背景微动=灯焰轻晃\n"
    "────【场记分析】────\n"
    "开拍在场=CHAR:[@掌柜]\n"
    "────【场记分析结束】────\n"
    "[BEAT_END:1]\n"
    "[BEAT_STREAM_END]"
)
COMBAT_OK = (
    "[SCENE_START:EP01_SC02]\n"
    "武戏增强已完成的正文，足够长以便续跑时识别为可用落库，长度须超过一百字门槛。\n"
    "[COMBAT_SUBSKILL_OUTPUT_END]\n"
    "[SCENE_END:EP01_SC02]"
)
COMBAT_LEGACY = (
    "[SCENE_START:EP01_SC02]\n"
    "旧特效增强落库仍应识别为武戏完成。足够长以便续跑识别，长度须超过一百字门槛。\n"
    "[VFX_SUBSKILL_OUTPUT_END]\n"
    "[SCENE_END:EP01_SC02]"
)


def test_resolve_subskill_start_group_aliases():
    assert resolve_subskill_start_group({}) == "drama"
    assert resolve_subskill_start_group({"start_from_step": "combat_opt"}) == "combat"
    assert resolve_subskill_start_group({"target_subskill": "derived_framing"}) == "framing"
    assert resolve_subskill_start_group({"subskill_group": "staging_env"}) == "staging"
    assert payload_has_explicit_subskill_start({}) is False
    assert payload_has_explicit_subskill_start({"start_from_step": "drama"}) is True


def test_resume_skips_completed_drama_and_starts_at_framing():
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC01",
        steps={"drama": DRAMA_OK},
        call_vfx=False,
        call_xian=False,
    )
    assert plan.start_group == "layout"
    assert plan.skipped_reason == "resume_layout"
    assert "drama" in plan.called
    assert persisted_subskill_step_usable("drama", DRAMA_OK)


def test_resume_starts_combat_when_drama_done_and_vfx_needed():
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC02",
        steps={"drama": DRAMA_OK},
        call_vfx=True,
    )
    assert plan.start_group == "combat"
    assert plan.skipped_reason == "resume_combat"


def test_resume_reads_combat_route_from_persisted_drama_when_task_flags_false():
    drama_with_route = (
        "[SPECIAL_SCENE_ANALYSIS_START:EP01_SC02]\n"
        "[VFX] 命中=是｜类型=近身打斗｜证据=原文：“挥拳”\n"
        "[XIAN] 命中=否｜类型=无｜证据=无\n"
        "[SPECIAL_SCENE_ANALYSIS_END:EP01_SC02]\n"
        "[SCENE_START:EP01_SC02]\n"
        "文戏增强已完成的正文，足够长以便续跑时识别为可用落库，长度须超过一百字门槛。\n"
        "[DRAMA_STANDARDIZATION_OUTPUT_END]\n"
        "[SCENE_END:EP01_SC02]"
    )
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC02",
        steps={"drama": drama_with_route},
        call_vfx=False,
        call_xian=False,
    )
    assert plan.start_group == "combat"
    assert plan.skipped_reason == "resume_combat"


def test_resume_skips_combat_when_merged_or_legacy_marker_persisted():
    assert persisted_subskill_step_usable("combat", COMBAT_OK)
    assert persisted_subskill_step_usable("combat", COMBAT_LEGACY)
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC02",
        steps={"drama": DRAMA_OK, "combat": COMBAT_OK},
        call_vfx=True,
        call_xian=True,
    )
    assert plan.start_group == "layout"
    assert plan.skipped_reason == "resume_layout"
    assert "combat" in plan.called


def test_resume_skips_scene_when_pipeline_already_success():
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC01",
        steps={"staging": STAGING_STRIPPED},
        pipeline_status="success",
        pipeline_scene_block=STAGING_STRIPPED,
        storyboard_ready=True,
    )
    assert plan.start_group == "done"
    assert plan.skipped_reason == "storyboard_persisted"


def test_resume_starts_storyboard_when_staging_ready_but_shots_missing():
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC02",
        steps={"staging": STAGING_STRIPPED},
        pipeline_status="success",
        pipeline_scene_block=STAGING_STRIPPED,
        storyboard_ready=False,
    )
    assert plan.start_group == "storyboard"
    assert plan.skipped_reason == "resume_storyboard"


def test_resume_failed_scene_does_not_skip_to_storyboard():
    """A thrown error stores the draft on the scene row. That draft is not a finished step."""
    saved_draft = resolve_scene_subskill_resume(
        scene_id="EP01_SC01",
        steps={"framing": FRAMING_STRIPPED},
        pipeline_status="failed",
        pipeline_scene_block=STAGING_OK,
        failed_step="staging",
        storyboard_ready=True,
    )
    assert saved_draft.start_group not in {"storyboard", "done"}
    assert saved_draft.skipped_reason not in {"resume_storyboard", "storyboard_persisted"}

    failed_staging_step = resolve_scene_subskill_resume(
        scene_id="EP01_SC01",
        steps={"framing": FRAMING_STRIPPED, "staging": STAGING_STRIPPED},
        pipeline_status="failed",
        pipeline_scene_block=STAGING_OK,
        failed_step="staging",
        storyboard_ready=False,
    )
    assert failed_staging_step.start_group not in {"storyboard", "done"}


def test_resume_does_not_skip_success_scene_without_staging_body():
    long_scene = (
        "[SCENE_START:EP01_SC02]\n"
        + ("素衣奉茶的场头正文。" * 20)
        + "\n[SCENE_END:EP01_SC02]"
    )
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC02",
        steps={},
        pipeline_status="success",
        pipeline_scene_block=long_scene,
    )
    assert plan.start_group == "drama"
    assert plan.skipped_reason == "start_drama"
    assert persisted_subskill_step_usable("drama", long_scene) is False
    assert persisted_subskill_step_usable("framing", long_scene) is False
    assert persisted_subskill_step_usable("staging", long_scene) is False


def test_hydrate_recovers_drama_from_saved_script():
    from app.services.scene_subskill_pipeline_runner import hydrate_persisted_subskill_steps

    script = """[SCENES_BLOCK_START]
[SPECIAL_SCENE_ANALYSIS_START:EP01_SC01]
[VFX] 命中=否｜类型=无｜证据=无
[XIAN] 命中=否｜类型=无｜证据=无
[SPECIAL_SCENE_ANALYSIS_END:EP01_SC01]
[SCENE_START:EP01_SC01]
【场景综合】本场卖点=对峙
- Beat 1：节拍=铺垫
掌柜拨算盘。
[SCENE_END:EP01_SC01]
[SCENES_BLOCK_END]
"""
    steps = hydrate_persisted_subskill_steps("EP01_SC01", {}, script)
    plan = resolve_scene_subskill_resume(scene_id="EP01_SC01", steps=steps)
    assert plan.start_group == "layout"
    assert plan.skipped_reason == "resume_layout"


def test_hydrate_ignores_scene_split_without_drama_signals():
    from app.services.scene_subskill_pipeline_runner import hydrate_persisted_subskill_steps

    scene_split_only = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
【场景名称】旧茶馆｜日·内
SC01旧正文，没有文戏增强场核。
[SCENE_END:EP01_SC01]
[SCENES_BLOCK_END]
"""
    steps = hydrate_persisted_subskill_steps("EP01_SC01", {}, scene_split_only)
    plan = resolve_scene_subskill_resume(scene_id="EP01_SC01", steps=steps)
    assert plan.start_group == "drama"
    assert plan.skipped_reason == "start_drama"


def test_resume_starts_from_drama_when_nothing_persisted():
    plan = resolve_scene_subskill_resume(scene_id="EP01_SC03", steps={})
    assert plan.start_group == "drama"
    assert plan.skipped_reason == "start_drama"


def test_framing_log_recovery_does_not_skip_fresh_drama():
    fresh = resolve_scene_subskill_resume(scene_id="EP01_SC01", steps={})
    assert fresh.start_group == "drama"
    assert should_recover_framing_from_llm_log(fresh, "") is False
    assert should_recover_framing_from_llm_log(fresh, DRAMA_OK) is False

    after_drama = resolve_scene_subskill_resume(
        scene_id="EP01_SC01",
        steps={"drama": DRAMA_OK},
        call_vfx=False,
    )
    assert after_drama.start_group == "layout"
    assert should_recover_framing_from_llm_log(after_drama, DRAMA_OK) is False
    assert should_recover_framing_from_llm_log(after_drama, "") is False


def test_resume_uses_stripped_persisted_blocks_without_end_markers():
    assert persisted_subskill_step_usable("drama", DRAMA_STRIPPED)
    assert persisted_subskill_step_usable("framing", FRAMING_STRIPPED)
    assert persisted_subskill_step_usable("staging", STAGING_STRIPPED)
    plan = resolve_scene_subskill_resume(
        scene_id="EP01_SC01",
        steps={"drama": DRAMA_STRIPPED},
        call_vfx=False,
    )
    assert plan.start_group == "layout"
    assert plan.skipped_reason == "resume_layout"


def test_staging_output_complete_rejects_framing_fallback():
    from fastapi import HTTPException

    from app.services.scene_subskill_pipeline_runner import assert_staging_output_complete

    assert assert_staging_output_complete(STAGING_STRIPPED, "EP01_SC01") == STAGING_STRIPPED.strip()
    assert assert_staging_output_complete(STAGING_BEAT_STREAM_ONLY, "EP01_SC01") == STAGING_BEAT_STREAM_ONLY.strip()
    assert assert_staging_output_complete(FRAMING_STRIPPED, "EP01_SC01") == FRAMING_STRIPPED.strip()
    try:
        assert_staging_output_complete("   ", "EP01_SC01")
    except HTTPException as exc:
        assert "STAGING_OUTPUT_INCOMPLETE" in str(exc.detail)
    else:
        raise AssertionError("empty staging must stay incomplete")


def test_staging_drops_invisible_silence_names():
    from app.services.scene_subskill_pipeline_runner import assert_staging_output_complete

    beat = """
[BEAT_START:6]
────【建置】────
她面对镜头。
────【入戏】────
开口 | CHAR:[@赵桂香] | voice_type=对白｜tone=上扬 | {哟，知夏还没找着啊？} | 闭嘴 | CHAR:[@赵桂芬], CHAR:[@林知夏（荷兰猪）]
────【场记分析】────
本拍主体=CHAR:[@赵桂芬]|世界位=单人床东偏北一臂|在场=是|可见=暂不可见|因=镜头后
本拍主体=CHAR:[@林知夏（荷兰猪）]|世界位=单人床东沿面上|在场=是|可见=暂不可见|因=镜头后
【场记分析结束】
[BEAT_END:6]
"""
    fixed = assert_staging_output_complete(beat, "EP01_SC01")
    assert "闭嘴 | CHAR:[@赵桂芬], CHAR:[@林知夏（荷兰猪）]" in fixed
    assert "林知夏（荷兰猪）" in fixed.split("────【场记分析】────", 1)[1]


def test_staging_rewrites_invisible_facing_and_gaze():
    from app.services.scene_subskill_pipeline_runner import assert_staging_output_complete

    beat = """
────【建置】────
她面朝着 CHAR:[@赵桂芬]，身体正面朝着镜头，下巴扬着。
────【入戏】────
眼神在散落衣物上迅速睃巡。
开口 | CHAR:[@赵桂香] | voice_type=对白 | {哟，知夏还没找着啊？} | 闭嘴 | CHAR:[@赵桂芬], CHAR:[@林知夏（荷兰猪）]
────【场记分析】────
本拍主体=CHAR:[@赵桂香]|世界位=房门|在场=是|可见=画内|因=本拍主拍
本拍主体=CHAR:[@赵桂芬]|世界位=单人床东偏北一臂|在场=是|可见=暂不可见|因=镜头后
本拍主体=CHAR:[@林知夏（荷兰猪）]|世界位=单人床东沿面上|在场=是|可见=暂不可见|因=镜头后
"""
    fixed = assert_staging_output_complete(beat, "EP01_SC01")
    prose, note = fixed.split("────【场记分析】────", 1)
    assert "面朝着 CHAR:[@赵桂芬]" in prose
    assert "眼神在散落衣物上迅速睃巡" in prose
    assert "闭嘴 | CHAR:[@赵桂芬], CHAR:[@林知夏（荷兰猪）]" in prose
    assert "知夏还没找着啊" in prose
    assert "CHAR:[@赵桂芬]" in note


def test_staging_slim_ledger_keeps_gaze_at_person_named_in_prose():
    from app.services.scene_subskill_pipeline_runner import assert_staging_output_complete

    beat = """
────【建置】────
CHAR:[@赵桂香] 面朝着 CHAR:[@林知夏]，眼睛看着 CHAR:[@林知夏]。
眼神在 CHAR:[@林知夏] 脸上。
眼神在散落衣物上。
────【入戏】────
开口 | CHAR:[@赵桂香] | voice_type=对白 | {哟} | 闭嘴 | CHAR:[@赵桂芬]
────【场记分析】────
本拍主体=CHAR:[@赵桂芬]|可见=暂不可见|因=镜头后
────【场记分析结束】────
"""
    fixed = assert_staging_output_complete(beat, "EP01_SC01")
    prose, note = fixed.split("────【场记分析】────", 1)
    assert "面朝着 CHAR:[@林知夏]" in prose
    assert "眼神在 CHAR:[@林知夏] 脸上" in prose
    assert "眼神在散落衣物上" in prose
    assert "闭嘴 | CHAR:[@赵桂芬]" in prose
    assert "CHAR:[@赵桂芬]" in note


def test_staging_beat_stream_only_is_usable_without_scene_wrappers():
    assert persisted_subskill_step_usable("staging", STAGING_BEAT_STREAM_ONLY)
    assert not persisted_subskill_step_usable("framing", STAGING_BEAT_STREAM_ONLY)


def test_timeout_like_error_detects_hard_cancel_and_read_timeout():
    assert is_timeout_like_error(TimeoutError("LLM call timed out after 900s"))
    assert is_timeout_like_error(Exception("vendor failed: Read timeout: wall-clock"))
    assert not is_timeout_like_error(Exception("SCENE_SUBSKILL_OUTPUT_INVALID"))


def test_explicit_rerun_cleanup_plan_lists_business_downstream():
    framing_plan = scene_subskill_rerun_cleanup_plan("framing")
    assert scene_subskill_rerun_downstream_steps("framing") == ["framing", "staging"]
    assert framing_plan["start_label"] == "拍摄编排"
    assert framing_plan["output_labels"] == ["拍摄编排稿", "建置入戏稿"]
    assert framing_plan["clear_derived_env"] is True
    assert framing_plan["clear_workspace_scene"] is False
    staging_plan = scene_subskill_rerun_cleanup_plan("staging")
    assert staging_plan["output_labels"] == ["建置入戏稿"]
    assert staging_plan["clear_derived_env"] is False


def test_scene_rerun_account_lists_every_store():
    plan = scene_subskill_rerun_cleanup_plan("framing")
    lines = format_scene_rerun_account(
        scene_id="EP01_SC01",
        plan=plan,
        persist_steps={"drama": DRAMA_OK, "combat": "", "framing": FRAMING_STRIPPED},
        removed_outputs=["拍摄编排稿", "建置入戏稿"],
        sanitized_outputs=["文戏稿"],
        workspace={"shots": 3},
        derived_deleted=2,
    )
    text = "\n".join(lines)
    assert "场次 EP01_SC01 从「拍摄编排」起重跑" in text
    assert "清空 拍摄编排稿、建置入戏稿" in text
    assert "保留 文戏优化稿" in text
    assert "上游无成稿 武戏增强稿" in text
    assert "上游稿已剔除上轮拍内图：文戏稿" in text
    assert "整场合成稿：本场将重跑的节点已从合成稿和改编稿清掉" in text
    assert "该场分镜 3 条已标删" in text
    assert "建置正文和分镜成稿已清空" in text
    assert "衍生环境 2 条已标删" in text
    assert "不改：全局统筹、环境规划" in text


def test_rewrite_script_clears_only_the_rerun_scene_node_text():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
文戏正文还在
────【建置】────
旧镜头
────【入戏】────
旧动作
────【场记分析】────
旧场记
[SCENE_END:EP01_SC01]
[SCENE_START:EP01_SC02]
另一场
────【建置】────
留着
[SCENE_END:EP01_SC02]
[SCENE_START:EP01_SC01A]
后缀场
────【建置】────
后缀场建置
[SCENE_END:EP01_SC01A]
[SCENES_BLOCK_END]
"""
    staging_only = rewrite_script_clearing_scene_steps(script, "EP01_SC01", ["staging"])
    assert "旧镜头" not in staging_only
    assert "旧动作" not in staging_only
    assert "旧场记" not in staging_only
    assert "文戏正文还在" in staging_only
    assert "留着" in staging_only
    assert "后缀场建置" in staging_only
    drama_cleared = rewrite_script_clearing_scene_steps(script, "1", ["drama", "combat", "framing", "staging"])
    sc01 = drama_cleared.split("[SCENE_START:EP01_SC01]", 1)[1].split("[SCENE_END:EP01_SC01]", 1)[0]
    assert "文戏正文还在" not in sc01
    assert "留着" in drama_cleared
    assert "旧镜头" not in blank_cleared_steps_in_scene_block(
        "────【建置】────\n旧镜头\n[SCENE_END:EP01_SC01]",
        ["staging"],
    )


def test_explicit_rerun_seeds_from_persisted_step_not_aggregate_staging():
    persist = {
        "drama": DRAMA_OK,
        "framing": FRAMING_STRIPPED,
        "staging": STAGING_OK,
    }
    framing_seed = seed_scene_block_for_start(
        start_group="framing",
        raw_scene_block=STAGING_OK,
        persist_steps=persist,
    )
    staging_seed = seed_scene_block_for_start(
        start_group="staging",
        raw_scene_block=STAGING_OK,
        persist_steps=persist,
    )
    assert framing_seed == DRAMA_OK
    assert "建置与入戏已完成" not in framing_seed
    assert staging_seed == FRAMING_STRIPPED
    assert "【建置】" not in staging_seed
    assert seed_scene_block_for_start(
        start_group="combat",
        raw_scene_block=STAGING_OK,
        persist_steps=persist,
    ) == DRAMA_OK


def test_framing_seed_strips_prior_derived_environment_from_persist():
    polluted = (
        "[SCENE_START:EP01_SC01]\n"
        "────【衍生环境】────\n"
        "- `0度旧茶馆`：上轮现场编排旧稿，足够长以便续跑时识别为可用落库，长度须超过一百字门槛。\n"
        "【本场衍生环境名】0度旧茶馆\n"
        "文戏增强已完成的正文，足够长以便续跑时识别为可用落库，长度须超过一百字门槛，不得当成空壳。\n"
        "[SCENE_END:EP01_SC01]"
    )
    seeded = seed_scene_block_for_start(
        start_group="framing",
        raw_scene_block=STAGING_OK,
        persist_steps={"drama": polluted},
    )
    assert "上轮现场编排旧稿" not in seeded
    assert "────【衍生环境】────" not in seeded
    assert "【本场衍生环境名】" not in seeded
    assert "文戏增强已完成的正文" in seeded


def test_framing_seed_strips_prior_grid_map_from_persist():
    polluted = (
        "[SCENE_START:EP01_SC01]\n"
        "文戏增强已完成的正文，足够长以便续跑时识别为可用落库，长度须超过一百字门槛，不得当成空壳。\n"
        "[BEAT_START:B1]\n"
        "掌柜拨算盘。\n"
        "【角色道具宫格分布图】\n"
        "CHAR:[@掌柜]｜宫格=中2列×中2行｜方式=相对｜站位=上轮旧宫格站位\n"
        "当前环境=ENV:[0度旧茶馆]｜景别=MCU\n"
        "[BEAT_END:B1]\n"
        "[SCENE_END:EP01_SC01]"
    )
    seeded = seed_scene_block_for_start(
        start_group="framing",
        raw_scene_block=STAGING_OK,
        persist_steps={"drama": polluted},
    )
    assert "掌柜拨算盘。" in seeded
    assert "上轮旧宫格站位" not in seeded
    assert "【角色道具宫格分布图】" not in seeded


def test_framing_seed_strips_backtick_and_orphan_grid_maps():
    from app.services.scene_subskill_pipeline_runner import strip_prior_derived_environment_sections

    polluted = (
        "[SCENE_START:EP01_SC01]\n"
        "文戏增强已完成的正文，足够长以便续跑时识别为可用落库，长度须超过一百字门槛，不得当成空壳。\n"
        "[BEAT_START:B1]\n"
        "掌柜拨算盘。\n"
        "`【角色道具宫格分布图】`\n"
        "基准=主环境:旧茶馆｜九宫与衍生无关\n"
        "CHAR:[@掌柜]｜宫格=中2列×中2行｜方式=相对｜站位=反引号旧宫格\n"
        "机位=九宫外:南侧外｜望=北｜景别=MCU｜当前环境=ENV:[0度旧茶馆]\n"
        "[BEAT_END:B1]\n"
        "[BEAT_START:B2]\n"
        "客人进门。\n"
        "### 角色道具宫格分布图\n"
        "CHAR:[@客人]｜宫格=西1列×南3行｜方式=相对｜站位=井号旧宫格\n"
        "[BEAT_END:B2]\n"
        "[SCENE_END:EP01_SC01]"
    )
    stripped = strip_prior_derived_environment_sections(polluted)
    assert "掌柜拨算盘。" in stripped
    assert "客人进门。" in stripped
    assert "反引号旧宫格" not in stripped
    assert "井号旧宫格" not in stripped
    assert "角色道具宫格分布图" not in stripped

    combat_seed = seed_scene_block_for_start(
        start_group="combat",
        raw_scene_block=STAGING_OK,
        persist_steps={"drama": polluted},
    )
    assert "掌柜拨算盘。" in combat_seed
    assert "反引号旧宫格" not in combat_seed
    assert "【角色道具宫格分布图】" not in combat_seed


def test_world_layout_keeps_placement_map_while_dropping_camera_lock():
    from app.services.scene_subskill_pipeline_runner import strip_prior_derived_environment_sections

    draft = (
        "[SCENE_START:EP01_SC01]\n"
        "【全场调度】\n"
        "开场=CHAR:[@甲]｜锚=八仙桌北椅｜X=轴上｜Y=轴上｜Z=椅面\n"
        "【/全场调度】\n"
        "[BEAT_START:1]\n"
        "甲坐在椅上。\n"
        "【取景锁定】\n"
        "当前环境=ENV:[茶室]｜景别=MCU｜构图=中心｜镜头角度=平\n"
        "【角色道具世界分布图】\n"
        "物理建置变=变\n"
        "人=CHAR:[@甲]｜东=0｜北=0.4｜底=0.45｜沿东=0.45｜沿北=0.25｜高=1.25｜姿态=坐｜朝向=南\n"
        "基准=主环境:茶室｜轴=X线=东西，东为正\n"
        "CHAR:[@甲]｜在场=仍在｜方式=相对｜锚=八仙桌北椅｜X=轴上｜Y=轴上｜Z=椅面｜姿态=坐｜朝向=南\n"
        "[BEAT_END:1]\n"
        "[SCENE_END:EP01_SC01]"
    )
    kept = strip_prior_derived_environment_sections(draft, keep_world_map=True)
    assert "甲坐在椅上。" in kept
    assert "【全场调度】" in kept
    assert "【角色道具世界分布图】" in kept
    assert "物理建置变=变" in kept
    assert "方式=相对" in kept
    assert "基准=主环境:茶室" in kept
    assert "【取景锁定】" not in kept
    assert "景别=MCU" not in kept

    dropped = strip_prior_derived_environment_sections(draft)
    assert "甲坐在椅上。" in dropped
    assert "【角色道具世界分布图】" not in dropped
    assert "方式=相对" not in dropped


def test_filter_subskill_tasks_matches_canonical_and_tail():
    tasks = [
        {"scene_id": "EP01_SC01", "scene_order": 1},
        {"scene_id": "EP01_SC02", "scene_order": 2},
    ]
    assert [row["scene_id"] for row in filter_subskill_tasks_by_target_ids(tasks, ["EP01_SC02"])] == ["EP01_SC02"]
    assert [row["scene_id"] for row in filter_subskill_tasks_by_target_ids(tasks, ["SC01"])] == ["EP01_SC01"]
    assert filter_subskill_tasks_by_target_ids(tasks, ["EP01_SC09"]) == []


def test_merge_skips_failed_scene_so_previous_draft_stays():
    merged = merge_scene_blocks_into_script(
        BASE_SCRIPT,
        [{"scene_id": "EP01_SC02", "scene_block": "应丢弃的失败稿", "failed": True}],
    )
    assert "SC02旧正文" in merged
    assert "应丢弃的失败稿" not in merged


def test_staging_rerun_reads_main_env_from_environment_plan_not_framing():
    from fastapi import HTTPException

    from app.services.scene_subskill_pipeline_runner import (
        collect_staging_main_environment_names,
        resolve_env_scene_for_staging,
    )

    env_plan = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
【场景名称】客栈对峙
[SCENE_ENV_IDENT_START:EP01_SC01]
[ENV] 名称=客栈大堂｜复用=否｜来源=新建
[SCENE_ENV_IDENT_END:EP01_SC01]
[ENV_BLOCK_START]
【主环境】客栈大堂
[ENV_BLOCK_END]
[SCENE_END:EP01_SC01]
[SCENES_BLOCK_END]
"""
    framing_only = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
【取景锁定】当前环境=ENV:[0度客栈大堂] 景别=MS
[SCENE_END:EP01_SC01]
[SCENES_BLOCK_END]
"""
    env_scene = resolve_env_scene_for_staging(env_plan, "EP01_SC01")
    assert collect_staging_main_environment_names(env_scene) == ["客栈大堂"]
    with_flashback_patch = env_plan.replace(
        "[SCENES_BLOCK_END]",
        "\n".join([
            "[ENV_SCENE_PATCH_START:EP01_SC01]",
            "[SCENE_ENV_IDENT_START:EP01_SC01]",
            "[ENV] 名称=客栈大堂｜复用=否｜来源=新建",
            "[ENV] 名称=大厦尖顶外空域｜复用=否｜来源=新建",
            "[SCENE_ENV_IDENT_END:EP01_SC01]",
            "[ENV_BLOCK_START]",
            "【主环境】大厦尖顶外空域",
            "[ENV_BLOCK_END]",
            "[ENV_SCENE_PATCH_END:EP01_SC01]",
            "[SCENES_BLOCK_END]",
        ]),
    )
    patched_scene = resolve_env_scene_for_staging(with_flashback_patch, "EP01_SC01")
    assert "大厦尖顶外空域" in patched_scene
    assert "客栈大堂" in patched_scene
    try:
        resolve_env_scene_for_staging(framing_only, "EP01_SC01")
    except HTTPException as exc:
        assert "STAGING_ENV_SCENE_MISSING" in str(exc.detail)
    else:
        raise AssertionError("framing draft must not satisfy the staging environment gate")


def test_merge_scene_blocks_keeps_other_scenes_and_tail():
    merged = merge_scene_blocks_into_script(
        BASE_SCRIPT,
        [{"scene_id": "EP01_SC02", "scene_block": NEW_SC02}],
    )
    assert "SC01旧正文" in merged
    assert "SC02新正文" in merged
    assert "SC02旧正文" not in merged
    assert "[COMPREHENSIVE_INFO_START]" in merged
    assert "Project Visual Backfill" in merged
    assert merged.count("[SCENE_START:EP01_SC01]") == 1
    assert merged.count("[SCENE_START:EP01_SC02]") == 1


def test_framing_failure_stays_on_framing_not_the_last_finished_step():
    assert scene_failure_current_step(
        marked_step="derived_framing",
        called=["drama", "combat"],
    ) == "derived_framing"
    assert scene_failure_current_step(
        marked_step="",
        called=["drama", "combat"],
    ) == "combat"
    assert scene_failure_current_step(
        marked_step="derived_framing",
        called=["drama", "combat"],
        asset_gate=True,
    ) == "wait_env_asset"


def test_classify_aspect_strategy_portrait_and_landscape():
    assert _classify_aspect_strategy("9:16") == "竖屏"
    assert _classify_aspect_strategy("3:4") == "竖屏"
    assert _classify_aspect_strategy("1:1") == "竖屏"
    assert _classify_aspect_strategy("16:9") == "横屏"
    assert _classify_aspect_strategy("21:9") == "横屏"
    assert _classify_aspect_strategy("4:3") == "横屏"


def test_subskill_aspect_ratio_injection_reads_script_line():
    block = _subskill_aspect_ratio_injection("Project Context\nAspect Ratio: 9:16\n")
    assert "Aspect Ratio: 9:16" in block
    assert "策略=竖屏" in block
    assert _pick_aspect_ratio_from_mapping(
        {"tech_params": {"visual_standard": {"aspect_ratio": "16:9"}}}
    ) == "16:9"
