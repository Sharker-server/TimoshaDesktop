# -*- coding: utf-8 -*-
"""
Стили Тимоши (2.4): CHROME X, Лагуна, Аква — реквизит на столе и его поведение.

 • при смене стиля Тимоша убирает старые вещи под стол и достаёт новые снизу;
 • CHROME X — пульт и очки; музыка → хромовые наушники, пауза → наушники сползают на шею,
   смена трека → скретч;
 • Лагуна — лава-лампа и подсвеченная клавиатура; музыка → пушистые наушники, лампа светит
   в такт громкости;
 • Аква — прозрачные клавиатура и «шайба»; музыка → вместо них узкий аквариум и наушники-капельки;
   скучно → кормит рыбок;
 • через 1 / 5 / 10 минут после музыки всё возвращается в исходное положение.

Координаты — как у всего Тимоши: 440×440 (assets/*.png нарисованы в 2×).
"""
import json
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)

from i18n import _tr

STYLES = ("normal", "chrome", "lagoon", "aqua", "memory", "newyear", "maslenitsa")
TIMEOUTS = (60, 300, 600)
UNDER = 150.0            # насколько глубоко «под стол» уезжают вещи
LAMP_SPEEDS = (.23, .31, .17, .27)   # скорости пузырей в лава-лампе
SWAP = 2.6               # секунд на смену вещей
SHL, SHR = QPointF(112, 330), QPointF(328, 336)

# где лапы держат вещи: (x, y, вид, угол); вид 'top' — сверху, 'side' — держит сбоку
GRIP = {
    "desk": ((86, 391, "top", 0), (316, 382, "top", 0)),
    "deck": ((100, 394, "top", 0), (338, 404, "top", 0)),
    "imac": ((86, 396, "top", 0), (300, 384, "top", 0)),
    "tank": ((118, 352, "side", -90), (322, 352, "side", 90)),
    "lagoon": ((66, 392, "top", 0), (316, 382, "top", 0)),
    "mkb": ((86, 391, "top", 0), (316, 382, "top", 0)),
    "mtab": ((104, 404, "top", 0), (228, 364, "top", 0)),
}
GRIP["folkdesk"] = GRIP["desk"]
# 3.1 Масленица: балалайка лежит наискосок, (0, 0) — середина корпуса; картинка folkbalalaika нарисована стоя,
# её центр корпуса — точка (100, 322) в рамке 200×420
BAL = (180.0, 380.0, 52.0)


def bal_pt(lx, ly):
    a = math.radians(BAL[2])
    return (BAL[0] + 1.2 * (lx * math.cos(a) - ly * math.sin(a)), BAL[1] + 1.2 * (lx * math.sin(a) + ly * math.cos(a)))


_SP, _NP = bal_pt(-2, 6), bal_pt(0, -140)
GRIP["folkbalalaika"] = ((_SP[0] - 2, _SP[1] - 6, "folk", -40), (_NP[0] + 2, _NP[1] - 4, "folk", 168))   # 3.2: на грифе пальчики вверх
FOLK_HATS = ("ochelye", "venok", "kartuz")
REST = {"lagoon": ((140, 398, "top", 0), (316, 382, "top", 0))}

SETS = {"normal": ("desk",), "chrome": ("deck",), "lagoon": ("lava", "glasskb"), "aqua": ("imac",), "memory": ("mkb",),
        "newyear": ("desk",), "maslenitsa": ("folkdesk",)}
# 2.28: огоньки гирлянды на ёлочке (x, y, цвет) — в координатах 440, как картинка xmas_tree
TREE_LAMPS = ((34.0, 330.0, 0), (44.1, 333.4, 1), (54.4, 329.1, 2), (25.4, 352.1, 3), (38.2, 356.4, 0), (51.0, 355.5, 1),
              (62.0, 350.4, 2), (20.4, 370.8, 1), (32.2, 375.1, 2), (45.9, 375.9, 3), (59.5, 373.4, 0), (69.7, 367.4, 1))
LAMP_COLORS = ((255, 90, 90), (255, 211, 77), (90, 209, 255), (125, 255, 138))


def _smooth(pts, closed=False):
    """Catmull-Rom → кубические кривые (для рукавов Масленицы)."""
    n = len(pts)
    path = QPainterPath(QPointF(*pts[0]))
    for i in range(n if closed else n - 1):
        p0 = pts[(i - 1) % n] if (closed or i > 0) else pts[i]
        p1, p2 = pts[i], pts[(i + 1) % n]
        p3 = pts[(i + 2) % n] if (closed or i + 2 < n) else p2
        path.cubicTo(QPointF(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6),
                     QPointF(p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6), QPointF(*p2))
    if closed:
        path.closeSubpath()
    return path


def sm(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def grip_key(props):
    if "lava" in props:
        return "lagoon"
    return props[0] if props else "desk"


def mix(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, b[2] if k > .5 else a[2], a[3] + (b[3] - a[3]) * k)


class Y2K:
    """Состояние реквизита. update(now) — раз в кадр, draw_* — из paintEvent Тимоши."""

    def __init__(self, cat, asset):
        self.cat = cat
        self.px, self.rc = {}, {}
        try:
            with open(asset("y2k/rects.json"), encoding="utf-8") as f:
                rects = json.load(f)
            for name, r in rects.items():
                self.px[name] = QPixmap(asset(f"y2k/{name}.png"))
                self.rc[name] = QRectF(*r)
        except (OSError, ValueError):
            pass
        self.style = cat.eff_style() if hasattr(cat, "eff_style") else "normal"
        self.props = SETS[self.style]
        self.swap = None                       # (t0, from, to)
        self.shirt = 1.0
        self.clear = False                     # 2.17 «Обо мне»: всё убрано под стол, стол пустой
        self.visor = 1.0 if self.style == "memory" else 0.0     # 2.19 T-Memory: визор на лбу
        self.robot = 0.0                       # 2.19 T-Memory: робот рядом, пока играет музыка
        self.xhat = 1.0 if self.style == "newyear" else 0.0     # 2.28: новогодний наряд (колпак / рожки / шарф)
        self.xkind = self._outfit()
        self.mhat = 0.0                        # 3.1 Масленица: очелье / венок / картуз под музыку
        self.mkind = self._folk_hat()
        self.hp = self.neck = self.buds = 0.0
        self.glasses = 1.0 if self.style == "chrome" else 0.0
        self.last_music = 0.0
        self.playing = self.paused = False
        self.scratch_until = 0.0
        self.feed_t0 = None
        self.next_feed = time.time() + 45
        self.lamp = 0.55
        self.track = None
        self.t = time.time()

    # ---------- что сейчас должно быть ----------
    def music_active(self, now):
        return self.playing or now - self.last_music < self.cat.style_timeout

    def desired(self, now):
        if self.clear:
            return ()
        st = self.style
        if st == "aqua" and self.music_active(now):
            return ("tank",)
        if st == "memory" and self.music_active(now):
            return ("mtab",)                       # T-Memory: под музыку — планшет со слоником
        if st == "newyear" and self.music_active(now) and getattr(self.cat, "xmas_tree", True):
            return ("desk", "xtree")               # 2.28: под музыку — достаёт из-под стола ёлочку
        if st == "maslenitsa" and self.cat.maslenitsa_music and self.music_active(now):
            return ("folkbalalaika",)
        return SETS[st]

    def _outfit(self):
        k = getattr(self.cat, "xmas_outfit", "hat")
        return k if k in ("hat", "antlers", "scarf") else "hat"

    def _folk_hat(self):
        k = getattr(self.cat, "maslenitsa_hat", "ochelye")
        return k if k in FOLK_HATS else None

    def _folk_hat_want(self, now):
        """Убор надевает, когда убирает стол под балалайку; снимает, когда балалайку уносит."""
        if self.style != "maslenitsa" or self.clear or self._folk_hat() is None:
            return False
        if not getattr(self.cat, "maslenitsa_music", True):
            return self.music_active(now)
        bal = ("folkbalalaika",)
        if self.swap is not None:
            return self.swap[2] == bal
        return self.props == bal

    def folk_outfit(self):
        """Наряд: 'white' / 'red' или None — без наряда (и в других стилях)."""
        if self.style != "maslenitsa" or self.shirt <= 0.001:
            return None
        o = getattr(self.cat, "maslenitsa_outfit", "white")
        return o if o in ("white", "red") else None

    hp_style = "chrome"
    hp_rising = False
    lamp_ph = [0.0, 0.4, 0.7, 0.2]

    def set_style(self, st):
        if st not in STYLES or st == self.style:
            return
        self.style = st
        self.feed_t0 = None

    # ---------- каждый кадр ----------
    def update(self, now, playing, paused, track, level):
        dt = max(0.0, min(0.1, now - self.t))
        self.t = now
        if playing:
            self.last_music = now
        if track and self.track and track != self.track and playing and self.style == "chrome":
            self.scratch_until = now + 0.9
        self.track = track or self.track
        self.playing, self.paused = playing, paused
        want = self.desired(now)
        busy = self.swap is not None
        # очки: снимаем перед сменой, надеваем после
        g_want = 1.0 if (self.style == "chrome" and self.props == ("deck",) and not busy and not self.clear) else 0.0
        if self.glasses < g_want:
            self.glasses = min(g_want, self.glasses + dt / 1.1)
        elif self.glasses > g_want:
            self.glasses = max(g_want, self.glasses - dt / 0.35)
        style_props = self.props in (SETS["chrome"], SETS["lagoon"])
        active = self.music_active(now) and self.cat.style_hp and not self.clear
        hp_want = 1.0 if (active and style_props and not busy and
                          ((self.style == "chrome" and self.props == ("deck",)) or
                           (self.style == "lagoon" and self.props == SETS["lagoon"]))) else 0.0
        neck_want = 1.0 if (hp_want and self.style == "chrome" and not playing) else 0.0
        buds_want = 1.0 if (active and self.style == "aqua" and self.props == ("tank",) and not busy and playing) else 0.0
        if self.buds > 0.5 and not playing and active and self.props == ("tank",) and self.style == "aqua":
            buds_want = 1.0                     # пауза — капельки ещё в ушах, до таймаута
        if self.hp <= 0.001 and hp_want > 0:
            self.hp_style = self.style           # наушники «принадлежат» стилю, в котором их надели
        self.hp_rising = hp_want > self.hp
        self.hp += max(-dt / 0.7, min(dt / 0.8, hp_want - self.hp))
        # фазы пузырей в лава-лампе: копим, а не умножаем время на скорость — иначе при смене громкости
        # пузыри «прыгают»
        k = 1 + 0.6 * (self.lamp - 0.55)
        self.lamp_ph = [(ph + dt * sp * k) % 1.0 for ph, sp in zip(self.lamp_ph, LAMP_SPEEDS)]
        self.neck += max(-dt / 0.4, min(dt / 0.45, neck_want - self.neck))
        v_want = 1.0 if self.style == "memory" and not self.clear else 0.0
        self.visor += max(-dt / 0.45, min(dt / 0.6, v_want - self.visor))
        # 2.28: наряд — снимает, если сменили стиль или вид наряда, и надевает новый
        kind = self._outfit()
        x_want = 1.0 if (self.style == "newyear" and not self.clear and kind == self.xkind) else 0.0
        self.xhat += max(-dt / 0.35, min(dt / 0.7, x_want - self.xhat))
        if self.xhat <= 0.001 and kind != self.xkind:
            self.xkind = kind
        shirt_target = 0.0 if self.clear else 1.0
        self.shirt += max(-dt / 0.35, min(dt / 0.7, shirt_target - self.shirt))
        kind = self._folk_hat()
        m_want = 1.0 if (self._folk_hat_want(now) and kind == self.mkind) else 0.0
        self.mhat += max(-dt / 0.35, min(dt / 0.7, m_want - self.mhat))
        if self.mhat <= 0.001 and kind != self.mkind:
            self.mkind = kind
        r_want = 1.0 if (self.props == ("mtab",) and self.swap is None) else 0.0
        self.robot += max(-dt / 0.6, min(dt / 0.9, r_want - self.robot))
        self.buds += max(-dt / 0.4, min(dt / 0.5, buds_want - self.buds))
        # смена вещей — только когда сняли очки и наушники
        if self.swap is None and want != self.props and self.glasses <= 0.001 and self.hp <= 0.02 and self.buds <= 0.02:
            self.swap = (now, self.props, want)
            self.feed_t0 = None
        if self.swap and now - self.swap[0] >= SWAP:
            self.props = self.swap[2]
            self.swap = None
        # лампа дышит в такт громкости
        target = 0.55 + ((0.25 + 0.9 * (level or 0.0)) if playing else 0.0)
        self.lamp += (target - self.lamp) * (0.35 if target > self.lamp else 0.08)
        # кормление рыбок от скуки
        if (self.props == ("tank",) and self.swap is None and self.feed_t0 is None and not playing and
                now > self.next_feed and now - self.cat.last_activity > 30):
            self.feed_t0 = now
            self.next_feed = now + random.uniform(90, 150)
        if self.feed_t0 is not None and now - self.feed_t0 > 4.6:
            self.feed_t0 = None

    def head_motion(self, now):
        """(dy, наклон) головы: качает в такт, покачивается, ныряет под стол."""
        dy = tilt = 0.0
        if self.swap is not None:
            q = (now - self.swap[0]) / SWAP
            dy += 8 * math.sin(math.pi * min(1.0, q / 0.9))
        elif self.playing:
            if self.style == "chrome" and self.hp > .5 and self.neck < .5:
                dy -= 6 * abs(math.sin(math.pi * now / 0.5)) * self.hp
                tilt += 3 * math.sin(math.pi * now / 0.5) * self.hp
            elif self.style == "lagoon" and self.hp > .5:
                dy -= 1.5 * self.hp
                tilt += 4.5 * math.sin(now * 1.7) * self.hp
            elif self.style == "aqua" and self.buds > .5:
                dy -= 2 * self.buds
                tilt += 3.5 * math.sin(now * 2.4) * self.buds
        if self.props == ("folkbalalaika",) and self.swap is None and self.playing:
            beat = now * 2 * math.pi * 1.1                 # качает головой в такт перебору
            dy -= 2.2 * abs(math.sin(beat))
            tilt += 4.0 * math.sin(beat / 2)
        if self.props == ("mtab",) and self.swap is None:
            dy += 3                                     # смотрит на слоника
            tilt += 2.2 * math.sin(now * 2 * math.pi / 2.6)
        return dy, tilt

    def vibe_eyes(self):
        """Под музыку: в Лагуне жмурится от удовольствия, в Акве — улыбается глазами."""
        if not self.playing or self.swap is not None:
            return None
        if self.style == "lagoon" and self.hp > .6:
            return "closed"
        if self.style == "aqua" and self.buds > .6:
            return "happy"
        if self.props == ("mtab",):                     # гладит слоника — довольно жмурится
            return "happy"
        if self.props == ("folkbalalaika",):            # играет на балалайке — жмурится от удовольствия
            return "closed"
        return None

    def look_override(self, now):
        """Аква: смотрит на рыбок, когда кормит."""
        if self.feed_t0 is not None:
            return QPointF(0.4, 1.3)
        return None

    def handles_desk(self):
        return self.swap is not None or self.props != SETS["normal"] or self.style != "normal"

    # ---------- рисование ----------
    def _pix(self, p, name, dy=0.0, alpha=1.0):
        pm, r = self.px.get(name), self.rc.get(name)
        if pm is None or pm.isNull() or alpha <= 0.001:
            return
        p.save()
        p.setOpacity(p.opacity() * min(1.0, alpha))
        p.drawPixmap(r.translated(0, dy), pm, QRectF(pm.rect()))
        p.restore()

    def draw_back(self, p, now):
        shown = self.shown()
        if "lava" not in shown:
            return
        dy = shown["lava"]
        lv = self.lamp
        g = QRadialGradient(QPointF(44, 300 + dy), 1.0)
        g.setColorAt(0, QColor(255, 122, 176, 140))
        g.setColorAt(0.5, QColor(122, 92, 255, 46))
        g.setColorAt(1, QColor(122, 92, 255, 0))
        p.save()
        p.setOpacity(min(1.0, .35 + .55 * lv))
        p.translate(44, 300 + dy)
        p.scale(110 + 40 * lv, 150 + 50 * lv)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(0, 0), 1.0, 1.0)
        p.restore()

    def draw_neck_back(self, p):
        if self.neck > 0.01 and self.hp > 0.01:
            self._pix(p, "neck_chrome_back" if self.hp_style == "chrome" else "neck_pink_back", 0,
                      self.neck * min(1.0, self.hp * 1.5))

    def draw_head(self, p, now):
        """Внутри поворота головы: очки, наушники, капельки."""
        if self.glasses >= 0.999 or (self.glasses > 0 and self.style != "chrome"):
            self._pix(p, "shades", -30 * (1 - self.glasses) if self.glasses < 1 else 0, self.glasses)
        on = self.hp * (1 - self.neck)
        if on > 0.001:
            e = 1 - (1 - on) ** 3
            name = "hp_chrome" if self.hp_style == "chrome" else "hp_pink"
            if self.hp_rising:                   # надевает: опускаются сверху на голову
                self._pix(p, name, -70 * (1 - e), min(1.0, on * 2.5))
            else:                                # снимает: чуть приподнимает и плавно убирает
                self._pix(p, name, -28 * (1 - on), on ** 0.8)
        if self.visor > 0.001:
            self._visor(p, now)
        if self.xhat > 0.001 and self.xkind in ("hat", "antlers"):     # 2.28: колпак или рожки опускаются сверху
            e = 1 - (1 - self.xhat) ** 3
            name = "xmas_hat" if self.xkind == "hat" else "xmas_antlers"
            if self.xkind == "hat" and e >= 0.999:
                sway = 1.6 * math.sin(now * 1.3)            # кисточка чуть покачивается
                p.save()
                p.translate(222, 120)
                p.rotate(sway * 0.35)
                p.translate(-222, -120)
                self._pix(p, name)
                p.restore()
            else:
                self._pix(p, name, -60 * (1 - e), min(1.0, self.xhat * 2.2))
        if self.mhat > 0.001 and self.mkind:                 # 3.1: опускается сверху, как новогодний колпак
            e = 1 - (1 - self.mhat) ** 3
            self._pix(p, "folk_hat_" + self.mkind, -60 * (1 - e), min(1.0, self.mhat * 2.2))
        if self.buds > 0.001:
            e = 1 - (1 - self.buds) ** 3
            r = self.rc.get("buds")
            if r is not None:
                p.save()
                for cx in (112, 328):            # каждая капелька растёт из своей точки
                    p.save()
                    p.translate(cx, 208)
                    p.scale(0.4 + 0.6 * e, 0.4 + 0.6 * e)
                    p.translate(-cx, -208)
                    p.setClipRect(QRectF(cx - 40, 180, 80, 70))
                    self._pix(p, "buds", 0, min(1.0, self.buds * 2.5))
                    p.restore()
                p.restore()

    def draw_front(self, p):
        if self.xhat > 0.001 and self.xkind == "scarf":                # 2.28: шарф на шее
            self._pix(p, "xmas_scarf", 10 * (1 - self.xhat), min(1.0, self.xhat * 1.6))
        if self.buds > 0.01:
            self._pix(p, "wires", 0, min(1.0, self.buds * 2.5))
        if self.neck > 0.01 and self.hp > 0.01:
            self._pix(p, "neck_chrome_front" if self.hp_style == "chrome" else "neck_pink_front", 12 * (1 - self.neck),
                      self.neck * min(1.0, self.hp * 1.5))

    def shown(self):
        """{вещь: смещение вниз} — что сейчас видно на столе."""
        if self.swap is None:
            return {k: 0.0 for k in self.props}
        t0, a, b = self.swap
        q = (self.t - t0) / SWAP
        if q < 0.38:
            dy = UNDER * sm(q / 0.38) ** 1.4
            return {k: dy for k in a}
        if q < 0.5:
            return {}
        dy = UNDER * (1 - sm((q - 0.5) / 0.4))
        return {k: dy for k in b}

    def hands(self, now):
        """(левая, правая, наклон головы) — куда сейчас тянутся лапы."""
        if self.swap is not None:
            t0, a, b = self.swap
            q = (now - t0) / SWAP
            ga, gb = GRIP[grip_key(a)], GRIP[grip_key(b)]
            dip = 8 * math.sin(math.pi * min(1.0, q / 0.9))
            if q < 0.38:
                dy = UNDER * sm(q / 0.38) ** 1.4
                return self._dy(ga[0], dy), self._dy(ga[1], dy), dip
            if q < 0.5:
                return self._dy(ga[0], UNDER), self._dy(ga[1], UNDER), dip
            dy = UNDER * (1 - sm((q - 0.5) / 0.4))
            k = sm((q - 0.5) / 0.1)
            return (mix(self._dy(ga[0], UNDER), self._dy(gb[0], dy), k),
                    mix(self._dy(ga[1], UNDER), self._dy(gb[1], dy), k), dip)
        key = grip_key(self.props)
        hl, hr = REST.get(key, GRIP[key])
        if key == "deck":
            scr = (7 * math.sin(now * 7) if self.playing else 0) + (18 * math.sin(now * 30) if now < self.scratch_until else 0)
            beat = (now / 0.5) % 1.0
            press = 3 if (self.playing and beat < .2) or now < self.scratch_until or self.cat.typing_now(now) else 0
            hl = (hl[0] + scr, hl[1], hl[2], 0)
            hr = (hr[0], hr[1] + press, hr[2], 0)
        elif key in ("imac", "lagoon", "desk", "folkdesk"):
            if self.cat.typing_now(now):
                hr = (hr[0], hr[1] + 2.5, hr[2], 0)
        if key in ("imac", "mkb"):
            mouse = self._styled_mouse(key, now - self.cat.click_t < 0.12)
            hl = (mouse.x() + 2, mouse.y() - 12, "top", 0)
        if key == "folkbalalaika" and self.playing:
            u = math.sin(now * 2 * math.pi * 2.2)               # перебор: лапка ходит вдоль струн
            a = math.radians(BAL[2])
            hl = (hl[0] - 1.2 * math.sin(a) * 5 * u, hl[1] + 1.2 * math.cos(a) * 5 * u, hl[2], hl[3] - 6 * u)
            w = 0.5 + 0.5 * math.sin(now * 2 * math.pi * 0.55)  # левая лапа переставляет пальцы по грифу
            hr = (hr[0] + 3 * w, hr[1] - 2.4 * w, hr[2], hr[3])
        if key == "folkdesk":
            mouse = self._maslenitsa_mouse()
            hl = (mouse.x() + 2, mouse.y() - 12 + (2.5 if now - self.cat.click_t < 0.12 else 0), "top", 0)
        if key == "mtab":                       # правая лапа гладит слоника по спинке туда-обратно
            u = math.sin(now * 2 * math.pi / 1.8)
            hr = (hr[0] + 24 * u, hr[1] - 3 * abs(u), hr[2], 0)
        if key == "tank" and self.feed_t0 is not None:
            u = now - self.feed_t0
            up = sm(u / 0.6) * (1 - sm((u - 3.8) / 0.6))
            hr = mix(hr, (266, 290, "top", 0), up)
        if key == "deck" and 0 < self.glasses < 1 and self.style == "chrome":
            k = math.sin(math.pi * self.glasses)        # лапка подносит очки к лицу
            hl = mix(hl, (150, 205, "top", 0), sm(k * 1.4))
        return hl, hr, 0.0

    @staticmethod
    def _dy(h, dy):
        return (h[0], h[1] + dy, h[2], h[3])

    def draw_desk(self, p, now, typing, clicking, an, right_arm):
        """Рисует реквизит и лапы. right_arm(p) — обычная правая лапа (машет / шалит)."""
        cat = self.cat
        follow_mouse = self.style == "newyear" and self.swap is None and "desk" in self.props
        for name, dy in self.shown().items():
            if name == "desk":
                if follow_mouse:
                    cat._desk(p, typing)
                else:
                    self._desk_normal(p, dy, typing)
            elif name == "folkdesk":
                self._maslenitsa_desk(p, dy, typing, clicking)
            elif name == "folkbalalaika":
                self._balalaika(p, dy)
            elif name == "deck":
                self._deck(p, now, dy)
            elif name == "imac":
                self._aqua_desk(p, dy, clicking)
                self._lit_keys(p, dy, 178, 381, 24.5, 12.5, 2.5, 20, 9.5, QColor(255, 255, 255, 235), typing)
            elif name == "glasskb":
                self._pix(p, "glasskb", dy)
                self._lit_keys(p, dy, 142, 379, 25.5, 13.5, 2, 21, 10.5, QColor(95, 243, 230, 220), typing, cols=11)
            elif name == "tank":
                self._tank(p, now, dy)
            elif name == "lava":
                if dy < 60:
                    p.fillRect(QRectF(0, 414, 440, 26), QColor(14, 26, 34, 230))
                self._lamp(p, now, dy)
            elif name == "mkb":
                self._mkb(p, dy, typing, clicking)
            elif name == "mtab":
                self._mtab(p, now, dy)
            elif name == "xtree":
                self._xtree(p, now, dy)
        outfit = self.folk_outfit()
        if outfit and "folkbalalaika" not in self.shown():
            self._pix(p, "folk_tassels_" + outfit, alpha=sm(self.shirt))        # кисти кушака висят перед столом
        hl, hr, _ = self.hands(now)
        if follow_mouse:
            cat._left_arm(p, clicking)
        else:
            self._hand(p, SHL, hl, 40)
        delegate = now < cat.wave_until or (an and cat._antic_paw(now, *an) is not None)
        if delegate and self.swap is None and self.props != ("folkbalalaika",):
            right_arm(p)
        else:
            self._hand(p, SHR, hr, 38)
        if 0 < self.glasses < 1 and self.style == "chrome" and self.swap is None:
            e = sm(self.glasses)
            r = self.rc.get("shades")
            if r is not None:
                hx, hy = hl[0], hl[1] - 30
                sc = 0.62 + 0.38 * e
                p.save()
                p.translate((hx - 220 * sc) * (1 - e), (hy - 180 * sc) * (1 - e) + (cat.head_dy + 4) * e)
                p.scale(sc, sc)
                self._pix(p, "shades")
                p.restore()

    def _hand(self, p, sh, h, w):
        x, y, kind, ang = h
        end = QPointF(x, y - 6)
        self.cat._arm(p, sh, end, w)                  # в Масленицу cat._arm рисует рукав (draw_sleeve)
        if kind == "side":
            p.save()
            p.translate(x, y)
            p.rotate(ang)
            p.scale(0.9, 0.9)
            self.cat._paw(p, QPointF(0, 0))
            p.restore()
        elif kind == "folk":                          # лапа на балалайке: наклонена вдоль струн / грифа
            p.save()
            p.translate(x, y)
            p.rotate(ang)
            self.cat._paw(p, QPointF(0, 0))
            p.restore()
        else:
            self.cat._paw(p, QPointF(x, y))

    # ---------- Масленица (3.1): рукава ----------
    def sleeves(self):
        return self.folk_outfit() is not None

    def draw_sleeve(self, p, a, b, width):
        """Рукав косоворотки по оси плечо→запястье: ширина как у лапы, плечо без обводки (сливается с рубахой),
        мягкая тень снизу, одна складка и узкая манжета у самой лапки."""
        red = self.folk_outfit() == "red"
        base = QColor("#a91d2c" if red else "#f6eddc")
        shade = QColor("#86121f" if red else "#e2d3b8")
        trim = QColor("#f3e3c3" if red else "#b0182c")
        trim_d = QColor("#a8691c" if red else "#7e1020")
        emb = QColor("#7e1020" if red else "#d89a2b")
        w = width / 2 + 2.0
        ax, ay, bx, by = a.x(), a.y(), b.x(), b.y()
        L = math.hypot(bx - ax, by - ay) or 1.0
        ux, uy = (bx - ax) / L, (by - ay) / L
        nx, ny = -uy, ux
        prof = ((0.0, w + 1.0), (0.5, w + 2.4), (0.86, w + 1.2), (1.0, w - 0.4))

        def wid(t):
            for (t0, a0), (t1, a1) in zip(prof, prof[1:]):
                if t0 <= t <= t1:
                    return a0 + (a1 - a0) * (t - t0) / (t1 - t0)
            return prof[-1][1]

        def pt(t, k):
            ww = wid(t) * k
            return (ax + ux * L * t + nx * ww, ay + uy * L * t + ny * ww)

        ts = [i / 10 for i in range(11)]
        top = [pt(t, 1) for t in ts]
        bot = [pt(t, -1) for t in ts]
        cap = [(ax - ux * w * 0.6 * math.sin(k * math.pi / 8) + nx * w * math.cos(k * math.pi / 8),
                ay - uy * w * 0.6 * math.sin(k * math.pi / 8) + ny * w * math.cos(k * math.pi / 8)) for k in range(1, 8)]
        end = (ax + ux * (L + w * 0.35), ay + uy * (L + w * 0.35))
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(base)
        p.drawPath(_smooth(top + [end] + bot[::-1] + cap[::-1], closed=True))
        p.setBrush(Qt.NoBrush)
        sh = QColor(shade)
        sh.setAlphaF(0.55)
        p.setPen(QPen(sh, 7, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(_smooth([(x + nx * 3.5, y + ny * 3.5) for x, y in bot[1:]]))
        p1, p2 = pt(0.5, -0.2), pt(0.66, 0.35)
        fold = QPainterPath(QPointF(*p1))
        fold.quadTo(QPointF((p1[0] + p2[0]) / 2 + ux * 4, (p1[1] + p2[1]) / 2 + uy * 4), QPointF(*p2))
        p.setPen(QPen(shade, 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(fold)
        p.setPen(QPen(QColor("#3f3a39"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(_smooth(top[1:] + [end] + bot[::-1][:-1]))
        t0, t1 = 1 - 10 / L, 1 - 2.5 / L
        if t0 > 0.3:
            cuff = QPainterPath(QPointF(*pt(t0, 1.02)))
            for q in (pt(t1, 1.02), pt(t1, -1.02), pt(t0, -1.02)):
                cuff.lineTo(QPointF(*q))
            cuff.closeSubpath()
            p.setPen(QPen(trim_d, 1.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(trim)
            p.drawPath(cuff)
            p.setPen(QPen(emb, 1.0, Qt.SolidLine, Qt.RoundCap))
            tm = (t0 + t1) / 2
            for k in (-0.55, 0.0, 0.55):
                cx, cy = pt(tm, k)
                p.drawLine(QPointF(cx - 1.5, cy - 1.5), QPointF(cx + 1.5, cy + 1.5))
                p.drawLine(QPointF(cx + 1.5, cy - 1.5), QPointF(cx - 1.5, cy + 1.5))
        p.restore()

    # ---------- Новогодний (2.28) ----------
    def _xtree(self, p, now, dy):
        """Настольная ёлочка: картинка + огоньки гирлянды мигают по очереди, мягко светятся."""
        if dy > UNDER - 2:
            return
        p.save()
        p.setClipRect(QRectF(-20, -400, 520, 400 + 404))    # ниже края стола ёлочки не видно — она «под столом»
        self._pix(p, "xmas_tree", dy)
        p.setPen(Qt.NoPen)
        for i, (x, y, c) in enumerate(TREE_LAMPS):
            on = 0.55 + 0.45 * math.sin(now * 2.6 + i * 1.7)
            r, g, b = LAMP_COLORS[c]
            gl = QRadialGradient(QPointF(x, y + dy), 7.0)
            gl.setColorAt(0, QColor(r, g, b, int(120 * on)))
            gl.setColorAt(1, QColor(r, g, b, 0))
            p.setBrush(gl)
            p.drawEllipse(QPointF(x, y + dy), 7.0, 7.0)
            p.setBrush(QColor(r, g, b, int(150 + 105 * on)))
            p.drawEllipse(QPointF(x, y + dy), 2.3, 2.3)
        p.restore()

    # ---------- T-Memory (2.19) ----------
    CL = QColor("#8fe9ff")

    def _neon(self, p, path, w=2.0, k=1.0):
        p.setBrush(Qt.NoBrush)
        for ww, a in ((w + 7, 26), (w + 3, 60)):
            p.setPen(QPen(QColor(80, 210, 255, int(a * k)), ww))
            p.drawPath(path)
        c = QColor(self.CL)
        c.setAlphaF(min(1.0, k))
        p.setPen(QPen(c, w))
        p.drawPath(path)

    def _styled_mouse(self, key, clicking):
        if self.swap is not None:
            return QPointF(84, 403)
        m = self.cat._mouse_pos()
        if key == "imac":
            # Шайба шире обычной мышки, поэтому держим её внутри стеклянного коврика.
            m = QPointF(42 + (m.x() - 38) * 84 / 92, 394 + (m.y() - 388) * 10 / 30)
        return m + QPointF(0, 2.5 if clicking else 0)

    def _aqua_desk(self, p, dy, clicking):
        pm = self.px.get("imac")
        if pm is None or pm.isNull():
            return
        p.save()
        p.translate(0, dy)
        mat = QRectF(8, 366, 151, 72)
        glass = QLinearGradient(mat.topLeft(), mat.bottomLeft())
        glass.setColorAt(0, QColor(151, 238, 255, 170))
        glass.setColorAt(1, QColor(12, 118, 150, 195))
        p.setPen(QPen(QColor(160, 243, 255, 205), 1.8))
        p.setBrush(glass)
        p.drawRoundedRect(mat, 14, 14)
        p.setPen(QPen(QColor(230, 255, 255, 105), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(mat.adjusted(4, 4, -4, -4), 11, 11)

        mouse = self._styled_mouse("imac", clicking)
        socket = QPointF(170, 364)
        cable = QPainterPath(QPointF(mouse.x(), mouse.y() - 25))
        cable.cubicTo(QPointF(mouse.x() + 12, 332), QPointF(139, 334), socket)
        p.setPen(QPen(QColor(128, 232, 247), 2.3))
        p.drawPath(cable)
        # В исходном спрайте клавиатура и шайба уже имеют оформление Аквы.
        keyboard_src = QRectF(215, 52, pm.width() - 215, pm.height() - 52)
        keyboard = QRectF(56 + 215 / 2, 338 + 52 / 2, keyboard_src.width() / 2, keyboard_src.height() / 2)
        p.drawPixmap(keyboard, pm, keyboard_src)
        mouse_src = QRectF(0, 74, 112, 110)
        p.drawPixmap(QRectF(mouse.x() - 28, mouse.y() - 27.5, 56, 55), pm, mouse_src)
        p.restore()

    def _mkb(self, p, dy, typing, clicking):
        """Неоновые клавиатура и коврик с мышкой."""
        p.save()
        p.translate(0, dy)
        for r, rad in ((QRectF(8, 370, 152, 64), 10), (QRectF(172, 372, 262, 62), 10)):
            path = QPainterPath()
            path.addRoundedRect(r, rad, rad)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(7, 19, 22, 240))
            p.drawPath(path)
            self._neon(p, path, 2.0, 0.9)
        p.setPen(QPen(QColor(143, 233, 255, 110), 1.2))
        for row in range(4):
            for col in range(10):
                lit = (row * 10 + col) % 7 == 3
                p.setBrush(QColor(18, 52, 61) if lit else QColor(15, 42, 49))
                if lit:
                    p.setPen(QPen(QColor(143, 233, 255, 230), 1.2))
                else:
                    p.setPen(QPen(QColor(143, 233, 255, 100), 1.0))
                p.drawRoundedRect(QRectF(182 + col * 24.5 + row * 3, 379 + row * 13.5, 20, 10.5), 2.5, 2.5)
        mouse = QPainterPath()
        m = self._styled_mouse("mkb", clicking)
        mouse.addRoundedRect(QRectF(m.x() - 18, m.y() - 23, 36, 46), 17, 20)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(12, 34, 40))
        p.drawPath(mouse)
        self._neon(p, mouse, 1.8)
        p.setPen(QPen(self.CL, 2))
        p.drawLine(m - QPointF(0, 17), m - QPointF(0, 5))
        p.restore()
        self._lit_keys(p, dy, 182, 379, 24.5, 13.5, 3, 20, 10.5, QColor(143, 233, 255, 235), typing)

    _ELEPH = None

    @classmethod
    def _elephant(cls):
        if cls._ELEPH is None:
            e = QPainterPath()
            e.moveTo(36, 74); e.cubicTo(24, 72, 16, 60, 18, 48); e.cubicTo(20, 30, 38, 18, 62, 18)
            e.cubicTo(86, 18, 104, 28, 112, 46); e.cubicTo(116, 58, 114, 70, 106, 76)
            for x0, y0, y1 in ((38, 74, 92), (56, 78, 94), (86, 78, 94), (104, 74, 92)):
                e.moveTo(x0, y0); e.lineTo(x0, y1); e.lineTo(x0 + 9, y1)
            e.moveTo(112, 46); e.cubicTo(126, 48, 134, 58, 134, 70); e.cubicTo(134, 80, 128, 88, 120, 88)
            e.cubicTo(114, 88, 112, 82, 116, 78)
            e.moveTo(82, 28); e.cubicTo(72, 30, 68, 46, 78, 54); e.cubicTo(86, 60, 98, 54, 98, 44)
            e.moveTo(104, 46); e.quadTo(108, 49, 112, 46)
            e.moveTo(18, 50); e.cubicTo(10, 52, 8, 60, 11, 66)
            cls._ELEPH = e
        return cls._ELEPH

    def _mtab(self, p, now, dy):
        """Планшет на столе: экран как в «Обо мне», нарисованный слоник, полоса трека."""
        p.save()
        p.translate(220, 436 + dy)
        p.scale(1.0, 0.64)                       # лежит с наклоном к Тимоше
        tab = QRectF(-128, -170, 256, 170)
        body = QPainterPath()
        body.addRoundedRect(tab, 16, 16)
        p.setPen(Qt.NoPen)
        g = QLinearGradient(tab.topLeft(), tab.bottomLeft())
        g.setColorAt(0, QColor("#1d3439")); g.setColorAt(1, QColor("#0b1619"))
        p.setBrush(g)
        p.drawPath(body)
        self._neon(p, body, 2.2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(6, 18, 21))
        p.drawEllipse(QPointF(0, -162), 3, 3)
        scr = tab.adjusted(12, 16, -12, -12)
        sp = QPainterPath()
        sp.addRoundedRect(scr, 8, 8)
        rg = QRadialGradient(scr.center(), scr.width() * 0.7)
        rg.setColorAt(0, QColor("#13262b")); rg.setColorAt(1, QColor("#071114"))
        p.setBrush(rg)
        p.setPen(QPen(QColor(143, 233, 255, 110), 1))
        p.drawPath(sp)
        p.save()
        p.setClipPath(sp)
        tr = self._track_now(now)
        glow = QColor(80, 210, 255, 150)

        def txt(rect, flags, text, size, spacing=0.8):
            f = QFont("Tektur")
            f.setPixelSize(size)
            f.setWeight(QFont.DemiBold)
            f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
            p.setFont(f)
            text = QFontMetrics(f).elidedText(text, Qt.ElideRight, int(rect.width()))
            p.setPen(glow)
            p.drawText(rect.translated(0, 0.6), flags, text)       # мягкое свечение
            p.setPen(self.CL)
            p.drawText(rect, flags, text)

        # верхняя строка: «♪ ТИМОША СЛУШАЕТ», часы и батарея — как в концепте
        p.setPen(QPen(QColor(143, 233, 255, 115), 1))
        p.drawLine(QPointF(scr.x(), scr.y() + 20), QPointF(scr.right(), scr.y() + 20))
        hdr = QRectF(scr.x() + 30, scr.y() + 1, scr.width() - 38, 19)     # слева лапка держит планшет
        txt(hdr, Qt.AlignLeft | Qt.AlignVCenter, "♪ " + _tr("ТИМОША СЛУШАЕТ"), 9, 1.0)
        txt(hdr.adjusted(0, 0, -30, 0), Qt.AlignRight | Qt.AlignVCenter, time.strftime("%H:%M"), 9, 0.6)
        p.setPen(Qt.NoPen)
        for i in range(4):                               # батарея ▮▮▮▯
            c = QColor(self.CL)
            c.setAlphaF(1.0 if i < 3 else 0.25)
            p.setBrush(c)
            p.drawRect(QRectF(hdr.right() - 25 + i * 6.5, hdr.center().y() - 3.5, 4.5, 7))
        # слоник «дышит»
        br = 1 + 0.02 * math.sin(now * 2 * math.pi / 2.6)
        p.save()
        p.translate(scr.center().x() - 57 * br, scr.y() + 22)
        p.scale(0.85 * br, 0.85 * (2 - br))
        self._neon(p, self._elephant(), 2.4)
        p.setPen(Qt.NoPen)
        p.setBrush(self.CL)
        p.drawEllipse(QPointF(104, 38), 2.6, 2.6)
        p.restore()
        # трек «название — исполнитель», кнопки и полоса из сегментов — настоящие данные плеера
        row = QRectF(scr.x() + 30, scr.bottom() - 30, scr.width() - 40, 13)
        name = tr["title"] + (" — " + tr["artist"] if tr["artist"] else "")
        txt(row.adjusted(0, 0, -72, 0), Qt.AlignLeft | Qt.AlignVCenter, name.upper(), 8, 0.7)
        txt(row, Qt.AlignRight | Qt.AlignVCenter, "◀◀  " + ("❚❚" if tr["playing"] else "▶") + "  ▶▶", 9, 0.0)
        n, gap = 30, 2.0
        w = (scr.width() - 20 - gap * (n - 1)) / n
        frac = tr["frac"]
        p.setPen(Qt.NoPen)
        for i in range(n):
            c = QColor(self.CL)
            c.setAlphaF(1.0 if (i + .5) / n <= frac else 0.18)
            p.setBrush(c)
            p.drawRect(QRectF(scr.x() + 10 + i * (w + gap), scr.bottom() - 14, w, 6))
        p.restore()
        # развёртка поверх экрана
        p.save()
        p.setClipPath(sp)
        p.setPen(QPen(QColor(0, 0, 0, 50), 1))
        y = scr.y() + 1.5
        while y < scr.bottom():
            p.drawLine(QPointF(scr.x(), y), QPointF(scr.right(), y))
            y += 3
        p.restore()
        p.restore()

    def _track_now(self, now):
        """Что показать на планшете: трек из плеера Тимоши (или из Windows). Без данных — «под музыку»."""
        try:
            d = self.cat.music.now_track()
        except Exception:
            d = None
        if not d or not d.get("title"):
            d = {"title": _tr("Под музыку"), "artist": "", "frac": None, "playing": self.playing}
        if d.get("frac") is None:
            d["frac"] = (now / 30.0) % 1.0 if d["playing"] else 0.0
        d["frac"] = max(0.0, min(1.0, d["frac"]))
        return d

    def _visor(self, p, now):
        """Визор на лбу (координаты макета 360 → холст 440)."""
        a = self.visor
        p.save()
        p.setOpacity(p.opacity() * a)
        p.translate(0, -12 - 24 * (1 - a) ** 2)
        p.scale(440 / 360, 440 / 360)
        v = QPainterPath()
        v.moveTo(84, 120); v.cubicTo(120, 92, 240, 92, 276, 120); v.lineTo(270, 140)
        v.cubicTo(236, 118, 124, 118, 90, 140); v.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(95, 210, 240, 72))
        p.drawPath(v)
        self._neon(p, v, 2.2)
        hl = QPainterPath()
        hl.moveTo(100, 122); hl.cubicTo(140, 104, 220, 104, 260, 122)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 140), 2))
        p.drawPath(hl)
        k = 0.5 + 0.5 * math.sin(now * 3) if self.playing else 0.5     # под музыку развёртка мерцает
        p.setPen(QPen(QColor(143, 233, 255, int(70 + 70 * k)), 1))
        p.drawLine(QPointF(110, 128), QPointF(250, 128))
        p.drawLine(QPointF(104, 133), QPointF(256, 133))
        f = QFont("Tektur")
        f.setPixelSize(9)
        f.setWeight(QFont.DemiBold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 2.0)
        p.setFont(f)
        tr = QRectF(120, 121, 120, 14)
        p.setPen(QColor(80, 210, 255, 110))
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            p.drawText(tr.translated(dx, dy), Qt.AlignCenter, "T-MEMORY")
        p.setPen(QColor("#c8f5ff"))
        p.drawText(tr, Qt.AlignCenter, "T-MEMORY")
        for cx in (84, 276):
            p.setBrush(QColor(20, 38, 44))
            p.setPen(QPen(self.CL, 2.2))
            p.drawEllipse(QPointF(cx, 128), 8, 8)
        p.restore()

    def draw_robot(self, p, now):
        """Маленький робот парит рядом с Тимошей, пока играет музыка (свой дизайн, капсула с визором)."""
        a = self.robot
        if a <= 0.01:
            return
        e = 1 - (1 - a) ** 3
        p.save()
        p.setOpacity(p.opacity() * a)
        bob = 7 * math.sin(now * 2 * math.pi / 3.4)
        sway = 1.2 * math.sin(now * 2 * math.pi / 5.1)     # 2.24: без «вздрагиваний» (дёргалось на 30 к/с) — мягко покачивается
        p.translate(342, 98 + bob + 30 * (1 - e))
        p.rotate(sway)
        p.scale(0.72, 0.72)
        fl = 1.0 + 0.07 * math.sin(now * 55) + 0.04 * math.sin(now * 37)
        for cx in (47, 73):                                # короткое пламя прямо под соплами
            g = QLinearGradient(QPointF(0, 92), QPointF(0, 92 + 26 * fl))
            g.setColorAt(0, QColor(191, 246, 255, 240)); g.setColorAt(0.4, QColor(95, 210, 240, 200))
            g.setColorAt(1, QColor(95, 210, 240, 0))
            f = QPainterPath()
            f.moveTo(cx - 6, 92); f.quadTo(cx, 92 + 28 * fl, cx + 6, 92); f.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawPath(f)
            f2 = QPainterPath()
            f2.moveTo(cx - 3, 92); f2.quadTo(cx, 92 + 15 * fl, cx + 3, 92); f2.closeSubpath()
            p.setBrush(QColor(255, 255, 255, 220))
            p.drawPath(f2)
        hg = QRadialGradient(QPointF(60, 112), 34)
        hg.setColorAt(0, QColor(95, 210, 240, int(90 * fl))); hg.setColorAt(1, QColor(95, 210, 240, 0))
        p.setBrush(hg)
        p.drawEllipse(QPointF(60, 112), 34, 14)
        p.setPen(QPen(self.CL, 2.4))
        p.drawLine(QPointF(60, 22), QPointF(60, 8))
        led = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(now * 3.9))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 210, 154, int(255 * led)))
        p.drawEllipse(QPointF(60, 7), 4, 4)
        body = QPainterPath()
        body.addRoundedRect(QRectF(22, 22, 76, 62), 28, 28)
        bg = QLinearGradient(QPointF(0, 22), QPointF(0, 84))
        bg.setColorAt(0, QColor("#2a4952")); bg.setColorAt(.55, QColor("#14262c")); bg.setColorAt(1, QColor("#0b1619"))
        p.setBrush(bg)
        p.setPen(QPen(self.CL, 2.2))
        p.drawPath(body)
        for x in (12, 96):
            p.setBrush(QColor("#14262c"))
            p.drawRoundedRect(QRectF(x, 44, 12, 20), 6, 6)
        p.setBrush(QColor("#14262c"))
        p.setPen(QPen(self.CL, 1.6))
        for x in (40, 66):
            n = QPainterPath()
            n.moveTo(x, 84); n.lineTo(x + 14, 84); n.lineTo(x + 12, 92); n.lineTo(x + 2, 92); n.closeSubpath()
            p.drawPath(n)
        p.setBrush(QColor("#061215"))
        p.setPen(QPen(QColor("#5fd2f0"), 1.6))
        p.drawRoundedRect(QRectF(32, 42, 56, 22), 11, 11)
        blink = (now % 4.0) > 3.85
        if not blink:
            p.setPen(Qt.NoPen)
            p.setBrush(self.CL)
            p.drawRoundedRect(QRectF(40, 48, 14, 10), 5, 5)
            p.drawRoundedRect(QRectF(66, 48, 14, 10), 5, 5)
        p.setPen(QPen(QColor(255, 255, 255, 64), 3))
        arc = QPainterPath()
        arc.moveTo(30, 34); arc.quadTo(60, 24, 90, 34)
        p.setBrush(Qt.NoBrush)
        p.drawPath(arc)
        p.restore()

    # ---------- реквизит ----------
    def draw_maslenitsa_outfit(self, p, dy=0.0):
        """Косоворотка поверх тела: двигается вместе с ним (дыхание, смех)."""
        o = self.folk_outfit()
        if o:
            self._pix(p, "folk_shirt_" + o, dy, sm(self.shirt))

    def _maslenitsa_mouse(self):
        """Мышь ходит только по левой части коврика — справа на нём стоят блины."""
        mouse = self.cat._mouse_pos()
        return QPointF(max(38, min(88, mouse.x())), max(392, min(414, mouse.y())))

    def _maslenitsa_desk(self, p, dy, typing, clicking):
        cat = self.cat
        treats = getattr(cat, "maslenitsa_treats", True)
        if treats:
            self._pix(p, "folksamovar", dy)
        self._pix(p, "folkpad", dy)
        if treats:
            self._pix(p, "folkblini", dy)
        p.save()
        p.translate(0, dy)
        # клавиатура: брусничный корпус, золотой кант, кремовые клавиши, золотой пробел
        frame = QRectF(172, 372, 262, 62)
        g = QLinearGradient(frame.topLeft(), frame.bottomLeft())
        g.setColorAt(0, QColor("#a51c30"))
        g.setColorAt(1, QColor("#7a1122"))
        p.setPen(QPen(QColor("#7e1020"), 2))
        p.setBrush(g)
        p.drawRoundedRect(frame, 10, 10)
        p.setPen(QPen(QColor("#d89a2b"), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(176.5, 376.5, 253, 53), 7, 7)
        lit = {v[0] for v in list(cat.held.values())}
        if typing:
            lit.add(cat.key_idx)
        lit = {i % 40 for i in lit}
        p.setPen(Qt.NoPen)
        for row in range(4):
            for col in range(10):
                if row == 3 and 3 <= col <= 6:
                    continue
                x, y = 182 + col * 24.5 + row * 3, 379 + row * 13.5
                p.setBrush(QColor("#d9b88a"))
                p.drawRoundedRect(QRectF(x, y + 1.6, 20, 10.5), 2.5, 2.5)
                p.setBrush(QColor("#ffd877" if row * 10 + col in lit else "#fff4dd"))
                p.drawRoundedRect(QRectF(x, y, 20, 10), 2.5, 2.5)
        sx, sy = 182 + 3 * 24.5 + 9, 379 + 3 * 13.5
        space_lit = any(i in lit for i in (33, 34, 35, 36))
        p.setBrush(QColor("#a8691c"))
        p.drawRoundedRect(QRectF(sx, sy + 1.6, 93, 10.5), 3, 3)
        p.setBrush(QColor("#ffe08f" if space_lit else "#f4c95d"))
        p.drawRoundedRect(QRectF(sx, sy, 93, 10), 3, 3)
        p.setBrush(QColor("#b0182c"))
        p.drawEllipse(QPointF(sx + 46.5, sy + 5), 2.6, 2.6)
        # мышка: красная, с золотым завитком
        m = self._maslenitsa_mouse() + QPointF(0, 2.5 if clicking else 0)
        mr = QRectF(m.x() - 18, m.y() - 23, 36, 46)
        p.setPen(QPen(QColor("#7e1020"), 1.8))
        p.setBrush(QColor("#b0182c"))
        p.drawRoundedRect(mr, 17, 20)
        p.setPen(QPen(QColor("#7e1020"), 1.4))
        p.drawLine(QPointF(m.x(), m.y() - 22), QPointF(m.x(), m.y() - 6))
        curl = QPainterPath(QPointF(m.x() - 8, m.y() + 4))
        curl.quadTo(QPointF(m.x(), m.y() - 4), QPointF(m.x() + 8, m.y() + 4))
        curl.quadTo(QPointF(m.x(), m.y() + 12), QPointF(m.x() - 8, m.y() + 4))
        p.setPen(QPen(QColor("#f4c95d"), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(curl)
        p.restore()

    def _balalaika(self, p, dy):
        pm = self.px.get("folkbalalaika")
        if pm is None or pm.isNull() or dy > UNDER - 2:
            return
        p.save()
        p.translate(BAL[0], BAL[1] + dy)
        p.rotate(BAL[2] - 14 * (dy / UNDER))          # поднимается из-под стола и ложится наискосок
        p.drawPixmap(QRectF(-100, -322, 200, 420), pm, QRectF(pm.rect()))
        p.restore()

    def _desk_normal(self, p, dy, typing):
        p.save()
        p.translate(0, dy)
        px = self.cat.desk_base()                       # 2.25: коврик и клавиатура — готовой картинкой
        p.drawPixmap(self.cat.DESK_R, px, QRectF(px.rect()))
        mr = QRectF(66, 380, 36, 46)
        p.setPen(QPen(QColor(12, 12, 16), 1.5))
        p.setBrush(QColor(50, 50, 60))
        p.drawRoundedRect(mr, 17, 20)
        p.restore()

    def _lit_keys(self, p, dy, x0, y0, sx, sy, shift, w, h, col, typing, cols=10):
        lit = {v[0] for v in list(self.cat.held.values())}
        if typing:
            lit.add(self.cat.key_idx)
        if not lit:
            return
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        for idx in lit:
            r, c = divmod(idx % (cols * 4), cols)
            p.drawRoundedRect(QRectF(x0 + c * sx + r * shift, y0 + r * sy + dy, w, h), 3, 3)
        p.restore()

    def _deck(self, p, now, dy):
        self._pix(p, "deck", dy)
        p.save()
        p.translate(0, dy)
        speed = 3 if now < self.scratch_until else 1
        ang = (now * 200 * speed) % 360
        p.save()
        p.translate(96, 398)
        p.rotate(ang)
        g = QLinearGradient(-10, -10, 10, 10)
        for k, c in ((0, "#7ff0ff"), (.45, "#b28bff"), (.8, "#ff9be1"), (1, "#ffe9a8")):
            g.setColorAt(k, QColor(c))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(0, 0), 10, 10)
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawRect(QRectF(-1.2, -34, 2.5, 18))
        p.restore()
        chrome = QLinearGradient(0, 0, 0, 9)
        chrome.setColorAt(0, QColor("#f6f9ff"))
        chrome.setColorAt(.5, QColor("#8794ad"))
        chrome.setColorAt(1, QColor("#dde5f2"))
        p.setPen(QPen(QColor("#3b4352"), 1))
        for i, x in enumerate((160, 186)):
            v = 0.5 + 0.35 * math.sin(now * 1.3 + i * 2)
            p.save()
            p.translate(x - 9, 370 + 38 * v)
            p.setBrush(chrome)
            p.drawRoundedRect(QRectF(0, 0, 18, 9), 3, 3)
            p.restore()
        p.save()
        p.translate(168 + 14 * math.sin(now * 0.8), 420)
        p.setBrush(chrome)
        p.drawRoundedRect(QRectF(0, 0, 16, 14), 3, 3)
        p.restore()
        cols = ("#7ff0ff", "#ff9be1", "#b28bff", "#ffe9a8")
        beat = (now / 0.5) % 1.0
        fast = now < self.scratch_until
        typing = self.cat.typing_now(now)
        p.setPen(Qt.NoPen)
        for r in range(2):
            for c in range(4):
                k = c + r * 4
                on = ((self.playing or fast) and int(beat * (16 if fast else 8) + k * 3) % 5 == 0) or \
                     (typing and k == self.cat.key_idx % 8)
                if not on:
                    continue
                col = QColor(cols[(c + r) % 4])
                x, y = 236 + c * 46, 370 + r * 30
                glow = QColor(col)
                glow.setAlpha(90)
                p.setBrush(glow)
                p.drawRoundedRect(QRectF(x - 4, y - 4, 44, 30), 8, 8)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(x, y, 36, 22), 5, 5)
        p.restore()

    def _tank(self, p, now, dy):
        self._pix(p, "tank_back", dy)
        p.save()
        p.translate(0, dy)
        p.setClipRect(QRectF(128, 298, 184, 136))
        for i, (x, h) in enumerate(((150, 60), (168, 42), (292, 66))):
            sw = 7 * math.sin(now * 1.4 + i)
            path = QPainterPath(QPointF(x, 424))
            path.cubicTo(x + sw, 424 - h * .5, x - sw, 424 - h * .7, x + sw * 1.3, 424 - h)
            p.setPen(QPen(QColor("#3fd18a"), 6, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        attract = 0.0
        ax, ay = 262.0, 318.0
        if self.feed_t0 is not None:
            u = now - self.feed_t0
            attract = sm((u - 0.8) / 0.8) * (1 - sm((u - 3.9) / 0.6))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#c9773b"))
            for i in range(10):
                t0 = 0.6 + i * 0.12
                if u > t0:
                    d = u - t0
                    fy = min(410, 302 + min(d, 0.35) * 70 + max(0, d - 0.35) * 14)
                    fx = 256 + (i % 5) * 4 + 3 * math.sin(d * 3 + i)
                    p.drawRect(QRectF(fx, fy, 4, 3))
        fish = (("#ff9a3d", "#ffc06a", 0.0, 350), ("#ff5f8a", "#ffb0c8", 2.3, 380), ("#ffd84d", "#fff0a0", 4.1, 404))
        for k, (c1, c2, off, y) in enumerate(fish):
            ph = now * 0.35 + off
            x0 = 220 + 70 * math.sin(ph)
            d = 1 if math.cos(ph) > 0 else -1
            y0 = y + 6 * math.sin(now * 2 + off)
            tx, ty = ax + (k - 1) * 18, ay + 14 + k * 8
            x, yy = x0 + (tx - x0) * attract, y0 + (ty - y0) * attract
            if attract > .5:
                d = 1 if tx >= x0 else -1
            tail = 6 * math.sin(now * (9 + 6 * attract) + off)
            p.save()
            p.translate(x, yy)
            p.scale(d * .85, .85)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c1))
            tp = QPainterPath(QPointF(-16, 0))
            tp.lineTo(-27, -8 + tail)
            tp.lineTo(-27, 8 + tail)
            tp.closeSubpath()
            p.drawPath(tp)
            p.drawEllipse(QPointF(0, 0), 17, 10)
            p.setBrush(QColor(c2))
            p.drawEllipse(QPointF(3, -3), 9, 3.5)
            p.setBrush(QColor("#112233"))
            p.drawEllipse(QPointF(10, -2), 2.2, 2.2)
            p.restore()
        for i in range(4):
            ph = (now * 0.4 + i / 4) % 1.0
            p.setPen(QPen(QColor(255, 255, 255, int(230 * (1 - ph * .7))), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(170 + i * 34, 430 - ph * 120), 2.5 + i % 2, 2.5 + i % 2)
        p.restore()
        self._pix(p, "tank_front", dy)

    def _lamp(self, p, now, dy):
        self._pix(p, "lamp_back", dy)
        p.save()
        p.translate(-6, dy)
        glass = QPainterPath(QPointF(44, 250))
        glass.quadTo(62, 236, 80, 250)
        glass.lineTo(96, 380)
        glass.lineTo(28, 380)
        glass.closeSubpath()
        p.setClipPath(glass)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffb36a"))
        for i, r in enumerate((11, 8, 14, 7)):
            ph = self.lamp_ph[i]
            y = 372 - 112 * (0.5 - 0.5 * math.cos(ph * 2 * math.pi))
            x = 62 + 8 * math.sin(now * 0.9 + i * 2)
            rr = min(r, (22 + (y - 250) * 0.24) / 2.4)
            p.drawEllipse(QPointF(x, y), rr * 1.15, rr)
        p.restore()
        self._pix(p, "lamp_front", dy)
