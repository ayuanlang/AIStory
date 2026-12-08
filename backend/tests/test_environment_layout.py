# -*- coding: utf-8 -*-
import json

from app.services.script_analysis_flow.environment_layout import (
    LayoutError,
    _box_edges,
    _cameras,
    apply_facing,
    boxes_from_layout_payload,
    boxes_from_layout_script,
    extract_layout_script,
    apply_screens,
    facing_by_name,
    facing_tip,
    layout_messages,
    layout_script_from_model_text,
    layout_script_gaps,
    parse_layout_boxes,
    parse_layout_model_text,
    project_point,
    render_layout_png,
    render_layout_sheet,
    script_from_opening,
    supplement_layout_boxes,
)


OPENING = """
【六面一次】
场径=北4米｜东3.5米｜南4米｜西3.5米｜墙高=3.2米｜出入画口=大门
- 下=环氧地满铺｜距原点=北0米东0米｜尺度=南北8.0米×东西7.0米。
- 上=梁架天花｜距原点=北0米东0米｜高度=3.2米。吊灯号=#3｜半径=0.4米｜距原点=北0米东0米｜离平地=2.8米。
- [@会议桌]号=#4｜长边平行=Y线｜朝向=朝上｜距原点=北0米东0米｜占地=2.4×1.2米。[@主位转椅]号=#5｜朝向=南｜距原点=北1.9米东0米｜占地=0.6×0.6米。
【北壁】
抹灰墙号=#7｜壁关系=墙皮｜心点=正北｜距原点=北4米东0米｜占地=7.0×0.2米。百叶窗号=#8｜壁关系=窗洞｜距原点=北3.9米东0米｜占地=沿墙2.8米×高1.4米×厚0.08米｜开闭=全关。
【东壁】
混凝土墙号=#9｜壁关系=墙皮｜心点=正东｜距原点=北0米东3.5米｜占地=8.0×0.2米。
【南壁】
粉壁号=#11｜壁关系=墙皮｜心点=正南｜距原点=北-4米东0米｜占地=7.0×0.2米。大门号=#12｜壁关系=门洞｜距原点=北-3.9米东0米｜占地=沿墙1.1米×高2.1米×厚0.05米｜开闭=半开｜铰链端=东端。
【西壁】
涂料墙号=#13｜壁关系=墙皮｜心点=正西｜距原点=北0米东-3.5米｜占地=8.0×0.2米。
【光学说明】
焦段选择=偏35mm
"""


def _named(boxes, name):
    found = [box for box in boxes if box.name == name]
    assert found, name
    return found[0]


def test_opening_script_is_read_without_a_text_model():
    script = script_from_opening(OPENING)
    assert 'mass("会议桌"' in script
    assert 'mass("大门"' in script
    assert 'state="半开"' in script
    assert 'face="南"' in script
    door = _named(boxes_from_layout_script(script)[0], "大门")
    assert door.kind == "door"


def test_piece_height_overrides_the_furniture_guess():
    text = OPENING.replace("占地=2.4×1.2米", "占地=2.4×1.2米｜高=0.76米")
    table = _named(parse_layout_boxes(text)[0], "会议桌")
    assert abs(table.sz - 0.76) < 0.01


DESIGN_ROW = """
【六面一次】
场径=北3.8米｜东3.2米｜南3.8米｜西3.2米｜墙高=3.8米｜焦段=24
[@深灰地面]｜距原点=北0米东0米｜尺度=南北7.6米×东西6.4米。
[@办公台]｜距原点=北0米东0米｜占地=3.2×1.0米｜高=0.76米｜长边平行=X线｜朝向=朝上｜屏面朝向=北。
[@办公椅]｜距原点=北1.225米东0米｜占地=0.70×0.65米｜高=1.05米｜椅面朝向=南。
[@北墙]｜壁关系=墙皮｜距原点=北3.68米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米。
[@宽屏]｜壁关系=贴墙｜距原点=北3.68米东0米｜屏面朝向=南｜离平地=1.33米｜占地=沿墙3.0米×高1.2米×厚0.06米。
[@西墙]｜壁关系=墙皮｜距原点=北0米东-3.2米｜占地=沿墙7.6米×高3.8米×厚0.24米。
[@落地玻璃]｜壁关系=窗洞｜距原点=北0米东-3.2米｜占地=沿墙5.0米×高3.8米×厚0.08米｜离平地=0米｜形体=屏｜开闭=全关。
"""


def test_design_row_is_read_as_written():
    script = script_from_opening(DESIGN_ROW)
    boxes = boxes_from_layout_script(script)[0]
    chair = _named(boxes, "办公椅")
    assert abs(chair.cy - 1.225) < 0.01
    glass = _named(boxes, "落地玻璃")
    assert glass.kind == "window"
    assert abs((glass.cz - glass.sz / 2)) < 0.01
    assert 'mass("落地玻璃"' in script and 'shape="屏"' in script.split("落地玻璃", 1)[1].split("\n", 1)[0]
    screen = _named(boxes, "宽屏")
    assert screen.kind == "screen"
    assert abs((screen.cz - screen.sz / 2) - 1.33) < 0.02
    assert "办公台屏面" not in script
    assert not any(box.kind == "wall" and abs(box.cy - 1.225) < 0.2 for box in boxes)


MARKED_ROOM = """
【六面一次】
场径=北3.8米｜东3.2米｜南3.8米｜西3.2米｜墙高=3.8米
[@案面]｜形体=案｜距原点=北-0.50米东0米｜占地=2.80×1.00米｜高=0.75米｜长边平行=X线｜朝向=朝上。
[@座面]｜形体=座｜距原点=北0.15米东0米｜占地=0.70×0.65米｜高=0.90米｜椅面朝向=南｜外沿差=0.4米｜在桌=案面。
[@北墙]｜形体=墙｜壁关系=墙皮｜距原点=北3.68米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米。
[@横幅]｜形体=屏｜壁关系=贴墙｜距原点=北3.68米东0米｜屏面朝向=南｜占地=沿墙3.60米×高1.60米×厚0.08米。
[@西墙]｜形体=墙｜壁关系=墙皮｜距原点=北0米东-3.20米｜占地=沿墙7.6米×高3.8米×厚0.24米。
[@整玻]｜形体=屏｜壁关系=窗洞｜距原点=北0米东-3.20米｜占地=沿墙5.00米×高3.80米×厚0.06米。
"""


def test_tall_office_uses_24_and_pulls_the_screen_off_the_wall():
    opening = """
场所风格=总裁办/高管办｜高挑=是｜墙高=3.8米
下=集团总裁办防静电石纹地面满铺｜距原点=北0米东0米｜尺度=南北7.6米×东西6.4米。
[@北墙]｜形体=墙｜壁关系=墙皮｜距原点=北3.68米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米。
[@横幅]｜形体=屏｜壁关系=贴墙｜距原点=北3.74米东0米｜屏面朝向=南｜占地=沿墙3.0米×高1.4米×厚0.06米。
[@椅]｜距原点=北2.75米东0米｜占地=0.70×0.65米｜椅面朝向=南。
[@椅]外形=座
"""
    boxes, meta = parse_layout_boxes(opening)
    assert meta["focal"] == 24
    chair = _named(boxes, "椅")
    assert abs(chair.sz - 0.9) < 0.01
    script = script_from_opening(opening)
    assert 'mass("集团总裁办防静电石纹地面"' in script
    screen = _named(boxes_from_layout_script(script)[0], "横幅")
    wall = _named(boxes_from_layout_script(script)[0], "北墙")
    inner = wall.cy - wall.sy / 2
    assert abs(screen.cy - (inner - screen.sy / 2)) < 0.02


def test_ceiling_with_a_plan_stays_overhead_and_the_south_door_faces_the_seat():
    opening = """
场所风格=总裁办/高管办｜高挑=是｜墙高=3.8米｜焦段选择=偏24mm略仰
下=集团总裁办防静电石纹地面满铺｜号=#1｜距原点=北-1.4米东0米｜尺度=南北7.6米×东西6.4米｜高=0.10米｜形体=地。
上=隐藏暗槽集成吊顶｜号=#2｜高度=3.8米｜距原点=北-1.4米东0米｜尺度=南北7.6米×东西6.4米｜高=0.10米｜形体=顶。
[@真皮高管办公椅]号=#4｜距原点=北0米东0米｜占地=0.70×0.65米｜高=1.05米｜形体=座｜朝向=南｜椅面朝向=南。
[@石材肌理背景实墙]号=#6｜壁关系=墙皮｜距原点=北2.4米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米｜形体=墙｜长边平行=X线。
[@横幅集成宽屏]号=#7｜壁关系=贴墙｜所属壁=北｜屏面朝向=南｜距原点=北2.37米东0米｜离平地=1.20米｜占地=沿墙3.0米×高1.4米×厚0.06米｜形体=屏｜长边平行=X线。
[@哑光金属饰板实墙]号=#10｜壁关系=墙皮｜距原点=北-5.2米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米｜形体=墙｜长边平行=X线。
[@隐藏入室门]号=#9｜壁关系=门洞｜所属壁=南｜距原点=北-5.2米东0米｜占地=沿墙1.1米×高2.2米×厚0.24米｜形体=门｜开闭=全关｜扇型=单扇。
"""
    script = script_from_opening(opening)
    boxes = boxes_from_layout_script(script)[0]
    floors = [box for box in boxes if box.kind == "floor"]
    ceilings = [box for box in boxes if box.kind == "ceiling"]
    assert len(floors) == 1 and floors[0].name == "集团总裁办防静电石纹地面"
    assert len(ceilings) == 1 and ceilings[0].name == "隐藏暗槽集成吊顶"
    assert abs((ceilings[0].cz - ceilings[0].sz / 2) - 3.8) < 0.02
    door = _named(boxes, "隐藏入室门")
    assert door.kind == "door" and abs(door.cx) < 0.01 and abs(door.cy + 5.2) < 0.01
    assert abs(door.sx - 1.1) < 0.01
    screen = _named(boxes, "横幅集成宽屏")
    wall = _named(boxes, "石材肌理背景实墙")
    inner = wall.cy - wall.sy / 2
    assert abs(screen.cy - (inner - screen.sy / 2)) < 0.02


def test_ground_drops_the_ceiling_name():
    from app.services.script_analysis_flow.environment_layout import apply_ground_name

    script = '\n'.join([
        'mass("隐藏暗槽集成吊顶", "floor", east=0, north=0, along_east=6.4, along_north=7.6, height=0.04, bottom=0)',
        'mass("隐藏暗槽集成吊顶", "ceiling", east=0, north=0, along_east=6.4, along_north=7.6, height=0.08, bottom=3.8)',
    ])
    renamed = apply_ground_name(script, "下=集团总裁办防静电石纹地面满铺｜距原点=北0米东0米")
    assert renamed.startswith('mass("集团总裁办防静电石纹地面", "floor"')
    assert 'mass("隐藏暗槽集成吊顶", "ceiling"' in renamed


def test_marked_form_places_the_seat_and_the_glass():
    script = script_from_opening(MARKED_ROOM)
    boxes = boxes_from_layout_script(script)[0]
    seat = _named(boxes, "座面")
    desk = _named(boxes, "案面")
    assert abs(seat.cy - (desk.cy + desk.sy / 2 + 0.4 + seat.sy / 2)) < 0.02
    assert seat.cy > desk.cy + desk.sy / 2
    glass = _named(boxes, "整玻")
    assert glass.kind == "window"
    assert abs((glass.cz - glass.sz / 2)) < 0.01
    screen = _named(boxes, "横幅")
    assert screen.kind == "screen"
    assert abs((screen.cz - screen.sz / 2) - (3.8 - screen.sz) / 2) < 0.02
    unnamed = """
[@案面]｜形体=案｜距原点=北0米东0米｜占地=2.00×1.00米｜高=0.75米｜长边平行=X线｜朝向=朝上。
[@椅]｜距原点=北0.15米东0米｜占地=0.70×0.65米｜高=0.90米｜椅面朝向=南｜外沿差=0.4米。
"""
    held = _named(parse_layout_boxes(unnamed)[0], "椅")
    desk = _named(parse_layout_boxes(unnamed)[0], "案面")
    assert abs(held.cy - (desk.cy + desk.sy / 2 + 0.4 + held.sy / 2)) < 0.02


def test_opening_boxes_keep_locked_meters():
    boxes, meta = parse_layout_boxes(OPENING)
    table = _named(boxes, "会议桌")
    assert abs(table.cx) < 0.01 and abs(table.cy) < 0.01
    assert abs(table.sy - 2.4) < 0.01
    assert abs(table.sx - 1.2) < 0.01
    chair = _named(boxes, "主位转椅")
    assert chair.cy > table.cy
    assert abs(chair.sx - 0.6) < 0.01
    north = _named(boxes, "抹灰墙")
    assert north.kind == "wall" and north.cy > 0 and north.sx > north.sy
    east = _named(boxes, "混凝土墙")
    assert east.kind == "wall" and east.cx > 0 and east.sy > east.sx
    door = _named(boxes, "大门")
    assert door.kind == "door" and door.cy < 0 and door.extra
    lamp = _named(boxes, "吊灯")
    assert lamp.kind == "lamp" and lamp.cz > 2
    assert not any(box.name == "梁架天花" for box in boxes)
    assert meta["focal"] == 35
    assert meta["spans"][0] == 4
    assert table.face == "上"
    assert chair.face == "南"
    assert north.face == ""
    tip = facing_tip(chair)
    assert tip is not None and tip[1] < chair.cy - chair.sy / 2
    top = facing_tip(table)
    assert top is not None and top[2] > table.cz + table.sz / 2
    assert facing_tip(north) is None


def test_facing_mark_follows_the_opening():
    assert facing_by_name("[@巨幕]号=#1｜屏面朝向=西｜距原点=北0米东2米。")["巨幕"] == "西"
    assert facing_by_name("[@石柱]号=#1｜朝向=无｜距原点=北1米东0米。")["石柱"] == ""
    assert facing_by_name("抹灰墙号=#7｜室内面朝向=南｜距原点=北4米东0米。")["抹灰墙"] == ""
    assert facing_by_name("[@控制台]号=#1｜朝向=朝上｜屏面朝向=北｜距原点=北0米东0米。")["控制台"] == "北"
    assert facing_by_name("[@深灰石质办公桌]号=#1｜朝向=朝上｜屏面朝向=北｜距原点=北0米东0米。")["深灰石质办公桌"] == "上"
    script = apply_facing(
        "\n".join([
            "FOCAL_MM = 35",
            'mass("会议桌", "furniture", east=0, north=0, along_east=1.2, along_north=2.4, height=0.75, bottom=0)',
            'mass("主位转椅", "furniture", east=0, north=1.9, along_east=0.6, along_north=0.6, height=0.9, bottom=0, face="东")',
            'mass("抹灰墙", "wall", east=0, north=4, along_east=7, along_north=0.2, height=3.2, bottom=0, face="南")',
        ]),
        OPENING,
    )
    boxes, _meta = boxes_from_layout_script(script)
    assert _named(boxes, "会议桌").face == "上"
    assert _named(boxes, "主位转椅").face == "南"
    assert _named(boxes, "抹灰墙").face == ""
    assert 'face="东"' not in script
    assert 'face="南"' in script
    assert "face=" in layout_messages(OPENING)[0]["content"]
    assert 'kind="screen"' in layout_messages(OPENING)[0]["content"]


def test_screen_slab_follows_screen_facing():
    opening = """
[@全息控制台]号=#1｜朝向=朝上｜屏面朝向=北｜距原点=北0米东0米。
[@巨幕]号=#2｜屏面朝向=西｜壁关系=贴墙｜落点=东｜距原点=北0米东3.2米｜占地=沿墙2.0米×高1.1米×厚0.06米。
[@立式全息终端]号=#3｜屏面朝向=南｜距原点=北-1米东0米。
"""
    script = apply_screens(
        "\n".join([
            "FOCAL_MM = 35",
            'mass("巨幕", "wall", east=3.2, north=0, along_east=2.0, along_north=1.1, height=0.06, bottom=0.8, face="上")',
        ]),
        opening,
    )
    boxes, _meta = boxes_from_layout_script(script)
    console = _named(boxes, "全息控制台")
    assert console.kind == "furniture" and console.face == "上"
    panel = _named(boxes, "全息控制台体")
    assert panel.kind == "screen" and panel.face == "北"
    assert panel.sy > 0.2 and panel.sz > 0.3
    assert panel.sy < panel.sx and panel.sy < panel.sz
    assert "屏面" not in script
    assert panel.cy > console.cy
    assert panel.cz > console.cz
    screen = _named(boxes, "巨幕")
    assert screen.kind == "screen" and screen.face == "西"
    assert screen.sx < screen.sy and screen.sx < screen.sz
    assert abs(screen.sy - 2.0) < 0.01 and abs(screen.sz - 1.1) < 0.01
    standing = _named(boxes, "立式全息终端")
    assert standing.kind == "screen" and standing.face == "南"
    assert standing.sy < standing.sx and abs(standing.cz - standing.sz / 2) < 0.01
    untouched = apply_screens(
        'mass("会议桌", "furniture", east=0, north=0, along_east=1.2, along_north=2.4, height=0.75, bottom=0, face="上")',
        OPENING,
    )
    assert "屏面" not in untouched
    plain_counter = apply_screens(
        'mass("重型保险台", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0, face="上")',
        "[@重型保险台]号=#1｜朝向=朝上｜屏面朝向=北｜距原点=北0米东0米。",
    )
    assert "屏面" not in plain_counter
    stone = apply_screens(
        "\n".join([
            'mass("深灰石质办公桌", "furniture", east=0, north=-0.5, along_east=2.8, along_north=1, height=0.75, bottom=0, face="上")',
            'mass("深灰石质办公桌屏面", "screen", east=0, north=0, along_east=1.2, along_north=0.04, height=0.42, bottom=0.75, face="北")',
        ]),
        "[@深灰石质办公桌]号=#1｜朝向=朝上｜屏面朝向=北｜距原点=北-0.50米东0米｜占地=2.80×1.00米｜高=0.75米。",
    )
    assert "屏面" not in stone
    office = apply_screens(
        "\n".join([
            'mass("深灰石质办公桌", "furniture", east=0, north=-0.5, along_east=2.8, along_north=1, height=0.75, bottom=0, face="上")',
            'mass("深灰石质办公桌屏面", "screen", east=0, north=0, along_east=1.2, along_north=0.04, height=0.42, bottom=0.75, face="北")',
        ]),
        "场所风格=总裁办/高管办｜近未来科技\n[@深灰石质办公桌]号=#1｜朝向=朝上｜屏面朝向=北｜距原点=北-0.50米东0米｜占地=2.80×1.00米｜高=0.75米。",
    )
    volume = _named(boxes_from_layout_script(office)[0], "深灰石质办公桌全息")
    assert volume.kind == "screen" and volume.face == "北"
    assert volume.sy > 0.2 and abs((volume.cz - volume.sz / 2) - 0.75) < 0.02
    assert "屏面" not in office
    short_glass = """
场径=北3.8米｜东3.2米｜南3.8米｜西3.2米｜墙高=3.8米
[@地面]｜距原点=北0米东0米｜尺度=南北7.6米×东西6.4米。
[@北墙]｜壁关系=墙皮｜距原点=北3.8米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米。
[@玻璃]｜壁关系=窗洞｜距原点=北0米东-3.14米｜占地=沿墙5.0米×高3.8米×厚0.06米｜离平地=0米。
"""
    closed = parse_layout_boxes(short_glass)[0]
    west = [box for box in closed if box.kind == "wall" and box.cx < 0]
    assert west and abs(west[0].sy - 7.6) < 0.05 and abs(west[0].cx + 3.2) < 0.05
    glass = _named(closed, "玻璃")
    assert glass.kind == "window" and abs((glass.cz - glass.sz / 2)) < 0.01
    blind = _named(parse_layout_boxes(OPENING)[0], "百叶窗")
    assert abs((blind.cz - blind.sz / 2) - (3.2 - 1.4) / 2) < 0.02


def test_wall_keeps_one_line_when_a_screen_reuses_its_name():
    opening = """
[@石墨灰墙皮]号=#1｜壁关系=墙皮｜屏面朝向=南｜距原点=北3.68米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米。
[@全息屏办公台后方宽屏]号=#2｜壁关系=贴墙｜屏面朝向=南｜距原点=北3.68米东0米｜占地=沿墙3.0米×高1.2米×厚0.06米。
"""
    script = apply_screens(
        "\n".join([
            "FOCAL_MM = 24",
            'mass("石墨灰墙皮", "screen", east=0, north=1.9, along_east=6.4, along_north=0.24, height=3.8, bottom=0, face="南", shape="墙")',
            'mass("石墨灰墙皮", "wall", east=0, north=3.68, along_east=6.4, along_north=0.24, height=3.8, bottom=0, face="南", shape="墙")',
            'mass("全息屏办公台后方宽屏", "screen", east=0, north=3.68, along_east=3, along_north=0.06, height=1.2, bottom=1.33, face="南", shape="屏")',
        ]),
        opening,
    )
    assert script.count('mass("石墨灰墙皮"') == 1
    assert 'mass("石墨灰墙皮", "wall"' in script
    assert "north=1.9" not in script
    assert 'mass("全息屏办公台后方宽屏", "screen"' in script
    assert "同一注册名只写一行" in layout_messages("开篇")[0]["content"]


def test_box_edges_are_the_twelve_sides():
    boxes, _meta = parse_layout_boxes(OPENING)
    table = _named(boxes, "会议桌")
    edges = _box_edges(table)
    flat = [edge for edge in edges if abs(edge[0][2] - edge[1][2]) < 1e-6 and abs(edge[0][2] - (table.cz - table.sz / 2)) < 1e-6]
    assert len(edges) == 12
    assert any(abs(edge[0][0] - edge[1][0]) > 1 for edge in flat)


def test_look_north_puts_east_on_the_right():
    camera = (0.0, -3.2, 1.6)
    forward = (0.0, 1.0, 0.0)
    east = project_point((1.0, 0.0, 1.0), camera, forward, 400, (320, 180))
    west = project_point((-1.0, 0.0, 1.0), camera, forward, 400, (320, 180))
    assert east is not None and west is not None
    assert east[0] > west[0]
    behind = project_point((0.0, -4.0, 1.0), camera, forward, 400, (320, 180))
    assert behind is None


def test_sheet_is_one_png():
    binary, count = render_layout_png(OPENING)
    assert binary.startswith(b"\x89PNG")
    assert count >= 8
    from PIL import Image, ImageStat
    import io
    image = Image.open(io.BytesIO(binary)).convert("L")
    assert image.size == (1280, 720)
    assert ImageStat.Stat(image).mean[0] > 170
    assert image.getextrema()[1] > 220


def test_opening_without_meters_refuses():
    try:
        parse_layout_boxes("【四向拼图】\n左上望北。")
    except LayoutError as exc:
        assert "距原点" in str(exc)
    else:
        raise AssertionError("expected LayoutError")


INN_PAYLOAD = {
    "wall_h": 2.9,
    "focal_mm": 35,
    "span_north": 3.75,
    "span_east": 3.25,
    "span_south": 3.75,
    "span_west": 3.25,
    "boxes": [
        {
            "name": "红木八仙桌",
            "kind": "furniture",
            "east": 0,
            "north": 0,
            "along_east": 1.8,
            "along_north": 0.9,
            "height": 0.75,
            "bottom": 0,
        },
        {
            "name": "雕花木匾",
            "kind": "wall",
            "east": 0,
            "north": 3.73,
            "along_east": 1.2,
            "along_north": 0.04,
            "height": 0.45,
            "bottom": 2.25,
        },
        {
            "name": "直跑木梯",
            "kind": "wall",
            "east": 2.8,
            "north": 0,
            "along_east": 0.9,
            "along_north": 4.6,
            "height": 2.9,
            "bottom": 0,
            "low_east": 2.8,
            "low_north": -2.3,
            "high_east": 2.8,
            "high_north": 2.3,
            "low_z": 0,
            "high_z": 2.9,
        },
        {
            "name": "雕花房梁天井顶棚",
            "kind": "ceiling",
            "east": 0,
            "north": 0,
            "along_east": 6.5,
            "along_north": 7.5,
            "height": 0.08,
            "bottom": 2.9,
        },
    ],
}


def test_missing_height_names_the_piece_and_ramp_uses_its_ends():
    payload = {
        "wall_h": 2.9,
        "focal_mm": 35,
        "span_north": 3.75,
        "span_east": 3.25,
        "span_south": 3.75,
        "span_west": 3.25,
        "boxes": [
            {"kind": "floor", "north": 0, "east": 0, "along_east": 6.5, "along_north": 7.5, "bottom": 0, "height": 0.04},
            {"kind": "furniture", "north": 0, "east": 0, "along_east": 1.8, "along_north": 0.9, "bottom": 0, "height": None},
            {
                "kind": "ramp",
                "north": 0.8,
                "east": 3.15,
                "along_east": 0.2,
                "along_north": 2,
                "height": None,
                "bottom": None,
                "low_east": 3.15,
                "low_north": -0.2,
                "high_east": 3.15,
                "high_north": 1.8,
                "low_z": 0,
                "high_z": 2.9,
            },
        ],
    }
    try:
        boxes_from_layout_payload(payload)
    except LayoutError as exc:
        assert "第2件家具的高" in str(exc)
        assert "未名" not in str(exc)
    else:
        raise AssertionError("expected LayoutError")
    payload["boxes"][1]["height"] = 0.75
    boxes, _meta = boxes_from_layout_payload(payload)
    stair = _named(boxes, "第3件楼梯")
    assert stair.kind == "ramp" and abs(stair.sz - 2.9) < 0.01
    messages = layout_messages("【六面一次】\n距原点=北0米东0米｜占地=1.8米×0.9米×0.75米", "第2件家具的高")
    assert messages[1]["content"].startswith("以下是开篇原文")
    assert "占地=1.8米×0.9米×0.75米" in messages[1]["content"]
    assert "第2件家具的高" in messages[1]["content"]
    assert "上一份脚本：" not in messages[1]["content"]
    revised = layout_messages(
        "【六面一次】\n距原点=北0米东0米｜占地=1.8米×0.9米×0.75米",
        "白模渲染报错：ReferenceError",
        'FOCAL_MM = 35\nmass("案", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0)',
    )
    revised_user = revised[1]["content"]
    assert "白模渲染报错：ReferenceError" in revised_user
    assert "不新造米" in revised_user
    assert 'mass("案"' in revised_user


def test_model_payload_lifts_plaque_and_ramps_the_stair():
    wrapped = "读完开篇。\n```json\n" + json.dumps(INN_PAYLOAD, ensure_ascii=False) + "\n```"
    boxes, meta = boxes_from_layout_payload(parse_layout_model_text(wrapped))
    table = _named(boxes, "红木八仙桌")
    assert abs(table.sx - 1.8) < 0.01 and abs(table.sz - 0.75) < 0.01
    plaque = _named(boxes, "雕花木匾")
    assert abs((plaque.cz - plaque.sz / 2) - 2.25) < 0.01
    stair = _named(boxes, "直跑木梯")
    assert stair.kind == "ramp" and stair.ramp is not None
    heights = {round(point[2], 2) for edge in _box_edges(stair) for point in edge}
    assert 0.0 in heights and 2.9 in heights
    ceiling = _named(boxes, "雕花房梁天井顶棚")
    assert ceiling.kind == "ceiling" and ceiling.cz > 2.9
    west = next(camera for camera in _cameras(meta["spans"], meta["wall_h"], boxes) if camera[0] == "望西")
    assert west[1][0] < 2.27
    binary, count = render_layout_sheet(boxes, meta)
    assert binary.startswith(b"\x89PNG")
    assert count == 4


TENT_OPENING = """
【六面一次】
场径=北3.75米｜东3.25米｜南3.75米｜西3.25米｜墙高=2.9米｜焦段选择=偏35mm
下=帐内羊毛地毡地面满铺｜号=#1｜距原点=北0米东0米｜尺度=南北7.5米×东西6.5米。
上=穹顶毛毡帐顶｜号=#2｜高度=2.9米｜距原点=北0米东0米。
[@北狄王帐木台高位]号=#3｜长边平行=X线｜距原点=北0米东0米｜占地=1.8×0.9米。
[@角落木框矮凳]号=#4｜形体=座｜朝向=北｜距原点=北-2.9米东-2.0米｜占地=0.5×0.5米｜高=0.45米。
"""

TENT_PAYLOAD = {
    "wall_h": 2.9,
    "focal_mm": 35,
    "span_north": 3.75,
    "span_east": 3.25,
    "span_south": 3.75,
    "span_west": 3.25,
    "boxes": [
        {"name": "帐内羊毛地毡地面", "kind": "floor", "north": 0, "east": 0, "along_east": 6.5, "along_north": 7.5, "height": 0.04, "bottom": 0},
        {"name": "狼首云纹厚毡帐壁", "kind": "wall", "north": 3.75, "east": 0, "along_east": 6.5, "along_north": 0.2, "height": 2.9, "bottom": 0},
        {"name": "木骨墨渍厚毡帐壁", "kind": "wall", "north": 0, "east": 3.25, "along_east": 0.2, "along_north": 7.5, "height": 2.9, "bottom": 0},
        {"name": "纵缝墨渍厚毡帐壁", "kind": "wall", "north": -3.75, "east": 0, "along_east": 6.5, "along_north": 0.2, "height": 2.9, "bottom": 0},
        {"name": "木框厚毡帐门", "kind": "door", "north": -3.75, "east": 0, "along_east": 1, "along_north": 0.05, "height": 2.1, "bottom": 0},
        {"name": "木条水渍厚毡帐壁", "kind": "wall", "north": 0, "east": -3.25, "along_east": 0.2, "along_north": 7.5, "height": 2.9, "bottom": 0},
        {"name": "立架青铜油灯", "kind": "lamp", "north": 1, "east": 2.95, "along_east": 0.3, "along_north": 0.5, "height": 1.5, "bottom": 0},
    ],
}


def test_omitted_platform_stool_and_roof_are_filled_and_readable():
    boxes, meta = boxes_from_layout_payload(TENT_PAYLOAD)
    filled = supplement_layout_boxes(TENT_OPENING, boxes, meta)
    platform = _named(filled, "北狄王帐木台高位")
    assert platform.kind == "furniture"
    assert abs(platform.sx - 1.8) < 0.01 and abs(platform.sy - 0.9) < 0.01
    assert abs(platform.sz - 0.75) < 0.01
    stool = _named(filled, "角落木框矮凳")
    assert abs(stool.sx - 0.5) < 0.01 and abs(stool.sz - 0.45) < 0.01
    roof = _named(filled, "穹顶毛毡帐顶")
    assert roof.kind == "ceiling" and abs((roof.cz - roof.sz / 2) - 2.9) < 0.01
    binary, count = render_layout_sheet(filled, meta)
    assert count == 10
    from PIL import Image, ImageStat
    import io
    image = Image.open(io.BytesIO(binary)).convert("L")
    north = image.crop((0, 0, 640, 360))
    assert ImageStat.Stat(north).stddev[0] > 18


ROOM_SCRIPT = """
说明先丢掉。
```python
FOCAL_MM = 35
mass("地面", "floor", east=0, north=0, along_east=6, along_north=8, height=0.04, bottom=0)
mass("北墙", "wall", east=0, north=4, along_east=6, along_north=0.2, height=2.9, bottom=0)
mass("南墙", "wall", east=0, north=-4, along_east=6, along_north=0.2, height=2.9, bottom=0)
mass("门", "door", east=0, north=-4, along_east=1.0, along_north=0.05, height=2.1, bottom=0, state="全关")
mass("桌", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0)
```
"""


def test_model_script_keeps_only_mass_calls():
    script = extract_layout_script(ROOM_SCRIPT)
    assert script.startswith("FOCAL_MM")
    assert "说明" not in script
    boxes, meta = boxes_from_layout_script(script)
    assert meta["focal"] == 35
    table = _named(boxes, "桌")
    assert abs(table.sx - 1.8) < 0.01 and abs(table.sz - 0.75) < 0.01
    door = _named(boxes, "门")
    assert door.kind == "door"
    try:
        boxes_from_layout_script(extract_layout_script('mass("桌", "furniture", east=0, north=0)'))
    except LayoutError:
        pass
    else:
        raise AssertionError("expected LayoutError")


def test_box_json_becomes_a_blender_script():
    raw = """
    {"wall_h":2.9,"focal_mm":35,"span_north":3.75,"span_east":3.25,"span_south":3.75,"span_west":3.25,"boxes":[
    {"name":"穹顶毛毡帐顶","kind":"ceiling","north":0,"east":0,"along_east":6.5,"along_north":7.5,"bottom":2.9,"height":0.08},
    {"name":"北狄王帐木台高位","kind":"furniture","north":0,"east":0,"along_east":1.8,"along_north":0.9,"bottom":0,"height":0.75},
    {"name":"角落木框矮凳","kind":"furniture","north":-2.9,"east":-2,"along_east":0.5,"along_north":0.5,"bottom":0,"height":0.45},
    {"name":"木框厚毡帐门","kind":"door","north":-3.75,"east":0,"along_east":1,"along_north":0.05,"bottom":0,"height":2.1}
    ]}
    """
    script, boxes = layout_script_from_model_text(raw)
    assert script.startswith("FOCAL_MM = 35")
    assert 'mass("穹顶毛毡帐顶", "ceiling"' in script
    assert 'mass("北狄王帐木台高位", "furniture"' in script
    assert 'mass("角落木框矮凳", "furniture"' in script
    roof = _named(boxes, "穹顶毛毡帐顶")
    assert roof.kind == "ceiling" and abs((roof.cz - roof.sz / 2) - 2.9) < 0.01
    stool = _named(boxes, "角落木框矮凳")
    assert abs(stool.sz - 0.45) < 0.01
    again, _boxes = layout_script_from_model_text(script)
    assert again == script


GATE = """
城门号=#3｜壁关系=墙皮｜距原点=北2.0米东0米｜占地=沿墙无限制×高12.0米×厚2.0米。
单孔城门券洞号=#4｜壁关系=门洞｜距原点=北2.0米东0米｜占地=沿墙4.0米×高6.0米×厚2.0米｜开闭=全开。
下=墨色留白地面满铺｜距原点=北0米东0米｜尺度=南北无限制×东西无限制。
天空号=#9｜高度=无限制。
"""

DOOR_ONLY = '''开篇先丢掉。
FOCAL_MM = 24 mass("单孔城门券洞", "door", east=0, north=2, along_east=4, along_north=2, height=6, bottom=0, state="全开")
'''

GATE_SCRIPT = """
FOCAL_MM = 24
mass("地面", "floor", east=0, north=0, along_east=24, along_north=24, height=0.04, bottom=0)
mass("城门", "wall", east=0, north=2, along_east=24, along_north=2, height=12, bottom=0)
mass("单孔城门券洞", "door", east=0, north=2, along_east=4, along_north=2, height=6, bottom=0, state="全开")
"""


CLAUSE_REL = """
下=地面｜距原点=北0米东0米｜尺度=南北6.4米×东西7.6米。
石材门框墙号=#1｜距原点=北-4.15米东0米｜占地=沿墙6.4米×高3.8米×厚0.24米｜壁关系=墙皮。
双开门号=#2｜距原点=北-4.15米东0米｜占地=沿墙1.1米×高2.2米×厚0.06米｜壁关系=门洞｜开闭=全关。
金属收边墙号=#3｜距原点=北0米东-1.40米｜占地=沿墙7.6米×高3.8米×厚0.24米｜壁关系=墙皮。
落地玻璃号=#4｜距原点=北0米东-1.40米｜占地=沿墙5.2米×高3.8米×厚0.06米｜壁关系=窗洞。
"""


def test_relation_after_the_footprint_stays_on_that_subject():
    boxes, _meta = parse_layout_boxes(CLAUSE_REL)
    assert _named(boxes, "金属收边墙").kind == "wall"
    assert _named(boxes, "双开门").kind == "door"
    assert _named(boxes, "落地玻璃").kind == "window"
    script = script_from_opening(CLAUSE_REL)
    assert layout_script_gaps(CLAUSE_REL, boxes_from_layout_script(script)[0]) == ""


def test_unlimited_wall_stays_in_the_white_model_script():
    system = layout_messages(GATE)[0]["content"]
    assert "无限制的那一轴写 24" in system
    assert "门和窗不写 24" in system
    assert "地面的注册名用开篇这一片地自己的名字" in system
    assert "贴在这一侧墙上的窗和屏一起不进" in system
    assert "写了门不能代替这面墙皮" in system
    assert "FOCAL_MM 和 mass 不能写在同一行" in system
    script = extract_layout_script(DOOR_ONLY)
    assert script.splitlines()[0] == "FOCAL_MM = 24"
    assert script.splitlines()[1].startswith("mass(")
    boxes, _meta = boxes_from_layout_script(script)
    gap = layout_script_gaps(GATE, boxes)
    assert "城门" in gap
    assert "地面" in gap
    assert "天空" not in gap
    full_boxes, _full_meta = boxes_from_layout_script(extract_layout_script(GATE_SCRIPT))
    assert layout_script_gaps(GATE, full_boxes) == ""
    wall = next(box for box in full_boxes if box.kind == "wall")
    assert abs(wall.sz - 12) < 0.01 and abs(wall.sy - 2) < 0.01


def test_same_name_chair_does_not_shrink_the_floor_or_leave_the_screen():
    from app.services.script_analysis_flow.environment_layout_blender import white_model_source
    from app.services.script_analysis_flow.environment_layout_job import apply_fixture_places, lock_structural_shapes

    script = "\n".join(
        [
            'mass("高管办公椅", "floor", east=0, north=0, along_east=6.4, along_north=7.6, height=0.04, bottom=0, face="南", shape="座")',
            'mass("全息屏办公台", "furniture", east=0, north=1.9, along_east=2.8, along_north=1, height=0.75, bottom=0, face="上")',
            'mass("全息屏办公台屏面", "screen", east=0, north=2.4, along_east=1.2, along_north=0.04, height=0.42, bottom=0.75, face="北")',
            'mass("高管办公椅", "furniture", east=0, north=2.725, along_east=0.7, along_north=0.65, height=1.05, bottom=0, face="南")',
            'mass("后方宽屏", "screen", east=0, north=3.68, along_east=3.6, along_north=0.08, height=1.8, bottom=1.2, face="南")',
        ]
    )
    fixtures = [
        {"name": "高管办公椅", "east": 0, "north": 0.825, "along_east": 0.7, "along_north": 0.65, "height": 1.05, "bottom": 0, "face": "南"},
        {"name": "全息屏办公台", "east": 0, "north": 0, "along_east": 2.8, "along_north": 1, "height": 0.75, "bottom": 0, "face": "上"},
    ]
    done = lock_structural_shapes(apply_fixture_places(script, fixtures))
    floor = next(line for line in done.splitlines() if '"floor"' in line)
    screen = next(line for line in done.splitlines() if "屏面" in line)
    chair = next(line for line in done.splitlines() if "高管办公椅" in line and '"furniture"' in line)
    wall_screen = next(line for line in done.splitlines() if "后方宽屏" in line)
    assert "along_east=6.4" in floor and "along_north=7.6" in floor and "height=0.04" in floor
    assert 'shape="地"' in floor
    assert "north=0.5" in screen and "bottom=0.75" in screen
    assert "north=0.825" in chair
    assert "north=3.68" in wall_screen and "bottom=1.2" in wall_screen
    source = white_model_source(done, "plate")
    assert 'item["kind"] in ("window", "screen")' in source
    assert 'item["kind"] in ("door", "window")' in source


def test_orientation_sheet_keeps_the_edge_and_drops_the_fill():
    from PIL import Image, ImageDraw

    from app.services.script_analysis_flow.environment_layout_blender import orientation_lines

    source = Image.new("RGB", (48, 48), (255, 255, 255))
    ImageDraw.Draw(source).rectangle((10, 12, 36, 34), fill=(20, 40, 60))
    sheet = orientation_lines(source)
    assert sheet.getpixel((1, 1)) == (255, 255, 255)
    assert sheet.getpixel((23, 23)) == (255, 255, 255)
    assert any(sheet.getpixel((x, 12))[0] < 40 for x in range(10, 37))


def test_pose_and_facing_are_copied_from_the_layout():
    from app.services.script_analysis_flow.scene_clay import beat_mass_script

    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=深青拉丝转椅｜东=0｜北=1｜底=0｜沿东=0.7｜沿北=0.6｜高=0.9｜朝向=南｜形体=座
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=客栈大堂
人=CHAR:[@甲]｜东=0｜北=1｜底=0.45｜沿东=0.45｜沿北=0.25｜高=1.25｜姿态=坐｜朝向=南
[BEAT_END:1]
"""
    stored = 'FOCAL_MM = 35\nmass("深青拉丝转椅", "furniture", east=0, north=1, along_east=0.7, along_north=0.6, height=0.9, bottom=0)\n'
    script = beat_mass_script(text, "1", {"客栈大堂": stored})
    assert 'pose="坐"' in script
    assert 'face="南"' in script
    chair = next(line for line in script.splitlines() if "深青拉丝转椅" in line)
    assert "north=1" in chair
    assert "north=0.825" not in chair
    bare = beat_mass_script(text.replace("｜形体=座", ""), "1", {"客栈大堂": stored})
    assert "shape=" not in bare


def test_shape_follows_the_locked_place_when_the_design_name_differs():
    from app.services.script_analysis_flow.scene_clay import beat_mass_script

    text = """
【白模测算】
环境=集团总裁办
具=黑木大理石办公桌｜东=0｜北=0｜底=0｜沿东=2.8｜沿北=1.4｜高=0.76｜朝向=朝上｜形体=案
具=黑皮高背办公椅｜东=0｜北=1.025｜底=0｜沿东=0.70｜沿北=0.65｜高=1.05｜朝向=南｜形体=座
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=集团总裁办
[BEAT_END:1]
"""
    stored = "\n".join(
        [
            "FOCAL_MM = 24",
            'mass("全息屏办公台", "furniture", east=0, north=0, along_east=2.8, along_north=1.4, height=0.75, bottom=0, face="上")',
            'mass("高管办公椅", "furniture", east=0, north=1.1, along_east=0.65, along_north=0.7, height=0.9, bottom=0, face="南")',
            'mass("总裁室双开门", "door", east=0, north=-3.8, along_east=1.1, along_north=0.06, height=2.2, bottom=0, state="全关")',
            'mass("边柜", "furniture", east=2, north=2, along_east=0.8, along_north=0.4, height=0.9, bottom=0)',
        ]
    )
    script = beat_mass_script(text, "1", {"集团总裁办": stored})
    lines = {}
    for line in script.splitlines():
        if not line.startswith("mass("):
            continue
        name = line.split(",", 1)[0]
        lines[name] = line
    assert "north=0" in lines['mass("全息屏办公台"']
    assert "height=0.75" in lines['mass("全息屏办公台"']
    assert "north=1.1" in lines['mass("高管办公椅"']
    assert "north=1.025" not in lines['mass("高管办公椅"']
    assert "shape=" not in lines['mass("边柜"']


def test_asset_sheet_uses_a_form_for_each_mass():
    from app.services.script_analysis_flow.environment_layout import apply_stated_forms
    from app.services.script_analysis_flow.environment_layout_blender import white_model_source
    from app.services.script_analysis_flow.environment_layout_job import apply_asset_shapes

    opening = """
[@全息屏办公台]｜形体=案｜距原点=北0米东0米
[@高管办公椅]｜形体=座｜距原点=北1.1米东0米
[@重型保险台]｜形体=案｜距原点=北0米东1米
"""
    script = apply_asset_shapes(
        apply_stated_forms(
            "\n".join(
                [
                    'mass("全息屏办公台", "furniture", east=0, north=0, along_east=2.8, along_north=1.4, height=0.75, bottom=0, face="上")',
                    'mass("高管办公椅", "furniture", east=0, north=1.1, along_east=0.65, along_north=0.7, height=0.9, bottom=0, face="南")',
                    'mass("重型保险台", "furniture", east=1, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0, face="上")',
                    'mass("总裁室双开门", "door", east=0, north=-3.8, along_east=1.1, along_north=0.06, height=2.2, bottom=0, face="北")',
                    'mass("高管办公椅", "furniture", east=2, north=1, along_east=0.6, along_north=0.6, height=0.9, bottom=0, face="东", shape="座")',
                    'mass("椅子", "furniture", east=3, north=0, along_east=0.6, along_north=0.6, height=0.9, bottom=0, face="南")',
                ]
            ),
            opening,
        )
    )
    lines = [line for line in script.splitlines() if line.startswith("mass(")]
    assert 'shape="案"' in lines[0]
    assert 'shape="座"' in lines[1]
    assert 'shape="案"' in lines[2]
    assert "屏面" not in lines[2]
    assert 'shape="门"' in lines[3]
    assert lines[4].count('shape="座"') == 1
    assert "shape=" not in lines[5]
    source = white_model_source(script)
    assert 'face not in ("东", "南", "西", "北")' in source
    assert 'CLAY != "1"' not in source


def test_beat_keeps_the_layout_plate_and_does_not_move_the_chair():
    from app.services.script_analysis_flow.scene_clay import beat_mass_script

    text = """
【白模测算】
环境=集团总裁办｜原点=全息屏办公台｜东0北0具=全息屏办公台｜东=0｜北=0｜底=0｜沿东=2.8｜沿北=1.4｜高=0.76｜朝向=朝上｜形体=案
具=高管办公椅｜东=0｜北=-0.325｜底=0｜沿东=0.70｜沿北=0.65｜高=1.05｜朝向=南｜形体=座
【/白模测算】
[BEAT_START:1]
物理建置变=变
占用=集团总裁办
[BEAT_END:1]
"""
    stored = "\n".join(
        [
            'mass("全息屏办公台", "furniture", east=0, north=0, along_east=2.8, along_north=1.4, height=0.75, bottom=0, face="上")',
            'mass("高管办公椅", "furniture", east=0, north=1.1, along_east=0.70, along_north=0.65, height=0.9, bottom=0, face="南")',
        ]
    )
    script = beat_mass_script(text, "1", {"集团总裁办": stored})
    desk = next(line for line in script.splitlines() if "全息屏办公台" in line)
    chair = next(line for line in script.splitlines() if "高管办公椅" in line)
    assert "height=0.75" in desk
    assert "north=0" in desk
    assert "north=1.1" in chair
    assert "north=-0.325" not in chair
    assert "height=0.9" in chair


def test_returned_shape_is_stamped_by_name_not_by_a_word_in_it():
    from app.services.script_analysis_flow.environment_layout import boxes_from_layout_script
    from app.services.script_analysis_flow.environment_layout_job import apply_returned_shapes, white_model_groups

    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75｜形体=案
具=深青拉丝转椅｜东=0｜北=1｜底=0｜沿东=0.7｜沿北=0.6｜高=0.9｜形体=座
【/白模测算】
"""
    groups = white_model_groups(text)
    stamped = apply_returned_shapes(
        "\n".join(
            [
                'mass("八仙桌", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0)',
                'mass("深青拉丝转椅", "furniture", east=0, north=1, along_east=0.7, along_north=0.6, height=0.9, bottom=0)',
                'mass("一张桌子", "furniture", east=1, north=0, along_east=1, along_north=1, height=0.75, bottom=0)',
            ]
        ),
        groups[0]["shapes"],
    )
    assert 'mass("八仙桌", "furniture"' in stamped and 'shape="案"' in stamped.splitlines()[0]
    assert 'shape="座"' in stamped.splitlines()[1]
    assert "shape=" not in stamped.splitlines()[2]
    chair = groups[0]["fixtures"][1]
    assert chair["shape"] == "座"
    from app.services.script_analysis_flow.environment_layout_job import forms_from_fixtures

    plate_forms = forms_from_fixtures(groups[0]["fixtures"])
    assert plate_forms["深青拉丝转椅"]["shape"] == "座"
    assert plate_forms["八仙桌"]["shape"] == "案"
    unnamed = forms_from_fixtures([{"name": "深青拉丝转椅", "face": "南"}])
    assert "shape" not in unnamed["深青拉丝转椅"]
    boxes, _meta = boxes_from_layout_script("FOCAL_MM = 35\n" + stamped)
    assert len(boxes) == 3


def test_white_model_keeps_opening_characters_and_props():
    from app.services.script_analysis_flow.environment_layout import (
        merge_occupant_script,
        occupant_mass_script,
    )
    from app.services.script_analysis_flow.environment_layout_job import white_model_groups

    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0.8｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜罗盘朝向=南
件=PROP:[酒壶]｜拍=开场｜东=0.2｜北=0｜底=0.75｜沿东=0.2｜沿北=0.2｜高=0.2
人=CHAR:[@乙]｜拍=2｜东=1｜北=1｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
【/白模测算】
"""
    groups = white_model_groups(text)
    assert len(groups) == 1
    assert groups[0]["name"] == "客栈大堂"
    occupants = occupant_mass_script([*groups[0]["people"], *groups[0]["props"]])
    assert 'mass("CHAR:[@甲]", "person"' in occupants
    assert 'face="南"' in occupants
    assert 'mass("PROP:[酒壶]", "prop"' in occupants
    assert "CHAR:[@乙]" not in occupants
    user = layout_messages("【六面一次】\n距原点=北0米东0米", occupants=occupants)[1]["content"]
    assert "角色和道具必须各写一行" in user
    assert "CHAR:[@甲]" in user
    script = merge_occupant_script(
        'FOCAL_MM = 35\nmass("CHAR:[@甲]", "person", east=9, north=9, along_east=1, along_north=1, height=1, bottom=0)\nmass("八仙桌", "furniture", east=0, north=0, along_east=1.8, along_north=0.9, height=0.75, bottom=0)',
        occupants,
    )
    boxes, _meta = boxes_from_layout_script(script)
    person = next(box for box in boxes if box.kind == "person")
    prop = next(box for box in boxes if box.kind == "prop")
    assert person.name == "CHAR:[@甲]"
    assert abs(person.cy - 0.8) < 0.01
    assert person.face == "南"
    assert prop.name == "PROP:[酒壶]"
    assert abs(prop.cz - (0.75 + 0.2 / 2)) < 0.01


def test_scene_white_model_finds_framing_under_scene_number():
    from app.services.script_analysis_flow.environment_layout_job import framing_text_for_scene

    text = "【白模测算】\n环境=秘库｜原点=地面\n【/白模测算】"
    found = framing_text_for_scene({"SC02": {"framing": text}}, "EP01_SC02")
    assert "环境=秘库" in found
    from_block = framing_text_for_scene(
        {},
        "EP01_SC02",
        {"2": {"scene_block": text}},
    )
    assert "环境=秘库" in from_block
    assert framing_text_for_scene({"EP01_SC02A": {"framing": text}}, "EP01_SC02") == ""


def test_shot_motion_follows_the_locked_view():
    from app.services.script_analysis_flow.environment_layout import (
        animation_messages,
        animation_script_from_model_text,
        animation_skill_text,
        mass_motion_brief,
        missing_occupant_moves,
        shot_anim_seconds,
        shot_story_prompt,
    )

    story = shot_story_prompt(
        json.dumps({"video_prompt_cn": "(P1 0s–5s) 镜头离 CHAR:[@顾沉舟] 正前一条手臂。"}, ensure_ascii=False),
        "",
        "Beat-Shot映射:合镜Beat=Beat2+Beat3+Beat4｜Duration=15",
    )
    assert story.startswith("(P1 0s–5s)")
    assert shot_anim_seconds("6", "推近。") == 6
    assert shot_anim_seconds("", "末P止秒=12s") == 12
    assert shot_anim_seconds("15", "快门速度=1/96s｜P3(10s–15s)") == 15
    script = """
SECONDS = 4
FPS = 8
CAM t=0 view=east dolly=2 rise=0 pan=0
CAM t=0 view=north dolly=0 rise=0 pan=0
CAM t=4 view=north dolly=1 rise=0.2 pan=-10
MOVE "CHAR:[@甲]" t=0 east=0 north=-1
MOVE "墙" t=2 east=9 north=9
MOVE "CHAR:[@甲]" t=4 east=0.5 north=-0.2
"""
    motion = animation_script_from_model_text(
        script,
        view="north",
        names=["CHAR:[@甲]"],
        seconds=4,
    )
    assert "view=north" in motion
    assert "view=east" not in motion
    assert "dip=0" in motion
    assert 'MOVE "CHAR:[@甲]"' in motion
    assert "墙" not in motion
    brief = mass_motion_brief(
        'mass("重型保险台", "furniture", east=0, north=0, along_east=1.80, along_north=0.80, height=0.75, bottom=0)\n'
        'mass("CHAR:[@顾沉舟]", "person", east=0, north=-1.20, along_east=0.45, along_north=0.30, height=1.75, bottom=0)\n'
        'mass("北墙", "wall", east=0, north=3, along_east=6, along_north=0.20, height=2.90, bottom=0)\n'
    )
    assert "重型保险台｜东=0.00｜北=0.00" in brief
    assert "CHAR:[@顾沉舟]" in brief
    assert "北墙" not in brief
    dipped = animation_script_from_model_text(
        "CAM t=0 view=north dolly=0.70 rise=0 pan=0 dip=12\n"
        "CAM t=5 view=north dolly=1.00 rise=0 pan=0 dip=0\n",
        view="north",
        names=[],
        seconds=5,
    )
    assert "dip=12" in dipped
    assert "t=5.00 view=north" in dipped and "dip=0" in dipped
    skill = animation_skill_text()
    assert "每一个 `CHAR:`" in skill
    assert "插、拿、开、看不写 MOVE" not in skill
    flat = (
        "SECONDS = 15.00 FPS = 8 "
        "CAM t=0 view=north dolly=0.70 rise=0 pan=0 dip=12 "
        "CAM t=15 view=north dolly=0 rise=0 pan=0 dip=0 "
        "FOCAL t=0 mm=24 FOCAL t=15 mm=85 "
        "MOVE t=0 PROP:[最高权限令牌] 东=0.00 北=0.00 "
        "MOVE t=5 CHAR:[@顾沉舟] 东=0.00 北=0.20 "
        "MOVE t=5 PROP:[最高权限令牌] 东=0.00 北=-0.20"
    )
    kept = animation_script_from_model_text(
        flat,
        view="north",
        names=["CHAR:[@顾沉舟]", "PROP:[最高权限令牌]", "重型保险台"],
        seconds=15,
    )
    assert 'MOVE "CHAR:[@顾沉舟]" t=5.00 east=0.00 north=0.20' in kept
    assert 'MOVE "PROP:[最高权限令牌]" t=5.00 east=0.00 north=-0.20' in kept
    assert missing_occupant_moves(kept, ["CHAR:[@顾沉舟]", "PROP:[透明装甲手提箱_开态]"]) == "PROP:[透明装甲手提箱_开态]"
    messages = animation_messages("镜头推近。", 'mass("CHAR:[@甲]", "person", east=0, north=0, along_east=0.4, along_north=0.3, height=1.7, bottom=0)', "north", 15)
    assert messages[0]["content"] == skill
    assert "CHAR:[@甲]" in messages[1]["content"]
    assert "画面左是东减小" in messages[1]["content"]
    east_messages = animation_messages(
        "从画面右边走向画面左边。",
        'mass("CHAR:[@甲]", "person", east=0, north=0, along_east=0.4, along_north=0.3, height=1.7, bottom=0)',
        "east",
        5,
    )
    assert "画面左是北增大，画面右是北减小" in east_messages[1]["content"]
    from app.services.script_analysis_flow.environment_layout import boxes_from_layout_script, image_room_gaps
    glued = (
        "SECONDS = 15.00\nFPS = 8\n"
        "CAM t=0 view=north dolly=0.70 rise=0 pan=0 dip=0\n"
        "CAM t=15 view=north dolly=0 rise=0 pan=0 dip=0\n"
        "FOCAL t=5 mm=50FOCAL t=10 mm=50\n"
        "MOVE t=0CHAR:[@顾沉舟] 东=0.00 北=0.70\n"
        "MOVE t=0PROP:[透明装甲手提箱_开态] 东=0.00 北=0.00MOVE t=10 PROP:[透明装甲手提箱_开态] 东=0.00 北=-0.30\n"
    )
    parsed = animation_script_from_model_text(
        glued,
        view="north",
        names=["CHAR:[@顾沉舟]", "PROP:[透明装甲手提箱_开态]"],
        seconds=15,
    )
    assert 'MOVE "CHAR:[@顾沉舟]" t=0.00 east=0.00 north=0.70' in parsed
    assert 'MOVE "PROP:[透明装甲手提箱_开态]" t=10.00 east=0.00 north=-0.30' in parsed
    assert "FOCAL t=5.00 mm=50" in parsed and "FOCAL t=10.00 mm=50" in parsed
    people_only, _meta = boxes_from_layout_script(
        'mass("CHAR:[@顾沉舟]", "person", east=0, north=0.7, along_east=0.45, along_north=0.25, height=1.8, bottom=0)'
    )
    assert "缺地面和墙" in image_room_gaps(people_only)
    room, _meta = boxes_from_layout_script(
        'mass("地面", "floor", east=0, north=0, along_east=8, along_north=8, height=0.04, bottom=0)\n'
        'mass("北墙", "wall", east=0, north=4, along_east=8, along_north=0.2, height=3.2, bottom=0)'
    )
    assert image_room_gaps(room) == ""
    pictured = animation_messages(
        "镜头推近。",
        'mass("CHAR:[@甲]", "person", east=0, north=0, along_east=0.4, along_north=0.3, height=1.7, bottom=0)',
        "north",
        15,
        images=["https://example.com/north.png", "https://example.com/east.png"],
    )
    parts = pictured[1]["content"]
    assert parts[0]["type"] == "text" and "衍生环境" in parts[0]["text"]
    assert parts[1]["image_url"]["url"] == "https://example.com/north.png"
    assert parts[2]["image_url"]["url"] == "https://example.com/east.png"
    from app.services.script_analysis_flow.environment_layout import layout_messages
    sheet = layout_messages("", images=["https://example.com/north.png"])
    body = sheet[1]["content"][0]["text"]
    assert "不要开篇" in body
    assert "开篇原文" not in body
    assert body.index("不要开篇") < 80


def test_storyboard_stand_overrides_the_model_move():
    from app.services.script_analysis_flow.environment_layout import (
        animation_script_from_model_text,
        apply_prompt_room,
        lock_shot_motion,
    )

    room = """
FOCAL_MM = 35
mass("地面", "floor", east=0, north=0, along_east=8, along_north=8, height=0.04, bottom=0)
mass("金属大门", "door", east=0, north=4, along_east=2.2, along_north=0.2, height=2.2, bottom=0, state="全关")
mass("金属台", "furniture", east=0, north=-0.5, along_east=2.4, along_north=1.2, height=0.85, bottom=0, face="南")
mass("CHAR:[@顾沉舟]", "person", east=0, north=-2, along_east=0.45, along_north=0.25, height=1.8, bottom=0)
mass("PROP:[最高权限令牌]", "prop", east=0, north=-2, along_east=0.1, along_north=0.05, height=0.15, bottom=1.1)
"""
    prompt = (
        "镜头在重型保险台靠近镜头的这一边，离 CHAR:[@顾沉舟] 正前三步。"
        "CHAR:[@顾沉舟] 站在防爆重型金属门靠近镜头的这一侧的位置，更靠近镜头一条手臂，"
        "在这扇防爆重型金属门的左右正中，站着。左手拿着 PROP:[最高权限令牌]。"
        "防爆重型金属门开拍半开。"
        "从靠近镜头向远离镜头走，脚步停在重型保险台远离镜头的那一侧的位置，更远离镜头一条手臂，"
        "在这张重型保险台的左右正中，站着。"
    )
    patched = apply_prompt_room(room, prompt)
    assert 'mass("金属大门"' in patched and 'state="半开"' in patched
    assert 'state="全关"' not in patched
    raw = """
SECONDS = 5.00
CAM t=0 view=north dolly=0 rise=0 pan=0 dip=0
CAM t=5 view=north dolly=0.70 rise=0 pan=0 dip=0
FOCAL t=0 mm=50
FOCAL t=5 mm=50
MOVE t=0 CHAR:[@顾沉舟] 东=0.00 北=-2.00
MOVE t=5 CHAR:[@顾沉舟] 东=0.00 北=0.80
MOVE t=0 PROP:[最高权限令牌] 东=0.00 北=-2.00
MOVE t=5 PROP:[最高权限令牌] 东=0.00 北=0.80
"""
    parsed = animation_script_from_model_text(
        raw,
        view="north",
        names=["CHAR:[@顾沉舟]", "PROP:[最高权限令牌]"],
        seconds=5,
    )
    locked = lock_shot_motion(parsed, patched, prompt, "north")
    assert 'MOVE "CHAR:[@顾沉舟]" t=0.00 east=0.00 north=3.20' in locked
    assert 'MOVE "CHAR:[@顾沉舟]" t=5.00 east=0.00 north=0.80' in locked
    assert 'MOVE "PROP:[最高权限令牌]" t=0.00 east=0.36 north=3.20' in locked
    assert 'MOVE "PROP:[最高权限令牌]" t=5.00 east=0.36 north=0.80' in locked
    assert "dolly=-0.80" in locked
    assert "dolly=-0.10" in locked


def test_derived_view_image_uses_the_matching_cell():
    from app.services.script_analysis_flow.environment_layout_job import _quad_cell_url

    class Row:
        custom_attributes = {
            "quad_cell_images": {
                "cells": {
                    "左上": {"url": "https://cdn.example/north.png"},
                    "右上": "https://cdn.example/east.png",
                }
            }
        }

    assert _quad_cell_url(Row(), 0) == "https://cdn.example/north.png"
    assert _quad_cell_url(Row(), 90) == "https://cdn.example/east.png"
    assert _quad_cell_url(Row(), 180) == ""


def test_shot_white_model_uses_named_derived_views():
    from app.services.script_analysis_flow.environment_layout_job import shot_derived_targets

    hint = "背景参考图 ENV:[0度客栈大堂] 之后切到 ENV:[180度客栈大堂_破损]，主环境 ENV:[客栈大堂] 不单独出图。"
    targets = shot_derived_targets(hint)
    assert [(item["name"], item["view"], item["main"]) for item in targets] == [
        ("0度客栈大堂", "north", "客栈大堂"),
        ("180度客栈大堂_破损", "south", "客栈大堂"),
    ]


def test_shot_white_model_uses_that_beat_pose():
    from app.services.script_analysis_flow.environment_layout import occupant_mass_script
    from app.services.script_analysis_flow.environment_layout_job import shot_pose_boxes

    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
【/白模测算】
[BEAT_START:1]
人=CHAR:[@甲]｜拍=1｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7
件=PROP:[酒壶]｜拍=1｜东=0.2｜北=0｜底=0.75｜沿东=0.2｜沿北=0.2｜高=0.2
镜=B1｜东=0｜北=-2｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    pose = shot_pose_boxes(text, [1])
    assert pose["beat"] == "1"
    script = occupant_mass_script([*pose["people"], *pose["props"]])
    assert 'mass("CHAR:[@甲]", "person", east=1.2' in script
    assert 'mass("PROP:[酒壶]", "prop"' in script
    opening = shot_pose_boxes(text, [])
    assert opening["beat"] == "开场"
    assert occupant_mass_script(opening["people"]).count("east=0") >= 1


def test_shot_still_keeps_opening_stance_and_facing():
    from app.services.script_analysis_flow.environment_layout import occupant_mass_script
    from app.services.script_analysis_flow.environment_layout_job import (
        merge_shot_white_sheets,
        shot_pose_boxes,
        shot_white_model_mode,
    )

    text = """
【白模测算】
环境=客栈大堂｜原点=八仙桌｜东0北0
具=八仙桌｜东=0｜北=0｜底=0｜沿东=1.8｜沿北=0.9｜高=0.75
人=CHAR:[@甲]｜拍=开场｜东=0｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜罗盘朝向=北
【/白模测算】
[BEAT_START:1]
人=CHAR:[@甲]｜拍=1｜东=1.2｜北=0｜底=0｜沿东=0.45｜沿北=0.25｜高=1.7｜罗盘朝向=南
件=PROP:[酒壶]｜拍=1｜东=0.2｜北=0｜底=0.75｜沿东=0.2｜沿北=0.2｜高=0.2｜朝向=东
镜=B1｜东=0｜北=-2｜高=1.6｜望=北｜景别=MS｜视场=47
[BEAT_END:1]
"""
    pose = shot_pose_boxes(text, [1])
    script = occupant_mass_script([*pose["people"], *pose["props"]])
    assert 'face="南"' in script
    assert 'face="东"' in script
    assert "east=1.2" in script
    assert shot_white_model_mode("still") == "still"
    assert shot_white_model_mode("animation") == "animation"
    kept = merge_shot_white_sheets(
        [{"name": "0度客栈大堂", "video_url": "/a.mp4", "image_url": "/a.mp4"}],
        [{"name": "0度客栈大堂", "kind": "still", "image_url": "/b.png"}],
        "still",
    )
    assert [row.get("video_url") or row.get("kind") for row in kept] == ["/a.mp4", "still"]
    replaced = merge_shot_white_sheets(kept, [{"name": "0度客栈大堂", "kind": "animation", "video_url": "/c.mp4", "image_url": "/c.mp4"}], "animation")
    assert [row.get("kind") or "animation" for row in replaced] == ["still", "animation"]
    assert replaced[0]["image_url"] == "/b.png"
    from app.services.shot_list_compact import _compact_white_model_sheets

    compact = _compact_white_model_sheets(replaced)
    assert compact[0]["kind"] == "still" and "video_url" not in compact[0]
    assert compact[1]["video_url"] == "/c.mp4"


def test_blender_process_env_prefers_tree_lib(tmp_path):
    import os

    from app.services.script_analysis_flow.environment_layout_blender import blender_process_env

    lib = tmp_path / "lib"
    lib.mkdir()
    exe = tmp_path / "blender"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    env = blender_process_env(str(exe))
    assert env["LD_LIBRARY_PATH"].split(os.pathsep)[0] == str(lib)


def test_long_lens_keeps_a_person_edge_when_they_step_closer():
    import os
    import subprocess
    import tempfile

    from PIL import Image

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
        'mass("地面", "floor", 0, 0, 8, 8, 0.1, 0)',
        'mass("北墙", "wall", 0, 4, 8, 0.2, 3, 0)',
        'mass("南墙", "wall", 0, -4, 8, 0.2, 3, 0)',
        'mass("东墙", "wall", 4, 0, 0.2, 8, 3, 0)',
        'mass("西墙", "wall", -4, 0, 0.2, 8, 3, 0)',
        'mass("台", "furniture", 0, -0.5, 2.0, 1.2, 1.0, 0)',
        'mass("CHAR:[@人]", "person", 0, 0.70, 0.45, 0.25, 1.80, 0, face="南")',
    ])
    motion = "\n".join([
        "SECONDS = 2.00",
        "FPS = 8",
        "CAM t=0 view=north dolly=0.70 rise=0 pan=0 dip=0",
        "CAM t=2 view=north dolly=1.00 rise=0 pan=0 dip=0",
        "FOCAL t=0 mm=85",
        "FOCAL t=2 mm=85",
        'MOVE "CHAR:[@人]" t=0.00 east=0.00 north=0.70',
        'MOVE "CHAR:[@人]" t=2.00 east=0.00 north=0.20',
    ])
    binary = render_white_model(script, view="north", motion=motion)
    import imageio_ffmpeg
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "clip.mp4")
    with open(path, "wb") as handle:
        handle.write(binary)
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([exe, "-y", "-i", path, os.path.join(folder, "f_%04d.png")], check=True, capture_output=True)
    frames = sorted(name for name in os.listdir(folder) if name.startswith("f_"))
    assert len(frames) >= 8
    for name in frames:
        gray = Image.open(os.path.join(folder, name)).convert("L")
        dark = sum(gray.histogram()[:80])
        assert dark > 400, name


def test_long_lens_keeps_the_prop_with_the_person():
    import os
    import subprocess
    import tempfile

    from PIL import Image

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
        'mass("地面", "floor", 0, 0, 8, 8, 0.04, 0)',
        'mass("北墙", "wall", 0, 4, 8, 0.2, 3.2, 0)',
        'mass("南墙", "wall", 0, -4, 8, 0.2, 3.2, 0)',
        'mass("东墙", "wall", 4, 0, 0.2, 8, 3.2, 0)',
        'mass("西墙", "wall", -4, 0, 0.2, 8, 3.2, 0)',
        'mass("主控台", "furniture", 0, 1.5, 2.2, 0.9, 0.75, 0)',
        'mass("CHAR:[@顾沉舟]", "person", 0, 0.7, 0.45, 0.25, 1.8, 0)',
        'mass("PROP:[透明装甲手提箱_开态]", "prop", 0, 0.0, 0.4, 0.3, 0.2, 0.75)',
    ])
    motion = "\n".join([
        "SECONDS = 2.00",
        "FPS = 8",
        "CAM t=0 view=north dolly=0.70 rise=0 pan=0 dip=0",
        "CAM t=2 view=north dolly=0 rise=0 pan=0 dip=12",
        "FOCAL t=0 mm=85",
        "FOCAL t=2 mm=85",
        'MOVE "CHAR:[@顾沉舟]" t=0.00 east=0.00 north=0.70',
        'MOVE "CHAR:[@顾沉舟]" t=2.00 east=0.00 north=0.70',
        'MOVE "PROP:[透明装甲手提箱_开态]" t=0.00 east=0.00 north=0.00',
        'MOVE "PROP:[透明装甲手提箱_开态]" t=2.00 east=0.00 north=-0.40',
    ])
    binary = render_white_model(script, view="north", motion=motion)
    import imageio_ffmpeg
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "clip.mp4")
    with open(path, "wb") as handle:
        handle.write(binary)
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([exe, "-y", "-i", path, os.path.join(folder, "f_%04d.png")], check=True, capture_output=True)
    frames = sorted(name for name in os.listdir(folder) if name.startswith("f_"))
    assert len(frames) >= 8

    def bands(name):
        image = Image.open(os.path.join(folder, name)).convert("L")
        width, height = image.size
        pixels = list(image.getdata())
        lower = height * 2 // 3
        bottom = sum(1 for index, value in enumerate(pixels) if value < 80 and index // width >= lower)
        return bottom, width, height

    start_bottom, _width, _height = bands(frames[0])
    end_bottom, _width, _height = bands(frames[-1])
    assert start_bottom > 80
    assert end_bottom > 80
    assert abs(start_bottom - end_bottom) > 20


def test_east_two_shot_keeps_both_people_while_one_walks():
    import os
    import subprocess
    import tempfile

    from PIL import Image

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
        'mass("地面", "floor", 0, 0, 10, 8, 0.04, 0)',
        'mass("南墙", "wall", 0, -4, 10, 0.25, 3.2, 0)',
        'mass("北墙", "wall", 0, 4, 10, 0.25, 3.2, 0)',
        'mass("东墙", "wall", 5, 0, 0.25, 8, 3.2, 0)',
        'mass("西墙", "wall", -5, 0, 0.25, 8, 3.2, 0)',
        'mass("中央金属台", "furniture", 0, 0, 2.6, 1.7, 0.75, 0)',
        'mass("CHAR:[@顾沉舟]", "person", 0, 0.70, 0.45, 0.25, 1.8, 0)',
        'mass("CHAR:[@沈清璃]", "person", 0, -1.80, 0.45, 0.25, 1.7, 0)',
    ])
    motion = "\n".join([
        "SECONDS = 5.00",
        "FPS = 8",
        "CAM t=0 view=east dolly=0 rise=0 pan=0 dip=0",
        "CAM t=5 view=east dolly=0 rise=0 pan=0 dip=0",
        "FOCAL t=0 mm=24",
        "FOCAL t=5 mm=24",
        'MOVE "CHAR:[@顾沉舟]" t=0.00 east=0.00 north=0.70',
        'MOVE "CHAR:[@顾沉舟]" t=5.00 east=0.00 north=0.70',
        'MOVE "CHAR:[@沈清璃]" t=0.00 east=0.00 north=-1.80',
        'MOVE "CHAR:[@沈清璃]" t=5.00 east=0.00 north=-0.80',
    ])
    binary = render_white_model(script, view="east", motion=motion)
    import imageio_ffmpeg
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "clip.mp4")
    with open(path, "wb") as handle:
        handle.write(binary)
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run([exe, "-y", "-i", path, os.path.join(folder, "f_%04d.png")], check=True, capture_output=True)
    frames = sorted(name for name in os.listdir(folder) if name.startswith("f_"))
    assert len(frames) >= 16

    def dark_map(name):
        image = Image.open(os.path.join(folder, name)).convert("L")
        width, height = image.size
        pixels = list(image.getdata())
        third = width // 3
        left = sum(1 for index, value in enumerate(pixels) if value < 80 and index % width < third)
        right = sum(1 for index, value in enumerate(pixels) if value < 80 and index % width >= width - third)
        return left, right, pixels

    start_left, start_right, start_pixels = dark_map(frames[0])
    end_left, end_right, end_pixels = dark_map(frames[-1])
    assert start_left > 80 and start_right > 80
    assert end_left > 80 and end_right > 80
    changed = sum(1 for a, b in zip(start_pixels, end_pixels) if abs(a - b) > 30)
    assert changed > 400


def test_blender_renders_a_four_view_sheet_from_script():
    from app.services.script_analysis_flow.environment_layout_blender import (
        LayoutRenderError,
        blender_executable,
        render_white_model,
    )
    try:
        blender_executable()
    except LayoutRenderError:
        return
    binary = render_white_model(extract_layout_script(ROOM_SCRIPT))
    assert binary.startswith(b"\x89PNG")
    from PIL import Image, ImageStat
    import io
    image = Image.open(io.BytesIO(binary)).convert("RGB")
    assert image.size == (1280, 720)
    assert ImageStat.Stat(image.convert("L")).stddev[0] > 8
    faces = sum(1 for value in image.convert("L").getdata() if 30 <= value <= 220)
    assert faces > 1000, faces
    gray = image.convert("L")
    divider = [gray.getpixel((640, y)) for y in range(0, 720, 24)]
    assert sum(divider) / len(divider) < 160


GATE_FACE_SCRIPT = "\n".join([
    "FOCAL_MM = 35",
    'mass("据点混凝土地面", "floor", east=0, north=0, along_east=6.5, along_north=7.5, height=0.04, bottom=0)',
    'mass("工业防爆吊灯所在天花", "ceiling", east=0, north=0, along_east=6.5, along_north=7.5, height=0.08, bottom=2.9)',
    'mass("加固闸门", "door", east=0, north=3.75, along_east=6.5, along_north=0.2, height=2.9, bottom=0)',
    'mass("粗粝工业墙皮", "wall", east=3.25, north=0, along_east=0.2, along_north=7.5, height=2.9, bottom=0)',
    'mass("工业立面墙皮", "wall", east=0, north=-3.75, along_east=6.5, along_north=0.2, height=2.9, bottom=0)',
    'mass("加固结构墙皮", "wall", east=-3.25, north=0, along_east=0.2, along_north=7.5, height=2.9, bottom=0)',
])


def test_full_face_gate_does_not_blank_the_facing_view():
    from app.services.script_analysis_flow.environment_layout_blender import (
        LayoutRenderError,
        blender_executable,
        render_white_model,
    )
    try:
        blender_executable()
    except LayoutRenderError:
        return
    binary = render_white_model(GATE_FACE_SCRIPT)
    from PIL import Image
    import io
    gray = Image.open(io.BytesIO(binary)).convert("L")
    assert gray.size == (1280, 720)

    def dark(box):
        return sum(1 for value in gray.crop(box).getdata() if value < 220)

    north = dark((16, 16, 624, 344))
    east = dark((656, 16, 1264, 344))
    south = dark((16, 376, 624, 704))
    west = dark((656, 376, 1264, 704))
    assert min(north, east, south, west) > 200, (north, east, south, west)


TALL_OFFICE_SCRIPT = "\n".join([
    "FOCAL_MM = 24",
    'mass("地毯", "floor", east=0, north=0, along_east=12.0, along_north=14.0, height=0.04, bottom=0)',
    'mass("天花", "ceiling", east=0, north=0, along_east=12.0, along_north=14.0, height=0.08, bottom=9.6)',
    'mass("办公桌", "furniture", east=0, north=0, along_east=2.8, along_north=1.4, height=0.75, bottom=0, face="上")',
    'mass("沙发", "furniture", east=0, north=-1.15, along_east=2.0, along_north=0.9, height=0.9, bottom=0, face="北")',
    'mass("北墙", "wall", east=0, north=7.0, along_east=12.0, along_north=0.3, height=9.6, bottom=0)',
    'mass("壁挂宽屏", "screen", east=0, north=6.85, along_east=4.0, along_north=0.06, height=2.25, bottom=1.0, face="南")',
    'mass("东墙", "wall", east=6.0, north=0, along_east=0.3, along_north=14.0, height=9.6, bottom=0)',
    'mass("大门", "door", east=5.85, north=0, along_east=0.06, along_north=1.6, height=2.4, bottom=0, state="全关")',
    'mass("南墙", "wall", east=0, north=-7.0, along_east=12.0, along_north=0.3, height=9.6, bottom=0)',
    'mass("西墙", "wall", east=-6.0, north=0, along_east=0.3, along_north=14.0, height=9.6, bottom=0)',
    'mass("落地窗", "window", east=-5.85, north=0, along_east=0.06, along_north=10.0, height=9.6, bottom=0, state="全关")',
])


def test_tall_room_south_view_is_not_the_rear_screen():
    from app.services.script_analysis_flow.environment_layout_blender import (
        LayoutRenderError,
        blender_executable,
        render_white_model,
    )
    try:
        blender_executable()
    except LayoutRenderError:
        return
    binary = render_white_model(TALL_OFFICE_SCRIPT)
    from PIL import Image
    import io
    gray = Image.open(io.BytesIO(binary)).convert("L")

    def dark(box):
        return sum(1 for value in gray.crop(box).getdata() if value < 220)

    south = dark((16, 376, 624, 704))
    assert south > 200, south


def test_skyway_is_one_lane_between_two_towers():
    opening = """
【六面一次】
焦段选择=偏24mm｜墙高=无｜原点主体=高空战道航线中段
下=高空战道航线中段｜号=#1｜距原点=北0米东0米｜方向线=引导线｜线平行=Y线｜线走向=从南到北｜尺度=南北无限制×东西6.50米。
中=高空战道航线中段1｜动线=高空穿梭航线起点到高空战道航线中段。[@高空战道航线中段]号=#1｜朝向=朝上｜屏面朝向=无｜距原点=北0米东0米｜占地=无限制×6.50米｜高=0.10米。
立面格栅高楼体号=#4｜壁关系=墙皮｜落点=东｜距原点=北0米东10.0米｜占地=沿墙无限制×高无限制×厚0.20米。
横向遮阳百叶高楼体号=#6｜壁关系=墙皮｜落点=西｜距原点=北0米东-10.0米｜占地=沿墙无限制×高无限制×厚0.20米。
"""
    script = script_from_opening(opening)
    assert "高空战道航线中段1" not in script
    assert script.count('mass("高空战道航线中段"') == 1
    lane = next(line for line in script.splitlines() if line.startswith('mass("高空战道航线中段"'))
    assert '"floor"' in lane
    assert "along_east=6.5" in lane
    assert "along_north=24" in lane
    assert "height=0.1" in lane
    assert 'mass("引导线"' in script
    east = next(line for line in script.splitlines() if "立面格栅高楼体" in line)
    west = next(line for line in script.splitlines() if "横向遮阳百叶高楼体" in line)
    assert "east=10" in east and "height=24" in east and "along_east=0.2" in east
    assert "east=-10" in west and "height=24" in west and "along_east=0.2" in west
    from app.services.script_analysis_flow.environment_layout_blender import white_model_source

    source = white_model_source(script)
    assert "cap = 6.0" in source
    assert 'axes in ({"x"}, {"y"})' in source


def test_cockpit_rows_reach_the_white_model():
    opening = """
【六面一次】
场所风格=近未来科技｜原点主体=操纵飞行座椅｜墙高=1.4米｜焦段偏35mm
[@操纵飞行座椅]｜朝向=南｜外沿差=0.4米
下=座舱防滑底板｜号=#1｜距原点=北0米东0米｜尺度=南北2.20×东西1.60。
[@操纵飞行座椅]号=#2｜朝向=南｜外沿差=0.4米｜距原点=北0.05米东0米｜占地=0.60×0.55米｜高=0.95米。
[@驾驶操纵台]号=#3｜朝向=朝上｜屏面朝向=北｜距原点=北-0.50米东0米｜占地=1.20×0.55米｜高=0.75米。
后部舱内减震壁号=#4｜壁关系=墙皮｜落点=北｜距原点=北1.10米东0米｜占地=1.60×1.40×0.15米。
左侧设备集成壁号=#5｜壁关系=墙皮｜落点=西｜距原点=北0米东-0.80米｜占地=2.20×1.40×0.15米。
后置防爆滑门号=#6｜壁关系=门洞｜距原点=北1.05米东0米｜占地=沿墙0.80米×高1.40米×厚0.05米｜开闭=全关｜开向=升。
弧形座舱透光挡风号=#7｜壁关系=窗洞｜距原点=北-1.05米东0米｜占地=沿墙1.40米×高0.90米×厚0.05米｜弧向=外弧｜透=透。
"""
    script = script_from_opening(opening)
    lines = {line.split(",", 1)[0]: line for line in script.splitlines() if line.startswith("mass(")}
    floor = lines['mass("座舱防滑底板"']
    assert 'kind="floor"' in floor or '"floor"' in floor
    assert 'shape="地"' in floor
    chair = lines['mass("操纵飞行座椅"']
    assert "north=0.05" in chair
    assert 'shape="地"' not in chair
    console = lines['mass("驾驶操纵台"']
    assert "north=-0.9" in console
    assert "驾驶操纵台全息" not in script
    assert "驾驶操纵台屏面" in script
    north_wall = lines['mass("后部舱内减震壁"']
    assert "along_east=1.6" in north_wall
    assert "along_north=0.15" in north_wall
    assert "height=1.4" in north_wall
    west_wall = lines['mass("左侧设备集成壁"']
    assert "along_east=0.15" in west_wall
    assert "along_north=2.2" in west_wall
    door = lines['mass("后置防爆滑门"']
    assert 'swing="升"' in door
    window = lines['mass("弧形座舱透光挡风"']
    assert 'arc="外弧"' in window
    assert 'glaze="透"' in window
    assert "bottom=0.25" in window
