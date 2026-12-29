"""Add model-agnostic collision data to an exported RC car.

Derives a ground-plane capsule (segment + radius, with height) from the
car itself -- no per-model constants:

* Preferred: measure the exported MRC1 render meshes listed in
  ``Runtime/manifest.json`` (vertex bounds + renderPart pivots, game
  local space where the front of the car is -Z and up is +Y). The
  capsule radius is the measured half width, the segment half length
  is half length minus radius, and the centre offset is the measured
  bounds centre, so bumpers and shock towers are covered.
* Fallback (meshes unavailable): derive from ``pipeline.json`` --
  track width from the source wheel centres scaled by the wheelbase,
  length = wheelbase + 2.6 * wheel_radius_m.

The result is written as an optional ``collision`` block into both
``Runtime/manifest.json`` (schema v2 stays v2; older readers ignore
the key) and ``Source/pipeline.json``, so the runtime and any rebuild
agree. The MonoRC reader uses it for car-car capsule collision and
for swept capsule-vs-track-obstacle collision.

Run it in Blender on the Assembly .blend to also (re)create a
``Collision_Body`` wireframe proxy in a ``RC Collision`` collection
(never in ``RC Assembly``, so export/renderParts ignore it):

    blender -b <Assembly.blend> --python-exit-code 1 \
        -P add_collisions.py -- --config <pipeline.json> \
        --manifest <Runtime/manifest.json>

Or with plain Python (JSON only, no proxy):

    python3 add_collisions.py --config <pipeline.json> \
        --manifest <Runtime/manifest.json> [--dry-run] [--report <path>]

Inputs are validated first (see validate_pipeline.py); invalid input
exits 2 with one clear ``error:`` line per problem, no traceback.
"""
import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_pipeline import (PipelineInputError, fail, load_json,
                               require_file, validate_collision_block,
                               validate_pipeline_config)

# Capsule radius is the measured half width shrunk by this factor: the
# tire outer faces are the widest points, and a hair of shrink keeps
# side-by-side cars in adjacent lanes from grinding constantly.
RADIUS_SHRINK = 0.97


def mesh_bounds(manifest_path, manifest):
    """Measured game-local bounds from the MRC1 render meshes, or None."""
    parts = manifest.get("renderParts")
    if not isinstance(parts, list) or not parts:
        return None
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    found = False
    for part in parts:
        mesh_path = manifest_path.parent / str(part.get("mesh", ""))
        pivot = part.get("pivot")
        if not mesh_path.is_file() or not isinstance(pivot, list) \
                or len(pivot) != 3:
            return None
        with mesh_path.open("rb") as stream:
            header = stream.read(12)
            if len(header) != 12:
                return None
            magic, vertices, _indices = struct.unpack("<4sII", header)
            if magic != b"MRC1" or vertices <= 0:
                return None
            data = stream.read(vertices * 32)  # 8 float32 per vertex
        if len(data) != vertices * 32:
            return None
        values = struct.unpack(f"<{vertices * 8}f", data)
        for axis in range(3):
            column = values[axis::8]
            lo[axis] = min(lo[axis], min(column) + pivot[axis])
            hi[axis] = max(hi[axis], max(column) + pivot[axis])
        found = True
    return (lo, hi) if found else None


def derive_collision(config, manifest_path, manifest):
    """Return (collision block, source description)."""
    bounds = mesh_bounds(manifest_path, manifest)
    if bounds is not None:
        lo, hi = bounds
        source = "measured MRC1 render-mesh bounds"
    else:
        wheels = config["wheels"]
        source_wheelbase = max(w["center"][1] for w in wheels) \
            - min(w["center"][1] for w in wheels)
        scale = config["target_wheelbase_m"] / source_wheelbase
        track = (max(w["center"][0] for w in wheels)
                 - min(w["center"][0] for w in wheels)) * scale
        half_width = track / 2 + config["wheel_width_m"] / 2
        half_length = (config["target_wheelbase_m"]
                       + 2.6 * config["wheel_radius_m"]) / 2
        height = 2.6 * config["wheel_radius_m"]
        lo = [-half_width, 0.0, -half_length]
        hi = [half_width, height, half_length]
        source = "derived from pipeline.json (render meshes unavailable)"
    half_extents = [(hi[i] - lo[i]) / 2 for i in range(3)]
    center = [(hi[i] + lo[i]) / 2 for i in range(3)]
    radius = half_extents[0] * RADIUS_SHRINK
    segment_half = max(0.0, half_extents[2] - radius)
    collision = {
        "type": "capsule",
        "space": "game-local (front -Z, up +Y, origin at ground centre "
                 "between the axles)",
        "centerOffsetM": [round(v, 6) for v in center],
        "halfExtentsM": [round(v, 6) for v in half_extents],
        "radiusM": round(radius, 6),
        "segmentHalfLengthM": round(segment_half, 6),
        "heightM": round(hi[1] - lo[1], 6),
        "restitution": 0.25,
        "source": source,
    }
    problems = validate_collision_block(collision)
    if problems:
        raise PipelineInputError(problems)
    return collision


def write_proxy(collision):
    """Create/refresh the Collision_Body wireframe in Blender, if present."""
    try:
        import bpy
    except ImportError:
        return False
    if not bpy.data.filepath:
        return False
    name = "Collision_Body"
    existing = bpy.data.objects.get(name)
    if existing is not None:
        bpy.data.objects.remove(existing, do_unlink=True)
    collection = bpy.data.collections.get("RC Collision")
    if collection is None:
        collection = bpy.data.collections.new("RC Collision")
        bpy.context.scene.collection.children.link(collection)
    # Blender space: X right, Y forward (source), Z up. Game-local
    # centre [x, up, -forward] maps to Blender [x, -z, up]; half
    # extents map the same way. A capsule proxy is drawn as its
    # bounding box plus the two end circles' centres are implied by
    # segmentHalfLengthM in the JSON.
    cx, cy, cz = collision["centerOffsetM"]
    hx, hy, hz = collision["halfExtentsM"]
    bpy.ops.mesh.primitive_cube_add(
        location=(cx, -cz, cy))
    proxy = bpy.context.object
    proxy.name = name
    proxy.dimensions = (2 * hx, 2 * hz, 2 * hy)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    proxy.display_type = "WIRE"
    proxy.hide_render = True
    proxy["monorc_collision"] = json.dumps(collision)
    for owner in list(proxy.users_collection):
        owner.objects.unlink(proxy)
    collection.objects.link(proxy)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
    print(f"Collision proxy {name} written to {bpy.data.filepath} "
          f"(collection 'RC Collision', excluded from renderParts)")
    return True


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv \
            else sys.argv[1:]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True, type=Path,
                        help="Source/pipeline.json")
    parser.add_argument("--manifest", required=True, type=Path,
                        help="Runtime/manifest.json (schema v2)")
    parser.add_argument("--config-out", type=Path,
                        help="where to write the updated pipeline.json "
                             "(default: overwrite --config)")
    parser.add_argument("--report", type=Path,
                        help="optional JSON report path")
    parser.add_argument("--dry-run", action="store_true",
                        help="derive and report only; write nothing")
    args = parser.parse_args(argv)
    try:
        require_file(args.config, "--config", {".json"})
        require_file(args.manifest, "--manifest", {".json"})
        config = load_json(args.config, "--config")
        problems = validate_pipeline_config(config)
        manifest = load_json(args.manifest, "--manifest")
        if not isinstance(manifest, dict) \
                or manifest.get("schemaVersion") != 2:
            problems.append("--manifest: expected a schema v2 manifest "
                            f"(schemaVersion=2), got "
                            f"{manifest.get('schemaVersion') if isinstance(manifest, dict) else type(manifest).__name__!r}")
        if problems:
            raise PipelineInputError(problems)
        collision = derive_collision(config, args.manifest, manifest)
    except PipelineInputError as exc:
        fail(exc)
    print("Collision capsule:", json.dumps(collision))
    if args.dry_run:
        print("Dry run: nothing written")
    else:
        manifest["collision"] = collision
        args.manifest.write_text(json.dumps(manifest, indent=2) + "\n",
                                 encoding="utf-8")
        config["collision"] = collision
        config_out = args.config_out or args.config
        config_out.parent.mkdir(parents=True, exist_ok=True)
        config_out.write_text(json.dumps(config, indent=2) + "\n",
                              encoding="utf-8")
        print(f"Wrote collision block to {args.manifest} and {config_out}")
        write_proxy(collision)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(
            {"collision": collision, "dry_run": args.dry_run}, indent=2) + "\n",
            encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
