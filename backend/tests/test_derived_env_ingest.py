# -*- coding: utf-8 -*-
from app.services.script_analysis_flow.derived_env_ingest import (
    QUAD_DEGREE_CONTRACT,
    build_derived_env_frame_anchor_injection,
    collect_derived_environment_jsons,
    extract_derived_environment_names_from_scene_text,
    format_camera_switch_line,
    parse_derived_env_extract_items,
    extract_grid_cell_prompt,
    compose_derived_view_prompt,
    align_returned_quad_rows,
    apply_main_environment_quad_prompts,
    QUAD_SHEET_SENTENCE,
    compose_stored_quad_prompt,
    environment_opening_to_keep,
    extract_named_design_openings,
    format_main_environment_quad_apply_failure,
    list_main_environment_draft_names,
    missing_requested_quad_drafts,
    main_environment_quad_prompt_ready,
    quad_cells_prompt_ready,
    parse_quad_degrees_from_prompt,
    resolve_grid_for_angle,
    retain_quad_sheet_image_url,
    build_derived_environment_item,
    merge_derived_environment_groups,
)


def test_cropped_cell_does_not_replace_quad_sheet():
    entity = type("Entity", (), {})()
    entity.id = 7
    entity.image_url = "https://cdn.example/sheet.png?token=old"
    entity.custom_attributes = {
        "quad_sheet_image_url": "https://cdn.example/sheet.png?token=old",
        "quad_cell_images": {
            "source_url": "https://cdn.example/sheet.png?token=old",
            "cells": {
                "左上": "https://cdn.example/tl.jpg",
                "右上": "https://cdn.example/tr.jpg",
                "左下": "https://cdn.example/bl.jpg",
                "右下": "https://cdn.example/br.jpg",
            },
        },
    }
    assert retain_quad_sheet_image_url(entity, "https://cdn.example/tl.jpg?e=1") == entity.image_url
    entity.image_url = "https://cdn.example/tl.jpg"
    assert retain_quad_sheet_image_url(entity, "https://cdn.example/tl.jpg") == "https://cdn.example/sheet.png?token=old"
    assert retain_quad_sheet_image_url(entity, "https://cdn.example/new-sheet.png") == "https://cdn.example/new-sheet.png"


SAMPLE = """【主体定位方案】掌柜=方式=相对｜锚=柜台｜组=无
【Beat主体定位】
B1=掌柜=方式=相对｜可见性=V｜组=无｜锚=柜台｜ENV:0度客栈大堂｜[DERIVED_ENV:0度客栈大堂]
B2=客人=方式=相对｜可见性=V｜组=无｜锚=客位｜ENV:180度客栈大堂｜[DERIVED_ENV:180度客栈大堂]
B3=掌柜=方式=相对｜可见性=V｜组=无｜锚=柜台｜ENV:0度客栈大堂_沙尘｜[DERIVED_ENV:0度客栈大堂_沙尘]
[DERIVED_ENV_EXTRACT_START]
[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜类型=第一刀｜触发=Master｜lens_profile=Wide｜axis_crossing=None｜spatial_axis=门—柜台｜同角切割父=无｜状态Delta=无｜背景=柜台｜画左=楼梯口｜画右=账房窗
[DERIVED_ENV] 名称=180度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=180｜类型=第一刀｜触发=反打｜lens_profile=Standard｜axis_crossing=PlannedReverse｜spatial_axis=门—柜台｜同角切割父=无｜状态Delta=无｜背景=正门｜画左=账房窗｜画右=楼梯口
[DERIVED_ENV] 名称=0度客栈大堂_沙尘｜所属主环境=客栈大堂｜view_angle_from_main=0｜类型=衍生的衍生｜触发=状态｜lens_profile=Wide｜axis_crossing=None｜spatial_axis=门—柜台｜同角切割父=0度客栈大堂｜状态Delta=地面沙尘加厚｜背景=柜台｜画左=楼梯口｜画右=账房窗
[DERIVED_ENV_EXTRACT_END]
"""


def test_parse_derived_env_tags_and_extract_block():
    items = parse_derived_env_extract_items(SAMPLE)
    names = {item["name"] for item in items}
    assert names == {"0度客栈大堂", "180度客栈大堂", "0度客栈大堂_沙尘"}
    by_name = {item["name"]: item for item in items}
    assert by_name["180度客栈大堂"]["angle"] == 180
    assert by_name["180度客栈大堂"]["main"] == "客栈大堂"
    assert by_name["0度客栈大堂_沙尘"]["kind"] == "衍生的衍生"
    assert by_name["0度客栈大堂"]["background"] == "柜台"
    assert by_name["0度客栈大堂"]["frame_left"] == "楼梯口"
    assert by_name["0度客栈大堂"]["frame_right"] == "账房窗"
    assert not by_name["0度客栈大堂"].get("references")
    assert by_name["180度客栈大堂"]["background"] == "正门"
    assert by_name["180度客栈大堂"]["frame_left"] == "账房窗"
    assert by_name["180度客栈大堂"]["frame_right"] == "楼梯口"


def test_frame_anchor_injection_lists_named_sides():
    block = build_derived_env_frame_anchor_injection(SAMPLE)
    assert block.startswith("【衍生环境画幅锚】")
    assert "本块由现场编排 [DERIVED_ENV_EXTRACT_START] 裁出" in block
    assert "可见环境主体=该行背景、画左、画右、可见内容白名单" in block
    assert "挂靠的角色与道具" in block
    assert "宫格参照=画外时" not in block
    assert (
        "ENV:[0度客栈大堂]｜所属主环境=ENV:[客栈大堂]｜view_angle_from_main=0｜"
        "背景=柜台｜画左=楼梯口｜画右=账房窗"
    ) in block
    assert (
        "ENV:[180度客栈大堂]｜所属主环境=ENV:[客栈大堂]｜view_angle_from_main=180｜"
        "背景=正门｜画左=账房窗｜画右=楼梯口"
    ) in block
    assert (
        "ENV:[0度客栈大堂_沙尘]｜所属主环境=ENV:[客栈大堂]｜view_angle_from_main=0｜"
        "背景=柜台｜画左=楼梯口｜画右=账房窗"
    ) in block
    assert "画外=柜台" not in block
    assert "画外=正门" not in block


def test_frame_anchor_injection_keeps_main_when_sides_missing():
    text = (
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜类型=第一刀\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    block = build_derived_env_frame_anchor_injection(text)
    assert "ENV:[0度客栈大堂]｜所属主环境=ENV:[客栈大堂]｜view_angle_from_main=0" in block
    assert "背景=" not in block.split("ENV:[0度客栈大堂]", 1)[1].split("\n", 1)[0]


def test_frame_anchor_injection_empty_when_no_derived():
    assert build_derived_env_frame_anchor_injection("无衍生") == ""


def test_frame_anchor_injection_keeps_subject_visibility():
    text = (
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "背景=柜台｜画左=楼梯｜画右=窗｜可见内容白名单=柜台:正面｜"
        "画外=正门｜不可见内容=后院门\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    block = build_derived_env_frame_anchor_injection(text)
    assert "可见内容白名单=柜台:正面" in block
    assert "不可见内容=后院门" in block
    assert "画外=正门（不可见）" in block
    assert "不改锚" in block
    assert "离开上一具挂靠物" in block
    assert "面向镜头" in block


def test_first_cut_json_matches_environment_design_template():
    item = build_derived_environment_item(
        {
            "name": "180度客栈大堂",
            "main": "客栈大堂",
            "angle": 180,
            "kind": "第一刀",
            "lens_profile": "Standard",
            "axis_crossing": "PlannedReverse",
        }
    )
    assert item["generation_prompt_cn"] == "待生成"
    assert item["custom_attributes"]["view_angle_from_main"] == 180
    assert item["custom_attributes"]["grid_token"] == "左下180度"
    assert "截取宫格=左下180度格" in item["dependency_strategy"]["logic"]
    assert item["visual_dependencies"] == ["ENV:[客栈大堂]"]
    assert item["description_cn"] == ""
    assert item["dependency_strategy"]["type"] == "Type A"
    assert QUAD_DEGREE_CONTRACT in item["dependency_strategy"]["logic"]
    assert "截取宫格=左下180度格" in item["dependency_strategy"]["logic"]


def test_camera_switch_line_uses_cardinal_and_visible_far_anchor():
    line = format_camera_switch_line(angle=90, far_anchor="雕花窗格", lens_profile="Standard")
    assert "机位=望向=正东" in line
    assert "远锚=雕花窗格" in line
    assert "焦距=50mm标准" in line
    assert "禁以画外主体定位" in line
    assert "禁止重写桌椅朝向、左右对调、扇区换边" in line


def test_parse_quad_degrees_from_locked_line_and_panel_titles():
    locked = parse_quad_degrees_from_prompt(
        "2×2 四宫格。" + QUAD_DEGREE_CONTRACT + "。[0度格-左上·北]"
    )
    assert locked == {"左上": 0, "右上": 90, "左下": 180, "右下": 270}
    from_titles = parse_quad_degrees_from_prompt(
        "[0度格-左上·北] [90度格-右上·东] [180度格-左下·南] [270度格-右下·西]"
    )
    assert from_titles == locked
    assert parse_quad_degrees_from_prompt("") == locked
    legacy = parse_quad_degrees_from_prompt(
        "四宫度数=左上0度｜右上90度｜右下180度｜左下270度"
    )
    assert legacy == {"左上": 0, "右上": 90, "右下": 180, "左下": 270}
    swapped = parse_quad_degrees_from_prompt(
        "四宫度数=左上180度｜右上270度｜右下0度｜左下90度"
    )
    assert swapped == {"左上": 180, "右上": 270, "右下": 0, "左下": 90}


def test_resolve_grid_follows_existing_main_env_prompt():
    default_crop = resolve_grid_for_angle(180)
    assert default_crop["token"] == "左下180度"
    assert default_crop["grid"] == "左下180度格"
    assert default_crop["quad_line"] == QUAD_DEGREE_CONTRACT
    legacy_crop = resolve_grid_for_angle(
        180,
        "四宫度数=左上0度｜右上90度｜右下180度｜左下270度。[180度格-右下·南]",
    )
    assert legacy_crop["token"] == "右下180度"
    assert legacy_crop["grid"] == "右下180度格"
    legacy_item = build_derived_environment_item(
        {"name": "180度客栈大堂", "main": "客栈大堂", "angle": 180, "kind": "第一刀"},
        main_prompt="四宫度数=左上0度｜右上90度｜右下180度｜左下270度。[180度格-右下·南]",
    )
    assert legacy_item["generation_prompt_cn"] == "待生成"
    assert legacy_item["custom_attributes"]["grid_token"] == "右下180度"
    existing = (
        "【四向拼图】四宫度数=左上90度｜右上0度｜右下270度｜左下180度。"
        "[90度格-左上] [0度格-右上] [270度格-右下] [180度格-左下]"
    )
    crop = resolve_grid_for_angle(180, existing)
    assert crop["token"] == "左下180度"
    assert crop["grid"] == "左下180度格"
    assert "左下180度" in crop["quad_line"]
    item = build_derived_environment_item(
        {"name": "180度客栈大堂", "main": "客栈大堂", "angle": 180, "kind": "第一刀"},
        main_prompt=existing,
    )
    assert item["generation_prompt_cn"] == "待生成"
    assert item["custom_attributes"]["grid_token"] == "左下180度"


def test_extract_grid_cell_prompt_slices_matching_panel():
    prompt = (
        "【四向拼图】\n"
        "2×2 四宫格。" + QUAD_DEGREE_CONTRACT + "。\n"
        "[0度格-左上·北]\n左侧面：床在画面左。\n"
        "[90度格-右上·东]\n正面：窗。\n"
        "[180度格-左下·南]\n正面：门在远处。\n"
        "[270度格-右下·西]\n正面：柜。\n"
    )
    cell = extract_grid_cell_prompt(prompt, 180)
    assert cell["position"] == "左下"
    assert cell["grid"] == "左下180度格"
    assert cell["cell_prompt"].startswith("[180度格-左下·南]")
    assert "门在远处" in cell["cell_prompt"]
    assert "床在画面左" not in cell["cell_prompt"]
    assert "正面：柜" not in cell["cell_prompt"]
    legacy = (
        "四宫度数=左上0度｜右上90度｜右下180度｜左下270度。\n"
        "[0度格-左上·北]\n北。\n"
        "[180度格-右下·南]\n南门。\n"
        "[90度格-右上·东]\n东窗。\n"
        "[270度格-左下·西]\n西柜。\n"
    )
    legacy_cell = extract_grid_cell_prompt(legacy, 180)
    assert legacy_cell["position"] == "右下"
    assert legacy_cell["grid"] == "右下180度格"
    assert "南门" in legacy_cell["cell_prompt"]
    assert "东窗" not in legacy_cell["cell_prompt"]
    assert extract_grid_cell_prompt("只有开篇", 90)["cell_prompt"] == ""


def test_compose_derived_view_prompt_prefixes_shared_axis():
    prompt = (
        "【四向拼图】\n"
        "坐标系：X线从画面左到画面右，正方向在画面右。Y线从靠近镜头到远离镜头，正方向在远离镜头。Z向上。四格同一套。X线、Y线和Z不画成线，不画成字。\n"
        "[0度格-左上·北]\n左侧面：床在画面左。\n"
        "[90度格-右上·东]\n正面：窗。\n"
        "[180度格-左下·南]\n正面：门在远处。\n"
        "[270度格-右下·西]\n正面：柜。\n"
    )
    raw = extract_grid_cell_prompt(prompt, 180)["cell_prompt"]
    assert raw.startswith("[180度格-左下·南]")
    composed = compose_derived_view_prompt(prompt, 180)
    assert composed.startswith("坐标系：")
    assert "[180度格-左下·南]" in composed
    assert composed.index("坐标系：") < composed.index("[180度格-左下·南]")
    assert "正面：窗" not in composed
    assert compose_derived_view_prompt("只有开篇", 90) == ""
    legacy = compose_derived_view_prompt(
        "[180度格-左下·南]\n正面：门。\n",
        180,
    )
    assert legacy.startswith("坐标系：X线从画面左到画面右")
    assert "[180度格-左下·南]" in legacy


def test_main_environment_quad_prompt_requires_opening_and_four_cells():
    opening = "【六面一次】\n北壁=封闭面。\n"
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    assert main_environment_quad_prompt_ready(opening + cells) is True
    assert main_environment_quad_prompt_ready(opening) is False
    assert main_environment_quad_prompt_ready(cells) is False
    assert quad_cells_prompt_ready(cells) is True
    assert quad_cells_prompt_ready(opening) is False
    draft = (
        "【定位】\n后厨。\n"
        "【主体外形】\n[@灶台]（N-001）外形=双眼灶，材质=黑铸铁，纹样=无，颜色=墨黑。\n"
        "【色彩说明】\n主冷暖=冷，色系=煤灰蓝。\n"
        "【六面一次】\n北壁=封闭面。\n"
        "【北壁】\n白色瓷砖墙。\n"
    )
    stored = compose_stored_quad_prompt(draft, cells)
    assert stored.startswith(QUAD_SHEET_SENTENCE)
    assert stored.count("同一张16:9图") == 1
    assert "不留黑边" in stored
    assert "【定位】" not in stored
    assert "【主体外形】" in stored
    assert "对号上色" in stored
    assert "黑铸铁" in stored
    assert "【色彩说明】" in stored
    assert "煤灰蓝" in stored
    assert stored.index("【四向拼图】") < stored.index("【主体外形】")
    assert stored.index("【主体外形】") < stored.index("【色彩说明】")
    assert "【六面一次】" not in stored
    assert "【北壁】" not in stored
    assert "白色瓷砖" not in stored
    replaced = compose_stored_quad_prompt(draft + "【四向拼图】\n旧格\n", cells)
    assert replaced.count("【四向拼图】") == 1
    assert replaced.count("同一张16:9图") == 1
    assert "旧格" not in replaced
    assert "[0度格-左上·北]" in replaced
    plain = compose_stored_quad_prompt("【构图】\n大厅。\n", cells)
    assert plain.startswith(QUAD_SHEET_SENTENCE)
    assert "【四向拼图】" in plain
    assert "【构图】" not in plain
    composed = compose_stored_quad_prompt("", cells)
    assert composed.startswith(QUAD_SHEET_SENTENCE)
    assert "这一格只画在左上四分之一" in composed
    assert "这一格只画在右下四分之一" in composed
    echoed = compose_stored_quad_prompt(
        "",
        "【主环境设计稿】客栈大堂\n" + draft + cells,
        draft,
    )
    assert echoed.startswith(QUAD_SHEET_SENTENCE)
    assert "【定位】" not in echoed
    assert "【主体外形】" in echoed
    assert "【主环境设计稿】" not in echoed
    assert "【六面一次】" not in echoed
    assert "【北壁】" not in echoed
    rewritten = (
        "【定位】\n改过的定位。\n"
        "【主体外形】\n[@灶台]（N-001）外形=双眼灶，材质=白瓷，纹样=无，颜色=白。\n"
        "【色彩说明】\n主冷暖=暖，色系=改过的色。纵深色层：前景=黑｜中部=灰｜背景=只在入画时看见天光。\n"
        + cells
    )
    copied = compose_stored_quad_prompt(draft, rewritten, draft)
    assert "后厨" not in copied
    assert "改过的定位" not in copied
    assert "黑铸铁" in copied
    assert "白瓷" not in copied
    assert "煤灰蓝" in copied
    assert "改过的色" not in copied
    assert "纵深色层" not in copied
    assert "看见天光" not in copied
    depthy = draft.replace(
        "色系=煤灰蓝。",
        "色系=煤灰蓝。纵深色层：前景=黑｜中部=灰｜背景=蓝。",
    )
    stripped = compose_stored_quad_prompt(depthy, cells)
    assert "煤灰蓝" in stripped
    assert "纵深色层" not in stripped
    assert "前景=" not in stripped
    from app.services.script_analysis_flow.environment_reuse import crop_environment_asset_opening

    kept = environment_opening_to_keep(opening + cells, "", "")
    assert kept.startswith("【六面一次】")
    assert "【四向拼图】" not in kept
    assert environment_opening_to_keep(cells, opening, "") == opening.strip()
    new_opening = "【六面一次】\n北壁=前厅。\n"
    assert environment_opening_to_keep(new_opening, opening, "") == new_opening.strip()
    short_prefix = "【定位】\n后厨。\n【主体外形】\n黑铸铁。\n"
    assert environment_opening_to_keep(short_prefix + cells, draft, short_prefix) == draft.strip()
    assert "【六面一次】" in environment_opening_to_keep(short_prefix + cells, draft, short_prefix)
    assert "白色瓷砖" in environment_opening_to_keep(short_prefix + cells, draft, short_prefix)
    named = extract_named_design_openings(
        f"【主环境设计稿】客栈大堂\n{opening}\n【/主环境设计稿】"
    )
    assert named["客栈大堂"].startswith("【六面一次】")
    assert environment_opening_to_keep(cells, "旧开篇", named["客栈大堂"]) == named["客栈大堂"]
    cropped = crop_environment_asset_opening(stored)
    assert "【四向拼图】" not in cropped
    assert "同一张16:9图" not in cropped
    assert "黑铸铁" in cropped
    assert "煤灰蓝" in cropped


def test_compose_drops_unlisted_color_props_and_names_the_image_cliches():
    cells = (
        "【四向拼图】\n"
        "构图：方法=对称，倾向=对称。\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    draft = (
        "【主体外形】\n[@办公桌]（M-001）外形=案，材质=木，纹样=无，颜色=深棕。\n"
        "【色彩说明】\n调色机制=冷蓝环境基调与全息屏高光比。点缀暗橙@办公桌指示灯。\n"
    )
    stored = compose_stored_quad_prompt(draft, cells)
    assert "全息屏" not in stored
    assert "指示灯" not in stored
    assert "冷蓝" in stored
    assert "暗橙" in stored
    assert "只画各格已经点名的主体" in stored
    assert "窗外的城" not in stored
    assert "不画门外的走廊" not in stored
    assert "不把这一具画成多盏" not in stored
    assert stored.count("同一张16:9图") == 1
    assert "Do not enlarge the top-left panel." in stored
    assert stored.count("这一格只画在左上四分之一") == 1
    assert stored.count("这一格只画在右下四分之一") == 1
    assert "方法只在每一格内部" in stored


def test_quad_apply_failure_names_the_gap():
    opening = "【六面一次】\n北壁=封闭面。\n"
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    incomplete = format_main_environment_quad_apply_failure(
        [
            {"name": "重明防务大厦", "generation_prompt_cn": opening},
            {"name": "摩天云顶天台", "generation_prompt_cn": opening + cells},
        ],
        {"updated": ["摩天云顶天台"], "missing": []},
    )
    assert "主环境2条，提示词合格1条，已写入1条" in incomplete
    assert "重明防务大厦缺【四向拼图】、[0度格-左上" in incomplete
    assert "重明防务大厦缺【六面一次】" not in incomplete

    unmatched = format_main_environment_quad_apply_failure(
        [{"name": "地下军械库", "generation_prompt_cn": opening + cells}],
        {"updated": [], "missing": ["地下军械库"]},
    )
    assert "提示词合格1条，已写入0条" in unmatched
    assert "库中无同名环境：地下军械库" in unmatched
    assert format_main_environment_quad_apply_failure([], {}) == "四宫格未写回：结果里没有可写回的主环境。"


def test_quad_batch_requires_every_requested_draft():
    opening = "【六面一次】\n北壁=封闭面。\n"
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    source = (
        f"【主环境设计稿】寰宇集团总裁办公室\n{opening}\n【/主环境设计稿】\n"
        f"【主环境设计稿】摩天大楼玻璃幕墙外空域\n{opening}\n【/主环境设计稿】"
    )
    assert list_main_environment_draft_names(source) == [
        "寰宇集团总裁办公室",
        "摩天大楼玻璃幕墙外空域",
    ]
    partial = [{"name": "寰宇集团总裁办公室", "generation_prompt_cn": opening + cells}]
    assert missing_requested_quad_drafts(source, partial) == ["摩天大楼玻璃幕墙外空域"]
    complete = partial + [{"name": "摩天大楼玻璃幕墙外空域", "generation_prompt_cn": opening + cells}]
    assert missing_requested_quad_drafts(source, complete) == []
    incomplete = [
        {"name": "寰宇集团总裁办公室", "generation_prompt_cn": opening},
        {"name": "摩天大楼玻璃幕墙外空域", "generation_prompt_cn": opening + cells},
    ]
    assert missing_requested_quad_drafts(source, incomplete) == ["寰宇集团总裁办公室"]


def test_single_quad_return_binds_when_the_model_renames_it():
    opening = "【定位】\n后厨。\n【六面一次】\n北壁=封闭面。\n"
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    source = f"【主环境设计稿】客栈大堂\n{opening}\n【/主环境设计稿】"
    renamed = [{"name": "0度客栈大堂", "generation_prompt_cn": cells}]
    assert missing_requested_quad_drafts(source, renamed) == []
    aligned = align_returned_quad_rows(source, renamed)
    assert [row["name"] for row in aligned] == ["客栈大堂"]
    spaced = [{"name": "客栈 大堂｜室内", "generation_prompt_cn": cells}]
    assert missing_requested_quad_drafts(source, spaced) == []
    batch = (
        f"【主环境设计稿】客栈大堂\n{opening}\n【/主环境设计稿】\n"
        f"【主环境设计稿】天台\n{opening}\n【/主环境设计稿】"
    )
    assert missing_requested_quad_drafts(batch, renamed) == ["客栈大堂", "天台"]


class _QuadEntity:
    def __init__(self, name, prompt="旧稿"):
        self.name = name
        self.name_en = ""
        self.generation_prompt_cn = prompt
        self.description = ""
        self.custom_attributes = {}


class _QuadQuery:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *_args, **_kwargs):
        return self

    def all(self):
        return list(self._rows)


class _QuadDb:
    def __init__(self, rows):
        self._rows = rows

    def query(self, *_args, **_kwargs):
        return _QuadQuery(self._rows)


def test_derived_main_design_prompt_is_delta_only_and_keeps_its_name():
    from app.services.script_analysis_flow.derived_env_ingest import (
        DERIVED_MAIN_PROMPT,
        derived_main_design_subjects,
        match_derived_main_entity,
    )

    class _Entity:
        def __init__(self, name, attrs, prompt="【四向拼图】整间照抄"):
            self.name = name
            self.name_en = name
            self.generation_prompt_cn = prompt
            self.custom_attributes = attrs

    source = _Entity("客栈大堂", {}, "【定位】\n【六面一次】\n【四向拼图】全文")
    derived = _Entity(
        "客栈大堂_破损",
        {
            "derived_kind": "derived_main",
            "source_main_environment": "客栈大堂",
            "main_environment": "客栈大堂",
            "state_delta": "南壁破了一个洞",
            "source": "programmatic_derived_framing",
        },
    )
    assert match_derived_main_entity([source, derived], ["客栈大堂"]) is None
    assert match_derived_main_entity([source, derived], ["客栈大堂_破损｜Damaged"]) is derived
    payload = derived_main_design_subjects(derived)
    row = payload["environments"][0]
    assert row["name"] == "客栈大堂_破损"
    assert row["generation_prompt_cn"] == DERIVED_MAIN_PROMPT.format(
        name="客栈大堂_破损",
        source="客栈大堂",
        delta="南壁破了一个洞",
    )
    assert "【四向拼图】" not in row["generation_prompt_cn"]
    assert "【六面一次】" not in row["generation_prompt_cn"]
    assert row["visual_dependencies"] == ["ENV:[客栈大堂]"]
    assert row["custom_attributes"]["derived_kind"] == "derived_main"
    assert row["custom_attributes"]["state_delta"] == "南壁破了一个洞"


def test_wiped_derived_main_regen_keeps_delta_and_quad_dependency():
    from app.services.script_analysis_flow.derived_env_ingest import (
        DERIVED_MAIN_PROMPT,
        resolve_derived_main_design_payload,
    )

    class _Entity:
        def __init__(self, name, attrs=None, prompt=""):
            self.name = name
            self.name_en = name
            self.type = "environment"
            self.generation_prompt_cn = prompt
            self.custom_attributes = attrs or {}
            self.dependency_strategy = {}
            self.visual_dependencies = []

    copied = (
        "【定位】\n【六面一次】\n【四向拼图】\n"
        "[0度格-左上\n[90度格-右上\n[180度格-左下\n[270度格-右下\n"
    )
    source = _Entity("客栈大堂", {}, copied)
    wiped = _Entity("客栈大堂_破损", {}, copied)
    child = _Entity(
        "0度客栈大堂_破损",
        {
            "derived_from_state": True,
            "derived_kind": "first_cut",
            "derived_main_environment": "客栈大堂_破损",
            "source_main_environment": "客栈大堂",
            "state_delta": "南壁破了一个洞",
        },
        "待生成",
    )
    payload = resolve_derived_main_design_payload([source, wiped, child], ["客栈大堂_破损"])
    row = payload["environments"][0]
    expected = DERIVED_MAIN_PROMPT.format(
        name="客栈大堂_破损",
        source="客栈大堂",
        delta="南壁破了一个洞",
    )
    assert row["name"] == "客栈大堂_破损"
    assert row["generation_prompt_cn"] == expected
    assert "【四向拼图】" not in row["generation_prompt_cn"]
    assert row["visual_dependencies"] == ["ENV:[客栈大堂]"]
    assert row["custom_attributes"]["derived_kind"] == "derived_main"
    assert resolve_derived_main_design_payload([source, wiped, child], ["客栈大堂"]) is None

    framing = (
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂_破损｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=衍生的衍生｜同角切割父=0度客栈大堂｜状态Delta=南壁破了一个洞\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    from_frame = resolve_derived_main_design_payload(
        [source],
        ["客栈大堂_破损"],
        framing_texts=[framing],
    )
    assert from_frame["environments"][0]["generation_prompt_cn"] == expected
    assert from_frame["environments"][0]["visual_dependencies"] == ["ENV:[客栈大堂]"]


def test_quad_apply_does_not_copy_full_grid_onto_derived_main():
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    delta = "衍生主环境=客栈大堂_破损。被依赖主环境=客栈大堂。状态Delta=南壁破了一个洞。"
    entity = _QuadEntity("客栈大堂_破损", delta)
    entity.custom_attributes = {
        "derived_kind": "derived_main",
        "source_main_environment": "客栈大堂",
        "state_delta": "南壁破了一个洞",
    }
    applied = apply_main_environment_quad_prompts(
        _QuadDb([entity]),
        project_id=1,
        episode_id=7,
        rows=[{"name": "客栈大堂_破损", "generation_prompt_cn": cells}],
        openings={"客栈大堂_破损": "【定位】\n【六面一次】\n全文"},
    )
    assert applied["updated"] == []
    assert applied["skipped"] == ["客栈大堂_破损"]
    assert entity.generation_prompt_cn == delta


def test_quad_apply_does_not_overwrite_a_wiped_derived_main():
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    source = _QuadEntity("客栈大堂", cells)
    source.type = "environment"
    wiped = _QuadEntity("客栈大堂_破损", cells)
    wiped.type = "environment"
    child = _QuadEntity("0度客栈大堂_破损", "待生成")
    child.type = "environment"
    child.custom_attributes = {
        "derived_from_state": True,
        "derived_main_environment": "客栈大堂_破损",
        "source_main_environment": "客栈大堂",
        "state_delta": "南壁破了一个洞",
    }
    applied = apply_main_environment_quad_prompts(
        _QuadDb([source, wiped, child]),
        project_id=1,
        episode_id=7,
        rows=[{"name": "客栈大堂_破损", "generation_prompt_cn": cells}],
        openings={"客栈大堂_破损": "【定位】\n【六面一次】\n全文"},
    )
    assert applied["updated"] == []
    assert applied["skipped"] == ["客栈大堂_破损"]
    assert wiped.generation_prompt_cn == cells


def test_single_quad_apply_writes_the_folded_library_row():
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    opening = "【定位】\n后厨。\n【六面一次】\n北壁=封闭面。\n"
    entity = _QuadEntity("客栈 大堂｜室内")
    other = _QuadEntity("天台", "另一处")
    applied = apply_main_environment_quad_prompts(
        _QuadDb([entity, other]),
        project_id=1,
        episode_id=7,
        rows=[{"name": "客栈大堂", "generation_prompt_cn": cells}],
        openings={"客栈大堂": opening},
    )
    assert applied["updated"] == ["客栈 大堂｜室内"]
    assert applied["missing"] == []
    assert "【四向拼图】" in entity.generation_prompt_cn
    assert "[270度格-右下·西]" in entity.generation_prompt_cn
    assert "后厨" in entity.generation_prompt_cn
    assert entity.description.startswith("【定位】")
    assert other.generation_prompt_cn == "另一处"


def test_quad_apply_drops_the_previous_layout_pictures():
    cells = (
        "【四向拼图】\n"
        "[0度格-左上·北]\n"
        "[90度格-右上·东]\n"
        "[180度格-左下·南]\n"
        "[270度格-右下·西]\n"
    )
    opening = "【定位】\n后厨。\n【六面一次】\n北壁=封闭面。\n"
    entity = _QuadEntity("客栈 大堂｜室内")
    entity.custom_attributes = {
        "layout_image_url": "https://old/quad.png",
        "layout_plate_url": "https://old/plate.png",
        "layout_control_url": "https://old/control.png",
        "layout_script": "old",
        "layout_boxes": [],
        "layout_opening_digest": "old",
    }
    apply_main_environment_quad_prompts(
        _QuadDb([entity]),
        project_id=1,
        episode_id=7,
        rows=[{"name": "客栈大堂", "generation_prompt_cn": cells}],
        openings={"客栈大堂": opening},
    )
    attrs = entity.custom_attributes
    assert "layout_image_url" not in attrs
    assert "layout_plate_url" not in attrs
    assert "layout_control_url" not in attrs
    assert "layout_script" not in attrs
    assert "layout_boxes" not in attrs
    assert "layout_opening_digest" not in attrs
    assert attrs["main_environment_opening"].startswith("【定位】")


def test_build_item_persists_frame_anchors():
    item = build_derived_environment_item(
        {
            "name": "0度客栈大堂",
            "main": "客栈大堂",
            "angle": 0,
            "kind": "第一刀",
            "background": "柜台",
            "frame_left": "楼梯口",
            "frame_right": "账房窗",
            "offscreen": "大门",
        }
    )
    attrs = item["custom_attributes"]
    assert attrs["background"] == "柜台"
    assert attrs["frame_left"] == "楼梯口"
    assert attrs["frame_right"] == "账房窗"
    assert attrs["offscreen"] == "大门"
    assert item["anchor_description"] == "柜台"
    assert "楼梯口" not in item["anchor_description"]
    assert "大门" not in item["anchor_description"]
    assert "画左=" not in item["anchor_description"]
    assert "画外=" not in item["anchor_description"]
    assert item["generation_prompt_cn"] == "待生成"
    assert "机位=望向=正北" in item["dependency_strategy"]["logic"]
    assert "远锚=柜台" in item["dependency_strategy"]["logic"]


def test_first_cut_anchor_description_empty_slots():
    item = build_derived_environment_item(
        {
            "name": "180度客栈大堂",
            "main": "客栈大堂",
            "angle": 180,
            "kind": "第一刀",
        }
    )
    assert item["anchor_description"] == ""


def test_derived_anchor_description_uses_world_and_hang_when_visible():
    from app.services.script_analysis_flow.derived_env_ingest import (
        format_derived_anchor_description,
        hang_visible_in_derived,
        parse_derived_env_extract_items,
        parse_main_environment_stage_anchors,
    )

    text = (
        "────【主环境】────\n"
        "【主环境】客栈大堂｜日夜内外=日/内\n"
        "【活动空间】整体环境锚点=古代中国客栈｜主舞台区=柜台前｜"
        "挂靠锚点=柜台｜锚点落=南｜动线=门到柜台\n"
        "0度轴=北｜四向+中心：0度=客栈大门｜90度=雕花窗格｜"
        "180度=柜台｜270度=贴墙木楼梯｜中心=八仙桌\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜类型=第一刀\n"
        "[DERIVED_ENV] 名称=180度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=180｜类型=第一刀\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    stage = parse_main_environment_stage_anchors(text)
    assert stage["客栈大堂"]["整体环境锚点"] == "古代中国客栈"
    assert stage["客栈大堂"]["挂靠锚点"] == "柜台"
    assert stage["客栈大堂"]["锚点落"] == "南"
    assert hang_visible_in_derived("南", 180) is True
    assert hang_visible_in_derived("南", 0) is False
    assert hang_visible_in_derived("中", 90) is True

    by_name = {item["name"]: item for item in parse_derived_env_extract_items(text)}
    north = build_derived_environment_item(by_name["0度客栈大堂"])
    south = build_derived_environment_item(by_name["180度客栈大堂"])
    assert north["anchor_description"] == "古代中国客栈，客栈大门，八仙桌"
    assert "整体环境锚点=" not in north["anchor_description"]
    assert "挂靠锚点=" not in north["anchor_description"]
    assert "（正面）" not in north["anchor_description"]
    assert south["anchor_description"] == "古代中国客栈，柜台，八仙桌"
    assert "整体环境锚点=" not in south["anchor_description"]
    assert north["custom_attributes"]["hang_visible"] is False
    assert south["custom_attributes"]["hang_visible"] is True
    assert north["custom_attributes"]["world_anchor"] == "古代中国客栈"
    assert format_derived_anchor_description(
        world_anchor="古代中国客栈",
        hang_anchor="柜台",
        hang_visible=True,
        background="客栈大门",
        frame_left="贴墙木楼梯",
        frame_right="雕花窗格",
        offscreen="红木柜台",
    ) == "古代中国客栈，客栈大门"
    assert format_derived_anchor_description(
        world_anchor="古代中国客栈",
        hang_anchor="柜台",
        hang_visible=True,
    ) == "古代中国客栈"
    assert format_derived_anchor_description(
        background="红木柜台与酒架、雕花窗、石狮、匾额",
    ) == "红木柜台，酒架，雕花窗，石狮，匾额"


def test_derived_anchors_copy_matching_main_env_angle_subjects():
    from app.services.script_analysis_flow.derived_env_ingest import (
        format_derived_anchor_description,
        parse_derived_env_extract_items,
        parse_main_environment_angle_subjects,
    )

    text = (
        "────【主环境】────\n"
        "【主环境】客栈大堂｜日夜内外=日/内\n"
        "0度轴=大门｜四向+中心：0度=客栈大门｜扇型=单扇｜开闭=半开｜"
        "90度=雕花窗格｜180度=红木柜台与酒架｜270度=贴墙木楼梯｜中心=八仙桌\n"
        "空中=通高梁架\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=第一刀｜背景=柜台｜画左=无｜画右=正门｜参照物=八仙桌、算盘\n"
        "[DERIVED_ENV] 名称=180度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=180｜"
        "类型=第一刀｜背景=正门｜画左=无｜画右=无\n"
        "[DERIVED_ENV] 名称=0度客栈大堂_仰天｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=特别｜特别表述=仰天:梁架｜背景=无｜画左=无｜画右=无\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    mains = parse_main_environment_angle_subjects(text)
    assert mains["客栈大堂"]["0"] == "客栈大门"
    assert mains["客栈大堂"]["90"] == "雕花窗格"
    assert mains["客栈大堂"]["180"] == "红木柜台与酒架"
    assert mains["客栈大堂"]["270"] == "贴墙木楼梯"
    assert mains["客栈大堂"]["空中"] == "通高梁架"
    assert mains["客栈大堂"]["中心"] == "八仙桌"

    by_name = {item["name"]: item for item in parse_derived_env_extract_items(text)}
    zero = by_name["0度客栈大堂"]
    assert zero["background"] == "客栈大门"
    assert zero["frame_left"] == "贴墙木楼梯"
    assert zero["frame_right"] == "雕花窗格"
    assert zero["offscreen"] == "红木柜台与酒架"
    assert not zero.get("references")
    reverse = by_name["180度客栈大堂"]
    assert reverse["background"] == "红木柜台与酒架"
    assert reverse["frame_left"] == "雕花窗格"
    assert reverse["frame_right"] == "贴墙木楼梯"
    assert reverse["offscreen"] == "客栈大门"
    look_up = by_name["0度客栈大堂_仰天"]
    assert look_up["background"] == "通高梁架"
    assert look_up["frame_left"] == "贴墙木楼梯"
    assert look_up["frame_right"] == "雕花窗格"
    assert look_up["offscreen"] == "红木柜台与酒架"

    built = build_derived_environment_item(zero)
    assert built["anchor_description"] == "客栈大门，八仙桌"
    assert built["custom_attributes"]["offscreen"] == "红木柜台与酒架"
    assert "无" not in built["anchor_description"]
    assert "画左=" not in built["anchor_description"]
    assert "画右=" not in built["anchor_description"]
    assert "画外=" not in built["anchor_description"]
    assert "贴墙木楼梯" not in built["anchor_description"]
    assert "雕花窗格" not in built["anchor_description"]
    assert "红木柜台" not in built["anchor_description"]
    assert "（正面）" not in built["anchor_description"]
    reverse_built = build_derived_environment_item(reverse)
    assert reverse_built["anchor_description"] == "红木柜台，酒架，八仙桌"
    assert "客栈大门" not in reverse_built["anchor_description"]
    assert "雕花窗格" not in reverse_built["anchor_description"]
    look_up_built = build_derived_environment_item(look_up)
    assert look_up_built["anchor_description"] == "通高梁架，八仙桌"
    assert "画外=" not in look_up_built["anchor_description"]
    assert "红木柜台" not in look_up_built["anchor_description"]
    assert format_derived_anchor_description(
        background="无", frame_left="无", frame_right="无", offscreen="无"
    ) == ""
    assert format_derived_anchor_description(offscreen="红木柜台") == ""
    assert format_derived_anchor_description(offscreen="红木柜台（不可见）") == ""

    injection = build_derived_env_frame_anchor_injection(text)
    assert "画外=红木柜台与酒架（不可见）" in injection
    assert "画外=客栈大门（不可见）" in injection
    assert "挂靠的角色与道具" in injection
    assert "禁止点名画外主体" not in injection


def test_sample_ingest_writes_frame_and_reference_anchors():
    groups = collect_derived_environment_jsons(SAMPLE)
    by_name = {
        row["name"]: row
        for group in groups
        for row in group["payload"]["environments"]
    }
    zero = by_name["0度客栈大堂"]["anchor_description"]
    assert zero == "柜台"
    assert by_name["180度客栈大堂"]["anchor_description"] == "正门"
    assert "画左=" not in zero
    assert "楼梯口" not in zero
    assert "账房窗" not in zero
    assert "参照物=" not in zero
    assert by_name["0度客栈大堂"]["generation_prompt_cn"] == "待生成"


def test_chosen_reference_subjects_cover_explicit_env_anchors():
    from app.services.script_analysis_flow.derived_env_ingest import (
        collect_chosen_reference_subjects,
        parse_derived_env_extract_items,
    )

    text = (
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=第一刀｜背景=客栈大门｜画左=贴墙木楼梯｜画右=雕花窗格｜画外=红木柜台\n"
        "[DERIVED_ENV] 名称=180度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=180｜"
        "类型=第一刀｜背景=红木柜台｜画左=雕花窗格｜画右=贴墙木楼梯｜画外=客栈大门\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
        "[BEAT_START:1]\n"
        "CHAR:[@掌柜]｜方式=相对｜站位=锚=八仙桌＋东｜锚=原点\n"
        "当前环境=ENV:[0度客栈大堂]｜[DERIVED_ENV:0度客栈大堂]\n"
        "机位锚=客栈大门+CHAR:[@掌柜]\n"
        "[BEAT_END:1]\n"
        "[BEAT_START:2]\n"
        "CHAR:[@掌柜]｜方式=相对｜锚=雕花窗格｜锚=PROP:[算盘]\n"
        "当前环境=ENV:[0度客栈大堂]｜[DERIVED_ENV:0度客栈大堂]\n"
        "[BEAT_END:2]\n"
        "[BEAT_START:4]\n"
        "CHAR:[@掌柜]｜方式=相对｜锚=贴墙木楼梯｜锚=红木柜台\n"
        "当前环境=ENV:[0度客栈大堂]｜[DERIVED_ENV:0度客栈大堂]\n"
        "[BEAT_END:4]\n"
        "[BEAT_START:3]\n"
        "CHAR:[@客人]｜方式=相对｜锚=红木柜台｜锚=CHAR:[@掌柜]\n"
        "当前环境=ENV:[180度客栈大堂]｜[DERIVED_ENV:180度客栈大堂]\n"
        "[BEAT_END:3]\n"
    )
    chosen = collect_chosen_reference_subjects(text)
    assert chosen["0度客栈大堂"] == ["八仙桌", "客栈大门", "雕花窗格", "贴墙木楼梯", "红木柜台"]
    assert chosen["180度客栈大堂"] == ["红木柜台"]
    by_name = {item["name"]: item for item in parse_derived_env_extract_items(text)}
    zero = build_derived_environment_item(by_name["0度客栈大堂"])
    reverse = build_derived_environment_item(by_name["180度客栈大堂"])
    assert zero["anchor_description"] == "客栈大门，八仙桌"
    assert "红木柜台" not in zero["anchor_description"]
    assert "雕花窗格" not in zero["anchor_description"]
    assert "贴墙木楼梯" not in zero["anchor_description"]
    assert "机位后不可见" not in zero["anchor_description"]
    assert "（正面）" not in zero["anchor_description"]
    assert "掌柜" not in zero["anchor_description"]
    assert reverse["anchor_description"] == "红木柜台"
    assert "八仙桌" not in reverse["anchor_description"]
    assert zero["custom_attributes"]["chosen_references"] == "八仙桌、客栈大门、雕花窗格、贴墙木楼梯、红木柜台"


def test_180_anchor_description_keeps_visible_faces_only():
    from app.services.script_analysis_flow.derived_env_ingest import (
        drop_invisible_anchor_features,
        format_derived_anchor_description,
    )

    described = format_derived_anchor_description(
        background="南向双开防爆大门",
        frame_left="东壁屏风",
        frame_right="西壁书柜",
        offscreen="北向全景防弹落地窗",
        chosen_references=[
            "黑色大理石行政案台",
            "真皮高背椅",
            "大理石茶几",
            "南向双开防爆大门",
            "北向全景防弹落地窗",
        ],
    )
    assert described == (
        "南向双开防爆大门，黑色大理石行政案台，真皮高背椅，大理石茶几"
    )
    assert "落地窗" not in described
    assert "东壁屏风" not in described
    assert "西壁书柜" not in described
    assert "（正面）" not in described
    rewritten = (
        "简要特征=黑色大理石行政案台，真皮高背椅，大理石茶几，"
        "南向双开防爆大门，北向全景防弹落地窗"
    )
    assert drop_invisible_anchor_features(
        rewritten,
        offscreen="北向全景防弹落地窗",
    ) == "黑色大理石行政案台，真皮高背椅，大理石茶几，南向双开防爆大门"
    assert drop_invisible_anchor_features(
        "简要特征=红木柜台（正面），客栈大门（机位后不可见）",
        offscreen="客栈大门",
    ) == "红木柜台"


def test_derived_env_anchors_drop_character_and_prop_content():
    from app.services.script_analysis_flow.derived_env_ingest import (
        format_derived_anchor_description,
        parse_derived_env_extract_items,
    )

    dirty = (
        "【主体定位方案】CHAR:[@金镶玉]=方式=相对｜锚=二楼客房木门\n"
        "CHAR:[@金镶玉]右手挥出气刃。PROP:[皇家暗纹玉佩]脱落。"
        "CHAR:[@金镶玉]冷冷逼视。CHAR:[@李玄]死死抿住唇线。"
        "CHAR:[@金镶玉]双手猛然合拢结印。CHAR:[@李玄]后背撞上木门。"
        "CHAR:[@金镶玉]双掌齐出。\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=第一刀｜背景=二楼雕花栏杆｜画左=客栈大门｜画右=柜台｜"
        "参照物=二楼客房木门、二楼雕花栏杆、CHAR:[@金镶玉]右手挥出气刃、"
        "PROP:[皇家暗纹玉佩]脱落、CHAR:[@金镶玉]冷冷逼视、CHAR:[@李玄]死死抿住唇线、"
        "CHAR:[@金镶玉]双手猛然合拢结印、CHAR:[@李玄]后背撞上木门、"
        "CHAR:[@金镶玉]双掌齐出、客栈大门、柜台\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    item = parse_derived_env_extract_items(dirty)[0]
    built = build_derived_environment_item(item)
    anchor = built["anchor_description"]
    assert anchor == "二楼雕花栏杆"
    assert "客栈大门" not in anchor
    assert "柜台" not in anchor
    assert "二楼客房木门" not in anchor
    assert "参照物=" not in anchor
    assert "CHAR:" not in anchor
    assert "PROP:" not in anchor
    assert "金镶玉" not in anchor
    assert "李玄" not in anchor
    assert "玉佩" not in anchor
    assert "挥出气刃" not in anchor
    assert format_derived_anchor_description(
        background="CHAR:[@金镶玉]冷冷逼视",
        frame_left="客栈大门",
        frame_right="柜台",
        references=["PROP:[皇家暗纹玉佩]脱落", "二楼雕花栏杆"],
    ) == ""


def test_state_cut_json_hangs_same_angle_parent():
    item = build_derived_environment_item(
        {
            "name": "0度客栈大堂_沙尘",
            "main": "客栈大堂",
            "angle": 0,
            "kind": "衍生的衍生",
            "parent": "0度客栈大堂",
            "state_delta": "地面沙尘加厚",
        }
    )
    assert item["generation_prompt_cn"] == "待生成"
    assert item["visual_dependencies"] == ["ENV:[客栈大堂_沙尘]"]
    assert item["base_name_en"] == "客栈大堂_沙尘"
    attrs = item["custom_attributes"]
    assert attrs["derived_kind"] == "first_cut"
    assert attrs["derived_from_state"] is True
    assert attrs["derived_main_environment"] == "客栈大堂_沙尘"
    assert attrs["source_main_environment"] == "客栈大堂"
    assert attrs["main_environment"] == "客栈大堂_沙尘"
    assert attrs["state_delta"] == "地面沙尘加厚"


def test_camera_raise_does_not_become_a_derived_main():
    from app.services.script_analysis_flow.derived_env_ingest import group_derived_environment_jsons

    item = build_derived_environment_item(
        {
            "name": "0度集团总裁办_抬镜",
            "main": "集团总裁办",
            "angle": 0,
            "kind": "衍生的衍生",
            "trigger": "抬镜",
            "parent": "0度集团总裁办",
            "state_delta": "镜头沿望向往前移；本拍可见主体仍在画内；桌与地面不改",
        }
    )
    assert item["name"] == "0度集团总裁办_抬镜"
    assert item["visual_dependencies"] == ["ENV:[0度集团总裁办]"]
    prompt = item["generation_prompt_cn"]
    assert "往前移" in prompt
    assert "仍在画内" in prompt
    assert "桌与地面不改" in prompt
    assert "一个洞" not in prompt
    assert "崩碎" not in prompt
    assert "状态Delta" not in prompt
    attrs = item["custom_attributes"]
    assert attrs["derived_kind"] == "camera_raise"
    assert attrs["derived_from_state"] is False
    assert attrs["derived_main_environment"] == ""
    groups = group_derived_environment_jsons(
        [
            {
                "name": "0度集团总裁办_抬镜",
                "main": "集团总裁办",
                "angle": 0,
                "kind": "衍生的衍生",
                "trigger": "抬镜",
                "parent": "0度集团总裁办",
                "state_delta": "镜头沿望向往前移；本拍可见主体仍在画内；桌与地面不改",
            }
        ]
    )
    names = [row["name"] for row in groups[0]["payload"]["environments"]]
    assert names == ["0度集团总裁办_抬镜"]


def test_group_json_by_main_environment():
    groups = collect_derived_environment_jsons(
        SAMPLE
        + "\nB4=ENV:0度马车内舱｜[DERIVED_ENV:0度马车内舱]\n"
        + "[DERIVED_ENV_EXTRACT_START]\n"
        + "[DERIVED_ENV] 名称=0度马车内舱｜所属主环境=马车内舱｜view_angle_from_main=0｜类型=第一刀｜同角切割父=无｜状态Delta=无\n"
        + "[DERIVED_ENV_EXTRACT_END]\n"
    )
    mains = {group["main_environment"]: group for group in groups}
    assert set(mains) == {"客栈大堂", "马车内舱"}
    inn = mains["客栈大堂"]
    assert inn["count"] == 4
    assert '"environments"' in inn["json"]
    assert "0度客栈大堂" in inn["json"]
    assert "180度客栈大堂" in inn["json"]
    inn_rows = {row["name"]: row for row in inn["payload"]["environments"]}
    assert inn_rows["0度客栈大堂"]["generation_prompt_cn"] == "待生成"
    assert inn_rows["0度客栈大堂_沙尘"]["generation_prompt_cn"] == "待生成"
    assert inn_rows["0度客栈大堂_沙尘"]["visual_dependencies"] == ["ENV:[客栈大堂_沙尘]"]
    derived_main = inn_rows["客栈大堂_沙尘"]
    assert derived_main["custom_attributes"]["derived_kind"] == "derived_main"
    assert derived_main["visual_dependencies"] == ["ENV:[客栈大堂]"]
    assert "被依赖主环境=客栈大堂" in derived_main["generation_prompt_cn"]
    assert "状态Delta=地面沙尘加厚" in derived_main["generation_prompt_cn"]
    assert "四格一起改" in derived_main["generation_prompt_cn"]
    assert "不要把一个洞画成整间崩塌" in derived_main["generation_prompt_cn"]
    assert mains["马车内舱"]["count"] == 1


def test_extract_derived_environment_names_from_extract_block():
    assert extract_derived_environment_names_from_scene_text(SAMPLE) == (
        "0度客栈大堂，180度客栈大堂，0度客栈大堂_沙尘"
    )


def test_extract_derived_environment_names_from_scene_header():
    scene_text = "【本场衍生环境名】0度客栈废墟外，180度客栈废墟外，客栈废墟外"
    assert extract_derived_environment_names_from_scene_text(scene_text) == (
        "0度客栈废墟外，180度客栈废墟外"
    )


def test_extract_derived_environment_names_skips_bare_main_name():
    scene_text = """
[ENV_BLOCK_START]
【主环境】客栈废墟外｜日夜内外=黄昏·外
────【衍生环境】────
- `客栈废墟外`：所属主环境=客栈废墟外
- `0度客栈废墟外`：所属主环境=客栈废墟外
[ENV_BLOCK_END]
[DERIVED_ENV:客栈废墟外]
[DERIVED_ENV:0度客栈废墟外]
"""
    assert extract_derived_environment_names_from_scene_text(scene_text) == "0度客栈废墟外"


def test_extract_derived_environment_names_from_derived_section_bullets():
    scene_text = """
[ENV_BLOCK_START]
────【主环境】────
【主环境】客栈废墟外｜日夜内外=黄昏·外
────【衍生环境】────
- `0度客栈废墟外`：所属主环境=客栈废墟外
- `180度客栈废墟外`：所属主环境=客栈废墟外
[ENV_BLOCK_END]
"""
    assert extract_derived_environment_names_from_scene_text(scene_text) == (
        "0度客栈废墟外，180度客栈废墟外"
    )


def test_main_path_retry_matches_scene_split():
    from app.services.scene_markdown_orchestration import SCENE_MARKDOWN_ORCHESTRATION_MAX_ATTEMPTS
    from app.services.script_analysis_flow_runner import SCRIPT_ANALYSIS_MAIN_PATH_RETRY_ATTEMPTS

    assert SCRIPT_ANALYSIS_MAIN_PATH_RETRY_ATTEMPTS == 3
    assert SCENE_MARKDOWN_ORCHESTRATION_MAX_ATTEMPTS == 3


def test_post_env_steps_are_framing_then_staging():
    from app.services.scene_subskill_pipeline_runner import (
        FRAMING_PROMPT,
        SCENE_SUBSKILL_POST_ENV_STEPS,
        STAGING_PROMPT,
        _build_subskill_request,
        _subskill_action_label,
    )

    assert [step for step, _ in SCENE_SUBSKILL_POST_ENV_STEPS] == [
        "world_layout",
        "derived_framing",
        "staging",
    ]
    assert SCENE_SUBSKILL_POST_ENV_STEPS[0][1].endswith("scene_planning_1_subskill_world_layout.md")
    assert SCENE_SUBSKILL_POST_ENV_STEPS[1][1] == FRAMING_PROMPT
    assert SCENE_SUBSKILL_POST_ENV_STEPS[2][1] == STAGING_PROMPT
    framing_req = _build_subskill_request(
        {"project_id": 258, "episode_id": 1, "prompt_file": STAGING_PROMPT, "action_name": "建置与入戏"},
        prompt_file=FRAMING_PROMPT,
        scene_input="scene",
        scene_id="EP01_SC01",
    )
    assert framing_req.prompt_file == FRAMING_PROMPT
    assert framing_req.action_name == f"{_subskill_action_label(FRAMING_PROMPT)} · EP01_SC01"
    assert framing_req.action_name.startswith("拍摄编排")
    assert framing_req.system_prompt is None
    assert framing_req.scene_analysis_mode == "classic"


def test_staging_gate_requires_framing_plan_and_tags():
    from fastapi import HTTPException
    from app.services.scene_subskill_pipeline_runner import (
        assert_derived_framing_ready_for_staging,
    )

    ready = assert_derived_framing_ready_for_staging(SAMPLE, "EP01_SC02")
    assert "【Beat主体定位】" in ready
    assert "[DERIVED_ENV:" in ready

    grid_map = (
        "【角色道具宫格分布图】\n"
        "CHAR:[@掌柜]｜宫格=中2列×中2行｜方式=相对｜站位=位于柜台西面｜站位变=开场｜朝向=面向大门｜朝向变=开场\n"
        "机位=中2列×南3行｜望=北｜景别=MCU｜针对=CHAR:[@掌柜]｜可见=CHAR:[@掌柜]｜覆盖=单人\n"
        "当前环境=ENV:[0度客栈大堂]\n"
        "【取景锁定】当前环境=ENV:[0度客栈大堂]｜望向=北｜景别=MCU｜"
        "构图=三分｜镜头角度=平拍｜选择证据=ENV:机位望向:北/文戏:交代柜台｜"
        "机位:Beat:对掌柜｜景别:原文:近景｜构图:文戏:柜台｜"
        "[DERIVED_ENV:0度客栈大堂]\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    grid_ready = assert_derived_framing_ready_for_staging(grid_map, "EP01_SC02")
    assert "【角色道具宫格分布图】" in grid_ready

    lean = (
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜类型=第一刀｜"
        "生成提示=按主环境四向拼图截取0度宫格\n"
        "[DERIVED_ENV] 名称=0度客栈大堂_仰天｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=特别｜特别表述=仰天:满幅夜空｜生成提示=按特别表述改俯仰\n"
        "[DERIVED_ENV] 名称=0度客栈大堂_扭曲｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=衍生的衍生｜同角切割父=0度客栈大堂｜状态Delta=梁柱弯｜"
        "生成提示=以父衍生为本只改状态Delta\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
        "[BEAT_STREAM_START]\n"
        "[BEAT_START:1]\n"
        "- Beat 1：节拍=铺垫\n掌柜拨算盘。\n"
        "【角色道具宫格分布图】\n"
        "CHAR:[@掌柜]｜宫格=中2列×中2行｜站位变=开场｜朝向变=开场\n"
        "机位=中2列×南3行｜望=北｜景别=WS｜当前环境=ENV:[0度客栈大堂]｜[DERIVED_ENV:0度客栈大堂]\n"
        "[BEAT_END:1]\n"
        "[BEAT_STREAM_END]\n"
    )
    lean_ready = assert_derived_framing_ready_for_staging(lean, "EP01_SC02")
    assert "【角色道具宫格分布图】" in lean_ready
    assert "掌柜拨算盘" in lean_ready
    assert "【取景锁定】" not in lean_ready

    kept = assert_derived_framing_ready_for_staging("文戏+仙攻完成，没有构图方案", "EP01_SC02")
    assert "没有构图方案" in kept
    kept_plan = assert_derived_framing_ready_for_staging("【Beat主体定位】B1=掌柜=可见性=V", "EP01_SC02")
    assert "【Beat主体定位】" in kept_plan

    legacy = (
        "【Beat景别构图方案】B1=景别=WS｜ENV:0度客栈大堂｜[DERIVED_ENV:0度客栈大堂]\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    legacy_ready = assert_derived_framing_ready_for_staging(legacy, "EP01_SC02")
    assert "【Beat景别构图方案】" in legacy_ready


def test_staging_gate_requires_per_beat_framing_lock():
    from fastapi import HTTPException
    from app.services.scene_subskill_pipeline_runner import (
        assert_derived_framing_ready_for_staging,
    )

    locked = (
        SAMPLE
        + "\n[BEAT_STREAM_START]\n"
        + "[BEAT_START:1]\n- Beat 1：\n"
        + "【取景锁定】当前环境=0度客栈大堂｜景别=WS｜构图=三分｜镜头角度=平拍｜关系角=干净｜主体落点=画左三分｜留白=视线前｜纵深层=前中后同时可读\n"
        + "掌柜拨算盘。\n"
        + "────【场记分析】────\n"
        + "选择证据=ENV:Beat:拨算盘｜机位:Beat:柜台后｜景别:文戏:开场画面｜构图:场级三分｜[DERIVED_ENV:0度客栈大堂]\n"
        + "────【场记分析结束】────\n"
        + "[BEAT_END:1]\n"
        + "[BEAT_START:2]\n- Beat 2：\n"
        + "【取景锁定】当前环境=180度客栈大堂｜景别=MS｜构图=中心｜镜头角度=平拍｜关系角=过肩｜主体落点=中央｜留白=无｜纵深层=浅层单焦\n"
        + "客人抬头。\n"
        + "────【场记分析】────\n"
        + "选择证据=ENV:Beat:客人抬头｜机位:Beat:对掌柜｜景别:Beat:对白｜构图:文戏:对峙｜[DERIVED_ENV:180度客栈大堂]\n"
        + "────【场记分析结束】────\n"
        + "[BEAT_END:2]\n"
        + "[BEAT_STREAM_END]\n"
    )
    ready = assert_derived_framing_ready_for_staging(locked, "EP01_SC02")
    assert "【取景锁定】当前环境=0度客栈大堂" in ready

    missing_lock = (
        SAMPLE
        + "\n[BEAT_START:1]\n- Beat 1：\n掌柜拨算盘。\n[BEAT_END:1]\n"
        + "[BEAT_START:2]\n- Beat 2：\n"
        + "【取景锁定】当前环境=180度客栈大堂｜[DERIVED_ENV:180度客栈大堂]｜景别=MS｜构图=中心\n"
        + "客人抬头。\n[BEAT_END:2]\n"
    )
    kept_lock = assert_derived_framing_ready_for_staging(missing_lock, "EP01_SC02")
    assert "掌柜拨算盘" in kept_lock

    missing_shot = (
        SAMPLE
        + "\n[BEAT_START:1]\n- Beat 1：\n"
        + "【取景锁定】当前环境=0度客栈大堂｜[DERIVED_ENV:0度客栈大堂]｜构图=三分\n"
        + "掌柜拨算盘。\n[BEAT_END:1]\n"
    )
    kept_shot = assert_derived_framing_ready_for_staging(missing_shot, "EP01_SC02")
    assert "掌柜拨算盘" in kept_shot

    missing_angle = (
        SAMPLE
        + "\n[BEAT_START:1]\n- Beat 1：\n"
        + "【取景锁定】当前环境=0度客栈大堂｜[DERIVED_ENV:0度客栈大堂]｜景别=WS｜构图=三分\n"
        + "掌柜拨算盘。\n[BEAT_END:1]\n"
    )
    kept_angle = assert_derived_framing_ready_for_staging(missing_angle, "EP01_SC02")
    assert "掌柜拨算盘" in kept_angle

    missing_evidence = (
        SAMPLE
        + "\n[BEAT_START:1]\n- Beat 1：\n"
        + "【取景锁定】当前环境=0度客栈大堂｜[DERIVED_ENV:0度客栈大堂]｜景别=WS｜构图=三分｜镜头角度=平拍\n"
        + "掌柜拨算盘。\n[BEAT_END:1]\n"
    )
    kept_evidence = assert_derived_framing_ready_for_staging(missing_evidence, "EP01_SC02")
    assert "掌柜拨算盘" in kept_evidence


def test_staging_gate_uses_rewritten_beat_lock():
    from app.services.scene_subskill_pipeline_runner import (
        assert_derived_framing_ready_for_staging,
    )

    echoed = (
        SAMPLE
        + "\n[BEAT_START:1]\n掌柜拨算盘。\n[BEAT_END:1]\n"
        + "[BEAT_STREAM_START]\n"
        + "[BEAT_START:1]\n"
        + "【取景锁定】当前环境=0度客栈大堂｜景别=WS｜构图=三分｜镜头角度=平拍｜选择证据＝ENV:文戏:开场｜[DERIVED_ENV:0度客栈大堂]\n"
        + "掌柜拨算盘。\n[BEAT_END:1]\n"
        + "[BEAT_STREAM_END]\n"
    )
    ready = assert_derived_framing_ready_for_staging(echoed, "EP01_SC01")
    assert "【取景锁定】当前环境=0度客栈大堂" in ready


def test_shot_degree_is_not_rechecked_in_code():
    from app.services.scene_subskill_pipeline_runner import (
        assert_derived_framing_ready_for_staging,
    )

    def framed(body: str) -> str:
        return (
            "[BEAT_START:1]\n"
            "【角色道具世界分布图】\n"
            f"{body}\n"
            "[BEAT_END:1]\n"
            "[DERIVED_ENV_EXTRACT_START]\n"
            "[DERIVED_ENV] 名称=0度总裁办公室｜所属主环境=总裁办公室｜view_angle_from_main=0\n"
            "[DERIVED_ENV_EXTRACT_END]\n"
        )

    drafts = [
        "CHAR:[@顾沉舟]｜罗盘朝向=南\n"
        "拍法=正面｜主拍对象=CHAR:[@顾沉舟]｜当前环境=90度总裁办公室｜景别=MCU",
        "CHAR:[@顾沉舟]\n"
        "罗盘朝向=东\n"
        "拍法=过肩｜主拍对象=CHAR:[@顾沉舟]｜当前环境=90度总裁办公室｜景别=MCU",
        "CHAR:[@顾沉舟]｜罗盘朝向=南｜座朝向=南\n"
        "拍法=侧面｜望=北｜机位侧=南｜当前环境=90度总裁办公室｜景别=MCU",
        "PROP:[重型穿梭机]｜罗盘朝向=南\n"
        "拍法=正面｜望=南｜机位侧=北｜主拍对象=PROP:[重型穿梭机]｜"
        "当前环境=180度城市摩天大厦楼宇狭缝｜景别=EWS",
    ]
    for body in drafts:
        ready = assert_derived_framing_ready_for_staging(framed(body), "EP01_SC01")
        assert "【角色道具世界分布图】" in ready


def test_front_face_screen_side_does_not_block_storyboard():
    from app.services.scene_subskill_pipeline_runner import assert_staging_output_complete

    contradicted = (
        "【建置】\n【入戏】\n"
        "[BEAT_START:1]\n"
        "CHAR:[@顾沉舟] 正面朝着镜头，面朝着画面左边。\n"
        "[BEAT_END:1]\n"
    )
    ready = assert_staging_output_complete(contradicted, "EP01_SC01")
    assert "正面朝着镜头" in ready
    assert "面朝着画面左边" in ready
    gaze_only = (
        "【建置】\n【入戏】\n"
        "[BEAT_START:1]\n"
        "CHAR:[@顾沉舟] 正面朝着镜头，眼睛看着画面左边的书架。\n"
        "[BEAT_END:1]\n"
    )
    assert "眼睛看着画面左边" in assert_staging_output_complete(gaze_only, "EP01_SC01")


def test_extract_keeps_framing_payload_after_scene_end():
    from app.services.scene_subskill_pipeline_runner import (
        _extract_single_scene_block,
        assert_derived_framing_ready_for_staging,
    )

    raw = (
        "[SCENES_BLOCK_START]\n"
        "[SCENE_START:EP01_SC01]\n"
        "【场景名称】客栈\n"
        "[SCENE_END:EP01_SC01]\n"
        "[SCENES_BLOCK_END]\n"
        f"{SAMPLE}"
        "[BEAT_STREAM_START]\n"
        "[BEAT_START:1]\n"
        "【取景锁定】当前环境=ENV:[0度客栈大堂]｜景别=WS｜构图=三分｜镜头角度=平拍｜"
        "选择证据=ENV:文戏:开场｜机位:Beat:柜台｜景别:文戏:开场｜构图:场级三分｜"
        "[DERIVED_ENV:0度客栈大堂]\n"
        "掌柜拨算盘。\n"
        "[BEAT_END:1]\n"
        "[BEAT_STREAM_END]\n"
        "[DERIVED_FRAMING_OUTPUT_END]\n"
    )
    extracted = _extract_single_scene_block(raw, "EP01_SC01", "")
    assert "[DERIVED_ENV_EXTRACT_START]" in extracted
    assert "【Beat主体定位】" in extracted
    assert "【取景锁定】" in extracted
    ready = assert_derived_framing_ready_for_staging(extracted, "EP01_SC01")
    assert "【取景锁定】" in ready


def test_extract_keeps_framing_payload_before_scenes_block_end():
    from app.services.scene_subskill_pipeline_runner import (
        _extract_single_scene_block,
        _scene_subskill_failure_reason,
        assert_derived_framing_ready_for_staging,
    )
    from fastapi import HTTPException

    raw = (
        "[SCENES_BLOCK_START]\n"
        "[SCENE_START:EP01_SC01]\n"
        "【场景名称】客栈\n"
        "[SCENE_END:EP01_SC01]\n"
        f"{SAMPLE}"
        "[BEAT_STREAM_START]\n"
        "[BEAT_START:1]\n"
        "【取景锁定】当前环境=ENV:[0度客栈大堂]｜景别=WS｜构图=三分｜镜头角度=平拍｜"
        "选择证据=ENV:文戏:开场｜[DERIVED_ENV:0度客栈大堂]\n"
        "掌柜拨算盘。\n"
        "[BEAT_END:1]\n"
        "[BEAT_STREAM_END]\n"
        "[SCENES_BLOCK_END]\n"
        "[DERIVED_FRAMING_OUTPUT_END]\n"
    )
    extracted = _extract_single_scene_block(raw, "EP01_SC01", "")
    assert "[DERIVED_ENV_EXTRACT_START]" in extracted
    assert "【取景锁定】" in extracted
    assert_derived_framing_ready_for_staging(extracted, "EP01_SC01")

    reason = _scene_subskill_failure_reason(
        HTTPException(status_code=422, detail="STAGING_BLOCKED_FRAMING_BEAT_LOCK:EP01_SC01:1,3")
    )
    assert "拍 1,3" in reason
    assert "已返回" in reason


def test_framing_gate_accepts_markdown_fence_and_scene_content_markers():
    from app.services.scene_subskill_pipeline_runner import (
        _coerce_ready_framing_block,
        _scene_subskill_failure_reason,
        _strip_subskill_completion_marker,
        _try_extract_subskill_scene_block,
        FRAMING_PROMPT,
        assert_derived_framing_ready_for_staging,
    )
    from fastapi import HTTPException

    raw = """```markdown
[SCENE_START:EP01_SC03]
【场景名称】水墨苍岭山道
[SCENE_CONTENT_START:EP01_SC03]
林昭被围。
[SCENE_CONTENT_END:EP01_SC03]
【主体定位方案】CHAR:[@林昭]=方式=绝对｜宫格=中
【宫格草稿】
B1=中:{林昭}
【Beat主体定位】
B1=ENV:0度水墨苍岭山道｜CHAR:[@林昭]=可见性=V
[DERIVED_ENV_EXTRACT_START]
[DERIVED_ENV] 名称=0度水墨苍岭山道｜所属主环境=水墨苍岭山道｜view_angle_from_main=0
[DERIVED_ENV_EXTRACT_END]
[BEAT_STREAM_START]
[BEAT_START:1]
【取景锁定】当前环境=ENV:[0度水墨苍岭山道]｜景别=WS｜构图=中心｜镜头角度=平拍｜选择证据=ENV:Beat:包抄｜[DERIVED_ENV:0度水墨苍岭山道]
林昭被围。
[BEAT_END:1]
[BEAT_STREAM_END]
[SCENE_END:EP01_SC03]
[SCENES_BLOCK_END]
[DERIVED_FRAMING_OUTPUT_END]
```
"""
    stripped = _strip_subskill_completion_marker(raw, FRAMING_PROMPT)
    extracted = _try_extract_subskill_scene_block(stripped or raw, "EP01_SC03", "")
    ready = _coerce_ready_framing_block(extracted, stripped or raw, "EP01_SC03")
    assert ready
    assert "【取景锁定】" in ready
    assert_derived_framing_ready_for_staging(ready, "EP01_SC03")

    reason = _scene_subskill_failure_reason(
        HTTPException(status_code=422, detail="STAGING_BLOCKED_FRAMING_INCOMPLETE:EP01_SC03")
    )
    assert "主体定位或衍生环境提取" in reason


def test_framing_coerce_uses_raw_candidate_when_extract_is_header_only():
    from app.services.scene_subskill_pipeline_runner import _coerce_ready_framing_block

    extracted = "[SCENE_START:EP01_SC03]\n【场景名称】山道\n[SCENE_END:EP01_SC03]"
    candidate = (
        extracted
        + "\n【主体定位方案】林昭=中\n【宫格草稿】B1=中:{林昭}\n"
        + SAMPLE
        + "[BEAT_STREAM_START]\n[BEAT_START:1]\n"
        + "【取景锁定】当前环境=ENV:[0度客栈大堂]｜景别=WS｜构图=三分｜镜头角度=平拍｜"
        + "选择证据=ENV:文戏:开场｜[DERIVED_ENV:0度客栈大堂]\n"
        + "掌柜拨算盘。\n[BEAT_END:1]\n[BEAT_STREAM_END]\n"
    )
    ready = _coerce_ready_framing_block(extracted, candidate, "EP01_SC03")
    assert "【取景锁定】" in ready
    assert "[DERIVED_ENV_EXTRACT_START]" in ready


def test_strip_beat_notes_removes_analysis_and_legacy_transition():
    from app.services.script_analysis_flow import strip_beat_transition_notes_from_script

    source = (
        "[BEAT_START:8]\n- Beat 8：节拍=铺垫\n"
        "────【建置】────\n当前环境=0度无极宗山顶广场｜景别=MS\n"
        "────【入戏】────\n大长老递令牌。\n"
        "────【场记分析】────\n"
        "选择证据=ENV:Beat:授受双方同场｜跨度=越级:交付拉开\n"
        "速查更新=楚玄|扇区=0|F≈0\n"
        "────【场记分析结束】────\n"
        "[BEAT_END:8]\n"
        "[BEAT_START:9]\n- Beat 9：\n"
        "────【建置】────\n当前环境=0度无极宗山顶广场｜景别=MCU\n"
        "────【Beat切换说明】────\n变化过程=走位=无\n"
        "────【Beat切换说明结束】────\n"
        "[BEAT_END:9]\n"
        "[BEAT_START:10]\n"
        "────【建置】────\n当前环境=0度无极宗山顶广场｜景别=CU\n"
        "[场记分析]\n本拍主体=CHAR:[@陆沉]|可见=部分可见\n"
        "[场记分析结束]\n"
        "[BEAT_END:10]\n"
    )
    cleaned = strip_beat_transition_notes_from_script(source)
    assert "【建置】" in cleaned
    assert "大长老递令牌" in cleaned
    assert "场记分析" not in cleaned
    assert "选择证据=" not in cleaned
    assert "Beat切换说明" not in cleaned
    assert "变化过程=走位=无" not in cleaned


def test_merge_derived_environment_groups_keeps_prior_mains():
    first = collect_derived_environment_jsons(SAMPLE)
    second = collect_derived_environment_jsons(
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度马车内舱｜所属主环境=马车内舱｜view_angle_from_main=0｜类型=第一刀｜同角切割父=无｜状态Delta=无\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    merged = merge_derived_environment_groups(first, second)
    mains = {group["main_environment"]: group for group in merged}
    assert set(mains) == {"客栈大堂", "马车内舱"}
    assert mains["客栈大堂"]["count"] == 4
    assert mains["马车内舱"]["count"] == 1
    overwritten = merge_derived_environment_groups(
        first,
        collect_derived_environment_jsons(
            "[DERIVED_ENV_EXTRACT_START]\n"
            "[DERIVED_ENV] 名称=180度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=180｜类型=第一刀｜触发=覆盖｜同角切割父=无｜状态Delta=无\n"
            "[DERIVED_ENV_EXTRACT_END]\n"
        ),
    )
    inn = {group["main_environment"]: group for group in overwritten}["客栈大堂"]
    assert inn["count"] == 4
    by_name = {row["name"]: row for row in inn["payload"]["environments"]}
    assert set(by_name) == {"0度客栈大堂", "180度客栈大堂", "0度客栈大堂_沙尘", "客栈大堂_沙尘"}
    assert "触发=覆盖" in by_name["180度客栈大堂"]["dependency_strategy"]["logic"]


def test_pipeline_ingests_derived_env_immediately_after_framing():
    import inspect
    from app.services.scene_subskill_pipeline_runner import _run_derived_framing_then_staging

    src = inspect.getsource(_run_derived_framing_then_staging)
    framing_idx = src.find('if step_name == "derived_framing"')
    ingest_idx = src.find("_ingest_derived_environments_after_framing")
    staging_continue = src.find("called.append(step_name)")
    assert framing_idx != -1
    assert ingest_idx > framing_idx
    assert ingest_idx < staging_continue
    loop = src.split("for step_name, prompt_file in post_steps:", 1)[1]
    plate = loop.find("_start_beat_layout_plates")
    call = loop.find("await _call_scene_subskill")
    angle = loop.find("await _angle_text_before_staging")
    staged = loop.find("staging_scene_with_visibility")
    assert 0 <= plate < angle < staged < call < loop.find("_ingest_derived_environments_after_framing")


def test_special_note_injected_into_generation_prompt():
    items = parse_derived_env_extract_items(
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜类型=第一刀｜同角切割父=无｜状态Delta=无｜生成提示=按主环境四向拼图截取0度宫格\n"
        "[DERIVED_ENV] 名称=0度客栈大堂_仰天｜所属主环境=客栈大堂｜view_angle_from_main=0｜类型=特别｜特别表述=仰天:满幅夜空与檐口剪影，地面仅近端截断｜empty_view_delta=满幅夜空，地面仅近端截断｜同角切割父=无｜状态Delta=无｜生成提示=按特别表述改俯仰\n"
        "[DERIVED_ENV] 名称=180度客栈大堂_变形｜所属主环境=客栈大堂｜view_angle_from_main=180｜类型=特别｜特别表述=变形:荷兰角地平线左低右高，立柱倾斜压迫｜同角切割父=无｜状态Delta=无\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    by_name = {item["name"]: item for item in items}
    assert by_name["0度客栈大堂_仰天"]["special_note"].startswith("仰天")
    regular = build_derived_environment_item(by_name["0度客栈大堂"])
    assert regular["generation_prompt_cn"] == "待生成"
    assert regular["custom_attributes"]["derived_kind"] == "first_cut"
    look_up = build_derived_environment_item(by_name["0度客栈大堂_仰天"])
    assert "机位=望向=正北" in look_up["generation_prompt_cn"]
    assert "禁止重写桌椅朝向" in look_up["generation_prompt_cn"]
    assert "特别表述=仰天:满幅夜空与檐口剪影，地面仅近端截断" in look_up["generation_prompt_cn"]
    assert "生成提示=按特别表述改俯仰" in look_up["generation_prompt_cn"]
    assert "空镜差值=满幅夜空，地面仅近端截断" in look_up["generation_prompt_cn"]
    assert "必须按现场编排特别形态改画" in look_up["generation_prompt_cn"]
    assert "禁止只做平视宫格原样切割" in look_up["generation_prompt_cn"]
    assert look_up["generation_prompt_cn"].startswith("所属主环境=客栈大堂。angle_key=客栈大堂|0。")
    assert "左上0度格" in look_up["generation_prompt_cn"]
    assert "只切割，不要改画" not in look_up["generation_prompt_cn"]
    assert look_up["custom_attributes"]["derived_kind"] == "special"
    assert look_up["visual_dependencies"] == ["ENV:[客栈大堂]"]
    warped = build_derived_environment_item(by_name["180度客栈大堂_变形"])
    assert "特别表述=变形:荷兰角地平线左低右高，立柱倾斜压迫" in warped["generation_prompt_cn"]
    assert "左下180度格" in warped["generation_prompt_cn"]
    assert "只切割，不要改画" not in warped["generation_prompt_cn"]
    assert "dutch angle" not in warped["negative_prompt_en"]


def test_look_up_special_keeps_first_cut_even_when_labeled_state():
    item = build_derived_environment_item(
        {
            "name": "180度豪华游艇甲板_仰天",
            "main": "豪华游艇甲板",
            "angle": 180,
            "kind": "衍生的衍生",
            "parent": "180度豪华游艇甲板",
        }
    )
    prompt = item["generation_prompt_cn"]
    assert item["name"] == "180度豪华游艇甲板_仰天"
    assert item["custom_attributes"]["derived_kind"] == "special"
    assert item["visual_dependencies"] == ["ENV:[豪华游艇甲板]"]
    assert prompt.startswith("所属主环境=豪华游艇甲板。angle_key=豪华游艇甲板|180。")
    assert "豪华游艇甲板」四向拼图参考图的左下180度格" in prompt
    assert "禁止只做平视宫格原样切割" in prompt
    assert "必须按现场编排特别形态改画" in prompt
    assert "特别表述=仰天:机位仰视" in prompt
    assert "只切割，不要改画" not in prompt
    assert "已切割的同角衍生" not in prompt


def test_coverage_suffix_merges_into_degree_main_name():
    item = build_derived_environment_item(
        {
            "name": "180度客栈大堂_桌后反打",
            "main": "客栈大堂",
            "angle": 180,
            "kind": "第一刀",
        }
    )
    assert item["name"] == "180度客栈大堂"
    assert item["visual_dependencies"] == ["ENV:[客栈大堂]"]
    assert item["generation_prompt_cn"] == "待生成"
    assert item["custom_attributes"]["grid_cell"] == "左下180度格"
    assert "已切割的同角衍生" not in item["generation_prompt_cn"]


def test_same_direction_shot_size_aliases_merge():
    from app.services.script_analysis_flow.derived_env_ingest import (
        canonicalize_derived_environment_name,
        rewrite_merged_derived_environment_names,
    )

    assert canonicalize_derived_environment_name("0度客栈大堂_近景", {"main": "客栈大堂"}) == "0度客栈大堂"
    assert canonicalize_derived_environment_name("0度客栈大堂_仰视", {"main": "客栈大堂"}) == "0度客栈大堂_仰天"
    assert canonicalize_derived_environment_name(
        "0度客栈大堂_沙尘",
        {"main": "客栈大堂", "kind": "衍生的衍生", "state_delta": "地面沙尘加厚"},
    ) == "0度客栈大堂_沙尘"
    rewritten = rewrite_merged_derived_environment_names(
        "当前环境=0度客栈大堂_近景｜[DERIVED_ENV:0度客栈大堂_桌后反打]｜ENV:0度客栈大堂_沙尘"
    )
    assert "0度客栈大堂_近景" not in rewritten
    assert "0度客栈大堂_桌后反打" not in rewritten
    assert "[DERIVED_ENV:0度客栈大堂]" in rewritten
    assert "ENV:0度客栈大堂_沙尘" in rewritten


def test_beat_evidence_titles_are_not_derived_env_names():
    from app.services.script_analysis_flow.derived_env_ingest import (
        canonicalize_derived_environment_name,
        parse_derived_env_extract_items,
        rewrite_merged_derived_environment_names,
    )

    extra = {"main": "当铺柜房"}
    assert canonicalize_derived_environment_name("Beat:金镶玉拨算盘", extra) == "0度当铺柜房"
    assert canonicalize_derived_environment_name(
        "0deg Beat:金镶玉拨算盘，再收紧些",
        extra,
    ) == "0度当铺柜房"
    assert canonicalize_derived_environment_name("Beat:金镶玉拨算盘") == ""
    assert canonicalize_derived_environment_name("0deg当铺柜房", extra) == "0度当铺柜房"

    source = (
        "【主环境】当铺柜房｜日夜内外=日/内\n"
        "当前环境=Beat:金镶玉拨算盘｜[DERIVED_ENV:0deg Beat:金镶玉拨算盘，再收紧些]\n"
        "选择证据=ENV:Beat:金镶玉拨算盘｜机位:Beat:柜台后\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=Beat:金镶玉拨算盘｜所属主环境=当铺柜房｜view_angle_from_main=0｜类型=第一刀｜同角切割父=无｜状态Delta=无\n"
        "[DERIVED_ENV] 名称=0deg Beat:金镶玉拨算盘，再收紧些｜所属主环境=当铺柜房｜view_angle_from_main=0｜类型=第一刀｜同角切割父=无｜状态Delta=无\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    rewritten = rewrite_merged_derived_environment_names(source)
    assert "当前环境=0度当铺柜房" in rewritten
    assert "[DERIVED_ENV:0度当铺柜房]" in rewritten
    assert "选择证据=ENV:Beat:金镶玉拨算盘" in rewritten
    assert "Beat:金镶玉拨算盘，再收紧些" not in rewritten
    names = {item["name"] for item in parse_derived_env_extract_items(rewritten)}
    assert names == {"0度当铺柜房"}


def test_canonicalize_unwraps_typed_env_token():
    from app.services.script_analysis_flow.derived_env_ingest import (
        canonicalize_derived_environment_name,
        extract_derived_environment_names_from_scene_text,
        rewrite_merged_derived_environment_names,
    )

    assert canonicalize_derived_environment_name("ENV:[0度客栈大堂]") == "0度客栈大堂"
    source = (
        "【主环境】客栈大堂\n"
        "【本场衍生环境名】ENV:[0度客栈大堂]，ENV:[180度客栈大堂]\n"
        "【取景锁定】当前环境=ENV:[0度客栈大堂]｜景别=WS\n"
    )
    rewritten = rewrite_merged_derived_environment_names(source)
    assert "当前环境=ENV:[0度客栈大堂]" in rewritten
    names = extract_derived_environment_names_from_scene_text(source)
    assert "0度客栈大堂" in names
    assert "180度客栈大堂" in names


def test_staging_gate_keeps_framing_llm_current_env():
    from app.services.scene_subskill_pipeline_runner import (
        assert_derived_framing_ready_for_staging,
    )

    source = (
        "【主环境】飞行器驾驶舱｜日夜内外=夜/内\n"
        "【主环境】霓虹摩天楼｜日夜内外=夜/外\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度飞行器驾驶舱｜所属主环境=飞行器驾驶舱｜view_angle_from_main=0｜类型=第一刀｜同角切割父=无｜状态Delta=无\n"
        "[DERIVED_ENV] 名称=0度霓虹摩天楼｜所属主环境=霓虹摩天楼｜view_angle_from_main=0｜类型=第一刀｜同角切割父=无｜状态Delta=无\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
        "[BEAT_STREAM_START]\n"
        "[BEAT_START:14]\n"
        "【角色道具宫格分布图】\n"
        "机位=中2列×南3行｜望=北｜景别=EWS｜针对=PROP:[飞行器残骸]\n"
        "当前环境=ENV:[0度霓虹摩天楼]｜[DERIVED_ENV:0度霓虹摩天楼]\n"
        "载具档=道具沿用宿主\n"
        "[BEAT_END:14]\n"
        "[BEAT_STREAM_END]\n"
    )
    ready = assert_derived_framing_ready_for_staging(source, "EP01_SC01")
    assert "当前环境=ENV:[0度霓虹摩天楼]" in ready
    assert "[DERIVED_ENV:0度霓虹摩天楼]" in ready
    assert "当前环境=ENV:[0度飞行器驾驶舱]" not in ready


def test_canonicalize_strips_stacked_english_aliases():
    from app.services.script_analysis_flow.derived_env_ingest import (
        canonicalize_derived_environment_name,
        extract_derived_environment_names_from_scene_text,
    )

    stacked = (
        "0度岚京高空交通层 (Lan-Jing Aerial Transit Layer) "
        "(Lan-Jing Aerial Transit Layer) (Lan-Jing Aerial Transit Layer)"
    )
    assert canonicalize_derived_environment_name(stacked) == "0度岚京高空交通层"
    assert (
        canonicalize_derived_environment_name(
            stacked,
            {"main": "岚京高空交通层 (Lan-Jing Aerial Transit Layer)"},
        )
        == "0度岚京高空交通层"
    )
    scene_text = (
        "【本场衍生环境名】"
        "ENV:[0度岚京高空交通层 (Lan-Jing Aerial Transit Layer) (Lan-Jing Aerial Transit Layer)]，"
        "ENV:[90度岚京高空交通层 (Lan-Jing Aerial Transit Layer)]，"
        "ENV:[0度岚京高空交通层 (Lan-Jing Aerial Transit Layer)]\n"
    )
    assert extract_derived_environment_names_from_scene_text(scene_text) == (
        "0度岚京高空交通层，90度岚京高空交通层"
    )


def test_collect_framing_texts_prefers_scene_framing_output():
    from app.services.script_analysis_flow.derived_env_ingest import (
        collect_framing_texts_from_results_map,
        has_derived_env_signals,
    )

    assert has_derived_env_signals(SAMPLE)
    rows = collect_framing_texts_from_results_map(
        {
            "EP01_SC01": {"framing": SAMPLE, "staging": "建置稿，不含衍生标签"},
            "EP01_SC02": {"framing": "", "staging": SAMPLE},
            "EP01_SC03": {"framing": "", "staging": "只有建置"},
        }
    )
    by_id = {row["scene_id"]: row for row in rows}
    assert by_id["EP01_SC01"]["source"] == "framing"
    assert by_id["EP01_SC02"]["source"] == "staging"
    assert "EP01_SC03" not in by_id
    scoped = collect_framing_texts_from_results_map(
        {"EP01_SC01": {"framing": SAMPLE}, "EP01_SC02": {"staging": SAMPLE}},
        scene_ids=["EP01_SC02"],
    )
    assert [row["scene_id"] for row in scoped] == ["EP01_SC02"]


def test_regen_derived_env_button_does_not_call_llm():
    from pathlib import Path

    editor = Path(__file__).resolve().parents[2] / "frontend" / "src" / "pages" / "editor" / "components" / "ScriptEditor.jsx"
    src = editor.read_text(encoding="utf-8")
    assert "handleRegenDerivedEnvironments" in src
    assert "ingestDerivedEnvironmentsFromFraming" in src
    assert "envScope: 'derived'" not in src


def test_ingest_endpoint_is_programmatic():
    from pathlib import Path

    router = Path(__file__).resolve().parents[1] / "app" / "api" / "routers" / "prompts" / "progress_flow.py"
    src = router.read_text(encoding="utf-8")
    assert "ingest-derived-environments" in src
    assert "regen_derived_environments_from_framing" in src
    assert "No LLM" in src or "no LLM" in src.lower()


def test_collapse_drops_bullet_table_when_extract_exists():
    from app.services.script_analysis_flow.derived_env_ingest import (
        collapse_duplicate_derived_environment_sections,
    )
    from app.services.scene_subskill_pipeline_runner import (
        assert_derived_framing_ready_for_staging,
    )

    text = (
        "────【衍生环境】────\n"
        "- `0度客栈大堂`：view_angle_from_main=0｜触发=Master｜活动适配=柜台后｜"
        "可见内容白名单=柜台:正面｜背景=柜台｜所属主环境=客栈大堂\n"
        "- `180度客栈大堂`：view_angle_from_main=180｜触发=反打｜所属主环境=客栈大堂\n"
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=第一刀｜活动适配=柜台后｜可见内容白名单=柜台:正面｜背景=柜台\n"
        "[DERIVED_ENV] 名称=180度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=180｜"
        "类型=第一刀｜触发=反打\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
        "【本场衍生环境名】0度客栈大堂，180度客栈大堂\n"
        "【角色道具宫格分布图】\n"
        "当前环境=ENV:[0度客栈大堂]｜[DERIVED_ENV:0度客栈大堂]\n"
    )
    collapsed = collapse_duplicate_derived_environment_sections(text)
    assert "────【衍生环境】────" in collapsed
    assert "[DERIVED_ENV_EXTRACT_START]" in collapsed
    assert "【本场衍生环境名】0度客栈大堂，180度客栈大堂" in collapsed
    assert "- `0度客栈大堂`：" not in collapsed
    assert "- `180度客栈大堂`：" not in collapsed
    assert "活动适配=柜台后" in collapsed
    assert "可见内容白名单=柜台:正面" in collapsed

    ready = assert_derived_framing_ready_for_staging(text, "EP01_SC01")
    assert "- `0度客栈大堂`：" not in ready
    assert "[DERIVED_ENV] 名称=0度客栈大堂" in ready


def test_parse_extract_keeps_activity_and_whitelist():
    text = (
        "[DERIVED_ENV_EXTRACT_START]\n"
        "[DERIVED_ENV] 名称=0度客栈大堂｜所属主环境=客栈大堂｜view_angle_from_main=0｜"
        "类型=第一刀｜活动适配=柜台后对戏｜可见内容白名单=柜台:正面｜可见边界=左=楼梯口｜"
        "对向位=180｜不可见内容=正门\n"
        "[DERIVED_ENV_EXTRACT_END]\n"
    )
    items = parse_derived_env_extract_items(text)
    assert len(items) == 1
    assert items[0]["activity"] == "柜台后对戏"
    assert items[0]["visible_whitelist"] == "柜台:正面"
    assert items[0]["visible_bound"] == "左=楼梯口"
    assert items[0]["opposite"] == "180"
    assert items[0]["invisible"] == "正门"


def test_collapse_keeps_bullets_when_extract_missing():
    from app.services.script_analysis_flow.derived_env_ingest import (
        collapse_duplicate_derived_environment_sections,
    )

    text = (
        "────【衍生环境】────\n"
        "- `0度客栈大堂`：所属主环境=客栈大堂｜活动适配=柜台后\n"
    )
    assert collapse_duplicate_derived_environment_sections(text) == text


def test_framing_input_drops_placeholder_env_block():
    from app.services.scene_subskill_pipeline_runner import strip_placeholder_env_blocks

    text = (
        "[ENV_BLOCK_START]\n"
        "【主环境】承天总裁办｜环境族=普通\n"
        "固定实体=案台\n"
        "[ENV_BLOCK_END]\n"
        "[ENV_BLOCK_START] 【主环境】──── [ENV_BLOCK_END]\n"
        "【本场时地】季节=夏\n"
    )
    cleaned = strip_placeholder_env_blocks(text)
    assert "【主环境】承天总裁办" in cleaned
    assert "【主环境】────" not in cleaned
    assert "【本场时地】季节=夏" in cleaned


def test_framing_input_drops_unused_scene_headers():
    from app.services.scene_subskill_pipeline_runner import strip_framing_unused_headers

    text = (
        "[SCENE_ENV_IDENT_START:EP00_SC02]\n"
        "[ENV] 名称=承天总裁办｜时地=季节=夏｜风格=模式=近未来科技\n"
        "[SCENE_ENV_IDENT_END:EP00_SC02]\n"
        "【本场时地】季节=夏｜时段=中午\n"
        "【本场风格】模式=近未来科技\n"
        "【场景衔接】上场=火海｜切法转入=艺术覆写\n"
        "【闪回分档】无｜依据=无｜新增主环境=无\n"
        "【场号配对】通过｜START=END逐字\n"
        "【多线编排】所属线=A｜交叉=N/A\n"
        "[SCENE_CAST_START:EP00_SC02]\n"
        "【本场角色】在场=CHAR:[@陆承安]\n"
        "【本场道具身份】PROP:[战术磁吸手提箱]=手持\n"
        "[SCENE_CAST_END:EP00_SC02]\n"
        "【本场服化道】 CHAR:[@陆承安]｜入场=深灰战术风衣\n"
        "【本场姿势】 CHAR:[@陆承安]｜开场=坐\n"
        "【本场主体确认】 CHAR:[@陆承安]｜归类=角色\n"
        "【场景综合】目的=推进剧情\n"
        "【卖点综合】卖点=精彩对白｜承接=对白断句@中点@B12\n"
        "【情绪峰谷综合】形态=压抑蓄力｜峰值放大=白昼强光@B11\n"
        "【叙事综合】功能=揭示\n"
        "【声画综合】乐器=大提琴｜起=CHAR:[@顾清辞]@B1\n"
        "【道具身份】抄=PROP:[战术磁吸手提箱]=手持｜规划=无载具｜落地=手持@B11\n"
        "【Beat增改确认】最终Beat数=16\n"
        "【卖点综合】落地=道具特写@B1,B11｜表情特写@B12\n"
        "【声画综合】落地=配乐起@B1｜落@B16\n"
        "【艺术衔拍】处数=2｜手法=光色浸染\n"
        "[BEAT_STREAM_START]\n"
        "[BEAT_START:1]\n"
        "顾清辞身着素白学者大褂。【配乐】（低弦）<探针轻响>\n"
        "[BEAT_END:1]\n"
    )
    cleaned = strip_framing_unused_headers(text)
    assert "【本场姿势】" in cleaned
    assert "开场=坐" in cleaned
    assert "【本场主体确认】" in cleaned
    assert "【本场角色】" in cleaned
    assert "【本场道具身份】" in cleaned
    assert "【卖点综合】卖点=精彩对白" in cleaned
    assert "【卖点综合】落地=道具特写@B1,B11" in cleaned
    assert "【情绪峰谷综合】" in cleaned
    assert "规划=无载具" in cleaned
    assert "时地=季节=夏" in cleaned
    assert "素白学者大褂" in cleaned
    assert "【配乐】" in cleaned
    for heading in (
        "【本场时地】",
        "【本场风格】",
        "【场景衔接】",
        "【闪回分档】",
        "【场号配对】",
        "【多线编排】",
        "【本场服化道】",
        "深灰战术风衣",
        "【场景综合】",
        "【叙事综合】",
        "【声画综合】",
        "大提琴",
        "【Beat增改确认】",
        "【艺术衔拍】",
    ):
        assert heading not in cleaned, heading
