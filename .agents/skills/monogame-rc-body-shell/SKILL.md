---
name: monogame-rc-body-shell
description: "Extract a body shell from a full real-car 3D asset (e.g. Sketchfab), removing wheels, interior and mechanical parts, generate its collision, and adapt it at runtime to each 1:10 RC chassis in MonoRC from the data each car manifest already has."
inputs:
  - name: source_asset_path
    required: true
    description: "Path to the source full-car asset file (glTF/GLB/FBX/OBJ) downloaded by the user, outside the repo. Never modify the source; work on a copy/staging."
  - name: output_asset_path
    required: true
    description: "Output folder for the produced shell asset, normally Content/Assets/BodyShells/<asset_name>. Must not contain scripts."
  - name: asset_name
    required: true
    description: "Name of the generated asset folder/asset, e.g. Rx7VeilsideFortune. Used for the Source blend name and shell.json name."
  - name: title
    required: false
    description: "Original work title for attribution (from the source license file)."
  - name: author
    required: false
    description: "Original artist/author for attribution."
  - name: source_url
    required: false
    description: "URL of the original work."
  - name: license_name
    required: false
    description: "License name, e.g. Creative Commons Attribution 4.0."
  - name: license_url
    required: false
    description: "License URL."
  - name: license_text_file
    required: false
    description: "Path to the license/attribution text shipped with the source asset."
  - name: license_output
    required: false
    description: "Where to write/append the embedded LICENSE, normally Content/Assets/LICENSE."
  - name: decimate_ratio
    required: false
    default: 0.22
    description: "Decimation ratio for the shell mesh (0, 1]."
  - name: overhang_compression
    required: false
    default: 0.82
    description: "Front/rear overhang compression so wheel arches land on the chassis axles."
  - name: height_scale
    required: false
    default: 0.92
    description: "Normalized shell height scale."
  - name: width_scale
    required: false
    default: 0.96
    description: "Normalized shell width scale."
  - name: mount_height_m
    required: false
    default: 0.012
    description: "Mount height of the shell above the chassis ground plane, metres."
  - name: collision_radius_scale
    required: false
    default: 0.97
    description: "Scale applied to the generated collision capsule radius."
  - name: collision_restitution
    required: false
    default: 0.25
    description: "Restitution of the generated shell collision capsule."
  - name: car_roots
    required: false
    description: "Car asset folders to check/trim body posts on, e.g. Content/Assets/Cars/TT02 (repeat per car)."
  - name: min_exposure_mm
    required: false
    default: 8.0
    description: "Minimum body-post exposure above the fitted shell before trimming."
  - name: flush_mm
    required: false
    default: 2.0
    description: "How far below the shell surface trimmed posts end (flush margin)."
  - name: front_axis
    required: false
    default: auto
    description: "Source axis pointing to the car front (auto|+y|-y|+z|-z). Auto detects from headlight/taillight/engine markers; assets arrive front -Y, front +Y and even front -Z/up -Y (Torino wagon OBJ)."
  - name: up_axis
    required: false
    default: auto
    description: "Source axis pointing up (auto|+z|-y|+y|-z). Auto: Z is up by Blender convention; non-Z up axes are measured from the roof slice."
  - name: min_post_height_mm
    required: false
    default: 85.0
    description: "Minimum cluster height to be considered a body post."
---

# MonoGame RC body shell

Extract only the body shell from a full real-car asset and fit it to every
1:10 RC chassis in the game. The shell is registered once and adapted at
runtime per car; it is **never referenced from a car manifest**.

## Hard rules

- **No scripts inside a generated asset.** Scripts live only in this
  skill's `scripts/` folder. A produced asset folder contains only
  `Source/`, `Runtime/`, reports and README — never `.py`/`.sh`/`.js`
  or any other script next to the content. Audit `Content/Assets/`
  after every run.
- **The shell does not go in the car manifest and binds to no
  chassis.** Each shell has its OWN manifest (`Runtime/shell.json`,
  schema v2, `chassisBinding: null`): id, display name,
  title/author/license/source, normalized dimensions, fit/mount,
  generated collision, files, and a `livery` block preparing the
  future livery implementation (materials, atlas tiles, source UVs
  preserved, `liveries: []`, `status: unassigned`). Runtime adaptation
  is derived from data the car manifest already has (`wheelbaseM`,
  wheel pivots in `renderParts`, tire width) plus the shell manifest.
  Shells are catalogued in `Content/Assets/BodyShells/catalog.json`
  (generated from the shell manifests by
  `scripts/update_shell_catalog.py`); the game loads the catalogue,
  the B key cycles every shell (default Audi first) and collision
  follows the mounted shell.
- **License/attribution is mandatory.** Read the license file shipped
  with the source asset in full before extracting. Copy it to
  `Content/Assets/LICENSE` (embedded in the game build), credit the
  original artist and work, and state explicitly that Weslley modified
  the original asset (wheels/interior/mechanical parts removed,
  resized/adapted to 1:10 RC). Honour any specific license terms.
- **Never modify the source asset** in the user's download folder; work
  on a copy/staging.
- **Validate visually before asking the user to test.** Capture frames
  of every car with the shell fitted, inspect them yourself (shell
  seated, arches aligned to the game wheels, no source wheels/interior
  left, no floating/intersecting), and iterate until it looks right.

## Pipeline order

### 1. Inspect the source asset and license

List the source files, read the license/attribution text, and inspect
objects/materials: which objects are shell (outer panels, glass,
lights, bumpers, wing, mirrors, grille, badges) vs wheels/brakes,
interior (seats, dash, carpet) and mechanical parts. Record counts.

### 2. Extract the shell + generate collision — `scripts/extract_body_shell.py`

Runs inside Blender. Measures the source coordinate frame first
(width/longitudinal/up axes and front/up signs — assets arrive front
-Y, front +Y, and even front -Z with up -Y; `--front-axis`/`--up-axis`
override the detection; the mapping is always a rotation, never a
mirror, so livery text does not flip). Classifies objects with
token-aware name/material patterns (`Trim` is not a rim, `Brakelight`
is not a brake; named exterior parts stay even with interior/engine
materials, and their offending faces are stripped per-face — this is
what makes single-object mixed-material assets like the Torino wagon
work, including chrome rims inside the tire cylinders). Unnamed
corner wheel objects are detected geometrically (four low symmetric
clusters, only when unambiguous) and no-material placeholder geometry
is dropped. Then it removes wheels/brakes/interior/mechanical parts,
keeps only the shell, normalizes it (front +Y, centre between axles,
ground z=0, **wheelbase = 1**), compresses overhangs so the arches
land on the axles, decimates (choose the ratio for ~20-50k runtime
triangles; ngon-heavy sources triangulate higher), builds a material
atlas (glass becomes dark opaque), and generates a ground-plane
**collision capsule** from the normalized shell bounds into the
shell's own manifest `Runtime/shell.json` (schema v2, see hard
rules), plus `README.md` in the asset folder. Tune `--mount-height-m`
per shell so the sill sits like the reference shells (normalized
bounds z-min differs per source).

```bash
blender -b --factory-startup -noaudio \
  --python .agents/skills/monogame-rc-body-shell/scripts/extract_body_shell.py -- \
  --source "<source_asset_path>" \
  --output "Content/Assets/BodyShells/<asset_name>" \
  --name "<asset_name>" \
  --title "<original title>" --author "<artist>" \
  --source-url "<url>" --license-name "<license>" \
  --license-url "<license url>" \
  --license-text-file "<license file>" \
  --license-output "Content/Assets/LICENSE"
```

Inputs: `--source`, `--output`, `--name` (required, validated: source
must exist, name non-empty, ratios in range — invalid input fails early
with a clear `error:` message, no traceback); attribution/license
inputs; optional `--decimate-ratio`, `--overhang-compression`,
`--height-scale`, `--width-scale`, `--mount-height-m`,
`--collision-radius-scale`, `--collision-restitution`,
`--front-axis`, `--up-axis`.

Outputs in `<output_asset_path>/`: `Source/<asset_name>_Shell.blend`,
`Runtime/shell.mesh` (MRC1), `Runtime/shell.png` (atlas),
`Runtime/shell.json` (the shell's own manifest, schema v2),
`extraction-report.json` (kept/removed counts by category, stripped
faces, source frame), `README.md`. No scripts.

### 2b. Texture force-loading / manual reproduction

Sketchfab FBX exports often reference textures by paths that do not
exist in the download (a Windows Downloads folder, `source/` instead
of `textures/`, `.dds` names for shipped `.png` files), and some
assets ship no texture at all (OBJ without MTL: every material is a
0.8-grey placeholder). The extract therefore **force-loads**
textures: it indexes the asset's own folders (model folder +
`textures/` beside/above it, never sibling assets), rewires missing
image nodes by normalized stem (extension-insensitive), picks the
diffuse-like map among a material's nodes (normal/metal/rough/detail
maps are rejected), and matches shipped files to materials that
imported with no texture nodes (`Trim2` -> `Trim2_diffuse.jpg`).
Where the source truly has no texture, colors are **reproduced
manually** from the material's semantic name, faithful to the
original model (open the source URL and look at it first):
championship-white paint, red accents/tail lights, amber signals,
black gloss/matt trim, procedural carbon weave and grille mesh,
dark glass. Every material records `textureOrigin`
(`source-texture` / `source-color` / `manual-reproduction`) in the
shell manifest livery block. To repair an already-extracted shell
without touching geometry/UV/tiles/collision, run
`scripts/refresh_shell_texture.py --source <original> --shell-dir <shell> [--paint-material <mat> --paint-color RRGGBB --paint-note <note>]` — optional paint override replaces only that material tile (manual-reproduction, recorded as `livery.paintOverride`); original invocation: `scripts/refresh_shell_texture.py --source <original> --shell-dir
<asset>` inside Blender; it rebuilds only `Runtime/shell.png`.

### 3. Trim exposed body posts — `scripts/trim_body_posts.py`

Only where posts actually protrude above the fitted shell. Derives the
shell fit from the car's existing manifest, finds narrow/tall clusters
protruding at least `--min-exposure-mm` above the shell surface and
removes triangles above the surface minus `--flush-mm`, in the runtime
chassis mesh only (source blend untouched, reversible by re-export;
back up first). Cars with no exposure are left untouched.

```bash
# measure first
python3 .agents/skills/monogame-rc-body-shell/scripts/trim_body_posts.py \
  --car-root Content/Assets/Cars/<Car> \
  --shell-root Content/Assets/BodyShells/<asset_name> --dry-run
# then apply where exposure is sufficient
python3 .agents/skills/monogame-rc-body-shell/scripts/trim_body_posts.py \
  --car-root Content/Assets/Cars/<Car> \
  --shell-root Content/Assets/BodyShells/<asset_name>
```

Inputs: `--car-root`, `--shell-root` (required, validated),
`--min-exposure-mm`, `--flush-mm`, `--min-post-height-mm`, `--dry-run`.
Outputs: trimmed `Runtime/Chassis_Integrated.mesh` (+ Parts copy when
present) and `body-post-trim-report.json` in the car folder; dry-run
reports counts and changes nothing (a clean car reports 0).

### 4. Catalogue + Content Builder + LICENSE

Regenerate the catalogue from the shell manifests (also upgrades
pre-v2 manifests in place and refuses scripts inside assets or a
non-null `chassisBinding`):

```bash
python3 .agents/skills/monogame-rc-body-shell/scripts/update_shell_catalog.py \
  --body-shells-root Content/Assets/BodyShells
```

The Content Builder discovers every
`Assets/BodyShells/<Shell>/Runtime/shell.json` and registers each
shell's `Runtime/shell.mesh|shell.json|shell.png` once (not per car),
plus `BodyShells/catalog.json` and `Content/Assets/LICENSE`, embedded
in the game bundle. Reference the license/attribution from the root
README and the shell asset README. Confirm no script files are
registered or copied.

### 5. Runtime adaptation (game side)

`Source/Scenes/BodyShell.cs` loads the catalogue
(`BodyShell.LoadCatalog`, default shell first) and fits the mounted
shell per car:
longitudinal scale from `wheelbaseM`, width from outer track (wheel
pivots + tire width) plus margin, height proportional, mount height
from `shell.json`. The generated collision capsule is scaled with the
same fit and replaces the chassis capsule while the shell is mounted
(car-car and car-track reflect the shell envelope). Without a
`collision` block in `shell.json`, fall back to the chassis capsule.

### 6. Visual validation

Capture deterministic frames of **every catalogue shell mounted on
all three chassis** (`MONORC_SHELL_CAPTURE_DIR=<dir>` in MonoRC: two
angles per shell, TT02/FlyingFish/M07Concept side by side in the test
scene, `shell-capture.log` naming each frame) and inspect them
yourself: shell seated on each chassis, arches aligned to the wheels
at every size, orientation correct (front is front), no source
wheels/interior remaining, posts not protruding, proportions
plausible. Body-post dry-run counts alone do not justify cutting:
only cut where exposure is visually real. Also verify
collision contact happens at the shell surface, build the game
(`dotnet build Platforms/DesktopGL`, 0 errors), run the smoke capture
and the physics tests, and audit `Content/Assets/` for stray scripts.
Only then ask the user to test.

## Reference run (Rx7VeilsideFortune)

Source: 1997 VeilSide Fortune Mazda RX-7 FD Tokyo Drift by VTDAT23,
CC BY 4.0. Removed 108 objects / 270,290 polygons (interior 90,
wheels+brakes 16, mechanical 2); kept 53 shell objects, decimated to
62,167 triangles; normalized L 1.669 x W 0.792 x H 0.475
(wheelbase = 1). Body posts trimmed flush on FlyingFish and
M07Concept only; TT02 had no exposure and was left untouched.


## Reference run (six shells, 2026-12-29)

Dodge Challenger Concept 2006 (kevin, CC BY 4.0), BMW E34 stance
(Myedsu), Ford Torino 500 Station Wagon 1971 (Nieve5677, single-object
OBJ, front -Z/up -Y), Honda Civic Type R FK8 (Nieve5677), Toyota AE86
Black Limited Kouki (Martin Trafas) and Toyota GR Yaris Rally WRC
(vecarz) — all CC BY 4.0, catalogued with Audi (default) and RX-7 for
8 shells cycled by B, each validated on TT02/FlyingFish/M07Concept.
RX-7/Audi regression in staging after the classifier/frame
generalization: identical kept/removed counts and final triangles
(Audi dimensions identical; RX-7 dimensions within 0.4%).
