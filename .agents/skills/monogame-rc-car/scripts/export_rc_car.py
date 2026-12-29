"""Export the scaled RC Assembly to MRC1, preserving rigid wheel pivots."""
import json
import math
import os
from pathlib import Path
import struct
import bpy
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_pipeline import (PipelineInputError, env_path, fail, load_json,
                               validate_pipeline_config)
try:
    config = load_json(env_path("RC_CONFIG", "the pipeline.json path"), "RC_CONFIG")
    problems = validate_pipeline_config(config)
    if "RC Assembly" not in bpy.data.collections:
        problems.append("input .blend: no 'RC Assembly' collection "
                        "(run the split/scale stages first)")
    assembly_manifest = Path(bpy.data.filepath).parent / "assembly-manifest.json"
    if not assembly_manifest.is_file():
        problems.append(f"assembly-manifest.json not found next to the "
                        f"Assembly: {assembly_manifest} (run scale_rc_assembly first)")
    if problems:
        raise PipelineInputError(problems)
    out = env_path("RC_RUNTIME", "the Runtime output directory")
except PipelineInputError as exc:
    fail(exc)
out.mkdir(parents=True, exist_ok=True)
render_parts = []
for obj in sorted(bpy.data.collections["RC Assembly"].objects, key=lambda o: o.name):
    if obj.type != "MESH":
        continue
    mesh = obj.data
    wheel = next((w for w in config["wheels"] if w["name"] == obj.name), None)
    mesh.calc_loop_triangles()
    triangles = np.empty(len(mesh.loop_triangles)*3, np.int32)
    mesh.loop_triangles.foreach_get("loops", triangles)
    vids = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", vids)
    pos = np.empty(len(mesh.vertices)*3, np.float32)
    mesh.vertices.foreach_get("co", pos)
    pos = pos.reshape(-1, 3)[:, [0, 2, 1]] * [1, 1, -1]
    if wheel:
        # Wheel faces have independent material swatches and exact circular geometry.
        normals = np.empty(len(mesh.loops)*3, np.float32)
        mesh.corner_normals.foreach_get("vector", normals)
        normals = normals.reshape(-1, 3)[:, [0, 2, 1]] * [1, 1, -1]
        poly_mat = np.empty(len(mesh.loop_triangles), np.int32)
        mesh.loop_triangles.foreach_get("material_index", poly_mat)
        swatch = np.array([int(m["monorc_swatch"]) for m in mesh.materials])
        slots = np.repeat(swatch[poly_mat], 3)
        uv = np.column_stack(((slots*64+32)/2048, np.full(len(slots), 32/2048)))
        vertices = np.column_stack((pos[vids[triangles]], normals[triangles], uv)).astype("<f4")
        indices = np.arange(len(vertices), dtype="<u4")
    else:
        # Compact the dense source body. Keep UV seams and source normals.
        nv = len(mesh.vertices)
        normal = np.empty(nv*3, np.float32)
        mesh.vertices.foreach_get("normal", normal)
        normal = normal.reshape(-1, 3)[:, [0, 2, 1]] * [1, 1, -1]
        tex = np.empty(len(mesh.loops)*2, np.float32)
        mesh.uv_layers.active.data.foreach_get("uv", tex)
        uv = np.zeros((nv, 2), np.float32)
        uv[vids] = tex.reshape(-1, 2)
        key = np.zeros(nv, np.uint64)
        for axis in range(3):
            q = np.clip(np.rint(pos[:, axis]/.0015)+8192, 0, 16383).astype(np.uint64)
            key |= q << (axis*14)
        for axis in range(2):
            q = np.clip(np.rint(uv[:, axis]*1023), 0, 1023).astype(np.uint64)
            # A structured key avoids overflowing 64 bits.
            if axis == 0:
                key_uv = q.copy()
            else:
                key_uv |= q << 10
        keys = np.empty(nv, dtype=[("position", "<u8"), ("uv", "<u4")])
        keys["position"], keys["uv"] = key, key_uv
        _, first, inverse = np.unique(keys, return_index=True, return_inverse=True)
        vertices = np.empty((len(first), 8), dtype="<f4")
        vertices[:, :3] = pos[first]
        vertices[:, 3:6] = normal[first]
        vertices[:, 6] = uv[first, 0]
        vertices[:, 7] = 64/2048 + (1-64/2048)*(1-uv[first, 1])
        faces = inverse[vids[triangles]].reshape(-1, 3)
        faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
        indices = faces.astype("<u4").ravel()
    name = obj.name
    with (out / (name + ".mesh")).open("wb") as stream:
        stream.write(struct.pack("<4sII", b"MRC1", len(vertices), len(indices)))
        stream.write(vertices.tobytes())
        stream.write(indices.tobytes())
    x, y, z = obj.location
    render_parts.append({"name": name, "mesh": name+".mesh", "pivot": [x, z, -y],
                  "spin": wheel is not None, "steer": bool(wheel and wheel["steer"])})
    print("Exported", name, len(vertices), len(indices)//3, flush=True)
source_manifest = json.loads((Path(bpy.data.filepath).parent / "assembly-manifest.json").read_text())
specification = source_manifest["rtr_specification"]
powertrain = specification["powertrain"]
motor_rpm = powertrain["motor"]["noLoadRpm"]
ratio = powertrain["gearing"]["overallRatio"]
tire_diameter = specification["dimensions"]["tireDiameterM"]
speed_mps = motor_rpm / 60 / ratio * math.pi * tire_diameter
powertrain["speedCalculation"].update({
    "theoreticalNoLoadMps": round(speed_mps, 4),
    "theoreticalNoLoadKph": round(speed_mps * 3.6, 4),
    "formula": "(motorNoLoadRpm / 60 / overallRatio) * PI * tireDiameterM",
})
manifest = {
    "schemaVersion": 2,
    "model": specification["model"]["name"],
    "modelInfo": specification["model"],
    "wheelRadius": config["wheel_radius_m"],
    "wheelbaseM": config["target_wheelbase_m"],
    "dimensions": specification["dimensions"],
    "orientation": specification["orientation"],
    "powertrain": powertrain,
    "controls": specification["controls"],
    "profiles": specification["profiles"],
    "parts": specification["parts"],
    "hardware": specification["hardware"],
    "stockSets": specification["stockSets"],
    "stockComponents": specification["stockComponents"],
    "kitTools": specification.get("kitTools", []),
    "inventoryCoverage": specification["inventoryCoverage"],
    "inventorySummary": {
        "installedPartGroups": len(specification["parts"]),
        "hardwareReferenceGroups": len(specification["hardware"]),
        "stockSetCount": len(specification["stockSets"]),
        "stockReferenceCount": sum(len(item["references"]) for item in specification["stockSets"]),
        "stockComponentRecordCount": len(specification["stockComponents"]),
        "runtimeMeshCount": len(render_parts),
        "connectedMeshIslandsInSource": source_manifest["source_geometry"]["connected_component_islands"],
        "warning": "Physical part count is catalogued from the kit manual and is independent of connected mesh island count."
    },
    "sourceCoverage": source_manifest["source_geometry"],
    "inventoryNotes": specification["sourceCoverage"],
    "renderParts": render_parts,
}
(out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
