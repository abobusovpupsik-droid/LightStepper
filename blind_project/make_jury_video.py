"""Assemble the Cycles renders into a concise Russian jury presentation."""
from pathlib import Path
import math
import textwrap
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path('/home/user/blind_project')
FRAMES = ROOT / 'cycles_frames'
OUT = ROOT
W, H = 1280, 720
FPS = 24
ANIM_FPS = 12
NAVY = (12, 24, 38)
WHITE = (244, 247, 250)
MUTED = (183, 199, 214)
CYAN = (103, 210, 218)
GREEN = (143, 224, 174)
GOLD = (239, 198, 125)


def font(size, bold=False, mono=False):
    name = 'DejaVuSansMono.ttf' if mono else ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')
    return ImageFont.truetype(name, size)


def wrap_px(draw, text, fnt, max_width):
    lines = []
    for paragraph in text.split('\n'):
        if not paragraph:
            lines.append('')
            continue
        words = paragraph.split(' ')
        line = ''
        for word in words:
            candidate = word if not line else line + ' ' + word
            if draw.textlength(candidate, font=fnt) <= max_width:
                line = candidate
            else:
                if line:
                    lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines


def draw_wrapped(draw, xy, text, fnt, fill, max_width, line_gap=7):
    x, y = xy
    lines = wrap_px(draw, text, fnt, max_width)
    for line in lines:
        draw.text((x, y), line, font=fnt, fill=fill)
        y += fnt.size + line_gap
    return y


def background(name):
    p = OUT / name
    if not p.exists():
        raise FileNotFoundError(p)
    im = Image.open(p).convert('RGB')
    return im.resize((W, H), Image.Resampling.LANCZOS)


def panel_base(name, darken=35):
    im = background(name).convert('RGBA')
    shade = Image.new('RGBA', (W, H), (5, 12, 22, darken))
    im = Image.alpha_composite(im, shade)
    # A soft left gradient keeps the model visible on the right.
    gradient = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gradient)
    for x in range(0, 650):
        alpha = int(210 * max(0.0, 1.0 - x / 650))
        gd.line((x, 0, x, H), fill=(7, 18, 30, alpha))
    im = Image.alpha_composite(im, gradient)
    return im


def header(im, section, number=None):
    d = ImageDraw.Draw(im)
    d.text((42, 28), 'АВТОМАТИЧЕСКАЯ ШТОРА', font=font(18, True), fill=CYAN)
    d.text((42, 55), section, font=font(16), fill=MUTED)
    if number is not None:
        label = f'ЖЮРИ  {number:02d} / {len(QUESTIONS):02d}'
        tw = d.textlength(label, font=font(16, True))
        d.text((W - 42 - tw, 32), label, font=font(16, True), fill=MUTED)
    d.line((42, 88, W - 42, 88), fill=(103, 210, 218, 100), width=2)


def question_scene(q):
    im = panel_base(q['image'])
    header(im, q['section'], q['n'])
    d = ImageDraw.Draw(im)
    # Translucent card is deliberately narrow: one question, one answer.
    card = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((34, 112, 590, 642), radius=22,
                         fill=(10, 23, 38, 224), outline=(103, 210, 218, 115), width=2)
    im = Image.alpha_composite(im, card)
    d = ImageDraw.Draw(im)
    d.text((62, 136), 'ВОПРОС', font=font(15, True), fill=CYAN)
    qf = font(29, True)
    qy = draw_wrapped(d, (62, 169), q['q'], qf, WHITE, 492, 8)
    d.line((62, max(315, qy + 18), 548, max(315, qy + 18)), fill=(103, 210, 218, 100), width=2)
    ay = max(335, qy + 38)
    d.text((62, ay), 'ОТВЕТ', font=font(15, True), fill=GOLD)
    af = font(20)
    ay = draw_wrapped(d, (62, ay + 30), q['a'], af, WHITE, 492, 7)
    # Result is a separate visual anchor, not another paragraph.
    rf = font(22, True)
    result_lines = wrap_px(d, q['result'], rf, 460)
    card_h = max(60, len(result_lines) * 25 + 20)
    ry = min(max(548, ay + 14), 628 - card_h)
    d.rounded_rectangle((58, ry, 558, ry + card_h), radius=12,
                        fill=(32, 70, 78, 220))
    draw_wrapped(d, (74, ry + 13), q['result'], rf, GREEN, 460, 3)
    d.rectangle((0, 660, W, H), fill=(10, 23, 38))
    d.text((62, 674), 'Расчётный пример · фактические параметры проверяются на вашем железе',
           font=font(14), fill=MUTED)
    return im.convert('RGB')


QUESTIONS = [
    dict(n=1, section='ПИТАНИЕ', image='cycles_usb.png',
         q='Можно ли всё питать от Arduino Nano?',
         a='От USB 5 В — на стенде, если порт выдерживает суммарный ток. Не через VIN и не через маленький регулятор Nano.',
         result='USB: проверяемый стенд · постоянно: 5 В ≥ 1 А'),
    dict(n=2, section='МОТОР', image='cycles_motor.png',
         q='Сколько потребляет мотор в full-step?',
         a='Пример: две фазы по 0.08 A. Ток моторной ветки 0.16 A, мощность 0.80 W. Это типовой расчёт, не замер.',
         result='I ≈ 0.16 A · P ≈ 0.80 W'),
    dict(n=3, section='ПИТАНИЕ', image='cycles_electronics.png',
         q='Сколько потребляет вся система?',
         a='Мотор и драйвер примерно 0.8–1.2 W, Nano 0.15–0.25 W, делитель LDR менее 0.003 W.',
         result='Итого ≈ 1–1.5 W · ≈ 0.20–0.30 A'),
    dict(n=4, section='USB', image='cycles_usb.png',
         q='Можно ли питать от USB ноутбука?',
         a='Для проверки стенда возможно. USB 2.0 high-power port рассчитан до 500 мА, но реальный порт может быть ограничен или общим. Измерьте ток и просадку.',
         result='Не гарантия для каждого порта · нужен замер'),
    dict(n=5, section='ЭНЕРГИЯ', image='cycles_usb.png',
         q='Сколько энергии тратится за один ход?',
         a='При мощности около 1 W и времени хода около 6.4 с: примерно 6.4 J. Это примерно 0.0018 Wh.',
         result='Один ход ≈ 0.0018 Wh'),
    dict(n=6, section='ЭНЕРГИЯ', image='cycles_usb.png',
         q='Сколько электричества тратится в день и месяц?',
         a='При постоянном hold и системе около 1 W: 24 Wh в сутки, около 0.72 kWh за 30 дней. Стоимость = kWh × ваш тариф.',
         result='Hold: ≈ 0.72 kWh / 30 дней'),
    dict(n=7, section='ТКАНЬ', image='cycles_fabric.png',
         q='Какая длина, если после 150 мм остаётся один слой?',
         a='Для t=0.30 мм один слой — 54.35 мм. Активное полотно 204.35 мм; с креплением и запасом 219.35 мм.',
         result='≈ 219.35 мм → возьмите 220 мм'),
    dict(n=8, section='НАМОТКА', image='cycles_fabric_end.png',
         q='Сколько оборотов будет в начале?',
         a='При том же примере начальный радиус около 9.579 мм, а число оборотов около 3.598. После хода остаётся 1.0.',
         result='≈ 3.598 об. → 1.0 об.'),
    dict(n=9, section='ФИЗИКА', image='cycles_fabric_end.png',
         q='Как правильно посчитать длину намотки?',
         a='Для спирали без зазоров: r_N=r0+Nt, L=(π/t)[(r0+Nt)²−r0²]. Радиус растёт, поэтому простая окружность голой балки неточна.',
         result='L зависит от N и толщины t'),
    dict(n=10, section='ТКАНЬ', image='cycles_fabric_end.png',
         q='Сколько ткани в 1, 2, 3 и 4 слоях?',
         a='При r0=8.5 мм и t=0.30 мм: примерно 54.35, 110.58, 168.70 и 228.71 мм намотанной ткани.',
         result='54.35 · 110.58 · 168.70 · 228.71 мм'),
    dict(n=11, section='ТКАНЬ', image='cycles_lowered.png',
         q='Почему ткань не должна быть ровно 150 мм?',
         a='150 мм — только висящий участок. Ещё нужны оставшийся слой на балке, крепление и технологический запас.',
         result='150 мм — не полная длина полотна'),
    dict(n=12, section='УПРАВЛЕНИЕ', image='cycles_motor.png',
         q='Сколько full-step нужно для перехода?',
         a='От примерно 3.598 до 1.0 оборота: ΔN≈2.597833. При 2048 шаг/оборот получается около 5320 шагов.',
         result='≈ 5320 full-step · потом калибровка'),
    dict(n=13, section='ПРОВЕРКА', image='cycles_fabric_end.png',
         q='Можно ли задать ровно 3 начальных оборота и один остаток?',
         a='При ходе 150 мм и t=0.30 мм — нет: после трёх слоёв останется только около 18.70 мм, меньше одного слоя.',
         result='Нужно ≈3.598 об. или изменить t/ход'),
    dict(n=14, section='МАТЕРИАЛ', image='cycles_fabric.png',
         q='Какая ткань показана?',
         a='Бежевая, с procedural woven bump и мягкими складками. Толщина 0.30 мм и ширина 130 мм — пример для расчёта.',
         result='Бежевый материал · параметры нужно измерить'),
    dict(n=15, section='МУФТА', image='cycles_adapter.png',
         q='Как муфта связана с балкой?',
         a='Малая часть входит внутрь балки и плотно держится. Широкий фланец Ø31.6 мм и примерно 10 мм находится снаружи.',
         result='Посадка принята как исправная'),
    dict(n=16, section='МУФТА', image='cycles_adapter.png',
         q='Будет ли муфта зажимать или клинить?',
         a='По вашему уточнению проблемы нет. Диаметр малой части не выдумывается; реальное вращение всё же проверяется на стенде.',
         result='Не приписываем модели несуществующий дефект'),
    dict(n=17, section='КИНЕМАТИКА', image='cycles_motor.png',
         q='Как передаётся вращение?',
         a='Вал мотора → муфта → балка → рулон ткани. При намотке радиус рулона меняется, поэтому длина одного оборота меняется.',
         result='Вал → муфта → балка → рулон'),
    dict(n=18, section='ГРАВИТАЦИЯ', image='cycles_lowered.png',
         q='Почему штора не падает под гравитацией?',
         a='Для висящего участка масса примерно 3.9–5.85 г. Момент mg r около 0.34–0.55 мН·м; мотор удерживает и плавно двигает полотно.',
         result='τ ≈ 0.34–0.55 мН·м'),
    dict(n=19, section='МОМЕНТ', image='cycles_motor.png',
         q='Достаточно ли типичного момента 28BYJ-48?',
         a='Типичный datasheet holding torque около 29.4 мН·м, что много больше оценочного момента ткани. Но трение редуктора проверяется отдельно.',
         result='29.4 мН·м — типично, не гарантия'),
    dict(n=20, section='ТКАНЬ', image='cycles_fabric.png',
         q='Какая ширина ткани?',
         a='В модели 130 мм как пример при просвете между ножками около 135 мм. Фактическую ширину нужно подобрать по просвету.',
         result='Пример: 130 мм · просвет ≈ 135 мм'),
    dict(n=21, section='DRIVER', image='cycles_electronics.png',
         q='Что делает ULN2003?',
         a='Получает четыре логических сигнала с Nano и коммутирует ток фаз мотора. Встроенные диоды подавляют индуктивные импульсы.',
         result='Nano → 4 сигнала → фазы мотора'),
    dict(n=22, section='ДАТЧИК', image='cycles_electronics.png',
         q='Как подключён LDR и резистор?',
         a='Делитель: 5 V → LDR → A0 → 10 кОм → GND. При такой ориентации больше света обычно даёт больший raw A0.',
         result='LDR + 10 кОм · пороги калибруются'),
    dict(n=23, section='ЛОГИКА', image='cycles_electronics.png',
         q='Зачем нужен гистерезис?',
         a='Между порогами тьмы и света состояние не меняется. Небольшие флуктуации освещения не вызывают постоянное переключение.',
         result='Гистерезис предотвращает дребезг'),
    dict(n=24, section='БЕЗОПАСНОСТЬ', image='cycles_wound.png',
         q='Нужны ли концевые выключатели?',
         a='Для реального стенда желательны верхний и нижний ограничители: они защищают от пернамотки и помогают восстановить позицию.',
         result='D2 / D3 · верхний и нижний стоп'),
    dict(n=25, section='КОД', image='cycles_electronics.png',
         q='Как запустить вручную?',
         a='Serial команды: U — вверх, C — закрыть, H — домой, P — состояние, D/B — калибровка LDR, L — расчёт длины.',
         result='U · C · H · P · D/B · L'),
    dict(n=26, section='ПИТАНИЕ', image='cycles_motor.png',
         q='Можно ли отключить фазы в покое?',
         a='Только если механизм действительно самоблокируется и это проверено. Иначе фазы нужно оставить включёнными, и ток продолжится.',
         result='Hold = дополнительный ток в покое'),
    dict(n=27, section='ПРОВЕРКА', image='cycles_motor.png',
         q='Что делать при пропуске шагов?',
         a='Проверить питание и просадку, трение, направление и ramp. Не увеличивать скорость вслепую; затем откалибровать позицию.',
         result='Питание → трение → калибровка'),
    dict(n=28, section='ЖЕЛЕЗО', image='cycles_usb.png',
         q='Что ещё нужно проверить на железе?',
         a='Ток мотора, возможности USB-порта и просадку 5 В, толщину ткани, пороги LDR, направление, трение и концевые выключатели.',
         result='Измерить → откалибровать → запустить'),
    dict(n=29, section='РАМА', image='cycles_wound.png',
         q='Почему балка не конусная?',
         a='Балка имеет постоянный наружный диаметр Ø17 мм и длину 150 мм. Это делает кинематику намотки предсказуемее.',
         result='Ø17 × 150 мм · постоянный диаметр'),
    dict(n=30, section='РАМА', image='cycles_lowered.png',
         q='Как ножки опираются на раму?',
         a='Ножки стоят на нижней пластине, верхняя пластина лежит на них. Исходные меши вверх_и_низ сохранены в models.md.',
         result='Без висящих ножек · исходные меши сохранены'),
    dict(n=31, section='МОНТАЖ', image='cycles_electronics.png',
         q='Какие провода нужны?',
         a='Четыре фазных провода мотора, питающая пара, четыре сигнала Nano→driver и общий GND. LDR подключается отдельным делителем.',
         result='4 фазы + питание + общий GND'),
    dict(n=32, section='РЕНДЕР', image='cycles_wound.png',
         q='Почему презентация выглядит реалистично?',
         a='Blender Cycles, мягкие area lights, тени, procedural пластик и ткань. Это path-traced рендер, а не обычная z-buffer растеризация.',
         result='Cycles · мягкий свет · бежевая ткань'),
]


def intro_scene():
    im = panel_base('cycles_wound.png', darken=50)
    header(im, 'BLENDER CYCLES · ФИЗИКА И МАТЕРИАЛЫ')
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((42, 145, 610, 565), radius=24, fill=(10,23,38,220), outline=(103,210,218,120), width=2)
    d.text((72, 185), 'Автоматическая', font=font(38, True), fill=WHITE)
    d.text((72, 235), 'штора', font=font(54, True), fill=WHITE)
    d.text((72, 325), 'Бежевая ткань · USB · жюри', font=font(23), fill=CYAN)
    d.text((72, 370), '32 вопроса и ответы', font=font(23), fill=WHITE)
    d.text((72, 430), 'Опускание и обратная намотка', font=font(20), fill=MUTED)
    d.text((72, 475), 'Расчёт длины, момента и энергии', font=font(20), fill=MUTED)
    d.text((72, 535), 'Концептуальная 3D-модель · не результат испытаний на железе', font=font(15), fill=GOLD)
    return im.convert('RGB')


def final_scene():
    im = panel_base('cycles_final.png', darken=45)
    header(im, 'ИТОГ · РЕЗУЛЬТАТЫ ЖЮРИ')
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((42, 140, 650, 590), radius=24, fill=(10,23,38,225), outline=(103,210,218,120), width=2)
    d.text((72, 180), 'Главное', font=font(38, True), fill=WHITE)
    lines = [
        ('Ткань: ≈220 мм', 'при t=0.30 мм и одном оставшемся слое'),
        ('Питание: USB — стенд', 'для постоянной работы 5 В ≥ 1 А'),
        ('Ход: ≈5320 full-step', 'после калибровки и концевых стоп'),
        ('Посадка муфты', 'принята как реально исправная'),
    ]
    y = 250
    for head, sub in lines:
        d.text((72, y), head, font=font(23, True), fill=GREEN)
        d.text((72, y+34), sub, font=font(17), fill=MUTED)
        y += 82
    return im.convert('RGB')


def animation_scene(path, direction, index, n):
    im = Image.open(path).convert('RGB').resize((W,H), Image.Resampling.LANCZOS).convert('RGBA')
    # Minimal overlay; the mechanism remains the main content.
    shade = Image.new('RGBA',(W,H),(0,0,0,0))
    sd = ImageDraw.Draw(shade)
    sd.rectangle((0,0,W,82), fill=(7,18,30,205))
    sd.rectangle((0,H-64,W,H), fill=(7,18,30,190))
    im = Image.alpha_composite(im,shade)
    d = ImageDraw.Draw(im)
    title = 'ОПУСКАНИЕ · РАЗМОТКА' if direction == 'down' else 'ПОДЪЁМ · ОБРАТНАЯ НАМОТКА'
    d.text((38,22), title, font=font(25,True), fill=WHITE)
    x = index/(n-1)
    drop = 150*x*x*(3-2*x) if direction == 'down' else 150*(1-x*x*(3-2*x))
    label = f'{drop:5.1f} / 150 мм'
    tw = d.textlength(label,font=font(23,True))
    d.text((W-38-tw,24),label,font=font(23,True),fill=CYAN)
    d.text((38,H-43),'Бежевая ткань · один полный слой остаётся на балке',font=font(18),fill=WHITE)
    d.rounded_rectangle((W-410,H-43,W-38,H-31),radius=6,fill=(70,85,100,255))
    d.rounded_rectangle((W-410,H-43,W-410+int(372*drop/150),H-31),radius=6,fill=(103,210,218,255))
    return im.convert('RGB')


def write_frame(writer, im):
    arr = np.asarray(im.convert('RGB'))
    writer.write(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR))


def write_static(writer, im, seconds, fade=False):
    count = int(round(seconds*FPS))
    for i in range(count):
        frame = im
        if fade and (i < 8 or i >= count-8):
            # Gentle fade only at the beginning and end of the whole video.
            alpha = min(1.0, i/8, (count-1-i)/8)
            if alpha < 1:
                frame = Image.blend(Image.new('RGB',(W,H),(5,12,22)), im, max(0,alpha))
        write_frame(writer, frame)


def main():
    video_path = OUT / 'blind_jury_cycles.mp4'
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*'mp4v'), FPS, (W,H))
    if not writer.isOpened():
        raise RuntimeError('Could not open MP4 writer')
    intro = intro_scene()
    intro.save(OUT/'blind_jury_poster.png')
    write_static(writer, intro, 5, fade=True)
    print('intro written',flush=True)
    n = 72
    for direction in ('down','up'):
        for i in range(n):
            p = FRAMES / f'{direction}_{i:04d}.png'
            if not p.exists():
                raise FileNotFoundError(p)
            im = animation_scene(p,direction,i,n)
            # Source is 12 fps; repeat each rendered frame twice for 24 fps.
            write_frame(writer,im)
            write_frame(writer,im)
        print('animation',direction,'written',flush=True)
    for q in QUESTIONS:
        im = question_scene(q)
        write_static(writer,im,4.2)
        print('question',q['n'],'written',flush=True)
    write_static(writer,final_scene(),6,fade=True)
    writer.release()
    print('VIDEO SAVED',video_path,video_path.stat().st_size,flush=True)

if __name__ == '__main__':
    main()
