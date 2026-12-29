"""Add four wheel material swatches to the body texture for the MRC1 renderer."""
import argparse
from PIL import Image, ImageDraw

p = argparse.ArgumentParser()
p.add_argument("--body", required=True)
p.add_argument("--output", required=True)
a = p.parse_args()
from pathlib import Path
if not Path(a.body).is_file():
    p.error(f"--body: file not found: {a.body} (expected the body texture image)")
if Path(a.output).parent and not Path(a.output).parent.is_dir():
    p.error(f"--output: parent directory not found: {Path(a.output).parent}")
try:
    body = Image.open(a.body).convert("RGB").resize((2048, 1984), Image.Resampling.LANCZOS)
except Exception as exc:
    p.error(f"--body: cannot read image {a.body}: {exc}")
atlas = Image.new("RGB", (2048, 2048), (32, 32, 32))
atlas.paste(body, (0, 64))
draw = ImageDraw.Draw(atlas)
for i, color in enumerate(((28, 30, 33), (185, 193, 200), (62, 68, 75), (178, 132, 60))):
    draw.rectangle((64*i, 0, 64*i+63, 63), fill=color)
atlas.save(a.output)
