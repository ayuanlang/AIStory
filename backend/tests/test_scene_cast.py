# -*- coding: utf-8 -*-
from app.services.script_analysis_flow.character_asset_brief import parse_char_extract_records
from app.services.script_analysis_flow.scene_cast import (
    _env_nameplate_time_label,
    build_scene_entity_token_brief,
    extract_scene_cast_block,
    extract_scene_cast_blocks,
    scene_cast_token_names,
)


def _script() -> str:
    return """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
【场景名称】客栈对峙
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]，CHAR:[@林岳]｜待入画=无｜群演=CHAR:[@围观百姓]
【本场道具】在场=PROP:[银打火机]｜待入画=无
[SCENE_CAST_END:EP01_SC01]
body
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01|EP01_SC02
身份=江湖侠客
标签=江湖侠客
标签_en=Jianghu Knight
标签字体=魏碑
标签字色=鎏金
对白声线=江湖黑话夹杂霸气直球
[CHAR] 名称=林岳｜名称_en=Lin Yue｜番位=男主｜适用场=EP01_SC01
身份=客栈掌柜
标签=客栈掌柜
标签_en=Innkeeper
标签字体=魏碑
标签字色=朱红
[CHAR] 名称=林岳_礼服版｜名称_en=Lin Yue Formal｜番位=男主｜适用场=EP01_SC02
基名=林岳
标签=客栈掌柜
[CHAR] 名称=围观百姓｜名称_en=Onlookers｜番位=群演簇｜适用场=EP01_SC01
标签=无
标签_en=无
标签字体=无
标签字色=无
[CHAR_EXTRACT_END]
[PROP_EXTRACT_START]
[PROP] 名称=银打火机｜名称_en=Silver Lighter
[PROP_EXTRACT_END]
[SCENES_BLOCK_END]
"""


def test_extract_scene_cast_block():
    script = _script()
    block = extract_scene_cast_block(script, "EP01_SC01")
    assert "[SCENE_CAST_START:EP01_SC01]" in block
    assert "CHAR:[@沈青]" in block
    assert "PROP:[银打火机]" in block
    assert extract_scene_cast_blocks(script)["EP01_SC01"] == block


def test_scene_cast_token_names():
    names = scene_cast_token_names(extract_scene_cast_block(_script(), "EP01_SC01"))
    assert names["characters"] == ["沈青", "林岳", "围观百姓"]
    assert names["props"] == ["银打火机"]


def test_build_scene_entity_token_brief():
    brief = build_scene_entity_token_brief(_script(), "EP01_SC01")
    assert "[本场角色道具白名单开始]" in brief
    assert "[本场角色道具白名单结束]" in brief
    assert "CHAR: 沈青，林岳" in brief
    assert "PROP: 银打火机" in brief
    assert "CHAR:[@沈青]" in brief
    assert "不写 `ENV:`" in brief
    assert "【本场对白声线】" in brief
    assert "CHAR:[@沈青]｜对白声线=江湖黑话夹杂霸气直球" in brief
    assert "声线、标签和名牌行只供本技能抄写" in brief
    assert "【本场角色标签】" in brief
    assert "CHAR:[@沈青]｜标签=江湖侠客｜标签_en=Jianghu Knight｜标签字体=魏碑｜标签字色=鎏金｜裸名=沈青｜裸名_en=Shen Qing｜字幕=待落" in brief
    assert "CHAR:[@林岳]｜标签=客栈掌柜｜标签_en=Innkeeper｜标签字体=魏碑｜标签字色=朱红｜裸名=林岳｜裸名_en=Lin Yue｜字幕=待落" in brief
    assert "CHAR:[@围观百姓]｜标签=无｜标签_en=无｜标签字体=无｜标签字色=无｜裸名=围观百姓｜裸名_en=Onlookers｜字幕=无" in brief
    assert "【名牌标签】" in brief
    assert "种类=角色｜对象=CHAR:[@沈青]｜主标=沈青｜副标=江湖侠客｜" in brief
    assert "出字=烧制｜上屏=待落｜进视频=否" in brief
    assert "中文项目用 裸名+标签" not in brief
    assert "名牌出字=模型直出" not in brief
    assert "【名牌前后标签】" not in brief


def test_build_scene_entity_token_brief_empty():
    assert build_scene_entity_token_brief("", "EP01_SC01") == ""


def test_parse_char_extract_records_keeps_voice_profile():
    records = parse_char_extract_records(_script())
    assert [item["name"] for item in records] == ["沈青", "林岳", "林岳_礼服版", "围观百姓"]
    shen = records[0]["text"]
    assert "对白声线=江湖黑话夹杂霸气直球" in shen
    assert "标签=江湖侠客" in shen


def test_nameplate_keeps_char_pipe_identity_tag():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
身份=现时=落寞寒门女眷｜轨迹=曾经富贵后落寞｜曾经=世家嫡女
标签=落魄千金
标签_en=Fallen Heiress
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "CHAR:[@沈青]｜标签=千金｜标签_en=Heiress" in tag_section
    assert "字幕=待落" in tag_section
    assert "落魄千金" not in tag_section
    assert "Fallen Heiress" not in tag_section
    assert "落寞寒门女眷" not in tag_section
    assert "曾经富贵后落寞" not in tag_section


def test_nameplate_does_not_infer_tag_from_identity():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
身份=江湖侠客
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "CHAR:[@沈青]｜标签=无｜标签_en=无" in tag_section
    assert "江湖侠客" not in tag_section


def test_nameplate_keeps_heir_and_pet_identity_tags():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@陆廷泽]，CHAR:[@奥利奥]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=陆廷泽｜名称_en=Lu Tengze｜番位=男主｜适用场=EP01_SC01
标签=第一家族继承人
标签_en=First Family Heir
[CHAR] 名称=奥利奥｜名称_en=Oreo｜番位=配角｜实体类=宠物｜适用场=EP01_SC01
标签=智能AI宠物猫
标签_en=AI Pet Cat
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "CHAR:[@陆廷泽]｜标签=第一家族继承人｜标签_en=First Family Heir" in tag_section
    assert "CHAR:[@奥利奥]｜标签=智能AI宠物猫｜标签_en=AI Pet Cat" in tag_section


def test_nameplate_rejects_arc_spoiler_tag():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@顾清漪]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=顾清漪｜名称_en=Gu Qingyi｜番位=女主｜适用场=EP01_SC01
标签=复仇女皇
标签_en=Revenge Empress
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "CHAR:[@顾清漪]｜标签=女皇｜标签_en=Empress" in tag_section
    assert "复仇女皇" not in tag_section
    assert "Revenge Empress" not in tag_section


def test_nameplate_rejects_character_positioning_tag():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
身份=现时=落寞寒门女眷｜轨迹=曾经富贵后落寞｜曾经=世家嫡女
标签=女主
标签_en=Female Lead
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "标签=无｜标签_en=无" in tag_section
    assert "女主" not in tag_section
    assert "Female Lead" not in tag_section


def test_character_label_style_pending_when_missing():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
身份=江湖侠客
标签=江湖侠客
标签_en=Jianghu Knight
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    assert "标签字体=待补｜标签字色=待补" in brief


def test_character_intro_tag_later_scene_and_variants():
    script = _script() + """
[SCENE_START:EP01_SC02]
[SCENE_CAST_START:EP01_SC02]
【本场角色】在场=CHAR:[@沈青]，CHAR:[@林岳_礼服版]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC02]
[SCENE_END:EP01_SC02]
"""
    later = build_scene_entity_token_brief(script, "EP01_SC02")
    assert "CHAR:[@沈青]｜标签=江湖侠客｜标签_en=Jianghu Knight｜标签字体=魏碑｜标签字色=鎏金｜裸名=沈青｜裸名_en=Shen Qing｜字幕=已过" in later
    assert "CHAR:[@林岳_礼服版]｜标签=客栈掌柜｜标签_en=Innkeeper｜标签字体=魏碑｜标签字色=朱红｜裸名=林岳｜裸名_en=Lin Yue｜字幕=无" in later
    assert "CHAR:[@围观百姓]" not in later


def test_nameplate_blocked_when_masked():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
衣着=黑巾蒙面劲装
标签=江湖侠客
标签_en=Jianghu Knight
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "CHAR:[@沈青]" in tag_section
    assert "字幕=无" in tag_section
    assert "字幕=待落" not in tag_section


def test_nameplate_blocked_when_field_says_no():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
衣着=青衫常服
名牌=无
标签=江湖侠客
标签_en=Jianghu Knight
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    assert "字幕=无" in brief.split("【本场角色标签】")[-1]
    assert "字幕=待落" not in brief.split("【本场角色标签】")[-1]


def test_nameplate_waits_for_unmask():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
衣着=黑巾蒙面
名牌=揭面后
形态连续=EP01_SC01 Beat3起：蒙面→揭面
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "字幕=待落" in tag_section
    assert "名牌条件=须真脸" in tag_section


def test_env_nameplate_injection_has_no_day_night_tag():
    from app.services.script_analysis_flow.scene_cast import (
        _env_nameplate_bare_name,
        collect_scene_env_nameplate_names,
    )

    assert _env_nameplate_bare_name("龙门风月客栈·日·外") == "龙门风月客栈"
    assert _env_nameplate_bare_name("0度清河城茶摊") == "清河城茶摊"
    script = _script() + """
[SCENE_ENV_IDENT_START:EP01_SC01]
[ENV] 名称=龙门风月客栈｜复用=否｜来源=新建｜匹配主环境=无｜依据=原文
[SCENE_ENV_IDENT_END:EP01_SC01]
【主环境】清河城茶摊·日·外｜日夜内外=日·外
"""
    names = collect_scene_env_nameplate_names(script, "EP01_SC01", script)
    assert "龙门风月客栈" in names
    assert "清河城茶摊" in names
    assert all("日" not in n and "外" not in n for n in names)
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    assert "【本场环境名牌】" in brief
    assert "ENV:[龙门风月客栈]｜字样=【龙门风月客栈】｜时间=无｜标签=无｜落位=顶部中央" in brief
    assert "字样=【龙门风月客栈】日" not in brief


def test_env_nameplate_time_label_explicit_only():
    assert _env_nameplate_time_label("【场景名称】客栈·日·外") == "无"
    assert _env_nameplate_time_label("日夜内外=日·外") == "无"
    assert _env_nameplate_time_label("天亮后众人走进客栈") == "无"
    assert _env_nameplate_time_label("画面叠字：早上9点，客栈大堂") == "早上9点"
    assert _env_nameplate_time_label("重生第一天，他睁开眼") == "重生第一天"
    script = _script().replace("body", "重生第一天早上9点，客栈开门。")
    script += """
[SCENE_ENV_IDENT_START:EP01_SC01]
[ENV] 名称=龙门风月客栈｜复用=否｜来源=新建｜匹配主环境=无｜依据=原文
[SCENE_ENV_IDENT_END:EP01_SC01]
"""
    brief = build_scene_entity_token_brief(script, "EP01_SC01")
    assert "时间=重生第一天早上9点" in brief
    assert "字样=【龙门风月客栈】日" not in brief


def test_reused_environment_and_return_visit_have_no_nameplate():
    from app.services.script_analysis_flow.scene_cast import collect_scene_env_nameplate_names

    script = """
[SCENE_ENV_IDENT_START:EP01_SC01]
[ENV] 名称=龙门风月客栈｜复用=是｜来源=项目库｜匹配主环境=龙门风月客栈｜依据=原文
[SCENE_ENV_IDENT_END:EP01_SC01]
[SCENE_ENV_IDENT_START:EP01_SC02]
[ENV] 名称=清河城茶摊｜复用=否｜来源=新建｜匹配主环境=无｜依据=原文
[SCENE_ENV_IDENT_END:EP01_SC02]
[SCENE_ENV_IDENT_START:EP01_SC03]
[ENV] 名称=清河城茶摊｜复用=是｜来源=本集｜匹配主环境=清河城茶摊｜依据=原文
[ENV] 名称=龙门风月客栈｜复用=是｜来源=本集｜匹配主环境=龙门风月客栈｜依据=原文
[SCENE_ENV_IDENT_END:EP01_SC03]
【主环境】龙门风月客栈
"""
    assert collect_scene_env_nameplate_names(script, "EP01_SC01", script) == []
    assert collect_scene_env_nameplate_names(script, "EP01_SC02", script) == ["清河城茶摊"]
    assert collect_scene_env_nameplate_names(script, "EP01_SC03", script) == []


def test_global_nameplate_style_unifies_every_scene():
    script = _script().replace(
        "[SCENES_BLOCK_END]",
        """[SCENE_START:EP01_SC02]
[SCENE_CAST_START:EP01_SC02]
【本场角色】在场=CHAR:[@沈青]，CHAR:[@林岳_礼服版]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC02]
[SCENE_END:EP01_SC02]
[SCENES_BLOCK_END]
{
  "project_visual_backfill": {
    "Global_Style": "视觉基调=古典/古装｜气质=精致",
    "nameplate_style": "字体=楷｜样式=牌匾｜字色=朱红｜字级=中｜出字=后期烧录｜依据=古典/古装"
  }
}
[SCENE_ENV_IDENT_START:EP01_SC01]
[ENV] 名称=龙门风月客栈｜复用=否｜来源=新建｜匹配主环境=无｜依据=原文
[SCENE_ENV_IDENT_END:EP01_SC01]
[SCENE_ENV_IDENT_START:EP01_SC02]
[ENV] 名称=清河城茶摊｜复用=否｜来源=新建｜匹配主环境=无｜依据=原文
[SCENE_ENV_IDENT_END:EP01_SC02]
""",
    )
    plate = "字体=楷｜字色=朱红｜样式=牌匾"
    first = build_scene_entity_token_brief(script, "EP01_SC01")
    second = build_scene_entity_token_brief(script, "EP01_SC02")
    assert "【名牌展现】字体=楷｜样式=牌匾｜字色=朱红｜字级=中" in first
    assert "【名牌展现】字体=楷｜样式=牌匾｜字色=朱红｜字级=中" in second
    assert (
        "CHAR:[@沈青]｜标签=江湖侠客｜标签_en=Jianghu Knight｜"
        "标签字体=楷｜标签样式=牌匾｜标签字色=朱红｜"
    ) in first
    assert (
        "CHAR:[@林岳]｜标签=客栈掌柜｜标签_en=Innkeeper｜"
        "标签字体=楷｜标签样式=牌匾｜标签字色=朱红｜"
    ) in first
    assert "CHAR:[@围观百姓]｜标签=无｜标签_en=无｜标签字体=无｜标签字色=无｜" in first
    assert "标签样式=牌匾" not in first.split("CHAR:[@围观百姓]")[1].split("\n", 1)[0]
    assert f"ENV:[龙门风月客栈]｜字样=【龙门风月客栈】｜时间=无｜标签=无｜落位=顶部中央｜{plate}" in first
    assert "魏碑" not in first
    assert "鎏金" not in first
    assert (
        "CHAR:[@沈青]｜标签=江湖侠客｜标签_en=Jianghu Knight｜"
        "标签字体=楷｜标签样式=牌匾｜标签字色=朱红｜裸名=沈青｜裸名_en=Shen Qing｜字幕=已过"
    ) in second
    assert (
        "CHAR:[@林岳_礼服版]｜标签=客栈掌柜｜标签_en=Innkeeper｜"
        "标签字体=楷｜标签样式=牌匾｜标签字色=朱红｜"
    ) in second
    assert f"ENV:[清河城茶摊]｜字样=【清河城茶摊】｜时间=无｜标签=无｜落位=顶部中央｜{plate}" in second
    assert "出字=烧制" in first
    assert "种类=环境｜对象=ENV:[龙门风月客栈]｜主标=龙门风月客栈｜副标=无｜" in first
    assert "上屏=首见" in first


def test_reused_character_does_not_get_nameplate():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP02_SC01]
[SCENE_CAST_START:EP02_SC01]
【本场角色】在场=CHAR:[@沈青]，CHAR:[@林岳]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP02_SC01]
[SCENE_END:EP02_SC01]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP02_SC01
衣着=青衫常服
复用=是
标签=江湖侠客
标签_en=Jianghu Knight
[CHAR] 名称=林岳｜名称_en=Lin Yue｜番位=男主｜适用场=EP02_SC01
衣着=布衫
标签=客栈掌柜
标签_en=Innkeeper
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    brief = build_scene_entity_token_brief(
        script,
        "EP02_SC01",
        reused_character_names={"林岳"},
    )
    tag_section = brief.split("【本场角色标签】")[-1]
    assert "CHAR:[@沈青]" in tag_section
    assert "CHAR:[@林岳]" in tag_section
    assert "字幕=待落" not in tag_section
    assert tag_section.count("字幕=无") >= 2


def test_framing_brief_keeps_names_only():
    brief = build_scene_entity_token_brief(_script(), "EP01_SC01", for_framing=True)
    assert "CHAR: 沈青，林岳，围观百姓" in brief
    assert "PROP: 银打火机" in brief
    assert "对白声线" not in brief
    assert "本场角色标签" not in brief
    assert "本场环境名牌" not in brief
    assert "voice_identity" not in brief
    assert "林岳_礼服版" not in brief
    assert "[SCENE_CAST_START" not in brief


def test_uncommon_and_promo_props_get_nameplates_like_characters():
    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[SCENE_CAST_START:EP01_SC01]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=PROP:[银打火机]，PROP:[玄铁剑]，PROP:[玄铁剑_折断态]，PROP:[清露]｜待入画=无
[SCENE_CAST_END:EP01_SC01]
[SCENE_END:EP01_SC01]
[SCENE_START:EP01_SC02]
[SCENE_CAST_START:EP01_SC02]
【本场角色】在场=CHAR:[@沈青]｜待入画=无｜群演=无
【本场道具】在场=PROP:[玄铁剑]｜待入画=无
[SCENE_CAST_END:EP01_SC02]
[SCENE_END:EP01_SC02]
[CHAR_EXTRACT_START]
[CHAR] 名称=沈青｜名称_en=Shen Qing｜番位=女主｜适用场=EP01_SC01
标签=江湖侠客
标签字体=魏碑
标签字色=鎏金
[CHAR_EXTRACT_END]
[PROP_EXTRACT_START]
[PROP] 名称=银打火机
常规性=常规｜名牌=无｜标签=无
适用场=EP01_SC01
[PROP] 名称=玄铁剑
常规性=非常规｜名牌=可｜标签=法器
适用场=EP01_SC01|EP01_SC02
[PROP] 名称=玄铁剑_折断态
常规性=非常规｜名牌=无｜标签=无
状态=变化后
适用场=EP01_SC01
[PROP] 名称=清露
常规性=产品｜名牌=可｜标签=饮品
适用场=EP01_SC01
[PROP_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    first = build_scene_entity_token_brief(script, "EP01_SC01")
    second = build_scene_entity_token_brief(script, "EP01_SC02")
    plates = first.split("\n【名牌标签】\n", 1)[-1]
    later = second.split("\n【名牌标签】\n", 1)[-1]
    assert "种类=道具｜对象=PROP:[玄铁剑]｜主标=玄铁剑｜副标=法器｜落位=道具下方｜" in plates
    assert "种类=道具｜对象=PROP:[清露]｜主标=清露｜副标=饮品｜落位=道具下方｜" in plates
    assert "出字=烧制｜上屏=待落｜进视频=否" in plates
    assert "对象=PROP:[银打火机]" not in plates
    broken = plates.split("PROP:[玄铁剑_折断态]", 1)[1].split("\n", 1)[0]
    assert "上屏=无" in broken
    assert "种类=道具｜对象=PROP:[玄铁剑]｜主标=玄铁剑｜副标=法器｜" in later
    assert "上屏=已过" in later.split("PROP:[玄铁剑]", 1)[1].split("\n", 1)[0]


def test_dash_rule_is_not_an_environment_nameplate():
    from app.services.script_analysis_flow.scene_cast import collect_scene_env_nameplate_names

    body = """
[SCENE_ENV_IDENT_START:EP00_SC02]
[ENV] 名称=承天总裁办｜复用=否｜来源=新建｜匹配主环境=无｜依据=原文
[SCENE_ENV_IDENT_END:EP00_SC02]
[ENV_BLOCK_START]
【主环境】承天总裁办｜环境族=普通
[ENV_BLOCK_END]
[ENV_BLOCK_START]
【主环境】────
[ENV_BLOCK_END]
"""
    assert collect_scene_env_nameplate_names(body, "EP00_SC02", body) == ["承天总裁办"]


def test_box_measure_uses_extract_meters_and_leaves_unknown_blank():
    from app.services.script_analysis_flow.scene_cast import build_scene_box_measure_injection

    blank = build_scene_box_measure_injection(_script(), "EP01_SC01")
    assert "CHAR:[@沈青]｜有朝向=是｜身高=缺｜坐高=缺｜肩宽=缺｜胸厚=缺｜眼高=缺｜膝高=缺" in blank
    assert "1.90米" not in blank
    assert "PROP:[银打火机]｜有朝向=缺｜沿宽=缺｜沿深=缺｜高=缺" in blank

    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC02]
[SCENE_CAST_START:EP01_SC02]
【本场角色】在场=CHAR:[@陆沉]，CHAR:[@灵狐]｜待入画=无｜群演=无
【本场道具】在场=PROP:[红酒杯]，PROP:[令牌]｜待入画=无
[SCENE_CAST_END:EP01_SC02]
[SCENE_END:EP01_SC02]
[CHAR_EXTRACT_START]
[CHAR] 名称=陆沉｜年龄档=青年｜性别=男｜适用场=EP01_SC02
体量=身高=1.90米｜眼高=1.78米｜肩宽=0.46米｜胸厚=0.25米｜胸围=96厘米｜胸高=1.32米｜腰围=80厘米｜腰高=1.05米｜膝高=0.55米｜坐高=1.35米｜有朝向=是
[CHAR] 名称=楚薇｜年龄档=青年｜性别=女｜适用场=EP01_SC02
[CHAR] 名称=灵狐｜实体类=宠物｜体量=无｜有朝向=是｜适用场=EP01_SC02
[CHAR_EXTRACT_END]
[PROP_EXTRACT_START]
[PROP] 名称=红酒杯｜正面=无｜盒=沿宽=0.09米｜沿深=0.09米｜高=0.21米｜有朝向=否｜适用场=EP01_SC02
[PROP] 名称=令牌｜正面=字面｜盒=沿宽=0.06米｜沿深=0.01米｜高=0.09米｜有朝向=是｜适用场=EP01_SC02
[PROP_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    block = build_scene_box_measure_injection(script, "EP01_SC02")
    assert "【本场盒体量】" in block
    assert "CHAR:[@陆沉]｜有朝向=是｜身高=1.90米｜坐高=1.35米｜肩宽=0.46米｜胸厚=0.25米｜眼高=1.78米｜膝高=0.55米" in block
    assert "CHAR:[@灵狐]｜有朝向=是｜体量=无" in block
    assert "CHAR:[@楚薇]" not in block
    assert "PROP:[红酒杯]｜有朝向=否｜沿宽=0.09米｜沿深=0.09米｜高=0.21米" in block
    assert "PROP:[令牌]｜有朝向=是｜沿宽=0.06米｜沿深=0.01米｜高=0.09米" in block


def test_box_measure_fills_age_table_and_recomputes_sitting_height():
    from app.services.script_analysis_flow.scene_cast import build_scene_box_measure_injection

    script = """[SCENES_BLOCK_START]
[SCENE_START:EP01_SC03]
[SCENE_CAST_START:EP01_SC03]
【本场角色】在场=CHAR:[@楚薇]，CHAR:[@老周]｜待入画=无｜群演=无
【本场道具】在场=无｜待入画=无
[SCENE_CAST_END:EP01_SC03]
[SCENE_END:EP01_SC03]
[CHAR_EXTRACT_START]
[CHAR] 名称=楚薇｜年龄档=青年｜性别=女｜适用场=EP01_SC03
[CHAR] 名称=老周｜年龄档=老年｜性别=男｜适用场=EP01_SC03
体量=身高=168厘米｜膝高=0.47米
[CHAR_EXTRACT_END]
[SCENES_BLOCK_END]
"""
    block = build_scene_box_measure_injection(script, "EP01_SC03")
    assert "CHAR:[@楚薇]｜有朝向=是｜身高=1.80米｜坐高=1.28米｜肩宽=0.38米｜胸厚=0.22米｜眼高=1.68米｜膝高=0.52米" in block
    assert "CHAR:[@老周]｜有朝向=是｜身高=1.68米｜坐高=1.21米｜肩宽=0.42米｜胸厚=0.24米｜眼高=1.58米｜膝高=0.47米" in block

