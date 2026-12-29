"""Connected components from rc_edges.npy -> rc_labels.npy (RC_WORK)."""
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "monogame-rc-car/scripts"))
from validate_pipeline import PipelineInputError, env_path, fail
try:
    work = env_path("RC_WORK", "the pipeline work directory")
    for name in ("rc_vertices.npy", "rc_edges.npy"):
        if not (work / name).is_file():
            raise PipelineInputError(
                [f"RC_WORK: {name} not found in {work} (run rc_split/edges.py first)"])
except PipelineInputError as exc:
    fail(exc)
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
v=np.load(str(work / 'rc_vertices.npy'),mmap_mode='r')
e=np.load(str(work / 'rc_edges.npy'),mmap_mode='r')
g=coo_matrix((np.ones(len(e),np.uint8),(e[:,0],e[:,1])),shape=(len(v),len(v))).tocsr()
n,labels=connected_components(g,directed=False)
np.save(str(work / 'rc_labels.npy'),labels)
print("Connected components:", n)
