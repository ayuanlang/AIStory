# -*- coding: utf-8 -*-
import asyncio
import concurrent.futures

from app.services.script_analysis_flow.environment_layout_job import (
    prepare_quad_facing_locks,
    schedule_opening_blender,
    stored_white_model_script,
)
from app.services.script_analysis_flow.environment_quad_facing import (
    camera_eye_meters,
    opening_digest,
    pose_reference_block,
    quad_facing_lock,
    screen_place,
)


_SCRIPT = """
FOCAL_MM = 35
mass("地面", "floor", east=0, north=0, along_east=6.5, along_north=7.5, height=0.1, bottom=0)
mass("南墙墙皮", "wall", east=0, north=-3.6, along_east=6.5, along_north=0.2, height=2.9, bottom=0)
mass("北墙墙皮", "wall", east=0, north=3.6, along_east=6.5, along_north=0.2, height=2.9, bottom=0)
mass("书案", "furniture", east=0, north=0, along_east=1.8, along_north=0.8, height=0.75, bottom=0, face="上")
mass("库门", "door", east=0, north=-3.5, along_east=1.6, along_north=0.08, height=2.4, bottom=0, state="半开")
mass("监控屏", "furniture", east=3.1, north=0, along_east=0.08, along_north=1.6, height=0.9, bottom=1.2, face="西")
mass("顾沉舟", "person", east=0, north=-1, along_east=0.45, along_north=0.25, height=1.8, bottom=0)
"""


def _subject_lines(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if line.startswith("[@"))


def _placement(text: str) -> str:
    clauses = []
    for line in text.splitlines():
        if line.startswith("[@"):
            clauses.append(line.split("：", 1)[-1])
    return "\n".join(clauses)


def test_facing_lock_uses_the_white_model_axes_and_skips_people():
    lock = quad_facing_lock("书斋", _SCRIPT)
    subjects = _subject_lines(lock)
    assert lock.startswith("【朝向锁】书斋")
    assert "长短边等朝向与白模不一致的，与白模保持一致" in lock
    assert "[@书案]：左上与左下用宽的一面。右上与右下用窄的一面。朝上。四格不写成朝着镜头。" in lock
    assert "左上这一格在镜头后，不点名" in lock
    assert "左下这一格在正面" in lock
    assert "半开，门板挡住洞口的一半" in lock
    assert "左上屏面朝画面左，见侧沿" in lock
    assert "右上屏面朝着镜头" in lock
    assert "左下屏面朝画面右，见侧沿" in lock
    assert "右下屏面背对镜头" in lock
    assert "[@北墙墙皮]：左上这一格在正面。右上这一格在画面左。左下这一格在镜头后，不点名。右下这一格在画面右。" in lock
    assert "[@南墙墙皮]：左上这一格在镜头后，不点名。右上这一格在画面右。左下这一格在正面。右下这一格在画面左。" in lock
    assert "顾沉舟" not in lock
    assert "米" not in subjects
    for word in ("东", "南", "西", "北"):
        assert word not in _placement(lock)


def test_north_south_long_edge_swaps_the_wide_cells():
    script = (
        'mass("卧榻", "furniture", east=0, north=0, along_east=0.9, along_north=2.1, '
        'height=0.5, bottom=0, face="上")'
    )
    lock = quad_facing_lock("卧房", script)
    assert "[@卧榻]：左上与左下用窄的一面。右上与右下用宽的一面。朝上。四格不写成朝着镜头。" in lock


def test_square_top_has_no_wide_sentence():
    script = 'mass("方几", "furniture", east=0, north=0, along_east=0.8, along_north=0.9, height=0.4, bottom=0, face="上")'
    lock = quad_facing_lock("茶室", script)
    assert "宽的一面" not in lock
    assert "窄的一面" not in lock
    assert "[@方几]：朝上。四格不写成朝着镜头。" in lock


def test_asset_design_reuses_a_stored_white_model_script_and_does_not_invent_one():
    opening = "【六面一次】\n书案在中。"
    digest = opening_digest(opening)
    assert stored_white_model_script(
        {"layout_script": _SCRIPT, "layout_opening_digest": digest},
        opening,
    ) == _SCRIPT.strip()
    assert stored_white_model_script({"layout_script": _SCRIPT, "layout_opening_digest": "other"}, opening) == ""
    assert stored_white_model_script({}, opening) == ""


def test_people_only_script_has_no_lock():
    script = 'mass("顾沉舟", "person", east=0, north=0, along_east=0.45, along_north=0.25, height=1.8, bottom=0)'
    assert quad_facing_lock("书斋", script) == ""


def test_looking_west_puts_a_north_desk_on_the_right_and_the_east_door_behind():
    assert screen_place(0, 1.35, "右下").startswith("画面右")
    assert screen_place(0, 1.35, "右上").startswith("画面左")
    assert "靠近镜头" in screen_place(0, 1.35, "左下")
    floor = {
        "name": "地面",
        "kind": "floor",
        "east": 0,
        "north": 0,
        "along_east": 6.4,
        "along_north": 7.6,
    }
    text = pose_reference_block(
        "总裁办",
        [
            floor,
            {"name": "金属长案", "kind": "furniture", "east": 0, "north": 1.35, "along_east": 2.8, "along_north": 1.0, "face": "上"},
            {"name": "哑光金属平开大门", "kind": "door", "east": 3.2, "north": -1.5, "along_east": 0.06, "along_north": 1.1, "face": "西"},
        ],
        blender=True,
    )
    desk = next(line for line in text.splitlines() if "金属长案" in line)
    door = next(line for line in text.splitlines() if "大门" in line)
    assert "右下：画面右" in desk
    assert "左下：左右中线，靠近镜头" in desk
    assert "右下：镜头后" in door
    assert "Blender 四台相机导出的画面位置" in text
    assert "不再按原点重算" in text


def test_south_cell_keeps_a_north_desk_and_copies_the_blender_phrase():
    text = pose_reference_block(
        "集团总裁办",
        [
            {
                "name": "深灰石质办公桌",
                "kind": "furniture",
                "east": 0,
                "north": 0.9,
                "along_east": 2.8,
                "along_north": 1.0,
                "face": "上",
                "place": {
                    "左上": "左右中线，远离镜头",
                    "右上": "画面左，纵深中线",
                    "左下": "左右中线，靠近镜头",
                    "右下": "画面右，纵深中线",
                },
            },
            {
                "name": "真皮高管办公椅",
                "kind": "furniture",
                "east": 0,
                "north": 1.725,
                "along_east": 0.7,
                "along_north": 0.65,
                "face": "南",
                "place": {
                    "左上": "左右中线，远离镜头",
                    "右上": "画面左，纵深中线",
                    "左下": "左右中线，靠近镜头",
                    "右下": "画面右，纵深中线",
                },
            },
        ],
        blender=True,
    )
    desk = next(line for line in text.splitlines() if "办公桌" in line)
    chair = next(line for line in text.splitlines() if "办公椅" in line)
    assert "左下：左右中线，靠近镜头" in desk
    assert "左下：镜头后" not in desk
    assert "左下：左右中线，靠近镜头" in chair


def test_camera_eye_comes_from_the_planning_row():
    assert camera_eye_meters("四宫相机=眼高=1.6米｜望北=机在南") == "1.6"
    assert camera_eye_meters("眼高=9米") == ""
    assert camera_eye_meters("没有这一行") == ""


class _QuietDb:
    def commit(self):
        return None

    def rollback(self):
        return None

    def expire_all(self):
        return None


def _patch_opening_pool(monkeypatch):
    import app.services.script_analysis_flow.environment_layout_job as job

    submitted = []

    def fake_submit(fn, *args):
        submitted.append((fn, args))
        future = concurrent.futures.Future()
        future.set_result("")
        return future

    monkeypatch.setattr(job._OPENING_POOL, "submit", fake_submit)
    return job, submitted


def test_schedule_without_a_running_loop_queues_on_the_thread_pool(monkeypatch):
    job, submitted = _patch_opening_pool(monkeypatch)
    key = (1, 1, "甲", opening_digest("开篇"))
    job._OPENING_JOBS.pop(key, None)
    schedule_opening_blender(project_id=1, episode_id=1, user_id=1, openings={"甲": "开篇"})
    assert submitted
    assert isinstance(job._OPENING_JOBS[key], concurrent.futures.Future)
    job._OPENING_JOBS.pop(key, None)


def test_quad_facing_locks_return_a_finished_job_without_waiting(monkeypatch):
    import app.services.script_analysis_flow.environment_layout_job as job

    opening = "开篇"
    title = "集团总裁办"
    key = (271, 440, title, opening_digest(opening))
    finished = concurrent.futures.Future()
    finished.set_result("【朝向锁】集团总裁办\n四台相机导出\n已完成")
    job._OPENING_JOBS[key] = finished
    monkeypatch.setattr(job, "_main_environment_entity", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.list_main_environment_draft_names",
        lambda text: [title],
    )
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.extract_named_design_openings",
        lambda text: {title.lower(): opening},
    )

    async def _go():
        return await prepare_quad_facing_locks(
            _QuietDb(),
            project_id=271,
            episode_id=440,
            source_text="x",
            user_id=3,
        )

    try:
        assert asyncio.run(_go()) == "【朝向锁】集团总裁办\n四台相机导出\n已完成"
    finally:
        job._OPENING_JOBS.pop(key, None)


def test_quad_facing_locks_do_not_wait_for_a_running_white_model(monkeypatch):
    import app.services.script_analysis_flow.environment_layout_job as job

    opening = "开篇"
    title = "集团总裁办"
    key = (271, 440, title, opening_digest(opening))
    running = concurrent.futures.Future()
    job._OPENING_JOBS[key] = running
    monkeypatch.setattr(job, "_main_environment_entity", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.list_main_environment_draft_names",
        lambda text: [title],
    )
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.extract_named_design_openings",
        lambda text: {title.lower(): opening},
    )

    async def _go():
        return await asyncio.wait_for(
            prepare_quad_facing_locks(
                _QuietDb(),
                project_id=271,
                episode_id=440,
                source_text="x",
                user_id=3,
            ),
            timeout=1,
        )

    try:
        assert asyncio.run(_go()) == ""
        assert job._OPENING_JOBS[key] is running
        assert not running.done()
    finally:
        job._OPENING_JOBS.pop(key, None)


def test_facing_lock_is_read_from_the_opening_while_blender_runs(monkeypatch):
    import app.services.script_analysis_flow.environment_layout_job as job

    opening = "总裁办开篇"
    title = "集团总裁办"
    key = (271, 440, title, opening_digest(opening))
    running = concurrent.futures.Future()
    job._OPENING_JOBS[key] = running
    monkeypatch.setattr(job, "_main_environment_entity", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.list_main_environment_draft_names",
        lambda text: [title],
    )
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.extract_named_design_openings",
        lambda text: {title.lower(): opening},
    )
    monkeypatch.setattr(
        "app.services.script_analysis_flow.environment_layout.script_from_opening",
        lambda text: _SCRIPT,
    )

    async def _go():
        return await prepare_quad_facing_locks(
            _QuietDb(),
            project_id=271,
            episode_id=440,
            source_text="x",
            user_id=3,
        )

    try:
        text = asyncio.run(_go())
        assert "【朝向锁】集团总裁办" in text
        assert "[@书案]" in text
        assert "【主体位置朝向】集团总裁办" in text
        assert not running.done()
    finally:
        job._OPENING_JOBS.pop(key, None)


def test_missing_camera_export_starts_blender(monkeypatch):
    job, submitted = _patch_opening_pool(monkeypatch)
    opening = "总裁办开篇"
    title = "集团总裁办"
    key = (271, 440, title, opening_digest(opening))
    job._OPENING_JOBS.pop(key, None)

    class _Entity:
        custom_attributes = {
            "layout_script": _SCRIPT,
            "layout_opening_digest": opening_digest(opening),
            "layout_pose_export": [{"name": "深灰石质办公桌", "east": 0, "north": 0.9}],
        }

    monkeypatch.setattr(job, "_main_environment_entity", lambda *args, **kwargs: _Entity())
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.list_main_environment_draft_names",
        lambda text: [title],
    )
    monkeypatch.setattr(
        "app.services.script_analysis_flow.derived_env_ingest.extract_named_design_openings",
        lambda text: {title.lower(): opening},
    )
    monkeypatch.setattr(
        "app.services.script_analysis_flow.environment_layout.script_from_opening",
        lambda text: _SCRIPT,
    )

    async def _go():
        return await prepare_quad_facing_locks(
            _QuietDb(),
            project_id=271,
            episode_id=440,
            source_text="x",
            user_id=3,
        )

    try:
        text = asyncio.run(_go())
        assert submitted
        assert submitted[0][1][3] == title
        assert "【朝向锁】" in text
    finally:
        job._OPENING_JOBS.pop(key, None)


def test_same_opening_keeps_the_pose_when_the_sheet_is_replaced():
    from app.services.script_analysis_flow.layout_style_control import drop_layout_pictures

    opening = "这一处开篇"
    attrs = {
        "layout_image_url": "http://old",
        "layout_script": "mass-script",
        "layout_opening_digest": opening_digest(opening),
        "layout_pose_export": [{"name": "桌"}],
    }
    drop_layout_pictures(attrs, opening=opening)
    assert "layout_image_url" not in attrs
    assert attrs["layout_script"] == "mass-script"
    assert attrs["layout_pose_export"] == [{"name": "桌"}]
    other = {
        "layout_script": "mass-script",
        "layout_opening_digest": opening_digest(opening),
        "layout_pose_export": [{"name": "桌"}],
    }
    drop_layout_pictures(other, opening="另一处开篇")
    assert "layout_script" not in other
    assert "layout_pose_export" not in other


def test_white_model_template_carries_eye_height_and_pose_export():
    from app.services.script_analysis_flow.environment_layout_blender import white_model_source

    text = white_model_source("FOCAL_MM = 35", eye="1.6")
    assert 'CAM_EYE = "1.6"' in text
    assert "pose.json" in text
