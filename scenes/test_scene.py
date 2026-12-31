"""Pipeline test scene: moonlit beel (wetland), lantern figure walking.

Self-contained Blender Python. Usage:
  blender -b --factory-startup --python scenes/test_scene.py -- \
      --start 1 --end 48 --out frames --engine eevee
Engine: eevee (default) or cycles (CPU, low samples).
Prints per-frame timing and writes <out>/timing.json.
"""
import argparse
import json
import math
import os
import sys
import time

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--start", type=int, default=1)
p.add_argument("--end", type=int, default=48)
p.add_argument("--out", default="frames")
p.add_argument("--engine", default=os.environ.get("RENDER_ENGINE", "eevee"))
args = p.parse_args(argv)

# ---- clean scene -----------------------------------------------------------
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
for coll in (bpy.data.meshes, bpy.data.lights, bpy.data.cameras):
    pass  # orphan purge not needed for a fresh factory file

scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 48
scene.render.fps = 24
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.view_settings.view_transform = "Standard"

if args.engine == "cycles":
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
else:
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = 16
    scene.eevee.use_shadow = True

# world: deep blue night
world = bpy.data.worlds.new("Night") if not scene.world else scene.world
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.03, 0.07, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0


def mat(name, color, roughness=0.8, metallic=0.0, emission=None, e_strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = e_strength
    return m


def add(mesh_op, name, material, location=(0, 0, 0), scale=(1, 1, 1), **kw):
    mesh_op(location=location, **kw)
    ob = bpy.context.object
    ob.name = name
    ob.scale = scale
    if material:
        ob.data.materials.append(material)
    return ob


water_m = mat("Water", (0.015, 0.09, 0.13), roughness=0.08, metallic=0.1)
mud_m = mat("Mud", (0.16, 0.11, 0.07), roughness=0.55)
reed_m = mat("Reed", (0.05, 0.16, 0.06), roughness=0.9)
skin_m = mat("Skin", (0.45, 0.28, 0.18), roughness=0.6)
shirt_m = mat("Shirt", (0.02, 0.35, 0.38), roughness=0.85)
lungi_m = mat("Lungi", (0.55, 0.22, 0.08), roughness=0.9)
moon_m = mat("Moon", (0.9, 0.92, 0.85), emission=(0.85, 0.88, 0.8), e_strength=3.0)
lamp_m = mat("LampGlass", (1.0, 0.6, 0.2), emission=(1.0, 0.55, 0.15), e_strength=6.0)
dark_m = mat("DarkMetal", (0.05, 0.05, 0.06), roughness=0.5, metallic=0.6)

# beel: water everywhere, a mud strip in the middle. No houses, no road.
add(bpy.ops.mesh.primitive_plane_add, "Water", water_m, scale=(30, 30, 1))
add(bpy.ops.mesh.primitive_plane_add, "MudStrip", mud_m,
    location=(0, 0, 0.04), scale=(14, 1.1, 1))
# lily pads
import random
random.seed(7)
for i in range(40):
    x, y = random.uniform(-12, 12), random.choice([-1, 1]) * random.uniform(1.6, 7)
    add(bpy.ops.mesh.primitive_circle_add, f"Lily{i}", reed_m,
        location=(x, y, 0.02), scale=(0.35, 0.35, 1), vertices=12, fill_type="NGON")
# reeds
for i in range(90):
    x = random.uniform(-13, 13)
    y = random.choice([-1, 1]) * random.uniform(1.3, 5.5)
    h = random.uniform(0.7, 1.6)
    add(bpy.ops.mesh.primitive_cone_add, f"Reed{i}", reed_m,
        location=(x, y, h / 2), scale=(0.03, 0.03, h / 2), vertices=6)
# moon + its light
add(bpy.ops.mesh.primitive_uv_sphere_add, "Moon", moon_m,
    location=(-14, 22, 13), scale=(1.6, 1.6, 1.6), segments=24, ring_count=16)
bpy.ops.object.light_add(type="SUN", location=(-8, 10, 12))
sun = bpy.context.object
sun.data.energy = 0.55
sun.data.color = (0.65, 0.75, 1.0)
sun.rotation_euler = (math.radians(50), math.radians(18), math.radians(-30))

# ---- figure (simple, pipeline test only) ------------------------------------
root = bpy.data.objects.new("Figure", None)
scene.collection.objects.link(root)


def part(op, name, material, loc, scale, **kw):
    ob = add(op, name, material, location=loc, scale=scale, **kw)
    ob.parent = root
    return ob


part(bpy.ops.mesh.primitive_cylinder_add, "Lungi", lungi_m, (0, 0, 0.55), (0.21, 0.17, 0.42), vertices=20)
part(bpy.ops.mesh.primitive_cylinder_add, "Torso", shirt_m, (0, 0, 1.22), (0.23, 0.16, 0.34), vertices=20)
part(bpy.ops.mesh.primitive_uv_sphere_add, "Head", skin_m, (0, 0, 1.78), (0.15, 0.14, 0.17), segments=24, ring_count=16)
part(bpy.ops.mesh.primitive_uv_sphere_add, "Hair", dark_m, (0, -0.02, 1.86), (0.155, 0.145, 0.13), segments=24, ring_count=16)
for side, sx in (("L", -1), ("R", 1)):
    part(bpy.ops.mesh.primitive_cylinder_add, f"Leg{side}", skin_m,
         (0.1 * sx, 0, 0.22), (0.055, 0.055, 0.24), vertices=12)
    part(bpy.ops.mesh.primitive_cylinder_add, f"Arm{side}", shirt_m,
         (0.3 * sx, 0, 1.18), (0.05, 0.05, 0.3), vertices=12)
# lantern in right hand
part(bpy.ops.mesh.primitive_cylinder_add, "LanternTop", dark_m, (0.42, 0.12, 0.95), (0.09, 0.09, 0.03), vertices=12)
part(bpy.ops.mesh.primitive_cylinder_add, "LanternGlass", lamp_m, (0.42, 0.12, 0.8), (0.07, 0.07, 0.12), vertices=12)
part(bpy.ops.mesh.primitive_cylinder_add, "LanternBase", dark_m, (0.42, 0.12, 0.66), (0.09, 0.09, 0.03), vertices=12)
bpy.ops.object.light_add(type="POINT", location=(0.42, 0.12, 0.8))
lamp = bpy.context.object
lamp.name = "LanternLight"
lamp.data.energy = 14
lamp.data.color = (1.0, 0.62, 0.25)
lamp.data.shadow_soft_size = 0.12
lamp.parent = root

# walk: cross the mud strip over 48 frames with a bob
for f in range(1, 49):
    t = (f - 1) / 47
    root.location = (-3.2 + 6.4 * t, 0, abs(math.sin(t * math.pi * 8)) * 0.045)
    root.keyframe_insert("location", frame=f)
    lamp.data.energy = 14 + math.sin(f * 1.7) * 1.6
    lamp.data.keyframe_insert("energy", frame=f)

# camera: slow push-in
bpy.ops.object.camera_add(location=(0.5, -8.5, 2.4))
cam = bpy.context.object
scene.camera = cam
cam.data.lens = 42
for f, loc in ((1, (0.5, -8.5, 2.4)), (48, (1.2, -6.2, 2.0))):
    cam.location = loc
    direction = Vector((0, 0, 1.1)) - Vector(loc)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_euler", frame=f)

# ---- render this chunk ------------------------------------------------------
os.makedirs(args.out, exist_ok=True)
times = []
for f in range(args.start, args.end + 1):
    scene.frame_set(f)
    scene.render.filepath = os.path.join(args.out, f"frame_{f:04d}.png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t0
    times.append(dt)
    print(f"FRAME {f} rendered in {dt:.2f}s", flush=True)

summary = {
    "engine": args.engine,
    "frames": [args.start, args.end],
    "per_frame_s": [round(t, 2) for t in times],
    "avg_frame_s": round(sum(times) / len(times), 2) if times else None,
}
with open(os.path.join(args.out, "timing.json"), "w") as fh:
    json.dump(summary, fh)
print("TIMING", json.dumps(summary), flush=True)
