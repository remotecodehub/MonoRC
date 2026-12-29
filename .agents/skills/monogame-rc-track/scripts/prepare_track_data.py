"""Prepare textures and a closed preview route. Requires numpy, scipy and Pillow."""
from pathlib import Path
from PIL import Image

import argparse
import json
import numpy as np
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--track", required=True, type=Path)
track = parser.parse_args().track.resolve()
runtime = track / "Runtime"
textures = track / "Source/textures"
for src, dst in [("aerial_asphalt_01_diff_2k.jpeg","asphalt"),
                 ("Trim_Plane_Ground_BaseColor.png","ground"),
                 ("Decals.png","decals"),
                 ("Frond_1_Mat_Color-Frond_1_Mat_Opacity.png","foliage")]:
    im = Image.open(textures / src).convert("RGBA")
    im.thumbnail((1024,1024), Image.Resampling.LANCZOS)
    im.save(runtime / (("grass" if dst == "ground" else dst) + ".png"))
    if dst == "ground":
        pixels = np.asarray(im, dtype=np.float32)
        luma = pixels[..., :3].mean(axis=2)
        soil = np.stack((luma * 0.74 + 40, luma * 0.53 + 31, luma * 0.34 + 19, pixels[..., 3]), axis=2)
        Image.fromarray(np.clip(soil, 0, 255).astype(np.uint8), "RGBA").save(runtime / "dirt.png")
Image.new("RGBA",(1,1),"white").save(runtime / "metal.png")
surface_data = {"asphalt": 1.0, "dirt": 0.58, "grass": 0.42,
                "gravityMps2": 9.81, "carRadiusM": 0.17, "carHeightM": 0.095, "collisionSweepStepM": 0.0068}
(runtime / "surfaces.json").write_text(json.dumps(surface_data, indent=2) + "\n")
manifest_path = runtime / "manifest.json"
manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"format": "MRC1"}
manifest["surfaceGrip"] = {name: surface_data[name] for name in ("asphalt", "dirt", "grass")}
manifest["surfaceTextures"] = {name: name + ".png" for name in ("asphalt", "dirt", "grass")}
manifest["physicsConfig"] = "surfaces.json"
manifest["files"] = sorted(set(manifest.get("files", [])) | {
    "asphalt.png", "dirt.png", "grass.png", "decals.png", "foliage.png", "metal.png",
    "route.json", "surfaces.json"})
manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

# The authored route excludes the central paved apron and validates barrier clearance.
from prepare_track_route import main as prepare_route
prepare_route(track)
