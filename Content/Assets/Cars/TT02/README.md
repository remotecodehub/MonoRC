# Tamiya TT-02 preview asset

Promoted 2026-12-29 from the validated internal-parts staging
(partial rerun of the previous TT02 asset, approved by Weslley):
Motor, Battery, ESC, Receiver and Servo were separated from
`Chassis_Integrated` by region (rc_split classify criteria: centroid in
region, >=60% of vertices inside, bbox <= 1.6x region) into their own
render parts. Wheels, scale (257 mm wheelbase), pivots, collision capsule,
profiles, gyro and steering are unchanged from the previous asset; the
wheel meshes and texture atlas are byte-identical.

The source is the supplied TRELLIS Studio model in
`/Users/weslley/Cars/Tamiya TT02/tt02-left-iso-LODs-game-6570f44a/model.blend`
(never modified). Assembly space: front +Y, left -X, up +Z, origin at
ground centre between the axles. Battery left, motor right-rear, ESC ahead
of the motor, receiver on top of the front steering servo. Fragments fused
to the bathtub chassis remain in `Chassis_Integrated`; Receiver/Servo are
separated fragments of the servo stack (the generated mesh has no clean
receiver/servo boxes).

## Files

- `Source/TT02_Assembly.blend` - 10 render parts (Chassis_Integrated,
  Motor, Battery, ESC, Receiver, Servo, 4 animated wheels; Forward /
  Reverse / StationarySteering actions, frames 1-121) plus the
  Collision_Body proxy outside the render collection.
- `Source/<Part>.blend` - one blend per render part.
- `Parts/` - the same 10 part blends plus their 10 MRC1 meshes.
- `Runtime/` - 10 MRC1 meshes, texture atlas and `manifest.json`
  (schema v2, renderParts 10, complete stock inventory 37 parts /
  57 stock components / 33 hardware, stock-equivalent TBLE-02S ESC,
  TSU-03 servo, TRU-08 receiver and TTU-08 radio, dimensions of the
  58730 reference variant).
- `Source/pipeline.json` - pipeline config including `internal_parts`
  regions in source units; `Source/rtr-manifest.json` - specification
  the Runtime manifest is exported from.

Body shells are not part of this asset; they live in the BodyShells
catalog and are fitted at runtime from wheelbase/track.
