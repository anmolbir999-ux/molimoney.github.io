"""Builds a cozy, warm-lit desk room in Blender and renders a set of camera-move clips.

Run (renders every shot into youtube/room/shots/<name>.mp4):
  blender -b --python youtube/room/build_room.py -- [--shots desk_wide,laptop] [--samples 24] [--res 720] [--fps 24]

The clips are rendered once and committed; every video reuses and mixes them.
"""

import math
import os
import random
import subprocess
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "shots")
rnd = random.Random(7)


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    opts = {"shots": "", "samples": "24", "res": "720", "fps": "24", "seconds": "4", "still": ""}
    for i in range(0, len(argv) - 1, 2):
        opts[argv[i].lstrip("-")] = argv[i + 1]
    return opts


def hex_rgb(h):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, 1.0)


_mats = {}


def mat(color, rough=0.6, emit=0.0, metal=0.0):
    key = (color, rough, emit, metal)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(f"m_{color}_{emit}")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = hex_rgb(color)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = hex_rgb(color)
        b.inputs["Emission Strength"].default_value = emit
    _mats[key] = m
    return m


def wood(color, scale=6.0, stripes=40.0):
    """Wood: base colour with darker grain stripes from a wave texture."""
    key = ("wood", color, scale)
    if key in _mats:
        return _mats[key]
    m = bpy.data.materials.new(f"wood_{color}")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.55
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = scale
    wave.inputs["Distortion"].default_value = 3.0
    wave.inputs["Detail"].default_value = 2.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    base = hex_rgb(color)
    ramp.color_ramp.elements[0].color = tuple(c * 0.72 for c in base[:3]) + (1,)
    ramp.color_ramp.elements[1].color = base
    ramp.color_ramp.elements[0].position = 0.35
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    _mats[key] = m
    return m


def box(name, loc, dims, material, bevel=0.012, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.name = name
    o.scale = dims
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 3
    o.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return o


def cyl(name, loc, r, depth, material, verts=48, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.object
    o.name = name
    o.data.materials.append(material)
    mod = o.modifiers.new("bevel", "BEVEL"); mod.width = min(0.01, r * 0.2); mod.segments = 2
    bpy.ops.object.shade_smooth()
    return o


def sphere(name, loc, r, material, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=32, ring_count=16)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    o.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return o


def text(body, loc, size, material, rot=(math.pi / 2, 0, 0), extrude=0.002):
    bpy.ops.object.text_add(location=loc, rotation=rot)
    o = bpy.context.object
    o.data.body = body
    o.data.size = size
    o.data.extrude = extrude
    o.data.align_x = "CENTER"
    o.data.materials.append(material)
    return o


# ------------------------------------------------------------------ the room

def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene

    # shell: back wall y=+2, left wall x=-3, right wall x=+3 (with a window), floor, ceiling
    sage, cream = mat("#7d8a6a", 0.85), mat("#efe4cf", 0.8)
    box("floor", (0, 0, -0.05), (6.4, 6.4, 0.1), wood("#9a5d33", 2.5), bevel=0)
    for i in range(16):  # floor planks
        box(f"plank{i}", (-3.2 + i * 0.4, 0, 0.0005), (0.006, 6.4, 0.001), mat("#5e3518", 0.7), bevel=0)
    box("ceiling", (0, 0, 2.85), (6.4, 6.4, 0.1), cream, bevel=0)
    box("wall_back", (0, 2.05, 1.4), (6.4, 0.1, 2.9), sage, bevel=0)
    box("wall_left", (-3.05, 0, 1.4), (0.1, 6.4, 2.9), sage, bevel=0)
    # right wall in pieces around a window opening (x=3.05, window y in [-0.2, 1.2], z in [0.95, 2.15])
    box("wall_r1", (3.05, -1.85, 1.4), (0.1, 3.3, 2.9), sage, bevel=0)
    box("wall_r2", (3.05, 1.65, 1.4), (0.1, 0.9, 2.9), sage, bevel=0)
    box("wall_r3", (3.05, 0.5, 0.475), (0.1, 1.4, 0.95), sage, bevel=0)
    box("wall_r4", (3.05, 0.5, 2.5), (0.1, 1.4, 0.7), sage, bevel=0)
    for z in [0.95 + k * 0.09 for k in range(14)]:  # blinds: these cast the striped sunlight
        box(f"blind{z:.2f}", (2.97, 0.5, z), (0.02, 1.36, 0.035), mat("#f3ead8", 0.5), bevel=0.004, rot=(0.0, 0.45, 0))
    # wainscoting (cream lower walls with a rail)
    box("wains_back", (0, 1.99, 0.5), (6.3, 0.03, 1.0), cream)
    box("wains_left", (-2.99, 0, 0.5), (0.03, 6.3, 1.0), cream)
    box("rail_back", (0, 1.97, 1.0), (6.3, 0.05, 0.05), mat("#f7eedd", 0.5))
    box("rail_left", (-2.97, 0, 1.0), (0.05, 6.3, 0.05), mat("#f7eedd", 0.5))
    for x in (-2.2, -0.9, 0.4, 1.7):
        box(f"panel{x}", (x, 1.975, 0.5), (0.9, 0.01, 0.7), mat("#e6d8bd", 0.8), bevel=0.004)

    # desk
    dwood = wood("#c46f34", 3.0)
    box("desk_top", (0, 1.55, 0.74), (1.9, 0.8, 0.05), dwood, bevel=0.015)
    for x in (-0.88, 0.88):
        box(f"desk_leg{x}", (x, 1.55, 0.36), (0.07, 0.72, 0.72), dwood)
    box("drawer", (0.55, 1.55, 0.62), (0.7, 0.74, 0.18), dwood)
    box("drawer_knob", (0.55, 1.17, 0.62), (0.08, 0.02, 0.02), mat("#d9b25a", 0.3, metal=0.8))

    # laptop (screen faces the room, -y)
    alu, keys = mat("#c9c7c2", 0.35, metal=0.6), mat("#26262a", 0.6)
    box("lap_base", (0, 1.45, 0.775), (0.62, 0.42, 0.018), alu, bevel=0.008)
    for r in range(5):
        for c in range(12):
            box(f"key{r}{c}", (-0.26 + c * 0.047, 1.33 + r * 0.04, 0.786), (0.038, 0.032, 0.006), keys, bevel=0.002)
    lid = box("lap_lid", (0, 1.67, 0.98), (0.62, 0.016, 0.4), alu, bevel=0.008, rot=(math.radians(-12), 0, 0))
    scr = box("lap_screen", (0, 1.658, 0.985), (0.56, 0.004, 0.34), mat("#e9edf2", 0.2, emit=1.2), bevel=0,
              rot=(math.radians(-12), 0, 0))
    box("lap_bar", (0, 1.656, 1.12), (0.56, 0.005, 0.03), mat("#2b6cb0", 0.3, emit=1.2), bevel=0, rot=(math.radians(-12), 0, 0))
    del lid, scr

    # phone, mug, notebooks, desk lamp (glowing ball), crumpled paper
    box("phone", (0.6, 1.3, 0.772), (0.09, 0.18, 0.012), mat("#141416", 0.25), bevel=0.01, rot=(0, 0, 0.25))
    box("phone_screen", (0.6, 1.3, 0.7785), (0.082, 0.17, 0.001), mat("#1f2a44", 0.1, emit=0.4), bevel=0, rot=(0, 0, 0.25))
    cyl("mug", (0.42, 1.72, 0.82), 0.045, 0.1, mat("#d9643a", 0.4))
    cyl("mug_coffee", (0.42, 1.72, 0.867), 0.04, 0.005, mat("#3b2416", 0.2))
    for i, (col, h) in enumerate((("#2f6b4f", 0.03), ("#e3c06b", 0.025), ("#b7472a", 0.03))):
        box(f"book_stack{i}", (-0.55, 1.32, 0.77 + 0.03 * i + h / 2), (0.3, 0.22, h), mat(col, 0.7),
            rot=(0, 0, 0.1 * (i - 1)))
    cyl("lamp_base", (-0.62, 1.75, 0.775), 0.09, 0.03, mat("#6b4a2e", 0.4))
    cyl("lamp_neck", (-0.62, 1.75, 0.83), 0.035, 0.09, mat("#6b4a2e", 0.4))
    sphere("lamp_ball", (-0.62, 1.75, 0.95), 0.1, mat("#cfe7f2", 0.1, emit=6.0))
    for i in range(3):
        sphere(f"paper{i}", (-0.15 + i * 0.12, 1.2 + (i % 2) * 0.05, 0.79), 0.035, mat("#f4efe4", 0.9), scale=(1, 0.9, 0.8))

    # chair (back rest) in front of the desk
    box("chair_seat", (0.0, 0.85, 0.48), (0.5, 0.48, 0.06), mat("#2e4a6e", 0.6), bevel=0.02)
    box("chair_back", (0.0, 0.62, 0.85), (0.5, 0.06, 0.6), mat("#2e4a6e", 0.6), bevel=0.03)
    cyl("chair_post", (0.0, 0.85, 0.24), 0.03, 0.45, mat("#222222", 0.4))

    # poster with a sun and DEADLINE
    box("poster", (-0.1, 1.985, 1.75), (0.75, 0.01, 0.95), mat("#efe2c4", 0.8), bevel=0.004)
    box("poster_frame", (-0.1, 1.995, 1.75), (0.8, 0.01, 1.0), mat("#1d1d1f", 0.5), bevel=0.004)
    cyl("poster_sun", (-0.1, 1.975, 1.85), 0.22, 0.004, mat("#e2522f", 0.7), rot=(math.pi / 2, 0, 0))
    cyl("poster_sun2", (-0.1, 1.972, 1.85), 0.13, 0.004, mat("#f0a23a", 0.7), rot=(math.pi / 2, 0, 0))
    text("DEADLINE", (-0.1, 1.975, 1.42), 0.12, mat("#1d1d1f", 0.6))

    # sticky notes and a small framed picture
    for i, (col, x, z) in enumerate((("#ffd84d", 0.55, 1.45), ("#ff9ec4", 0.7, 1.55), ("#8ee3c8", 0.62, 1.7))):
        box(f"sticky{i}", (x, 1.985, z), (0.12, 0.004, 0.12), mat(col, 0.8), bevel=0.002, rot=(0, rnd.uniform(-0.2, 0.2), 0))
    box("frame", (-1.0, 1.985, 1.55), (0.3, 0.012, 0.24), mat("#f5f0e6", 0.6), bevel=0.004)
    box("frame_pic", (-1.0, 1.975, 1.55), (0.24, 0.004, 0.18), mat("#7fb6d9", 0.7), bevel=0)
    box("frame_hill", (-1.0, 1.972, 1.5), (0.2, 0.004, 0.06), mat("#4f9a4a", 0.7), bevel=0, rot=(0, 0.3, 0))

    # door on the back wall, right side
    dwood2 = wood("#8f4a24", 2.0)
    box("door", (2.0, 1.985, 1.05), (0.95, 0.06, 2.1), dwood2)
    for z in (0.55, 1.5):
        box(f"door_panel{z}", (2.0, 1.95, z), (0.7, 0.02, 0.7), wood("#7c3e1d", 2.0), bevel=0.01)
    sphere("door_knob", (1.65, 1.93, 1.0), 0.035, mat("#d9b25a", 0.25, metal=0.9))
    box("door_frame", (2.0, 1.99, 1.08), (1.1, 0.05, 2.2), mat("#f3ead8", 0.6))
    box("door_sign", (2.0, 1.945, 1.35), (0.18, 0.005, 0.1), mat("#ffd84d", 0.7), bevel=0.002)

    # bookshelf on the left wall with lots of colourful books, LED strips and an ivy plant
    sw = wood("#6a2f1a", 3.0)
    sx, sy = -2.78, 0.9
    box("shelf_back", (sx - 0.15, sy, 1.05), (0.03, 1.3, 2.1), sw)
    for y in (sy - 0.64, sy + 0.64):
        box(f"shelf_side{y}", (sx, y, 1.05), (0.34, 0.04, 2.1), sw)
    for k, z in enumerate((0.05, 0.55, 1.05, 1.55, 2.08)):
        box(f"shelf{k}", (sx, sy, z), (0.34, 1.3, 0.035), sw)
        if k < 4:
            box(f"led{k}", (sx + 0.1, sy, z + 0.47), (0.01, 1.2, 0.008), mat("#fff1d6", 0.2, emit=8.0), bevel=0)
            y = sy - 0.6
            colors = ["#2f6b4f", "#b7472a", "#e3c06b", "#1f3d6b", "#f0ede6", "#7a2e2e", "#3f7f6a", "#c9853f"]
            while y < sy + 0.55:
                w = rnd.uniform(0.03, 0.06)
                h = rnd.uniform(0.28, 0.42)
                lean = rnd.random() < 0.12
                box(f"bk{k}_{y:.2f}", (sx + 0.02, y + w / 2, z + 0.02 + h / 2), (0.24, w, h),
                    mat(rnd.choice(colors), 0.65), bevel=0.004, rot=(0.25 if lean else 0, 0, 0))
                y += w + rnd.uniform(0.0, 0.01)
    cyl("pot", (sx, sy + 0.4, 2.18), 0.09, 0.14, mat("#c2683c", 0.6))
    green = mat("#3f8a3a", 0.6)
    for i in range(9):
        sphere(f"leaf{i}", (sx + rnd.uniform(-0.06, 0.06), sy + 0.4 + rnd.uniform(-0.08, 0.08), 2.28 + rnd.uniform(0, 0.08)),
               0.05, green, scale=(1, 0.6, 0.35))
    for i in range(14):  # hanging ivy
        sphere(f"ivy{i}", (sx + 0.17, sy + 0.62 + 0.01 * math.sin(i), 2.15 - i * 0.11), 0.035, green, scale=(0.5, 1, 0.7))
    sphere("pawn", (sx, sy - 0.3, 1.66), 0.06, mat("#e0b43a", 0.4), scale=(1, 1, 1.6))

    # lights: warm sun through the blinds, the desk lamp, a soft fill, dim warm world
    bpy.ops.object.light_add(type="SUN", location=(6, 0.5, 4))
    sun = bpy.context.object
    sun.data.energy = 6.5
    sun.data.color = (1.0, 0.82, 0.6)
    sun.data.angle = math.radians(1.5)
    sun.rotation_euler = (0, math.radians(58), math.radians(-12))
    sun.rotation_euler = (math.radians(0), math.radians(-55), math.radians(180 + 8))
    bpy.ops.object.light_add(type="POINT", location=(-0.62, 1.7, 1.0))
    bpy.context.object.data.energy = 60
    bpy.context.object.data.color = (0.85, 0.95, 1.0)
    bpy.context.object.data.shadow_soft_size = 0.1
    bpy.ops.object.light_add(type="AREA", location=(0.5, -1.5, 2.6))
    fill = bpy.context.object
    fill.data.energy = 130
    fill.data.size = 3
    fill.data.color = (1.0, 0.9, 0.78)
    fill.rotation_euler = (math.radians(40), 0, 0)
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.36, 0.24, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.28
    sc.world = world

    # camera + look-at target
    bpy.ops.object.empty_add(location=(0, 1.5, 0.9))
    target = bpy.context.object
    target.name = "target"
    bpy.ops.object.camera_add(location=(0, -1, 1.4))
    cam = bpy.context.object
    cam.data.sensor_width = 36
    con = cam.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = target
    cam.data.dof.aperture_fstop = 2.8
    sc.camera = cam
    return cam, target


# (start cam, end cam, start target, end target, lens mm)
SHOTS = {
    "desk_wide":      ((0.9, -0.9, 1.45), (0.55, -0.4, 1.35), (0.0, 1.55, 0.95), (0.0, 1.55, 0.92), 24),
    "laptop":         ((0.28, 0.55, 1.12), (0.12, 0.8, 1.06), (0.0, 1.62, 0.97), (0.0, 1.64, 0.98), 30),
    "phone_desk":     ((0.95, 0.75, 1.35), (0.8, 0.95, 1.2), (0.6, 1.3, 0.77), (0.6, 1.3, 0.77), 30),
    "bookshelf":      ((-1.3, -0.5, 1.5), (-1.35, 0.6, 1.35), (-2.75, 0.4, 1.4), (-2.75, 1.2, 1.1), 24),
    "door":           ((0.9, -0.3, 1.35), (1.25, 0.3, 1.25), (2.0, 1.95, 1.2), (2.0, 1.95, 1.15), 26),
    "lamp_corner":    ((-0.05, 0.85, 1.05), (-0.25, 0.9, 1.02), (-0.62, 1.75, 0.92), (-0.55, 1.7, 0.9), 34),
    "room_overview":  ((2.4, -2.2, 2.3), (1.6, -2.4, 2.2), (-0.6, 1.2, 0.8), (-0.9, 1.0, 0.8), 18),
    "window_light":   ((1.2, -0.6, 1.25), (1.5, -0.2, 1.2), (2.9, 0.6, 1.4), (2.9, 0.4, 1.35), 24),
    "poster_wall":    ((0.3, 0.3, 1.2), (0.2, 0.5, 1.55), (-0.1, 1.98, 1.25), (-0.1, 1.98, 1.75), 26),
    "desk_topdown":   ((0.1, 1.05, 2.05), (0.0, 1.15, 1.85), (0.05, 1.5, 0.76), (0.0, 1.5, 0.76), 26),
}


def render(cam, target, name, spec, opts):
    sc = bpy.context.scene
    fps, secs = int(opts["fps"]), float(opts["seconds"])
    n = int(fps * secs)
    (c0, c1, t0, t1, lens) = spec
    cam.animation_data_clear(); target.animation_data_clear()
    cam.data.lens = lens
    for f, c, t in ((1, c0, t0), (n, c1, t1)):
        cam.location = Vector(c); target.location = Vector(t)
        cam.keyframe_insert("location", frame=f); target.keyframe_insert("location", frame=f)
    for o in (cam, target):  # smooth ease-in/out moves
        for fc in o.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "SINE"; kp.easing = "EASE_IN_OUT"
    sc.frame_start, sc.frame_end = 1, (1 if opts["still"] else n)
    if opts["still"]:
        sc.frame_set(n // 2)
        sc.frame_start = sc.frame_end = n // 2
    d = os.path.join(OUT, f"_{name}")
    os.makedirs(d, exist_ok=True)
    sc.render.filepath = os.path.join(d, "f")
    bpy.ops.render.render(animation=True)
    if opts["still"]:
        return
    mp4 = os.path.join(OUT, f"{name}.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(d, "f%04d.png"),
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4], check=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    os.rmdir(d)
    print(f"[room] wrote {mp4}", flush=True)


def main():
    opts = args()
    cam, target = build()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = int(opts["samples"])
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.render.resolution_y = int(opts["res"]) * 16 // 9
    sc.render.resolution_x = int(opts["res"])
    sc.render.fps = int(opts["fps"])
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.use_persistent_data = True
    os.makedirs(OUT, exist_ok=True)
    names = [s for s in opts["shots"].split(",") if s] or list(SHOTS)
    for name in names:
        render(cam, target, name, SHOTS[name], opts)


main()
