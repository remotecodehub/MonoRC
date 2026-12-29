"""Validate the scaled RC Assembly's wheel centers, shape and steering."""
import bpy
import math
import numpy as np

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "monogame-rc-car/scripts"))
from validate_pipeline import fail
scene = bpy.context.scene
if "RC Assembly" not in bpy.data.collections:
    fail(["input .blend: no 'RC Assembly' collection "
          "(run the split/scale stages first)"])
wheels = [o for o in bpy.data.collections["RC Assembly"].objects if o.name.startswith("Wheel_")]
if not wheels:
    fail(["input .blend: no Wheel_* objects in 'RC Assembly'"])
for wheel in wheels:
    assert not wheel.modifiers and not wheel.data.shape_keys
    assert wheel.animation_data and wheel.animation_data.action
    points = np.empty(len(wheel.data.vertices)*3, np.float32)
    wheel.data.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    radius = np.linalg.norm(points[:, 1:3], axis=1)
    assert radius.max() > .01, wheel.name
    scene.frame_set(1)
    center = wheel.matrix_world.translation.copy()
    initial_spin = wheel.rotation_euler.x
    scene.frame_set(31)
    assert wheel.rotation_euler.x > initial_spin, (wheel.name, "forward spin direction")
    samples = points[::max(1, len(points)//200)].copy()
    lengths = np.linalg.norm(samples, axis=1)
    for frame in (1, 8, 16, 31, 46, 61, 91, 121):
        scene.frame_set(frame)
        matrix = wheel.matrix_world
        assert (matrix.translation-center).length < 1e-6, (wheel.name, frame, "moving center")
        for point, length in zip(samples, lengths):
            from mathutils import Vector
            assert abs((matrix @ Vector(point)-center).length-length) < 1e-6
    if wheel.name.startswith("Wheel_Front_"):
        scene.frame_set(31)
        a = wheel.rotation_euler.z
        scene.frame_set(91)
        b = wheel.rotation_euler.z
        assert a*b < 0 and min(abs(a), abs(b)) > math.radians(20)
    print("PASS", wheel.name, "radius", round(float(radius.max()), 6), flush=True)
scene.frame_set(1)
import json
manifest_path = Path(bpy.data.filepath).parent / "assembly-manifest.json"
if not manifest_path.is_file():
    fail([f"assembly-manifest.json not found next to the Assembly: "
          f"{manifest_path} (run scale_rc_assembly first)"])
manifest = json.loads(manifest_path.read_text())
expected = manifest["wheel_radius_m"]
for wheel in wheels:
    scene.frame_set(1)
    points = np.empty(len(wheel.data.vertices)*3, np.float32)
    wheel.data.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    assert abs(np.linalg.norm(points[:, 1:3], axis=1).max() - expected) < 1e-5
    world_z = points @ np.array(wheel.matrix_world[2][:3]) + wheel.matrix_world.translation.z
    assert abs(world_z.min()) < .001, (wheel.name, "ground clearance", world_z.min())
print("PASS radius and ground contact", flush=True)
