"""Rebuild a body shell atlas with forced texture loading.

Run inside Blender:
  blender -b --factory-startup -noaudio \
    --python refresh_shell_texture.py -- \
    --source /path/to/original/asset.fbx \
    --shell-dir Content/Assets/BodyShells/<AssetName>

Geometry, UVs, atlas tiles, collision and fit are preserved exactly:
only Runtime/shell.png is rebuilt (same tile order as the shell
manifest) and the manifest livery materials gain textureOrigin
(source-texture / source-color / manual-reproduction).  Use when a
shell shipped without its textures because the source import
referenced missing paths (FBX .dds/Downloads paths) or carried no
texture at all (OBJ without MTL -> semantic manual reproduction).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import extract_body_shell as extract  # noqa: E402


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(prog="refresh_shell_texture")
    parser.add_argument("--source", required=True)
    parser.add_argument("--shell-dir", required=True)
    parser.add_argument("--paint-material",
                        help="material whose paint color is overridden")
    parser.add_argument("--paint-color",
                        help="override paint color as sRGB RRGGBB")
    parser.add_argument("--paint-note", default="",
                        help="note recorded in the shell manifest")
    args = parser.parse_args(argv)
    source = Path(args.source).expanduser()
    shell_dir = Path(args.shell_dir).expanduser()
    manifest_path = shell_dir / "Runtime" / "shell.json"
    problems = []
    if not source.is_file():
        problems.append(f"--source: file not found: {source}")
    if not manifest_path.is_file():
        problems.append(f"--shell-dir: no Runtime/shell.json in {shell_dir}")
    if problems:
        for problem in problems:
            print("error:", problem)
        raise SystemExit(2)

    paint_overrides = None
    if args.paint_material or args.paint_color:
        if not (args.paint_material and args.paint_color):
            print("error: --paint-material and --paint-color go together")
            raise SystemExit(2)
        hex_color = args.paint_color.lstrip("#")
        if len(hex_color) != 6:
            print("error: --paint-color must be RRGGBB")
            raise SystemExit(2)
        try:
            srgb = tuple(int(hex_color[i:i + 2], 16) / 255.0
                         for i in (0, 2, 4))
        except ValueError:
            print("error: --paint-color must be RRGGBB")
            raise SystemExit(2)
        # build_atlas treats material colors as linear and gamma-
        # encodes them into the sRGB atlas.
        paint_overrides = {args.paint_material:
                           tuple(c ** 2.2 for c in srgb) + (1.0,)}
    manifest = json.loads(manifest_path.read_text())
    entries = manifest["livery"]["materials"]
    extract.import_source(str(source))
    force_report = extract.force_load_textures(str(source))

    materials = []
    for entry in entries:
        mat = bpy.data.materials.get(entry["name"])
        if mat is None:
            # Material only exists in the shell blend (renamed on
            # join); create a placeholder so semantic/manual colors
            # still apply by name.
            mat = bpy.data.materials.new(entry["name"])
            mat.use_nodes = True
        materials.append(mat)

    tiles, cols, rows, origins = extract.build_atlas(
        materials, shell_dir / "Runtime" / "shell.png",
        tile=manifest["livery"].get("atlasTileSize", 256),
        cols=manifest["livery"].get("atlasColumns", 8),
        paint_overrides=paint_overrides)
    for entry in entries:
        entry.update(origins.get(entry["name"], {}))
    summary = {}
    for origin in origins.values():
        key = origin["textureOrigin"]
        summary[key] = summary.get(key, 0) + 1
    manifest["livery"]["textureOriginSummary"] = summary
    if paint_overrides:
        manifest["livery"]["paintOverride"] = {
            "material": args.paint_material,
            "colorSrgb": "#" + args.paint_color.lstrip("#").upper(),
            "textureOrigin": "manual-reproduction",
            "note": args.paint_note,
        }
        for entry in entries:
            if entry["name"] == args.paint_material:
                entry["paintColorSrgb"] = manifest["livery"]["paintOverride"]["colorSrgb"]
                entry["paintNote"] = args.paint_note
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    report_path = shell_dir / "extraction-report.json"
    if report_path.is_file():
        report = json.loads(report_path.read_text())
        report["texture_refresh"] = {
            "force_load": force_report,
            "atlas_origins": origins,
            "summary": summary,
        }
        report_path.write_text(json.dumps(report, indent=2) + "\n")
    print("TEXTURE_REFRESH_OK", json.dumps({
        "shell": manifest.get("name"),
        "summary": summary,
        "forced_loaded": len(force_report["forced_loaded"]),
        "still_missing": force_report["still_missing"],
        "origins": origins,
    }))


if __name__ == "__main__":
    main()
