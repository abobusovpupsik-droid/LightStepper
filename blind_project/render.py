import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch, Polygon, Arc
from matplotlib.lines import Line2D
import math

# Все размеры в мм. Это концептуальная сборка, а не окончательный чертёж.
# Ось X — ось барабана, Y — вертикаль, Z — глубина рамы.
Y_BOTTOM = -25.532291
Y_TOP = 154.467712
HOLE_Y = 124.467705
HOLE_Z = -5.526041
R_BIG = 15.8
R_SMALL = 8.5
PLATE_LEN = 165.0
PLATE_DEPTH = 60.0
DRUM_LEN = 150.0

# Верх/низ условно повёрнуты так, чтобы их размер 165 мм шёл между стойками.
# Стойки расположены снаружи пластин; это один из возможных вариантов сборки.
BIG_X0, BIG_X1 = -15.0, 0.0
SMALL_X0, SMALL_X1 = 165.0, 175.0
DRUM_X0 = 7.5
DRUM_X1 = DRUM_X0 + DRUM_LEN
R_ROLL = 16.5  # ориентировочный внешний радиус рулона при ткани ~0.4–0.5 мм
DROP = 150.0


def front_view(ax, state):
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(-62, 198)
    ax.set_ylim(-67, 202)
    ax.set_xlabel("X — вдоль оси барабана, мм", fontsize=9)
    ax.set_ylabel("Y — высота, мм", fontsize=9)
    ax.grid(True, ls=":", alpha=0.25)
    ax.tick_params(labelsize=8)
    ax.set_title("Вид спереди · условная компоновка", fontsize=11, weight="bold")

    # Нижняя и верхняя пластины (повёрнуты на 90° вокруг Y для этой схемы).
    ax.add_patch(Rectangle((0, Y_BOTTOM - 2), PLATE_LEN, 2,
                           fc="#b0bec5", ec="#455a64", lw=1.2, zorder=2))
    ax.add_patch(Rectangle((0, Y_TOP), PLATE_LEN, 2,
                           fc="#b0bec5", ec="#455a64", lw=1.2, zorder=2))

    # Стойки. Маленькая стойка сдвинута по Y/Z так, чтобы оси отверстий совпали.
    ax.add_patch(Rectangle((BIG_X0, Y_BOTTOM), 15, 180,
                           fc="#c5e1a5", ec="#558b2f", lw=1.4, zorder=3))
    ax.add_patch(Rectangle((SMALL_X0, Y_BOTTOM), 10, 180,
                           fc="#b3e5fc", ec="#0277bd", lw=1.4, zorder=3))
    # Проекции отверстий через толщину стоек (штриховые линии).
    ax.add_patch(Rectangle((BIG_X0, HOLE_Y - R_BIG), 15, 2 * R_BIG,
                           fc="white", ec="#558b2f", lw=1.0, ls="--", zorder=4))
    ax.add_patch(Rectangle((SMALL_X0, HOLE_Y - R_SMALL), 10, 2 * R_SMALL,
                           fc="white", ec="#0277bd", lw=1.0, ls="--", zorder=4))

    # Рекомендуемая концепция: cylindrical winding section + different journals.
    # Центральная часть барабана не конусная, иначе ткань наматывается неровно.
    ax.add_patch(Rectangle((DRUM_X0, HOLE_Y - R_BIG), DRUM_LEN, 2 * R_BIG,
                           fc="#ffcc80", ec="#e65100", lw=1.4, zorder=5))
    # Правая цапфа Ø17 и левая зона под муфту.
    ax.add_patch(Rectangle((DRUM_X1, HOLE_Y - R_SMALL),
                           SMALL_X1 - DRUM_X1, 2 * R_SMALL,
                           fc="#ffe0b2", ec="#e65100", lw=1.1, zorder=5))
    ax.plot([BIG_X0, DRUM_X0], [HOLE_Y, HOLE_Y], color="#e65100", lw=5,
            solid_capstyle="butt", zorder=6)
    ax.plot([DRUM_X0, DRUM_X1], [HOLE_Y, HOLE_Y], color="#8d4004", lw=0.8,
            ls="--", zorder=6)

    # Мотор и муфта слева от большой стойки.
    motor_x0, motor_x1 = -52, -17
    motor_y0, motor_y1 = HOLE_Y - 14, HOLE_Y + 14
    ax.add_patch(FancyBboxPatch((motor_x0, motor_y0), motor_x1 - motor_x0,
                                motor_y1 - motor_y0,
                                boxstyle="round,pad=0.7", fc="#607d8b",
                                ec="#263238", lw=1.3, zorder=7))
    ax.text((motor_x0 + motor_x1) / 2, HOLE_Y, "28BYJ-48",
            ha="center", va="center", rotation=90, fontsize=8, color="white",
            zorder=8)
    ax.plot([motor_x1, BIG_X0], [HOLE_Y, HOLE_Y], color="#263238", lw=3, zorder=8)
    ax.add_patch(Circle((BIG_X0, HOLE_Y), 2.5, fc="#263238", ec="none", zorder=9))
    ax.annotate("муфта под вал мотора", xy=(BIG_X0, HOLE_Y),
                xytext=(-48, 164), fontsize=8, color="#263238",
                arrowprops=dict(arrowstyle="->", color="#263238"), ha="left")

    # Электроника сверху; LDR вынесен за пределы непрозрачной крышки.
    ax.add_patch(FancyBboxPatch((25, 169), 92, 17,
                                boxstyle="round,pad=0.7", fc="#fff9c4",
                                ec="#f9a825", lw=1.2, zorder=7))
    ax.text(71, 177.5, "Nano + ULN2003", ha="center", va="center",
            fontsize=9, color="#5d4037", zorder=8)
    ax.add_patch(Circle((132, 177), 4, fc="#ffecb3", ec="#f9a825", lw=1.2, zorder=8))
    ax.text(132, 187, "LDR к свету", ha="center", fontsize=8, color="#8d6e00")
    ax.plot([117, 132], [177, 177], color="#f9a825", lw=1.2, zorder=8)

    if state == "wound":
        # Рулон ткани вокруг цилиндрического участка барабана.
        ax.add_patch(Rectangle((DRUM_X0, HOLE_Y - R_ROLL), DRUM_LEN,
                               2 * R_ROLL, fc="#fff3e0", ec="#bf360c",
                               lw=1.3, alpha=0.88, zorder=6))
        for x in (DRUM_X0 + 3, DRUM_X1 - 3):
            ax.add_patch(Circle((x, HOLE_Y), R_ROLL, fc="none", ec="#bf360c",
                                lw=1.0, zorder=7))
            ax.add_patch(Arc((x, HOLE_Y), 2 * R_ROLL * 0.72,
                             2 * R_ROLL * 0.72, angle=25, theta1=20,
                             theta2=320, ec="#bf360c", lw=0.8, zorder=8))
        ax.annotate("рулон: ≈1.51 оборота\nпри длине ткани 150 мм*",
                    xy=(82, HOLE_Y + R_ROLL), xytext=(48, 74),
                    fontsize=9, color="#bf360c", ha="center",
                    arrowprops=dict(arrowstyle="->", color="#bf360c"))
    else:
        # Ткань висит в плоскости X–Y. Показан полный спуск 150 мм.
        top_y = HOLE_Y - R_BIG
        bottom_y = top_y - DROP
        ax.add_patch(Rectangle((DRUM_X0, bottom_y), DRUM_LEN, DROP,
                               fc="#bbdefb", ec="#1565c0", lw=1.3,
                               alpha=0.78, zorder=5))
        ax.plot([DRUM_X0, DRUM_X1], [top_y, top_y], color="#1565c0", lw=2, zorder=6)
        ax.annotate("", xy=(184, top_y), xytext=(184, bottom_y),
                    arrowprops=dict(arrowstyle="<->", color="#1565c0", lw=1.4))
        ax.text(188, (top_y + bottom_y) / 2, "150 мм*", rotation=90,
                va="center", ha="left", fontsize=9, color="#1565c0")
        ax.annotate("нижняя пластина", xy=(145, Y_BOTTOM - 1), xytext=(110, -53),
                    fontsize=8, color="#455a64",
                    arrowprops=dict(arrowstyle="->", color="#455a64"))
        ax.text(82, -59, "При спуске 150 мм ткань проходит ниже нижней пластины:\nнужен вырез/запас по высоте.",
                ha="center", va="center", fontsize=8.5, color="#b71c1c",
                bbox=dict(boxstyle="round,pad=0.35", fc="#ffebee", ec="#ef9a9a"))

    # Короткие подписи деталей, вынесенные в свободные места.
    ax.text(-7.5, 34, "большая\nстойка", ha="center", fontsize=8, color="#558b2f")
    ax.text(170, 34, "маленькая\nстойка", ha="center", fontsize=8, color="#0277bd")
    ax.text(82.5, -20, "верх/низ: пластины 60×165×2", ha="center",
            fontsize=8, color="#455a64")


def side_view(ax, state):
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(-48, 42)
    ax.set_ylim(-38, 184)
    ax.set_xlabel("Z — глубина, мм", fontsize=9)
    ax.set_ylabel("Y — высота, мм", fontsize=9)
    ax.grid(True, ls=":", alpha=0.25)
    ax.tick_params(labelsize=8)
    ax.set_title("Вид сбоку после совмещения осей", fontsize=11, weight="bold")

    # Обе стойки после сдвига имеют одинаковые наружные габариты в Y/Z.
    ax.add_patch(Rectangle((-35.526039, Y_BOTTOM), 60, 180,
                           fc="#c5e1a5", ec="#558b2f", lw=1.4, alpha=0.75))
    ax.add_patch(Rectangle((-35.526039, Y_BOTTOM), 60, 180,
                           fc="none", ec="#0277bd", lw=1.2, ls="--"))
    ax.add_patch(Circle((HOLE_Z, HOLE_Y), R_BIG, fc="white", ec="#558b2f",
                        lw=1.5, hatch="////"))
    ax.add_patch(Circle((HOLE_Z, HOLE_Y), R_SMALL, fc="none", ec="#0277bd",
                        lw=1.4, ls="--"))
    ax.plot([HOLE_Z], [HOLE_Y], marker="+", color="#37474f", ms=8)

    if state == "wound":
        ax.add_patch(Circle((HOLE_Z, HOLE_Y), R_ROLL, fc="#fff3e0",
                            ec="#bf360c", lw=1.3, alpha=0.8))
        ax.add_patch(Circle((HOLE_Z, HOLE_Y), R_BIG, fc="none", ec="#e65100",
                            lw=1.0, ls="--"))
        ax.annotate("рулон ≈Ø33 мм*", xy=(HOLE_Z + R_ROLL * 0.7,
                                           HOLE_Y + R_ROLL * 0.7),
                    xytext=(18, 151), fontsize=8.5, color="#bf360c",
                    arrowprops=dict(arrowstyle="->", color="#bf360c"))
    else:
        top_y = HOLE_Y - R_BIG
        bottom_y = top_y - DROP
        ax.plot([24.5, 24.5], [top_y, bottom_y], color="#1565c0", lw=4,
                solid_capstyle="butt")
        ax.annotate("спущенная ткань", xy=(24.5, 45), xytext=(-43, 25),
                    fontsize=8.5, color="#1565c0",
                    arrowprops=dict(arrowstyle="->", color="#1565c0"))

    ax.annotate("Ø31.6", xy=(HOLE_Z - R_BIG, HOLE_Y),
                xytext=(-46, 105), fontsize=8.5, color="#558b2f",
                arrowprops=dict(arrowstyle="->", color="#558b2f"))
    ax.annotate("Ø17", xy=(HOLE_Z + R_SMALL, HOLE_Y),
                xytext=(22, 105), fontsize=8.5, color="#0277bd",
                arrowprops=dict(arrowstyle="->", color="#0277bd"))
    ax.text(-5.5, 169, "оси совмещены", ha="center", fontsize=8.5,
            color="#37474f")
    ax.text(-5.5, -31, "стойка: 60×180", ha="center", fontsize=8.5,
            color="#455a64")


def make_image(state, path, title):
    fig = plt.figure(figsize=(16, 10), facecolor="#f7f9fc")
    fig.text(0.055, 0.955, title, fontsize=20, weight="bold", color="#263238")
    fig.text(0.055, 0.918,
             "КОНЦЕПТУАЛЬНАЯ СХЕМА · не окончательный сборочный чертёж",
             fontsize=10, color="#b71c1c", weight="bold")

    front = fig.add_axes([0.055, 0.205, 0.56, 0.66])
    side = fig.add_axes([0.685, 0.235, 0.27, 0.60])
    front_view(front, state)
    side_view(side, state)

    legend = [
        Line2D([0], [0], color="#558b2f", lw=5, label="большая стойка"),
        Line2D([0], [0], color="#0277bd", lw=5, label="маленькая стойка"),
        Line2D([0], [0], color="#e65100", lw=5, label="барабан / вал"),
        Line2D([0], [0], color="#1565c0", lw=5, label="ткань"),
    ]
    fig.legend(handles=legend, loc="lower left", bbox_to_anchor=(0.055, 0.105),
               ncol=4, frameon=False, fontsize=9)
    fig.text(0.055, 0.065,
             "Важно: Ø31.6 и Ø17 не должны быть плотной посадкой вала в таких же дырках — нужен зазор или подшипник.",
             fontsize=9.5, color="#b71c1c")
    fig.text(0.055, 0.035,
             "* Если 150 мм — длина ткани: ≈1.51 оборота на барабане Ø31.6. Если 150 мм — длина барабана, расчёт намотки нужен по высоте ткани.",
             fontsize=9, color="#455a64")
    fig.text(0.055, 0.012,
             "Ориентация верх/низ и расстояние между стойками на этой схеме условны; мотор и электроника показаны схематично.",
             fontsize=8.5, color="#607d8b")

    fig.savefig(path, dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


make_image("wound", "/home/user/blind_project/setup_wound.png",
           "1 / 2 · Шторина полностью намотана")
make_image("lowered", "/home/user/blind_project/setup_lowered.png",
           "2 / 2 · Шторина спущена")

# Одна общая картинка для быстрого просмотра.
from PIL import Image, ImageOps, ImageDraw
paths = ["/home/user/blind_project/setup_wound.png",
         "/home/user/blind_project/setup_lowered.png"]
imgs = [Image.open(p).convert("RGB") for p in paths]
w = max(im.width for im in imgs)
h = max(im.height for im in imgs)
combo = Image.new("RGB", (w, h * 2 + 24), "white")
for i, im in enumerate(imgs):
    combo.paste(im, (0, i * (h + 24)))
combo.save("/home/user/blind_project/assembly_states.png")
print("saved: setup_wound.png, setup_lowered.png, assembly_states.png")
