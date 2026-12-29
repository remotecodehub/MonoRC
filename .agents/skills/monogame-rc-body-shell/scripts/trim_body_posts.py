"""Trim exposed RC body posts flush with a fitted body shell.

The shell is not referenced from car manifests. This script reads the
car's existing manifest (wheelbase, wheel pivots, tire width) and the
shell's normalized measures, finds narrow tall clusters of chassis
geometry protruding above the fitted shell surface, and removes the
triangles above that surface (minus a small flush allowance). Cars
without sufficiently exposed posts are left untouched.

Usage:
  python3 trim_body_posts.py --car-root Content/Assets/Cars/FlyingFish \
      --shell-root Content/Assets/BodyShells/Rx7VeilsideFortune [--dry-run]
"""
import argparse, collections, json, math, shutil, struct, sys
from pathlib import Path

def parse_args():
    p=argparse.ArgumentParser(prog="trim_body_posts")
    p.add_argument("--car-root",required=True)
    p.add_argument("--shell-root",required=True)
    p.add_argument("--min-exposure-mm",type=float,default=8.0)
    p.add_argument("--flush-mm",type=float,default=2.0)
    p.add_argument("--min-post-height-mm",type=float,default=85.0)
    p.add_argument("--dry-run",action="store_true")
    a=p.parse_args(); problems=[]
    for name in ("car_root","shell_root"):
        if not Path(getattr(a,name)).is_dir(): problems.append(f"--{name.replace('_','-')}: directory not found: {getattr(a,name)}")
    for name,lo,hi in (("min_exposure_mm",0,50),("flush_mm",0,10),("min_post_height_mm",30,200)):
        v=getattr(a,name)
        if not lo<=v<=hi: problems.append(f"--{name.replace('_','-')}: {v} out of range [{lo}, {hi}]")
    if problems:
        [print("error:",x) for x in problems]; raise SystemExit(2)
    return a

def read_mesh(path):
    d=Path(path).read_bytes(); magic,nv,ni=struct.unpack_from("<III",d,0)
    if magic!=0x3143524D: raise ValueError(f"not MRC1: {path}")
    verts=[struct.unpack_from("<3f",d,12+32*i) for i in range(nv)]
    off=12+32*nv; idx=list(struct.unpack_from(f"<{ni}I",d,off))
    return d,verts,idx

def main():
    a=parse_args(); car=Path(a.car_root); shell=Path(a.shell_root)
    manifest=json.loads((car/"Runtime/manifest.json").read_text())
    shell_json=json.loads((shell/"Runtime/shell.json").read_text())
    wb=manifest["wheelbaseM"]; wheels=[p for p in manifest["renderParts"] if p["name"].startswith("Wheel_")]
    track=max(abs(p["pivot"][0]) for p in wheels)*2+manifest["dimensions"]["tireWidthM"]
    fit=shell_json["fit"]; norm=shell_json["normalized"]
    scale_x=(track+fit["widthMarginM"])/norm["width"]; scale_y=wb*fit["heightScale"]; scale_z=wb
    sv,_,_=read_mesh(shell/"Runtime/shell.mesh")[1],None,None
    sv=read_mesh(shell/"Runtime/shell.mesh")[1]
    grid={}
    for x,y,z in sv:
        k=(math.floor(x/0.02),math.floor(z/0.02)); grid[k]=max(grid.get(k,-9),y)
    def shell_top(x,z):
        vals=[grid.get((math.floor(x/scale_x/0.02)+dx,math.floor(z/scale_z/0.02)+dz),-9) for dx in(-1,0,1) for dz in(-1,0,1)]
        m=max(vals); return None if m==-9 else fit["mountHeightM"]+m*scale_y
    part=[p for p in manifest["renderParts"] if p["name"]=="Chassis_Integrated"][0]
    mesh_path=car/"Runtime"/part["mesh"]; data,verts,idx=read_mesh(mesh_path); piv=part["pivot"]
    pts=[(x+piv[0],y+piv[1],z+piv[2]) for x,y,z in verts]
    protr=[]
    for q in pts:
        top=shell_top(q[0],q[2])
        if top is not None and q[1]-top>=a.min_exposure_mm/1000 and q[1]>=a.min_post_height_mm/1000 and abs(q[0])<=0.07:
            protr.append((q,q[1]-top,top))
    cells=collections.defaultdict(list)
    for item in protr: cells[(round(item[0][0]/0.02),round(item[0][2]/0.02))].append(item)
    clusters=[]; seen=set()
    for cell in cells:
        if cell in seen: continue
        stack=[cell]; seen.add(cell); group=[]
        while stack:
            c=stack.pop(); group+=cells[c]
            for dx in(-1,0,1):
                for dz in(-1,0,1):
                    n=(c[0]+dx,c[1]+dz)
                    if n in cells and n not in seen: seen.add(n); stack.append(n)
        xs=[q[0] for q,_,_ in group]; zs=[q[2] for q,_,_ in group]
        if max(xs)-min(xs)<=0.035 and max(zs)-min(zs)<=0.035:
            clusters.append(group)
    boxes=[]
    for group in clusters:
        xs=[q[0] for q,_,_ in group]; zs=[q[2] for q,_,_ in group]
        boxes.append({"x":[min(xs)-0.003,max(xs)+0.003],"z":[min(zs)-0.003,max(zs)+0.003],
            "vertices":len(group),"maxExposureMm":round(max(e for _,e,_ in group)*1000,1),
            "postTopMm":round(max(q[1] for q,_,_ in group)*1000,1),
            "shellTopMm":round(min(t for _,_,t in group)*1000,1)})
    removed=0; kept=[]
    for i in range(0,len(idx),3):
        tri=idx[i:i+3]; c=[sum(pts[j][k] for j in tri)/3 for k in range(3)]
        cut=False
        for b in boxes:
            if b["x"][0]<=c[0]<=b["x"][1] and b["z"][0]<=c[2]<=b["z"][1]:
                top=shell_top(c[0],c[2])
                if top is not None and c[1]>top-a.flush_mm/1000: cut=True
        if cut: removed+=1
        else: kept+=tri
    report={"car":car.name,"scale":[scale_x,scale_y,scale_z],"clusters":boxes,
            "removedTriangles":removed,"dryRun":a.dry_run}
    print(json.dumps(report,indent=2))
    if removed and not a.dry_run:
        backup=Path("/tmp/body_post_backup")/car.name; backup.mkdir(parents=True,exist_ok=True)
        shutil.copy2(mesh_path,backup/"Chassis_Integrated.mesh")
        header=struct.pack("<III",0x3143524D,len(verts),len(kept))
        mesh_path.write_bytes(header+data[12:12+32*len(verts)]+struct.pack(f"<{len(kept)}I",*kept))
        parts=car/"Parts"/part["mesh"]
        if parts.exists(): shutil.copy2(mesh_path,parts)
        (car/"body-post-trim-report.json").write_text(json.dumps(report,indent=2)+"\n")
if __name__=="__main__": main()
