# HSP 94123 Flying Fish preview asset

The source is the TRELLIS Studio Hi3D 1536 model in
`/Users/weslley/Cars/HSP 94123 Flying Fish/hsp-flying-fish-855ccb7a/model.blend`
(single fused mesh, 15.2M polygons), calibrated to the stock 260 mm wheelbase.
The downloaded mesh had the front foam bumper at -Y; a staging copy was
rotated 180 degrees about Z so source forward is +Y, vehicle left is -X
(battery side) and right is +X (motor/ESC/servo side), matching the TT02
pipeline convention (MonoRC root yaw offset 180 degrees). The original
download was not modified.

## Files

- `Source/FlyingFish_Assembly.blend` contains the integrated chassis, four
  independently animated wheels and the extracted internal parts (Motor,
  ESC, Receiver, Servo, Battery). Forward, Reverse and StationarySteering
  actions are available over frames 1-121.
- `Source/*.blend` contains each part individually. `rtr-manifest.json`
  records the stock RTR specification (RC540 brushed motor, SP03018 ESC,
  7.2V 2000mAh NiMH stick battery, 6kg steering servo, 2.4GHz radio,
  6.52:1 overall ratio), dimensions and controls, in the same structure as
  the TT02 manifest. `pipeline.json` records source wheel centers, internal
  part regions and target dimensions.
- `Parts/` contains every extracted part as its own `.blend` and MRC1
  `.mesh`, including the internal electronics that the TT02 asset does not
  separate.
- `Runtime/` contains the MRC1 meshes, the texture atlas and `manifest.json`
  (schemaVersion 2, same structure as TT02), which carries the complete
  part inventory, pivots, powertrain and Onroad/Drift profiles consumed by
  MonoRC. Internal parts are render parts with `spin`/`steer` false.

## How internal parts were extracted

Unlike the TT02 (fused chassis only), the internal electronics were
separated from the fused source mesh by connected-component region
classification in source-local coordinates: components whose centroid falls
inside the part region, with at least 60% of vertices inside the region and
bounded component size, were assigned to Motor, ESC, Receiver, Servo or
Battery. Fragments that remain fused to chassis plates stay in
`Chassis_Integrated`; `geometryState` in the manifest records this honestly.
Wheel geometry is reconstructed as concentric tires, hollow rims, five open
spokes and hubs, as in the TT02 pipeline. Suspension, steering linkage and
drivetrain remain integrated with the chassis.

## Rebuild

From the repository root, run the staged workflow in
`.agents/skills/monogame-rc-car/SKILL.md` with the `pipeline.json` and
`rtr-manifest.json` in `Source/`, using the extended classify/assemble
stages that include `internal_parts` from `pipeline.json`. Review the result
before replacing `Source/`, `Parts/` and `Runtime/`.

## Driving

W/Up accelerates, S/Down brakes, X reverses, and A/D or Left/Right steers.
Press 1 for Onroad and 2 for Drift (default profile is Drift, matching the
stock drift setup). Drift applies speed-scaled underdamped rear slip with
front countersteer, as in the TT02 manifest.

## Wheel residue cleanup

The generated source tire is larger than the stock wheel (tread shell at
r~0.038-0.040 m, about 76 mm diameter, versus the 65 mm reconstructed
wheel), and tire fragments fused to suspension slabs survived the
component classification inside `Chassis_Integrated`, showing as a ghost
tire in the original position when steering. The pipeline now runs
`cleanup_wheel_residue.py` (monogame-rc-car skill) after scaling: it
deletes chassis faces inside the reconstructed tire volume, preserving
suspension arms, knuckles, tie rods and the foam bumper inboard/forward of
that volume. The stage is model-agnostic: it derives the cleanup radius
automatically from `wheel_radius_m`/`wheel_width_m` in `pipeline.json` and
the measured residue shell (angular-sector detection); the
`wheel_residue_radius_m` value in `pipeline.json` is only an optional
ceiling cap. Re-running it in dry-run mode on the pre-cleanup assembly
reproduces the same radius (0.04149 m) with or without that cap, and on the
cleaned assembly it removes zero faces. The 2026-12-28 cleanup removed
289,448 faces (Front Left 127,874; Front Right 127,845; Rear Left 16,356;
Rear Right 17,373); residual faces inside the tire volume are zero.

## Collision

`add_collisions.py` (monogame-rc-car skill, last pipeline stage)
measured the exported render meshes and wrote a ground-plane capsule
into the `collision` block of `Runtime/manifest.json` (schema v2) and
`Source/pipeline.json`, plus a `Collision_Body` wireframe proxy in a
`RC Collision` collection in the Assembly (excluded from export and
`renderParts`). The game uses it for car-car separation/impulse and
swept capsule-vs-track-barrier slide. Regenerate with:

```bash
blender -b Source/<Assembly>.blend --python-exit-code 1 \
  -P .agents/skills/monogame-rc-car/scripts/add_collisions.py -- \
  --config Source/pipeline.json --manifest Runtime/manifest.json
```
