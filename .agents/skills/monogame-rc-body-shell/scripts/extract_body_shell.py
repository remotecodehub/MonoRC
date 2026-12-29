"""Extract a body shell from a full real-car 3D asset for MonoRC.

Run inside Blender:
  blender -b --factory-startup -noaudio --python extract_body_shell.py -- \
    --source /path/to/asset.glb \
    --output /path/to/Content/Assets/BodyShells/<AssetName> \
    --name <AssetName> \
    [--title "..."] [--author "..."] [--source-url "..."] \
    [--license-name "Creative Commons Attribution 4.0"] \
    [--license-url "http://creativecommons.org/licenses/by/4.0/"] \
    [--license-text-file /path/to/license.txt] \
    [--license-output /path/to/Content/Assets/LICENSE] \
    [--decimate-ratio 0.22] [--overhang-compression 0.82] \
    [--height-scale 0.92] [--width-scale 0.96]
    [--collision-radius-scale 0.97] [--collision-restitution 0.25] \
    [--front-axis auto|+y|-y|+z|-z] [--up-axis auto|+z|-y|+y|-z]

Outputs (under --output):
  Source/<name>_Shell.blend     cleaned shell, normalized (wheelbase = 1)
  Runtime/shell.mesh            MRC1 mesh, game axes, front = -Z
  Runtime/shell.png             material atlas (one tile per material)
  Runtime/shell.json            normalized measures, fit + collision capsule
  extraction-report.json        kept/removed object counts by category

The shell is NOT referenced from any car manifest. The game adapts it at
runtime from each car's existing manifest data (wheelbase, wheel pivots,
tire width) plus shell.json.
"""
import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

# Token-aware patterns: substrings such as "rim" in "Trim" or "brake" in
# "Brakelight" must not remove shell parts.  Object names take priority
# over material names for clearly named shell parts (a Civic door with an
# "Interior" material is still a door; its interior faces are stripped
# per-face below), while generic objects (Mesh_N / Object_N) are
# classified by their materials, as the Audi/Yaris assets require.
WHEEL_PATTERN = re.compile(
    r"((?<![a-z])rim(?![a-z])|tyre|(?<![a-z])tire(?![a-z])|tread|"
    r"(?<!steering)(?<![a-z])wheel(?![a-z])|wheelbrake|brake[._]|"
    r"brake[ _-]?(disc|disk|caliper)|"
    r"(?<![a-z])disc(?![a-z])|caliper|rotor|_ap_)", re.I)
INTERIOR_PATTERN = re.compile(
    r"(^int_|^int$|_int_|(?<![a-z])int(?![a-z])|interior|internal|cabin|"
    r"cockpit|cpit|seat|dash|speaker|carpet|(?<![a-z])belt(?![a-z])|"
    r"gauge|radio|pedal|stalk|momo|carrozzeria|alpine|(?<![a-z])nos(?![a-z])|"
    r"n2o|steering|(?<![a-z])steer(?![a-z])|stw|alcantara|lcd|dials|needle|"
    r"window[_ ]?net|gear(?!box)|arrow|intmisc|"
    r"(^|_)sw(_|\.|$)|(^|_)led(_|\.|$))", re.I)
MECHANICAL_PATTERN = re.compile(
    r"((?<![a-z])exh(?![a-z])|exhaust|(?<![a-z])engine(?![a-z])|"
    r"(?<![a-z])motor(?![a-z])|radiator|suspension|chassis|underbody|"
    r"engbay|trunkbay|substructure)", re.I)
REMOVE_PATTERNS = [
    ("wheels_brakes", WHEEL_PATTERN),
    ("interior", INTERIOR_PATTERN),
    ("mechanical", MECHANICAL_PATTERN),
]
# Clearly named exterior parts are kept as objects even when one of
# their materials is interior/mechanical; offending faces are stripped.
SHELL_NAME_PATTERN = re.compile(
    r"(body|bumper|door|hood|bonnet|fender|tailgate|spoiler|wing|"
    r"windshield|windscreen|headlight|taillight|tailight|brakelight|"
    r"grille|mirror|wiper|trunk|roof|quarter|panel|arch|skirt|"
    r"diffuser|splitter|canard|mudflap|badge|plate|glass|window|"
    r"light|lamp|indicator|reflector|chrome|paint|trim|"
    r"external|carpaint)", re.I)
# ext_radiator is visible through the front grille: keep it as shell trim.
KEEP_NAMES = {"LEFT_MIRROR", "RIGHT_MIRROR", "ext_radiator"}
DROP_NAMES = {"MIDDLE_MIRROR", "222", "vs_logo", "stw"}
DROP_PREFIXES = ("su",)


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(prog="extract_body_shell")
    p.add_argument("--source", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--title", default="")
    p.add_argument("--author", default="")
    p.add_argument("--source-url", default="")
    p.add_argument("--license-name", default="")
    p.add_argument("--license-url", default="")
    p.add_argument("--license-text-file", default="")
    p.add_argument("--license-output", default="")
    p.add_argument("--decimate-ratio", type=float, default=0.22)
    p.add_argument("--overhang-compression", type=float, default=0.82)
    p.add_argument("--height-scale", type=float, default=0.92)
    p.add_argument("--width-scale", type=float, default=0.96)
    p.add_argument("--mount-height-m", type=float, default=0.012)
    p.add_argument("--collision-radius-scale", type=float, default=0.97)
    p.add_argument("--collision-restitution", type=float, default=0.25)
    p.add_argument("--front-axis", default="auto",
                   choices=["auto", "+x", "-x", "+y", "-y", "+z", "-z"],
                   help="source axis pointing to the car front")
    p.add_argument("--up-axis", default="auto",
                   choices=["auto", "+x", "-x", "+y", "-y", "+z", "-z"],
                   help="source axis pointing up")
    args = p.parse_args(argv)
    problems = []
    source = Path(args.source).expanduser()
    if not source.is_file():
        problems.append(f"--source: file not found: {source}")
    elif source.suffix.lower() not in {".glb", ".gltf", ".fbx", ".obj", ".blend"}:
        problems.append(f"--source: unsupported extension {source.suffix!r} "
                        "(expected .glb/.gltf/.fbx/.obj/.blend)")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.name):
        problems.append(f"--name: expected [A-Za-z0-9_-]+, got {args.name!r}")
    for field, low, high in (("decimate_ratio", 0.01, 1.0),
                             ("overhang_compression", 0.3, 1.0),
                             ("height_scale", 0.3, 1.5),
                             ("width_scale", 0.3, 1.5),
                             ("mount_height_m", 0.0, 0.1),
                             ("collision_radius_scale", 0.5, 1.0),
                             ("collision_restitution", 0.0, 1.0)):
        value = getattr(args, field)
        if not low <= value <= high:
            problems.append(f"--{field.replace('_', '-')}: {value} out of "
                            f"range [{low}, {high}]")
    if args.license_text_file and not Path(args.license_text_file).is_file():
        problems.append("--license-text-file: file not found: "
                        f"{args.license_text_file}")
    if problems:
        for problem in problems:
            print("error:", problem)
        raise SystemExit(2)
    args.source = str(source)
    args.output = str(Path(args.output).expanduser())
    return args


def import_source(path):
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    ext = Path(path).suffix.lower()
    if ext in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".blend":
        with bpy.data.libraries.load(path) as (src, dst):
            dst.objects = list(src.objects)
        for obj in dst.objects:
            if obj:
                bpy.context.scene.collection.objects.link(obj)



TEXTURE_EXTS = {".png", ".jpg", ".jpeg", ".tga", ".bmp", ".webp"}
TEXTURE_INDEX = {}


def _norm_stem(name):
    stem = Path(name).stem.lower()
    stem = re.sub(r"\.\d{3}$", "", stem)
    return re.sub(r"[^a-z0-9]+", "", stem)


def texture_index(source_path):
    """Index image files shipped next to the source asset.

    Sketchfab FBX exports routinely reference textures by paths that do
    not exist in the download (a Windows Downloads folder, ``source/``
    instead of ``textures/``, .dds names for .png files).  The real
    files sit in ``textures/`` next to (or one level above) the model,
    so index those folders by normalized stem for forced loading.
    """
    source = Path(source_path)
    # Only this asset's own folders: the model folder itself and a
    # textures/ folder beside it or one level up.  Never scan sibling
    # assets (~/Cars holds every download).
    index = {}
    folders = [(source.parent, False),
               (source.parent / "textures", True),
               (source.parent.parent / "textures", True)]
    for root, recursive in folders:
        if not root.is_dir():
            continue
        paths = sorted(root.rglob("*")) if recursive else \
            sorted(root.glob("*"))
        for path in paths:
            if path.is_file() and path.suffix.lower() in TEXTURE_EXTS:
                index.setdefault(_norm_stem(path.name), []).append(path)
    return index


_TEXTURE_ALIASES = {"lightsk": "lights", "bbslogo": "bbslogo"}


def force_load_textures(source_path):
    """Force-load every referenced texture that failed to import.

    For each image datablock with no pixels (missing file), find the
    shipped file by normalized stem (extension-insensitive, so a
    referenced ``trim_d.dds`` loads ``textures/trim_d.png``), load it
    and rewire the nodes.  Returns a report dict.
    """
    global TEXTURE_INDEX
    TEXTURE_INDEX = texture_index(source_path)
    loaded, missing = [], []
    for image in list(bpy.data.images):
        if image.size[0] > 0 and image.size[1] > 0:
            continue
        keys = [_norm_stem(image.filepath or image.name),
                _norm_stem(image.name)]
        candidates = []
        for key in keys:
            candidates += TEXTURE_INDEX.get(key, [])
            alias = _TEXTURE_ALIASES.get(key)
            if alias:
                candidates += TEXTURE_INDEX.get(alias, [])
        if not candidates:
            missing.append(image.name)
            continue
        try:
            new_image = bpy.data.images.load(str(candidates[0]),
                                             check_existing=False)
        except Exception:
            missing.append(image.name)
            continue
        for mat in bpy.data.materials:
            if not mat.use_nodes:
                continue
            for node in mat.node_tree.nodes:
                if node.type == "TEX_IMAGE" and node.image == image:
                    node.image = new_image
        loaded.append({"referenced": image.name,
                       "loaded": str(candidates[0]),
                       "size": list(new_image.size)})
    return {"forced_loaded": loaded, "still_missing": missing,
            "indexed_files": sum(len(v) for v in TEXTURE_INDEX.values())}


def _texture_score(name):
    """Score an image name as a diffuse/base-color map (higher better).

    FBX materials carry diffuse+normal+metal+emissive nodes; the node
    wired to Base Color is sometimes a detail/normal map while the
    real diffuse (``carskin_d``, ``trim_d``) sits on another input.
    """
    lowered = name.lower()
    stem = re.sub(r"\.\d{3}$", "", Path(lowered).stem)
    bad = ("normal", "_nm", "rough", "metal", "mixed_ao", "_ao",
           "mask", "emissive", "specular", "detail", "height",
           "displacement", "opacity")
    if any(token in stem for token in bad):
        return -100
    if re.search(r"(_n|_m|_e|_r)$", stem):
        return -100
    score = 0
    good = ("diffuse", "base_color", "basecolor", "albedo", "color",
            "carskin", "paint", "trim", "lights", "plate", "grill",
            "license", "number", "logo", "sticker", "headlight",
            "taillight", "carbon", "skin")
    for token in good:
        if token in stem:
            score += 10
    if re.search(r"_d$", stem):
        score += 20
    return score


def _material_texture_file(mat_name):
    """Texture file shipped for a material that imported with no
    texture nodes at all (AE86 FBX: Trim2 -> Trim2_diffuse.jpg,
    LicensePlate -> LicensePlate_Color.jpg)."""
    key = _norm_stem(mat_name or "")
    if not key:
        return None
    best, best_score = None, -100
    for stem, paths in TEXTURE_INDEX.items():
        if not stem.startswith(key):
            continue
        score = _texture_score(paths[0].name)
        if score > best_score:
            best, best_score = paths[0], score
    return best if best_score > -100 else None


def world_bounds(obj):
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return [(min(p[i] for p in pts), max(p[i] for p in pts)) for i in range(3)]


def material_category(name):
    """Category of a material name, or None for shell materials."""
    if not name:
        return None
    lowered = name.lower()
    # Brake lights / headlights are shell trim, not brakes.
    if "brakelight" in lowered or "brake_light" in lowered:
        return None
    for category, pattern in REMOVE_PATTERNS:
        if pattern.search(name):
            return category
    return None


def classify(obj):
    if obj.name in KEEP_NAMES:
        return None
    if obj.name in DROP_NAMES or obj.name.startswith(DROP_PREFIXES):
        return "interior"
    # A named exterior part stays even if a material is interior or
    # mechanical (its offending faces are stripped later).  The one
    # exception is a wheel/brake name, which always wins.
    if WHEEL_PATTERN.search(obj.name):
        return "wheels_brakes"
    # Interior/mechanical names win over shell words in the same name
    # (DOOR_L_INT, TRUNKBAY, ENGBAY, FK8.Steer).
    if INTERIOR_PATTERN.search(obj.name):
        return "interior"
    if MECHANICAL_PATTERN.search(obj.name):
        return "mechanical"
    if SHELL_NAME_PATTERN.search(obj.name):
        # ...unless every material is removable (e.g. a trunk interior
        # panel or a dashboard warning light named like shell trim).
        mats = [m.name for m in obj.data.materials if m]
        categories = [material_category(m) for m in mats]
        if mats and all(categories):
            return categories[0]
        return None
    for category, pattern in REMOVE_PATTERNS:
        if pattern.search(obj.name):
            return category
    mats = [m.name for m in obj.data.materials if m]
    categories = [material_category(m) for m in mats]
    categories = [c for c in categories if c]
    if categories:
        # Generic object: remove when every material is removable, or
        # when a removable material dominates the face count.
        if len(categories) == len(mats):
            return categories[0]
        counts = {}
        for poly in obj.data.polygons:
            mat = obj.data.materials[poly.material_index] \
                if poly.material_index < len(obj.data.materials) else None
            cat = material_category(mat.name if mat else None)
            if cat:
                counts[cat] = counts.get(cat, 0) + 1
        total = max(1, len(obj.data.polygons))
        for cat, count in counts.items():
            if count / total > 0.6:
                return cat
    return None


def material_color_and_image(mat, paint_overrides=None):
    """Return (color, image, origin) for one material.

    origin is "source-texture" (a diffuse map shipped with the asset,
    force-loaded when the import path was broken), "source-color"
    (meaningful material color from the source, e.g. Torino MTL), or
    "manual-reproduction" (no texture and only a placeholder color in
    the source -- Civic FK8 OBJ has no MTL at all -- so the color is
    reproduced from the material's semantic name, matching the
    original model: championship-white paint, red Type R accents,
    black gloss/matt trim, carbon, dark glass, red tail lights...).
    """
    if paint_overrides and mat is not None and mat.name in paint_overrides:
        return paint_overrides[mat.name], None, "manual-reproduction"
    color = (0.5, 0.5, 0.5, 1.0)
    image = None
    if mat and mat.use_nodes:
        tex_nodes = []
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                color = tuple(node.inputs["Base Color"].default_value)
            if node.type == "TEX_IMAGE" and node.image is not None \
                    and node.image.size[0] > 0:
                tex_nodes.append(node.image)
        if tex_nodes:
            image = max(tex_nodes,
                        key=lambda im: _texture_score(im.name))
            if _texture_score(image.name) <= -100:
                image = None
    if image is None and mat is not None:
        path = _material_texture_file(mat.name)
        if path is not None:
            try:
                image = bpy.data.images.load(str(path),
                                             check_existing=False)
            except Exception:
                image = None
    if image is not None:
        return color, image, "source-texture"
    name = (mat.name if mat else "").lower()
    placeholder = all(abs(c - 0.8) < 0.01 for c in color[:3])
    semantic = [
        ("brakelight", (0.55, 0.01, 0.01, 1.0)),
        ("taillight", (0.55, 0.01, 0.01, 1.0)),
        ("tailight", (0.55, 0.01, 0.01, 1.0)),
        ("lampred", (0.55, 0.01, 0.01, 1.0)),
        ("signal", (0.85, 0.32, 0.02, 1.0)),
        ("indicator", (0.85, 0.32, 0.02, 1.0)),
        ("lamporange", (0.85, 0.32, 0.02, 1.0)),
        ("orangeglass", (0.85, 0.32, 0.02, 1.0)),
        ("redglass", (0.45, 0.02, 0.02, 1.0)),
        ("runninglight", (0.9, 0.9, 0.85, 1.0)),
        ("reverselight", (0.9, 0.9, 0.88, 1.0)),
        ("reverse", (0.9, 0.9, 0.88, 1.0)),
        ("engine", (0.05, 0.05, 0.055, 1.0)),
        ("interior", (0.03, 0.03, 0.035, 1.0)),
        ("headlight", (0.82, 0.86, 0.9, 1.0)),
        ("highbeam", (0.9, 0.92, 0.95, 1.0)),
        ("lampwhite", (0.88, 0.88, 0.85, 1.0)),
        ("clearglass", (0.75, 0.8, 0.85, 1.0)),
        ("windshield", (0.03, 0.05, 0.07, 1.0)),
        ("window", (0.03, 0.05, 0.07, 1.0)),
        ("glass", (0.04, 0.06, 0.08, 1.0)),
        ("carbon", (0.015, 0.015, 0.018, 1.0)),
        ("grille", (0.02, 0.02, 0.02, 1.0)),
        ("blackgloss", (0.01, 0.01, 0.012, 1.0)),
        ("blackmatt", (0.025, 0.025, 0.025, 1.0)),
        ("redgloss", (0.5, 0.005, 0.005, 1.0)),
        ("badge", (0.5, 0.005, 0.005, 1.0)),
        ("chrome", (0.75, 0.78, 0.82, 1.0)),
        ("mirror", (0.8, 0.85, 0.9, 1.0)),
        ("reflector", (0.6, 0.05, 0.05, 1.0)),
        ("brown", (0.16, 0.07, 0.03, 1.0)),
        ("gray", (0.18, 0.18, 0.19, 1.0)),
        ("grey", (0.18, 0.18, 0.19, 1.0)),
        ("trueno", (0.05, 0.05, 0.05, 1.0)),
        ("glossy", (0.02, 0.02, 0.02, 1.0)),
        ("smooth_plastic", (0.03, 0.03, 0.03, 1.0)),
        ("metal", (0.05, 0.05, 0.05, 1.0)),
        ("black", (0.01, 0.01, 0.01, 1.0)),
        ("plastics", (0.02, 0.02, 0.02, 1.0)),
        ("red", (0.5, 0.005, 0.005, 1.0)),
        ("paint", (0.92, 0.92, 0.9, 1.0)),
        ("plate", (0.9, 0.9, 0.88, 1.0)),
    ]
    if name == "win":
        return (0.03, 0.05, 0.07, 1.0), None, "manual-reproduction"
    for key, value in semantic:
        if key in name:
            if placeholder or key in ("glass", "window", "windshield",
                                      "carbon", "grille"):
                return value, None, "manual-reproduction"
            break
    return color, None, "source-color"


def build_atlas(materials, path, tile=256, cols=8, paint_overrides=None):
    rows = math.ceil(len(materials) / cols)
    width, height = cols * tile, rows * tile
    atlas = np.zeros((height, width, 4), np.float32)
    atlas[..., 3] = 1.0
    tiles = {}
    origins = {}
    for index, mat in enumerate(materials):
        col, row = index % cols, index // cols  # row from bottom (UV space)
        tiles[mat.name if mat else ""] = (col, row)
        color, image, origin = material_color_and_image(mat, paint_overrides)
        origins[mat.name if mat else ""] = {
            "textureOrigin": origin,
            "textureImage": image.name if image is not None else None,
        }
        y0, x0 = row * tile, col * tile
        # Material base colors are linear; the atlas is an sRGB texture.
        srgb = tuple(min(1.0, max(0.0, c)) ** (1.0 / 2.2) for c in color[:3]) + (1.0,)
        atlas[y0:y0 + tile, x0:x0 + tile] = srgb
        if image is not None and image.size[0] > 0 and image.size[1] > 0:
            iw, ih = image.size
            pixels = np.empty(iw * ih * 4, np.float32)
            image.pixels.foreach_get(pixels)
            src = pixels.reshape(ih, iw, 4)
            yi = (np.arange(tile) * ih // tile)
            xi = (np.arange(tile) * iw // tile)
            atlas[y0:y0 + tile, x0:x0 + tile] = src[yi][:, xi]
            atlas[y0:y0 + tile, x0:x0 + tile, 3] = 1.0
        elif origin == "manual-reproduction":
            # Procedural detail for reproduced materials whose flat
            # color would read as untextured: carbon weave, grille mesh.
            mat_name = (mat.name if mat else "").lower()
            yy, xx = np.mgrid[0:tile, 0:tile]
            if "carbon" in mat_name:
                weave = ((xx // 6) + (yy // 6)) % 2
                shade = np.where(weave, 0.10, 0.03).astype(np.float32)
                atlas[y0:y0 + tile, x0:x0 + tile, 0] = shade
                atlas[y0:y0 + tile, x0:x0 + tile, 1] = shade
                atlas[y0:y0 + tile, x0:x0 + tile, 2] = shade * 1.2
            elif "grille" in mat_name:
                mesh = ((xx % 10 < 3) | (yy % 10 < 3))
                shade = np.where(mesh, 0.16, 0.02).astype(np.float32)
                atlas[y0:y0 + tile, x0:x0 + tile, 0] = shade
                atlas[y0:y0 + tile, x0:x0 + tile, 1] = shade
                atlas[y0:y0 + tile, x0:x0 + tile, 2] = shade
    img = bpy.data.images.new("shell_atlas", width, height, alpha=True)
    img.pixels.foreach_set(atlas.ravel())
    img.filepath_raw = str(path)
    img.file_format = "PNG"
    img.save()
    return tiles, cols, rows, origins


FRONT_MARKER = re.compile(
    r"(headlight|headlamp|front|grille|engine|hood|bonnet|orangeglass)",
    re.I)
REAR_MARKER = re.compile(
    r"(taillight|tailight|brakelight|redglass|tailgate|trunk|spoiler|"
    r"(?<![a-z])rear(?![a-z])|backseat)", re.I)
AXIS_INDEX = {"x": 0, "y": 1, "z": 2}


def parse_signed_axis(spec):
    return (1 if spec[0] == "+" else -1), AXIS_INDEX[spec[1]]


def overall_bounds(meshes):
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for obj in meshes:
        for corner in obj.bound_box:
            point = obj.matrix_world @ Vector(corner)
            for i in range(3):
                lo[i] = min(lo[i], point[i])
                hi[i] = max(hi[i], point[i])
    return lo, hi


def is_outlier(obj, extents):
    """No-material placeholder geometry (e.g. a unit icosphere)."""
    if [m for m in obj.data.materials if m]:
        return False
    bounds = world_bounds(obj)
    dims = [bounds[i][1] - bounds[i][0] for i in range(3)]
    return sum(1 for i in range(3) if dims[i] > 0.55 * extents[i]) >= 2


def detect_frame(meshes, args):
    """Source coordinate frame: which axis is width/longitudinal/up,
    which way is front and up.  Assets arrive in every convention
    (front -Y, front +Y, Torino wagon front -Z with up -Y), so this is
    measured, with --front-axis/--up-axis overrides."""
    lo, hi = overall_bounds(meshes)
    extents = [hi[i] - lo[i] for i in range(3)]
    long_axis = max(range(3), key=lambda i: extents[i])
    front_sign = None
    if args.front_axis != "auto":
        front_sign, long_axis = parse_signed_axis(args.front_axis)
    up_axis = up_sign = None
    if args.up_axis != "auto":
        up_sign, up_axis = parse_signed_axis(args.up_axis)
        if up_axis == long_axis:
            print("error: --up-axis and --front-axis use the same axis")
            raise SystemExit(2)
    if up_axis is None:
        up_axis = min((i for i in range(3) if i != long_axis),
                      key=lambda i: extents[i])
    width_axis = next(i for i in range(3)
                      if i not in (long_axis, up_axis))
    if front_sign is None:
        front_sum = rear_sum = 0.0
        front_count = rear_count = 0
        for obj in meshes:
            mats = [m.name if m else "" for m in obj.data.materials]
            name_front = bool(FRONT_MARKER.search(obj.name))
            name_rear = bool(REAR_MARKER.search(obj.name))
            matrix = obj.matrix_world
            for poly in obj.data.polygons:
                mat = mats[poly.material_index] \
                    if poly.material_index < len(mats) else ""
                is_front = name_front or bool(FRONT_MARKER.search(mat))
                is_rear = name_rear or bool(REAR_MARKER.search(mat))
                if is_front == is_rear:
                    continue
                centre = matrix @ poly.center
                if is_front:
                    front_sum += centre[long_axis]
                    front_count += 1
                else:
                    rear_sum += centre[long_axis]
                    rear_count += 1
        centre_long = (lo[long_axis] + hi[long_axis]) / 2
        if front_count and rear_count:
            front_sign = 1 if front_sum / front_count > \
                rear_sum / rear_count else -1
        elif front_count:
            front_sign = 1 if front_sum / front_count > centre_long else -1
        elif rear_count:
            front_sign = -1 if rear_sum / rear_count > centre_long else 1
        else:
            front_sign = -1
    if up_sign is None and up_axis == 2:
        # Blender imports are Z-up by convention; the slice heuristic
        # below is only for assets whose up axis is not Z (Torino OBJ).
        up_sign = 1
    if up_sign is None:
        # The roof slice is narrower/shorter than the ground slice.
        points = []
        for obj in meshes:
            matrix = obj.matrix_world
            verts = obj.data.vertices
            step = max(1, len(verts) // 20000)
            for vertex in list(verts)[::step]:
                points.append(matrix @ vertex.co)
        extent_up = extents[up_axis]
        areas = {}
        for sign in (1, -1):
            extreme = hi[up_axis] if sign > 0 else lo[up_axis]
            band = [pt for pt in points
                    if sign * (pt[up_axis] - extreme) >= -0.08 * extent_up]
            if band:
                areas[sign] = (
                    (max(pt[width_axis] for pt in band)
                     - min(pt[width_axis] for pt in band))
                    * (max(pt[long_axis] for pt in band)
                       - min(pt[long_axis] for pt in band)))
        up_sign = min(areas, key=areas.get) if areas else 1
    # Width sign chosen so the mapping is a rotation, never a mirror
    # (livery text must not flip).
    perm = [width_axis, long_axis, up_axis]
    inversions = sum(1 for i in range(3) for j in range(i + 1, 3)
                     if perm[i] > perm[j])
    perm_sign = -1 if inversions % 2 else 1
    width_sign = perm_sign * front_sign * up_sign
    return {
        "width_axis": width_axis, "long_axis": long_axis,
        "up_axis": up_axis, "width_sign": width_sign,
        "front_sign": front_sign, "up_sign": up_sign,
        "bounds": [lo, hi], "extents": extents,
    }


def frame_coords(frame, point):
    """Signed (width, longitudinal-front, up) source coordinates."""
    return (frame["width_sign"] * point[frame["width_axis"]],
            frame["front_sign"] * point[frame["long_axis"]],
            frame["up_sign"] * point[frame["up_axis"]])


def geometric_wheels(kept, frame):
    """Unnamed wheel objects (Yaris external_dynamic corners): four
    low, symmetric corner clusters.  Returns [] unless the pattern is
    unambiguous, so fenders/doors/mirrors are never taken."""
    lo, hi = frame["bounds"]
    corners = [frame_coords(frame, Vector((x, y, z)))
               for x in (lo[0], hi[0]) for y in (lo[1], hi[1])
               for z in (lo[2], hi[2])]
    w_lo = min(c[0] for c in corners); w_hi = max(c[0] for c in corners)
    l_lo = min(c[1] for c in corners); l_hi = max(c[1] for c in corners)
    u_lo = min(c[2] for c in corners); u_hi = max(c[2] for c in corners)
    width_ext = w_hi - w_lo; long_ext = l_hi - l_lo; up_ext = u_hi - u_lo
    half_w = width_ext / 2
    candidates = []
    for obj in kept:
        pts = [frame_coords(frame, obj.matrix_world @ Vector(c))
               for c in obj.bound_box]
        dims = [max(pt[i] for pt in pts) - min(pt[i] for pt in pts)
                for i in range(3)]
        centre = [(max(pt[i] for pt in pts) + min(pt[i] for pt in pts)) / 2
                  for i in range(3)]
        bottom = min(pt[2] for pt in pts)
        top = max(pt[2] for pt in pts)
        if (0.52 * half_w < abs(centre[0]) < 1.1 * half_w
                and dims[0] < 0.28 * width_ext
                and 0.08 * long_ext < dims[1] < 0.24 * long_ext
                and 0.28 * up_ext < dims[2] < 0.75 * up_ext
                and bottom < u_lo + 0.15 * up_ext
                and top < u_lo + 0.62 * up_ext
                and len(obj.data.polygons) > 100):
            candidates.append((obj, centre))
    if len(candidates) < 3:
        return []
    signs = {1 if centre[0] > 0 else -1 for _, centre in candidates}
    longs = sorted(centre[1] for _, centre in candidates)
    if len(signs) < 2 or longs[-1] - longs[0] < 0.25 * long_ext:
        return []
    return [obj for obj, _ in candidates]


def strip_faces(obj, frame, wheel_cylinders, mixed):
    """Delete interior/mechanical/wheel faces inside a kept object
    (Civic door interior material, Torino single-object tire/interior,
    chrome rims inside the tire cylinders of a mixed object)."""
    import bmesh
    mats = [m.name if m else None for m in obj.data.materials]
    categories = [material_category(m) for m in mats]
    if not any(categories) and not (mixed and wheel_cylinders):
        return {}
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    matrix = obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    doomed = []
    counts = {}
    for face in bm.faces:
        category = categories[face.material_index] \
            if face.material_index < len(categories) else None
        if category is None and mixed and wheel_cylinders:
            mat = (mats[face.material_index] or "").lower() \
                if face.material_index < len(mats) else ""
            if any(key in mat for key in
                   ("chrome", "black", "metal", "material__")):
                centre = frame_coords(
                    frame, matrix @ face.calc_center_median())
                for cyl_l, cyl_u, radius, min_w in wheel_cylinders:
                    if (abs(centre[0]) > min_w
                            and (centre[1] - cyl_l) ** 2
                            + (centre[2] - cyl_u) ** 2 < (0.99 * radius) ** 2):
                        category = "wheels_brakes"
                        break
        if category:
            doomed.append(face)
            counts[category] = counts.get(category, 0) + 1
    if doomed:
        bmesh.ops.delete(bm, geom=doomed, context="FACES_ONLY")
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()
    return counts



def main():
    args = parse_args()
    out = Path(args.output)
    (out / "Source").mkdir(parents=True, exist_ok=True)
    (out / "Runtime").mkdir(parents=True, exist_ok=True)
    import_source(args.source)
    texture_force_load = force_load_textures(args.source)

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    report = {"source": args.source, "name": args.name,
              "objects_total": len(meshes),
              "polygons_total": sum(len(o.data.polygons) for o in meshes),
              "removed": {}, "kept_objects": 0, "kept_polygons": 0,
              "stripped_faces": {}, "texture_force_load": texture_force_load}
    lo, hi = overall_bounds(meshes)
    extents = [hi[i] - lo[i] for i in range(3)]
    outliers = [o for o in meshes if is_outlier(o, extents)]
    real_meshes = [o for o in meshes if o not in outliers]
    frame = detect_frame(real_meshes, args)
    axis_name = "xyz"
    report["source_frame"] = {
        "widthAxis": ("+" if frame["width_sign"] > 0 else "-")
        + axis_name[frame["width_axis"]],
        "frontAxis": ("+" if frame["front_sign"] > 0 else "-")
        + axis_name[frame["long_axis"]],
        "upAxis": ("+" if frame["up_sign"] > 0 else "-")
        + axis_name[frame["up_axis"]],
    }

    def record_removed(obj, category):
        entry = report["removed"].setdefault(
            category, {"objects": 0, "polygons": 0, "names": []})
        entry["objects"] += 1
        entry["polygons"] += len(obj.data.polygons)
        entry["names"].append(obj.name)

    for obj in outliers:
        record_removed(obj, "non_shell")
    kept = []
    removed = list(outliers)
    wheel_vertices = []  # frame coords (width, front, up)
    mixed_objects = set()
    for obj in real_meshes:
        category = classify(obj)
        if category is None:
            kept.append(obj)
            # Wheel faces inside a kept mixed object (Torino tire
            # material) still locate the axles.
            mats = [m.name if m else None for m in obj.data.materials]
            wheel_mats = {i for i, m in enumerate(mats)
                          if material_category(m) == "wheels_brakes"}
            if wheel_mats:
                mixed_objects.add(obj.name)
                matrix = obj.matrix_world
                seen = set()
                for poly in obj.data.polygons:
                    if poly.material_index in wheel_mats:
                        for v in poly.vertices:
                            if v not in seen:
                                seen.add(v)
                                wheel_vertices.append(frame_coords(
                                    frame, matrix @ obj.data.vertices[v].co))
            continue
        removed.append(obj)
        record_removed(obj, category)
        if category == "wheels_brakes":
            matrix = obj.matrix_world
            wheel_vertices.extend(
                frame_coords(frame, matrix @ v.co)
                for v in obj.data.vertices)
    # Unnamed corner wheel objects (geometric pattern, unambiguous only).
    geo_wheels = geometric_wheels(kept, frame)
    if geo_wheels:
        report["geometric_wheels"] = [o.name for o in geo_wheels]
        for obj in geo_wheels:
            kept.remove(obj)
            removed.append(obj)
            record_removed(obj, "wheels_brakes")
            matrix = obj.matrix_world
            wheel_vertices.extend(
                frame_coords(frame, matrix @ v.co)
                for v in obj.data.vertices)
    if not kept:
        print("error: classification removed every object; nothing to extract")
        raise SystemExit(2)

    # Axles from the removed wheels: 1-D 2-means on the longitudinal
    # frame coordinate (front cluster = larger front coordinate).
    if len(wheel_vertices) >= 8:
        longs = [v[1] for v in wheel_vertices]
        lo_l, hi_l = min(longs), max(longs)
        c0, c1 = lo_l + (hi_l - lo_l) * 0.25, lo_l + (hi_l - lo_l) * 0.75
        for _ in range(50):
            g0 = [y for y in longs if abs(y - c0) <= abs(y - c1)]
            g1 = [y for y in longs if abs(y - c0) > abs(y - c1)]
            if not g0 or not g1:
                break
            n0, n1 = sum(g0) / len(g0), sum(g1) / len(g1)
            if abs(n0 - c0) < 1e-6 and abs(n1 - c1) < 1e-6:
                c0, c1 = n0, n1
                break
            c0, c1 = n0, n1
        rear_l, front_l = min(c0, c1), max(c0, c1)
        ground_u = min(v[2] for v in wheel_vertices)
        # Wheel cylinders for stripping rims inside mixed objects.
        wheel_cylinders = []
        half_w = max(abs(v[0]) for v in wheel_vertices)
        for centre_l in (front_l, rear_l):
            cluster = [v for v in wheel_vertices
                       if abs(v[1] - centre_l) <= abs(
                           v[1] - (rear_l if centre_l == front_l
                                   else front_l))]
            if cluster:
                radius = max(
                    (max(v[1] for v in cluster)
                     - min(v[1] for v in cluster)) / 2,
                    (max(v[2] for v in cluster)
                     - min(v[2] for v in cluster)) / 2)
                centre_u = ground_u + radius
                wheel_cylinders.append(
                    (centre_l, centre_u, radius, 0.42 * half_w))
    else:
        bounds = [world_bounds(o) for o in kept]
        pts = [frame_coords(frame, Vector((x, y, z)))
               for b in bounds for x in b[0] for y in b[1] for z in b[2]]
        front_l = max(pt[1] for pt in pts) - 0.2
        rear_l = min(pt[1] for pt in pts) + 0.2
        ground_u = min(pt[2] for pt in pts)
        wheel_cylinders = []
    wheelbase = front_l - rear_l
    center_l = (front_l + rear_l) / 2
    if wheelbase <= 0:
        print("error: could not measure a positive wheelbase")
        raise SystemExit(2)
    report["source_wheelbase"] = wheelbase
    report["source_front_axle"] = front_l
    report["source_rear_axle"] = rear_l
    report["source_ground"] = ground_u
    # Legacy keys (front axle in source Y for -Y-front assets).
    report["source_front_axle_y"] = frame["front_sign"] * front_l
    report["source_rear_axle_y"] = frame["front_sign"] * rear_l
    report["source_ground_z"] = frame["up_sign"] * ground_u

    # Strip interior/mechanical/wheel faces inside kept objects.
    for obj in kept:
        counts = strip_faces(obj, frame, wheel_cylinders,
                             obj.name in mixed_objects)
        for category, count in counts.items():
            report["stripped_faces"][category] = \
                report["stripped_faces"].get(category, 0) + count
    kept = [o for o in kept if len(o.data.polygons) > 0]
    if not kept:
        print("error: face stripping removed every polygon")
        raise SystemExit(2)
    for obj in removed:
        bpy.data.objects.remove(obj, do_unlink=True)
    report["kept_objects"] = len(kept)
    report["kept_polygons"] = sum(len(o.data.polygons) for o in kept)

    # Bake normalization into vertices: front +Y, centre between
    # axles, ground z=0, wheelbase = 1, overhangs compressed piecewise
    # so arches stay on the axles.  Rotation only, never a mirror.
    half = 0.5
    for obj in kept:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        matrix = obj.matrix_world.copy()
        for vertex in obj.data.vertices:
            w, l, u = frame_coords(frame, matrix @ vertex.co)
            x = w / wheelbase * args.width_scale
            y = (l - center_l) / wheelbase
            if y > half:
                y = half + (y - half) * args.overhang_compression
            elif y < -half:
                y = -half + (y + half) * args.overhang_compression
            z = (u - ground_u) / wheelbase * args.height_scale
            vertex.co = (x, y, z)
        obj.matrix_world.identity()
        obj.data.update()

    bpy.ops.object.select_all(action="DESELECT")
    for obj in kept:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = kept[0]
    bpy.ops.object.join()
    shell = bpy.context.view_layer.objects.active
    shell.name = args.name + "_Shell"

    if args.decimate_ratio < 1.0:
        modifier = shell.modifiers.new("decimate", "DECIMATE")
        modifier.ratio = args.decimate_ratio
        bpy.context.view_layer.objects.active = shell
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    report["final_polygons"] = len(shell.data.polygons)

    bounds = world_bounds(shell)
    dims = [bounds[i][1] - bounds[i][0] for i in range(3)]
    report["normalized_bounds"] = bounds
    report["normalized_dimensions"] = {
        "width": dims[0], "length": dims[1], "height": dims[2]}

    materials = [m for m in shell.data.materials]
    tiles, cols, rows, atlas_origins = build_atlas(
        materials, out / "Runtime" / "shell.png")
    report["atlas_origins"] = atlas_origins
    report["atlas_materials"] = [m.name if m else None for m in materials]

    mesh = shell.data
    mesh.calc_loop_triangles()
    uv_layer = mesh.uv_layers.active
    vertices = []
    for tri in mesh.loop_triangles:
        mat = materials[tri.material_index] if tri.material_index < len(
            materials) else None
        col, row = tiles[mat.name if mat else ""]
        for loop_index in tri.loops:
            loop = mesh.loops[loop_index]
            pos = mesh.vertices[loop.vertex_index].co
            normal = loop.normal
            uv = uv_layer.data[loop_index].uv if uv_layer else (0.5, 0.5)
            u = (col + 0.02 + (uv[0] % 1.0) * 0.96) / cols
            v = (row + 0.02 + (uv[1] % 1.0) * 0.96) / rows
            # Blender source axes (x width, y front, z up) -> game axes
            # (x width, y up, z back): front ends at -Z like the cars.
            vertices.append((pos.x, pos.z, -pos.y,
                             normal.x, normal.z, -normal.y,
                             u, 1.0 - v))
    vertices = np.array(vertices, dtype="<f4")
    indices = np.arange(len(vertices), dtype="<u4")
    with (out / "Runtime" / "shell.mesh").open("wb") as stream:
        stream.write(struct.pack("<4sII", b"MRC1", len(vertices), len(indices)))
        stream.write(vertices.tobytes())
        stream.write(indices.tobytes())
    report["runtime_vertices"] = int(len(vertices))
    report["runtime_triangles"] = int(len(vertices) // 3)

    # Ground-plane capsule derived from the normalized shell bounds:
    # radius from half width, segment along the longitudinal axis so
    # segment + radius spans the shell length, centre offset toward
    # the nose (Blender front is +Y; game forward offset is +Y here
    # and BodyShell.cs maps it onto the car's forward axis).
    collision_radius = dims[0] / 2 * args.collision_radius_scale
    collision = {
        "type": "capsule",
        "space": "normalized shell (wheelbase = 1, front +Y, ground z=0)",
        "radiusNormalized": collision_radius,
        "segmentHalfLengthNormalized": max(
            0.0, dims[1] / 2 - collision_radius),
        "centerForwardOffsetNormalized": (bounds[1][0] + bounds[1][1]) / 2,
        "centerSideOffsetNormalized": (bounds[0][0] + bounds[0][1]) / 2,
        "heightNormalized": dims[2],
        "restitution": args.collision_restitution,
        "source": "measured normalized shell bounds",
    }
    report["collision"] = collision
    # Shell manifest (schema v2): the shell's OWN manifest.  It is not
    # referenced from any car/chassis manifest and binds to no chassis;
    # the game catalogues shells from these manifests and adapts the
    # fit at runtime from each car's existing manifest data.  The
    # livery block prepares a future livery implementation: source UVs
    # are preserved inside the material atlas tiles.
    shell_id = re.sub(r"(?<!^)(?=[A-Z])", "-", args.name).lower()
    shell_id = re.sub(r"[^a-z0-9]+", "-", shell_id).strip("-")
    material_entries = []
    for mat in materials:
        name = mat.name if mat else ""
        col, row = tiles[name]
        material_entries.append({
            "name": name,
            "atlasTile": [col, row],
            "uvPreserved": True,
            **atlas_origins.get(name, {}),
        })
    shell_json = {
        "schemaVersion": 2,
        "kind": "bodyShell",
        "id": shell_id,
        "name": args.name,
        "displayName": args.title or args.name,
        "title": args.title,
        "author": args.author,
        "sourceUrl": args.source_url,
        "license": args.license_name,
        "licenseUrl": args.license_url,
        "modified": True,
        "attribution": {
            "title": args.title,
            "author": args.author,
            "sourceUrl": args.source_url,
            "license": args.license_name,
            "licenseUrl": args.license_url,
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
            "sourceBlend": f"Source/{args.name}_Shell.blend",
            "extractionReport": "extraction-report.json",
        },
        "normalized": {
            "wheelbase": 1.0,
            "width": dims[0],
            "length": dims[1],
            "height": dims[2],
            "frontAxleY": half,
            "rearAxleY": -half,
            "bounds": bounds,
            "space": "front +Y, ground z=0, wheelbase = 1",
            "sourceFrame": report["source_frame"],
        },
        "collision": collision,
        "fit": {
            "mountHeightM": args.mount_height_m,
            "widthMarginM": 0.014,
            "heightScale": 0.96,
            "note": ("Runtime scales longitudinally by car wheelbase, "
                     "width to outer track + margin, height from the "
                     "longitudinal scale; derived from each car manifest "
                     "(wheelbaseM, wheel pivots, tire width). The shell "
                     "is not referenced from car manifests and binds to "
                     "no chassis."),
        },
        "livery": {
            "status": "unassigned",
            "prepared": True,
            "uvLayout": ("Source UVs preserved inside material atlas "
                         "tiles (see materials[].atlasTile); source "
                         "blend keeps the original UV layout."),
            "atlas": "Runtime/shell.png",
            "atlasColumns": cols,
            "atlasRows": rows,
            "atlasTileSize": 256,
            "materials": material_entries,
            "liveries": [],
        },
    }
    (out / "Runtime" / "shell.json").write_text(
        json.dumps(shell_json, indent=2) + "\n")
    (out / "extraction-report.json").write_text(
        json.dumps(report, indent=2) + "\n")
    removed_summary = ", ".join(
        f"{k} {v['objects']} objects/{v['polygons']} polygons"
        for k, v in sorted(report["removed"].items())) or "none"
    (out / "README.md").write_text(
        f"# {args.name} body shell\n\n"
        f"\"{args.title}\" ({args.source_url}) by {args.author}, "
        f"{args.license_name} ({args.license_url}). Weslley modified "
        "the original asset for MonoRC: wheels, brakes, interior and "
        "mechanical parts were removed, leaving only the body shell, "
        "resized/adapted to 1:10 RC. Full license in "
        "`Content/Assets/LICENSE` (embedded in the game).\n\n"
        f"- Removed: {removed_summary}; stripped faces inside kept "
        f"objects: {report['stripped_faces'] or 'none'}.\n"
        f"- Kept {report['kept_objects']} objects / "
        f"{report['kept_polygons']} polygons, decimated to "
        f"{report['runtime_triangles']} runtime triangles.\n"
        f"- Normalized (wheelbase = 1): L {dims[1]:.3f} x "
        f"W {dims[0]:.3f} x H {dims[2]:.3f}; source frame "
        f"{report['source_frame']}.\n"
        "- `Runtime/shell.json` is this shell's own manifest "
        "(schema v2): attribution, normalized measures, fit, generated "
        "collision capsule and livery preparation (materials/atlas/UV). "
        "It binds to no chassis and is not referenced from any car "
        "manifest; the game catalogues shells from these manifests "
        "and the B key cycles them.\n"
        "- No scripts in this asset; generation scripts live in "
        "`.agents/skills/monogame-rc-body-shell/scripts/`.\n")

    if args.license_output:
        original = ""
        if args.license_text_file:
            raw = Path(args.license_text_file).read_text(errors="ignore")
            if raw.lstrip().startswith("{\\rtf"):
                text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", raw)
                text = text.replace("{", "").replace("}", "")
                original = "\n".join(
                    line.strip() for line in text.splitlines()
                    if line.strip().strip(";") and "\\*" not in line and "Helvetica" not in line
                    and "colortbl" not in line)
            else:
                original = raw.strip()
        license_path = Path(args.license_output).expanduser()
        license_path.parent.mkdir(parents=True, exist_ok=True)
        q = chr(34)
        section = (
            chr(10) + chr(10) + args.title + chr(10)
            + "-" * max(3, len(args.title)) + chr(10) + chr(10)
            + q + args.title + q + " (" + args.source_url + ") by "
            + args.author + " is licensed under " + args.license_name
            + " (" + args.license_url + ")." + chr(10) + chr(10)
            + "Original license notice, as supplied with the asset:"
            + chr(10) + original + chr(10) + chr(10)
            + "Modification notice: Weslley modified the original asset "
            + "for MonoRC. The wheels, brakes, interior and mechanical "
            + "parts were removed, leaving only the body shell, which "
            + "was resized and adapted to fit 1:10 RC car chassis in "
            + "the game. The modified shell is embedded in the game "
            + "together with this license." + chr(10))
        existing = license_path.read_text(errors="ignore") \
            if license_path.is_file() else ""
        if args.title and args.title in existing:
            pass
        elif existing.strip():
            license_path.write_text(existing.rstrip() + chr(10) + section)
        else:
            license_path.write_text(
                "Third-party asset licenses" + chr(10)
                + "==========================" + chr(10) + section)

    bpy.ops.wm.save_as_mainfile(
        filepath=str(out / "Source" / (args.name + "_Shell.blend")))
    print("SHELL_OK", json.dumps({
        "kept_objects": report["kept_objects"],
        "kept_polygons": report["kept_polygons"],
        "removed": {k: (v["objects"], v["polygons"])
                    for k, v in report["removed"].items()},
        "final_polygons": report["final_polygons"],
        "normalized_dimensions": report["normalized_dimensions"],
        "runtime_triangles": report["runtime_triangles"],
    }))


if __name__ == "__main__":
    main()

