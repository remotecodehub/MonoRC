# Track surface and collision physics

## Runtime data

Use the repository's MRC1 vertex layout: 8 little-endian float32 values per vertex (position XYZ, normal XYZ, UV), followed by uint32 indices. The track exporter emits one walkable mesh per `asphalt`, `dirt` and `grass` material class plus `collision.mesh`. The manifest lists source classes, scale, axis conversion, obstacle object patterns and runtime files. `surfaces.json` holds grip, gravity and the vehicle contact envelope.

Classify source materials by explicit names first, then stable object/material tokens. Keep the manual override available for ambiguous names. The current source has a continuous `Ground` surface; classify it as grass because its material represents the green verges/terrain. Do not claim the mesh has dirt if it has no dirt-labelled material or region.

## Surface query

At a world XZ coordinate, query nearby triangle bins. Compute triangle barycentric weights in XZ and interpolate Y and the normal. Prefer a road surface over its terrain underlay. Return a safe terrain fallback outside the mesh. Use the sampled normal for vehicle grounding and slope acceleration. A flat or synthetic surface must report an upward normal.

Given normalized horizontal forward `f` and upward surface normal `n`, the gravity component along the surface is `g * dot(n, f) / n.y`. For an uphill grade, the normal points partly backward and the result is negative. Clamp extreme grades for stability and keep `n.y` away from zero. Project the vehicle forward onto the surface plane for rendering when the mesh has meaningful slopes.

Grip coefficients are dimensionless relative scales. Initial values for this project are asphalt 1.0, dirt 0.58 and grass 0.42. Multiply motor acceleration and lateral grip by the active surface value, reduce brake capacity on low grip, and increase rolling resistance on soil/grass. Keep reverse, drift and steering profiles distinct from surface coefficients. A coefficient change must affect a manual drive test after crossing the surface boundary.

## Static collision

Export only physical obstacles: rails, guardrails, barriers, posts, poles, cones, signs and solid boards. Support a Blender custom property override such as `monorc_collision=true` for assets whose names are ambiguous. Exclude arrows, ground and foliage. Alpha-tested display geometry must not become a solid quad unless the source explicitly marks its board/support as a collider.

At load, decode triangle positions and build an XZ grid with a cell size near 0.5 m or a BVH for large tracks. Broad phase should inspect only bins around the swept car footprint. Narrow phase uses the closest point on each projected triangle and checks the overlap against the car's vertical interval. Swept samples should be at most one fifth of wheel radius apart. Resolve penetration to the closest safe position and remove velocity directed into the contact normal; reduce speed for an impact. Keep a small separation epsilon to prevent repeated interpenetration.

Do not use one large AABB for an entire winding guardrail mesh. It blocks the open center of a turn. Triangle/capsule pieces or local segment bounds preserve the road opening. Include independent checks for rails, posts and boards in route validation.

## Validation

- Confirm all three surface IDs can be sampled and coefficients differ.
- Drive across material boundaries and check speed, braking and steering response change smoothly.
- Run uphill and downhill with throttle released; gravity must oppose uphill travel and assist downhill travel.
- Approach every collider class at speed. The car must stop or slide without crossing the mesh, including at the route's closure.
- Confirm elevated signs do not block a car underneath their board and that transparent cutouts do not produce invisible walls.
- Profile grid construction and per-frame candidates on the target desktop build.
