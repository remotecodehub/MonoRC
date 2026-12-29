"""Export Blender geometry to MonoRC MRC1, optionally sampling rigid animation."""
import argparse
import json
import math
from pathlib import Path
import re
import struct
import sys

import bpy
from mathutils import Matrix


def arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scale", type=float, required=True)
    parser.add_argument("--animated", action="store_true")
    parser.add_argument("--fps", type=float, default=30)
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--step", type=int, default=1)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if not args.input.is_file():
        parser.error(f"--input: file not found: {args.input}")
    if args.input.suffix.lower() not in {".blend", ".glb", ".gltf", ".fbx", ".obj"}:
        parser.error(f"--input: expected .blend/.glb/.gltf/.fbx/.obj, got {args.input}")
    if args.scale <= 0:
        parser.error(f"--scale: expected a positive number, got {args.scale}")
    if args.fps <= 0:
        parser.error(f"--fps: expected a positive number, got {args.fps}")
    if args.step < 1:
        parser.error(f"--step: expected an integer >= 1, got {args.step}")
    if args.start is not None and args.end is not None and args.end < args.start:
        parser.error(f"--end ({args.end}) precedes --start ({args.start})")
    if args.output.exists() and any(args.output.iterdir()):
        parser.error(f"--output must be a new or empty directory: {args.output}")
    return args


def load(path):
    path = path.resolve(strict=True)
    ext = path.suffix.lower()
    if ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=str(path))
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if ext in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    else:
        raise ValueError(f"Unsupported input: {ext}")


def safe_name(name):
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_") or "unnamed"


def basis(scale):
    return Matrix(((scale, 0, 0, 0), (0, 0, scale, 0),
                   (0, -scale, 0, 0), (0, 0, 0, 1)))


def texture(material, output, cache):
    if not material or not material.use_nodes or not material.node_tree:
        return None
    if material.name in cache:
        return cache[material.name]
    shader = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not shader or not shader.inputs["Base Color"].is_linked:
        return None
    node = shader.inputs["Base Color"].links[0].from_node
    image = getattr(node, "image", None)
    if not image:
        return None
    name = f"texture_{len(cache):03d}_{safe_name(image.name)}.png"
    previous = image.file_format
    try:
        image.file_format = "PNG"
        image.save(filepath=str(output / name))
    finally:
        image.file_format = previous
    cache[material.name] = name
    return name


def export(args):
    if args.scale <= 0 or args.fps <= 0 or args.step < 1:
        raise ValueError("Scale and FPS must be positive and step must be at least 1.")
    output = args.output.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output must be empty. Use a staging directory.")
    load(args.input)
    scene = bpy.context.scene
    objects = sorted((o for o in scene.objects if o.type == "MESH" and not o.hide_render),
                     key=lambda o: o.name)
    if not objects:
        raise ValueError("No renderable mesh objects found.")
    if args.animated:
        for obj in objects:
            if obj.data.shape_keys or obj.modifiers:
                raise ValueError(f"{obj.name}: animated export requires rigid meshes without modifiers or shape keys.")
    output.mkdir(parents=True, exist_ok=True)
    conversion = basis(args.scale)
    inverse = conversion.inverted()
    manifest = {"format": "MRC1", "source": str(args.input.resolve()),
                "space": "local" if args.animated else "world",
                "axis": "X,Z,-Y", "scale": args.scale, "parts": []}
    textures = {}
    original_frame = scene.frame_current
    start = args.start if args.start is not None else scene.frame_start
    end = args.end if args.end is not None else scene.frame_end
    if end < start:
        raise ValueError("End frame precedes start frame.")
    scene.frame_set(start if args.animated else original_frame)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    try:
        for obj in objects:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            try:
                mesh.calc_loop_triangles()
                uv_layer = mesh.uv_layers.active
                corner_normals = mesh.corner_normals
                transform = conversion if args.animated else conversion @ evaluated.matrix_world
                normal_matrix = transform.to_3x3().inverted().transposed()
                groups = {}
                for tri in mesh.loop_triangles:
                    vertices = groups.setdefault(tri.material_index, bytearray())
                    loops = tri.loops if transform.to_3x3().determinant() > 0 else tuple(reversed(tri.loops))
                    for li in loops:
                        loop = mesh.loops[li]
                        p = transform @ mesh.vertices[loop.vertex_index].co
                        n = (normal_matrix @ corner_normals[li].vector).normalized()
                        uv = uv_layer.data[li].uv if uv_layer else (0, 0)
                        vertices.extend(struct.pack("<8f", *p, *n, uv[0], 1 - uv[1]))
                for mi, vertices in groups.items():
                    count = len(vertices) // 32
                    name = f"{len(manifest['parts']):04d}_{safe_name(obj.name)}_{mi}.mesh"
                    with (output / name).open("wb") as stream:
                        stream.write(struct.pack("<4sII", b"MRC1", count, count))
                        stream.write(vertices)
                        for i in range(count):
                            stream.write(struct.pack("<I", i))
                    mat = mesh.materials[mi] if mi < len(mesh.materials) else None
                    manifest["parts"].append({"object": obj.name, "mesh": name,
                        "material": mat.name if mat else None,
                        "texture": texture(mat, output, textures), "vertices": count})
            finally:
                evaluated.to_mesh_clear()
        if args.animated:
            frames = []
            source_fps = scene.render.fps / scene.render.fps_base
            interval = source_fps * args.step / args.fps
            sample_count = int(math.floor((end - start) / interval + 1e-8)) + 1
            for sample in range(sample_count):
                frame = start + sample * interval
                whole = math.floor(frame)
                scene.frame_set(whole, subframe=frame - whole)
                matrices = {}
                for obj in objects:
                    world = obj.evaluated_get(depsgraph).matrix_world
                    converted = conversion @ world @ inverse
                    matrices[obj.name] = [list(row) for row in converted]
                frames.append({"frame": frame, "time": sample * args.step / args.fps, "matrices": matrices})
            manifest["animation"] = {"fps": args.fps / args.step, "sourceFps": source_fps, "frames": frames,
                "matrixConvention": "column-vector; transpose for MonoGame"}
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    finally:
        scene.frame_set(original_frame)


if __name__ == "__main__":
    export(arguments())
