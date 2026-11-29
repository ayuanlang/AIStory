# -*- coding: utf-8 -*-
from app.services.script_analysis_flow.environment_consistency import (
    ConsistencyApplyError,
    apply_consistency_writes,
    audit_front_double,
    seal_cell_edit_instruction,
    drop_vague_facing_sentences,
    specify_facing_edits,
    audit_piece_count_reconciliation,
    audit_street_end_phrases,
    audit_wall_corner_span,
    append_consistency_note,
    blank_image_match_retry_note,
    build_consistency_messages,
    classify_checked_prompt,
    image_match_lacks_evidence,
    parse_consistency_payload,
    reject_unevidenced_image_match,
    plan_consistency_writes,
    remote_vision_image_link,
    consistency_white_model_owner,
    resolve_consistency_white_model,
)


MAIN_PROMPT = """【六面一次】
占地=2.4×0.9米。竖边=东西走向。
【四向拼图】
[0度格-左上·北]
台在画面前方。长边从画面左铺到画面右。
[90度格-右上·东]
台在画面侧面。长边从靠近镜头铺到远离镜头。
[180度格-左下·南]
台在画面后方。长边从画面左铺到画面右。
[270度格-右下·西]
台在另一侧。长边从靠近镜头铺到远离镜头。
"""

REVISED_MAIN = MAIN_PROMPT.replace("台在画面前方。", "台贴在画面前方。")

CROP_PROMPT = (
    "所属主环境=厨房。angle_key=厨房|90。"
    "请严格要求按对应主环境「厨房」四向拼图参考图，截取并放大其中对应的明确宫格位置（右上90度格），"
    "只切割，不要改画。"
)


class Dummy:
    def __init__(self, **kwargs):
        self.id = kwargs.get("id", 1)
        self.type = kwargs.get("type", "environment")
        self.name = kwargs.get("name", "厨房")
        self.name_en = kwargs.get("name_en", "")
        self.generation_prompt_cn = kwargs.get("prompt", "")
        self.description = kwargs.get("description", "")
        self.custom_attributes = dict(kwargs.get("attrs") or {})
        self.project_id = 1
        self.episode_id = 1


def test_parse_fenced_consistency_json():
    payload = parse_consistency_payload(
        '```json\n{"consistent": false, "summary": "长边反了", "revised_prompt": "全文", "revised_main_prompt": null}\n```'
    )
    assert payload["consistent"] is False
    assert payload["summary"] == "长边反了"
    assert payload["revised_prompt"] == "全文"
    assert payload["revised_main_prompt"] is None
    assert payload["image_edit_instruction"] is None


def test_consistent_result_does_not_write():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": True, "summary": "一致", "revised_prompt": "不要写", "revised_main_prompt": "也不要写"},
    )
    assert plan["consistent"] is True
    assert plan["writes"] == []
    assert plan["kind"] == "main"


def test_main_revision_keeps_quad_contract():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "前方位置不对", "revised_prompt": REVISED_MAIN},
    )
    fields = {(item["entity_id"], item["field"]) for item in plan["writes"]}
    assert (7, "generation_prompt_cn") in fields
    assert (7, "last_submitted_image_prompt") in fields
    assert plan["updated_targets"] == ["四向拼图"]
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert written.startswith("【六面一次】")
    assert "竖边=东西走向。" in written
    assert "台贴在画面前方。" in written
    assert plan["consistent"] is False


def test_main_revision_keeps_opening_when_model_rewrites_it():
    entity = Dummy(id=7, prompt=MAIN_PROMPT, description="主环境描述保持不动")
    rewritten = MAIN_PROMPT.replace("竖边=东西走向。", "竖边=南北走向。").replace(
        "台在画面前方。", "台贴在画面前方。"
    )
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "开篇不该被改", "revised_prompt": rewritten},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "竖边=东西走向。" in written
    assert "竖边=南北走向。" not in written
    assert "台贴在画面前方。" in written
    apply_consistency_writes(
        {7: entity},
        [item for item in plan["writes"] if item["field"] == "generation_prompt_cn"],
    )
    assert entity.description == "主环境描述保持不动"
    assert entity.generation_prompt_cn == written


def test_main_revision_restores_dropped_grid():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    broken = REVISED_MAIN.replace("[270度格-右下·西]\n台在另一侧。长边从靠近镜头铺到远离镜头。\n", "")
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "缺格", "revised_prompt": broken},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "台贴在画面前方。" in written
    assert "[270度格-右下·西]" in written
    assert "台在另一侧。" in written
    assert "竖边=东西走向。" in written


def test_broken_grid_rewrite_keeps_image_edit_instruction():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    instruction = "改0度格的台。现在不在画面前方。改成贴在画面前方。只改这一格里点名的这一处。"
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {
            "consistent": False,
            "summary": "0度格图片里的台不在画面前方。",
            "revised_prompt": "【六面一次】\n占地=2.4×0.9米。竖边=东西走向。\n没有格子。",
            "image_edit_instruction": instruction,
        },
    )
    assert plan["writes"] == []
    assert plan["consistent"] is False
    assert plan["image_edit_instruction"].startswith("改左上格的台")
    picture_only = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {
            "consistent": False,
            "summary": "图片里的台不在画面前方。",
            "revised_prompt": None,
            "image_edit_instruction": instruction,
        },
    )
    assert picture_only["writes"] == []
    assert picture_only["image_edit_instruction"].startswith("改左上格的台")


def test_main_revision_rejects_rewrite_without_grids():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    try:
        plan_consistency_writes(
            entity,
            entity,
            MAIN_PROMPT,
            {
                "consistent": False,
                "summary": "缺格",
                "revised_prompt": "【六面一次】\n占地=2.4×0.9米。竖边=东西走向。\n没有格子。",
            },
        )
    except ConsistencyApplyError as exc:
        assert "宫格" in str(exc)
    else:
        raise AssertionError("rewrite without grids should be rejected")


def test_main_revision_accepts_partial_cells_and_title_variants():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    partial = (
        "【0度格-左上·北】\n"
        "台贴在画面前方。长边从画面左铺到画面右。\n"
        "［90度格·右上·东］\n"
        "台在画面侧面。长边从靠近镜头铺到远离镜头。\n"
    )
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "只改了两格", "revised_prompt": partial},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert written.startswith("【六面一次】")
    assert "【四向拼图】" in written
    assert "[0度格-左上" in written
    assert "[90度格-右上" in written
    assert "[180度格-左下·南]" in written
    assert "[270度格-右下·西]" in written
    assert "台贴在画面前方。" in written
    assert "竖边=东西走向。" in written


def test_opening_without_six_face_heading_can_still_update_grids():
    prompt = MAIN_PROMPT.replace("【六面一次】", "【定位】", 1)
    entity = Dummy(id=7, prompt=prompt)
    revised = prompt.replace("台在画面前方。", "台贴在画面前方。")
    plan = plan_consistency_writes(
        entity,
        entity,
        prompt,
        {"consistent": False, "summary": "前方位置不对", "revised_prompt": revised},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert written.startswith("【定位】")
    assert "台贴在画面前方。" in written
    assert "[270度格-右下" in written


def test_angled_and_special_derivatives_are_checked_as_one_cell():
    angled = Dummy(
        id=21,
        name="0度泓林土菜馆正门",
        prompt="门庭正面。长边横在画面里。",
        attrs={},
    )
    special = Dummy(
        id=22,
        name="0度龙门风月客栈大堂_仰天",
        prompt="禁止只做平视宫格原样切割。特别表述=仰天。",
        attrs={"derived_kind": "special", "view_angle_from_main": 0},
    )
    state = Dummy(
        id=23,
        name="90度厨房_夜雨",
        prompt="以已切割的同角衍生「90度厨房」参考图为本镜头最终画面。不要重切宫格。",
        attrs={"derived_kind": "state"},
    )
    assert classify_checked_prompt(angled, angled.generation_prompt_cn) == "cell"
    assert classify_checked_prompt(special, special.generation_prompt_cn) == "cell"
    assert classify_checked_prompt(state, state.generation_prompt_cn) == "derived"


def test_cell_check_rewrites_one_grid_and_fills_derived_prompt():
    derived = Dummy(
        id=9,
        name="90度厨房",
        prompt="",
        attrs={"derived_kind": "first_cut", "main_environment": "厨房", "view_angle_from_main": 90},
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    assert classify_checked_prompt(derived, "") == "cell"
    plan = plan_consistency_writes(
        derived,
        main,
        "",
        {
            "consistent": False,
            "summary": "望东格和开篇不一致，参考图长边也反了",
            "revised_cell": "[90度格-右上·东]\n台贴在画面侧面。长边从靠近镜头铺到远离镜头。",
            "revised_prompt": "台贴在画面侧面。长边从靠近镜头铺到远离镜头。",
            "image_edit_instruction": "改这一张图里的台。现在长边横在画面里。改成只见短头，长边从靠近镜头伸向远离镜头。",
        },
    )
    main_write = next(item["value"] for item in plan["writes"] if item["entity_id"] == 3)
    assert "台贴在画面侧面" in main_write
    assert "台在画面前方" in main_write
    assert "[270度格-右下·西]" in main_write
    derived_write = next(
        item["value"] for item in plan["writes"]
        if item["entity_id"] == 9 and item["field"] == "generation_prompt_cn"
    )
    assert derived_write == "台贴在画面侧面。长边从靠近镜头铺到远离镜头。"
    assert "不要重画整张四宫" not in plan["image_edit_instruction"]
    assert plan["updated_targets"] == ["宫格", "衍生环境提示词"]
    assert plan["consistent"] is False


def test_consistency_prompt_checks_count_facing_and_position():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    messages = build_consistency_messages(
        image_url="http://example.test/grid.png",
        entity=entity,
        main_entity=entity,
        checked_prompt=MAIN_PROMPT,
        kind="main",
    )
    system = messages[0]["content"]
    assert "个数" in system
    assert "件数核销" in system
    assert "划出名" in system
    assert "脚后划出" in system
    assert "街端" in system
    assert "禁止一头近" in system
    assert "城墙衔接" in system
    assert "贴在正面墙前" in system
    assert "正面两倍" in system
    assert "朝向" in system
    assert "位置" in system
    assert "开篇有误：" in system
    assert "没改的格子可以不写" in system
    assert "左上是0度格望北" in system
    assert "左上格、左下格、右上格、右下格" in system
    assert "image_edit_instruction" in system
    assert "按已经给出的文字继续核对" in system
    assert "不要因为图打不开就写 status=无法核对" in system
    assert "改图指令" in system
    assert "只改这一格里点名的这一处" in system
    assert "不要重画整张四宫" in system
    assert "用户补充" in system
    user = messages[1]["content"][0]["text"]
    assert "主体个数、件数核销、朝向、位置、光源、光线" in user
    assert "光源与光线" in system
    assert "光源不可见" in system
    assert "从天空漫射下来" in system
    assert "影子投向" in system
    assert "没改的格子可以不写" in user
    assert "按左上格、左下格、右上格、右下格描述要改的宫格" in user
    assert "四壁都核对" in user
    assert "不用检查" not in user
    assert "不用检查" not in system
    assert "用户补充，这次要特别处理" not in user
    noted = build_consistency_messages(
        image_url="http://example.test/grid.png",
        entity=entity,
        main_entity=entity,
        checked_prompt=MAIN_PROMPT,
        kind="main",
        note="90度格城墙接到城门楼",
    )
    noted_user = noted[1]["content"][0]["text"]
    assert "用户补充，这次要特别处理" in noted_user
    assert "90度格城墙接到城门楼" in noted_user
    assert messages[1]["content"][1]["image_url"]["url"] == "http://example.test/grid.png"


def test_derived_consistency_message_includes_opening_and_cell():
    opening = (
        "【六面一次】\n上=天花。\n"
        "【北壁】\n别名=窗。\n"
        "【东壁】\n别名=门。\n"
        "【南壁】\n别名=柜。\n"
        "【西壁】\n别名=镜。\n"
        "【中区】\n桌。\n"
    )
    main = Dummy(
        id=3,
        name="厨房",
        prompt=MAIN_PROMPT,
        description=opening,
        attrs={"main_environment_opening": opening},
    )
    derived = Dummy(
        id=9,
        name="90度厨房",
        prompt="",
        attrs={"derived_kind": "first_cut", "view_angle_from_main": 90},
    )
    messages = build_consistency_messages(
        image_url="http://example.test/crop.png",
        entity=derived,
        main_entity=main,
        checked_prompt="",
        kind="cell",
    )
    user = messages[1]["content"][0]["text"]
    assert "本次一致性检查，西壁在镜头后面，不可见，不用检查。" in user
    assert "开篇：" in user
    assert "别名=门。" in user
    assert "别名=窗。" in user
    assert "别名=柜。" in user
    assert "桌。" in user
    assert "上=天花。" in user
    assert "别名=镜。" not in user
    assert "主环境完整提示词" not in user
    assert "对应宫格=90度格：" in user
    assert "台在画面侧面。" in user
    assert "两件核对" in messages[0]["content"]
    assert "光源和光线" in messages[0]["content"]
    assert "从天空漫射下来" in messages[0]["content"]
    assert "用痕迹=战备靴痕与推车轮迹" in messages[0]["content"]
    assert "中=中置指挥台" in messages[0]["content"]


def test_cell_check_keeps_center_and_names_the_hidden_wall():
    opening = (
        "【六面一次】\n"
        "- 下=混凝土地。用痕迹=战备靴痕与推车轮迹。\n"
        "- 上=外露重型通风管道与电缆桥架顶棚｜号=#2｜高度=9.6米。\n"
        "- 中=中置指挥台1｜舞台范围=中置指挥台向南延伸至下沉通道门框五步内｜"
        "舞台大小=纵深=动线全长。[@中置指挥台]号=#3｜形制=长方/条案｜长边平行=X线｜朝向=朝上｜占地=2.8×1.4米。\n"
        "- 北壁=闸门。南壁=下沉通道门。西壁=配电柜。\n"
        "【北壁】\n- 别名=闸门。北壁=位置=整面居北。\n"
        "【东壁】\n- 别名=管线。东壁=位置=整面居东。\n"
        "【南壁】\n- 别名=下沉通道门。南壁=位置=整面居南。\n"
        "【西壁】\n- 别名=配电柜。西壁=位置=整面居西。\n"
    )
    main = Dummy(
        id=3,
        name="指挥室",
        prompt=MAIN_PROMPT,
        description=opening,
        attrs={"main_environment_opening": opening},
    )
    derived = Dummy(
        id=9,
        name="0度指挥室",
        prompt="",
        attrs={"derived_kind": "first_cut", "view_angle_from_main": 0},
    )
    messages = build_consistency_messages(
        image_url="http://example.test/crop.png",
        entity=derived,
        main_entity=main,
        checked_prompt="",
        kind="cell",
    )
    user = messages[1]["content"][0]["text"]
    assert "本次一致性检查，南壁在镜头后面，不可见，不用检查。" in user
    assert "用痕迹=战备靴痕与推车轮迹" in user
    assert "上=外露重型通风管道与电缆桥架顶棚" in user
    assert "[@中置指挥台]号=#3" in user
    assert "别名=闸门。" in user
    assert "别名=配电柜。" in user
    assert "别名=下沉通道门。" not in user
    assert "南壁=位置=整面居南" not in user
    assert "南壁=下沉通道门" not in user
    assert "北壁=闸门" in user
    assert "西壁=配电柜" in user


def test_derived_main_angle_injects_source_walls_cell_and_delta():
    opening = (
        "【六面一次】\n上=天花。\n"
        "【北壁】\n别名=窗。\n"
        "【东壁】\n别名=门。\n"
        "【南壁】\n别名=柜。\n"
        "【西壁】\n别名=镜。\n"
        "【中区】\n桌。\n"
    )
    source = Dummy(
        id=3,
        name="天穹顶层办公室",
        prompt=MAIN_PROMPT,
        description=opening,
        attrs={"main_environment_opening": opening},
    )
    derived_main = Dummy(
        id=8,
        name="天穹顶层办公室_破损",
        prompt=(
            "衍生主环境=天穹顶层办公室_破损。状态Delta=幕墙破口。\n"
            "【四向拼图】\n"
            "[90度格-右上·东]\n正面：破口幕墙。\n"
        ),
        attrs={"derived_kind": "derived_main", "state_delta": "幕墙破口"},
    )
    angle = Dummy(
        id=9,
        name="90度天穹顶层办公室_破损",
        prompt="",
        attrs={"derived_kind": "first_cut", "view_angle_from_main": 90, "derived_from_state": True},
    )
    messages = build_consistency_messages(
        image_url="http://example.test/crop.png",
        entity=angle,
        main_entity=derived_main,
        checked_prompt="",
        kind="cell",
        depended_entity=source,
    )
    user = messages[1]["content"][0]["text"]
    assert "被依赖主环境开篇：" in user
    assert "本次一致性检查，西壁在镜头后面，不可见，不用检查。" in user
    assert "别名=门。" in user
    assert "别名=镜。" not in user
    assert "对应宫格=90度格：" in user
    assert "正面：破口幕墙。" in user
    assert "台在画面侧面。" not in user
    assert "衍生Delta：" in user
    assert "幕墙破口" in user
    assert "被依赖主环境提示词" not in user
    assert "主环境完整提示词" not in user
    assert "revised_cell 必须为 null" in messages[0]["content"]


def test_piece_count_ledger_blocks_a_consistent_verdict():
    quad = """【四向拼图】
[0度格-左上·北]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
[90度格-右上·东]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
[180度格-左下·南]
中部：件数=0。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=0开篇=2划出=2改入=0｜上点名=0开篇=0划出=0。
[270度格-右下·西]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
"""
    issues = audit_piece_count_reconciliation(quad)
    assert any("划出名" in item for item in issues)
    assert any("180度格中部少了" in item for item in issues)
    entity = Dummy(id=7, prompt=quad)
    plan = plan_consistency_writes(
        entity,
        entity,
        quad,
        {"consistent": True, "summary": "看起来一致", "revised_prompt": None},
    )
    assert plan["consistent"] is False
    assert plan["writes"] == []
    assert plan["summary"].startswith("件数核销未通过")
    assert any("四格中部件数不一致" in item for item in issues)


def _passing_piece_count_quad() -> str:
    cell = (
        "中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。\n"
        "件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜"
        "右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。\n"
    )
    return (
        "【四向拼图】\n"
        "[0度格-左上·北]\n" + cell
        + "[90度格-右上·东]\n" + cell
        + "[180度格-左下·南]\n" + cell
        + "[270度格-右下·西]\n" + cell
    )


def test_piece_count_uses_the_returned_grid_not_the_stored_failure():
    failing = """【四向拼图】
[0度格-左上·北]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
[90度格-右上·东]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
[180度格-左下·南]
中部：件数=0。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=0开篇=2划出=2改入=0｜上点名=0开篇=0划出=0。
[270度格-右下·西]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
"""
    passing = _passing_piece_count_quad()
    assert audit_piece_count_reconciliation(passing) == []
    entity = Dummy(id=7, prompt=failing)
    plan = plan_consistency_writes(
        entity,
        entity,
        failing,
        {
            "consistent": False,
            "summary": "核销通过",
            "revised_prompt": passing,
            "revised_main_prompt": failing,
        },
    )
    assert not plan["summary"].startswith("件数核销未通过")
    assert plan["summary"] == "核销通过"
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "中部：件数=0" not in written
    assert written.count("中部点名=2开篇=2划出=0改入=0") == 4


def test_partial_returned_cell_is_merged_before_piece_count_audit():
    failing = """【四向拼图】
[0度格-左上·北]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
[90度格-右上·东]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
[180度格-左下·南]
中部：件数=0。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=0开篇=2划出=2改入=0｜上点名=0开篇=0划出=0。
[270度格-右下·西]
中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。
件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。
"""
    fixed_cell = (
        "[180度格-左下·南]\n"
        "中部：件数=2。[@公案]（M-001）。[@主椅]（M-002）。\n"
        "件数核销：正面点名=0开篇=0划出=0｜左侧面点名=0开篇=0划出=0｜"
        "右侧面点名=0开篇=0划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=0开篇=0划出=0。\n"
    )
    entity = Dummy(id=7, prompt=failing)
    plan = plan_consistency_writes(
        entity,
        entity,
        failing,
        {"consistent": False, "summary": "180度格已补上", "revised_prompt": fixed_cell},
    )
    assert not plan["summary"].startswith("件数核销未通过")
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "中部：件数=0" not in written
    assert "[0度格-左上" in written
    assert "[270度格-右下" in written


def test_center_count_accepts_foot_depth_strike_when_named():
    quad = """【四向拼图】
[0度格-左上·北]
中部：件数=1。[@地毯]（F-001）。[@书桌]（M-001）在镜头脚后方，镜后整包不入画。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=1开篇=2划出=1改入=0划出名=[@书桌]（M-001）｜上点名=0开篇=0划出=0划出名=无。
[90度格-右上·东]
中部：件数=2。[@地毯]（F-001）。[@书桌]（M-001）。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=2开篇=2划出=0改入=0划出名=无｜上点名=0开篇=0划出=0划出名=无。
[180度格-左下·南]
中部：件数=2。[@地毯]（F-001）。[@书桌]（M-001）。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=2开篇=2划出=0改入=0划出名=无｜上点名=0开篇=0划出=0划出名=无。
[270度格-右下·西]
中部：件数=2。[@地毯]（F-001）。[@书桌]（M-001）。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=2开篇=2划出=0改入=0划出名=无｜上点名=0开篇=0划出=0划出名=无。
"""
    issues = audit_piece_count_reconciliation(quad)
    assert not any("0度格中部少了M-001" in item for item in issues)
    assert not any("四格中部件数不一致" in item for item in issues)


def test_origin_alignment_is_not_another_subject():
    quad = """【四向拼图】
[0度格-左上·北]
正面：件数=1。[@北墙]（N-001）。沿本格X线落在画面左右中线上，与[@地毯]（F-001）左右对齐。
左侧面：件数=1。[@西墙]（W-001）。沿本格Y线落在纵深中线上，与[@地毯]（F-001）同一纵深。
右侧面：件数=1。[@东墙]（E-001）。在[@地毯]（F-001）的画面右，离开它大约一臂。
中部：件数=2。[@地毯]（F-001）。[@长案]（M-001）。
上：件数=1。[@天花]（C-001）。沿本格X线落在画面左右中线上，与[@地毯]（F-001）左右对齐。
件数核销：正面点名=1开篇=1划出=0｜左侧面点名=1开篇=1划出=0｜右侧面点名=1开篇=1划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=1开篇=1划出=0。
[90度格-右上·东]
正面：件数=1。[@东墙]（E-001）。与[@地毯]（F-001）左右对齐。
左侧面：件数=1。[@北墙]（N-001）。与[@地毯]（F-001）同一纵深。
右侧面：件数=1。[@南墙]（S-001）。在[@长案]（M-001）的面上，离这张长案画面左那一端大约两成。
中部：件数=2。[@地毯]（F-001）。[@长案]（M-001）。
上：件数=1。[@天花]（C-001）。与[@地毯]（F-001）同一纵深。
件数核销：正面点名=1开篇=1划出=0｜左侧面点名=1开篇=1划出=0｜右侧面点名=1开篇=1划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=1开篇=1划出=0。
[180度格-左下·南]
正面：件数=1。[@南墙]（S-001）。与[@地毯]（F-001）左右对齐。
左侧面：件数=1。[@东墙]（E-001）。与[@地毯]（F-001）同一纵深。
右侧面：件数=1。[@西墙]（W-001）。与[@地毯]（F-001）左右对齐。
中部：件数=2。[@地毯]（F-001）。[@长案]（M-001）。
上：件数=1。[@天花]（C-001）。与[@地毯]（F-001）左右对齐。
件数核销：正面点名=1开篇=1划出=0｜左侧面点名=1开篇=1划出=0｜右侧面点名=1开篇=1划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=1开篇=1划出=0。
[270度格-右下·西]
正面：件数=1。[@西墙]（W-001）。与[@地毯]（F-001）左右对齐。
左侧面：件数=1。[@南墙]（S-001）。与[@地毯]（F-001）同一纵深。
右侧面：件数=1。[@北墙]（N-001）。与[@地毯]（F-001）左右对齐。
中部：件数=2。[@地毯]（F-001）。[@长案]（M-001）。
上：件数=1。[@天花]（C-001）。与[@地毯]（F-001）同一纵深。
件数核销：正面点名=1开篇=1划出=0｜左侧面点名=1开篇=1划出=0｜右侧面点名=1开篇=1划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=1开篇=1划出=0。
"""
    issues = audit_piece_count_reconciliation(quad)
    assert not any("正文点名" in item for item in issues)
    entity = Dummy(id=14, prompt=quad)
    plan = plan_consistency_writes(
        entity,
        entity,
        quad,
        {
            "consistent": True,
            "summary": "四向正文与开篇一致。图片中左下格的高背椅多了一把。",
            "revised_prompt": None,
            "revised_main_prompt": None,
            "image_edit_instruction": "改左下格的高背椅。现在多出一把椅子。改成只留一把。",
        },
    )
    assert plan["consistent"] is True
    assert not plan["summary"].startswith("件数核销未通过")
    assert "高背椅" in plan["summary"]
    assert plan["image_edit_instruction"]
    assert "正文未通过" not in plan["summary"]


def test_cross_face_joint_is_not_another_subject():
    quad = """【四向拼图】
[0度格-左上·北]
正面：件数=2。远处那一整面是[@铅墙]（N-001）。[@铅门]（N-002）门洞开在[@铅墙]（N-001）上。顶接到[@穹顶]（C-001）。
左侧面：件数=2。[@钢壁]（E-001）。[@闸门]（E-002）开在[@钢壁]（E-001）上。顶接到[@穹顶]（C-001）。
右侧面：件数=2。[@护墙]（W-001）。[@配电柜]（W-002）贴在[@护墙]（W-001）的墙皮上。顶接到[@穹顶]（C-001）。
中部：件数=2。[@地坪]（F-001）。[@中枢台]（M-001）。
上：件数=1。[@穹顶]（C-001）。梁接到[@铅墙]（N-001）。
件数核销：正面点名=2开篇=2划出=0｜左侧面点名=2开篇=2划出=0｜右侧面点名=2开篇=2划出=0｜中部点名=2开篇=2划出=0改入=0｜上点名=1开篇=1划出=0。
"""
    issues = audit_piece_count_reconciliation(quad)
    assert not any("正文点名" in item or "正文是" in item for item in issues)


def test_extra_subject_on_a_face_is_still_reported_once():
    quad = """【四向拼图】
[0度格-左上·北]
正面：件数=2。远处那一整面是[@铅墙]（N-001）。[@铅门]（N-002）。[@警报灯]（C-002）。顶接到[@穹顶]（C-001）。
上：件数=1。[@穹顶]（C-001）。
中部：件数=1。[@地坪]（F-001）。
件数核销：正面点名=2开篇=2划出=0｜左侧面点名=0开篇=0划出=0｜右侧面点名=0开篇=0划出=0｜中部点名=1开篇=1划出=0改入=0｜上点名=1开篇=1划出=0。
"""
    issues = audit_piece_count_reconciliation(quad)
    assert issues.count("0度格正面件数=2，正文点名3件。") == 1
    assert not any("0度格正面点名=" in item for item in issues)
    assert not any("上件数" in item for item in issues)


def test_center_moved_in_requires_a_wall_strike():
    quad = """【四向拼图】
[0度格-左上·北]
中部：件数=2。[@地毯]（F-001）。[@机组]（M-001）。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=2开篇=1划出=0改入=1划出名=无｜上点名=0开篇=0划出=0划出名=无。
[90度格-右上·东]
中部：件数=2。[@地毯]（F-001）。[@机组]（M-001）。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=2开篇=2划出=0改入=0划出名=无｜上点名=0开篇=0划出=0划出名=无。
[180度格-左下·南]
中部：件数=2。[@地毯]（F-001）。[@机组]（M-001）。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=2开篇=2划出=0改入=0划出名=无｜上点名=0开篇=0划出=0划出名=无。
[270度格-右下·西]
中部：件数=2。[@地毯]（F-001）。[@机组]（M-001）。
件数核销：正面点名=0开篇=0划出=0划出名=无｜左侧面点名=0开篇=0划出=0划出名=无｜右侧面点名=0开篇=0划出=0划出名=无｜中部点名=2开篇=2划出=0改入=0划出名=无｜上点名=0开篇=0划出=0划出名=无。
"""
    issues = audit_piece_count_reconciliation(quad)
    assert any("0度格中部改入=1，壁上没有划出" in item for item in issues)


def test_street_end_rejects_near_depth_and_short_head():
    quad = """【四向拼图】
[0度格-左上·北]
正面：[@北侧商肆]（N-002）。中心在画布原点的画面右15.0米。从画面左铺到画面右。
左侧面：[@出入石坊]（W-001）。从靠近镜头伸向远离镜头，一头近、一头远。
中部：[@青石地面]（F-001）。从画面左铺到画面右。
[90度格-右上·东]
正面：远处没有实墙。[@酒肆露台]（E-001）。
中部：本格沿长侧看[@青石地面]（F-001），近端是短头。
左侧面：[@北侧商肆]（N-002）。从靠近镜头伸向远离镜头，一头近、一头远。
[180度格-左下·南]
中部：[@青石地面]（F-001）。从画面左铺到画面右。
[270度格-右下·西]
正面：[@出入石坊]（W-001）。中心在画布原点的左右对齐。左端和右端离镜头一样远。
中部：本格沿长侧看[@青石地面]（F-001）。
"""
    issues = audit_street_end_phrases(quad)
    assert any("0度格左侧面把街端W-001写成一头近" in item for item in issues)
    assert any("0度格正面N-002盖住长街" in item for item in issues)
    assert any("90度格写了短头" in item for item in issues)
    assert any("90度格写了没有实墙" in item for item in issues)
    entity = Dummy(id=11, prompt=quad)
    plan = plan_consistency_writes(
        entity,
        entity,
        quad,
        {"consistent": True, "summary": "一致", "revised_prompt": quad, "revised_main_prompt": None},
    )
    assert plan["consistent"] is False
    assert plan["writes"] == []
    assert plan["summary"].startswith("长街两端未通过")


def test_invisible_side_stops_a_full_width_wall():
    quad = """[90度格-右上·东]
正面：[@夯土高耸城墙]（E-001）。从画面左铺到画面右。[@送行木牌坊]（E-002）。贴在正面墙前。
左侧面：[@重檐城门楼]（N-001）。一头近、一头远。
右侧面：不可见。
"""
    issues = audit_wall_corner_span(quad)
    assert any("贴在墙前" in item for item in issues)
    assert any("右侧面不可见" in item for item in issues)
    room = """[0度格-左上·北]
正面：[@北墙]（N-001）。从画面左铺到画面右。
左侧面：[@西墙]（W-001）。一头近、一头远。
右侧面：[@东墙]（E-001）。一头近、一头远。
"""
    assert audit_wall_corner_span(room) == []
    entity = Dummy(id=12, prompt=quad)
    plan = plan_consistency_writes(
        entity,
        entity,
        quad,
        {"consistent": True, "summary": "一致", "revised_prompt": quad, "revised_main_prompt": None},
    )
    assert plan["consistent"] is False
    assert plan["writes"] == []
    assert plan["summary"].startswith("城墙衔接未通过")
    street = """[0度格-左上·北]
正面：[@北侧商肆]（N-002）。远离镜头15米。从画面左铺到画面右。
左侧面：不可见。
右侧面：不可见。
[90度格-右上·东]
中部：本格沿长侧看[@青石地面]（F-001）。
正面：[@出入石坊]（W-001）。
"""
    assert audit_wall_corner_span(street) == []


def test_front_double_drops_equal_far_ends():
    quad = """[0度格-左上·北]
正面：[@北侧商肆]（N-002）。中心在画布原点的左右对齐、远离镜头15米。从画面左铺到画面右。
左侧面：[@出入石坊]（W-001）。中心在画布原点的画面左50米、纵深对齐0米。
右侧面：[@酒肆露台]（E-001）。中心在画布原点的画面右50米、纵深对齐0米。
"""
    issues = audit_front_double(quad)
    assert any("左侧面W-001" in item for item in issues)
    assert any("右侧面E-001" in item for item in issues)
    near = quad.replace("画面左50米", "画面左8米").replace("画面右50米", "画面右8米")
    assert audit_front_double(near) == []
    edge = quad.replace("画面左50米", "画面左30米").replace("画面右50米", "画面右30米")
    assert audit_front_double(edge) == []
    entity = Dummy(id=13, prompt=quad)
    plan = plan_consistency_writes(
        entity,
        entity,
        quad,
        {"consistent": True, "summary": "一致", "revised_prompt": quad, "revised_main_prompt": None},
    )
    assert plan["consistent"] is False
    assert plan["writes"] == []
    assert plan["summary"].startswith("正面两倍未通过")
    assert plan["image_edit_instruction"] is None
    blocked = plan_consistency_writes(
        entity,
        entity,
        quad,
        {
            "consistent": True,
            "summary": "四向正文与开篇一致。图片中270度格的驾驶座朝向错误，180度格的客舱座椅朝向错误。",
            "revised_prompt": None,
            "image_edit_instruction": "改270度格的驾驶座。现在只见坐垫朝向镜头。改成椅面朝画面右。",
        },
    )
    assert blocked["image_edit_instruction"].startswith("改右下格的驾驶座")
    assert "只改这一格里点名的这一处" in blocked["image_edit_instruction"]
    assert "四向正文与开篇一致" not in blocked["summary"]
    assert "这次不改图" not in blocked["summary"]
    assert "图片仍按指令修改" in blocked["summary"]
    assert "180度格的客舱座椅" in blocked["summary"]
    assert "左侧面W-001" in blocked["summary"]
    reported = plan_consistency_writes(
        entity,
        entity,
        quad,
        {
            "consistent": True,
            "summary": "四向正文与开篇一致。右上格图片中高背总裁转椅位置与朝向有误。",
            "revised_prompt": None,
            "revised_main_prompt": None,
            "image_edit_instruction": (
                "改右上格的高背总裁转椅。现在位于黑曜石大案右侧且椅面朝画面左。"
                "改成位于黑曜石大案左侧且椅面朝画面右。"
            ),
        },
    )
    assert reported["image_edit_instruction"].startswith("改右上格的高背总裁转椅")
    assert "椅面朝画面右" in reported["image_edit_instruction"]
    assert "这次不改图" not in reported["summary"]


def test_image_edit_instruction_survives_when_prompts_stay():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    instruction = "把左上0度格的台改到画面前方，其余格子保持不动。"
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {
            "consistent": True,
            "summary": "0度格图片里的台不在画面前方。",
            "revised_prompt": None,
            "revised_main_prompt": None,
            "image_edit_instruction": instruction,
        },
    )
    assert plan["consistent"] is True
    assert plan["writes"] == []
    assert plan["image_edit_instruction"].startswith("把左上格的台改到画面前方")
    assert "只改这一格里点名的这一处" in plan["image_edit_instruction"]
    assert "不要重画整张四宫" in plan["image_edit_instruction"]
    sealed = seal_cell_edit_instruction("改90度格的沙发，只见靠背。再改180度格的正面墙。")
    assert "改90度格的沙发" in sealed
    assert "再改180度格的正面墙" in sealed
    assert "不要改180度格" not in sealed
    assert "只改90度格、180度格里点名的这几处" in sealed
    assert seal_cell_edit_instruction("  ") is None


def test_quad_edit_describes_cells_left_column_then_right():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    instruction = (
        "改270度格的椅。现在只见坐垫朝向镜头。改成椅面朝向远离镜头。"
        "再改90度格的台。现在长边横在画面里。改成只见短头。"
        "改0度格的门。现在开在侧面。改成开在正面。"
        "再改180度格的墙。现在是另一面墙。改成这一格该有的那面墙。"
    )
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {
            "consistent": True,
            "summary": "四格图片和开篇不一致。",
            "revised_prompt": None,
            "image_edit_instruction": instruction,
        },
    )
    text = plan["image_edit_instruction"]
    assert text.find("改左上格的门") < text.find("改左下格的墙")
    assert text.find("改左下格的墙") < text.find("改右上格的台")
    assert text.find("改右上格的台") < text.find("改右下格的椅")
    assert text.find("现在开在侧面") < text.find("改左下格的墙")
    assert text.find("现在是另一面墙") < text.find("改右上格的台")
    assert text.find("现在长边横在画面里") < text.find("改右下格的椅")
    assert "只改左上格、左下格、右上格、右下格里点名的这几处" in text
    assert "不要重画整张四宫" in text
    assert "角标" not in text


def test_quad_edit_drops_corner_labels_the_source_never_had():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    instruction = (
        "改右上格的深青拉丝转椅，只保留桌身画面左外侧的一把转椅，删除多余的一把转椅；"
        "改右上格的光线，改为从远离镜头射向靠近镜头。"
        "改右下格的光源与光线，改为光源不可见。不要补画角标。"
        "不要补画东、南、西、北角标。"
    )
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {
            "consistent": True,
            "summary": "右上格多一把转椅，右上光线和右下光源不对。",
            "revised_prompt": None,
            "image_edit_instruction": instruction,
        },
    )
    text = plan["image_edit_instruction"]
    assert "角标" not in text
    assert "深青拉丝转椅" in text
    assert "从远离镜头射向靠近镜头" in text
    assert "光源不可见" in text
    assert text.find("改右上格的深青拉丝转椅") < text.find("改右下格的光源与光线")
    assert "只改右上格、右下格里点名的这几处" in text
    assert "不要重画整张四宫" in text
    messages = build_consistency_messages(
        image_url="http://example.test/grid.png",
        entity=entity,
        main_entity=entity,
        checked_prompt=MAIN_PROMPT,
        kind="main",
    )
    assert "角标" not in messages[0]["content"]
    assert "另附白模图" not in messages[0]["content"]


def test_consistency_check_owns_the_main_environment_white_model():
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    cell = Dummy(
        id=9,
        name="90度厨房",
        prompt="",
        attrs={"derived_kind": "first_cut", "view_angle_from_main": 90, "main_environment": "厨房"},
    )
    assert consistency_white_model_owner(main, main, None, "main") is main
    assert consistency_white_model_owner(cell, main, None, "cell") is main
    derived = Dummy(
        id=4,
        name="厨房_破损",
        prompt="",
        attrs={"derived_kind": "derived_main"},
    )
    assert consistency_white_model_owner(derived, derived, main, "derived_main") is main
    derived_with_opening = Dummy(id=5, name="厨房_破损", prompt=MAIN_PROMPT, attrs={"derived_kind": "derived_main"})
    assert consistency_white_model_owner(derived_with_opening, derived_with_opening, main, "derived_main") is derived_with_opening


def test_white_model_is_a_facing_reference_for_the_quad():
    entity = Dummy(
        id=7,
        prompt=MAIN_PROMPT,
        attrs={"layout_image_url": "https://cdn.example/clay.png"},
    )
    found = resolve_consistency_white_model(entity, entity, kind="main", checked_image_url="https://cdn.example/grid.png")
    assert found == {"url": "https://cdn.example/clay.png", "scope": "quad", "position": ""}
    messages = build_consistency_messages(
        image_url="https://cdn.example/grid.png",
        entity=entity,
        main_entity=entity,
        checked_prompt=MAIN_PROMPT,
        kind="main",
        white_model_url=found["url"],
        white_model_scope=found["scope"],
        white_model_position=found["position"],
    )
    system = messages[0]["content"]
    assert "另附白模图" in system
    assert "主体朝向" in system
    assert "哪一格、哪一具、这一格改成什么样" in system
    assert "不写「都跟对应格」" in system
    assert "只写「改某一格的某一具。」就结束，不能停在主体名" in system
    assert "白模四宫" in system
    assert "左上望北" in system
    assert "不按白模改开篇" in system
    assert system.index("另附白模图") < system.index("只返回 JSON")
    user = messages[1]["content"]
    assert user[1]["image_url"]["url"] == "https://cdn.example/grid.png"
    assert user[2]["image_url"]["url"] == "https://cdn.example/clay.png"
    assert "第二张图是白模" in user[0]["text"]
    assert "已生成图是这次的主核对对象" in system
    assert "均与开篇及白模完全符合" in system
    assert system.index("另附白模图") < system.index("已生成图是这次的主核对对象")
    same = resolve_consistency_white_model(
        entity,
        entity,
        kind="main",
        checked_image_url="https://cdn.example/clay.png",
    )
    assert same["url"] == ""


def test_blank_picture_match_is_not_evidence():
    blank = {
        "status": "完全匹配",
        "consistent": True,
        "summary": "四向正文与开篇物理世界一致，图片中各宫格的主体个数、朝向、位置、光源及光线均与开篇及白模完全符合。",
        "revised_prompt": None,
        "revised_main_prompt": None,
        "image_edit_instruction": None,
    }
    assert image_match_lacks_evidence(blank) is True
    stopped = reject_unevidenced_image_match(blank)
    assert stopped["status"] == "无法核对"
    assert stopped["consistent"] is False
    seen = dict(blank)
    seen["summary"] = "左上靠近镜头的是宽的一面。右上靠近镜头的是窄的一面。和开篇、白模同一格都对上。"
    assert image_match_lacks_evidence(seen) is False
    unread = {
        "status": "完全匹配",
        "consistent": True,
        "summary": "两张参考图均未能正常打开。开篇和这一格正文对上了，这次只核对了文字。",
    }
    assert image_match_lacks_evidence(unread) is False
    messages = [
        {"role": "system", "content": "只返回 JSON"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "开篇在这里。"},
                {"type": "image_url", "image_url": {"url": "https://cdn.example/grid.png"}},
                {"type": "image_url", "image_url": {"url": "https://cdn.example/clay.png"}},
            ],
        },
    ]
    retried = append_consistency_note(messages, blank_image_match_retry_note())
    assert "不许再这么写" in retried[1]["content"][0]["text"]
    assert retried[1]["content"][1]["image_url"]["url"].endswith("grid.png")
    assert retried[1]["content"][2]["image_url"]["url"].endswith("clay.png")
    assert messages[1]["content"][0]["text"] == "开篇在这里。"


def test_white_model_check_puts_the_facing_lock_in_the_user_message():
    script = """
mass("南墙墙皮", "wall", east=0, north=-3.6, along_east=6.5, along_north=0.2, height=2.9, bottom=0)
mass("办公沙发", "furniture", east=0, north=0, along_east=1.8, along_north=0.8, height=0.75, bottom=0, face="上")
"""
    entity = Dummy(
        id=7,
        prompt=MAIN_PROMPT,
        attrs={"layout_image_url": "https://cdn.example/clay.png", "layout_script": script},
    )
    messages = build_consistency_messages(
        image_url="https://cdn.example/grid.png",
        entity=entity,
        main_entity=entity,
        checked_prompt=MAIN_PROMPT,
        kind="main",
        white_model_url="https://cdn.example/clay.png",
        white_model_scope="quad",
    )
    user = messages[1]["content"][0]["text"]
    assert "【朝向锁】" in user
    assert "[@办公沙发]" in user
    assert "左上与左下用宽的一面" in user
    assert "对不上不得写完全匹配" in user


def test_white_model_for_a_cell_names_that_quadrant():
    main = Dummy(
        id=3,
        name="厨房",
        prompt=MAIN_PROMPT,
        attrs={"layout_image_url": "https://cdn.example/clay.png"},
    )
    cell = Dummy(
        id=9,
        name="90度厨房",
        prompt="",
        attrs={"derived_kind": "first_cut", "view_angle_from_main": 90, "main_environment": "厨房"},
    )
    found = resolve_consistency_white_model(
        cell,
        main,
        kind="cell",
        checked_image_url="https://cdn.example/crop.png",
    )
    assert found["url"] == "https://cdn.example/clay.png"
    assert found["scope"] == "sheet"
    assert found["position"] == "右上"
    messages = build_consistency_messages(
        image_url="https://cdn.example/crop.png",
        entity=cell,
        main_entity=main,
        checked_prompt="",
        kind="cell",
        white_model_url=found["url"],
        white_model_scope=found["scope"],
        white_model_position=found["position"],
    )
    system = messages[0]["content"]
    assert "白模四宫" in system
    assert "原图是已经裁出的右上格" in system
    assert "不要因为原图没有另外三格就判少件" in system
    assert "只改这一张已经裁出的原图" in system
    assert "哪一格、哪一具、这一格改成什么样" in system
    assert "不写「都跟对应格」" in system
    assert messages[1]["content"][2]["image_url"]["url"] == "https://cdn.example/clay.png"


def test_facing_how_names_the_narrow_face_and_the_door_side():
    from app.services.script_analysis_flow.environment_quad_facing import facing_how

    script = """
mass("南墙墙皮", "wall", east=0, north=-3.6, along_east=6.5, along_north=0.2, height=2.9, bottom=0)
mass("办公沙发", "furniture", east=0, north=0, along_east=1.8, along_north=0.8, height=0.75, bottom=0, face="上")
mass("金属滑移门", "door", east=0, north=-3.5, along_east=1.6, along_north=0.08, height=2.4, bottom=0, state="全关")
"""
    sofa = facing_how(script, "右上", "办公沙发")
    assert sofa.startswith("靠近镜头的是窄的一面。")
    assert "长边从靠近镜头伸向远离镜头，短边朝画面左右。" in sofa
    assert "朝上，不写成朝着镜头。" in sofa
    door = facing_how(script, "右下", "金属滑移门")
    assert door == "全关。这一格这具在画面左，只见向里的厚。"


def test_vague_white_model_edit_is_rewritten_per_cell_and_subject():
    script = """
mass("南墙墙皮", "wall", east=0, north=-3.6, along_east=6.5, along_north=0.2, height=2.9, bottom=0)
mass("办公沙发", "furniture", east=0, north=0, along_east=1.8, along_north=0.8, height=0.75, bottom=0, face="上")
mass("金属滑移门", "door", east=0, north=-3.5, along_east=1.6, along_north=0.08, height=2.4, bottom=0, state="全关")
"""
    vague = (
        "第一张是要改的原图。第二张是同一处的白模四宫。左上望北，右上望东，左下望南，右下望西。"
        "主体朝向按白模对应格里每一具的朝向修改第一张对应格。"
        "长短边等朝向与白模不一致的，与白模保持一致。"
        "长边朝哪、短边朝哪、宽面朝哪、窄面朝哪，都跟对应格。"
        "白模的白底、黑线和没有明暗的表面不画进成图。颜色、材质、纹样、光线仍按原图。"
        "改右上格的办公沙发。改右下格的金属滑移门。"
    )
    cleaned = drop_vague_facing_sentences(vague)
    assert "每一具" not in cleaned
    assert "都跟对应格" not in cleaned
    assert cleaned.startswith("改右上格的办公沙发。")
    filled = specify_facing_edits(cleaned, script)
    assert "改右上格的办公沙发。靠近镜头的是窄的一面。" in filled
    assert "长边从靠近镜头伸向远离镜头，短边朝画面左右。" in filled
    assert "改右下格的金属滑移门。全关。这一格这具在画面左，只见向里的厚。" in filled
    entity = Dummy(id=7, prompt=MAIN_PROMPT, attrs={"layout_script": script})
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "右上格沙发和右下格门的朝向不对", "image_edit_instruction": vague},
    )
    text = plan["image_edit_instruction"]
    assert text.startswith("改右上格的办公沙发。靠近镜头的是窄的一面。")
    assert "改右下格的金属滑移门。全关。" in text
    assert "只改右上格、右下格里点名的这几处" in text
    assert "每一具" not in text
    assert "都跟对应格" not in text


def test_consistency_check_passes_public_image_link():
    signed = "https://cdn.example.com/env/grid.png?token=abc"
    assert remote_vision_image_link(signed) == signed
    assert remote_vision_image_link("http://127.0.0.1:8000/uploads/grid.png") == ""
    assert remote_vision_image_link("/uploads/grid.png") == ""
    assert remote_vision_image_link("data:image/png;base64,aaaa") == ""


def test_unmarked_opening_rewrite_is_discarded():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    rewritten = MAIN_PROMPT.replace("竖边=东西走向。", "竖边=南北走向。").replace(
        "台在画面前方。", "台贴在画面前方。"
    )
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "图片里的台转向了", "revised_prompt": rewritten},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "竖边=东西走向。" in written
    assert "竖边=南北走向。" not in written
    assert "台贴在画面前方。" in written


def test_marked_opening_error_keeps_opening_fix():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    rewritten = MAIN_PROMPT.replace("竖边=东西走向。", "竖边=南北走向。")
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "开篇有误：竖边和两端相反", "revised_prompt": rewritten},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "竖边=南北走向。" in written
    assert "竖边=东西走向。" not in written
    assert "[270度格-右下" in written


def test_marked_opening_error_restores_dropped_grid():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    rewritten = MAIN_PROMPT.replace("竖边=东西走向。", "竖边=南北走向。").replace(
        "[270度格-右下·西]\n台在另一侧。长边从靠近镜头铺到远离镜头。\n", ""
    )
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "开篇有误：竖边和两端相反", "revised_prompt": rewritten},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "竖边=南北走向。" in written
    assert "[270度格-右下·西]" in written
    assert "台在另一侧。" in written


def test_opening_error_without_an_opening_keeps_the_stored_one():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    rewritten = (
        "改了前方。\n"
        "[0度格-左上·北]\n"
        "台贴在画面前方。长边从画面左铺到画面右。\n"
    )
    plan = plan_consistency_writes(
        entity,
        entity,
        MAIN_PROMPT,
        {"consistent": False, "summary": "开篇有误：竖边和两端相反", "revised_prompt": rewritten},
    )
    written = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "竖边=东西走向。" in written
    assert "台贴在画面前方。" in written
    assert "[180度格-左下·南]" in written


def test_opening_fix_still_rejects_dropped_span_key():
    entity = Dummy(id=7, prompt=MAIN_PROMPT)
    rewritten = MAIN_PROMPT.replace("竖边=东西走向。\n", "")
    try:
        plan_consistency_writes(
            entity,
            entity,
            MAIN_PROMPT,
            {"consistent": False, "summary": "开篇有误：竖边和两端相反", "revised_prompt": rewritten},
        )
    except ConsistencyApplyError as exc:
        assert "竖边" in str(exc)
    else:
        raise AssertionError("dropped 竖边 should be rejected")


def test_cell_check_does_not_rewrite_the_opening():
    derived = Dummy(
        id=9,
        name="90度厨房",
        prompt="",
        attrs={"derived_kind": "first_cut", "main_environment": "厨房", "view_angle_from_main": 90},
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    rewritten = MAIN_PROMPT.replace("竖边=东西走向。", "竖边=南北走向。")
    plan = plan_consistency_writes(
        derived,
        main,
        "",
        {
            "consistent": True,
            "summary": "开篇有误：竖边和两端相反",
            "revised_prompt": None,
            "revised_main_prompt": rewritten,
        },
    )
    assert not any(item["entity_id"] == 3 for item in plan["writes"])
    filled = next(item["value"] for item in plan["writes"] if item["entity_id"] == 9 and item["field"] == "generation_prompt_cn")
    assert "台在画面侧面" in filled
    assert "竖边=南北走向" not in filled
    pending = Dummy(
        id=9,
        name="90度厨房",
        prompt="待生成",
        attrs={"derived_kind": "first_cut", "main_environment": "厨房", "view_angle_from_main": 90},
    )
    pending_plan = plan_consistency_writes(
        pending,
        main,
        "待生成",
        {"consistent": True, "summary": "这一格和参考图都与开篇可见壁一致。", "revised_prompt": None},
    )
    pending_filled = next(item["value"] for item in pending_plan["writes"] if item["field"] == "generation_prompt_cn")
    assert pending_filled != "待生成"
    assert "台在画面侧面" in pending_filled


def test_regen_updates_derived_prompt_only():
    derived = Dummy(
        id=9,
        name="90度厨房",
        prompt=CROP_PROMPT,
        attrs={
            "derived_kind": "first_cut",
            "main_environment": "厨房",
            "grid_regen_prompt": "按90度格修正这张16:9。长边从靠近镜头铺到远离镜头。",
            "last_submitted_image_prompt_kind": "regen",
        },
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    checked = derived.custom_attributes["grid_regen_prompt"]
    revised = "按90度格修正这张16:9。长边从画面左铺到画面右。"
    plan = plan_consistency_writes(
        derived,
        main,
        checked,
        {
            "consistent": False,
            "summary": "长边轴反了",
            "revised_prompt": revised,
            "revised_main_prompt": REVISED_MAIN,
        },
    )
    by_field = {(item["entity_id"], item["field"]): item["value"] for item in plan["writes"]}
    assert by_field[(9, "grid_regen_prompt")] == revised
    assert by_field[(9, "last_submitted_image_prompt")] == revised
    assert (3, "generation_prompt_cn") not in by_field
    assert plan["updated_targets"] == ["重生修正提示词"]
    assert main.generation_prompt_cn == MAIN_PROMPT
    assert derived.generation_prompt_cn == CROP_PROMPT


def test_regen_ignores_opening_fix_even_when_marked():
    derived = Dummy(
        id=9,
        name="90度厨房",
        prompt=CROP_PROMPT,
        attrs={
            "derived_kind": "first_cut",
            "main_environment": "厨房",
            "grid_regen_prompt": "按90度格修正这张16:9。长边从靠近镜头铺到远离镜头。",
            "last_submitted_image_prompt_kind": "regen",
        },
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    revised = "按90度格修正这张16:9。长边从画面左铺到画面右。"
    plan = plan_consistency_writes(
        derived,
        main,
        derived.custom_attributes["grid_regen_prompt"],
        {
            "consistent": False,
            "summary": "开篇有误：竖边和两端相反",
            "revised_prompt": revised,
            "revised_main_prompt": MAIN_PROMPT.replace("竖边=东西走向。", "竖边=南北走向。"),
        },
    )
    assert all(item["entity_id"] == 9 for item in plan["writes"])
    assert main.generation_prompt_cn == MAIN_PROMPT


def test_derived_main_consistency_injects_source_prompt_and_delta():
    source = Dummy(id=3, name="天穹顶层办公室", prompt=MAIN_PROMPT)
    derived_main = Dummy(
        id=8,
        name="天穹顶层办公室_破损",
        prompt="衍生主环境=天穹顶层办公室_破损。被依赖主环境=天穹顶层办公室。状态Delta=幕墙破口。",
        attrs={
            "derived_kind": "derived_main",
            "source_main_environment": "天穹顶层办公室",
            "main_environment": "天穹顶层办公室",
            "state_delta": "幕墙破口",
        },
    )
    assert classify_checked_prompt(derived_main, derived_main.generation_prompt_cn) == "derived_main"
    messages = build_consistency_messages(
        image_url="https://cdn.example/derived-main.jpg",
        entity=derived_main,
        main_entity=source,
        checked_prompt=derived_main.generation_prompt_cn,
        kind="derived_main",
    )
    user_text = messages[1]["content"][0]["text"]
    assert "被依赖主环境提示词" in user_text
    assert "台在画面前方" in user_text
    assert "四壁都核对" in messages[0]["content"]
    assert "不用检查" not in messages[0]["content"]
    assert "不用检查" not in user_text
    assert "衍生Delta" in user_text
    assert "幕墙破口" in user_text
    assert "一起改" in messages[0]["content"]
    assert "光源与光线" in messages[0]["content"]
    assert "从天空漫射下来" in messages[0]["content"]
    assert "左上格、左下格、右上格、右下格" in messages[0]["content"]
    plan = plan_consistency_writes(
        derived_main,
        source,
        derived_main.generation_prompt_cn,
        {
            "consistent": False,
            "summary": "只有一格破了",
            "revised_prompt": None,
            "image_edit_instruction": "幕墙破口在四格里都要看见。",
        },
    )
    assert plan["kind"] == "derived_main"
    assert plan["writes"] == []
    assert "一起改" in plan["image_edit_instruction"]
    assert "不要只改一格" in plan["image_edit_instruction"]
    assert source.generation_prompt_cn == MAIN_PROMPT
    ordered = plan_consistency_writes(
        derived_main,
        source,
        derived_main.generation_prompt_cn,
        {
            "consistent": False,
            "summary": "两格都要补破口",
            "revised_prompt": None,
            "image_edit_instruction": "改右下格的幕墙裂开。改左上格的幕墙裂开。",
        },
    )
    edited = ordered["image_edit_instruction"]
    assert edited.find("改左上格的幕墙") < edited.find("改右下格的幕墙")
    assert "一起改" in edited
    assert "不要只改一格" in edited


def test_unreadable_reference_stops_before_prompt_or_image_edit():
    derived = Dummy(
        id=9,
        name="180度指挥室",
        prompt="",
        attrs={"derived_kind": "first_cut", "main_environment": "厨房", "view_angle_from_main": 180},
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    payload = {
        "consistent": False,
        "summary": "两张参考图均未能正常打开，无法完成对宫格正文及白模朝向与参考图的实际核对。",
        "revised_cell": None,
        "revised_prompt": None,
        "revised_main_prompt": None,
        "image_edit_instruction": "改这一张图里的台。",
    }
    plan = plan_consistency_writes(derived, main, "", payload)
    assert plan["halt"] is True
    assert plan["status"] == "无法核对"
    assert plan["consistent"] is False
    assert plan["writes"] == []
    assert plan["image_edit_instruction"] is None

    declared = plan_consistency_writes(
        derived,
        main,
        "",
        {
            "status": "需要修改",
            "consistent": False,
            "summary": "参考图下载失败。文字里这一格和开篇不一致。",
            "revised_prompt": "台在画面后方。长边从画面左铺到画面右。",
            "image_edit_instruction": "改这一张图里的台。",
        },
    )
    assert declared.get("halt") is not True
    assert declared.get("status") != "无法核对"
    assert declared["image_edit_instruction"] is None
    written = next(item["value"] for item in declared["writes"] if item["field"] == "generation_prompt_cn")
    assert "台在画面后方" in written


def test_incomplete_verdict_without_changes_stops():
    derived = Dummy(
        id=9,
        name="180度指挥室",
        prompt="",
        attrs={"derived_kind": "first_cut", "main_environment": "厨房", "view_angle_from_main": 180},
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    plan = plan_consistency_writes(
        derived,
        main,
        "",
        {"consistent": False, "summary": "还没法下结论。", "revised_cell": None, "image_edit_instruction": None},
    )
    assert plan["status"] == "无法核对"
    assert plan["halt"] is True
    assert plan["writes"] == []


def test_unreadable_image_with_text_match_does_not_fail():
    derived = Dummy(
        id=9,
        name="90度厨房",
        prompt="",
        attrs={"derived_kind": "first_cut", "main_environment": "厨房", "view_angle_from_main": 90},
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    plan = plan_consistency_writes(
        derived,
        main,
        "",
        {
            "status": "完全匹配",
            "consistent": True,
            "summary": "两张参考图均未能正常打开。开篇和这一格正文对上了，这次只核对了文字。",
            "image_edit_instruction": None,
        },
    )
    assert plan.get("halt") is not True
    assert plan["image_edit_instruction"] is None
    filled = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "台在画面侧面" in filled


def test_explicit_match_still_fills_an_empty_cell_prompt():
    derived = Dummy(
        id=9,
        name="90度厨房",
        prompt="",
        attrs={"derived_kind": "first_cut", "main_environment": "厨房", "view_angle_from_main": 90},
    )
    main = Dummy(id=3, name="厨房", prompt=MAIN_PROMPT)
    plan = plan_consistency_writes(
        derived,
        main,
        "",
        {"status": "完全匹配", "consistent": True, "summary": "这一格和参考图都对上了。"},
    )
    assert plan.get("halt") is not True
    filled = next(item["value"] for item in plan["writes"] if item["field"] == "generation_prompt_cn")
    assert "台在画面侧面" in filled
    assert plan["image_edit_instruction"] is None
