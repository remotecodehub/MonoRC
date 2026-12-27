"""Convert the supplied Flying Fish GLB to the MonoRC static mesh format.
Requires numpy and Pillow. Spatial clustering retains UV seams and material texture.
"""
import glob, json, struct, io
from pathlib import Path
import numpy as np
from PIL import Image

root=Path(__file__).resolve().parents[2]
src=Path(glob.glob(str(root/"Content/Assets/Cars/HSP Unlimited Fliying Fish 94123/*/model.glb"))[0])
out=root/"Content/Assets/Cars/FlyingFish/Runtime"
out.mkdir(parents=True,exist_ok=True)
with src.open("rb") as f:
    f.read(12)
    size,kind=struct.unpack("<II",f.read(8))
    doc=json.loads(f.read(size))
    binsize,binkind=struct.unpack("<II",f.read(8))
    start=f.tell()
def accessor(i):
    a=doc["accessors"][i]; v=doc["bufferViews"][a["bufferView"]]
    count={"SCALAR":1,"VEC2":2,"VEC3":3}[a["type"]]
    dt={5126:"<f4",5125:"<u4",5123:"<u2"}[a["componentType"]]
    assert "byteStride" not in v
    return np.memmap(src,dtype=dt,mode="r",offset=start+v.get("byteOffset",0)+a.get("byteOffset",0),
                     shape=(a["count"],count))
prim=doc["meshes"][0]["primitives"][0]
p=accessor(prim["attributes"]["POSITION"])
uv=accessor(prim["attributes"]["TEXCOORD_0"])
n=accessor(prim["attributes"]["NORMAL"])
idx=accessor(prim["indices"]).reshape(-1)
lo=np.array(doc["accessors"][prim["attributes"]["POSITION"]]["min"],np.float32)
hi=np.array(doc["accessors"][prim["attributes"]["POSITION"]]["max"],np.float32)
# The GLB root has uniform scale and translation. Normalize the resulting
# model to a 0.45 m RC body, centered in X/Z with tires at ground level.
scale=.45/(hi[2]-lo[2])
origin=np.array([(lo[0]+hi[0])/2,lo[1],(lo[2]+hi[2])/2],np.float32)
key=np.zeros(len(p),np.uint64)
# Quantize independently per axis, retaining separate UV islands.
for axis in range(3):
    q=np.clip(np.rint((p[:,axis]-lo[axis])*scale/.002),0,1023).astype(np.uint64)
    key |= q << (axis*10)
for axis in range(2):
    q=np.clip(np.rint(uv[:,axis]*255),0,255).astype(np.uint64)
    key |= q << (30+axis*8)
_, first, inverse=np.unique(key,return_index=True,return_inverse=True)
inverse=inverse.astype(np.int32)
count=len(first)
weights=np.bincount(inverse,minlength=count)
vertices=np.empty((count,8),dtype="<f4")
for axis in range(3):
    avg=np.bincount(inverse,weights=p[:,axis],minlength=count)/weights
    vertices[:,axis]=(avg-origin[axis])*scale
    vertices[:,3+axis]=np.bincount(inverse,weights=n[:,axis],minlength=count)/weights
norm=np.linalg.norm(vertices[:,3:6],axis=1)
vertices[:,3:6] /= np.maximum(norm[:,None],1e-8)
for axis in range(2):
    vertices[:,6+axis]=np.bincount(inverse,weights=uv[:,axis],minlength=count)/weights
faces=inverse[idx].reshape(-1,3)
keep=(faces[:,0]!=faces[:,1]) & (faces[:,1]!=faces[:,2]) & (faces[:,0]!=faces[:,2])
faces=faces[keep].astype("<u4")
with (out/"car.mesh").open("wb") as f:
    f.write(struct.pack("<4sII",b"MRC1",len(vertices),faces.size))
    f.write(vertices.tobytes())
    f.write(faces.tobytes())
image=doc["bufferViews"][doc["images"][0]["bufferView"]]
with src.open("rb") as f:
    f.seek(start+image.get("byteOffset",0))
    im=Image.open(io.BytesIO(f.read(image["byteLength"]))).convert("RGBA")
    im.thumbnail((1024,1024),Image.Resampling.LANCZOS)
    im.save(out/"car.png")
print(f"{len(vertices)} vertices, {len(faces)} triangles")
