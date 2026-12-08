# -*- coding: utf-8 -*-
"""Adjust one environment camera from the layout plate and a user request.

The text model writes three camera lines. Blender keeps the existing masses
and renders one clay frame. The painted clean plate stays the style reference.
"""
from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Sequence

from app.services.script_analysis_flow.environment_layout import _message_content

_CAMERA_SYSTEM = (
    "你只改这一间的相机。布局板上的具不改、不增、不删，也不重写房间。\n"
    "坐标：东为正，北为正，高向上，单位是米。东0北0是布局原点。\n"
    "只输出这三行，不要解释，不要代码块：\n"
    "CAM east=数 north=数 high=数\n"
    "AIM east=数 north=数 high=数\n"
    "FOCAL 毫米\n"
    "FOCAL 在 18 到 85。CAM 是镜头所在，AIM 是镜头朝向的点。\n"
    "相机站在用户要的那一侧，离桌、椅、床的外沿至少两步，这一侧的桌、椅和面前的墙都要能进画面。\n"
    "不穿进墙、桌、椅、床。人不进这张白模，不要把镜头对到人身上。"
)

_LINE = re.compile(
    r"^(?P<tag>CAM|AIM)\s+east=(?P<east>-?\d+(?:\.\d+)?)\s+"
    r"north=(?P<north>-?\d+(?:\.\d+)?)\s+high=(?P<high>-?\d+(?:\.\d+)?)\s*$",
    re.IGNORECASE,
)
_FOCAL = re.compile(r"^FOCAL\s+(?P<mm>\d+(?:\.\d+)?)\s*$", re.IGNORECASE)


class CameraAdjustError(ValueError):
    """The model did not return a usable camera."""


def boxes_brief(records: Sequence[Dict[str, Any]]) -> str:
    lines: List[str] = []
    for row in records or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "").strip()
        if not name or name.startswith("CHAR:"):
            continue
        lines.append(
            "{name} 东={east} 北={north} 底={bottom} 沿东={along_east} 沿北={along_north} 高={height}".format(
                name=name,
                east=row.get("east", ""),
                north=row.get("north", ""),
                bottom=row.get("bottom", ""),
                along_east=row.get("along_east", ""),
                along_north=row.get("along_north", ""),
                height=row.get("height", ""),
            )
        )
        if len(lines) >= 60:
            break
    return "\n".join(lines)


def camera_messages(instruction: str, brief: str, plate_url: str = "", note: str = "") -> List[Dict[str, Any]]:
    ask = str(instruction or "").strip()
    if not ask:
        raise CameraAdjustError("没有相机要求。")
    user = "按用户的要求只改相机。\n"
    picture = str(plate_url or "").strip()
    if picture:
        user += "附上的图是这一间的布局板，正交斜看，用来核对具在哪。\n"
    else:
        user += "布局板图没有附上。只按下面的坐标放相机。\n"
    listed = str(brief or "").strip()
    if listed:
        user += "已有的具：\n" + listed[:8000] + "\n"
    facing = str(note or "").strip()
    if facing:
        user += facing[:500] + "\n"
    user += "用户要求：\n" + ask[:2000]
    return [
        {"role": "system", "content": _CAMERA_SYSTEM},
        {"role": "user", "content": _message_content(user, [picture] if picture else [])},
    ]


def parse_camera_script(text: str) -> Dict[str, float]:
    cleaned = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.DOTALL | re.IGNORECASE)
    cleaned = cleaned.replace("```", "")
    found: Dict[str, Any] = {}
    for raw in cleaned.splitlines():
        line = raw.strip().strip("*").strip()
        matched = _LINE.match(line)
        if matched:
            found[matched.group("tag").upper()] = (
                float(matched.group("east")),
                float(matched.group("north")),
                float(matched.group("high")),
            )
            continue
        focal = _FOCAL.match(line)
        if focal:
            found["FOCAL"] = float(focal.group("mm"))
    if "CAM" not in found or "AIM" not in found or "FOCAL" not in found:
        raise CameraAdjustError("相机脚本缺 CAM、AIM 或 FOCAL。")
    focal_mm = float(found["FOCAL"])
    if focal_mm < 18 or focal_mm > 85:
        raise CameraAdjustError("FOCAL 要在 18 到 85。")
    cam = found["CAM"]
    aim = found["AIM"]
    gap = math.dist(cam, aim)
    if gap < 0.4:
        raise CameraAdjustError("相机离焦点太近。")
    if not all(math.isfinite(number) for number in (*cam, *aim, focal_mm)):
        raise CameraAdjustError("相机坐标不是数。")
    return {
        "east": cam[0],
        "north": cam[1],
        "high": cam[2],
        "aim_east": aim[0],
        "aim_north": aim[1],
        "aim_high": aim[2],
        "focal": focal_mm,
    }


def format_camera_script(camera: Dict[str, float]) -> str:
    return (
        "CAM east={east:.2f} north={north:.2f} high={high:.2f}\n"
        "AIM east={aim_east:.2f} north={aim_north:.2f} high={aim_high:.2f}\n"
        "FOCAL {focal:.0f}"
    ).format(**camera)


def camera_paint_prompt(instruction: str, *, derived: bool = False) -> str:
    """The existing picture locks style. The new clay locks the camera.

    A main environment uses its painted clean plate. A derived environment
    uses that derived picture itself.
    """
    ask = str(instruction or "").strip()
    style = "这一处已有的衍生环境图" if derived else "这一处已有的净板"
    text = (
        f"第一张是{style}，只约束材质、颜色和笔触。"
        "第二张是调整相机后的白模，锁定镜头朝向、取景、大小和位置。"
        "不抄白模的具体块体。墙、门、桌、椅的外形按第一张画成常规形体。"
        "成图是一张16:9，不是四宫。人不画进这张图。"
    )
    if ask:
        text += "\n相机要求：" + ask[:2000]
    return text
