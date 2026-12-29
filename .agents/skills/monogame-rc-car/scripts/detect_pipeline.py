"""Detect the MonoGame content pipeline and generate registration text."""
import argparse
import json
from pathlib import Path


def detect(root):
    root = Path(root).resolve()
    if root.is_file():
        candidates = [root]
    else:
        candidates = [p for p in root.rglob("*") if p.is_file()
                      and not any(x in {"bin", "obj", ".git", "node_modules", ".agents"}
                                  for x in p.relative_to(root).parts)
                      and (p.suffix == ".mgcb" or p.name == "Content.csproj")]
    mgcb = [p for p in candidates if p.suffix == ".mgcb"]
    projects = [p for p in candidates if p.name == "Content.csproj"]
    return {"mgcb": list(map(str, mgcb)), "content_projects": list(map(str, projects))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True, type=Path, help="Repository or pipeline file")
    args = parser.parse_args()
    if not args.project.exists():
        parser.error(f"--project: path not found: {args.project} "
                     "(expected the MonoGame repository or a Content.csproj/.mgcb file)")
    print(json.dumps(detect(args.project), indent=2))


if __name__ == "__main__":
    main()
