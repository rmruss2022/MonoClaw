#!/usr/bin/env python3
"""
build_mind.py  --  Build Kael's mind as a 3D model in Blender.

Run headless:
  blender --background --python build_mind.py -- \
      --spec /path/mind_spec.json --out /path/out --render

What it makes:
  - each organ = an emissive sphere sized by weight, with a 3D text label
  - regions  = translucent dome(governance) / hemispheres / sensing funnel / memory floor / loss drain
  - flows    = bezier tubes between organs, colored by kind (loop/bus/recall/forget/govern/...)
  - heartbeat= an animated pulse sphere that travels the heartbeat_sequence
  - saves <out>/mind.blend and (with --render) turntable stills <out>/turn_000.png ...

Data-driven: edit mind_spec.json, re-run, the model changes.
"""
import bpy, bmesh, json, sys, os, math, argparse
from mathutils import Vector

# ---------- args (after the `--`) ----------
argv = sys.argv
argv = argv[argv.index("--") + 1:] if "--" in argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--spec", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--render", action="store_true")
ap.add_argument("--anim", action="store_true")      # render the heartbeat animation frames
ap.add_argument("--frames", type=int, default=16)   # turntable stills
args = ap.parse_args(argv)

os.makedirs(args.out, exist_ok=True)
with open(args.spec) as f:
    SPEC = json.load(f)

# ---------- clean scene ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in \
    [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
try:
    scene.eevee.use_bloom = True
except Exception:
    pass
scene.render.resolution_x = int(os.environ.get("BEAT_RESX","1600"))
scene.render.resolution_y = int(os.environ.get("BEAT_RESY","1200"))
scene.render.film_transparent = False

world = bpy.data.worlds.new("mindworld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    c = SPEC["world"]["bg"]
    bg.inputs[0].default_value = (c[0], c[1], c[2], 1.0)
    bg.inputs[1].default_value = 1.0

COL = {}  # id -> object
LABELS = []        # organ labels -> billboarded toward camera
REGION_LABELS = [] # region titles -> billboarded toward camera (single TRACK_TO, like organ labels)

def mat_emissive(name, rgb, strength=2.0, alpha=1.0, transmission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if alpha < 1.0:
        # translucent glowing shell
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        em.inputs[1].default_value = strength
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs[0].default_value = 1.0 - alpha
        nt.links.new(em.outputs[0], mix.inputs[1])
        nt.links.new(tr.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs[0])
        m.blend_method = 'BLEND'
        m.show_transparent_back = False
    else:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs[0].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        em.inputs[1].default_value = strength
        nt.links.new(em.outputs[0], out.inputs[0])
    return m

def add_label(text, loc, size=0.26, rgb=(1,1,1), billboard=True):
    cu = bpy.data.curves.new(text, 'FONT')
    cu.body = text
    cu.align_x = 'CENTER'
    ob = bpy.data.objects.new("lbl_" + text, cu)
    ob.data.size = size
    ob.location = (loc[0], loc[1], loc[2])
    ob.rotation_euler = (math.radians(90), 0, 0)  # base upright; standing in XZ plane, facing -Y
    ob.active_material = mat_emissive("lblmat_" + text, rgb, strength=3.0)
    scene.collection.objects.link(ob)
    if billboard:
        LABELS.append(ob)
    else:
        REGION_LABELS.append(ob)
    return ob

def add_sphere(name, loc, r, rgb, weight=1.0):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=32, ring_count=16)
    ob = bpy.context.active_object
    ob.name = name
    bpy.ops.object.shade_smooth()
    strength = 1.2 + 2.2 * weight
    mat = mat_emissive("m_" + name, rgb, strength=strength)
    ob.active_material = mat
    # stash the resting emission strength + its node so the heartbeat can flare it
    ob["rest_strength"] = strength
    return ob

def emission_node(ob):
    """Return the Emission node's strength input for an organ/flow material."""
    m = ob.active_material
    if not m or not m.use_nodes:
        return None
    for n in m.node_tree.nodes:
        if n.type == 'EMISSION':
            return n.inputs[1]
    return None

def add_shell(name, loc, r, rgb, alpha=0.08, kind="sphere"):
    if kind == "dome":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=48, ring_count=24)
        ob = bpy.context.active_object
        # cut bottom half -> dome
        me = ob.data
        bm = bmesh.new(); bm.from_mesh(me)
        for v in list(bm.verts):
            if v.co.z < 0:
                bm.verts.remove(v)
        bm.to_mesh(me); bm.free()
    elif kind == "floor":
        bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=0.5, location=loc, vertices=48)
        ob = bpy.context.active_object
    elif kind == "funnel":
        bpy.ops.mesh.primitive_cone_add(radius1=r, radius2=0.2, depth=2.4, location=loc, vertices=36)
        ob = bpy.context.active_object
        ob.rotation_euler = (math.radians(180), 0, 0)
    elif kind == "drain":
        bpy.ops.mesh.primitive_cone_add(radius1=r, radius2=0.05, depth=1.6, location=loc, vertices=36)
        ob = bpy.context.active_object
        ob.rotation_euler = (math.radians(180), 0, 0)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=40, ring_count=20)
        ob = bpy.context.active_object
    ob.name = name
    bpy.ops.object.shade_smooth()
    ob.active_material = mat_emissive("sh_" + name, rgb, strength=0.9, alpha=alpha)
    return ob

FLOW_COLORS = {
    "intake":  (0.28, 0.85, 0.55),
    "loop":    (0.42, 0.55, 1.0),
    "bus":     (0.30, 0.9, 0.95),
    "depth":   (0.95, 0.45, 0.62),
    "act":     (1.0, 0.75, 0.3),
    "write":   (0.7, 0.72, 0.85),
    "recall":  (0.65, 0.5, 1.0),
    "forget":  (0.55, 0.42, 0.5),
    "govern":  (0.55, 0.36, 0.95),
    "ring":    (0.86, 0.7, 0.42),
    "hinge":   (0.95, 0.8, 0.5),
}
FLOWS_BY_SRC = {}  # organ id -> [flow objects leaving it]

def add_flow(a, b, kind, src=None):
    pa = Vector(a); pb = Vector(b)
    cu = bpy.data.curves.new("flow", 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = 0.028
    cu.bevel_resolution = 3
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(1)
    p0, p1 = sp.bezier_points
    mid = (pa + pb) / 2
    mid.z += (pb - pa).length * 0.18   # gentle arc
    p0.co = pa; p1.co = pb
    for p, co in ((p0, pa), (p1, pb)):
        p.handle_left_type = p.handle_right_type = 'AUTO'
    p0.handle_right = mid; p1.handle_left = mid
    ob = bpy.data.objects.new("flow_%s" % kind, cu)
    rgb = FLOW_COLORS.get(kind, (0.6, 0.6, 0.6))
    ob.active_material = mat_emissive("fm_%s" % kind, rgb, strength=1.6)
    ob["rest_strength"] = 1.6
    scene.collection.objects.link(ob)
    if src is not None:
        FLOWS_BY_SRC.setdefault(src, []).append(ob)
    return ob

# ---------- build regions ----------
for rid, r in SPEC["regions"].items():
    sh = add_shell("region_" + rid, r["pos"], r["radius"], r["color"],
                   alpha=0.07 if r["kind"] in ("dome", "sphere", "hemisphere") else 0.12,
                   kind=r["kind"])
    if "label_pos" in r:
        lp = r["label_pos"]
    else:
        lbl_z = r["pos"][2] + r["radius"] * (0.9 if r["kind"] == "dome" else 0.0) + 0.3
        lp = (r["pos"][0], r["pos"][1], lbl_z)
    # Region titles are anchored in 3D (not billboarded) so the three hemisphere/
    # dome titles never swing to the same screen location as the camera orbits.
    add_label(r["label"], (lp[0], lp[1], lp[2]),
              size=0.44, rgb=[min(1, c * 1.5) for c in r["color"]],
              billboard=False)

# ---------- build organs ----------
pos_of = {}
for o in SPEC["organs"]:
    region = SPEC["regions"][o["region"]]
    rgb = region["color"]
    if o.get("planned"):
        rgb = [c * 0.6 + 0.2 for c in rgb]
    ob = add_sphere("organ_" + o["id"], o["pos"], o["r"], rgb, o.get("weight", 0.6))
    COL[o["id"]] = ob
    pos_of[o["id"]] = o["pos"]
    add_label(o["label"], (o["pos"][0], o["pos"][1], o["pos"][2] + o["r"] + 0.18),
              size=0.17, rgb=(0.92, 0.94, 1.0))

# ---------- build flows ----------
for fl in SPEC["flows"]:
    if fl["from"] in pos_of and fl["to"] in pos_of:
        add_flow(pos_of[fl["from"]], pos_of[fl["to"]], fl["kind"], src=fl["from"])

# ---------- heartbeat pulse (animated) ----------
# Each cognitive beat: the pulse TRAVELS organ->organ, and every organ it lands on
# FLARES (emission jumps + sphere swells) then settles back, so you literally watch
# the mind fire in cognitive-cycle order. The flows leaving the firing organ brighten
# with it, showing the signal moving between organ systems.
seq = SPEC.get("heartbeat_sequence", [])
if seq:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.26, location=pos_of.get(seq[0]["organ"], (0,0,3)))
    pulse = bpy.context.active_object
    pulse.name = "HEARTBEAT_PULSE"
    bpy.ops.object.shade_smooth()
    pulse.active_material = mat_emissive("pulsemat", (1.0, 0.95, 0.4), strength=9.0)

    per = int(os.environ.get("BEAT_PER", "24"))  # frames per step (slower = readable)
    scene.frame_start = 1
    scene.frame_end = per * len(seq) + 1

    # --- pulse travel (position) ---
    for i, s in enumerate(seq):
        p = pos_of.get(s["organ"])
        if not p:
            continue
        pulse.location = p
        pulse.keyframe_insert("location", frame=1 + i * per)
    p0 = pos_of.get(seq[0]["organ"])
    if p0:
        pulse.location = p0
        pulse.keyframe_insert("location", frame=scene.frame_end)

    # --- organ flare: emission + scale keyframes synced to arrival ---
    FLARE_MULT = 4.5     # emission jumps to rest*this when fired
    SWELL = 1.45         # scale swells to this when fired
    # seed all organs at rest on frame 1 (so unfired organs hold their baseline)
    for oid, ob in COL.items():
        rest = ob.get("rest_strength", 2.0)
        inp = emission_node(ob)
        if inp:
            inp.default_value = rest
            inp.keyframe_insert("default_value", frame=1)
        ob.scale = (1, 1, 1)
        ob.keyframe_insert("scale", frame=1)
    for fob in [f for lst in FLOWS_BY_SRC.values() for f in lst]:
        inp = emission_node(fob)
        if inp:
            inp.default_value = fob.get("rest_strength", 1.6)
            inp.keyframe_insert("default_value", frame=1)

    for i, s in enumerate(seq):
        oid = s["organ"]
        ob = COL.get(oid)
        if not ob:
            continue
        rest = ob.get("rest_strength", 2.0)
        f_arrive = 1 + i * per
        f_pre = max(1, f_arrive - per + 2)
        f_peak = f_arrive + 2
        f_post = f_arrive + per - 2
        inp = emission_node(ob)
        # emission: rest -> peak -> rest
        if inp:
            inp.default_value = rest;              inp.keyframe_insert("default_value", frame=f_pre)
            inp.default_value = rest * FLARE_MULT; inp.keyframe_insert("default_value", frame=f_peak)
            inp.default_value = rest;              inp.keyframe_insert("default_value", frame=f_post)
        # scale swell -> settle
        ob.scale = (1, 1, 1);          ob.keyframe_insert("scale", frame=f_pre)
        ob.scale = (SWELL,)*3;         ob.keyframe_insert("scale", frame=f_peak)
        ob.scale = (1, 1, 1);          ob.keyframe_insert("scale", frame=f_post)
        # light up the flows leaving this organ (signal travelling outward)
        for fob in FLOWS_BY_SRC.get(oid, []):
            finp = emission_node(fob)
            if finp:
                frest = fob.get("rest_strength", 1.6)
                finp.default_value = frest;       finp.keyframe_insert("default_value", frame=f_pre)
                finp.default_value = frest * 4.0; finp.keyframe_insert("default_value", frame=f_peak)
                finp.default_value = frest;       finp.keyframe_insert("default_value", frame=f_post)

    # smooth/consistent interpolation on all heartbeat fcurves
    for ob in list(COL.values()) + [pulse] + [f for lst in FLOWS_BY_SRC.values() for f in lst]:
        ad = getattr(ob, "animation_data", None)
        if ad and ad.action:
            for fc in ad.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'BEZIER'
        m = ob.active_material
        if m and getattr(m, "node_tree", None) and m.node_tree.animation_data and m.node_tree.animation_data.action:
            for fc in m.node_tree.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'BEZIER'

# ---------- lights ----------
for lp, e in [((-6, -8, 9), 4000), ((7, 7, 10), 2600), ((0, 0, -6), 1200)]:
    light = bpy.data.lights.new("L", 'POINT')
    light.energy = e
    lob = bpy.data.objects.new("L", light)
    lob.location = lp
    scene.collection.objects.link(lob)

# ---------- camera + turntable empty ----------
cam_target = bpy.data.objects.new("CamTarget", None)
cam_target.location = (0, 0.4, 3.4)
scene.collection.objects.link(cam_target)

cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 38
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

pivot = bpy.data.objects.new("Pivot", None)
pivot.location = (0, 0.4, 3.4)
scene.collection.objects.link(pivot)
cam.parent = pivot
# Steadier, higher 3/4 view so Y-depth reads and the pulse is followable.
cam.location = (-2.6, -18.5, 9.5)
cam_data.lens = 34
# aim camera at target
tcon = cam.constraints.new('TRACK_TO')
tcon.target = cam_target
tcon.track_axis = 'TRACK_NEGATIVE_Z'
tcon.up_axis = 'UP_Y'

# ---------- billboard ONLY the small organ labels toward the camera ----------
# LOCKED_TRACK keeps Z up while the label's front turns to face the camera as it orbits.
for lb in LABELS:
    lb.rotation_euler = (math.radians(90), 0, 0)
    con = lb.constraints.new('TRACK_TO')
    con.target = cam
    con.track_axis = 'TRACK_Z'      # text faces +Z after the 90deg X-rotation, aim it at cam
    con.up_axis = 'UP_Y'

# ---------- region titles: anchored upright, only YAW toward camera (never pitch/stack) ----------
# LOCKED_TRACK locks world Z as the up axis, so titles stay level and spread across
# the frame at their true 3D positions instead of all converging on screen-center.
for lb in REGION_LABELS:
    # Billboard region titles toward the camera exactly like organ labels: a single
    # TRACK_TO (track +Z at cam, up +Y) keeps them face-on and readable from every
    # orbit angle (no mirror-reversal, which LOCKED_TRACK/LOCK_Z caused from behind).
    # Their outboard label_pos values in the spec keep the big titles from overlapping.
    lb.rotation_euler = (math.radians(90), 0, 0)
    face = lb.constraints.new('TRACK_TO')
    face.target = cam
    face.track_axis = 'TRACK_Z'
    face.up_axis = 'UP_Y'

# ---------- save blend ----------
blend_path = os.path.join(args.out, "mind.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend_path)
print("SAVED", blend_path)

# ---------- gentle camera drift across the whole beat (NOT a full orbit) ----------
# A small ease-in/out yaw so the scene has life but the viewer can still track the
# pulse from organ to organ. Keyframe the pivot across the animation's frame range.
if seq:
    import math as _m
    drift = _m.radians(float(os.environ.get("BEAT_DRIFT_DEG", "26")))
    f0, f1 = scene.frame_start, scene.frame_end
    pivot.rotation_euler = (0, 0, -drift / 2); pivot.keyframe_insert("rotation_euler", frame=f0)
    pivot.rotation_euler = (0, 0,  drift / 2); pivot.keyframe_insert("rotation_euler", frame=f1)
    ad = pivot.animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = 'SINE'; kp.easing = 'EASE_IN_OUT'

# ---------- render ----------
# Modes:
#   --render            -> turntable stills (legacy, static scene preview)
#   --anim              -> the full heartbeat ANIMATION as a frame sequence (beat_###.png)
# The heartbeat animation is the real deliverable; captions + mp4 are added by ffmpeg
# afterward (see render_beat.sh), driven by the caption map we dump below.
if seq:
    # dump the per-step caption timing so the ffmpeg pass can burn captions in sync
    cap = []
    for i, s in enumerate(seq):
        cap.append({
            "step": s.get("step", i + 1),
            "title": s.get("title", s.get("organ", "")),
            "caption": s.get("caption", s.get("label", "")),
            "frame_start": 1 + i * per,
            "frame_end": 1 + (i + 1) * per,
        })
    with open(os.path.join(args.out, "captions.json"), "w") as cf:
        json.dump({"fps": scene.render.fps, "per": per,
                   "frame_start": scene.frame_start, "frame_end": scene.frame_end,
                   "steps": cap}, cf, indent=2)
    print("CAPTIONS", os.path.join(args.out, "captions.json"))

if args.anim and seq:
    scene.render.fps = int(os.environ.get("BEAT_FPS", "24"))
    for f in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(f)
        scene.render.filepath = os.path.join(args.out, "beat_%04d.png" % f)
        bpy.ops.render.render(write_still=True)
    print("ANIM_FRAMES", scene.frame_start, scene.frame_end)

if args.render:
    n = args.frames
    for i in range(n):
        pivot.rotation_euler = (0, 0, math.radians(360.0 * i / n))
        scene.render.filepath = os.path.join(args.out, "turn_%03d.png" % i)
        bpy.ops.render.render(write_still=True)
        print("RENDERED", scene.render.filepath)

print("DONE organs=%d flows=%d" % (len(SPEC["organs"]), len(SPEC["flows"])))
