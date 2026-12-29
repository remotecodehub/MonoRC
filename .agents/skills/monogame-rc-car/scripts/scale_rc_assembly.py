"""Apply measured 1:10 scale and ground origin after wheel animation."""
import json
import os
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_pipeline import (PipelineInputError, env_path, fail, load_json,
                               validate_pipeline_config)
try:
    config = load_json(env_path("RC_CONFIG", "the pipeline.json path"), "RC_CONFIG")
    problems = validate_pipeline_config(config)
    if problems:
        raise PipelineInputError(problems)
    specification = load_json(env_path("RC_SPEC", "the rtr-manifest.json path"), "RC_SPEC")
    output = env_path("RC_OUTPUT", "the Source output directory")
    labels_path = env_path("RC_WORK", "the pipeline work directory") / "rc_labels.npy"
    if not labels_path.is_file():
        raise PipelineInputError(
            [f"RC_WORK: rc_labels.npy not found in {labels_path.parent} "
             "(run the rc_split components stage first)"])
except PipelineInputError as exc:
    fail(exc)
output.mkdir(parents=True, exist_ok=True)
wheels = config["wheels"]
wheelbase = max(w["center"][1] for w in wheels) - min(w["center"][1] for w in wheels)
scale = config["target_wheelbase_m"] / wheelbase
origin = Vector(config["source_origin"])
collection = bpy.data.collections["RC Assembly"]
for obj in collection.objects:
    if obj.type != "MESH":
        continue
    co = np.empty(len(obj.data.vertices)*3, np.float32)
    obj.data.vertices.foreach_get("co", co)
    co *= scale
    obj.data.vertices.foreach_set("co", co)
    obj.data.update()
    obj.location = (obj.location - origin) * scale
bpy.context.scene.frame_set(1)
from mathutils import Vector
rotation = (-Vector((.60, -.80, .55))).to_track_quat("-Z", "Y")
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            space.clip_start = .001
            space.region_3d.view_location = (0, 0, .035)
            space.region_3d.view_distance = .65
            space.region_3d.view_rotation = rotation
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(output / (config.get("asset_name", "RC") + "_Assembly.blend")), compress=True)
for obj in collection.objects:
    clips = {a for a in bpy.data.actions if a.name in
             {obj.name+"_Forward", obj.name+"_Reverse", obj.name+"_StationarySteering"}}
    bpy.data.libraries.write(str(output / (obj.name + ".blend")), {obj, *clips}, fake_user=True, compress=True)
labels = np.load(labels_path, mmap_mode="r")
manifest = {"model": config["model"], "wheelbase_m": config["target_wheelbase_m"],
            "source_wheelbase": wheelbase, "scale": scale, "wheel_radius_m": config["wheel_radius_m"],
            "wheel_width_m": config["wheel_width_m"],
            "forward": (config["source_forward_axis"] + " in Blender, +Z in game; root yaw offset "
                        + str(config["root_yaw_offset_degrees"]) + " degrees"),
            "root_yaw_offset_degrees": config["root_yaw_offset_degrees"],
            "source_geometry": {"mesh_count": 1, "connected_component_islands": int(labels.max()) + 1,
                                "island_count_is_not_physical_part_count": True},
            "rtr_specification": specification,
            "parts": [o.name for o in collection.objects],
            "animation": {"frames": [1, 121], "clips": ["Forward", "Reverse", "StationarySteering"]},
            "limitations": ["Wheel profiles are reconstructed from measured dimensions; spoke styling is procedural.",
                            "Chassis and suspension remain integrated."]}
(output / "assembly-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print("Scaled assembly", scale, flush=True)
