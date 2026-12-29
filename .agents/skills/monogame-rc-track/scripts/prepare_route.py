"""Resample an authored closed route in game coordinates for TrackPreviewScene."""
import argparse
import json
import math
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path, help="JSON array of game-space [x,y,z] points")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--samples", type=int, default=1000)
    args = parser.parse_args()
    points = json.loads(args.input.read_text())
    if len(points) < 3 or args.samples < 3 or any(len(p) != 3 or not all(math.isfinite(v) for v in p) for p in points):
        raise ValueError("Provide at least three finite 3D points and samples.")
    if points[0] == points[-1]:
        points.pop()
    points.append(points[0])
    distances = [0.0]
    for a, b in zip(points, points[1:]):
        distances.append(distances[-1] + math.dist(a, b))
    if distances[-1] == 0:
        raise ValueError("Route has zero length.")
    output = []
    segment = 0
    for i in range(args.samples):
        d = distances[-1] * i / args.samples
        while segment + 1 < len(distances) - 1 and distances[segment + 1] <= d:
            segment += 1
        span = distances[segment + 1] - distances[segment]
        t = (d - distances[segment]) / span if span else 0
        output.append([round(a + (b - a) * t, 5) for a, b in zip(points[segment], points[segment + 1])])
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(output, stream, separators=(",", ":"))


if __name__ == "__main__":
    main()
