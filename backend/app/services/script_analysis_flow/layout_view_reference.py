# -*- coding: utf-8 -*-
"""Which painted orthogonal cells a camera may use as style reference.

0, 90, 180 and 270 reuse one cell of the style sheet. Any other integer yaw
uses the two neighbouring cells that face the camera. The cell behind the
camera is not included.
"""
from __future__ import annotations

from typing import Dict, List

ORTHOGONAL_ANGLES = (0, 90, 180, 270)
ORTHOGONAL_LABELS = {0: "望北", 90: "望东", 180: "望南", 270: "望西"}


def normalize_yaw(angle: int) -> int:
    return int(angle) % 360


def is_orthogonal_yaw(angle: int) -> bool:
    return normalize_yaw(angle) in ORTHOGONAL_ANGLES


def reference_orthogonals(angle: int) -> Dict[str, List]:
    """Return crop or combine, plus the orthogonal angles and their labels."""
    yaw = normalize_yaw(angle)
    if yaw in ORTHOGONAL_LABELS:
        return {
            "mode": "crop",
            "angles": [yaw],
            "labels": [ORTHOGONAL_LABELS[yaw]],
        }
    if yaw < 90:
        pair = (0, 90)
    elif yaw < 180:
        pair = (90, 180)
    elif yaw < 270:
        pair = (180, 270)
    else:
        pair = (270, 0)
    return {
        "mode": "combine",
        "angles": [pair[0], pair[1]],
        "labels": [ORTHOGONAL_LABELS[pair[0]], ORTHOGONAL_LABELS[pair[1]]],
    }
