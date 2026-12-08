# -*- coding: utf-8 -*-
"""Run a white-model script in Blender.

The model writes mass() calls. An environment white model is one 16:9 sheet of
four views: north at the top left, east at the top right, south at the bottom
left, west at the bottom right. A shot white model is one frame, or a clip,
looking the named way.
The style sheet is a white clay volume. A named north, east, south, or west plate is an orientation drawing: black lines on white.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
from typing import List

from PIL import Image, ImageDraw


class LayoutRenderError(RuntimeError):
    """Blender could not render the white model."""


_SHEET = (1280, 720)
_CELL = (640, 360)

_BLENDER_TEMPLATE = r"""
import base64
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

OUT = sys.argv[sys.argv.index("--") + 1]
SCRIPT = base64.b64decode("{script_b64}").decode("utf-8")
VIEW = "{view}"
YAW = "{yaw}"
CLAY = "{clay}"
SHOT_EAST = "{shot_east}"
SHOT_NORTH = "{shot_north}"
SHOT_HEIGHT = "{shot_height}"
SHOT_LOOK = "{shot_look}"
SHOT_FOV = "{shot_fov}"
SHOT_AIM_EAST = "{shot_aim_east}"
SHOT_AIM_NORTH = "{shot_aim_north}"
SHOT_AIM_HIGH = "{shot_aim_high}"
CAM_EAST = "{cam_east}"
CAM_NORTH = "{cam_north}"
CAM_HIGH = "{cam_high}"
AIM_EAST = "{aim_east}"
AIM_NORTH = "{aim_north}"
AIM_HIGH = "{aim_high}"
CAM_FOCAL = "{cam_focal}"
CAM_EYE = "{cam_eye}"
MOTION = base64.b64decode("{motion_b64}").decode("utf-8")

for obj in list(bpy.data.objects):
    bpy.data.objects.remove(obj, do_unlink=True)

def make_material(name, color):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (color[0], color[1], color[2], 1.0)
    return material

COLOR_N = [1]

def next_color():
    n = COLOR_N[0]
    COLOR_N[0] += 1
    if CLAY == "1":
        return (0.95, 0.95, 0.93)
    return (((n * 53) % 200 + 20) / 255.0, ((n * 97) % 200 + 20) / 255.0, ((n * 29) % 200 + 20) / 255.0)

MADE = []

def add_part(tool, sx, sy, sz, cx, cy, cz):
    made = bmesh.ops.create_cube(tool, size=1.0)
    bmesh.ops.scale(tool, vec=(float(sx), float(sy), float(sz)), verts=made["verts"])
    bmesh.ops.translate(tool, vec=(float(cx), float(cy), float(cz)), verts=made["verts"])

def mesh_of(kind, shape):
    token = {{
        "座": "seat",
        "榻": "bed",
        "案": "table",
        "柜": "cabinet",
        "柱": "round",
        "灯": "round",
        "屏": "panel",
        "门": "door",
        "窗": "window",
    }}.get(str(shape or "").strip(), "")
    if token:
        return token
    return "box"

def build_shape(name, kind, along_east, along_north, height, face, solid, shape="", pose="", swing="", arc="", glaze="", reach=""):
    tool = bmesh.new()
    if solid:
        bmesh.ops.create_cube(tool, size=1.0)
        return tool
    if str(kind) == "person":
        span_e = max(float(along_east), 0.15)
        span_n = max(float(along_north), 0.15)
        span_h = max(float(height), 0.3)
        posed = str(pose or "")
        faced = str(face or "")
        if posed not in ("站", "坐", "卧"):
            bmesh.ops.create_cube(tool, size=1.0)
            return tool

        def blob(wx, wy, wz, wdx, wdy, wdz):
            try:
                made = bmesh.ops.create_uvsphere(tool, u_segments=12, v_segments=8, radius=0.5)
            except Exception:
                made = bmesh.ops.create_cube(tool, size=1.0)
            verts = made.get("verts") if hasattr(made, "get") else None
            if not verts:
                made = bmesh.ops.create_cube(tool, size=1.0)
                verts = made["verts"]
            bmesh.ops.scale(tool, vec=(float(wdx) / span_e, float(wdy) / span_n, float(wdz) / span_h), verts=verts)
            bmesh.ops.translate(tool, vec=(float(wx) / span_e, float(wy) / span_n, (float(wz) - span_h / 2.0) / span_h), verts=verts)

        def put(across, along, wz, w_across, w_along, wdz):
            if faced in ("东", "西"):
                blob(along, across, wz, w_along, w_across, wdz)
            else:
                blob(across, along, wz, w_across, w_along, wdz)

        def block(wx, wy, wz, wdx, wdy, wdz):
            made = bmesh.ops.create_cube(tool, size=1.0)
            verts = made["verts"]
            bmesh.ops.scale(tool, vec=(float(wdx) / span_e, float(wdy) / span_n, float(wdz) / span_h), verts=verts)
            bmesh.ops.translate(tool, vec=(float(wx) / span_e, float(wy) / span_n, (float(wz) - span_h / 2.0) / span_h), verts=verts)

        def lay(across, along, wz, w_across, w_along, wdz):
            if faced in ("东", "西"):
                block(along, across, wz, w_along, w_across, wdz)
            else:
                block(across, along, wz, w_across, w_along, wdz)

        def limb(across, along, wz, radius, length):
            diameter = radius * 2.0
            if faced in ("东", "西"):
                wx, wy, wdx, wdy = along, across, diameter, diameter
            else:
                wx, wy, wdx, wdy = across, along, diameter, diameter
            try:
                made = bmesh.ops.create_cone(tool, cap_ends=True, segments=12, radius1=0.5, radius2=0.5, depth=1.0)
                verts = made["verts"]
            except Exception:
                made = bmesh.ops.create_cube(tool, size=1.0)
                verts = made["verts"]
            bmesh.ops.scale(tool, vec=(float(wdx) / span_e, float(wdy) / span_n, float(length) / span_h), verts=verts)
            bmesh.ops.translate(tool, vec=(float(wx) / span_e, float(wy) / span_n, (float(wz) - span_h / 2.0) / span_h), verts=verts)

        if faced in ("东", "西"):
            wide, deep = span_n, span_e
        elif faced in ("南", "北"):
            wide, deep = span_e, span_n
        else:
            wide, deep = min(span_e, span_n), min(span_e, span_n)
        sign = 1.0 if faced in ("北", "东") else (-1.0 if faced in ("南", "西") else 0.0)
        head_m = 0.18
        nose_m = 0.06
        if posed == "站":
            neck_h = span_h * 0.08
            neck_z = span_h * 0.78
            head_z = neck_z + neck_h * 0.5 + head_m * 0.5
            if head_z + head_m * 0.5 > span_h * 0.98:
                head_z = span_h * 0.98 - head_m * 0.5
            put(0.0, sign * 0.04, head_z, head_m, head_m, head_m)
            put(0.0, sign * 0.13, head_z - 0.01, nose_m, nose_m, nose_m)
            put(0.0, 0.0, neck_z, 0.08, 0.08, neck_h)
            put(0.0, sign * 0.03, span_h * 0.68, wide * 0.90, 0.18, span_h * 0.16)
            put(0.0, -sign * 0.02, span_h * 0.50, wide * 0.55, 0.16, span_h * 0.22)
            arm_len = span_h * 0.36
            arm_z = span_h * 0.64 - arm_len * 0.40
            side = wide * 0.42
            limb(side, sign * 0.02, arm_z, 0.035, arm_len)
            limb(-side, sign * 0.02, arm_z, 0.035, arm_len)
            leg_w = wide * 0.22
            leg_h = span_h * 0.48
            put(-wide * 0.16, 0.0, leg_h * 0.5, leg_w, 0.12, leg_h)
            put(wide * 0.16, 0.0, leg_h * 0.5, leg_w, 0.12, leg_h)
        elif posed == "坐":
            # Meters above the seat. Pelvis stays on the cushion. Chest stays under the chair back.
            chest_h = 0.26
            chest_z = 0.36
            neck_h = 0.07
            neck_z = chest_z + chest_h * 0.5 + neck_h * 0.5
            head_z = neck_z + neck_h * 0.5 + head_m * 0.5
            crown = head_z + head_m * 0.5
            cap = span_h * 0.92
            pelvis_h = chest_z - chest_h * 0.5
            pelvis_z = pelvis_h * 0.5
            if crown > cap and crown > 1e-4:
                scale = cap / crown
                chest_h *= scale
                chest_z *= scale
                neck_h *= scale
                neck_z *= scale
                head_z *= scale
                pelvis_h *= scale
                pelvis_z *= scale
            put(0.0, sign * 0.02, head_z, head_m, head_m, head_m)
            put(0.0, sign * 0.10, head_z, nose_m, nose_m, nose_m)
            put(0.0, 0.0, neck_z, 0.08, 0.08, neck_h)
            put(0.0, sign * 0.02, chest_z, wide * 0.85, 0.16, chest_h)
            put(0.0, 0.0, pelvis_z, wide * 0.72, 0.22, pelvis_h)
            stop = 0.53
            written = str(reach or "").strip()
            if written:
                try:
                    stop = min(0.53, max(0.16, float(written)))
                except Exception:
                    stop = 0.53
            pelvis_front = 0.11
            thigh_end = min(0.44, stop)
            if thigh_end > pelvis_front + 0.04:
                thigh_len = thigh_end - pelvis_front
                lay(0.0, sign * (pelvis_front + thigh_len * 0.5), 0.08, wide * 0.70, thigh_len, 0.12)
            if stop > thigh_end + 0.04:
                shin_len = stop - thigh_end
                lay(0.0, sign * (thigh_end + shin_len * 0.5), 0.05, wide * 0.28, shin_len, 0.16)
        elif sign == 0.0 and span_e >= span_n:
            blob(0.0, 0.0, span_h * 0.62, head, head, head)
            blob(0.0, 0.0, span_h * 0.40, span_e * 0.70, span_n * 0.45, span_h * 0.30)
        elif sign == 0.0:
            blob(0.0, 0.0, span_h * 0.62, head, head, head)
            blob(0.0, 0.0, span_h * 0.40, span_e * 0.45, span_n * 0.70, span_h * 0.30)
        else:
            put(0.0, sign * deep * 0.32, span_h * 0.62, head, head, head)
            put(0.0, 0.0, span_h * 0.42, wide * 0.62, deep * 0.46, span_h * 0.32)
            put(0.0, -sign * deep * 0.30, span_h * 0.32, wide * 0.36, deep * 0.30, span_h * 0.20)
        return tool
    chosen = mesh_of(kind, shape)
    if chosen == "round":
        try:
            bmesh.ops.create_cone(tool, cap_ends=True, segments=16, radius1=0.5, radius2=0.5, depth=1.0)
        except Exception:
            bmesh.ops.create_cube(tool, size=1.0)
        if not tool.verts:
            bmesh.ops.create_cube(tool, size=1.0)
        return tool
    if chosen == "table":
        add_part(tool, 1.0, 1.0, 0.08, 0.0, 0.0, 0.46)
        leg_x = min(0.18, 0.08 / max(float(along_east), 0.3))
        leg_y = min(0.18, 0.08 / max(float(along_north), 0.3))
        inset_x = max(0.2, 0.5 - leg_x * 2.0)
        inset_y = max(0.2, 0.5 - leg_y * 2.0)
        for sx in (-inset_x, inset_x):
            for sy in (-inset_y, inset_y):
                add_part(tool, leg_x, leg_y, 0.92, sx, sy, -0.04)
        return tool
    if chosen == "bed":
        add_part(tool, 1.0, 1.0, 0.16, 0.0, 0.0, 0.42)
        add_part(tool, 0.08, 0.08, 0.84, -0.42, -0.42, -0.08)
        add_part(tool, 0.08, 0.08, 0.84, 0.42, -0.42, -0.08)
        add_part(tool, 0.08, 0.08, 0.84, -0.42, 0.42, -0.08)
        add_part(tool, 0.08, 0.08, 0.84, 0.42, 0.42, -0.08)
        add_part(tool, 0.96, 0.08, 0.42, 0.0, 0.42, 0.18)
        return tool
    if chosen == "seat":
        span = max(float(height), 0.2)
        seat_world = span * 0.42
        seat_top = (seat_world - span / 2.0) / span
        seat_thick = min(0.08, span * 0.12) / span
        base_top = seat_top - seat_thick
        leg_h = max(0.05, base_top + 0.5)
        leg_z = (base_top - 0.5) / 2.0
        leg_x = min(0.16, 0.06 / max(float(along_east), 0.25))
        leg_y = min(0.16, 0.06 / max(float(along_north), 0.25))
        for sx in (-0.32, 0.32):
            for sy in (-0.32, 0.32):
                add_part(tool, leg_x, leg_y, leg_h, sx, sy, leg_z)
        back = {{"南": (0.0, 1.0), "北": (0.0, -1.0), "东": (-1.0, 0.0), "西": (1.0, 0.0)}}.get(str(face or ""))
        if back is None:
            add_part(tool, 0.86, 0.86, seat_thick, 0.0, 0.0, seat_top - seat_thick / 2.0)
            return tool
        back_t = 0.12
        seat_span = 0.55
        seat_mid = (0.5 - back_t) - seat_span / 2.0
        back_h = 0.5 - base_top
        back_mid = (0.5 + base_top) / 2.0
        if abs(back[0]) > 0.5:
            add_part(tool, back_t, 1.0, back_h, back[0] * (0.5 - back_t / 2.0), 0.0, back_mid)
            add_part(tool, seat_span, 1.0, seat_thick, back[0] * seat_mid, 0.0, seat_top - seat_thick / 2.0)
        else:
            add_part(tool, 1.0, back_t, back_h, 0.0, back[1] * (0.5 - back_t / 2.0), back_mid)
            add_part(tool, 1.0, seat_span, seat_thick, 0.0, back[1] * seat_mid, seat_top - seat_thick / 2.0)
        return tool
    bmesh.ops.create_cube(tool, size=1.0)
    rising = str(swing or "") == "升"
    glazed = str(glaze or "") == "透" or str(arc or "") in ("外弧", "内弧")
    if chosen in ("door", "cabinet", "panel", "window") and not rising and not (chosen == "window" and glazed):
        tool.normal_update()
        thin = 0 if float(along_east) <= float(along_north) else 1
        fronts = [item for item in tool.faces if abs(item.normal[thin]) > 0.8]
        if fronts:
            try:
                bmesh.ops.inset_region(tool, faces=fronts, thickness=0.14, depth=0.12)
            except Exception:
                pass
    if chosen == "window" and str(arc or "") in ("外弧", "内弧"):
        thin = 0 if float(along_east) <= float(along_north) else 1
        span = float(along_east) if thin == 0 else float(along_north)
        bow = 0.12 / max(span, 0.02)
        sign = 1.0 if str(arc) == "外弧" else -1.0
        others = [axis for axis in (0, 1, 2) if axis != thin]
        for vert in tool.verts:
            edge = max(abs(vert.co[others[0]]), abs(vert.co[others[1]]))
            side = 1.0 if vert.co[thin] > 0 else -1.0
            if abs(vert.co[thin]) < 0.2 or side != sign:
                continue
            vert.co[thin] += sign * bow * (1.0 - edge)
    return tool

def add_box(name, kind, east, north, bottom, along_east, along_north, height, solid=False, face="", shape="", pose="", swing="", arc="", glaze="", reach=""):
    mesh = bpy.data.meshes.new(name)
    tool = build_shape(name, kind, along_east, along_north, height, face, solid, shape, pose, swing, arc, glaze, reach)
    tool.to_mesh(mesh)
    tool.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (float(east), float(north), float(bottom) + float(height) / 2)
    obj.scale = (float(along_east), float(along_north), float(height))
    obj.data.materials.append(make_material(name, next_color()))
    bpy.context.scene.collection.objects.link(obj)
    return obj

def mass(name, kind, east, north, along_east, along_north, height, bottom=0, state="", face="", low_east=None, low_north=None, high_east=None, high_north=None, low_z=0, high_z=None, shape="", pose="", swing="", arc="", glaze="", reach=""):
    # A door or window with no thin axis is the unlimited stand-in written on every axis.
    # That solid fills the room and the camera sees a blank sheet. Leave it out.
    if str(kind) in ("door", "window") and min(float(along_east), float(along_north)) > 3.0:
        return
    obj = add_box(str(name), str(kind), float(east), float(north), float(bottom), float(along_east), float(along_north), float(height), False, str(face or ""), str(shape or ""), str(pose or ""), str(swing or ""), str(arc or ""), str(glaze or ""), reach)
    MADE.append({{
        "name": str(name),
        "kind": str(kind),
        "east": float(east),
        "north": float(north),
        "bottom": float(bottom),
        "along_east": float(along_east),
        "along_north": float(along_north),
        "height": float(height),
        "state": str(state or ""),
        "face": str(face or ""),
        "shape": str(shape or ""),
        "pose": str(pose or ""),
        "obj": obj,
    }})
    if obj.data.materials and (str(glaze or "") == "透" or ("全息" in str(name) and str(kind) == "screen")):
        obj.data.materials[0].diffuse_color = (0.62, 0.82, 0.95, 0.28)
        try:
            obj.data.materials[0].blend_method = "BLEND"
        except Exception:
            pass

def light(name, east, north, height, kind="area", role="key"):
    chosen = {{"sun": "SUN", "point": "POINT"}}.get(str(kind), "AREA")
    data = bpy.data.lights.new(name=str(name), type=chosen)
    if chosen == "SUN":
        data.energy = 2.0
    elif chosen == "POINT":
        data.energy = 40.0
    else:
        data.energy = 60.0
        data.size = 1.2
    obj = bpy.data.objects.new(str(name) + "光", data)
    obj.location = (float(east), float(north), float(height))
    aim = Vector((0.0, 0.0, 1.2)) - obj.location
    if aim.length > 1e-4:
        obj.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(obj)
    add_box(str(name) + "光源", "lamp", float(east), float(north), float(height) - 0.06, 0.12, 0.12, 0.12)

scope = {{"mass": mass, "light": light, "__builtins__": {{}}}}
exec(SCRIPT, scope)

def _seat_of(item):
    back = {{"南": (0.0, 1.0), "北": (0.0, -1.0), "东": (-1.0, 0.0), "西": (1.0, 0.0)}}.get(item.get("face") or "")
    if not back:
        back = (0.0, 0.0)
    mid = 0.105
    return (
        item["east"] + back[0] * mid * item["along_east"],
        item["north"] + back[1] * mid * item["along_north"],
        item["bottom"] + item["height"] * 0.42,
    )

def _chair_row(item):
    if item.get("kind") != "furniture":
        return False
    if item.get("shape") == "座":
        return True
    name = str(item.get("name") or "")
    if "椅" not in name:
        return False
    return item.get("shape") not in ("地", "墙", "顶", "案", "门", "窗")

def join_seated():
    # Parent a seated person onto the chair and drop the hips onto its seat.
    chairs = [item for item in MADE if _chair_row(item) and item.get("obj") is not None]
    if not chairs:
        return
    bpy.context.view_layer.update()
    for person in MADE:
        if person.get("kind") != "person" or person.get("pose") != "坐" or person.get("obj") is None:
            continue
        chair = min(
            chairs,
            key=lambda item: abs(item["east"] - person["east"]) + abs(item["north"] - person["north"]),
        )
        if len(chairs) > 1 and abs(chair["east"] - person["east"]) + abs(chair["north"] - person["north"]) > 1.5:
            continue
        east, north, top = _seat_of(chair)
        person["east"] = east
        person["north"] = north
        person["bottom"] = top
        rider = person["obj"]
        host = chair["obj"]
        kept = rider.scale.copy()
        world = Matrix.Translation((east, north, top + person["height"] / 2.0)) @ Matrix.Diagonal((kept.x, kept.y, kept.z, 1.0))
        rider.parent = host
        rider.matrix_parent_inverse = host.matrix_world.inverted()
        rider.matrix_world = world

join_seated()
focal = float(scope.get("FOCAL_MM", 35) or 35)
if focal <= 0:
    focal = 35.0

def covers(host, east, north):
    return abs(east - host["east"]) <= host["along_east"] / 2 + 0.08 and abs(north - host["north"]) <= host["along_north"] / 2 + 0.08

def punch(host, east, north, along_east, along_north, height, bottom):
    thick = min(host["along_east"], host["along_north"])
    depth = thick + 0.8
    if along_east >= along_north:
        cutter_east, cutter_north = max(along_east, 0.05), depth
    else:
        cutter_east, cutter_north = depth, max(along_north, 0.05)
    cutter = add_box(host["name"] + "口", "window", east, north, bottom, cutter_east, cutter_north, max(height, 0.05), True)
    bpy.context.view_layer.update()
    modifier = host["obj"].modifiers.new(name="Opening", type="BOOLEAN")
    modifier.operation = "DIFFERENCE"
    modifier.object = cutter
    try:
        modifier.solver = "EXACT"
    except Exception:
        pass
    depsgraph = bpy.context.evaluated_depsgraph_get()
    baked = bpy.data.meshes.new_from_object(host["obj"].evaluated_get(depsgraph))
    old = host["obj"].data
    host["obj"].modifiers.remove(modifier)
    host["obj"].data = baked
    bpy.data.meshes.remove(old)
    bpy.data.objects.remove(cutter, do_unlink=True)


def swing_half(item, outward):
    obj = item["obj"]
    wide_east = item["along_east"] >= item["along_north"]
    if wide_east:
        hinge = Vector((obj.location.x - item["along_east"] / 2.0, obj.location.y, obj.location.z))
        angle = math.radians(60.0 if outward.y > 0 else -60.0)
    else:
        hinge = Vector((obj.location.x, obj.location.y - item["along_north"] / 2.0, obj.location.z))
        angle = math.radians(60.0 if outward.x < 0 else -60.0)
    turned = Matrix.Rotation(angle, 4, "Z")
    obj.location = hinge + turned @ (obj.location - hinge)
    obj.rotation_euler.z += angle

floors = [item for item in MADE if item["kind"] == "floor"]
if floors:
    room = (floors[0]["east"], floors[0]["north"])
else:
    room = (0.0, 0.0)

for item in list(MADE):
    if item["kind"] not in {{"door", "window"}}:
        continue
    hosts = [host for host in MADE if host["kind"] == "wall" and covers(host, item["east"], item["north"])]
    if not hosts:
        continue
    host = min(hosts, key=lambda host: abs(host["east"] - item["east"]) + abs(host["north"] - item["north"]))
    punch(host, item["east"], item["north"], item["along_east"], item["along_north"], item["height"], item["bottom"])
    opened = item["state"] in {{"全开", "open"}}
    if item["kind"] == "window":
        if str(item.get("shape") or "") != "屏":
            bpy.data.objects.remove(item["obj"], do_unlink=True)
            MADE.remove(item)
        continue
    if opened:
        bpy.data.objects.remove(item["obj"], do_unlink=True)
        MADE.remove(item)
        continue
    inward = Vector((room[0] - item["east"], room[1] - item["north"], 0.0))
    if inward.length < 1e-6:
        inward = Vector((0.0, 1.0, 0.0))
    inward = inward.normalized()
    if item["state"] in {{"半开", "half"}}:
        swing_half(item, -inward)

bpy.context.view_layer.update()

def still_here(item):
    try:
        return item["obj"].name in bpy.data.objects
    except ReferenceError:
        return False

def add_facing_mark(item):
    axis = {{"东": (1.0, 0.0, 0.0), "西": (-1.0, 0.0, 0.0), "北": (0.0, 1.0, 0.0), "南": (0.0, -1.0, 0.0), "上": (0.0, 0.0, 1.0)}}.get(str(item.get("face") or ""))
    if axis is None or not still_here(item):
        return
    ax, ay, az = axis
    host = item["obj"]
    world_dir = host.matrix_world.to_3x3() @ Vector((ax, ay, az))
    if world_dir.length < 1e-6:
        return
    world_dir = world_dir.normalized()
    world_face = host.matrix_world @ Vector((ax * 0.5, ay * 0.5, az * 0.5))
    if az:
        span = min(item["along_east"], item["along_north"])
    elif ay:
        span = min(item["along_east"], item["height"])
    else:
        span = min(item["along_north"], item["height"])
    length = max(0.12, min(0.45, float(span) * 0.35))
    thick = max(0.04, min(0.12, float(span) * 0.16))
    mark = add_box(item["name"] + "朝向", "furniture", 0, 0, -thick / 2.0, length, thick, thick, True)
    mark.location = world_face + world_dir * (length / 2.0)
    mark.rotation_euler = Vector((1.0, 0.0, 0.0)).rotation_difference(world_dir).to_euler()
    item["mark"] = mark

for item in list(MADE):
    face = str(item.get("face") or "")
    if face not in ("东", "南", "西", "北"):
        continue
    if item["kind"] in ("floor", "ceiling", "wall", "ramp"):
        continue
    add_facing_mark(item)
    mark = item.get("mark")
    if mark is not None and mark.data.materials:
        mark.data.materials[0].diffuse_color = (0.12, 0.12, 0.12, 1.0)
bpy.context.view_layer.update()

def set_hidden(item, hidden):
    item["obj"].hide_render = hidden
    item["obj"].hide_set(hidden)
    mark = item.get("mark")
    if mark is not None:
        mark.hide_render = hidden
        mark.hide_set(hidden)

meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
if not meshes:
    raise RuntimeError("脚本没有生成白模")

low = Vector((1e9, 1e9, 1e9))
high = Vector((-1e9, -1e9, -1e9))
for obj in meshes:
    for corner in obj.bound_box:
        point = obj.matrix_world @ Vector(corner)
        low.x, low.y, low.z = min(low.x, point.x), min(low.y, point.y), min(low.z, point.z)
        high.x, high.y, high.z = max(high.x, point.x), max(high.y, point.y), max(high.z, point.z)
center_x = (low.x + high.x) / 2
center_y = (low.y + high.y) / 2
room_h = max(0.3, high.z - low.z)
walls = [item for item in MADE if item["kind"] == "wall" and still_here(item)]
closures = [
    item for item in MADE
    if item["kind"] in {{"wall", "door", "window"}} and still_here(item) and item["along_east"] != item["along_north"]
]
inside = len(closures) >= 2

def camera(name, location, target, ortho=0.0):
    data = bpy.data.cameras.new(name)
    data.lens = focal
    data.sensor_width = 36.0
    data.sensor_fit = "HORIZONTAL"
    data.clip_start = 0.05
    data.clip_end = 500.0
    if float(ortho) > 0.0:
        data.type = "ORTHO"
        data.ortho_scale = float(ortho)
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    direction = Vector(target) - Vector(location)
    if direction.length < 1e-6:
        direction = Vector((0.0, 0.0, -1.0))
    if VIEW and abs(direction.normalized().z) > 0.98:
        obj.rotation_euler = (0.0, 0.0, 0.0) if direction.z <= 0 else (math.pi, 0.0, 0.0)
    else:
        # Image up is the camera's own Y. For a shot this keeps the frame upright along the lens.
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(obj)
    return obj

half_h = math.atan(18.0 / focal)
half_v = math.atan((36.0 * 9.0 / 16.0 / 2.0) / focal)
tan_h = math.tan(half_h)
tan_v = math.tan(half_v)
mid_z = (low.z + high.z) / 2.0

def fill_distance(span_w, span_h):
    wide = max(float(span_w), 0.3)
    tall = max(float(span_h), 0.3)
    return max(0.35, min((wide / 2.0) / tan_h, (tall / 2.0) / tan_v))

def opening_for(look):
    finite = [item for item in MADE if item["kind"] == "floor" and item["along_east"] <= 20 and item["along_north"] <= 20]
    ceilings = [item for item in MADE if item["kind"] == "ceiling" and still_here(item) and item["along_east"] <= 20 and item["along_north"] <= 20]
    wall_top = max((item["bottom"] + item["height"]) for item in walls) if walls else high.z
    ceil = min((item["bottom"] for item in ceilings), default=wall_top)
    if finite:
        slab = finite[0]
        floor_top = slab["bottom"] + slab["height"]
        height = max(0.3, ceil - floor_top)
        if abs(look.y) > 0.5:
            width = slab["along_east"]
            near = slab["north"] - math.copysign(slab["along_north"] / 2.0, look.y)
            far = slab["north"] + math.copysign(slab["along_north"] / 2.0, look.y)
            sideways = slab["east"]
        else:
            width = slab["along_north"]
            near = slab["east"] - math.copysign(slab["along_east"] / 2.0, look.x)
            far = slab["east"] + math.copysign(slab["along_east"] / 2.0, look.x)
            sideways = slab["north"]
        return near, far, width, floor_top, height, sideways
    floor_top = low.z
    height = max(0.3, ceil - floor_top)
    if abs(look.y) > 0.5:
        ends = [item for item in closures if item["along_north"] < item["along_east"]] or walls
        if not ends:
            return (low.y if look.y > 0 else high.y), (high.y if look.y > 0 else low.y), max(0.3, high.x - low.x), floor_top, height, center_x
        rear = min(ends, key=lambda item: item["north"]) if look.y > 0 else max(ends, key=lambda item: item["north"])
        far_wall = max(ends, key=lambda item: item["north"]) if look.y > 0 else min(ends, key=lambda item: item["north"])
        near = rear["north"] + math.copysign(rear["along_north"] / 2.0, look.y)
        far = far_wall["north"] - math.copysign(far_wall["along_north"] / 2.0, look.y)
        faces = []
        for item in closures:
            if item["along_east"] < item["along_north"]:
                sign = 1.0 if item["east"] >= center_x else -1.0
                faces.append(item["east"] - sign * item["along_east"] / 2.0)
        width = (max(faces) - min(faces)) if len(faces) >= 2 else max(0.3, high.x - low.x)
        return near, far, width, floor_top, height, center_x
    ends = [item for item in closures if item["along_east"] < item["along_north"]] or walls
    if not ends:
        return (low.x if look.x > 0 else high.x), (high.x if look.x > 0 else low.x), max(0.3, high.y - low.y), floor_top, height, center_y
    rear = min(ends, key=lambda item: item["east"]) if look.x > 0 else max(ends, key=lambda item: item["east"])
    far_wall = max(ends, key=lambda item: item["east"]) if look.x > 0 else min(ends, key=lambda item: item["east"])
    near = rear["east"] + math.copysign(rear["along_east"] / 2.0, look.x)
    far = far_wall["east"] - math.copysign(far_wall["along_east"] / 2.0, look.x)
    faces = []
    for item in closures:
        if item["along_north"] < item["along_east"]:
            sign = 1.0 if item["north"] >= center_y else -1.0
            faces.append(item["north"] - sign * item["along_north"] / 2.0)
    width = (max(faces) - min(faces)) if len(faces) >= 2 else max(0.3, high.y - low.y)
    return near, far, width, floor_top, height, center_y

def clamp_inside(value, rear, far, look_sign):
    inner_rear = rear + look_sign * 0.25
    inner_far = far - look_sign * 0.25
    if look_sign > 0:
        if inner_rear > inner_far:
            return (rear + far) / 2.0
        return min(max(value, inner_rear), inner_far)
    if inner_rear < inner_far:
        return (rear + far) / 2.0
    return max(min(value, inner_rear), inner_far)

def occupies(item, point):
    if item["kind"] not in {{"furniture", "lamp", "door", "person", "prop", "screen"}}:
        return False
    if not still_here(item):
        return False
    corners = [item["obj"].matrix_world @ Vector(corner) for corner in item["obj"].bound_box]
    pad = 0.12
    return (
        min(corner.x for corner in corners) - pad < point.x < max(corner.x for corner in corners) + pad
        and min(corner.y for corner in corners) - pad < point.y < max(corner.y for corner in corners) + pad
        and min(corner.z for corner in corners) - pad < point.z < max(corner.z for corner in corners) + pad
    )

def clear_props(cam, look, rear, far, skipped):
    hidden_names = {{item["obj"].name for item in skipped if still_here(item)}}
    for _step in range(16):
        if not any(still_here(item) and occupies(item, cam) and item["obj"].name not in hidden_names for item in MADE):
            return cam
        nxt = cam + look * 0.25
        if abs(look.y) > 0.5:
            nxt.y = clamp_inside(nxt.y, rear, far, look.y)
        else:
            nxt.x = clamp_inside(nxt.x, rear, far, look.x)
        if (nxt - cam).length < 0.02:
            return cam
        cam = nxt
    return cam

def on_wall(item, wall):
    return abs(item["east"] - wall["east"]) <= wall["along_east"] / 2 + 0.2 and abs(item["north"] - wall["north"]) <= wall["along_north"] / 2 + 0.2

def face_slab(item, axis):
    if item["kind"] not in {{"wall", "door", "window"}} or not still_here(item):
        return False
    if axis == "north":
        return item["along_north"] < item["along_east"]
    return item["along_east"] < item["along_north"]

def outer_face(item, axis, sign):
    half = (item["along_north"] if axis == "north" else item["along_east"]) / 2.0
    return item[axis] + sign * half

def rear_of(axis, sign):
    slabs = [item for item in MADE if face_slab(item, axis)]
    if not slabs:
        return []
    faces = [outer_face(item, axis, sign) for item in slabs]
    edge_value = max(faces) if sign > 0 else min(faces)
    chosen = [item for item, face in zip(slabs, faces) if abs(face - edge_value) <= 0.35]
    seen = {{id(item) for item in chosen}}
    for item in MADE:
        if not still_here(item) or id(item) in seen:
            continue
        if item["kind"] in {{"door", "window", "furniture", "screen"}} and any(on_wall(item, host) for host in chosen if host["kind"] == "wall"):
            chosen.append(item)
            seen.add(id(item))
    return chosen

def central_subject():
    finite = [item for item in MADE if item["kind"] == "floor" and item["along_east"] <= 20 and item["along_north"] <= 20]
    origin = (finite[0]["east"], finite[0]["north"]) if finite else (center_x, center_y)
    items = [item for item in MADE if item["kind"] == "furniture" and still_here(item)]
    if not items:
        return None
    return min(items, key=lambda item: (item["east"] - origin[0]) ** 2 + (item["north"] - origin[1]) ** 2)

def stay_inside(cam_axis, near, far, component):
    inset = 0.55
    a = near + component * inset
    b = far - component * inset
    low, high = (a, b) if a <= b else (b, a)
    if low >= high:
        return (near + far) / 2.0
    return min(max(cam_axis, low), high)

def interior_pose(look):
    near, far, width, floor_top, height, sideways = opening_for(look)
    ceil = floor_top + height
    cam_z = min(max(floor_top + 1.05, min(floor_top + 1.60, floor_top + height * 0.55)), ceil - 0.22)
    subject = central_subject()
    component = look.y if abs(look.y) > 0.5 else look.x
    if subject is None:
        dist = fill_distance(width, height)
        cam_axis = stay_inside(near - component * dist, near, far, component)
        return cam_axis, cam_z, far, cam_z, sideways
    if abs(look.y) > 0.5:
        front = subject["north"] - math.copysign(subject["along_north"] / 2.0, look.y)
    else:
        front = subject["east"] - math.copysign(subject["along_east"] / 2.0, look.x)
    front_top = subject["bottom"] + subject["height"]

    def measure(stand):
        cam_axis = near - component * stand
        d_front = (front - cam_axis) * component
        d_far = (far - cam_axis) * component
        return cam_axis, d_front, d_far

    for step in range(0, 48):
        stand = -0.4 + step * 0.18
        cam_axis, d_front, d_far = measure(stand)
        d_floor = d_front - 0.35
        if d_floor < 0.55 or d_far < d_front + 0.4:
            continue
        ang_floor = math.atan((floor_top - cam_z) / d_floor)
        ang_ceil = math.atan((ceil - cam_z) / d_far)
        if ang_ceil - ang_floor < (2.0 * half_v) - 0.16:
            aim_z = cam_z + math.tan((ang_ceil + ang_floor) / 2.0) * d_far
            return stay_inside(cam_axis, near, far, component), cam_z, far, aim_z, sideways
    for step in range(0, 48):
        stand = -0.4 + step * 0.18
        cam_axis, d_front, d_far = measure(stand)
        if d_front < 0.7 or d_far < d_front + 0.4:
            continue
        ang_front = math.atan((front_top - cam_z) / d_front)
        ang_ceil = math.atan((ceil - cam_z) / d_far)
        if ang_ceil - ang_front < (2.0 * half_v) - 0.08:
            aim_z = cam_z + math.tan((ang_ceil + ang_front) / 2.0) * d_far
            return stay_inside(cam_axis, near, far, component), cam_z, far, aim_z, sideways
    dist = fill_distance(width, height)
    cam_axis = stay_inside(near - component * dist, near, far, component)
    return cam_axis, cam_z, far, cam_z, sideways

def floor_box():
    slabs = [item for item in MADE if item["kind"] == "floor" and still_here(item) and item["along_east"] <= 80 and item["along_north"] <= 80]
    if not slabs:
        return low.x, high.x, low.y, high.y, low.z
    slab = max(slabs, key=lambda item: item["along_east"] * item["along_north"])
    half_e = slab["along_east"] / 2.0
    half_n = slab["along_north"] / 2.0
    return (
        slab["east"] - half_e,
        slab["east"] + half_e,
        slab["north"] - half_n,
        slab["north"] + half_n,
        slab["bottom"] + max(slab["height"], 0.0),
    )

def interior_oblique(flat):
    x0, x1, y0, y1, floor_z = floor_box()
    direction = Vector((float(flat.x), float(flat.y), 0.0))
    if direction.length < 1e-6:
        direction = Vector((0.0, 1.0, 0.0))
    direction = direction.normalized()
    span_x = max(x1 - x0, 1.0)
    span_y = max(y1 - y0, 1.0)
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    depth = span_x if abs(direction.x) >= abs(direction.y) else span_y
    width = span_y if abs(direction.x) >= abs(direction.y) else span_x
    ceil = high.z
    for item in MADE:
        if still_here(item) and item["kind"] == "ceiling":
            ceil = min(ceil, item["bottom"])
    aim = Vector((cx, cy, floor_z + min(0.9, max(0.45, (ceil - floor_z) * 0.22))))
    back = min(depth * 0.38, max(1.8, (ceil - 0.35) - aim.z))
    cam = Vector((aim.x - direction.x * back, aim.y - direction.y * back, aim.z + back))
    margin = 0.55
    cam.x = min(max(cam.x, x0 + margin), x1 - margin)
    cam.y = min(max(cam.y, y0 + margin), y1 - margin)
    cam.z = min(cam.z, ceil - 0.25)
    step = Vector((aim.x - cam.x, aim.y - cam.y, 0.0)).length
    cam.z = min(aim.z + max(step, 1.2), ceil - 0.25)
    ortho = max(width * 0.92, 3.2)
    return (cam.x, cam.y, cam.z), (aim.x, aim.y, aim.z), ortho

def clean_plate_pose(name):
    # Eye height on the axis, just outside the near wall, looking at the far wall. This is the video background.
    look = {{
        "north": Vector((0.0, 1.0, 0.0)),
        "east": Vector((1.0, 0.0, 0.0)),
        "south": Vector((0.0, -1.0, 0.0)),
        "west": Vector((-1.0, 0.0, 0.0)),
    }}[name]
    x0, x1, y0, y1, floor_z = floor_box()
    limit = 28.0
    if x1 - x0 > limit:
        mid = (x0 + x1) * 0.5
        x0, x1 = mid - limit * 0.5, mid + limit * 0.5
    if y1 - y0 > limit:
        mid = (y0 + y1) * 0.5
        y0, y1 = mid - limit * 0.5, mid + limit * 0.5
    ceil = None
    for item in MADE:
        if item["kind"] == "ceiling" and still_here(item) and item["along_east"] <= 80 and item["along_north"] <= 80:
            ceil = item["bottom"] if ceil is None else min(ceil, item["bottom"])
    if ceil is None:
        tops = [item["bottom"] + item["height"] for item in MADE if item["kind"] == "wall" and still_here(item)]
        ceil = min(max(tops), floor_z + 6.0) if tops else floor_z + 3.0
    height = max(0.8, ceil - floor_z)
    depth = max(y1 - y0, 0.6) if abs(look.y) > 0.5 else max(x1 - x0, 0.6)
    near = (y0 if look.y > 0 else y1) if abs(look.y) > 0.5 else (x0 if look.x > 0 else x1)
    component = look.y if abs(look.y) > 0.5 else look.x
    if str(CAM_EYE).strip():
        eye = float(CAM_EYE)
    else:
        eye = min(1.8, max(1.2, height - 0.4))
    cam_z = floor_z + eye
    cam_axis = near - component * 0.6
    far_axis = near + component * max(depth - 0.15, 0.4)
    door_top = floor_z
    for item in MADE:
        if item["kind"] == "door" and still_here(item):
            door_top = max(door_top, item["bottom"] + item["height"])
    if height >= 3.2 and door_top > floor_z + 1.5:
        aim_z = min(door_top, floor_z + height * 0.72)
    else:
        aim_z = floor_z + min(1.5, height * 0.5)
    if abs(look.y) > 0.5:
        cam = Vector(((x0 + x1) * 0.5, cam_axis, cam_z))
        aim = Vector(((x0 + x1) * 0.5, far_axis, aim_z))
    else:
        cam = Vector((cam_axis, (y0 + y1) * 0.5, cam_z))
        aim = Vector((far_axis, (y0 + y1) * 0.5, aim_z))
    return (cam.x, cam.y, cam.z), (aim.x, aim.y, aim.z)

def reveal_stage_floor(name, cam, aim):
    # Long edge runs across this perspective cell. The desktop hides the far floor until the lens is close enough, or a little higher.
    desk, seat = desk_and_seat()
    if desk is None:
        return cam, aim, False
    look = {{
        "north": Vector((0.0, 1.0, 0.0)),
        "east": Vector((1.0, 0.0, 0.0)),
        "south": Vector((0.0, -1.0, 0.0)),
        "west": Vector((-1.0, 0.0, 0.0)),
    }}[name]
    along_y = abs(look.y) > 0.5
    long_on_east = desk["along_east"] >= desk["along_north"] - 0.05
    if long_on_east != along_y:
        return cam, aim, False
    component = look.y if along_y else look.x
    center = desk["north"] if along_y else desk["east"]
    half = (desk["along_north"] if along_y else desk["along_east"]) / 2.0
    near_edge = center - component * half
    far_edge = center + component * half
    x0, x1, y0, y1, floor_z = floor_box()
    if along_y:
        far_wall = y1 if component > 0.0 else y0
        lateral = (x0 + x1) * 0.5
    else:
        far_wall = x1 if component > 0.0 else x0
        lateral = (y0 + y1) * 0.5
    far_clear = (far_wall - far_edge) * component
    if far_clear < 0.35:
        return cam, aim, False
    top = float(desk["bottom"]) + float(desk["height"])
    stand = top - floor_z
    if stand < 0.2:
        return cam, aim, False
    ceil = None
    for item in MADE:
        if item["kind"] == "ceiling" and still_here(item) and item["along_east"] <= 80 and item["along_north"] <= 80:
            ceil = item["bottom"] if ceil is None else min(ceil, item["bottom"])
    if ceil is None:
        ceil = floor_z + 3.0
    min_near = 0.7
    if seat is not None:
        seat_center = seat["north"] if along_y else seat["east"]
        seat_half = (seat["along_north"] if along_y else seat["along_east"]) / 2.0
        if (seat_center - center) * component < 0.0:
            outer = seat_center - component * seat_half
            chair_gap = (near_edge - outer) * component
            if chair_gap > 0.0:
                min_near = max(min_near, chair_gap + 0.35)
    near_outer = near_edge
    if seat is not None:
        seat_center = seat["north"] if along_y else seat["east"]
        seat_half = (seat["along_north"] if along_y else seat["along_east"]) / 2.0
        if (seat_center - center) * component < 0.0:
            near_outer = seat_center - component * seat_half
    show_axis = near_outer - component * 0.45
    far_floor_axis = far_edge + component * min(0.55, max(far_clear * 0.45, 0.25))
    eye = float(cam[2])
    top_h = min(ceil - 0.35, floor_z + 2.7)
    near_wall = (y1 if component < 0.0 else y0) if along_y else (x1 if component < 0.0 else x0)
    gap_end = (near_edge - near_wall) * component + 3.2
    if gap_end < min_near + 0.6:
        gap_end = min_near + 3.2
    half_down = half_v * 0.88

    def look_pitch(cam_axis, cam_z, aim_z):
        dist = (far_wall - cam_axis) * component
        if dist < 0.3:
            return None
        return math.atan((aim_z - cam_z) / dist)

    def below_look(cam_axis, cam_z, aim_z, sample_axis, sample_z):
        dist = (sample_axis - cam_axis) * component
        pit = look_pitch(cam_axis, cam_z, aim_z)
        if dist < 0.35 or pit is None:
            return None
        return pit - math.atan((sample_z - cam_z) / dist)

    def sees_far_floor(cam_axis, cam_z):
        gap = (near_edge - cam_axis) * component
        above = cam_z - floor_z
        if gap < 0.4 or above <= stand + 0.05:
            return False
        hit = near_edge + component * (stand * gap / (above - stand))
        past_desk = (hit - far_edge) * component
        before_wall = (far_wall - hit) * component
        return past_desk > 0.12 and before_wall > 0.2

    best = None
    hc = max(eye, floor_z + stand + 0.35)
    while hc <= top_h + 0.01 and best is None:
        gap = min_near
        while gap <= gap_end:
            cam_axis = near_edge - component * gap
            if not sees_far_floor(cam_axis, hc):
                gap += 0.2
                continue
            d_show = (show_axis - cam_axis) * component
            d_aim = (far_wall - cam_axis) * component
            if d_show < 0.5 or d_aim < 0.8:
                gap += 0.2
                continue
            depression = math.atan((hc - floor_z) / d_show)
            aim_z = hc + math.tan(half_down * 0.72 - depression) * d_aim
            aim_z = min(max(aim_z, top + 0.12), ceil - 0.25)
            show_below = below_look(cam_axis, hc, aim_z, show_axis, floor_z)
            far_below = below_look(cam_axis, hc, aim_z, far_floor_axis, floor_z)
            wall_below = below_look(cam_axis, hc, aim_z, far_wall, floor_z + min(1.3, max(ceil - floor_z, 0.4) * 0.4))
            if show_below is None or far_below is None or wall_below is None:
                gap += 0.2
                continue
            if not (0.05 < show_below < half_down):
                gap += 0.2
                continue
            if not (-half_v * 0.15 < far_below < half_down):
                gap += 0.2
                continue
            if abs(wall_below) > half_v * 0.95:
                gap += 0.2
                continue
            best = (cam_axis, hc, aim_z)
            break
        hc += 0.22
    if best is None:
        return cam, aim, False
    new_axis, chosen_h, aim_z = best
    if along_y:
        new_cam = (lateral, new_axis, chosen_h)
        new_aim = (lateral, far_wall, aim_z)
    else:
        new_cam = (new_axis, lateral, chosen_h)
        new_aim = (far_wall, lateral, aim_z)
    x0, x1, y0, y1, floor_z = floor_box()
    pad = 0.45
    held = (
        min(max(new_cam[0], x0 + pad), x1 - pad),
        min(max(new_cam[1], y0 + pad), y1 - pad),
        min(max(new_cam[2], floor_z + 0.8), max(floor_z + 1.2, ceil - 0.35)),
    )
    return held, new_aim, True

def behind_the_lens(name):
    look = {{
        "north": Vector((0.0, 1.0, 0.0)),
        "east": Vector((1.0, 0.0, 0.0)),
        "south": Vector((0.0, -1.0, 0.0)),
        "west": Vector((-1.0, 0.0, 0.0)),
    }}[name]
    x0, x1, y0, y1, _floor_z = floor_box()
    if abs(look.y) > 0.5:
        near = y0 if look.y > 0.0 else y1
        component = look.y
        depth = max(y1 - y0, 0.6)
    else:
        near = x0 if look.x > 0.0 else x1
        component = look.x
        depth = max(x1 - x0, 0.6)
    hidden = []
    for item in MADE:
        if not still_here(item) or item["kind"] in ("floor", "ceiling"):
            continue
        along = item["north"] if abs(look.y) > 0.5 else item["east"]
        reach = (item["along_north"] if abs(look.y) > 0.5 else item["along_east"]) / 2.0
        inward = (along - near) * component
        if inward - reach < 0.85 and inward < depth * 0.42:
            hidden.append(item)
    return hidden

def near_walls(flat):
    # The wall on the camera side stays out. Windows and screens on that wall go with it.
    # The door stays, so the opening is still in the plate.
    # An open lane has a flanking pair and no end wall. Both towers stay.
    walls = [item for item in MADE if item["kind"] == "wall" and still_here(item)]

    def span_axis(item):
        if item["along_north"] >= item["along_east"] * 2.0:
            return "y"
        if item["along_east"] >= item["along_north"] * 2.0:
            return "x"
        return ""

    axes = {{span_axis(item) for item in walls}}
    axes.discard("")
    if len(walls) >= 2 and axes in ({{"x"}}, {{"y"}}):
        return []
    x0, x1, y0, y1, _floor_z = floor_box()
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    hosts = []
    for item in MADE:
        if item["kind"] != "wall" or not still_here(item):
            continue
        if (item["east"] - cx) * flat.x + (item["north"] - cy) * flat.y < -0.5:
            hosts.append(item)
    hidden = list(hosts)
    seen = {{id(item) for item in hidden}}
    for item in MADE:
        if not still_here(item) or id(item) in seen:
            continue
        if item["kind"] in ("window", "screen") and any(on_wall(item, host) for host in hosts):
            hidden.append(item)
    return hidden

def facing_camera(flat):
    x0, x1, y0, y1, _floor_z = floor_box()
    cx = (x0 + x1) * 0.5
    cy = (y0 + y1) * 0.5
    hosts = []
    for item in MADE:
        if item["kind"] != "wall" or not still_here(item):
            continue
        dx = item["east"] - cx
        dy = item["north"] - cy
        if dx * flat.x + dy * flat.y < -0.5:
            hosts.append(item)
    hidden = list(hosts)
    seen = {{id(item) for item in hidden}}
    for item in MADE:
        if not still_here(item) or id(item) in seen:
            continue
        if item["kind"] in ("door", "window") and any(on_wall(item, host) for host in hosts):
            hidden.append(item)
    return hidden

def desk_and_seat():
    desks = []
    seats = []
    for item in MADE:
        if not still_here(item) or item["kind"] != "furniture":
            continue
        token = str(item.get("shape") or "")
        if token == "座":
            seats.append(item)
            continue
        area = item["along_east"] * item["along_north"]
        if token == "案" or area >= 0.35:
            desks.append(item)
    desk = None
    if desks:
        named = [item for item in desks if str(item.get("shape") or "") == "案"]
        pool = named or [item for item in desks if item["along_east"] * item["along_north"] >= 0.35] or desks
        desk = max(pool, key=lambda item: item["along_east"] * item["along_north"])
    seat = None
    if seats:
        if desk is not None:
            seat = min(seats, key=lambda item: abs(item["east"] - desk["east"]) + abs(item["north"] - desk["north"]))
        else:
            seat = max(seats, key=lambda item: item["north"])
    return desk, seat

def projected_spans(points, look):
    forward = look.normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = up.cross(-forward)
    if right.length < 1e-6:
        right = Vector((1.0, 0.0, 0.0))
    right.normalize()
    up_axis = (-forward).cross(right).normalized()
    xs = [point.dot(right) for point in points]
    ys = [point.dot(up_axis) for point in points]
    depths = [point.dot(forward) for point in points]
    mid_x = (min(xs) + max(xs)) * 0.5
    mid_y = (min(ys) + max(ys)) * 0.5
    depth = (min(depths) + max(depths)) * 0.5
    origin = right * mid_x + up_axis * mid_y + forward * depth
    return max(xs) - min(xs), max(ys) - min(ys), origin

def item_corners(item, z_cap):
    hx = item["along_east"] / 2.0
    hy = item["along_north"] / 2.0
    z0 = float(item["bottom"])
    z1 = z0 + float(item["height"])
    if z_cap is not None and z1 > z_cap:
        z1 = z_cap
    found = []
    for sx in (-hx, hx):
        for sy in (-hy, hy):
            found.append(Vector((item["east"] + sx, item["north"] + sy, z0)))
            found.append(Vector((item["east"] + sx, item["north"] + sy, z1)))
    return found

def kept_points(hidden):
    points = room_points(0.0)
    skip = {{id(item) for item in hidden}}
    for item in MADE:
        if not still_here(item) or id(item) in skip:
            continue
        if item["kind"] == "ceiling":
            continue
        if VIEW == "overlay" and item["kind"] in ("person", "prop"):
            continue
        if item["kind"] == "lamp" and item["bottom"] > 2.4:
            continue
        z_cap = 6.0 if item["kind"] == "wall" else None
        points.extend(item_corners(item, z_cap))
    return points

def frame_fill(points, flat):
    # Layout plate only. 45 degrees down, orthographic, so the blueprint is not sliced.
    target_ratio = 16.0 / 9.0
    look = Vector((flat.x, flat.y, -1.0)).normalized()
    span_x, span_y, origin = projected_spans(points, look)
    ortho = max(max(span_x, 0.3), max(span_y, 0.3) * target_ratio) * 1.06
    cam = origin - look * max(span_x, span_y, 2.0) * 2.2
    return (cam.x, cam.y, cam.z), (origin.x, origin.y, origin.z), ortho

def view_basis(loc, aim):
    look = Vector(aim) - Vector(loc)
    if look.length < 1e-6:
        look = Vector((0.0, 1.0, -0.2))
    look = look.normalized()
    world_up = Vector((0.0, 0.0, 1.0))
    right = look.cross(world_up)
    if right.length < 1e-6:
        right = Vector((1.0, 0.0, 0.0))
    right.normalize()
    cam_up = right.cross(look).normalized()
    return look, right, cam_up

def in_perspective(loc, aim, points):
    look, right, cam_up = view_basis(loc, aim)
    limit_x = tan_h * 0.96
    limit_y = tan_v * 0.96
    for point in points:
        offset = point - Vector(loc)
        depth = offset.dot(look)
        if depth < 0.2:
            return False
        if abs(offset.dot(right) / depth) > limit_x:
            return False
        if abs(offset.dot(cam_up) / depth) > limit_y:
            return False
    return True

def perspective_cell(name):
    # Same masses as the layout plate. This cell uses the clean-plate lens, not the plate's orthographic camera.
    loc0, aim0 = clean_plate_pose(name)
    loc0, aim0, locked = reveal_stage_floor(name, loc0, aim0)
    if locked:
        return loc0, aim0, 0.0
    aim = Vector(aim0)
    start = Vector(loc0)
    back = start - aim
    if back.length < 1e-4:
        back = Vector((0.0, -1.0, 0.6))
    back = back.normalized()
    dist = max((start - aim).length, 1.2)
    look0, _right0, _up0 = view_basis(start, aim)
    points = []
    for point in kept_points(behind_the_lens(name)):
        if (point - start).dot(look0) < 1.4:
            continue
        points.append(point)
    if not points:
        points = kept_points(behind_the_lens(name))
    far = dist
    for _step in range(12):
        if in_perspective(aim + back * far, aim, points):
            break
        far *= 1.18
    near = far * 0.35
    for _step in range(8):
        mid = (near + far) * 0.5
        if in_perspective(aim + back * mid, aim, points):
            far = mid
        else:
            near = mid
    loc = aim + back * far
    return (loc.x, loc.y, loc.z), (aim.x, aim.y, aim.z), 0.0

def room_points(top_z):
    x0, x1, y0, y1, floor_z = floor_box()
    return [Vector((ex, ny, floor_z)) for ex, ny in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))]

def plate_oblique():
    # Environment asset layout board. People, props, and the camera marker sit on this same oblique.
    _x0, _x1, _y0, _y1, floor_z = floor_box()
    desk, seat = desk_and_seat()
    if seat is not None and desk is not None:
        toward = Vector((seat["east"] - desk["east"], seat["north"] - desk["north"], 0.0))
    elif seat is not None:
        toward = Vector((seat["east"] - ( _x0 + _x1) * 0.5, seat["north"] - (_y0 + _y1) * 0.5, 0.0))
    else:
        toward = Vector((0.0, 1.0, 0.0))
    if toward.length < 1e-4:
        toward = Vector((0.0, 1.0, 0.0))
    toward = toward.normalized()
    flat = Vector((-toward.x, -toward.y, 0.0))
    if flat.length < 1e-4:
        flat = Vector((0.0, 1.0, 0.0))
    flat = flat.normalized()
    # 45° axonometric: turn the seat-side look so both plan axes show, elevation stays 45°.
    flat = Vector((flat.x - flat.y, flat.x + flat.y, 0.0))
    if flat.length < 1e-4:
        flat = Vector((1.0, 1.0, 0.0))
    flat = flat.normalized()
    PLATE_FLAT[0] = flat
    points = kept_points(near_walls(flat))
    marked = None if VIEW == "overlay" else shot_mark()
    if marked is not None:
        mx, my, mz, mlook = marked
        points.append(Vector((mx, my, floor_z)))
        points.append(Vector((mx, my, mz + 0.24)))
        points.append(Vector((mx + mlook.x * 0.50, my + mlook.y * 0.50, mz)))
        points.append(Vector((mx - mlook.x * 0.32, my - mlook.y * 0.32, mz)))
    return frame_fill(points, flat)

SHOT_POS = [None]
PLATE_FLAT = [Vector((0.0, 1.0, 0.0))]

def shot_mark():
    if SHOT_POS[0] is not None:
        return SHOT_POS[0]
    if not str(SHOT_EAST).strip() or not str(SHOT_NORTH).strip():
        return None
    table = {{"北": Vector((0.0, 1.0, 0.0)), "东": Vector((1.0, 0.0, 0.0)), "南": Vector((0.0, -1.0, 0.0)), "西": Vector((-1.0, 0.0, 0.0))}}
    look = table.get(str(SHOT_LOOK or ""))
    if look is None:
        return None
    try:
        return float(SHOT_EAST), float(SHOT_NORTH), float(SHOT_HEIGHT or 1.6), look
    except Exception:
        return None

def place_shot_marker():
    # Solid, and left out of the blueprint wires. A room-scale line drawing
    # swallows a real-size camera, so the body, the lens and the stand are
    # large enough to read, while the lens axis stays at the shot height.
    marked = shot_mark()
    if marked is None or VIEW not in ("plate", "overlay"):
        return []
    east, north, height, look = marked
    look = look.normalized()
    across = Vector((-look.y, look.x, 0.0))
    made = []
    body_ink = (0.96, 0.97, 0.98, 1.0)
    lens_ink = (1.0, 0.46, 0.06, 1.0)

    def show(obj, ink):
        obj.color = ink
        if obj.data and obj.data.materials:
            obj.data.materials[0].diffuse_color = ink
        return obj

    body_tall = 0.24
    column = max(height - body_tall * 0.5, 0.16)
    made.append(show(add_box("机脚", "camera", east, north, 0.0, 0.36, 0.36, 0.05, True), body_ink))
    made.append(show(add_box("机位", "camera", east, north, 0.0, 0.12, 0.12, column, True), body_ink))
    center = Vector((east, north, height))
    mesh = bpy.data.meshes.new("机身")
    tool = bmesh.new()

    def block(size_look, size_across, size_up, at):
        cube = bmesh.ops.create_cube(tool, size=1.0)
        for vert in cube["verts"]:
            vert.co = at + look * (vert.co.x * size_look) + across * (vert.co.y * size_across) + Vector((0.0, 0.0, vert.co.z * size_up))

    block(0.46, 0.32, body_tall, center - look * 0.06)
    block(0.16, 0.14, 0.10, center - look * 0.12 + Vector((0.0, 0.0, body_tall * 0.5 + 0.05)))
    tool.to_mesh(mesh)
    tool.free()
    body = bpy.data.objects.new("机身", mesh)
    body.data.materials.append(make_material("机身", body_ink))
    bpy.context.scene.collection.objects.link(body)
    made.append(show(body, body_ink))
    lens_mesh = bpy.data.meshes.new("镜头")
    lens_tool = bmesh.new()
    lens_root = center + look * 0.17
    segments = 12
    radius = 0.08
    barrel = 0.28
    back = []
    front = []
    for index in range(segments):
        ang = math.radians(360.0 * index / segments)
        offset = across * (math.cos(ang) * radius) + Vector((0.0, 0.0, math.sin(ang) * radius))
        back.append(lens_tool.verts.new((lens_root.x + offset.x, lens_root.y + offset.y, lens_root.z + offset.z)))
        front_at = lens_root + look * barrel + offset
        front.append(lens_tool.verts.new((front_at.x, front_at.y, front_at.z)))
    for index in range(segments):
        nxt = (index + 1) % segments
        lens_tool.faces.new((back[index], back[nxt], front[nxt], front[index]))
    lens_tool.faces.new(tuple(reversed(back)))
    lens_tool.faces.new(tuple(front))
    lens_tool.to_mesh(lens_mesh)
    lens_tool.free()
    lens = bpy.data.objects.new("镜头", lens_mesh)
    lens.data.materials.append(make_material("镜头", lens_ink))
    bpy.context.scene.collection.objects.link(lens)
    made.append(show(lens, lens_ink))
    return made

def shift_held():
    people = [item for item in MADE if item["kind"] == "person" and still_here(item)]
    for item in MADE:
        if item["kind"] != "prop" or not still_here(item):
            continue
        if item["along_east"] > 0.4 or item["along_north"] > 0.4:
            continue
        for person in people:
            if abs(item["east"] - person["east"]) > 0.05 or abs(item["north"] - person["north"]) > 0.05:
                continue
            face = str(person.get("face") or "")
            if face == "南":
                dx, dy = -0.25, 0.0
            elif face == "东":
                dx, dy = 0.0, -0.25
            elif face == "西":
                dx, dy = 0.0, 0.25
            else:
                dx, dy = 0.25, 0.0
            item["east"] = person["east"] + dx
            item["north"] = person["north"] + dy
            if person["bottom"] + 0.15 < item["bottom"] < person["bottom"] + person["height"] - 0.05:
                item["bottom"] = person["bottom"] + 0.30 if str(person.get("pose") or "") == "坐" else 1.05
            obj = item["obj"]
            obj.location.x = item["east"]
            obj.location.y = item["north"]
            obj.location.z = item["bottom"] + item["height"] / 2.0
            break

def settle_shot():
    marked = shot_mark()
    if marked is None:
        return
    east, north, height, look = marked
    for _pass in range(4):
        blocked = None
        for item in MADE:
            if not still_here(item):
                continue
            if str(item.get("shape") or "") not in ("案", "座", "榻"):
                continue
            if abs(east - item["east"]) > item["along_east"] / 2.0 - 0.02:
                continue
            if abs(north - item["north"]) > item["along_north"] / 2.0 - 0.02:
                continue
            blocked = item
            break
        if blocked is None:
            break
        gap = 0.45
        if abs(look.x) >= abs(look.y):
            if look.x >= 0:
                east = blocked["east"] - blocked["along_east"] / 2.0 - gap
            else:
                east = blocked["east"] + blocked["along_east"] / 2.0 + gap
        elif look.y >= 0:
            north = blocked["north"] - blocked["along_north"] / 2.0 - gap
        else:
            north = blocked["north"] + blocked["along_north"] / 2.0 + gap
    SHOT_POS[0] = (east, north, height, look)

def flatten_walls_for_plate():
    door_tops = [item["bottom"] + item["height"] for item in MADE if item["kind"] == "door" and still_here(item)]
    wall_heights = [item["height"] for item in MADE if item["kind"] == "wall" and still_here(item)]
    if door_tops:
        cap = min(max(max(door_tops) + 0.4, 1.6), 4.2)
    elif wall_heights and max(wall_heights) > 6.0:
        cap = 6.0
    else:
        cap = 2.2
    for item in MADE:
        if item["kind"] != "wall" or not still_here(item):
            continue
        obj = item["obj"]
        mesh = obj.data
        invert = obj.matrix_world.inverted()
        changed = False
        for vert in mesh.vertices:
            world = obj.matrix_world @ vert.co
            if world.z > cap:
                world.z = cap
                vert.co = invert @ world
                changed = True
        if changed:
            mesh.update()

def view_top():
    tops = [item["bottom"] + item["height"] for item in MADE if item["kind"] == "wall" and still_here(item)]
    _x0, _x1, _y0, _y1, floor_z = floor_box()
    if not tops:
        return floor_z + 2.6
    return min(max(tops), floor_z + 6.0)

if VIEW not in ("shot", "plate"):
    shift_held()
    settle_shot()

posts = []
if YAW:
    rad = math.radians(float(YAW) % 360.0)
    flat = Vector((math.sin(rad), math.cos(rad), 0.0))
    hidden = facing_camera(flat)
    loc, aim, ortho = frame_fill(kept_points(hidden), flat)
    hidden.extend(item for item in MADE if item["kind"] == "ceiling" and still_here(item))
    posts.append((YAW, loc, aim, hidden, ortho))
elif CLAY == "1" and not VIEW:
    for view_name, flat in (
        ("north", Vector((0.0, 1.0, 0.0))),
        ("east", Vector((1.0, 0.0, 0.0))),
        ("south", Vector((0.0, -1.0, 0.0))),
        ("west", Vector((-1.0, 0.0, 0.0))),
    ):
        hidden = list(behind_the_lens(view_name))
        loc, aim, ortho = perspective_cell(view_name)
        hidden.extend(item for item in MADE if item["kind"] == "ceiling" and still_here(item))
        posts.append((view_name, loc, aim, hidden, ortho))
    loc, aim, ortho = plate_oblique()
    posts.append(("plate", loc, aim, near_walls(PLATE_FLAT[0]), ortho))
elif VIEW == "plate":
    loc, aim, ortho = plate_oblique()
    posts.append(("plate", loc, aim, near_walls(PLATE_FLAT[0]), ortho))
elif VIEW == "overlay":
    # Same plate camera as the asset board. Only the added people, props, and camera are drawn.
    loc, aim, ortho = plate_oblique()
    posts.append(("overlay", loc, aim, near_walls(PLATE_FLAT[0]), ortho))
elif VIEW == "shot":
    look_table = {{"北": Vector((0.0, 1.0, 0.0)), "东": Vector((1.0, 0.0, 0.0)), "南": Vector((0.0, -1.0, 0.0)), "西": Vector((-1.0, 0.0, 0.0))}}
    marked = shot_mark()
    if marked is None:
        look = look_table.get(str(SHOT_LOOK or ""), Vector((0.0, 1.0, 0.0)))
        origin = Vector((float(SHOT_EAST or 0), float(SHOT_NORTH or 0), float(SHOT_HEIGHT or 1.6)))
    else:
        origin = Vector((marked[0], marked[1], marked[2]))
        look = marked[3]
    for obj in bpy.data.objects:
        if obj.type == "MESH" and str(obj.name).endswith("朝向"):
            obj.hide_render = True
            obj.hide_set(True)
    aim = origin + look * 2.4
    if str(SHOT_AIM_HIGH).strip():
        aim = Vector((float(SHOT_AIM_EAST or 0), float(SHOT_AIM_NORTH or 0), float(SHOT_AIM_HIGH)))
    if str(SHOT_FOV or "").strip():
        fov = float(SHOT_FOV)
        if fov > 1.0:
            focal = 18.0 / math.tan(math.radians(min(120.0, fov) / 2.0))
    hidden = []
    for item in MADE:
        if not still_here(item):
            continue
        half_e = item["along_east"] / 2.0
        half_n = item["along_north"] / 2.0
        z0 = item["bottom"]
        z1 = item["bottom"] + item["height"]
        farthest = -1e9
        for dx in (-half_e, half_e):
            for dy in (-half_n, half_n):
                for dz in (z0, z1):
                    point = Vector((item["east"] + dx, item["north"] + dy, dz))
                    farthest = max(farthest, (point - origin).dot(look))
        if farthest < 0.05:
            hidden.append(item)
    posts.append(("shot", (origin.x, origin.y, origin.z), (aim.x, aim.y, aim.z), hidden))
elif VIEW == "adjust":
    origin = Vector((float(CAM_EAST), float(CAM_NORTH), float(CAM_HIGH)))
    aim = Vector((float(AIM_EAST), float(AIM_NORTH), float(AIM_HIGH)))
    look = aim - origin
    flat = Vector((look.x, look.y, 0.0))
    if flat.length < 1e-4:
        flat = Vector((0.0, 1.0, 0.0))
    else:
        flat = flat.normalized()
    hidden = list(facing_camera(flat))
    hidden.extend(item for item in MADE if item["kind"] in ("ceiling", "person") and still_here(item))
    if str(CAM_FOCAL).strip():
        focal = max(18.0, min(85.0, float(CAM_FOCAL)))
    half_h = math.atan(18.0 / focal)
    half_v = math.atan((36.0 * 9.0 / 16.0 / 2.0) / focal)
    tan_h = math.tan(half_h)
    tan_v = math.tan(half_v)
    back = origin - aim
    if back.length < 1e-4:
        back = Vector((-flat.x, -flat.y, 0.15))
    back = back.normalized()
    points = kept_points(hidden)
    far = max((origin - aim).length, 1.2)
    for _step in range(18):
        if in_perspective(aim + back * far, aim, points):
            break
        far *= 1.22
    near = max(0.8, far * 0.35)
    for _step in range(10):
        mid = (near + far) * 0.5
        if in_perspective(aim + back * mid, aim, points):
            far = mid
        else:
            near = mid
    origin = aim + back * far
    posts.append(("adjust", (origin.x, origin.y, origin.z), (aim.x, aim.y, aim.z), hidden, 0.0))
else:
    all_views = (
        ("north", "north", -1, Vector((0.0, 1.0, 0.0))),
        ("east", "east", -1, Vector((1.0, 0.0, 0.0))),
        ("south", "north", 1, Vector((0.0, -1.0, 0.0))),
        ("west", "east", 1, Vector((-1.0, 0.0, 0.0))),
    )
    views = all_views if not VIEW else tuple(item for item in all_views if item[0] == VIEW)
    if not views:
        raise RuntimeError("没有这一面的机位")
    for view_name, axis, sign, cardinal in views:
        hidden = rear_of(axis, sign) if inside else []
        loc, aim, ortho = frame_fill(kept_points(hidden), cardinal.normalized())
        posts.append((view_name, loc, aim, hidden, ortho))

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.view_settings.view_transform = "Standard"
scene.view_settings.exposure = 0.0
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.film_transparent = False
scene.render.image_settings.file_format = "PNG"
shading = scene.display.shading
shading.light = "FLAT"
shading.color_type = "MATERIAL"
for attr, value in (("show_object_outline", False), ("show_cavity", False), ("show_shadows", False), ("shadow_intensity", 0.0)):
    if hasattr(shading, attr):
        setattr(shading, attr, value)
if hasattr(shading, "background_type"):
    shading.background_type = "VIEWPORT"
if hasattr(shading, "background_color"):
    shading.background_color = (1.0, 1.0, 1.0)
if CLAY == "1":
    shading.light = "FLAT"
    shading.color_type = "OBJECT"
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if VIEW == "shot":
            obj.color = (0.97, 0.97, 0.95, 1.0)
        elif str(obj.name).endswith("朝向"):
            obj.color = (0.12, 0.12, 0.12, 1.0)
        elif str(obj.name).endswith("光源"):
            obj.color = (0.95, 0.72, 0.28, 1.0)
        else:
            obj.color = (0.97, 0.97, 0.95, 1.0)
    shading.background_type = "WORLD"
    if scene.world is not None:
        scene.world.color = (0.78, 0.78, 0.76)
    if hasattr(shading, "show_cavity"):
        shading.show_cavity = True
    if hasattr(shading, "cavity_type"):
        shading.cavity_type = "BOTH"
    if hasattr(shading, "cavity_valley_factor"):
        shading.cavity_valley_factor = 2.5
    if hasattr(shading, "cavity_ridge_factor"):
        shading.cavity_ridge_factor = 0.4
    if hasattr(shading, "show_shadows"):
        shading.show_shadows = True
    if hasattr(shading, "shadow_intensity"):
        shading.shadow_intensity = 0.22

def motion_pose(base, aim, dolly, rise, pan_deg, dip_deg=0.0):
    forward = Vector(aim) - Vector(base)
    flat = Vector((forward.x, forward.y, 0.0))
    if flat.length < 1e-4:
        flat = Vector((0.0, 1.0, 0.0))
    else:
        flat = flat.normalized()
    look = Matrix.Rotation(math.radians(float(pan_deg)), 4, "Z") @ forward
    loc = Vector(base) + flat * float(dolly) + Vector((0.0, 0.0, float(rise)))
    dip = math.radians(max(0.0, min(20.0, float(dip_deg))))
    level = Vector((look.x, look.y, 0.0))
    focus = loc + Vector((level.x * math.cos(dip), level.y * math.cos(dip), -level.length * math.sin(dip)))
    return loc, focus

def frame_of(tick, seconds, last):
    if seconds <= 0:
        return 1
    return max(1, min(last, 1 + int(round((float(tick) / seconds) * (last - 1)))))

def linearize(obj, step=False):
    data = obj.animation_data
    action = data.action if data is not None else None
    curves = getattr(action, "fcurves", None) if action is not None else None
    mode = "CONSTANT" if step else "LINEAR"
    for curve in curves or []:
        for point in curve.keyframe_points:
            point.interpolation = mode

def subject_stand(look):
    people = [item for item in MADE if item["kind"] == "person" and still_here(item)]
    subject = people[0] if people else central_subject()
    if subject is None:
        return None
    finite = [item for item in MADE if item["kind"] == "floor" and still_here(item) and item["along_east"] <= 20 and item["along_north"] <= 20]
    floor_z = (finite[0]["bottom"] + finite[0]["height"]) if finite else 0.0
    cam_z = floor_z + 1.60
    if abs(look.y) > 0.5:
        front = subject["north"] - math.copysign(subject["along_north"] / 2.0, look.y)
        cam_x = subject["east"]
        cam_y = front - look.y * 1.40
        aim_x = subject["east"]
        aim_y = subject["north"]
    else:
        front = subject["east"] - math.copysign(subject["along_east"] / 2.0, look.x)
        cam_y = subject["north"]
        cam_x = front - look.x * 1.40
        aim_x = subject["east"]
        aim_y = subject["north"]
    if finite:
        slab = finite[0]
        pad = 0.35
        cam_x = min(max(cam_x, slab["east"] - slab["along_east"] / 2.0 + pad), slab["east"] + slab["along_east"] / 2.0 - pad)
        cam_y = min(max(cam_y, slab["north"] - slab["along_north"] / 2.0 + pad), slab["north"] + slab["along_north"] / 2.0 - pad)
    return (cam_x, cam_y, cam_z), (aim_x, aim_y, cam_z)

if MOTION.strip() and "LOCK=shot" not in MOTION:
    seconds = 4.0
    fps = 8
    cams = []
    focals = []
    moves = []
    for raw in MOTION.splitlines():
        line = raw.strip()
        if line.startswith("SECONDS"):
            seconds = max(1.0, float(line.split("=", 1)[1]))
        elif line.startswith("FPS"):
            fps = max(4, int(float(line.split("=", 1)[1])))
        elif line.startswith("CAM"):
            fields = {{}}
            for part in line.split()[1:]:
                if "=" in part:
                    key, value = part.split("=", 1)
                    fields[key] = value
            cams.append(fields)
        elif line.startswith("FOCAL"):
            fields = {{}}
            for part in line.split()[1:]:
                if "=" in part:
                    key, value = part.split("=", 1)
                    fields[key] = value
            focals.append(fields)
        elif line.startswith("MOVE"):
            bits = line.split('"', 2)
            if len(bits) < 3:
                continue
            fields = {{"name": bits[1]}}
            for part in bits[2].split():
                if "=" in part:
                    key, value = part.split("=", 1)
                    fields[key] = value
            moves.append(fields)
    if not posts:
        raise RuntimeError("没有这一面的机位")
    name, location, target, hidden = posts[0]
    cardinals = {{
        "north": Vector((0.0, 1.0, 0.0)),
        "east": Vector((1.0, 0.0, 0.0)),
        "south": Vector((0.0, -1.0, 0.0)),
        "west": Vector((-1.0, 0.0, 0.0)),
    }}
    posed = subject_stand(cardinals.get(VIEW, Vector((0.0, 1.0, 0.0))))
    if posed is not None:
        location, target = posed
    for item in hidden:
        set_hidden(item, True)
    last = max(2, int(round(seconds * fps)))
    scene.frame_start = 1
    scene.frame_end = last
    scene.render.fps = fps
    scene.render.resolution_x = 854
    scene.render.resolution_y = 480
    cam_obj = camera(name, location, target)
    scene.camera = cam_obj
    def focal_now(tick):
        chosen = float(focal)
        best_t = -1.0
        for item in focals:
            try:
                mark = float(item.get("t", 0))
                mm = float(item.get("mm", chosen))
            except (TypeError, ValueError):
                continue
            if mark <= float(tick) + 1e-3 and mark >= best_t:
                best_t = mark
                chosen = mm
        return max(18.0, min(85.0, chosen))

    def box_at(item, tick):
        east = item["east"]
        north = item["north"]
        keys = []
        for fields in moves:
            if fields.get("name") != item["name"]:
                continue
            try:
                keys.append((float(fields.get("t", 0)), float(fields.get("east", east)), float(fields.get("north", north))))
            except (TypeError, ValueError):
                continue
        keys.sort()
        if not keys:
            return east, north
        if tick <= keys[0][0]:
            return keys[0][1], keys[0][2]
        if tick >= keys[-1][0]:
            return keys[-1][1], keys[-1][2]
        for left, right in zip(keys, keys[1:]):
            t0, e0, n0 = left
            t1, e1, n1 = right
            if t0 <= tick <= t1 and t1 > t0:
                blend = (tick - t0) / (t1 - t0)
                return e0 + (e1 - e0) * blend, n0 + (n1 - n0) * blend
        return east, north

    def cam_fields(tick):
        ordered = sorted(cams, key=lambda fields: float(fields.get("t", 0) or 0))
        if not ordered:
            return 0.0, 0.0, 0.0, 0.0
        def pick(key, default=0.0):
            prev = None
            nxt = None
            for fields in ordered:
                mark = float(fields.get("t", 0) or 0)
                if mark <= tick + 1e-4:
                    prev = (mark, fields)
                elif nxt is None:
                    nxt = (mark, fields)
                    break
            if prev is None:
                prev = (float(ordered[0].get("t", 0) or 0), ordered[0])
            if nxt is None or nxt[0] <= prev[0]:
                try:
                    return float(prev[1].get(key, default) or default)
                except (TypeError, ValueError):
                    return default
            try:
                v0 = float(prev[1].get(key, default) or default)
                v1 = float(nxt[1].get(key, default) or default)
            except (TypeError, ValueError):
                return default
            return v0 + (v1 - v0) * ((tick - prev[0]) / (nxt[0] - prev[0]))
        return pick("dolly"), pick("rise"), pick("pan"), pick("dip")

    def buried_in_wall(point):
        for item in MADE:
            if item["kind"] != "wall" or not still_here(item):
                continue
            if (
                abs(point.x - item["east"]) < item["along_east"] / 2.0 - 0.05
                and abs(point.y - item["north"]) < item["along_north"] / 2.0 - 0.05
                and item["bottom"] - 0.05 < point.z < item["bottom"] + item["height"] + 0.05
            ):
                return True
        return False

    def person_span(loc, tick):
        flat = Vector((target[0] - location[0], target[1] - location[1], 0.0))
        if flat.length < 1e-4:
            flat = Vector((0.0, 1.0, 0.0))
        else:
            flat = flat.normalized()
        best = None
        for item in MADE:
            if item["kind"] != "person" or not still_here(item):
                continue
            east, north = box_at(item, tick)
            along = (east - loc.x) * flat.x + (north - loc.y) * flat.y
            wide = item["along_east"] if abs(flat.y) >= abs(flat.x) else item["along_north"]
            deep = item["along_north"] if abs(flat.y) >= abs(flat.x) else item["along_east"]
            half = deep / 2.0
            if along + half <= 0.02:
                continue
            near = along - half
            if best is None or near < best[0]:
                best = (near, wide, flat)
        return best

    def frame_group(loc, focus, tick, mm, dolly):
        people = []
        for item in MADE:
            if item["kind"] != "person" or not still_here(item):
                continue
            east, north = box_at(item, tick)
            people.append((east, north, item))
        if len(people) < 2 or mm > 36.0 or float(dolly) > 0.2:
            return loc, focus, mm
        cx = sum(item[0] for item in people) / float(len(people))
        cy = sum(item[1] for item in people) / float(len(people))
        forward = Vector((focus.x - loc.x, focus.y - loc.y, 0.0))
        if forward.length < 1e-4:
            forward = Vector((1.0, 0.0, 0.0))
        else:
            forward = forward.normalized()
        side = Vector((-forward.y, forward.x, 0.0))
        span = 0.8
        for east, north, item in people:
            wide = item["along_north"] if abs(forward.x) >= abs(forward.y) else item["along_east"]
            lateral = abs((east - cx) * side.x + (north - cy) * side.y) + wide / 2.0 + 0.35
            span = max(span, lateral)
        chosen = float(mm)
        trial = loc
        for _try in range(8):
            dist = span / max((18.0 / max(chosen, 1.0)) * 0.68, 0.08)
            dist = max(1.8, dist)
            trial = Vector((cx, cy, loc.z)) - forward * dist
            if not buried_in_wall(trial):
                break
            chosen = max(18.0, chosen - 3.0)
        return trial, Vector((cx, cy, loc.z)), chosen

    def hold_props(loc, focus, tick, mm, dolly):
        if float(mm) <= 36.0 and float(dolly) <= 0.2:
            return loc, focus, mm
        people = []
        props = []
        for item in MADE:
            if not still_here(item) or item["kind"] not in {{"person", "prop"}}:
                continue
            east, north = box_at(item, tick)
            center_z = item["bottom"] + item["height"] * (0.55 if item["kind"] == "person" else 0.5)
            row = (east, north, center_z, item)
            if item["kind"] == "person":
                people.append(row)
            else:
                props.append(row)
        if not people or not props:
            return loc, focus, mm
        forward = Vector((focus.x - loc.x, focus.y - loc.y, 0.0))
        if forward.length < 1e-4:
            forward = Vector((0.0, 1.0, 0.0))
        else:
            forward = forward.normalized()
        px = sum(row[0] for row in props) / float(len(props))
        py = sum(row[1] for row in props) / float(len(props))
        pz = sum(row[2] for row in props) / float(len(props))
        hx = sum(row[0] for row in people) / float(len(people))
        hy = sum(row[1] for row in people) / float(len(people))
        hz = sum(row[2] for row in people) / float(len(people))
        aim = Vector((px * 0.6 + hx * 0.4, py * 0.6 + hy * 0.4, pz * 0.55 + hz * 0.45))
        head = max(row[2] + row[3]["height"] * 0.45 for row in people)
        low = min(row[2] - row[3]["height"] * 0.5 for row in props)
        half_v = max(abs(head - aim.z), abs(aim.z - low)) + 0.2
        side = Vector((-forward.y, forward.x, 0.0))
        half_h = 0.35
        for east, north, _cz, item in people + props:
            wide = item["along_north"] if abs(forward.x) >= abs(forward.y) else item["along_east"]
            lateral = abs((east - aim.x) * side.x + (north - aim.y) * side.y) + wide / 2.0
            half_h = max(half_h, lateral + 0.15)
        chosen = float(mm) if float(mm) <= 36.0 else min(float(mm), 35.0)
        trial = loc
        for _try in range(8):
            tan_h = 18.0 / max(chosen, 1.0)
            tan_v = 10.125 / max(chosen, 1.0)
            dist = max(half_h / max(tan_h * 0.7, 0.05), half_v / max(tan_v * 0.7, 0.05), 1.6)
            trial = Vector((aim.x, aim.y, loc.z)) - forward * dist
            if not buried_in_wall(trial):
                break
            chosen = max(24.0, chosen - 3.0)
            dist = max(1.6, dist - 0.35)
            trial = Vector((aim.x, aim.y, loc.z)) - forward * dist
        return trial, aim, chosen

    ticks = {{0.0, float(seconds)}}
    for fields in cams:
        try:
            ticks.add(float(fields.get("t", 0) or 0))
        except (TypeError, ValueError):
            continue
    for fields in moves:
        try:
            ticks.add(float(fields.get("t", 0) or 0))
        except (TypeError, ValueError):
            continue
    for fields in focals:
        try:
            ticks.add(float(fields.get("t", 0) or 0))
        except (TypeError, ValueError):
            continue
    for tick in sorted(ticks):
        if tick < -1e-4 or tick > float(seconds) + 1e-4:
            continue
        dolly, rise, pan, dip = cam_fields(tick)
        dolly = min(dolly, 1.40 - 0.55 * focal_now(tick) / 36.0)
        loc, focus = motion_pose(location, target, dolly, rise, pan, dip)
        span = person_span(loc, tick)
        if span is not None and (float(dolly) > 0.2 or focal_now(tick) > 36.0):
            near, wide, flat = span
            need = max(0.45, wide * 1.35 * focal_now(tick) / 36.0)
            if near < need:
                delta = flat * (near - need)
                loc = loc + delta
                focus = focus + delta
        loc, focus, grouped_mm = frame_group(loc, focus, tick, focal_now(tick), dolly)
        loc, focus, held_mm = hold_props(loc, focus, tick, focal_now(tick), dolly)
        for _step in range(24):
            if not buried_in_wall(loc):
                break
            forward = Vector((focus.x - loc.x, focus.y - loc.y, 0.0))
            if forward.length < 1e-4:
                break
            forward = forward.normalized()
            loc = loc + forward * 0.12
            focus = focus + forward * 0.12
        mm = min(focal_now(tick), grouped_mm, held_mm)
        span = person_span(loc, tick)
        if span is not None and span[0] > 0.2:
            fit = span[0] * 36.0 / max(span[1] * 1.35, 0.2)
            mm = max(18.0, min(mm, fit))
        cam_obj.location = loc
        direction = focus - loc
        if direction.length < 1e-6:
            direction = Vector((0.0, 0.0, -1.0))
        if abs(direction.normalized().z) > 0.98:
            cam_obj.rotation_euler = (0.0, 0.0, 0.0) if direction.z <= 0 else (math.pi, 0.0, 0.0)
        else:
            cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        mark = frame_of(tick, seconds, last)
        cam_obj.keyframe_insert("location", frame=mark)
        cam_obj.keyframe_insert("rotation_euler", frame=mark)
        cam_obj.data.lens = mm
        cam_obj.data.keyframe_insert(data_path="lens", frame=mark)
    linearize(cam_obj)
    linearize(cam_obj.data, True)
    for fields in moves:
        obj = bpy.data.objects.get(fields.get("name") or "")
        if obj is None:
            continue
        obj.location.x = float(fields.get("east", obj.location.x))
        obj.location.y = float(fields.get("north", obj.location.y))
        obj.keyframe_insert("location", frame=frame_of(fields.get("t", 0), seconds, last))
        linearize(obj)
    scene.render.filepath = os.path.join(OUT, "frame_")
    bpy.ops.render.render(animation=True)
else:
    def is_roof(item):
        if not still_here(item):
            return False
        if item["kind"] == "ceiling":
            return True
        label = item["name"]
        return "屋顶" in label or "天花" in label or "顶棚" in label or "穹顶" in label or "帐顶" in label or "吊顶" in label

    def control_level(item, desk):
        kind = item["kind"]
        if kind == "floor":
            return 0.80
        if kind == "wall":
            return 0.36
        if kind == "door":
            return 0.58
        if kind == "window":
            return 0.70
        if kind == "screen":
            return 0.18
        if kind == "ceiling":
            return 0.28
        if kind == "lamp":
            return 0.90
        if kind == "person":
            return 0.62
        if kind == "furniture":
            if item is desk:
                return 0.92
            if str(item.get("shape") or "") == "座":
                return 0.48
            return 0.68
        return 0.30

    def layout_blueprint(blocked, radius, solid=()):
        # Orthographic plate: volume edges only, pale lines on a blueprint ground.
        # The shot marker stays a solid volume. Wiring it would collapse the body and the stand.
        skip = set()
        for obj in solid:
            if obj is not None:
                skip.add(obj.name)
        for item in blocked:
            obj = item.get("obj")
            if obj is not None:
                skip.add(obj.name)
            mark = item.get("mark")
            if mark is not None:
                skip.add(mark.name)
        sources = [obj for obj in list(bpy.data.objects) if obj.type == "MESH" and obj.name not in skip]
        tool = bmesh.new()
        half = max(float(radius), 0.008)

        def box_between(start, end):
            span = end - start
            length = span.length
            if length < half:
                return
            axis = span / length
            helper = Vector((0.0, 0.0, 1.0))
            if abs(axis.z) > 0.85:
                helper = Vector((1.0, 0.0, 0.0))
            side = axis.cross(helper).normalized()
            lift = side.cross(axis).normalized()
            center = (start + end) * 0.5
            long = axis * (length * 0.5)
            wide = side * half
            tall = lift * half
            here = []
            for ix in (-1.0, 1.0):
                for iy in (-1.0, 1.0):
                    for iz in (-1.0, 1.0):
                        here.append(tool.verts.new(center + long * ix + wide * iy + tall * iz))
            tool.faces.new((here[0], here[1], here[3], here[2]))
            tool.faces.new((here[4], here[6], here[7], here[5]))
            tool.faces.new((here[0], here[4], here[5], here[1]))
            tool.faces.new((here[2], here[3], here[7], here[6]))
            tool.faces.new((here[0], here[2], here[6], here[4]))
            tool.faces.new((here[1], here[5], here[7], here[3]))

        drawn = []
        for obj in sources:
            mesh = obj.data
            if mesh is None or len(mesh.edges) == 0:
                continue
            world = obj.matrix_world
            for edge in mesh.edges:
                box_between(world @ mesh.vertices[edge.vertices[0]].co, world @ mesh.vertices[edge.vertices[1]].co)
            obj.hide_render = True
            drawn.append(obj)
        if not tool.verts:
            tool.free()
            return None, drawn
        wire_mesh = bpy.data.meshes.new("布局蓝图")
        tool.to_mesh(wire_mesh)
        tool.free()
        wire = bpy.data.objects.new("布局蓝图", wire_mesh)
        color = (0.78, 0.93, 1.0, 1.0)
        wire.color = color
        wire.data.materials.append(make_material("布局蓝图", color))
        bpy.context.scene.collection.objects.link(wire)
        return wire, drawn

    def paint_control():
        desk, _seat = desk_and_seat()
        for item in MADE:
            if not still_here(item):
                continue
            obj = item["obj"]
            if obj is None or not obj.data.materials:
                continue
            level = control_level(item, desk)
            obj.data.materials[0].diffuse_color = (level, level, level, 1.0)

    control_ready = [False]
    markers = place_shot_marker()

    if VIEW == "shot" and "LOCK=shot" in MOTION:
        # Same locked camera on every frame. Walkers move. The lens stays.
        seconds = 4.0
        fps = 8
        moves = []
        for raw in MOTION.splitlines():
            line = raw.strip()
            if line.startswith("SECONDS"):
                seconds = max(1.0, float(line.split("=", 1)[1]))
            elif line.startswith("FPS"):
                fps = max(4, int(float(line.split("=", 1)[1])))
            elif line.startswith("MOVE"):
                bits = line.split('"', 2)
                if len(bits) < 3:
                    continue
                fields = {{"name": bits[1]}}
                for part in bits[2].split():
                    if "=" in part:
                        key, value = part.split("=", 1)
                        fields[key] = value
                moves.append(fields)
        if not posts:
            raise RuntimeError("没有这一面的机位")
        name, location, target, hidden = posts[0][0], posts[0][1], posts[0][2], posts[0][3]
        for item in hidden:
            set_hidden(item, True)
        last = max(2, int(round(seconds * fps)))
        scene.frame_start = 1
        scene.frame_end = last
        scene.render.fps = fps
        cam_obj = camera(name, location, target)
        scene.camera = cam_obj
        for mark in (1, last):
            cam_obj.keyframe_insert("location", frame=mark)
            cam_obj.keyframe_insert("rotation_euler", frame=mark)
            cam_obj.data.keyframe_insert(data_path="lens", frame=mark)
        linearize(cam_obj)
        linearize(cam_obj.data, True)
        _NOSE = {{"东": 0.0, "北": math.pi / 2.0, "西": math.pi, "南": -math.pi / 2.0}}

        def face_delta(built, target):
            if built not in _NOSE or target not in _NOSE or built == target:
                return 0.0
            delta = _NOSE[target] - _NOSE[built]
            while delta > math.pi:
                delta -= math.pi * 2.0
            while delta < -math.pi:
                delta += math.pi * 2.0
            return delta

        def bake_scale(obj):
            sx, sy, sz = obj.scale
            if abs(sx - 1.0) < 1e-6 and abs(sy - 1.0) < 1e-6 and abs(sz - 1.0) < 1e-6:
                return
            for vert in obj.data.vertices:
                vert.co.x *= sx
                vert.co.y *= sy
                vert.co.z *= sz
            obj.scale = (1.0, 1.0, 1.0)

        def stick_mark(host):
            mark = bpy.data.objects.get(host.name + "朝向")
            if mark is None or mark.parent == host:
                return
            world = mark.matrix_world.copy()
            mark.parent = host
            mark.matrix_parent_inverse = host.matrix_world.inverted() @ world @ mark.matrix_basis.inverted()

        grouped = {{}}
        for fields in moves:
            grouped.setdefault(fields.get("name") or "", []).append(fields)
        for name, rows in grouped.items():
            obj = bpy.data.objects.get(name)
            if obj is None:
                continue
            built = ""
            for item in MADE:
                if item["name"] == name:
                    built = str(item.get("face") or "")
                    break
            delta = 0.0
            for row in rows:
                step = face_delta(built, str(row.get("face") or ""))
                if abs(step) > 1e-6:
                    delta = step
                    break
            if abs(delta) > 1e-6:
                bake_scale(obj)
            stick_mark(obj)
            for row in rows:
                obj.location.x = float(row.get("east", obj.location.x))
                obj.location.y = float(row.get("north", obj.location.y))
                frame = frame_of(row.get("t", 0), seconds, last)
                if abs(delta) > 1e-6:
                    obj.rotation_euler.z = delta if float(row.get("t") or 0) > 0 else 0.0
                    obj.keyframe_insert("rotation_euler", frame=frame)
                obj.keyframe_insert("location", frame=frame)
            linearize(obj)
        scene.render.filepath = os.path.join(OUT, "frame_")
        bpy.ops.render.render(animation=True)

    for post in posts:
        if VIEW == "shot" and "LOCK=shot" in MOTION:
            break
        name, location, target, hidden = post[0], post[1], post[2], post[3]
        ortho = post[4] if len(post) > 4 else 0.0
        if name in ("plate", "overlay"):
            flatten_walls_for_plate()
            scene.render.resolution_x = 1280
            scene.render.resolution_y = 720
            shading.light = "FLAT"
            shading.color_type = "OBJECT"
            if hasattr(shading, "show_shadows"):
                shading.show_shadows = False
            if hasattr(shading, "show_cavity"):
                shading.show_cavity = False
            if hasattr(shading, "background_type"):
                shading.background_type = "WORLD"
            if scene.world is not None:
                scene.world.color = (0.04, 0.13, 0.30)
            if name == "overlay":
                scene.render.film_transparent = True
                scene.render.image_settings.color_mode = "RGBA"
            else:
                scene.render.film_transparent = False
        elif not VIEW:
            scene.render.resolution_x = 640
            scene.render.resolution_y = 360
        roofs = [
            item for item in MADE
            if name in ("plate", "overlay") and (is_roof(item) or (item["kind"] == "lamp" and item["bottom"] > 2.4))
        ]
        for item in hidden + roofs:
            set_hidden(item, True)
        wire = None
        wired = []
        if name == "plate":
            wire, wired = layout_blueprint(hidden + roofs, max(0.012, float(ortho) * 0.0016), markers)
        elif name == "overlay":
            room = [item for item in MADE if item.get("kind") not in ("person", "prop")]
            for item in room:
                set_hidden(item, True)
            wire, wired = layout_blueprint(list(hidden) + roofs + room, max(0.012, float(ortho) * 0.0016), markers)
        scene.camera = camera(name, location, target, ortho)
        scene.render.filepath = os.path.join(OUT, name + ".png")
        bpy.ops.render.render(write_still=True)
        if wire is not None:
            bpy.data.objects.remove(wire, do_unlink=True)
        for obj in wired:
            obj.hide_render = False
        if CLAY == "1" and not VIEW and name != "plate":
            if not control_ready[0]:
                paint_control()
                control_ready[0] = True
            scene.camera = camera(name + "_set", location, target, ortho)
            shading.color_type = "MATERIAL"
            if hasattr(shading, "show_shadows"):
                shading.show_shadows = False
            if hasattr(shading, "show_cavity"):
                shading.show_cavity = False
            if scene.world is not None:
                scene.world.color = (0.16, 0.16, 0.16)
            scene.render.filepath = os.path.join(OUT, "control_" + name + ".png")
            bpy.ops.render.render(write_still=True)
            shading.color_type = "SINGLE"
            shading.single_color = (0.97, 0.97, 0.95)
            if hasattr(shading, "show_shadows"):
                shading.show_shadows = True
            if hasattr(shading, "shadow_intensity"):
                shading.shadow_intensity = 0.22
            if hasattr(shading, "show_cavity"):
                shading.show_cavity = True
            if scene.world is not None:
                scene.world.color = (0.78, 0.78, 0.76)
        for item in hidden + roofs:
            set_hidden(item, False)

if CLAY == "1" and not VIEW and not YAW:
    cell_of = {{"north": "左上", "east": "右上", "south": "左下", "west": "右下"}}
    look_flat = {{
        "north": (0.0, 1.0),
        "east": (1.0, 0.0),
        "south": (0.0, -1.0),
        "west": (-1.0, 0.0),
    }}
    cameras = {{post[0]: post for post in posts if post[0] in cell_of}}

    def mass_behind(item, loc, aim):
        look, _right, _up = view_basis(loc, aim)
        origin = Vector(loc)
        half_e = item["along_east"] / 2.0
        half_n = item["along_north"] / 2.0
        farthest = -1e9
        for dx in (-half_e, half_e):
            for dy in (-half_n, half_n):
                for dz in (item["bottom"], item["bottom"] + item["height"]):
                    point = Vector((item["east"] + dx, item["north"] + dy, dz))
                    farthest = max(farthest, (point - origin).dot(look))
        return farthest < 0.05

    def cell_phrase(item, view_name, post):
        # Same hidden set this camera already used to drop the near wall.
        if id(item) in {{id(one) for one in post[3]}} or mass_behind(item, post[1], post[2]):
            return "镜头后"
        look_east, look_north = look_flat[view_name]
        lateral = item["east"] * look_north + item["north"] * (-look_east)
        depth = item["east"] * look_east + item["north"] * look_north
        side = "左右中线" if abs(lateral) < 0.35 else ("画面右" if lateral > 0 else "画面左")
        far = "纵深中线" if abs(depth) < 0.35 else ("远离镜头" if depth > 0 else "靠近镜头")
        return side + "，" + far

    posed = []
    for item in MADE:
        if not still_here(item):
            continue
        place = {{}}
        for view_name, cell in cell_of.items():
            post = cameras.get(view_name)
            if post is not None:
                place[cell] = cell_phrase(item, view_name, post)
        posed.append({{
            "name": item["name"],
            "kind": item["kind"],
            "east": round(float(item["east"]), 3),
            "north": round(float(item["north"]), 3),
            "bottom": round(float(item["bottom"]), 3),
            "along_east": round(float(item["along_east"]), 3),
            "along_north": round(float(item["along_north"]), 3),
            "height": round(float(item["height"]), 3),
            "face": str(item.get("face") or ""),
            "pose": str(item.get("pose") or ""),
            "place": place,
        }})
    with open(os.path.join(OUT, "pose.json"), "w", encoding="utf-8") as handle:
        json.dump(posed, handle, ensure_ascii=False)

if VIEW == "shot":
    described = []
    for item in MADE:
        if not still_here(item):
            continue
        described.append({{
            "name": item["name"],
            "kind": item["kind"],
            "east": round(float(item["east"]), 3),
            "north": round(float(item["north"]), 3),
            "bottom": round(float(item["bottom"]), 3),
            "along_east": round(float(item["along_east"]), 3),
            "along_north": round(float(item["along_north"]), 3),
            "height": round(float(item["height"]), 3),
            "face": str(item.get("face") or ""),
            "pose": str(item.get("pose") or ""),
        }})
    with open(os.path.join(OUT, "describe.json"), "w", encoding="utf-8") as handle:
        json.dump(described, handle, ensure_ascii=False)
"""


def _windows_blender_exes() -> List[str]:
    roots: List[str] = []
    for key in ("ProgramW6432", "ProgramFiles"):
        value = str(os.environ.get(key) or "").strip()
        if value and value not in roots:
            roots.append(value)
    if r"C:\Program Files" not in roots:
        roots.append(r"C:\Program Files")
    found: List[str] = []
    for root in roots:
        base = os.path.join(root, "Blender Foundation")
        if not os.path.isdir(base):
            continue
        for name in os.listdir(base):
            path = os.path.join(base, name, "blender.exe")
            if os.path.isfile(path):
                found.append(path)
    return sorted(set(found))


def _bundled_blender() -> str:
    """Official Linux build unpacked by scripts/install_blender_linux.sh."""
    backend = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    for name in ("blender-launcher", "blender"):
        path = os.path.join(backend, ".blender", name)
        if os.path.isfile(path):
            return path
    return ""


def blender_executable() -> str:
    env = str(os.environ.get("BLENDER_EXE") or "").strip().strip('"')
    if env and os.path.isfile(env):
        return env
    found = shutil.which("blender")
    if found:
        return found
    bundled = _bundled_blender()
    if bundled:
        return bundled
    windows = _windows_blender_exes()
    if windows:
        return windows[-1]
    raise LayoutRenderError("本机没有 Blender，不能生成白模。")


def blender_process_env(exe: str) -> dict:
    """Prefer the Blender tree's lib/ so a machine without X11 can still start it."""
    env = os.environ.copy()
    lib_dir = os.path.join(os.path.dirname(os.path.abspath(exe)), "lib")
    if os.path.isdir(lib_dir):
        previous = str(env.get("LD_LIBRARY_PATH") or "")
        env["LD_LIBRARY_PATH"] = lib_dir if not previous else lib_dir + os.pathsep + previous
    return env


def orientation_lines(cell: Image.Image) -> Image.Image:
    """Turn each flat color into a boundary. The fill never reaches the sheet."""
    rgb = cell.convert("RGB")
    width, height = rgb.size
    src = rgb.load()
    out = Image.new("L", (width, height), 255)
    dst = out.load()
    for y in range(height):
        row = [src[x, y] for x in range(width)]
        below = [src[x, y + 1] for x in range(width)] if y + 1 < height else None
        for x, here in enumerate(row):
            right = row[x + 1] if x + 1 < width else None
            if right is not None and abs(here[0] - right[0]) + abs(here[1] - right[1]) + abs(here[2] - right[2]) >= 24:
                dst[x, y] = 0
            elif below is not None and abs(here[0] - below[x][0]) + abs(here[1] - below[x][1]) + abs(here[2] - below[x][2]) >= 24:
                dst[x, y] = 0
    return out.convert("RGB")


def _encode_clay_video(folder: str, fps: int) -> bytes:
    """Clay frames from the locked shot camera, kept as volume, not turned into lines."""
    import glob

    import imageio_ffmpeg

    frames = sorted(glob.glob(os.path.join(folder, "frame_*.png")))
    if not frames:
        raise LayoutRenderError("白模动画没有画面。")
    sequenced = os.path.join(folder, "clayseq")
    os.makedirs(sequenced, exist_ok=True)
    for index, path in enumerate(frames, start=1):
        Image.open(path).convert("RGB").save(os.path.join(sequenced, f"frame_{index:04d}.png"))
    out = os.path.join(folder, "anim.mp4")
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    completed = subprocess.run(
        [
            exe, "-y", "-framerate", str(max(4, int(fps or 8))),
            "-i", os.path.join(sequenced, "frame_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            out,
        ],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0 or not os.path.isfile(out):
        tail = ((completed.stderr or b"")).decode("utf-8", "replace")[-300:]
        raise LayoutRenderError(tail or "白模动画没有合成。")
    with open(out, "rb") as handle:
        return handle.read()


def _encode_line_video(folder: str, fps: int) -> bytes:
    import glob

    import imageio_ffmpeg

    frames = sorted(glob.glob(os.path.join(folder, "frame_*.png")))
    if not frames:
        raise LayoutRenderError("白模动画没有画面。")
    lined = os.path.join(folder, "lined")
    os.makedirs(lined, exist_ok=True)
    for index, path in enumerate(frames, start=1):
        orientation_lines(Image.open(path).convert("RGB")).save(os.path.join(lined, f"frame_{index:04d}.png"))
    out = os.path.join(folder, "anim.mp4")
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    completed = subprocess.run(
        [
            exe, "-y", "-framerate", str(max(4, int(fps or 8))),
            "-i", os.path.join(lined, "frame_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            out,
        ],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0 or not os.path.isfile(out):
        tail = ((completed.stderr or b"")).decode("utf-8", "replace")[-300:]
        raise LayoutRenderError(tail or "白模动画没有合成。")
    with open(out, "rb") as handle:
        return handle.read()


def _composite_quad(folder: str, volume: bool = False, prefix: str = "") -> bytes:
    """North, east, south, west, in that order, on one 16:9 sheet."""
    files = [prefix + name for name in ("north", "east", "south", "west")]
    missing = [name for name in files if not os.path.isfile(os.path.join(folder, name + ".png"))]
    if missing:
        raise LayoutRenderError("明暗轮廓没有生成。" if prefix else "白模四宫缺了一格。")
    sheet = Image.new("RGB", _SHEET, (255, 255, 255))
    for name, (left, top) in zip(files, ((0, 0), (_CELL[0], 0), (0, _CELL[1]), (_CELL[0], _CELL[1]))):
        image = Image.open(os.path.join(folder, name + ".png")).convert("RGB").resize(_CELL)
        cell = image if volume else orientation_lines(image)
        sheet.paste(cell, (left, top))
    draw = ImageDraw.Draw(sheet)
    draw.line((_CELL[0], 0, _CELL[0], _SHEET[1]), fill=(0, 0, 0), width=2)
    draw.line((0, _CELL[1], _SHEET[0], _CELL[1]), fill=(0, 0, 0), width=2)
    return _png_bytes(sheet)


def parse_layout_view(view: str = "", motion: str = "") -> dict:
    """The style sheet and a numbered yaw are gray volume. The four named views stay line plates."""
    chosen = str(view or "").strip().lower()
    clip = str(motion or "").strip()
    if chosen == "shot" and "LOCK=shot" in clip:
        return {"file": "shot", "yaw": "", "clay": "1", "volume": True, "motion": clip}
    if chosen in {"plate", "shot", "adjust", "overlay"}:
        return {"file": chosen, "yaw": "", "clay": "1", "volume": True, "motion": ""}
    if chosen.isdigit():
        if clip:
            raise LayoutRenderError("斜角机位不叠动画")
        yaw = str(int(chosen) % 360)
        return {"file": yaw, "yaw": yaw, "clay": "1", "volume": True, "motion": ""}
    if clip and chosen not in {"north", "east", "south", "west"}:
        raise LayoutRenderError("没有这一面的机位")
    if chosen and chosen not in {"north", "east", "south", "west"}:
        raise LayoutRenderError("没有这一面的机位")
    volume = not chosen and not clip
    return {"file": chosen, "yaw": "", "clay": "1" if volume else "0", "volume": volume, "motion": clip}


def white_model_source(script: str, view: str = "", motion: str = "", shot: dict = None, eye: str = "") -> str:
    """The Python file Blender runs for this mass() script and this camera."""
    parsed = parse_layout_view(view, motion)
    chosen = parsed["file"]
    clip = parsed["motion"]
    camera = shot if isinstance(shot, dict) else {}
    adjust = camera if str(view or "").strip().lower() == "adjust" else {}
    marker = {} if adjust else camera
    payload = base64.b64encode(str(script or "").encode("utf-8")).decode("ascii")
    motion_b64 = base64.b64encode(clip.encode("utf-8")).decode("ascii")

    def _meter(key):
        value = adjust.get(key)
        return "" if value is None or value == "" else value

    return _BLENDER_TEMPLATE.format(
        script_b64=payload,
        view="" if parsed["yaw"] else chosen,
        yaw=parsed["yaw"],
        clay=parsed["clay"],
        motion_b64=motion_b64,
        shot_east="" if marker.get("east") is None else marker.get("east"),
        shot_north="" if marker.get("north") is None else marker.get("north"),
        shot_height="" if marker.get("height") is None else marker.get("height"),
        shot_look=str(marker.get("look") or ""),
        shot_fov="" if marker.get("field") in (None, "") else marker.get("field"),
        shot_aim_east="" if marker.get("aim_east") in (None, "") else marker.get("aim_east"),
        shot_aim_north="" if marker.get("aim_north") in (None, "") else marker.get("aim_north"),
        shot_aim_high="" if marker.get("aim_high") in (None, "") else marker.get("aim_high"),
        cam_east=_meter("east"),
        cam_north=_meter("north"),
        cam_high=_meter("high"),
        aim_east=_meter("aim_east"),
        aim_north=_meter("aim_north"),
        aim_high=_meter("aim_high"),
        cam_focal=_meter("focal"),
        cam_eye=str(eye or ""),
    )


def _read_pose(folder: str, pose_out) -> None:
    if pose_out is None:
        return
    path = os.path.join(folder, "pose.json")
    if not os.path.isfile(path):
        return
    try:
        rows = json.loads(open(path, encoding="utf-8").read())
    except (OSError, json.JSONDecodeError):
        return
    if isinstance(rows, list):
        pose_out.extend(row for row in rows if isinstance(row, dict))


def _read_describe(folder: str, describe_out) -> None:
    if describe_out is None:
        return
    path = os.path.join(folder, "describe.json")
    if not os.path.isfile(path):
        return
    try:
        rows = json.loads(open(path, encoding="utf-8").read())
    except (OSError, json.JSONDecodeError):
        return
    if isinstance(rows, list):
        describe_out.extend(row for row in rows if isinstance(row, dict))


def _render_white_model_images(script: str, view: str = "", motion: str = "", shot: dict = None, describe_out=None, pose_out=None, eye: str = "") -> tuple:
    """Render the model's mass() script.

    An empty view is the four-view gray sheet. A whole number is that yaw's
    gray plate. north, east, south, or west is one 16:9 line plate looking
    that way. Motion renders that named view as a white-model clip.
    """
    parsed = parse_layout_view(view, motion)
    chosen = parsed["file"]
    clip = parsed["motion"]
    exe = blender_executable()
    body = white_model_source(script, view, motion, shot, eye=eye)
    with tempfile.TemporaryDirectory(prefix="aistory-clay-") as folder:
        script_path = os.path.join(folder, "white_model.py")
        with open(script_path, "w", encoding="utf-8") as handle:
            handle.write(body)
        try:
            completed = subprocess.run(
                [exe, "--background", "--python", script_path, "--", folder],
                capture_output=True,
                timeout=420 if clip else 180,
                check=False,
                env=blender_process_env(exe),
            )
        except subprocess.TimeoutExpired as exc:
            raise LayoutRenderError("白模渲染超时。") from exc
        if clip:
            if completed.returncode != 0:
                log = ((completed.stderr or b"") + b"\n" + (completed.stdout or b"")).decode("utf-8", "replace")
                tail = " ".join(line.strip() for line in log.splitlines() if line.strip())[-400:]
                raise LayoutRenderError(tail or "白模动画渲染失败。")
            fps = 8
            for line in clip.splitlines():
                if line.strip().upper().startswith("FPS"):
                    try:
                        fps = int(float(line.split("=", 1)[1]))
                    except ValueError:
                        fps = 8
            encoded = _encode_clay_video(folder, fps) if "LOCK=shot" in clip else _encode_line_video(folder, fps)
            return encoded, b"", b"", b""
        if completed.returncode != 0:
            log = ((completed.stderr or b"") + b"\n" + (completed.stdout or b"")).decode("utf-8", "replace")
            tail = " ".join(line.strip() for line in log.splitlines() if line.strip())[-400:]
            raise LayoutRenderError(tail or "白模渲染失败。")
        if not chosen:
            _read_pose(folder, pose_out)
            quad = _composite_quad(folder, volume=parsed["volume"])
            plate_path = os.path.join(folder, "plate.png")
            if parsed["volume"] and not os.path.isfile(plate_path):
                raise LayoutRenderError("布局板没有生成。")
            plate = b""
            control = b""
            line = b""
            if parsed["volume"]:
                plate = _png_bytes(Image.open(plate_path).convert("RGB"))
                control = _composite_quad(folder, volume=True, prefix="control_")
                line = _composite_quad(folder, volume=False, prefix="control_")
            return quad, plate, control, line
        image_path = os.path.join(folder, chosen + ".png")
        if not os.path.isfile(image_path):
            raise LayoutRenderError("白模渲染失败。")
        _read_describe(folder, describe_out)
        if chosen == "overlay":
            return _png_bytes(Image.open(image_path).convert("RGBA")), b"", b"", b""
        frame = Image.open(image_path).convert("RGB")
        if not parsed["volume"]:
            frame = orientation_lines(frame)
        return _png_bytes(frame), b"", b"", b""


def render_opening_reference(script: str, eye: str = "") -> tuple:
    """Layout plate, four-view sheet, and the subject rows Blender wrote."""
    pose: List = []
    rendered = _render_white_model_images(script, "", "", pose_out=pose, eye=eye)
    return rendered[0], rendered[1], rendered[2], rendered[3], pose


def render_layout_bundle(script: str) -> tuple:
    """White-clay four-grid, the layout plate, the contour, and the line sheet."""
    return _render_white_model_images(script, "", "")


def render_white_model(script: str, view: str = "", motion: str = "", shot: dict = None, describe_out=None) -> bytes:
    """Render the model's mass() script.

    An empty view is the four-view gray sheet. A whole number is that yaw's
    gray plate. north, east, south, or west is one 16:9 line plate looking
    that way. shot is one perspective clay camera at the beat's framing position.
    Motion renders that named view as a white-model clip.
    A shot also writes describe.json; pass describe_out to collect those rows.
    """
    rendered = _render_white_model_images(script, view, motion, shot, describe_out=describe_out)
    return rendered[0]


def _png_bytes(image: Image.Image) -> bytes:
    import io

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
