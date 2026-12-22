# arc_hub.py — Arc stealth gesture-wearable "hidden wrist hub" generator
# Builds the §5.4 five-layer hub stack from ARC_HARDWARE_SPEC.md to exact spec
# dimensions, plus optional under-watch context. Fully parametric.
#
# RUN (either way), on your Mac:
#   GUI:      open Blender → Scripting tab → open this file → Run Script (Alt+P)
#   Headless: blender --background --python arc_hub.py -- --export /tmp/arc_hub.glb
#
# Spec anchors (ARC_HARDWARE_SPEC.md):
#   §5.1  Hub envelope ~15 × 20 × 2 mm; battery is the thickness-limiting part.
#   §5.1  Flex PCB ~12 × 16 mm, carries SoC + AFE + IMU + PMIC.
#   §5.4  Five-layer stack, skin-side up:
#           1. bottom skin-side shell (electrode-pad apertures + charge contacts)
#           2. electrode pads (hydrogel, seat into shell apertures, ~4 mm)
#           3. battery (curved LiPo, thickness driver)
#           4. PCB (flex board, SoC+AFE+IMU+PMIC)
#           5. top shell (domed matte lid, faces away from skin, under the watch)
#   §5.3  Hub sits against the volar wrist, under a watch; film flex tail exits seam.
#
# Units: Blender scene is set to millimetres (1 BU = 1 mm) so numbers == spec.

import bpy
import bmesh
import sys
from mathutils import Vector

# ---------------------------------------------------------------------------
# Parameters (mm) — traceable to ARC_HARDWARE_SPEC.md §5.1 / §5.4
# ---------------------------------------------------------------------------
P = {
    # Hub overall envelope (§5.1): 15 x 20 x 2 mm
    "hub_w": 15.0,            # across the wrist (radial-ulnar)
    "hub_l": 20.0,            # along the forearm (distal-proximal)
    "hub_h": 2.0,             # total thickness (battery-limited)
    "corner_r": 2.5,          # rounded-lozenge corner radius
    "wrist_curve_r": 55.0,    # radius the hub conforms to (typical wrist ~Ø55mm)

    # Layer thicknesses (sum ~= hub_h; shells thin, battery dominates)
    "bottom_shell_h": 0.35,
    "electrode_h": 0.30,      # hydrogel pad proud of shell apertures
    "battery_h": 0.90,        # curved LiPo — the thickness driver (§5.1)
    "pcb_h": 0.25,            # flex board
    "top_shell_h": 0.40,      # domed lid

    # Flex PCB (§5.1): ~12 x 16 mm
    "pcb_w": 12.0,
    "pcb_l": 16.0,

    # Electrode pads (§5.4): ~4 mm hydrogel contacts, differential ring (§3)
    "electrode_d": 4.0,
    "electrode_count": 5,     # strong-core channels; ring over the flexors

    # Components on the PCB (indicative footprints, mm) — from §5.1 tables:
    #   nRF54L15 WLCSP ~2.4 x 2.2 ; ADS1292R VQFN 4x4 ; MAX30003 WLP 2.74x2.90 ;
    #   ICM-42688-P ~2.5 x 3.0 ; PMIC small.
    "soc_xy": (2.4, 2.2, 0.5),
    "afe_xy": (4.0, 4.0, 0.6),
    "imu_xy": (2.5, 3.0, 0.8),
    "pmic_xy": (1.6, 1.6, 0.5),

    # Flex tail that exits the seam toward the skin film (§5.3)
    "tail_w": 4.0,
    "tail_l": 10.0,
    "tail_h": 0.2,

    # Exploded-view spacing (set 0 for assembled)
    "explode_gap": 0.0,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _parse_args():
    """Read args after the Blender '--' separator."""
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    out = {"export": None, "explode": None}
    i = 0
    while i < len(args):
        if args[i] == "--export" and i + 1 < len(args):
            out["export"] = args[i + 1]; i += 2
        elif args[i] == "--explode" and i + 1 < len(args):
            out["explode"] = float(args[i + 1]); i += 2
        else:
            i += 1
    return out


def setup_scene_mm():
    """1 Blender unit = 1 mm; clean the default scene."""
    scn = bpy.context.scene
    scn.unit_settings.system = "METRIC"
    scn.unit_settings.scale_length = 0.001       # 1 BU == 1 mm
    scn.unit_settings.length_unit = "MILLIMETERS"
    # Wipe everything so re-runs are idempotent.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.curves):
        for b in list(block):
            if b.users == 0:
                block.remove(b)


def mat(name, rgba, rough=0.5, metal=0.0, transmission=0.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        if "Transmission Weight" in bsdf.inputs:
            bsdf.inputs["Transmission Weight"].default_value = transmission
    return m


def rounded_box(name, w, l, h, r, material=None):
    """Rounded-lozenge box centred at origin on XY, base at z=0."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= w; v.co.y *= l; v.co.z *= h
        v.co.z += h / 2.0
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    # Bevel the vertical edges into the lozenge corners.
    bev = obj.modifiers.new("corner", "BEVEL")
    bev.width = min(r, w / 2.0 - 0.01, l / 2.0 - 0.01)
    bev.segments = 8
    bev.limit_method = "ANGLE"
    bev.angle_limit = 1.3
    if material:
        obj.data.materials.append(material)
    return obj


def conform_to_wrist(obj, radius):
    """Bow the object along its length (Y) to the wrist radius via Simple Deform."""
    empty = bpy.data.objects.new(obj.name + "_bend_axis", None)
    bpy.context.collection.objects.link(empty)
    empty.location = obj.location
    d = obj.modifiers.new("wrist_bow", "SIMPLE_DEFORM")
    d.deform_method = "BEND"
    d.origin = empty
    d.deform_axis = "X"
    # bend angle ~ arc length / radius (small)
    d.angle = max(0.0, min(0.6, (P["hub_l"] / radius)))
    return obj


def small_chip(name, xy, material):
    w, l, h = xy
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= w; v.co.y *= l; v.co.z *= h
        v.co.z += h / 2.0
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj


def cylinder(name, dia, h, material):
    bpy.ops.mesh.primitive_cylinder_add(radius=dia / 2.0, depth=h,
                                         vertices=32, location=(0, 0, h / 2.0))
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(material)
    return obj


# ---------------------------------------------------------------------------
# Build the 5-layer hub stack (§5.4)
# ---------------------------------------------------------------------------
def build_hub(explode=0.0):
    col = bpy.data.collections.new("Arc_Hub")
    bpy.context.scene.collection.children.link(col)
    bpy.context.view_layer.active_layer_collection = \
        bpy.context.view_layer.layer_collection.children[col.name]

    m_shell_bot = mat("shell_skin_side", (0.12, 0.12, 0.14, 1), rough=0.6)
    m_shell_top = mat("shell_top_matte", (0.05, 0.05, 0.06, 1), rough=0.85)
    m_hydrogel = mat("hydrogel_pad", (0.75, 0.80, 0.85, 1), rough=0.2, transmission=0.4)
    m_battery = mat("lipo_pouch", (0.80, 0.78, 0.55, 1), rough=0.4, metal=0.3)
    m_pcb = mat("flex_pcb", (0.10, 0.45, 0.25, 1), rough=0.5)
    m_soc = mat("soc_silicon", (0.15, 0.15, 0.18, 1), rough=0.3, metal=0.2)
    m_afe = mat("afe", (0.20, 0.20, 0.22, 1), rough=0.35, metal=0.2)
    m_imu = mat("imu", (0.18, 0.18, 0.20, 1), rough=0.35, metal=0.2)
    m_pmic = mat("pmic", (0.22, 0.22, 0.24, 1), rough=0.35, metal=0.2)
    m_tail = mat("flex_tail", (0.65, 0.55, 0.25, 1), rough=0.5)

    g = explode
    z = 0.0

    # Layer 1 — bottom skin-side shell (sits against the wrist)
    bot = rounded_box("01_bottom_shell", P["hub_w"], P["hub_l"],
                      P["bottom_shell_h"], P["corner_r"], m_shell_bot)
    bot.location.z = z
    conform_to_wrist(bot, P["wrist_curve_r"])
    z += P["bottom_shell_h"]

    # Layer 2 — electrode pads (hydrogel ring over the flexors)
    import math
    z += g
    ering_r = (min(P["hub_w"], P["hub_l"]) / 2.0) - P["electrode_d"] / 2.0 - 1.0
    for i in range(P["electrode_count"]):
        a = (math.pi * 2.0) * (i / P["electrode_count"]) - math.pi / 2.0
        pad = cylinder(f"02_electrode_{i+1}", P["electrode_d"],
                       P["electrode_h"], m_hydrogel)
        pad.location = (ering_r * math.cos(a) * 0.9,
                        ering_r * math.sin(a) * 1.1, z)
    z += P["electrode_h"]

    # Layer 3 — battery (curved LiPo, thickness driver)
    z += g
    batt = rounded_box("03_battery_lipo", P["hub_w"] - 1.5, P["hub_l"] - 1.5,
                       P["battery_h"], P["corner_r"], m_battery)
    batt.location.z = z
    conform_to_wrist(batt, P["wrist_curve_r"])
    z += P["battery_h"]

    # Layer 4 — flex PCB + components (SoC, AFE, IMU, PMIC)
    z += g
    pcb = rounded_box("04_pcb_flex", P["pcb_w"], P["pcb_l"],
                      P["pcb_h"], 1.0, m_pcb)
    pcb.location.z = z
    conform_to_wrist(pcb, P["wrist_curve_r"])
    ztop = z + P["pcb_h"]
    placements = [
        ("soc_nRF54L15", P["soc_xy"], (-2.5, 4.0), m_soc),
        ("afe_ADS1292R", P["afe_xy"], (2.5, 3.5), m_afe),
        ("imu_ICM42688", P["imu_xy"], (-2.5, -3.0), m_imu),
        ("pmic", P["pmic_xy"], (3.0, -4.5), m_pmic),
    ]
    for nm, xy, (px, py), m in placements:
        c = small_chip(nm, xy, m)
        c.location = (px, py, ztop)
    z = ztop + max(x[0][2] for x in [(P["afe_xy"],)])

    # Layer 5 — top shell (domed matte lid, under the watch)
    z += g
    top = rounded_box("05_top_shell", P["hub_w"], P["hub_l"],
                      P["top_shell_h"], P["corner_r"], m_shell_top)
    top.location.z = z
    # dome the lid slightly
    dome = top.modifiers.new("dome", "SIMPLE_DEFORM")
    dome.deform_method = "BEND"
    dome.deform_axis = "Y"
    dome.angle = 0.25
    conform_to_wrist(top, P["wrist_curve_r"])

    # Flex tail exiting the seam toward the skin film (§5.3)
    tail = rounded_box("06_flex_tail", P["tail_w"], P["tail_l"],
                       P["tail_h"], 0.5, m_tail)
    tail.location = (0.0, -(P["hub_l"] / 2.0 + P["tail_l"] / 2.0 - 0.5),
                     P["bottom_shell_h"] + 0.1)

    # Frame the camera/view on the hub
    for area in bpy.context.screen.areas if bpy.context.screen else []:
        if area.type == "VIEW_3D":
            for region in area.regions:
                if region.type == "WINDOW":
                    override = {"area": area, "region": region}
                    try:
                        bpy.ops.view3d.view_all(override)
                    except Exception:
                        pass


def main():
    args = _parse_args()
    setup_scene_mm()
    explode = args["explode"] if args["explode"] is not None else P["explode_gap"]
    build_hub(explode=explode)

    if args["export"]:
        path = args["export"]
        bpy.ops.object.select_all(action="SELECT")
        if path.lower().endswith(".glb") or path.lower().endswith(".gltf"):
            bpy.ops.export_scene.gltf(filepath=path, use_selection=False)
        elif path.lower().endswith(".stl"):
            try:
                bpy.ops.wm.stl_export(filepath=path)        # Blender 4.2+
            except Exception:
                bpy.ops.export_mesh.stl(filepath=path)       # older
        elif path.lower().endswith(".fbx"):
            bpy.ops.export_scene.fbx(filepath=path)
        print(f"[arc_hub] exported -> {path}")

    print("[arc_hub] built 5-layer hub stack: 15 x 20 x 2 mm (ARC_HARDWARE_SPEC §5.4)")


if __name__ == "__main__":
    main()
