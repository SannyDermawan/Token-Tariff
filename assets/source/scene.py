"""The film scene, built from code. Everything is modelled here; no stock assets.

    python assets/source/scene.py --frame 0 --out /tmp/f.png          # one frame
    python assets/source/scene.py --range 0 200 4 --outdir frames     # worker 0, every 4th
    python assets/source/scene.py --save assets/source/film.blend

Works with `pip install bpy` or inside Blender 5.3 (blender -b -P scene.py -- ...).
Axes: the red cloth hangs at y=0 and the camera backs away along -y.
"""
import argparse
import math
import random
import sys
from pathlib import Path

import bpy  # isort: skip  (bpy has to load before bmesh)
import bmesh
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
TEX = HERE / "textures"
N_FRAMES = 121
RED = (1.0, 0.0, 0.001518, 1)  # #FF0005 in linear light
rnd = random.Random(11)

# chapter: camera distance from the cloth, camera height, horizon position (0 = frame centre, + = up)
KEYS = [(0.0, 3.30, 1.32, 0.135), (0.2, 6.1, 1.42, 0.085), (0.4, 11.0, 1.75, 0.045), (0.6, 21.0, 2.95, 0.03),
        (0.8, 38.6, 2.65, 0.0), (1.0, 50.0, 2.55, -0.02)]


# ------------------------------------------------------------------ materials
def nodes(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out


def principled(name, color, rough=0.5, metal=0.0, bump=0.0, scale=8.0, stretch=(1, 1, 1), var=0.35, coat=0.0,
               detail=8.0, sheen=0.0):
    m, nt, out = nodes(name)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Sheen Weight"].default_value = sheen
    if not (bump or var):
        b.inputs["Base Color"].default_value = (*color, 1)
        return m
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = stretch
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    nz.inputs["Distortion"].default_value = 0.6
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nt.links.new(mp.outputs[0], nz.inputs["Vector"])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = 0.3, 0.72
    cr.color_ramp.elements[0].color = (*[c * (1 - var) for c in color], 1)
    cr.color_ramp.elements[1].color = (*[min(1, c * (1 + var)) for c in color], 1)
    nt.links.new(nz.outputs[0], cr.inputs[0])
    nt.links.new(cr.outputs[0], b.inputs["Base Color"])
    if bump:
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.02
        nt.links.new(nz.outputs[0], bp.inputs["Height"])
        nt.links.new(bp.outputs[0], b.inputs["Normal"])
    return m


def blocks(name, plane, color=(0.20, 0.135, 0.085)):
    """Coursed stone. plane says which object axes run along the wall."""
    m = principled(name, color, 0.9, bump=0.5, scale=5, var=0.22)
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    base, bump = b.inputs["Base Color"].links[0].from_socket, b.inputs["Normal"].links[0].from_node
    tc = next(n for n in nt.nodes if n.type == "TEX_COORD")
    sep, com = nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeCombineXYZ")
    br = nt.nodes.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value, br.inputs["Row Height"].default_value = 1.05, 0.46
    br.inputs["Mortar Size"].default_value, br.inputs["Mortar Smooth"].default_value = 0.014, 0.4
    br.inputs["Color1"].default_value, br.inputs["Color2"].default_value = (1, 1, 1, 1), (0.62, 0.60, 0.58, 1)
    br.inputs["Mortar"].default_value = (0.16, 0.14, 0.12, 1)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    nt.links.new(sep.outputs["XYZ".index(plane[0])], com.inputs[0])
    nt.links.new(sep.outputs["XYZ".index(plane[1])], com.inputs[1])
    nt.links.new(com.outputs[0], br.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[0].default_value = 1
    nt.links.new(base, mix.inputs[6])
    nt.links.new(br.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    b2 = nt.nodes.new("ShaderNodeBump")
    b2.invert = True
    b2.inputs["Strength"].default_value, b2.inputs["Distance"].default_value = 0.8, 0.03
    nt.links.new(br.outputs["Fac"], b2.inputs["Height"])
    nt.links.new(bump.outputs[0], b2.inputs["Normal"])
    nt.links.new(b2.outputs[0], b.inputs["Normal"])
    return m


def emit(name, color, strength):
    m, nt, out = nodes(name)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = color if len(color) == 4 else (*color, 1)
    e.inputs[1].default_value = strength
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


def cloth_mat():
    """Flat #FF0005 wherever it matters, with soft folds only near the frame."""
    m, nt, out = nodes("red cloth")
    e = nt.nodes.new("ShaderNodeEmission")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexNoise")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (22, 1.1, 1)
    wv.inputs["Scale"].default_value = 1.6
    nt.links.new(tc.outputs["UV"], mp.inputs[0])
    nt.links.new(mp.outputs[0], wv.inputs["Vector"])
    sx = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sx.inputs[0])

    def math_(op, a, b=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]
    dx = math_("ABSOLUTE", math_("SUBTRACT", sx.outputs[0], 0.5))
    dy = math_("ABSOLUTE", math_("SUBTRACT", sx.outputs[1], 0.5))
    edge = math_("MAXIMUM", math_("DIVIDE", dx, 0.5), math_("DIVIDE", dy, 0.5))
    mask = nt.nodes.new("ShaderNodeMapRange")
    mask.inputs[1].default_value, mask.inputs[2].default_value = 0.80, 1.0
    nt.links.new(edge, mask.inputs[0])
    fold = nt.nodes.new("ShaderNodeMapRange")
    fold.inputs[1].default_value, fold.inputs[2].default_value = 0.42, 0.62
    fold.inputs[3].default_value, fold.inputs[4].default_value = 0.0, 0.42
    nt.links.new(wv.outputs[0], fold.inputs[0])
    dark = math_("SUBTRACT", 1.0, math_("MULTIPLY", mask.outputs[0], fold.outputs[0]))
    e.inputs[0].default_value = RED
    nt.links.new(dark, e.inputs[1])
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


def image_mat(file, strength=0.0, rough=0.6, tint=None):
    key = f"img {file} {strength} {tint}"
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m, nt, out = nodes(key)
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(TEX / file), check_existing=True)
    if strength:
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs[1].default_value = strength
        nt.links.new(t.outputs[0], e.inputs[0])
        nt.links.new(e.outputs[0], out.inputs[0])
    else:
        b = nt.nodes.new("ShaderNodeBsdfPrincipled")
        b.inputs["Roughness"].default_value = rough
        src = t.outputs[0]
        if tint:
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type, mx.blend_type = "RGBA", "MULTIPLY"
            mx.inputs[0].default_value = 1
            mx.inputs[7].default_value = (*tint, 1)
            nt.links.new(src, mx.inputs[6])
            src = mx.outputs[2]
        nt.links.new(src, b.inputs["Base Color"])
        nt.links.new(b.outputs[0], out.inputs[0])
    return m


def glow_mat(name, color, strength, power=2.2):
    """Additive radial glow on a quad. Costs nothing and never tints the cloth outside its radius."""
    m, nt, out = nodes(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (-1, -1, 0)
    mp.inputs["Scale"].default_value = (2, 2, 0)
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(tc.outputs["UV"], mp.inputs[0])
    nt.links.new(mp.outputs[0], ln.inputs[0])
    a = nt.nodes.new("ShaderNodeMath")
    a.operation, a.use_clamp = "SUBTRACT", True
    a.inputs[0].default_value = 1
    nt.links.new(ln.outputs["Value"], a.inputs[1])
    p = nt.nodes.new("ShaderNodeMath")
    p.operation = "POWER"
    p.inputs[1].default_value = power
    nt.links.new(a.outputs[0], p.inputs[0])
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = (*color, 1)
    s = nt.nodes.new("ShaderNodeMath")
    s.operation = "MULTIPLY"
    s.inputs[1].default_value = strength
    nt.links.new(p.outputs[0], s.inputs[0])
    nt.links.new(s.outputs[0], e.inputs[1])
    add, tr = nt.nodes.new("ShaderNodeAddShader"), nt.nodes.new("ShaderNodeBsdfTransparent")
    nt.links.new(e.outputs[0], add.inputs[0])
    nt.links.new(tr.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs[0])
    return m


def checker_mat():
    m, nt, out = nodes("checker")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc, mp, ch = (nt.nodes.new(x) for x in ("ShaderNodeTexCoord", "ShaderNodeMapping", "ShaderNodeTexChecker"))
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(45))
    ch.inputs["Scale"].default_value = 1.15
    ch.inputs["Color1"].default_value = (0.012, 0.010, 0.010, 1)
    ch.inputs["Color2"].default_value = (0.20, 0.15, 0.115, 1)
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.7
    nz.inputs["Detail"].default_value = 10
    r = nt.nodes.new("ShaderNodeMapRange")
    r.inputs[3].default_value, r.inputs[4].default_value = 0.08, 0.30
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(mp.outputs[0], ch.inputs["Vector"])
    nt.links.new(ch.outputs[0], b.inputs["Base Color"])
    nt.links.new(nz.outputs[0], r.inputs[0])
    nt.links.new(r.outputs[0], b.inputs["Roughness"])
    nt.links.new(b.outputs[0], out.inputs[0])
    return m


# ------------------------------------------------------------------ geometry
COLL = [None]


def link(o, mat=None):
    (COLL[0] or bpy.context.scene.collection).objects.link(o)
    if mat:
        o.data.materials.append(mat)
    return o


def mesh(name, verts, faces, mat=None, uvs=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uvs:
        lay = me.uv_layers.new()
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                lay.data[li].uv = uvs[vi]
    if smooth:
        me.shade_smooth()
    me.update()
    return link(bpy.data.objects.new(name, me), mat)


def box(name, size, loc, mat, rot=(0, 0, 0), bevel=0.0):
    x, y, z = (s / 2 for s in size)
    v = [(a, b, c) for a in (-x, x) for b in (-y, y) for c in (-z, z)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    o = mesh(name, v, f, mat)
    o.location, o.rotation_euler = loc, rot
    if bevel:
        md = o.modifiers.new("b", "BEVEL")
        md.width, md.segments = bevel, 3
        o.data.shade_smooth()
        o.modifiers.new("w", "WEIGHTED_NORMAL")
    return o


def quad(name, w, h, loc, mat, rot=(0, 0, 0)):
    """An upright picture facing -y (towards the camera)."""
    o = mesh(name, [(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)], [(0, 1, 2, 3)], mat,
             [(0, 0), (1, 0), (1, 1), (0, 1)])
    o.location, o.rotation_euler = loc, rot
    return o


def lathe(name, profile, loc, mat, seg=28, rot=(0, 0, 0), sx=1.0, sy=1.0):
    v, f = [], []
    for r, z in profile:
        v += [(r * math.cos(2 * math.pi * i / seg) * sx, r * math.sin(2 * math.pi * i / seg) * sy, z) for i in range(seg)]
    for k in range(len(profile) - 1):
        f += [(k * seg + i, k * seg + (i + 1) % seg, (k + 1) * seg + (i + 1) % seg, (k + 1) * seg + i) for i in range(seg)]
    f += [tuple(reversed(range(seg))), tuple(range((len(profile) - 1) * seg, len(profile) * seg))]
    o = mesh(name, v, f, mat, smooth=True)
    o.location, o.rotation_euler = loc, rot
    return o


def tube(name, pts, r, mat, seg=14):
    """A round tube through points. r may be a number or one radius per point."""
    pts = [Vector(p) for p in pts]
    rs = r if isinstance(r, (list, tuple)) else [r] * len(pts)
    v, f = [], []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = d.cross(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))).normalized()
        b = d.cross(a)
        v += [tuple(p + (a * math.cos(t) + b * math.sin(t)) * rs[i]) for t in (2 * math.pi * k / seg for k in range(seg))]
    for k in range(len(pts) - 1):
        f += [(k * seg + i, k * seg + (i + 1) % seg, (k + 1) * seg + (i + 1) % seg, (k + 1) * seg + i) for i in range(seg)]
    f += [tuple(reversed(range(seg))), tuple(range((len(pts) - 1) * seg, len(pts) * seg))]
    return mesh(name, v, f, mat, smooth=True)


def ribbon(name, path, w, mat, curl=0.0):
    """A paper strip following (y, z) points, textured along its length."""
    ln = [0]
    for a, b in zip(path, path[1:]):
        ln.append(ln[-1] + math.dist(a, b))
    v, f, uv = [], [], []
    for i, (y, z) in enumerate(path):
        t = ln[i] / ln[-1]
        for s in (-1, 1):
            v.append((s * w / 2 + curl * math.sin(t * 7) * 0.02, y, z))
            uv.append(((s + 1) / 2, 1 - t))
    for i in range(len(path) - 1):
        f.append((2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1))
    return mesh(name, v, f, mat, uv, smooth=True)


def arch_wall(name, half_w, height, open_w, spring, thick, y, mat, seg=40):
    """A wall across the room with a round-headed opening down to the floor."""
    p = [(-half_w, 0), (-open_w, 0)]
    p += [(-open_w * math.cos(a), spring + open_w * math.sin(a)) for a in (math.pi * i / seg for i in range(seg + 1))]
    p += [(open_w, 0), (half_w, 0), (half_w, height), (-half_w, height)]
    return prism(name, p, thick, y, mat)


def prism(name, pts, thick, y, mat):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    a = [bm.verts.new((x, -thick / 2, z)) for x, z in pts]
    face = bm.faces.new(a)
    r = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, vec=(0, thick, 0), verts=[g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = link(bpy.data.objects.new(name, me), mat)
    o.location.y = y
    return o


def arch_trim(name, r_in, r_out, spring, depth, y, mat, seg=40):
    pts = [(-r_out * math.cos(math.pi * i / seg), spring + r_out * math.sin(math.pi * i / seg)) for i in range(seg + 1)]
    pts += [(r_in * math.cos(math.pi * i / seg), spring + r_in * math.sin(math.pi * i / seg)) for i in range(seg + 1)]
    return prism(name, pts, depth, y, mat)


def point(loc, energy, color=(1, 0.56, 0.24), size=0.06):
    d = bpy.data.lights.new("l", "POINT")
    d.energy, d.color, d.shadow_soft_size = energy, color, size
    o = bpy.data.objects.new("l", d)
    o.location = loc
    return link(o)


def area(loc, rot, size, energy, color=(1, 1, 1)):
    d = bpy.data.lights.new("a", "AREA")
    d.energy, d.color, d.shape = energy, color, "RECTANGLE"
    d.size, d.size_y = size
    o = bpy.data.objects.new("a", d)
    o.location, o.rotation_euler = loc, rot
    return link(o)


# ------------------------------------------------------------------ objects
def build_materials():
    M = {
        "wood": principled("wood", (0.105, 0.042, 0.018), 0.42, bump=0.35, scale=5, stretch=(1.2, 9, 9), var=0.55, coat=0.25),
        "beam": principled("beam", (0.085, 0.036, 0.016), 0.7, bump=0.8, scale=3, stretch=(1, 5, 5), var=0.6),
        "stone": principled("stone", (0.20, 0.135, 0.088), 0.9, bump=0.5, scale=6, var=0.22),
        "stone_x": blocks("stone_x", "XZ"),
        "stone_y": blocks("stone_y", "YZ"),
        "floor": principled("floor", (0.085, 0.05, 0.032), 0.38, bump=0.5, scale=1.4, var=0.5),
        "leather": principled("leather", (0.16, 0.026, 0.014), 0.48, bump=0.5, scale=24, var=0.4),
        "leather2": principled("leather2", (0.05, 0.028, 0.022), 0.5, bump=0.5, scale=24, var=0.4),
        "brass": principled("brass", (0.62, 0.34, 0.09), 0.26, 1.0, var=0.25, scale=6),
        "gold": principled("gold", (0.55, 0.29, 0.075), 0.36, 1.0, bump=0.6, scale=16, var=0.45),
        "paper": principled("paper", (0.72, 0.62, 0.46), 0.85, bump=0.2, scale=10, var=0.16),
        "alu": principled("alu", (0.30, 0.29, 0.29), 0.30, 0.85, bump=0.04, scale=3, stretch=(1, 40, 40), var=0.12),
        "black": principled("black", (0.012, 0.012, 0.013), 0.3, var=0),
        "wall": principled("wall", (0.062, 0.017, 0.019), 0.8, bump=0.6, scale=2.6, stretch=(5, 5, 0.5), var=0.55),
        "marble": principled("marble", (0.33, 0.235, 0.165), 0.3, bump=0.12, scale=2.4, var=0.42, detail=12),
        "marble2": principled("marble2", (0.085, 0.022, 0.022), 0.22, bump=0.05, scale=3.4, var=0.75, detail=12),
        "coat": principled("coat", (0.050, 0.020, 0.018), 0.75, bump=0.35, scale=9, stretch=(3, 3, 0.7), var=0.35, sheen=0.02),
        "hair": principled("hair", (0.03, 0.016, 0.01), 0.6, bump=0.9, scale=30, var=0.5),
        "velvet": principled("velvet", (0.075, 0.003, 0.007), 0.9, bump=0.1, scale=40, var=0.2, sheen=0.04),
        "skin": principled("skin", (0.42, 0.21, 0.125), 0.55, var=0.12, scale=6),
        "wax": principled("wax", (0.7, 0.55, 0.36), 0.5, var=0.1),
        "red_paint": principled("red_paint", (0.75, 0.0, 0.003), 0.35, var=0),
        "bulb": emit("bulb", (1, 0.55, 0.2), 26),
        "flame": emit("flame", (1, 0.50, 0.13), 34),
        "screen": emit("screen", (1, 0.97, 0.93), 6),
        "sky": emit("sky", (0.045, 0.075, 0.17), 0.42),
        "red": cloth_mat(),
        "checker": checker_mat(),
        "tile": principled("coffer", (0.10, 0.045, 0.02), 0.5, bump=0.5, scale=8, var=0.5),
    }
    M["red_flat"] = emit("red flat", RED, 0.30)
    return M


def candle(M, loc, h=0.16, e=6, light=True):
    x, y, z = loc
    lathe("candle", [(0.016, 0), (0.0165, h * 0.7), (0.014, h)], loc, M["wax"], 14)
    lathe("flame", [(0.001, 0), (0.0085, 0.013), (0.006, 0.032), (0.0008, 0.055)], (x, y, z + h + 0.006), M["flame"], 10)
    if light:
        point((x, y, z + h + 0.05), e)


def candelabrum(M, loc, h=1.5, arms=5, e=60, spread=0.24):
    x, y, z = loc
    lathe("stand", [(0.17, 0), (0.17, 0.03), (0.06, 0.07), (0.028, 0.14), (0.045, h * 0.3), (0.018, h * 0.36), (0.03, h * 0.62),
                    (0.016, h * 0.68), (0.036, h * 0.95), (0.02, h)], loc, M["brass"])
    for i in range(arms):
        t = (i - (arms - 1) / 2) / max(1, (arms - 1) / 2)
        cx, top = x + t * spread, z + h + 0.10 - abs(t) * 0.07
        tube("arm", [(x, y, z + h * 0.9), (x + t * spread * 0.6, y, z + h * 0.86), (cx, y, z + h * 0.94), (cx, y, top)], 0.009, M["brass"], 8)
        lathe("cup", [(0.008, 0), (0.032, 0.012), (0.034, 0.022)], (cx, y, top), M["brass"], 14)
        candle(M, (cx, y, top + 0.02), 0.15, light=False)
    point((x, y - 0.05, z + h + 0.36), e, size=0.12)
    quad("halo", 1.5, 1.5, (x, y - 0.06, z + h + 0.30), M["halo"])


def book(M, size, loc, rot, mat):
    w, d, h = size
    box("pages", (w * 0.96, d * 0.94, h * 0.74), loc, M["paper"], rot)
    for s in (-1, 1):
        box("cover", (w, d, h * 0.13), (loc[0], loc[1], loc[2] + s * h * 0.43), mat, rot, 0.004)
    c, s_ = math.cos(rot[2]), math.sin(rot[2])
    lathe("spine", [(h * 0.5, -w / 2), (h * 0.5, w / 2)], (loc[0] + s_ * d * 0.47, loc[1] - c * d * 0.47, loc[2]), mat, 16,
          (0, math.pi / 2, rot[2]), 1, 0.45)
    for k in (-0.32, 0, 0.32):
        lathe("band", [(h * 0.53, -0.006), (h * 0.53, 0.006)],
              (loc[0] + s_ * d * 0.47 + c * w * k, loc[1] - c * d * 0.47 + s_ * w * k, loc[2]), M["gold"], 16,
              (0, math.pi / 2, rot[2]), 1, 0.47)


def table(M, w, d, h, loc, leg=0.09):
    x, y, z = loc
    box("top", (w, d, 0.055), (x, y, z + h - 0.0275), M["wood"], bevel=0.012)
    box("apron", (w * 0.93, d * 0.86, 0.12), (x, y, z + h - 0.115), M["wood"], bevel=0.006)
    prof = [(leg * 0.5, 0), (leg * 0.5, 0.07), (leg * 0.3, 0.1), (leg * 0.62, h * 0.35), (leg * 0.3, h * 0.6), (leg * 0.5, h * 0.68),
            (leg * 0.5, h - 0.1)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            lathe("leg", prof, (x + sx * (w / 2 - leg), y + sy * (d / 2 - leg), z), M["wood"], 18)
        box("rail", (leg * 0.6, d * 0.8, 0.06), (x + sx * (w / 2 - leg), y, z + 0.13), M["wood"], bevel=0.006)


def velvet(M, top):
    """A dark cloth thrown over the desk: a real cloth simulation, settled and then frozen."""
    n, w, d = 64, 0.66, 1.05

    def ripple(u, v):  # gathered before it falls, so it hangs in folds
        k = 0.30 + 0.70 * max(0, min(1, (0.62 - v) / 0.25))
        return k * (0.022 * math.sin(u * 25 + 2.2 * v) + 0.012 * math.sin(u * 11 - 5 * v + 1) + 0.005 * math.sin(v * 19 + u * 6))
    verts = [((i / n - 0.5) * w, (j / n - 0.5) * d, ripple(i / n, j / n)) for j in range(n + 1) for i in range(n + 1)]
    faces = [(j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i) for j in range(n) for i in range(n)]
    o = mesh("velvet", verts, faces, M["velvet"], smooth=True)
    o.location, o.rotation_euler = (-0.20, -1.44, top + 0.030), (0, 0, math.radians(13))
    slab = box("collider", (2.75, 1.0, 0.3), (0, -1.12, top - 0.15), M["wood"], bevel=0.02)
    slab.modifiers.new("hit", "COLLISION")
    slab.collision.thickness_outer, slab.collision.cloth_friction = 0.004, 40
    held = o.vertex_groups.new(name="held")
    held.add([j * (n + 1) + i for j in range(int(n * 0.72), n + 1) for i in range(n + 1)], 1, "REPLACE")
    c = o.modifiers.new("cloth", "CLOTH")
    c.settings.vertex_group_mass = "held"
    c.settings.quality, c.settings.mass = 5, 0.35
    c.settings.tension_stiffness = c.settings.compression_stiffness = 12
    c.settings.bending_stiffness = 0.12
    c.collision_settings.use_self_collision = True
    c.collision_settings.distance_min = c.collision_settings.self_distance_min = 0.004
    s = bpy.context.scene
    c.point_cache.frame_start, c.point_cache.frame_end = 1, 45
    for f in range(1, 46):
        s.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    settled = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    o.data = settled
    sub = o.modifiers.new("smooth", "SUBSURF")
    sub.levels = sub.render_levels = 1
    bpy.data.objects.remove(slab)
    s.frame_set(0)


def hero_desk(M):
    top, front = 0.78, -1.62
    table(M, 2.75, 1.0, top, (0, -1.12, 0), 0.11)

    velvet(M, top)

    # laptop, seen from behind at an angle, its screen lighting everything in front of it
    rz = math.radians(-27)
    piv = Vector((0.0, -1.16, top + 0.026))
    R = Matrix.Rotation(rz, 4, "Z")

    def at(v):
        return tuple(piv + R @ Vector(v))
    box("base", (0.68, 0.42, 0.018), at((0, 0.21, 0)), M["alu"], (0, 0, rz), 0.006)
    tilt = math.radians(-14)  # the lid leans towards the camera
    lid_c = at((0, 0.0 - math.sin(-tilt) * 0.22, 0.217))
    box("lid", (0.68, 0.012, 0.44), lid_c, M["alu"], (-tilt * 1.0, 0, rz), 0.008)
    sc = at((0, 0.0085 - math.sin(-tilt) * 0.22, 0.217))
    o = quad("display", 0.64, 0.40, sc, M["screen"], (-tilt, 0, rz))
    o.rotation_euler = (tilt, 0, rz + math.pi)
    for rad, dep, mat in ((0.036, 0.003, "brass"),):  # a coin-sized seal on the lid
        o = lathe("seal", [(0.0005, 0), (rad, 0), (rad, dep), (0.0005, dep)], at((0, -0.0062 - math.sin(-tilt) * 0.232, 0.232)), M[mat], 40,
                  (math.radians(90) - tilt, 0, rz))
        o.data.shade_flat()
    area(at((0, 0.10, 0.24)), (math.radians(90), 0, rz + math.pi), (0.55, 0.36), 26, (1, 0.95, 0.88))
    quad("glow", 1.6, 1.15, (0.0, -0.70, top + 0.24), M["glow"])

    # books, inkwell and quill on the left
    book(M, (0.56, 0.38, 0.095), (-0.70, -1.20, top + 0.05), (0, 0, math.radians(7)), M["leather"])
    book(M, (0.50, 0.35, 0.080), (-0.72, -1.20, top + 0.14), (0, 0, math.radians(-5)), M["leather2"])
    book(M, (0.44, 0.31, 0.070), (-0.69, -1.21, top + 0.217), (0, 0, math.radians(12)), M["leather"])
    # a brass banker's scale on the books: two pans, two languages
    sx, sy, sz = -0.70, -1.20, top + 0.253
    lathe("scale base", [(0.085, 0), (0.085, 0.012), (0.03, 0.03), (0.012, 0.05), (0.018, 0.13), (0.009, 0.15), (0.009, 0.34),
                         (0.016, 0.355), (0.004, 0.385)], (sx, sy, sz), M["brass"])
    lean = 0.055  # the right pan hangs lower
    tube("beam", [(sx - 0.20, sy, sz + 0.325 + lean), (sx, sy, sz + 0.345), (sx + 0.20, sy, sz + 0.325 - lean)], 0.006, M["brass"])
    for s, dz in ((-1, lean), (1, -lean)):
        px, pz = sx + s * 0.20, sz + 0.325 + dz
        for a in (0, 2.1, 4.2):
            tube("chain", [(px, sy, pz), (px + 0.066 * math.cos(a), sy + 0.066 * math.sin(a), pz - 0.17)], 0.0016, M["brass"], 6)
        lathe("pan", [(0.002, 0), (0.05, 0.006), (0.072, 0.022), (0.070, 0.022), (0.048, 0.010)], (px, sy, pz - 0.192), M["brass"])
        for k in range(1 if s < 0 else 4):
            lathe("coin", [(0.030, 0), (0.030, 0.007)], (px + rnd.uniform(-.008, .008), sy + rnd.uniform(-.008, .008), pz - 0.184 + k * 0.0075),
                  M["gold"], 20)

    # rubber stamp and ink pad
    lathe("stamp handle", [(0.034, 0), (0.036, 0.018), (0.016, 0.034), (0.013, 0.07), (0.026, 0.098), (0.024, 0.118), (0.006, 0.126)],
          (-0.60, -1.50, top + 0.002), M["wood"])
    box("ink pad", (0.13, 0.09, 0.02), (-0.74, -1.51, top + 0.01), M["black"], (0, 0, 0.25), 0.004)
    box("ink", (0.11, 0.07, 0.004), (-0.74, -1.51, top + 0.021), M["red_paint"], (0, 0, 0.25))

    # the phone on a wooden stand
    ph = Vector((0.66, -1.42, top + 0.285))
    rot = (math.radians(-13), 0, math.radians(-13))
    box("phone", (0.258, 0.022, 0.522), ph, M["black"], rot, 0.010)
    n = Matrix.Rotation(rot[2], 4, "Z") @ Matrix.Rotation(rot[0], 4, "X") @ Vector((0, -0.0118, 0))
    quad("phone screen", 0.241, 0.499, ph + n, image_mat("phone.png", 1.0), rot)
    box("phone stand", (0.17, 0.15, 0.030), (0.665, -1.395, top + 0.015), M["wood"], (0, 0, rot[2]), 0.006)
    box("phone back", (0.10, 0.02, 0.30), (0.69, -1.335, top + 0.14), M["wood"], (math.radians(-20), 0, rot[2]), 0.005)

    # passports and postage stamps on the right
    for i, (dx, r) in enumerate(((0, 0.25), (0.02, -0.12), (-0.015, 0.4))):
        box("passport", (0.17, 0.235, 0.012), (1.02 + dx, -1.20, top + 0.007 + i * 0.0125), M["leather"] if i % 2 else M["leather2"], (0, 0, r), 0.003)
    o = quad("passport face", 0.165, 0.231, (1.005, -1.20, top + 0.0395), image_mat("passport.png", 0, 0.5), (math.radians(-90), 0, 0.4))
    book(M, (0.42, 0.30, 0.085), (1.05, -0.86, top + 0.045), (0, 0, math.radians(-10)), M["leather"])
    book(M, (0.38, 0.27, 0.075), (1.06, -0.86, top + 0.127), (0, 0, math.radians(6)), M["leather2"])
    candle(M, (1.02, -0.86, top + 0.166), 0.17, 5)
    quad("halo", 0.9, 0.9, (1.02, -0.9, top + 0.40), M["halo"])
    for f, x, y, r in (("stamp_id.png", 0.50, -1.56, 0.35), ("stamp_en.png", 0.86, -1.55, -0.3), ("stamp_id.png", -0.93, -1.55, -0.5),
                       ("stamp_en.png", 0.98, -1.50, 0.9)):
        quad("stamp", 0.088, 0.107, (x, y, top + 0.0022 + abs(r) * 0.001), image_mat(f, 0, 0.8), (math.radians(-90), 0, r))

    # two receipts: the English one ends on the desk, the Indonesian one runs over the edge and across the floor
    en = [(-1.18 - 0.03 * i, top + 0.004 + 0.012 * math.sin(i * 0.9) ** 2) for i in range(12)]
    o = ribbon("receipt en", en, 0.17, image_mat("receipt_en.png", 0, 0.85, (0.62, 0.53, 0.42)))
    o.location.x, o.rotation_euler = 0.475, (0, 0, 0)
    path = [(-1.14 - 0.04 * i, top + 0.005 + 0.015 * math.sin(i * 0.8) ** 2) for i in range(12)]
    path += [(front - 0.022 * math.sin(a), top - 0.022 + 0.026 * math.cos(a)) for a in (0.2, 0.6, 1.0, 1.4)]
    path += [(front - 0.028 - 0.03 * math.sin(i * 0.5), top - 0.05 - i * 0.052) for i in range(1, 14)]
    path += [(front - 0.06 - 0.075 * i, 0.012 + 0.03 * math.sin(i * 0.7) ** 2) for i in range(18)]
    o = ribbon("receipt id", path, 0.24, image_mat("receipt_id.png", 0, 0.85, (0.50, 0.42, 0.33)), 1)
    o.location.x = 0.25


def backdrop(M):
    w, h, z0 = 5.4, 3.3, 0.42
    quad("cloth", w, h, (0, 0, z0 + h / 2), M["red"])
    for s in (-1, 1):
        tube("post", [(s * (w / 2 + 0.14), 0.02, 0), (s * (w / 2 + 0.15), 0.02, 2.0), (s * (w / 2 + 0.13), 0.02, z0 + h + 0.35)],
             [0.062, 0.055, 0.050], M["beam"])
        box("foot", (0.16, 1.0, 0.10), (s * (w / 2 + 0.14), 0, 0.05), M["beam"], bevel=0.015)
        tube("brace", [(s * (w / 2 + 0.14), 0.5, 0.08), (s * (w / 2 + 0.14), 0.03, 1.0)], 0.03, M["beam"])
        for i in range(8):
            z = z0 + 0.15 + i * (h - 0.3) / 7
            tube("lace", [(s * w / 2, -0.005, z), (s * (w / 2 + 0.13), -0.055, z + 0.03)], 0.008, M["paper"], 6)
    for z, r in ((z0 + h + 0.14, 0.055), (z0 - 0.12, 0.042)):
        tube("bar", [(-w / 2 - 0.45, 0.02, z), (0, 0.02, z + 0.015), (w / 2 + 0.45, 0.02, z)], r, M["beam"])
    for i in range(15):
        x = -w / 2 + 0.15 + i * (w - 0.3) / 14
        tube("lace", [(x, -0.005, z0 + h), (x + 0.03, -0.06, z0 + h + 0.15)], 0.008, M["paper"], 6)


def small_desk(M):
    """One of the sixty. Built once, then instanced."""
    c = bpy.data.collections.new("small desk")
    COLL[0] = c
    table(M, 1.35, 0.62, 0.76, (0, 0, 0), 0.08)
    quad("mini cloth", 1.02, 0.62, (0, 0.40, 1.20), M["red_flat"])
    for s in (-1, 1):
        tube("mini post", [(s * 0.55, 0.42, 0), (s * 0.55, 0.42, 1.60)], 0.022, M["beam"], 8)
    for z in (1.54, 0.87):
        tube("mini bar", [(-0.62, 0.42, z), (0.62, 0.42, z)], 0.02, M["beam"], 8)
    box("lid", (0.36, 0.01, 0.24), (-0.12, 0.0, 0.89), M["alu"], (math.radians(12), 0, 0.1), 0.004)
    box("base", (0.36, 0.25, 0.012), (-0.12, 0.13, 0.767), M["alu"], (0, 0, 0.1))
    quad("mini glow", 0.75, 0.55, (-0.12, 0.05, 0.93), M["glow2"])
    box("phone", (0.08, 0.01, 0.16), (0.24, -0.1, 0.84), M["black"], (math.radians(-12), 0, -0.2))
    quad("phone s", 0.072, 0.15, (0.241, -0.107, 0.84), M["screen_dim"], (math.radians(-12), 0, -0.2))
    book(M, (0.24, 0.17, 0.05), (0.46, 0.05, 0.787), (0, 0, 0.3), M["leather"])
    candle(M, (0.50, -0.14, 0.76), 0.15, 7)
    quad("halo", 0.7, 0.7, (0.50, -0.18, 0.95), M["halo"])
    COLL[0] = None
    return c


def watcher(M):
    """Seen from behind, no face: a long coat, a cap and headphones."""
    x, y = 0.98, -7.7
    prof = [(0.33, 0.0), (0.325, 0.05), (0.29, 0.45), (0.235, 0.85), (0.205, 1.02), (0.225, 1.2), (0.245, 1.36), (0.225, 1.45),
            (0.13, 1.515), (0.075, 1.55)]
    o = lathe("coat", prof, (x, y, 0), M["coat"], 72, (0, 0, 0.25), 1.0, 0.66)
    for v in o.data.vertices:  # folds, deeper towards the hem
        a = math.atan2(v.co.y / 0.66, v.co.x)
        k = max(0, 1.05 - v.co.z) * 0.042
        f = 1 + k * (math.sin(a * 11) + 0.6 * math.sin(a * 17 + 1.3)) / 0.30
        v.co.x, v.co.y = v.co.x * f, v.co.y * f
    lathe("belt", [(0.213, 0), (0.215, 0.05)], (x, y, 0.985), M["leather"], 48, (0, 0, 0.25), 1.0, 0.68)
    lathe("collar", [(0.115, 0), (0.095, 0.075), (0.088, 0.075)], (x, y, 1.50), M["coat"], 32, (0.06, 0, 0), 1, 0.9)
    lathe("neck", [(0.052, 0), (0.05, 0.12)], (x, y, 1.52), M["skin"], 20)
    head = [(0.002, -0.125)] + [(0.098 * math.sin(math.pi * i / 14), -0.125 * math.cos(math.pi * i / 14)) for i in range(1, 14)] + [(0.002, 0.125)]
    lathe("head", head, (x, y, 1.70), M["hair"], 32, (0, 0, 0), 1.0, 1.12)
    lathe("cap", [(0.103, 0), (0.135, 0.022), (0.138, 0.05), (0.09, 0.088), (0.01, 0.10)], (x + 0.012, y + 0.005, 1.755), M["leather"], 32, (0.10, 0.13, 0))
    tube("band", [(x + 0.112 * math.cos(a), y, 1.705 + 0.158 * math.sin(a)) for a in (math.pi * i / 16 for i in range(17))], 0.009, M["black"], 8)
    for s in (-1, 1):
        lathe("ear", [(0.040, 0), (0.044, 0.012), (0.040, 0.032)], (x + s * 0.095, y, 1.705), M["red_paint"], 24, (0, s * math.pi / 2, 0))
    tube("arm r", [(x + 0.20, y, 1.40), (x + 0.285, y + 0.04, 1.20), (x + 0.33, y + 0.17, 1.07), (x + 0.42, y + 0.38, 1.17), (x + 0.45, y + 0.45, 1.20)],
         [0.075, 0.068, 0.062, 0.050, 0.045], M["coat"], 18)
    lathe("hand r", [(0.004, 0), (0.030, 0.02), (0.033, 0.055), (0.015, 0.09)], (x + 0.45, y + 0.44, 1.19), M["skin"], 14, (-1.1, 0.3, 0))
    tube("arm l", [(x - 0.20, y, 1.40), (x - 0.275, y + 0.02, 1.18), (x - 0.27, y + 0.10, 0.98), (x - 0.18, y + 0.25, 1.00)],
         [0.075, 0.068, 0.060, 0.047], M["coat"], 18)

    # the monitor on a studio stand, angled so both the watcher and the visitor can read it
    mx, my, mz, r = 1.98, -6.55, 1.52, math.radians(-26)
    box("monitor", (1.28, 0.055, 0.82), (mx, my, mz), M["black"], (math.radians(-4), 0, r), 0.014)
    n = Matrix.Rotation(r, 4, "Z") @ Matrix.Rotation(math.radians(-4), 4, "X") @ Vector((0, -0.031, 0))
    quad("trace", 1.22, 0.7625, Vector((mx, my, mz)) + n, image_mat("monitor.png", 1.15), (math.radians(-4), 0, r))
    tube("mast", [(mx, my + 0.07, 0.35), (mx, my + 0.07, 2.05)], 0.028, M["beam"])
    for a in (0.4, 2.5, 4.6):
        tube("leg", [(mx, my + 0.07, 0.75), (mx + 0.55 * math.cos(a), my + 0.07 + 0.55 * math.sin(a), 0)], 0.022, M["beam"])
    area((mx - 0.2, my - 0.25, mz), (math.radians(90), 0, r), (1.1, 0.7), 14, (1, 0.62, 0.55))
    area((0.1, -9.4, 2.6), (math.radians(62), 0, math.radians(-28)), (0.7, 0.7), 85, (1, 0.60, 0.32))
    area((2.6, -8.6, 2.3), (math.radians(66), 0, math.radians(62)), (0.3, 1.0), 34, (1, 0.70, 0.45))
    # a crate of cables and a candle in the left foreground
    table(M, 1.1, 0.6, 0.62, (-1.95, -7.3, 0), 0.08)
    book(M, (0.40, 0.29, 0.08), (-2.1, -7.3, 0.665), (0, 0, 0.2), M["leather"])
    book(M, (0.36, 0.26, 0.07), (-2.08, -7.3, 0.742), (0, 0, -0.1), M["leather2"])
    candelabrum(M, (-1.62, -7.25, 0.62), 0.42, 3, 26, 0.13)
    o = ribbon("roll", [(-7.45 - 0.02 * i, 0.625 + 0.01 * math.sin(i)) for i in range(9)] + [(-7.63, 0.60 - 0.05 * i) for i in range(10)],
               0.15, image_mat("receipt_en.png", 0, 0.85))
    o.location.x = -2.32


def hall(M):
    y0, y1, hw, hh = 1.9, -24.6, 9.4, 5.0
    L, yc = y0 - y1, (y0 + y1) / 2
    box("hall floor", (2 * hw, L, 0.1), (0, yc, -0.05), M["floor"])
    for i in range(int(L / 1.1)):  # flagstone joints
        box("joint", (2 * hw, 0.022, 0.004), (0, y0 - 1.1 * i, 0.0005), M["black"])
    for i in range(-8, 9):
        box("joint", (0.022, L, 0.004), (i * 1.1 + 0.55, yc, 0.0005), M["black"])
    box("back wall", (2 * hw, 0.3, 9), (0, y0, 4.5), M["stone_x"])
    for s in (-1, 1):  # two tall round-headed windows beside the cloth, evening outside
        x, r, z0, sp = s * 5.75, 0.72, 1.75, 3.55
        head = [(math.pi * i / 24) for i in range(25)]
        glass = prism("glass", [(-r, z0), (r, z0)] + [(r * math.cos(t), sp + r * math.sin(t)) for t in head], 0.02, y0 - 0.16, M["sky"])
        trim = prism("window frame", [(-r - 0.16, z0 - 0.12), (-r, z0 - 0.12)] + [(-r * math.cos(t), sp + r * math.sin(t)) for t in head]
                     + [(r, z0 - 0.12), (r + 0.16, z0 - 0.12)] + [((r + 0.16) * math.cos(t), sp + (r + 0.16) * math.sin(t)) for t in head],
                     0.16, y0 - 0.20, M["stone"])
        glass.location.x = trim.location.x = x
        box("sill", (2 * r + 0.5, 0.30, 0.12), (x, y0 - 0.24, z0 - 0.08), M["stone"], bevel=0.02)
        for dx in (-0.36, 0, 0.36):
            box("bar", (0.030, 0.03, 2.5 if dx == 0 else 2.38), (x + dx, y0 - 0.19, z0 + (1.25 if dx == 0 else 1.19)), M["black"])
        for dz in (0.45, 0.9, 1.35, 1.8):
            box("bar", (2 * r, 0.03, 0.028), (x, y0 - 0.19, z0 + dz), M["black"])
    for s in (-1, 1):
        box("side wall", (0.3, L, hh), (s * hw, yc, hh / 2), M["stone_y"])
        for k in range(7):
            y = -0.6 - k * 3.6
            lathe("pier", [(0.34, 0), (0.34, 0.25), (0.25, 0.32), (0.25, 3.6), (0.33, 3.7), (0.36, 3.9)], (s * (hw - 0.25), y, 0), M["stone"], 20)
            # tall window: a cool strip of evening
            w = quad("window", 1.1, 2.3, (s * (hw - 0.165), y - 1.8, 3.0), M["sky"], (0, 0, -s * math.pi / 2))
            for dz in (-0.7, 0, 0.7):
                box("mullion", (0.04, 1.14, 0.03), (s * (hw - 0.18), y - 1.8, 3.0 + dz), M["black"])
            for dy in (-0.55, 0, 0.55):
                box("mullion", (0.05, 0.035, 2.34), (s * (hw - 0.18), y - 1.8 + dy, 3.0), M["black"])
            candelabrum(M, (s * (hw - 1.05), y - 0.2, 0), 1.75, 5, 85, 0.25)
        # roof slopes
        box("roof", (math.hypot(hw, 3.6), L, 0.12), (s * hw / 2, yc, hh + 1.8), M["beam"], (0, s * math.atan2(3.6, hw), 0))
    for k in range(8):  # trusses
        y = -0.2 - k * 3.35
        a = math.atan2(3.6, hw)
        # scissor trusses: two long timbers crossing under the ridge, open in the middle
        for s in (-1, 1):
            box("rafter", (math.hypot(hw, 3.6), 0.24, 0.26), (s * hw / 2, y, hh + 1.66), M["beam"], (0, s * a, 0), 0.02)
            x0, z0, x1, z1 = -s * (hw - 0.2), hh - 0.25, s * hw * 0.42, hh + 2.02
            box("scissor", (math.hypot(x1 - x0, z1 - z0), 0.24, 0.30), ((x0 + x1) / 2, y + s * 0.13, (z0 + z1) / 2), M["beam"],
                (0, -math.atan2(z1 - z0, x1 - x0), 0), 0.03)
            box("queen", (0.18, 0.20, 1.15), (s * hw * 0.42, y, hh + 1.45), M["beam"], bevel=0.02)
        box("king", (0.26, 0.24, 1.9), (0, y, hh + 2.45), M["beam"], bevel=0.03)
        box("collar", (hw * 0.62, 0.20, 0.22), (0, y, hh + 2.35), M["beam"], bevel=0.02)
        for s in (-1, 1):
            tube("bracket", [(s * (hw - 0.3), y, 3.4), (s * (hw - 0.8), y, 4.3), (s * (hw - 1.9), y, 4.86)], 0.12, M["beam"], 8)
    for x in (-6.2, -3.1, 3.1, 6.2):
        box("purlin", (0.2, L, 0.2), (x, yc, hh + 3.6 * (1 - abs(x) / hw) - 0.18), M["beam"])
    c = small_desk(M)
    n = 0
    for k in range(10):
        for col in (3.35, 5.30, 7.25):
            for s in (-1, 1):
                e = bpy.data.objects.new("desk", None)
                e.instance_type, e.instance_collection = "COLLECTION", c
                e.location = (s * col, -2.1 - k * 2.12 - (0.35 if col == 5.30 else 0), 0)
                e.rotation_euler = (0, 0, -s * 0.10 + rnd.uniform(-0.05, 0.05))
                link(e)
                n += 1
    assert n == 60
    # warm fill high in the roof, so the timber reads
    for y in (-4, -11, -18):
        area((0, y, 4.7), (math.pi, 0, 0), (7, 3), 150, (1, 0.55, 0.25))
        area((0, y, 4.6), (0, 0, 0), (9, 3), 75, (1, 0.62, 0.34))


def frame(M, w, h, loc, mat, rz):
    """A gilt frame around a picture. rz turns it from facing -y."""
    Rz = Matrix.Rotation(rz, 4, "Z")
    c = Vector(loc)
    b = 0.075 + 0.03 * w

    def put(dx, dy, dz):
        return tuple(c + Rz @ Vector((dx, dy, dz)))
    q = quad("art", w, h, put(0, -0.05, 0), mat, (0, 0, rz))
    for s in (-1, 1):
        for d, k, mt in ((0.10, 1.0, "gold"), (0.14, 0.42, "gold")):
            box("fr", (w + 2 * b, d, b * k), put(0, -d / 2, s * (h / 2 + b / 2 + (0.25 * b if k < 1 else 0))), M[mt], (0, 0, rz), 0.012)
            box("fr", (b * k, d, h + 2 * b), put(s * (w / 2 + b / 2 + (0.25 * b if k < 1 else 0)), -d / 2, 0), M[mt], (0, 0, rz), 0.012)
    return q


def doorway(M):
    y, H, ow, sp = -24.9, 8.0, 2.55, 3.35
    arch_wall("door wall", 9.6, 9.5, ow, sp, 0.6, y, M["wall"])
    f = y - 0.36
    arch_trim("trim1", ow - 0.02, ow + 0.42, sp, 0.34, f, M["marble"])
    arch_trim("trim2", ow + 0.42, ow + 0.52, sp, 0.46, f, M["gold"])
    arch_trim("trim3", ow + 0.10, ow + 0.16, sp, 0.44, f, M["gold"])
    lathe("keystone", [(0.16, 0), (0.24, 0.2), (0.30, 0.55), (0.34, 0.62)], (0, f - 0.05, sp + ow - 0.08), M["gold"], 20, (0, 0, 0), 1, 0.6)
    for s in (-1, 1):
        box("pilaster", (0.60, 0.42, sp), (s * (ow + 0.22), f, sp / 2), M["marble"], bevel=0.02)
        box("base", (0.76, 0.56, 0.42), (s * (ow + 0.22), f, 0.21), M["marble2"], bevel=0.03)
        for z, w, h in ((sp - 0.05, 0.86, 0.12), (sp - 0.45, 0.72, 0.30), (sp - 0.66, 0.70, 0.07)):
            box("capital", (w, w * 0.72, h), (s * (ow + 0.22), f, z), M["gold"] if h == 0.30 else M["marble"], bevel=0.03)
        # receipts, framed like paintings
        for i, (x, z, w) in enumerate(((3.95, 5.35, 0.98), (3.95, 3.60, 0.86), (3.95, 2.02, 0.80), (5.35, 4.75, 1.28), (5.35, 2.55, 1.15),
                                       (3.95, 7.0, 0.9), (5.35, 6.85, 1.05))):
            frame(M, w, w * 4 / 3, (s * x, y - 0.31, z), image_mat(f"plate_{(i * 3 + (s > 0) * 4) % 8}.png", 0, 0.7), 0)
        box("plinth", (0.62, 0.62, 1.05), (s * (ow + 1.0), f - 0.35, 0.525), M["marble2"], bevel=0.03)
        box("plinth top", (0.74, 0.74, 0.09), (s * (ow + 1.0), f - 0.35, 1.09), M["marble"], bevel=0.02)
        candelabrum(M, (s * (ow + 1.0), f - 0.35, 1.13), 1.05, 5, 70, 0.30)


def gallery(M):
    ya, yb, hw, H = -25.2, -40.2, 6.3, 8.0
    L, yc = ya - yb, (ya + yb) / 2
    box("gallery floor", (2 * hw, L + 9, 0.1), (0, yc - 4.5, -0.055), M["checker"])
    for s in (-1, 1):
        box("gallery side", (0.3, L, H), (s * (hw + 0.15), yc, H / 2), M["wall"])
        box("dado", (0.10, L, 0.95), (s * (hw - 0.05), yc, 0.475), M["marble2"])
        box("dado rail", (0.18, L, 0.10), (s * (hw - 0.07), yc, 0.99), M["marble"], bevel=0.02)
        box("cornice", (0.45, L, 0.34), (s * (hw - 0.2), yc, H - 0.17), M["gold"], bevel=0.05)
        rz = -s * math.pi / 2
        slots = [(-27.3, 4.55, 2.5, 1), (-27.3, 2.15, 1.55, 0), (-30.6, 4.75, 2.9, 1), (-30.6, 2.05, 1.7, 0), (-34.0, 4.55, 2.7, 1),
                 (-34.0, 2.1, 1.6, 0), (-37.4, 4.7, 2.9, 1), (-37.4, 2.1, 1.7, 0)]
        for i, (y, z, w, big) in enumerate(slots):
            frame(M, w, w * 0.64, (s * (hw - 0.01), y, z), image_mat(f"trace_{(i * 2 + (s > 0)) % 6}.png", 0.28 if big else 0.22), rz)
        for y in (-28.95, -32.3, -35.7, -39.0):
            box("column", (0.16, 0.30, H), (s * (hw - 0.08), y, H / 2), M["marble"], bevel=0.02)
            candelabrum(M, (s * (hw - 0.85), y, 0), 2.05, 5, 105, 0.28)
    box("ceiling", (2 * hw, L, 0.1), (0, yc, H + 0.55), M["tile"])
    for i in range(9):
        box("rib", (2 * hw, 0.34, 0.5), (0, ya - i * L / 8, H + 0.27), M["tile"], bevel=0.05)
        box("rib g", (2 * hw, 0.08, 0.05), (0, ya - i * L / 8, H + 0.0), M["gold"])
    for i in range(7):
        x = -hw + i * 2 * hw / 6
        box("rib", (0.34, L, 0.5), (x, yc, H + 0.27), M["tile"], bevel=0.05)
        box("rib g", (0.08, L, 0.05), (x, yc, H + 0.0), M["gold"])
    for i in range(8):
        for j in range(6):
            lathe("rosette", [(0.02, -0.12), (0.16, -0.08), (0.30, 0.0)], (-hw + (j + 0.5) * 2 * hw / 6, ya - (i + 0.5) * L / 8, H + 0.5), M["gold"], 12)
    area((0, yc, H - 0.7), (math.pi, 0, 0), (9, 11), 260, (1, 0.55, 0.24))
    area((0, yc, H - 0.8), (0, 0, 0), (9, 11), 150, (1, 0.60, 0.32))
    # the near arch we back out through
    ow, sp = 3.75, 2.55
    arch_wall("near wall", 9, 11, ow, sp, 0.9, -40.6, M["stone_x"])
    arch_trim("near trim", ow, ow + 0.5, sp, 0.25, -41.15, M["marble"])
    for s in (-1, 1):
        box("near pier", (0.72, 0.40, sp), (s * (ow + 0.34), -41.2, sp / 2), M["marble"], bevel=0.03)
        box("near cap", (1.0, 0.62, 0.22), (s * (ow + 0.34), -41.2, sp + 0.05), M["marble"], bevel=0.04)
        box("near base", (0.95, 0.60, 0.46), (s * (ow + 0.34), -41.2, 0.23), M["marble2"], bevel=0.04)
        point((s * 4.0, -45.0, 3.4), 130)


# ------------------------------------------------------------------ film
def pchip(t, xs, ys):
    """Monotone cubic through the chapter keys, so the camera never drifts forward."""
    n = len(xs)
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [d[0]] + [0 if d[i - 1] * d[i] <= 0 else 2 * d[i - 1] * d[i] / (d[i - 1] + d[i]) for i in range(1, n - 1)] + [d[-1]]
    i = max(0, min(n - 2, next((k for k in range(n - 1) if t <= xs[k + 1]), n - 2)))
    u = (t - xs[i]) / h[i]
    return ((2 * u ** 3 - 3 * u ** 2 + 1) * ys[i] + (u ** 3 - 2 * u ** 2 + u) * h[i] * m[i]
            + (-2 * u ** 3 + 3 * u ** 2) * ys[i + 1] + (u ** 3 - u ** 2) * h[i] * m[i + 1])


def camera_at(i, cam):
    t = i / (N_FRAMES - 1)
    xs = [k[0] for k in KEYS]
    dist = math.exp(pchip(t, xs, [math.log(k[1]) for k in KEYS]))
    cam.location = (0, -dist, pchip(t, xs, [k[2] for k in KEYS]))
    cam.rotation_euler = (math.radians(90), 0, 0)
    cam.data.shift_y = -pchip(t, xs, [k[3] for k in KEYS]) * 9 / 16


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    M = build_materials()
    M["glow"] = glow_mat("glow", (1, 0.90, 0.78), 2.1, 3.6)
    M["glow2"] = glow_mat("glow2", (1, 0.86, 0.72), 0.55, 3.0)
    M["halo"] = glow_mat("halo", (1, 0.42, 0.10), 0.30, 2.6)
    M["screen_dim"] = emit("screen dim", (0.9, 0.9, 0.92), 0.8)
    hero_desk(M)
    backdrop(M)
    watcher(M)
    hall(M)
    doorway(M)
    gallery(M)
    # key light for the desk: a warm lamp high on the left, a dim one on the right
    area((-2.3, -2.9, 2.7), (math.radians(48), 0, math.radians(-42)), (0.8, 0.8), 88, (1, 0.70, 0.42))
    area((2.4, -2.6, 2.2), (math.radians(55), 0, math.radians(48)), (0.6, 0.6), 14, (1, 0.62, 0.38))
    area((0.1, -3.1, 1.9), (math.radians(70), 0, 0), (1.6, 0.3), 3, (0.90, 0.93, 1.0))  # a little cool light on the lid
    w = bpy.data.worlds.new("w")
    bpy.context.scene.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.010, 0.007, 0.006, 1)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.lens, cam.data.clip_end = 35, 120
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    return cam


def project(p, cam):
    """World point -> picture fraction from the top left, plus depth along the view."""
    z = p[1] - cam.location.y
    f = cam.data.lens / cam.data.sensor_width
    return 0.5 + f * (p[0] - cam.location.x) / z, 0.5 - (f * (p[2] - cam.location.z) / z - cam.data.shift_y) * 16 / 9, z


def patch(todo, cam, src, dst):
    """Repaint one region after a texture changed, so the rest of the frame need not be rendered again."""
    import numpy as np
    from PIL import Image
    s, r = bpy.context.scene, bpy.context.scene.render
    dst.mkdir(parents=True, exist_ok=True)
    for i in todo:
        if (dst / f"{i:04d}.png").exists() or not (src / f"{i:04d}.png").exists():
            continue
        camera_at(i, cam)
        q = [project((x, y, z), cam) for x in (0.42, 1.24) for y in (-1.62, -1.10) for z in (0.77, 1.35)]
        x0, x1 = max(0, min(p[0] for p in q) - 0.004), min(1, max(p[0] for p in q) + 0.004)
        y0, y1 = max(0, min(p[1] for p in q) - 0.006), min(1, max(p[1] for p in q) + 0.006)
        r.use_border, r.use_crop_to_border = True, False
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0, x1, 1 - y1, 1 - y0
        s.render.filepath = tmp = f"/tmp/patch_{i:04d}.png"
        bpy.ops.render.render(write_still=True)
        base, new = Image.open(src / f"{i:04d}.png").convert("RGB"), Image.open(tmp).convert("RGB")
        w, h = base.size
        yy, xx = np.mgrid[0:h, 0:w]
        edge = [d for d, keep in ((xx - x0 * w, x0 > 0), (x1 * w - xx, x1 < 1), (yy - y0 * h, y0 > 0), (y1 * h - yy, y1 < 1)) if keep]
        m = np.clip((np.min(edge, 0) - 2) / min(6, max(1.5, (x1 - x0) * w / 30)), 0, 1) if edge else np.ones((h, w))
        Image.composite(new, base, Image.fromarray((m * 255).astype("uint8"))).save(dst / f"{i:04d}.png")
        Path(tmp).unlink()


def depth_maps(todo, cam, dst, w=640):
    """Distance along the view for every pixel, log-scaled from 1 m to 100 m into 8 bits. Glows are see-through."""
    from PIL import Image
    s, vl = bpy.context.scene, bpy.context.view_layer
    for o in bpy.data.objects:
        if o.type == "LIGHT" or o.name.split(".")[0] in ("glow", "halo", "mini glow"):
            o.hide_render = True
    m, nt, out = nodes("depth")
    z, log = nt.nodes.new("ShaderNodeCameraData"), nt.nodes.new("ShaderNodeMath")
    em = nt.nodes.new("ShaderNodeEmission")
    log.operation, log.inputs[1].default_value = "LOGARITHM", 100
    nt.links.new(z.outputs["View Z Depth"], log.inputs[0])
    nt.links.new(log.outputs[0], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    vl.material_override = m
    s.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    s.view_settings.view_transform = "Raw"
    s.cycles.samples, s.cycles.use_denoising, s.cycles.use_adaptive_sampling = 1, False, False
    s.cycles.max_bounces, s.cycles.filter_width = 0, 0.01
    s.render.resolution_x, s.render.resolution_y = w, round(w * 9 / 16)
    s.render.image_settings.color_mode, s.render.dither_intensity = "BW", 0
    dst.mkdir(parents=True, exist_ok=True)
    for i in todo:
        camera_at(i, cam)
        s.render.filepath = tmp = f"/tmp/depth_{i:04d}.png"
        bpy.ops.render.render(write_still=True)
        Image.open(tmp).convert("L").save(dst / f"{i:04d}.webp", lossless=True, method=6)
        Path(tmp).unlink()


def settings(width, samples):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = samples
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = 0.04
    s.cycles.use_denoising = True
    s.cycles.denoiser = "OPENIMAGEDENOISE"
    s.cycles.max_bounces, s.cycles.diffuse_bounces, s.cycles.glossy_bounces = 6, 2, 3
    s.cycles.transparent_max_bounces = 40
    s.cycles.sample_clamp_indirect = 3
    s.cycles.use_light_tree = True
    s.cycles.caustics_reflective = s.cycles.caustics_refractive = False
    s.cycles.seed = 5
    s.render.resolution_x, s.render.resolution_y = width, round(width * 9 / 16)
    s.render.use_persistent_data = True
    s.view_settings.view_transform = "Standard"  # keeps the cloth at #FF0005
    s.view_settings.look = "None"
    s.render.image_settings.file_format = "PNG"


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--frame", type=int, nargs="*")
    p.add_argument("--range", type=int, nargs=3, metavar=("OFFSET", "END", "STEP"))
    p.add_argument("--out", default="/tmp/frame.png")
    p.add_argument("--outdir")
    p.add_argument("--width", type=int, default=1600)
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--threads", type=int, default=0)
    p.add_argument("--save")
    p.add_argument("--patch", help="re-render only the phone and the passports in the frames of this folder")
    p.add_argument("--depth", action="store_true", help="write depth maps instead of pictures")
    a = p.parse_args(argv)
    cam = build()
    settings(a.width, a.samples)
    s = bpy.context.scene
    if a.threads:
        s.render.threads_mode, s.render.threads = "FIXED", a.threads
    if a.save:
        for i in range(N_FRAMES):
            camera_at(i, cam)
            cam.keyframe_insert("location", frame=i)
            cam.data.keyframe_insert("shift_y", frame=i)
        s.frame_start, s.frame_end = 0, N_FRAMES - 1
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(a.save).resolve()), compress=True)
        return
    todo = a.frame if a.frame is not None else range(*a.range)
    if a.depth:
        return depth_maps(todo, cam, Path(a.outdir))
    if a.patch:
        return patch(todo, cam, Path(a.patch), Path(a.outdir))
    for i in todo:
        out = Path(a.outdir) / f"{i:04d}.png" if a.outdir else Path(a.out)
        if a.outdir and out.exists():
            continue
        camera_at(i, cam)
        s.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
