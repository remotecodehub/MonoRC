"""Per-component bounds rc_vertices.npy + rc_labels.npy -> rc_boxes.npz (RC_WORK)."""
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "monogame-rc-car/scripts"))
from validate_pipeline import PipelineInputError, env_path, fail
try:
    work = env_path("RC_WORK", "the pipeline work directory")
    for name in ("rc_vertices.npy", "rc_labels.npy"):
        if not (work / name).is_file():
            raise PipelineInputError(
                [f"RC_WORK: {name} not found in {work} (run rc_split/components.py first)"])
except PipelineInputError as exc:
    fail(exc)
import numpy as np
v=np.load(str(work / 'rc_vertices.npy'),mmap_mode='r')
l=np.load(str(work / 'rc_labels.npy'),mmap_mode='r')
n=int(l.max())+1
lo=np.full((n,3),np.inf,dtype=np.float32);hi=np.full((n,3),-np.inf,dtype=np.float32)
for a in range(3):
 np.minimum.at(lo[:,a],l,v[:,a]);np.maximum.at(hi[:,a],l,v[:,a])
np.savez(str(work / 'rc_boxes.npz'),lo=lo,hi=hi)
print("Component bounds:", n)
