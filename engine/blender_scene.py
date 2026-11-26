import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def material(name, color, metallic=0, roughness=0.48):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    return mat


def solid(kind, name, pos, scale, mat, bevel=0):
    operator = {
        "cube": bpy.ops.mesh.primitive_cube_add,
        "cylinder": bpy.ops.mesh.primitive_cylinder_add,
        "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
    }[kind]
    operator(location=pos)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel:
        modifier = obj.modifiers.new("Rounded edges", "BEVEL")
        modifier.width, modifier.segments = bevel, 3
        obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    return obj


def lighting(name, pos, color, energy, size, target):
    bpy.ops.object.light_add(type="AREA", location=pos)
    lamp = bpy.context.object
    lamp.name = name
    lamp.data.energy, lamp.data.color, lamp.data.shape, lamp.data.size = energy, color, "DISK", size
    lamp.rotation_euler = (Vector(target) - lamp.location).to_track_quat("-Z", "Y").to_euler()


def character(texture_dir):
    mesh = bpy.data.meshes.new("Milo artwork")
    mesh.from_pydata([(-1.125, 0, 0), (1.125, 0, 0), (1.125, 0, 2.4), (-1.125, 0, 2.4)],
                     [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for loop, coords in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = coords
    obj = bpy.data.objects.new("Milo", mesh)
    bpy.context.collection.objects.link(obj)
    mat = bpy.data.materials.new("Milo SVG texture")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    texture = nodes.new("ShaderNodeTexImage")
    texture.interpolation = "Linear"
    opaque, clear = nodes.new("ShaderNodeEmission"), nodes.new("ShaderNodeBsdfTransparent")
    mix, output = nodes.new("ShaderNodeMixShader"), nodes.new("ShaderNodeOutputMaterial")
    links.new(texture.outputs["Color"], opaque.inputs["Color"])
    links.new(texture.outputs["Alpha"], mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(opaque.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs["Surface"])
    obj.data.materials.append(mat)
    images = {path.stem: bpy.data.images.load(str(path), check_existing=True)
              for path in texture_dir.glob("milo-*-*-*.png")}
    return obj, texture, images


def scenery(environment):
    palettes = {"lab": ((0.027, 0.15, 0.18), (0.12, 0.31, 0.34)),
                "courtyard": ((0.38, 0.23, 0.12), (0.56, 0.38, 0.18)),
                "coast": ((0.07, 0.21, 0.27), (0.20, 0.34, 0.35))}
    floor, panel = palettes[environment]
    clay = material(environment + " floor", floor)
    walls = material(environment + " wall", panel)
    teal = material("Patina", (0.045, 0.44, 0.39), 0.22)
    gold = material("Brass", (0.91, 0.48, 0.13), 0.4)
    pale = material("Ivory", (0.92, 0.74, 0.45))
    dark = material("Dark metal", (0.025, 0.07, 0.09), 0.2)
    surface = material("Cube enamel", (0.16, 0.79, 0.63), 0.23)
    solid("cube", "Stage floor", (0, 0, -0.13), (13, 13, 0.13), clay, 0.06)
    solid("cube", "Back wall", (0, 4.15, 2.8), (10, 0.2, 3.1), walls, 0.12)
    for index in range(-4, 5):
        solid("cube", "Vertical wall seam", (index * 1.5, 3.93, 2.8), (0.025, 0.04, 2.8), dark)
    for index in range(-4, 5):
        solid("cube", "Floor seam", (index * 1.45, 0, 0.005), (0.01, 7, 0.005), walls)
    for z in (0.52, 3.9):
        solid("cube", "Wall trim", (0, 3.86, z), (7.0, 0.08, 0.038), gold, 0.028)
    for x, height in [(-2.65, 1.55), (-3.55, 0.94), (2.85, 1.28)]:
        solid("cube", "Instrument housing", (x, 2.4, height / 2), (0.37, 0.44, height / 2), dark, 0.12)
        solid("cylinder", "Instrument indicator", (x, 2.4, height + 0.05), (0.24, 0.24, 0.08), gold, 0.05)
    for i in range(7):
        solid("cube", "Indicator bead", (-1.1 + 0.21 * i, 3.77, 2.9), (0.062, 0.04, 0.062), pale, 0.027)
    solid("cylinder", "Pedestal foot", (0.95, 0.2, 0.09), (0.72, 0.72, 0.08), dark, 0.05)
    solid("cylinder", "Pedestal core", (0.95, 0.2, 0.37), (0.51, 0.51, 0.3), teal, 0.065)
    solid("cylinder", "Pedestal lip", (0.95, 0.2, 0.71), (0.62, 0.62, 0.055), gold, 0.045)
    cube = solid("cube", "Levitating cube", (0.95, 0.2, 1.45), (0.35, 0.35, 0.35), surface, 0.09)
    eye = solid("sphere", "Cube lens", (0, 0, 0), (0.14, 0.052, 0.14), gold)
    eye.parent, eye.location = cube, (0, -0.345, 0)
    pupil = solid("sphere", "Cube aperture", (0, 0, 0), (0.077, 0.045, 0.077), dark)
    pupil.parent, pupil.location = cube, (0, -0.385, 0)
    rotor = solid("cube", "Back wall rotor", (-1.94, 3.73, 2.62), (0.04, 0.06, 0.48), gold, 0.025)
    lighting("Warm softbox", (1, -3.5, 6), (1, 0.79, 0.58), 950, 4.5, (0, 0, 1))
    lighting("Teal rim", (-3, 2.3, 4), (0.28, 0.78, 1), 760, 3, (0, 0, 1))
    lighting("Frontal bounce", (0, -5, 1.7), (0.55, 0.76, 1), 110, 4, (0, 0, 1))
    return cube, rotor


def initialize(settings, environment, textures, options):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("Ambient fill")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.23, 0.36, 0.42, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.37
    scene.render.engine = "CYCLES" if options.engine == "cycles" else "BLENDER_EEVEE_NEXT"
    if options.engine == "cycles":
        scene.cycles.samples = options.samples
        scene.cycles.use_denoising = True
        if options.gpu:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = options.backend
            prefs.refresh_devices()
            devices = [device for device in prefs.devices if device.type == options.backend]
            if not devices:
                raise RuntimeError(f"No Cycles {options.backend} GPU device found")
            for device in prefs.devices:
                device.use = device.type == options.backend
            scene.cycles.device = "GPU"
            scene.cycles.denoising_use_gpu = True
            scene.render.use_persistent_data = True
            print(f"Cycles {options.backend} GPU devices: {[device.name for device in devices]}", flush=True)
    else:
        scene.eevee.taa_render_samples = options.samples
    scene.render.resolution_x, scene.render.resolution_y = settings["size"]
    scene.render.resolution_percentage = 100
    scene.render.fps = settings["fps"]
    scene.render.threads_mode = "FIXED"
    scene.render.threads = options.threads
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.render.use_compositing = False
    if environment.startswith("roman-"):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from roman_world import build_roman
        cube, rotor = None, build_roman(environment, solid, material, lighting)
    else:
        cube, rotor = scenery(environment)
    actor, texture, images = character(textures)
    bpy.ops.object.camera_add()
    camera = bpy.context.object
    camera.data.sensor_fit = "VERTICAL"
    scene.camera = camera
    return scene, cube, rotor, actor, texture, images, camera


def render(options):
    settings = json.loads((options.input / "timeline.json").read_text())
    indices = sorted(set(map(int, options.frames.split(","))))
    if not indices or indices[0] < 1 or indices[-1] > settings["frame_count"]:
        raise ValueError("Invalid frame indices")
    options.output.mkdir(parents=True, exist_ok=True)
    env = None
    for frame in indices:
        shot = next(shot for shot in settings["scenes"] if shot["start_frame"] <= frame <= shot["end_frame"])
        if env != shot["environment"]:
            env = shot["environment"]
            scene, cube, rotor, actor, texture, images, camera = initialize(settings, env, options.input / "assets", options)
        scene.frame_set(frame)
        seconds = (frame - 1) / settings["fps"]
        ratio = (frame - shot["start_frame"]) / max(1, shot["end_frame"] - shot["start_frame"])
        eased = ratio * ratio * (3 - 2 * ratio)
        path = shot["camera"]
        camera.location = Vector(path["position"]).lerp(Vector(path["end_position"]), eased)
        camera.rotation_euler = (Vector(path["target"]) - camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.lens = camera.data.sensor_height / (2 * math.tan(math.radians(path["vertical_fov"]) / 2))
        if cube is None:
            from roman_world import animate_roman
            animate_roman(rotor, shot.get("action", "inspect"), eased, seconds)
        else:
            lift = 0.48 * eased if shot["expression"] == "shocked" else 0
            cube.location = (0.95 + lift * 0.65, 0.2 + lift * 0.3, 1.49 + lift + 0.12 * math.sin(seconds * 4))
            cube.rotation_euler = (0.25 + seconds * 0.3, seconds * 0.47, seconds * 1.27)
            rotor.rotation_euler.y = seconds * 0.8
        actor.location = shot["character_position"]
        actor.location.z += 0.025 * math.sin(seconds * 5)
        actor.rotation_euler.z = math.atan2(camera.location.x - actor.location.x,
                                            -camera.location.y + actor.location.y)
        active = any(word["start"] <= seconds < word["end"] for word in shot["words"])
        state = "blink" if frame % 49 in (0, 1) and frame > 4 else "talk" if active and frame % 5 < 3 else "rest"
        texture.image = images[f'milo-{shot["expression"]}-{shot.get("pose", "standing")}-{state}']
        scene.render.filepath = str(options.output / f"frame-{frame:06}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frames", required=True)
    parser.add_argument("--engine", choices=("cycles", "eevee"), default="cycles")
    parser.add_argument("--backend", choices=("CUDA", "OPTIX"), default="CUDA")
    parser.add_argument("--samples", type=int, default=4)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--gpu", action="store_true")
    render(parser.parse_args(sys.argv[sys.argv.index("--") + 1:]))
