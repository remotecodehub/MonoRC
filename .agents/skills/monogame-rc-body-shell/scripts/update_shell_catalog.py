#!/usr/bin/env python3
"""Regenerate the MonoRC body-shell catalogue from shell manifests.

Scans Content/Assets/BodyShells/<Shell>/Runtime/shell.json (each shell
has its OWN manifest; shells bind to no chassis and are never
referenced from car manifests), upgrades pre-v2 manifests in place to
schema v2 (attribution, files, livery preparation), and writes
Content/Assets/BodyShells/catalog.json in B-key cycle order: default
Audi first, RX-7 second, remaining shells alphabetical by name.

Usage:
  python3 update_shell_catalog.py [--body-shells-root <path>]
                                  [--default-shell <name>]
Invalid input fails early with a clear `error:` message, no traceback.
"""
import argparse
import json
import re
import sys
from pathlib import Path

PREFERRED_ORDER = ["Audi90QuattroImsaGto", "Rx7VeilsideFortune"]


def slug(name):
    value = re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()
    return re.sub(r"[^a-z0-9]+", "-", value).strip("-")


def upgrade_manifest(shell_dir, manifest):
    """Bring a pre-v2 shell.json up to schema v2 without touching the
    measured normalized/collision/fit data."""
    if manifest.get("schemaVersion", 1) >= 2:
        return manifest, False
    name = manifest["name"]
    report_path = shell_dir / "extraction-report.json"
    materials = []
    if report_path.is_file():
        report = json.loads(report_path.read_text())
        for index, mat in enumerate(report.get("atlas_materials", [])):
            materials.append({
                "name": mat or "",
                "atlasTile": [index % 8, index // 8],
                "uvPreserved": True,
            })
    upgraded = {
        "schemaVersion": 2,
        "kind": "bodyShell",
        "id": slug(name),
        "name": name,
        "displayName": manifest.get("title") or name,
        "title": manifest.get("title", ""),
        "author": manifest.get("author", ""),
        "sourceUrl": manifest.get("sourceUrl", ""),
        "license": manifest.get("license", ""),
        "licenseUrl": manifest.get("licenseUrl", ""),
        "modified": True,
        "attribution": {
            "title": manifest.get("title", ""),
            "author": manifest.get("author", ""),
            "sourceUrl": manifest.get("sourceUrl", ""),
            "license": manifest.get("license", ""),
            "licenseUrl": manifest.get("licenseUrl", ""),
            "modifiedBy": "Weslley",
            "modification": ("Wheels, brakes, interior and mechanical "
                             "parts removed; shell resized/adapted to "
                             "1:10 RC. See Content/Assets/LICENSE."),
        },
        "chassisBinding": None,
        "files": {
            "mesh": "Runtime/shell.mesh",
            "texture": "Runtime/shell.png",
            "manifest": "Runtime/shell.json",
            "sourceBlend": f"Source/{name}_Shell.blend",
            "extractionReport": "extraction-report.json",
        },
        "normalized": manifest["normalized"],
        "collision": manifest.get("collision"),
        "fit": manifest["fit"],
        "livery": {
            "status": "unassigned",
            "prepared": True,
            "uvLayout": ("Source UVs preserved inside material atlas "
                         "tiles (see materials[].atlasTile); source "
                         "blend keeps the original UV layout."),
            "atlas": "Runtime/shell.png",
            "atlasColumns": 8,
            "atlasRows": max(1, (len(materials) + 7) // 8),
            "atlasTileSize": 256,
            "materials": materials,
            "liveries": [],
        },
    }
    return upgraded, True


def main():
    parser = argparse.ArgumentParser(prog="update_shell_catalog")
    parser.add_argument("--body-shells-root",
                        default="Content/Assets/BodyShells")
    parser.add_argument("--default-shell",
                        default="Audi90QuattroImsaGto")
    args = parser.parse_args()
    root = Path(args.body_shells_root).expanduser()
    if not root.is_dir():
        print(f"error: --body-shells-root: directory not found: {root}")
        return 2
    entries = []
    for shell_dir in sorted(root.iterdir()):
        manifest_path = shell_dir / "Runtime" / "shell.json"
        if not shell_dir.is_dir() or not manifest_path.is_file():
            continue
        for required in ("shell.mesh", "shell.png"):
            if not (shell_dir / "Runtime" / required).is_file():
                print(f"error: {shell_dir.name}: missing Runtime/{required}")
                return 2
        scripts = [p for p in shell_dir.rglob("*")
                   if p.suffix.lower() in
                   {".py", ".sh", ".bash", ".zsh", ".js", ".ts", ".rb",
                    ".pl", ".ps1", ".bat", ".cmd"}]
        if scripts:
            print(f"error: {shell_dir.name}: scripts inside generated "
                  f"asset: {[str(p) for p in scripts]}")
            return 2
        manifest = json.loads(manifest_path.read_text())
        manifest, changed = upgrade_manifest(shell_dir, manifest)
        if manifest.get("chassisBinding") is not None:
            print(f"error: {shell_dir.name}: chassisBinding must be null "
                  "(shells bind to no chassis)")
            return 2
        if changed:
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
            print(f"upgraded {shell_dir.name} manifest to schema v2")
        entries.append({
            "id": manifest.get("id") or slug(manifest["name"]),
            "name": manifest["name"],
            "displayName": manifest.get("displayName")
            or manifest.get("title") or manifest["name"],
            "root": f"BodyShells/{shell_dir.name}/Runtime/",
            "manifest": f"BodyShells/{shell_dir.name}/Runtime/shell.json",
        })
    if not entries:
        print(f"error: no shell manifests found under {root}")
        return 2
    order = {name: index for index, name in enumerate(PREFERRED_ORDER)}
    entries.sort(key=lambda e: (order.get(e["name"], len(order)),
                                e["name"]))
    default = next((e for e in entries
                    if e["name"] == args.default_shell), entries[0])
    catalog = {
        "schemaVersion": 1,
        "kind": "bodyShellCatalog",
        "defaultShellId": default["id"],
        "note": ("Shells are catalogued from their own manifests "
                 "(Runtime/shell.json, schema v2). No shell is "
                 "referenced from a car/chassis manifest and none "
                 "binds to a chassis; fit is adapted at runtime per "
                 "car. Order is the B-key cycle order."),
        "shells": entries,
    }
    (root / "catalog.json").write_text(json.dumps(catalog, indent=2) + "\n")
    print("CATALOG_OK", json.dumps(
        {"default": default["name"],
         "shells": [e["name"] for e in entries]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
