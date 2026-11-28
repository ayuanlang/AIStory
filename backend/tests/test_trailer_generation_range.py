# -*- coding: utf-8 -*-
import pytest

from app.services.episode_script_prompt import (
    TRAILER_CALL_BUDGET_CHARS,
    assemble_trailer_call_prompts,
    build_framework_prompt_block,
    build_structured_prefill_prompt_block,
    build_trailer_story_packet,
    dedupe_framework_against_prefill,
    build_trailer_generation_prompt_block,
    clamp_plot_title,
    format_trailer_episode_title,
    prepare_trailer_writer_skill,
    resolve_trailer_sample_range,
    rewrite_script_heading,
)
from app.services.series_ip_mode import build_series_ip_trailer_note


def test_range_defaults_to_whole_series():
    assert resolve_trailer_sample_range(
        episode_from=None,
        episode_to=None,
        series_episode_count=12,
    ) == (1, 12)


def test_range_fills_the_missing_bound():
    assert resolve_trailer_sample_range(
        episode_from=3,
        episode_to=None,
        series_episode_count=12,
    ) == (3, 12)
    assert resolve_trailer_sample_range(
        episode_from=None,
        episode_to=8,
        series_episode_count=12,
    ) == (1, 8)


def test_range_rejects_out_of_series_and_reversed_bounds():
    with pytest.raises(ValueError, match="trailer_episode_to"):
        resolve_trailer_sample_range(episode_from=1, episode_to=13, series_episode_count=12)
    with pytest.raises(ValueError, match="less than or equal"):
        resolve_trailer_sample_range(episode_from=6, episode_to=2, series_episode_count=12)


def test_prompt_locks_range_and_focus():
    block = build_trailer_generation_prompt_block(
        focus="感情线",
        episode_from=3,
        episode_to=8,
    )
    assert "【全局故事大纲】【分集规划】【本集】已经在本条提示词里" in block
    assert "禁止回复「尚未提供」" in block
    assert "EMERGENCY_RECOVERY_BLOCK 不适用" in block
    assert "取材范围=第3集到第8集" in block
    assert "侧重点=感情线" in block
    assert "不改已有预告" in block
    assert "高潮选段" in block
    assert "简洁" in block
    assert "跳到另一节" in block
    assert "看懂这一节" in block
    assert "禁止画面式描述" in block
    assert "最终 Boss 的真面目可以入选" in block
    assert "也可以选全集高光" in block
    assert "高光部分优先选择 AI 优势" in block
    assert "由剪辑裁" in block
    assert "信念对撞" in block
    assert "不收成只有铺垫" in block
    assert "侧重点不写进标题" in block
    assert "不超过 8 字" in block
    assert "## 预告片框架规划落点" in block
    assert "落点=Beat n" in block
    assert "16–32" not in block


def test_prompt_without_focus_stays_balanced():
    block = build_trailer_generation_prompt_block(episode_from=1, episode_to=4)
    assert "侧重点=未指定" in block
    assert "娱乐时间最重" in block
    assert "高潮选段" in block
    assert "看懂这一节" in block
    assert "跳到另一节" in block
    assert "由剪辑裁" in block
    assert "16–32" not in block


def test_title_keeps_each_trailer_distinct():
    assert format_trailer_episode_title(
        seq=2,
        episode_title="雨夜",
        episode_from=3,
        episode_to=8,
        series_episode_count=12,
        focus="感情线",
    ) == "预告片2·第3-8集·雨夜"
    assert format_trailer_episode_title(
        seq=1,
        episode_title="开场",
        episode_from=1,
        episode_to=12,
        series_episode_count=12,
    ) == "预告片1·开场"


def test_title_drops_focus_and_caps_length():
    brief = "把感情线写成雨夜对峙并且交代来龙去脉"
    assert format_trailer_episode_title(
        seq=2,
        episode_title=brief,
        episode_from=3,
        episode_to=8,
        series_episode_count=12,
        focus=brief,
    ) == "预告片2·第3-8集"
    assert format_trailer_episode_title(
        seq=2,
        episode_title="预告-雨夜交牌留证之后她走了",
        episode_from=3,
        episode_to=8,
        series_episode_count=12,
        focus="感情线",
    ) == "预告片2·第3-8集·雨夜交牌留证之后"
    long_row = format_trailer_episode_title(
        seq=100,
        episode_title="一二三四五六七八",
        episode_from=100,
        episode_to=120,
        series_episode_count=200,
    )
    assert long_row == "预告片100·第100-120集·一二三四五六七"
    assert len(long_row) <= 24


def test_plot_title_ignores_guidance_and_stays_short():
    guidance = "本集把开场写成雨夜对峙，并且回收门铃。"
    assert clamp_plot_title(guidance, instructions=(guidance,)) == ""
    assert clamp_plot_title("侧重点：把感情线写满直到交牌", instructions=("把感情线写满直到交牌",)) == ""
    assert clamp_plot_title("雨夜交牌") == "雨夜交牌"
    assert clamp_plot_title("一二三四五六七八九十") == "一二三四五六七八"
    rewritten = rewrite_script_heading(
        "# 3-本集把开场写成雨夜对峙\n\n正文",
        "雨夜交牌",
        trailer=False,
        episode_number=3,
    )
    assert rewritten.startswith("# 3-雨夜交牌\n")


def test_blank_prefill_is_omitted():
    assert build_structured_prefill_prompt_block({}, trailer=True) == ""
    assert build_structured_prefill_prompt_block({"logline": "  "}, trailer=False) == ""


def test_prefill_is_required_input_and_trailer_keeps_length():
    source = {
        "logline": "林一要留证，人事要她交牌。",
        "theme": "证据比职位贵，因为交牌就没人能查。",
        "core_conflict": "交牌自保对上留证担责。",
        "characters": "林一从怕丢工作，到肯为证据担责。",
        "stc_14_finale": "她当众拆穿周薇。",
    }
    trailer = build_structured_prefill_prompt_block(source, trailer=True)
    episode = build_structured_prefill_prompt_block(source, trailer=False)
    assert "概念=I1" in trailer
    assert "核心建置" in trailer
    assert "人物弧光" in trailer
    assert "世界背景" in trailer
    assert "林一要留证" in trailer
    assert "8000 字" in trailer
    assert "看懂这一节" in trailer
    assert "跨距" in trailer
    assert "原句开口" in trailer
    assert "信念对撞" in trailer
    assert "由剪辑裁" in trailer
    assert "16–32" not in trailer
    assert "已锁救猫咪拍" in episode
    assert "说者与听者的微动作和表情" in episode
    assert "证据比职位贵" in episode
    block = build_trailer_generation_prompt_block(episode_from=1, episode_to=4)
    assert "人物弧光" in block
    assert "世界背景" in block
    assert "8000 字" in block
    assert "看懂这一节" in block
    assert "宿主" in block
    assert "信念对撞" in block
    assert "16–32" not in block


def test_framework_drops_prefill_repeats_and_keeps_episode_placement():
    source = {
        "logline": "林一要留证，人事要她交牌。",
        "theme": "证据比职位贵，因为交牌就没人能查。",
        "stc_01_opening_image": "晨会上林一把总裁卡套放进自己的工位。",
    }
    framework = "\n".join([
        "## 0) 项目概览",
        "#高概念: 林一要留证，人事要她交牌。",
        "#Opening: 晨会上林一把总裁卡套放进自己的工位。电梯对位是这一拍多出来的落点。",
        "世界背景: WB01｜工牌开门认的是权限不是人。",
        "专业领域: 领域=法律｜触因=林一要留证，人事要她交牌。｜规程=越权留下审计｜错法=当场删掉｜覆盖=EP01",
        "[EPISODE_BLOCK_START:EP01]",
        "- **摘要**：因为误拿总裁卡套，所以看见解雇信。林一要留证，人事要她交牌。",
        "- **救猫咪拍**：拍=Opening｜收完=是",
        "- **专业**：领域=法律｜动作=审计留在屏上｜对白=二十四小时内把卡交上来",
        "[EPISODE_BLOCK_END:EP01]",
    ])
    deduped = dedupe_framework_against_prefill(framework, source)
    preamble = deduped.split("[EPISODE_BLOCK_START")[0]
    assert "#高概念" not in preamble
    assert "专业领域: 领域=法律｜触因=林一要留证，人事要她交牌。" in preamble
    assert "电梯对位是这一拍多出来的落点" in deduped
    assert "世界背景" in deduped
    assert "专业领域: 领域=法律" in deduped
    assert "越权留下审计" in deduped
    assert "审计留在屏上" in deduped
    assert "拍=Opening" in deduped
    assert "因为误拿总裁卡套" in deduped
    block = build_framework_prompt_block(framework, source)
    assert "剧本框架和这份分集大纲都要落实" in block
    assert "全局事实以剧本框架为准" in block
    assert "专业按框架专业领域" in block
    assert "Global Story DNA" not in block
    episode = build_structured_prefill_prompt_block(source, trailer=False)
    assert "以剧本框架为准" in episode
    assert "以框架为准" not in episode


def test_series_ip_note_uses_the_same_range():
    note = build_series_ip_trailer_note(episode_from=2, episode_to=5)
    assert "第2集到第5集" in note
    assert "只从这一段已经写好的分集摘要取样" in note
    assert "核心建置" in note
    assert "人物弧光" in note
    assert "世界背景" in note
    assert "全集高光" in note
    assert "信念对撞" in note


def test_trailer_uses_the_full_writer_skill_and_the_complete_outline():
    skill = "执笔规则开头\n" + ("规则。\n" * 4000) + "# {episode_number}-{episode_title}\n" + ("尾部规则。\n" * 4000)
    prepared = prepare_trailer_writer_skill(skill)
    assert prepared.startswith("执笔规则开头")
    assert "尾部规则。" in prepared
    assert len(prepared) >= len(skill) - 40
    assert "# {episode_number}-{episode_title}" not in prepared
    assert "# 预告-{不超过8字的剧情短题}" in prepared
    assert "后部省略" not in prepared

    source = {"logline": "林一要留证。"}
    framework = "\n".join([
        "## 9) 分集规划",
        "[EPISODE_BLOCK_START:EP02]",
        "- EP02 码头交牌",
        "[EPISODE_BLOCK_END:EP02]",
        "[EPISODE_BLOCK_START:EP01]",
        "- EP01 晨会留证",
        "[EPISODE_BLOCK_END:EP01]",
    ])
    block = build_framework_prompt_block(framework, source, trailer=True)
    assert "【全部分集大纲】" in block
    assert "不是生成单集" in block
    assert "EP01 晨会留证" in block
    assert "EP02 码头交牌" in block
    assert "只保留第 9 节" not in block
    episode_block = build_framework_prompt_block(framework, source, trailer=False)
    assert "只保留第 9 节" in episode_block


def test_trailer_call_puts_story_ahead_of_the_writer_skill():
    story = build_trailer_story_packet(
        project_title="雨夜",
        season_line="季节=秋",
        episode_from=1,
        episode_to=4,
        focus="",
        extra_notes="",
        prefill_source={},
        framework_md="EP01 林夏在码头交出令牌。",
        character_canon_md="林夏",
        relationships="",
    )
    skill = "# 顶级剧本分集执笔\n" + ("规则。\n" * 4000)
    skill += "## 输出格式\n# {episode_number}-{episode_title}\n"
    system, user = assemble_trailer_call_prompts(
        story_packet=story,
        trailer_rules="【预告片生成 / Trailer — HIGHEST PRIORITY】\n取材范围=第1集到第4集。",
        writer_skill=skill,
    )
    assert "EP01 林夏在码头交出令牌。" in user
    assert user.index("【已注入的故事与分集输入】") < user.index("顶级剧本分集执笔")
    assert user.index("EP01 林夏在码头交出令牌。") < user.index("顶级剧本分集执笔")
    assert "本集集号=预告片" in user
    assert "补充要求=无" in user
    assert "# 预告-{不超过8字的剧情短题}" in user
    assert "# {episode_number}-{episode_title}" not in user
    assert len(system) + len(user) <= TRAILER_CALL_BUDGET_CHARS
    assert "禁止回复「尚未提供」" in system
    assert len(system) < 2000


def test_trailer_call_keeps_story_when_the_skill_alone_exceeds_the_budget():
    story = build_trailer_story_packet(
        project_title="雨夜",
        episode_from=1,
        episode_to=2,
        framework_md="唯一情节锚点：码头交牌。",
    )
    skill = "规则" * 200000
    system, user = assemble_trailer_call_prompts(
        story_packet=story,
        trailer_rules="侧重点规则" * 5000,
        writer_skill=skill,
    )
    assert user.startswith("【已注入的故事与分集输入】")
    assert "唯一情节锚点：码头交牌。" in user
    assert len(system) + len(user) <= TRAILER_CALL_BUDGET_CHARS
