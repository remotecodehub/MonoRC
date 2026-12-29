"""Read-only inventory of the current Blender scene. Run with Blender's Python."""
import argparse
from array import array
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector


def connected_components(mesh):
    """Count vertex-connected components, including isolated vertices."""
    count = len(mesh.vertices)
    parent = array("i", range(count))
    size = array("i", [1]) * count

    def root(vertex):
        while parent[vertex] != vertex:
            parent[vertex] = parent[parent[vertex]]
            vertex = parent[vertex]
        return vertex

    edges = array("i", [0]) * (2 * len(mesh.edges))
    mesh.edges.foreach_get("vertices", edges)
    for index in range(0, len(edges), 2):
        a = root(edges[index])
        b = root(edges[index + 1])
        if a == b:
            continue
        if size[a] < size[b]:
            a, b = b, a
        parent[b] = a
        size[a] += size[b]
    sizes = sorted((size[i] for i in range(count) if parent[i] == i), reverse=True)
    return {
        "vertex_connected_components": len(sizes),
        "isolated_vertices": sum(n == 1 for n in sizes),
        "largest_component_vertex_counts": sizes[:20],
        "note": "Topology candidates only. Components are not removable-part counts.",
    }


def inventory(include_islands):
    scene = bpy.context.scene
    objects = []
    for obj in sorted(scene.objects, key=lambda item: item.name):
        record = {
            "name": obj.name,
            "type": obj.type,
            "parent": obj.parent.name if obj.parent else None,
            "collections": [c.name for c in obj.users_collection],
            "world_matrix": [list(row) for row in obj.matrix_world],
        }
        if obj.type == "MESH":
            mesh = obj.data
            corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
            record.update({
                "mesh": mesh.name,
                "vertices": len(mesh.vertices),
                "edges": len(mesh.edges),
                "polygons": len(mesh.polygons),
                "world_bounds": {
                    "min": [min(c[i] for c in corners) for i in range(3)],
                    "max": [max(c[i] for c in corners) for i in range(3)],
                },
                "materials": [s.material.name if s.material else None for s in obj.material_slots],
                "uv_layers": [uv.name for uv in mesh.uv_layers],
                "modifiers": [m.type for m in obj.modifiers],
            })
            if include_islands:
                record["topology"] = connected_components(mesh)
        objects.append(record)
    return {
        "schema_version": 1,
        "source": bpy.data.filepath,
        "scene": scene.name,
        "blender_version": bpy.app.version_string,
        "unit_system": scene.unit_settings.system,
        "unit_scale": scene.unit_settings.scale_length,
        "mesh_object_count": sum(o["type"] == "MESH" for o in objects),
        "topology_candidate_count": (
            sum(o.get("topology", {}).get("vertex_connected_components", 0)
                - o.get("topology", {}).get("isolated_vertices", 0) for o in objects)
            if include_islands else None
        ),
        "removable_part_count": None,
        "note": "Source meshes only. Confirm functional boundaries visually. Instances and evaluated modifier geometry require separate inspection.",
        "objects": objects,
        "images": [
            {"name": im.name, "path": im.filepath, "packed": bool(im.packed_file)}
            for im in bpy.data.images
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--islands", action="store_true", help="Analyze source mesh connectivity")
    parser.add_argument("--output", type=Path, help="Write a new JSON file; never overwrite")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    data = json.dumps(inventory(args.islands), indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as output:
            output.write(data + "\n")
    else:
        print(data)


if __name__ == "__main__":
    main()
