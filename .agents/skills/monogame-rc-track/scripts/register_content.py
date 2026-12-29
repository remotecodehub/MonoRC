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
    manifest = args.manifest.resolve()
    root = args.content_root.resolve()
    data = json.loads(manifest.read_text(encoding="utf-8"))
    files = {manifest}
    for part in data.get("parts", []):
        files.add(manifest.parent / part["mesh"])
        if part.get("texture"):
            files.add(manifest.parent / part["texture"])
    for relative in data.get("files", []):
        files.add(manifest.parent / relative)
    for relative in data.get("surfaceTextures", {}).values():
        files.add(manifest.parent / relative)
    for file in sorted(files):
        if not file.is_file():
            raise FileNotFoundError(file)
        path = file.relative_to(root).as_posix()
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
