# House model tools

The isometric flat in `control.html` is authored as three JS literals -
`HOUSE` (rooms, doors, partitions), `PAL` (palette) and `FURNITURE`. These
are the single source of truth. Everything here reads them; nothing here
keeps a second copy, because a second copy is how you end up with a hallway
in one renderer and not the other.

## house_connectivity.py — run this before shipping a geometry change

    python3 -I tools/house_connectivity.py control.html

Asserts that every door opens into a real room, that no door runs off the
end of its wall, that no door is blocked by furniture, and that every room
is reachable from the front door. Exit 1 on any failure.

It exists because a bedroom shipped with no way into it. The hall was a
1 m stub and the bedroom's door opened into void - invisible in a
screenshot, obvious in ten lines of arithmetic. The furniture-blocking
check was added after the front door was "added" three times while being
cut straight through a run of kitchen cabinets.

Note the parse-count cross-check. The first version of this script used a
loose regex, matched 3 of the 8 doors, and printed a pass for the five it
never read. A false pass is worse than no check at all, so it now refuses
to run if the number of doors it parsed disagrees with the source.

## house_export_json.py — lift the literals into JSON

    python3 -I tools/house_export_json.py control.html house.json

Also fails loudly on furniture assigned to a room that does not exist, or
referencing a palette key that is not defined.

## house_blender.py — build a GLB

    blender --background --factory-startup --python tools/house_blender.py \
      -- house.json house.glb

Headless, no GUI and no MCP server. Rebuilds the same geometry in Blender,
adds a 2 mm bevel and weighted normals to every object, and exports one GLB
with per-palette PBR materials. The bevel is the entire point: every edge in
the live three.js scene is a perfect 90 degrees, which is why it reads as a
diagram rather than a room - real edges catch a highlight.

Currently 110 objects, 17 materials, ~1.4 MB.

Coordinates: the plan is (x east, z south), height up, as in three.js.
Blender is Z-up and its glTF exporter maps Blender (x, y, z) to
glTF (x, z, -y), so geometry is built at Blender (plan_x, -plan_z, height).
Reversing that sign mirrors the flat, which you only notice when the
bathroom is on the wrong side of the hall.
