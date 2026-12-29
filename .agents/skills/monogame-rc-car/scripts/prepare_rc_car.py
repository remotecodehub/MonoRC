"""Run the Blender split, animation, scale and MonoGame export stages."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--input", type=Path, required=True, help="Original single-mesh Blender file")
p.add_argument("--config", type=Path, required=True, help="Source-space wheel centers and target dimensions")
p.add_argument("--body-texture", type=Path, required=True)
p.add_argument("--output", type=Path, required=True, help="New or empty staging directory")
p.add_argument("--blender", default="blender")
p.add_argument("--project", type=Path, default=Path.cwd(), help="MonoGame repository or content pipeline file")
a = p.parse_args()
# Validate every input up front: a bad pipeline.json, missing source or
# texture fails here with a clear message, before Blender starts.
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_pipeline import (PipelineInputError, fail, load_json,
                               require_file, validate_pipeline_config,
                               validate_profiles)
problems = []
specification = a.config.resolve().with_name("rtr-manifest.json")
for path, label, suffixes in (
        (a.input, "--input", {".blend"}),
        (a.config, "--config", {".json"}),
        (a.body_texture, "--body-texture", {".png", ".jpg", ".jpeg"}),
        (specification, "rtr-manifest.json next to --config", {".json"})):
    try:
        require_file(path, label, suffixes)
    except PipelineInputError as exc:
        problems += exc.problems
config_data = {}
for path, label in ((a.config, "--config"),
                    (specification, "rtr-manifest.json")):
    try:
        data = load_json(path, label)
        if label == "--config":
            config_data = data
            problems += validate_pipeline_config(data)
        else:
            problems += validate_profiles(data)
    except PipelineInputError as exc:
        problems += exc.problems
if not a.project.exists():
    problems.append(f"--project: path not found: {a.project}")
if problems:
    fail(problems)
source, config, texture = (x.resolve() for x in (a.input, a.config, a.body_texture))
asset_name = config_data.get("asset_name", "RC")
output = a.output.resolve()
if output.exists() and any(output.iterdir()):
    p.error("--output must be a new or empty staging directory "
            f"(existing outputs are never overwritten): {output}")
blender, uv = shutil.which(a.blender), shutil.which("uv")
if not blender or not uv:
    p.error("Blender and uv must be on PATH "
            f"(blender={a.blender!r} found={bool(blender)}, uv found={bool(uv)})")
blender = str(Path(blender).resolve())
output.mkdir(parents=True, exist_ok=True)
src, runtime = output / "Source", output / "Runtime"
src.mkdir()
runtime.mkdir()
skills = Path(__file__).resolve().parents[2]
from detect_pipeline import detect
pipelines = detect(a.project)
if not pipelines["mgcb"] and not pipelines["content_projects"]:
    p.error("No Content.csproj or MGCB pipeline found in the target project")
print("Detected content pipelines:", json.dumps(pipelines), flush=True)
split = skills / "blender-removable-assembly/scripts/rc_split"
animate = skills / "blender-animation/scripts/animate_rc_wheels.py"
scale = Path(__file__).with_name("scale_rc_assembly.py")
export = Path(__file__).with_name("export_rc_car.py")
with tempfile.TemporaryDirectory(prefix="rc-car-") as temp:
    env = dict(os.environ, RC_WORK=temp, RC_CONFIG=str(config), RC_SPEC=str(specification),
               RC_OUTPUT=str(src), RC_RUNTIME=str(runtime))
    def run(cmd):
        subprocess.run([str(x) for x in cmd], env=env, check=True)
    def blend(file, script):
        run([blender, "-b", file, "-t", "6", "--python-exit-code", "1", "-P", script])
    blend(source, split / "edges.py")
    for stage in ("components", "boxes", "classify"):
        run([uv, "run", "--no-project", "--with", "scipy", "python", split / (stage+".py")])
    blend(source, split / "assemble.py")
    blend(Path(temp) / "split.blend", animate)
    blend(Path(temp) / "animated.blend", scale)
    assembly = src / (asset_name + "_Assembly.blend")
    # Remove original tire/rim residue fused into Chassis_Integrated; it
    # would otherwise show as a ghost tire when the wheels steer/spin.
    blend(assembly, Path(__file__).with_name("cleanup_wheel_residue.py"))
    blend(assembly, skills / "blender-asset-qa/scripts/validate_rc_wheels.py")
    blend(assembly, export)
    run([uv, "run", "--no-project", "--with", "pillow", "python",
         Path(__file__).with_name("make_rc_atlas.py"), "--body", texture, "--output", runtime / "car.png"])
    # Collision capsule from the exported meshes; writes the collision
    # block into Runtime/manifest.json and Source/pipeline.json, and a
    # Collision_Body proxy into the Assembly (outside RC Assembly).
    run([blender, "-b", assembly, "-t", "6", "--python-exit-code", "1",
         "-P", Path(__file__).with_name("add_collisions.py"), "--",
         "--config", config, "--config-out", src / "pipeline.json",
         "--manifest", runtime / "manifest.json"])
shutil.copy2(specification, src / "rtr-manifest.json")
shutil.copy2(texture, src / "car-body.png")
print("Staged RC car:", output)
