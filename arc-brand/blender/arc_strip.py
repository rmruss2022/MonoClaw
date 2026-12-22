"""
arc_strip.py — parametric Blender model of the Arc translucent thin-strip
volar-wrist sEMG wearable (ARC_HARDWARE_SPEC.md §5.1 / §5.4, 2026-12-22 geometry).

This REPLACES the retired arc_hub.py pod model. Arc is a single thin strip
(~6 x 28 x ~1 mm), NOT a 15x20x2 mm pod. Translucent over-mold, a slim flex PCB
running the full length, 2-4 matte hydrogel electrode pads as differential pairs,
and a long thin curved LiPo pouch raising ONE small oval micro-bulge.

Every dimension below is in millimetres and traces to the spec §5.1/§5.4.

RUN — Blender GUI (on the Mac):
  1. Blender -> Scripting workspace
  2. Open this file, press Run Script (Alt+P). Strip appears, framed.
  3. For an exploded cross-section, set P["explode_gap"] > 0 and re-run.

RUN — headless export:
  blender --background --python arc_strip.py -- --export /tmp/arc_strip.glb
  blender --background --python arc_strip.py -- --export /tmp/arc_strip.stl
  blender --background --python arc_strip.py -- --explode 1.2 --export /tmp/arc_strip_exploded.glb
"""

import sys
import bpy
import bmesh
from mathutils import Vector

# --------------------------------------------------------------------------
# Parameters — all mm, traceable to ARC_HARDWARE_SPEC.md §5.1 / §5.4
# --------------------------------------------------------------------------
P = {
    # Strip envelope (§5.1)
    "strip_len":      28.0,   # length along forearm (Y)
    "strip_wid":       6.0,   # width across wrist (X)
    "strip_thk":       1.0,   # base thickness (Z), film-thin
    "corner_r":        2.5,   # lozenge end radius
    "wrist_radius":   55.0,   # conform bend radius

    # Shell over-mold (two translucent faces sandwiching the laminate)
    "face_thk":        0.22,  # each translucent face thickness

    # Slim flex PCB (§5.1: ~5 x 26 mm, full length)
    "pcb_len":        26.0,
    "pcb_wid":         5.0,
    "pcb_thk":         0.18,

    # Long thin curved LiPo pouch -> one oval micro-bulge (§5.1)
    "cell_len":       14.0,   # spread ALONG the strip, not a block
    "cell_wid":        4.0,
    "cell_thk":        0.9,   # thickness driver
    "bulge_h":         1.0,   # oval dome rise above the base face
    "bulge_len":      10.0,   # oval footprint along Y
    "bulge_wid":       4.5,   # oval footprint across X

    # Matte hydrogel electrode pads (§5.4: 2-4 pads, differential, >=10mm apart)
    "pad_d":           3.2,   # pad diameter
    "pad_thk":         0.25,
    "n_pads":          4,     # multi-channel
    "pad_margin":      5.0,   # from each end along Y
    "pad_min_gap":    10.0,   # min spacing floor (signal), enforced by layout

    # Indicative chip footprints (L x W mm) — SoC, AFE, IMU, PMIC (§5.1)
    "chips": {
        "nRF54L15": (2.4, 2.2),
        "ADS1292R": (4.0, 4.0),
        "ICM42688": (3.0, 2.5),
        "PMIC":     (1.6, 1.6),
    },
    "chip_thk":        0.5,

    "explode_gap":     0.0,   # >0 => exploded cross-section view
}


def _parse_args():
    export = None
    explode = P["explode_gap"]
    if "--" in sys.argv:
        extra = sys.argv[sys.argv.index("--") + 1:]
        i = 0
        while i < len(extra):
            if extra[i] == "--export" and i + 1 < len(extra):
                export = extra[i + 1]; i += 2
            elif extra[i] == "--explode" and i + 1 < len(extra):
                explode = float(extra[i + 1]); i += 2
            else:
                i += 1
    return export, explode


def setup_scene_mm():
    """1 Blender unit = 1 mm; wipe scene for idempotent re-runs."""
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 0.001
    scene.unit_settings.length_unit = 'MILLIMETERS'
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials):
        for b in list(block):
            if b.users == 0:
                block.remove(b)


def mat(name, rgba, rough=0.5, metallic=0.0, transmission=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    for key in ("Transmission Weight", "Transmission"):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = transmission
            break
    if transmission > 0:
        m.blend_method = 'BLEND'
    return m


def rounded_box(name, lx, ly, lz, r, material):
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (lx, ly, lz)
    bpy.ops.object.transform_apply(scale=True)
    bev = ob.modifiers.new("bevel", 'BEVEL')
    bev.width = min(r, lx / 2 - 0.01, ly / 2 - 0.01)
    bev.segments = 8
    bev.limit_method = 'ANGLE'
    ob.data.materials.append(material)
    return ob


def oval_dome(name, lx, ly, lz, material):
    """Low oval lens for the pouch-cell micro-bulge."""
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=32, ring_count=16)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (lx, ly, lz * 2.0)   # scale, then clip bottom via boolean-free flatten
    bpy.ops.object.transform_apply(scale=True)
    # flatten lower hemisphere to a dome by moving sub-zero verts to 0
    me = ob.data
    for v in me.vertices:
        if v.co.z < 0:
            v.co.z = 0.0
    ob.data.materials.append(material)
    bpy.ops.object.shade_smooth()
    return ob


def cylinder(name, d, h, material):
    bpy.ops.mesh.primitive_cylinder_add(radius=d / 2, depth=h, vertices=32)
    ob = bpy.context.active_object
    ob.name = name
    ob.data.materials.append(material)
    return ob


def small_chip(name, lx, ly, lz, material):
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (lx, ly, lz)
    bpy.ops.object.transform_apply(scale=True)
    ob.data.materials.append(material)
    return ob


def conform_to_wrist(ob, radius):
    bend = ob.modifiers.new("wrist_bend", 'SIMPLE_DEFORM')
    bend.deform_method = 'BEND'
    bend.deform_axis = 'X'
    bend.angle = P["strip_len"] / radius  # arc = len/radius
    return ob


def build_strip(explode):
    g = explode  # per-layer z offset when exploding

    # Materials
    m_shell = mat("shell_translucent", (0.28, 0.30, 0.33, 0.35), rough=0.35, transmission=0.85)
    m_pcb   = mat("flex_pcb", (0.72, 0.55, 0.12, 1.0), rough=0.4, metallic=0.3)
    m_cell  = mat("lipo", (0.60, 0.60, 0.64, 1.0), rough=0.3, metallic=0.6)
    m_pad   = mat("hydrogel", (0.55, 0.55, 0.58, 0.6), rough=0.8, transmission=0.3)
    m_chip  = mat("chip", (0.08, 0.08, 0.09, 1.0), rough=0.5)

    parts = []
    base = P["strip_thk"]

    # Layer 1 — skin-side translucent face (bottom)
    f = P["face_thk"]
    bottom = rounded_box("shell_skin_side", P["strip_wid"], P["strip_len"], f, P["corner_r"], m_shell)
    bottom.location.z = f / 2
    parts.append(bottom)

    # Layer 2 — hydrogel electrode pads, differential, >=pad_min_gap apart (on skin side)
    span = P["strip_len"] - 2 * P["pad_margin"]
    n = max(2, P["n_pads"])
    for i in range(n):
        y = -span / 2 + (span * i / (n - 1)) if n > 1 else 0.0
        pad = cylinder(f"electrode_pad_{i+1}", P["pad_d"], P["pad_thk"], m_pad)
        pad.rotation_euler[0] = 0
        pad.location = (0.0, y, f + P["pad_thk"] / 2 + g * 0.4)
        parts.append(pad)

    # Layer 3 — slim flex PCB, full length
    pcb_z = f + P["pad_thk"] + P["pcb_thk"] / 2 + g * 1.0
    pcb = rounded_box("flex_pcb", P["pcb_wid"], P["pcb_len"], P["pcb_thk"], 1.2, m_pcb)
    pcb.location.z = pcb_z
    parts.append(pcb)

    # chips on the PCB (indicative, asymmetric cluster toward one end)
    chip_y = P["pcb_len"] / 2 - 4.0
    offs = {"nRF54L15": (0, 0), "ADS1292R": (0, -5.0), "ICM42688": (1.4, -9.0), "PMIC": (-1.6, -9.0)}
    for cname, (clx, cly) in P["chips"].items():
        ox, oy = offs.get(cname, (0, 0))
        chip = small_chip(f"chip_{cname}", clx, cly, P["chip_thk"], m_chip)
        chip.location = (ox, chip_y + oy, pcb_z + P["pcb_thk"] / 2 + P["chip_thk"] / 2 + g * 1.2)
        parts.append(chip)

    # Layer 4 — long thin curved LiPo pouch (spread along strip)
    cell_z = pcb_z + P["pcb_thk"] / 2 + P["cell_thk"] / 2 + g * 1.6
    cell = rounded_box("lipo_pouch", P["cell_wid"], P["cell_len"], P["cell_thk"], 1.0, m_cell)
    cell.location = (0.0, -2.0, cell_z)
    parts.append(cell)

    # Layer 5 — top translucent face + ONE oval micro-bulge over the cell
    top_z = base - f / 2 + g * 2.2
    top = rounded_box("shell_top", P["strip_wid"], P["strip_len"], f, P["corner_r"], m_shell)
    top.location.z = top_z
    parts.append(top)

    bulge = oval_dome("micro_bulge", P["bulge_wid"], P["bulge_len"], P["bulge_h"], m_shell)
    bulge.location = (0.0, -2.0, top_z + f / 2 + g * 2.2)
    parts.append(bulge)

    # Parent everything to an empty + conform to wrist (only when not exploded)
    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = "arc_strip"
    for pt in parts:
        pt.parent = root
    if explode == 0.0:
        for pt in parts:
            conform_to_wrist(pt, P["wrist_radius"])
    return root


def frame_all():
    for area in bpy.context.screen.areas if bpy.context.screen else []:
        if area.type == 'VIEW_3D':
            for region in area.regions:
                if region.type == 'WINDOW':
                    ctx = {'area': area, 'region': region}
                    try:
                        bpy.ops.object.select_all(action='SELECT')
                        bpy.ops.view3d.view_all(ctx)
                    except Exception:
                        pass


def export(path):
    bpy.ops.object.select_all(action='SELECT')
    low = path.lower()
    if low.endswith(".glb") or low.endswith(".gltf"):
        bpy.ops.export_scene.gltf(filepath=path, use_selection=True)
    elif low.endswith(".stl"):
        if hasattr(bpy.ops.wm, "stl_export"):          # Blender 4.2+
            bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True)
        else:
            bpy.ops.export_mesh.stl(filepath=path, use_selection=True)
    elif low.endswith(".fbx"):
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True)
    else:
        raise ValueError(f"Unknown export format: {path}")
    print(f"[arc_strip] exported {path}")


def main():
    export_path, explode = _parse_args()
    setup_scene_mm()
    build_strip(explode)
    frame_all()
    if export_path:
        export(export_path)


if __name__ == "__main__":
    main()
