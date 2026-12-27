#!/usr/bin/env python3
"""Render the verified GLBs as eight-view, orthographic cel sprite sets in Blender."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST = ROOT / "packs/pilot-3d/manifest.json"


def arguments() -> argparse.Namespace:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args(args)


def cel_material(material: bpy.types.Material) -> None:
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    principled = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    base_socket = principled.inputs.get("Base Color") if principled else None
    base_color = tuple(base_socket.default_value) if base_socket else tuple(material.diffuse_color)
    upstream = base_socket.links[0].from_socket if base_socket and base_socket.is_linked else None

    for node in list(nodes):
        if node.type in {"BSDF_PRINCIPLED", "BSDF_DIFFUSE", "OUTPUT_MATERIAL"}:
            nodes.remove(node)

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (700, 0)
    emission = nodes.new("ShaderNodeEmission")
    emission.location = (480, 0)
    geometry = nodes.new("ShaderNodeNewGeometry")
    geometry.location = (-700, 0)
    dot = nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.location = (-500, 0)
    dot.inputs[1].default_value = Vector((0.35, -0.55, 0.76)).normalized()
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-280, 0)
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = (0.30, 0.30, 0.30, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    middle = ramp.color_ramp.elements.new(0.48)
    middle.color = (0.64, 0.64, 0.64, 1.0)
    multiply = nodes.new("ShaderNodeMixRGB")
    multiply.blend_type = "MULTIPLY"
    multiply.inputs[0].default_value = 1.0
    multiply.inputs[1].default_value = base_color
    multiply.location = (210, 0)

    links.new(geometry.outputs["Normal"], dot.inputs[0])
    links.new(dot.outputs["Value"], ramp.inputs["Fac"])
    if upstream is not None:
        links.new(upstream, multiply.inputs[1])
    links.new(ramp.outputs["Color"], multiply.inputs[2])
    links.new(multiply.outputs["Color"], emission.inputs["Color"])
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    material.diffuse_color = base_color


def import_model(path: Path) -> list[bpy.types.Object]:
    for obj in list(bpy.context.scene.objects):
        if obj.type not in {"CAMERA", "LIGHT"}:
            bpy.data.objects.remove(obj, do_unlink=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not objects:
        raise RuntimeError(f"No meshes imported from {path}")

    for obj in objects:
        for slot in obj.material_slots:
            if slot.material:
                slot.material = slot.material.copy()
                cel_material(slot.material)
    return objects


def bounds(objects: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        points.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
    low = Vector(tuple(min(point[axis] for point in points) for axis in range(3)))
    high = Vector(tuple(max(point[axis] for point in points) for axis in range(3)))
    return low, high


def render_asset(asset: dict, model_path: Path, destination: Path, resolution: int) -> None:
    scene = bpy.context.scene
    objects = import_model(model_path)
    low, high = bounds(objects)
    center = (low + high) * 0.5
    extent = high - low
    scene.camera.data.type = "ORTHO"
    scene.camera.data.ortho_scale = max(extent.length, 1.0) * 1.12
    scene.render.resolution_x = resolution
    scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 8
    scene.render.use_freestyle = True
    linesets = bpy.context.view_layer.freestyle_settings.linesets
    lineset = linesets[0] if len(linesets) else linesets.new("Pilot Outlines")
    lineset.linestyle.color = (0.045, 0.035, 0.07)
    lineset.linestyle.thickness = 1.5
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.render.resolution_percentage = 100

    camera = scene.camera
    camera.data.lens = 50
    target = Vector(center)
    radius = max(extent.length, 1.0) * 2.5
    elevation = math.radians(25)
    destination.mkdir(parents=True, exist_ok=True)
    for view in range(8):
        azimuth = math.radians(view * 45)
        horizontal = radius * math.cos(elevation)
        camera.location = target + Vector((horizontal * math.cos(azimuth), horizontal * math.sin(azimuth), radius * math.sin(elevation)))
        camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(destination / f"view-{view:02d}.png")
        bpy.ops.render.render(write_still=True)
    print(f"Rendered {asset['id']} into {destination}")


def main() -> None:
    args = arguments()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.resolution_x = manifest["render"]["resolution"]
    scene.render.resolution_y = manifest["render"]["resolution"]
    scene.render.film_transparent = True
    scene.world.color = (0.8, 0.8, 0.8)

    bpy.ops.object.camera_add(location=(0, -8, 5))
    scene.camera = bpy.context.object
    bpy.ops.object.light_add(type="AREA", location=(4, -5, 8))
    light = bpy.context.object
    light.data.energy = 700
    light.data.shape = "DISK"
    light.data.size = 5

    for asset in manifest["assets"]:
        render_asset(
            asset,
            args.input_dir / f"{asset['id']}.glb",
            args.output_dir / asset["id"],
            manifest["render"]["resolution"],
        )


if __name__ == "__main__":
    main()
