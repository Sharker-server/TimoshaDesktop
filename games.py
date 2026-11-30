# -*- coding: utf-8 -*-
"""2.25 — игры с Тимошей: крестики-нолики, шашки, морской бой и «Поймай мышку».

Сервис «Игры» живёт в «Сервисах» плеера (как ТимошаPlay): плитка, свои иконки, настройки
(сложность, правила, оформление). Всё рисуется в текущем стиле Тимоши: фон окна — живой фон стиля
(в Лагуне плавают кои, в T-Memory — неон и развёртка), цвета доски и фишек — из стиля.
Анимации — по времени (кадры только пока что-то движется), подсветки за курсором на доске нет.
"""
import json, math, random, time

from PySide6.QtCore import Qt, QEvent, QTimer, QRectF, QPointF, QPoint, QRect, Signal, QEasingCurve
from PySide6.QtGui import (QPainter, QColor, QPen, QPainterPath, QRadialGradient, QLinearGradient, QFont,
                           QFontMetrics, QBrush, QGuiApplication, QCursor)
from PySide6.QtWidgets import QWidget

from i18n import _tr
import skin
import ui
from ui import T, Card, IconButton, PillButton, Toggle, Segmented, Row, font, draw_icon

GAMES = ("ttt", "chk", "sea", "mouse")
TITLES = {"ttt": _tr("Крестики-нолики"), "chk": _tr("Шашки"), "sea": _tr("Морской бой"), "mouse": _tr("Поймай мышку")}

DEFAULT_CFG = {"ttt": 1, "chk": 1, "sea": 1, "mouse": 1,          # сложность 0 легко / 1 нормально / 2 сложно
               "first": 2,                                         # 0 я / 1 Тимоша / 2 по очереди
               "chk_force": True, "mouse_time": 1, "sound": True}  # бить обязательно, 30 с / 1 мин / 2 мин


# ===================================================================
# оформление
def ease(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 3


def ease_io(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def back(u, s=1.7):
    u = max(0.0, min(1.0, u)) - 1
    return u * u * ((s + 1) * u + s) + 1


def qc(c, a=None):
    c = QColor(c)
    if a is not None:
        c.setAlphaF(max(0.0, min(1.0, a)))
    return c


def palette(st=None):
    """Цвета игр под стиль Тимоши. neon — рисуем контурами со свечением (T-Memory)."""
    st = st or skin.name()
    if st == "memory":
        n = "#8fe9ff"
        return dict(st=st, neon=True, rad=6, cell=qc(n, 0.05), cell_edge=qc(n, 0.55), win=qc(n, 0.16), win_edge=qc(n),
                    x=qc(n), o=qc("#cff6ff"), o_fill=qc("#0b1c21"), light=qc("#000000", 0.0), dark=qc(n, 0.11),
                    board_edge=qc(n, 0.85), p1=qc(n), p1b=qc(n, 0.18), p2=qc("#cff6ff"), p2b=qc("#0b1c21"),
                    water=qc(n, 0.06), water2=qc(n, 0.10), ship=qc(n, 0.30), ship_edge=qc(n), hit=qc("#ff9ad5"),
                    miss=qc("#d8f8ff"), fog=qc(n, 0.14), aim=qc(n), dot=qc(n), text=qc("#cff6ff"), sub=qc("#5fb7c9"),
                    boom=(qc("#ffffff"), qc(n), qc("#ff9ad5")))
    if st == "chrome":
        return dict(st=st, neon=False, rad=14, cell=qc("#0e1b40", 0.55), cell_edge=qc("#8a9ab8", 0.6),
                    win=qc("#7ff0ff", 0.18), win_edge=qc("#7ff0ff"), x=qc("#7ff0ff"), o=qc("#ff9be1"), o_fill=qc("#ff9be1", 0.18),
                    light=qc("#ffffff", 0.08), dark=qc("#7ff0ff", 0.16), board_edge=qc("#8a9ab8", 0.7),
                    p1=qc("#e9eefc"), p1b=qc("#8a9ab8"), p2=qc("#ff9be1"), p2b=qc("#b2489a"),
                    water=qc("#0e1b40", 0.55), water2=qc("#24366e", 0.55), ship=qc("#c3cfe4"), ship_edge=qc("#ffffff"),
                    hit=qc("#ff9be1"), miss=qc("#bff8ff"), fog=qc("#24366e", 0.7), aim=qc("#7ff0ff"), dot=qc("#7ff0ff"),
                    text=qc("#f4f8ff"), sub=qc("#b9c5e6"), boom=(qc("#fff1c2"), qc("#ff9be1"), qc("#7ff0ff")))
    if st == "lagoon":
        return dict(st=st, neon=False, rad=18, cell=qc("#021218", 0.45), cell_edge=qc("#5ff3e6", 0.32),
                    win=qc("#5ff3e6", 0.16), win_edge=qc("#5ff3e6"), x=qc("#eafcff"), o=qc("#ff8fb1"), o_fill=qc("#ff8fb1", 0.2),
                    light=qc("#5ff3e6", 0.08), dark=qc("#5ff3e6", 0.22), board_edge=qc("#5ff3e6", 0.4),
                    p1=qc("#eafcff"), p1b=qc("#8fbfc6"), p2=qc("#ff8fb1"), p2b=qc("#c85b80"),
                    water=qc("#021218", 0.45), water2=qc("#5ff3e6", 0.10), ship=qc("#ff8fb1", 0.55), ship_edge=qc("#ff8fb1"),
                    hit=qc("#ff8fb1"), miss=qc("#eafcff"), fog=qc("#5ff3e6", 0.14), aim=qc("#5ff3e6"), dot=qc("#5ff3e6"),
                    text=qc("#eafcff"), sub=qc("#b3dde2"), boom=(qc("#ffffff"), qc("#ff8fb1"), qc("#5ff3e6")))
    if st == "aqua":
        return dict(st=st, neon=False, rad=16, cell=qc("#ffffff", 0.32), cell_edge=qc("#ffffff", 0.75),
                    win=qc("#ffffff", 0.55), win_edge=qc("#ffffff"), x=qc("#0d5fa8"), o=qc("#ff7ab0"), o_fill=qc("#ffffff", 0.7),
                    light=qc("#ffffff", 0.30), dark=qc("#0d5fa8", 0.22), board_edge=qc("#ffffff", 0.85),
                    p1=qc("#ffffff"), p1b=qc("#9ccbe8"), p2=qc("#ff8ec0"), p2b=qc("#d25a92"),
                    water=qc("#ffffff", 0.22), water2=qc("#0d5fa8", 0.18), ship=qc("#ffffff", 0.85), ship_edge=qc("#0d5fa8"),
                    hit=qc("#ff5c9a"), miss=qc("#ffffff"), fog=qc("#0d5fa8", 0.16), aim=qc("#ffffff"), dot=qc("#ffffff"),
                    text=qc("#ffffff"), sub=qc("#e6f6ff"), boom=(qc("#ffffff"), qc("#ffd84a"), qc("#ff5c9a")))
    acc, accd = QColor(T.accent), QColor(T.accent_d)
    dark = T.dark
    return dict(st="normal", neon=False, rad=18, cell=qc(T.btn_bg), cell_edge=qc(T.neutral_edge), win=qc(T.accent_soft),
                win_edge=qc(acc), x=qc("#8ea6dc" if dark else "#7d93c4"), o=qc(accd), o_fill=qc(T.accent_soft),
                light=qc(T.btn_bg), dark=ui._mix(T.btn_bg, acc, 0.38), board_edge=qc(T.neutral_edge),
                p1=qc("#9fb4e6" if dark else "#8ea3d6"), p1b=qc("#5b6fa0"), p2=qc(acc), p2b=qc(accd),
                water=ui._mix(T.btn_bg, QColor("#8bbde6"), 0.22), water2=ui._mix(T.btn_bg, QColor("#8bbde6"), 0.34),
                ship=qc("#9fb3df"), ship_edge=qc("#6d84bd"), hit=qc(accd), miss=qc("#9cb1d1"),
                fog=ui._mix(T.btn_bg, QColor("#8bbde6"), 0.12), aim=qc(acc), dot=qc("#7d93c4"), text=qc(T.ink), sub=qc(T.muted),
                boom=(qc("#fff1c2"), qc("#ffb347"), qc(accd)))


def paw_path(c, s):
    """Лапка ровно по центру c, размер s (ширина)."""
    k = s / 18.0
    path = QPainterPath()
    path.addEllipse(QPointF(c.x(), c.y() + 3.6 * k), 5.0 * k, 4.2 * k)
    for dx, dy in ((-6.0, -1.4), (-2.4, -5.3), (2.4, -5.3), (6.0, -1.4)):
        path.addEllipse(QPointF(c.x() + dx * k, c.y() + dy * k), 2.2 * k, 2.2 * k)
    return path


def neon_stroke(p, path, col, w):
    for ww, a in ((w + 6, 0.12), (w + 3, 0.28)):
        p.setPen(QPen(qc(col, a), ww, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)


def draw_x(p, c, s, col, prog=1.0, neon=False, w=None):
    """Крестик: две линии прорисовываются по очереди (prog 0..1)."""
    w = w or max(2.4, s * 0.11)
    h = s / 2
    path = QPainterPath()
    a = min(1.0, prog * 2)
    b = max(0.0, prog * 2 - 1)
    if a > 0:
        path.moveTo(c.x() - h, c.y() - h)
        path.lineTo(c.x() - h + 2 * h * ease(a), c.y() - h + 2 * h * ease(a))
    if b > 0:
        path.moveTo(c.x() + h, c.y() - h)
        path.lineTo(c.x() + h - 2 * h * ease(b), c.y() - h + 2 * h * ease(b))
    p.setBrush(Qt.NoBrush)
    if neon:
        neon_stroke(p, path, col, w * 0.8)
    else:
        p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(path)


def draw_paw_token(p, c, r, pal, prog=1.0):
    """Ход Тимоши — лапка в ровном кружке. Появляется: кружок вырастает, лапка «впечатывается»."""
    k = back(prog, 1.4)
    if k <= 0.01:
        return
    rr = r * k
    circ = QPainterPath()
    circ.addEllipse(c, rr, rr)
    if pal["neon"]:
        p.setPen(Qt.NoPen); p.setBrush(pal["o_fill"]); p.drawPath(circ)
        p.setBrush(Qt.NoBrush)
        neon_stroke(p, circ, pal["o"], 1.8)
        paw = paw_path(c, rr * 1.08)
        p.setBrush(Qt.NoBrush)
        neon_stroke(p, paw, pal["o"], 1.3)
    else:
        p.setPen(QPen(pal["o"], max(2.0, r * 0.09)))
        p.setBrush(pal["o_fill"])
        p.drawPath(circ)
        p.setPen(Qt.NoPen)
        p.setBrush(pal["o"])
        p.drawPath(paw_path(c, rr * 1.08))


# ===================================================================
# настройки и счёт
def load_cfg(settings):
    try:
        d = json.loads(settings.value("games_cfg", "") or "{}")
    except (TypeError, ValueError):
        d = {}
    out = dict(DEFAULT_CFG)
    out.update({k: v for k, v in d.items() if k in DEFAULT_CFG})
    return out


def save_cfg(settings, cfg):
    settings.setValue("games_cfg", json.dumps(cfg))


def load_score(settings):
    try:
        d = json.loads(settings.value("games_score", "") or "{}")
    except (TypeError, ValueError):
        d = {}
    for g in ("ttt", "chk", "sea"):
        v = d.get(g)
        if not (isinstance(v, list) and len(v) == 2):
            d[g] = [0, 0]
    d["mouse"] = int(d.get("mouse", 0) or 0)
    return d


def save_score(settings, sc):
    settings.setValue("games_score", json.dumps(sc))


# ===================================================================
# звуки игр (короткие, тихие; assets/games/*.wav)
class Sfx:
    def __init__(self, cat):
        self.cat = cat
        self.fx = {}

    def play(self, name, gain=1.0):
        cat = self.cat
        if not load_cfg(cat.settings).get("sound", True):
            return
        try:
            fx = self.fx.get(name)
            if fx is None:
                from PySide6.QtMultimedia import QSoundEffect
                from PySide6.QtCore import QUrl
                fx = QSoundEffect(cat)
                fx.setSource(QUrl.fromLocalFile(ui.asset_path(f"games/{name}.wav")))
                self.fx[name] = fx
            fx.setVolume(min(1.0, max(0.12, getattr(cat, "meow_vol", 0.6)) * 0.55 * gain))
            fx.play()
        except Exception:
            pass


# ===================================================================
# иконки сервиса «Игры»
G_ICONS = (("face", _tr("Мордочка")), ("pad", _tr("Геймпад")), ("paw", _tr("Лапка")), ("ttt", _tr("Крестики")),
           ("ship", _tr("Кораблик")), ("st_chrome", "CHROME X"), ("st_lagoon", _tr("Лагуна")), ("st_aqua", _tr("Аква")),
           ("st_memory", "T-Memory"))
G_CATS = (("calm", _tr("Спокойный")), ("happy", _tr("Довольный")), ("smile", _tr("Улыбается")), ("sad", _tr("Грустный")),
          ("style", _tr("Как в стиле")))


def paint_games_icon(p, r, kind, cat_key="smile", style_fn=None):
    """Плитка «Игры» в «Сервисах» и в настройках — 9 вариантов на выбор."""
    grads = {"face": ("#a8d8f0", "#7b9ff0", "#b07be0"), "pad": ("#ffd27a", "#ff9f5a"), "paw": ("#b28bff", "#5b3fd6"),
             "ttt": ("#fff6f8", "#fde3ea"), "ship": ("#e3effa", "#a9c6ea"),
             "st_chrome": ("#24366e", "#0e1b40", "#050a1e"), "st_lagoon": ("#0f4452", "#062631"),
             "st_aqua": ("#7fe3ff", "#2bb3e6", "#0a7fc0"), "st_memory": ("#12292f", "#071316")}
    cols = grads.get(kind, grads["face"])
    rad = r.width() * 0.28
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    w = r.width()
    c = r.center()
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 50 if T.dark else 28))
    p.drawPath(path.translated(0, 3))
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    for i, col in enumerate(cols):
        g.setColorAt(i / max(1, len(cols) - 1), QColor(col))
    p.setBrush(QBrush(g))
    p.drawPath(path)
    p.setClipPath(path)
    pad_svg = "gamepad"
    if kind == "face":
        key = (style_fn() if style_fn else skin.name()) if cat_key == "style" else cat_key
        ui.draw_cat_head(p, r.adjusted(-w * 0.06, w * 0.04, w * 0.06, w * 0.16), ui.tp_pixmap(key), 0.9, 0.46)
        b = QRectF(r.right() - w * 0.46, r.bottom() - w * 0.34, w * 0.4, w * 0.27)     # значок геймпада в уголке
        p.setBrush(QColor("#fffdfc"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(b, b.height() / 2, b.height() / 2)
        k = b.height() * 0.85
        draw_icon(p, pad_svg, QRectF(b.center().x() - k / 2, b.center().y() - k / 2, k, k), QColor("#6b7fd0"), 2.2)
    elif kind == "pad":
        k = w * 0.56
        draw_icon(p, pad_svg, QRectF(c.x() - k / 2, c.y() - k / 2, k, k), QColor("#ffffff"), 2.3)
    elif kind == "paw":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawPath(paw_path(c, w * 0.5))
    elif kind == "ttt":
        s = w * 0.62
        x0, y0 = c.x() - s / 2, c.y() - s / 2
        p.setPen(QPen(QColor("#e9b9c4"), max(1.2, w * 0.035), Qt.SolidLine, Qt.RoundCap))
        for i in (1, 2):
            p.drawLine(QPointF(x0 + s * i / 3, y0), QPointF(x0 + s * i / 3, y0 + s))
            p.drawLine(QPointF(x0, y0 + s * i / 3), QPointF(x0 + s, y0 + s * i / 3))
        draw_x(p, QPointF(x0 + s / 6, y0 + s / 6), s / 5, QColor("#7d93c4"), w=max(1.4, w * 0.045))
        draw_x(p, QPointF(x0 + s / 2, y0 + s / 2), s / 5, QColor("#7d93c4"), w=max(1.4, w * 0.045))
        pal = dict(neon=False, o=QColor("#d9707e"), o_fill=QColor("#fde3ea"))
        draw_paw_token(p, QPointF(x0 + s * 5 / 6, y0 + s / 2), s / 8, pal)
        draw_paw_token(p, QPointF(x0 + s / 2, y0 + s * 5 / 6), s / 8, pal)
    elif kind == "ship":
        p.setPen(Qt.NoPen)
        wave = QPainterPath()
        wave.moveTo(r.x(), r.y() + w * 0.72)
        for i in range(5):
            x = r.x() + w * i / 4
            wave.quadTo(QPointF(x + w / 8, r.y() + w * 0.66), QPointF(x + w / 4, r.y() + w * 0.72))
        wave.lineTo(r.right(), r.bottom()); wave.lineTo(r.x(), r.bottom()); wave.closeSubpath()
        p.setBrush(QColor("#8fb4e6"))
        p.drawPath(wave)
        hull = QPainterPath()
        hull.moveTo(c.x() - w * 0.3, r.y() + w * 0.6)
        hull.lineTo(c.x() + w * 0.3, r.y() + w * 0.6)
        hull.lineTo(c.x() + w * 0.2, r.y() + w * 0.72)
        hull.lineTo(c.x() - w * 0.2, r.y() + w * 0.72)
        hull.closeSubpath()
        p.setBrush(QColor("#5b6fa0"))
        p.drawPath(hull)
        p.setBrush(QColor("#e8a0ab"))
        p.drawRoundedRect(QRectF(c.x() - w * 0.07, r.y() + w * 0.47, w * 0.14, w * 0.13), 2, 2)
        p.setPen(QPen(QColor("#5b6fa0"), max(1.0, w * 0.03)))
        p.drawLine(QPointF(c.x(), r.y() + w * 0.47), QPointF(c.x(), r.y() + w * 0.22))
        flag = QPainterPath()
        flag.moveTo(c.x(), r.y() + w * 0.22); flag.lineTo(c.x() + w * 0.17, r.y() + w * 0.28); flag.lineTo(c.x(), r.y() + w * 0.34)
        flag.closeSubpath()
        p.setPen(Qt.NoPen); p.setBrush(QColor("#d9707e")); p.drawPath(flag)
    elif kind == "st_chrome":
        from PySide6.QtGui import QConicalGradient
        cg = QConicalGradient(c, 120)
        for at, col in ((0, "#7ff0ff"), (0.25, "#b28bff"), (0.5, "#ff9be1"), (0.75, "#ffe9a8"), (1, "#7ff0ff")):
            cg.setColorAt(at, QColor(col))
        p.setPen(QPen(QBrush(cg), max(1.5, w * 0.05)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, w * 0.34, w * 0.34)
        k = w * 0.46
        draw_icon(p, pad_svg, QRectF(c.x() - k / 2, c.y() - k / 2, k, k), QColor("#e9eefc"), 2.2)
    elif kind == "st_lagoon":
        paw = paw_path(c, w * 0.5)
        p.setBrush(Qt.NoBrush)
        for ww, a in ((5.0, 50), (3.2, 90)):
            p.setPen(QPen(QColor(255, 143, 177, a), ww)); p.drawPath(paw)
        p.setPen(QPen(QColor("#ffd6e4"), 1.8)); p.drawPath(paw)
        p.setPen(QPen(QColor(95, 243, 230, 120), 1.2))
        p.drawRoundedRect(r.adjusted(3, 3, -3, -3), w * 0.24, w * 0.24)
    elif kind == "st_aqua":
        k = w * 0.52
        draw_icon(p, pad_svg, QRectF(c.x() - k / 2, c.y() - k / 2 + w * 0.03, k, k), QColor("#ffffff"), 2.4)
        p.setPen(QPen(QColor(255, 255, 255, 170), 1))
        p.setBrush(QColor(255, 255, 255, 40))
        for fx, fy, rr in ((0.2, 0.3, 0.06), (0.8, 0.22, 0.045), (0.78, 0.74, 0.05)):
            p.drawEllipse(QPointF(r.x() + w * fx, r.y() + w * fy), w * rr, w * rr)
        gl = QLinearGradient(r.topLeft(), QPointF(r.x(), r.y() + w * 0.5))
        gl.setColorAt(0, QColor(255, 255, 255, 120)); gl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(gl))
        p.drawRoundedRect(QRectF(r.x() + w * 0.12, r.y() + 3, w * 0.76, w * 0.42), w * 0.2, w * 0.2)
    else:                                              # T-Memory: экран, развёртка, неоновый геймпад
        p.setPen(QPen(QColor(0, 0, 0, 60), 1))
        y = r.y() + 1.5
        while y < r.bottom():
            p.drawLine(QPointF(r.x(), y), QPointF(r.right(), y))
            y += 3
        k = w * 0.5
        box = QRectF(c.x() - k / 2, c.y() - k / 2, k, k)
        for ww, a in ((5.5, 45), (3.4, 90)):
            draw_icon(p, pad_svg, box, QColor(80, 210, 255, a), ww)
        draw_icon(p, pad_svg, box, QColor("#8fe9ff"), 2.0)
        fr = QPainterPath()
        fr.addRoundedRect(r.adjusted(2, 2, -2, -2), w * 0.24, w * 0.24)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(80, 210, 255, 70), 4)); p.drawPath(fr)
        p.setPen(QPen(QColor("#8fe9ff"), 1.4)); p.drawPath(fr)
    p.restore()


def games_service():
    import uuid
    return {"id": uuid.uuid4().hex[:10], "key": "games", "name": _tr("Игры"), "url": "", "icon": "play",
            "grad": ["#a8d8f0", "#b07be0"], "image": "", "mode": "games", "g_icon": "face", "g_cat": "smile"}


# ===================================================================
# общее окно игры
class GameCard(ui.Pinnable, Card):
    """Окно игры над Тимошей: заголовок и счёт сверху, поле, строка состояния и кнопка снизу.
    Кадры рисуются, только пока идёт анимация (плюс живой фон стиля — его крутит общий таймер)."""
    KEY = ""
    CW, CH = 420, 440

    def __init__(self, cat, cw=None, ch=None):
        self.CW, self.CH = cw or self.CW, ch or self.CH
        super().__init__(self.CW, self.CH, popup=False)
        self.game_scale = 1.0
        self._zoom_drag = None
        self.game_rect = QRectF(self.card)
        self.setToolTip(_tr("Потяните за край или нажмите Ctrl и прокрутите колёсико"))
        self.cat = cat
        self.pin_setup("pin_game", False)       # 2.25.1: игру можно отцепить или закрепить над Тимошей
        self.sfx = cat.games_sfx
        self.anims = []                  # [t0, dur, kind, data]
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._frame)
        self.status = ""
        self.over = False
        self.b_close = IconButton("close", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.float_out)
        self.b_back = IconButton("back", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.4)
        self.b_back.setToolTip(_tr("К играм"))
        self.b_back.clicked.connect(self._to_menu)
        self.again = PillButton(_tr("Ещё разок"), "enter", primary=True, parent=self)
        self.again.setFixedSize(150, 38)
        self.again.clicked.connect(self.new_game)
        self.f_title = ui.dfont(18, QFont.Bold)
        self.f_score = font(13, QFont.DemiBold)
        self.f_status = font(13, QFont.DemiBold)
        self._place_buttons()
        self.setMouseTracking(True)

    def _place_buttons(self):
        c = self.card
        self.b_close.move(int(c.right() - 42), int(c.y() + 14))
        self.b_back.move(int(c.x() + 14), int(c.y() + 14))
        self.again.move(int(c.right() - 20 - 150), int(c.bottom() - 54))

    def wheelEvent(self, e):
        if not e.modifiers() & Qt.ControlModifier or not e.angleDelta().y():
            return super().wheelEvent(e)
        self._zoom(self.game_scale + 0.1 * e.angleDelta().y() / 120)
        e.accept()

    def _zoom(self, requested, drag=None):
        area = self.screen().availableGeometry()
        limit = min(2.0, (area.width() - 24) / self.CW,
                    (area.height() - 24 - self.ARROW) / self.CH)
        scale = min(limit, max(0.75, requested))
        if scale != self.game_scale:
            self.game_scale = scale
            w, h = round(self.CW * scale), round(self.CH * scale)
            self.card = QRectF(12, 8, w, h)
            width, height = w + 24, h + 24 + self.ARROW
            if drag is None:
                ui.set_geo_keep_bottom(self, width, height)
                self.move(self._pn_fit(self.pos()))
            else:
                edges, start = drag
                x = start.right() - width + 1 if "l" in edges else start.x()
                y = start.bottom() - height + 1 if "t" in edges else start.y()
                self.setMinimumSize(0, 0)
                self.setMaximumSize(16777215, 16777215)
                self.setGeometry(x, y, width, height)
            self._place_buttons()
            self.update()

    def _zoom_edges(self, pos):
        c = self.card
        if not c.adjusted(-7, -7, 7, 7).contains(pos):
            return ""
        horizontal = "l" if abs(pos.x() - c.left()) <= 7 else "r" if abs(pos.x() - c.right()) <= 7 else ""
        vertical = "t" if abs(pos.y() - c.top()) <= 7 else "b" if abs(pos.y() - c.bottom()) <= 7 else ""
        return horizontal + vertical

    def _update_zoom_cursor(self, pos):
        edges = self._zoom_edges(pos)
        if edges:
            self.setCursor(ui.MusicPanel._edge_cursor(edges))
        elif getattr(self, "_edge_hover", False):
            self.unsetCursor()
        self._edge_hover = bool(edges)

    def event(self, e):
        kind = e.type()
        if kind == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            edges = self._zoom_edges(e.position())
            if edges:
                self._zoom_drag = (edges, e.globalPosition(), self.game_scale, self.geometry())
                self.setCursor(ui.MusicPanel._edge_cursor(edges))
                self._edge_hover = True
                return True
        if getattr(self, "_zoom_drag", None) and (kind == QEvent.MouseMove or
                                                   (kind == QEvent.MouseButtonRelease and e.button() == Qt.LeftButton)):
            edges, origin, scale, start = self._zoom_drag
            delta = e.globalPosition() - origin
            dx = delta.x() if "r" in edges else -delta.x() if "l" in edges else 0.0
            dy = delta.y() if "b" in edges else -delta.y() if "t" in edges else 0.0
            change = dx / self.CW if abs(dx / self.CW) >= abs(dy / self.CH) else dy / self.CH
            self._zoom(scale + change, (edges, start))
            if kind == QEvent.MouseButtonRelease:
                self._zoom_drag = None
                self.setFixedSize(self.size())
                self.move(self._pn_fit(self.pos()))
                self._update_zoom_cursor(self.mapFromGlobal(e.globalPosition().toPoint()))
            return True
        result = super().event(e)
        if kind == QEvent.MouseMove and not e.buttons():
            self._update_zoom_cursor(e.position())
        elif kind == QEvent.Leave and getattr(self, "_edge_hover", False):
            self._edge_hover = False
            self.unsetCursor()
        return result

    def game_position(self, pos):
        origin = self.game_rect.topLeft()
        return origin + (pos - origin) / self.game_scale

    def _to_menu(self):
        cat = self.cat
        self.float_out()
        QTimer.singleShot(240, cat.open_games_menu)

    # ---------- анимации ----------
    def start_anim(self, kind, dur, data=None, delay=0.0):
        self.anims.append([time.time() + delay, dur, kind, data])
        if not self.timer.isActive():
            self.timer.start(16)

    def prog(self, a, now):
        return max(0.0, min(1.0, (now - a[0]) / a[1])) if a[1] > 0 else 1.0

    def _frame(self):
        now = time.time()
        done = [a for a in self.anims if now - a[0] >= a[1]]
        for a in done:
            self.anims.remove(a)
            self.on_anim_done(a)
        if not self.anims and not self.keep_running():
            self.timer.stop()
        self.update()

    def keep_running(self):
        return False

    def on_anim_done(self, a):
        pass

    def anim_of(self, kind):
        return [a for a in self.anims if a[2] == kind]

    # ---------- открыть ----------
    def open_over(self, cat):
        self._opening = True            # Тимоша не ходит, пока окно ещё выплывает
        self.new_game()
        self._opening = False
        super().open_over(cat)
        self.raise_()

    def pin_active(self, pos):
        """Поле игры — активная зона: за него окно не тянется (тянется за любое другое свободное место)."""
        return any(r.adjusted(-6, -6, 6, 6).contains(self.game_position(pos)) for r in self.play_rects())

    def play_rects(self):
        return []

    def cat_delay(self, ms):
        return int(ms + (800 if getattr(self, "_opening", False) else 0))

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()

    def new_game(self):
        pass

    def score(self):
        return load_score(self.cat.settings).get(self.KEY, [0, 0])

    def add_score(self, who):
        sc = load_score(self.cat.settings)
        if self.KEY in sc and isinstance(sc[self.KEY], list):
            sc[self.KEY][0 if who == "you" else 1] += 1
            save_score(self.cat.settings, sc)

    def level(self):
        return int(load_cfg(self.cat.settings).get(self.KEY, 1))

    def who_first(self):
        """Кто ходит первым: я / Тимоша / по очереди (запоминаем, кто начинал прошлую)."""
        f = load_cfg(self.cat.settings).get("first", 2)
        if f == 0:
            return "you"
        if f == 1:
            return "cat"
        k = "games_turn_" + self.KEY
        last = self.cat.settings.value(k, "cat") or "cat"
        nxt = "you" if last == "cat" else "cat"
        self.cat.settings.setValue(k, nxt)
        return nxt

    def react(self, mood, text, sec=2.4):
        self.cat.game_react(mood, text, sec)

    # ---------- рисование ----------
    def paint_content(self, p):
        p.setRenderHint(QPainter.Antialiasing)
        c = self.game_rect
        p.save()
        p.translate(c.topLeft())
        p.scale(self.game_scale, self.game_scale)
        p.translate(-c.topLeft())
        pal = palette()
        p.setFont(self.f_title)
        p.setPen(ui.INK)
        p.drawText(QRectF(c.x() + 52, c.y() + 12, c.width() - 104, 32), Qt.AlignCenter, TITLES.get(self.KEY, ""))
        self.paint_score(p, c, pal)
        self.paint_game(p, c, pal, time.time())
        if self.status:
            p.setFont(self.f_status)
            p.setPen(ui.MUTED if not pal["neon"] else pal["sub"])
            txt = ("> " if pal["neon"] else "") + self.status
            p.drawText(QRectF(c.x() + 22, c.bottom() - 54, c.width() - 210, 38), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(self.f_status).elidedText(txt, Qt.ElideRight, int(c.width() - 212)))
        p.restore()

    def paint_score(self, p, c, pal):
        a, b = self.score()
        p.setFont(self.f_score)
        p.setPen(ui.MUTED if not pal["neon"] else pal["sub"])
        p.drawText(QRectF(c.x() + 22, c.y() + 46, c.width() - 44, 20), Qt.AlignCenter,
                   _tr("Ты {a} : {b} Тимоша").format(a=a, b=b))

    def paint_game(self, p, c, pal, now):
        pass


# ===================================================================
# Крестики-нолики
class TicTacToe(GameCard):
    KEY = "ttt"
    CELL, GAP = 92, 6
    LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6))

    def __init__(self, cat):
        super().__init__(cat, 380, 440)
        self.b = [""] * 9
        self.line = None
        self.busy = False

    def _grid(self):
        c = self.game_rect
        s = self.CELL * 3 + self.GAP * 2
        return QRectF(c.center().x() - s / 2, c.y() + 76, s, s)

    def play_rects(self):
        return [self._grid()]

    def _cell(self, i):
        g = self._grid()
        r, col = divmod(i, 3)
        return QRectF(g.x() + col * (self.CELL + self.GAP), g.y() + r * (self.CELL + self.GAP), self.CELL, self.CELL)

    @classmethod
    def winner(cls, b):
        for l in cls.LINES:
            if b[l[0]] and b[l[0]] == b[l[1]] == b[l[2]]:
                return b[l[0]], l
        return None

    def new_game(self):
        self.b = [""] * 9
        self.line = None
        self.over = False
        self.busy = False
        self.anims = []
        self.again.hide()
        first = self.who_first()
        if first == "cat":
            self.status = _tr("Тимоша ходит первым…")
            self.busy = True
            QTimer.singleShot(self.cat_delay(650), self._cat_move)
        else:
            self.status = _tr("Ты — крестики. Твой ход!")
        self.update()

    def mouseReleaseEvent(self, e):
        if self.over or self.busy or e.button() != Qt.LeftButton:
            return
        for i in range(9):
            if self._cell(i).contains(self.game_position(e.position())) and not self.b[i]:
                self._put(i, "x")
                if not self._check():
                    self.busy = True
                    self.status = _tr("Тимоша думает…")
                    self.react("think", "", 0.9)
                    QTimer.singleShot(int(random.uniform(520, 820)), self._cat_move)
                return

    def mouseMoveEvent(self, e):
        free = not (self.over or self.busy) and any(self._cell(i).contains(self.game_position(e.position())) and not self.b[i] for i in range(9))
        self.setCursor(Qt.PointingHandCursor if free else Qt.ArrowCursor)

    def _put(self, i, who):
        self.b[i] = who
        self.start_anim("put", 0.42 if who == "x" else 0.46, i)
        self.sfx.play("tap" if who == "x" else "paw")

    def _cat_move(self):
        if self.over or not self.isVisible():
            self.busy = False
            return
        i = self.best_move(self.b, self.level())
        if i is None:
            self.busy = False
            return
        self._put(i, "o")
        self.busy = False
        if not self._check():
            self.status = _tr("Твой ход!")
            self.update()

    @classmethod
    def best_move(cls, b, level):
        free = [i for i in range(9) if not b[i]]
        if not free:
            return None
        if level == 0 and random.random() < 0.55:          # легко — часто ходит наугад
            return random.choice(free)

        def find(sym):
            for i in free:
                t = list(b); t[i] = sym
                if cls.winner(t):
                    return i
            return None
        if level == 1:
            m = find("o")
            if m is not None:
                return m
            if random.random() < 0.85:
                m = find("x")
                if m is not None:
                    return m
            if not b[4] and random.random() < 0.7:
                return 4
            return random.choice(free)
        return cls._minimax(list(b), "o")[1]                # сложно — не проигрывает

    @classmethod
    def _minimax(cls, b, who, depth=0):
        w = cls.winner(b)
        if w:
            return (10 - depth) if w[0] == "o" else (depth - 10), None
        free = [i for i in range(9) if not b[i]]
        if not free:
            return 0, None
        best = None
        order = sorted(free, key=lambda i: (i != 4, i not in (0, 2, 6, 8), random.random()))
        for i in order:
            b[i] = who
            sc, _ = cls._minimax(b, "x" if who == "o" else "o", depth + 1)
            b[i] = ""
            if best is None or (who == "o" and sc > best[0]) or (who == "x" and sc < best[0]):
                best = (sc, i)
        return best

    def _check(self):
        w = self.winner(self.b)
        if w:
            self.over = True
            self.line = w[1]
            self.start_anim("line", 0.5, w[1], delay=0.25)
            if w[0] == "x":
                self.status = _tr("Победа! Ты выиграл")
                self.add_score("you")
                self.react("wary", random.choice([_tr("Эй! Так нечестно… давай ещё!"), _tr("Ну ладно, ты победил 🐾")]), 2.6)
                self.sfx.play("win")
            else:
                self.status = _tr("Тимоша выиграл")
                self.add_score("cat")
                self.react("laugh", random.choice([_tr("Мяу! Три лапки в ряд!"), _tr("Я выиграл! Реванш?")]), 2.6)
                self.sfx.play("lose")
            QTimer.singleShot(700, self.again.show)
            return True
        if all(self.b):
            self.over = True
            self.status = _tr("Ничья")
            self.react("happy", _tr("Ничья! Мы одинаково умные"), 2.2)
            QTimer.singleShot(500, self.again.show)
            return True
        return False

    def paint_game(self, p, c, pal, now):
        puts = {a[3]: self.prog(a, now) for a in self.anim_of("put")}
        lp = 1.0
        la = self.anim_of("line")
        if la:
            lp = ease(self.prog(la[0], now))
        for i in range(9):
            r = self._cell(i)
            path = QPainterPath()
            path.addRoundedRect(r, pal["rad"], pal["rad"])
            win = self.line is not None and i in self.line
            if pal["neon"]:
                p.setPen(Qt.NoPen)
                p.setBrush(pal["win"] if win and lp > 0.3 else pal["cell"])
                p.drawPath(path)
                p.setBrush(Qt.NoBrush)
                if win:
                    neon_stroke(p, path, pal["win_edge"], 1.4)
                else:
                    p.setPen(QPen(pal["cell_edge"], 1.4)); p.drawPath(path)
            else:
                if pal["st"] == "normal":
                    p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 16)); p.drawPath(path.translated(0, 2))
                p.setPen(Qt.NoPen)
                p.setBrush(pal["cell"])
                p.drawPath(path)
                if win:                                    # выигрышная линия — мягкая подсветка поверх клетки
                    wc = QColor(pal["win"]); wc.setAlphaF(wc.alphaF() * lp)
                    p.setBrush(wc)
                    p.drawPath(path)
                ec = ui._mix(pal["cell_edge"], pal["win_edge"], lp) if win else pal["cell_edge"]
                if win:
                    ec.setAlphaF(max(pal["cell_edge"].alphaF(), lp))
                else:
                    ec = QColor(pal["cell_edge"])
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(ec, 1.4 + 0.8 * lp if win else 1.4))
                p.drawPath(path)
            v = self.b[i]
            pr = puts.get(i, 1.0)
            if v == "x":
                draw_x(p, r.center(), r.width() * 0.46, pal["x"], pr, pal["neon"])
            elif v == "o":
                draw_paw_token(p, r.center(), r.width() * 0.32, pal, pr)


# ===================================================================
# Шашки (русские правила: бьют и назад, дамка «летает», взятие продолжается по цепочке)
class Draughts:
    """Позиция: board[r][c] ∈ {'', 'w', 'b', 'W', 'B'}; белые ('w', игрок) внизу и ходят вверх."""

    @staticmethod
    def start():
        b = [[""] * 8 for _ in range(8)]
        for r in range(8):
            for c in range(8):
                if (r + c) % 2 == 1:
                    if r < 3:
                        b[r][c] = "b"
                    elif r > 4:
                        b[r][c] = "w"
        return b

    @staticmethod
    def side(v):
        return v.lower() if v else ""

    @classmethod
    def all_moves(cls, b, color, force=True):
        caps, plain = [], []
        for r in range(8):
            for c in range(8):
                if cls.side(b[r][c]) == color:
                    caps += cls._captures(b, r, c, b[r][c], [(r, c)], [])
                    plain += cls._steps(b, r, c)
        if caps and force:
            return caps
        return caps + plain

    @staticmethod
    def _steps(b, r, c):
        v = b[r][c]
        out = []
        if v in ("W", "B"):
            for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                rr, cc = r + dr, c + dc
                while 0 <= rr < 8 and 0 <= cc < 8 and not b[rr][cc]:
                    out.append(([(r, c), (rr, cc)], []))
                    rr += dr; cc += dc
        else:
            dr = -1 if v == "w" else 1
            for dc in (1, -1):
                rr, cc = r + dr, c + dc
                if 0 <= rr < 8 and 0 <= cc < 8 and not b[rr][cc]:
                    out.append(([(r, c), (rr, cc)], []))
        return out

    @classmethod
    def _captures(cls, b, r, c, piece, path, taken):
        """Цепочки взятия из (r, c). piece — как шашка выглядит сейчас (простая может стать дамкой на ходу)."""
        out = []
        me = cls.side(piece)
        king = piece.isupper()
        for dr, dc in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            if king:
                rr, cc = r + dr, c + dc
                while 0 <= rr < 8 and 0 <= cc < 8 and (not b[rr][cc] or (rr, cc) == path[0]):
                    if (rr, cc) == path[0] and b[rr][cc]:
                        break
                    rr += dr; cc += dc
                if not (0 <= rr < 8 and 0 <= cc < 8):
                    continue
                v = b[rr][cc]
                if not v or cls.side(v) == me or (rr, cc) in taken:
                    continue
                jr, jc = rr + dr, cc + dc
                lands = []
                while 0 <= jr < 8 and 0 <= jc < 8 and (not b[jr][jc] or (jr, jc) == path[0]):
                    lands.append((jr, jc))
                    jr += dr; jc += dc
                for lr, lc in lands:
                    sub = cls._captures(b, lr, lc, piece, path + [(lr, lc)], taken + [(rr, cc)])
                    out += sub or [(path + [(lr, lc)], taken + [(rr, cc)])]
            else:
                mr, mc, lr, lc = r + dr, c + dc, r + 2 * dr, c + 2 * dc
                if not (0 <= lr < 8 and 0 <= lc < 8):
                    continue
                v = b[mr][mc]
                if not v or cls.side(v) == me or (mr, mc) in taken:
                    continue
                if b[lr][lc] and (lr, lc) != path[0]:
                    continue
                nxt = piece.upper() if (me == "w" and lr == 0) or (me == "b" and lr == 7) else piece
                sub = cls._captures(b, lr, lc, nxt, path + [(lr, lc)], taken + [(mr, mc)])
                out += sub or [(path + [(lr, lc)], taken + [(mr, mc)])]
        return out

    @staticmethod
    def apply(b, move):
        path, taken = move
        nb = [row[:] for row in b]
        (r0, c0), (r1, c1) = path[0], path[-1]
        v = nb[r0][c0]
        nb[r0][c0] = ""
        for (r, c) in taken:
            nb[r][c] = ""
        promoted = False
        for (r, c) in path[1:]:
            if (v == "w" and r == 0) or (v == "b" and r == 7):
                promoted = True
        nb[r1][c1] = v.upper() if promoted else v
        return nb

    @classmethod
    def evaluate(cls, b):
        s = 0.0
        for r in range(8):
            for c in range(8):
                v = b[r][c]
                if not v:
                    continue
                val = 3.2 if v.isupper() else 1.0
                if v == "b":
                    val += 0.06 * r                         # чёрные идут вниз
                elif v == "w":
                    val += 0.06 * (7 - r)
                if 2 <= c <= 5 and 2 <= r <= 5:
                    val += 0.08
                s += val if cls.side(v) == "b" else -val
        return s

    @classmethod
    def search(cls, b, color, depth, alpha, beta, force):
        ms = cls.all_moves(b, color, force)
        if not ms:
            return (-100.0 if color == "b" else 100.0), None
        if depth == 0:
            return cls.evaluate(b), None
        best = None
        random.shuffle(ms)
        ms.sort(key=lambda m: -len(m[1]))
        for m in ms:
            sc, _ = cls.search(cls.apply(b, m), "w" if color == "b" else "b", depth - 1, alpha, beta, force)
            if color == "b":
                if best is None or sc > best[0]:
                    best = (sc, m)
                alpha = max(alpha, sc)
            else:
                if best is None or sc < best[0]:
                    best = (sc, m)
                beta = min(beta, sc)
            if beta <= alpha:
                break
        return best


class Checkers(GameCard):
    KEY = "chk"
    SQ = 46

    def __init__(self, cat):
        super().__init__(cat, 420, 518)        # 2.25.2: «Ещё разок» ниже доски, с запасом
        self.b = Draughts.start()
        self.sel = None
        self.legal = []
        self.moving = None              # (piece, path, taken, t0) — шашка едет по клеткам
        self.fading = []                # [(r, c, piece, t0)] — сбитые тают
        self.busy = False

    def force(self):
        return bool(load_cfg(self.cat.settings).get("chk_force", True))

    def keep_running(self):
        return bool(self.fading) or (self.sel is not None and not self.over)      # тают сбитые / пульсируют подсказки

    def _board(self):
        c = self.game_rect
        s = self.SQ * 8
        return QRectF(c.center().x() - s / 2, c.y() + 74, s, s)

    def play_rects(self):
        return [self._board()]

    def _sq(self, r, col):
        g = self._board()
        return QRectF(g.x() + col * self.SQ, g.y() + r * self.SQ, self.SQ, self.SQ)

    def _at(self, pos):
        g = self._board()
        if not g.contains(pos):
            return None
        return int((pos.y() - g.y()) // self.SQ), int((pos.x() - g.x()) // self.SQ)

    def new_game(self):
        self.b = Draughts.start()
        self.sel = None
        self.moving = None
        self.fading = []
        self.over = False
        self.busy = False
        self.anims = []
        self.again.hide()
        self.legal = Draughts.all_moves(self.b, "w", self.force())
        if self.who_first() == "cat":
            self.status = _tr("Тимоша ходит первым…")
            self.busy = True
            QTimer.singleShot(self.cat_delay(700), self._cat_move)
        else:
            self.status = _tr("Твой ход — белые")
        self.update()

    def _my_moves_from(self, r, c):
        return [m for m in self.legal if m[0][0] == (r, c)]

    def mouseMoveEvent(self, e):
        at = self._at(self.game_position(e.position()))
        ok = False
        if at and not (self.over or self.busy or self.moving):
            r, c = at
            ok = bool(self._my_moves_from(r, c)) or (self.sel is not None and
                                                    any(m[0][-1] == (r, c) for m in self._my_moves_from(*self.sel)))
        self.setCursor(Qt.PointingHandCursor if ok else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if self.over or self.busy or self.moving or e.button() != Qt.LeftButton:
            return
        at = self._at(self.game_position(e.position()))
        if at is None:
            return
        r, c = at
        if self._my_moves_from(r, c):
            self.sel = (r, c)
            self.start_anim("sel", 0.22)
            self.sfx.play("tap", 0.6)
            return
        if self.sel is not None:
            cand = [m for m in self._my_moves_from(*self.sel) if m[0][-1] == (r, c)]
            if cand:
                m = max(cand, key=lambda m: len(m[1]))
                self.sel = None
                self._start_move(m, "w")

    def _start_move(self, m, who):
        path, taken = m
        r0, c0 = path[0]
        piece = self.b[r0][c0]
        self.b[r0][c0] = ""
        seg = 0.24
        self.moving = (piece, path, taken, time.time(), seg, m, who)
        self.start_anim("move", seg * (len(path) - 1) + 0.02)
        self.sfx.play("slide" if not taken else "tap", 0.8)

    def on_anim_done(self, a):
        if a[2] != "move" or self.moving is None:
            return
        piece, path, taken, t0, seg, m, who = self.moving
        self.moving = None
        r0, c0 = path[0]
        self.b[r0][c0] = piece
        nb = Draughts.apply(self.b, m)
        self.b = nb
        if taken:
            self.sfx.play("pop")
        if piece.islower() and self.b[path[-1][0]][path[-1][1]].isupper():
            self.start_anim("crown", 0.5, path[-1])
            if who == "w":
                self.react("shock", _tr("Ого, дамка!"), 1.8)
        if self._check_end():
            return
        if who == "w":
            self.busy = True
            self.status = _tr("Тимоша думает…")
            self.react("think", "", 1.0)
            QTimer.singleShot(int(random.uniform(450, 750)), self._cat_move)
        else:
            self.legal = Draughts.all_moves(self.b, "w", self.force())
            self.status = _tr("Твой ход") if not any(m[1] for m in self.legal) else _tr("Твой ход — надо бить!") \
                if self.force() else _tr("Твой ход")
            self.busy = False
        self.update()

    def _cat_move(self):
        if self.over or not self.isVisible():
            self.busy = False
            return
        lv = self.level()
        force = self.force()
        ms = Draughts.all_moves(self.b, "b", force)
        if not ms:
            self._check_end()
            return
        if lv == 0 and random.random() < 0.5:
            m = random.choice(ms)
        else:
            depth = (1, 3, 5)[max(0, min(2, lv))]
            res = Draughts.search(self.b, "b", depth, -1e9, 1e9, force)
            m = res[1] if res and res[1] else random.choice(ms)
        self._start_move(m, "b")

    def _check_end(self):
        wm = Draughts.all_moves(self.b, "w", self.force())
        bm = Draughts.all_moves(self.b, "b", self.force())
        self.legal = wm
        if not bm:
            self.over = True
            self.status = _tr("Победа! Ты выиграл")
            self.add_score("you")
            self.react("wary", _tr("Ты меня обыграл… Ещё партию?"), 2.6)
            self.sfx.play("win")
        elif not wm:
            self.over = True
            self.status = _tr("Тимоша выиграл")
            self.add_score("cat")
            self.react("laugh", _tr("Мяу! Мои шашки победили!"), 2.6)
            self.sfx.play("lose")
        if self.over:
            QTimer.singleShot(600, self.again.show)
        return self.over

    def _piece(self, p, ctr, v, pal, scale=1.0, alpha=1.0, lift=0.0):
        r = self.SQ * 0.36 * scale
        c = QPointF(ctr.x(), ctr.y() - lift)
        mine = Draughts.side(v) == "w"
        p.save()
        p.setOpacity(p.opacity() * alpha)
        circ = QPainterPath()
        circ.addEllipse(c, r, r)
        if pal["neon"]:
            p.setPen(Qt.NoPen)
            p.setBrush(pal["p1b"] if mine else pal["p2b"])
            p.drawPath(circ)
            p.setBrush(Qt.NoBrush)
            neon_stroke(p, circ, pal["p1"] if mine else pal["p2"], 1.8)
        else:
            if lift > 0.5:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 40))
                p.drawEllipse(QPointF(ctr.x(), ctr.y() + 2), r, r * 0.9)
            p.setPen(Qt.NoPen)
            p.setBrush(pal["p1b"] if mine else pal["p2b"])
            p.drawEllipse(QPointF(c.x(), c.y() + r * 0.12), r, r)
            g = QRadialGradient(QPointF(c.x() - r * 0.3, c.y() - r * 0.35), r * 1.4)
            base = pal["p1"] if mine else pal["p2"]
            g.setColorAt(0, base.lighter(118))
            g.setColorAt(1, base)
            p.setBrush(QBrush(g))
            p.drawEllipse(c, r, r)
            p.setPen(QPen(qc("#ffffff", 0.35), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, r * 0.72, r * 0.72)
        if v.isupper():                                # дамка — корона
            k = r * 0.95
            crown = QPainterPath()
            crown.moveTo(c.x() - k * 0.55, c.y() + k * 0.3)
            crown.lineTo(c.x() - k * 0.62, c.y() - k * 0.25)
            crown.lineTo(c.x() - k * 0.28, c.y() + k * 0.02)
            crown.lineTo(c.x(), c.y() - k * 0.42)
            crown.lineTo(c.x() + k * 0.28, c.y() + k * 0.02)
            crown.lineTo(c.x() + k * 0.62, c.y() - k * 0.25)
            crown.lineTo(c.x() + k * 0.55, c.y() + k * 0.3)
            crown.closeSubpath()
            cc = qc("#fff3c4") if not pal["neon"] else (pal["p1"] if mine else pal["p2"])
            if pal["neon"]:
                p.setBrush(Qt.NoBrush); neon_stroke(p, crown, cc, 1.2)
            else:
                p.setPen(QPen(qc("#000000", 0.18), 1)); p.setBrush(cc); p.drawPath(crown)
        elif not mine:                                 # шашки Тимоши — с лапкой
            paw = paw_path(c, r * 1.05)
            if pal["neon"]:
                p.setBrush(Qt.NoBrush); neon_stroke(p, paw, pal["p2"], 1.0)
            else:
                p.setPen(Qt.NoPen); p.setBrush(qc("#ffffff", 0.85)); p.drawPath(paw)
        p.restore()

    def paint_game(self, p, c, pal, now):
        g = self._board()
        frame = QPainterPath()
        frame.addRoundedRect(g.adjusted(-4, -4, 4, 4), pal["rad"] * 0.6 + 4, pal["rad"] * 0.6 + 4)
        p.setPen(QPen(pal["board_edge"], 2 if not pal["neon"] else 1.4))
        p.setBrush(Qt.NoBrush)
        if pal["neon"]:
            neon_stroke(p, frame, pal["board_edge"], 1.4)
        else:
            p.drawPath(frame)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(g, pal["rad"] * 0.6, pal["rad"] * 0.6)
        p.setClipPath(clip)
        p.setPen(Qt.NoPen)
        for r in range(8):
            for col in range(8):
                p.setBrush(pal["dark"] if (r + col) % 2 else pal["light"])
                p.drawRect(self._sq(r, col))
        p.restore()
        # подсказки ходов выбранной шашки — ровные пульсирующие точки
        sel_k = 1.0
        sa = self.anim_of("sel")
        if sa:
            sel_k = ease(self.prog(sa[0], now))
        if self.sel is not None and not self.moving:
            targets = {m[0][-1] for m in self._my_moves_from(*self.sel)}
            pulse = 0.85 + 0.15 * math.sin(now * 5.0)
            for (r, col) in targets:
                ctr = self._sq(r, col).center()
                rr = self.SQ * 0.12 * pulse * sel_k
                dot = QPainterPath(); dot.addEllipse(ctr, rr, rr)
                if pal["neon"]:
                    p.setBrush(qc(pal["dot"], 0.25)); p.setPen(Qt.NoPen); p.drawPath(dot)
                    p.setBrush(Qt.NoBrush); neon_stroke(p, dot, pal["dot"], 1.0)
                else:
                    p.setPen(Qt.NoPen); p.setBrush(qc(pal["dot"], 0.6)); p.drawPath(dot)
        # шашки
        crowns = {a[3]: self.prog(a, now) for a in self.anim_of("crown")}
        if self.moving:                                # сбиваемые по ходу шашки начинают таять
            piece, path, taken, t0, seg, m, who = self.moving
            passed = int((now - t0) / seg + 0.5)
            for (r, col) in taken[:passed]:
                if self.b[r][col] and not any((f[0], f[1]) == (r, col) for f in self.fading):
                    self.fading.append((r, col, self.b[r][col], now))
        gone = {(f[0], f[1]) for f in self.fading}
        for r in range(8):
            for col in range(8):
                v = self.b[r][col]
                if not v:
                    continue
                if (r, col) in gone:
                    continue
                ctr = self._sq(r, col).center()
                if self.sel == (r, col):
                    lift = 3.0 * sel_k
                    self._piece(p, ctr, v, pal, lift=lift)
                    ring = QPainterPath()
                    rr = self.SQ * 0.36 + 5
                    ring.addEllipse(QPointF(ctr.x(), ctr.y() - lift), rr, rr)       # ровное кольцо вокруг шашки
                    p.setBrush(Qt.NoBrush)
                    if pal["neon"]:
                        neon_stroke(p, ring, pal["aim"], 1.6)
                    else:
                        p.setPen(QPen(pal["aim"], 2.4)); p.drawPath(ring)
                    continue
                sc = 1.0
                if (r, col) in crowns:
                    sc = 1.0 + 0.18 * math.sin(math.pi * crowns[(r, col)])
                self._piece(p, ctr, v, pal, scale=sc)
        # сбитые шашки тают
        keep = []
        for (r, col, v, t0) in self.fading:
            if not v:
                continue
            u = (now - t0) / 0.35
            if u < 1.0:
                keep.append((r, col, v, t0))
                if u > 0:
                    self._piece(p, self._sq(r, col).center(), v, pal, scale=1.0 - 0.4 * ease(u), alpha=1.0 - ease(u))
        self.fading = keep
        # едущая шашка
        if self.moving:
            piece, path, taken, t0, seg, m, who = self.moving
            u = (now - t0) / seg
            i = min(len(path) - 2, int(u))
            k = ease_io(u - i) if u < len(path) - 1 else 1.0
            a, b2 = self._sq(*path[i]).center(), self._sq(*path[i + 1]).center()
            pos = QPointF(a.x() + (b2.x() - a.x()) * k, a.y() + (b2.y() - a.y()) * k)
            hop = math.sin(math.pi * k) * (7.0 if taken else 3.0)
            self._piece(p, pos, piece, pal, lift=hop)


# ===================================================================
# Морской бой
FLEET = (4, 3, 3, 2, 2, 2, 1, 1, 1, 1)


def place_fleet(rng=random):
    """Расстановка: корабли не касаются друг друга даже углами. Возвращает список кораблей (наборы клеток)."""
    for _ in range(400):
        occ = set()
        ships = []
        ok = True
        for n in FLEET:
            for _ in range(300):
                hor = rng.random() < 0.5
                r = rng.randrange(10 if hor else 11 - n)
                c = rng.randrange(11 - n if hor else 10)
                cells = [(r, c + i) if hor else (r + i, c) for i in range(n)]
                if any((rr + dr, cc + dc) in occ for rr, cc in cells for dr in (-1, 0, 1) for dc in (-1, 0, 1)):
                    continue
                ships.append(set(cells))
                occ |= set(cells)
                break
            else:
                ok = False
                break
        if ok:
            return ships
    return []


def ship_shape(ship):
    """Корабль → (ряд, столбец первой клетки, длина, горизонтальный ли)."""
    cells = sorted(ship)
    r0, c0 = cells[0]
    return r0, c0, len(cells), len(cells) == 1 or cells[1][0] == r0


def ship_cells(r0, c0, n, hor):
    return {(r0, c0 + i) if hor else (r0 + i, c0) for i in range(n)}


def ship_fits(cells, others):
    """Влезает в поле и не касается других кораблей даже углами."""
    if any(not (0 <= r < 10 and 0 <= c < 10) for r, c in cells):
        return False
    busy = set()
    for s in others:
        busy |= s
    return not any((r + dr, c + dc) in busy for r, c in cells for dr in (-1, 0, 1) for dc in (-1, 0, 1))


class SeaAI:
    """Как стреляет Тимоша: наугад (легко), «добивание» (нормально), шахматка + плотность (сложно)."""

    def __init__(self, level):
        self.level = level
        self.shots = set()
        self.hits = []                  # попадания по ещё не потопленному кораблю

    def pick(self, sunk_cells, remaining=FLEET):
        free = [(r, c) for r in range(10) for c in range(10) if (r, c) not in self.shots]
        if not free:
            return None
        if self.level == 0 and random.random() < 0.6:
            return random.choice(free)
        if self.hits:                                   # добиваем
            cand = []
            if len(self.hits) >= 2:
                rs = {h[0] for h in self.hits}
                cs = {h[1] for h in self.hits}
                if len(rs) == 1:
                    r = next(iter(rs))
                    cand = [(r, min(cs) - 1), (r, max(cs) + 1)]
                elif len(cs) == 1:
                    c = next(iter(cs))
                    cand = [(min(rs) - 1, c), (max(rs) + 1, c)]
            if not cand:
                cand = [(h[0] + dr, h[1] + dc) for h in self.hits for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            cand = [x for x in cand if 0 <= x[0] < 10 and 0 <= x[1] < 10 and x not in self.shots and x not in sunk_cells]
            if cand:
                return random.choice(cand)
        if self.level >= 2:                             # сложно — где корабль вероятнее всего (по оставшимся кораблям)
            blocked = self.shots | set(sunk_cells)
            heat = {}
            for n in remaining:
                for r in range(10):
                    for c in range(10):
                        for hor in (True, False):
                            cells = [(r, c + i) if hor else (r + i, c) for i in range(n)]
                            if cells[-1][0] > 9 or cells[-1][1] > 9 or any(x in blocked for x in cells):
                                continue
                            for x in cells:
                                heat[x] = heat.get(x, 0) + 1
            if heat:
                top = max(heat.values())
                return random.choice([x for x, v in heat.items() if v == top])
        free = [x for x in free if x not in sunk_cells]
        return random.choice(free) if free else None


class Battleship(GameCard):
    KEY = "sea"
    C = 23

    def __init__(self, cat):
        super().__init__(cat, 600, 410)
        self.my_ships, self.cat_ships = [], []
        self.my_shots, self.cat_shots = {}, {}         # (r,c) → "hit"/"miss"
        self.aim = None
        self.busy = False
        self.ai = SeaAI(1)
        self.phase = "place"            # 2.25.1: сначала расстановка, бой — после «В бой!»
        self.grab = None                # перетаскиваемый корабль
        self.ghost = None               # (клетки, влезает ли) — куда он встанет
        self.hover_ship = None
        self.b_shuffle = PillButton(_tr("Перемешать"), "dice", parent=self)
        self.b_shuffle.setFixedSize(150, 38)
        self.b_shuffle.clicked.connect(self._shuffle)
        self.b_go = PillButton(_tr("В бой!"), "play", primary=True, parent=self)
        self.b_go.setFixedSize(150, 38)
        self.b_go.clicked.connect(self._battle)
        c = QRectF(12, 8, self.CW, self.CH)
        self.b_shuffle.move(int(c.right() - 20 - 150 - 160), int(c.bottom() - 54))
        self.b_go.move(int(c.right() - 20 - 150), int(c.bottom() - 54))

    def _grid(self, who):
        c = self.game_rect
        s = self.C * 10
        gap = 34
        x = c.center().x() - s - gap / 2 if who == "me" else c.center().x() + gap / 2
        return QRectF(x, c.y() + 96, s, s)

    def play_rects(self):
        return [self._grid("me"), self._grid("cat")]

    def pin_active(self, pos):
        return self.grab is not None or super().pin_active(pos)     # корабль «в руке» — окно не тянем

    def _cell(self, who, r, col):
        g = self._grid(who)
        return QRectF(g.x() + col * self.C, g.y() + r * self.C, self.C, self.C)

    def _at(self, pos, who="cat"):
        g = self._grid(who)
        if not g.contains(pos):
            return None
        return int((pos.y() - g.y()) // self.C), int((pos.x() - g.x()) // self.C)

    def _ship_idx(self, cell):
        return next((i for i, s in enumerate(self.my_ships) if cell in s), None)

    def _shuffle(self):
        if self.phase != "place":
            return
        self.grab = self.ghost = None
        self.my_ships = place_fleet()
        self.start_anim("ships", 0.35)
        self.sfx.play("tap", 0.6)
        self.update()

    def new_game(self):
        if len(self.my_ships) != len(FLEET):            # прошлую расстановку игрока оставляем — её можно поправить
            self.my_ships = place_fleet()
        self.cat_ships = place_fleet()
        self.my_shots, self.cat_shots = {}, {}
        self.over = False
        self.busy = False
        self.anims = []
        self.aim = None
        self.grab = self.ghost = self.hover_ship = None
        self.phase = "place"
        self.again.hide()
        self.b_shuffle.show()
        self.b_go.show()
        self.ai = SeaAI(self.level())
        self.status = _tr("Расставь корабли")
        self.start_anim("ships", 0.35)
        self.update()

    def _battle(self):
        """«В бой!» — расстановка закончена, теперь стреляем (Тимоша — только после этого)."""
        if self.phase != "place":
            return
        self.phase = "battle"
        self.grab = self.ghost = self.hover_ship = None
        self.b_shuffle.hide()
        self.b_go.hide()
        self.setCursor(Qt.ArrowCursor)
        self.start_anim("fog", 0.45)
        self.sfx.play("slide", 0.6)
        if self.who_first() == "cat":
            self.status = _tr("Тимоша стреляет первым…")
            self.busy = True
            QTimer.singleShot(1200, self._cat_shot)
        else:
            self.status = _tr("Стреляй по полю Тимоши")
        self.update()

    # ---------- расстановка: перетащить, клик — повернуть ----------
    def _rotate(self, idx, pivot):
        r0, c0, n, hor = ship_shape(self.my_ships[idx])
        others = [x for i, x in enumerate(self.my_ships) if i != idx]
        if n == 1:
            self.start_anim("turn", 0.3, idx)
            return
        cur = (pivot[1] - c0) if hor else (pivot[0] - r0)
        for i in sorted(range(n), key=lambda i: abs(i - cur)):     # клетка под курсором остаётся на месте
            a = (pivot[0] - i, pivot[1]) if hor else (pivot[0], pivot[1] - i)
            cells = ship_cells(a[0], a[1], n, not hor)
            if ship_fits(cells, others):
                self.my_ships[idx] = cells
                self.start_anim("turn", 0.32, idx)
                self.sfx.play("tap", 0.7)
                return
        self.start_anim("nope", 0.38, idx)

    def _ghost_at(self, pos):
        g = self.grab
        r0, c0, n, hor = g["n_shape"]
        gg = self._grid("me")
        # клетка, где будет первая клетка корабля (по центру первой клетки «летящего» корабля)
        x = pos.x() - g["px"] + self.C / 2
        y = pos.y() - g["py"] + self.C / 2
        r, c = int(math.floor((y - gg.y()) / self.C)), int(math.floor((x - gg.x()) / self.C))
        cells = ship_cells(r, c, n, hor)
        others = [x for i, x in enumerate(self.my_ships) if i != g["idx"]]
        return cells, ship_fits(cells, others)

    def _start_grab(self, idx, pos):
        r0, c0, n, hor = ship_shape(self.my_ships[idx])
        cell0 = self._cell("me", r0, c0)
        self.grab = {"idx": idx, "press": QPointF(pos), "pos": QPointF(pos), "moved": False,
                     "px": pos.x() - cell0.x(), "py": pos.y() - cell0.y(), "n_shape": (r0, c0, n, hor)}

    def _flip_grab(self):
        """ПКМ во время перетаскивания — повернуть «летящий» корабль вокруг курсора."""
        g = self.grab
        r0, c0, n, hor = g["n_shape"]
        along = g["px"] if hor else g["py"]
        across = g["py"] if hor else g["px"]
        if hor:
            g["px"], g["py"] = across, along
        else:
            g["px"], g["py"] = along, across
        g["n_shape"] = (r0, c0, n, not hor)
        self.ghost = self._ghost_at(g["pos"])
        self.sfx.play("tap", 0.5)
        self.update()

    def mousePressEvent(self, e):
        if self.phase != "place" or self.over:
            return super().mousePressEvent(e)
        pos = self.game_position(e.position())
        if self.grab is not None:
            if e.button() == Qt.RightButton:
                self._flip_grab()
            return
        at = self._at(pos, "me")
        idx = self._ship_idx(at) if at is not None else None
        if idx is None:
            return super().mousePressEvent(e)
        if e.button() == Qt.LeftButton:
            self._start_grab(idx, pos)
        elif e.button() == Qt.RightButton:
            self._rotate(idx, at)
        self.update()

    def _ship_at(self, ships, cell):
        return next((s for s in ships if cell in s), None)

    def _sunk(self, ships, shots, ship):
        return all(shots.get(x) == "hit" for x in ship)

    def _ring(self, ship):
        return {(r + dr, c + dc) for r, c in ship for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                if 0 <= r + dr < 10 and 0 <= c + dc < 10} - set(ship)

    def mouseMoveEvent(self, e):
        if self.phase == "place":
            pos = self.game_position(e.position())
            g = self.grab
            if g is not None:
                g["pos"] = QPointF(pos)
                if not g["moved"] and (abs(pos.x() - g["press"].x()) + abs(pos.y() - g["press"].y())) > 4:
                    g["moved"] = True
                    self.sfx.play("slide", 0.4)
                if g["moved"]:
                    self.ghost = self._ghost_at(pos)
                    self.setCursor(Qt.ClosedHandCursor)
                    self.update()
                return
            at = self._at(pos, "me")
            idx = self._ship_idx(at) if at is not None else None
            if idx != self.hover_ship:
                self.hover_ship = idx
                self.update()
            self.setCursor(Qt.OpenHandCursor if idx is not None else Qt.ArrowCursor)
            return
        at = self._at(self.game_position(e.position()))
        if at is not None and (at in self.my_shots or self.busy or self.over):
            at = None
        if at != self.aim:
            self.aim = at
            if at is not None:
                self.start_anim("aim", 0.16)
            self.update()
        self.setCursor(Qt.PointingHandCursor if at is not None else Qt.ArrowCursor)

    def leaveEvent(self, e):
        self.aim = None
        if self.grab is None:
            self.hover_ship = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self.phase == "place":
            g = self.grab
            if g is None or e.button() != Qt.LeftButton:
                return
            self.grab = None
            idx = g["idx"]
            if g["moved"]:
                cells, ok = self.ghost or (None, False)
                if ok:
                    self.my_ships[idx] = cells
                    self.start_anim("turn", 0.3, idx)
                    self.sfx.play("paw", 0.8)
                else:                                   # не влезает — плавно возвращается на место
                    self.start_anim("home", 0.32, (idx, QPointF(g["pos"].x() - g["px"], g["pos"].y() - g["py"]),
                                                   g["n_shape"][3]))
            else:
                at = self._at(self.game_position(e.position()), "me")
                if at is not None and self._ship_idx(at) == idx:
                    self._rotate(idx, at)
            self.ghost = None
            self.setCursor(Qt.OpenHandCursor)
            self.update()
            return
        if self.over or self.busy or e.button() != Qt.LeftButton:
            return
        at = self._at(self.game_position(e.position()))
        if at is None or at in self.my_shots:
            return
        ship = self._ship_at(self.cat_ships, at)
        if ship:
            self.my_shots[at] = "hit"
            self.start_anim("boom", 0.7, ("cat",) + at)
            self.sfx.play("boom")
            if self._sunk(self.cat_ships, self.my_shots, ship):
                for x in self._ring(ship):
                    if x not in self.my_shots:
                        self.my_shots[x] = "miss"
                        self.start_anim("miss", 0.5, ("cat",) + x, delay=0.25)
                self.start_anim("sunk", 0.6, ("cat", tuple(sorted(ship))), delay=0.2)
                left = sum(1 for s in self.cat_ships if not self._sunk(self.cat_ships, self.my_shots, s))
                if left == 0:
                    return self._end("you")
                self.status = _tr("Потоплен! Стреляй ещё")
                self.react("sad", random.choice([_tr("Ай! Мой кораблик с рыбкой…"), _tr("Ну держись!")]), 2.0)
            else:
                self.status = _tr("Попал! Стреляй ещё")
                self.react("shock", "", 1.0)
        else:
            self.my_shots[at] = "miss"
            self.start_anim("miss", 0.5, ("cat",) + at)
            self.sfx.play("splash")
            self.busy = True
            self.status = _tr("Мимо. Стреляет Тимоша…")
            QTimer.singleShot(int(random.uniform(700, 1000)), self._cat_shot)
        self.aim = None
        self.update()

    def _cat_shot(self):
        if self.over or not self.isVisible():
            self.busy = False
            return
        sunk_cells = set()
        for s in self.my_ships:
            if self._sunk(self.my_ships, self.cat_shots, s):
                sunk_cells |= self._ring(s)
        remaining = [len(s) for s in self.my_ships if not self._sunk(None, self.cat_shots, s)]
        at = self.ai.pick(sunk_cells, remaining)
        if at is None:
            self.busy = False
            return
        self.ai.shots.add(at)
        ship = self._ship_at(self.my_ships, at)
        if ship:
            self.cat_shots[at] = "hit"
            self.ai.hits.append(at)
            self.start_anim("boom", 0.7, ("me",) + at)
            self.sfx.play("boom", 0.8)
            if self._sunk(self.my_ships, self.cat_shots, ship):
                self.ai.hits = [h for h in self.ai.hits if h not in ship]
                for x in self._ring(ship):
                    self.ai.shots.add(x)
                    if x not in self.cat_shots:
                        self.cat_shots[x] = "miss"
                        self.start_anim("miss", 0.5, ("me",) + x, delay=0.25)
                self.start_anim("sunk", 0.6, ("me", tuple(sorted(ship))), delay=0.2)
                if all(self._sunk(self.my_ships, self.cat_shots, s) for s in self.my_ships):
                    return self._end("cat")
                self.react("happy", random.choice([_tr("Потопил! Мур!"), _tr("Ещё один!")]), 1.6)
            QTimer.singleShot(int(random.uniform(750, 1050)), self._cat_shot)
            self.status = _tr("Тимоша попал! Стреляет ещё…")
        else:
            self.cat_shots[at] = "miss"
            self.start_anim("miss", 0.5, ("me",) + at)
            self.sfx.play("splash", 0.7)
            self.busy = False
            self.status = _tr("Тимоша промахнулся. Твой выстрел!")
        self.update()

    def _end(self, who):
        self.over = True
        self.busy = False
        if who == "you":
            self.status = _tr("Победа! Весь флот Тимоши на дне")
            self.add_score("you")
            self.react("wary", _tr("Мои кораблики… Реванш!"), 2.6)
            self.sfx.play("win")
        else:
            self.status = _tr("Тимоша выиграл")
            self.add_score("cat")
            self.react("laugh", _tr("Мяу! Мой флот победил!"), 2.6)
            self.sfx.play("lose")
        QTimer.singleShot(800, self.again.show)
        self.update()

    def paint_game(self, p, c, pal, now):
        f = font(13, QFont.Bold)
        p.setFont(f)
        p.setPen(ui.INK if not pal["neon"] else pal["text"])
        for who, lab in (("me", _tr("Игрок")), ("cat", _tr("Тимоша"))):
            g = self._grid(who)
            p.drawText(QRectF(g.x(), g.y() - 26, g.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, lab)
            left = sum(1 for s in (self.my_ships if who == "me" else self.cat_ships)
                       if not self._sunk(None, self.cat_shots if who == "me" else self.my_shots, s))
            p.save()
            p.setFont(font(12, QFont.DemiBold))
            p.setPen(ui.MUTED if not pal["neon"] else pal["sub"])
            p.drawText(QRectF(g.x(), g.y() - 26, g.width(), 20), Qt.AlignRight | Qt.AlignVCenter,
                       _tr("кораблей: {n}").format(n=left))
            p.restore()
            self._paint_grid(p, who, pal, now)

    def _paint_grid(self, p, who, pal, now):
        g = self._grid(who)
        frame = QPainterPath()
        frame.addRoundedRect(g.adjusted(-5, -5, 5, 5), 12 if not pal["neon"] else 6, 12 if not pal["neon"] else 6)
        p.setPen(Qt.NoPen)
        p.setBrush(pal["water"])
        p.drawPath(frame)
        if pal["neon"]:
            p.setBrush(Qt.NoBrush)
            neon_stroke(p, frame, pal["board_edge"], 1.2)
        shots = self.cat_shots if who == "me" else self.my_shots
        ships = self.my_ships if who == "me" else self.cat_ships
        boom = {a[3][1:]: self.prog(a, now) for a in self.anim_of("boom") if a[3][0] == who}
        miss = {a[3][1:]: self.prog(a, now) for a in self.anim_of("miss") if a[3][0] == who and now >= a[0]}
        sa = self.anim_of("ships")
        ship_k = ease(self.prog(sa[0], now)) if sa else 1.0
        sunk_cells = set()
        for s in ships:
            if self._sunk(None, shots, s):
                sunk_cells |= s
        rad = 5 if not pal["neon"] else 3
        placing = who == "me" and self.phase == "place"
        owner = {x: i for i, s in enumerate(ships) for x in s} if placing else {}
        fx = {}                                          # корабль → (масштаб, сдвиг, прозрачность) при расстановке
        if placing:
            for a in self.anim_of("turn"):
                u = self.prog(a, now)
                fx[a[3]] = (1.0 + 0.16 * math.sin(math.pi * u), 0.0, 1.0)
            for a in self.anim_of("nope"):
                u = self.prog(a, now)
                fx[a[3]] = (1.0, math.sin(u * math.pi * 6) * 4.0 * (1 - u), 1.0)
            for a in self.anim_of("home"):
                fx[a[3][0]] = (1.0, 0.0, 0.0)            # летит на место — рисуется ниже
            gb = self.grab
            if gb is not None and gb["moved"]:
                fx[gb["idx"]] = (1.0, 0.0, 0.22)
        for r in range(10):
            for col in range(10):
                cell = self._cell(who, r, col).adjusted(1.2, 1.2, -1.2, -1.2)
                st = shots.get((r, col))
                fog = who == "cat" and st is None
                p.setPen(Qt.NoPen)
                p.setBrush(pal["fog"] if fog else pal["water2"])
                p.drawRoundedRect(cell, rad, rad)
                is_ship = (who == "me" or (r, col) in sunk_cells) and self._ship_at(ships, (r, col)) is not None
                if is_ship:
                    sh = cell.adjusted(1, 1, -1, -1)
                    k, dx, al = 1.0, 0.0, 1.0
                    oi = owner.get((r, col))
                    if oi is not None and oi in fx:
                        k, dx, al = fx[oi]
                    if who == "me" and sa:
                        k *= ship_k
                    if k != 1.0 or dx:
                        sh = QRectF(sh.center().x() - sh.width() * k / 2 + dx, sh.center().y() - sh.height() * k / 2,
                                    sh.width() * k, sh.height() * k)
                    if al > 0.01:
                        p.save()
                        p.setOpacity(al)
                        if pal["neon"]:
                            p.setBrush(pal["ship"])
                            p.setPen(QPen(pal["ship_edge"], 1.2))
                        else:
                            p.setBrush(pal["ship"] if (r, col) not in sunk_cells else qc(pal["hit"], 0.35))
                            p.setPen(QPen(pal["ship_edge"], 1.0))
                        if placing and oi == self.hover_ship and self.grab is None:
                            p.setPen(QPen(pal["aim"], 1.8))          # под курсором — можно взять
                        p.drawRoundedRect(sh, rad - 1, rad - 1)
                        p.restore()
                if st == "hit":
                    u = boom.get((r, col), 1.0)
                    self._hit_mark(p, cell, pal, u, who)
                elif st == "miss":
                    u = miss.get((r, col), 1.0 if (r, col) not in miss else 0.0)
                    self._miss_mark(p, cell, pal, u)
        if placing:
            self._paint_placing(p, pal, now, rad)
        if who == "cat":
            fa = self.anim_of("fog")
            veil = 1.0 if self.phase == "place" else ((1.0 - ease(self.prog(fa[0], now))) if fa else 0.0)
            if veil > 0.01:
                self._paint_place_hint(p, g, pal, veil)
        if who == "cat" and self.aim is not None:
            aa = self.anim_of("aim")
            k = ease(self.prog(aa[0], now)) if aa else 1.0
            cell = self._cell("cat", *self.aim).adjusted(1.2, 1.2, -1.2, -1.2)
            ring = QPainterPath()
            grow = 4 * (1 - k)
            ring.addRoundedRect(cell.adjusted(-grow, -grow, grow, grow), rad, rad)
            p.setBrush(qc(pal["aim"], 0.22 * k))
            if pal["neon"]:
                p.setPen(Qt.NoPen); p.drawPath(ring)
                p.setBrush(Qt.NoBrush); neon_stroke(p, ring, qc(pal["aim"], k), 1.4)
            else:
                p.setPen(QPen(qc(pal["aim"], k), 2.0)); p.drawPath(ring)
        # потопленный корабль — плавная обводка
        for a in self.anim_of("sunk"):
            if a[3][0] != who or now < a[0]:
                continue
            u = self.prog(a, now)
            cells = a[3][1]
            rs = [x[0] for x in cells]; cs = [x[1] for x in cells]
            r0 = self._cell(who, min(rs), min(cs)); r1 = self._cell(who, max(rs), max(cs))
            box = QRectF(r0.topLeft(), r1.bottomRight()).adjusted(-2, -2, 2, 2)
            path = QPainterPath(); path.addRoundedRect(box, rad + 2, rad + 2)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(qc(pal["hit"], math.sin(math.pi * u)), 2.4))
            p.drawPath(path)

    def _ship_rects(self, tl, n, hor, k=1.0):
        out = []
        for i in range(n):
            x = tl.x() + (i * self.C if hor else 0)
            y = tl.y() + (0 if hor else i * self.C)
            cell = QRectF(x, y, self.C, self.C).adjusted(2.2, 2.2, -2.2, -2.2)
            if k != 1.0:
                cell = QRectF(cell.center().x() - cell.width() * k / 2, cell.center().y() - cell.height() * k / 2,
                              cell.width() * k, cell.height() * k)
            out.append(cell)
        return out

    def _draw_ship_cells(self, p, rects, pal, rad, lifted=False, alpha=1.0):
        p.save()
        p.setOpacity(alpha)
        if lifted:                                       # «в руке» — мягкая тень снизу
            p.setPen(Qt.NoPen)
            p.setBrush(qc("#000000", 0.18))
            for c in rects:
                p.drawRoundedRect(c.translated(0, 4), rad, rad)
        p.setBrush(pal["ship"])
        p.setPen(QPen(pal["ship_edge"], 1.2 if pal["neon"] else 1.0))
        for c in rects:
            p.drawRoundedRect(c, rad - 1, rad - 1)
        p.restore()

    def _paint_placing(self, p, pal, now, rad):
        """Расстановка: куда встанет корабль (подсветка клеток), сам корабль — под курсором."""
        if self.ghost is not None and self.grab is not None and self.grab["moved"]:
            cells, ok = self.ghost
            col = pal["aim"] if ok else pal["hit"]
            for r, c in cells:
                if 0 <= r < 10 and 0 <= c < 10:
                    cr = self._cell("me", r, c).adjusted(1.2, 1.2, -1.2, -1.2)
                    p.setBrush(qc(col, 0.28))
                    p.setPen(QPen(qc(col, 0.85), 1.6))
                    p.drawRoundedRect(cr, rad, rad)
        for a in self.anim_of("home"):                   # не влезло — плавно возвращается на место
            idx, tl0, hor0 = a[3]
            if idx >= len(self.my_ships):
                continue
            u = ease_io(self.prog(a, now))
            r0, c0, n, hor = ship_shape(self.my_ships[idx])
            src = self._ship_rects(tl0, n, hor0)
            dst = [self._cell("me", *((r0, c0 + i) if hor else (r0 + i, c0))).adjusted(2.2, 2.2, -2.2, -2.2) for i in range(n)]
            rects = [QRectF(sa.x() + (db.x() - sa.x()) * u, sa.y() + (db.y() - sa.y()) * u, sa.width(), sa.height())
                     for sa, db in zip(src, dst)]
            self._draw_ship_cells(p, rects, pal, rad, lifted=u < 0.9)
        g = self.grab
        if g is not None and g["moved"]:
            r0, c0, n, hor = g["n_shape"]
            tl = QPointF(g["pos"].x() - g["px"], g["pos"].y() - g["py"])
            self._draw_ship_cells(p, self._ship_rects(tl, n, hor, 1.06), pal, rad, lifted=True, alpha=0.95)

    def _paint_place_hint(self, p, g, pal, a):
        """Поле Тимоши, пока игрок расставляет корабли: мягкая вуаль и подсказка."""
        frame = QPainterPath()
        frame.addRoundedRect(g.adjusted(-5, -5, 5, 5), 12 if not pal["neon"] else 6, 12 if not pal["neon"] else 6)
        p.save()
        p.setOpacity(a)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(3, 14, 20, 210) if pal["neon"] else qc(pal["water"], 0.72))   # неон — тёмная вуаль, не слепит
        p.drawPath(frame)
        if pal["neon"]:
            neon_stroke(p, frame, pal["sub"], 1.0)
        p.setPen(ui.INK if not pal["neon"] else pal["text"])
        p.setFont(font(14, QFont.Bold))
        p.drawText(QRectF(g.x(), g.center().y() - 40, g.width(), 24), Qt.AlignCenter, _tr("Расставь свои корабли"))
        p.setFont(font(12, QFont.DemiBold))
        p.setPen(ui.MUTED if not pal["neon"] else pal["sub"])
        p.drawText(QRectF(g.x() + 8, g.center().y() - 12, g.width() - 16, 20), Qt.AlignCenter, _tr("тащи мышкой на своём поле"))
        p.drawText(QRectF(g.x() + 8, g.center().y() + 8, g.width() - 16, 20), Qt.AlignCenter, _tr("клик или ПКМ — повернуть"))
        p.drawText(QRectF(g.x() + 8, g.center().y() + 28, g.width() - 16, 20), Qt.AlignCenter, _tr("готов — жми «В бой!»"))
        p.restore()

    def _miss_mark(self, p, cell, pal, u):
        """Промах: всплеск — кольцо расходится и гаснет, в центре остаётся ровная точка."""
        c = cell.center()
        if u < 1.0:
            rr = cell.width() * (0.18 + 0.42 * ease(u))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(qc(pal["miss"], 0.8 * (1 - u)), 1.6))
            p.drawEllipse(c, rr, rr)
        k = back(min(1.0, u * 1.6), 1.6)
        rd = cell.width() * 0.14 * k
        if rd > 0.2:
            if pal["neon"]:
                dot = QPainterPath(); dot.addEllipse(c, rd, rd)
                p.setBrush(Qt.NoBrush); neon_stroke(p, dot, pal["miss"], 1.0)
            else:
                p.setPen(Qt.NoPen); p.setBrush(qc(pal["miss"], 0.9)); p.drawEllipse(c, rd, rd)

    def _hit_mark(self, p, cell, pal, u, who):
        """Попадание: вспышка, разлетаются искры, остаётся метка (лапка Тимоши на поле игрока, крестик — у Тимоши)."""
        c = cell.center()
        b0, b1, b2 = pal["boom"]
        if u < 1.0:
            fl = 1.0 - u
            g = QRadialGradient(c, cell.width() * (0.6 + 1.4 * ease(u)))
            g.setColorAt(0, qc(b0, 0.95 * fl)); g.setColorAt(0.4, qc(b1, 0.6 * fl)); g.setColorAt(1, qc(b2, 0.0))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(g))
            p.drawEllipse(c, cell.width() * (0.6 + 1.4 * ease(u)), cell.width() * (0.6 + 1.4 * ease(u)))
            p.setPen(QPen(qc(b1, 0.9 * fl), 1.6, Qt.SolidLine, Qt.RoundCap))
            for i in range(8):
                a = i * math.pi / 4 + 0.3
                d0, d1 = cell.width() * (0.3 + 0.7 * ease(u)), cell.width() * (0.45 + 1.0 * ease(u))
                p.drawLine(QPointF(c.x() + math.cos(a) * d0, c.y() + math.sin(a) * d0),
                           QPointF(c.x() + math.cos(a) * d1, c.y() + math.sin(a) * d1))
        k = back(min(1.0, max(0.0, (u - 0.15) / 0.5)), 1.5)
        if k <= 0.01:
            return
        if who == "me":
            pp = paw_path(c, cell.width() * 0.62 * k)
            if pal["neon"]:
                p.setBrush(Qt.NoBrush); neon_stroke(p, pp, pal["hit"], 1.0)
            else:
                p.setPen(Qt.NoPen); p.setBrush(pal["hit"]); p.drawPath(pp)
        else:
            draw_x(p, c, cell.width() * 0.42 * k, pal["hit"], 1.0, pal["neon"], w=max(2.0, cell.width() * 0.12))


# ===================================================================
# «Поймай мышку» — прямо на рабочем столе
class MouseHunt(QWidget):
    """Прозрачный слой на весь экран: по нему бегает игрушечная мышка, клик по ней — +1.
    Сверху — плашка в стиле Тимоши: время, счёт, рекорд, «Стоп». Окна под слоем видны, но не нажимаются."""

    def __init__(self, cat):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.cat = cat
        self.sfx = cat.games_sfx
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.setMouseTracking(True)
        self.running = False
        self.f_hud = font(15, QFont.Bold)
        self.f_small = font(12, QFont.DemiBold)
        self.pops = []                  # [x, y, t0] — «+1» и кольцо там, где поймали

    def start(self):
        scr = QGuiApplication.screenAt(self.cat.geometry().center()) or QGuiApplication.primaryScreen()
        self.area = scr.availableGeometry()
        self.setGeometry(self.area)
        cfg = load_cfg(self.cat.settings)
        self.total = (30, 60, 120)[max(0, min(2, int(cfg.get("mouse_time", 1))))]
        self.speed = (230, 360, 520)[max(0, min(2, int(cfg.get("mouse", 1))))]
        self.score = 0
        self.t0 = time.time()
        self.last = self.t0
        self.end_t = None
        self.mpos = QPointF(self.width() * 0.3, self.height() * 0.6)
        self.vel = QPointF(1, 0)
        self.goal = self._new_goal()
        self.face = 1.0
        self.wig = 0.0
        self.pops = []
        self.caught_t = 0.0
        self.running = True
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self._fade(1.0)
        self.timer.start(16)
        self.cat.game_react("wary", _tr("Вон она! Лови!"), 2.0)

    def _fade(self, to, done=None):
        from PySide6.QtCore import QVariantAnimation
        an = QVariantAnimation(self)
        an.setDuration(320)
        an.setStartValue(self.windowOpacity())
        an.setEndValue(float(to))
        an.setEasingCurve(QEasingCurve.OutCubic)
        an.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        if done:
            an.finished.connect(done)
        self._an = an
        an.start()

    def _new_goal(self):
        m = 80
        top = 90                                            # под плашкой не бегаем
        return QPointF(random.uniform(m, self.width() - m), random.uniform(top + m, self.height() - m))

    def stop(self, early=True):
        if not self.running:
            return
        self.running = False
        self.end_t = time.time()
        sc = load_score(self.cat.settings)
        rec = self.score > sc.get("mouse", 0)
        if rec:
            sc["mouse"] = self.score
            save_score(self.cat.settings, sc)
        if self.score == 0:
            self.cat.game_react("sad", _tr("Убежала… В следующий раз поймаем!"), 2.6)
        elif rec:
            self.cat.game_react("laugh", _tr("Новый рекорд — {n}! Мур!").format(n=self.score), 3.0)
            self.sfx.play("win")
        else:
            self.cat.game_react("happy", _tr("Поймали {n}! Хорошая охота").format(n=self.score), 2.6)
        QTimer.singleShot(900, lambda: self._fade(0.0, self._closed))

    def _closed(self):
        self.timer.stop()
        QWidget.hide(self)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.stop()

    def _hud(self):
        fm, fs = QFontMetrics(self.f_hud), QFontMetrics(self.f_small)
        w = 22 + fm.horizontalAdvance(_tr("Поймай мышку")) + 22 + fm.horizontalAdvance("0:00") + 22 + \
            fm.horizontalAdvance(_tr("поймали: {n}").format(n=88)) + 22 + fs.horizontalAdvance(_tr("рекорд {n}").format(n=88)) + \
            14 + 76 + 12
        return QRectF(self.width() / 2 - w / 2, 18, w, 50)

    def _stop_r(self):
        h = self._hud()
        return QRectF(h.right() - 88, h.y() + 9, 76, 32)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self._stop_r().contains(e.position()):
            self.stop()
            return
        if not self.running:
            return
        d = e.position() - self.mpos
        if math.hypot(d.x(), d.y()) < 40:                 # поймали!
            self.score += 1
            self.pops.append([self.mpos.x(), self.mpos.y(), time.time()])
            self.sfx.play("squeak")
            self.caught_t = time.time()
            self.mpos = self._spawn_away(e.position())
            self.goal = self._new_goal()
            if self.score in (5, 10, 15, 20):
                self.cat.game_react("happy", random.choice([_tr("Ещё! Ещё!"), _tr("Отличная охота!"), _tr("Мур-р!")]), 1.4)

    def _spawn_away(self, from_pt):
        for _ in range(20):
            q = self._new_goal()
            if math.hypot(q.x() - from_pt.x(), q.y() - from_pt.y()) > 300:
                return q
        return self._new_goal()

    def _tick(self):
        now = time.time()
        dt = min(0.05, now - self.last)
        self.last = now
        if self.running:
            left = self.total - (now - self.t0)
            if left <= 0:
                self.stop(early=False)
            else:
                # мышка бежит к цели плавной дугой, иногда резко меняет направление
                to = self.goal - self.mpos
                dist = math.hypot(to.x(), to.y())
                if dist < 30 or random.random() < dt * 0.35:
                    self.goal = self._new_goal()
                cur = QCursor.pos() - self.mapToGlobal(QPoint(0, 0))
                fl = QPointF(self.mpos.x() - cur.x(), self.mpos.y() - cur.y())
                fd = math.hypot(fl.x(), fl.y())
                want = QPointF(to.x() / max(1.0, dist), to.y() / max(1.0, dist))
                if fd < 160:                                  # курсор близко — убегает
                    want = QPointF(want.x() * 0.4 + fl.x() / fd * 0.9, want.y() * 0.4 + fl.y() / fd * 0.9)
                k = min(1.0, dt * 5.0)
                self.vel = QPointF(self.vel.x() + (want.x() - self.vel.x()) * k, self.vel.y() + (want.y() - self.vel.y()) * k)
                vl = math.hypot(self.vel.x(), self.vel.y()) or 1.0
                sp = self.speed * (1.25 if fd < 160 else 1.0)
                self.mpos = QPointF(self.mpos.x() + self.vel.x() / vl * sp * dt, self.mpos.y() + self.vel.y() / vl * sp * dt)
                self.mpos = QPointF(max(30, min(self.width() - 30, self.mpos.x())), max(100, min(self.height() - 30, self.mpos.y())))
                if abs(self.vel.x()) > 0.05:
                    self.face += ((1.0 if self.vel.x() > 0 else -1.0) - self.face) * min(1.0, dt * 10)
                self.wig += dt * 22
        self.pops = [x for x in self.pops if now - x[2] < 0.8]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))          # почти прозрачный слой — ловит клики
        now = time.time()
        pal = palette()
        for x, y, t0 in self.pops:
            u = (now - t0) / 0.8
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(qc(pal["o"] if pal["st"] != "normal" else ui.PINK, 1 - u), 3))
            p.drawEllipse(QPointF(x, y), 20 + 40 * ease(u), 20 + 40 * ease(u))
            p.setFont(ui.dfont(22, QFont.Black))
            p.setPen(qc(pal["o"] if pal["st"] != "normal" else ui.PINK_D, 1 - u))
            p.drawText(QRectF(x - 40, y - 60 - 30 * ease(u), 80, 30), Qt.AlignCenter, "+1")
        if self.running:
            self._paint_mouse(p, self.mpos, pal)
        self._paint_hud(p, pal, now)
        p.end()

    def _paint_mouse(self, p, c, pal):
        p.save()
        p.translate(c)
        p.scale(self.face, 1.0)
        p.rotate(math.sin(self.wig) * 5)
        body = qc("#a8a1a8") if pal["st"] in ("normal", "aqua", "chrome") else qc("#b3dde2" if pal["st"] == "lagoon" else "#0b1c21")
        ear = qc("#f1b6c2") if not pal["neon"] else qc("#ff9ad5")
        tail = QPainterPath()
        tail.moveTo(-24, 6)
        tail.cubicTo(QPointF(-40, 4 + math.sin(self.wig) * 6), QPointF(-44, 18), QPointF(-34, 22))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ear if not pal["neon"] else pal["x"], 2.6, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail)
        bp = QPainterPath(); bp.addEllipse(QPointF(0, 4), 26, 15)
        hp = QPainterPath(); hp.addEllipse(QPointF(18, -6), 9, 9)
        if pal["neon"]:
            p.setPen(Qt.NoPen); p.setBrush(body); p.drawPath(bp); p.drawPath(hp)
            p.setBrush(Qt.NoBrush); neon_stroke(p, bp, pal["x"], 1.6); neon_stroke(p, hp, pal["x"], 1.4)
        else:
            p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 40)); p.drawEllipse(QPointF(0, 18), 22, 4)
            p.setBrush(body); p.drawPath(bp); p.drawPath(hp)
            p.setBrush(body.lighter(112)); p.drawEllipse(QPointF(2, 8), 18, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(ear); p.drawEllipse(QPointF(18, -6), 5, 5)
        p.setBrush(qc("#2a2226") if not pal["neon"] else pal["x"]); p.drawEllipse(QPointF(24, 2), 2.0, 2.0)
        p.setBrush(qc("#e88aa0")); p.drawEllipse(QPointF(30, 6), 2.6, 2.6)
        p.setPen(QPen(qc("#ffffff", 0.9), 1, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(29, 7), QPointF(40, 5)); p.drawLine(QPointF(29, 8), QPointF(40, 11))
        p.restore()

    def _paint_hud(self, p, pal, now):
        h = self._hud()
        path = QPainterPath()
        path.addRoundedRect(h, h.height() / 2 if not pal["neon"] else 8, h.height() / 2 if not pal["neon"] else 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawPath(path.translated(0, 3))
        if skin.styled():
            p.setBrush(ui.CREAM)
            p.drawPath(path)
            skin.card_bg(p, path, h, now, objects=False)
        else:
            p.setBrush(ui.CREAM)
            p.setPen(QPen(ui.EDGE, 1.5))
            p.drawPath(path)
        left = max(0, int(math.ceil(self.total - ((self.end_t or now) - self.t0)))) if hasattr(self, "total") else 0
        rec = load_score(self.cat.settings).get("mouse", 0)
        p.setFont(self.f_hud)
        p.setPen(ui.INK)
        x = h.x() + 22
        items = [(_tr("Поймай мышку"), ui.INK), ("%d:%02d" % (left // 60, left % 60), ui.PINK_D if not pal["neon"] else pal["x"]),
                 (_tr("поймали: {n}").format(n=getattr(self, "score", 0)), ui.INK)]
        for txt, col in items:
            p.setPen(col)
            w = QFontMetrics(self.f_hud).horizontalAdvance(txt)
            p.drawText(QRectF(x, h.y(), w + 4, h.height()), Qt.AlignVCenter, txt)
            x += w + 22
        p.setFont(self.f_small)
        p.setPen(ui.MUTED)
        rt = _tr("рекорд {n}").format(n=rec)
        p.drawText(QRectF(x, h.y(), self._stop_r().x() - x - 6, h.height()), Qt.AlignVCenter, rt)
        sr = self._stop_r()
        p.setPen(Qt.NoPen)
        p.setBrush(T.accent_soft if not pal["neon"] else qc(pal["x"], 0.14))
        p.drawRoundedRect(sr, sr.height() / 2 if not pal["neon"] else 6, sr.height() / 2 if not pal["neon"] else 6)
        p.setPen(ui.PINK_D if not pal["neon"] else pal["x"])
        p.drawText(sr, Qt.AlignCenter, _tr("Стоп"))


# ===================================================================
# Меню игр
class GameTile(QWidget):
    """Карточка игры в меню: одинаковая высота, картинка, название, счёт; кнопка «Играть» — на одной линии у всех."""
    clicked = Signal()
    W, H = 134, 196

    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.key = key
        self.setFixedSize(self.W, self.H)
        self.setMouseTracking(True)
        self.hover = 0.0
        self._h = False
        self.rv = skin.Reveal(self, radius=90)
        self.btn = PillButton(_tr("Играть"), "play", primary=True, parent=self)
        self.btn.setFixedSize(self.W - 24, 34)
        self.btn.move(12, self.H - 34 - 12)
        self.btn.clicked.connect(self.clicked.emit)
        self.sub = ""

    def enterEvent(self, e):
        self._h = True
        self.update()

    def leaveEvent(self, e):
        self._h = False
        self.rv.leave()
        self.update()

    def mouseMoveEvent(self, e):
        self.rv.move(e.position())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            ui.click_sfx()
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pal = palette()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        rad = 8 if pal["neon"] else 20
        path.addRoundedRect(r, rad, rad)
        if pal["neon"]:
            p.setPen(Qt.NoPen); p.setBrush(qc("#8fe9ff", 0.05)); p.drawPath(path)
            p.setBrush(Qt.NoBrush); p.setPen(QPen(qc("#8fe9ff", 0.55), 1.3)); p.drawPath(path)
        elif skin.styled():
            p.setPen(QPen(qc("#ffffff", 0.22 if pal["st"] != "aqua" else 0.6), 1.2))
            p.setBrush(qc("#000000", 0.22) if pal["st"] in ("chrome", "lagoon") else qc("#ffffff", 0.22))
            p.drawPath(path)
        else:
            p.setPen(QPen(T.neutral_edge, 1.3))
            p.setBrush(T.btn_bg)
            p.drawPath(path)
        self.rv.paint(p, path, T.accent, 0.8)
        art = QRectF(r.center().x() - 50, r.y() + 12, 100, 80)
        paint_game_art(p, art, self.key, pal)
        p.setFont(font(13, QFont.Bold))
        p.setPen(ui.INK if not pal["neon"] else pal["text"])
        p.drawText(QRectF(r.x() + 4, art.bottom() + 6, r.width() - 8, 22), Qt.AlignCenter,
                   QFontMetrics(p.font()).elidedText(TITLES[self.key], Qt.ElideRight, int(r.width() - 10)))
        p.setFont(font(11, QFont.DemiBold))
        p.setPen(ui.MUTED if not pal["neon"] else pal["sub"])
        p.drawText(QRectF(r.x() + 4, art.bottom() + 28, r.width() - 8, 18), Qt.AlignCenter, self.sub)


def paint_game_art(p, r, key, pal):
    """Картинка игры в карточке меню (в цветах стиля)."""
    p.save()
    path = QPainterPath()
    path.addRoundedRect(r, 14 if not pal["neon"] else 5, 14 if not pal["neon"] else 5)
    p.setPen(Qt.NoPen)
    p.setBrush(pal["cell"] if key != "sea" else pal["water"])
    p.drawPath(path)
    p.setClipPath(path)
    c = r.center()
    if key == "ttt":
        s = r.height() * 0.78
        x0, y0 = c.x() - s / 2, c.y() - s / 2
        p.setPen(QPen(pal["cell_edge"], 2.2, Qt.SolidLine, Qt.RoundCap))
        for i in (1, 2):
            p.drawLine(QPointF(x0 + s * i / 3, y0 + 2), QPointF(x0 + s * i / 3, y0 + s - 2))
            p.drawLine(QPointF(x0 + 2, y0 + s * i / 3), QPointF(x0 + s - 2, y0 + s * i / 3))
        draw_x(p, QPointF(x0 + s / 6, y0 + s / 6), s / 6, pal["x"], 1.0, pal["neon"], w=2.6)
        draw_x(p, QPointF(x0 + s / 2, y0 + s / 2), s / 6, pal["x"], 1.0, pal["neon"], w=2.6)
        draw_paw_token(p, QPointF(x0 + s * 5 / 6, y0 + s / 2), s / 8.5, pal)
        draw_paw_token(p, QPointF(x0 + s / 2, y0 + s * 5 / 6), s / 8.5, pal)
    elif key == "chk":
        n = 4
        q = r.width() / n
        rows = int(math.ceil(r.height() / q))
        for i in range(rows):
            for j in range(n):
                p.setBrush(pal["dark"] if (i + j) % 2 else pal["light"])
                p.drawRect(QRectF(r.x() + j * q, r.y() + i * q, q, q))
        for (i, j, mine) in ((0, 1, False), (0, 3, False), (2, 0, True), (2, 2, True)):
            cc = QPointF(r.x() + j * q + q / 2, r.y() + i * q + q / 2)
            rr = q * 0.34
            circ = QPainterPath(); circ.addEllipse(cc, rr, rr)
            if pal["neon"]:
                p.setBrush(pal["p1b"] if mine else pal["p2b"]); p.drawPath(circ)
                p.setBrush(Qt.NoBrush); neon_stroke(p, circ, pal["p1"] if mine else pal["p2"], 1.2)
                p.setPen(Qt.NoPen)
            else:
                p.setBrush(pal["p1b"] if mine else pal["p2b"]); p.drawEllipse(QPointF(cc.x(), cc.y() + 1.5), rr, rr)
                p.setBrush(pal["p1"] if mine else pal["p2"]); p.drawPath(circ)
                if not mine:
                    p.setBrush(qc("#ffffff", 0.85)); p.drawPath(paw_path(cc, rr * 1.05))
    elif key == "sea":
        # 2.25.1: кусочек поля морского боя — кораблик с попаданием, промахи и прицел
        q = min((r.width() - 12) / 5, (r.height() - 10) / 4)
        gx, gy = c.x() - q * 2.5, c.y() - q * 2
        rad = 4 if not pal["neon"] else 2

        def cell(i, j):
            return QRectF(gx + j * q, gy + i * q, q, q)
        p.setPen(Qt.NoPen)
        p.setBrush(pal["water2"])
        for i in range(4):
            for j in range(5):
                p.drawRoundedRect(cell(i, j).adjusted(1.1, 1.1, -1.1, -1.1), rad, rad)
        hull = QPainterPath()
        hull.addRoundedRect(QRectF(cell(1, 1).topLeft(), cell(1, 3).bottomRight()).adjusted(2.4, 2.4, -2.4, -2.4),
                            q * 0.36, q * 0.36)
        if pal["neon"]:
            p.setBrush(pal["ship"]); p.drawPath(hull)
            p.setBrush(Qt.NoBrush); neon_stroke(p, hull, pal["ship_edge"], 1.3)
        else:
            p.setBrush(pal["ship"]); p.setPen(QPen(pal["ship_edge"], 1.2)); p.drawPath(hull)
        hc = cell(1, 3).center()                         # попадание: мягкая вспышка и крестик
        b0, b1, b2 = pal["boom"]
        gr = QRadialGradient(hc, q * 0.95)
        gr.setColorAt(0, qc(b0, 0.85)); gr.setColorAt(0.45, qc(b1, 0.45)); gr.setColorAt(1, qc(b2, 0.0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(gr)); p.drawEllipse(hc, q * 0.95, q * 0.95)
        draw_x(p, hc, q * 0.3, pal["hit"], 1.0, pal["neon"], w=2.2)
        for (i, j) in ((3, 0), (0, 4), (3, 2)):          # промахи — ровные точки
            mc = cell(i, j).center()
            if pal["neon"]:
                dot = QPainterPath(); dot.addEllipse(mc, q * 0.14, q * 0.14)
                p.setBrush(Qt.NoBrush); neon_stroke(p, dot, pal["miss"], 1.0); p.setPen(Qt.NoPen)
            else:
                p.setPen(Qt.NoPen); p.setBrush(qc(pal["miss"], 0.9)); p.drawEllipse(mc, q * 0.14, q * 0.14)
        tc = cell(3, 4).center()                         # прицел — куда стрельнём дальше
        rr = q * 0.42
        ring = QPainterPath(); ring.addEllipse(tc, rr, rr)
        p.setBrush(Qt.NoBrush)
        if pal["neon"]:
            neon_stroke(p, ring, pal["aim"], 1.3)
        else:
            p.setPen(QPen(pal["aim"], 1.8)); p.drawPath(ring)
        p.setPen(QPen(pal["aim"], 1.6, Qt.SolidLine, Qt.RoundCap))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p.drawLine(QPointF(tc.x() + dx * rr * 0.55, tc.y() + dy * rr * 0.55),
                       QPointF(tc.x() + dx * rr * 1.35, tc.y() + dy * rr * 1.35))
        p.setPen(Qt.NoPen); p.setBrush(pal["aim"]); p.drawEllipse(tc, 1.6, 1.6)
    else:
        mc = QPointF(c.x() - 4, c.y() + 6)
        tail = QPainterPath()
        tail.moveTo(mc.x() - 22, mc.y() + 4)
        tail.cubicTo(QPointF(mc.x() - 36, mc.y() + 2), QPointF(mc.x() - 38, mc.y() + 16), QPointF(mc.x() - 28, mc.y() + 19))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(pal["o"], 2.4, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(tail)
        body = qc("#a8a1a8") if not pal["neon"] else qc("#0b1c21")
        bp = QPainterPath(); bp.addEllipse(QPointF(mc.x(), mc.y() + 3), 23, 13)
        hp = QPainterPath(); hp.addEllipse(QPointF(mc.x() + 16, mc.y() - 6), 8, 8)
        p.setPen(Qt.NoPen); p.setBrush(body); p.drawPath(bp); p.drawPath(hp)
        if pal["neon"]:
            p.setBrush(Qt.NoBrush); neon_stroke(p, bp, pal["x"], 1.3); neon_stroke(p, hp, pal["x"], 1.2); p.setPen(Qt.NoPen)
        p.setBrush(qc("#f1b6c2")); p.drawEllipse(QPointF(mc.x() + 16, mc.y() - 6), 4.4, 4.4)
        p.setBrush(qc("#2a2226") if not pal["neon"] else pal["x"]); p.drawEllipse(QPointF(mc.x() + 21, mc.y() + 1), 1.8, 1.8)
        p.setBrush(qc("#e88aa0")); p.drawEllipse(QPointF(mc.x() + 27, mc.y() + 5), 2.3, 2.3)
    p.restore()


class GamesMenu(ui.Pinnable, Card):
    """Меню «Игры с Тимошей» над Тимошей: четыре одинаковые карточки, шестерёнка — настройки игр."""
    CW, CH = 4 * 134 + 3 * 12 + 40, 286

    def __init__(self, cat):
        super().__init__(self.CW, self.CH)
        self.cat = cat
        self.pin_setup("pin_gmenu", True)
        self.tiles = {}
        for i, k in enumerate(GAMES):
            t = GameTile(k, self)
            t.move(int(12 + 20 + i * (GameTile.W + 12)), int(8 + 68))
            t.clicked.connect(lambda k=k: self.play(k))
            self.tiles[k] = t
        c = QRectF(12, 8, self.CW, self.CH)
        self.b_close = IconButton("close", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.4)
        self.b_close.move(int(c.right() - 42), int(c.y() + 16))
        self.b_close.clicked.connect(self.float_out)
        self.b_gear = IconButton("gear", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=16, stroke=2.0)
        self.b_gear.setToolTip(_tr("Настройки игр: сложность, правила, иконка"))
        self.b_gear.move(int(c.right() - 78), int(c.y() + 16))
        self.b_gear.clicked.connect(self._settings)
        self.f_title = ui.dfont(20, QFont.Bold)

    def _settings(self):
        cat = self.cat
        self.float_out()
        cat.panel.back_to_services = False
        cat.panel.back_to_games = True
        QTimer.singleShot(220, lambda: cat.reopen_settings("games"))

    def open_over(self, cat):
        sc = load_score(cat.settings)
        for k, t in self.tiles.items():
            if k == "mouse":
                t.sub = _tr("рекорд {n}").format(n=sc.get("mouse", 0))
            else:
                a, b = sc.get(k, [0, 0])
                t.sub = _tr("ты {a} : {b} Тимоша").format(a=a, b=b)
            t.update()
        super().open_over(cat)

    def play(self, key):
        cat = self.cat
        cat.settings.setValue("games_last", key)
        self.float_out()
        QTimer.singleShot(200, lambda: cat.start_game(key))

    def paint_content(self, p):
        c = self.card
        p.setFont(self.f_title)
        p.setPen(ui.INK)
        p.drawText(QRectF(c.x() + 24, c.y() + 14, c.width() - 120, 34), Qt.AlignVCenter, _tr("Игры с Тимошей"))
        p.setFont(font(12))
        p.setPen(ui.MUTED)
        p.drawText(QRectF(c.x() + 24, c.y() + 42, c.width() - 120, 18), Qt.AlignVCenter,
                   _tr("сложность и правила — в шестерёнке"))


# ===================================================================
# Страница настроек «Игры» (как у ТимошаPlay)
class GamesPreview(QWidget):
    def __init__(self, cat, parent=None):
        super().__init__(parent)
        self.cat = cat
        self.setFixedHeight(104)
        self.f1, self.f2 = font(15, QFont.Bold), font(12)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        svc = self.cat.games_svc() or {}
        tile = QRectF(8, 10, 80, 80)
        paint_games_icon(p, tile, svc.get("g_icon") or "face", svc.get("g_cat") or "smile", self.cat.eff_style)
        p.setFont(self.f1)
        p.setPen(ui.INK)
        p.drawText(QRectF(106, 18, self.width() - 110, 24), Qt.AlignVCenter, _tr("Игры"))
        p.setFont(self.f2)
        p.setPen(ui.MUTED)
        p.drawText(QRectF(106, 44, self.width() - 110, 18), Qt.AlignVCenter,
                   _tr("крестики-нолики, шашки, морской бой, мышка"))
        p.drawText(QRectF(106, 66, self.width() - 110, 18), Qt.AlignVCenter, _tr("так выглядит плитка в «Сервисах»"))


def games_page(panel, v):
    """Настройки игр: сложность и правила сверху, потом оформление плитки, внизу — звуки и сброс счёта."""
    cat = panel.cat
    cfg = load_cfg(cat.settings)

    def setc(k, val):
        c = load_cfg(cat.settings)
        c[k] = val
        save_cfg(cat.settings, c)

    panel.g_prev = GamesPreview(cat)
    v.addWidget(panel.g_prev)
    # --- сложность ---
    v.addSpacing(4)
    v.addWidget(ui.section_label(_tr("Сложность")))
    lv = [_tr("Легко"), _tr("Нормально"), _tr("Сложно")]
    panel.g_seg = {}
    for i, k in enumerate(("ttt", "chk", "sea")):
        s = Segmented(lv, int(cfg.get(k, 1)))
        s.changed.connect(lambda i, k=k: setc(k, i))
        panel.g_seg[k] = s
        v.addWidget(Row(TITLES[k], s, line=i > 0))
    s = Segmented([_tr("Медленно"), _tr("Обычно"), _tr("Шустро")], int(cfg.get("mouse", 1)))
    s.changed.connect(lambda i: setc("mouse", i))
    panel.g_seg["mouse"] = s
    v.addWidget(Row(TITLES["mouse"], s, hint=_tr("как быстро бегает мышка")))
    # --- правила ---
    v.addSpacing(10)
    v.addWidget(ui.section_label(_tr("Правила")))
    s = Segmented([_tr("Я"), _tr("Тимоша"), _tr("По очереди")], int(cfg.get("first", 2)))
    s.changed.connect(lambda i: setc("first", i))
    panel.g_seg["first"] = s
    v.addWidget(Row(_tr("Кто ходит первым"), s, line=False))
    s = Segmented(["30 с" if _tr("с") == "с" else "30 s", _tr("1 мин"), _tr("2 мин")], int(cfg.get("mouse_time", 1)))
    s.changed.connect(lambda i: setc("mouse_time", i))
    panel.g_seg["mouse_time"] = s
    v.addWidget(Row(_tr("Время «Поймай мышку»"), s))
    t = Toggle(bool(cfg.get("chk_force", True)))
    t.toggled.connect(lambda on: setc("chk_force", bool(on)))
    panel.g_force = t
    v.addWidget(Row(_tr("Шашки: бить обязательно"), t, hint=_tr("если можно взять — надо брать")))
    # --- оформление ---
    v.addSpacing(10)
    v.addWidget(ui.section_label(_tr("Иконка сервиса")))
    svc = cat.games_svc() or {}
    panel.g_icon = ui.TpChoice(G_ICONS, svc.get("g_icon") or "face", "icon",
                               icon_fn=lambda p, b, k: paint_games_icon(p, b, k, (cat.games_svc() or {}).get("g_cat") or "smile",
                                                                        cat.eff_style))
    panel.g_icon.changed.connect(lambda k: (cat.set_games_icon(g_icon=k), panel.g_prev.update()))
    v.addWidget(panel.g_icon)
    v.addSpacing(4)
    v.addWidget(ui.section_label(_tr("Тимоша на иконке «Мордочка»")))
    panel.g_cat = ui.TpChoice(G_CATS, svc.get("g_cat") or "smile", "cat", style_fn=cat.eff_style, moods=False)
    panel.g_cat.changed.connect(lambda k: (cat.set_games_icon(g_cat=k), panel.g_prev.update(), panel.g_icon.update()))
    v.addWidget(panel.g_cat)
    # --- прочее ---
    v.addSpacing(8)
    t = Toggle(bool(cfg.get("sound", True)))
    t.toggled.connect(lambda on: setc("sound", bool(on)))
    panel.g_sound = t
    v.addWidget(Row(_tr("Звуки игр"), t, hint=_tr("стук фишек, всплеск, взрыв кораблика")))
    b = PillButton(_tr("Сбросить"), "close", danger=True)
    b.setFixedSize(120, 34)

    def reset():
        save_score(cat.settings, {})
        b.label = _tr("Сброшено")
        b.update()
        QTimer.singleShot(1600, lambda: (setattr(b, "label", _tr("Сбросить")), b.update()))
    b.clicked.connect(reset)
    v.addWidget(Row(_tr("Счёт и рекорды"), b, hint=_tr("начать с нуля во всех играх")))


def sync_games_page(panel):
    cat = panel.cat
    cfg = load_cfg(cat.settings)
    for k, s in getattr(panel, "g_seg", {}).items():
        s.set_index(int(cfg.get(k, 1 if k != "first" else 2)))
    if hasattr(panel, "g_force"):
        panel.g_force.set_on(bool(cfg.get("chk_force", True)), emit=False)
        panel.g_sound.set_on(bool(cfg.get("sound", True)), emit=False)
    svc = cat.games_svc() or {}
    if hasattr(panel, "g_icon"):
        panel.g_icon.set(svc.get("g_icon") or "face")
        panel.g_cat.set(svc.get("g_cat") or "smile")
