"""Classify whole source components: wheels by envelope, internal parts by region.

Internal parts (optional ``internal_parts`` in pipeline.json) are whole
connected components whose centroid lies inside the configured region,
with at least 60% of their vertices inside it and a bounding box no
larger than 1.6x the region on any axis (so chassis slabs that merely
cross the region stay in Chassis_Integrated). Model-agnostic: regions
come from pipeline.json, nothing is hardcoded per car.
"""
import json
import os
from pathlib import Path
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "monogame-rc-car/scripts"))
from validate_pipeline import (PipelineInputError, env_path, fail, load_json,
                               validate_pipeline_config)
try:
    work = env_path("RC_WORK", "the pipeline work directory")
    config = load_json(env_path("RC_CONFIG", "the pipeline.json path"), "RC_CONFIG")
    problems = validate_pipeline_config(config)
    for name in ("rc_boxes.npz", "rc_vertices.npy", "rc_labels.npy"):
        if not (work / name).is_file():
            problems.append(f"RC_WORK: {name} not found in {work} "
                            "(run rc_split edges/components/boxes first)")
    if problems:
        raise PipelineInputError(problems)
except PipelineInputError as exc:
    fail(exc)
boxes = np.load(work / "rc_boxes.npz")
lo, hi = boxes["lo"], boxes["hi"]
vertices = np.load(work / "rc_vertices.npy", mmap_mode="r")
components = np.load(work / "rc_labels.npy", mmap_mode="r")
labels = np.zeros(len(lo), np.int8)
inner = config["source_inner_x"]
radius = config["source_component_radius"]
for index, wheel in enumerate(config["wheels"], 1):
    x, y, z = wheel["center"]
    axial = lo[:, 0] > inner if x > 0 else hi[:, 0] < -inner
    radial_squared = np.zeros(len(lo), np.float32)
    for start in range(0, len(vertices), 500_000):
        p = vertices[start:start + 500_000]
        r2 = (p[:, 1] - y) ** 2 + (p[:, 2] - z) ** 2
        np.maximum.at(radial_squared, components[start:start + 500_000], r2)
    selected = axial & (radial_squared < radius ** 2)
    if np.any(selected & (labels != 0)):
        raise ValueError("Overlapping wheel component envelopes")
    labels[selected] = index
# Internal parts: label = 5 + index in config order.
internal = config.get("internal_parts") or []
if internal:
    counts = np.bincount(components, minlength=len(lo)).astype(np.float64)
    sums = np.zeros((len(lo), 3), np.float64)
    for start in range(0, len(vertices), 500_000):
        chunk = np.asarray(vertices[start:start + 500_000], np.float64)
        ids = components[start:start + 500_000]
        for axis in range(3):
            sums[:, axis] += np.bincount(ids, weights=chunk[:, axis],
                                          minlength=len(lo))
    centroids = sums / np.maximum(counts, 1)[:, None]
    for index, part in enumerate(internal):
        region = np.array(part["region"], np.float64)
        rlo, rhi = region[:, 0], region[:, 1]
        inside_counts = np.zeros(len(lo), np.float64)
        for start in range(0, len(vertices), 500_000):
            chunk = np.asarray(vertices[start:start + 500_000], np.float64)
            ids = components[start:start + 500_000]
            inside = np.all((chunk >= rlo) & (chunk <= rhi), axis=1)
            inside_counts += np.bincount(ids[inside], minlength=len(lo))
        fraction = inside_counts / np.maximum(counts, 1)
        centroid_inside = np.all((centroids >= rlo) & (centroids <= rhi), axis=1)
        size_ok = np.all((hi - lo) <= (rhi - rlo) * 1.6, axis=1)
        selected = (labels == 0) & centroid_inside & (fraction >= 0.6) & size_ok
        labels[selected] = 5 + index
        print("Internal part", part["name"], "components", int(selected.sum()),
              "vertices", int(counts[selected].sum()))
np.save(work / "rc_classes.npy", labels)
print("Source vertex groups:", np.bincount(labels[components]))
