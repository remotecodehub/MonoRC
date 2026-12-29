"""Build a concentric, open-spoke RC wheel around the local X axle.

Dimensions are metres. source_scale converts metres to the source's units.
The tyre and rim are closed surfaces; the spoke gaps remain open.
"""
import math
import bpy
import bmesh

SWATCHES = {
    "Rubber": ((0.025, 0.027, 0.030, 1), 0),
    "Alloy": ((0.55, 0.58, 0.61, 1), 1),
    "Hub": ((0.095, 0.105, 0.12, 1), 2),
    "Nut": ((0.62, 0.37, 0.10, 1), 3),
}


def material(name):
    key = "RC_Wheel_" + name
    mat = bpy.data.materials.get(key)
    if mat:
        return mat
    color, swatch = SWATCHES[name]
    mat = bpy.data.materials.new(key)
    mat.diffuse_color = color
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if shader is None:
        shader = nodes.new("ShaderNodeBsdfPrincipled")
        output = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
        if output is None:
            output = nodes.new("ShaderNodeOutputMaterial")
        mat.node_tree.links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    shader.inputs["Base Color"].default_value = color
    shader.inputs["Roughness"].default_value = 0.78 if name == "Rubber" else 0.35
    shader.inputs["Metallic"].default_value = 0 if name == "Rubber" else 0.65
    mat["monorc_swatch"] = swatch
    return mat


def build(name, side, radius, width, rim_radius, spokes, source_scale):
    if side not in (-1, 1) or not (0 < rim_radius < radius) or width <= 0 or spokes < 3 or source_scale <= 0:
        raise ValueError("Invalid wheel dimensions")
    verts, faces, indices, smooth = [], [], [], []

    def vertex(x, r, angle):
        verts.append((x / source_scale, r * math.cos(angle) / source_scale,
                      r * math.sin(angle) / source_scale))
        return len(verts) - 1

    def face(ids, mat, shading):
        faces.append(tuple(ids))
        indices.append(mat)
        smooth.append(shading)

    def lathe(profile, mat, segments=96, shading=True):
        rings = [[vertex(x, r, math.tau * i / segments) for i in range(segments)]
                 for x, r in profile]
        for j in range(len(rings)):
            a, b = rings[j], rings[(j + 1) % len(rings)]
            for i in range(segments):
                n = (i + 1) % segments
                face((a[i], a[n], b[n], b[i]), mat, shading)

    w, r, rim = width / 2, radius, rim_radius
    # Rounded shoulders, shallow center groove and a hollow bead seat.
    half = [(0, .994*r), (.035*w, .994*r), (.075*w, r),
            (.48*w, .998*r), (.78*w, .987*r), (.94*w, .957*r),
            (w, .91*r), (w, rim*1.015), (.88*w, rim*.985)]
    profile = [(-x, y) for x, y in reversed(half)] + half[1:]
    lathe(profile, 0)
    lathe([(-.88*w, rim*.99), (-.88*w, rim*.90), (-.70*w, rim*.87),
           (.70*w, rim*.87), (.88*w, rim*.90), (.88*w, rim*.99)], 1)
    # Swept spokes connect the hub to the barrel. Each is a closed solid.
    for k in range(spokes):
        base = math.tau * k / spokes
        sections = []
        for t, rad, half_angle in [(0, rim*.25, .30), (.28, rim*.42, .20),
                                   (.70, rim*.72, .13), (1, rim*.90, .10)]:
            angle = base + .19*t
            x = side * (w * (.62 + .13*t))
            thickness = width * .10
            sections.append([vertex(x-thickness/2, rad, angle-half_angle),
                             vertex(x-thickness/2, rad, angle+half_angle),
                             vertex(x+thickness/2, rad, angle+half_angle),
                             vertex(x+thickness/2, rad, angle-half_angle)])
        face(tuple(reversed(sections[0])), 1, False)
        face(sections[-1], 1, False)
        for a, b in zip(sections, sections[1:]):
            for i in range(4):
                n = (i+1) % 4
                face((a[i], a[n], b[n], b[i]), 1, False)
    lathe([(-.60*w, rim*.10), (-.60*w, rim*.26), (-.48*w, rim*.30),
           (.48*w, rim*.30), (.60*w, rim*.26), (.60*w, rim*.10)], 2)
    x = side * .66*w
    lathe([(x-side*.06*w, rim*.10), (x-side*.06*w, rim*.19),
           (x+side*.15*w, rim*.19), (x+side*.15*w, rim*.10)], 3, 6, False)

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for key in SWATCHES:
        mesh.materials.append(material(key))
    for poly, index, shading in zip(mesh.polygons, indices, smooth):
        poly.material_index = index
        poly.use_smooth = shading
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return mesh
