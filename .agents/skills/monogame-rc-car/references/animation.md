# Rigid animation

The exporter writes local-space MRC1 geometry and per-frame world matrices in game coordinates. Matrix arrays are rows of a column-vector transform. Transpose each matrix when constructing a MonoGame Matrix for row-vector multiplication. Apply the sampled world matrix once to the mesh. Apply the vehicle's game-world pose after it using MonoGame multiplication order.

Animation is sampled from the evaluated scene timeline, including parent transforms. NLA and action selection must be arranged in Blender before export. Samples carry frame numbers and FPS. Interpolate translation and rotation with decomposition and quaternion slerp if needed. Check nonuniform scale and mirrored transforms separately. The exporter rejects armatures, shape keys and non-rigid modifiers in animated mode.
