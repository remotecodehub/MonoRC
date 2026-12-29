"""Separate configured wheel/internal components in source units, preserving UVs."""
import json
import os
from pathlib import Path
import bpy
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "monogame-rc-car/scripts"))
from validate_pipeline import (PipelineInputError, env_path, fail, load_json,
                               validate_pipeline_config)
try:
    work = env_path("RC_WORK", "the pipeline work directory")
    config = load_json(env_path("RC_CONFIG", "the pipeline.json path"), "RC_CONFIG")
    problems = validate_pipeline_config(config)
    for name in ("rc_labels.npy", "rc_classes.npy"):
        if not (work / name).is_file():
            problems.append(f"RC_WORK: {name} not found in {work} "
                            "(run rc_split/classify.py first)")
    if problems:
        raise PipelineInputError(problems)
except PipelineInputError as exc:
    fail(exc)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if len(meshes) != 1:
    raise ValueError("Provide a source scene with exactly one mesh in its local coordinates")
src = meshes[0]
m = src.data
labels = np.load(work / "rc_labels.npy")
classes = np.load(work / "rc_classes.npy")[labels]
v = np.empty(len(m.vertices) * 3, np.float32)
m.vertices.foreach_get("co", v)
v = v.reshape(-1, 3)
lv = np.empty(len(m.loops), np.int32)
m.loops.foreach_get("vertex_index", lv)
starts = np.empty(len(m.polygons), np.int32)
totals = np.empty_like(starts)
m.polygons.foreach_get("loop_start", starts)
m.polygons.foreach_get("loop_total", totals)
uv = np.empty(len(m.loops) * 2, np.float32)
m.uv_layers.active.data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2)
smooth = np.empty(len(m.polygons), bool)
m.polygons.foreach_get("use_smooth", smooth)
material_indices = np.empty(len(m.polygons), np.int32)
m.polygons.foreach_get("material_index", material_indices)
faceclass = classes[lv[starts]]
internal = config.get("internal_parts") or []
names = (["Chassis_Integrated"] + [w["name"] for w in config["wheels"]]
         + [part["name"] for part in internal])
# Class labels: 0 chassis, 1-4 wheels, 5+ internal parts in config order.
class_of = [0, 1, 2, 3, 4] + [5 + i for i in range(len(internal))]
pivots = ([np.zeros(3)] + [np.array(w["center"]) for w in config["wheels"]]
          + [np.array(part["pivot"], float) for part in internal])
coll = bpy.data.collections.new("RC Assembly")
bpy.context.scene.collection.children.link(coll)
for index, (name, pivot) in enumerate(zip(names, pivots)):
    index = class_of[index]
    fi = np.flatnonzero(faceclass == index)
    if not len(fi):
        raise ValueError(f"No source faces found for {name}")
    mask = np.repeat(faceclass == index, totals)
    used, remap = np.unique(lv[mask], return_inverse=True)
    counts = totals[fi]
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(used))
    mesh.vertices.foreach_set("co", (v[used] - pivot).astype(np.float32).ravel())
    mesh.loops.add(len(remap))
    mesh.loops.foreach_set("vertex_index", remap.astype(np.int32))
    mesh.polygons.add(len(fi))
    mesh.polygons.foreach_set("loop_start", np.cumsum(np.r_[0, counts[:-1]]).astype(np.int32))
    mesh.polygons.foreach_set("loop_total", counts)
    mesh.polygons.foreach_set("use_smooth", smooth[fi])
    mesh.polygons.foreach_set("material_index", material_indices[fi])
    for material in m.materials:
        mesh.materials.append(material)
    layer = mesh.uv_layers.new(name="UVMap")
    layer.data.foreach_set("uv", uv[mask].ravel())
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    obj.location = pivot
    print("Separated", name, len(fi), flush=True)
bpy.data.objects.remove(src, do_unlink=True)
for obj in list(bpy.data.objects):
    if obj.type == "EMPTY" and not obj.children:
        bpy.data.objects.remove(obj, do_unlink=True)
bpy.context.scene.frame_set(1)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(work / "split.blend"), compress=True)
