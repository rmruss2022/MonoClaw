"""Build the flat in Blender from house.json and export a GLB.

Run headless:
  blender --background --factory-startup --python house_blender.py -- house.json out.glb

Why Blender at all, when three.js already draws these boxes? Bevels. Every
edge in the live scene is a perfect 90 degrees, which is why the render reads
as a diagram rather than a room - real edges catch a highlight. Blender gives
us bevel + weighted normals as a modifier pass over geometry we already have,
and exports one GLB, so the viewer swaps ~90 primitive draw calls for a single
mesh. The layout is NOT re-authored here: it is read from the same literals
the viewer uses, so the two cannot drift.

Coordinates: the plan is (x east, z south) with height up, matching three.js.
Blender is Z-up and the glTF exporter maps Blender (x, y, z) -> glTF (x, z, -y),
so to land at glTF (plan_x, height, plan_z) we build at
Blender (plan_x, -plan_z, height). Getting this backwards mirrors the flat,
which is the kind of error you only notice when the bathroom is on the wrong
side of the hall.
"""
import json
import math
import os
import sys

import bpy

WALL_H = 0.95
WALL_T = 0.10
FLOOR_T = 0.06

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
# "all" builds the whole flat; "furniture" builds only the contents.
# The viewer keeps floors, walls and windows procedural because the cutaway
# (near walls drop to a stub as the model turns) and the per-room glow both
# mutate those meshes every frame. Baking them into a GLB would freeze both.
# Furniture does not move, so furniture is what is worth baking.
MODE = argv[2] if len(argv) > 2 else "all"
D = json.load(open(SRC))
HOUSE, PAL, FURN = D["house"], D["pal"], D["furniture"]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def srgb_to_linear(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


_mats = {}


def mat(key):
    """One material per palette entry, converted sRGB -> linear.

    glTF base colours are linear; dropping the hex straight in makes every
    surface noticeably paler than the viewer's, and the flat stops matching
    the photographs it was derived from.
    """
    if key in _mats:
        return _mats[key]
    # "frame" is not in the viewer's palette - window frames are a one-off
    # near-black in the renderer, so mirror that here rather than inventing a
    # palette entry the viewer would not use.
    hexv = 0x24262B if key == "frame" else PAL[key]
    if key == "carglass":
        hexv = PAL["carglass"]
    r, g, b = (hexv >> 16) & 255, (hexv >> 8) & 255, hexv & 255
    m = bpy.data.materials.new("m_" + key)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (
        srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), 1.0)
    rough = {"glass": 0.06, "steel": 0.32, "tile": 0.45, "grey": 0.5,
             "frame": 0.45, "carglass": 0.10, "chrome": 0.18,
             "concrete": 0.85}.get(key, 0.72)
    bsdf.inputs["Roughness"].default_value = rough
    if key in ("steel", "black", "frame", "chrome"):
        bsdf.inputs["Metallic"].default_value = 0.65
    if key == "glass":
        # Match the viewer: glazing is translucent, not a solid blue slab.
        bsdf.inputs["Alpha"].default_value = 0.34
        m.blend_method = "BLEND"
    _mats[key] = m
    return m


def box(name, cx, cz_plan, cy, sx, sz_plan, sy, key):
    """cx/cz_plan = plan centre, cy = centre height, s* = full sizes."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, -cz_plan, cy))
    o = bpy.context.active_object
    o.name = name
    o.scale = (sx, sz_plan, sy)
    bpy.ops.object.transform_apply(scale=True)
    o.data.materials.append(mat(key))
    return o


def cyl(name, cx, cz_plan, cy, r, h, key, rx=0.0, rz=0.0):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, vertices=24,
                                        location=(cx, -cz_plan, cy))
    o = bpy.context.active_object
    o.name = name
    # rx/rz exist for wheels: a wheel is a cylinder lying on its side. The
    # plan's z axis is Blender's -y, so a roll about the plan's z becomes a
    # roll about Blender's y.
    o.rotation_euler = (rx, rz, 0.0)
    o.data.materials.append(mat(key))
    return o


def tor(name, cx, cz_plan, cy, r, tube, key):
    """Flat ring. Exists for the coffee table's leg bracing - see the viewer."""
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=tube,
                                     major_segments=48, minor_segments=12,
                                     location=(cx, -cz_plan, cy))
    o = bpy.context.active_object
    o.name = name
    o.data.materials.append(mat(key))
    return o


built = []

# ---------------------------------------------------------------- floors
SHELL = MODE != "furniture"
for r in (HOUSE["rooms"] if SHELL else []):
    key = r.get("floor") or "oak"
    y = 0.038 if r.get("inset") else 0.03
    built.append(box("floor_" + r["name"], r["x"] + r["w"] / 2, r["z"] + r["d"] / 2,
                     y, r["w"], r["d"], FLOOR_T, key))

# ---------------------------------------------------------------- walls
def wall_runs(side, length, openings):
    """Yield (offset, length) spans, skipping each opening on that side.

    Same splitting rule as the viewer's run(): draw up to a gap, resume after
    it. Reimplemented rather than shared because one is JS and one is Python,
    which is exactly why house_connectivity.py checks the door table itself
    rather than trusting either renderer.
    """
    gaps = sorted(((d["at"] - d["w"] / 2, d["at"] + d["w"] / 2)
                   for d in openings if d["side"] == side), key=lambda g: g[0])
    at = 0.0
    for g0, g1 in gaps:
        if g0 > at:
            yield at, min(g0, length) - at
        at = max(at, g1)
    if at < length:
        yield at, length - at


for r in (HOUSE["rooms"] if SHELL else []):
    doors = [d for d in HOUSE["doors"] if d["room"] == r["name"]]
    wins = [q for q in HOUSE.get("windows", []) if q["room"] == r["name"]]
    # A window is an opening in the wall, same as a door - see the viewer.
    openings = doors + wins
    cy = WALL_H / 2 + FLOOR_T
    for a, l in wall_runs("N", r["w"], openings):
        if l > 0.001:
            built.append(box("wN", r["x"] + a + l / 2, r["z"] + WALL_T / 2, cy, l, WALL_T, WALL_H, "wall"))
    for a, l in wall_runs("S", r["w"], openings):
        if l > 0.001:
            built.append(box("wS", r["x"] + a + l / 2, r["z"] + r["d"] - WALL_T / 2, cy, l, WALL_T, WALL_H, "wall"))
    for a, l in wall_runs("W", r["d"], openings):
        if l > 0.001:
            built.append(box("wW", r["x"] + WALL_T / 2, r["z"] + a + l / 2, cy, WALL_T, l, WALL_H, "wall"))
    for a, l in wall_runs("E", r["d"], openings):
        if l > 0.001:
            built.append(box("wE", r["x"] + r["w"] - WALL_T / 2, r["z"] + a + l / 2, cy, WALL_T, l, WALL_H, "wall"))

    for p in HOUSE.get("partitions", []):
        if p["room"] == r["name"]:
            built.append(box("part", r["x"] + p["x"] + p["w"] / 2, r["z"] + p["z"] + p["d"] / 2,
                             cy, p["w"], p["d"], WALL_H, "wall"))

# ---------------------------------------------------------------- windows
for q in (HOUSE.get("windows", []) if SHELL else []):
    r = next(x for x in HOUSE["rooms"] if x["name"] == q["room"])
    horiz = q["side"] in ("N", "S")
    cx = r["x"] + q["at"] if horiz else (
        r["x"] + WALL_T / 2 if q["side"] == "W" else r["x"] + r["w"] - WALL_T / 2)
    cz = (r["z"] + WALL_T / 2 if q["side"] == "N" else r["z"] + r["d"] - WALL_T / 2) \
        if horiz else r["z"] + q["at"]
    sill = q.get("sill", 0)
    y0 = FLOOR_T + sill
    gh = (FLOOR_T + WALL_H) - y0
    if gh <= 0.02:
        continue
    if sill > 0.001:
        built.append(box("spandrel", cx, cz, FLOOR_T + sill / 2,
                         q["w"] if horiz else WALL_T, WALL_T if horiz else q["w"],
                         sill, "wall"))
    built.append(box("glass", cx, cz, y0 + gh / 2,
                     q["w"] if horiz else WALL_T * 0.30, WALL_T * 0.30 if horiz else q["w"],
                     gh, "glass"))
    T, DP = 0.045, WALL_T * 0.54
    built.append(box("head", cx, cz, y0 + gh - T / 2,
                     q["w"] if horiz else DP, DP if horiz else q["w"], T, "frame"))
    built.append(box("cill", cx, cz, y0 + T / 2,
                     q["w"] if horiz else DP, DP if horiz else q["w"], T, "frame"))
    n = max(1, q.get("panes", 2))
    for i in range(n + 1):
        o = -q["w"] / 2 + q["w"] * i / n
        built.append(box("mullion", cx + (o if horiz else 0), cz + (0 if horiz else o),
                         y0 + gh / 2, T if horiz else DP, DP if horiz else T, gh, "frame"))

# ---------------------------------------------------------------- exterior doors
for d in (HOUSE["doors"] if SHELL else []):
    if not d.get("exterior"):
        continue
    r = next(x for x in HOUSE["rooms"] if x["name"] == d["room"])
    horiz = d["side"] in ("N", "S")
    sx = r["x"] + d["at"] if horiz else (r["x"] + WALL_T / 2 if d["side"] == "W" else r["x"] + r["w"] - WALL_T / 2)
    sz = (r["z"] + WALL_T / 2 if d["side"] == "N" else r["z"] + r["d"] - WALL_T / 2) if horiz else r["z"] + d["at"]
    built.append(box("sill", sx, sz, 0.055,
                     d["w"] if horiz else WALL_T * 1.4, WALL_T * 1.4 if horiz else d["w"], 0.05, "steel"))
    # leaf, hinged at a jamb and swung inward (see the viewer for the sign rule)
    ang = (-1 if d["side"] == "N" else 1) * 1.31 if horiz else \
          (-1 if d["side"] == "E" else 1) * 1.31
    hx = sx - d["w"] / 2 if horiz else sx
    hz = sz if horiz else sz - d["w"] / 2
    # rotate the leaf's midpoint about the hinge
    mx, mz = (d["w"] / 2, 0.0) if horiz else (0.0, d["w"] / 2)
    rx = mx * math.cos(ang) + mz * math.sin(ang)
    rz = -mx * math.sin(ang) + mz * math.cos(ang)
    leaf = box("leaf", hx + rx, hz + rz, FLOOR_T + WALL_H * 0.49,
               d["w"] * 0.96, 0.05, WALL_H * 0.98, "espresso")
    leaf.rotation_euler = (0, 0, -(ang + (0 if horiz else math.pi / 2)))
    built.append(leaf)

# ---------------------------------------------------------------- furniture
for rname, items in FURN.items():
    r = next(x for x in HOUSE["rooms"] if x["name"] == rname)
    for i, f in enumerate(items):
        hh = f["tube"] * 2 if f["t"] == "tor" else f["h"]
        # `yc` is an explicit centre height, used where an object has been
        # rotated and f.h no longer describes its vertical extent.
        y = FLOOR_T + f["yc"] if f.get("yc") is not None \
            else FLOOR_T + f.get("y", 0) + hh / 2
        if f["t"] == "tor":
            built.append(tor("%s_%d" % (rname, i), r["x"] + f["x"], r["z"] + f["z"], y,
                             f["r"], f["tube"], f["c"]))
        elif f["t"] == "cyl":
            built.append(cyl("%s_%d" % (rname, i), r["x"] + f["x"], r["z"] + f["z"], y,
                             f["r"], f["h"], f["c"],
                             rx=f.get("rx", 0.0), rz=f.get("rz", 0.0)))
        else:
            built.append(box("%s_%d" % (rname, i), r["x"] + f["x"] + f["w"] / 2,
                             r["z"] + f["z"] + f["d"] / 2, y, f["w"], f["d"], f["h"], f["c"]))

# ---------------------------------------------------------------- bevel pass
# The whole reason for the Blender hop. 2 mm, two segments, 30 degree limit:
# enough to catch a highlight on every arris, small enough that nothing reads
# as rounded at the scale this is viewed from.
for o in built:
    bpy.context.view_layer.objects.active = o
    b = o.modifiers.new("bevel", "BEVEL")
    b.width = 0.002
    b.segments = 2
    b.limit_method = "ANGLE"
    b.angle_limit = math.radians(30)
    wn = o.modifiers.new("wn", "WEIGHTED_NORMAL")
    wn.keep_sharp = True

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB",
                          export_apply=True, export_yup=True)
print("OBJECTS", len(built))
print("WROTE", OUT, os.path.getsize(OUT))
