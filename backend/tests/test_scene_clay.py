# -*- coding: utf-8 -*-
from app.services.script_analysis_flow.environment_layout_blender import parse_layout_view, white_model_source
from app.services.script_analysis_flow.scene_clay import (
    beat_clay_view,
    clay_scene_markers,
    beat_mass_script,
    beat_physical_plan,
    beat_shot_camera,
    stored_physical_script,
    fit_head_in_frame,
    clear_shot_camera,
    clay_image_urls,
    compose_scene_script,
    reference_block,
    user_message_content,
)


SCENE = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜罗盘朝向=北
【/白模测算】
【白模测算】
环境=后院｜原点=石井｜东0北0
具=石井｜东=0｜北=0｜底=0｜沿东=1.2｜沿北=1.2｜高=0.8
人=CHAR:[@乙]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜罗盘朝向=南
【/白模测算】
[BEAT_START:1]
人=CHAR:[@甲]｜拍=1｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
镜=B1｜东=0｜北=-2｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""


def test_opening_script_uses_the_beat_and_skips_the_measurement_block():
    script = compose_scene_script(SCENE)
    assert "八仙桌" not in script
    assert "石井" not in script
    assert 'mass("CHAR:[@甲]", "person", east=1.2' in script
    assert "CHAR:[@乙]" not in script


def test_unchanged_beat_keeps_the_previous_physical_pose():
    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
[BEAT_END:1]
[BEAT_START:2]
物理建置变=不变
占用=客栈大堂
[BEAT_END:2]
[BEAT_START:3]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
[BEAT_END:3]
"""
    plans = beat_physical_plan(text)
    assert [row["change"] for row in plans] == ["变", "不变", "变"]
    assert plans[1]["source"] == "1"
    held = beat_mass_script(text, "2", {"客栈大堂": 'mass("八仙桌", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0)'})
    moved = beat_mass_script(text, "3", {"客栈大堂": 'mass("八仙桌", "furniture", east=9, north=9, along_east=1.8, along_north=0.9, height=0.75, bottom=0)'})
    assert 'mass("CHAR:[@甲]", "person", east=0' in held
    assert "east=1.2" in moved
    assert "north=9" not in held
    assert 'mass("八仙桌"' in held


def test_later_change_without_boxes_keeps_the_previous_pose():
    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
[BEAT_END:1]
[BEAT_START:2]
物理建置变=变
占用=客栈大堂
[BEAT_END:2]
"""
    plans = beat_physical_plan(text)
    assert plans[1]["people"][0]["east"] == 1.2


def test_beat_script_uses_that_beat_and_one_camera():
    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=0｜北=0.4｜底=0.45｜沿东=0.45｜沿北=0.25｜高=1.25
镜=B1｜东=0｜北=-2｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
[BEAT_START:3]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
[BEAT_END:3]
"""
    first = beat_mass_script(text, "1")
    moved = beat_mass_script(text, "3")
    assert "north=0.4" in first
    assert "east=1.2" not in first
    assert "east=1.2" in moved
    assert "八仙桌" not in moved
    camera = beat_shot_camera(text, "1")
    assert camera["look"] == "北"
    assert camera["north"] == -2
    shot = parse_layout_view("shot")
    assert shot["file"] == "shot" and shot["volume"] is True and shot["yaw"] == ""


def test_present_prop_stays_when_the_changed_beat_omits_its_box():
    text = """
【白模测算】
环境=集团总裁办｜原点=全息屏办公台｜东0北0
具=全息屏办公台｜东=0｜北=0｜底=0｜沿东=2.8｜沿北=1.0｜高=0.76｜形体=案
人=CHAR:[@楚薇]｜拍=开场｜东=0｜北=-4.23｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜姿态=站｜朝向=北
件=PROP:[红酒杯]｜拍=开场｜东=0.25｜北=-4.23｜底=1.05｜沿东=0.10｜沿北=0.10｜高=0.20｜形体=体｜姿态=无｜朝向=北
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=集团总裁办
人=CHAR:[@陆沉]｜东=0｜北=2.125｜底=0.45｜沿东=0.45｜沿北=0.25｜高=1.25｜姿态=坐｜朝向=南
件=PROP:[红酒杯]｜东=0.25｜北=-4.23｜底=1.05｜沿东=0.10｜沿北=0.10｜高=0.20｜形体=体｜姿态=无｜朝向=北
[BEAT_END:1]
[BEAT_START:2]
物理建置变=变
占用=集团总裁办
人=CHAR:[@楚薇]｜东=1.80｜北=2.375｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜姿态=站｜朝向=北
PROP:[红酒杯]｜在场=仍在｜方式=配饰｜挂靠=CHAR:[@楚薇]
[BEAT_END:2]
"""
    plans = beat_physical_plan(text)
    assert plans[0]["props"][0]["east"] == 0.25
    assert plans[1]["props"][0]["east"] == 0.25
    assert plans[1]["props"][0]["north"] == -4.23
    held = beat_mass_script(text, "2")
    assert 'mass("PROP:[红酒杯]", "prop"' in held
    assert 'shape="体"' in held
    alone = beat_mass_script(text, "1")
    assert 'mass("PROP:[红酒杯]", "prop"' in alone
    from app.services.script_analysis_flow.scene_clay import _names_missing_form

    assert _names_missing_form(
        'mass("PROP:[红酒杯]", "prop", east=0.25, north=-4.23, along_east=0.1, along_north=0.1, height=0.2, bottom=1.05)'
    ) == []


def test_clay_reads_the_physical_script_and_leaves_the_camera_out():
    record = {
        "beats": {
            "1": {"script": 'FOCAL_MM = 35\nmass("甲", "person", east=0, north=0.4, along_east=0.45, along_north=0.25, height=1.25, bottom=0.45)'},
            "2": {},
        }
    }
    held = stored_physical_script(record, {"beat": "2", "change": "不变", "source": "1"})
    assert 'mass("甲"' in held
    assert "camera" not in held
    assert stored_physical_script(record, {"beat": "3", "change": "变", "source": "3"}) == ""


def test_reference_block_and_image_parts():
    record = {
        "opening_url": "https://example.test/open.png",
        "beats": [
            {"beat": "1", "look": "北", "url": "https://example.test/north.png"},
            {"beat": "2", "look": "南", "url": "https://example.test/north.png"},
        ],
    }
    block = reference_block(record)
    assert "开场=https://example.test/open.png" in block
    assert "1｜望=北｜https://example.test/north.png" in block
    assert clay_image_urls(record) == [
        "https://example.test/open.png",
        "https://example.test/north.png",
    ]
    parts = user_message_content("正文", clay_image_urls(record))
    assert parts[0]["type"] == "text"
    assert parts[1]["image_url"]["url"].endswith("open.png")
    assert user_message_content("正文", []) == "正文"


def test_framing_camera_stays_outside_the_near_face():
    text = """
【白模测算】
人=CHAR:[@林薇薇]｜拍=开场｜东=0｜北=1.8｜底=0｜沿东=0.5｜沿北=0.5｜高=1.7｜眼高=1.60
【/白模测算】
[BEAT_START:1]
望=北｜景别=CU｜机位距=贴身｜主拍对象=CHAR:[@林薇薇]
[BEAT_END:1]
"""
    camera = beat_shot_camera(text, "1")
    assert camera["look"] == "北"
    assert camera["east"] == 0
    assert camera["north"] == 1.15
    assert camera["height"] == 1.6
    assert camera["field"] == 47
    source = white_model_source(
        'mass("CHAR:[@林薇薇]", "person", east=0, north=1.8, along_east=0.5, along_north=0.5, height=1.7, bottom=0)\n',
        "shot",
        shot=camera,
    )
    assert 'VIEW = "shot"' in source
    assert "describe.json" in source
    shot_branch = source.split('elif VIEW == "shot":', 1)[1].split('elif VIEW == "adjust":', 1)[0]
    assert "clear_shot_lens" not in shot_branch
    assert "shot_focus" not in shot_branch
    assert "aim = origin + look * 2.4" in shot_branch
    assert "plate_oblique()" not in shot_branch
    assert 'SHOT_NORTH = "1.15"' in source
    assert 'SHOT_LOOK = "北"' in source
    assert 'SHOT_FOV = "47"' in source
    assert "林薇薇" not in source.split("exec(SCRIPT", 1)[0]
    plate = white_model_source(
        'mass("桌", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0)\n',
        "plate",
        shot=camera,
    )
    assert 'VIEW = "plate"' in plate
    assert 'SHOT_LOOK = "北"' in plate
    assert 'SHOT_NORTH = "1.15"' in plate
    office = white_model_source(
        'mass("桌", "furniture", east=0, north=0, along_east=2.8, along_north=1.4, height=0.75, bottom=0)\n',
        "plate",
        shot={"east": -0.4, "north": 1.025, "height": 1.15, "look": "东", "field": 29},
    )
    assert 'SHOT_EAST = "-0.4"' in office
    assert 'SHOT_LOOK = "东"' in office
    assert 'objects.new("机身"' in office
    assert "def place_shot_marker" in plate
    import ast
    ast.parse(plate)
    ast.parse(source)
    assert 'if VIEW == "shot"' in source
    assert source.count("obj.color = (0.97, 0.97, 0.95, 1.0)") >= 2
    overlay = white_model_source(
        'mass("桌", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0)\n'
        'mass("CHAR:[@甲]", "person", east=0, north=1, along_east=0.46, along_north=0.25, height=1.35, bottom=0.45, pose="坐")\n',
        "overlay",
        shot=camera,
    )
    assert 'VIEW = "overlay"' in overlay
    assert 'VIEW not in ("plate", "overlay")' in overlay
    assert 'item["kind"] in ("person", "prop")' in overlay
    ast.parse(overlay)


def test_shot_clay_steps_out_of_a_wall_and_stays_white():
    from PIL import Image
    import io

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
        'mass("地面", "floor", 0, 0, 8, 8, 0.1, 0)',
        'mass("东墙", "wall", 3.2, 0, 0.24, 7.6, 3.2, 0)',
        'mass("椅", "furniture", 0, 0.9, 0.7, 0.65, 1.05, 0, face="南", shape="座")',
        'mass("CHAR:[@人]", "person", 0, 0.9, 0.46, 0.25, 1.35, 0.45, face="南", pose="坐")',
        'light("壁灯", 0, 2.4, 2.2)',
    ])
    binary = render_white_model(script, view="shot", shot={
        "east": 2.4,
        "north": 0.9,
        "height": 1.15,
        "look": "西",
        "field": 47,
    })
    image = Image.open(io.BytesIO(binary)).convert("RGB")
    pixels = list(image.getdata())
    gold = sum(1 for r, g, b in pixels if r > 180 and r > g + 25 and g > b + 30)
    assert gold < len(pixels) * 0.002
    dark = sum(1 for r, g, b in pixels if r < 40 and g < 40 and b < 40)
    assert dark < len(pixels) * 0.01
    bright = sum(1 for r, g, b in pixels if r > 180 and abs(r - g) < 18 and abs(g - b) < 18)
    assert bright > len(pixels) * 0.15


def test_close_mirror_backs_up_until_the_head_and_shoulders_fit():
    script = """
mass("深青拉丝转椅", "furniture", east=0, north=1.53, along_east=0.7, along_north=0.65, height=1.05, bottom=0)
mass("CHAR:[@林薇薇]", "person", east=0, north=1.8, along_east=0.5, along_north=0.5, height=1.7, bottom=0, pose="站")
mass("CHAR:[@韩坤全息]", "person", east=0, north=0, along_east=0.5, along_north=0.5, height=1.7, bottom=0.76)
"""
    held = fit_head_in_frame(
        {"east": 0.0, "north": 1.3, "height": 1.6, "look": "北", "field": 47, "subject": "CHAR:[@林薇薇]"},
        script.replace(', pose="站"', ""),
    )
    assert held["north"] == 1.3
    fitted = fit_head_in_frame(
        {"east": 0.0, "north": 1.3, "height": 1.6, "look": "北", "field": 47, "subject": "CHAR:[@林薇薇]"},
        script,
    )
    assert fitted["look"] == "北"
    assert fitted["east"] == 0
    assert fitted["north"] > 0.25
    assert fitted["north"] < 0.8
    assert fitted["field"] == 47
    assert fitted["height"] == 1.6


def test_wide_shot_stops_at_the_closed_wall_and_opens_the_field():
    script = """
mass("石材门框墙", "wall", east=0, north=-3.8, along_east=6.4, along_north=0.24, height=3.8, bottom=0)
mass("深色复合门", "door", east=0, north=-3.8, along_east=1.1, along_north=0.06, height=2.2, bottom=0, state="全关")
mass("CHAR:[@陆沉]", "person", east=0, north=0.825, along_east=0.45, along_north=0.25, height=1.25, bottom=0.45, pose="坐", face="南")
mass("CHAR:[@楚薇]", "person", east=0, north=-1.6, along_east=0.45, along_north=0.25, height=1.7, bottom=0, pose="站", face="北")
"""
    fitted = fit_head_in_frame(
        {
            "east": 0.0,
            "north": -3.4,
            "height": 1.15,
            "look": "北",
            "field": 47,
            "subject": "CHAR:[@陆沉]",
            "shot_size": "WS",
        },
        script,
    )
    assert fitted["look"] == "北"
    assert fitted["height"] == 1.15
    assert fitted["east"] == 0
    assert fitted["north"] <= -3.4
    assert fitted["north"] > -3.68
    assert fitted["field"] == 107


def test_pipeline_plates_have_no_camera_and_unchanged_beats_reuse(monkeypatch, tmp_path):
    import asyncio

    from app.services.script_analysis_flow import scene_clay

    calls = []

    def fake_render(script, view, shot=None, describe_out=None):
        calls.append((view, shot))
        return b"png"

    monkeypatch.setattr(scene_clay, "_render", fake_render)
    monkeypatch.setattr(scene_clay, "_upload", lambda binary, user_id: "plate.png")
    monkeypatch.setattr(scene_clay, "_record_path", lambda *_args: str(tmp_path / "clay.json"))
    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
[BEAT_END:1]
[BEAT_START:2]
物理建置变=不变
占用=客栈大堂
[BEAT_END:2]
[BEAT_START:3]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
[BEAT_END:3]
"""
    asyncio.run(scene_clay.render_beat_plates_without_camera(
        layout_text=text,
        layout_scripts={},
        user_id=7,
        project_id=1,
        episode_id=1,
        scene_id="SC01",
    ))
    assert calls == []
    record = scene_clay.load_scene_clay(1, 1, "SC01")
    assert record["beats"]["1"]["physical_url"] == ""
    assert record["beats"]["2"]["reused"] is True
    assert record["beats"]["2"]["script"] == record["beats"]["1"]["script"]
    assert "east=1.2" in record["beats"]["3"]["script"]


def test_angle_export_reads_the_stored_script(monkeypatch, tmp_path):
    import asyncio

    from app.services.script_analysis_flow import scene_clay

    def fake_render(script, view, shot=None, describe_out=None):
        if view == "shot":
            assert shot["look"] == "北"
            describe_out.append({
                "name": "CHAR:[@甲]",
                "kind": "person",
                "east": 1.2,
                "north": 0,
                "bottom": 0,
                "along_east": 0.45,
                "along_north": 0.25,
                "height": 1.7,
                "face": "北",
                "pose": "站",
            })
        return b"png"

    monkeypatch.setattr(scene_clay, "_render", fake_render)
    monkeypatch.setattr(scene_clay, "_upload", lambda binary, user_id: f"{view_name(binary)}.png")
    monkeypatch.setattr(scene_clay, "_record_path", lambda *_args: str(tmp_path / "clay.json"))

    def view_name(_binary):
        return "shot"

    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜朝向=北
镜=B1｜东=0｜北=-2｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    block = asyncio.run(scene_clay.angle_text_for_staging(
        plate_task=None,
        layout_text=text,
        framing_text=text,
        layout_scripts={},
        user_id=7,
        project_id=1,
        episode_id=1,
        scene_id="SC01",
    ))
    assert "东=1.20" in block
    assert "名=CHAR:[@甲]" in block
    assert "朝向=北" in block


def test_physical_pastes_people_on_the_layout_board(monkeypatch, tmp_path):
    import asyncio
    import io

    from PIL import Image

    from app.services.script_analysis_flow import scene_clay

    calls = []

    def fake_render(script, view, shot=None, describe_out=None):
        calls.append((view, None if shot is None else shot.get("look")))
        assert "CHAR:[@甲]" in script
        assert "八仙桌" in script
        overlay = Image.new("RGBA", (4, 4), (10, 33, 77, 255))
        overlay.putpixel((1, 1), (255, 117, 15, 255))
        buffer = io.BytesIO()
        overlay.save(buffer, format="PNG")
        return buffer.getvalue()

    monkeypatch.setattr(scene_clay, "_render", fake_render)
    monkeypatch.setattr(scene_clay, "_upload", lambda binary, user_id: "physical.png")
    monkeypatch.setattr(scene_clay, "_record_path", lambda *_args: str(tmp_path / "clay.json"))
    monkeypatch.setattr(scene_clay, "_layout_plate_image", lambda _url: Image.new("RGB", (4, 4), (8, 40, 90)))

    async def keep(script, *_args, **_kwargs):
        return script

    monkeypatch.setattr(scene_clay, "fill_form_sheet", keep)
    text = """
[BEAT_START:1]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=0｜北=1｜底=0.45｜沿东=0.46｜沿北=0.25｜高=1.35｜姿态=坐｜朝向=南
镜=B1｜东=0｜北=-1.2｜高=1.15｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    row = asyncio.run(scene_clay.generate_beat_white_model(
        project_id=1,
        episode_id=1,
        scene_id="SC01",
        beat_id="1",
        kind="physical",
        user_id=7,
        layout_text=text,
        framing_text=text,
        layout_scripts={
            "客栈大堂": 'FOCAL_MM = 35\nmass("八仙桌", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0, shape="案")\n',
        },
        layout_plates={"客栈大堂": "https://example.test/board.png"},
    ))
    assert calls == [("overlay", "北")]
    assert row["physical_url"] == "physical.png"
    assert 'VIEW = "overlay"' in row["physical_blender"]
    assert "plate" not in calls[0][0]


def test_pending_people_stay_off_and_the_lens_leaves_the_desk():
    from app.services.script_analysis_flow.scene_clay import _present_masses

    text = """
[BEAT_START:1]
物理建置变=变
占用=集团总裁办
人=CHAR:[@陆沉]｜在场=开场｜东=0｜北=2.125｜底=0.55｜沿东=0.46｜沿北=0.25｜高=1.35｜姿态=坐｜朝向=南
人=CHAR:[@楚薇]｜在场=待入画
件=PROP:[红酒杯]｜在场=待入画
[BEAT_END:1]
"""
    plans = beat_physical_plan(text)
    assert [box["name"] for box in plans[0]["people"]] == ["CHAR:[@陆沉]"]
    assert plans[0]["props"] == []
    script = """
mass("深灰石质办公桌", "furniture", east=0, north=0.9, along_east=2.8, along_north=1, height=0.75, bottom=0, shape="案")
mass("CHAR:[@陆沉]", "person", east=0, north=2.125, along_east=0.46, along_north=0.25, height=1.35, bottom=0.55, face="南", pose="坐")
mass("CHAR:[@楚薇]", "person", east=0, north=0, along_east=0.4, along_north=0.4, height=0.2, bottom=0, pose="站", face="北")
"""
    kept = _present_masses(script, plans[0])
    assert "楚薇" not in kept
    assert "陆沉" in kept
    camera = clear_shot_camera(
        {"east": -0.4, "north": 0.6, "height": 1.15, "look": "北", "field": 29, "shot_size": "MCU"},
        kept,
    )
    assert camera["look"] == "北"
    assert camera["north"] < 0.4


def test_desk_in_front_raises_the_lens_over_the_seat():
    script = """
mass("深灰石质办公桌", "furniture", east=0, north=0.9, along_east=2.8, along_north=1, height=0.75, bottom=0, face="上", shape="案")
mass("真皮高管办公椅", "furniture", east=0, north=1.725, along_east=0.7, along_north=0.65, height=1.05, bottom=0, face="南", shape="座")
mass("CHAR:[@陆沉_重生后]", "person", east=0, north=1.793, along_east=0.46, along_north=0.25, height=1.35, bottom=0.441, face="南", pose="坐")
"""
    camera = clear_shot_camera(
        {"east": -0.4, "north": 0.6, "height": 1.15, "look": "北", "field": 29, "shot_size": "MCU"},
        script,
    )
    assert camera["look"] == "北"
    assert camera["height"] > 1.15
    edge = 1.793 - 0.11
    span = edge - float(camera["north"])
    tee = (1.40 - float(camera["north"])) / span
    sight = float(camera["height"]) + tee * (0.441 - float(camera["height"]))
    assert sight >= 0.75
    assert abs(float(camera["aim_high"]) - (0.441 + 0.115)) < 0.02
    assert float(camera["aim_north"]) == 1.793
    source = white_model_source('mass("地", "floor", 0, 0, 1, 1, 0.1, 0)\n', "shot", shot=camera)
    assert f'SHOT_AIM_HIGH = "{camera["aim_high"]}"' in source
    assert "float(SHOT_AIM_HIGH)" in source


def test_seated_parent_keeps_the_box_scale_and_the_seat_stays_in_frame():
    import math

    source = white_model_source(
        'mass("椅", "furniture", east=0, north=1.725, along_east=0.7, along_north=0.65, height=1.05, bottom=0, face="南", shape="座")\n',
        "shot",
        shot={"east": -0.4, "north": 0.6, "height": 1.15, "look": "北", "field": 29},
    )
    assert "rider.scale.copy()" in source
    assert "Matrix.Diagonal((kept.x, kept.y, kept.z, 1.0))" in source
    script = """
mass("深灰石质办公桌", "furniture", east=0, north=0.9, along_east=2.8, along_north=1, height=0.75, bottom=0, face="上", shape="案")
mass("真皮高管办公椅", "furniture", east=0, north=1.725, along_east=0.7, along_north=0.65, height=1.05, bottom=0, face="南", shape="座")
mass("CHAR:[@陆沉_重生后]", "person", east=0, north=1.793, along_east=0.46, along_north=0.25, height=1.35, bottom=0.441, face="南", pose="坐")
"""
    camera = clear_shot_camera(
        {"east": -0.4, "north": 0.6, "height": 1.15, "look": "北", "field": 29, "shot_size": "MCU"},
        script,
    )
    tan_v = math.tan(math.radians(float(camera["field"]) / 2.0)) * 9.0 / 16.0
    distance = 1.793 - float(camera["north"])
    frame_bottom = 1.15 - tan_v * distance
    assert frame_bottom <= 0.441


def test_seated_person_uses_the_chair():
    from app.services.script_analysis_flow.scene_clay import seat_on_chair

    script = """
mass("深灰石质办公桌", "furniture", east=0, north=0.9, along_east=2.8, along_north=1, height=0.75, bottom=0, face="上", shape="案")
mass("真皮高管办公椅", "furniture", east=0, north=1.725, along_east=0.7, along_north=0.65, height=1.05, bottom=0, face="南", shape="座")
mass("CHAR:[@陆沉_重生后]", "person", east=0, north=2.125, along_east=0.46, along_north=0.25, height=1.35, bottom=0.55, face="南", pose="坐")
"""
    seated = seat_on_chair(script)
    assert "north=1.793" in seated.split("陆沉")[1]
    assert "north=2.125" not in seated
    assert "bottom=0.441" in seated.split("陆沉")[1]
    assert "reach=0.373" in seated.split("陆沉")[1]
    source = white_model_source(seated, "shot", shot={"east": -0.4, "north": 0.25, "height": 1.89, "look": "北", "field": 84})
    assert "pelvis_z" in source


def test_white_model_records_when_it_was_generated(monkeypatch, tmp_path):
    import json
    import os
    from datetime import datetime

    from app.services.script_analysis_flow import scene_clay

    path = tmp_path / "clay.json"
    monkeypatch.setattr(scene_clay, "_record_path", lambda *_args: str(path))
    scene_clay._write_beat(1, 1, "SC", "1", {"clay_url": "http://x/a.png", "physical_url": "http://x/b.png"})
    fresh = scene_clay.read_beat_white_model(1, 1, "SC", "1")
    assert fresh["clay_at"] == fresh["physical_at"]
    assert len(fresh["clay_at"]) == 16
    stored = json.loads(path.read_text(encoding="utf-8"))
    del stored["beats"]["1"]["clay_at"]
    path.write_text(json.dumps(stored), encoding="utf-8")
    os.utime(path, (1_700_000_000, 1_700_000_000))
    filled = scene_clay.read_beat_white_model(1, 1, "SC", "1")
    assert filled["clay_at"] == datetime.fromtimestamp(1_700_000_000).strftime("%Y-%m-%d %H:%M")
    again = scene_clay.read_beat_white_model(1, 1, "SC", "1")
    assert again["clay_at"] == filled["clay_at"]


def test_glass_wall_keeps_the_lens_on_the_room_side():
    script = """
mass("地", "floor", east=0, north=0, along_east=6.4, along_north=7.6, height=0.04, bottom=0, shape="地")
mass("全景落地玻璃幕墙", "window", east=-3.2, north=0, along_east=0.06, along_north=7.6, height=3.8, bottom=0, glaze="透", state="全关", shape="窗")
mass("CHAR:[@楚薇]", "person", east=0, north=-1.31, along_east=0.38, along_north=0.22, height=1.8, bottom=0, face="北", pose="站")
mass("CHAR:[@陆沉]", "person", east=0, north=1.23, along_east=0.46, along_north=0.25, height=1.35, bottom=0.55, face="南", pose="坐")
"""
    camera = clear_shot_camera(
        {"east": -6.874, "north": 0.51, "height": 1.6, "look": "东", "field": 47, "shot_size": "FS"},
        script,
    )
    assert camera["look"] == "东"
    assert camera["north"] == 0.51
    assert float(camera["east"]) > -3.17
    assert float(camera["east"]) < 0


def test_walk_keeps_the_locked_camera_and_moves_only_the_stop():
    import ast

    from app.services.script_analysis_flow.scene_clay import walk_motion

    body = """
人=CHAR:[@陆沉_重生后]｜在场=仍在｜东=0｜北=2.125｜底=0.55｜沿东=0.46｜沿北=0.25｜高=1.35｜姿态=坐｜朝向=南｜眼神变=是｜眼神终=双扇隐藏入室门
人=CHAR:[@楚薇]｜在场=入画｜东=3.20｜北=0｜底=0｜沿东=0.38｜沿北=0.22｜高=1.80｜姿态=站｜朝向=西｜站位变=是｜站位变因=走位:从东北向西南，沿=直线，路程=3.39米，自开拍→停点 东=0｜北=-1.11｜底=0
件=PROP:[红酒杯]｜在场=入画｜东=3.20｜北=0.25｜底=1.05｜沿东=0.09｜沿北=0.09｜高=0.21｜形体=体｜挂靠=CHAR:[@楚薇]｜站位变=是｜站位变因=递:从东北向西南，自开拍→停点 东=0.25｜北=-1.11｜底=1.05
"""
    script = "\n".join([
        'mass("CHAR:[@陆沉_重生后]", "person", east=0, north=1.793, along_east=0.46, along_north=0.25, height=1.35, bottom=0.441, face="南", pose="坐")',
        'mass("CHAR:[@楚薇]", "person", east=3.2, north=0, along_east=0.38, along_north=0.22, height=1.8, bottom=0, face="西", pose="站")',
        'mass("PROP:[红酒杯]", "prop", east=3.2, north=0.25, along_east=0.09, along_north=0.09, height=0.21, bottom=1.05, shape="体")',
    ])
    motion = walk_motion(body, script)
    assert motion.splitlines()[0] == "LOCK=shot"
    assert 'MOVE "CHAR:[@楚薇]" t=0 east=3.200 north=0.000' in motion
    assert 'MOVE "CHAR:[@楚薇]" t=4 east=0.000 north=-1.110' in motion
    assert 'MOVE "PROP:[红酒杯]" t=0 east=3.200 north=0.250' in motion
    assert 'MOVE "PROP:[红酒杯]" t=4 east=0.250 north=-1.110' in motion
    from app.services.script_analysis_flow.scene_clay import place_opening
    opened = place_opening(script, body)
    assert 'mass("CHAR:[@楚薇]", "person", east=3.200, north=0.000' in opened
    assert 'mass("PROP:[红酒杯]", "prop", east=3.200, north=0.250' in opened
    assert "north=1.793" in opened
    assert "陆沉" not in motion
    assert "face=" not in motion
    layout = (
        "落点=CHAR:[@楚薇]｜东=9｜北=9｜朝向=东\n"
        "[BEAT_START:2]\n" + body + "\n[BEAT_END:2]\n"
        "[BEAT_START:3]\n"
        "人=CHAR:[@楚薇]｜在场=仍在｜东=0｜北=-1.11｜底=0｜沿东=0.38｜沿北=0.22｜高=1.80｜姿态=站｜朝向=北\n"
        "[BEAT_END:3]\n"
    )
    turned = walk_motion(body, script, layout, "2")
    assert 'MOVE "CHAR:[@楚薇]" t=0 east=3.200 north=0.000 face=西' in turned
    assert 'MOVE "CHAR:[@楚薇]" t=4 east=0.000 north=-1.110 face=北' in turned
    glass = [line for line in turned.splitlines() if "红酒杯" in line]
    assert glass and all("face=" not in line for line in glass)
    landed = walk_motion(
        body,
        script,
        "落点=CHAR:[@楚薇]｜东=0｜北=-1.11｜朝向=北\n[BEAT_START:2]\n" + body,
        "2",
    )
    assert "face=北" in landed
    assert "face=" not in walk_motion(
        body,
        script,
        "落点=CHAR:[@楚薇]｜东=9｜北=9｜朝向=东\n[BEAT_START:2]\n" + body,
        "2",
    )
    assert parse_layout_view("shot", motion)["motion"] == motion
    assert parse_layout_view("shot", 'MOVE "甲" t=0 east=0 north=0')["motion"] == ""
    from app.services.script_analysis_flow.scene_clay import frame_walk_camera, _mark_inside, _walk_marks

    room = script + "\n" + "\n".join([
        'mass("北墙", "wall", east=0, north=3.8, along_east=6.4, along_north=0.24, height=3.8, bottom=0)',
        'mass("深灰石质办公桌", "furniture", east=0, north=0.9, along_east=2.8, along_north=1, height=0.75, bottom=0)',
    ])
    fitted = frame_walk_camera(
        {"east": 0.0, "north": 1.2, "height": 1.6, "look": "南", "field": 84, "shot_size": "FS"},
        room,
        body,
    )
    assert fitted["look"] == "南"
    assert fitted["field"] == 84
    assert fitted["height"] == 1.6
    assert float(fitted["north"]) > 1.2
    for mark in _walk_marks(room, body):
        assert _mark_inside(float(fitted["east"]), float(fitted["north"]), 1.6, 84, "南", mark)
    source = white_model_source(
        script,
        "shot",
        motion,
        {"east": -0.4, "north": 0.25, "height": 1.15, "look": "北", "field": 84},
    )
    assert 'if VIEW == "shot" and "LOCK=shot" in MOTION:' in source
    assert "def bake_scale" in source
    assert "def face_delta" in source
    assert 'if MOTION.strip() and "LOCK=shot" not in MOTION:' in source
    ast.parse(source)


def test_beat_clay_view_uses_the_shots_first_beat_and_keeps_motion_order():
    record = {
        "beats": {
            "1": {"clay_url": "a.png", "clay_at": "t1"},
            "2": {"clay_url": "b.png", "clay_at": "t2", "motion_url": "b.mp4", "motion_at": "m2"},
            "3": {"motion_url": "c.mp4", "motion_at": "m3"},
        },
        "motion_merges": {
            "2+3": {"sources": ["b.mp4", "c.mp4"], "url": "joined.mp4"},
        },
    }
    view = beat_clay_view(record, [2, 3, 1])
    assert view["beats"] == ["2", "3", "1"]
    assert view["still"]["url"] == "b.png"
    assert view["still"]["beat"] == "2"
    assert [(item["beat"], item["url"]) for item in view["stills"]] == [("2", "b.png"), ("3", ""), ("1", "a.png")]
    assert view["missing_still"] == ["3"]
    assert [item["beat"] for item in view["motions"]] == ["2", "3"]
    assert view["missing_motion"] == ["1"]
    assert view["motion_url"] == "joined.mp4"
    assert view["merged"] is True
    single = beat_clay_view(record, [2])
    assert single["still"]["url"] == "b.png"
    assert single["motion_url"] == "b.mp4"
    assert single["merged"] is False
    later_only = beat_clay_view({"beats": {"2": {"clay_url": "b.png", "motion_url": "b.mp4"}}}, [1, 2])
    assert later_only["still"] is None
    assert [item["beat"] for item in later_only["motions"]] == ["2"]
    stale = beat_clay_view(
        {
            "beats": record["beats"],
            "motion_merges": {"2+3": {"sources": ["old.mp4", "c.mp4"], "url": "stale.mp4"}},
        },
        [2, 3],
    )
    assert stale["motion_url"] == ""
    assert stale["merged"] is False
    assert clay_scene_markers("2", "EP01_SC02_SH02", "EP01")[0] == "EP01_SC02"
    assert clay_scene_markers("EP01_SC03", "", "EP01")[0] == "EP01_SC03"
