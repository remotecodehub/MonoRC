---
name: monogame-rc-track
description: "Adapt a 3D racing track to a 1:10 RC circuit for MonoGame, exporting geometry, textures and optional preview routes into the project's content pipeline."
---

# Adapt an RC track for MonoGame

Inspect the source model and the game before choosing scale. A model already at RC scale must not be scaled again. Measure a known feature such as lane width or a reference car, establish units and up/forward axes, and document the conversion to game metres.

## Workflow

1. Resolve the requested input and destination. Inspect source geometry, materials, textures, transforms and road surface. Use Blender MCP for a live scene via the `blender-mcp-skill` when needed. For saved files use Blender background mode.
2. Run [scripts/detect_pipeline.py](scripts/detect_pipeline.py) with `--project <repo>`. Inspect the reported files and the game loader. If both pipeline types exist, follow the one referenced by the target game build. Ask if the target remains ambiguous.
3. Export the visual and physical asset data. Use [scripts/export_track.py](scripts/export_track.py) for the MonoRC track format and [scripts/export_model.py](scripts/export_model.py) for a generic model. Pass an explicit 0.1 scale only when source measurements prove that the model is full-size. Classify walkable meshes into asphalt, dirt and grass by material names, then object names; classify metal rails and individually placed obstacles separately. The track exporter emits MRC1 surface meshes, a separate triangle collision mesh and a manifest. Review the exported classes and collider counts. Do not infer traction from rendered texture colour alone when the source material/mesh provides a better label.
4. Prepare the route and surface data with [scripts/prepare_track_route.py](scripts/prepare_track_route.py) and [scripts/prepare_track_data.py](scripts/prepare_track_data.py). A route must stay within a connected road region, keep the full vehicle footprint clear of the collision mesh and sample road elevation. The raster and authored-control workflow is detailed in [references/route.md](references/route.md).
5. Register every runtime dependency using [scripts/register_content.py](scripts/register_content.py) and the pipeline detected in step 2. Include collision meshes and surface/physics JSON as copied content and textures as compiled textures. Preserve existing registrations. Keep source files outside the runtime bundle.
6. Connect the runtime mesh reader to a spatially indexed static collision query and a surface query that returns height, normal, material kind and grip. Apply slope gravity along the tangent plane; friction must affect drive/brake acceleration, rolling resistance, steering grip and drift. Sweep the vehicle footprint between positions to prevent tunnelling, resolve contact, and reduce velocity along the collision normal. Use the car's measured radius and height, with an explicit vertical contact interval for rails and signs. Build the target and inspect surface transitions, slopes, collision response, route clearance and scale.

## Export example

Run from the repository root, replacing the paths and scale with measured values.

```bash
blender -b --python-exit-code 1 -P .agents/skills/monogame-rc-track/scripts/export_model.py -- --input track.blend --output Content/Assets/Tracks/example/Runtime --scale 0.1
```

The generic exporter creates new files in an empty destination. Use a staging directory for revisions. The default coordinate conversion is Blender (X,Y,Z) to game (X,Z,-Y). Verify the target convention before integrating. The scale example is appropriate only for a source measured at full-size dimensions in metres. The track exporter groups walkable surfaces as asphalt/dirt/grass and emits physical obstacle triangles only for named/tagged collision objects; configure the name tokens for the source model before export.

## Surface and collision runtime

Read [references/physics.md](references/physics.md) before integrating a drivable track. Every surface sample returns a height, upward normal, surface id and configurable grip coefficient. Use barycentric height on road/terrain triangles so ramps affect wheel contact and gravity. Compute gravity projected along the local forward direction as `g * dot(normal, forward) / normal.y`; this slows an uphill car and accelerates it downhill. Apply grip to acceleration, braking, lateral grip and rolling resistance. Keep the surface coefficients in a copied runtime JSON file and expose them for tuning.

Generate a collision-only mesh for guardrails, posts, poles, cones, signs and solid barriers. Keep arrows and painted decals out of this mesh. Put the triangle mesh into a uniform grid or BVH at load time; query only the bins touched by the car's swept radius. Test vertical overlap as well as the XZ footprint, so elevated props do not act like ground walls. Resolve the circle/triangle contact and remove or reflect the velocity component into the obstacle. Never use the complete render mesh as an unfiltered collision mesh: transparent sign pixels, foliage and ground surfaces create false walls.

## Register exported content

Generate a registration snippet with [scripts/register_content.py](scripts/register_content.py).

```bash
python scripts/register_content.py --manifest <runtime>/manifest.json --content-root <Content/Assets> --format csproj
```

Use the actual path to the script from this skill. For MGCB select `--format mgcb` and set the content root to the directory containing the .mgcb file. Review and merge the output into the existing pipeline. The C# snippet belongs inside the builder's content collection method. The script does not modify project files.

For an authored preview route, use [scripts/prepare_route.py](scripts/prepare_route.py) with game-space points and a new output path. It resamples a closed polyline by distance. It does not infer road topology or enforce road containment.
