# Preview routes

The Drift Race Track preview used a road polygon raster, manually chosen control points snapped onto the road, distance-to-edge costs for an eight-neighbour path search, and periodic smoothing and resampling. The current authored spline and exclusion polygons are validated by scripts/prepare_track_route.py. Texture preparation is in scripts/prepare_track_data.py. Both accept --track. Its coordinates and raster bounds are specific to that track.

For another track, derive bounds from its road mesh, choose anchors along the intended lap, and check connectivity. Recheck smoothed points against the road and sample surface height for slopes. Save a JSON array of [x,y,z] in game metres. The existing TrackPreviewScene reads a closed loop and interpolates by distance. Validate the closing segment and camera clearance.


## Surface height and physical clearance

The route generator samples road elevation and writes game-space `[x, y, z]` metres. Keep terrain triangles available to runtime height queries outside the road. Recheck the resampled closing segment as well as every lane point against the actual obstacle mesh. Measure clearance from the car body footprint, not just its centerline. During runtime, interpolate route height from the route or query the surface triangle beneath each wheel/contact point.

The static collision mesh is independent of visible layers. Include guardrails, barrier posts, sign supports, poles, cones and solid signboards. Do not include foliage, road arrows, transparent alpha pixels or the terrain. A 0.5 m uniform XZ grid is sufficient for the current track; use a BVH for much denser assets. Collision queries must include vertical extent and the car's radius/height. Sweep between the previous and candidate position at a step no larger than roughly one fifth of the wheel radius to avoid passing through thin posts.

Assign `asphalt`, `dirt` or `grass` to source materials, with object-name fallback. This Drift Race Track source marks its road as Asphalt and its continuous terrain as Ground/grass; it contains no separately modeled dirt patch. Dirt grip is still configured for tracks that have a dirt-labelled mesh. The default dimensionless grip coefficients are 1.0, 0.58 and 0.42. Tune these against the vehicle profile, not by changing the measured physical scale.
