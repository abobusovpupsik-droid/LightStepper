import re
import math
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from PIL import Image

ROOT = Path('/home/user')
OUT = ROOT / 'blind_project'

# ---------- Read the original meshes without changing their triangles ----------
text = (ROOT / 'models.md').read_text(encoding='utf-8')
blocks = re.findall(r'```text\n(.*?)```', text, re.S)
assert len(blocks) == 3, len(blocks)


def parse_block(block):
    triangles = []
    for line in block.strip().splitlines():
        pts = re.findall(r'\[\s*(-?(?:\d+(?:\.\d*)?|\.\d+))\s*,\s*(-?(?:\d+(?:\.\d*)?|\.\d+))\s*,\s*(-?(?:\d+(?:\.\d*)?|\.\d+))\s*\]', line)
        assert len(pts) == 3, line
        triangles.append([[float(a), float(b), float(c)] for a, b, c in pts])
    return triangles


BIG_LEG = parse_block(blocks[0])
SMALL_LEG = parse_block(blocks[1])
PLATE = parse_block(blocks[2])
assert (len(BIG_LEG), len(SMALL_LEG), len(PLATE)) == (128, 96, 12)

# ---------- Assembly coordinates ----------
# X: along the blind beam, left -> right.
# Y: vertical, up.
# Z: depth of the frame.
# The two horizontal plates are rotated so their 165 mm side is along X
# and their 60 mm side is along Z. The legs keep their original orientation.
BIG_BOTTOM = -25.532291
BIG_TOP = 154.467712
BIG_Z_MIN = -35.526039
SMALL_BOTTOM = -23.151043
SMALL_Z_MIN = -33.673958
SMALL_DY = BIG_BOTTOM - SMALL_BOTTOM
SMALL_DZ = BIG_Z_MIN - SMALL_Z_MIN

# User's clarification: small leg on the left, big leg on the right.
# The 150 mm beam runs from X=5 to X=155. The left leg is X=5..15,
# so 10 mm of beam is inserted into it. The right leg is X=140..155,
# so the big end is completely inside the right leg. The plate ends at X=165,
# leaving the requested 10 mm at the right.
SMALL_X = 5.0
BIG_X = 140.0
BEAM_X0 = 5.0
BEAM_X1 = 155.0
YC = 124.467705
ZC = -5.526041
R_SMALL = 8.5
R_BIG = 15.8


def big_leg_point(p):
    x, y, z = p
    return (x + BIG_X, y, z)


def small_leg_point(p):
    x, y, z = p
    return (x + SMALL_X, y + SMALL_DY, z + SMALL_DZ)


def plate_point(p, top=False):
    x, y, z = p
    # A proper 90-degree rotation about vertical Y, followed by placement.
    X = z + 83.905205                 # original Z length 165 -> assembly X
    Z = -x + 24.473959                # original X width 60 -> assembly Z
    if top:
        # Original minimum Y becomes the bottom surface of the upper plate.
        Y = y + (BIG_TOP - (-25.26771))
    else:
        # Original maximum Y becomes the top surface of the lower plate.
        Y = y + (BIG_BOTTOM - (-23.26771))
    return (X, Y, Z)


def transform_mesh(mesh, fn):
    return [[fn(p) for p in tri] for tri in mesh]


# ---------- Simple solid shapes ----------
def box(x0, x1, y0, y1, z0, z1):
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4), (3, 7, 6), (3, 6, 2),
        (0, 4, 7), (0, 7, 3), (1, 2, 6), (1, 6, 5),
    ]
    return [[v[i] for i in f] for f in faces]


def cylinder_x(x0, x1, r0, r1, cy=YC, cz=ZC, n=48, caps=True):
    # A tapered cylinder along X. Used for the beam, fabric roll and motor.
    tris = []
    for i in range(n):
        a = 2 * math.pi * i / n
        b = 2 * math.pi * (i + 1) / n
        p0 = (x0, cy + r0 * math.cos(a), cz + r0 * math.sin(a))
        p1 = (x0, cy + r0 * math.cos(b), cz + r0 * math.sin(b))
        p2 = (x1, cy + r1 * math.cos(b), cz + r1 * math.sin(b))
        p3 = (x1, cy + r1 * math.cos(a), cz + r1 * math.sin(a))
        tris.extend([[p0, p1, p2], [p0, p2, p3]])
    if caps:
        # Caps, using a center vertex for each end.
        c0 = (x0, cy, cz)
        c1 = (x1, cy, cz)
        for i in range(n):
            a = 2 * math.pi * i / n
            b = 2 * math.pi * (i + 1) / n
            q0 = (x0, cy + r0 * math.cos(a), cz + r0 * math.sin(a))
            q1 = (x0, cy + r0 * math.cos(b), cz + r0 * math.sin(b))
            q2 = (x1, cy + r1 * math.cos(b), cz + r1 * math.sin(b))
            q3 = (x1, cy + r1 * math.cos(a), cz + r1 * math.sin(a))
            tris.append([c0, q1, q0])
            tris.append([c1, q3, q2])
    return tris


def beam_radius(x):
    return R_SMALL + (x - BEAM_X0) / (BEAM_X1 - BEAM_X0) * (R_BIG - R_SMALL)


def fabric_helix(x0, x1, extra_radius, turns=3.0, samples=240):
    # A narrow helical ribbon makes the wound state readable in a still image.
    # It is schematic, not a claim about the exact number of fabric turns.
    tris = []
    previous = None
    for i in range(samples + 1):
        t = i / samples
        x = x0 + (x1 - x0) * t
        theta = turns * 2 * math.pi * t
        r = beam_radius(x) + extra_radius + 0.12
        dx = 0.45
        p_a = (x - dx, YC + r * math.cos(theta), ZC + r * math.sin(theta))
        p_b = (x + dx, YC + r * math.cos(theta), ZC + r * math.sin(theta))
        if previous is not None:
            tris.extend([[previous[0], previous[1], p_b], [previous[0], p_b, p_a]])
        previous = (p_a, p_b)
    return tris


def sheet(x0, x1, y_top, drop, z, n=12):
    # A thin curtain sheet in the X-Y plane. Subdivided for a softer render.
    tris = []
    for i in range(n):
        xa = x0 + (x1 - x0) * i / n
        xb = x0 + (x1 - x0) * (i + 1) / n
        ya = y_top - drop
        yb = y_top
        p00 = (xa, ya, z)
        p10 = (xb, ya, z)
        p11 = (xb, yb, z)
        p01 = (xa, yb, z)
        tris.extend([[p00, p10, p11], [p00, p11, p01]])
    return tris


# ---------- Build scene ----------
def build_scene(state):
    opaque = []  # (triangles, RGB)
    transparent = []

    # Actual printed meshes, transformed into the assembly.
    opaque.append((transform_mesh(PLATE, lambda p: plate_point(p, top=False)), (0.56, 0.62, 0.66)))
    opaque.append((transform_mesh(PLATE, lambda p: plate_point(p, top=True)), (0.56, 0.62, 0.66)))
    opaque.append((transform_mesh(BIG_LEG, big_leg_point), (0.55, 0.78, 0.35)))
    opaque.append((transform_mesh(SMALL_LEG, small_leg_point), (0.30, 0.65, 0.88)))

    # The beam is the tapered blind roller/beam: small end left, big end right.
    opaque.append((cylinder_x(BEAM_X0, BEAM_X1, R_SMALL, R_BIG, n=64), (0.95, 0.55, 0.20)))

    # Motor adapter and schematic 28BYJ-48 on the right, coaxial with the beam.
    # The adapter is what the user said will connect the motor shaft.
    opaque.append((cylinder_x(155, 164, 2.5, 2.5, n=24), (0.25, 0.27, 0.29)))
    opaque.append((cylinder_x(164, 180, 9.5, 9.5, n=40), (0.38, 0.42, 0.45)))
    opaque.append((cylinder_x(180, 208, 14.0, 14.0, n=48), (0.25, 0.29, 0.32)))

    # Electronics above the upper plate. Standoffs make it sit on the frame.
    # These are schematic boxes, not additional printed parts.
    for x in (48, 78, 96, 126):
        opaque.append((box(x, x + 3, 156.5, 159.0, -18, -15), (0.25, 0.25, 0.25)))
    opaque.append((box(45, 85, 159, 162, -22, 14), (0.20, 0.45, 0.65)))
    opaque.append((box(91, 128, 159, 162, -22, 14), (0.65, 0.25, 0.25)))
    # LDR is outside the opaque upper plate and visible to daylight.
    opaque.append((box(137, 148, 159, 162, -22, -11), (0.95, 0.78, 0.20)))
    opaque.append((cylinder_x(148, 154, 4.0, 4.0, cy=160.5, cz=-16.5, n=24), (0.95, 0.78, 0.20)))

    if state == 'wound':
        # Schematic fabric roll over the exposed part of the beam. The open
        # ends let the orange beam remain visible at both legs.
        roll_x0, roll_x1 = 15.0, 140.0
        roll_extra = 1.1
        opaque.append((cylinder_x(roll_x0, roll_x1,
                                  beam_radius(roll_x0) + roll_extra,
                                  beam_radius(roll_x1) + roll_extra,
                                  n=64, caps=False), (0.35, 0.65, 0.95)))
        opaque.append((fabric_helix(roll_x0, roll_x1, roll_extra),
                       (0.60, 0.84, 1.00)))
    else:
        # The sheet hangs in front of the frame (negative Z), so it does not
        # intersect the lower plate in this conceptual view. A short horizontal
        # connector shows that it comes off the beam rather than floating.
        fabric_z = -37.0
        top_y = YC - R_BIG
        transparent.append((sheet(15, 140, top_y, 150.0, fabric_z), (0.35, 0.65, 0.95)))
        transparent.append((box(15, 140, top_y - 0.25, top_y + 0.25,
                                fabric_z, ZC - R_BIG), (0.35, 0.65, 0.95)))
        # Bottom hem bar.
        opaque.append((cylinder_x(15, 140, 1.5, 1.5, cy=top_y - 150.0, cz=fabric_z, n=20), (0.20, 0.40, 0.65)))

    return opaque, transparent


def rgb_shade(base, triangles):
    if not triangles:
        return []
    p = np.asarray(triangles, dtype=float)
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    lengths = np.linalg.norm(n, axis=1)
    lengths[lengths == 0] = 1
    n = n / lengths[:, None]
    # Two-sided lighting is useful because the supplied meshes have mixed winding.
    light = np.array([-0.35, 0.75, -0.55])
    light = light / np.linalg.norm(light)
    intensity = 0.58 + 0.42 * np.abs(n @ light)
    base = np.asarray(base, dtype=float)
    colors = np.clip(base[None, :] * intensity[:, None], 0, 1)
    return colors


def render_point(p):
    # Matplotlib's vertical axis is its third coordinate.
    x, y, z = p
    return (x, z, y)


def add_collection(ax, triangles, color, alpha=1.0, edges=False):
    if not triangles:
        return
    colors = rgb_shade(color, triangles)
    if alpha < 1:
        colors = np.column_stack([colors, np.full(len(colors), alpha)])
    render_tris = [[[render_point(p) for p in tri] for tri in triangles]][0]
    poly = Poly3DCollection(
        render_tris,
        facecolors=colors,
        edgecolors=(0.12, 0.14, 0.16, 0.18) if edges else 'none',
        linewidths=0.15 if edges else 0,
        alpha=alpha,
    )
    poly.set_zsort('average')
    ax.add_collection3d(poly)


def make_render(state, path):
    opaque, transparent = build_scene(state)
    fig = plt.figure(figsize=(16, 10), facecolor='#f5f7fa')
    ax = fig.add_subplot(111, projection='3d')
    ax.set_facecolor('#f5f7fa')

    for tris, color in opaque:
        add_collection(ax, tris, color, edges=False)
    for tris, color in transparent:
        add_collection(ax, tris, color, alpha=0.88, edges=False)

    ax.view_init(elev=32, azim=-58)
    ax.set_box_aspect((250, 105, 225), zoom=1.12)
    ax.set_position([0.035, 0.13, 0.93, 0.75])
    ax.set_xlim(-18, 220)
    ax.set_ylim(-58, 42)
    ax.set_zlim(-42, 190)
    ax.set_axis_off()

    title = '3D сборка · шторина намотана' if state == 'wound' else '3D сборка · шторина спущена'
    fig.text(0.055, 0.95, title, fontsize=22, weight='bold', color='#263238')
    fig.text(0.055, 0.915,
             'Ножки стоят на верхней и нижней пластинах · балка 150 мм · переходник вала · LDR + 10 кОм',
             fontsize=11, color='#455a64')

    # Compact legend and assembly notes.
    from matplotlib.patches import Patch
    legend_items = [
        Patch(facecolor='#8c9ea6', label='вверх_и_низ ×2'),
        Patch(facecolor='#8cc759', label='большая ножка (справа)'),
        Patch(facecolor='#4da6e0', label='маленькая ножка (слева)'),
        Patch(facecolor='#f28c33', label='балка Ø17 → Ø31.6'),
        Patch(facecolor='#40484f', label='28BYJ-48 + переходник'),
    ]
    if state == 'lowered':
        legend_items.append(Patch(facecolor='#5aa6f2', label='ткань'))
    fig.legend(handles=legend_items, loc='lower left', bbox_to_anchor=(0.055, 0.075),
               ncol=3, frameon=False, fontsize=10)

    if state == 'wound':
        notes = ('Посадка по вашему уточнению: в левую ножку входит 10 мм балки;\n'
                 'большой конец полностью находится в правой ножке; справа до края пластины 10 мм.')
    else:
        notes = ('Ткань показана впереди рамы, чтобы не пересекать нижнюю пластину.\n'
                 'На рендере диаметры балки номинальные; для вращения нужен небольшой зазор или втулки.')
    fig.text(0.055, 0.035, notes, fontsize=10, color='#b71c1c' if state == 'lowered' else '#455a64')

    fig.savefig(path, dpi=160, facecolor=fig.get_facecolor(), bbox_inches='tight')
    plt.close(fig)


if __name__ == '__main__':
    make_render('wound', OUT / 'assembly_3d_wound.png')
    make_render('lowered', OUT / 'assembly_3d_lowered.png')

    # Combine the two renders vertically for convenience.
    a = Image.open(OUT / 'assembly_3d_wound.png').convert('RGB')
    b = Image.open(OUT / 'assembly_3d_lowered.png').convert('RGB')
    w = max(a.width, b.width)
    h = max(a.height, b.height)
    combo = Image.new('RGB', (w, h * 2 + 20), 'white')
    combo.paste(a, (0, 0))
    combo.paste(b, (0, h + 20))
    combo.save(OUT / 'assembly_3d_both.png')
    print('saved 3D renders:', OUT / 'assembly_3d_wound.png', OUT / 'assembly_3d_lowered.png')
