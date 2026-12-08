"""Visible range is measured from the white model before staging."""

from app.services.script_analysis_flow.environment_layout import LayoutBox, key_light_calls
from app.services.script_analysis_flow.framing_visibility import (
    parse_framing,
    prepend_visibility_range,
    read_light,
    visible_range_block,
)
from app.services.scene_subskill_pipeline_runner import staging_scene_with_visibility


def _office(*people: str, extra: str = "", beat: str = "") -> str:
    body = "\n".join(people)
    return f"""【白模测算】
环境=总裁办公室｜原点=办公桌｜东0北0
具=办公桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75｜朝向=朝上｜关系=留空｜透=不透
{extra}
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
人=CHAR:[@乙]｜拍=开场｜东=0｜北=-2.0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
人=CHAR:[@丙]｜拍=开场｜东=3.0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=MS｜望=北｜机位距=两步
镜=B1｜东=0｜北=-1.4｜高=1.6｜望=北｜景别=MS｜视场=47
{body}
{beat}
[BEAT_END:1]
"""


def _line(block: str) -> str:
    return next(line for line in block.splitlines() if line.startswith("B1｜"))


def test_omitted_box_inherits_the_previous_beat():
    parsed = parse_framing(
        """【白模测算】
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_START:1]
望=北｜景别=MS｜主拍对象=CHAR:[@甲]
镜=B1｜东=0｜北=-2｜高=1.6｜望=北｜景别=MS｜视场=47
人=CHAR:[@甲]｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_END:1]
[BEAT_START:2]
望=北｜景别=MS｜主拍对象=CHAR:[@甲]
镜=B2｜东=0｜北=-2｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:2]
"""
    )
    people = [box for box in parsed["beat_boxes"]["2"] if box["kind"] == "人"]
    assert people[0]["east"] == 1.2


def test_front_subject_is_visible_and_rear_subject_is_behind_camera():
    block = visible_range_block(
        _office(
            "人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            "人=CHAR:[@乙]｜拍=1｜东=0｜北=-2.0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            "人=CHAR:[@丙]｜拍=1｜东=3.0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
        ),
        use_blender=False,
    )
    line = _line(block)
    assert "来源=测算" in block
    assert "可见=CHAR:[@甲]" in line
    assert "镜后=CHAR:[@乙]" in line
    assert "CHAR:[@丙]" in line.split("景别外=", 1)[1].split("｜", 1)[0]


def test_opaque_box_between_camera_and_eye_blocks():
    block = visible_range_block(
        _office(
            "人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            extra="具=隔断｜东=0｜北=-0.4｜底=0｜沿东=2.0｜沿北=0.2｜高=2.0｜关系=贴上｜透=不透",
        ),
        use_blender=False,
    )
    assert "遮挡=CHAR:[@甲]<隔断>" in _line(block)


def test_blender_measures_the_same_block():
    framing = _office(
        "人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
        extra="具=隔断｜东=0｜北=-0.4｜底=0｜沿东=2.0｜沿北=0.2｜高=2.0｜关系=贴上｜透=不透",
    )
    block = visible_range_block(framing, use_blender=True)
    assert "来源=Blender" in block or "来源=测算" in block
    assert "遮挡=CHAR:[@甲]<隔断>" in _line(block)


def test_transparent_sheet_does_not_block():
    block = visible_range_block(
        _office(
            "人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            extra="具=纱帘｜东=0｜北=-0.4｜底=0｜沿东=2.0｜沿北=0.2｜高=2.0｜关系=贴上｜透=透",
        ),
        use_blender=False,
    )
    assert "可见=CHAR:[@甲]" in _line(block)
    assert "遮挡=无" in _line(block)


def test_a_clipped_box_corner_does_not_keep_the_person():
    block = visible_range_block(
        _office(
            "人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            "人=CHAR:[@乙]｜拍=1｜东=0.35｜北=-0.6｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            beat="拍法=过肩｜框主=CHAR:[@乙]｜主拍对象=CHAR:[@甲]｜景别=CU｜望=北｜机位距=贴身",
        ),
        use_blender=False,
    )
    line = _line(block)
    assert "CHAR:[@甲]{头,胸}" in line
    assert "CHAR:[@乙]" in line.split("景别外=", 1)[1]


def test_transparent_shell_does_not_block():
    block = visible_range_block(
        _office(
            "人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            extra="具=展示罩｜东=0｜北=-0.4｜底=0｜沿东=2.0｜沿北=0.2｜高=2.0｜关系=贴上｜壳=透视｜透=不透",
        ),
        use_blender=False,
    )
    assert "可见=CHAR:[@甲]" in _line(block)
    assert "遮挡=无" in _line(block)


def test_person_inside_the_cone_stays_on_a_close_shot():
    block = visible_range_block(
        _office(
            "人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            "人=CHAR:[@丁]｜拍=1｜东=0.3｜北=0.2｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60",
            beat="景别=CU｜望=北｜主拍对象=CHAR:[@甲]",
        ),
        use_blender=False,
    )
    line = _line(block)
    assert "景别=CU" in line
    assert "视场=47" in line
    assert "CHAR:[@甲]" in line.split("可见=", 1)[1].split("｜", 1)[0]
    assert "CHAR:[@丁]" in line.split("可见=", 1)[1].split("｜", 1)[0]


def test_person_outside_a_tight_field_is_out():
    text = """【白模测算】
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
人=CHAR:[@丁]｜拍=开场｜东=0.8｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=ECU｜望=北｜机位距=贴身
镜=B1｜望=北｜景别=ECU
[BEAT_END:1]
"""
    block = visible_range_block(text, use_blender=False)
    line = _line(block)
    assert "视场=18" in line
    assert "可见=CHAR:[@甲]" in line
    assert "CHAR:[@丁]" in line.split("景别外=", 1)[1]


def test_medium_close_shot_uses_the_wide_field():
    text = """【白模测算】
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
人=CHAR:[@丁]｜拍=开场｜东=0.5｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=MCU｜望=北｜机位距=一臂
镜=B1｜望=北｜景别=MCU
[BEAT_END:1]
"""
    block = visible_range_block(text, use_blender=False)
    line = _line(block)
    assert "视场=84" in line
    assert "机位=东0.0北-0.8高1.6" in line
    assert "CHAR:[@丁]" in line.split("可见=", 1)[1].split("｜", 1)[0]


def test_tight_field_keeps_only_the_head():
    text = """【白模测算】
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=ECU｜望=北｜机位距=贴身
镜=B1｜望=北｜景别=ECU
[BEAT_END:1]
"""
    line = _line(visible_range_block(text, use_blender=False))
    assert "CHAR:[@甲]{头}" in line
    assert "{头,胸" not in line


def test_counter_blocks_the_legs_and_leaves_the_upper_body():
    text = """【白模测算】
具=柜台｜东=0｜北=-0.5｜底=0｜沿东=1.8｜沿北=0.4｜高=1.20｜关系=贴上｜透=不透
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=FS｜望=北｜机位距=三步
镜=B1｜东=0｜北=-2.2｜高=1.6｜望=北｜景别=FS｜视场=84
[BEAT_END:1]
"""
    line = _line(visible_range_block(text, use_blender=False))
    shown = line.split("可见=", 1)[1].split("｜", 1)[0]
    assert "CHAR:[@甲]{头,胸}" in shown
    assert "腰" not in shown.split("CHAR:[@甲]{", 1)[1].split("}", 1)[0]
    assert "腿" not in shown.split("CHAR:[@甲]{", 1)[1].split("}", 1)[0]
    assert "遮挡=无" in line


def _brace(line: str, name: str = "甲") -> str:
    shown = line.split("可见=", 1)[1].split("｜", 1)[0]
    token = f"CHAR:[@{name}]{{"
    if token not in shown:
        return ""
    return shown.split(token, 1)[1].split("}", 1)[0]


def _wide(person: str, furniture: str) -> str:
    return f"""【白模测算】
{furniture}
{person}
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=FS｜望=北｜机位距=三步
镜=B1｜东=0｜北=-2.2｜高=1.6｜望=北｜景别=FS｜视场=84
[BEAT_END:1]
"""


def test_table_hides_an_adults_legs_and_leaves_the_waist():
    line = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜体格=成人",
        "具=餐桌｜东=0｜北=-0.3｜底=0｜沿东=1.6｜沿北=0.8｜高=0.75｜关系=留空｜透=不透",
    ), use_blender=False))
    assert _brace(line) == "头,胸,腰"


def test_table_hides_a_childs_waist_and_a_smaller_childs_chest():
    school = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.35｜沿北=0.20｜高=1.15｜眼高=1.05｜体格=小孩",
        "具=餐桌｜东=0｜北=-0.3｜底=0｜沿东=1.6｜沿北=0.8｜高=0.75｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=1.05"), use_blender=False))
    assert _brace(school) == "头,胸"
    small = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.30｜沿北=0.18｜高=0.95｜眼高=0.85｜体格=小孩",
        "具=餐桌｜东=0｜北=-0.3｜底=0｜沿东=1.6｜沿北=0.8｜高=0.75｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=0.85"), use_blender=False))
    assert _brace(small) == "头"


def test_chair_back_hides_an_adults_legs_and_a_childs_chest():
    adult = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜体格=成人",
        "具=餐椅｜东=0｜北=-0.5｜底=0｜沿东=0.5｜沿北=0.5｜高=0.90｜关系=留空｜透=不透",
    ), use_blender=False))
    assert _brace(adult) == "头,胸,腰"
    child = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.35｜沿北=0.20｜高=1.15｜眼高=1.05｜体格=小孩",
        "具=餐椅｜东=0｜北=-0.5｜底=0｜沿东=0.5｜沿北=0.5｜高=0.90｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=1.05"), use_blender=False))
    assert _brace(child) == "头"


def test_a_shorter_child_is_hidden_behind_the_chair_back():
    line = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.30｜沿北=0.18｜高=0.85｜眼高=0.75｜体格=小孩",
        "具=餐椅｜东=0｜北=-0.5｜底=0｜沿东=0.5｜沿北=0.5｜高=0.90｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=0.75"), use_blender=False))
    assert "遮挡=CHAR:[@甲]<餐椅>" in line


def test_bed_hides_only_the_standing_adults_legs():
    line = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.6｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜体格=成人",
        "具=木床｜东=0｜北=-0.4｜底=0｜沿东=1.2｜沿北=2.0｜高=0.55｜关系=留空｜透=不透",
    ), use_blender=False))
    assert _brace(line) == "头,胸,腰"


def test_sofa_back_hides_a_standing_child_down_to_the_head():
    line = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.8｜底=0｜沿东=0.35｜沿北=0.20｜高=1.15｜眼高=1.05｜体格=小孩",
        "具=沙发｜东=0｜北=-0.2｜底=0｜沿东=1.8｜沿北=0.9｜高=0.90｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=1.05"), use_blender=False))
    assert _brace(line) == "头"


def test_a_glass_opening_is_not_hidden_by_its_host_wall():
    text = """【白模测算】
具=金属收边墙｜东=-3.20｜北=0｜底=0｜沿东=0.24｜沿北=4.8｜高=3.8｜关系=墙皮｜透=不透
具=落地玻璃｜东=-3.20｜北=0｜底=0｜沿东=0.06｜沿北=4.8｜高=3.8｜关系=开口｜透=透
[BEAT_START:1]
拍法=正面｜主拍对象=落地玻璃｜景别=FS｜望=西｜机位距=五步
镜=B1｜东=0｜北=0｜高=1.60｜望=西｜景别=FS｜视场=84
[BEAT_END:1]
"""
    line = _line(visible_range_block(text, use_blender=False))
    assert "遮挡=落地玻璃<金属收边墙>" not in line
    assert "落地玻璃" in line.split("可见=")[1].split("｜")[0]


def test_a_mounted_screen_sits_on_the_indoor_face():
    text = """【白模测算】
具=石材饰面墙｜东=0｜北=3.80｜底=0｜沿东=6.4｜沿北=0.24｜高=3.8｜关系=墙皮｜透=不透
具=后方宽屏｜东=0｜北=3.80｜底=1.0｜沿东=2.4｜沿北=0.08｜高=1.8｜关系=贴上｜透=不透｜朝向=南
[BEAT_START:1]
拍法=正面｜主拍对象=后方宽屏｜景别=FS｜望=北｜机位距=五步
镜=B1｜东=0｜北=0｜高=1.60｜望=北｜景别=FS｜视场=84
[BEAT_END:1]
"""
    line = _line(visible_range_block(text, use_blender=False))
    assert "遮挡=后方宽屏<石材饰面墙>" not in line
    assert "后方宽屏" in line.split("可见=")[1].split("｜")[0]


def test_missing_seat_bottom_still_counts_as_sitting_on_the_chair():
    text = """【白模测算】
具=餐椅｜东=0｜北=0｜底=0｜沿东=0.5｜沿北=0.5｜高=0.90｜关系=留空｜透=不透
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.25｜眼高=1.15｜姿态=坐｜锚=餐椅｜体格=成人
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=MS｜望=北｜机位距=两步
镜=B1｜东=0｜北=-1.4｜高=1.15｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    line = _line(visible_range_block(text, use_blender=False))
    assert "胸" in _brace(line)
    assert "遮挡=CHAR:[@甲]<餐椅>" not in line


def test_the_seat_does_not_hide_the_person_sitting_on_it():
    text = """【白模测算】
具=餐椅｜东=0｜北=0｜底=0｜沿东=0.5｜沿北=0.5｜高=0.90｜关系=留空｜透=不透
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0.45｜沿东=0.45｜沿北=0.25｜高=1.25｜眼高=1.15｜体格=成人
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=MS｜望=北｜机位距=两步
镜=B1｜东=0｜北=-1.4｜高=1.15｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    line = _line(visible_range_block(text, use_blender=False))
    assert "头" in _brace(line)
    assert "遮挡=无" in line or "遮挡=CHAR:[@甲]" not in line


def test_a_table_hides_a_seated_adults_lap_and_a_seated_childs_chest():
    adult = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.5｜底=0.45｜沿东=0.45｜沿北=0.25｜高=1.25｜眼高=1.15｜体格=成人｜姿态=坐",
        "具=餐桌｜东=0｜北=-0.2｜底=0｜沿东=1.6｜沿北=0.9｜高=0.75｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=1.15"), use_blender=False))
    assert _brace(adult) == "头,胸"
    child = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.5｜底=0.45｜沿东=0.35｜沿北=0.20｜高=0.85｜眼高=0.78｜体格=小孩｜姿态=坐",
        "具=餐桌｜东=0｜北=-0.2｜底=0｜沿东=1.6｜沿北=0.9｜高=0.75｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=0.78"), use_blender=False))
    assert _brace(child) == "头"


def test_someone_on_the_near_side_of_the_table_is_not_hidden_by_it():
    text = """【白模测算】
具=餐桌｜东=0｜北=0.8｜底=0｜沿东=1.6｜沿北=0.8｜高=0.75｜关系=留空｜透=不透
人=CHAR:[@甲]｜拍=开场｜东=0｜北=-0.4｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜体格=成人
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=FS｜望=北｜机位距=三步
镜=B1｜东=0｜北=-2.2｜高=1.1｜望=北｜景别=FS｜视场=84
[BEAT_END:1]
"""
    line = _line(visible_range_block(text, use_blender=False))
    assert _brace(line) == "头,胸,腰,腿"


def test_a_box_outside_ordinary_range_does_not_change_the_occlusion():
    tall_table = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜体格=成人",
        "具=餐桌｜东=0｜北=-0.3｜底=0｜沿东=1.6｜沿北=0.8｜高=2.40｜关系=留空｜透=不透",
    ), use_blender=False))
    assert _brace(tall_table) == "头,胸,腰"
    labeled_child = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜体格=小孩｜姿态=站",
        "具=餐桌｜东=0｜北=-0.3｜底=0｜沿东=1.6｜沿北=0.8｜高=0.75｜关系=留空｜透=不透",
    ).replace("高=1.6", "高=1.05"), use_blender=False))
    assert _brace(labeled_child) == "头,胸"


def test_extracted_body_measurements_set_the_occlusion_points():
    woman = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.38｜沿北=0.25｜高=1.80｜眼高=1.68｜身高=1.80｜肩宽=0.38｜胸围=84｜胸高=1.40｜腰围=62｜腰高=1.12｜膝高=0.52｜体格=小孩",
        "具=餐桌｜东=0｜北=-0.3｜底=0｜沿东=1.6｜沿北=0.8｜高=0.75｜关系=留空｜透=不透",
    ).replace("｜高=1.6｜", "｜高=1.68｜"), use_blender=False))
    assert _brace(woman) == "头,胸,腰"
    child = _line(visible_range_block(_wide(
        "人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.4｜底=0｜沿东=0.28｜沿北=0.25｜高=1.15｜眼高=1.05｜身高=1.15｜肩宽=0.28｜胸围=58｜胸高=0.86｜腰围=52｜腰高=0.67｜膝高=0.35｜体格=小孩",
        "具=餐桌｜东=0｜北=-0.3｜底=0｜沿东=1.6｜沿北=0.8｜高=0.75｜关系=留空｜透=不透",
    ).replace("｜高=1.6｜", "｜高=1.05｜"), use_blender=False))
    assert _brace(child) == "头,胸"


def test_missing_white_model_returns_empty():
    assert visible_range_block("[BEAT_START:1]\n掌柜拨算盘。\n[BEAT_END:1]", use_blender=False) == ""


def test_compass_word_in_front_of_a_mirror_meter_is_the_sign():
    from app.services.script_analysis_flow.framing_visibility import _camera_from_mirror

    south = _camera_from_mirror({"镜": "B2", "东": "0", "北": "南2.5", "望": "南", "高": "1.6"}, "2")
    assert south is not None
    assert south["north"] == -2.5
    assert south["east"] == 0.0
    kept = _camera_from_mirror({"镜": "B1", "东": "-1.2", "北": "-0.325", "望": "东"}, "1")
    assert kept is not None
    assert kept["east"] == -1.2
    assert kept["north"] == -0.325


def test_camera_is_placed_from_shot_size_when_the_mirror_has_no_meters():
    text = """【白模测算】
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=MS｜望=北｜机位距=两步
镜=B1｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    block = visible_range_block(text, use_blender=False)
    assert "机位=东0.0北-1.5高1.6" in block
    assert "可见=CHAR:[@甲]" in block


def test_visibility_block_is_prepended_and_framing_stays_unchanged():
    framing = _office("人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60")
    staged = prepend_visibility_range("【可见范围】\n来源=旧\n\n【建置】开拍", framing)
    assert staged.startswith("【可见范围】")
    assert "来源=Blender" in staged or "来源=测算" in staged
    assert "来源=旧" not in staged
    assert "可见=CHAR:[@甲]" in staged
    assert "【白模测算】" in framing
    assert "【可见范围】" not in framing


def test_key_light_sits_inside_the_named_glass():
    glass = LayoutBox("落地玻璃", "window", -3.2, 0.0, 1.6, 0.08, 2.4, 3.2)
    script = key_light_calls("光质=落地玻璃｜受光开口=西", [glass])
    assert script.startswith('light("落地玻璃"')
    assert "kind=\"area\"" in script
    assert "role=\"key\"" in script


def test_head_to_west_glass_is_side_light_on_the_left():
    person = {
        "name": "CHAR:[@甲]", "kind": "人", "east": 0.0, "north": 0.0,
        "bottom": 0.0, "height": 1.7, "eye": 1.6, "face": "南",
    }
    lamp = {"name": "落地玻璃", "east": -2.0, "north": 0.0, "height": 1.5}
    row = read_light(person, lamp, "北", [person])
    assert row["side"] == "西"
    assert row["coming"] == "画面左"
    assert row["relation"] == "侧光"
    assert row["toward"] == "正面"
    assert row["patch"] == "右颊，左颊是暗面"
    assert row["blocked"] == ""


def test_a_wall_between_head_and_light_blocks_the_face():
    person = {
        "name": "CHAR:[@甲]", "kind": "人", "east": 0.0, "north": 0.0,
        "bottom": 0.0, "height": 1.7, "eye": 1.6, "face": "南",
    }
    wall = {
        "name": "西墙", "kind": "具", "east": -1.0, "north": 0.0,
        "bottom": 0.0, "along_east": 0.2, "along_north": 4.0, "height": 3.0,
        "relation": "墙皮",
    }
    lamp = {"name": "落地玻璃", "east": -2.0, "north": 0.0, "height": 1.5}
    row = read_light(person, lamp, "北", [person, wall])
    assert row["blocked"] == "西墙"
    assert row["patch"] == ""


def test_a_light_behind_the_camera_comes_from_behind_the_lens():
    person = {
        "name": "CHAR:[@甲]", "kind": "人", "east": 0.0, "north": 0.0,
        "bottom": 0.0, "height": 1.7, "eye": 1.6, "face": "南",
    }
    lamp = {"name": "南窗", "east": 0.0, "north": 3.0, "height": 1.5, "kind": "窗"}
    camera = {"east": 0.0, "north": 1.4, "height": 1.6, "look": "南", "field": 47}
    row = read_light(person, lamp, "南", [person], camera=camera)
    assert row["place"] == "镜后"
    assert row["coming"] == "镜头后方"
    assert row["going"] == "远离镜头"
    assert row["patch"] == ""


def test_a_ceiling_light_comes_from_above_and_stays_outside_the_frame():
    person = {
        "name": "CHAR:[@甲]", "kind": "人", "east": 0.0, "north": 0.0,
        "bottom": 0.0, "height": 1.7, "eye": 1.6, "face": "南",
    }
    lamp = {"name": "顶灯", "east": 0.0, "north": 0.2, "height": 3.2, "kind": "灯"}
    camera = {"east": 0.0, "north": -1.4, "height": 1.6, "look": "北", "field": 47}
    row = read_light(person, lamp, "北", [person], camera=camera)
    assert row["place"] == "景别外"
    assert row["coming"] == "上方"
    assert row["going"] == "下方"


def test_measured_light_is_written_for_staging():
    text = """【白模测算】
光=落地玻璃｜东=-2｜北=0｜高=1.5｜种类=窗｜角色=主光
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜朝向=南
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=MS｜望=北｜机位距=两步
镜=B1｜东=0｜北=-1.4｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    block = visible_range_block(text, use_blender=False)
    assert "【受光测算】" in block
    assert "人=CHAR:[@甲]｜光=落地玻璃｜位=景别外｜侧=西｜来向=画面左｜射向=画面右｜关系=侧光｜挡=无｜朝镜头=正面｜打在=右颊，左颊是暗面" in block


def test_staging_scene_receives_the_measured_range(monkeypatch):
    framing = _office("人=CHAR:[@甲]｜拍=1｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60")
    monkeypatch.setattr(
        "app.services.scene_subskill_pipeline_runner.prepend_visibility_range",
        lambda scene, source, env="": f"【可见范围】\n来源=测算\n\n{scene}",
    )
    staged = staging_scene_with_visibility(framing, "")
    assert staged.startswith("【可见范围】")
    assert "CHAR:[@甲]" in framing


def test_angle_export_moves_the_visibility_list():
    from app.services.script_analysis_flow.scene_clay import format_angle_block

    framing = """【白模测算】
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.70｜眼高=1.60｜朝向=北
[BEAT_START:1]
拍法=正面｜主拍对象=CHAR:[@甲]｜景别=MS｜望=北｜机位距=两步
镜=B1｜东=0｜北=-1.4｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    near = visible_range_block(framing, use_blender=False)
    assert "CHAR:[@甲]" in near.split("景别外=")[0]
    angle = format_angle_block([
        ("1", [
            {
                "name": "CHAR:[@甲]", "kind": "person",
                "east": 8.0, "north": 0.0, "bottom": 0.0,
                "along_east": 0.45, "along_north": 0.25, "height": 1.7,
                "face": "北", "pose": "站",
            },
            {
                "name": "台灯光源", "kind": "lamp",
                "east": 0.0, "north": 0.0, "bottom": 2.0,
                "along_east": 0.2, "along_north": 0.2, "height": 0.1,
                "face": "", "pose": "",
            },
        ]),
    ])
    far = visible_range_block(framing, use_blender=False, angle_text=angle)
    assert "来源=角度白膜" in far
    assert "台灯光源" not in far
    visible, outside = far.split("景别外=", 1)
    assert "CHAR:[@甲]" not in visible.split("可见=")[-1]
    assert "CHAR:[@甲]" in outside
    staged = staging_scene_with_visibility(framing, "", angle)
    assert "来源=角度白膜" in staged
    assert "【角度白膜】" not in staged
    assert "东=8.00" not in staged
