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
TEXDIR = argv[3] if len(argv) > 3 else ""

# Palette key -> (Poly Haven CC0 slug, metres per texture tile).
# The tile size matters more than the texture choice. Oak boards about 2.2 m
# long is roughly right for a real floor; left at the default 1 m everything
# looks like dolls' house scrapbook paper, which is the usual way textured
# renders go wrong.
# slug, metres per tile, and whether to TINT.
# Tint multiplies the texture into the palette colour instead of replacing it.
# Without it, texturing the charcoal sofa frame with a linen weave overwrote
# the dark grey with the weave's own pale colour and the whole sofa rendered
# white - the texture is meant to add weave, not repaint the furniture.
TEXTURED = {
    "oak":      ("oak_wood_planks", 2.2, False),
    "linen":    ("rough_linen", 0.7, True),
    "charcoal": ("rough_linen", 0.7, True),
    "concrete": ("concrete_floor_worn_001", 3.0, False),
    "tile":     ("long_white_tiles", 1.4, False),
}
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
    if key == "carglass":
        bsdf.inputs["Alpha"].default_value = 0.55
        m.blend_method = "BLEND"
    if TEXDIR and key in TEXTURED:
        _texture(m, bsdf, *TEXTURED[key])
    _mats[key] = m
    return m


def _texture(m, bsdf, slug, metres, tint=False):
    """Wire a Poly Haven CC0 material set into an existing Principled BSDF.

    Colour -> Base Color, roughness -> Roughness, normal through a Normal Map
    node, AO multiplied into the colour where one exists. Two details that are
    easy to get wrong and very visible:
      - roughness and normal maps are DATA, not pictures. They must be
        Non-Color or Blender applies an sRGB curve to them and the surface
        comes out with the wrong gloss and a washed-out bump.
      - the maps must share one Mapping node, otherwise the normal slides
        against the colour and the material shimmers when the camera moves.
    """
    import os as _os
    d = _os.path.join(TEXDIR, slug)
    if not _os.path.isdir(d):
        print("  no texture dir for %s, leaving flat colour" % slug)
        return
    nt = m.node_tree
    files = {f.split("_2k")[0].split(slug + "_")[-1]: _os.path.join(d, f)
             for f in _os.listdir(d) if f.endswith((".jpg", ".png"))}

    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.0 / metres,) * 3
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    def tex(key, non_color):
        path = files.get(key)
        if not path:
            return None
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(path, check_existing=True)
        if non_color:
            n.image.colorspace_settings.name = "Non-Color"
        nt.links.new(mapping.outputs["Vector"], n.inputs["Vector"])
        return n

    diff = tex("diff", False)
    rough = tex("rough", True)
    nor = tex("nor_gl", True)
    ao = tex("ao", True)

    base = tuple(bsdf.inputs["Base Color"].default_value)
    if diff and tint:
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        nt.links.new(diff.outputs["Color"], mul.inputs[6])
        mul.inputs[7].default_value = base
        nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
    elif diff:
        if ao:
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 0.65
            nt.links.new(diff.outputs["Color"], mix.inputs[6])
            nt.links.new(ao.outputs["Color"], mix.inputs[7])
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        else:
            nt.links.new(diff.outputs["Color"], bsdf.inputs["Base Color"])
    if rough:
        nt.links.new(rough.outputs["Color"], bsdf.inputs["Roughness"])
    if nor:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.8
        nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])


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
               d["w"] * 0.96, 0.055, WALL_H * 0.98, "espresso")
    leaf.rotation_euler = (0, 0, -(ang + (0 if horiz else math.pi / 2)))
    built.append(leaf)

    # Jambs line the reveal so the opening reads as made rather than broken.
    # Same reasoning as the viewer - see the note there.
    for off in (-d["w"] / 2, d["w"] / 2):
        jx = sx + (off if horiz else 0)
        jz = sz + (0 if horiz else off)
        built.append(box("jamb", jx, jz, FLOOR_T + WALL_H / 2,
                         0.055 if horiz else WALL_T * 1.12,
                         WALL_T * 1.12 if horiz else 0.055,
                         WALL_H, "frame"))

    # Panels on both faces of the leaf, parented so they swing with it.
    for yo in (WALL_H * 0.20, -WALL_H * 0.20):
        for zo in (0.032, -0.032):
            pnl = box("panel", 0.0, 0.0, 0.0, d["w"] * 0.66, 0.012,
                      WALL_H * 0.30, "black")
            pnl.parent = leaf
            pnl.matrix_parent_inverse = leaf.matrix_world.inverted()
            pnl.location = (0.0, zo, yo)
            built.append(pnl)

# ---------------------------------------------------------------- furniture
for rname, items in FURN.items():
    r = next(x for x in HOUSE["rooms"] if x["name"] == rname)
    for i, f in enumerate(items):
        # Group tag travels into the mesh name so the viewer can swap out just
        # the car and leave the workbench standing. Must match the naming in
        # control.html exactly or the swap silently does nothing.
        nm = ("%s#%s_%d" % (rname, f["grp"], i)) if f.get("grp") else ("%s_%d" % (rname, i))
        hh = f["tube"] * 2 if f["t"] == "tor" else f["h"]
        # `yc` is an explicit centre height, used where an object has been
        # rotated and f.h no longer describes its vertical extent.
        y = FLOOR_T + f["yc"] if f.get("yc") is not None \
            else FLOOR_T + f.get("y", 0) + hh / 2
        if f["t"] == "tor":
            built.append(tor(nm, r["x"] + f["x"], r["z"] + f["z"], y,
                             f["r"], f["tube"], f["c"]))
        elif f["t"] == "cyl":
            built.append(cyl(nm, r["x"] + f["x"], r["z"] + f["z"], y,
                             f["r"], f["h"], f["c"],
                             rx=f.get("rx", 0.0), rz=f.get("rz", 0.0)))
        else:
            built.append(box(nm, r["x"] + f["x"] + f["w"] / 2,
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

if MODE == "render":
    # ---------------------------------------------------------------- render
    # The dashboard view is a diagram: flat colour, one ambient light, no
    # bounce. This is the same geometry asked to behave like a room - real
    # materials, an HDRI world, warm lamps inside. "Cosy" turns out to be
    # almost entirely a lighting problem rather than a modelling one.
    import math as _m

    scene.render.engine = "CYCLES"
    # Overridable so a smoke test costs seconds instead of minutes. A render
    # pipeline that can only be exercised at full quality gets exercised once,
    # at the end, when a crash is most expensive.
    scene.cycles.samples = int(os.environ.get("OH_SAMPLES", "160"))
    scene.cycles.use_denoising = True
    pct = int(os.environ.get("OH_SCALE", "100"))
    scene.render.resolution_x, scene.render.resolution_y = 1700, 1150
    scene.render.resolution_percentage = pct

    # AgX keeps the highlight on the glazing from blowing out to flat white,
    # and is most of why this reads as photographed rather than screenshotted.
    try:
        scene.view_settings.view_transform = "AgX"
    except TypeError:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = -0.15

    # World: an evening street. Dusk outside plus warm light inside IS the
    # cosy effect; a bright midday sky would just look like an office.
    world = bpy.data.worlds.new("W")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    bg = wnt.nodes["Background"]
    bg.inputs["Strength"].default_value = 0.30
    hdri = os.path.join(TEXDIR, "modern_evening_street_2k.hdr")
    if os.path.exists(hdri):
        env = wnt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(hdri, check_existing=True)
        wnt.links.new(env.outputs["Color"], bg.inputs["Color"])
    else:
        bg.inputs["Color"].default_value = (0.05, 0.07, 0.12, 1)
        print("  no HDRI found, using flat dusk")

    def lamp(name, x, z_plan, height, energy, size, warmth):
        """Warm area light. Colour temperature does the heavy lifting:
        2700K pools of light against a blue dusk is the whole look."""
        d = bpy.data.lights.new(name, type="AREA")
        d.energy = energy
        d.size = size
        d.color = warmth
        o = bpy.data.objects.new(name, d)
        o.location = (x, -z_plan, height)
        # Hide the lamp OBJECT from camera rays. An area light sitting 1.3 m
        # up in an open-topped room is directly visible from above, so it
        # renders as a glowing white slab lying in mid-air over the sofa. It
        # still lights the room exactly as before; it just is not photographed.
        if hasattr(o, "visible_camera"):
            o.visible_camera = False
        scene.collection.objects.link(o)
        return o

    TUNG = (1.0, 0.72, 0.45)     # ~2700 K
    COOL = (0.78, 0.86, 1.0)
    # living end, over the couch and the coffee table
    lamp("l_living", 1.5, 2.1, 1.95, 210, 1.7, TUNG)
    # kitchen worktop
    lamp("l_kitchen", 5.4, 2.6, 1.95, 160, 1.5, TUNG)
    # hall and both bedrooms, dimmer so the eye goes to the living end
    lamp("l_hall", 3.4, 4.9, 1.95, 55, 1.0, TUNG)
    lamp("l_bed1", 1.7, 7.4, 1.95, 85, 1.3, TUNG)
    lamp("l_bed2", 5.2, 7.5, 1.95, 85, 1.3, TUNG)
    lamp("l_bath", 1.0, 4.9, 1.95, 45, 0.8, COOL)
    lamp("l_garage", 11.0, 5.5, 2.20, 100, 1.6, COOL)

    # A low, cool key from outside the glazing so the north wall reads as
    # having something beyond it rather than being a hole onto black.
    sun = bpy.data.lights.new("sky", type="AREA")
    sun.energy = 90
    sun.size = 7.0
    sun.color = (0.55, 0.68, 1.0)
    so = bpy.data.objects.new("sky", sun)
    so.location = (3.5, 4.5, 2.0)
    so.rotation_euler = (_m.radians(72), 0, 0)
    if hasattr(so, "visible_camera"):
        so.visible_camera = False
    scene.collection.objects.link(so)

    bpy.ops.mesh.primitive_plane_add(size=90, location=(4, -4.5, 0.0))
    gp = bpy.context.active_object
    gp.name = "ground"
    gm = bpy.data.materials.new("m_ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.045, 0.052, 0.07, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.82
    gp.data.materials.append(gm)

    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 52
    cam = bpy.data.objects.new("cam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam

    # Three-quarter view down onto the flat, aimed at the living end rather
    # than the geometric centre - the centre of this plan is a hallway.
    # Aim with a TRACK_TO constraint rather than by computing Euler angles.
    # The hand-rolled version pointed the camera at the horizon and rendered a
    # close-up of the HDRI's tarmac - which is a very clear illustration of
    # why you smoke-test a render at 8 samples before paying for 160.
    target = bpy.data.objects.new("aim", None)
    target.location = (3.4, -4.1, 0.40)
    scene.collection.objects.link(target)
    cam.location = (-6.2, -15.6, 9.4)
    con = cam.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"

    scene.render.filepath = OUT
    scene.render.image_settings.file_format = "PNG"
    print("RENDERING", scene.cycles.samples, "samples ->", OUT)
    bpy.ops.render.render(write_still=True)
    print("OBJECTS", len(built))
    print("WROTE", OUT, os.path.getsize(OUT))
else:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB",
                              export_apply=True, export_yup=True)
    print("OBJECTS", len(built))
    print("WROTE", OUT, os.path.getsize(OUT))
