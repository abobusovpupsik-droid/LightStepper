"""Realistic conceptual scene for the automatic blind.

Assembly coordinates: X along the beam, Y vertical, Z depth. Units: mm.
The printed meshes are read from models.md by render_3d.py.
"""
import math
from pathlib import Path
import numpy as np

import render_3d as base
from render_zbuffer import rasterize

OUT = Path('/home/user/blind_project')

# ---------- Corrected mechanical geometry ----------
# Beam is a constant-diameter tube, not a cone.
BEAM_X0 = 0.0
BEAM_X1 = 150.0
BEAM_R = 8.5                 # Ø17 mm
BEAM_BORE_R = 6.0            # visual only; actual beam bore is unspecified
YC = 124.467705
ZC = -5.526041
BASE_TOP = -25.532291        # top of the lower printed plate
DROP_MAX = 150.0             # YC - DROP_MAX = BASE_TOP (approximately)
# 150 mm hanging travel plus one complete remaining layer (t=0.30 mm example).
FABRIC_L_ACTIVE = 204.34955290710354

# Small leg at the left edge; big leg at the right. The big leg is 15 mm thick:
# 5 mm of beam + 10 mm wide adapter flange = 15 mm.
SMALL_X = 0.0
BIG_X = 145.0
FLANGE_X0 = 150.0
FLANGE_X1 = 160.0
FLANGE_R = 15.8              # Ø31.6 mm
FLANGE_LEN = 10.0
PILOT_R = 5.8                # visual only; actual pilot diameter is unspecified
SHAFT_R = 2.5                # assumed 5 mm motor shaft

# Fabric width is slightly less than the clear distance between the legs.
FABRIC_X0 = 12.5
FABRIC_X1 = 142.5            # 130 mm wide
FABRIC_Z = -17.5             # in front of the beam, behind the front leg faces
FABRIC_THICKNESS = 0.3       # mm, example for calculations

# Colors: white printed parts, red/blue accents, beige fabric.
WHITE = (0.91, 0.92, 0.93)
WHITE_BRIGHT = (0.97, 0.97, 0.96)
WHITE_SHADE = (0.80, 0.83, 0.86)
RED = (0.82, 0.12, 0.16)
BLUE = (0.10, 0.32, 0.78)
FABRIC = (0.72, 0.58, 0.40)
FABRIC_LIGHT = (0.84, 0.72, 0.55)
DARK = (0.16, 0.18, 0.20)
METAL = (0.48, 0.52, 0.55)
PCB_GREEN = (0.10, 0.42, 0.25)
CHIP_BLACK = (0.07, 0.08, 0.09)
YELLOW = (0.95, 0.72, 0.15)

SMALL_DY = base.SMALL_DY
SMALL_DZ = base.SMALL_DZ


def small_point(p):
    x, y, z = p
    return (x + SMALL_X, y + SMALL_DY, z + SMALL_DZ)


def big_point(p):
    x, y, z = p
    return (x + BIG_X, y, z)


def plate_point(p, top=False):
    return base.plate_point(p, top=top)


def transform(mesh, fn):
    return [[fn(p) for p in tri] for tri in mesh]


def add(group, tris, color):
    if tris:
        group.append((tris, color))


def tube_x(x0, x1, ro, ri, cy=YC, cz=ZC, n=48, caps=True):
    """Hollow cylinder along X with annular end caps."""
    tris = []
    for i in range(n):
        a = 2 * math.pi * i / n
        b = 2 * math.pi * (i + 1) / n
        ca, sa = math.cos(a), math.sin(a)
        cb, sb = math.cos(b), math.sin(b)
        o0a = (x0, cy + ro * ca, cz + ro * sa)
        o0b = (x0, cy + ro * cb, cz + ro * sb)
        o1a = (x1, cy + ro * ca, cz + ro * sa)
        o1b = (x1, cy + ro * cb, cz + ro * sb)
        i0a = (x0, cy + ri * ca, cz + ri * sa)
        i0b = (x0, cy + ri * cb, cz + ri * sb)
        i1a = (x1, cy + ri * ca, cz + ri * sa)
        i1b = (x1, cy + ri * cb, cz + ri * sb)
        # Outer and inner walls.
        tris.extend([[o0a, o0b, o1b], [o0a, o1b, o1a]])
        tris.extend([[i0a, i1b, i0b], [i0a, i1a, i1b]])
        if caps:
            # Annular caps at both ends.
            tris.extend([[o0a, i0a, i0b], [o0a, i0b, o0b]])
            tris.extend([[o1a, o1b, i1b], [o1a, i1b, i1a]])
    return tris


def ring_x(x, radius, color_width=0.45, n=40):
    # A flat annular accent ring around a hole, axis X.
    return tube_x(x - 0.35, x + 0.35, radius + color_width,
                  max(0.1, radius - color_width), n=n, caps=True)


def segment_tube(p0, p1, radius=0.7, n=8):
    """Cylinder between two arbitrary 3D points, used for wires."""
    p0 = np.asarray(p0, dtype=float)
    p1 = np.asarray(p1, dtype=float)
    d = p1 - p0
    length = float(np.linalg.norm(d))
    if length < 1e-8:
        return []
    axis = d / length
    helper = np.array([0.0, 1.0, 0.0])
    if abs(float(axis @ helper)) > 0.9:
        helper = np.array([1.0, 0.0, 0.0])
    u = np.cross(axis, helper)
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    tris = []
    for i in range(n):
        a = 2 * math.pi * i / n
        b = 2 * math.pi * (i + 1) / n
        def point(p, angle):
            return tuple(p + radius * (math.cos(angle) * u + math.sin(angle) * v))
        a0 = point(p0, a); b0 = point(p0, b)
        a1 = point(p1, a); b1 = point(p1, b)
        tris.extend([[a0, b0, b1], [a0, b1, a1]])
        tris.append([tuple(p0), b0, a0])
        tris.append([tuple(p1), a1, b1])
    return tris


def wire(group, points, color, radius=0.65):
    for a, b in zip(points[:-1], points[1:]):
        add(group, segment_tube(a, b, radius=radius, n=7), color)


def box(x0, x1, y0, y1, z0, z1):
    return base.box(x0, x1, y0, y1, z0, z1)


def cyl_x(x0, x1, r0, r1=None, cy=YC, cz=ZC, n=32, caps=True):
    if r1 is None:
        r1 = r0
    return base.cylinder_x(x0, x1, r0, r1, cy=cy, cz=cz, n=n, caps=caps)


def helix_constant(x0, x1, radius, turns=3.0, samples=160):
    tris = []
    previous = None
    for i in range(samples + 1):
        t = i / samples
        x = x0 + (x1 - x0) * t
        theta = turns * 2 * math.pi * t
        r = radius + 0.12
        dx = 0.35
        a = (x - dx, YC + r * math.cos(theta), ZC + r * math.sin(theta))
        b = (x + dx, YC + r * math.cos(theta), ZC + r * math.sin(theta))
        if previous is not None:
            tris.extend([[previous[0], previous[1], b], [previous[0], b, a]])
        previous = (a, b)
    return tris


def add_electronics(group):
    # White electronics platform on the upper plate, with red/blue edge lines.
    add(group, box(18, 150, 156.5, 159.0, -25, 16), WHITE_BRIGHT)
    add(group, box(18, 150, 159.0, 159.35, -25.2, -24.4), RED)
    add(group, box(18, 150, 159.0, 159.35, 15.4, 16.2), BLUE)

    # Nano: green PCB, USB, ATmega chip and pin headers.
    add(group, box(25, 65, 159.35, 161.0, -20, 10), PCB_GREEN)
    add(group, box(25, 33, 159.3, 162.0, -18, -8), METAL)  # USB
    add(group, box(37, 53, 161.0, 162.2, -12, 2), CHIP_BLACK)
    for x in range(28, 64, 3):
        add(group, box(x, x + 1.2, 161.0, 162.0, 7.5, 9.5), CHIP_BLACK)
        add(group, box(x, x + 1.2, 161.0, 162.0, -19.5, -17.5), CHIP_BLACK)
    add(group, box(56, 62, 161.0, 162.0, -5, 1), METAL)

    # ULN2003 driver board.
    add(group, box(76, 116, 159.35, 161.0, -20, 10), PCB_GREEN)
    add(group, box(86, 103, 161.0, 162.2, -12, 2), CHIP_BLACK)
    add(group, box(108, 115, 159.3, 162.0, -17, -11), BLUE)
    add(group, box(108, 115, 159.3, 162.0, -9, -3), RED)
    for x in range(79, 105, 3):
        add(group, box(x, x + 1.1, 161.0, 162.0, 7.5, 9.5), CHIP_BLACK)

    # LDR module, deliberately outside the opaque upper plate.
    add(group, box(126, 145, 159.35, 161.0, -20, -5), WHITE_BRIGHT)
    add(group, cyl_x(145, 151, 3.5, cy=160.2, cz=-12.5, n=20), YELLOW)

    # Short Nano -> driver signal wires.
    wire(group, [(65, 160.5, 8), (70, 160.5, 8), (76, 160.5, 8)], RED, 0.45)
    wire(group, [(65, 160.5, 5), (70, 160.5, 5), (76, 160.5, 5)], BLUE, 0.45)
    wire(group, [(65, 160.5, 2), (70, 160.5, 2), (76, 160.5, 2)], DARK, 0.45)
    # LDR -> Nano wires.
    wire(group, [(126, 160.2, -12), (115, 160.2, -12), (105, 160.2, -12), (65, 160.2, -12)], RED, 0.45)
    wire(group, [(126, 160.2, -15), (115, 160.2, -15), (105, 160.2, -15), (65, 160.2, -15)], BLUE, 0.45)

    # Four motor wires from the driver to the motor, routed outside the frame.
    motor_points = [
        [(116, 160.5, 7), (125, 166, 22), (145, 155, 34), (170, 145, 28), (184, YC + 5, ZC)],
        [(116, 160.5, 4), (127, 164, 25), (148, 151, 37), (174, 140, 30), (184, YC + 2, ZC)],
        [(116, 160.5, 1), (128, 162, 28), (151, 147, 39), (176, 135, 31), (184, YC - 2, ZC)],
        [(116, 160.5, -2), (130, 160, 30), (153, 143, 40), (178, 130, 32), (184, YC - 5, ZC)],
    ]
    for pts, col in zip(motor_points, [RED, BLUE, YELLOW, DARK]):
        wire(group, pts, col, radius=0.7)
    # Power pair.
    wire(group, [(116, 160.5, -13), (135, 155, -28), (165, 140, -30), (184, YC, ZC - 8)], RED, 0.75)
    wire(group, [(116, 160.5, -16), (135, 151, -31), (165, 136, -33), (184, YC, ZC - 10)], DARK, 0.75)


def build_scene(drop_mm=0.0, angle=0.0, detail=True):
    """Build a scene at a given curtain drop (0 = wound, 150 = lowered)."""
    drop_mm = max(0.0, min(DROP_MAX, float(drop_mm)))
    group = []

    # White base parallelepiped and the two printed horizontal plates.
    add(group, box(-10, 175, -38.0, -27.532291, -45, 35), WHITE_BRIGHT)
    add(group, box(-10, 175, -27.7, -27.532291, -45.2, -44.4), RED)
    add(group, box(-10, 175, -27.7, -27.532291, 34.4, 35.2), BLUE)
    add(group, transform(base.PLATE, lambda p: plate_point(p, top=False)), WHITE)
    add(group, transform(base.PLATE, lambda p: plate_point(p, top=True)), WHITE)

    # Printed legs, aligned in Y/Z so their hole axes coincide.
    add(group, transform(base.BIG_LEG, big_point), WHITE)
    add(group, transform(base.SMALL_LEG, small_point), WHITE)

    # Red/blue accent lines on the plates and legs.
    add(group, box(0, 165, -25.65, -25.30, -35.3, -34.7), RED)
    add(group, box(0, 165, -25.65, -25.30, 23.7, 24.3), BLUE)
    add(group, box(0, 165, 154.35, 154.70, -35.3, -34.7), RED)
    add(group, box(0, 165, 154.35, 154.70, 23.7, 24.3), BLUE)
    add(group, box(159.7, 160.3, BASE_TOP, 154.4, -35.3, -34.7), RED)
    add(group, box(-0.3, 0.3, BASE_TOP, 154.4, -35.3, -34.7), BLUE)

    # Constant-diameter hollow beam and the separate adapter/flange.
    add(group, tube_x(BEAM_X0, BEAM_X1, BEAM_R, BEAM_BORE_R, n=56), WHITE_BRIGHT)
    add(group, tube_x(130, FLANGE_X0, PILOT_R, SHAFT_R, n=32), METAL)
    add(group, tube_x(FLANGE_X0, FLANGE_X1, FLANGE_R, SHAFT_R, n=56), WHITE_BRIGHT)
    # Hole accents: blue at the small leg, red at the big leg.
    add(group, ring_x(0.0, BEAM_R, 0.45, n=36), BLUE)
    add(group, ring_x(160.0, FLANGE_R, 0.55, n=44), RED)
    # Flange rotation marker, useful in the animation.
    marker_y = YC + 10.0 * math.cos(angle)
    marker_z = ZC + 10.0 * math.sin(angle)
    add(group, box(160.1, 161.0, marker_y - 0.8, marker_y + 0.8,
                   marker_z - 0.8, marker_z + 0.8), RED)

    # Motor, gearbox and shaft on the right, coaxial with the adapter.
    add(group, cyl_x(160, 166, SHAFT_R, n=20), METAL)
    add(group, cyl_x(166, 182, 9.5, n=36), METAL)
    add(group, cyl_x(182, 210, 14.0, n=44), DARK)
    add(group, cyl_x(209, 211, 10.0, n=32), METAL)

    # Electronics and wires.
    add_electronics(group)

    # Fabric roll and hanging sheet. At full drop one complete layer remains.
    wound_length = FABRIC_L_ACTIVE - drop_mm
    roll_r = math.sqrt(BEAM_R * BEAM_R + wound_length * FABRIC_THICKNESS / math.pi)
    if wound_length > 0.5 and roll_r - BEAM_R > 0.03:
        add(group, tube_x(FABRIC_X0, FABRIC_X1, roll_r, BEAM_R, n=48, caps=False), FABRIC)
        if detail and wound_length > 15:
            turns = max(1.0, wound_length / (2 * math.pi * roll_r))
            add(group, helix_constant(FABRIC_X0, FABRIC_X1, roll_r, turns=turns), FABRIC_LIGHT)
    if drop_mm > 0.2:
        # The user requested the curtain to descend from the beam's mid-height;
        # at 150 mm its lower edge reaches the top of the lower plate/base.
        add(group, base.sheet(FABRIC_X0, FABRIC_X1, YC, drop_mm, FABRIC_Z, n=16), FABRIC)
        add(group, box(FABRIC_X0, FABRIC_X1, YC - 0.25, YC + 0.25,
                       FABRIC_Z, ZC - BEAM_R), FABRIC)
        # Hem bar at the lower edge.
        add(group, cyl_x(FABRIC_X0, FABRIC_X1, 1.2, cy=YC - drop_mm, cz=FABRIC_Z, n=16), BLUE)

    return group, []


def render_still(drop_mm, path, width=1600, height=900, detail=True):
    group, transparent = build_scene(drop_mm=drop_mm, angle=0.0, detail=detail)
    raw = rasterize(group, transparent, width=width, height=height, supersample=2)
    raw.save(path)
    return raw


if __name__ == '__main__':
    render_still(0.0, OUT / '_realistic_wound_raw.png')
    render_still(150.0, OUT / '_realistic_lowered_raw.png')
    print('realistic raw stills saved')
