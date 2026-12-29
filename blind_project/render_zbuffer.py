"""Software z-buffer render of the assembly using the original mesh triangles."""
from pathlib import Path
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import render_3d as g

OUT = Path('/home/user/blind_project')


def normalize(v):
    v = np.asarray(v, dtype=float)
    return v / np.linalg.norm(v)


def camera_basis():
    # Camera is on the right, front and above. Assembly Y is vertical.
    to_camera = normalize([1.05, 0.62, -1.45])
    forward = -to_camera
    world_up = np.array([0.0, 1.0, 0.0])
    right = normalize(np.cross(world_up, forward))
    up = normalize(np.cross(forward, right))
    return to_camera, right, up


def project(points, width, height, target, margin):
    to_camera, right, up = camera_basis()
    p = np.asarray(points, dtype=float)
    rel = p - target
    sx = rel @ right
    sy = rel @ up
    depth = rel @ to_camera
    minx, maxx = float(sx.min()), float(sx.max())
    miny, maxy = float(sy.min()), float(sy.max())
    scale = min((width - 2 * margin) / max(maxx - minx, 1e-6),
                (height - 2 * margin) / max(maxy - miny, 1e-6))
    cx = (minx + maxx) / 2
    cy = (miny + maxy) / 2
    u = width / 2 + (sx - cx) * scale
    v = height / 2 - (sy - cy) * scale
    return np.column_stack([u, v, depth])


def triangle_color(base, tri, light):
    p = np.asarray(tri, dtype=float)
    n = np.cross(p[1] - p[0], p[2] - p[0])
    length = np.linalg.norm(n)
    if length < 1e-10:
        return np.asarray(base) * 0.6
    n = n / length
    # Two-sided lighting avoids dark faces from the supplied mixed winding.
    intensity = 0.52 + 0.48 * abs(float(n @ light))
    return np.clip(np.asarray(base, dtype=float) * intensity, 0, 1)


def rasterize(opaque, transparent, width=1600, height=900, supersample=2):
    # Render at 2x and downsample for clean edges.
    W, H = width * supersample, height * supersample
    margin = 65 * supersample
    all_tris = [tri for tris, _ in opaque for tri in tris]
    all_tris += [tri for tris, _ in transparent for tri in tris]
    points = np.asarray([p for tri in all_tris for p in tri], dtype=float)
    target = np.array([82.5, 80.0, -5.5])
    projected = project(points, W, H, target, margin)
    # Reuse a single projection for all vertices by projecting each triangle in
    # the same coordinate system. The projection is linear, so calculate the
    # affine parameters once and apply them to each triangle.
    to_camera, right, up = camera_basis()
    rel = points - target
    sx = rel @ right
    sy = rel @ up
    minx, maxx = float(sx.min()), float(sx.max())
    miny, maxy = float(sy.min()), float(sy.max())
    scale = min((W - 2 * margin) / max(maxx - minx, 1e-6),
                (H - 2 * margin) / max(maxy - miny, 1e-6))
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2

    def proj_tri(tri):
        p = np.asarray(tri, dtype=float)
        r = p - target
        x = r @ right
        y = r @ up
        d = r @ to_camera
        u = W / 2 + (x - cx) * scale
        v = H / 2 - (y - cy) * scale
        return np.column_stack([u, v, d])

    image = np.ones((H, W, 3), dtype=float) * np.array([0.96, 0.97, 0.98])
    zbuffer = np.full((H, W), -np.inf, dtype=float)
    light = normalize([-0.45, 0.85, -0.55])

    def draw_group(group, is_transparent=False):
        nonlocal image, zbuffer
        for tris, base in group:
            for tri in tris:
                p = np.asarray(tri, dtype=float)
                uv = proj_tri(tri)
                x0, y0, d0 = uv[0]
                x1, y1, d1 = uv[1]
                x2, y2, d2 = uv[2]
                minx = max(0, int(math.floor(min(x0, x1, x2))) - 1)
                maxx = min(W - 1, int(math.ceil(max(x0, x1, x2))) + 1)
                miny = max(0, int(math.floor(min(y0, y1, y2))) - 1)
                maxy = min(H - 1, int(math.ceil(max(y0, y1, y2))) + 1)
                if minx > maxx or miny > maxy:
                    continue
                den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
                if abs(den) < 1e-8:
                    continue
                xx, yy = np.meshgrid(np.arange(minx, maxx + 1) + 0.5,
                                     np.arange(miny, maxy + 1) + 0.5)
                w0 = ((y1 - y2) * (xx - x2) + (x2 - x1) * (yy - y2)) / den
                w1 = ((y2 - y0) * (xx - x2) + (x0 - x2) * (yy - y2)) / den
                w2 = 1.0 - w0 - w1
                mask = (w0 >= -1e-7) & (w1 >= -1e-7) & (w2 >= -1e-7)
                if not np.any(mask):
                    continue
                depth = w0 * d0 + w1 * d1 + w2 * d2
                mask &= depth > zbuffer[miny:maxy + 1, minx:maxx + 1]
                if not np.any(mask):
                    continue
                color = triangle_color(base, tri, light)
                alpha = 0.88 if is_transparent else 1.0
                region = image[miny:maxy + 1, minx:maxx + 1]
                if alpha < 1.0:
                    region[mask] = region[mask] * (1 - alpha) + color[None, :] * alpha
                else:
                    region[mask] = color[None, :]
                zbuffer[miny:maxy + 1, minx:maxx + 1][mask] = depth[mask]

    draw_group(opaque, False)
    draw_group(transparent, True)
    img = Image.fromarray(np.uint8(np.clip(image, 0, 1) * 255), 'RGB')
    return img.resize((width, height), Image.Resampling.LANCZOS)


def font(size, bold=False):
    name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()


def compose(raw, state, path):
    W, H = 1600, 1120
    canvas = Image.new('RGB', (W, H), '#f5f7fa')
    # Raw render has its own light background; place it below the heading.
    canvas.paste(raw, (0, 105))
    draw = ImageDraw.Draw(canvas)
    title = '3D сборка · шторина намотана' if state == 'wound' else '3D сборка · шторина спущена'
    draw.text((48, 28), title, font=font(38, True), fill='#263238')
    draw.text((48, 78), 'Ножки стоят на пластинах · балка 150 мм · переходник вала · LDR + 10 кОм',
              font=font(19), fill='#455a64')

    # Legend at the bottom.
    items = [
        ('#8c9ea6', 'вверх_и_низ ×2'),
        ('#8cc759', 'большая ножка (справа)'),
        ('#4da6e0', 'маленькая ножка (слева)'),
        ('#f28c33', 'балка Ø17 → Ø31.6'),
        ('#40484f', '28BYJ-48 + переходник'),
    ]
    items.append(('#5aa6f2', 'ткань / рулон'))
    x, y = 48, 1030
    for color, label in items:
        draw.rectangle((x, y, x + 28, y + 16), fill=color)
        draw.text((x + 38, y - 2), label, font=font(17), fill='#37474f')
        x += 300 if len(label) < 24 else 355
        if x > 1450:
            x = 48
            y += 28
    if state == 'wound':
        note = 'Рулон ткани условный. В левую ножку входит 10 мм балки; большой конец в правой ножке; справа до края пластины 10 мм.'
        note_color = '#455a64'
    else:
        note = 'Ткань показана впереди рамы. Диаметры номинальные: для вращения нужен небольшой зазор или втулки.'
        note_color = '#b71c1c'
    draw.text((48, 1090), note, font=font(16), fill=note_color)
    canvas.save(path)


if __name__ == '__main__':
    for state, filename in [('wound', 'assembly_3d_wound.png'), ('lowered', 'assembly_3d_lowered.png')]:
        opaque, transparent = g.build_scene(state)
        raw = rasterize(opaque, transparent)
        raw_path = OUT / ('_raw_' + state + '.png')
        raw.save(raw_path)
        compose(raw, state, OUT / filename)
        print('rendered', filename)

    # Combined image.
    a = Image.open(OUT / 'assembly_3d_wound.png').convert('RGB')
    b = Image.open(OUT / 'assembly_3d_lowered.png').convert('RGB')
    combo = Image.new('RGB', (a.width, a.height + b.height + 20), 'white')
    combo.paste(a, (0, 0))
    combo.paste(b, (0, a.height + 20))
    combo.save(OUT / 'assembly_3d_both.png')
