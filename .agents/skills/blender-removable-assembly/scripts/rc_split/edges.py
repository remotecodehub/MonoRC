"""Dump source mesh edges/vertices to RC_WORK (rc_edges.npy, rc_vertices.npy).

Input: a Blender scene with exactly one mesh in local coordinates and
RC_WORK set to the pipeline work directory. Output: the two .npy files
consumed by components.py.
"""
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "monogame-rc-car/scripts"))
from validate_pipeline import PipelineInputError, env_path, fail
try:
    work = env_path("RC_WORK", "the pipeline work directory")
    work.mkdir(parents=True, exist_ok=True)
except PipelineInputError as exc:
    fail(exc)
import bpy,numpy as np
meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
if len(meshes)!=1:
    fail([f"input scene: expected exactly one mesh object, found {len(meshes)} "
          "(split/isolate the car mesh before running the pipeline)"])
o=meshes[0];m=o.data
e=np.empty(len(m.edges)*2,np.int32);m.edges.foreach_get('vertices',e);np.save(str(work / 'rc_edges.npy'),e.reshape(-1,2))
v=np.empty(len(m.vertices)*3,np.float32);m.vertices.foreach_get('co',v);np.save(str(work / 'rc_vertices.npy'),v.reshape(-1,3))
print('done')
