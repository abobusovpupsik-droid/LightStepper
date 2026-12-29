"""Create a narrated-by-text MP4 simulation and explanatory slides."""
from pathlib import Path
import math
import textwrap
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import realistic_scene as scene
from render_zbuffer import rasterize

OUT = Path('/home/user/blind_project')
TMP = Path('/tmp/blind_video')
TMP.mkdir(parents=True, exist_ok=True)
W, H = 1280, 720
FPS = 24
ANIM_FPS = 12
ANIM_SECONDS = 6
BG = '#f5f7fa'
NAVY = '#102a43'
TEXT = '#243b53'
MUTED = '#627d98'
RED = '#d64550'
BLUE = '#2867b2'
GREEN = '#2f855a'


def font(size, bold=False, mono=False):
    if mono:
        name = 'DejaVuSansMono.ttf'
    else:
        name = 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()


def txt(draw, xy, value, size=20, fill=TEXT, bold=False, mono=False):
    draw.text(xy, value, font=font(size, bold, mono), fill=fill)


def wrapped(draw, xy, value, width_chars=55, size=20, fill=TEXT, bold=False, spacing=8):
    x, y = xy
    lines = textwrap.wrap(value, width=width_chars)
    for line in lines:
        txt(draw, (x, y), line, size, fill, bold)
        y += size + spacing
    return y


def card(draw, box, fill='white', outline='#d9e2ec', radius=16, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def new_slide(dark=False):
    im = Image.new('RGB', (W, H), NAVY if dark else BG)
    return im, ImageDraw.Draw(im)


def save_slide(im, name):
    p = TMP / name
    im.save(p)
    return p


def angle_for_drop(drop):
    r0 = scene.BEAM_R
    t = scene.FABRIC_THICKNESS
    full_length = scene.DROP_MAX
    r_full = math.sqrt(r0 * r0 + full_length * t / math.pi)
    r_now = math.sqrt(r0 * r0 + (full_length - drop) * t / math.pi)
    return 2 * math.pi / t * (r_full - r_now)


def roll_diameter(drop):
    remaining = scene.DROP_MAX - drop
    r = math.sqrt(scene.BEAM_R ** 2 + remaining * scene.FABRIC_THICKNESS / math.pi)
    return 2 * r


def smoothstep(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def animation_frame(drop, direction):
    angle = angle_for_drop(drop)
    group, transparent = scene.build_scene(drop_mm=drop, angle=angle, detail=True)
    raw = rasterize(group, transparent, width=800, height=450, supersample=1)
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    title = 'Опускание шторы' if direction == 'down' else 'Подъём и намотка'
    txt(d, (38, 24), title, 34, TEXT, True)
    txt(d, (38, 72), 'Балка Ø17 × 150 мм  ·  ткань 0.3 мм  ·  full-step 2048 шаг/об',
        18, MUTED)
    im.paste(raw, (28, 122))
    d = ImageDraw.Draw(im)
    card(d, (855, 125, 1245, 565), fill='white')
    txt(d, (885, 155), 'СОСТОЯНИЕ', 16, MUTED, True)
    txt(d, (885, 195), f'{drop:5.1f} мм', 42, BLUE if direction == 'down' else GREEN, True)
    txt(d, (885, 250), 'опускание от середины балки', 17, MUTED)
    txt(d, (885, 305), f'рулон: Ø{roll_diameter(drop):.2f} мм', 22, TEXT, True)
    steps = angle_for_drop(drop) / (2 * math.pi) * 2048
    txt(d, (885, 350), f'поворот: {steps:,.0f} шагов'.replace(',', ' '), 22, TEXT, True)
    # Progress bar.
    d.rounded_rectangle((885, 420, 1210, 438), radius=9, fill='#d9e2ec')
    d.rounded_rectangle((885, 420, 885 + int(325 * drop / 150), 438), radius=9,
                        fill=BLUE if direction == 'down' else GREEN)
    txt(d, (885, 465), '0 = намотано', 16, MUTED)
    txt(d, (1080, 465), '150 = спущено', 16, MUTED)
    txt(d, (38, 625), 'Нижний край при 150 мм касается верхней поверхности нижней пластины.',
        18, MUTED)
    txt(d, (38, 660), 'Меткая красная точка на фланце показывает поворот вала.',
        16, MUTED)
    return im


def intro_slide():
    im, d = new_slide(dark=True)
    txt(d, (55, 70), 'АВТОМАТИЧЕСКАЯ ШТОРА', 44, 'white', True)
    txt(d, (55, 135), '3D симуляция, расчёт длины ткани и питания', 25, '#bcccdc')
    txt(d, (55, 205), '28BYJ-48 + ULN2003 + Nano + LDR', 22, '#9fb3c8')
    # Simple decorative beam/curtain icon.
    d.rounded_rectangle((60, 300, 500, 330), radius=14, fill='#f0f4f8')
    d.rectangle((105, 330, 455, 555), fill='#2867b2')
    d.rectangle((80, 280, 105, 575), fill='#f0f4f8')
    d.rectangle((455, 280, 480, 575), fill='#f0f4f8')
    txt(d, (55, 625), 'Балка Ø17 × 150 мм  ·  ход шторы 150 мм', 20, '#9fb3c8')
    # Use the realistic render as a visual anchor.
    raw = Image.open(OUT / '_realistic_wound_raw.png').convert('RGB')
    raw.thumbnail((650, 365), Image.Resampling.LANCZOS)
    im.paste(raw, (590, 190))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((580, 180, 1250, 575), radius=20, outline='#486581', width=2)
    return im


def geometry_slide():
    im, d = new_slide()
    txt(d, (42, 28), 'Геометрия: балка не конусная', 34, TEXT, True)
    txt(d, (42, 78), 'Отдельная муфта передаёт момент и входит в толстую ножку.', 20, MUTED)
    card(d, (35, 125, 625, 625), fill='white')
    items = [
        ('01', 'Балка: Ø17 × 150 мм', 'постоянный диаметр по всей длине'),
        ('02', 'Муфта: Ø31.6 × ~10 мм', 'малая часть вставлена внутрь балки'),
        ('03', 'Толстая ножка: 15 мм', '5 мм балки + 10 мм широкого фланца'),
        ('04', 'Ткань: ход 150 мм', 'нижний край приближается к основанию'),
    ]
    y = 155
    for num, head, sub in items:
        d.ellipse((60, y, 100, y + 40), fill=BLUE if num in ('01', '03') else RED)
        txt(d, (70, y + 7), num, 16, 'white', True)
        txt(d, (120, y), head, 23, TEXT, True)
        txt(d, (120, y + 35), sub, 18, MUTED)
        y += 115
    # Cross-section diagram on the right.
    card(d, (655, 125, 1245, 625), fill='white')
    txt(d, (685, 155), 'РАЗРЕЗ МУФТЫ', 18, MUTED, True)
    # Beam axis horizontal, with a constant-diameter tube.
    d.rounded_rectangle((700, 280, 1030, 340), radius=25, fill='#e6edf3', outline=TEXT, width=2)
    d.rounded_rectangle((700, 298, 1030, 322), radius=10, fill='white', outline=MUTED, width=1)
    txt(d, (710, 245), 'балка Ø17', 20, TEXT, True)
    # Pilot inside the beam.
    d.rectangle((965, 292, 1060, 328), fill='#9fb3c8', outline=TEXT, width=1)
    txt(d, (875, 355), 'посадочная часть', 17, MUTED)
    # Wide flange.
    d.rectangle((1060, 235, 1135, 385), fill='#f8d7da', outline=RED, width=3)
    txt(d, (835, 195), 'фланец Ø31.6 × 10 мм', 18, RED, True)
    # Big leg around the flange.
    d.rectangle((1138, 190, 1190, 430), fill='#e6edf3', outline=TEXT, width=2)
    d.rectangle((1138, 235, 1190, 385), fill='white', outline=RED, width=2)
    txt(d, (680, 455), 'В толстой ножке:', 21, TEXT, True)
    txt(d, (680, 495), '5 мм балки + 10 мм фланца = 15 мм', 22, RED, True)
    txt(d, (680, 545), 'Для вращения нужен зазор или втулки.', 18, MUTED)
    return im


def calculation_slide():
    im, d = new_slide()
    txt(d, (42, 28), 'Длина ткани и число оборотов', 34, TEXT, True)
    txt(d, (42, 78), 'Пример: активный ход 150 мм, толщина ткани 0.3 мм.', 20, MUTED)
    card(d, (35, 125, 770, 625), fill='white')
    txt(d, (65, 155), 'ОСНОВНАЯ ФОРМУЛА', 17, MUTED, True)
    formulas = [
        'C₀ = π × 17 = 53.407 мм',
        'r_full = √(8.5² + 150×0.3/π) = 9.3045 мм',
        'N = (9.3045 − 8.5) / 0.3 = 2.6817 об.',
        'шагов = 2.6817 × 2048 ≈ 5492',
    ]
    y = 200
    for f in formulas:
        txt(d, (65, y), f, 23, TEXT, mono=True)
        y += 62
    d.line((65, 455, 735, 455), fill='#d9e2ec', width=2)
    txt(d, (65, 485), 'L_total = 150 + 10 + 5 = 165 мм', 25, BLUE, True)
    txt(d, (65, 535), 'Обычная рулонная штора: около 165 мм.', 20, TEXT)
    txt(d, (65, 570), 'С дополнительным полным оборотом: ≈218.4 мм → 220 мм.', 18, MUTED)
    txt(d, (65, 602), '5492 шага относится к активным 150 мм ткани.', 16, MUTED)
    card(d, (800, 125, 1245, 625), fill='white')
    txt(d, (830, 155), 'СКОЛЬКО НАМОТАНО', 17, MUTED, True)
    rows = [('1 оборот', '≈54.35 мм'), ('2 оборота', '≈110.58 мм'), ('3 оборота', '≈168.70 мм')]
    y = 215
    for a, b in rows:
        txt(d, (835, y), a, 22, TEXT)
        txt(d, (1030, y), b, 22, BLUE, True)
        y += 70
    txt(d, (830, 445), 'Формула рулона:', 19, MUTED, True)
    txt(d, (830, 485), 'r = √(r₀² + L×t/π)', 23, TEXT, mono=True)
    txt(d, (830, 535), 'Ширина полотна ≈130 мм', 19, TEXT)
    txt(d, (830, 570), 'при просвете между ножками ≈135 мм.', 17, MUTED)
    return im


def power_slide():
    im, d = new_slide()
    txt(d, (42, 28), 'Момент и потребление', 34, TEXT, True)
    txt(d, (42, 78), 'Типичные datasheet-значения; точные цифры зависят от вашего экземпляра.', 19, MUTED)
    card(d, (35, 125, 625, 625), fill='white')
    txt(d, (65, 155), 'НАГРУЗКА ОТ ТКАНИ', 17, MUTED, True)
    txt(d, (65, 205), 'm = 3.9–5.85 г', 27, TEXT, True)
    txt(d, (65, 255), 'τ_load ≈ 0.36–0.53 мН·м', 23, TEXT)
    txt(d, (65, 300), 'с запасом ×10: ≈3.6–5.3 мН·м', 21, BLUE, True)
    txt(d, (65, 355), 'holding torque типично ≈29.4 мН·м', 20, TEXT)
    wrapped(d, (65, 415), 'Трение и люфт редуктора проверяются отдельно на стенде.', 42, 18, MUTED)
    txt(d, (65, 475), 'I_phase = (5−1)/50 = 0.08 A', 17, TEXT, mono=True)
    txt(d, (65, 510), 'P = 5 × 2 × 0.08 = 0.8 Вт', 17, TEXT, mono=True)
    txt(d, (65, 565), 'Full-step + плавный разгон', 20, GREEN, True)
    card(d, (655, 125, 1245, 625), fill='white')
    txt(d, (685, 155), 'Энергопотребление', 20, TEXT, True)
    rows = [
        ('Мотор + ULN2003', '0.8–1.2 Вт'),
        ('Arduino Nano', '0.15–0.25 Вт'),
        ('Делитель LDR', '≤0.0025 Вт'),
        ('Вся система', '≈1–1.5 Вт'),
    ]
    y = 210
    for a, b in rows:
        txt(d, (685, y), a, 21, TEXT)
        txt(d, (1010, y), b, 21, BLUE if a != 'Вся система' else GREEN, True)
        y += 65
    d.line((685, 475, 1210, 475), fill='#d9e2ec', width=2)
    txt(d, (685, 505), 'Рекомендуемый блок питания:', 19, MUTED)
    txt(d, (685, 545), '5 В, не менее 1 А', 29, RED, True)
    txt(d, (685, 590), 'Отдельная моторная ветка + общий GND.', 17, MUTED)
    return im


def code_slide():
    im, d = new_slide(dark=True)
    txt(d, (45, 35), 'Arduino Nano: скетч и калибровка', 34, 'white', True)
    txt(d, (45, 85), 'Файл automatic_blind.ino приложен к архиву.', 21, '#bcccdc')
    card(d, (45, 145, 590, 625), fill='#173f5f', outline='#486581')
    txt(d, (75, 175), 'ПОДКЛЮЧЕНИЕ', 18, '#9fb3c8', True)
    lines = [
        'D8–D11  →  ULN2003 IN1–IN4',
        'A0      →  делитель LDR + 10 кОм',
        'D2 / D3 → концевые выключатели',
        '5 В     →  отдельная моторная ветка',
        'GND     →  общий с Nano и драйвером',
    ]
    y = 225
    for line in lines:
        txt(d, (75, y), line, 20, 'white', mono=True)
        y += 62
    card(d, (625, 145, 1235, 625), fill='#f0f4f8', outline='#9fb3c8')
    txt(d, (655, 175), 'ПЕРЕД ПЕРВЫМ ЗАПУСКОМ', 18, MUTED, True)
    commands = [
        'D — записать порог тьмы',
        'B — записать порог света',
        'U / C — вручную вверх / вниз',
        'H — домой, P — состояние',
    ]
    y = 225
    for line in commands:
        txt(d, (655, y), line, 21, TEXT, mono=True)
        y += 58
    txt(d, (655, 485), 'Full-step: 2048 шаг/об', 22, BLUE, True)
    txt(d, (655, 530), 'Расчётный ход при t=0.3: ≈5492 шага', 19, TEXT)
    txt(d, (655, 575), 'Фазы hold = ток удержания в покое.', 17, RED)
    return im


def write_frame(writer, im, repeat=1):
    arr = np.asarray(im.convert('RGB'))
    arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    for _ in range(repeat):
        writer.write(arr)


def main():
    video_path = OUT / 'blind_simulation.mp4'
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*'mp4v'), FPS, (W, H))
    if not writer.isOpened():
        raise RuntimeError('Could not open MP4 writer')

    # Static explanatory slides.
    slides = [
        (intro_slide(), 3),
        (geometry_slide(), 5),
    ]
    for im, seconds in slides:
        save_slide(im, f'slide_{len(list(TMP.glob("slide_*.png")))}.png')
        write_frame(writer, im, int(seconds * FPS))
        print('slide written', seconds, 's', flush=True)

    # Lowering animation, rendered at 12 fps and repeated to 24 fps.
    count = ANIM_SECONDS * ANIM_FPS
    for i in range(count):
        x = i / (count - 1)
        drop = 150.0 * smoothstep(x)
        frame = animation_frame(drop, 'down')
        write_frame(writer, frame, repeat=FPS // ANIM_FPS)
        if i % 12 == 0:
            print('lowering frame', i, '/', count, flush=True)

    # Raising/winding animation.
    for i in range(count):
        x = i / (count - 1)
        drop = 150.0 * (1.0 - smoothstep(x))
        frame = animation_frame(drop, 'up')
        write_frame(writer, frame, repeat=FPS // ANIM_FPS)
        if i % 12 == 0:
            print('raising frame', i, '/', count, flush=True)

    for im, seconds in [
        (calculation_slide(), 7),
        (power_slide(), 7),
        (code_slide(), 5),
    ]:
        write_frame(writer, im, int(seconds * FPS))
        print('slide written', seconds, 's', flush=True)

    writer.release()
    # Poster for the file viewer and quick preview.
    animation_frame(0, 'down').save(OUT / 'blind_video_poster.png')
    print('VIDEO SAVED', video_path, video_path.stat().st_size, flush=True)


if __name__ == '__main__':
    main()
