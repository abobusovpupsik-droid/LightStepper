"""Cycles studio renders and mechanism animation for the automatic blind.

Run with Blender's Python module available through PYTHONPATH, for example:
  PYTHONPATH=/home/user/.pydeps MODE=stills python3 blender_cycles.py
Coordinates in this file are millimetres until converted to metres by S.
The small adapter pilot is deliberately not dimensioned: the user's actual
installed fit is treated as valid. Only the beam's external diameter is used
for the winding calculations.
"""
import bpy
import math
import re
import os
import sys
import time
from pathlib import Path
from mathutils import Vector

ROOT = Path('/home/user')
OUT = ROOT / 'blind_project'
FRAMES = OUT / 'cycles_frames'
FRAMES.mkdir(parents=True, exist_ok=True)
S = 0.001
MODE = os.environ.get('MODE', 'stills')

# ---------------------------------------------------------------------------
# Geometry constants (mm)
BASE_TOP = -25.532291
BEAM_Y = -5.526041       # depth, aligned with the big leg hole
BEAM_Z = 150.0           # 150 mm above the lower plate
BEAM_X0, BEAM_X1 = 0.0, 150.0
BEAM_R = 8.5
BEAM_BORE_R = 6.0        # visual only; not a claimed measured dimension
FLANGE_R = 15.8
FLANGE_X0, FLANGE_X1 = 150.0, 160.0
FABRIC_X0, FABRIC_X1 = 12.5, 142.5
FABRIC_T = 0.30          # example thickness used by the calculations
FABRIC_L_ACTIVE = 204.34955290710354  # 150 mm drop + one remaining layer
DROP_MAX = 150.0

# ---------------------------------------------------------------------------
# Scene and materials
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
    # Do not remove materials still used by the default scene; objects are gone.
    pass
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.12
scene.render.threads_mode = 'FIXED'
scene.render.threads = 2
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.fps = 12
scene.view_settings.view_transform = 'AgX'
scene.view_settings.exposure = -1.0
scene.render.film_transparent = False
scene.world.use_nodes = True
world_bg = scene.world.node_tree.nodes.get('Background')
world_bg.inputs['Color'].default_value = (0.72, 0.76, 0.82, 1)
world_bg.inputs['Strength'].default_value = 0.8


def rgb(hex_value):
    h = hex_value.lstrip('#')
    vals = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    # Blender's base colour is linear; convert from sRGB for predictable colour.
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals) + (1,)


def material(name, color, roughness=0.45, metallic=0.0, fabric=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = rgb(color) if isinstance(color, str) else color
    p.inputs['Roughness'].default_value = roughness
    p.inputs['Metallic'].default_value = metallic
    if fabric:
        # Fine woven bump plus a soft fibre variation. No external textures.
        tex = nt.nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value = 420
        tex.inputs['Detail'].default_value = 3
        tex.inputs['Roughness'].default_value = 0.72
        coord = nt.nodes.new('ShaderNodeTexCoord')
        nt.links.new(coord.outputs['Generated'], tex.inputs['Vector'])
        bump = nt.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = 0.22
        bump.inputs['Distance'].default_value = 0.00012
        nt.links.new(tex.outputs['Fac'], bump.inputs['Height'])
        nt.links.new(bump.outputs['Normal'], p.inputs['Normal'])
        if 'Sheen Weight' in p.inputs:
            p.inputs['Sheen Weight'].default_value = 0.28
        # A second, directional wave gives a subtle woven direction.
        wave = nt.nodes.new('ShaderNodeTexWave')
        wave.wave_type = 'BANDS'
        wave.bands_direction = 'X'
        wave.inputs['Scale'].default_value = 180
        wave.inputs['Distortion'].default_value = 2.0
        nt.links.new(coord.outputs['Generated'], wave.inputs['Vector'])
        mix = nt.nodes.new('ShaderNodeMixRGB')
        mix.blend_type = 'MULTIPLY'
        mix.inputs[0].default_value = 0.18
        nt.links.new(tex.outputs['Fac'], mix.inputs[1])
        nt.links.new(wave.outputs['Color'], mix.inputs[2])
        nt.links.new(mix.outputs[0], bump.inputs['Height'])
    return m

WHITE = material('Warm white printed plastic', '#F2F3F1', 0.34)
WHITE_EDGE = material('White edge', '#FFFFFF', 0.28)
RED = material('Red anodised accent', '#D94B55', 0.32, 0.15)
BLUE = material('Blue anodised accent', '#3478C9', 0.32, 0.15)
BEIGE = material('Beige woven curtain', '#C9A27A', 0.82, fabric=True)
BEIGE_DARK = material('Beige hem', '#9C7B58', 0.78, fabric=True)
DARK = material('Graphite motor', '#080A0D', 0.68, 0.0)
_dark_bsdf = DARK.node_tree.nodes.get('Principled BSDF')
if 'Specular IOR Level' in _dark_bsdf.inputs:
    _dark_bsdf.inputs['Specular IOR Level'].default_value = 0.12
METAL = material('Brushed metal', '#AEB7C0', 0.25, 0.8)
PCB = material('Nano green PCB', '#17734D', 0.42)
CHIP = material('Black IC', '#11151B', 0.3)
GOLD = material('Gold contacts', '#D7A83E', 0.22, 0.75)
USB = material('USB silver', '#C7CDD2', 0.2, 0.85)
FLOOR = material('Studio floor', '#D9DDE2', 0.72)
BLACK = material('Cable black', '#20242A', 0.5)
YELLOW = material('LDR gold', '#E7B83F', 0.35, 0.25)


def assign(obj, mat):
    obj.data.materials.append(mat)
    return obj


def box(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.0):
    # Input and output are mm; Blender works in metres.
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0+x1)*S/2, (y0+y1)*S/2, (z0+z1)*S/2))
    o = bpy.context.object
    o.name = name
    o.dimensions = ((x1-x0)*S, (y1-y0)*S, (z1-z0)*S)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign(o, mat)
    if bevel:
        mod = o.modifiers.new('Soft printed edges', 'BEVEL')
        mod.width = bevel*S
        mod.segments = 3
    return o


def cylinder(name, x0, x1, radius, mat, cy=BEAM_Y, cz=BEAM_Z, n=48, inner=None):
    # Hollow cylinder along X, with annular end caps when inner is supplied.
    if inner is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=radius*S, depth=(x1-x0)*S,
                                            location=((x0+x1)*S/2, cy*S, cz*S),
                                            rotation=(0, math.pi/2, 0))
        o = bpy.context.object
        o.name = name
        assign(o, mat)
        return o
    verts, faces = [], []
    for x in (x0, x1):
        for r in (radius, inner):
            for i in range(n):
                a = 2*math.pi*i/n
                verts.append((x*S, (cy+r*math.cos(a))*S, (cz+r*math.sin(a))*S))
    # vertex layout: x0 outer, x0 inner, x1 outer, x1 inner
    for i in range(n):
        j = (i+1)%n
        o0, i0, o1, i1 = i, n+i, 2*n+i, 3*n+i
        oj, ij, o1j, i1j = j, n+j, 2*n+j, 3*n+j
        faces.extend([(o0, oj, o1j), (o0, o1j, o1),
                      (i0, i1, i1j), (i0, i1j, ij),
                      (o0, i0, ij), (o0, ij, oj),
                      (o1, o1j, i1j), (o1, i1j, i1)])
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    assign(o, mat)
    return o


def mesh_object(name, verts, faces, mat, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    assign(o, mat)
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    return o


def wire(name, points, color_mat, radius=0.65):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    cu.resolution_u = 12
    cu.bevel_depth = radius*S
    cu.bevel_resolution = 3
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(points)-1)
    for bp, p in zip(sp.bezier_points, points):
        bp.co = (p[0]*S, p[1]*S, p[2]*S)
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'
    o = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(o)
    assign(o, color_mat)
    return o

# ---------------------------------------------------------------------------
# Original printed meshes, read without altering models.md.
text = (ROOT / 'models.md').read_text(encoding='utf-8')
blocks = re.findall(r'```text\n(.*?)```', text, re.S)
assert len(blocks) == 3

def parse_block(block):
    triangles = []
    for line in block.strip().splitlines():
        pts = re.findall(r'\[\s*(-?(?:\d+(?:\.\d*)?|\.\d+))\s*,\s*(-?(?:\d+(?:\.\d*)?|\.\d+))\s*,\s*(-?(?:\d+(?:\.\d*)?|\.\d+))\s*\]', line)
        if len(pts) == 3:
            triangles.append([[float(a), float(b), float(c)] for a, b, c in pts])
    return triangles

BIG_LEG = parse_block(blocks[0])
SMALL_LEG = parse_block(blocks[1])
PLATE = parse_block(blocks[2])
SMALL_DY = BASE_TOP - (-23.151043)
# Align the original small-leg hole with the big-leg hole in the studio view.
SMALL_DZ_ALIGN = -3.704168


def original_mesh(name, triangles, transform, mat):
    verts, faces = [], []
    lookup = {}
    for tri in triangles:
        face = []
        for p in tri:
            q = transform(p)
            key = tuple(round(v, 9) for v in q)
            if key not in lookup:
                lookup[key] = len(verts)
                verts.append((q[0]*S, q[1]*S, q[2]*S))
            face.append(lookup[key])
        faces.append(face)
    return mesh_object(name, verts, faces, mat)


def big_transform(p):
    x, y, z = p
    return (x+145.0, z, y-BASE_TOP)


def small_transform(p):
    x, y, z = p
    return (x, z+1.852084+SMALL_DZ_ALIGN, y+SMALL_DY-BASE_TOP)


def plate_transform(p, top=False):
    x, y, z = p
    X = z + 83.905205
    Z = -x + 24.473959
    if top:
        Y = y + (154.467712 - (-25.26771))
    else:
        Y = y + (BASE_TOP - (-23.26771))
    return (X, Z, Y-BASE_TOP)

# Studio table and the printed frame.
box('Studio table', -180, 300, -150, 150, -14, -10, FLOOR, bevel=2)
box('Base parallelepiped', -10, 175, -45, 35, -10, -2, WHITE, bevel=1.2)
original_mesh('Original big leg vверх_и_низ', BIG_LEG, big_transform, WHITE)
original_mesh('Original small leg vверх_и_низ', SMALL_LEG, small_transform, WHITE)
original_mesh('Original lower plate', PLATE, lambda p: plate_transform(p, False), WHITE_EDGE)
original_mesh('Original upper plate', PLATE, lambda p: plate_transform(p, True), WHITE_EDGE)
# Red and blue lines requested on the white frame.
box('Red lower line', 0, 165, -36.0, -35.4, -0.4, 0.4, RED)
box('Blue lower line', 0, 165, 24.4, 25.0, -0.4, 0.4, BLUE)
box('Red upper line', 0, 165, -36.0, -35.4, 180.0, 180.8, RED)
box('Blue upper line', 0, 165, 24.4, 25.0, 180.0, 180.8, BLUE)
box('Red right leg line', 159.7, 160.3, -36.0, -35.4, 0, 180, RED)
box('Blue left leg line', -0.3, 0.3, -36.0, -35.4, 0, 180, BLUE)

# Beam, adapter and motor. The small pilot is hidden inside the beam and has no
# numerical diameter claim in the presentation.
cylinder('Constant hollow beam Ø17 × 150', BEAM_X0, BEAM_X1, BEAM_R, WHITE_EDGE, inner=BEAM_BORE_R, n=64)
cylinder('Adapter small inserted portion — fit accepted', 132, 150, 5.8, METAL, inner=2.5, n=40)
cylinder('Adapter wide flange Ø31.6 × 10', FLANGE_X0, FLANGE_X1, FLANGE_R, WHITE_EDGE, inner=2.5, n=64)
cylinder('Motor shaft', 160, 166, 2.5, METAL, n=32)
cylinder('Gearbox', 166, 182, 9.5, METAL, n=48)
cylinder('28BYJ-48 motor body', 182, 210, 14.0, DARK, n=64)
cylinder('Motor end cap', 209, 211, 10.0, METAL, n=48)
# Flange rotation marker.
marker = box('Flange rotation marker', 160.2, 161.0, BEAM_Y-0.8, BEAM_Y+0.8,
             BEAM_Z+9.2, BEAM_Z+10.8, RED, bevel=0.2)
marker_pivot = bpy.data.objects.new('Flange rotation axis', None)
bpy.context.collection.objects.link(marker_pivot)
marker_pivot.location = (0, BEAM_Y*S, BEAM_Z*S)
bpy.context.view_layer.update()
marker.parent = marker_pivot
marker.matrix_parent_inverse = marker_pivot.matrix_world.inverted()
# A small screw/detail on the motor.
cylinder('Motor rear detail', 211, 212, 5.0, DARK, n=32)

# Electronics platform and boards.
box('Electronics platform', 18, 150, -25, 16, 182, 184, WHITE_EDGE, bevel=0.5)
box('Red platform edge', 18, 150, -25.2, -24.4, 183.8, 184.3, RED)
box('Blue platform edge', 18, 150, 15.4, 16.2, 183.8, 184.3, BLUE)
# Nano: green PCB, USB, processor, headers and voltage regulator.
box('Arduino Nano PCB', 25, 65, -20, 10, 184, 185.6, PCB, bevel=0.25)
box('Nano USB connector', 25, 33, -18, -8, 184.8, 186.4, USB, bevel=0.3)
box('Nano ATmega', 37, 53, -12, 2, 185.6, 186.8, CHIP, bevel=0.2)
box('Nano regulator', 56, 62, -5, 1, 185.6, 186.5, METAL, bevel=0.15)
for x in range(28, 64, 3):
    box('Nano header', x, x+1.2, 7.5, 9.5, 185.6, 186.6, CHIP)
    box('Nano header', x, x+1.2, -19.5, -17.5, 185.6, 186.6, CHIP)
# ULN2003 board and chip.
box('ULN2003 PCB', 76, 116, -20, 10, 184, 185.6, PCB, bevel=0.25)
box('ULN2003 IC', 86, 103, -12, 2, 185.6, 186.8, CHIP, bevel=0.2)
box('ULN2003 terminals', 108, 115, -17, -11, 184.8, 186.0, BLUE, bevel=0.2)
box('ULN2003 power terminals', 108, 115, -9, -3, 184.8, 186.0, RED, bevel=0.2)
for x in range(79, 105, 3):
    box('Driver header', x, x+1.1, 7.5, 9.5, 185.6, 186.6, CHIP)
# LDR module and photosensitive disc.
box('LDR module', 126, 145, -20, -5, 184, 185.6, WHITE_EDGE, bevel=0.25)
cylinder('LDR sensor', 145, 151, 3.5, YELLOW, cy=-12.5, cz=184.8, n=32)
# Logic and sensor wires.
for pts, mat in [
    ([(65,8,184.8),(70,8,184.8),(76,8,184.8)], RED),
    ([(65,5,184.8),(70,5,184.8),(76,5,184.8)], BLUE),
    ([(65,2,184.8),(70,2,184.8),(76,2,184.8)], BLACK),
    ([(126,-12,184.8),(115,-12,184.8),(105,-12,184.8),(65,-12,184.8)], RED),
    ([(126,-15,184.8),(115,-15,184.8),(105,-15,184.8),(65,-15,184.8)], BLUE),
]:
    wire('Logic wire', pts, mat, 0.42)
# Four motor wires, routed outside the frame with smooth curves.
motor_wires = [
    ([(116,7,184.8),(125,22,190),(145,34,179),(170,28,169),(184,BEAM_Y+5,BEAM_Z+5)], RED),
    ([(116,4,184.8),(127,25,188),(148,37,175),(174,30,164),(184,BEAM_Y+2,BEAM_Z+2)], BLUE),
    ([(116,1,184.8),(128,28,186),(151,39,171),(176,31,159),(184,BEAM_Y-2,BEAM_Z-2)], YELLOW),
    ([(116,-2,184.8),(130,30,184),(153,40,167),(178,32,154),(184,BEAM_Y-5,BEAM_Z-5)], BLACK),
]
for pts, mat in motor_wires:
    wire('Motor phase wire', pts, mat, 0.65)
wire('Motor power red', [(116,-13,184.8),(135,-28,179),(165,-30,164),(184,BEAM_Y-8,BEAM_Z)], RED, 0.72)
wire('Motor power black', [(116,-16,184.8),(135,-31,175),(165,-33,160),(184,BEAM_Y-10,BEAM_Z)], BLACK, 0.72)
# Optional limit switches, visible but small.
box('Upper limit switch', 4, 12, -28, -20, 174, 178, CHIP, bevel=0.4)
box('Lower limit switch', 4, 12, -28, -20, 2, 6, CHIP, bevel=0.4)
wire('Limit switch wire', [(8,-24,184),(8,-28,180),(8,-24,178)], RED, 0.35)

# Laptop and USB cable are only shown in the power shot.
laptop_objects = []
laptop_objects.append(box('Laptop base', -125, -25, -55, 55, 0, 9, METAL, bevel=1.5))
laptop_objects.append(box('Laptop keyboard', -119, -31, -45, 40, 9.2, 10.0, CHIP, bevel=0.5))
laptop_objects.append(box('Laptop screen', -125, -121, -55, 55, 9, 95, METAL, bevel=1.0))
laptop_objects.append(box('Laptop display', -120.8, -120.2, -48, 48, 16, 87, DARK, bevel=0.5))
laptop_objects.append(box('Laptop USB port', -25, -23, -8, 8, 3, 7, USB, bevel=0.2))
usb_cable = wire('Laptop USB 5V cable', [(-23,0,5),(-5,-20,18),(5,-30,80),(18,-25,150),(25,-13,185.5)], BLACK, 1.0)
laptop_objects.append(usb_cable)

# ---------------------------------------------------------------------------
# Cloth: an Archimedean spiral for the wound part and a hanging, slightly folded
# sheet. The outer end is at the front of the roll, tangent to the hanging part.
roll_obj = mesh_object('Beige fabric roll', [], [], BEIGE, smooth=True)
sheet_obj = mesh_object('Beige hanging curtain', [], [], BEIGE, smooth=True)
seam_obj = mesh_object('Visible fabric layer seams', [], [], BEIGE_DARK, smooth=True)
end_seam_obj = mesh_object('Fabric end spiral', [], [], BEIGE_DARK, smooth=True)
hem = cylinder('Weighted beige hem', FABRIC_X0, FABRIC_X1, 0.6, BEIGE_DARK,
               cy=0, cz=0, n=24)
for o in (roll_obj, sheet_obj):
    mod = o.modifiers.new('Fabric thickness', 'SOLIDIFY')
    mod.thickness = FABRIC_T*S*0.5
    mod.offset = 0


def roll_radius(wound_length):
    return math.sqrt(BEAM_R*BEAM_R + wound_length*FABRIC_T/math.pi)


def update_mesh(obj, verts, faces):
    old = obj.data
    mat = old.materials[0] if len(old.materials) else None
    mesh = bpy.data.meshes.new(obj.name + ' mesh')
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if mat is not None:
        mesh.materials.append(mat)
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    for p in mesh.polygons:
        p.use_smooth = True


def set_cloth(drop):
    drop = max(0.0, min(DROP_MAX, float(drop)))
    wound = FABRIC_L_ACTIVE - drop
    r = roll_radius(wound)
    turns = max(0.0, (r-BEAM_R)/FABRIC_T)
    roll_obj.hide_render = True
    seam_obj.hide_render = True
    end_seam_obj.hide_render = True
    # Roll mesh, with the outer end at phi=0 (front, downward tangent).
    if wound > 0.2 and turns > 0.005:
        ntheta = max(40, int(turns*100)+1)
        nu = 12
        verts, faces = [], []
        seam_verts, seam_faces = [], []
        end_verts, end_faces = [], []
        for k in range(ntheta):
            theta = 2*math.pi*turns*k/(ntheta-1)
            rr = BEAM_R + FABRIC_T*theta/(2*math.pi)
            phi = theta - 2*math.pi*turns
            for j in range(nu+1):
                u = j/nu
                x = FABRIC_X0 + (FABRIC_X1-FABRIC_X0)*u
                fold = 0.00022*math.sin(3*math.pi*u)*math.sin(phi*2)
                verts.append((x*S, (BEAM_Y-rr*math.cos(phi)+fold)*S,
                              (BEAM_Z-rr*math.sin(phi)+fold*0.4)*S))
            # A narrow darker helical seam makes each physical layer readable.
            for x in (74.0, 76.0):
                seam_verts.append((x*S, (BEAM_Y-(rr+0.22)*math.cos(phi))*S,
                                   (BEAM_Z-(rr+0.22)*math.sin(phi))*S))
            # Flat spiral ribbon in the Y/Z plane, visible from the right end.
            for dr in (0.05, 0.55):
                end_verts.append(((FABRIC_X1+0.8)*S,
                                  (BEAM_Y-(rr+dr)*math.cos(phi))*S,
                                  (BEAM_Z-(rr+dr)*math.sin(phi))*S))
        for k in range(ntheta-1):
            for j in range(nu):
                a = k*(nu+1)+j
                b = a+1
                c = (k+1)*(nu+1)+j+1
                d = (k+1)*(nu+1)+j
                faces.append((a,b,c,d))
            a = 2*k
            seam_faces.append((a,a+1,a+3,a+2))
            end_faces.append((a,a+1,a+3,a+2))
        update_mesh(roll_obj, verts, faces)
        update_mesh(seam_obj, seam_verts, seam_faces)
        update_mesh(end_seam_obj, end_verts, end_faces)
        roll_obj.hide_render = False
        seam_obj.hide_render = False
        end_seam_obj.hide_render = False
    # Hanging sheet. Bottom edge is at z=BEAM_Z-drop; at 150 mm it reaches base.
    if drop > 0.4:
        nv = max(10, int(drop/4)+1)
        nu = 16
        verts, faces = [], []
        for k in range(nv):
            v = k/(nv-1)
            z = BEAM_Z - drop*v
            for j in range(nu+1):
                u = j/nu
                x = FABRIC_X0 + (FABRIC_X1-FABRIC_X0)*u
                # Small gravity-driven folds, largest toward the free bottom.
                fold = (0.0011*math.sin(3*math.pi*u)*math.sin(math.pi*v)
                        + 0.00035*math.sin(8*math.pi*u)*(0.15+0.85*v))
                y = BEAM_Y-r-0.8+fold
                verts.append((x*S, y*S, z*S))
        for k in range(nv-1):
            for j in range(nu):
                a = k*(nu+1)+j
                b = a+1
                c = (k+1)*(nu+1)+j+1
                d = (k+1)*(nu+1)+j
                faces.append((a,d,c,b))
        update_mesh(sheet_obj, verts, faces)
        sheet_obj.hide_render = False
        hem.hide_render = False
        hem.location = ((FABRIC_X0+FABRIC_X1)*S/2,
                        (BEAM_Y-r-0.8)*S, (BEAM_Z-drop+0.6)*S)
    else:
        sheet_obj.hide_render = True
        hem.hide_render = True
    # Rotation marker follows the change in roll turns.
    initial_turns = (roll_radius(FABRIC_L_ACTIVE)-BEAM_R)/FABRIC_T
    marker_pivot.rotation_euler.x = 2*math.pi*(initial_turns-turns)
    return r, turns

# ---------------------------------------------------------------------------
# Camera, lights and render helpers.
bpy.ops.object.camera_add()
cam = bpy.context.object
cam.name = 'Studio camera'
scene.camera = cam
cam.data.lens = 48
cam.data.sensor_width = 36
cam.data.clip_start = 0.001
cam.data.clip_end = 10


def point_camera(location_mm, target_mm, lens=48):
    cam.location = tuple(v*S for v in location_mm)
    target = Vector(tuple(v*S for v in target_mm))
    cam.rotation_euler = (target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.lens = lens


def area_light(name, location, energy, size, color=(1,1,1)):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = energy
    data.shape = 'DISK'
    data.size = size*S
    data.color = color
    o = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(o)
    o.location = tuple(v*S for v in location)
    target = Vector((75*S, 0, 90*S))
    o.rotation_euler = (target-o.location).to_track_quat('-Z','Y').to_euler()
    return o

area_light('Key softbox', (-80,-180,300), 6, 180, (1.0,0.93,0.84))
area_light('Fill softbox', (220,-100,220), 7, 150, (0.82,0.90,1.0))
area_light('Rim softbox', (100,150,260), 4, 130, (1.0,0.96,0.90))


def set_laptop(visible):
    for o in laptop_objects:
        o.hide_render = not visible


def render_still(name, drop=0, camera=(340,-500,300), target=(80,0,90), lens=42,
                 width=960, height=540, samples=24, laptop=False, show_motor_wires=True,
                 hide_leg=False, hide_drive=False):
    set_cloth(drop)
    set_laptop(laptop)
    leg = bpy.data.objects.get('Original big leg vверх_и_низ')
    old_leg_hide = leg.hide_render if leg else False
    accent = bpy.data.objects.get('Red right leg line')
    old_accent_hide = accent.hide_render if accent else False
    if hide_leg and leg:
        leg.hide_render = True
        if accent:
            accent.hide_render = True
    for o in scene.objects:
        if o.name.startswith('Motor phase wire') or o.name.startswith('Motor power'):
            o.hide_render = not show_motor_wires
    drive_states = []
    if hide_drive:
        drive_prefixes = ('Adapter ', 'Motor shaft', 'Gearbox', '28BYJ-48', 'Motor end cap',
                          'Motor rear detail', 'Flange rotation marker', 'Constant hollow beam')
        for o in scene.objects:
            if o.name.startswith(drive_prefixes):
                drive_states.append((o, o.hide_render))
                o.hide_render = True
    if os.environ.get('HIDE'):
        for hide_name in os.environ['HIDE'].split(','):
            if hide_name in bpy.data.objects:
                bpy.data.objects[hide_name].hide_render = True
    point_camera(camera, target, lens)
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.cycles.samples = samples
    scene.render.filepath = str(OUT / name)
    if os.environ.get('DEBUG'):
        for o in bpy.context.scene.objects:
            mats = [m.name for m in o.data.materials] if hasattr(o.data, 'materials') else []
            if os.environ.get('DEBUG_ALL') or any('Black' in m or 'Graphite' in m or 'Nano green' in m for m in mats):
                print('DEBUG_OBJECT', o.name, o.type, 'hide', o.hide_render, 'mats', mats,
                      'loc', tuple(round(v,4) for v in o.location), flush=True)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    if leg:
        leg.hide_render = old_leg_hide
    if accent:
        accent.hide_render = old_accent_hide
    for o, old_hide in drive_states:
        o.hide_render = old_hide
    print('STILL', name, 'seconds', round(time.time()-t,2), flush=True)


def render_fabric_end():
    set_cloth(0)
    set_laptop(False)
    allowed = {'Beige fabric roll', 'Visible fabric layer seams', 'Fabric end spiral'}
    for o in scene.objects:
        if o.type in {'MESH', 'CURVE'}:
            o.hide_render = o.name not in allowed
    point_camera((220,-15,150),(142,BEAM_Y,150),65)
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.cycles.samples = 32
    scene.render.filepath = str(OUT/'cycles_fabric_end.png')
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print('STILL cycles_fabric_end.png seconds',round(time.time()-t,2),flush=True)


def render_animation():
    set_laptop(False)
    point_camera((340,-500,300),(80,0,90),42)
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.cycles.samples = 5
    scene.cycles.adaptive_threshold = 0.18
    n = 72
    for direction in ('down','up'):
        for i in range(n):
            x = i/(n-1)
            if direction == 'down':
                drop = DROP_MAX * (x*x*(3-2*x))
            else:
                drop = DROP_MAX * (1 - x*x*(3-2*x))
            set_cloth(drop)
            scene.render.filepath = str(FRAMES / f'{direction}_{i:04d}.png')
            t = time.time()
            bpy.ops.render.render(write_still=True)
            print('FRAME', direction, i, '/', n-1, 'seconds', round(time.time()-t,2), flush=True)

if MODE == 'stills':
    render_still('cycles_wound.png', 0, camera=(340,-500,300), target=(80,0,90), lens=42, width=1280, height=720, samples=32)
    render_still('cycles_lowered.png', 150, camera=(340,-500,300), target=(80,0,90), lens=42, width=1280, height=720, samples=32)
    render_still('cycles_adapter.png', 0, camera=(280,-280,230), target=(145,0,145), lens=45,
                 width=1280, height=720, samples=32, show_motor_wires=False, hide_leg=True)
    render_still('cycles_motor.png', 0, camera=(300,-260,230), target=(180,0,150), lens=45,
                 width=1280, height=720, samples=32)
    render_still('cycles_fabric.png', 0, camera=(180,-220,190), target=(75,BEAM_Y-8,145), lens=45,
                 width=1280, height=720, samples=32, hide_leg=True, hide_drive=True,
                 show_motor_wires=False)
    render_still('cycles_electronics.png', 0, camera=(100,-185,285), target=(82,0,184), lens=48,
                 width=1280, height=720, samples=32, laptop=False)
    render_still('cycles_usb.png', 0, camera=(180,-390,260), target=(15,0,105), lens=42,
                 width=1280, height=720, samples=32, laptop=True)
    render_still('cycles_final.png', 150, camera=(340,-500,300), target=(80,0,90), lens=42,
                 width=1280, height=720, samples=32)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'blind_cycles_scene.blend'))
elif MODE == 'adapter':
    render_still('cycles_adapter.png', 0, camera=(280,-280,230), target=(145,0,145), lens=45,
                 width=1280, height=720, samples=32, show_motor_wires=False, hide_leg=True)
elif MODE == 'fabric':
    render_still('cycles_fabric.png', 0, camera=(180,-220,190), target=(75,BEAM_Y-8,145), lens=45,
                 width=1280, height=720, samples=32, hide_leg=True, hide_drive=True,
                 show_motor_wires=False)
elif MODE == 'details':
    render_still('cycles_adapter.png', 0, camera=(280,-280,230), target=(145,0,145), lens=45,
                 width=1280, height=720, samples=32, show_motor_wires=False, hide_leg=True)
    render_still('cycles_motor.png', 0, camera=(300,-260,230), target=(180,0,150), lens=45,
                 width=1280, height=720, samples=32)
    render_still('cycles_fabric.png', 0, camera=(180,-220,190), target=(75,BEAM_Y-8,145), lens=45,
                 width=1280, height=720, samples=32, hide_leg=True, hide_drive=True,
                 show_motor_wires=False)
elif MODE == 'fabric_end':
    render_fabric_end()
elif MODE == 'animation':
    render_animation()
elif MODE == 'test':
    render_still('cycles_test.png', float(os.environ.get('DROP', '150')), width=640, height=360, samples=8)
else:
    raise SystemExit('Unknown MODE: '+MODE)
