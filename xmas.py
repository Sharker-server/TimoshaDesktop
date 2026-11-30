# -*- coding: utf-8 -*-
"""2.28: Новогодний стиль — всё, что живёт поверх рабочего стола.

 • SnowFall — падающий снег по экрану, мокрые снежки на «стекле», салют в полночь.
   Окно прозрачное для мыши: сквозь снег можно кликать как обычно.
 • SnowDrift — сугроб на краю панели задач и снежки. Зажми левую кнопку на сугробе — вылепится
   комочек; веди по сугробу — он катится и растёт; отпусти — мягко падает и лежит (не пружинит).
   Резко подбрось — снежок летит «в экран» и разбивается о стекло. Три кома друг на друге —
   снеговик (Тимоша добавит морковку, угольки, ведёрко и веточки).
 • paint_garland — гирлянда между облачками меню.

Окна рисуют только когда что-то движется; когда всё лежит — таймеры спят (экономим процессор).
Клики сквозь пустые места сугроба проходят сами: у прозрачных окон Windows пропускает мышь там,
где ничего не нарисовано."""
import math
import random
import time

from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, QRect
from PySide6.QtGui import (QColor, QPainter, QPainterPath, QPen, QBrush, QLinearGradient, QRadialGradient,
                           QGuiApplication, QCursor)
from PySide6.QtWidgets import QWidget

LAMP_COLORS = ((255, 90, 90), (255, 211, 77), (90, 209, 255), (125, 255, 138))
GRAVITY = 1700.0          # px/с²
MAX_BALLS = 10
BALL_MIN, BALL_MAX = 7.0, 44.0


def season(now=None):
    """С 1 декабря по 15 января «Новогодний стиль» по умолчанию показывается в выборе стилей."""
    t = time.localtime(now or time.time())
    return t.tm_mon == 12 or (t.tm_mon == 1 and t.tm_mday <= 15)


# ===================================================================
def paint_garland(p, rects, t, alpha=1.0):
    """Гирлянда лежит на снежных шапках облачков и провисает между ними, огоньки мигают по очереди.
    rects — прямоугольники облачков (в любом порядке)."""
    rects = sorted(rects, key=lambda r: r.center().x())
    if len(rects) < 2 or alpha <= 0.01:
        return
    p.save()
    lamps = []
    n = 0
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(30, 44, 30, int(220 * alpha)), 1.8, Qt.SolidLine, Qt.RoundCap))
    tops = [QPointF(r.center().x(), r.y() + r.height() * 0.17) for r in rects]
    path = QPainterPath(tops[0])
    for a, b in zip(tops, tops[1:]):
        gap = abs(b.x() - a.x())
        c = QPointF((a.x() + b.x()) / 2, max(a.y(), b.y()) + 16 + gap * 0.16)
        path.quadTo(c, b)
        for k in (0.2, 0.4, 0.6, 0.8):
            u = 1 - k
            lamps.append((QPointF(u * u * a.x() + 2 * u * k * c.x() + k * k * b.x(),
                                  u * u * a.y() + 2 * u * k * c.y() + k * k * b.y() + 4), n))
            n += 1
    for q in tops:
        lamps.append((QPointF(q.x(), q.y() + 4), n))
        n += 1
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    for pt, i in lamps:
        r, g, b = LAMP_COLORS[i % 4]
        on = 0.55 + 0.45 * math.sin(t * 2.4 + i * 1.3)
        gl = QRadialGradient(pt, 11.0)
        gl.setColorAt(0, QColor(r, g, b, int(110 * on * alpha)))
        gl.setColorAt(1, QColor(r, g, b, 0))
        p.setBrush(gl)
        p.drawEllipse(pt, 11.0, 11.0)
        p.setBrush(QColor(r, g, b, int((150 + 105 * on) * alpha)))
        p.drawEllipse(pt, 3.6, 4.4)
    p.restore()


def _screen_of(cat):
    try:
        c = cat.mapToGlobal(cat.rect().center())
        return QGuiApplication.screenAt(c) or QGuiApplication.primaryScreen()
    except Exception:
        return QGuiApplication.primaryScreen()


def _overlay_flags(click_through):
    f = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint |
         Qt.WindowDoesNotAcceptFocus)
    if click_through:
        f |= Qt.WindowTransparentForInput
    return f


# ===================================================================
class SnowFall(QWidget):
    """Падающий снег, мокрые следы снежков на «стекле» и салют. Сквозь окно кликается всё."""

    AMOUNT = {"light": 46, "storm": 120}

    def __init__(self):
        super().__init__(None, _overlay_flags(True))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.flakes = []
        self.amount = "light"
        self.falling = False
        self.splats = []           # [x, y, размер, t0, куски]
        self.fw = []               # салют: [x, y, t0, цвет, лучи]
        self.fw_until = 0.0
        self.last = time.time()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)        # 2.28.1: ровные кадры — снег не дёргается
        self.timer.timeout.connect(self._tick)

    # ---------- управление ----------
    def place(self, screen):
        g = screen.geometry().adjusted(0, 1, 0, 0)     # на 1 px меньше экрана — Windows не примет за полноэкранную игру
        if self.geometry() != g:
            self.setGeometry(g)
            self.flakes = []

    def set_falling(self, on, amount="light"):
        amount = amount if amount in self.AMOUNT else "light"
        if amount != self.amount:
            self.amount = amount
            self.flakes = []
        self.falling = bool(on)
        self._wake()

    def splat(self, gx, gy, size):
        """Снежок разбился о «стекло» в точке экрана (gx, gy)."""
        p = self.mapFromGlobal(QPointF(gx, gy).toPoint())
        bits = [(random.uniform(0, 2 * math.pi), random.uniform(0.55, 1.15), random.uniform(0.18, 0.4))
                for _ in range(9)]
        self.splats.append([float(p.x()), float(p.y()), float(size), time.time(), bits])
        if len(self.splats) > 8:
            self.splats.pop(0)
        self._wake()

    def fireworks(self, gx, gy, sec=10.0):
        """Салют над точкой экрана (над головой Тимоши)."""
        p = self.mapFromGlobal(QPointF(gx, gy).toPoint())
        self.fw_center = QPointF(p.x(), p.y())
        self.fw_until = time.time() + sec
        self.fw = []
        self._wake()

    def busy(self):
        return self.falling or bool(self.splats) or time.time() < self.fw_until or bool(self.fw)

    def _wake(self):
        if self.busy():
            if not self.isVisible():
                self.show()
            if not self.timer.isActive():
                self.last = time.time()
                self.timer.start(16)                # 60 кадров в секунду — снежинки плывут плавно
        else:
            self.timer.stop()
            self.flakes = []
            if self.isVisible():
                self.hide()

    # ---------- кадр ----------
    def _spawn(self, top=False):
        w, h = max(1, self.width()), max(1, self.height())
        size = random.choice((1.4, 1.8, 2.2, 2.6, 3.2))
        return [random.uniform(0, w), random.uniform(-20, 0) if top else random.uniform(0, h), size,
                18 + size * 13 + random.uniform(-4, 6), random.uniform(0, 6.28), random.uniform(6, 16)]

    def _tick(self):
        now = time.time()
        dt = max(0.0, min(0.1, now - self.last))
        self.last = now
        want = self.AMOUNT[self.amount] if self.falling else 0
        while len(self.flakes) < want:
            self.flakes.append(self._spawn(top=bool(self.flakes)))
        h = self.height()
        keep = []
        for f in self.flakes:
            f[1] += f[3] * dt
            if f[1] > h + 6:
                if len(keep) < want:
                    keep.append(self._spawn(top=True))
                continue
            keep.append(f)
        self.flakes = keep
        self.splats = [s for s in self.splats if now - s[3] < 3.6]
        if now < self.fw_until and (not self.fw or now - self.fw[-1][2] > 0.55):
            c = self.fw_center
            col = random.choice(((255, 211, 77), (90, 209, 255), (255, 107, 138), (125, 255, 138), (255, 255, 255)))
            self.fw.append([c.x() + random.uniform(-260, 260), c.y() - random.uniform(60, 220), now, col,
                            random.randint(10, 14)])
        self.fw = [f for f in self.fw if now - f[2] < 1.6]
        self.update()
        if not self.busy():
            self._wake()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        now = time.time()
        for x, y, s, v, ph, sw in self.flakes:
            p.setBrush(QColor(255, 255, 255, int(110 + 30 * s)))
            p.drawEllipse(QPointF(x + math.sin(now * 0.55 + ph) * sw, y), s, s)
        for x, y, size, t0, bits in self.splats:
            u = (now - t0) / 3.6
            a = 1.0 if u < 0.55 else max(0.0, 1 - (u - 0.55) / 0.45)
            slide = 34 * max(0.0, u - 0.12) ** 1.6                   # мокрый снег медленно сползает
            grow = min(1.0, (now - t0) / 0.08)
            c = QPointF(x, y + slide)
            r = size * (0.6 + 0.4 * grow)
            g = QRadialGradient(c, r)
            g.setColorAt(0, QColor(255, 255, 255, int(235 * a)))
            g.setColorAt(0.75, QColor(236, 244, 255, int(210 * a)))
            g.setColorAt(1, QColor(220, 234, 252, 0))
            p.setBrush(g)
            p.drawEllipse(c, r, r * 0.86)
            for ang, d, s in bits:                                     # брызги вокруг
                q = QPointF(c.x() + math.cos(ang) * r * d * 1.25, c.y() + math.sin(ang) * r * d * 1.05)
                p.setBrush(QColor(250, 252, 255, int(220 * a)))
                p.drawEllipse(q, r * s * 0.5, r * s * 0.42)
            p.setBrush(QColor(255, 255, 255, int(120 * a)))           # потёк вниз
            p.drawRoundedRect(QRectF(c.x() - r * 0.12, c.y(), r * 0.24, slide + r * 0.5), r * 0.12, r * 0.12)
        for x, y, t0, col, rays in self.fw:
            u = (now - t0) / 1.6
            rad = 18 + 90 * (1 - (1 - min(1.0, u * 1.4)) ** 3)
            a = max(0.0, 1 - u) ** 1.2
            pen = QPen(QColor(col[0], col[1], col[2], int(255 * a)), 3.0, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            for i in range(rays):
                ang = i * 2 * math.pi / rays
                d0, d1 = rad * 0.55, rad
                p.drawLine(QPointF(x + math.cos(ang) * d0, y + math.sin(ang) * d0 + 10 * u * u),
                           QPointF(x + math.cos(ang) * d1, y + math.sin(ang) * d1 + 14 * u * u))
            p.setPen(Qt.NoPen)
        p.end()


# ===================================================================
class Ball:
    __slots__ = ("x", "y", "r", "vx", "vy", "state", "ang", "z", "t0", "on", "id")
    _n = 0

    def __init__(self, x, y, r):
        Ball._n += 1
        self.id = Ball._n
        self.x, self.y, self.r = x, y, r
        self.vx = self.vy = 0.0
        self.state = "held"          # held / fall / rest / fly
        self.ang = 0.0
        self.z = 0.0
        self.t0 = time.time()
        self.on = None               # на каком снежке лежит (id) или None — на сугробе


class SnowDrift(QWidget):
    """Сугроб у панели задач и снежки с мягкой физикой."""

    COL = 6                      # ширина столбика высот сугроба, px
    BASE_H = 15.0                # высота сугроба

    def __init__(self, on_snowman=None, on_splat=None):
        super().__init__(None, _overlay_flags(False))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(False)
        self.on_snowman = on_snowman       # (точка экрана) → Тимоша радуется
        self.on_splat = on_splat           # (x, y экрана, размер) → след на «стекле»
        self.balls = []
        self.held = None
        self.hist = []                     # [(время, x, y)] — для скорости броска
        self.heights = []
        self.ground = 0.0                  # y основания сугроба (верх панели задач) в координатах окна
        self.snowmen = set()               # id нижних комов, ставших снеговиками
        self.last = time.time()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)

    # ---------- раскладка ----------
    def place(self, screen):
        g, a = screen.geometry().adjusted(0, 1, 0, 0), screen.availableGeometry()
        changed = self.geometry() != g
        if changed:
            self.setGeometry(g)
        ground = float(a.bottom() + 1 - g.top())
        if changed or abs(ground - self.ground) > 0.5 or not self.heights:
            self.ground = ground
            n = g.width() // self.COL + 2
            self.heights = [self.BASE_H * (0.72 + 0.18 * math.sin(i * 0.21) + 0.1 * math.sin(i * 0.63 + 1.3))
                            for i in range(n)]
            for b in self.balls:
                b.state = "fall" if b.state == "rest" else b.state
            self._wake()
        self.update()

    def surface(self, x):
        """y верха сугроба в точке x."""
        if not self.heights:
            return self.ground
        i = max(0, min(len(self.heights) - 1, int(x / self.COL)))
        return self.ground - self.heights[i]

    def drift_path(self):
        path = QPainterPath()
        w = self.width()
        path.moveTo(-2, self.ground + 3)
        prev = None
        for i, hgt in enumerate(self.heights):
            x = i * self.COL
            pt = QPointF(x, self.ground - hgt)
            if prev is None:
                path.lineTo(pt)
            else:
                path.quadTo(prev, QPointF((prev.x() + x) / 2, (prev.y() + pt.y()) / 2))
            prev = pt
            if x > w + self.COL:
                break
        path.lineTo(w + 2, self.ground + 3)
        path.closeSubpath()
        return path

    # ---------- мышь ----------
    def _ball_at(self, pos):
        for b in reversed(self.balls):
            if (b.x - pos.x()) ** 2 + (b.y - pos.y()) ** 2 <= (b.r + 4) ** 2 and b.state in ("rest", "fall"):
                return b
        return None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = e.position()
        b = self._ball_at(pos)
        if b is None:
            if pos.y() < self.surface(pos.x()) - 6 or pos.y() > self.ground + 4:
                return
            b = Ball(pos.x(), self.surface(pos.x()) - BALL_MIN, BALL_MIN)
            self.balls.append(b)
            self._trim()
        else:
            self._lift_from(b)
        b.state = "held"
        b.on = None
        self.held = b
        self.hist = [(time.time(), pos.x(), pos.y())]
        self._wake()

    def mouseMoveEvent(self, e):
        if self.held is None:
            return
        pos = e.position()
        self.hist.append((time.time(), pos.x(), pos.y()))
        self.hist = self.hist[-8:]

    def mouseReleaseEvent(self, e):
        b = self.held
        if b is None or e.button() != Qt.LeftButton:
            return
        self.held = None
        now = time.time()
        old = [h for h in self.hist if now - h[0] < 0.1] or self.hist[-2:]
        vx = vy = 0.0
        if len(old) >= 2 and old[-1][0] - old[0][0] > 0.004:
            dt = old[-1][0] - old[0][0]
            vx, vy = (old[-1][1] - old[0][1]) / dt, (old[-1][2] - old[0][2]) / dt
        speed = math.hypot(vx, vy)
        if speed > 950 and vy < -250:                 # подбросили — летит «в экран» и разобьётся о стекло
            b.state, b.vx, b.vy, b.t0 = "fly", vx * 0.6, vy * 0.6, now
        else:                                        # просто отпустили — мягко падает и ложится
            b.state, b.vx, b.vy = "fall", max(-260.0, min(260.0, vx * 0.25)), min(0.0, vy * 0.2)
        self._wake()

    # ---------- физика ----------
    def _trim(self):
        while len(self.balls) > MAX_BALLS:
            old = next((b for b in self.balls if b.state == "rest" and b is not self.held), None)
            if old is None:
                break
            self._lift_from(old)
            self.balls.remove(old)

    def _lift_from(self, b):
        """Берём снежок: всё, что лежало на нём, падает; снеговик разбирается."""
        self.snowmen.discard(b.id)
        for o in self.balls:
            if o.on == b.id:
                o.on = None
                o.state = "fall"
                self.snowmen.discard(o.id)
                self._lift_from(o)
        if b.on is not None:
            self.snowmen.discard(b.on)
            low = self._by_id(b.on)
            if low is not None and low.on is not None:
                self.snowmen.discard(low.on)

    def _by_id(self, i):
        return next((o for o in self.balls if o.id == i), None)

    def _support(self, b):
        """Куда ляжет снежок: (y центра, на ком лежит)."""
        best_y, best_on = self.surface(b.x) - b.r * 0.92, None
        for o in self.balls:
            if o is b or o.state != "rest" or o.y < b.y - 2:
                continue
            dx = abs(o.x - b.x)
            if dx < o.r * 0.7 and o.r >= b.r * 0.6:
                y = o.y - o.r * 0.86 - b.r * 0.86
                if y < best_y:
                    best_y, best_on = y, o.id
        return best_y, best_on

    def _wake(self):
        if not self.timer.isActive():
            self.last = time.time()
            self.timer.start(16)

    def _tick(self):
        now = time.time()
        dt = max(0.0, min(0.04, now - self.last))
        self.last = now
        moving = False
        w = self.width()
        cur = self.mapFromGlobal(QCursor.pos()) if self.held is not None else None
        for b in list(self.balls):
            if b.state == "held" and cur is not None:
                tx, ty = float(cur.x()), float(cur.y())
                on_drift = ty >= self.surface(tx) - b.r - 12
                if on_drift:                                     # катится по сугробу
                    ty = self.surface(tx) - b.r * 0.92
                k = min(1.0, dt / 0.06)                          # мягко догоняет курсор — «приятно в руке»
                nx, ny = b.x + (tx - b.x) * k, b.y + (ty - b.y) * k
                step = abs(nx - b.x)
                if on_drift and step > 0.2:
                    b.ang += (nx - b.x) / max(4.0, b.r)
                    if b.r < BALL_MAX:
                        b.r = min(BALL_MAX, b.r + step * 0.045 * (BALL_MAX / (b.r + 18)))
                        self._dig(nx, b.r, step)
                b.x, b.y = nx, ny
                moving = True
            elif b.state == "fly":
                b.vy += GRAVITY * 0.55 * dt
                b.x += b.vx * dt
                b.y += b.vy * dt
                b.z += dt * 2.6
                b.ang += b.vx * dt / max(4.0, b.r)
                moving = True
                if now - b.t0 > 0.36 or b.y < -b.r * 3:
                    g = self.mapToGlobal(QPointF(b.x, max(b.r * 2, b.y)).toPoint())
                    self.balls.remove(b)
                    if self.on_splat:
                        self.on_splat(g.x(), g.y(), b.r * (1 + b.z) * 1.35)
            elif b.state == "fall":
                b.vy += GRAVITY * dt
                b.x = max(b.r, min(w - b.r, b.x + b.vx * dt))
                b.vx *= max(0.0, 1 - dt * 2.5)
                b.y += b.vy * dt
                b.ang += b.vx * dt / max(4.0, b.r)
                sy, on = self._support(b)
                if b.y >= sy:                                    # лёг — без отскока
                    b.y, b.vx, b.vy, b.state, b.on = sy, 0.0, 0.0, "rest", on
                    self._check_snowman(b)
                else:
                    self._push_apart(b)
                moving = True
        self._regrow(dt)
        self.update()
        if not moving and self.held is None:
            self.timer.stop()

    def _dig(self, x, r, step):
        """Ком собирает снег — в сугробе остаётся колея."""
        i0, i1 = int((x - r * 0.7) / self.COL), int((x + r * 0.7) / self.COL)
        for i in range(max(0, i0), min(len(self.heights), i1 + 1)):
            self.heights[i] = max(3.0, self.heights[i] - step * 0.06)
        self._regrow_t = time.time()

    def _regrow(self, dt):
        """Колея понемногу заметается снегом."""
        if not self.heights:
            return
        for i, h in enumerate(self.heights):
            want = self.BASE_H * (0.72 + 0.18 * math.sin(i * 0.21) + 0.1 * math.sin(i * 0.63 + 1.3))
            if h < want:
                self.heights[i] = min(want, h + dt * 0.4)

    def _push_apart(self, b):
        for o in self.balls:
            if o is b or o.state != "rest":
                continue
            dx, dy = b.x - o.x, b.y - o.y
            d = math.hypot(dx, dy)
            need = (b.r + o.r) * 0.92
            if 0 < d < need and abs(dx) >= o.r * 0.7:
                push = (need - d) / d
                b.x += dx * push
                b.vx = (1 if dx > 0 else -1) * max(abs(b.vx), 40.0)

    def _check_snowman(self, top):
        """Три кома друг на друге, каждый меньше нижнего — снеговик."""
        mid = self._by_id(top.on) if top.on is not None else None
        low = self._by_id(mid.on) if mid is not None and mid.on is not None else None
        if low is None or low.on is not None or low.id in self.snowmen:
            return
        if not (top.r < mid.r * 0.98 and mid.r < low.r * 0.98):
            return
        self.snowmen.add(low.id)
        if self.on_snowman:
            g = self.mapToGlobal(QPointF(low.x, top.y - top.r).toPoint())
            self.on_snowman(g)

    def snowman_parts(self, low_id):
        low = self._by_id(low_id)
        mid = next((o for o in self.balls if o.on == low_id), None) if low else None
        top = next((o for o in self.balls if mid and o.on == mid.id), None)
        return (low, mid, top) if top else None

    # ---------- рисование ----------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.Antialiasing)
        if self.heights:
            path = self.drift_path()
            g = QLinearGradient(QPointF(0, self.ground - self.BASE_H - 4), QPointF(0, self.ground + 3))
            g.setColorAt(0, QColor(255, 255, 255))
            g.setColorAt(1, QColor(214, 228, 246))
            p.setPen(QPen(QColor(190, 210, 236, 200), 1.0))
            p.setBrush(QBrush(g))
            p.drawPath(path)
        for b in self.balls:
            self._paint_ball(p, b)
        for low_id in list(self.snowmen):
            parts = self.snowman_parts(low_id)
            if parts is None:
                self.snowmen.discard(low_id)
                continue
            self._paint_snowman(p, *parts)
        p.end()

    def _paint_ball(self, p, b):
        sc = 1.0 + b.z
        r = b.r * sc
        c = QPointF(b.x, b.y)
        if b.state in ("held", "fall"):                        # тень на сугробе
            sy = self.surface(b.x)
            d = max(0.0, sy - (b.y + b.r))
            a = max(0.0, 1 - d / 220)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(120, 150, 190, int(70 * a)))
            p.drawEllipse(QPointF(b.x, sy - 1), b.r * (0.9 + 0.2 * a), b.r * 0.22)
        g = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.4), r * 1.5)
        g.setColorAt(0, QColor(255, 255, 255))
        g.setColorAt(0.6, QColor(240, 246, 255))
        g.setColorAt(1, QColor(200, 216, 238))
        p.setPen(QPen(QColor(170, 192, 222, 220), 1.2))
        p.setBrush(QBrush(g))
        p.drawEllipse(c, r, r)
        p.save()                                              # фактура — поворачивается, когда ком катится
        p.translate(c)
        p.rotate(math.degrees(b.ang))
        p.setPen(QPen(QColor(205, 220, 240, 200), max(1.0, r * 0.07), Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        for ax, ay, l in ((-0.35, -0.2, 0.3), (0.25, 0.35, 0.25), (0.3, -0.35, 0.2)):
            p.drawArc(QRectF(r * ax - r * l, r * ay - r * l * 0.6, r * l * 2, r * l * 1.2), 200 * 16, 120 * 16)
        p.restore()

    def _paint_snowman(self, p, low, mid, top):
        r = top.r
        # угольки-глаза и морковка
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(34, 34, 40))
        for dx in (-0.32, 0.32):
            p.drawEllipse(QPointF(top.x + r * dx, top.y - r * 0.18), r * 0.11, r * 0.11)
        nose = QPainterPath(QPointF(top.x, top.y + r * 0.02))
        nose.lineTo(top.x + r * 0.95, top.y + r * 0.16)
        nose.lineTo(top.x, top.y + r * 0.26)
        nose.closeSubpath()
        p.setBrush(QColor(255, 138, 42))
        p.drawPath(nose)
        for i in range(5):                                     # улыбка угольками
            ang = math.radians(200 + i * 35)
            p.setBrush(QColor(34, 34, 40))
            p.drawEllipse(QPointF(top.x + math.cos(ang) * r * 0.5, top.y + r * 0.42 + math.sin(ang) * r * 0.12),
                          r * 0.06, r * 0.06)
        for k in (-0.25, 0.15):                                # пуговицы
            p.drawEllipse(QPointF(mid.x, mid.y + mid.r * k), mid.r * 0.09, mid.r * 0.09)
        # ведёрко
        bw, bh = r * 1.2, r * 0.75
        bucket = QPainterPath()
        bucket.moveTo(top.x - bw * 0.42, top.y - r * 0.78)
        bucket.lineTo(top.x + bw * 0.42, top.y - r * 0.78)
        bucket.lineTo(top.x + bw * 0.32, top.y - r * 0.78 - bh)
        bucket.lineTo(top.x - bw * 0.32, top.y - r * 0.78 - bh)
        bucket.closeSubpath()
        p.setPen(QPen(QColor(70, 80, 96), 1.4))
        p.setBrush(QColor(122, 135, 150))
        p.drawPath(bucket)
        # веточки-руки
        p.setPen(QPen(QColor(110, 70, 40), max(2.0, mid.r * 0.1), Qt.SolidLine, Qt.RoundCap))
        for s in (-1, 1):
            a = QPointF(mid.x + s * mid.r * 0.85, mid.y - mid.r * 0.1)
            b = QPointF(mid.x + s * mid.r * 1.75, mid.y - mid.r * 0.75)
            p.drawLine(a, b)
            p.drawLine(QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2),
                       QPointF((a.x() + b.x()) / 2 + s * mid.r * 0.25, (a.y() + b.y()) / 2 - mid.r * 0.35))


# ===================================================================
class Xmas:
    """Хозяйство новогоднего стиля: держит оба окна и включает/выключает их по настройкам Тимоши."""

    def __init__(self, cat):
        self.cat = cat
        self.fall = None
        self.drift = None

    def _ensure(self):
        if self.fall is None:
            self.fall = SnowFall()
        if self.drift is None:
            self.drift = SnowDrift(on_snowman=self._snowman, on_splat=self._splat)

    def _splat(self, gx, gy, size):
        if self.fall is not None:
            self.fall.splat(gx, gy, size)

    def _snowman(self, pt):
        try:
            self.cat.on_snowman()
        except Exception:
            pass

    def sync(self, active, snow, amount, balls, hidden):
        """active — выбран Новогодний стиль; hidden — Тимоша спрятан / игра на весь экран."""
        on = active and not hidden
        if not on and self.fall is None and self.drift is None:
            return
        self._ensure()
        scr = _screen_of(self.cat)
        if on:
            self.fall.place(scr)
            self.fall.set_falling(snow, amount)
        else:
            self.fall.set_falling(False)
            if hidden:
                self.fall.splats, self.fall.fw = [], []
                self.fall.fw_until = 0.0
                self.fall._wake()
        if on and balls:
            self.drift.place(scr)
            if not self.drift.isVisible():
                self.drift.show()
                try:
                    self.cat.raise_()              # Тимоша — поверх сугроба
                except Exception:
                    pass
        elif self.drift.isVisible():
            self.drift.held = None
            self.drift.hide()

    def fireworks(self, gx, gy):
        self._ensure()
        self.fall.place(_screen_of(self.cat))
        self.fall.fireworks(gx, gy)

    def close(self):
        for w in (self.fall, self.drift):
            if w is not None:
                w.timer.stop()
                w.hide()
