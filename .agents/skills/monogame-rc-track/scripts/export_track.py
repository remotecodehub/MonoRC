"""Run in Blender: blender -b DriftTrack3.blend -P export_track.py -- /path/to/Runtime"""
import bpy, sys, os, struct
import numpy as np
from mathutils import Vector

out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)
names = {"Asphalt":"asphalt", "Road":"asphalt", "Tarmac":"asphalt",
         "Ground":"grass", "Grass":"grass", "Terrain":"grass",
         "Dirt":"dirt", "Soil":"dirt", "Gravel":"dirt",
         "Decals":"decals", "Metal":"metal", "Leafs_Mat":"foliage"}
groups = {v: [] for v in names.values()}
groups.setdefault("dirt", [])
colliders = []

def is_collider(obj):
    override = obj.get("monorc_collision")
    if override is not None:
        return bool(override)
    name = obj.name.split(".")[0].casefold()
    return name.startswith(("rails_", "guardrail", "fence", "post", "pole", "sign")) or any(
        token in name for token in ("barrier", "cone", "flag", "banner", "board"))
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
        if not material:
            continue
        key_name = names.get(material.name)
        if key_name is None:
            folded = material.name.casefold()
            if any(token in folded for token in ("asphalt", "tarmac", "road")):
                key_name = "asphalt"
            elif any(token in folded for token in ("dirt", "soil", "gravel", "sand")):
                key_name = "dirt"
            elif any(token in folded for token in ("grass", "ground", "terrain")):
                key_name = "grass"
            elif any(token in folded for token in ("leaf", "foliage", "bush")):
                key_name = "foliage"
            elif any(token in folded for token in ("decal", "flag", "banner", "sign")):
                key_name = "decals"
            elif any(token in folded for token in ("metal", "rail", "barrier")):
                key_name = "metal"
        if key_name is None:
            object_name = obj.name.casefold()
            if any(token in object_name for token in ("road", "track", "tarmac")):
                key_name = "asphalt"
            elif any(token in object_name for token in ("dirt", "soil", "gravel", "sand")):
                key_name = "dirt"
            elif any(token in object_name for token in ("terrain", "grass", "ground")):
                key_name = "grass"
        collision_object = is_collider(obj)
        if key_name is None and not collision_object:
            continue
        ti = tris[mids == mi].ravel()
        if not len(ti):
            continue
        data = np.concatenate((pos[vids[ti]],normals[ti],uv[ti]),axis=1).astype("<f4")
        if key_name is not None:
            groups.setdefault(key_name, []).append(data)
        # Physical obstacles do not require a render-material name match.
        if collision_object:
            colliders.append(data)
groups.setdefault("grass", [])
groups.setdefault("dirt", [])
for name, chunks in groups.items():
    data = np.concatenate(chunks) if chunks else np.empty((0, 8), dtype="<f4")
    with open(os.path.join(out,name+".mesh"),"wb") as f:
        f.write(struct.pack("<4sII",b"MRC1",len(data),len(data)))
        f.write(data.tobytes())
        f.write(np.arange(len(data),dtype="<u4").tobytes())
    print(name,len(data))

collision = np.concatenate(colliders) if colliders else np.empty((0, 8), dtype="<f4")
with open(os.path.join(out, "collision.mesh"), "wb") as f:
    f.write(struct.pack("<4sII", b"MRC1", len(collision), len(collision)))
    f.write(collision.astype("<f4").tobytes())
    f.write(np.arange(len(collision), dtype="<u4").tobytes())
print("collision triangles", len(collision) // 3)

# Preserve the road topology for route generation.
import json
road = bpy.data.objects["Road"]
track_source = os.path.join(os.path.dirname(out), "Source")
os.makedirs(track_source, exist_ok=True)
json.dump({"verts":[list(road.matrix_world @ v.co) for v in road.data.vertices],
           "faces":[list(p.vertices) for p in road.data.polygons]},
          open(os.path.join(track_source,"road.json"),"w"))

# Manifest makes runtime surfaces and physical obstacle content explicit.
manifest = {
    "format": "MRC1", "axis": "X,Z,-Y", "scale": 0.1,
    "surfaceMeshes": {"asphalt": "asphalt.mesh", "dirt": "dirt.mesh", "grass": "grass.mesh"},
    "collisionMesh": "collision.mesh",
    "collisionObjects": ["Rails_03*", "guardrail*", "fence*", "post*", "pole*", "sign*", "barrier*", "cone*", "flag*", "banner*", "board*", "monorc_collision=true"],
    "surfaceGrip": {"asphalt": 1.0, "dirt": 0.58, "grass": 0.42},
    "files": ["asphalt.mesh", "dirt.mesh", "grass.mesh", "metal.mesh", "decals.mesh", "foliage.mesh", "collision.mesh"]
}
with open(os.path.join(out, "manifest.json"), "w", encoding="utf-8") as f:
    json.dump(manifest, f, indent=2)
