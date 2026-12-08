# -*- coding: utf-8 -*-
import io

from PIL import Image

from app.schemas.generation import GenerationRequest
from app.services.script_analysis_flow.camera_adjust import (
    CameraAdjustError,
    camera_messages,
    camera_paint_prompt,
    format_camera_script,
    parse_camera_script,
)
from app.services.script_analysis_flow.environment_layout_blender import (
    parse_layout_view,
    white_model_source,
)

SCRIPT = "\n".join([
    "CAM east=-1.20 north=-4.00 high=1.60",
    "AIM east=0.00 north=0.00 high=0.90",
    "FOCAL 35",
])


def test_camera_script_reads_three_lines():
    camera = parse_camera_script("说明\n" + SCRIPT)
    assert camera["east"] == -1.2
    assert camera["north"] == -4
    assert camera["aim_high"] == 0.9
    assert camera["focal"] == 35
    again = parse_camera_script(format_camera_script(camera))
    assert again["focal"] == 35


def test_camera_script_rejects_a_missing_line():
    try:
        parse_camera_script("CAM east=0 north=-3 high=1.6\nFOCAL 35")
    except CameraAdjustError as exc:
        assert "AIM" in str(exc)
    else:
        raise AssertionError("missing AIM was accepted")


def test_camera_script_rejects_a_lens_inside_the_room_scale():
    try:
        parse_camera_script("CAM east=0 north=0 high=1\nAIM east=0 north=0.2 high=1\nFOCAL 12")
    except CameraAdjustError:
        return
    raise AssertionError("bad focal and gap were accepted")


def test_paint_prompt_keeps_the_clean_plate_as_style():
    text = camera_paint_prompt("再靠近桌子，略俯")
    assert "净板" in text
    assert "白模" in text
    assert "16:9" in text
    assert "再靠近桌子" in text


def test_derived_paint_prompt_uses_the_derived_picture():
    text = camera_paint_prompt("再靠近桌子", derived=True)
    assert "衍生环境图" in text
    assert "净板" not in text
    assert "白模" in text


def test_camera_messages_attach_the_layout_plate():
    messages = camera_messages("从南边看向桌子", "桌子 东=0 北=0", "https://cdn.example/plate.png", "这一处当前是270度。")
    user = messages[1]["content"]
    assert isinstance(user, list)
    assert user[0]["text"].startswith("按用户的要求")
    assert "270度" in user[0]["text"]
    assert user[1]["image_url"]["url"] == "https://cdn.example/plate.png"


def test_adjust_view_is_one_clay_camera():
    parsed = parse_layout_view("adjust")
    assert parsed["file"] == "adjust"
    assert parsed["volume"] is True
    source = white_model_source("mass('地', 'floor', east=0, north=0, along_east=4, along_north=4, height=0.1, bottom=0)", "adjust", "", {
        "east": -1.2,
        "north": -4,
        "high": 1.6,
        "aim_east": 0,
        "aim_north": 0,
        "aim_high": 0.9,
        "focal": 35,
    })
    assert 'VIEW = "adjust"' in source
    assert 'CAM_EAST = "-1.2"' in source or "CAM_EAST = \"-1.2\"" in source
    assert 'AIM_NORTH = "0"' in source
    assert 'CAM_FOCAL = "35"' in source
    assert 'SHOT_EAST = ""' in source


def test_generation_request_keeps_camera_adjust():
    req = GenerationRequest(prompt="上色", camera_adjust=True, ref_image_url=["a.png", "b.png"])
    assert req.camera_adjust is True


def test_blender_renders_one_adjusted_clay_frame():
    from app.services.script_analysis_flow.environment_layout_blender import (
        LayoutRenderError,
        blender_executable,
        render_white_model,
    )
    try:
        blender_executable()
    except LayoutRenderError:
        return
    script = "\n".join([
        "FOCAL_MM = 35",
        'mass("地面", "floor", east=0, north=0, along_east=6, along_north=8, height=0.1, bottom=0)',
        'mass("南墙", "wall", east=0, north=-4, along_east=6, along_north=0.2, height=2.8, bottom=0)',
        'mass("北墙", "wall", east=0, north=4, along_east=6, along_north=0.2, height=2.8, bottom=0)',
        'mass("东墙", "wall", east=3, north=0, along_east=0.2, along_north=8, height=2.8, bottom=0)',
        'mass("西墙", "wall", east=-3, north=0, along_east=0.2, along_north=8, height=2.8, bottom=0)',
        'mass("桌子", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0, shape="案")',
    ])
    binary = render_white_model(script, view="adjust", shot={
        "east": 0.0,
        "north": -6.0,
        "high": 1.6,
        "aim_east": 0.0,
        "aim_north": 0.0,
        "aim_high": 1.1,
        "focal": 35,
    })
    assert binary.startswith(b"\x89PNG")
    image = Image.open(io.BytesIO(binary))
    assert image.size == (1280, 720)
