"""Decimate a GLB and shrink its textures, in Blender.

  blender --background --factory-startup --python decimate_glb.py -- in.glb out.glb [ratio] [tex]

Why Blender and not gltf-transform: on this model `optimize --simplify` ran,
reported success in 434 ms, and left the vertex count HIGHER than it started
(1,025,773 -> 1,078,739). meshoptimizer's simplifier gives up on geometry it
cannot collapse safely - a rumpled duvet is exactly that - and the failure is
silent. Blender's decimate modifier is less clever and more reliable.

Always re-render the result afterwards. Decimation is a lossy, visual change
and the only honest check is looking at it.
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
RATIO = float(argv[2]) if len(argv) > 2 else 0.06
TEX = int(argv[3]) if len(argv) > 3 else 512

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)

before = after = 0
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    n = len(o.data.polygons)
    before += n
    # Below a few hundred faces decimation buys nothing and can wreck a
    # small part (a headboard losing its corners is very visible).
    if n < 200:
        after += n
        continue
    # ITERATIVE. One aggressive pass does not reach its target on cloth-sim
    # geometry: asking for 0.03 on this duvet returned 0.23 and asking for
    # 0.05 returned 0.23 as well - collapse gives up where it cannot find a
    # safe edge, and reports success regardless. Several gentle passes get
    # much further than one greedy one.
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    target = max(60, int(n * RATIO))
    for _ in range(6):
        cur = len(o.data.polygons)
        if cur <= target:
            break
        step = max(0.25, (target / float(cur)) ** 0.5)
        m = o.modifiers.new("dec", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = step
        bpy.ops.object.modifier_apply(modifier=m.name)
        if len(o.data.polygons) >= cur:      # no progress: stop trying
            break
    after += len(o.data.polygons)

for img in bpy.data.images:
    if img.size[0] > TEX or img.size[1] > TEX:
        w, h = img.size
        k = TEX / float(max(w, h))
        img.scale(max(4, int(w * k)), max(4, int(h * k)))

bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB",
                          # Blender's WebP writer failed on this model's
                          # images ("could not write image"); JPEG always
                          # works and gltf-transform converts to WebP after.
                          export_image_format="JPEG",
                          export_image_quality=72,
                          export_apply=True, export_yup=True)

print("FACES %d -> %d (%.1f%%)" % (before, after, 100.0 * after / max(1, before)))
print("WROTE", OUT, os.path.getsize(OUT))
