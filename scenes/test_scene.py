"""Beel scene 'Nam Dhore Dakis Na' 30s, 1280x720 24fps, Eevee.
Approved demo v3 characters loaded from assets/chars.b64.* (reassembled blend).
Workflow trigger renders frames 1-48 in 8 chunks; each requested frame maps
to 15 real frames (48*15=720) so trigger defaults produce the full 30s.
Local test: BEEL_LOCAL=1 renders --start..--end as real frame numbers.
"""
import argparse, base64, glob, math, os, random, sys, time, json
import bpy
from mathutils import Vector, Matrix, Quaternion

FPS = 24
TOTAL = 720

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--start", type=int, default=1)
    p.add_argument("--end", type=int, default=48)
    p.add_argument("--out", default="frames")
    p.add_argument("--engine", default="eevee")
    return p.parse_args(argv)

ARGS = parse_args()

def load_characters():
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.path.join(here, "..", "assets"), os.path.join(here, "assets"),
             os.path.expanduser("~/workspace/beel-scene")]
    for d in cands:
        parts = sorted(glob.glob(os.path.join(d, "chars.b64.*")))
        if parts:
            data = base64.b64decode(b"".join(open(f, "rb").read() for f in parts))
            path = "/tmp/characters_lite.blend"
            open(path, "wb").write(data)
            bpy.ops.wm.open_mainfile(filepath=path)
            print("loaded characters from", d, len(data))
            return
        lite = os.path.join(d, "characters_lite.blend")
        if os.path.exists(lite):
            bpy.ops.wm.open_mainfile(filepath=lite)
            print("loaded characters lite", lite)
            return
    raise SystemExit("character asset not found")

load_characters()
scene = bpy.context.scene
rng = random.Random(20261231)

def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def smooth(a, b, t):
    x = clamp((t - a) / (b - a)); return x * x * (3 - 2 * x)
def lerp(a, b, x): return a + (b - a) * x
def srgb(c):
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c) + (1.0,)

# ---------------------------------------------------------------- materials
def mat(name, color, rough=0.8, metallic=0.0, alpha=None, emission=None, estr=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = srgb(color)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    if alpha is not None:
        bsdf.inputs["Alpha"].default_value = alpha
        m.surface_render_method = 'DITHERED'
    if emission:
        bsdf.inputs["Emission Color"].default_value = srgb(emission)
        bsdf.inputs["Emission Strength"].default_value = estr
    return m

def noise_bump(m, scale=6.0, strength=0.35, rough_var=True):
    nt = m.node_tree; bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 5.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = 0.08
    nt.links.new(tex.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mapping

# ---------------------------------------------------------------- environment
# world: deep night blue
world = bpy.data.worlds.new("night") if not scene.world else scene.world
scene.world = world; world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = srgb((0.03, 0.065, 0.12))
bg.inputs[1].default_value = 0.85

def plane(name, loc, size, material, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    ob = bpy.context.object; ob.name = name
    ob.dimensions = (size[0], size[1], 0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if material: ob.data.materials.append(material)
    return ob

# water everywhere
water_mat = mat("beel_water", (0.010, 0.045, 0.070), rough=0.42, metallic=0.0)
water_map = noise_bump(water_mat, scale=2.2, strength=0.18)
water = plane("water", (0, 0, -0.06), (160, 160), water_mat)

# mud strip (char/ail) along Y, hero walks on it toward -Y
mud_mat = mat("wet_mud_strip", (0.042, 0.029, 0.019), rough=0.95)
noise_bump(mud_mat, scale=9.0, strength=0.35)
bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=160, size=1,
                                location=(0, 0, 0))
mud = bpy.context.object; mud.name = "mud_strip"
mud.dimensions = (2.6, 70, 0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
for v in mud.data.vertices:
    edge = clamp((abs(v.co.x) - 0.55) / 0.75)
    v.co.z = 0.10 * (1 - edge) - 0.10 * edge + rng.uniform(-0.012, 0.012)
mud.data.materials.append(mud_mat)
for p in mud.data.polygons: p.use_smooth = True

# darker wet sheen strip centre
# no sheen strip: mud must not read as a road

# lily pads + a few flowers
lily_mat = mat("lily", (0.015, 0.06, 0.028), rough=1.0)
flower_mat = mat("shapla", (0.85, 0.55, 0.65), rough=0.6, emission=(0.4, 0.15, 0.2), estr=0.25)
for i in range(90):
    x = rng.choice([-1, 1]) * rng.uniform(1.7, 14)
    y = rng.uniform(-22, 26)
    r = rng.uniform(0.14, 0.42)
    bpy.ops.mesh.primitive_circle_add(vertices=14, radius=r, fill_type='NGON',
                                      location=(x, y, -0.035))
    ob = bpy.context.object; ob.name = f"lily{i}"
    ob.rotation_euler.z = rng.uniform(0, 6.28)
    ob.data.materials.append(lily_mat)
    if False:
        bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.07, radius2=0.015,
                                        depth=0.14, location=(x, y, 0.03))
        fl = bpy.context.object; fl.name = f"flower{i}"
        fl.data.materials.append(flower_mat)

# reeds / nolkhagra clusters (never blocking centre path)
reed_mat = mat("reed", (0.06, 0.18, 0.08), rough=0.9, emission=(0.02, 0.06, 0.03), estr=0.35)
reed_head = mat("reed_head", (0.25, 0.16, 0.08), rough=0.9)
for i in range(130):
    x = rng.choice([-1, 1]) * rng.uniform(1.55, 11)
    y = rng.uniform(-20, 24)
    h = rng.uniform(0.9, 1.9)
    lean = rng.uniform(-0.09, 0.09)
    bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=0.034, radius2=0.004,
                                    depth=h, location=(x, y, h / 2 - 0.08),
                                    rotation=(lean, rng.uniform(-0.09, 0.09), 0))
    ob = bpy.context.object; ob.name = f"reed{i}"
    ob.data.materials.append(reed_mat)
    if i % 3 == 0:
        bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.035, radius2=0.012,
                                        depth=0.30, location=(x + lean * h, y, h - 0.02),
                                        rotation=(lean, 0, 0))
        hd = bpy.context.object; hd.name = f"reedhead{i}"
        hd.data.materials.append(reed_head)

# low fog sheets (translucent, soft)
fog_mat = mat("fog", (0.55, 0.65, 0.75), rough=1.0, alpha=0.045)
fog_sheets = []
for i in range(0):
    x = rng.choice([-1, 1]) * rng.uniform(2.5, 13)
    y = rng.uniform(-18, 24)
    ob = plane(f"fog{i}", (x, y, rng.uniform(0.18, 0.55)),
               (rng.uniform(5, 11), rng.uniform(2.5, 5)), fog_mat)
    fog_sheets.append(ob)
# distant fog wall behind (+Y) so horizon melts into night, no village lights
# no fog wall (rectangle edge read as a structure)

# moon disc + halo
moon = plane("moon", (14, 42, 17), (3.4, 3.4),
             mat("moon", (0.9, 0.93, 0.95), emission=(0.85, 0.9, 1.0), estr=2.6),
             rot=(math.radians(90), 0, 0))
bpy.ops.mesh.primitive_circle_add(vertices=32, radius=1.7, fill_type='NGON',
                                  location=(14, 41.9, 17), rotation=(math.radians(90), 0, 0))
moon_disc = bpy.context.object; moon_disc.name = "moon_disc"
moon_disc.data.materials.append(bpy.data.materials["moon"])
if moon: bpy.data.objects.remove(moon, do_unlink=True)

# stars
star_mat = mat("star", (1, 1, 1), emission=(1, 1, 1), estr=1.6)
for i in range(70):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=6, ring_count=4, radius=rng.uniform(0.03, 0.07),
        location=(rng.uniform(-45, 45), rng.uniform(28, 55), rng.uniform(9, 30)))
    ob = bpy.context.object; ob.name = f"star{i}"; ob.data.materials.append(star_mat)

# fireflies
ff_mat = mat("firefly", (0.8, 1.0, 0.4), emission=(0.65, 1.0, 0.3), estr=3.0)
fireflies = []
for i in range(22):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=0.018,
        location=(rng.choice([-1, 1]) * rng.uniform(1.6, 6), rng.uniform(-14, 18), rng.uniform(0.4, 1.6)))
    ob = bpy.context.object; ob.name = f"firefly{i}"; ob.data.materials.append(ff_mat)
    fireflies.append((ob, ob.location.copy(), rng.uniform(0, 6.28)))

blob_mat = mat("blob_shadow", (0.0, 0.0, 0.0), rough=1.0, alpha=0.42)
def blob(name):
    bpy.ops.mesh.primitive_circle_add(vertices=20, radius=0.42, fill_type='NGON', location=(0, 0, 0.07))
    ob = bpy.context.object; ob.name = name; ob.scale = (0.85, 1.25, 1)
    ob.data.materials.append(blob_mat); return ob
hero_blob = blob("hero_blob"); ghost_blob = blob("ghost_blob")

# footprints revealed at each step plant (sync with audio steps)
STEP0, STEP_DT = 0.40, 0.58
step_times = [STEP0 + n * STEP_DT for n in range(31)]  # last 17.80
fp_mat = mat("footprint", (0.05, 0.035, 0.02), rough=0.15)
footprints = []

# ---------------------------------------------------------------- lights
def light(name, typ, loc, color, energy, rot=(0, 0, 0)):
    ld = bpy.data.lights.new(name, typ)
    ld.color = color; ld.energy = energy
    ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = rot
    return ob

moon_light = light("moonlight", 'SUN', (8, 18, 20), (0.55, 0.68, 0.95), 1.15,
                   rot=(math.radians(52), math.radians(12), math.radians(160)))
moon_light.data.angle = 0.06
moon_light.data.use_shadow = False
fill = light("face_fill", 'POINT', (0, -3, 1.8), (0.45, 0.58, 0.85), 17.0)
fill.data.use_shadow = False
ghost_face = light("ghost_face", 'POINT', (0, 0, 1.6), (0.55, 0.85, 0.70), 0.0)
ghost_face.data.use_shadow = False
fill.data.shadow_soft_size = 1.2

# ---------------------------------------------------------------- characters
hero_root = bpy.data.objects["hero_root"]
mother_root = bpy.data.objects["mother_root"]
hero_rig = bpy.data.objects["hero_rig"]
mother_rig = bpy.data.objects["mother_rig"]
lantern = bpy.data.objects["hero_lantern"]
basket = bpy.data.objects["hero_basket"]
lantern_light = bpy.data.objects["lantern_light"]
flame = bpy.data.objects["lantern_flame"]
ghost_light = bpy.data.objects.get("ghost_underlight")
FLAME_SCALE = flame.scale.copy()

# initial pose matrices (approved demo pose)
INIT = {}
for rig in (hero_rig, mother_rig):
    for pb in rig.pose.bones:
        INIT[(rig.name, pb.name)] = pb.matrix_basis.copy()

def restore(rig):
    for pb in rig.pose.bones:
        pb.matrix_basis = INIT[(rig.name, pb.name)].copy()
    bpy.context.view_layer.update()

def rotate_bone(rig, name, axis, degrees):
    if name not in rig.pose.bones or abs(degrees) < 0.001: return
    pb = rig.pose.bones[name]
    q = Quaternion(Vector(axis).normalized(), math.radians(degrees))
    m = (Matrix.Translation(pb.head) @ q.to_matrix().to_4x4()
         @ Matrix.Translation(-pb.head))
    pb.matrix = m @ pb.matrix
    bpy.context.view_layer.update()

# recreate ghost materials by tinting copies of the gentle ones
def _ghost_copy(gentle, ghost, tint, sat=0.22, val=1.25):
    if ghost in bpy.data.materials or gentle not in bpy.data.materials:
        return
    m = bpy.data.materials[gentle].copy(); m.name = ghost
    nt = m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf:
        inp = bsdf.inputs["Base Color"]
        if inp.links:
            src = inp.links[0].from_socket
            hs = nt.nodes.new("ShaderNodeHueSaturation")
            hs.inputs["Saturation"].default_value = sat
            hs.inputs["Value"].default_value = val
            mix = nt.nodes.new("ShaderNodeMixRGB"); mix.blend_type = 'MULTIPLY'
            mix.inputs["Fac"].default_value = 1.0
            mix.inputs["Color2"].default_value = srgb(tint)
            nt.links.new(src, hs.inputs["Color"])
            nt.links.new(hs.outputs["Color"], mix.inputs["Color1"])
            nt.links.new(mix.outputs["Color"], inp)
        else:
            inp.default_value = srgb(tint)
        bsdf.inputs["Roughness"].default_value = 0.55
for _g, _t in [("mother_body.body", (0.62, 0.78, 0.66)),
               ("mother_body.ears", (0.62, 0.78, 0.66)),
               ("mother_body.nipple", (0.4, 0.5, 0.45)),
               ("mother_body.genitals", (0.5, 0.62, 0.55)),
               ("mother_body.lips", (0.16, 0.05, 0.07)),
               ("mother_body.fingernails", (0.08, 0.08, 0.09)),
               ("mother_body.toenails", (0.08, 0.08, 0.09)),
               ("mother_body.long01", (0.35, 0.42, 0.40)),
               ("mother_body.high-poly", (0.05, 0.05, 0.06)),
               ("mother_body.eyebrow001", (0.2, 0.22, 0.2)),
               ("mother_body.eyelashes02", (0.1, 0.1, 0.1))]:
    _ghost_copy(_g, _g + "_ghost", _t)

# ghost material swap maps
GHOST_SWAP = {
    "mother_body": [("mother_body.body", "mother_body.body_ghost"),
                    ("mother_body.lips", "mother_body.lips_ghost"),
                    ("mother_body.fingernails", "mother_body.fingernails_ghost"),
                    ("mother_body.toenails", "mother_body.toenails_ghost"),
                    ("mother_body.ears", "mother_body.ears_ghost"),
                    ("mother_body.nipple", "mother_body.nipple_ghost"),
                    ("mother_body.genitals", "mother_body.genitals_ghost")],
    "mother_hair": [("mother_body.long01", "mother_body.long01_ghost")],
    "mother_eyes": [("mother_body.high-poly", "mother_body.high-poly_ghost")],
    "mother_brows": [("mother_body.eyebrow001", "mother_body.eyebrow001_ghost")],
    "mother_lashes": [("mother_body.eyelashes02", "mother_body.eyelashes02_ghost")],
}
ghost_props = [ob for ob in bpy.data.objects
               if ob.name.startswith("ghost_") and ob.type == 'MESH']
bindi = bpy.data.objects.get("mother_bindi")
def _descendants(root):
    out = [root]
    for ch in root.children:
        out += _descendants(ch)
    return out
MOTHER_OBJS = _descendants(mother_root)

def set_ghost(on):
    for obname, swaps in GHOST_SWAP.items():
        ob = bpy.data.objects.get(obname)
        if not ob: continue
        for slot in ob.material_slots:
            if not slot.material: continue
            for gentle, ghost in swaps:
                if on and slot.material.name == gentle and ghost in bpy.data.materials:
                    slot.material = bpy.data.materials[ghost]
                elif not on and slot.material.name == ghost:
                    slot.material = bpy.data.materials[gentle]
    for ob in ghost_props:
        ob.hide_render = not on
    if bindi: bindi.hide_render = on
    if ghost_light: ghost_light.hide_render = not on

# hero path: walks toward -Y, decelerates, stops ~18.3s (audio sync)
def hero_y(t):
    # integrate velocity profile analytically-ish with fine steps (cached)
    return HERO_Y[min(TOTAL, max(0, int(round(t * FPS))))]

HERO_Y = []
y = 7.0
for f in range(TOTAL + 1):
    HERO_Y.append(y)
    t = f / FPS
    v = 0.72 * (1 - smooth(16.6, 18.3, t))
    y -= v / FPS

for i, st in enumerate(step_times):
    side = 1 if i % 2 == 0 else -1
    bpy.ops.mesh.primitive_circle_add(vertices=16, radius=0.085, fill_type='NGON',
        location=(0.13 * side, hero_y(st) - 0.18, 0.062))
    ob = bpy.context.object; ob.name = f"footprint{i}"
    ob.scale = (0.75, 1.55, 1)
    ob.data.materials.append(fp_mat)
    footprints.append((ob, st))

# camera
cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.clip_end = 200
cam_data.dof.use_dof = False
cam_data.dof.aperture_fstop = 4.0

def look_at(ob, target):
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = (Vector(target) - ob.location).to_track_quat('-Z', 'Y')

def ghost_dist(t):
    pts = [(0, 11.0), (5, 9.0), (10, 6.2), (15, 4.4), (20, 3.1), (25, 2.25), (30, 2.05)]
    for (t0, d0), (t1, d1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            return lerp(d0, d1, smooth(t0, t1, t))
    return pts[-1][1]

def pose_hero(t):
    restore(hero_rig)
    walk_amp = 1 - smooth(16.6, 18.4, t)
    phase = math.pi * (t - STEP0) / STEP_DT
    swing = math.sin(phase) * walk_amp
    # legs: forward = -Y => negative X rotation
    for side, s in (("L", swing), ("R", -swing)):
        rotate_bone(hero_rig, f"upperleg01.{side}", (1, 0, 0), -17 * s)
        rotate_bone(hero_rig, f"upperleg02.{side}", (1, 0, 0), -6 * s)
        lift = max(0.0, math.cos(phase) * (1 if side == "L" else -1)) * walk_amp
        rotate_bone(hero_rig, f"lowerleg01.{side}", (1, 0, 0), 26 * lift)
        rotate_bone(hero_rig, f"foot.{side}", (1, 0, 0), 10 * s - 14 * lift)
    # arms hold lantern/basket: tiny counter-sway only
    pass
    pass
    # spine lean + breathing + fear tremble
    tremble = smooth(17.8, 19.0, t) * (1 - smooth(26.5, 27.4, t))
    rotate_bone(hero_rig, "spine01", (1, 0, 0), -3 - 2 * walk_amp + 0.7 * math.sin(t * 2.1))
    rotate_bone(hero_rig, "spine02", (0, 0, 1), 0.5 * tremble * math.sin(t * 31))
    # head: path gaze, uneasy glances 10-15, freeze at call, never turns back
    glance = (smooth(10.5, 11.2, t) - smooth(12.2, 12.9, t)) * 16 \
           - (smooth(13.4, 14.1, t) - smooth(14.8, 15.5, t)) * 13
    rotate_bone(hero_rig, "neck01", (0, 0, 1), glance)
    rotate_bone(hero_rig, "head", (0, 0, 1), glance * 0.6)
    rotate_bone(hero_rig, "head", (1, 0, 0), -6 * walk_amp + 3 * smooth(15.5, 17.0, t))
    # jaw drops in fear after mother's call
    jaw = smooth(15.6, 16.6, t) * (1 - smooth(24.5, 26.0, t))
    rotate_bone(hero_rig, "jaw", (1, 0, 0), -13 * jaw)
    # root motion
    bob = 0.028 * abs(math.sin(phase)) * walk_amp
    shift = 0.05 * smooth(19.3, 19.7, t) * (1 - smooth(20.2, 20.8, t))
    hero_root.location = (0.03 * swing + shift + 0.004 * tremble * math.sin(t * 29),
                          hero_y(t), 0.02 + bob)
    hero_root.rotation_euler = (0, 0, 0)
    # lantern / basket sway
    pass  # lantern/basket stay gripped; flicker sells the sway

def pose_mother(t):
    restore(mother_rig)
    dist = ghost_dist(t)
    gy = hero_y(t) + dist
    glide_bob = 0.02 * math.sin(t * 1.4)
    mother_root.location = (0.55, gy, 0.10 + glide_bob)  # on water, beside mud
    mother_root.rotation_euler = (0, 0, 0)
    for ob in MOTHER_OBJS:
        if ob.name.startswith("ghost_") and ob.type == 'MESH':
            ob.hide_render = (t < 20.0) or (t < 5.5)
        elif ob.name == "mother_bindi":
            ob.hide_render = (t < 5.5) or (t >= 20.0)
        else:
            ob.hide_render = t < 5.5
    # head tilt grows uncanny; jaw opens in ghost reveal
    tilt = 4 + 9 * smooth(19.0, 21.0, t)
    rotate_bone(mother_rig, "head", (0, 1, 0), tilt)
    rotate_bone(mother_rig, "neck01", (0, 1, 0), tilt * 0.4)
    rotate_bone(mother_rig, "jaw", (1, 0, 0), -16 * smooth(20.0, 22.0, t))
    # arms drift slightly forward as she nears
    reach = smooth(18.0, 24.0, t)
    pass
    pass
    if ghost_light:
        ghost_light.location = (0.55, gy - 0.55, 0.85)
        ghost_light.data.energy = 16.0 * smooth(20.0, 21.5, t) * (1 - 0.85 * smooth(27.2, 28.2, t))
        ghost_light.data.color = (0.45, 0.85, 0.65)
        ghost_light.data.use_shadow = False
    return gy

def set_lights(t):
    # lantern flicker, stronger 20-25.5, dies at 25.5
    flick = 0.10 * math.sin(t * 23) + 0.07 * math.sin(t * 41 + 1.7)
    gust = smooth(20.0, 24.5, t)
    flick *= (1 + 2.2 * gust)
    alive = 1 - smooth(25.35, 25.6, t)
    e = max(0.0, 34.0 * (1 + flick) * alive)
    if 25.0 < t < 25.6 and (int(t * FPS) % 3 == 0):
        e *= 0.25
    lantern_light.data.energy = e
    lantern_light.data.color = (1.0, 0.62, 0.28)
    lantern_light.data.shadow_soft_size = 0.06
    lantern_light.data.use_shadow = False
    flame.hide_render = alive <= 0.01
    s = max(0.01, alive * (1 + 0.25 * flick))
    flame.scale = (FLAME_SCALE.x * s, FLAME_SCALE.y * s, FLAME_SCALE.z * s * (1 + 0.4 * gust))
    # moon + fill dim into final darkness
    dark = 1 - 0.92 * smooth(27.2, 28.2, t)
    moon_light.data.energy = 1.15 * dark
    fill.data.energy = 17.0 * dark
    fill.location = (1.6, hero_y(t) - 3.2, 1.9)
    bg.inputs[1].default_value = 0.85 * dark

def set_camera(t):
    hy = hero_y(t); gy = hy + ghost_dist(t)
    if t < 5:
        x = lerp(2.6, 2.15, t / 5)
        cam.location = (x, hy - 5.4, 1.85)
        look_at(cam, (0, hy + 0.3, 1.02)); cam_data.lens = 45
        focus = (0, hy, 1.2)
    elif t < 10:
        u = (t - 5) / 5
        cam.location = (lerp(1.25, 1.05, u), hy - 1.75, 0.42)
        look_at(cam, (-0.05, hy + 0.55, 0.30)); cam_data.lens = 50
        focus = (0, hy, 0.3)
    elif t < 15:
        u = (t - 10) / 5
        cam.location = (lerp(-2.7, -2.35, u), hy - 3.5, 1.58)
        look_at(cam, (0, hy, 1.25)); cam_data.lens = 55
        focus = (0, hy, 1.4)
    elif t < 20:
        u = (t - 15) / 5
        cam.location = (lerp(0.95, 0.78, u), hy - lerp(1.85, 1.5, u), 1.66)
        look_at(cam, (0, hy - 0.05, 1.58)); cam_data.lens = 65
        focus = (0, hy, 1.6)
    elif t < 25:
        u = (t - 20) / 5
        cam.location = (lerp(3.1, 2.75, u), hy - 2.3, 1.72)
        look_at(cam, (0.22, hy + 1.15, 1.18)); cam_data.lens = 46
        focus = (0.3, gy, 1.35)
    else:
        u = clamp((t - 25) / 2.4)
        cam.location = (lerp(1.55, 1.25, u), gy - lerp(2.9, 2.35, u), 1.52)
        look_at(cam, (0.55, gy, 1.42)); cam_data.lens = 58
        focus = (0.55, gy, 1.45)
    cam_data.dof.focus_distance = (Vector(focus) - cam.location).length

def set_frame(frame):
    t = (frame - 1) / FPS
    set_ghost(t >= 20.0)
    pose_hero(t)
    pose_mother(t)
    set_lights(t)
    set_camera(t)
    # water ripple drift
    water_map.inputs["Location"].default_value = (t * 0.03, t * 0.05, 0)
    for ob, base, ph in fireflies:
        ob.location = (base.x + 0.35 * math.sin(t * 0.7 + ph),
                       base.y + 0.3 * math.cos(t * 0.5 + ph),
                       base.z + 0.18 * math.sin(t * 1.3 + ph * 2))
        ob.hide_render = (math.sin(t * 2.2 + ph * 3) < -0.55) or t > 27.2
    for ob, st in footprints:
        ob.hide_render = t < st
    ghost_face.location = (0.55, hero_y(t) + ghost_dist(t) - 1.15, 1.55)
    ghost_face.data.energy = 9.0 * smooth(20.0, 21.5, t) * (1 - 0.85 * smooth(27.2, 28.2, t))
    hero_blob.location = (0.12, hero_y(t) + 0.15, 0.07)
    ghost_blob.location = (0.67, hero_y(t) + ghost_dist(t) + 0.12, -0.02)
    ghost_blob.hide_render = t < 5.5
    bpy.context.view_layer.update()
    if os.environ.get("DEBUG_WRIST"):
        for rig in (hero_rig, mother_rig):
            print("WRIST", rig.name, [(b, tuple(round(v,2) for v in (rig.matrix_world @ rig.pose.bones[b].head))) for b in ("wrist.R","wrist.L","head")])
        print("BANGLES", [(n, tuple(round(v,2) for v in bpy.data.objects[n].matrix_world.translation)) for n in ("mother_bangleL0","mother_bangleR0")])
        print("LANTERN", tuple(round(v,2) for v in lantern.matrix_world.translation),
              "BASKET", tuple(round(v,2) for v in basket.matrix_world.translation),
              "HERO_ROOT", tuple(round(v,2) for v in hero_root.matrix_world.translation))
    return t

# ---------------------------------------------------------------- render setup
scene.render.engine = 'BLENDER_EEVEE_NEXT' if ARGS.engine == "eevee" else 'CYCLES'
if scene.render.engine == 'CYCLES':
    scene.cycles.samples = 16
    scene.cycles.device = 'CPU'
else:
    scene.eevee.taa_render_samples = 8
    if hasattr(scene.eevee, "shadow_ray_count"):
        scene.eevee.shadow_ray_count = 2
    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = False
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'Medium High Contrast'
scene.view_settings.exposure = 0.55
scene.render.image_settings.file_format = 'PNG'
os.makedirs(ARGS.out, exist_ok=True)

if os.environ.get("BEEL_FRAMES"):
    frames = [int(x) for x in os.environ["BEEL_FRAMES"].split(",")]
elif os.environ.get("BEEL_LOCAL"):
    frames = list(range(ARGS.start, ARGS.end + 1))
else:
    frames = list(range((ARGS.start - 1) * 15 + 1, ARGS.end * 15 + 1))
frames = [f for f in frames if 1 <= f <= TOTAL]
print("RENDER frames", frames[0], "-", frames[-1], "count", len(frames), flush=True)

t0 = time.time(); times = []
for f in frames:
    ts = time.time()
    set_frame(f)
    scene.render.filepath = os.path.join(ARGS.out, f"frame_{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    dt = time.time() - ts; times.append(dt)
    print(f"frame {f} {dt:.1f}s elapsed {time.time()-t0:.0f}s", flush=True)

with open(os.path.join(ARGS.out, "timing.json"), "w") as fh:
    json.dump({"frames": len(frames), "avg_s": sum(times) / max(1, len(times)),
               "total_s": time.time() - t0}, fh)
print("DONE", len(frames), "frames avg", sum(times) / max(1, len(times)))
