"""
arc_strip.py — parametric Blender model of the Arc translucent thin-strip
volar-wrist sEMG wearable (ARC_HARDWARE_SPEC.md §5.1 / §5.4, 2026-12-22 geometry).
"""

import sys
import bpy
import bmesh
from mathutils import Vector

P = {
    "strip_len":      28.0,
    "strip_wid":       6.0,
    "strip_thk":       1.0,
    "corner_r":        2.5,
    "wrist_radius":   55.0,
    "face_thk":        0.22,
    "pcb_len":        26.0,
    "pcb_wid":         5.0,
    "pcb_thk":         0.18,
    "cell_len":       14.0,
    "cell_wid":        4.0,
    "cell_thk":        0.9,
    "bulge_h":         1.0,
    "bulge_len":      10.0,
    "bulge_wid":       4.5,
    "pad_d":           3.2,
    "pad_thk":         0.25,
    "n_pads":          4,
    "pad_margin":      5.0,
    "pad_min_gap":    10.0,
    "chips": {
        "nRF54L15": (2.4, 2.2),
        "ADS1292R": (4.0, 4.0),
        "ICM42688": (3.0, 2.5),
        "PMIC":     (1.6, 1.6),
    },
    "chip_thk":        0.5,
    "explode_gap":     0.0,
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


def mat(name, rgba, rough=0.5, metallic=0.0, transmission=0.0,
        ior=None, coat=0.0, coat_rough=0.05, spec=None, emission=None):
    """A Principled material, set by NAME rather than by socket index.

    Socket indices moved between Blender 3.x and 4.x and the names changed
    again for 4.0 ("Transmission" -> "Transmission Weight", "Clearcoat" ->
    "Coat"), so every optional input is looked up through a list of aliases
    and skipped if this build has none of them. A material that silently
    ignores a setting is worse than one that refuses it, so unknown inputs
    are reported once rather than swallowed.

    IOR matters more than it looks: at the default 1.45 everything reads as
    the same glassy plastic. Silicone is ~1.43, a hydrogel pad is mostly
    water at ~1.35, and that difference is most of why the first render's
    parts were indistinguishable from each other.
    """
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")

    def put(aliases, value):
        for k in aliases:
            if k in bsdf.inputs:
                bsdf.inputs[k].default_value = value
                return True
        print(f"[mat] {name}: no input among {aliases} - skipped")
        return False

    put(["Base Color"], rgba)
    put(["Roughness"], rough)
    put(["Metallic"], metallic)
    if transmission:
        put(["Transmission Weight", "Transmission"], transmission)
    if ior is not None:
        put(["IOR"], ior)
    if coat:
        put(["Coat Weight", "Clearcoat"], coat)
        put(["Coat Roughness", "Clearcoat Roughness"], coat_rough)
    if spec is not None:
        put(["Specular IOR Level", "Specular"], spec)
    if emission is not None:
        put(["Emission Color"], emission[0])
        put(["Emission Strength"], emission[1])

    if transmission > 0:
        # EEVEE will not refract without these, and the part renders as
        # opaque putty - which is what the shell did through every earlier
        # attempt.
        for attr in ("use_screen_refraction", "use_raytrace_refraction"):
            if hasattr(m, attr):
                setattr(m, attr, True)
        # AND NOT blend_method='BLEND'. That was in the original and it is
        # the actual reason transmission did nothing: under EEVEE Next it
        # sets surface_render_method to BLENDED, and raytraced refraction is
        # only evaluated in DITHERED. So the flag above was being set on a
        # material that had just been switched into the one mode that
        # ignores it. Verified by introspecting the live material, which
        # reported Transmission Weight 0.93 next to surface_render_method
        # BLENDED - every value correct, and none of them used.
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = 'DITHERED'
        elif hasattr(m, "blend_method"):
            m.blend_method = 'HASHED'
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
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=32, ring_count=16)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = (lx, ly, lz * 2.0)
    bpy.ops.object.transform_apply(scale=True)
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
    """Wrap the part around a wrist of the given radius, exactly.

    WAS a SIMPLE_DEFORM 'BEND' modifier, and that is what produced the pinched
    bowtie at the strip's midpoint. Simple Deform bends about the OBJECT'S OWN
    ORIGIN using its own axis convention, so thirteen parts sitting at
    thirteen different offsets each got a different bend centre; the ones away
    from the origin sheared instead of curving, and where two of them met the
    strip appeared to fold.

    This maps every vertex onto a cylinder directly, in WORLD space, so all
    parts share one axis and the result cannot twist:

        theta = y / radius                  arc length -> angle
        r     = radius + z                  height above the inner face
        y'    = r * sin(theta)
        z'    = r * cos(theta) - radius

    At y=0, z=0 this is the identity, so the strip still touches the wrist at
    its centre, and r carries z through unchanged - thickness is preserved
    radially instead of being squashed. Applied to mesh data rather than as a
    modifier because the GLB exporter would otherwise have to evaluate it, and
    a modifier that silently fails to export is how the web viewer and the
    render end up disagreeing.
    """
    import math as _m
    me = ob.data
    if not hasattr(me, "vertices"):
        return ob
    mw = ob.matrix_world.copy()
    inv = mw.inverted()
    for v in me.vertices:
        w = mw @ v.co
        theta = w.y / radius
        r = radius + w.z
        w.y = r * _m.sin(theta)
        w.z = r * _m.cos(theta) - radius
        v.co = inv @ w
    me.update()
    return ob


def build_strip(explode):
    g = explode
    # MATERIALS. Two of the originals were physically impossible and that is
    # most of why the render read as grey putty: a polyimide flex PCB at
    # metallic 0.3 and a battery pouch at 0.6 are HALF-METALS, which do not
    # exist. Metalness is a switch, not a dial - a surface is a conductor or
    # it is not, and anything between makes the shader split the difference
    # and produce a material that looks like neither.
    m_shell = mat(
        "shell_translucent", (0.42, 0.46, 0.50, 1.0),
        rough=0.16, transmission=0.93, ior=1.43,   # cast silicone/PU
        coat=0.45, coat_rough=0.06,                # the moulded outer skin
    )
    m_pcb = mat(
        "flex_pcb", (0.52, 0.28, 0.05, 1.0),       # polyimide amber, NOT metal
        rough=0.34, metallic=0.0, ior=1.55,
        coat=0.30, coat_rough=0.14,                # solder-mask sheen
    )
    m_cell = mat(
        "lipo", (0.80, 0.81, 0.84, 1.0),           # aluminium laminate pouch
        rough=0.30, metallic=1.0,                  # a real conductor
    )
    m_pad = mat(
        "hydrogel", (0.74, 0.80, 0.82, 1.0),
        rough=0.22, transmission=0.78, ior=1.35,   # mostly water
        coat=0.20, coat_rough=0.10,
    )
    m_chip = mat(
        "chip", (0.035, 0.035, 0.042, 1.0),        # moulded epoxy, near-black
        rough=0.36, metallic=0.0, coat=0.22, coat_rough=0.18,
    )

    parts = []
    base = P["strip_thk"]
    f = P["face_thk"]
    bottom = rounded_box("shell_skin_side", P["strip_wid"], P["strip_len"], f, P["corner_r"], m_shell)
    bottom.location.z = f / 2
    parts.append(bottom)

    span = P["strip_len"] - 2 * P["pad_margin"]
    n = max(2, P["n_pads"])
    for i in range(n):
        y = -span / 2 + (span * i / (n - 1)) if n > 1 else 0.0
        pad = cylinder(f"electrode_pad_{i+1}", P["pad_d"], P["pad_thk"], m_pad)
        pad.location = (0.0, y, f + P["pad_thk"] / 2 + g * 0.4)
        parts.append(pad)

    pcb_z = f + P["pad_thk"] + P["pcb_thk"] / 2 + g * 1.0
    pcb = rounded_box("flex_pcb", P["pcb_wid"], P["pcb_len"], P["pcb_thk"], 1.2, m_pcb)
    pcb.location.z = pcb_z
    parts.append(pcb)

    chip_y = P["pcb_len"] / 2 - 4.0
    offs = {"nRF54L15": (0, 0), "ADS1292R": (0, -5.0), "ICM42688": (1.4, -9.0), "PMIC": (-1.6, -9.0)}
    for cname, (clx, cly) in P["chips"].items():
        ox, oy = offs.get(cname, (0, 0))
        chip = small_chip(f"chip_{cname}", clx, cly, P["chip_thk"], m_chip)
        chip.location = (ox, chip_y + oy, pcb_z + P["pcb_thk"] / 2 + P["chip_thk"] / 2 + g * 1.2)
        parts.append(chip)

    cell_z = pcb_z + P["pcb_thk"] / 2 + P["cell_thk"] / 2 + g * 1.6
    cell = rounded_box("lipo_pouch", P["cell_wid"], P["cell_len"], P["cell_thk"], 1.0, m_cell)
    cell.location = (0.0, -2.0, cell_z)
    parts.append(cell)

    top_z = base - f / 2 + g * 2.2
    top = rounded_box("shell_top", P["strip_wid"], P["strip_len"], f, P["corner_r"], m_shell)
    top.location.z = top_z
    parts.append(top)

    bulge = oval_dome("micro_bulge", P["bulge_wid"], P["bulge_len"], P["bulge_h"], m_shell)
    bulge.location = (0.0, -2.0, top_z + f / 2 + g * 2.2)
    parts.append(bulge)

    bpy.ops.object.empty_add(type='PLAIN_AXES', location=(0, 0, 0))
    root = bpy.context.active_object
    root.name = "arc_strip"
    for pt in parts:
        pt.parent = root
    if explode == 0.0:
        for pt in parts:
            conform_to_wrist(pt, P["wrist_radius"])
    return root


def export(path):
    bpy.ops.object.select_all(action='SELECT')
    low = path.lower()
    if low.endswith(".glb") or low.endswith(".gltf"):
        bpy.ops.export_scene.gltf(filepath=path, use_selection=True)
    elif low.endswith(".stl"):
        if hasattr(bpy.ops.wm, "stl_export"):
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
    if export_path:
        export(export_path)


if __name__ == "__main__":
    main()
