---
name: monogame-rc-car
description: "Adapt an animated 1:10 RC car model for MonoGame, preserving rigid moving parts and animation clips and integrating the exported assets with the detected content pipeline."
---

# Adapt an animated RC car for MonoGame

Preserve the supplied model's physical scale when already 1:10. Measure a known dimension before applying any correction. Establish forward direction, ground contact, wheel pivots and the hierarchy.

## Workflow

1. Inspect the source file, animation actions, armatures, object transforms, materials and textures. Use `blender-mcp-skill` for a live Blender scene. Work on a copy.
2. Run [scripts/detect_pipeline.py](scripts/detect_pipeline.py) with `--project <repo>`. Inspect the target game build and loader. Select the referenced MGCB file or Content.csproj builder when both exist.
3. Use [scripts/export_model.py](scripts/export_model.py) with explicit input and output. It exports per-object/material MRC1 geometry in local coordinates and samples rigid world transforms for each scene frame. Select the desired frame range and sampling rate. Preserve separate wheels, steering and body. Review the manifest and animation JSON.
4. For skinned meshes, shape keys or deforming modifiers, the rigid exporter is insufficient. Choose a compatible skeletal runtime or bake vertex animation and implement its reader. Do not silently flatten animation. Split or isolate unrelated objects before export.
5. Register MRC1 and animation JSON as copied content and textures as compiled textures. In MGCB use copy/build entries. In a Content.csproj builder register IncludeCopy and Include with TextureProcessor in its content collection. Keep original files outside the runtime bundle.
6. Implement or extend the game reader to apply sampled transforms per part. MonoRC's StaticMesh reader consumes MRC1 and its existing preview is static. See [references/animation.md](references/animation.md) for matrix conventions. Verify pivots, wheel direction, steering and clip timing in the target game.
7. Build the target and inspect a playback loop at the measured RC scale. Compare reference poses and bounds.

## Export example

```bash
blender -b --python-exit-code 1 -P .agents/skills/monogame-rc-car/scripts/export_model.py -- --input car.glb --output Content/Assets/Cars/example/Runtime --scale 1 --animated --fps 30
```

Use a new empty output directory. The default axis conversion is Blender (X,Y,Z) to game (X,Z,-Y). Export samples the active scene timeline. Choose `--start`, `--end` and `--step` for a specific range.

## Register exported content

Generate a registration snippet with [scripts/register_content.py](scripts/register_content.py).

```bash
python scripts/register_content.py --manifest <runtime>/manifest.json --content-root <Content/Assets> --format csproj
```

Use the actual path to the script from this skill. For MGCB select `--format mgcb` and set the content root to the directory containing the .mgcb file. Review and merge the output into the existing pipeline. The C# snippet belongs inside the builder's content collection method. The script does not modify project files.

## MonoRC vehicle workflow

1. Read `blender-core` and activate `blender-mcp-skill`. Query the live scene
   through `blender-mcp-check`, inspect the source and preserve a checkpoint.
2. Use `blender-removable-assembly` to split source components. Record measured
   source-local wheel centers and envelopes in a project `pipeline.json`.
3. Use `blender-hardsurface-modeling` and `blender-animation` to construct
   concentric open-spoke wheels and author rigid spin and steering clips.
4. Scale the assembly to the measured 1:10 wheelbase, establish ground contact,
   then run `blender-asset-qa` on the saved assembly.
5. Detect the target content pipeline, export MRC1 geometry and texture atlas,
   register the runtime assets, and verify the MonoRC reader's pivots, radius,
   steering and forward axis. Build and inspect the game.

The complete staged workflow is available from the repository root.

```bash
python3 .agents/skills/monogame-rc-car/scripts/prepare_rc_car.py \
  --input "/path/to/source.blend" \
  --config Content/Assets/Cars/TT02/Source/pipeline.json \
  --body-texture Content/Assets/Cars/TT02/Source/car-body.png \
  --output /path/to/new-staging-directory
```

Blender and uv must be on PATH. The source must contain one mesh in local
coordinates with X-axis wheel axles. The config supplies `wheels` with
`name`, `center` and `steer`, source component bounds, `source_origin`,
`target_wheelbase_m`, `wheel_radius_m`, `wheel_width_m`, `rim_radius_m` and
`spokes`. Centers and component bounds use source units. Target dimensions
use metres. For the supplied TT-02 model, source forward is -Y, source left is
+X, source right is -X and source up is +Z. Blender-to-game vertex conversion
maps source forward to game +Z, so the vehicle root yaw offset is zero. Keep
this mapping in `pipeline.json` and the manifest so battery and motor sides
remain correct.
The output contains `Source` and `Runtime`. Review the assembly and run QA
before replacing project assets. Existing outputs are never overwritten.

## Wheel residue cleanup (model-agnostic)

`prepare_rc_car.py` always runs
[scripts/cleanup_wheel_residue.py](scripts/cleanup_wheel_residue.py) on the
scaled assembly, after scaling and before wheel QA and export, for every
model. The split classification only assigns whole connected components to
a wheel, so tire/rim fragments fused to suspension slabs stay in
`Chassis_Integrated` and show as a ghost tire in the original position when
the reconstructed wheel steers or spins away. Generated source tires may
also be larger than the stock reconstructed wheel.

The stage needs no per-model tuning. From the car's `pipeline.json` it
takes only `wheel_radius_m` and `wheel_width_m`, then measures the chassis
mesh: for each `Wheel_*` object it bins `Chassis_Integrated` face centres
in the axial slab at/outside the reconstructed tire inner face radially
from `wheel_radius_m` up to a ceiling of `1.35 * wheel_radius_m`. A radial
bin belongs to the residue shell when its faces span at least 3 of 8
angular sectors around the axle (a tire shell wraps around the axle;
bumpers, shock towers and bodywork occupy 1-2 sectors) with a minimum face
count; scanning stops at the first non-shell bin. The adopted cleanup
radius is the largest shell outer edge over all wheels plus most of a bin
of margin, clamped to a floor of `wheel_radius_m + max(2 mm, 6% of radius)`
and the ceiling, and applied uniformly to every wheel. It then deletes
chassis faces inside that tire volume (axially at/outside the tire inner
face minus a small proportional margin), preserving suspension arms,
knuckles, tie rods and bumpers inboard/forward of the volume; the axle
stub is cut at the inner face where the reconstructed hub covers it.

Optional `wheel_residue_radius_m` in `pipeline.json` is only a ceiling cap
on the automatic radius for a known bumper/bodywork clearance; omit it for
a new car. Set `RC_CLEANUP_DRY_RUN=1` to measure and report without
saving, and `RC_CLEANUP_REPORT=<path>` for a JSON report with the detected
shell edge per wheel, the adopted radius and faces removed per wheel.
Validate by re-running the stage in dry-run mode on the cleaned assembly:
it must report zero faces removed in every wheel volume, alongside the
wheel QA pass.

## Complete pipeline: script order, inputs and outputs

Every script lives in its owning skill folder; nothing is duplicated.
`prepare_rc_car.py` (this skill) orchestrates the whole pipeline and
validates all inputs first. Run it end to end for a new car; run a
single stage only to redo that stage on a staged copy.

| # | Script (owning skill) | Inputs | Outputs |
|---|------------------------|--------|---------|
| 0 | `scripts/validate_pipeline.py` (monogame-rc-car) | `--config pipeline.json`, optional `--input`, `--body-texture`, `--spec`, `--project` | exit 0, or exit 2 with one `error:` line per problem (missing field, wrong type, out-of-range value, missing file). Also imported by every stage below. |
| 1 | `scripts/detect_pipeline.py` (monogame-rc-car) | `--project <repo>` | JSON on stdout: `mgcb` / `content_projects` found. |
| 2 | `scripts/inspect_model.py` (blender-removable-assembly) | saved .blend, `--islands`, `--output inventory.json` | read-only scene inventory JSON (measure wheel centres for `pipeline.json` here). |
| 3 | `scripts/rc_split/edges.py` (blender-removable-assembly) | source .blend (one mesh, local coords), env `RC_WORK` | `RC_WORK/rc_edges.npy`, `rc_vertices.npy` |
| 4 | `scripts/rc_split/components.py` (blender-removable-assembly) | env `RC_WORK` with step 3 outputs | `rc_labels.npy` (connected components) |
| 5 | `scripts/rc_split/boxes.py` (blender-removable-assembly) | env `RC_WORK` with step 4 outputs | `rc_boxes.npz` (per-component bounds) |
| 6 | `scripts/rc_split/classify.py` (blender-removable-assembly) | env `RC_WORK`, `RC_CONFIG=pipeline.json` | `rc_classes.npy` (chassis vs each wheel) |
| 7 | `scripts/rc_split/assemble.py` (blender-removable-assembly) | source .blend, env `RC_WORK`, `RC_CONFIG` | `RC_WORK/split.blend` (`RC Assembly`: `Chassis_Integrated` + `Wheel_*`) |
| 8 | `scripts/animate_rc_wheels.py` (blender-animation) | `split.blend`, env `RC_WORK`, `RC_CONFIG` | `RC_WORK/animated.blend` (concentric wheels, Forward/Reverse/StationarySteering actions; spin sign from `source_forward_axis`) |
| 9 | `scripts/scale_rc_assembly.py` (monogame-rc-car) | `animated.blend`, env `RC_WORK`, `RC_CONFIG`, `RC_SPEC=rtr-manifest.json`, `RC_OUTPUT=Source/` | `Source/<asset>_Assembly.blend`, one .blend per part, `Source/assembly-manifest.json` |
| 10 | `scripts/cleanup_wheel_residue.py` (monogame-rc-car) | Assembly .blend, env `RC_CONFIG`, `RC_OUTPUT`; optional `RC_CLEANUP_DRY_RUN=1`, `RC_CLEANUP_REPORT=<path>` | Assembly rewritten without ghost-tire residue; `Chassis_Integrated.blend` mirrored to `RC_OUTPUT` |
| 11 | `scripts/validate_rc_wheels.py` (blender-asset-qa) | Assembly .blend + `assembly-manifest.json` beside it | PASS lines (radius, ground contact, spin/steer direction) or a clear failure |
| 12 | `scripts/export_rc_car.py` (monogame-rc-car) | Assembly .blend, env `RC_CONFIG`, `RC_RUNTIME=Runtime/` | `Runtime/*.mesh` (MRC1) + `Runtime/manifest.json` (schema v2) |
| 13 | `scripts/make_rc_atlas.py` (monogame-rc-car) | `--body car-body.png --output Runtime/car.png` | texture atlas with wheel swatches |
| 14 | `scripts/add_collisions.py` (monogame-rc-car) | Assembly .blend, `--config pipeline.json --manifest Runtime/manifest.json` (`--config-out`, `--dry-run`, `--report` optional) | `collision` block in both JSONs + `Collision_Body` proxy in the Assembly (`RC Collision` collection) |
| 15 | `scripts/register_content.py` (monogame-rc-car) | `--manifest Runtime/manifest.json --content-root <Content/Assets> --format csproj|mgcb` | registration snippet on stdout (review and merge; never edits project files) |

`prepare_rc_car.py --input <source.blend> --config <pipeline.json>
--body-texture <car-body.png> --output <new-staging-dir>` runs steps
0-1 and 3-14 in order (Blender + uv on PATH) and stages `Source/` +
`Runtime/`; step 15 and replacing project assets stay manual/reviewed.
`scripts/export_model.py` is the generic rigid/animated MRC1 exporter
for non-RC models (`--input/--output/--scale`, optional
`--animated/--fps/--start/--end/--step`), not part of the RC pipeline.

### Input validation

All stages validate before doing work, through
[scripts/validate_pipeline.py](scripts/validate_pipeline.py):
required arguments (argparse), file existence, `pipeline.json`
required fields/types/ranges (`target_wheelbase_m`, `wheel_radius_m`,
`wheel_width_m`, `rim_radius_m` in metres, `spokes >= 3`,
`source_forward_axis` in `+Y`/`-Y`, exactly 4 `wheels` with
name/center/steer spanning both sides, `source_origin`,
`source_component_radius`, `source_inner_x`, optional
`internal_parts` regions and `collision` block), env vars
(`RC_WORK`/`RC_CONFIG`/`RC_SPEC`/`RC_OUTPUT`/`RC_RUNTIME`) and the
intermediate files each stage consumes. Invalid input exits 2 with
`error: <field>: expected ..., got ...` lines and no traceback.
Validate a config on its own before a long run:

```bash
python3 .agents/skills/monogame-rc-car/scripts/validate_pipeline.py \
  --config Content/Assets/Cars/<Car>/Source/pipeline.json \
  --input /path/to/source.blend --body-texture path/to/car-body.png
```

## Collision (car-car and car-track)

[scripts/add_collisions.py](scripts/add_collisions.py) is the last
asset stage (step 14) and is model-agnostic like the residue cleanup:
it measures the exported MRC1 render meshes (vertex bounds +
renderPart pivots) and derives a ground-plane capsule — radius =
measured half width (shrunk 3%), segment half length = half length
minus radius, centre offset = measured bounds centre, height =
measured height. If the meshes are unavailable it falls back to
`pipeline.json` (track from wheel centres, length = wheelbase +
2.6 * wheel radius). No per-model tuning; a new car gets collision
from the same pipeline run.

It writes an optional `collision` block into `Runtime/manifest.json`
(schema stays v2; older readers ignore it) and `Source/pipeline.json`:

```json
"collision": {
  "type": "capsule",
  "centerOffsetM": [x, up, z],
  "halfExtentsM": [hx, hy, hz],
  "radiusM": 0.091,
  "segmentHalfLengthM": 0.088,
  "heightM": 0.074,
  "restitution": 0.25,
  "source": "measured MRC1 render-mesh bounds"
}
```

Coordinates are game-local (front -Z, up +Y, origin at ground centre
between the axles), matching renderPart pivots. Run inside Blender on
the Assembly it also (re)creates a `Collision_Body` wireframe proxy
in a `RC Collision` collection — never in `RC Assembly`, so export
and `renderParts` ignore it. Plain Python writes only the JSON.

Runtime (MonoRC): `RcCar` reads the block (fallback capsule from
wheelbase/wheel radius when absent). Car-car is capsule-vs-capsule
separation plus normal-velocity exchange at the block's restitution,
in every mode combination; a pushed automatic car deviates from its
racing line through a decaying offset and rejoins smoothly.
Car-track is a swept capsule (circles at segment ends + centre)
against the track `collision.mesh` obstacles: push-out plus
tangential slide, cancelling only the into-wall velocity, so
steering and reverse keep working against a barrier. Automatic cars
get the same obstacle resolution positionally each frame.

The MonoRC reader consumes `manifest.json`, including the stock part inventory,
hardware quantities, sprue references, powertrain, calculated speed and
Onroad/Drift profiles. `renderParts` contains only meshes present in the source
and runtime. The TT-02 input is a fused chassis mesh plus four wheel meshes, so
catalog suspension, steering, drivetrain and electronics as integrated or
proxy parts; do not claim they became separate runtime meshes. For the corrected
TT-02, source forward is +Y, vehicle left is -X, and the manifest applies a
180-degree root yaw. With a wheel axle on local +X, positive local X rotation
carries the tire bottom toward source +Y and then toward game +Z. Keep the body
texture and wheel swatches in the generated atlas. In MonoRC's preview,
W/Up accelerates, S/Down/X brake to a stop then reverse, Left/Right steer,
Tab swaps the controlled car (the released car keeps racing
automatically), O selects Onroad, and D selects Drift. While manual
input is active, hold the selected Follow Person or First Person view.
After 10 seconds without input, the controlled car rejoins the
automatic race.
Every Drift manifest must put speed-scaled, underdamped slip on the rear axle, plus the gyro/drift-tire blocks below.
The front axle follows steering input; countersteer balances the travel line.
Represent rear slip onset, maximum angle, oscillation frequency and damping in
the Drift profile, and keep Onroad rear slip at zero.
The front wheels must pull opposite the rear slip. Give countersteer more
resistance than the initiating steer, then sustain and shape a smooth drift
when the player steers into the direction shown by the front wheels. Record
this rule in every Drift manifest.
All pipeline scripts live in the relevant skills.

## Drift gyro and drift tires (manifest profile setup)

Every car's Drift profile carries a drift gyro and drift-tire
setup, consumed by the game physics (not cosmetic). Schema stays v2;
readers without the blocks default to gyro off / grip 1.0.

```json
"profiles": { "drift": {
  "gyro": { "enabled": true, "model": "generic RC drift gyro (heading-hold)",
    "gain": 0.9, "maxCorrectionDegrees": 28,
    "correctionRateDegreesPerSecond": 240, "headingHold": 0.65,
    "yawRateDamping": 0.55 },
  "tires": { "name": "hard-compound drift tires",
    "frontGripCoefficient": 0.88, "rearGripCoefficient": 0.36 }
} }
```

- `tires`: hard-compound drift tires. Rear grip coefficient scales how
  far/fast the rear axle breaks away (slip angle beta) and its damping;
  front grip scales steering/yaw authority. Onroad keeps 1.0/1.0.
- `gyro`: reads yaw rate and rear slip angle and counter-steers the
  front wheels opposite the slip (wheels point along the travel
  direction while the nose stays angled into the turn), summed with
  driver input, capped by `maxCorrectionDegrees` and rate-limited by
  `correctionRateDegreesPerSecond`. `headingHold` weights slip-angle
  correction, trims the target slip angle and adds slip-oscillator
  damping; `yawRateDamping` weights yaw-rate feedback. Effective
  steering = driver + correction and must end up opposite the turn
  direction in a held drift.
- Physics contract (do not regress): course (velocity direction) and
  heading are separate angles, beta = course - heading. The course
  turn rate comes from steering geometry capped by lateral tire force
  (`lateralGripMps2` x mean grip coefficient; drift values ~6.5-7.5, NOT
  ~2, which crushes yaw to a diagonal slide). Heading rate =
  course rate - beta rate, so building beta rotates the nose into the
  turn, holding beta rotates nose and velocity together around the
  corner at a visible drift angle (~20-30 deg), and recovering beta
  straightens the car. The gyro must never subtract yaw moment to
  "hold heading" -- that was the diagonal-slide bug. Works manual and
  automatic (route curvature drives slip, gyro counter-steers, nose
  points into the turn).
- Per-car tuning in MonoRC: TT02 (AWD) gain 0.8 / max 24 deg, tires
  0.85/0.40, lateralGrip 6.8; FlyingFish (AWD drift) 0.9 / 28 deg,
  0.88/0.36, lateralGrip 7.5; M07Concept (FWD) 1.0 / 30 deg,
  0.95/0.32, lateralGrip 6.5 (front axle pulls, needs more
  correction). Onroad: gyro disabled.
- The gyro is also catalogued as a drift-setup component in
  `parts`/`stockComponents` (`electronics.gyro` / `gyro`), no mesh.
- `validate_pipeline.py` validates both blocks (ranges) via
  `validate_profiles`, called by `prepare_rc_car.py` and `--spec`.
- Verify with `dotnet run --project Tests/PreviewCar`: sustained drift
  must show held drift angle 18-32 deg, heading AND course travel
  > 160 deg over 4 s (nose rotates with the turn; speed-sensitive
  steering opens the arc, so a full 360 in 4 s is NOT expected),
  trajectory radius
  1.2-4.5 m, effective steering opposite the turn, recovery on
  release, and onroad unchanged. Also capture visual proof before
  asking the user to test: `MONORC_DRIFT_CAPTURE_DIR=<dir>` runs a
  scripted drift with fixed-north top-down camera, frames every 0.5 s;
  inspect them (nose into the turn, counter-steered front wheels,
  heading rotating frame to frame).

## Speed-sensitive steering (manifest profile setup)

Steering must obey a speed-derived turn arc, never sidestep the car.
Every profile (Onroad and Drift) carries, schema v2 optional with
reader defaults in parentheses:

```json
"maxSteeringDegrees": 29,
"steeringRateDegreesPerSecond": 36,
"steeringReturnDegreesPerSecond": 34,
"steeringSpeedReferenceMps": 1.5,
"steeringSpeedSensitivity": 0.38,
"courseRateResponseDegreesPerSecond2": 60,
"steeringReversalRateDegreesPerSecond": 92,
"steeringInputExponent": 1.15,
"courseRateReversalResponseDegreesPerSecond2": 255,
"rearSlipReversalRateMultiplier": 2.2,
"lateralGripMps2": 6.2
```

Physics contract (PreviewCar.UpdateManual, do not regress):

- Servo dynamics: wheel angle chases the input target at
  `steeringRateDegreesPerSecond` (return at the return rate); input is
  shaped (`|input|^steeringInputExponent`, MonoRC 1.15).
  Pressing/releasing never jumps the angle.
- Direction-change response (asymmetric, do not regress): while the
  wheels are still on the opposite side of centre from the new
  target, the servo crosses at
  `steeringReversalRateDegreesPerSecond` (MonoRC onroad 68-72,
  drift 84-92); past centre the normal rate builds the new lock.
  Likewise the course-rate jerk uses
  `courseRateReversalResponseDegreesPerSecond2` (onroad 215-230,
  drift 235-255) only while killing a turn rate of the opposite
  sign, and the rear-slip transition cap is multiplied by
  `rearSlipReversalRateMultiplier` (drift 2.2) while beta swaps
  sign. Symmetric rates made a right->left flick take 1.3-1.9 s
  just to stop curving the old way; asymmetric rates cross in
  ~0.6 s while initial entry from straight stays progressive
  (lateral displacement of millimetres in the first 0.25 s).
  Gyro gain is NOT part of this tuning.
- Speed-sensitive lock:
  `lock(v) = maxSteeringDegrees / (1 + sensitivity * (v / vRef)^2)`.
  Low speed keeps nearly full lock (tight arc); at speed the lock
  shrinks so full input describes a wide progressive arc.
- Bicycle model: `courseRate = v / wheelbase * tan(steer)`, radius =
  `wheelbase / tan(steer)`, lateral acceleration `aLat = v *
  courseRate` capped by `lateralGripMps2` x surface grip x mean tire
  grip. Stopped (v ~ 0): wheels steer, car does not rotate/translate.
- Jerk limit: course rate itself approaches its target at
  `courseRateResponseDegreesPerSecond2`, so lateral displacement
  builds progressively along the arc (no instant sideways jump).
- Automatic cars use the same law: route-curvature speed cap
  `v <= sqrt(aLat / kappa)`, steering target clamped to `lock(v)` and
  rate-limited by the profile steering rate.
- Real-RC steering throw: centre `maxSteeringDegrees` must sit in
  20-30 deg (Onroad) / 20-35 deg (Drift); validate_pipeline enforces
  it per profile. MonoRC locks: TT02 25/28, FlyingFish 25/29,
  M07Concept 24/28 (Onroad/Drift) -- chosen so the Ackermann inner
  wheel also stays inside the range. Effective lock still decays
  with speed (dual-rate), so low speed shows the full RC throw while
  full input at speed describes a wide arc.
- Tuning in MonoRC: Onroad rate 28/28/26, return 36, vRef 1.4/1.4/1.3,
  sensitivity 0.38/0.38/0.42, response 65/65/60, lateralGrip
  5.2/5.2/5.0. Drift rate 34/36/32, return 34, vRef 1.5/1.5/1.4,
  sensitivity 0.40/0.38/0.42, response 60/60/55, lateralGrip
  5.8/6.2/5.6 (TT02/FlyingFish/M07Concept). The larger lock is
  rebalanced by stronger speed sensitivity, slower course-rate
  response and lower lateral cap so entry stays progressive (no
  instant sideways jump, no snap turn at low speed); gyro gain and
  max correction are unchanged -- counter-steer remains visible
  because correction (24/28/30) still exceeds the speed-reduced
  driver lock in a held drift.
- `validate_pipeline.py` range-checks these fields when present.
- Verify in `Tests/PreviewCar`: constant-speed full-lock runs at
  0.5/1.5/3 m/s must show radius growing with speed, lock shrinking,
  time-to-lock > 0.25 s, lateral displacement at 3 m/s < 0.06 m in
  0.25 s, stopped car not rotating; plus the drift checks above and a
  visual top-down capture/diagram before asking the user to test.
