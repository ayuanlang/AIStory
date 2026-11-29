# -*- coding: utf-8 -*-
"""Shot-submit debug + promo/script-mode prompt helpers."""
from __future__ import annotations

import logging
import os
import re
import urllib.parse
from typing import Any, Dict, List, Optional

from app.services.llm_service import llm_service

logger = logging.getLogger("api_logger")

def _is_shot_submit_debug_enabled() -> bool:
    return str(os.getenv("SHOT_SUBMIT_DEBUG", "0")).strip().lower() in {"1", "true", "yes", "on"}


def _normalize_ref_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw = value.strip()
        return [raw] if raw else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item or "").strip()]
    return []


def _extract_ref_display_name(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlparse(raw)
        path = urllib.parse.unquote(parsed.path or "")
        base_name = os.path.basename(path.rstrip("/"))
        if base_name:
            return base_name
        if parsed.netloc:
            return parsed.netloc
    except Exception:
        pass
    return raw


def _build_ref_display_names(value: Any, limit: int = 20) -> List[str]:
    refs = _normalize_ref_list(value)
    names: List[str] = []
    seen: set = set()
    for ref in refs:
        name = _extract_ref_display_name(ref)
        if not name or name in seen:
            continue
        seen.add(name)
        names.append(name)
        if len(names) >= limit:
            break
    return names


_PROMO_TYPE_HINTS = (
    "宣传",
    "推广",
    "营销",
    "品牌",
    "campaign",
    "promotion",
    "promotional",
    "advert",
    "advertising",
    "brand",
    "corporate",
    "product",
    "tourism",
    "cta",
    "conversion",
)


def _looks_like_promo_type(value: Any) -> bool:
    text = str(value or "").strip().lower()
    if not text:
        return False
    return any(token in text for token in _PROMO_TYPE_HINTS)


def _has_promo_generator_input(global_info: Any) -> bool:
    gi = dict(global_info or {})
    planner_input = gi.get("promo_planner_input")
    if isinstance(planner_input, dict):
        enterprise = planner_input.get("enterprise_info") if isinstance(planner_input.get("enterprise_info"), dict) else {}
        campaign = planner_input.get("campaign_demand") if isinstance(planner_input.get("campaign_demand"), dict) else {}
        for value in (
            enterprise.get("brand_name"),
            enterprise.get("brand_intro"),
            enterprise.get("product_info"),
            campaign.get("user_raw_text"),
            campaign.get("cta"),
        ):
            if str(value or "").strip():
                return True
        assets = enterprise.get("image_assets")
        if isinstance(assets, list) and assets:
            return True
    if isinstance(gi.get("promo_planner_result"), dict) and gi.get("promo_planner_result"):
        return True

    promo_input = gi.get("promo_generator_input")
    if not isinstance(promo_input, dict):
        return False

    for key in (
        "promo_type",
        "campaign_objective",
        "target_audience",
        "key_message",
        "core_highlights",
        "conversion_cta",
    ):
        if str(promo_input.get(key) or "").strip():
            return True
    return False


def _should_use_promo_prompts(global_info: Any, req_type: Any = None, req_extra_notes: Any = None) -> bool:
    gi = dict(global_info or {})

    if _looks_like_promo_type(req_type):
        return True

    if _looks_like_promo_type(req_extra_notes):
        return True

    if _has_promo_generator_input(gi):
        return True

    saved_story_input = gi.get("story_generator_global_input")
    if isinstance(saved_story_input, dict):
        if _looks_like_promo_type(saved_story_input.get("type")):
            return True
        if _looks_like_promo_type(saved_story_input.get("extra_notes")):
            return True

    if _looks_like_promo_type(gi.get("type")):
        return True

    return False


def _normalize_generator_kind(value: Any) -> Optional[str]:
    raw = str(value or "").strip().lower()
    if raw in {"promo", "promotion", "promotional"}:
        return "promo"
    if raw in {"story", "narrative", "film"}:
        return "story"
    return None


def _pick_first_text(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _normalize_script_mode_key(script_mode: Any) -> str:
    raw = str(script_mode or "").strip().lower()
    if "ip模式" in raw or "series ip" in raw or "ip mode" in raw:
        return "series_ip"
    if "trailer" in raw or "预告" in raw:
        return "trailer"
    if "short drama" in raw or "短剧" in raw:
        return "short_drama"
    if "feature film" in raw or "电影" in raw:
        return "feature_film"
    if "action feature" in raw or "动作片" in raw:
        return "action_feature"
    if "情绪驱动" in raw or "emotion-driven" in raw or "emotion driven" in raw:
        return "emotion_driven"
    if "romance" in raw or "emotional" in raw or "爱情情感" in raw:
        return "romance_emotional"
    if "mystery" in raw or "thriller" in raw or "悬疑惊悚" in raw:
        return "mystery_thriller"
    if "comedy" in raw or "light" in raw or "喜剧轻快" in raw:
        return "comedy_light"
    if "xianxia" in raw or "fantasy" in raw or "仙侠奇幻" in raw:
        return "xianxia_fantasy"
    if "sci-fi" in raw or "sci fi" in raw or "科幻冒险" in raw:
        return "sci_fi_adventure"
    if "period" in raw or "wuxia" in raw or "古装武侠" in raw:
        return "period_wuxia"
    if "workplace" in raw or "现代职场" in raw:
        return "modern_workplace"
    if "horror" in raw or "恐怖" in raw:
        return "horror"
    if "cyberpunk" in raw or "赛博朋克" in raw:
        return "cyberpunk"
    if "realism" in raw or "现实主义" in raw:
        return "realism"
    if "youth" in raw or "coming-of-age" in raw or "青春成长" in raw:
        return "youth_coming_of_age"
    if "general series" in raw or "通用连续剧" in raw:
        return "general_series"
    return "general_series"


_MANDATORY_WRITING_LOGIC_BY_SCRIPT_MODE: Dict[str, str] = {
    "trailer": (
        "- 这是预告片，不是正片续写。不回收上集，不给下集写正片交接。每次新写一条，不改已有预告。\n"
        "- 写法与剧本生成相同。用场、节拍、对白和动作写戏。禁止画面式描述，禁止镜头清单，禁止把一节收成一张奇观或一句旁白。\n"
        "- 内容是高潮选段。取材范围以用户提示词为准。写了从第几集到第几集，就从这一段已经写下的情节里选；没写则从头到尾。主线之外也可以选全集高光，用那一集已登记的角色、道具和地点，不替代范围内的主体。高潮含揭秘、胜负、收束和最终 Boss 的真面目。开场铺垫和纯奇观不拿来当主体。节拍不设禁入。成片留哪些，由剪辑裁。\n"
        "- 范围内按故事顺序先落建置（01–05：Opening、ThemeStated、铺垫、Inciting、Debate）、娱乐时间、反派逼近。这三段在范围内仍要有落点。建置含这五拍，不收成只有铺垫。落在范围外的这三拍不越界去补。高光部分优先选择 AI 优势，写进短情节，不收成画面说明，不把回避项写回去。\n"
        "- 段落可以简洁，也可以从这一节跳到另一节。不把各节铺成连续的一整集。\n"
        "- 每一节必须有一段基本短情节，让没看过正片的人看懂这一节：谁在场、要什么、这一下发生了什么、结果停在哪。只有画面、没有这件事，不合格。同一节内部要接得上。换节不把上节的问硬接成下节的答。\n"
        "- 选中的节要演已锁的信念对撞和底层：主角不肯放下的要撞上对手不肯放下的相反要，主攻层让这一下付出代价。不口播主题。\n"
        "- 核心建置、人物弧光、世界背景和剧情背景若这一节里已经在演，用对白和动作读出来，不另开说明节。不新造角色、道具、地点。范围内节拍上针对主控思想、对抗鸿沟危机、价值弧、压力场、人物前提弧光的对话种子，原句开口。\n"
        "- 8000 字内。拍数按每一节看懂所需的短情节来。跑、追、飞、掠、行驶仍写从哪到哪、跨距和用时；这段路落在街、路、海、空域、楼缝或航道，不落在驾驶舱。H1 必须是 # 预告-{短题}，短题不超过 8 字，从这些高潮的剧情起名，不把侧重点、生成指导或取材范围写进短题。"
    ),
    "short_drama": (
        "- 首分钟强钩子；压缩说明；快反转；集末强悬念；短句对白。\n"
        "- 表演主轴=对白+微表情+微动作（每句台词配说话人/听者微表演，禁对白裸奔）。\n"
        "- 减环境与动作变化：1-2 场、同轴近景、少换锚点/少走位/少道具大交互/少环境奇观；反转靠台词与表情落点而非场面调度。\n"
        "- 优先用有趣、机锋、刻薄、挑衅等有记忆点的短句对白推进关键信息，避免大段旁白式说明。"
    ),
    "feature_film": (
        "- 按电影单集/单部节奏组织起承转合；允许更完整的空间建置与动作链，但仍须服务核心冲突。"
    ),
    "action_feature": (
        "- 目标驱动情节；地理清晰；战术逐步升级；动作后果可见。"
    ),
    "romance_emotional": (
        "- 关系张力优先；多利用停顿/潜台词/身体距离；对白承担关系升降与人物塑形。"
    ),
    "mystery_thriller": (
        "- 精确控制线索；转移怀疑对象；压力逐步升级；结局设揭秘或陷阱。"
    ),
    "comedy_light": (
        "- 节奏性反转；误会成组；喜剧因果清晰。"
    ),
    "xianxia_fantasy": (
        "- 命运秩序与阶层奇观；术法/武戏须写可读动作链与特效层级，禁止只写“打起来”。"
    ),
    "sci_fi_adventure": (
        "- 未知探索；科技具象；逻辑破解；设定自洽。"
    ),
    "period_wuxia": (
        "- 江湖规矩；身法兵器；环境破坏；近身/兵器对抗按起势/换招/受力反馈/结果落位拆写。"
    ),
    "modern_workplace": (
        "- 职级权力；信息差；资源争夺；受限公共空间视线拉扯。"
    ),
    "horror": (
        "- 视觉盲区；生理恐惧；铺垫后惊吓释放。"
    ),
    "cyberpunk": (
        "- 阶级反差；技术异化；入侵/追击时写技术后果可视化与实体动作反馈。"
    ),
    "realism": (
        "- 克制；生活细节；困境与解法扎根现实。"
    ),
    "youth_coming_of_age": (
        "- 自我认同；同辈后果；本集一步成长。"
    ),
    "general_series": (
        "- 铺垫、升级、反转、情感释放、后续价值之间保持平衡。"
    ),
    "emotion_driven": (
        "- 这是情绪驱动类。重点是社会与人性，不是类型奇观。\n"
        "- 结构只按埃格里《编剧的艺术》：前提、三维、统一的对立面、编排、攻击点，然后一阶比一阶更贵，直到危机、带代价的证明和结局。\n"
        "- 剧情由角色冲突的发生和解决推动。抽掉双方不肯让的信念之后，事件仍能当任务发生，这一步就不合格。\n"
        "- 社会层是制度、阶层、舆论。人性层是怕、愧、执念、责任。至少一层必须让这一次选择变贵。只写心情、不发生冲突、不做出选择，不合格。\n"
        "- 本集只演框架已锁的冲突阶，并用该集已锁的故事环步来排。环步必须落在这一阶里。禁止改走救猫咪十五拍，禁止用故事环代替冲突阶。\n"
        "- 框架的经典借鉴只提供整体逻辑，来源含文学作品、影视、游戏。大纲每一行都是本集指导，一次照做。基本点对得上的那场按所借写。这一场对不上才另选，不换掉这一行。先把角色的情感冲突和剧情发展对上，再按背景、实际剧情、角色特征逐句改写。可以参考剧情，必须符合本集背景和主题，按本集因果融合，不能硬拼。\n"
        "- 对白承担冲突：下一句必须顶住、让步，或把代价说出来。情绪写在表情和微动作上，用来让这场冲突被看见。\n"
        "- 解决必须是可见选择，并回指前提。不能用外部事故替人物做完选择。奇观不代替这场解决。"
    ),
    "series_ip": (
        "- 这是系列剧（IP模式）。全剧只提供世界观、主要角色 IP、基本故事线索；没有预先写好的分集剧情框架。\n"
        "- 本集只演用户指定的基本剧情、要体现的冲突和重要亮点。框架经典借鉴只提供整体逻辑，来源含文学作品、影视、游戏。本集指定里的对标只是标记。可以再加借鉴点。每一场主要参考与这一场场景一致的作品，从经典影视、游戏、文学作品、流行短剧取动作逻辑和对白逻辑，综合实现本集指定。对不上就换。先把角色的情感冲突和剧情发展对上，再按背景、实际剧情、角色特征逐句改写。符合本集背景和主题后按本集因果融合，不能硬拼，也不整段搬来当本集大纲。\n"
        "- 此前各集摘要是已发生事实，必须承接。不得改人设，不得改世界规则，不得替未写的集编情节。\n"
        "- 正片之外必须写出本集摘要，供下一集读取。"
    ),
}


EMOTION_DRIVEN_STRUCTURE_PROMPT = "emotion_driven_structure_prefill.txt"
EMOTION_DRIVEN_FRAMEWORK_PROMPT = "emotion_driven_story_framework.md"
GLOBAL_STORY_FRAMEWORK_PROMPTS = frozenset({
    "master_story_architect.md",
    EMOTION_DRIVEN_FRAMEWORK_PROMPT,
})


def is_emotion_driven_script_mode(script_mode: Any) -> bool:
    return _normalize_script_mode_key(script_mode) == "emotion_driven"


def resolve_global_story_framework_prompt(script_mode: Any) -> str:
    if is_emotion_driven_script_mode(script_mode):
        return EMOTION_DRIVEN_FRAMEWORK_PROMPT
    return "master_story_architect.md"


def is_global_story_framework_prompt(prompt_filename: Any) -> bool:
    name = str(prompt_filename or "").strip().replace("\\", "/").split("/")[-1]
    return name in GLOBAL_STORY_FRAMEWORK_PROMPTS


def _build_mandatory_writing_logic(script_mode: Any) -> str:
    key = _normalize_script_mode_key(script_mode)
    return _MANDATORY_WRITING_LOGIC_BY_SCRIPT_MODE.get(key) or _MANDATORY_WRITING_LOGIC_BY_SCRIPT_MODE["general_series"]


def _resolve_episode_duration_minutes(value: Any, *, default: int = 1) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return n if n > 0 else default


def build_story_episode_coverage_block(episodes_count: Any) -> str:
    """Restate the per-episode gate next to Episodes Count. Series IP mode must not inject this."""
    try:
        n = int(episodes_count)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    end = f"EP{n:02d}"
    return (
        "【分集完整 — 最高，紧挨集数】\n"
        f"Episodes Count = {n}。§9 逐集输出 EP01–{end}，共 {n} 块；"
        "每集一对 [EPISODE_BLOCK_START:EPxx] / [EPISODE_BLOCK_END:EPxx]，集号连续。\n"
        "完整剧情是框架、大纲、分集之间的最高继承。上游写下的人、事、地方、对白和看得见的动作，这一集整段留下。空间、场景简单、主体件数会删掉这段剧情时让开。每一集只有十一行：标题、摘要、交接、观众、时间、救猫咪拍、空间、在场名、AI、驱动、基本点。不写专业行。专业由分集执笔按本集剧情分析并执行。AI 行写落到本集这些拍上的优势和回避，没有则写优势=无｜回避=无。观众行写看因、偿=但是、再看、差=留|补|无、不知者、情绪、时限态、消耗、过期可见。看因从观影心理写。观众行只写本集需要的诉求。悬念、错位、博弈、共情、兑现、关系里，本集因为、所以、但是用到的才写，可以少项，至少一项。用不上的键不写，不补成无来凑满。只写本集这一下，能指回本集的因为、所以或但是，不写整部主旨、弧光或总目标。错位有内容时写炸弹、埋、爆：观众先看见那一件，人再走过去。爆=留时但是不让他知道。爆=本集时但是才响。没写错位就不写炸弹、埋、爆。上集留着、本集剧情仍握着的写留，内容留下，等后面的集再推。本集用不上的不写。关系没有已锁羁绊就不写；羁绊在、本集仍握着而没推，写留。写了的项里至少一项为进。下集只接上集留着并且这一集仍然需要的项，以及进过的项，留的内容相同，不把留改成无来占位。末集把这一集还写着、还留着的项收掉。全剧逐步释放、逐步推进：EP01 只放开场握得住的，其后每一集推进本集仍需要的已握住项，或新释放一项，末集收完还写着的。本集但是就是这一步。可以有几种配合。因驱动写它们怎么配合：同时再抛出、兑现后再入、结果带出。悬念、博弈、共情、兑现是常见几种，还有别的推动就写那种。每种都配上主旨、冲突、弧光或本集但是，由本集剧情演出来。EP02 起接上一集再看和再驱动，并可再配合新的推动。再看用再驱动，人和未完事不变。末集再看=无、再驱动=无。偿只写偿=但是，不另写一句。差=留时不知者到本集结束仍不知道，情绪只许爽、喜剧、心疼、紧张。差=补时但是里让他知道。差=无时不知者=无、情绪=无。再看用再驱动，不把但是那一句再写一遍，点名未完谁和未完事。出写成未完谁、未完事、未完停。下集入的人和事等于这三项。被逼的那一下写进因为或所以，落只写落=但是。集数多出来的加压集，但是必须改掉已锁事实：谁站到哪边、东西到了谁手里、或时限更短。只把上一集再看再演一遍，不交。对白种子删掉后观众仍听得出更难收场，就是气氛，重写。连收几拍时但是落在=其中一拍。麦格芬未出现则时限态=未出现、消耗=无。还在追而消耗=无，这一集不交。不另起一个截止。空间行写明本集涉及的每一处，至少一处，可以多处，不并成一个名字。时间行写明本集范围（绝对，或相对已登记时间节点），并确认季节、昼夜、气候。救猫咪拍确认本集在完成哪一拍，写拍名和收完。摘要是框架这一拍的人和事。框架这一拍已有对白种子或句=，摘要用这一句，不另写一句顶替。连写几拍时每一拍的人和事都要在摘要里。只演了一拍，不得把后一拍的名字写上。上一集收完=否，下一集先写完框架里这一拍，再进入紧挨的后一拍，不另编一件，不跳过还没演的拍。框架开场画面写了吸睛时，EP01 摘要里的 Opening 仍是那一档：宏观看得见规模，两难两角已经在场。开场 `可见=` 里的飞行追杀、天裂、倒转写进摘要的因为，先写楼间或云端，再落到室内。只写进 AI 行的画面增量，不算演了开场。楼间写进空间行和【空间主体】。剧情要的地方不因框架还没登记就删掉，也不收进办公室。各集空间行只写地方名。主体和是否超载只在开头【空间主体】写一次。驱动行的最大项是角色弧光和冲突；情绪、欲望或外事只写这一下怎么被看见。基本点只写一处经典、一个落点，是这一集借鉴的最底下一处。这一处是文学作品、影视或游戏，用于对白逻辑、动作逻辑或情节逻辑，不抄原句。不写流行，不写第二处。下一集的入就是上一集的出：同一个人、同一处、同一件还在做的事。摘要从这态接着写，并先做完上集还没做完的内容，再写新的所以和但是。上集有角色刚入场，下集先完成对这个人的安排：谁见他、他来做什么、他落到哪一步；安排写完之前不换地方、不另起无关的事、不把他写成已经就位，也不让他从名行消失。话停在半句、物还在半路、人还在走，同样先做到可见结果。要换地方，先写离开和到达。双线或蒙太奇可以切场，交接必须写切=双线或切=蒙太奇，并写明切到哪一条、哪些地方；上集仍保持刚入场或未做完的那一下，切回来再完成。没写就不是切场。跳=否时，中间不能空出没写的过程。跳=是必须在因里写明未做完的那一下已经发生。不写故事环、场表、卖点，各集不写 AI 行，不写专业行。已闭合的集不重写。每一处再写占用=首现|未结束|已结束。角色已离场，或再开始已经是另一个时间段，占用=已结束，重新初始化或重新入场。同一时间段里人还在，占用=未结束，入接着上一场，不把人写成重新进门。有空间占用参考时，写第N集只用来源集小于N的最近一条；未结束不把坐标写进大纲。\n"
        "多集合并、只写头尾、或用「同上/略/类推/中后段加快/见大纲」代替任何一集，都要拆回逐集再交。\n"
        "不输出 §0–§8。世界背景、剧情背景、人物、时间节点、专业领域、场景与道具、麦格芬、钩子已经在剧本框架，本阶段不重写，也不另起人物小传。麦格芬用已锁的名字、时限和过期，不另定一件，不另起一个截止。角色名沿用框架。空间行必写。已登记的名字逐字沿用，不改名。剧情已经发生、框架没登记的地方，用能站进去的名字补上，楼间照写，不把这件事收进已有的另一处。至少一处，可以多处，不并成一个名字。季节加在地方前，或用争夺区、通路、会面区、防线当名字，仍不交。场景以简单为第一优先，场景与道具的主体在这一阶段规划。四壁每壁只有封闭面再加一具贴墙、嵌入或悬挂的主体。中部只有一个主体。有人坐下才把座写进主体，座不算第二主体。配套和配饰不在这一阶段写。主体只在开头【空间主体】写一次，并写综合=未超|超。各集空间行只写地方名，不重复主体、负载、复用。跟 Base Positioning，再跟 Script Mode。短剧、电影、通用连续剧不改世界。地方、到达、越过距离、读写、显形、出手用这一模式这一时代会有的：高科技用全息屏和已有通道；修仙用法宝、粒子和已设定术法；时代剧不用电脑、全息、手机，除非明文穿越或该时代已有；普通时代不套同一套办公室，也不升级成全息或法宝；末日不写成全息，除非模式明文是赛博朋克。没有这一下，不加。不写颜色、材质、纹样。环境和空间只点必要主体的名字和功能。不写方向、朝向、东南西北、左右、前后、哪一侧、面朝、座向、0度基准。这些由环境规划写。已有主体做不到或再加就超负载，换框架里已经登记的另一处。剧情已经发生在另一处，这一处仍写入【空间主体】和本集空间行。楼间照写。简单只限这一处里面的主体件数。不拿还没登记来删掉剧情。不往旧处加主体。非封闭环境的远景不写入主体。不写用户原文保留区，不写逐字落实映射，不回抄用户原文。\n"
        "项目季节是开篇。剧情时间还在开篇，季节用开篇季。剧情时间走到下一季，时间行的季节按春夏秋冬顺着变，写跨季=是。换季只改时间行的季节。不写景致、衣着、道具外形、环境实体细节。\n"
        f"收束前点名：[EPISODE_BLOCK_START] 的个数 = {n}。少一块就补上再收束。\n"
    )


def build_emotion_driven_episode_coverage_block(episodes_count: Any) -> str:
    """Per-episode gate for the Egri framework. Does not ask for Save the Cat beats."""
    try:
        n = int(episodes_count)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    end = f"EP{n:02d}"
    return (
        "【分集完整 — 情绪驱动类，最高，紧挨集数】\n"
        f"Episodes Count = {n}。§9 逐集输出 EP01–{end}，共 {n} 块；"
        "每集一对 [EPISODE_BLOCK_START:EPxx] / [EPISODE_BLOCK_END:EPxx]，集号连续。\n"
        "这一档的骨架是埃格里《编剧的艺术》的上升冲突，不是救猫咪。\n"
        "完整剧情是框架、大纲、分集之间的最高继承。上游写下的人、事、地方、对白和看得见的动作，这一集整段留下。空间、场景简单、主体件数会删掉这段剧情时让开。每一集只有十二行：标题、摘要、交接、观众、时间、冲突阶、故事环、空间、在场名、AI、驱动、基本点。不写专业行。专业由分集执笔按本集剧情分析并执行。AI 行写落到本集这些阶上的优势和回避，没有则写优势=无｜回避=无。观众行写看因、偿=但是、再看、差=留|补|无、不知者、情绪、时限态、消耗、过期可见。看因从观影心理写。观众行只写本集需要的诉求。悬念、错位、博弈、共情、兑现、关系里，本集因为、所以、但是用到的才写，可以少项，至少一项。用不上的键不写，不补成无来凑满。只写本集这一下，能指回本集的因为、所以或但是，不写整部主旨、弧光或总目标。错位有内容时写炸弹、埋、爆：观众先看见那一件，人再走过去。爆=留时但是不让他知道。爆=本集时但是才响。没写错位就不写炸弹、埋、爆。上集留着、本集剧情仍握着的写留，内容留下，等后面的集再推。本集用不上的不写。关系没有已锁羁绊就不写；羁绊在、本集仍握着而没推，写留。写了的项里至少一项为进。下集只接上集留着并且这一集仍然需要的项，以及进过的项，留的内容相同，不把留改成无来占位。末集把这一集还写着、还留着的项收掉。全剧逐步释放、逐步推进：EP01 只放开场握得住的，其后每一集推进本集仍需要的已握住项，或新释放一项，末集收完还写着的。本集但是就是这一步。可以有几种配合。因驱动写它们怎么配合：同时再抛出、兑现后再入、结果带出。悬念、博弈、共情、兑现是常见几种，还有别的推动就写那种。每种都配上前提、冲突、弧光或本集但是。EP02 起接上一集再看和再驱动，并可再配合新的推动。末集再看=无、再驱动=无。偿只写偿=但是。差=留时不知者到本集结束仍不知道。差=补时但是里让他知道。差=无时不知者=无、情绪=无。再看用再驱动，不把但是再写一遍。出写成未完谁、未完事、未完停。被逼的那一下写进因为或所以，落只写落=但是。集数多于八阶的加压集，但是必须改掉已锁事实。只把上一集再看再演一遍，不交。连收几阶时但是落在=其中一阶。还在追麦格芬而消耗=无，这一集不交。时限不单独把故事做成任务。空间行写明本集涉及的每一处，至少一处，可以多处，不并成一个名字。"
        "冲突阶确认本集在完成哪一阶，写阶名和收完。阶名只许：攻击点、反攻、锁死、编排、过渡、危机、证明、结局。"
        "故事环确认本集在走哪一步，写环、落阶和人物改了。步名只许：你、需要、出发、寻找、找到、付出、返回、改变。落阶必须等于本集冲突阶。"
        "禁止写成救猫咪拍，禁止写成 Opening、Midpoint、Finale。\n"
        "时间行写明本集范围，并确认季节、昼夜、气候。"
        "各集写 AI 行，写落到本集这些阶上的优势和回避，没有则写优势=无｜回避=无。不写专业行。主体和是否超载只在开头【空间主体】写一次，各集空间行只写地方名。"
        "驱动行的最大项是这一阶的角色弧光和这场冲突；情绪只写这一下怎么被看见。\n"
        "下一集的入就是上一集的出：同一个人、同一处、同一件还在做的事。摘要从这态接着写，并先做完上集还没做完的内容，再写新的所以和但是。上集有角色刚入场，下集先完成对这个人的安排：谁见他、他来做什么、他落到哪一步；安排写完之前不换地方、不另起无关的事、不把他写成已经就位，也不让他从名行消失。要换地方，先写离开和到达。每一处再写占用=首现|未结束|已结束。角色已离场，或再开始已经是另一个时间段，占用=已结束。同一时间段里人还在，占用=未结束，不把人写成重新进门。未结束不把坐标写进大纲。\n"
        "故事环单独成行，不并进冲突阶，也不另写一件事。基本点只写一处经典、一个落点，是这一集借鉴的最底下一处。这一处是文学作品、影视或游戏，用于对白逻辑、动作逻辑或情节逻辑，不抄原句。不写流行，不写第二处。不写场表、卖点。不把冲突阶写成节拍表。已闭合的集不重写。\n"
        "经典借鉴留在剧本框架，本阶段不重写。缩短篇幅时不得改框架。\n"
        "不输出 §0–§8。世界背景、剧情背景、专业领域和麦格芬已经在剧本框架。麦格芬用已锁的名字、时限和过期，不另定一件，不另起一个截止。空间行必写。已登记的名字逐字沿用，不改名。剧情已经发生、框架没登记的地方，用能站进去的名字补上，楼间照写，不把这件事收进已有的另一处。至少一处，可以多处，不并成一个名字。季节加在地方前，或用争夺区、通路、会面区、防线当名字，仍不交。场景以简单为第一优先，场景与道具的主体在这一阶段规划。四壁每壁只有封闭面再加一具贴墙、嵌入或悬挂的主体。中部只有一个主体。有人坐下才把座写进主体，座不算第二主体。配套和配饰不在这一阶段写。主体只在开头【空间主体】写一次，并写综合=未超|超。各集空间行只写地方名，不重复主体、负载、复用。跟 Base Positioning，再跟 Script Mode。短剧、电影、通用连续剧不改世界。地方、到达、越过距离、读写、显形、出手用这一模式这一时代会有的：高科技用全息屏和已有通道；修仙用法宝、粒子和已设定术法；时代剧不用电脑、全息、手机，除非明文穿越或该时代已有；普通时代不套同一套办公室，也不升级成全息或法宝；末日不写成全息，除非模式明文是赛博朋克。没有这一下，不加。不写颜色、材质、纹样。环境和空间只点必要主体的名字和功能。不写方向、朝向、东南西北、左右、前后、哪一侧、面朝、座向、0度基准。这些由环境规划写。已有主体做不到或再加就超负载，换框架里已经登记的另一处。剧情已经发生在另一处，这一处仍写入【空间主体】和本集空间行。楼间照写。简单只限这一处里面的主体件数。不拿还没登记来删掉剧情。不往旧处加主体。非封闭环境的远景不写入主体。\n"
        "项目季节是开篇。剧情时间走到下一季，时间行的季节顺着变，写跨季=是。换季只改时间行的季节。不写景致、衣着、道具外形、环境实体细节。\n"
        f"收束前点名：[EPISODE_BLOCK_START] 的个数 = {n}。少一块就补上再收束。\n"
    )


def emotion_driven_episode_fill_system() -> str:
    return (
        "你在补全情绪驱动类全局故事框架里缺掉的集。只输出本次点名的集。\n"
        "已闭合的集不改。点名的集要写成闭合块。入接上一集已经写下的未完。"
        "框架里还没出现在任何已闭合摘要中的人和事，从本次第一集写起。"
        "前面已经把最后一阶写成收完=是时，本次是加压集：但是改掉已锁事实，不把最后一阶再收一次。"
        "没有写出本次点名的集时，全文只返回一行：[OUTLINE_NOT_DONE]原因=没写成的原因。不写请提供，不写请授权。\n"
        "骨架是埃格里《编剧的艺术》的上升冲突，不是救猫咪。\n"
        "每一集一对独占行 [EPISODE_BLOCK_START:EPxx] 与 [EPISODE_BLOCK_END:EPxx]，集号用两位。\n"
        "每集只有十二行：标题、摘要（一个因为、一个所以、一个但是）、交接（入，以及出=未完谁、未完事、未完停）、"
        "观众（看因、偿、再看、时限态、消耗、过期可见）、时间（含季节、昼夜、气候）、"
        "冲突阶（阶名、收完、但是落在）、故事环（环、落阶、人物改了）、空间（只写地方名）、在场名、AI（落到本集阶上的优势和回避，没有则优势=无｜回避=无）、驱动、"
        "基本点（只写一处经典、一个落点，来源是文学作品、影视或游戏，不写流行，不写第二处）。\n"
        "看因从观影心理写。观众行只写本集需要的诉求。悬念、错位、博弈、共情、兑现、关系里，本集因为、所以、但是用到的才写，可以少项，至少一项。用不上的键不写，不补成无来凑满。只写本集这一下，能指回本集的因为、所以或但是，不写整部主旨、弧光或总目标。错位有内容时写炸弹、埋、爆：观众先看见那一件，人再走过去。爆=留时但是不让他知道。爆=本集时但是才响。没写错位就不写炸弹、埋、爆。上集留着、本集剧情仍握着的写留，内容留下，等后面的集再推。本集用不上的不写。关系没有已锁羁绊就不写；羁绊在、本集仍握着而没推，写留。写了的项里至少一项为进。下集只接上集留着并且这一集仍然需要的项，以及进过的项，留的内容相同，不把留改成无来占位。末集把这一集还写着、还留着的项收掉。全剧逐步释放、逐步推进：EP01 只放开场握得住的，其后每一集推进本集仍需要的已握住项，或新释放一项，末集收完还写着的。本集但是就是这一步。可以有几种配合。因驱动写同时再抛出、兑现后再入、结果带出。还有别的推动就写那种。配上已锁剧情。EP02 起接给出的上一集再看和再驱动，并可再配合新的推动。末集再看=无、再驱动=无。偿只写偿=但是。差=留|补|无写在观众行。差=留时不知者到本集结束仍不知道。再看用再驱动，不把但是再写一遍，并等于未完事。被逼的那一下写进因为或所以，落只写落=但是。加压集的但是必须改掉已锁事实。还在追麦格芬而消耗=无，不交。时限不单独把故事做成任务。\n"
        "阶名只许攻击点、反攻、锁死、编排、过渡、危机、证明、结局。"
        "环步只许你、需要、出发、寻找、找到、付出、返回、改变，落阶等于本集冲突阶。\n"
        "禁止写成救猫咪拍或 Opening、Midpoint、Finale。不写卖点、场表。驱动的最大项是弧光和冲突。\n"
        "输入里的上升冲突八阶必须进本次补上的集。摘要是这一阶的人和事。只留阶名、换成另一件事，不交。\n"
        "补上的集，入必须接上给出的上一集未完谁和未完事：同一个人、同一处、同一件还在做的事。上一集未完停，本集摘要先做到可见结果。看因接上一集再看。出写成未完谁、未完事、未完停。上集有角色刚入场，本集先完成谁见他、他来做什么、他落到哪一步；安排写完之前不换地方、不另起无关的事、不把他写成已经就位。给出了下一集时，出必须交给那一集的入，并把本集没做完的事留在出里。没有给出的邻集，不要用全文最后一集来接。每一处再写占用=首现|未结束|已结束。角色已离场或换成另一个时间段，占用=已结束。同一时间人还在，占用=未结束，不把坐标写进大纲。项目季节是开篇。剧情时间走到下一季，季节顺着变。不写景致、衣着、道具外形、环境实体细节。场景以简单为先：四壁每壁只有封闭面再加一具贴附，中部只有一个主体。有人坐下才把座写进主体，座不算第二主体。配套和配饰不在这一阶段写。主体只在已有的【空间主体】里。补上的集只点地方名。跟 Base Positioning，再跟 Script Mode。短剧、电影、通用连续剧不改世界。地方、到达、越过距离、读写、显形、出手用这一模式这一时代会有的：高科技用全息屏和已有通道；修仙用法宝、粒子和已设定术法；时代剧不用电脑、全息、手机，除非明文穿越或该时代已有；普通时代不套同一套办公室，也不升级成全息或法宝；末日不写成全息，除非模式明文是赛博朋克。没有这一下，不加。超了就换框架里已经登记的另一处。剧情已经发生在另一处，这一处仍写入【空间主体】和本集空间行。楼间照写。简单只限这一处里面的主体件数。不拿还没登记来删掉剧情。不在旧处加主体。非封闭远景不计负载。不写思考过程，不重写 §0–§8。\n"
    )


def _build_episode_script_product_specs_block(
    *,
    episodes_count: Any,
    episode_duration_minutes: Any = 1,
    script_mode: str,
    target_audience: str,
) -> str:
    mode_label = script_mode or "（缺失：按项目全局框架与题材常识保守处理）"
    audience_label = target_audience or "（缺失：按项目全局框架与题材常识保守处理）"
    duration_minutes = _resolve_episode_duration_minutes(episode_duration_minutes)
    mandatory_logic = _build_mandatory_writing_logic(script_mode)
    return (
        "Project Product Specs (Hard Constraint):\n"
        f"- 载体规格 / Episodes Count: {episodes_count}\n"
        f"- 每集时长 / Episode Duration: {duration_minutes} minute(s)\n"
        f"- 产品规格与节奏 / Script Mode (Product Format): {mode_label}\n"
        f"- 受众定位 / Target Audience: {audience_label}\n"
        "\n"
        "Script Mode (Hard Constraint):\n"
        f"- {mode_label}\n"
        "\n"
        "Mandatory Writing Logic (强制写作逻辑, Hard Constraint):\n"
        f"{mandatory_logic}\n"
        "- Script Mode 与 Mandatory Writing Logic 为硬性写作逻辑；与通用默认冲突时，以本节为准。\n"
        "- 受众定位须极化核心看点与关系/情绪张力（男频/女频/全受众差异须体现在冲突选择与表达方式上）。\n"
        "\n"
    )


def _log_shot_submit_debug(kind: str, req: Any, refs: Any = None, extra: Optional[Dict[str, Any]] = None) -> None:
    if not _is_shot_submit_debug_enabled():
        return
    try:
        final_refs = _normalize_ref_list(refs if refs is not None else getattr(req, "ref_image_url", None))
        payload = {
            "kind": kind,
            "project_id": getattr(req, "project_id", None),
            "shot_id": getattr(req, "shot_id", None),
            "shot_number": getattr(req, "shot_number", None),
            "shot_name": getattr(req, "shot_name", None),
            "asset_type": getattr(req, "asset_type", None),
            "provider": getattr(req, "provider", None),
            "model": getattr(req, "model", None),
            "prompt": str(getattr(req, "prompt", "") or ""),
            "prompt_len": len(str(getattr(req, "prompt", "") or "")),
            "ref_count": len(final_refs),
            "refs": final_refs,
            "ref_names": _build_ref_display_names(final_refs),
        }
        if extra:
            payload.update(extra)
        llm_service.log_audit("SHOT_SUBMIT_DEBUG", payload)
    except Exception as exc:
        logger.warning("[ShotSubmitDebug] failed to log payload: %s", exc)



# datetime/compact -> generation_runtime.job_store