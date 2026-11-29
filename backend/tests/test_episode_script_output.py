# -*- coding: utf-8 -*-
from app.services.episode_script_output import (
    extract_official_episode_script,
    is_acceptable_episode_script_markdown,
    is_false_missing_materials_claim,
    outline_fidelity_gaps,
    script_not_done_message,
)
from app.services.episode_script_prompt import build_episode_story_front
from app.services.markdown_generation import _parse_episode_heading_from_markdown


OFFICIAL_BODY = """# 1-工牌错位
## 核心重点
- **卖点**：卖点1｜名=身份错位｜类型=悬疑质感｜主承载场=EP01_SC01
- **重要情节**：误刷工牌后必须在审计前保住解雇信。
- **重要情绪**：错位压迫｜场=EP01_SC01｜高潮=门开见信｜核心情绪点=身份错位
- **契科夫的枪**：G01｜锚=工牌+解雇信墨线｜本集=埋@EP01_SC01@Beat 1
## 场景列表
[SCENES_BLOCK_START]
[SCENE_START:EP01_SC01]
[ENV_BLOCK_START]
星澜电梯间
[ENV_BLOCK_END]
[BEAT_STREAM_START]
[BEAT_START:1]
- Beat 1：林一刷卡进电梯。
[BEAT_END:1]
[BEAT_STREAM_END]
[SCENE_END:EP01_SC01]
[SCENES_BLOCK_END]
[EMERGENCY_RECOVERY_BLOCK_START]
适用=有下集
#剧情一句话与交接：本集核心=工牌错位；最后一幕=电梯间；角色终态=林一握牌；关键道具位=解雇信在手机；Carry-out=林一仍在电梯、审计倒计时未决
#结尾钩子：保安按响门铃；对齐下集Carry-in=是
#当前场景=EP01_SC01｜场景名=工牌错位｜终态=林一在电梯内握牌
#当前主环境=星澜电梯间 (Xinglan Elevator)｜复用=复用§8｜空间现态=轿厢门将开
#下集开局=开新场景｜依据=钩子切到门外走廊
#项1：紧急待核销=工牌未交；未决态=审计倒计时；下集须兑现=开场前段；依据=结尾钩子；状态=待下集核销
#集级：待核销项数=1｜自检=通过
[EMERGENCY_RECOVERY_BLOCK_END]
"""


def test_extract_official_from_output_markers():
    full = (
        "[EPISODE_SCRIPT_THINKING_START]\n"
        "## -1) 类型执行摘要\n分析过程很长，不应出现在剧本页。\n"
        "[EPISODE_SCRIPT_THINKING_END]\n"
        f"[EPISODE_SCRIPT_OUTPUT_START]\n{OFFICIAL_BODY}[EPISODE_SCRIPT_OUTPUT_END]\n"
    )
    official = extract_official_episode_script(full)
    assert official.startswith("# 1-工牌错位")
    assert "核心重点" in official
    assert "契科夫的枪" in official
    assert "分析过程很长" not in official
    assert "[EMERGENCY_RECOVERY_BLOCK_START]" in official
    assert "#剧情一句话与交接" in official
    assert "#结尾钩子" in official
    assert "#当前场景=EP01_SC01" in official
    assert "#当前主环境=星澜电梯间" in official
    assert "#下集开局=开新场景" in official
    assert is_acceptable_episode_script_markdown(full)


def test_extract_official_strips_legacy_analysis():
    legacy = (
        "# 1-工牌错位\n"
        "## -1) 类型执行摘要\n"
        "上下集逻辑核验=已完成\n"
        "大纲逐字分析台账=很长\n"
        "## 场景列表\n"
        "[SCENES_BLOCK_START]\nscene\n[SCENES_BLOCK_END]\n"
        "## 剧情连贯自检\n核销总表=通过\n"
        "## 剧情一句话与交接\n林一仍握着工牌。\n"
        "## 结尾钩子\n保安上门。\n"
    )
    official = extract_official_episode_script(legacy)
    assert official.startswith("# 1-工牌错位")
    assert "类型执行摘要" not in official
    assert "剧情连贯自检" not in official
    assert "[SCENES_BLOCK_START]" in official
    assert "剧情一句话" in official
    assert "结尾钩子" in official


def test_extract_official_trims_process_analysis_from_output():
    messy = (
        "[EPISODE_SCRIPT_OUTPUT_START]\n"
        "# 1-工牌错位\n"
        "## 核心重点\n"
        "- **卖点**：身份错位\n"
        "- **重要情节**：误刷工牌\n"
        "- **重要情绪**：错位压迫\n"
        "- **契科夫的枪**：G01｜工牌\n"
        "## 娱乐化段子\n"
        "类型=自嘲｜落点=EP01_SC01@Beat 3｜一句=这牌比我先当上高管\n"
        "## 分集开局规划\n"
        "#多单线:结论=双线｜不应进剧本页\n"
        "## 场景列表\n"
        "[SCENES_BLOCK_START]\n"
        "[SCENE_START:EP01_SC01]\n"
        "[ENV_BLOCK_START]\n星澜电梯间\n[ENV_BLOCK_END]\n"
        "[BEAT_STREAM_START]\n[BEAT_START:1]\n- Beat 1：林一刷卡。\n[BEAT_END:1]\n"
        "[BEAT_STREAM_END]\n[SCENE_END:EP01_SC01]\n[SCENES_BLOCK_END]\n"
        "## 剧情一句话与交接\n林一仍握着工牌。\n"
        "## 结尾钩子\n保安上门。\n"
        "[EMERGENCY_RECOVERY_BLOCK_START]\n适用=有下集\n"
        "#剧情一句话与交接：林一仍握着工牌。\n"
        "#结尾钩子：保安上门。\n"
        "#当前场景=EP01_SC01｜场景名=工牌错位｜终态=林一在电梯\n"
        "#当前主环境=星澜电梯间 (Xinglan Elevator)｜复用=复用§8｜空间现态=门将开\n"
        "#下集开局=开新场景｜依据=切到门外\n"
        "#项1：紧急待核销=工牌未交；状态=待下集核销\n"
        "#集级：待核销项数=1｜自检=通过\n"
        "[EMERGENCY_RECOVERY_BLOCK_END]\n"
        "## 桥段凝聚汇总\n母题=身份错位\n"
        "━━━━━━━━\n"
        "[BRIDGE_BLOCK_START]\n母题=身份错位｜回收=本集弧线收束\n[BRIDGE_BLOCK_END]\n"
        "━━━━━━━━\n"
        "[EPISODE_SCRIPT_OUTPUT_END]\n"
    )
    official = extract_official_episode_script(messy)
    assert "核心重点" in official
    assert "契科夫的枪" in official
    assert "[SCENES_BLOCK_START]" in official
    assert "- Beat 1：林一刷卡。" in official
    assert "[EMERGENCY_RECOVERY_BLOCK_START]" in official
    assert "剧情一句话" in official
    assert "结尾钩子" in official
    assert "娱乐化段子" not in official
    assert "分集开局规划" not in official
    assert "桥段凝聚汇总" not in official
    assert "BRIDGE_BLOCK" not in official
    assert "这牌比我先当上高管" not in official


LEDGER_BODY = """- **角色**：
  - CHAR|林一 (Lin Yi)|#身份=审计员|#对白声线=克制短句|大纲描述摘录=工牌错位的新人|落点=EP01_SC01@Beat 1|核销
- **道具**：
  - PROP|工牌 (Badge)|#跨集价值=身份凭证|开场态=错位|结束态=仍握|核销
- **环境**：
  - ENV|星澜电梯间 (Xinglan Elevator)|主场景|#气质功能摘录=密闭轿厢|使用场=EP01_SC01|核销
- Applied Entities 全覆盖=是
"""


def test_extract_official_copies_thinking_ledger_onto_the_page():
    full = (
        "[EPISODE_SCRIPT_THINKING_START]\n"
        "## -1) 类型执行摘要\n"
        "- **本集实体定位台账（强制）**：\n"
        f"{LEDGER_BODY}"
        "- **全局角色·道具特性状态表（强制）**：\n"
        "  - CHAR特质|林一|#特性=克制\n"
        "[EPISODE_SCRIPT_THINKING_END]\n"
        f"[EPISODE_SCRIPT_OUTPUT_START]\n{OFFICIAL_BODY}[EPISODE_SCRIPT_OUTPUT_END]\n"
    )
    official = extract_official_episode_script(full)
    assert official.startswith("# 1-工牌错位")
    assert "## 核心重点" in official
    assert "## 本集实体定位台账" in official
    assert "CHAR|林一 (Lin Yi)" in official
    assert "PROP|工牌 (Badge)" in official
    assert "ENV|星澜电梯间 (Xinglan Elevator)" in official
    assert official.index("## 核心重点") < official.index("## 本集实体定位台账") < official.index("## 场景列表")
    assert "CHAR特质|林一" not in official
    assert "类型执行摘要" not in official
    assert "[SCENES_BLOCK_START]" in official
    assert "- Beat 1：林一刷卡进电梯。" in official


def test_extract_official_drops_ledger_ai_and_scene_focus():
    body = (
        "# 1-工牌错位\n"
        "## 核心重点\n"
        "- **卖点**：身份错位\n"
        "- **重要情节**：误刷工牌\n"
        "- **本集驱动**：弧光=新人→审计\n"
        "- **契科夫的枪**：G01｜工牌\n"
        "## 本集时间\n"
        "季节=秋｜昼夜=日｜气候=晴\n"
        "## 本集AI优势应用与劣势回避\n"
        "- **本集分析**：优势=环境奇观\n"
        "## 本集实体定位台账\n"
        "CHAR|林一 (Lin Yi)|#身份=审计员\n"
        "## 场景列表\n"
        "## 场景进入/退出状态总览（逐场）\n"
        "场景 EP01_SC01: 进入状态=门外；退出状态=轿内\n"
        "[SCENES_BLOCK_START]\n"
        "[SCENE_START:EP01_SC01]\n"
        "- **本场核心重点**：\n"
        "  - **卖点**：本场卖点=身份错位\n"
        "  - **重要情节**：本场情节=刷卡\n"
        "[ENV_BLOCK_START]\n星澜电梯间\n[ENV_BLOCK_END]\n"
        "[SCENES_BLOCK_END]\n"
    )
    official = extract_official_episode_script(
        "[EPISODE_SCRIPT_OUTPUT_START]\n" + body + "[EPISODE_SCRIPT_OUTPUT_END]\n"
    )
    assert "卖点" in official
    assert "契科夫的枪" in official
    assert "本集时间" in official
    assert "季节=秋" in official
    assert "重要情节" not in official
    assert "本集驱动" not in official
    assert "本集AI优势" not in official
    assert "## 本集实体定位台账" in official
    assert "CHAR|林一 (Lin Yi)" in official
    assert official.index("## 本集时间") < official.index("## 本集实体定位台账") < official.index("[SCENES_BLOCK_START]")
    assert "进入/退出" not in official
    assert "本场核心重点" not in official
    assert "本场卖点" not in official
    assert "[ENV_BLOCK_START]" in official
    assert "星澜电梯间" in official


def test_extract_official_drops_repeated_ledger_rows():
    duplicated = (
        "[EPISODE_SCRIPT_OUTPUT_START]\n"
        "# 1-工牌错位\n"
        "## 核心重点\n"
        "- **卖点**：身份错位\n"
        "## 本集实体定位台账\n"
        "- **道具**：逐条 `PROP|名(EN)|#功能=大纲那一句|用法落点|核销`\n"
        "- **道具**：\n"
        "  - PROP|工牌 (Badge)|#功能=身份凭证|用法落点=EP01_SC01|核销\n"
        "  - PROP|工牌(Badge)|#跨集价值=身份凭证|开场态=错位|结束态=仍握|核销\n"
        "- **角色**：\n"
        "  - CHAR|林一 (Lin Yi)|#身份=审计员|落点=EP01_SC01|核销\n"
        "## 本集实体定位台账\n"
        "- **道具**：\n"
        "  - PROP|工牌 (Badge)|#功能=身份凭证|用法落点=EP01_SC01|核销\n"
        "## 全局道具特性状态表\n"
        "- **道具**：\n"
        "  - PROP特质|工牌 (Badge)|#特性=权限纹|核销\n"
        "## 场景列表\n"
        "[SCENES_BLOCK_START]\nscene\n[SCENES_BLOCK_END]\n"
        "[EPISODE_SCRIPT_OUTPUT_END]\n"
    )
    official = extract_official_episode_script(duplicated)
    assert official.count("## 本集实体定位台账") == 1
    assert official.count("PROP|工牌") == 1
    assert "CHAR|林一 (Lin Yi)" in official
    assert "PROP特质|" not in official
    assert "全局道具特性状态表" not in official
    assert "名(EN)" not in official
    assert "[SCENES_BLOCK_START]" in official


def test_extract_official_drops_trailer_framework_plan():
    leaked = (
        "[EPISODE_SCRIPT_THINKING_START]\n"
        "## 预告片框架规划落点\n"
        "项=I3主控危机｜规划=审计倒计时｜落点=Beat 12\n"
        "[EPISODE_SCRIPT_THINKING_END]\n"
        "[EPISODE_SCRIPT_OUTPUT_START]\n"
        "# 预告-工牌\n"
        "## 核心重点\n"
        "- **卖点**：身份错位\n"
        "## 预告片框架规划落点\n"
        "项=I1高概念｜规划=误刷看见解雇信｜落点=Beat 2\n"
        "拍=FunGames｜范围内=是｜规划=电梯对质｜落点=Beat 6\n"
        "## 场景列表\n"
        "[SCENES_BLOCK_START]\nscene\n[SCENES_BLOCK_END]\n"
        "[EPISODE_SCRIPT_OUTPUT_END]\n"
    )
    official = extract_official_episode_script(leaked)
    assert "预告片框架规划落点" not in official
    assert "主控危机" not in official
    assert "I1高概念" not in official
    assert "[SCENES_BLOCK_START]" in official
    assert official.startswith("# 预告-工牌")


def test_heading_parse_reads_inside_output_markers():
    full = (
        "[EPISODE_SCRIPT_THINKING_START]\n摘要\n[EPISODE_SCRIPT_THINKING_END]\n"
        "[EPISODE_SCRIPT_OUTPUT_START]\n# 2-夜审\n## 核心内容纲要\n一句\n"
        "[SCENES_BLOCK_START]\n[SCENES_BLOCK_END]\n[EPISODE_SCRIPT_OUTPUT_END]"
    )
    parsed = _parse_episode_heading_from_markdown(full)
    assert parsed.get("episode_number") == 2
    assert parsed.get("episode_title") == "夜审"


def test_refusal_to_write_becomes_a_detectable_marker():
    refusal = (
        "看起来你只粘贴了分集执笔的规范说明，还没有附上全局故事大纲、分集规划以及要写的目标集号。\n"
        "请把你的大纲、分集规划和要执笔的集数发给我，我核对完后再开始写这一集。"
    )
    assert script_not_done_message(refusal) == (
        "[SCRIPT_NOT_DONE]原因=已注入大纲、分集规划和集号，模型仍要求再提供"
    )
    marked = "[SCRIPT_NOT_DONE]原因=上下集对不上"
    essay = (
        "目前无法直接为你生成具体的分集剧本正稿，因为本轮提示词中尚未提供全局故事大纲"
        "与分集规划。下一步需要你提供什么：请把全局故事大纲贴在下一条消息中。"
    )
    assert script_not_done_message(essay) == (
        "[SCRIPT_NOT_DONE]原因=已注入大纲、分集规划和集号，模型仍要求再提供"
    )
    assert script_not_done_message(marked) == "[SCRIPT_NOT_DONE]原因=上下集对不上"
    wrapped = (
        "[EPISODE_SCRIPT_OUTPUT_START]\n"
        + OFFICIAL_BODY
        + "\n[EPISODE_SCRIPT_OUTPUT_END]"
    )
    assert script_not_done_message(wrapped) is None


def test_wrong_cast_is_an_outline_fidelity_gap():
    outline = (
        "- **名**：陆沉、楚薇\n"
        "- **空间**：城市高空战道｜占用=首现；集团总裁办｜占用=首现\n"
    )
    wrong = "沈砚在主簿书房核对青铜印匣，顾沉拦住去路。"
    assert outline_fidelity_gaps(wrong, outline) == [
        "人=陆沉",
        "人=楚薇",
        "地=城市高空战道",
        "地=集团总裁办",
    ]
    right = "陆沉驾驶飞行器穿过城市高空战道，在集团总裁办看向楚薇。"
    assert outline_fidelity_gaps(right, outline) == []


def test_story_front_carries_the_headings_and_a_missing_claim_is_false():
    front = build_episode_story_front(
        episode_label="46",
        episode_outline="EP46 摘要",
        prefill_block="框架预填",
        framework_block="Global DNA body",
    )
    assert front.startswith("【已注入的故事正文】")
    assert "【本集集号】\n46" in front
    assert "【这一集分集大纲】\nEP46 摘要" in front
    assert "【剧本框架】\n框架预填" in front
    assert "Global Story DNA\nGlobal DNA body" in front
    claim = "[SCRIPT_NOT_DONE]原因=用户消息中未提供本集集号、剧本框架及分集大纲/Global Story DNA，无法撰写对应分集剧本。"
    assert is_false_missing_materials_claim(claim, front) is True
    assert is_false_missing_materials_claim("[SCRIPT_NOT_DONE]原因=上下集对不上", front) is False
    assert is_false_missing_materials_claim(claim, "没有集号标题") is False
