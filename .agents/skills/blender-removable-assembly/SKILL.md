---
name: blender-removable-assembly
description: "Automatically identify and separate removable mechanical parts in a Blender model into a reusable assembly and individual .blend files. Use for vehicle chassis, RC cars, serviceable assemblies, and exploded-view or animation preparation."
---

# Removable Blender assemblies

Use the model supplied in the prompt as the source of truth. Infer the number and identity of removable parts from its geometry and functional boundaries. Never assume a fixed count, vehicle type, or part list. Treat reference images and manuals, when supplied, as supporting evidence.

## Load the Blender suite

Read `AGENTS.md` and the relevant `SKILL.md` files under `.agents/skills/`. Start with `blender-core`, `blender-mcp-check`, `blender-hardsurface-modeling`, `vehicle-artist`, `scene-assembly`, and `blender-asset-qa` when applicable. Consult `blender-animation`, `blender-pipeline-automation`, `blender-export-pipelines`, `blender-pbr-materials`, `blender-retopology-uv`, and other suite skills as the task requires. Review the suite catalog for each relevant stage and follow every applicable skill. Keep its scripts and references with the skill.

## Inspect and plan

1. Identify whether the prompt names a file or the active Blender scene. Use the Blender MCP tools to inspect the live scene when it is the requested target. Check connection, scene, mode, selection, unsaved changes, file path and units. If MCP is unavailable, report the limitation. Use a separate headless Blender process for a saved file when appropriate. Never assume a background process contains unsaved edits.
2. Preserve the source and checkpoint the live state before edits. Record transforms, bounds, dimensions, object and mesh counts, materials, UVs, packed images, modifiers, hierarchy and animation. Use `scripts/inspect_model.py` for read-only saved-file inventory. Inspect multiple views through MCP or Blender previews.
3. Automatically discover candidate parts from existing objects, connected mesh islands, seams, material boundaries, spatial separation, symmetry and mechanical interfaces. A connected island can contain multiple parts and one part can span multiple islands. Group fragments by function and verify boundaries visually. Do not equate island count with removable-part count. Inspect integrated meshes locally before cutting. Detect left/right and front/rear from the model orientation.
4. Build an inventory of candidate name, evidence, bounds, confidence, proposed parent and removal direction. Count confirmed removable parts dynamically and track integrated base components separately. Mark uncertain or inaccessible boundaries as unresolved. Do not invent hidden geometry or create arbitrary cuts to reach a target count.

## Separate and package

1. Work on a copy. Prefer existing object boundaries and connected components. For fused meshes, isolate only verified regions with local selection or carefully constrained cuts. Preserve UVs, material assignments, normals, texture references and world-space placement. Retain a stable integrated base for ambiguous regions.
2. Create independently selectable objects with meaningful unique English names. Set useful pivots at mechanical attachment or rotation points, preserving world transforms. Organize an assembly root and collections. Keep left/right parts distinct. Record any proxy as a proxy.
3. Save the assembled scene and one standalone `.blend` per confirmed removable part beside the source in a clearly named output folder, unless the prompt specifies another destination. Individual files must include required mesh, materials and packed textures and retain assembly placement or document the transform needed to restore it. Preserve the original and avoid overwriting existing files without authorization.
4. Reopen the saved assembly and every part in a fresh Blender process. Compare geometry, bounds, transforms, material slots and image availability. Check that all parts are selectable and independently movable without changing the assembled pose. Inspect multiple views and representative removal poses. Run relevant QA and record skipped checks, especially on dense meshes. If animation or game export is requested, follow the corresponding suite skills and verify the exported result.

## Report

Report the detected and confirmed counts, integrated base, unresolved candidates, output paths, validation results and limitations. Include a machine-readable inventory mapping each confirmed part to its object and file. Record the actual count from the input and explain any difference from the initial candidate count. Do not claim a complete mechanical teardown when geometry remains fused.

## Read-only inventory

From the repository root, using a saved file and a Blender executable on PATH

```bash
blender -b /path/to/model.blend --python-exit-code 1 -P .agents/skills/blender-removable-assembly/scripts/inspect_model.py -- --islands --output /path/to/inventory.json
```

Omit `--islands` for a faster initial pass. Island analysis can be expensive on dense meshes. The script inventories source mesh topology and does not determine semantic part boundaries. For a live scene use MCP inspection or run equivalent read-only bpy queries in that session.

## RC vehicle handoff

For a single source-local mesh with an X wheel axle, the optional
[scripts/rc_split](scripts/rc_split) stages separate whole connected components
using the measured centers and envelopes in the project's `pipeline.json`.
Inspect the source first through Blender MCP. Confirm wheel centers, axle,
wheelbase, component boundaries and forward direction before authoring the
configuration. This specialized split requires one mesh and configured wheels.
Use the general inventory workflow above for arbitrary assemblies.

Pass the resulting assembly to `blender-animation` for wheel profiles and
animation, then to `monogame-rc-car` for measured scaling and export. The
[prepare_rc_car.py](../monogame-rc-car/scripts/prepare_rc_car.py) orchestrator
runs these stages on a copy. Keep pipeline scripts in their owning skills.

## RC split stage order (inputs/outputs)

For the MonoRC pipeline this skill owns steps 2-7; the full order is
in `monogame-rc-car` ("Complete pipeline"). Scripts stay in this
skill's `scripts/` folder and validate their inputs first (shared
`monogame-rc-car/scripts/validate_pipeline.py`): missing env vars,
missing intermediate files or an invalid `pipeline.json` exit 2 with
clear `error:` lines, no traceback.

| Order | Script | Inputs | Outputs |
|-------|--------|--------|---------|
| 1 | `scripts/inspect_model.py` | saved .blend; `--islands`, `--output <json>` | read-only inventory JSON (measure wheel centres here) |
| 2 | `scripts/rc_split/edges.py` | source .blend with exactly one mesh (local coords); env `RC_WORK` | `RC_WORK/rc_edges.npy`, `rc_vertices.npy` |
| 3 | `scripts/rc_split/components.py` | env `RC_WORK` (step 2 outputs) | `rc_labels.npy` |
| 4 | `scripts/rc_split/boxes.py` | env `RC_WORK` (steps 2-3 outputs) | `rc_boxes.npz` |
| 5 | `scripts/rc_split/classify.py` | env `RC_WORK`, `RC_CONFIG=pipeline.json` (validated: 4 wheels, envelopes) | `rc_classes.npy` |
| 6 | `scripts/rc_split/assemble.py` | source .blend; env `RC_WORK`, `RC_CONFIG` | `RC_WORK/split.blend` with `RC Assembly` (`Chassis_Integrated` + `Wheel_*`) |

Next: `blender-animation` (wheel profiles/actions), then
`monogame-rc-car` (scale, residue cleanup, QA, export, atlas,
collision, registration).
