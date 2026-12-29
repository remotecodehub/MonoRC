---
name: collision-proxy
description: "Collision proxy authoring for games including UCX/UHX naming, convex hulls, capsules, and simple collider meshes in Blender via MCP."
---

# Collision Proxy

Simple, stable colliders. Prefer primitives and convex pieces over render mesh.

## When to Use

- Game physics / blocking volumes
- Unreal UCX export
- Unity mesh or primitive colliders
- Hitboxes for interactables

## Workflow

```
Identify collision needs → Build proxies → Name correctly
  → Test overlaps → Export with render mesh
```

## Collider Types

| Type | Use |
|------|-----|
| Box | Crates, walls, simple props |
| Capsule | Characters, poles |
| Sphere | Balls, soft approximates |
| Convex hull | Organic / irregular single body |
| Multiple convex (UCX) | Vehicles, complex props |

## Unreal Naming

```
UCX_SM_Asset_01
UCX_SM_Asset_02
```

- Must match associated mesh naming rules for auto-association
- Convex only for UCX

## Unity Notes

- Prefer engine primitives when possible
- Mesh colliders: convex toggle for dynamic rigidbodies
- Keep proxy collection exportable

## Authoring Rules

1. Slightly smaller than visual mesh to reduce snagging (project-dependent)
2. No holes; watertight convex pieces
3. Apply scale
4. Origin aligned with render mesh
5. Collection: `COL_Collision_[Asset]`

## Validation

- [ ] Player cannot fall through intended blockers
- [ ] No huge invisible walls beyond mesh
- [ ] Wheel/character capsules oriented correctly
- [ ] Named for target engine

## Constraints

### MUST DO
- Prefer few simple shapes over one complex mesh
- Match engine naming conventions
- Keep proxies in dedicated collection

### MUST NOT DO
- Use render LOD0 as physics mesh by default
- Non-convex UCX for Unreal auto-convex workflows

## Reference Guide

| Topic | Reference | Load When |
|-------|-----------|----------|
| Collider Recipes | `references/collider-recipes.md` | When needed |
| Engine Naming | `references/engine-naming.md` | When needed |

## MonoRC RC cars

RC cars in this repo do not hand-author proxies: the pipeline stage
`monogame-rc-car/scripts/add_collisions.py` (last asset stage, after
export) measures the exported render meshes and derives a
ground-plane capsule (radius = half width, segment along the forward
axis), writing a `collision` block into `Runtime/manifest.json`
(schema v2) and `Source/pipeline.json`, plus a `Collision_Body`
wireframe proxy in a `RC Collision` collection in the Assembly
(excluded from `RC Assembly`, export and renderParts). Runtime uses
it for car-car capsule separation/impulse and swept
capsule-vs-track-obstacle slide. See the `monogame-rc-car` skill,
"Collision (car-car and car-track)", for the block format and the
full pipeline order. Track barriers remain a collision-only mesh
(`collision.mesh`) authored by `monogame-rc-track`.
