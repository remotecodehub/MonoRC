"""Replace separated wheel geometry with concentric profiles and animate it.

Run in Blender on the split scene with RC_CONFIG and RC_WORK set.
"""
import json
import math
import os
from pathlib import Path
import sys
import bpy

skills = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(skills / "blender-hardsurface-modeling/scripts"))
from rc_wheel_profile import build

sys.path.insert(0, str(skills / "monogame-rc-car/scripts"))
from validate_pipeline import (PipelineInputError, env_path, fail, load_json,
                               validate_pipeline_config)
try:
    config = load_json(env_path("RC_CONFIG", "the pipeline.json path"), "RC_CONFIG")
    problems = validate_pipeline_config(config)
    work = env_path("RC_WORK", "the pipeline work directory")
    missing = [w["name"] for w in config.get("wheels", [])
               if w.get("name") not in bpy.data.objects]
    if missing:
        problems.append(f"input .blend: wheel objects not found: {missing} "
                        "(run rc_split/assemble.py first)")
    if problems:
        raise PipelineInputError(problems)
except PipelineInputError as exc:
    fail(exc)
# Spin sign follows the source forward axis: with the axle on +X, a
# positive X turn carries the tire contact patch toward +Y. A source
# facing -Y therefore needs negative X rotation for forward motion.
# (The TT02 asset was once generated with the opposite sign to its
# +Y config; validate_rc_wheels asserts frame 31 > frame 1 for +Y.)
forward_axis = config["source_forward_axis"]  # validated above: "+Y" or "-Y"
spin_sign = 1 if forward_axis == "+Y" else -1
wheels = config["wheels"]
wheelbase = max(w["center"][1] for w in wheels) - min(w["center"][1] for w in wheels)
scale = config["target_wheelbase_m"] / wheelbase
for wheel in wheels:
    obj = bpy.data.objects[wheel["name"]]
    old = obj.data
    obj.data = build(wheel["name"], 1 if wheel["center"][0] > 0 else -1,
                     config["wheel_radius_m"], config["wheel_width_m"],
                     config["rim_radius_m"], config["spokes"], scale)
    if old.users == 0:
        bpy.data.meshes.remove(old)
    obj.location = wheel["center"]
    obj.rotation_mode = "XYZ"
    for clip, direction in (("Forward", 1), ("Reverse", -1), ("StationarySteering", 0)):
        if direction == 0 and not wheel["steer"]:
            continue
        obj.animation_data_clear()
        for frame, steer in ((1, 0), (31, -.48), (61, 0), (91, .48), (121, 0)):
            bpy.context.scene.frame_set(frame)
            obj.rotation_euler = (spin_sign * direction * math.tau * 4 * (frame-1)/120,
                                  0, steer if wheel["steer"] else 0)
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
        action = obj.animation_data.action
        action.name = wheel["name"] + "_" + clip
        action.use_fake_user = True
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        if curve.array_index == 0:
                            for key in curve.keyframe_points:
                                key.interpolation = "LINEAR"
        if clip == "Forward":
            forward, slot = action, obj.animation_data.action_slot
    obj.animation_data.action = forward
    obj.animation_data.action_slot = slot
bpy.context.scene.frame_start = 1
bpy.context.scene.frame_end = 121
bpy.context.scene.frame_set(1)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(work / "animated.blend"), compress=True)
