"""Render an unsaved RC wheel and assembly review from a saved Blender file.

Set RC_REVIEW_DIR to a new directory. Run in a separate Blender process.
"""
import os
from pathlib import Path
import bpy
from mathutils import Vector

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "monogame-rc-car/scripts"))
from validate_pipeline import PipelineInputError, env_path, fail
try:
    out = env_path("RC_REVIEW_DIR", "a new directory for review renders")
    if "RC Assembly" not in bpy.data.collections:
        raise PipelineInputError(
            ["input .blend: no 'RC Assembly' collection (open a scaled Assembly)"])
except PipelineInputError as exc:
    fail(exc)
out.mkdir(parents=True, exist_ok=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "MATERIAL"
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = "BOTH"
scene.render.resolution_x = 800
scene.render.resolution_y = 600
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
bpy.ops.object.camera_add()
camera = bpy.context.object
scene.camera = camera
camera.data.type = "ORTHO"
wheel = bpy.data.objects["Wheel_Front_Left"]
meshes = [o for o in bpy.data.collections["RC Assembly"].objects if o.type == "MESH"]

def aim(target, offset, size):
    camera.location = target + Vector(offset)
    camera.rotation_euler = (target-camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.ortho_scale = size

def render(name):
    scene.render.filepath = str(out / (name + ".png"))
    bpy.ops.render.render(write_still=True)

for obj in meshes:
    obj.hide_render = obj != wheel
for frame in (1, 8, 31):
    scene.frame_set(frame)
    aim(wheel.matrix_world.translation, (.22, -.035, .045), .105)
    render("wheel-" + str(frame))
for obj in meshes:
    obj.hide_render = False
scene.frame_set(31)
aim(Vector((0, 0, .035)), (.48, -.62, .42), .52)
render("assembly")
