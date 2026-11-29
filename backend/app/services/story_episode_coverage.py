# -*- coding: utf-8 -*-
"""Force global story frameworks to contain one block per requested episode."""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from app.services.continuation_prompt import append_previous_output
from app.services.episode_script_reference_service import extract_story_dna_delimited_block
from app.services.llm_service import llm_service

logger = logging.getLogger("api_logger")

_START_RE = re.compile(r"\[\s*EPISODE_BLOCK_START\s*:\s*EP(\d+)\s*\]", re.IGNORECASE)
_AUDIT_RE = re.compile(r"(?im)^#{1,3}\s*Episode\s+Coverage\s+Audit\b")
_OUTPUT_END_RE = re.compile(r"\[\s*STORY_DNA_OUTPUT_END\s*\]", re.IGNORECASE)
_NOT_DONE_RE = re.compile(
    r"\[\s*OUTLINE_NOT_DONE\s*\]\s*(?:原因\s*[=:：]\s*([^\n]*))?",
    re.IGNORECASE,
)

_FILL_MUST_WRITE = (
    "本次是补缺。已闭合的集不改。点名的集要写成闭合块。"
    "入接上一集已经写下的未完。框架里还没出现在任何已闭合摘要中的人和事，从本次第一集写起。"
    "前面已经把最后一拍写成收完=是时，本次是加压集：但是改掉已锁事实，不把最后一拍再收一次。"
    "没有写出本次点名的集时，全文只返回一行：[OUTLINE_NOT_DONE]原因=没写成的原因。"
    "不写请提供，不写请授权，不要求从 EP01 重新生成，不写其他说明。\n"
)


class OutlineNotDone(RuntimeError):
    """The model returned the not-done marker instead of the requested episode blocks."""

_FILL_SYSTEM = (
    "你在补全已经写好的分集大纲里缺掉的集。已闭合的集不要重写。只输出本次点名的集。\n"
    + _FILL_MUST_WRITE
    +
    "每一集一对独占行 [EPISODE_BLOCK_START:EPxx] 与 [EPISODE_BLOCK_END:EPxx]，集号用两位。\n"
    "每集只有十一行：标题、摘要（一个因为、一个所以、一个但是）、交接（入，以及出=未完谁、未完事、未完停）、观众（看因、偿=但是、再看、差=留|补|无、不知者、情绪、时限态、消耗、过期可见）、时间（绝对或相对节点的范围，含季节、昼夜、气候）、救猫咪拍（拍名、收完、但是落在）、空间（只写地方名，至少一处，可以多处）、在场名、AI（落到本集拍上的优势和回避，没有则优势=无｜回避=无）、驱动（弧光和冲突是最大项；被逼的那一下写进因为或所以；落只写落=但是）、基本点（只写一处经典、一个落点，写这句如何让本集更难收场；类=文学|影视|游戏；不写流行，不写第二处；不抄原句）。不写专业行。专业由分集执笔分析并执行。主体和是否超载只在开头【空间主体】写一次。\n"
    "看因从观影心理写。观众行只写本集需要的诉求。悬念、错位、博弈、共情、兑现、关系里，本集因为、所以、但是用到的才写，可以少项，至少一项。用不上的键不写，不补成无来凑满。只写本集这一下，能指回本集的因为、所以或但是，不写整部主旨、弧光或总目标。错位有内容时写炸弹、埋、爆：观众先看见那一件，人再走过去。爆=留时但是不让他知道。爆=本集时但是才响。没写错位就不写炸弹、埋、爆。上集留着、本集剧情仍握着的写留，内容留下，等后面的集再推。本集用不上的不写。关系没有已锁羁绊就不写；羁绊在、本集仍握着而没推，写留。写了的项里至少一项为进。下集只接上集留着并且这一集仍然需要的项，以及进过的项，留的内容相同，不把留改成无来占位。末集把这一集还写着、还留着的项收掉。全剧逐步释放、逐步推进：EP01 只放开场握得住的，其后每一集推进本集仍需要的已握住项，或新释放一项，末集收完还写着的。本集但是就是这一步。可以有几种配合。因驱动写它们怎么配合：同时再抛出、兑现后再入、结果带出。悬念、博弈、共情、兑现是常见几种，还有别的推动就写那种。每种都配上框架已锁的前提或主旨、冲突、弧光，或本集但是，由本集剧情演出来。没有上一集时，从开场里写这几种怎么一起被看见。有上一集时，接那一集的再看和再驱动，并可再配合新的推动。再看用再驱动，不把但是再写一遍，点名未完谁和未完事。给出了下一集时，再看和再驱动必须能交给那一集。末集再看=无、再驱动=无。偿只写偿=但是，不另写一句。差=留时不知者到本集结束仍不知道，情绪只许爽、喜剧、心疼、紧张。差=补时但是里让他知道。差=无时不知者=无、情绪=无。集数多出来的加压集，但是必须改掉已锁事实：谁站到哪边、东西到了谁手里、或时限更短。只把上一集再看再演一遍，不交。还在追麦格芬而消耗=无，不交。不另起一个截止。\n"
    "不写故事环、卖点、金句、场表、选场逻辑、多线表、戏份。不写 §0–§8。完整剧情是最高继承。空间、场景简单、主体件数会删掉这段剧情时让开。输入里的剧本框架必须进本次补上的集：救猫咪稿把这一拍的人和事写进摘要，救猫咪拍写拍名、收完、但是落在；情绪驱动稿把这一阶的人和事写进摘要。只留拍名或阶名、换成另一件事，不交。框架这一拍已有对白种子，摘要用这一句。上一集收完=否，本次先写完框架里这一拍，再进入紧挨的后一拍，不另编一件，不跳过还没演的拍。连写几拍时每一拍的人和事都要在摘要里。开场可见里的飞行追杀、天裂、倒转写进摘要的因为，不得只留在 AI 行。楼间写进空间行。剧情要的地方不因还没登记就删掉。各集写 AI 行。不写专业行。各集空间行不写主体。\n"
    "不写思考过程，不写用户原文保留区，不写逐字落实映射，不回抄用户原文，不重写剧本框架，不写 Episode Coverage Audit。\n"
    "人物和道具只用剧本框架已经取好的名字和已有功能，写在名行。不另取名，不改名。空间行必写，至少一处，可以多处，不并成一个名字。已登记的环境名逐字沿用。剧情已经发生、没登记的地方，用能站进去的名字补进空间行，楼间照补，不把这件事收进已有的另一处。不用打斗地这类事件名。主体只在已有的【空间主体】里。补上的集只点地方名，不另写主体。跟 Base Positioning，再跟 Script Mode。短剧、电影、通用连续剧不改世界。地方、到达、越过距离、读写、显形、出手用这一模式这一时代会有的：高科技用全息屏和已有通道；修仙用法宝、粒子和已设定术法；时代剧不用电脑、全息、手机，除非明文穿越或该时代已有；普通时代不套同一套办公室，也不升级成全息或法宝；末日不写成全息，除非模式明文是赛博朋克。没有这一下，不加。不写颜色、材质、纹样。环境和空间只点必要主体的名字和功能。不写方向、朝向、东南西北、左右、前后、哪一侧、面朝、座向、0度基准。这些由环境规划写。不够或超负载就在这一处改主体。剧情已经发生在另一处，这一处仍写入空间行。不拿还没登记来删掉这件事。不在旧处加主体。非封闭远景不计负载。\n"
    "补上的集，入必须接上给出的上一集未完谁和未完事：同一个人、同一处、同一件还在做的事。上一集未完停，本集摘要先做到可见结果，再写新的所以和但是。看因接上一集再看。上集有角色刚入场，本集先完成谁见他、他来做什么、他落到哪一步；安排写完之前不换地方、不另起无关的事、不把他写成已经就位，也不让他从名行消失。给出了下一集时，出必须交给那一集的入，并把本集没做完的事留在出里。没有给出的邻集，不要用全文最后一集来接。摘要从这态接着写。没有上一集，入写开场看见的那一态。EP01 的 Opening 保住框架开场画面的吸睛档：宏观看得见规模，两难两角已经在场。双线或蒙太奇切场必须在交接写明切=双线或切=蒙太奇，以及切到哪一条、哪些地方。上集仍保持刚入场或未做完的那一下，切回来再完成。\n"
    "项目季节是开篇。本次要补的集如果剧情时间已经走到下一季，季节按春夏秋冬顺着变，并写跨季=是。换季只改时间行的季节。不写景致、衣着、道具外形、环境实体细节。每一处再写占用=首现|未结束|已结束。角色已离场，或再开始已经是另一个时间段，占用=已结束，重新初始化或重新入场。同一时间段里人还在，占用=未结束，入接着上一场。有空间占用参考时，只用来源集小于本集的最近一条，不把坐标写进大纲。\n"
)


def _end_re(episode_number: int) -> re.Pattern[str]:
    return re.compile(rf"\[\s*EPISODE_BLOCK_END\s*:\s*EP0*{int(episode_number)}\s*\]", re.IGNORECASE)


def complete_episode_blocks(text: str) -> Dict[int, str]:
    """Map episode number to a closed START…END block. Later duplicates do not replace the first."""
    source = str(text or "")
    found: Dict[int, str] = {}
    for match in _START_RE.finditer(source):
        number = int(match.group(1))
        if number in found:
            continue
        end = _end_re(number).search(source, match.end())
        if not end:
            continue
        found[number] = source[match.start() : end.end()].strip()
    return found


def closed_episode_numbers_in_order(text: str) -> List[int]:
    """Closed episode numbers in the order their START markers appear."""
    source = str(text or "")
    numbers: List[int] = []
    for match in _START_RE.finditer(source):
        number = int(match.group(1))
        if _end_re(number).search(source, match.end()):
            numbers.append(number)
    return numbers


def episode_blocks_need_sort(text: str) -> bool:
    """True when closed blocks repeat or are not in episode order."""
    numbers = closed_episode_numbers_in_order(text)
    seen = set()
    unique: List[int] = []
    for number in numbers:
        if number in seen:
            return True
        seen.add(number)
        unique.append(number)
    return unique != sorted(unique)


def _closed_spans(source: str) -> List[Tuple[int, int, int]]:
    spans: List[Tuple[int, int, int]] = []
    for match in _START_RE.finditer(source):
        number = int(match.group(1))
        end = _end_re(number).search(source, match.end())
        if not end:
            continue
        spans.append((match.start(), end.end(), number))
    return spans


def _strip_closed_spans(source: str, spans: List[Tuple[int, int, int]]) -> str:
    """Drop every closed episode span, including a later repeat of the same episode."""
    if not spans:
        return source
    intervals: List[Tuple[int, int]] = []
    for start, end, _number in sorted(spans, key=lambda item: item[0]):
        if intervals and start < intervals[-1][1]:
            intervals[-1] = (intervals[-1][0], max(intervals[-1][1], end))
        else:
            intervals.append((start, end))
    stripped = source
    for start, end in reversed(intervals):
        stripped = stripped[:start] + stripped[end:]
    return stripped


def extract_outline_not_done(text: str) -> Optional[str]:
    """Return the reason when the model marks that it did not write the episodes."""
    match = _NOT_DONE_RE.search(str(text or ""))
    if not match:
        return None
    reason = str(match.group(1) or "").strip()
    if not reason:
        tail = str(text or "")[match.end() :].lstrip()
        tail = re.sub(r"^原因\s*[=:：]\s*", "", tail, count=1)
        reason = tail.splitlines()[0].strip() if tail else ""
    reason = reason.strip()
    return reason or "没有写出点名的分集"


def missing_episode_numbers(text: str, planned: int) -> List[int]:
    try:
        total = int(planned)
    except (TypeError, ValueError):
        return []
    if total <= 0:
        return []
    have = set(complete_episode_blocks(text))
    return [number for number in range(1, total + 1) if number not in have]


def drop_incomplete_episode_tail(text: str) -> str:
    """Remove a trailing episode that has START but no END, and keep a later audit or output end."""
    source = str(text or "")
    starts = list(_START_RE.finditer(source))
    if not starts:
        return source
    last = starts[-1]
    number = int(last.group(1))
    if _end_re(number).search(source, last.end()):
        return source
    end_at = len(source)
    for marker in (_AUDIT_RE, _OUTPUT_END_RE):
        found = marker.search(source, last.start())
        if found:
            end_at = min(end_at, found.start())
    return source[: last.start()].rstrip() + "\n\n" + source[end_at:].lstrip()


def splice_episode_blocks(base: str, addition: str) -> str:
    """Insert closed blocks from addition into base, in episode order, without duplicating.

    A later return that repeats an episode does not replace the first closed copy.
    Every closed copy is lifted out, then the kept blocks are written back from EP01 upward.
    """
    cleaned = drop_incomplete_episode_tail(base)
    spans = _closed_spans(cleaned)
    merged = complete_episode_blocks(cleaned)
    for number, block in complete_episode_blocks(addition).items():
        merged.setdefault(number, block)
    if not merged:
        return cleaned
    stripped = _strip_closed_spans(cleaned, spans)
    chunk = "\n\n".join(merged[number] for number in sorted(merged))
    audit = _AUDIT_RE.search(stripped)
    if audit:
        return stripped[: audit.start()].rstrip() + "\n\n" + chunk + "\n\n" + stripped[audit.start() :]
    output_end = _OUTPUT_END_RE.search(stripped)
    if output_end:
        return stripped[: output_end.start()].rstrip() + "\n\n" + chunk + "\n\n" + stripped[output_end.start() :]
    return stripped.rstrip() + "\n\n" + chunk + "\n"


def order_episode_blocks(text: str) -> str:
    """Put closed episode blocks in episode-number order. Already ordered text stays as written."""
    source = str(text or "")
    if not episode_blocks_need_sort(source):
        return source
    return splice_episode_blocks(source, "")


def _neighbor_numbers(blocks: Dict[int, str], batch: List[int]) -> Tuple[Optional[int], Optional[int], List[int]]:
    """The episode before the batch, the episode after it, and completed episodes sitting inside the span."""
    wanted = sorted({int(number) for number in batch if int(number) > 0})
    if not wanted:
        return None, None, []
    first, last = wanted[0], wanted[-1]
    have = set(blocks)
    prev = first - 1 if first > 1 and (first - 1) in have else None
    nxt = last + 1 if (last + 1) in have else None
    inside = [number for number in range(first + 1, last) if number in have and number not in set(wanted)]
    return prev, nxt, inside


def framework_context_for_fill(
    markdown: str,
    batch: Optional[List[int]] = None,
    *,
    limit: int = 12000,
) -> str:
    """Context for a fill call. Full text is only the episodes beside the ones being written."""
    output = extract_story_dna_delimited_block(markdown, "OUTPUT") or str(markdown or "")
    section9 = re.search(r"(?im)^##\s*9\)", output)
    if section9:
        head = output[: section9.start()]
    else:
        first_block = _START_RE.search(output)
        head = output[: first_block.start()] if first_block else output
    blocks = complete_episode_blocks(output)
    titles: List[str] = []
    for number in sorted(blocks):
        for line in blocks[number].splitlines():
            stripped = line.strip()
            if stripped and "EPISODE_BLOCK_" not in stripped:
                titles.append(stripped[:180])
                break
    parts: List[str] = []
    if head.strip():
        parts.append(head.strip()[:2000])
    if titles:
        parts.append("已完成集（只留标题）:\n" + "\n".join(titles))
    wanted = [int(number) for number in (batch or []) if int(number) > 0]
    if not wanted:
        return "\n\n".join(parts)[:limit]
    first, last = min(wanted), max(wanted)
    prev, nxt, inside = _neighbor_numbers(blocks, wanted)
    if first <= 1:
        parts.append("上一集：没有。这次从开篇补起。")
    elif prev is not None:
        parts.append(f"上一集 EP{prev:02d}（紧挨本次要补的集，入接这一集的出）:\n{blocks[prev]}")
    else:
        parts.append(f"上一集 EP{first - 1:02d} 还没有写成。不要用更后面已经写完的集冒充上一集。")
    for number in inside:
        parts.append(f"夹在本次要补的集中间、已经写完的 EP{number:02d}:\n{blocks[number]}")
    if nxt is not None:
        parts.append(f"下一集 EP{nxt:02d}（紧挨本次要补的集，出交给这一集的入）:\n{blocks[nxt]}")
    else:
        parts.append(f"下一集 EP{last + 1:02d} 还没有写成。不要用已经写完的最后一集冒充下一集。")
    return "\n\n".join(parts)[:limit]


def _usage_pair(usage: Any) -> Tuple[int, int]:
    if not isinstance(usage, dict):
        return 0, 0
    prompt = usage.get("prompt_tokens")
    if prompt is None:
        prompt = usage.get("input_tokens") or 0
    completion = usage.get("completion_tokens")
    if completion is None:
        completion = usage.get("output_tokens") or 0
    return int(prompt or 0), int(completion or 0)


def merge_usage(base: Optional[Dict[str, Any]], extra: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    prompt, completion = _usage_pair(base)
    extra_prompt, extra_completion = _usage_pair(extra)
    prompt += extra_prompt
    completion += extra_completion
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "input_tokens": prompt,
        "output_tokens": completion,
        "total_tokens": prompt + completion,
    }


def build_gap_fill_user_prompt(
    original_user_prompt: str,
    existing: str,
    batch: List[int],
    planned: int,
) -> str:
    """Original outline prompt, then the outline already written, then the episodes still missing."""
    labels = ", ".join(f"EP{number:02d}" for number in batch)
    detail = (
        f"计划集数 = {planned}。已闭合的集保持原样。"
        f"这次只补缺掉的集：{labels}。"
        "每一集一对独占行 [EPISODE_BLOCK_START:EPxx] 与 [EPISODE_BLOCK_END:EPxx]，集号用两位。"
        "只返回这些新块。新块会按集号插回分集序列。"
        "前面的集和框架不一致，或已经把最后一拍写成收完=是，点名的集仍各交一块闭合正文。"
        "入接上一集已经写下的未完。框架里还没进任何已闭合摘要的人和事，从本次第一集写起。"
        "最后一拍已经收完时，本次是加压：但是改掉已锁事实，不把最后一拍再收一次。"
        "没有写成这些集时，全文只返回一行：[OUTLINE_NOT_DONE]原因=没写成的原因。不写请提供，不写请授权。"
    )
    prompted = append_previous_output(original_user_prompt, existing, detail=detail)
    return (
        f"{prompted.rstrip()}\n\n"
        f"【本次只补】计划集数 = {planned}。只输出：{labels}。已闭合的集保持原样。"
        "没有写成时只返回一行：[OUTLINE_NOT_DONE]原因=没写成的原因。\n"
    )


def _fill_user_prompt(
    context: str,
    batch: List[int],
    planned: int,
    registry_block: str = "",
    reference_block: str = "",
    framework_block: str = "",
) -> str:
    labels = ", ".join(f"EP{number:02d}" for number in batch)
    framework = str(framework_block or "").strip()
    framework_prefix = f"{framework}\n\n" if framework else ""
    head = str(registry_block or "").strip()
    prefix = f"{head}\n\n" if head else ""
    reference = str(reference_block or "").strip()
    reference_prefix = f"{reference}\n\n" if reference else ""
    return (
        f"{framework_prefix}"
        f"{prefix}"
        f"{reference_prefix}"
        f"计划集数 = {planned}。这次只补：{labels}。\n"
        "每集单独成块，含本集冲突、转折、Continuity 和集末钩子。不要用总述代替。\n"
        "时间、在场名、专业、故事线切场沿用上面的剧本框架五栏，不另起一套。\n"
        "上面的剧本框架已经写下救猫咪十五拍或上升冲突八阶时，分到本集的那一段，摘要写这一段的人和事。只留拍名或阶名、换成另一件事，不交。\n\n"
        f"{context}"
    )


async def ensure_story_episode_blocks(
    markdown: str,
    *,
    episodes_count: int,
    llm_config: Optional[Dict[str, Any]],
    user_id: Optional[int] = None,
    batch_size: Optional[int] = None,
    fill_system: Optional[str] = None,
    registry_block: str = "",
    reference_block: str = "",
    framework_block: str = "",
    source_user_prompt: str = "",
    source_system: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    """Append any missing EP01–EPN blocks. Keeps filling until every planned episode is closed.

    Two rounds in a row that add no block still stop and raise. A canceled task stops
    before the next model call.
    """
    current = order_episode_blocks(str(markdown or ""))
    added_usage: Dict[str, Any] = {}
    try:
        planned = int(episodes_count)
    except (TypeError, ValueError):
        return current, added_usage
    if planned <= 0:
        return current, added_usage

    missing = missing_episode_numbers(current, planned)
    if not missing:
        return current, added_usage

    stalls = 0
    from app.services.task_manager import abort_if_current_task_canceled

    while missing:
        abort_if_current_task_canceled()
        if batch_size is None:
            batch = list(missing)
        else:
            batch = missing[: max(1, int(batch_size))]
        original_prompt = str(source_user_prompt or "").strip()
        if original_prompt:
            user_message = build_gap_fill_user_prompt(original_prompt, current, batch, planned)
            system_message = (source_system or fill_system or _FILL_SYSTEM).rstrip() + "\n" + _FILL_MUST_WRITE
        else:
            labels = ", ".join(f"EP{number:02d}" for number in batch)
            injected = _fill_user_prompt(
                "",
                batch,
                planned,
                registry_block,
                reference_block,
                framework_block,
            )
            user_message = append_previous_output(
                injected,
                current,
                detail=(
                    f"计划集数 = {planned}。已闭合的集保持原样。"
                    f"这次只补缺掉的集：{labels}。"
                    "已生成部分是全文。"
                    "前面的集和框架不一致，点名的集仍各交一块闭合正文。"
                    "没有写成时全文只返回一行：[OUTLINE_NOT_DONE]原因=没写成的原因。"
                ),
            )
            system_message = (source_system or fill_system or _FILL_SYSTEM).rstrip() + "\n" + _FILL_MUST_WRITE
        response = await llm_service.generate_content_with_fallback(
            user_message,
            system_message,
            llm_config or {},
            image_urls=None,
            video_urls=None,
            user_id=user_id,
            category="LLM",
        )
        added_usage = merge_usage(added_usage, (response or {}).get("usage"))
        addition = str((response or {}).get("content") or "")
        wrote = [number for number in batch if number in complete_episode_blocks(addition)]
        not_done = extract_outline_not_done(addition)
        if not_done is not None and not wrote:
            raise OutlineNotDone(f"分集大纲未实际写出：{not_done}")
        updated = splice_episode_blocks(current, addition)
        still_missing = missing_episode_numbers(updated, planned)
        logger.info(
            "[ensure_story_episode_blocks] planned=%s batch=%s before=%s after=%s",
            planned,
            batch,
            missing,
            still_missing,
        )
        if len(still_missing) >= len(missing):
            stalls += 1
            if stalls >= 2:
                break
        else:
            stalls = 0
            current = updated
            missing = still_missing

    if missing:
        raise RuntimeError(
            "分集大纲未写齐全部分集，缺："
            + ", ".join(f"EP{number:02d}" for number in missing)
        )
    return current, added_usage
