"""Build and validate a closed route through the authored track corridors.

Requires numpy, scipy and Pillow. Controls use original Blender XY coordinates.
The collision mesh contains rails, posts, cones and signs. Surface vertices supply track height.
"""
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import CubicSpline
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter1d

TRACK = Path("Content/Assets/Tracks/drift-race-track")


def main(track=None):
    global TRACK
    if track is not None:
        TRACK = Path(track).resolve()
    road = json.loads((TRACK / "Source/road.json").read_text())
    controls = np.asarray(json.loads((TRACK / "Source/route-controls.json").read_text()))
    closed = np.vstack((controls, controls[0]))
    distances = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
    spline = CubicSpline(distances, closed, bc_type="periodic")
    dense = spline(np.linspace(0, distances[-1], 20000))
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))]
    samples = np.linspace(0, arc[-1], 2000, endpoint=False)
    path = np.column_stack([np.interp(samples, arc, dense[:, axis]) for axis in range(2)])

    # Rasterize the source road at two pixels per source unit.
    road_vertices = np.asarray(road["verts"])
    vertices = road_vertices[:, :2]
    low = vertices.min(axis=0) - 2
    high = vertices.max(axis=0) + 2
    scale = 2
    size = np.ceil((high - low) * scale).astype(int) + 1
    def pixel(p):
        return ((p[0] - low[0]) * scale, (high[1] - p[1]) * scale)
    mask = Image.new("L", tuple(size), 0)
    draw = ImageDraw.Draw(mask)
    for face in road["faces"]:
        draw.polygon([pixel(vertices[i]) for i in face], fill=1)
    road_mask = np.asarray(mask)
    excluded = Image.new("L", tuple(size), 0)
    exclusion_draw = ImageDraw.Draw(excluded)
    exclusions = json.loads((TRACK / "Source/route-exclusions.json").read_text())
    for polygon in exclusions.values():
        exclusion_draw.polygon([pixel(p) for p in polygon], fill=1)
    excluded_mask = np.asarray(excluded)
    with (TRACK / "Runtime/collision.mesh").open("rb") as stream:
        magic, count, _ = struct.unpack("<4sII", stream.read(12))
        if magic != b"MRC1":
            raise ValueError("Unexpected collision mesh format")
        mesh = np.frombuffer(stream.read(count * 32), dtype="<f4").reshape(-1, 8)
    mesh_triangles = mesh[:, :3].reshape(-1, 3, 3)
    barrier_vertices = np.column_stack((mesh[:, 0] * 10, -mesh[:, 2] * 10))
    barrier_centers = np.column_stack((mesh_triangles[:, :, 0].mean(axis=1) * 10,
                                       -mesh_triangles[:, :, 2].mean(axis=1) * 10))
    barriers = np.vstack((barrier_vertices, barrier_centers))
    tree = cKDTree(barriers)
    # Nudge authored route points away from posts/boards before clearance tests.
    # Work in source Blender units; the car footprint is about 1.7 units in radius.
    safe_path = path.copy()
    lane_offsets = (1.6,)  # PreviewCar lane offset, in source units
    for _ in range(48):
        tangent_now = np.roll(safe_path, -1, axis=0) - np.roll(safe_path, 1, axis=0)
        tangent_now /= np.maximum(np.linalg.norm(tangent_now, axis=1)[:, None], 1e-6)
        normal_now = np.column_stack((-tangent_now[:, 1], tangent_now[:, 0]))
        displacement = np.zeros_like(safe_path)
        for offset in lane_offsets:
            lane = safe_path + normal_now * offset
            clearance, nearest = tree.query(lane)
            vector = lane - barriers[nearest]
            norm = np.maximum(np.linalg.norm(vector, axis=1), 1e-5)
            amount = np.clip((2.2 - clearance) * 0.62, 0, 0.9)
            displacement += vector / norm[:, None] * amount[:, None]
        displacement /= len(lane_offsets)
        displacement = gaussian_filter1d(displacement, 2.0, axis=0, mode="wrap")
        candidate = safe_path + displacement
        candidate_pixels = np.asarray([pixel(p) for p in candidate]).astype(int)
        candidate_valid = ((candidate_pixels[:, 0] >= 0) & (candidate_pixels[:, 0] < size[0]) &
                           (candidate_pixels[:, 1] >= 0) & (candidate_pixels[:, 1] < size[1]))
        candidate_valid[candidate_valid.copy()] &= road_mask[candidate_pixels[candidate_valid, 1], candidate_pixels[candidate_valid, 0]] != 0
        candidate_valid[candidate_valid.copy()] &= excluded_mask[candidate_pixels[candidate_valid, 1], candidate_pixels[candidate_valid, 0]] == 0
        safe_path[candidate_valid] = candidate[candidate_valid]
    path = safe_path
    # Check the actual preview lane and its swept car footprint against physical obstacles.
    tangent = np.roll(path, -1, axis=0) - np.roll(path, 1, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    for offset in (1.6,):
        lane = path + normal * offset
        xy = np.asarray([pixel(p) for p in lane]).astype(int)
        inside = ((xy[:, 0] >= 0) & (xy[:, 0] < size[0]) &
                  (xy[:, 1] >= 0) & (xy[:, 1] < size[1]))
        inside[inside.copy()] &= road_mask[xy[inside, 1], xy[inside, 0]] != 0
        inside[inside.copy()] &= excluded_mask[xy[inside, 1], xy[inside, 0]] == 0
        clearance, _ = tree.query(lane)
        if not inside.all() or clearance.min() < 1.75:
            bad = np.flatnonzero(~inside | (clearance < 1.75))
            raise ValueError(f"Unsafe route at offset {offset}: samples {bad[:15].tolist()}, "
                             f"minimum barrier clearance {clearance.min():.2f}")
        print(f"Offset {offset:+.1f}: minimum barrier clearance {clearance.min() / 10:.3f} m")
    # Interpolate authored road elevation from nearby road vertices. Blender Z
    # becomes MonoGame Y after the documented 0.1 scale conversion.
    road_tree = cKDTree(vertices)
    _, nearest = road_tree.query(path, k=min(4, len(vertices)))
    if nearest.ndim == 1:
        nearest = nearest[:, None]
    heights = road_vertices[nearest, 2].mean(axis=1)
    points = [[round(x * .1, 4), round(height * .1, 4), round(-y * .1, 4)]
              for (x, y), height in zip(path, heights)]
    (TRACK / "Runtime/route.json").write_text(json.dumps(points, separators=(",", ":")) + "\n")
    print(f"Saved {len(points)} route samples, {arc[-1] / 10:.1f} m")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--track", type=Path, required=True)
    main(parser.parse_args().track)
