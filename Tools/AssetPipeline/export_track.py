"""Run in Blender: blender -b DriftTrack3.blend -P export_track.py -- /path/to/Runtime"""
import bpy, sys, os, struct
import numpy as np
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)
names = {"Asphalt":"asphalt", "Ground":"ground", "Decals":"decals",
         "Metal":"metal", "Leafs_Mat":"foliage"}
groups = {v: [] for v in names.values()}
for obj in bpy.context.scene.objects:
    if obj.type != "MESH":
        continue
    mesh = obj.data
    mesh.calc_loop_triangles()
    if not mesh.loop_triangles:
        continue
    nv, nl, nt = len(mesh.vertices), len(mesh.loops), len(mesh.loop_triangles)
    pos = np.empty(nv*3, np.float32)
    mesh.vertices.foreach_get("co", pos)
    pos = pos.reshape(-1,3)
    mat = np.array(obj.matrix_world, dtype=np.float64)
    pos = (pos @ mat[:3,:3].T + mat[:3,3]) * 0.1
    # Blender Z up -> MonoGame Y up.
    pos = pos[:,[0,2,1]] * [1,1,-1]
    tris = np.empty(nt*3, np.int32)
    mesh.loop_triangles.foreach_get("loops", tris)
    tris = tris.reshape(-1,3)
    vids = np.empty(nl, np.int32)
    mesh.loops.foreach_get("vertex_index", vids)
    normals = np.empty(nl*3, np.float32)
    mesh.corner_normals.foreach_get("vector", normals)
    normals = normals.reshape(-1,3) @ np.linalg.inv(mat[:3,:3])
    normals = normals[:,[0,2,1]] * [1,1,-1]
    normals /= np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1e-10)
    uv = np.zeros((nl,2),np.float32)
    if mesh.uv_layers.active:
        mesh.uv_layers.active.data.foreach_get("uv", uv.ravel())
    # GPU textures use top-left origin.
    uv[:,1] = 1 - uv[:,1]
    mids = np.empty(nt,np.int32)
    mesh.loop_triangles.foreach_get("material_index",mids)
    for mi, material in enumerate(mesh.materials):
        if not material or material.name not in names:
            continue
        ti = tris[mids == mi].ravel()
        if not len(ti):
            continue
        data = np.concatenate((pos[vids[ti]],normals[ti],uv[ti]),axis=1).astype("<f4")
        groups[names[material.name]].append(data)
for name, chunks in groups.items():
    data = np.concatenate(chunks)
    with open(os.path.join(out,name+".mesh"),"wb") as f:
        f.write(struct.pack("<4sII",b"MRC1",len(data),len(data)))
        f.write(data.tobytes())
        f.write(np.arange(len(data),dtype="<u4").tobytes())
    print(name,len(data))

# Preserve the road topology for route generation.
import json
road = bpy.data.objects["Road"]
track_source = os.path.join(os.path.dirname(out), "Source")
json.dump({"verts":[list(road.matrix_world @ v.co) for v in road.data.vertices],
           "faces":[list(p.vertices) for p in road.data.polygons]},
          open(os.path.join(track_source,"road.json"),"w"))
