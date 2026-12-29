"""Generate content registration snippets from an exported MRC1 manifest."""
import argparse
import json
from pathlib import Path
import os


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--content-root", required=True, type=Path)
    parser.add_argument("--format", choices=["mgcb", "csproj"], required=True)
    args = parser.parse_args()
    if not args.manifest.is_file():
        parser.error(f"--manifest: file not found: {args.manifest} "
                     "(expected an exported Runtime/manifest.json)")
    if not args.content_root.is_dir():
        parser.error(f"--content-root: directory not found: {args.content_root}")
    manifest = args.manifest.resolve()
    root = args.content_root.resolve()
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        parser.error(f"--manifest: invalid JSON in {manifest}: {exc}")
    # export_model.py writes "parts"; export_rc_car.py writes
    # "renderParts". Accept both so either manifest can be registered.
    # export_rc_car.py manifests also carry a stock "parts" inventory
    # without mesh files; renderParts is the runtime mesh list there.
    parts = data.get("renderParts") or data.get("parts")
    if not isinstance(parts, list) or not parts or not all(
            isinstance(part, dict) and part.get("mesh") for part in parts):
        parser.error("--manifest: no 'renderParts'/'parts' list with mesh "
                     "filenames found (expected an exported MRC1 manifest)")
    files = {manifest}
    for part in parts:
        files.add(manifest.parent / part["mesh"])
        if part.get("texture"):
            files.add(manifest.parent / part["texture"])
    atlas = manifest.parent / "car.png"
    if atlas.is_file():
        files.add(atlas)
    for file in sorted(files):
        if not file.is_file():
            parser.error(f"manifest references a missing file: {file}")
        try:
            path = file.relative_to(root).as_posix()
        except ValueError:
            parser.error(f"--content-root {root} does not contain {file}; "
                         "point it at the Content/Assets directory above the manifest")
        if any(c in path for c in ['"', '\n', '\r']):
            raise ValueError(f"Unsupported content path: {path}")
        if args.format == "mgcb":
            print(f"#begin {path}")
            if file.suffix.lower() == ".png":
                print("/importer:TextureImporter\n/processor:TextureProcessor")
                print(f"/build:{path}")
            else:
                print(f"/copy:{path}")
            print()
        elif file.suffix.lower() == ".png":
            print(f'content.Include("{path}", contentProcessor: new Microsoft.Xna.Framework.Content.Pipeline.Processors.TextureProcessor {{ GenerateMipmaps = true, ColorKeyEnabled = false, PremultiplyAlpha = false }});')
        else:
            print(f'content.IncludeCopy("{path}", null);')


if __name__ == "__main__":
    main()
