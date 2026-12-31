"""Beel scene v2 (real gait, weights restored, brighter). Beel scene 'Nam Dhore Dakis Na' 30s, 1280x720 24fps, Eevee.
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
        lite = os.path.join(d, "characters_lite_v2.blend")
        if not os.path.exists(lite):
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
bg.inputs[0].default_value = srgb((0.055, 0.10, 0.175))
bg.inputs[1].default_value = 1.55

def plane(name, loc, size, material, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=rot)
    ob = bpy.context.object; ob.name = name
    ob.dimensions = (size[0], size[1], 0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if material: ob.data.materials.append(material)
    return ob

# water everywhere
water_mat = mat("beel_water", (0.014, 0.046, 0.072), rough=0.32, metallic=0.0)
water_map = noise_bump(water_mat, scale=2.2, strength=0.18)
water = plane("water", (0, 0, -0.06), (160, 160), water_mat)

# mud strip (char/ail) along Y, hero walks on it toward -Y
mud_mat = mat("wet_mud_strip", (0.085, 0.062, 0.042), rough=0.96)
mud_mat.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.12
noise_bump(mud_mat, scale=9.0, strength=0.35)
bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=160, size=1,
                                location=(0, 0, 0))
mud = bpy.context.object; mud.name = "mud_strip"
mud.dimensions = (2.6, 70, 0)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
for v in mud.data.vertices:
    edge = clamp((abs(v.co.x) - 0.55) / 0.75)
    v.co.z = 0.02 * (1 - edge) - 0.10 * edge + rng.uniform(-0.012, 0.012)
mud.data.materials.append(mud_mat)
for p in mud.data.polygons: p.use_smooth = True

# darker wet sheen strip centre
# no sheen strip: mud must not read as a road

# lily pads + a few flowers
lily_mat = mat("lily", (0.03, 0.11, 0.05), rough=1.0)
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
reed_mat = mat("reed", (0.09, 0.24, 0.11), rough=0.9, emission=(0.03, 0.08, 0.04), estr=0.4)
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
foot_blob_L = blob("foot_blob_L"); foot_blob_R = blob("foot_blob_R")
for _fb in (foot_blob_L, foot_blob_R):
    _fb.scale = (0.42, 0.72, 1)

# footprints revealed at each step plant (sync with audio steps)
STEP0, STEP_DT = 0.40, 0.58
STEP_LEN = 0.48
SPEED = STEP_LEN / STEP_DT  # 0.828 m/s, stride 0.96 m, cycle 1.16 s
GHOST_X = 0.95
step_times = [STEP0 + n * STEP_DT for n in range(31)]  # last 17.80
fp_mat = mat("footprint", (0.045, 0.032, 0.02), rough=0.12)
footprints = []

# ---------------------------------------------------------------- lights
def light(name, typ, loc, color, energy, rot=(0, 0, 0)):
    ld = bpy.data.lights.new(name, typ)
    ld.color = color; ld.energy = energy
    ob = bpy.data.objects.new(name, ld); scene.collection.objects.link(ob)
    ob.location = loc; ob.rotation_euler = rot
    return ob

moon_light = light("moonlight", 'SUN', (8, 18, 20), (0.60, 0.72, 0.98), 2.3,
                   rot=(math.radians(52), math.radians(12), math.radians(160)))
moon_light.data.angle = 0.06
moon_light.data.use_shadow = True
fill = light("face_fill", 'POINT', (0, -3, 1.8), (0.50, 0.62, 0.90), 34.0)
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
# hair alpha textures render near-invisible in Eevee Next (bald look): solid hair
for _m in bpy.data.materials:
    if "long01" in _m.name or "short02" in _m.name:
        if _m.use_nodes:
            _bsdf = next((n for n in _m.node_tree.nodes
                          if n.type == 'BSDF_PRINCIPLED'), None)
            if _bsdf:
                for _l in list(_bsdf.inputs["Alpha"].links):
                    _m.node_tree.links.remove(_l)
                _bsdf.inputs["Alpha"].default_value = 1.0
hero_blob.hide_render = True
ghost_blob.hide_render = True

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
    v = SPEED * (1 - smooth(16.6, 18.3, t))
    y -= v / FPS

for i, st in enumerate(step_times):
    side = 1 if i % 2 == 0 else -1
    amp_st = 1 - smooth(16.6, 18.3, st)
    bpy.ops.mesh.primitive_circle_add(vertices=16, radius=0.085, fill_type='NGON',
        location=(0.13 * side, hero_y(st) - 0.29 * amp_st - 0.04, 0.028))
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

# ---------------------------------------------------------------- gait (v2)
# Foot-target-first: ankle trajectory per leg, 2-bone sagittal IK for hip/knee.
# Plant (contact) at t = STEP0 + n*STEP_DT (audio footsteps sync), left leg on
# even n. Stance 60% / swing 40% of the 1.16 s cycle. Stance ankle moves
# backward relative to root at exactly root speed => planted foot is
# world-stationary. Amplitude scales with speed while stopping.
CONTACT_F = SPEED * (2 * STEP_DT) * 0.60 / 2   # 0.288 m ahead at contact

def _pts(points, x):
    if x <= points[0][0]: return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            u = clamp((x - x0) / (x1 - x0)); u = u * u * (3 - 2 * u)
            return lerp(y0, y1, u)
    return points[-1][1]

def gait_ankle(u, amp):
    """u: leg cycle 0=contact. Returns (forward_m, ankle_z, foot_pitch_deg,
    toe_deg, stance). Forward positive = ahead of root (-Y world)."""
    if u < 0.60:  # stance
        s = u / 0.60
        f = CONTACT_F * (1 - 2 * s)
        z = _pts([(0, 0.088), (0.18, 0.072), (0.70, 0.070), (1, 0.115)], s)
        pitch = _pts([(0, -13), (0.20, 0), (0.65, 2), (0.85, 18), (1, 36)], s)
        toe = _pts([(0, -8), (0.5, 0), (1, 28)], s)
        stance = True
    else:  # swing: Hermite, end slopes match stance velocity (mud drag/lift)
        s = (u - 0.60) / 0.40
        f = -CONTACT_F - 0.384 * s + 2.88 * s * s - 1.92 * s ** 3
        f *= CONTACT_F / 0.288
        z = lerp(0.115, 0.088, s) + 0.115 * math.sin(math.pi * s) ** 1.15
        pitch = _pts([(0, 36), (0.15, 12), (0.40, -4), (0.75, -9), (1, -13)], s)
        toe = _pts([(0, 28), (0.3, 4), (1, -8)], s)
        stance = False
    return f * amp, 0.072 + (z - 0.072) * amp, pitch * amp, toe * amp, stance

# rest leg geometry per rig (for IK)
LEG = {}
for _rig in (hero_rig, mother_rig):
    for _side in ("L", "R"):
        _hip = _rig.data.bones[f"upperleg01.{_side}"].head_local
        _knee = _rig.data.bones[f"lowerleg01.{_side}"].head_local
        _ank = _rig.data.bones[f"foot.{_side}"].head_local
        LEG[(_rig.name, _side)] = {
            "L1": (_knee - _hip).length, "L2": (_ank - _knee).length,
            "thigh_rest": math.atan2(-(_knee.y - _hip.y), -(_knee.z - _hip.z)),
            "shin_rest": math.atan2(-(_ank.y - _knee.y), -(_ank.z - _knee.z)),
        }

def pose_leg(rig, side, ankle_target, pitch_deg, toe_deg, adduct_deg):
    """ankle_target: Vector in armature space. Rotations about world X
    (forward swing = negative), knee bend positive, toe-down positive."""
    g = LEG[(rig.name, side)]
    hip = rig.pose.bones[f"upperleg01.{side}"].head.copy()
    dy = ankle_target.y - hip.y
    dz = ankle_target.z - hip.z
    dist = clamp(math.hypot(dy, dz), abs(g["L1"] - g["L2"]) + 0.01,
                 g["L1"] + g["L2"] - 0.004)
    line = math.atan2(-dy, -dz)  # forward angle of hip->ankle line
    beta = math.acos(clamp((g["L1"]**2 + dist**2 - g["L2"]**2) /
                           (2 * g["L1"] * dist), -1, 1))
    thigh = line + beta
    knee_flex = math.pi - math.acos(clamp(
        (g["L1"]**2 + g["L2"]**2 - dist**2) / (2 * g["L1"] * g["L2"]), -1, 1))
    shin = thigh - knee_flex
    d_thigh = -math.degrees(thigh - g["thigh_rest"])
    d_knee = -math.degrees(shin - g["shin_rest"]) - d_thigh
    rotate_bone(rig, f"upperleg01.{side}", (1, 0, 0), d_thigh)
    rotate_bone(rig, f"lowerleg01.{side}", (1, 0, 0), d_knee)
    # solve adduction so ankle x hits target (no lateral foot slide)
    bpy.context.view_layer.update()
    hip = rig.pose.bones[f"upperleg01.{side}"].head.copy()
    ank = rig.pose.bones[f"foot.{side}"].head.copy()
    rel = ank - hip
    if abs(rel.z) > 0.2:
        theta = (ankle_target.x - ank.x) / rel.z
        rotate_bone(rig, f"upperleg01.{side}", (0, 1, 0), math.degrees(theta))
    d_foot = pitch_deg - (d_thigh + d_knee)
    rotate_bone(rig, f"foot.{side}", (1, 0, 0), d_foot)
    rotate_bone(rig, f"toe1-1.{side}", (1, 0, 0), toe_deg)
    return math.degrees(thigh), math.degrees(knee_flex)

def pose_arm(rig, side, forward_deg, elbow_extra=0.0):
    """Arm counter-swing: forward = negative X rotation."""
    rotate_bone(rig, f"upperarm01.{side}", (1, 0, 0), -forward_deg)
    elbow = -(7 * max(0.0, forward_deg) / 12.0) + 3 * max(0.0, -forward_deg) / 12.0
    rotate_bone(rig, f"lowerarm01.{side}", (1, 0, 0), elbow + elbow_extra)
    rotate_bone(rig, f"wrist.{side}", (1, 0, 0), forward_deg * 0.35)

# prop grip offsets at approved demo pose (lantern in right hand, basket left)
bpy.context.view_layer.update()
def _wrist_world(rig, side):
    return rig.matrix_world @ rig.pose.bones[f"wrist.{side}"].head
LANTERN_OFF = lantern.matrix_world.translation.copy() - _wrist_world(hero_rig, "R")
BASKET_OFF = basket.matrix_world.translation.copy() - _wrist_world(hero_rig, "L")
LANTERN_ROT = lantern.matrix_world.to_3x3().to_4x4()
BASKET_ROT = basket.matrix_world.to_3x3().to_4x4()

def _follow_prop(ob, wrist, offset, base_rot, grip_local, sway_x, sway_z):
    rot = (Matrix.Rotation(math.radians(sway_x), 4, 'X')
           @ Matrix.Rotation(math.radians(sway_z), 4, 'Z'))
    grip = Vector(grip_local)
    pos = wrist + offset - (rot @ grip - grip)
    ob.matrix_world = Matrix.Translation(pos) @ rot @ base_rot

def pose_hero(t):
    restore(hero_rig)
    amp = 1 - smooth(16.6, 18.3, t)          # stride shrinks as he stops
    p = (t - STEP0) / STEP_DT                # step count; plant at integers
    u_l = (p / 2) % 1.0
    u_r = (p / 2 + 0.5) % 1.0
    fwd_l = math.cos(2 * math.pi * u_l)      # +1 at left contact
    # pelvis: yaw / roll / pitch (root bone), shoulders counter-rotate
    rotate_bone(hero_rig, "root", (0, 0, 1), -7 * amp * fwd_l)
    rotate_bone(hero_rig, "root", (0, 1, 0), -3 * amp * math.cos(2 * math.pi * (u_l - 0.3)))
    tremble = smooth(17.8, 19.0, t) * (1 - smooth(26.5, 27.4, t))
    lean = 1.1 + 0.5 * amp
    for bn in ("spine05", "spine04", "spine03", "spine02"):
        rotate_bone(hero_rig, bn, (1, 0, 0), lean)
    rotate_bone(hero_rig, "spine03", (0, 0, 1), 6 * amp * fwd_l)
    rotate_bone(hero_rig, "spine02", (0, 0, 1), 0.5 * tremble * math.sin(t * 31))
    rotate_bone(hero_rig, "spine01", (1, 0, 0),
                1.0 + 0.6 * math.sin(t * 2.1) + 0.4 * tremble * math.sin(t * 27))
    # root motion: bob peak at passing (p=0.6,1.6), sway toward stance foot
    bob = amp * (-0.028 + 0.019 * math.cos(2 * math.pi * (p - 0.6)))
    sway = 0.028 * amp * math.sin(math.pi * (p - 0.1))
    shift = 0.05 * smooth(19.3, 19.7, t) * (1 - smooth(20.2, 20.8, t))
    root_x = sway + shift + 0.004 * tremble * math.sin(t * 29)
    hero_root.location = (root_x, hero_y(t), 0.035 + bob)
    hero_root.rotation_euler = (0, 0, 0)
    # legs via IK (ankle targets compensated for bob/sway so stance foot
    # stays planted in world space)
    for side, u in (("L", u_l), ("R", u_r)):
        f, z, pitch, toe, stance = gait_ankle(u, amp)
        desired_x = 0.13 if side == "L" else -0.13
        target = Vector((desired_x - root_x, -f, z - bob))
        pose_leg(hero_rig, side, target, pitch, toe, adduct_deg=6.0)
    # arms counter-swing (reduced: holding lantern / basket)
    pose_arm(hero_rig, "L", -11 * amp * fwd_l)
    pose_arm(hero_rig, "R", 11 * amp * fwd_l)
    # head: path gaze, uneasy glances, freeze at call, never turns back
    glance = (smooth(10.5, 11.2, t) - smooth(12.2, 12.9, t)) * 16 \
           - (smooth(13.4, 14.1, t) - smooth(14.8, 15.5, t)) * 13
    rotate_bone(hero_rig, "neck01", (0, 0, 1), glance - 2.5 * amp * fwd_l)
    rotate_bone(hero_rig, "head", (0, 0, 1), glance * 0.6)
    rotate_bone(hero_rig, "head", (1, 0, 0),
                7 * amp - 3 * smooth(15.5, 17.0, t) + 1.5 * tremble * math.sin(t * 23))
    jaw = smooth(15.6, 16.6, t) * (1 - smooth(24.5, 26.0, t))
    rotate_bone(hero_rig, "jaw", (1, 0, 0), -13 * jaw)
    # props follow wrists with pendulum sway lagging the gait
    bpy.context.view_layer.update()
    lag = 2 * math.pi * (p / 2) - 0.9
    _follow_prop(lantern, _wrist_world(hero_rig, "R"), LANTERN_OFF, LANTERN_ROT,
                 (0, 0, 0.285), 6 * amp * math.sin(lag) + 2 * tremble * math.sin(t * 19),
                 4 * amp * math.cos(lag))
    _follow_prop(basket, _wrist_world(hero_rig, "L"), BASKET_OFF, BASKET_ROT,
                 (0, 0, 0.33), 4.5 * amp * math.sin(lag + 0.4),
                 3 * amp * math.cos(lag + 0.4))

def pose_mother(t):
    restore(mother_rig)
    dist = ghost_dist(t)
    gy = hero_y(t) + dist
    glide_bob = 0.02 * math.sin(t * 1.4)
    mother_root.location = (GHOST_X, gy, -0.03 + glide_bob)  # glides on water
    mother_root.rotation_euler = (0, 0, 0)
    for ob in MOTHER_OBJS:
        if ob.name.startswith("ghost_") and ob.type == 'MESH':
            ob.hide_render = (t < 20.0) or (t < 5.5)
        elif ob.name == "mother_bindi":
            ob.hide_render = (t < 5.5) or (t >= 20.0)
        else:
            ob.hide_render = t < 5.5
    # intentional glide, but alive: pelvis sway, subtle legs under sari,
    # arms sway, head tilt grows uncanny
    p = (t - STEP0) / STEP_DT + 0.5          # offset from hero steps
    u_l = (p / 2) % 1.0
    u_r = (p / 2 + 0.5) % 1.0
    fwd_l = math.cos(2 * math.pi * u_l)
    sway_amp = 0.55 + 0.45 * smooth(5.5, 15.0, t)
    rotate_bone(mother_rig, "root", (0, 0, 1), -4 * sway_amp * fwd_l)
    rotate_bone(mother_rig, "root", (0, 1, 0),
                -2.5 * sway_amp * math.cos(2 * math.pi * (u_l - 0.3)))
    for bn in ("spine05", "spine04", "spine03"):
        rotate_bone(mother_rig, bn, (1, 0, 0), 1.6)
    rotate_bone(mother_rig, "spine03", (0, 0, 1), 4 * sway_amp * fwd_l)
    rotate_bone(mother_rig, "spine02", (0, 1, 0), 2.0 * math.sin(t * 0.9))
    for side, u in (("L", u_l), ("R", u_r)):
        f, z, pitch, toe, stance = gait_ankle(u, 0.38 * sway_amp)
        desired_x = 0.12 if side == "L" else -0.12
        target = Vector((desired_x, -f, z))
        pose_leg(mother_rig, side, target, pitch * 0.6, toe * 0.6, adduct_deg=4.0)
    reach = smooth(18.0, 24.0, t)
    pose_arm(mother_rig, "L", -15 * sway_amp * fwd_l + 10 * reach, elbow_extra=-6 * reach)
    pose_arm(mother_rig, "R", 15 * sway_amp * fwd_l + 10 * reach, elbow_extra=-6 * reach)
    tilt = 4 + 9 * smooth(19.0, 21.0, t) + 1.5 * math.sin(t * 0.7)
    rotate_bone(mother_rig, "head", (0, 1, 0), tilt)
    rotate_bone(mother_rig, "neck01", (0, 1, 0), tilt * 0.4)
    rotate_bone(mother_rig, "head", (1, 0, 0), 1 + 2 * smooth(20.0, 22.0, t))
    rotate_bone(mother_rig, "jaw", (1, 0, 0), -22 * smooth(20.0, 22.0, t))
    if ghost_light:
        ghost_light.location = (GHOST_X, gy - 0.55, 0.85)
        ghost_light.data.energy = 22.0 * smooth(20.0, 21.5, t) * (1 - 0.85 * smooth(27.2, 28.2, t))
        ghost_light.data.color = (0.45, 0.85, 0.65)
        ghost_light.data.use_shadow = False
    return gy

def set_lights(t):
    # lantern flicker, stronger 20-25.5, dies at 25.5
    flick = 0.10 * math.sin(t * 23) + 0.07 * math.sin(t * 41 + 1.7)
    gust = smooth(20.0, 24.5, t)
    flick *= (1 + 2.2 * gust)
    alive = 1 - smooth(25.35, 25.6, t)
    e = max(0.0, 40.0 * (1 + flick) * alive)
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
    moon_light.data.energy = 2.3 * dark
    fill.data.energy = 28.0 * dark
    fill.location = (1.6, hero_y(t) - 3.2, 1.9)
    bg.inputs[1].default_value = 1.55 * dark

def set_camera(t):
    hy = hero_y(t); gy = hy + ghost_dist(t)
    if os.environ.get("BEEL_SIDE"):
        cam.location = (4.7, hy + 0.15, 1.05)
        look_at(cam, (0, hy, 0.88)); cam_data.lens = 50
        cam_data.dof.focus_distance = 4.7
        return
    if t < 5:
        x = lerp(2.45, 2.05, t / 5)
        cam.location = (x, hy - 4.7, 1.62)
        look_at(cam, (0, hy + 0.25, 0.92)); cam_data.lens = 47
        focus = (0, hy, 1.2)
    elif t < 10:
        u = (t - 5) / 5
        cam.location = (lerp(1.2, 1.02, u), hy - 1.65, 0.38)
        look_at(cam, (-0.05, hy + 0.45, 0.26)); cam_data.lens = 50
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
        cam.location = (GHOST_X + lerp(0.85, 0.62, u), gy - lerp(2.9, 2.35, u), 1.52)
        look_at(cam, (GHOST_X, gy, 1.42)); cam_data.lens = 58
        focus = (GHOST_X, gy, 1.45)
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
    ghost_face.location = (GHOST_X, hero_y(t) + ghost_dist(t) - 1.15, 1.55)
    ghost_face.data.energy = 14.0 * smooth(20.0, 21.5, t) * (1 - 0.85 * smooth(27.2, 28.2, t))
    hero_blob.location = (0.12, hero_y(t) + 0.15, 0.026)
    ghost_blob.location = (GHOST_X + 0.12, hero_y(t) + ghost_dist(t) + 0.12, -0.045)
    bpy.context.view_layer.update()
    for _fb, _side in ((foot_blob_L, "L"), (foot_blob_R, "R")):
        _ank = hero_rig.matrix_world @ hero_rig.pose.bones[f"foot.{_side}"].head
        _fb.location = (_ank.x, _ank.y - 0.04, 0.027)
        _h = clamp(1 - max(0.0, _ank.z - 0.09) / 0.16)
        _fb.scale = (0.42 * _h + 0.05, 0.72 * _h + 0.05, 1)
    ghost_blob.hide_render = True
    bpy.context.view_layer.update()
    if os.environ.get("DEBUG_WRIST"):
        for rig in (hero_rig, mother_rig):
            print("WRIST", rig.name, [(b, tuple(round(v,2) for v in (rig.matrix_world @ rig.pose.bones[b].head))) for b in ("wrist.R","wrist.L","head")])
        print("BANGLES", [(n, tuple(round(v,2) for v in bpy.data.objects[n].matrix_world.translation)) for n in ("mother_bangleL0","mother_bangleR0")])
        print("LANTERN", tuple(round(v,2) for v in lantern.matrix_world.translation),
              "BASKET", tuple(round(v,2) for v in basket.matrix_world.translation),
              "HERO_ROOT", tuple(round(v,2) for v in hero_root.matrix_world.translation))
    return t

# ---------------------------------------------------------------- verify mode
if os.environ.get("BEEL_VERIFY"):
    def _eval_verts(ob):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg); me = ev.to_mesh()
        ws = [ev.matrix_world @ v.co for v in me.vertices]
        ev.to_mesh_clear()
        return ws
    def _bone(rig, name):
        return rig.matrix_world @ rig.pose.bones[name].head
    # displacement between left-contact frame and passing frame
    set_frame(25)   # t=1.0, just after left plant (0.98)
    body_a = _eval_verts(bpy.data.objects["hero_body"])
    lungi_a = _eval_verts(bpy.data.objects["lungi"])
    wrist_a = {s: _bone(hero_rig, f"wrist.{s}") for s in "LR"}
    foot_a = {s: _bone(hero_rig, f"foot.{s}") for s in "LR"}
    set_frame(37)   # t=1.5, opposite split
    body_b = _eval_verts(bpy.data.objects["hero_body"])
    lungi_b = _eval_verts(bpy.data.objects["lungi"])
    wrist_b = {s: _bone(hero_rig, f"wrist.{s}") for s in "LR"}
    foot_b = {s: _bone(hero_rig, f"foot.{s}") for s in "LR"}
    root_shift = Vector((0, hero_y(1.5) - hero_y(1.0), 0))
    disp = [(a - (b - root_shift)).length for a, b in zip(body_a, body_b)]
    low = [d for d, a in zip(disp, body_a) if a.z < 0.18]
    lungi_disp = [(a - (b - root_shift)).length for a, b in zip(lungi_a, lungi_b)]
    print("VERIFY body verts", len(body_a),
          "max_disp %.3f" % max(disp),
          "mean_disp %.3f" % (sum(disp) / len(disp)),
          "foot_region_max %.3f" % max(low),
          "lungi_max %.3f" % max(lungi_disp))
    for s in "LR":
        print("VERIFY wrist", s, "disp_rel_root %.3f" % (wrist_a[s] - (wrist_b[s] - root_shift)).length,
              "foot", s, "disp_rel_root %.3f" % (foot_a[s] - (foot_b[s] - root_shift)).length)
    # stance-foot world drift over one left stance (plant 0.98 -> toe-off 1.676)
    for side, t0 in (("R", 0.98), ("L", 1.56)):
        rows = []
        for i in range(18):
            t = t0 + i * (0.696 / 17)
            set_frame(int(round(t * FPS)) + 1)
            ank = _bone(hero_rig, f"foot.{side}")
            toe = _bone(hero_rig, f"toe1-1.{side}")
            rows.append((t, ank.copy(), toe.copy()))
        mid = [r for r in rows if 0.15 < (r[0] - t0) / 0.696 < 0.75]
        drift_y = max(r[1].y for r in mid) - min(r[1].y for r in mid)
        drift_x = max(r[1].x for r in mid) - min(r[1].x for r in mid)
        per_frame = max(abs(rows[i+1][1].y - rows[i][1].y) for i in range(3, 13))
        print("VERIFY stance", side,
              "ankle_y_drift_midstance %.4f" % drift_y,
              "ankle_x_drift %.4f" % drift_x,
              "max_dy_per_sample %.4f" % per_frame,
              "ankle_z_range %.3f..%.3f" % (min(r[1].z for r in rows),
                                            max(r[1].z for r in rows)))
        print("VERIFY plant", side, "t %.2f ankle" % t0,
              tuple(round(v, 3) for v in rows[0][1]),
              "toeoff ankle", tuple(round(v, 3) for v in rows[-1][1]))
    # sole height at contact / passing, swing clearance
    for fr in (25, 31, 37, 43):
        set_frame(fr)
        vs = _eval_verts(bpy.data.objects["hero_body"])
        t = (fr - 1) / FPS
        print("VERIFY frame", fr, "t %.2f" % t,
              "sole_min_z %.3f" % min(v.z for v in vs),
              "ankleL", tuple(round(v, 3) for v in _bone(hero_rig, "foot.L")),
              "ankleR", tuple(round(v, 3) for v in _bone(hero_rig, "foot.R")),
              "kneeL", tuple(round(v, 3) for v in _bone(hero_rig, "lowerleg01.L")),
              "wristR", tuple(round(v, 3) for v in _bone(hero_rig, "wrist.R")),
              "lantern", tuple(round(v, 3) for v in lantern.matrix_world.translation))
    print("VERIFY DONE")
    raise SystemExit(0)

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
scene.render.resolution_percentage = int(os.environ.get('BEEL_RES', '100'))
scene.render.fps = FPS
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'Medium Contrast'
scene.view_settings.exposure = 1.0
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
