"""Prepare textures and a closed preview route. Requires numpy, scipy and Pillow."""
import json, os, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter1d

root = Path(__file__).resolve().parents[2]
track = root / "Content/Assets/Tracks/drift-race-track"
runtime = track / "Runtime"
textures = track / "Source/textures"
for src, dst in [("aerial_asphalt_01_diff_2k.jpeg","asphalt"),
                 ("Trim_Plane_Ground_BaseColor.png","ground"),
                 ("Decals.png","decals"),
                 ("Frond_1_Mat_Color-Frond_1_Mat_Opacity.png","foliage")]:
    im = Image.open(textures / src).convert("RGBA")
    im.thumbnail((1024,1024), Image.Resampling.LANCZOS)
    im.save(runtime / (dst + ".png"))
Image.new("RGBA",(1,1),"white").save(runtime / "metal.png")

# Road polygons are exported from the source by export_track.py.
road = json.loads((track / "Source/road.json").read_text())
# Coordinates in original Blender space, following the main drift loop.
control = np.array([[-145,30],[-135,70],[-120,105],[-101,120],[-70,121],
 [-20,110],[40,92],[64,70],[70,49],[47,34],[12,17],[-17,17],
 [-43,32],[-53,60],[-72,83],[-91,84],[-108,65],[-113,41],
 [-104,22],[-83,10],[-60,-2],[-36,-24],[-10,-49],[18,-72],
 [43,-80],[72,-90],[84,-103],[78,-119],[67,-132],[55,-157],[40,-165],
 [23,-155],[-15,-117],[-55,-78],[-94,-39],[-123,-10],[-142,12]],float)
# Rasterize at two pixels per source unit and keep the path inside the asphalt.
scale=2
def pixel(p): return ((p[0]+250)*scale,(220-p[1])*scale)
mask=Image.new("L",(1000,1000))
draw=ImageDraw.Draw(mask)
for face in road["faces"]:
    draw.polygon([pixel(road["verts"][i]) for i in face], fill=1)
distance=distance_transform_edt(np.asarray(mask))
safe=distance >= 5
_, nearest=distance_transform_edt(~safe, return_indices=True)

# Connect control points over the asphalt. A distance cost favors its center
# and prevents shortcuts across the narrow grass islands.
import heapq, math
def snap(p):
    x,y=map(int,pixel(p))
    return (int(nearest[0,y,x]),int(nearest[1,y,x]))
def connect(start, goal):
    queue=[(0,0,start)]
    cost={start:0}
    parent={}
    moves=[(dy,dx,math.hypot(dx,dy)) for dy in (-1,0,1)
           for dx in (-1,0,1) if dx or dy]
    while queue:
        _,g,current=heapq.heappop(queue)
        if g != cost[current]: continue
        if current == goal:
            path=[current]
            while current != start:
                current=parent[current]; path.append(current)
            return path[::-1]
        y,x=current
        for dy,dx,step in moves:
            ny,nx=y+dy,x+dx
            if not (0<=ny<1000 and 0<=nx<1000 and safe[ny,nx]): continue
            nxt=(ny,nx)
            ng=g+step*(1+8/distance[ny,nx])
            if ng < cost.get(nxt,float("inf")):
                cost[nxt]=ng; parent[nxt]=current
                heapq.heappush(queue,(ng+math.hypot(nx-goal[1],ny-goal[0]),ng,nxt))
    raise ValueError("Disconnected route")
anchors=[snap(p) for p in control]
pixels=[]
for a,b in zip(anchors,anchors[1:]+anchors[:1]):
    pixels.extend(connect(a,b)[:-1])
p=np.array([[x/scale-250,220-y/scale] for y,x in pixels])
p=gaussian_filter1d(p,10,axis=0,mode="wrap")
p=np.vstack((p,p[0]))
length=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]
samples=np.linspace(0,length[-1],1000,endpoint=False)
p=np.column_stack([np.interp(samples,length,p[:,axis]) for axis in range(2)])
# MonoGame coordinates in metres; road surface is at Y=0.
points=[[round(x*.1,4),0,round(-y*.1,4)] for x,y in p]
(runtime / "route.json").write_text(json.dumps(points,separators=(",",":")))
