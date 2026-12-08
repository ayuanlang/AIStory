# -*- coding: utf-8 -*-
from types import SimpleNamespace

from app.services.script_analysis_flow.layout_style_control import (
    PAINT_FROM_CLAY,
    PAINT_THEN_CORRECT,
    apply_environment_style_refs,
    mark_style_paint,
    motion_plate,
    oblique_reference_urls,
    plate_reuse_key,
    style_paint_request,
)


def test_line_sheet_is_the_paint_base():
    plan = style_paint_request(
        clay_url="clay.png",
        control_url="control.png",
        line_url="line.png",
        style_url="",
        requested="",
    )
    assert plan["refs"] == ["line.png"]
    assert "线稿四宫" in plan["prefix"]
    assert "黑线不画进成图" in plan["prefix"]
    assert "明暗轮廓" not in plan["prefix"]
    corrected = style_paint_request(
        clay_url="clay.png",
        control_url="control.png",
        line_url="line.png",
        style_url="painted.png",
        requested="",
    )
    assert corrected["refs"] == ["painted.png", "line.png"]
    assert "线稿" in corrected["prefix"]


def test_control_contour_is_the_paint_base():
    plan = style_paint_request(clay_url="clay.png", control_url="control.png", style_url="", requested="")
    assert plan["refs"] == ["control.png"]
    assert "明暗轮廓" in plan["prefix"]
    assert "灰阶" in plan["prefix"]
    assert "锁定方向、大小和位置" in plan["prefix"]
    assert "不抄白模的具体块体" in plan["prefix"]
    corrected = style_paint_request(
        clay_url="clay.png",
        control_url="control.png",
        style_url="painted.png",
        requested=PAINT_FROM_CLAY,
    )
    assert corrected["mode"] == PAINT_FROM_CLAY
    assert corrected["refs"] == ["control.png"]
    kept = style_paint_request(
        clay_url="clay.png",
        control_url="control.png",
        style_url="painted.png",
        requested="",
    )
    assert kept["refs"] == ["painted.png", "control.png"]


def test_new_clay_paints_from_the_clay_only():
    plan = style_paint_request(clay_url="clay.png", style_url="", requested="")
    assert plan["mode"] == PAINT_FROM_CLAY
    assert plan["refs"] == ["clay.png"]
    assert "核对方向、大小和位置" in plan["prefix"]
    assert "不抄白模的具体块体" in plan["prefix"]
    assert plan["exclusive"] is True


def test_explicit_clay_paint_does_not_keep_the_old_sheet():
    plan = style_paint_request(clay_url="clay.png", style_url="painted.png", requested=PAINT_FROM_CLAY)
    assert plan["mode"] == PAINT_FROM_CLAY
    assert plan["refs"] == ["clay.png"]
    assert "核对方向、大小和位置" in plan["prefix"]
    assert "不抄白模的具体块体" in plan["prefix"]
    assert plan["exclusive"] is True


def test_existing_painting_corrects_when_the_mode_is_open():
    plan = style_paint_request(clay_url="clay.png", style_url="painted.png", requested="")
    assert plan["mode"] == PAINT_THEN_CORRECT
    assert plan["refs"] == ["painted.png", "clay.png"]
    assert plan["exclusive"] is True


def test_explicit_correct_keeps_the_painted_sheet_and_the_clay():
    plan = style_paint_request(
        clay_url="clay.png",
        style_url="painted.png",
        requested=PAINT_THEN_CORRECT,
    )
    assert plan["mode"] == PAINT_THEN_CORRECT
    assert plan["refs"] == ["painted.png", "clay.png"]
    assert "材质" in plan["prefix"]


def test_reuse_key_and_still_camera_overlay():
    assert plate_reuse_key("集团总裁办", "", 45) == "集团总裁办|无|45"
    assert plate_reuse_key("集团总裁办", "破", 405) == "集团总裁办|破|45"
    assert motion_plate(False) == {"plates": 1, "overlay": True, "write_back": False}
    assert motion_plate(True)["plates"] == 2
    assert motion_plate(True)["overlay"] is False


def test_oblique_refs_are_clay_then_the_two_visible_cells():
    attrs = {
        "layout_image_url": "clay.png",
        "quad_cell_images": {
            "cells": {
                "左上": "north.png",
                "右上": "east.png",
                "左下": "south.png",
                "右下": "west.png",
            }
        },
    }
    assert oblique_reference_urls(attrs, ["望北", "望东"]) == [
        "clay.png",
        "north.png",
        "east.png",
    ]


def test_mark_style_paint_does_not_overwrite_a_correction():
    attrs = {"style_paint": PAINT_THEN_CORRECT}
    assert mark_style_paint(attrs)["style_paint"] == PAINT_THEN_CORRECT
    assert mark_style_paint({})["style_paint"] == PAINT_FROM_CLAY


def test_main_environment_call_drops_the_facing_only_note():
    entity = SimpleNamespace(
        type="environment",
        name="集团总裁办",
        image_url="",
        generation_prompt_cn="四宫",
        custom_attributes={
            "is_main_environment": True,
            "layout_image_url": "clay.png",
            "layout_line_url": "line.png",
            "style_paint": PAINT_FROM_CLAY,
        },
    )
    note = "项目视觉类型：实拍\n朝向参考：第一张参考图是这一处的白模线稿四宫。它只锁定每一格里每一具哪一面朝哪。\n\n【四向拼图】"
    prompt, refs = apply_environment_style_refs(entity, note, ["clay.png"], None)
    assert "朝向参考" not in prompt
    assert "项目视觉类型" in prompt
    assert "线稿四宫" in prompt
    assert "不抄白模的具体块体" in prompt
    assert "【四向拼图】" in prompt
    assert refs == ["line.png"]


def test_main_environment_call_attaches_the_clay():
    entity = SimpleNamespace(
        type="environment",
        name="集团总裁办",
        image_url="",
        generation_prompt_cn="四宫",
        custom_attributes={
            "is_main_environment": True,
            "layout_image_url": "clay.png",
            "style_paint": PAINT_FROM_CLAY,
        },
    )
    prompt, refs = apply_environment_style_refs(entity, "上色", None, None)
    assert "核对方向、大小和位置" in prompt
    assert "不抄白模的具体块体" in prompt
    assert refs == ["clay.png"]


def test_consistency_edit_keeps_the_painted_sheet_then_the_line():
    entity = SimpleNamespace(
        type="environment",
        name="集团总裁办",
        image_url="painted.png",
        generation_prompt_cn="四宫",
        custom_attributes={
            "is_main_environment": True,
            "layout_image_url": "clay.png",
            "layout_line_url": "line.png",
            "style_paint": PAINT_FROM_CLAY,
        },
    )
    prompt = "改右上格的门。\n第一张是要改的原图。第二张是同一处的白模四宫。"
    kept, refs = apply_environment_style_refs(
        entity,
        prompt,
        ["painted.png", "clay.png"],
        None,
        keep_source=True,
    )
    assert kept == prompt
    assert refs == ["painted.png", "line.png"]
    _, paint_refs = apply_environment_style_refs(entity, "上色", ["painted.png", "clay.png"], None)
    assert paint_refs == ["line.png"]


def test_consistency_edit_of_a_cell_keeps_the_crop_and_the_white_model():
    entity = SimpleNamespace(
        type="environment",
        name="90度厨房",
        image_url="",
        generation_prompt_cn="右上格",
        custom_attributes={"derived_kind": "first_cut", "view_angle_from_main": 90},
    )
    prompt = "改这一格的门。第一张是要改的原图。"
    kept, refs = apply_environment_style_refs(
        entity,
        prompt,
        ["crop.png", "clay.png"],
        None,
        keep_source=True,
    )
    assert kept == prompt
    assert refs == ["crop.png", "clay.png"]


def test_derived_main_keeps_the_caller_reference():
    entity = SimpleNamespace(
        type="environment",
        name="集团总裁办_抬镜",
        image_url="https://cdn.example/stored-sheet.png",
        generation_prompt_cn="抬镜",
        custom_attributes={
            "derived_kind": "derived_main",
            "main_environment": "集团总裁办",
            "state_delta": "镜头沿望向往前移；本拍可见主体仍在画内；桌与地面不改",
        },
    )
    parent = "https://cdn.example/parent-quad.png"
    prompt, refs = apply_environment_style_refs(entity, "按参考图改机位", [parent], None)
    assert prompt == "按参考图改机位"
    assert refs == [parent]


def test_oblique_call_attaches_clay_and_neighbour_cells_without_a_database():
    entity = SimpleNamespace(
        type="environment",
        name="45度集团总裁办",
        project_id=1,
        image_url="",
        generation_prompt_cn="结构=这一机位粘土",
        custom_attributes={
            "derived_kind": "oblique",
            "view_angle_from_main": 45,
            "main_environment": "集团总裁办",
            "is_main_environment": False,
        },
    )
    prompt, refs = apply_environment_style_refs(entity, "上色", ["caller.png"], None)
    assert "望北" in prompt and "望东" in prompt
    assert "望南" not in prompt
    assert refs == ["caller.png"]


def test_quad_split_and_contour_keep_a_matching_sheet():
    from PIL import Image, ImageDraw

    from app.services.script_analysis_flow.layout_style_control import contours_hold, split_quad_image

    image = Image.new("RGB", (200, 100), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 80, 40), fill=(80, 80, 80))
    draw.rectangle((120, 60, 180, 90), fill=(40, 40, 40))
    cells = split_quad_image(image)
    assert set(cells) == {"左上", "右上", "左下", "右下"}
    assert cells["左上"].size == (100, 50)
    assert contours_hold(image, image) is True
    blank = Image.new("RGB", (200, 100), "white")
    assert contours_hold(image, blank) is False


def test_clay_script_drops_people_and_loose_props():
    from app.services.script_analysis_flow.environment_layout import script_without_bodies

    script = "\n".join(
        [
            'mass("桌", "furniture", east=0, north=0, along_east=1, along_north=1, height=0.7)',
            'mass("人", "person", east=1, north=0, along_east=0.4, along_north=0.4, height=1.7)',
            'mass("杯", "prop", east=0, north=0, along_east=0.1, along_north=0.1, height=0.1)',
        ]
    )
    kept = script_without_bodies(script)
    assert "桌" in kept
    assert "person" not in kept
    assert "prop" not in kept


def test_layout_view_keeps_named_plates_as_lines_and_yaw_as_volume():
    from app.services.script_analysis_flow.environment_layout_blender import (
        LayoutRenderError,
        parse_layout_view,
    )

    sheet = parse_layout_view("")
    assert sheet["volume"] is True and sheet["yaw"] == ""
    yaw = parse_layout_view("405")
    assert yaw == {"file": "45", "yaw": "45", "clay": "1", "volume": True, "motion": ""}
    north = parse_layout_view("north")
    assert north["volume"] is False and north["clay"] == "0"
    from app.services.script_analysis_flow.environment_layout_blender import _BLENDER_TEMPLATE

    clay = _BLENDER_TEMPLATE.format(
        script_b64="YQ==",
        view="",
        yaw="",
        clay="1",
        motion_b64="YQ==",
        shot_east="",
        shot_north="",
        shot_height="",
        shot_look="",
        shot_fov="",
        cam_east="",
        cam_north="",
        cam_high="",
        aim_east="",
        aim_north="",
        aim_high="",
        cam_focal="",
    )
    assert 'data.type = "ORTHO"' in clay
    assert 'def interior_oblique' in clay
    assert 'frame_fill(kept_points(hidden), flat)' in clay
    assert 'perspective_cell(view_name)' in clay
    assert 'loc, aim, ortho = plate_oblique()' in clay
    assert 'def behind_the_lens' in clay
    assert 'eye = min(1.8' in clay
    assert 'def reveal_stage_floor' in clay
    assert 'if locked:' in clay
    assert 'span_y, 0.3) * target_ratio' in clay
    assert '(min(xs) + max(xs)) * 0.5' in clay
    assert 'to_track_quat("-Z", "Y")' in clay
    assert 'def mesh_of' in clay
    assert 'def desk_and_seat' in clay
    assert 'Vector((flat.x, flat.y, -1.0))' in clay
    assert 'def frame_fill' in clay
    assert '0.707' not in clay
    assert '"椅" in text' not in clay
    assert '"椅" in label' not in clay
    assert 'token == "座"' in clay
    assert 'create_cone' in clay
    assert 'def plate_oblique' in clay
    assert 'def shot_mark' in clay
    assert 'def place_shot_marker' in clay
    assert 'add_box("机位"' in clay
    assert 'add_box("机脚"' in clay
    assert 'objects.new("镜头"' in clay
    assert "layout_blueprint(hidden + roofs, max(0.012, float(ortho) * 0.0016), markers)" in clay
    assert "0.08 / max(float(along_east), 0.3)" in clay
    assert "def layout_blueprint" in clay
    assert 'scene.world.color = (0.04, 0.13, 0.30)' in clay
    assert 'control_' in clay
    assert 'item["kind"] == "ceiling"' in clay
    try:
        parse_layout_view("beside")
    except LayoutRenderError:
        return
    raise AssertionError("未识别的机位应当拒绝")
