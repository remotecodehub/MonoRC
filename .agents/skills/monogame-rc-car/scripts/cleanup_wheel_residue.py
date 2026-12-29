"""Remove original tire/rim residue left in Chassis_Integrated.

Model-agnostic stage: every parameter is derived from the car's
pipeline.json (wheel_radius_m / wheel_width_m) and from measuring the
chassis mesh itself, so a future car needs no code edit and normally no
manual tuning.

Why residue exists: the rc_split classify stage only assigns whole
connected components to a wheel when the component lies fully outside
``source_inner_x`` and inside the radial envelope. Tire fragments fused
to suspension/knuckle slabs cross that inner plane, stay in
Chassis_Integrated, and become visible as a ghost tire in the original
position when the reconstructed wheel steers or spins away. Generated
source tires can also be larger than the stock reconstructed wheel, so
the residue shell may sit well outside wheel_radius_m.

How the cleanup radius is derived (per car, automatically):
  * For each Wheel_* object, face centres of Chassis_Integrated in the
    axial slab at/outside the reconstructed tire inner face are binned
    radially (bin width ~wheel_radius_m/32) from wheel_radius_m up to a
    ceiling of 1.35 * wheel_radius_m.
  * A bin belongs to the residue shell when its faces span at least 3 of
    8 angular sectors around the axle (a tire shell wraps around the
    axle; bumpers, shock towers and bodywork occupy 1-2 sectors) and it
    holds a minimum face count. Scanning stops at the first
    non-shell bin.
  * The adopted radius is the largest shell outer edge over all wheels
    plus most of a bin of margin, clamped to
    [wheel_radius_m + max(2 mm, 6% of radius), ceiling]. Using one
    radius for every wheel also cleans wheels whose own shell fragments
    span fewer sectors.
  * Optional pipeline.json override ``wheel_residue_radius_m`` acts as
    a ceiling cap on the automatic radius (for a known bumper/bodywork
    clearance), never as a required setting.

Deletion: Chassis_Integrated faces whose centre lies axially at or
outside the tire inner face (minus a small proportional margin) and
radially within the adopted radius. Suspension arms, knuckles and tie
rods live inboard of the tire inner face and are preserved; the axle
stub is cut at the inner face, where the reconstructed hub covers it.

Environment:
  RC_CONFIG  pipeline.json (wheel_radius_m / wheel_width_m)
  RC_OUTPUT  Source directory; Chassis_Integrated.blend is rewritten there
  RC_PARTS   optional Parts directory; Chassis_Integrated.blend mirrored
  RC_CLEANUP_REPORT  optional path for a JSON removal report
  RC_CLEANUP_DRY_RUN  "1" measures and reports only; nothing is saved
"""
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_pipeline import PipelineInputError, fail, load_config_from_env
try:
    config = load_config_from_env("RC_CONFIG")
except PipelineInputError as exc:
    fail(exc)
wheel_radius = float(config["wheel_radius_m"])
wheel_width = float(config["wheel_width_m"])
half_width = wheel_width / 2.0
dry_run = os.environ.get("RC_CLEANUP_DRY_RUN") == "1"

# Derived limits, all proportional to the stock wheel size.
floor_radius = wheel_radius + max(0.002, 0.06 * wheel_radius)
ceiling_radius = 1.35 * wheel_radius
override = config.get("wheel_residue_radius_m")
if override is not None:
    ceiling_radius = min(ceiling_radius, float(override))
bin_width = max(0.0005, wheel_radius / 32.0)
axial_margin = min(0.0006, 0.023 * wheel_width)
min_shell_faces = 40

chassis = bpy.data.objects["Chassis_Integrated"]
mesh = chassis.data
wheels = [o for o in bpy.data.objects
          if o.type == "MESH" and o.name.startswith("Wheel_")]
if not wheels:
    raise ValueError("No Wheel_* objects in assembly")

centers = np.empty(len(mesh.polygons) * 3, np.float32)
mesh.polygons.foreach_get("center", centers)
centers = centers.reshape(-1, 3) + np.array(chassis.location, np.float32)


def shell_outer_edge(slab, radial, sector):
    """Outer radius of the residue shell beyond the stock tire, or None."""
    edge = None
    lo = wheel_radius
    while lo < ceiling_radius:
        hi = lo + bin_width
        in_bin = slab & (radial >= lo) & (radial < hi)
        count = int(in_bin.sum())
        sectors = len(np.unique(sector[in_bin])) if count else 0
        if count >= min_shell_faces and sectors >= 3:
            edge = hi
            lo = hi
        else:
            break
    return edge


wheel_data = []
detected = {}
for wheel in sorted(wheels, key=lambda o: o.name):
    cx, cy, cz = (float(v) for v in wheel.location)
    side = 1.0 if cx > 0 else -1.0
    inner_face = abs(cx) - half_width - axial_margin
    radial = np.hypot(centers[:, 1] - cy, centers[:, 2] - cz)
    slab = centers[:, 0] * side >= inner_face
    angle = np.arctan2(centers[:, 2] - cz, centers[:, 1] - cy)
    sector = ((angle + np.pi) / (np.pi / 4)).astype(int) % 8
    edge = shell_outer_edge(slab, radial, sector)
    detected[wheel.name] = edge
    wheel_data.append((wheel, side, inner_face, radial, slab))

shell_edges = [e for e in detected.values() if e is not None]
if shell_edges:
    radius = max(shell_edges) + 0.85 * bin_width
else:
    radius = floor_radius
radius = min(max(radius, floor_radius), ceiling_radius)
print("Wheel residue radius: adopted", round(radius, 5),
      "floor", round(floor_radius, 5), "ceiling", round(ceiling_radius, 5),
      "detected shell edges",
      {k: (round(v, 5) if v else None) for k, v in detected.items()},
      "dry_run", dry_run)

remove = np.zeros(len(mesh.polygons), bool)
report = {}
for wheel, side, inner_face, radial, slab in wheel_data:
    mask = slab & (radial <= radius)
    report[wheel.name] = int((mask & ~remove).sum())
    remove |= mask
print("Wheel residue faces per wheel:", report, "total", int(remove.sum()))

if remove.any() and not dry_run:
    keep = ~remove
    totals = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_total", totals)
    loop_vertex = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", loop_vertex)
    loop_mask = np.repeat(keep, totals)
    used, remap = np.unique(loop_vertex[loop_mask], return_inverse=True)

    verts = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", verts)
    verts = verts.reshape(-1, 3)
    uv = np.empty(len(mesh.loops) * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    smooth = np.empty(len(mesh.polygons), bool)
    mesh.polygons.foreach_get("use_smooth", smooth)
    material_index = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("material_index", material_index)
    materials = list(mesh.materials)

    new_mesh = bpy.data.meshes.new(chassis.name)
    new_mesh.vertices.add(len(used))
    new_mesh.vertices.foreach_set("co", verts[used].ravel())
    new_mesh.loops.add(len(remap))
    new_mesh.loops.foreach_set("vertex_index", remap.astype(np.int32))
    kept_totals = totals[keep]
    new_mesh.polygons.add(int(keep.sum()))
    new_mesh.polygons.foreach_set(
        "loop_start", np.cumsum(np.r_[0, kept_totals[:-1]]).astype(np.int32))
    new_mesh.polygons.foreach_set("loop_total", kept_totals)
    new_mesh.polygons.foreach_set("use_smooth", smooth[keep])
    new_mesh.polygons.foreach_set("material_index", material_index[keep])
    for material in materials:
        new_mesh.materials.append(material)
    layer = new_mesh.uv_layers.new(name="UVMap")
    layer.data.foreach_set("uv", uv[loop_mask].ravel())
    new_mesh.update()

    old_mesh = chassis.data
    chassis.data = new_mesh
    if old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)
    print("Chassis_Integrated polygons now:", len(new_mesh.polygons))

if not dry_run:
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
    for env_name in ("RC_OUTPUT", "RC_PARTS"):
        directory = os.environ.get(env_name)
        if directory and Path(directory).is_dir():
            bpy.data.libraries.write(
                str(Path(directory) / "Chassis_Integrated.blend"),
                {chassis}, fake_user=True, compress=True)
            print("Wrote", Path(directory) / "Chassis_Integrated.blend")

report_path = os.environ.get("RC_CLEANUP_REPORT")
if report_path:
    Path(report_path).write_text(json.dumps({
        "removed_faces_per_wheel": report,
        "removed_faces_total": int(remove.sum()),
        "chassis_polygons_after": len(chassis.data.polygons),
        "radius_m": radius,
        "radius_floor_m": floor_radius,
        "radius_ceiling_m": ceiling_radius,
        "detected_shell_edge_m": detected,
        "dry_run": dry_run,
    }, indent=2) + "\n")
