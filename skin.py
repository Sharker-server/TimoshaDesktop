# -*- coding: utf-8 -*-
"""Стили окон 2.4: «Обычный», CHROME X, Лагуна, Аква; 2.17 — T-Memory (неоновая консоль, следы лапок).

Здесь — палитры, живые фоны карточек (рыбки, кои, кубики, пузырьки), облачка в цвет стиля
и подсветка за курсором (Reveal) для плиток, облачков и кнопок. ui.py вызывает отсюда
функции рисования; сам этот модуль ui не импортирует."""
import math, os, time

from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import (QColor, QPen, QBrush, QPainterPath, QLinearGradient, QRadialGradient,
                           QConicalGradient, QGradient, QFont, QFontDatabase, QPainter, QPixmap)

NAMES = ("normal", "chrome", "lagoon", "aqua", "memory", "newyear", "maslenitsa")      # 2.28: + Новогодний
CUR = {"name": "normal", "bg": "full"}       # bg: full / calm / off


def name():
    return CUR["name"]


def styled():
    return CUR["name"] != "normal"


def motion():
    """Скорость живого фона: 1 — полный, 0.4 — спокойный, 0 — выключен."""
    return {"full": 1.0, "calm": 0.4}.get(CUR["bg"], 0.0)


# ---------------- палитры ----------------
PALETTES = {
    "chrome": dict(bg="#0e1b40", edge="#6d82b3", ink="#f2f7ff", text="#d6e1f5", body="#e8efff", muted="#93a5c9",
                   hint="#8193b9", soft="#182a57", soft2="#1f3363", field="#122248", line="#22365f",
                   track="#263a6c", tog_off="#2e3f6b", mic_bg="#1b2c58", mic_fg="#d4e3ff", icon="#d4e3ff",
                   cloud_icon="#1d2a48", scroll="#2f4475", chip_bg="#20406a", chip_fg="#9ff4ff",
                   seg_on="#31508a", seg_off="#9fb2d6", knob="#ffffff", artist="#a3b4d6",
                   danger="#ff8fa8", danger_edge="#6a3450", danger_edge_h="#8b4565", danger_bg_h="#2a1f3d",
                   btn_bg="#142550", btn_bg_h="#1c3166", neutral_edge="#33497c", neutral_edge_h="#4b64a0",
                   err_bg="#3e2340", err_fg="#ffb3c4", code_bg="#070d22", code_fg="#e8f3ff", shadow="#000000"),
    "lagoon": dict(bg="#06242e", edge="#1f5a66", ink="#eafcff", text="#cfeef2", body="#e2f8fb", muted="#8fc0c7",
                   hint="#7cabb3", soft="#0b3440", soft2="#0f3d4a", field="#082c37", line="#0f3a46",
                   track="#134553", tog_off="#1a4b58", mic_bg="#0f3744", mic_fg="#bff6ef", icon="#bff6ef",
                   cloud_icon="#ffd6e4", scroll="#1d5562", chip_bg="#3a2440", chip_fg="#ffb3cc",
                   seg_on="#155262", seg_off="#8fc0c7", knob="#ffffff", artist="#93c6cc",
                   danger="#ff8fa8", danger_edge="#5e2f45", danger_edge_h="#7c3d58", danger_bg_h="#2b1a2a",
                   btn_bg="#0a2f3a", btn_bg_h="#0f3b48", neutral_edge="#1b5260", neutral_edge_h="#2a6e7e",
                   err_bg="#3b1f2e", err_fg="#ffb3c4", code_bg="#021218", code_fg="#e2f8fb", shadow="#000000"),
    "aqua": dict(bg="#0b5d8c", edge="#8fe3ff", ink="#ffffff", text="#eaf8ff", body="#f4fbff", muted="#b9e2f5",
                 hint="#a6d6ee", soft="#1673a6", soft2="#1d80b4", field="#0a5683", line="#2a86b6",
                 track="#0d4f78", tog_off="#2b7aa6", mic_bg="#1a74a6", mic_fg="#ffffff", icon="#ffffff",
                 cloud_icon="#ffffff", scroll="#4aa3cf", chip_bg="#eef9ff", chip_fg="#0b5a8e",
                 seg_on="#2aa9e0", seg_off="#cdeefc", knob="#ffffff", artist="#cfeefc",
                 danger="#ffc2cf", danger_edge="#b0506e", danger_edge_h="#d0688a", danger_bg_h="#2d5c8a",
                 btn_bg="#0f6a9c", btn_bg_h="#1679b0", neutral_edge="#4fb4e0", neutral_edge_h="#8fdcff",
                 err_bg="#6a2a4a", err_fg="#ffd6df", code_bg="#032c4a", code_fg="#eaf8ff", shadow="#001a30"),
    "memory": dict(bg="#0a1619", edge="#8fe9ff", ink="#c8f5ff", text="#a9e4f2", body="#c8f5ff", muted="#6fb3c2",
                   hint="#5d9dab", soft="#0f262c", soft2="#143039", field="#081417", line="#1c4650",
                   track="#12333b", tog_off="#2a6170", mic_bg="#0f2a31", mic_fg="#8fe9ff", icon="#8fe9ff",
                   cloud_icon="#8fe9ff", scroll="#2c6d7c", chip_bg="#0f2f38", chip_fg="#8fe9ff",
                   seg_on="#1f5a68", seg_off="#6fb3c2", knob="#e9fbff", artist="#7fc4d3",
                   danger="#ff9db0", danger_edge="#6a3446", danger_edge_h="#8b4560", danger_bg_h="#2a1a24",
                   btn_bg="#0c2025", btn_bg_h="#12303a", neutral_edge="#2a6a78", neutral_edge_h="#8fe9ff",
                   err_bg="#3a1f2a", err_fg="#ffb3c4", code_bg="#04090b", code_fg="#c8f5ff", shadow="#000000"),
    # 2.28: Новогодний — ночное синее небо, снег, золото звезды и красный колпак
    "newyear": dict(bg="#0d1e3a", edge="#3a5a8c", ink="#f4f8ff", text="#d8e4f5", body="#e8f0ff", muted="#94a8c8",
                    hint="#8195b8", soft="#16294b", soft2="#1c3257", field="#10213f", line="#21375e",
                    track="#253d68", tog_off="#2c426d", mic_bg="#18305a", mic_fg="#e2ecff", icon="#e2ecff",
                    cloud_icon="#eaf3ff", scroll="#2f4878", chip_bg="#3a2a14", chip_fg="#ffd34d",
                    seg_on="#2a4a80", seg_off="#a8bbdb", knob="#ffffff", artist="#a9bcdc",
                    danger="#ff9aa8", danger_edge="#6a3446", danger_edge_h="#8b4560", danger_bg_h="#2a1a2e",
                    btn_bg="#13264a", btn_bg_h="#1a3260", neutral_edge="#34507f", neutral_edge_h="#5577b0",
                    err_bg="#3e2236", err_fg="#ffb3c4", code_bg="#060d1c", code_fg="#e8f0ff", shadow="#000000"),
}
PALETTES["maslenitsa"] = dict(
    bg="#fff3dc", edge="#c7995d", ink="#581522", text="#651d2c", body="#58262c", muted="#814b42",
    hint="#8e5747", soft="#f9e4c4", soft2="#f3d9b2", field="#fff8e9", line="#e5c7a2",
    track="#ead0a9", tog_off="#dfc5a5", mic_bg="#f7dec0", mic_fg="#7f2031", icon="#7f2031",
    cloud_icon="#8b2332", scroll="#c69065", chip_bg="#f7dfb3", chip_fg="#772233",
    seg_on="#f3d7ac", seg_off="#8b4e43", knob="#fff8e5", artist="#815243",
    danger="#a01830", danger_edge="#c77c82", danger_edge_h="#ab4656", danger_bg_h="#f9dfe0",
    btn_bg="#fae8c9", btn_bg_h="#f5d6a5", neutral_edge="#d4aa7e", neutral_edge_h="#b08659",
    err_bg="#fae0dc", err_fg="#891e33", code_bg="#f6e5cb", code_fg="#662435", shadow="#733b30",
)
# основной, тёмный, цвет текста на основном
ACCENT = {"chrome": ("#7ff0ff", "#9fc4ff", "#0b1426"),
          "lagoon": ("#ff8fb1", "#ff7aa8", "#2b0f1c"),
          "aqua": ("#7fe3ff", "#d2f7ff", "#04324f"),
          "memory": ("#8fe9ff", "#5fd2f0", "#061215"),
          "newyear": ("#ffd34d", "#ffbf2e", "#2a1d00")}
# подложки значков: (мягкая, мягкая при наведении, выделение текста)
ACCENT_SOFT = {"chrome": ("#1b3f6e", "#24548c", "#2c5f9a"),
               "lagoon": ("#123f4c", "#1a5260", "#7a3a58"),
               "aqua": ("#2a8fc4", "#3aa3d8", "#3ab0e6"),
               "memory": ("#12343d", "#194854", "#1f5a68"),
               "newyear": ("#26355a", "#30416c", "#5a4a22")}
# пятно подсветки и её край
REVEAL = {"chrome": ("#7ff0ff", "#b28bff"), "lagoon": ("#ff8fb1", "#5ff3e6"), "aqua": ("#ffffff", "#bff3ff"),
          "memory": ("#8fe9ff", "#5fd2f0"), "newyear": ("#ffd34d", "#ff7a7a")}


ACCENT["maslenitsa"] = ("#a12339", "#7d1429", "#fff5e3")
ACCENT_SOFT["maslenitsa"] = ("#f7d8b8", "#f0bf99", "#f7daa8")
REVEAL["maslenitsa"] = ("#ffc21c", "#e6a000")      # 3.2: подсветка и край — золотые

# ---------------- шрифты ----------------
# Шрифты стилей лежат в assets/fonts (OFL: Exo 2, Comfortaa, Nunito, Michroma, Varela Round).
# Если их нет — берём похожие шрифты Windows.
DISPLAY = {"chrome": ["Exo 2", "Bahnschrift", "Segoe UI Semibold"],
           "lagoon": ["Comfortaa", "Candara", "Segoe UI"],
           "aqua": ["Nunito", "Trebuchet MS", "Segoe UI"],
           "memory": ["Tektur", "Bahnschrift", "Consolas"],
           "newyear": ["Nunito", "Comfortaa", "Segoe UI"]}
DISPLAY["maslenitsa"] = ["Lora", "PT Serif", "Georgia"]     # 3.1: Lora (OFL) лежит в assets/fonts
_fonts_loaded = []


ASSETS = [""]          # 3.1: папка assets (для картинок узоров Масленицы)


def load_fonts(folder):
    if _fonts_loaded:
        return
    _fonts_loaded.append(True)
    ASSETS[0] = os.path.dirname(folder)
    try:
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith((".ttf", ".otf")):
                QFontDatabase.addApplicationFont(os.path.join(folder, f))
    except OSError:
        pass


def display_family(base):
    fams = DISPLAY.get(CUR["name"])
    if not fams:
        return base
    try:
        have = set(QFontDatabase.families())
    except Exception:
        return base
    for f in fams:
        if f in have:
            return f
    return base


def dfont(base, px, weight=QFont.Bold):
    f = QFont(display_family(base))
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


# ---------------- общий таймер анимаций ----------------
class _Ticker:
    """Один таймер на все живые фоны и подсветки: перерисовывает только видимые окна."""

    def __init__(self):
        self.timer = None
        self.bg = set()          # окна с живым фоном
        self.fx = set()          # Reveal, которые сейчас меняются
        self.last = time.time()

    def _ensure(self):
        if self.timer is None:
            self.timer = QTimer()
            self.timer.setTimerType(Qt.PreciseTimer)      # 2.28.1: ровные кадры — снег и рыбки плывут без рывков
            self.timer.timeout.connect(self._tick)
        if not self.timer.isActive():
            self.last = time.time()
            self.timer.start(33)

    def watch_bg(self, w):
        self.bg.add(w)
        if motion() > 0 and styled():
            self._ensure()

    def poke(self, rv):
        self.fx.add(rv)
        self._ensure()

    def restart(self):
        if motion() > 0 and styled() and self.bg:
            self._ensure()

    def _tick(self):
        now = time.time()
        dt = min(0.1, now - self.last)
        self.last = now
        for rv in list(self.fx):
            try:
                if not rv.step(dt):
                    self.fx.discard(rv)
            except RuntimeError:
                self.fx.discard(rv)
        anim = motion() > 0 and styled()
        self._n = getattr(self, "_n", 0) + 1
        if anim and (motion() >= 1 or self._n % 2 == 0):     # полный — каждый кадр (30 в с), спокойный — через один
            for w in list(self.bg):
                try:
                    if w.isVisible():
                        w.update()
                except RuntimeError:
                    self.bg.discard(w)
        if not self.fx and not anim:
            self.timer.stop()


TICK = _Ticker()


def bg_animating():
    """Живой фон сейчас сам перерисовывает окна (тогда свои таймеры перерисовки не нужны)."""
    return motion() > 0 and styled()


# ---------------- подсветка за курсором ----------------
class Reveal:
    """Мягкое пятно света идёт за мышкой, ближний край загорается.
    Появляется за ~0.2 с, гаснет за ~0.6 с. Виджет зовёт move/leave и paint."""

    def __init__(self, widget, radius=90):
        self.w = widget
        self.r = radius
        self.a = 0.0
        self.on = False
        self.mouse = QPointF(-999, -999)
        self.cur = QPointF(-999, -999)

    def move(self, pos):
        pos = QPointF(pos)
        if self.a < 0.02:
            self.cur = QPointF(pos)
        self.mouse = pos
        self.on = True
        TICK.poke(self)

    def leave(self):
        self.on = False
        TICK.poke(self)

    def step(self, dt):
        tgt = 1.0 if self.on else 0.0
        if self.a < tgt:
            self.a = min(tgt, self.a + dt / 0.2)
        elif self.a > tgt:
            self.a = max(tgt, self.a - dt / 0.6)
        k = min(1.0, dt / 0.09)
        self.cur = self.cur + (self.mouse - self.cur) * k
        self.w.update()
        moving = (self.mouse - self.cur).manhattanLength() > 0.5
        return moving or abs(self.a - tgt) > 0.001

    def paint(self, p, path, accent=None, strength=1.0, colors=None):
        if self.a <= 0.01:
            return
        spot_c, edge_c = colors or REVEAL.get(CUR["name"], (None, None))
        spot = QColor(spot_c or accent or "#e7a1a5")
        edge = QColor(edge_c or accent or "#e7a1a5")
        a = self.a * strength
        g = QRadialGradient(self.cur, self.r)
        c0 = QColor(spot); c0.setAlphaF((0.52 if CUR["name"] == "maslenitsa" and not colors else 0.30) * a)
        c1 = QColor(spot); c1.setAlphaF(0.10 * a)
        c2 = QColor(spot); c2.setAlphaF(0.0)
        g.setColorAt(0, c0); g.setColorAt(0.45, c1); g.setColorAt(1, c2)
        p.save()
        p.setClipPath(path)
        p.fillRect(path.boundingRect(), QBrush(g))
        p.restore()
        eg = QRadialGradient(self.cur, self.r * 1.25)
        e0 = QColor(edge); e0.setAlphaF(0.95 * a)
        e1 = QColor(edge); e1.setAlphaF(0.0)
        eg.setColorAt(0, e0); eg.setColorAt(1, e1)
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QBrush(eg), 2.0))
        p.drawPath(path)
        p.restore()


# ---------------- облачка ----------------
def cloud_fill(rect, alpha=1.0):
    """Кисть для облачка в цвет стиля (None — обычный кремовый)."""
    n = CUR["name"]
    if n == "chrome":
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        for at, c in ((0, "#f4f8ff"), (0.45, "#c3cfe4"), (0.62, "#8a9ab8"), (1, "#d6e0f0")):
            col = QColor(c); col.setAlphaF(alpha); g.setColorAt(at, col)
        return QBrush(g)
    if n == "lagoon":
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        for at, c in ((0, "#0f4452"), (1, "#062631")):
            col = QColor(c); col.setAlphaF(0.95 * alpha); g.setColorAt(at, col)
        return QBrush(g)
    if n == "aqua":
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        for at, c in ((0, "#7fe3ff"), (0.45, "#2bb3e6"), (0.8, "#0a7fc0"), (1, "#1aa6dc")):
            col = QColor(c); col.setAlphaF(alpha); g.setColorAt(at, col)
        return QBrush(g)
    if n == "memory":
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        for at, c in ((0, "#10292f"), (1, "#071316")):
            col = QColor(c); col.setAlphaF(0.96 * alpha); g.setColorAt(at, col)
        return QBrush(g)
    if n == "maslenitsa":
        return _grad(rect, ((0, "#fff8e8"), (1, "#f1d7ad")))
    if n == "newyear":                    # 2.28: тёмные облачка ночного неба
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        for at, c in ((0, "#22406e"), (1, "#0e1f3d")):
            col = QColor(c); col.setAlphaF(0.97 * alpha); g.setColorAt(at, col)
        return QBrush(g)
    return None


def cloud_edge(alpha=1.0):
    n = CUR["name"]
    c = {"chrome": "#3b4352", "lagoon": "#ff8fb1", "aqua": "#ffffff", "memory": "#8fe9ff", "newyear": "#cfe2ff", "maslenitsa": "#a12339"}.get(n)
    if c is None:
        return None
    col = QColor(c)
    col.setAlphaF(alpha * (0.55 if n == "lagoon" else 0.8))
    return col


def cloud_gloss(p, path, rect, alpha=1.0):
    """Блик сверху облачка: хром — полоса, аква — гелевый пузырь, лагуна — неоновая кромка."""
    n = CUR["name"]
    if n == "maslenitsa":                 # 3.1: облачко спокойное — внутри ничего не летает
        return
    if n == "newyear":
        snow_cap(p, path, rect, alpha)
        return
    if n not in ("chrome", "aqua", "lagoon", "memory"):
        return
    p.save()
    p.setClipPath(path)
    p.setPen(Qt.NoPen)
    if n == "memory":                     # неон светится изнутри по краю
        for w, a in ((9, 0.10), (5, 0.16)):
            gc = QColor(80, 210, 255); gc.setAlphaF(a * alpha)
            p.setPen(QPen(gc, w))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
    elif n == "aqua":
        g = QLinearGradient(rect.topLeft(), QPointF(rect.x(), rect.y() + rect.height() * 0.5))
        g.setColorAt(0, QColor(255, 255, 255, int(170 * alpha)))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(QRectF(rect.x() + rect.width() * 0.14, rect.y() + 6, rect.width() * 0.72,
                                 rect.height() * 0.42), 20, 20)
    elif n == "chrome":
        p.setBrush(QColor(255, 255, 255, int(120 * alpha)))
        p.drawRect(QRectF(rect.x(), rect.y() + rect.height() * 0.18, rect.width(), 4))
    else:
        g = QRadialGradient(QPointF(rect.x() + rect.width() * 0.3, rect.bottom()), rect.width() * 0.7)
        g.setColorAt(0, QColor(255, 143, 177, int(60 * alpha)))
        g.setColorAt(1, QColor(255, 143, 177, 0))
        p.setBrush(QBrush(g))
        p.drawRect(rect)
    p.restore()


def snow_cap(p, path, rect, alpha=1.0):
    """2.28: снежная шапка сверху облачка — неровный край, лёгкая голубая тень под снегом."""
    x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
    cap = QPainterPath()
    cap.moveTo(x - 4, y - 4)
    cap.lineTo(x + w + 4, y - 4)
    edge = (0.36, 0.30, 0.40, 0.33, 0.42, 0.34, 0.39, 0.31, 0.37)
    n = len(edge) - 1
    cap.lineTo(x + w + 4, y + h * edge[-1])
    for i in range(n, 0, -1):
        x0, x1 = x + w * i / n, x + w * (i - 1) / n
        y1 = y + h * edge[i - 1]
        cap.quadTo(QPointF((x0 + x1) / 2, y + h * (edge[i] + edge[i - 1]) / 2 + h * 0.07), QPointF(x1, y1))
    cap.lineTo(x - 4, y + h * edge[0])
    cap.closeSubpath()
    p.save()
    p.setClipPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(150, 190, 240, int(70 * alpha)))
    p.drawPath(cap.translated(0, h * 0.045))
    g = QLinearGradient(QPointF(x, y), QPointF(x, y + h * 0.42))
    g.setColorAt(0, QColor(255, 255, 255, int(250 * alpha)))
    g.setColorAt(1, QColor(228, 238, 252, int(245 * alpha)))
    p.setBrush(QBrush(g))
    p.drawPath(cap)
    p.restore()


def snowflakes(p, r, t, count, alpha=1.0, color=(255, 255, 255), seed=0, speed=1.0):
    """2.28: падающий снег в прямоугольнике r. Без случайностей: место снежинки зависит только от времени."""
    if count <= 0 or r.width() < 4:
        return
    p.save()
    p.setPen(Qt.NoPen)
    tile_w, tile_h = 420, 440
    for i in range(count):
        k = (i * 0.6180339 + seed * 0.37) % 1.0
        size = 1.2 + (i * 7 % 5) * 0.45
        v = (14 + size * 9) * speed
        yy = (t * v + k * tile_h * 3.1) % tile_h
        xx = ((k * 1.7 + i * 0.137) % 1.0 * tile_w + 6 * math.sin(t * 0.9 + i)) % tile_w
        a = alpha * (0.45 + 0.12 * size)
        c = QColor(*color); c.setAlphaF(max(0.0, min(1.0, a)))
        p.setBrush(c)
        first_x = math.ceil((r.left() - size - xx) / tile_w)
        last_x = math.floor((r.right() + size - xx) / tile_w)
        first_y = math.ceil((r.top() - size - yy) / tile_h)
        last_y = math.floor((r.bottom() + size - yy) / tile_h)
        for col in range(first_x, last_x + 1):
            for row in range(first_y, last_y + 1):
                p.drawEllipse(QPointF(xx + col * tile_w, yy + row * tile_h), size, size)
    p.restore()


# ---------------- фон карточек ----------------
NO_OBJ = [False]       # фоновый режим плеера: свои светлячки вместо кубиков фона


_LAST_BASE = {}


def card_bg(p, path, rect, now, mini=False, objects=True, obj_k=1.0, busy=False, lagoon_player=False, particles=True, body_rect=None, embroidery=True):
    """Рисует фон карточки в стиле (с живыми рыбками и т. п.). False — стиль обычный.
    obj_k — видимость предметов фона (0..1): пока окно тянут, рыбки плавно прячутся и потом возвращаются.
    busy — окно прямо сейчас меняет размер: неподвижный слой не перерисовываем, а растягиваем последний."""
    global OBJ_ALPHA
    n = CUR["name"]
    if n == "normal":
        return False
    saved = OBJ_ALPHA
    if obj_k < 0.999:
        OBJ_ALPHA = {False: saved[False] * max(0.0, obj_k), True: saved[True] * max(0.0, obj_k)}
        if obj_k <= 0.01:
            objects = False
    try:
        return _card_bg(p, path, rect, now, mini, objects, busy, lagoon_player, particles, body_rect, embroidery)
    finally:
        OBJ_ALPHA = saved


def _card_bg(p, path, rect, now, mini, objects, busy, lagoon_player=False, particles=True, body_rect=None, embroidery=True):
    n = CUR["name"]
    m = motion()
    t = now * (m if m > 0 else 0.0)
    fn = {"chrome": _bg_chrome, "lagoon": _bg_lagoon, "aqua": _bg_aqua, "memory": _bg_memory,
          "newyear": _bg_newyear, "maslenitsa": _bg_maslenitsa}[n]
    if not particles and n in ("aqua", "lagoon"):
        from functools import partial
        fn = partial(fn, particles=False)
    p.save()
    p.setClipPath(path)
    NO_OBJ[0] = not objects
    last = _LAST_BASE.get(n)
    if n == "lagoon" and lagoon_player:
        # Один образец цвета «чёлки» для всех пропорций плеера. Рыбок и пузырьки не масштабируем.
        reference = QRectF(0, 0, 720, 58)
        p.save()
        p.translate(rect.topLeft())
        p.scale(rect.width() / reference.width(), rect.height() / reference.height())
        _lagoon_base(p, reference)
        _lagoon_glow(p, reference, t)
        p.restore()
        _bg_lagoon(p, rect, t, m, mini, "objects", particles=particles)
        base = False
    elif n == "aqua":
        fn(p, rect, t, m, mini)
        base = False
    elif busy and not mini and last is not None:     # тянут — растягиваем готовую картинку (быстро, без рывков)
        p.drawPixmap(rect, last, QRectF(last.rect()))
        fn(p, rect, t, m, mini, "anim")
        base = False
    else:
        base = None if mini else _base_pixmap(p, n, rect, fn)
    if base is False:
        pass
    elif base is not None:                    # неподвижная часть — готовой картинкой, рисуем только движение
        _LAST_BASE[n] = base
        p.drawPixmap(rect.topLeft(), base)
        fn(p, rect, t, m, mini, "anim")
    else:
        fn(p, rect, t, m, mini)
    if n == "maslenitsa" and embroidery:
        body = rect if body_rect is None else body_rect
        if body.height() > 60 or body_rect is not None:
            folk_band(p, body.adjusted(0, 0, 0, -5), 7 if mini else 9)
    p.restore()
    # край
    p.save()
    p.setBrush(Qt.NoBrush)
    if n == "chrome":
        cg = QConicalGradient(rect.center(), (now * 40) % 360 if m > 0 else 30)
        for at, c in ((0, "#7ff0ff"), (0.25, "#b28bff"), (0.5, "#ff9be1"), (0.75, "#ffe9a8"), (1, "#7ff0ff")):
            cg.setColorAt(at, QColor(c))
        p.setPen(QPen(QBrush(cg), 2.0))
    elif n == "lagoon":
        p.setPen(QPen(QColor(95, 243, 230, 110), 1.5))
    elif n == "memory":                       # светящаяся неоновая рамка
        p.setClipPath(path)
        for w, a in ((12, 22), (7, 40)):
            p.setPen(QPen(QColor(80, 210, 255, a), w))
            p.drawPath(path)
        p.setClipping(False)
        p.setPen(QPen(QColor(143, 233, 255, 235), 2.0))
    elif n == "newyear":
        p.setPen(QPen(QColor(207, 226, 255, 150), 1.5))
    elif n == "maslenitsa":                   # 3.2: край переливается золотом
        cg = QConicalGradient(rect.center(), (now * 30) % 360 if m > 0 else 30)
        for at, c in ((0, "#e0a020"), (0.25, "#fff1c4"), (0.5, "#c9851e"), (0.75, "#f6c14a"), (1, "#e0a020")):
            cg.setColorAt(at, QColor(c))
        p.setPen(QPen(QBrush(cg), 1.8))
    else:
        p.setPen(QPen(QColor(255, 255, 255, 170), 1.6))
    p.drawPath(path)
    p.restore()
    return True


_BASES = {}


def _base_pixmap(p, n, rect, fn):
    """Неподвижный слой фона (градиенты, сияние, звёзды, лучи сетки) — рисуем один раз на размер окна."""
    try:
        from PySide6.QtGui import QPixmap, QPainter
        dpr = p.device().devicePixelRatioF()
        key = (n, int(rect.width()), int(rect.height()), round(dpr, 2))
        pm = _BASES.get(key)
        if pm is None:
            pm = QPixmap(int(rect.width() * dpr) + 1, int(rect.height() * dpr) + 1)
            if pm.isNull():
                return None
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            fn(q, QRectF(0, 0, rect.width(), rect.height()), 0.0, 0.0, False, "base")
            q.end()
            while len(_BASES) >= 10:          # 2.24.1: держим только последние размеры (каждый — несколько МБ)
                _BASES.pop(next(iter(_BASES)))
            _BASES[key] = pm
        return pm
    except Exception:
        return None


OBJ_ALPHA = {False: 0.42, True: 0.9}     # в окнах предметы фона приглушены, в превью — ярко


def _grad(rect, stops, vertical=True):
    g = QLinearGradient(rect.topLeft(), rect.bottomLeft() if vertical else rect.topRight())
    for at, c in stops:
        g.setColorAt(at, QColor(c))
    return QBrush(g)


def _bg_chrome(p, r, t, m, mini, layer="all"):
    hy = r.bottom() - r.height() * (0.26 if not mini else 0.34)
    cx = r.center().x()
    if layer != "anim":
        _chrome_base(p, r)
    if layer == "base":
        return
    _chrome_details(p, r, t, mini, hy, cx)
    _chrome_anim(p, r, t, mini, hy)


def _chrome_base(p, r):
    p.fillRect(r, _grad(r, ((0, "#14295e"), (0.6, "#0a1534"), (1, "#03060f"))))
    # туман-сияние
    g = QRadialGradient(QPointF(r.x() + r.width() * 0.75, r.y() + r.height() * 0.1), r.width() * 0.8)
    g.setColorAt(0, QColor(178, 139, 255, 60))
    g.setColorAt(1, QColor(178, 139, 255, 0))
    p.fillRect(r, QBrush(g))


def _chrome_details(p, r, t, mini, hy, cx):
    # звёзды
    p.setPen(Qt.NoPen)
    for i in range(10 if mini else 22):
        x = r.x() + (i * 97.3 % 1.0 + (i * 0.618) % 1.0) % 1.0 * r.width()
        y = r.y() + ((i * 0.377) % 1.0) * r.height() * 0.55
        a = 0.45 + 0.35 * math.sin(t * 2.2 + i * 1.7)
        p.setBrush(QColor(220, 240, 255, int(255 * max(0.0, a) * 0.6)))
        p.drawEllipse(QPointF(x, y), 1.1, 1.1)
    # перспективная сетка внизу (лучи стоят на месте)
    pen = QPen(QColor(127, 240, 255, 46), 1.0)
    p.setPen(pen)
    for i in range(-8, 9):
        p.drawLine(QPointF(cx + i * 18, hy), QPointF(cx + i * 90, r.bottom() + 4))


def _chrome_anim(p, r, t, mini, hy):
    for k in range(7):
        q = ((k + (t * 0.6) % 1.0) / 7.0)
        y = hy + (r.bottom() - hy) * q * q
        c = QColor(127, 240, 255, int(20 + 70 * q))
        p.setPen(QPen(c, 1.0))
        p.drawLine(QPointF(r.x(), y), QPointF(r.right(), y))
    # хромированные кубики
    cubes = ((0.86, 0.30, 15, 0.0), (0.12, 0.62, 10, 2.1), (0.68, 0.74, 8, 4.2))
    for fx, fy, s, ph in (cubes[:2] if mini else cubes):
        cx2 = r.x() + fx * r.width()
        cy2 = r.y() + fy * r.height() + 6 * math.sin(t * 0.9 + ph)
        if NO_OBJ[0]:
            break
        p.save()
        p.setOpacity(p.opacity() * OBJ_ALPHA[mini])          # приглушены, чтобы не спорили с текстом
        _cube(p, QPointF(cx2, cy2), s * (0.8 if mini else 1.0), t * 0.5 + ph)
        p.restore()


def _cube(p, c, s, ang):
    """Маленький изометрический хромированный кубик, медленно вращается."""
    pts = []
    for dx, dy, dz in ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)):
        ca, sa = math.cos(ang), math.sin(ang)
        x, z = dx * ca - dz * sa, dx * sa + dz * ca
        cb, sb = math.cos(0.6), math.sin(0.6)
        y, z = dy * cb - z * sb, dy * sb + z * cb
        pts.append((QPointF(c.x() + x * s, c.y() + y * s), z))
    faces = ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 3, 7, 4))
    order = sorted(faces, key=lambda f: -sum(pts[i][1] for i in f))
    shades = ("#f4f8ff", "#c3cfe4", "#8a9ab8", "#d6e0f0", "#aebbd4", "#e6eef9")
    p.setPen(QPen(QColor(40, 50, 80, 120), 0.8))
    for k, f in enumerate(order[3:]):
        path = QPainterPath(pts[f[0]][0])
        for i in f[1:]:
            path.lineTo(pts[i][0])
        path.closeSubpath()
        p.setBrush(QColor(shades[(faces.index(f)) % len(shades)]))
        p.drawPath(path)


def _lagoon_base(p, r):
    p.fillRect(r, _grad(r, ((0, "#04202a"), (1, "#083a46"))))
    g = QRadialGradient(QPointF(r.right() - r.width() * 0.1, r.y() + r.height() * 0.15), r.width() * 0.5)
    g.setColorAt(0, QColor(95, 243, 230, 40))
    g.setColorAt(1, QColor(95, 243, 230, 0))
    p.fillRect(r, QBrush(g))


def _lagoon_glow(p, r, t):
    # свет лава-лампы слева внизу — дышит
    pulse = 0.75 + 0.25 * math.sin(t * 0.8)
    g = QRadialGradient(QPointF(r.x() + r.width() * 0.08, r.bottom() - r.height() * 0.12), r.width() * 0.55)
    g.setColorAt(0, QColor(255, 95, 162, int(85 * pulse)))
    g.setColorAt(1, QColor(255, 95, 162, 0))
    p.fillRect(r, QBrush(g))


def _bg_lagoon(p, r, t, m, mini, layer="all", particles=True):
    if layer not in ("anim", "objects"):
        _lagoon_base(p, r)
    if layer == "base":
        return
    if layer != "objects":
        _lagoon_glow(p, r, t)
    # кои
    track = 1200.0                                          # путь не зависит от ширины окна
    fish = ((0.80, 0.0, "kohaku", 1.0), (0.90, 0.47, "ogon", 0.8), (0.70, 0.72, "showa", 0.9))
    for fy, ph, kind, sc in (fish[:2] if mini else fish):
        x = r.x() - 80 + ((t * 18 * sc + ph * track) % track)
        if x > r.right() + 80:
            continue
        y = r.y() + r.height() * fy + 6 * math.sin(t * 0.7 + ph * 9)
        # 2.23.1: и сверху/снизу кои не заплывают за край (низкая челка у края экрана)
        mh = 16 * (0.6 if mini else 0.85) * sc
        y = max(r.y() + mh, min(r.bottom() - mh, y)) if r.height() > 2 * mh else r.center().y()
        # 2.24: у краёв окна кои плавно растворяются и появляются — не «вылезают» за край и не режутся им
        half = 46 * (0.6 if mini else 0.85) * sc * 0.75
        edge = min(x - half - r.x(), r.right() - (x + half))
        fade = max(0.0, min(1.0, (edge - 6) / (24 if mini else 46)))
        if fade <= 0.01:
            continue
        p.save()
        p.setOpacity(p.opacity() * OBJ_ALPHA[mini] * fade)
        _koi(p, QPointF(x, y), (0.6 if mini else 0.85) * sc, t * 3.2 + ph * 7, kind)
        p.restore()
    # пузырьки
    if not particles:
        return
    p.setPen(QPen(QColor(200, 255, 250, 90), 1.0))
    p.setBrush(Qt.NoBrush)
    for i in range(4 if mini else 8):
        q = (t * 0.07 + i * 0.137) % 1.0
        x = r.x() + r.width() * ((i * 0.29 + 0.1) % 1.0) + 4 * math.sin(t + i)
        y = r.bottom() - q * r.height()
        p.drawEllipse(QPointF(x, y), 2 + i % 3, 2 + i % 3)


KOI = {"kohaku": ("#fbf7f2", "#ff5a36"), "ogon": ("#ffcf5a", "#ffa62b"), "showa": ("#1f1b20", "#ff6a3d")}


def _koi(p, c, s, ph, kind):
    """Кои сверху: изгибающееся тело, плавники, пятна. Смотрит вправо."""
    base, spot = KOI[kind]
    L = 46 * s
    n = 12
    spine = []
    for i in range(n + 1):
        u = i / n
        x = c.x() + L * (0.5 - u)
        y = c.y() + math.sin(ph - u * 3.2) * (1.0 + 7.0 * u * u) * s
        spine.append(QPointF(x, y))

    def wid(u):
        return (2.0 + 8.5 * math.sin(math.pi * min(1.0, u * 1.25 + 0.05)) * (1 - 0.55 * u)) * s
    left, right = [], []
    for i, pt in enumerate(spine):
        u = i / n
        a = spine[max(0, i - 1)]
        b = spine[min(n, i + 1)]
        dx, dy = b.x() - a.x(), b.y() - a.y()
        ln = math.hypot(dx, dy) or 1
        nx, ny = -dy / ln, dx / ln
        w = wid(u)
        left.append(QPointF(pt.x() + nx * w, pt.y() + ny * w))
        right.append(QPointF(pt.x() - nx * w, pt.y() - ny * w))
    body = QPainterPath(left[0])
    for q in left[1:]:
        body.lineTo(q)
    for q in reversed(right):
        body.lineTo(q)
    body.closeSubpath()
    # хвост
    tail = spine[-1]
    tp = QPainterPath(tail)
    sw = math.sin(ph - 3.4) * 6 * s
    tp.cubicTo(QPointF(tail.x() - 8 * s, tail.y() - 9 * s + sw), QPointF(tail.x() - 15 * s, tail.y() - 8 * s + sw),
               QPointF(tail.x() - 14 * s, tail.y() + sw))
    tp.cubicTo(QPointF(tail.x() - 15 * s, tail.y() + 8 * s + sw), QPointF(tail.x() - 8 * s, tail.y() + 9 * s + sw), tail)
    fin_c = QColor(base); fin_c.setAlpha(150)
    p.setPen(Qt.NoPen)
    p.setBrush(fin_c)
    p.drawPath(tp)
    # грудные плавники
    f0 = spine[3]
    for sgn in (1, -1):
        fp = QPainterPath(f0)
        fl = math.sin(ph * 1.3) * 2 * s
        fp.quadTo(QPointF(f0.x() - 5 * s, f0.y() + sgn * (14 * s + fl)), QPointF(f0.x() - 10 * s, f0.y() + sgn * 9 * s))
        fp.closeSubpath()
        p.drawPath(fp)
    # тень под рыбкой
    p.setBrush(QColor(0, 0, 0, 40))
    p.drawPath(body.translated(2 * s, 4 * s))
    # тело с объёмом
    g = QLinearGradient(QPointF(c.x(), c.y() - 9 * s), QPointF(c.x(), c.y() + 9 * s))
    hi = QColor(base).lighter(118)
    g.setColorAt(0, hi); g.setColorAt(0.5, QColor(base)); g.setColorAt(1, QColor(base).darker(125))
    p.setBrush(QBrush(g))
    p.drawPath(body)
    p.save()
    p.setClipPath(body)
    p.setBrush(QColor(spot))
    for u, rr in ((0.12, 6.5), (0.42, 7.5), (0.68, 5.0)):
        q = spine[int(u * n)]
        p.drawEllipse(QPointF(q.x(), q.y() + (2 if u > 0.3 else -1) * s), rr * s, rr * 0.8 * s)
    if kind == "showa":
        p.setBrush(QColor("#ffffff"))
        q = spine[int(0.55 * n)]
        p.drawEllipse(q, 4 * s, 3 * s)
    p.setBrush(QColor(255, 255, 255, 70))
    p.drawEllipse(QPointF(spine[2].x(), spine[2].y() - 3 * s), 9 * s, 2.5 * s)
    p.restore()
    p.setBrush(QColor(20, 20, 24))
    p.drawEllipse(QPointF(spine[0].x() - 3 * s, spine[0].y() - 3 * s), 1.0 * s, 1.0 * s)
    p.drawEllipse(QPointF(spine[0].x() - 3 * s, spine[0].y() + 3 * s), 1.0 * s, 1.0 * s)


# ---------------- T-Memory: тёмный экран, развёртка и следы лапок ----------------
def _bg_memory(p, r, t, m, mini, layer="all"):
    if layer != "anim":
        g = QRadialGradient(QPointF(r.center().x(), r.y() + r.height() * 0.4), max(r.width(), r.height()) * 0.85)
        g.setColorAt(0, QColor("#12292f"))
        g.setColorAt(0.65, QColor("#0a1619"))
        g.setColorAt(1, QColor("#050b0d"))
        p.fillRect(r, QBrush(g))
        p.setPen(QPen(QColor(0, 0, 0, 46), 1.0))             # полосы развёртки
        y = r.y() + 1.5
        while y < r.bottom():
            p.drawLine(QPointF(r.x(), y), QPointF(r.right(), y))
            y += 3.0
    if layer != "base" and not NO_OBJ[0]:
        _memory_paws(p, r, t, mini)


def _sun_ray(r0, r1, w):
    """Луч-лепесток: широкий у диска, острый на конце, края чуть выгнуты."""
    ray = QPainterPath(QPointF(-w, -r0))
    ray.cubicTo(QPointF(-w * 1.15, -(r0 + (r1 - r0) * 0.45)), QPointF(-w * 0.35, -(r0 + (r1 - r0) * 0.8)), QPointF(0, -r1))
    ray.cubicTo(QPointF(w * 0.35, -(r0 + (r1 - r0) * 0.8)), QPointF(w * 1.15, -(r0 + (r1 - r0) * 0.45)), QPointF(w, -r0))
    ray.closeSubpath()
    return ray


def draw_folk_sun(p, center, radius, color, disk=True, hover=False):
    """3.1: солнышко как в макете — восемь острых лучей-лепестков и светлый диск с золотым ободком."""
    p.save()
    p.translate(center)
    r = radius
    grad = QLinearGradient(QPointF(0, -r), QPointF(0, r))
    grad.setColorAt(0, QColor("#f6c14a" if not hover else "#ffcc5c"))
    grad.setColorAt(1, QColor("#d98e1f" if not hover else "#e79a28"))
    edge = QPen(QColor("#b9771a"), max(1.0, r * 0.03))
    edge.setJoinStyle(Qt.RoundJoin)
    p.setPen(edge)
    p.setBrush(QBrush(grad))
    ray = _sun_ray(r * 0.46, r, r * 0.17)
    for i in range(8):
        p.drawPath(ray)
        p.rotate(45)
    if disk:
        d = r * 0.5
        dg = QRadialGradient(QPointF(-d * 0.25, -d * 0.3), d * 1.3)
        dg.setColorAt(0, QColor("#fff6cf"))
        dg.setColorAt(0.6, QColor("#fbe3a0" if not hover else "#fde9ae"))
        dg.setColorAt(1, QColor("#f1c15c"))
        p.setPen(QPen(QColor("#d8992b"), max(1.4, r * 0.06)))
        p.setBrush(QBrush(dg))
        p.drawEllipse(QPointF(), d, d)
        p.setPen(QPen(QColor(255, 255, 255, 120), max(1.0, r * 0.025)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(), d * 0.84, d * 0.84)
    p.restore()


_FOLK_PX = {}
_FOLK_SC = {}


def _folk_px(name):
    pm = _FOLK_PX.get(name)
    if pm is None:
        pm = QPixmap(os.path.join(ASSETS[0], "folk", name + ".png")) if ASSETS[0] else QPixmap()
        _FOLK_PX[name] = pm
    return pm


def _folk_scaled(name, w, h):
    """Картинка узора, заранее уменьшенная до нужных пикселей (мелкие детали не рассыпаются на «лесенку»)."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    key = (name, w, h)
    pm = _FOLK_SC.get(key)
    if pm is None:
        src = _folk_px(name)
        if src.isNull():
            return src
        pm = src.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        if len(_FOLK_SC) > 120:
            _FOLK_SC.clear()
        _FOLK_SC[key] = pm
    return pm


def _dev_scale(p):
    try:
        tr = p.deviceTransform()
        return max(0.5, math.hypot(tr.m11(), tr.m12()))
    except Exception:
        return 1.0


def folk_band(p, r, h, wide=False):
    """Полоса вышивки крестом вдоль низа прямоугольника r высотой h (бесшовная плитка)."""
    name = "folk_band" if wide else "folk_band_thin"
    src = _folk_px(name)
    if src.isNull() or h <= 0:
        return
    k = _dev_scale(p)
    tw = h * src.width() / src.height()
    pm = _folk_scaled(name, tw * k, h * k)
    x = r.left()
    y = r.bottom() - h
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setClipRect(r, Qt.IntersectClip)
    while x < r.right():
        width = min(tw, r.right() - x)
        source = QRectF(0, 0, pm.width() * width / tw, pm.height())
        p.drawPixmap(QRectF(x, y, width, h), pm, source)
        x += tw
    p.restore()


# узоры, которые плывут по фону: (картинка, доля размера)
_FOLK_SUNS = (("folk_sun", 1.0), ("folk_rosette", 0.9))
_FOLK_SIGNS = (("folk_star", 0.7), ("folk_field", 0.8), ("folk_rhomb", 0.95))
_FOLK_TILE = (420.0, 340.0)        # узоры живут в плитке постоянного размера — окно тянут, а они не прыгают


def _bg_maslenitsa(p, r, t, m, mini, layer="all"):
    """3.1: лён, тёплое солнце в углу и вышитая кайма внизу; по фону, как рыбки в Лагуне, плывут солнышки,
    розетки, звёзды и ромбы — три слоя на разной скорости. Неподвижный слой кешируется."""
    if layer != "anim":
        p.fillRect(r, _grad(r, ((0, "#fffaf0"), (1, "#f5e8cf"))))
        g = QRadialGradient(QPointF(r.right() - r.width() * 0.1, r.y() + r.height() * 0.05), max(60.0, r.width() * 0.55))
        g.setColorAt(0, QColor(255, 231, 163, 90))
        g.setColorAt(1, QColor(255, 231, 163, 0))
        p.fillRect(r, QBrush(g))
    if layer == "base" or m <= 0 or NO_OBJ[0]:
        return
    kind = CUR.get("maslenitsa_bg", "all")
    pool = _FOLK_SUNS if kind == "suns" else _FOLK_SIGNS if kind == "signs" else _FOLK_SUNS + _FOLK_SIGNS
    calm = CUR["bg"] == "calm"
    count = (3 if mini else 4) if calm else (6 if mini else 10)
    TW, TH = _FOLK_TILE
    k = _dev_scale(p)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    for i in range(count):
        lay = 0 if calm else i % 3            # 0 — дальний, крупный и бледный; 2 — ближний
        size = (46, 30, 20)[lay] * (0.75 if mini else 1.0)
        speed = (5.0, 9.0, 14.0)[lay]
        name, kk = pool[(i * 7 + lay) % len(pool)]
        sz = size * kk
        pm = _folk_scaled(name, sz * k, sz * k)
        if pm.isNull():
            continue
        # место в плитке зависит только от времени и номера — не от размера окна
        tx = (((i * 0.6180339) % 1.0) * TW - t * speed) % TW
        ty = (((i * 0.4142136) % 1.0) * TH - t * speed * 0.42) % TH
        a = OBJ_ALPHA[mini] * (0.34, 0.48, 0.62)[lay]
        ang = (t * (6 + lay * 4) + i * 37) % 360
        half = sz * 0.75
        for col in range(math.ceil((r.left() - half - tx) / TW), math.floor((r.right() + half - tx) / TW) + 1):
            for row in range(math.ceil((r.top() - half - ty) / TH), math.floor((r.bottom() + half - ty) / TH) + 1):
                p.save()
                p.setOpacity(p.opacity() * a)
                p.translate(tx + col * TW, ty + row * TH)
                p.rotate(ang)
                p.drawPixmap(QRectF(-sz / 2, -sz / 2, sz, sz), pm, QRectF(pm.rect()))
                p.restore()
    p.restore()


def _bg_newyear(p, r, t, m, mini, layer="all"):
    """2.28 Новогодний: ночное небо, редкие звёзды, тихо падает снег (вместо рыбок Лагуны)."""
    if layer != "anim":
        p.fillRect(r, _grad(r, ((0, "#0b1a33"), (0.6, "#16305a"), (1, "#1d3d6b"))))
        g = QRadialGradient(QPointF(r.right() - r.width() * 0.12, r.y() + r.height() * 0.1), r.width() * 0.45)
        g.setColorAt(0, QColor(255, 236, 170, 34))
        g.setColorAt(1, QColor(255, 236, 170, 0))
        p.fillRect(r, QBrush(g))
    if layer == "base":
        return
    # Кешируется только небо: при смене размеров окна звёзды и снег рисуются круглыми поверх него.
    p.setPen(Qt.NoPen)
    tile_w, tile_h = 420, 360
    for i in range(10 if mini else 22):
        sx = ((i * 0.381966 + 0.05) % 1.0) * tile_w
        sy = (i * 0.754877 % 1.0) * tile_h
        radius = 0.9 + (i % 3) * 0.35
        p.setBrush(QColor(255, 248, 220, 70 + (i * 37) % 80))
        for col in range(math.ceil((r.left() - radius - sx) / tile_w),
                         math.floor((r.right() + radius - sx) / tile_w) + 1):
            for row in range(math.ceil((r.top() - radius - sy) / tile_h),
                             math.floor((r.bottom() + radius - sy) / tile_h) + 1):
                p.drawEllipse(QPointF(sx + col * tile_w, sy + row * tile_h), radius, radius)
    if not NO_OBJ[0]:
        snowflakes(p, r, t, 12 if mini else 26, OBJ_ALPHA[mini] * 1.15)


# дорожки: (старт x, старт y, конец x, конец y — в долях окна; волна; сдвиг по времени; размер)
_PAW_TRAILS = ((-0.05, 0.86, 1.05, 0.30, 0.10, 0.0, 1.0), (1.05, 0.95, 0.25, -0.06, -0.08, 9.0, 0.8))
PAW_STEP = 36.0          # шаг между следами, px
PAW_SPEED = 46.0         # px/с — кот идёт не спеша
PAW_LIFE = 5.5           # след гаснет за столько секунд
PAW_PAUSE = 4.0          # пауза между проходами


def _memory_paws(p, r, t, mini):
    if t <= 0:
        return
    k = OBJ_ALPHA[mini]
    # 2.24: высота-ориентир не зависит от текущей высоты окна — пока панель плавно меняет размер,
    # следы не «съезжают» и не носятся по экрану (раньше брали r.height(), он менялся каждый кадр)
    hh = r.width() * (0.62 if mini else 1.35)
    for ti, (x0, y0, x1, y1, amp, shift, sc) in enumerate(_PAW_TRAILS):
        if mini and ti:
            continue
        ax, ay = r.x() + r.width() * x0, r.y() + hh * y0
        bx, by = r.x() + r.width() * x1, r.y() + hh * y1
        length = math.hypot(bx - ax, by - ay)
        n = max(4, int(length / (PAW_STEP * (0.7 if mini else 1.0))))
        period = length / PAW_SPEED + PAW_LIFE + PAW_PAUSE
        tc = (t + shift) % period
        for i in range(n):
            born = i * (length / n) / PAW_SPEED
            age = tc - born
            if age < 0 or age > PAW_LIFE:
                continue
            a = min(1.0, age / 0.18) * (1.0 - age / PAW_LIFE) ** 1.4
            f = (i + 0.5) / n
            wob = math.sin(f * math.pi * 1.6) * amp * hh
            dwob = math.cos(f * math.pi * 1.6) * math.pi * 1.6 * amp * hh
            dx, dy = (bx - ax), (by - ay) + dwob
            d = math.hypot(dx, dy) or 1.0
            side = 7.0 * sc * (1 if i % 2 else -1)
            cx = ax + (bx - ax) * f - dy / d * side
            cy = ay + (by - ay) * f + wob + dx / d * side
            _paw(p, QPointF(cx, cy), (0.62 if mini else 1.0) * sc, math.degrees(math.atan2(dy, dx)) + 90, a * k)


def _paw(p, c, s, ang, alpha):
    """Светящийся отпечаток лапки: подушечка и четыре пальчика."""
    if alpha <= 0.01:
        return
    p.save()
    p.translate(c)
    p.rotate(ang)
    p.scale(s, s)
    p.setPen(Qt.NoPen)
    glow = QColor(80, 210, 255); glow.setAlphaF(0.22 * alpha)
    p.setBrush(glow)
    p.drawEllipse(QPointF(0, 1), 13, 13)
    col = QColor(143, 233, 255); col.setAlphaF(0.85 * alpha)
    p.setBrush(col)
    p.drawEllipse(QPointF(0, 4), 5.6, 4.6)
    for tx, ty in ((-6.6, -2.2), (-2.6, -6.6), (2.6, -6.6), (6.6, -2.2)):
        p.drawEllipse(QPointF(tx, ty), 2.4, 2.6)
    p.restore()


def _bg_aqua(p, r, t, m, mini, layer="all", particles=True):
    if layer != "anim":
        _aqua_base(p, r)
    if layer != "base":
        _aqua_anim(p, r, t, mini, particles)


def _aqua_base(p, r):
    g = QRadialGradient(QPointF(0.5, -0.1), 1.25)
    g.setCoordinateMode(QGradient.ObjectBoundingMode)
    g.setColorAt(0, QColor("#4fd6f6"))
    g.setColorAt(0.45, QColor("#1592cc"))
    g.setColorAt(1, QColor("#043d66"))
    p.fillRect(r, QBrush(g))


def _aqua_anim(p, r, t, mini, particles=True):
    # лучи света сверху
    p.setPen(Qt.NoPen)
    for i in range(3 if mini else 5):
        x = r.x() + r.width() * (0.1 + i * 0.2) + 20 * math.sin(t * 0.35 + i)
        ray = QPainterPath(QPointF(x - 8, r.y()))
        ray.lineTo(QPointF(x + 14, r.y()))
        ray.lineTo(QPointF(x + 60, r.bottom()))
        ray.lineTo(QPointF(x + 10, r.bottom()))
        ray.closeSubpath()
        rg = QLinearGradient(QPointF(0, r.y()), QPointF(0, r.bottom()))
        a = int(28 + 14 * math.sin(t * 0.8 + i * 2))
        rg.setColorAt(0, QColor(255, 255, 255, a))
        rg.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(rg))
        p.drawPath(ray)
    # рыбки
    track = 1100.0                                          # путь не зависит от ширины окна
    for i, (fy, col, sc, d) in enumerate(((0.72, "#ffb030", 1.0, 1), (0.84, "#ff6f91", 0.8, -1), (0.62, "#fff27a", 0.7, 1))):
        if mini and i == 2:
            continue
        q = (t * 22 * sc + i * 0.37 * track) % track
        x = r.x() - 40 + q if d > 0 else r.right() + 40 - q
        if x > r.right() + 40 or x < r.x() - 40:
            continue
        y = r.y() + r.height() * fy + 5 * math.sin(t * 1.3 + i * 2)
        p.save()
        p.setOpacity(p.opacity() * OBJ_ALPHA[mini])
        _fish(p, QPointF(x, y), (0.75 if mini else 1.0) * sc, d, t * 6 + i, col)
        p.restore()
    # пузырьки с бликом
    for i in range((5 if mini else 11) if particles else 0):
        q = (t * (0.09 + (i % 3) * 0.02) + i * 0.173) % 1.0
        x = r.x() + r.width() * ((i * 0.381 + 0.05) % 1.0) + 5 * math.sin(t * 1.6 + i)
        y = r.bottom() + 8 - q * (r.height() + 16)
        rr = 2.2 + (i % 4) * 1.4
        p.setPen(QPen(QColor(255, 255, 255, 150), 1.0))
        p.setBrush(QColor(255, 255, 255, 30))
        p.drawEllipse(QPointF(x, y), rr, rr)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(QPointF(x - rr * 0.35, y - rr * 0.35), rr * 0.3, rr * 0.3)
    # гелевый блик сверху
    gl = QLinearGradient(r.topLeft(), QPointF(r.x(), r.y() + 90))
    gl.setColorAt(0, QColor(255, 255, 255, 70))
    gl.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(QRectF(r.x(), r.y(), r.width(), 90), QBrush(gl))


def _fish(p, c, s, d, ph, col):
    p.save()
    p.translate(c)
    p.scale(d * s, s)
    w = math.sin(ph) * 3
    body = QPainterPath(QPointF(10, 0))
    body.cubicTo(QPointF(6, -7), QPointF(-6, -7), QPointF(-9, 0))
    body.cubicTo(QPointF(-6, 7), QPointF(6, 7), QPointF(10, 0))
    tail = QPainterPath(QPointF(-8, 0))
    tail.lineTo(QPointF(-16, -6 + w))
    tail.lineTo(QPointF(-15, 6 + w))
    tail.closeSubpath()
    p.setPen(Qt.NoPen)
    tc = QColor(col); tc.setAlpha(200)
    p.setBrush(tc)
    p.drawPath(tail)
    g = QLinearGradient(QPointF(0, -7), QPointF(0, 7))
    g.setColorAt(0, QColor(col).lighter(125)); g.setColorAt(1, QColor(col).darker(115))
    p.setBrush(QBrush(g))
    p.drawPath(body)
    p.setBrush(QColor(255, 255, 255, 170))
    p.drawRect(QRectF(-1, -6, 2.2, 12))
    p.setBrush(QColor(20, 30, 50))
    p.drawEllipse(QPointF(5.5, -1.5), 1.3, 1.3)
    p.restore()


def preview_bg(p, path, rect, style, now):
    """Фон карточки выбора стиля (рисуется в стиле карточки, а не текущем)."""
    old = CUR["name"]
    CUR["name"] = style
    try:
        if style == "normal":
            p.save()
            p.setClipPath(path)
            p.fillRect(rect, _grad(rect, ((0, "#34303a"), (1, "#26232b"))))
            p.restore()
            p.setPen(QPen(QColor("#4a4451"), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        else:
            card_bg(p, path, rect, now, mini=True)
    finally:
        CUR["name"] = old


# ---------------- кнопки меню возможностей (облачка в стилях) ----------------
def menu_shape(r):
    """Форма кнопки меню над Тимошей: хром и аква — стеклянные шарики, лагуна — стеклянные квадратики.
    Возвращает (QPainterPath, центр значка, прямоугольник подписи, подпись внутри?)."""
    n = CUR["name"]
    c = QPointF(r.center().x(), r.center().y() + 4)
    path = QPainterPath()
    if n == "lagoon":
        s = 66.0
        box = QRectF(c.x() - s / 2, c.y() - s / 2, s, s)
        path.addRoundedRect(box, 18, 18)
        return path, QPointF(c.x(), c.y() - 9), QRectF(box.x(), box.bottom() - 24, s, 16), True
    rad = 34.0
    path.addEllipse(c, rad, rad)
    return path, c, QRectF(r.x(), c.y() + rad + 6, r.width(), 16), False


def paint_menu_button(p, r, hover, alpha=1.0):
    """Рисует кнопку меню в стиле; hover 0..1 — плавная реакция на наведение. Возвращает форму."""
    n = CUR["name"]
    path, ic, lab, inside = menu_shape(r)
    b = path.boundingRect()
    c = b.center()
    p.save()
    p.setOpacity(p.opacity() * alpha)
    # свечение при наведении
    if hover > 0.01:
        glow = {"chrome": QColor(127, 240, 255), "lagoon": QColor(255, 143, 177), "aqua": QColor(170, 245, 255),
                "memory": QColor(80, 210, 255), "newyear": QColor(255, 211, 77)}.get(n) or QColor(255, 211, 77)
        g = QRadialGradient(c, b.width() * 0.95)
        g0 = QColor(glow); g0.setAlphaF(0.55 * hover)
        g1 = QColor(glow); g1.setAlphaF(0.0)
        g.setColorAt(0.55, g0); g.setColorAt(1, g1)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawEllipse(c, b.width() * 0.95, b.height() * 0.95)
    # тень
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 60))
    p.drawPath(path.translated(0, 4))
    if n == "chrome":
        g = QRadialGradient(QPointF(c.x() - b.width() * 0.18, c.y() - b.height() * 0.22), b.width() * 0.75)
        g.setColorAt(0, QColor("#6f8fe0")); g.setColorAt(0.45, QColor("#1b2d6e")); g.setColorAt(1, QColor("#050a1e"))
        p.setBrush(QBrush(g))
        cg = QConicalGradient(c, 120)
        for at, col in ((0, "#ffffff"), (0.3, "#9fb8ff"), (0.55, "#ffffff"), (0.8, "#7ff0ff"), (1, "#ffffff")):
            cg.setColorAt(at, QColor(col))
        p.setPen(QPen(QBrush(cg), 1.6 + hover * 0.8))
        p.drawPath(path)
    elif n == "lagoon":
        g = QLinearGradient(b.topLeft(), b.bottomLeft())
        g.setColorAt(0, QColor(18, 72, 86, 235)); g.setColorAt(1, QColor(6, 36, 46, 235))
        p.setBrush(QBrush(g))
        e = QColor(95, 243, 230) if hover < 0.5 else QColor(255, 143, 177)
        e.setAlphaF(0.45 + 0.45 * hover)
        p.setPen(QPen(e, 1.4))
        p.drawPath(path)
    elif n == "memory":
        g = QLinearGradient(b.topLeft(), b.bottomLeft())
        g.setColorAt(0, QColor(16, 41, 47, 245)); g.setColorAt(1, QColor(7, 19, 22, 245))
        p.setBrush(QBrush(g))
        for w, a in ((8, 26), (5, 44)):
            p.setPen(QPen(QColor(80, 210, 255, int(a * (1 + hover))), w))
            p.drawPath(path)
        p.setPen(QPen(QColor(143, 233, 255, 240), 1.8 + hover * 0.8))
        p.drawPath(path)
    else:
        g = QRadialGradient(QPointF(c.x(), c.y() - b.height() * 0.25), b.width() * 0.8)
        g.setColorAt(0, QColor("#e6fbff")); g.setColorAt(0.4, QColor("#5fd6f7")); g.setColorAt(1, QColor("#0a78b8"))
        p.setBrush(QBrush(g))
        p.setPen(QPen(QColor(255, 255, 255, 220), 1.5))
        p.drawPath(path)
    # блик
    p.save()
    p.setClipPath(path)
    p.setPen(Qt.NoPen)
    if n == "memory":
        pass
    elif n == "lagoon":
        hl = QLinearGradient(b.topLeft(), QPointF(b.x(), b.y() + b.height() * 0.5))
        hl.setColorAt(0, QColor(255, 255, 255, 46)); hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(hl))
        p.drawRect(b)
    else:
        hl = QLinearGradient(b.topLeft(), QPointF(b.x(), b.y() + b.height() * 0.55))
        hl.setColorAt(0, QColor(255, 255, 255, 170 if n == "aqua" else 120)); hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(hl))
        p.drawEllipse(QRectF(b.x() + b.width() * 0.16, b.y() + 3, b.width() * 0.68, b.height() * 0.46))
    p.restore()
    p.restore()
    return path, ic, lab, inside


def menu_icon_color():
    return {"chrome": QColor("#eef6ff"), "lagoon": QColor("#ffd6e4"), "aqua": QColor("#ffffff"),
            "memory": QColor("#8fe9ff"), "newyear": QColor("#eaf3ff")}.get(CUR["name"], None)


# ---------------- плитки настроек в стилях ----------------
def paint_tile_bg(p, r, hover):
    """Фон плитки настроек как на холсте: хром — тёмное стекло с голубой кромкой, лагуна — стекло с неоном,
    аква — гелевое стекло. Возвращает (цвет значка, фон кружка значка, круглый ли значок)."""
    n = CUR["name"]
    path = QPainterPath()
    rad = 14 if n == "chrome" else (6 if n == "memory" else 16)
    path.addRoundedRect(r, rad, rad)
    p.save()
    if hover > 0.01:
        glow = {"chrome": QColor(90, 200, 255), "lagoon": QColor(255, 120, 170), "aqua": QColor(150, 240, 255),
                "memory": QColor(80, 210, 255), "newyear": QColor(255, 211, 77)}.get(n, QColor(255, 211, 77))
        for i, w in enumerate((10, 6, 3)):
            gc = QColor(glow); gc.setAlphaF(0.10 * hover * (i + 1))
            p.setPen(QPen(gc, w))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
    if n == "chrome":
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(30, 44, 90, 150)); g.setColorAt(1, QColor(10, 16, 40, 160))
        edge = QColor(140, 180, 240, 72) if hover < 0.01 else QColor(127, 240, 255, int(72 + 160 * hover))
    elif n == "lagoon":
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(255, 255, 255, 22)); g.setColorAt(1, QColor(255, 255, 255, 6))
        edge = QColor(150, 230, 240, 64) if hover < 0.01 else QColor(255, 170, 205, int(64 + 170 * hover))
    elif n == "memory":
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(80, 210, 255, 20)); g.setColorAt(1, QColor(80, 210, 255, 6))
        edge = QColor(143, 233, 255, int(90 + 160 * hover))
    else:
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(255, 255, 255, 92)); g.setColorAt(1, QColor(255, 255, 255, 30))
        edge = QColor(255, 255, 255, int(165 + 60 * hover))
    p.setBrush(QBrush(g))
    p.setPen(QPen(edge, 1.2))
    p.drawPath(path)
    if n == "aqua":                       # стеклянная кромка сверху
        p.setPen(QPen(QColor(255, 255, 255, 230), 1))
        p.drawLine(QPointF(r.x() + rad, r.y() + 1.5), QPointF(r.right() - rad, r.y() + 1.5))
    p.restore()
    if n == "chrome":
        return QColor("#0b1426"), "chrome", True
    if n == "lagoon":
        return QColor("#ff9fc0"), "lagoon", False
    if n == "memory":
        return QColor("#8fe9ff"), "memory", False
    return QColor("#ffffff"), "aqua", True


def paint_icon_box(p, box, kind):
    """Подложка значка плитки: хромовый шарик, неоновый квадратик или гелевая капля."""
    p.save()
    if kind == "chrome":
        g = QLinearGradient(box.topLeft(), box.bottomLeft())
        for at, c in ((0, "#f4f8ff"), (0.45, "#c3cfe4"), (0.52, "#8a9ab8"), (1, "#d6e0f0")):
            g.setColorAt(at, QColor(c))
        p.setPen(QPen(QColor(255, 255, 255, 200), 1))
        p.setBrush(QBrush(g))
        p.drawEllipse(box)
    elif kind == "lagoon":
        p.setPen(QPen(QColor(255, 160, 200, 90), 1))
        p.setBrush(QColor(255, 120, 170, 36))
        p.drawRoundedRect(box, 10, 10)
    elif kind == "memory":
        p.setPen(QPen(QColor(143, 233, 255, 200), 1.5))
        p.setBrush(QColor(80, 210, 255, 26))
        p.drawRoundedRect(box, 4, 4)
    else:
        g = QLinearGradient(box.topLeft(), box.bottomLeft())
        for at, c in ((0, "#7fe3ff"), (0.48, "#2bb3e6"), (0.52, "#0a7fc0"), (1, "#1aa6dc")):
            g.setColorAt(at, QColor(c))
        p.setPen(QPen(QColor(255, 255, 255, 180), 1))
        p.setBrush(QBrush(g))
        p.drawEllipse(box)
    p.restore()


def halo_text(p, rect, flags, text, color, halo=None, alpha=0.55):
    """Текст с мягким ореолом — читается поверх рыбок, кубиков и пузырьков."""
    h = QColor(halo if halo is not None else "#000000")
    h.setAlphaF(alpha)
    p.save()
    p.setPen(h)
    for dx, dy in ((0, 1), (1, 0), (-1, 0), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1)):
        p.drawText(rect.translated(dx, dy), flags, text)
    p.setPen(color)
    p.drawText(rect, flags, text)
    p.restore()


# ---------------- пластинка ТимошаPlay ----------------
RING = {"normal": None, "chrome": "#7ff0ff", "lagoon": "#ff8fb1", "aqua": "#ffffff", "memory": "#8fe9ff",
        "newyear": "#ffd34d"}
# 2.24: фон этикетки — по стилю самого Тимоши в пластинке (а не всегда розовый)
LABEL = {"normal": ("#fff3f5", "#f2b8c2"), "chrome": ("#4a6fd0", "#101d48"), "lagoon": ("#2a7f8c", "#0b3039"),
         "aqua": ("#d6f8ff", "#2bb3e6"), "memory": ("#2a5a66", "#0a1a1e"), "newyear": ("#2a4a80", "#0b1a33")}
PM_STYLE = {}                 # cacheKey картинки → стиль Тимоши на ней
_HEAD = {}


def label_grad(style, center, lr):
    a, b = LABEL.get(style or "normal", LABEL["normal"])
    g = QRadialGradient(QPointF(center.x() - lr * 0.4, center.y() - lr * 0.5), lr * 2)
    g.setColorAt(0, QColor(a)); g.setColorAt(1, QColor(b))
    return g


def head_px(pm, size, zoom=0.82, cy=0.445):
    """Голова Тимоши, заранее уменьшенная до нужного размера (кэш)."""
    size = max(8, int(round(size)))
    key = (pm.cacheKey(), size, round(zoom, 3), round(cy, 3))
    hp = _HEAD.get(key)
    if hp is None:
        w = pm.width()
        side = int(w * zoom)
        crop = pm.copy(int(w * 0.5 - side / 2), int(w * cy - side / 2), side, side)
        hp = crop.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if len(_HEAD) > 120:
            _HEAD.clear()
        _HEAD[key] = hp
    return hp



def paint_vinyl(p, center, radius, angle, cat_pm, accent):
    """Пластинка с Тимошей на этикетке (без дырки в центре). angle — поворот в градусах."""
    ring = QColor(RING.get(CUR["name"]) or accent)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 70))
    p.drawEllipse(center + QPointF(0, 3), radius, radius)
    base = {"chrome": "#0b1020", "lagoon": "#04161c", "aqua": "#06344f", "memory": "#050c0e"}.get(CUR["name"], "#18151c")
    groove = {"chrome": "#1c2846", "lagoon": "#0b2c35", "aqua": "#0b4a6c", "memory": "#12333b"}.get(CUR["name"], "#2a2530")
    p.setBrush(QColor(base))
    p.drawEllipse(center, radius, radius)
    pen_c = QColor(groove)
    r = radius - 3
    while r > radius * 0.42:
        p.setPen(QPen(pen_c, 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(center, r, r)
        r -= 3.0
    # блики стоят на месте, пока бороздки крутятся — как у настоящей пластинки
    sheen = QConicalGradient(center, 35)
    for at, a in ((0, 0), (0.06, 46), (0.12, 0), (0.5, 0), (0.56, 30), (0.62, 0), (1, 0)):
        sheen.setColorAt(at, QColor(255, 255, 255, a))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(sheen))
    p.drawEllipse(center, radius, radius)
    rc = QColor(ring); rc.setAlpha(120)
    p.setPen(QPen(rc, 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(center, radius - 0.8, radius - 0.8)
    # этикетка с Тимошей
    lr = radius * 0.56
    lab = QPainterPath()
    lab.addEllipse(center, lr, lr)
    st = PM_STYLE.get(cat_pm.cacheKey()) if cat_pm is not None else None
    if st is None:
        g = QRadialGradient(QPointF(center.x() - lr * 0.4, center.y() - lr * 0.5), lr * 2)
        g.setColorAt(0, QColor("#fff0f2")); g.setColorAt(1, ring)
    else:
        g = label_grad(st, center, lr)
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawPath(lab)
    if cat_pm is not None and not cat_pm.isNull():
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setClipPath(lab)
        p.translate(center)
        p.rotate(angle)
        try:
            dpr = p.device().devicePixelRatioF()
        except Exception:
            dpr = 1.0
        hp = head_px(cat_pm, lr * 2 * dpr * 1.25)       # голова целиком, с ушами и щёчками
        p.drawPixmap(QRectF(-lr, -lr, lr * 2, lr * 2), hp, QRectF(hp.rect()))
        p.restore()
    p.setPen(QPen(QColor(255, 255, 255, 90), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(lab)
    p.restore()
