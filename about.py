# -*- coding: utf-8 -*-
"""2.17 «Обо мне»: лапка в настройках → Тимоша убирает вещи под стол и разговаривает в облачках →
в первый раз видео «Запись 1» → альбом (история, фото, видео) в неоновом «консольном» оформлении.

Фото и видео лежат в assets/about (photos/*.jpg, video/zapis*.mp4). Звуки блока — assets/about/sfx."""
import glob, math, os, time

from PySide6.QtCore import Qt, QTimer, QPointF, QPoint, QRect, QRectF, QUrl, Signal, QObject, QEasingCurve, \
    QPropertyAnimation, QParallelAnimationGroup
from PySide6.QtGui import QColor, QPen, QPainterPath, QFont, QFontMetrics, QPixmap, QRadialGradient, \
    QLinearGradient, QBrush, QGuiApplication, QPainter, QFontDatabase
from PySide6.QtWidgets import QWidget

from i18n import _tr
import ui
from ui import begin_clear, paint_cloud, PillButton, CREAM, EDGE, INK, font

CL = QColor("#8fe9ff")              # неон
CL_TXT = QColor("#c8f5ff")          # обычный текст на экране
GLOW = QColor(80, 210, 255)

# три записи: файл, подпись, длительность для подписи (настоящая берётся из плеера)
VIDEOS = (("zapis1.mp4", _tr("Тимоша — Настоящая история")),
          ("zapis2.mp4", _tr("Тимоша — Запись 2")),
          ("zapis3.mp4", _tr("Тимоша — Запись 3")))
QUOTES = (
    (_tr("Я — Тимоша, твой настольный помощник. Я хотел бы рассказать о моём друге, который меня создал. "
         "Когда он работал за компьютером, я всегда приходил к нему, клал голову на руку и помогал работать, "
         "спал на его столе, да и иногда залезал под одеяло, чтобы согреться. Как он говорит, это создавало уют "
         "и тепло, да и мне было с ним очень хорошо. Мы вместе росли: я был с ним, когда он пошёл в садик, "
         "в школу, потом в университет. Мы были всегда вместе. Всегда… Сейчас мне пришлось уйти на облачка, "
         "но я всё ещё рядом и хочу дальше помогать, чтобы никому не было одиноко."), _tr("— ТИМОША"), ""),
    (_tr("Тимоша — мой кот из реальной жизни, который был со мной с самого детства. Создавая настольного "
         "помощника Тимошу, я хотел отдать дань моему самому дорогому и близкому другу, вновь вернуть его к жизни, "
         "хотя бы в цифровом формате, чтобы он всегда оставался рядом и продолжал помогать людям. Это был не просто "
         "кот. Часть меня. Моей души. Детства, которое ушло вместе с ним. Очень скучаю по тебе. Мой настоящий друг."),
     _tr("— SHARKER"), _tr("· АВТОР ПРИЛОЖЕНИЯ")),
)


def _int(flag):
    try:
        return int(flag)
    except TypeError:
        return flag.value


def text_h(fm, w, text):
    """Высота текста с переносом по словам в ширину w."""
    return fm.boundingRect(QRect(0, 0, int(w), 100000), _int(Qt.TextWordWrap), text).height()


STORY_PHOTOS = ("timosha.jpg", "author.jpg")      # под цитатой Тимоши — Тимоша, под цитатой автора — автор


def about_dir(*parts):
    return ui.asset_path(os.path.join("about", *parts))


def photo_files():
    out = []
    for ext in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
        out += glob.glob(os.path.join(about_dir("photos"), ext))
    return sorted(set(out), key=lambda s: os.path.basename(s).lower())


def video_items():
    out = []
    for i, (fn, title) in enumerate(VIDEOS):
        path = about_dir("video", fn)
        if os.path.exists(path):
            out.append((i + 1, path, title, about_dir("video", "poster%d.jpg" % (i + 1))))
    return out


# ---------------- шрифты и неон ----------------
def _family(want, fallback):
    try:
        have = set(QFontDatabase.families())
    except Exception:
        have = set()
    for f in (want,) + tuple(fallback):
        if f in have:
            return f
    return ui.FONT


def tfont(px, spacing=104):
    """Заголовки: Tektur."""
    f = QFont(_family("Tektur", ("Bahnschrift", "Segoe UI Semibold")))
    f.setPixelSize(int(px))
    f.setWeight(QFont.DemiBold)
    f.setLetterSpacing(QFont.PercentageSpacing, spacing)
    return f


def jfont(px):
    """Текст: Jura (подписи, сообщения)."""
    f = QFont(_family("Jura", ("Segoe UI",)))
    f.setPixelSize(int(px))
    f.setWeight(QFont.DemiBold)
    return f


def qfont(px=14.5):
    """2.18: текст цитат — JetBrains Mono (как в консоли)."""
    f = QFont(_family("JetBrains Mono", ("Consolas", "Cascadia Mono", "Courier New")))
    f.setPixelSize(int(round(px)))
    f.setWeight(QFont.Medium)
    return f


def neon_text(p, rect, flags, text, f, col=CL, glow=0.55):
    p.setFont(f)
    if glow > 0:
        g = QColor(GLOW)
        g.setAlphaF(0.16 * glow)
        p.setPen(g)
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1.4, -1.4), (1.4, 1.4), (-1.4, 1.4), (1.4, -1.4)):
            p.drawText(rect.translated(dx, dy), flags, text)
    p.setPen(col)
    p.drawText(rect, flags, text)


def neon_path(p, path, w=2.0, k=1.0, fill=None):
    if fill is not None:
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawPath(path)
    p.setBrush(Qt.NoBrush)
    for ww, a in ((w + 9, 0.08), (w + 4, 0.18)):
        g = QColor(GLOW)
        g.setAlphaF(a * k)
        p.setPen(QPen(g, ww))
        p.drawPath(path)
    c = QColor(CL)
    c.setAlphaF(min(1.0, 0.25 + 0.75 * k))
    p.setPen(QPen(c, w))
    p.drawPath(path)


def neon_rect(p, r, k=1.0, fill=None, rad=0.0):
    path = QPainterPath()
    if rad:
        path.addRoundedRect(r, rad, rad)
    else:
        path.addRect(r)
    neon_path(p, path, 2.0, k, fill)


def paw_path(c, s):
    path = QPainterPath()
    path.addEllipse(QPointF(c.x(), c.y() + 3.5 * s), 5.0 * s, 4.2 * s)
    for tx, ty in ((-6, -1.5), (-2.4, -5.4), (2.4, -5.4), (6, -1.5)):
        path.addEllipse(QPointF(c.x() + tx * s, c.y() + ty * s), 2.2 * s, 2.2 * s)
    return path


def paint_screen(p, outer):
    """Корпус старого монитора и тёмный экран с развёрткой. Возвращает прямоугольник экрана."""
    bez = QPainterPath()
    bez.addRoundedRect(outer, 28, 28)
    for i, a in enumerate((26, 16, 9)):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, a * 2))
        p.drawPath(bez.translated(0, 3 + i * 3))
    g = QLinearGradient(outer.topLeft(), outer.bottomLeft())
    for at, c in ((0, "#16282d"), (0.5, "#0d1a1e"), (1, "#081114")):
        g.setColorAt(at, QColor(c))
    p.setBrush(QBrush(g))
    p.setPen(Qt.NoPen)
    p.drawPath(bez)
    neon_path(p, bez, 2.0, 0.9)                       # светящаяся кромка корпуса
    inner = QPainterPath()
    inner.addRoundedRect(outer.adjusted(9, 9, -9, -9), 22, 22)
    ic = QColor(CL); ic.setAlphaF(0.22)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ic, 1.0))
    p.drawPath(inner)
    scr = outer.adjusted(20, 20, -20, -20)
    sp = QPainterPath()
    sp.addRoundedRect(scr, 16, 16)
    rg = QRadialGradient(QPointF(scr.center().x(), scr.y() + scr.height() * 0.45), max(scr.width(), scr.height()) * 0.7)
    rg.setColorAt(0, QColor("#13262b"))
    rg.setColorAt(0.7, QColor("#0a1518"))
    rg.setColorAt(1, QColor("#050b0d"))
    p.setPen(QPen(QColor("#04090b"), 3))
    p.setBrush(QBrush(rg))
    p.drawPath(sp)
    ec = QColor(CL); ec.setAlphaF(0.45)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ec, 1.2))
    p.drawPath(sp)
    return scr, sp


def paint_scan(p, sp, scr):
    p.save()
    p.setClipPath(sp)
    p.setPen(QPen(QColor(0, 0, 0, 52), 1))
    y = scr.y() + 1.5
    while y < scr.bottom():
        p.drawLine(QPointF(scr.x(), y), QPointF(scr.right(), y))
        y += 3
    vg = QRadialGradient(scr.center(), max(scr.width(), scr.height()) * 0.75)
    vg.setColorAt(0.6, QColor(0, 0, 0, 0))
    vg.setColorAt(1, QColor(0, 0, 0, 150))
    p.fillRect(scr, QBrush(vg))
    p.restore()


class Spring:
    """Пружинка для плавных переходов (как у значков сервисов)."""

    def __init__(self, v=0.0, k=170.0, d=17.0):
        self.v, self.t, self.vel, self.k, self.d = v, v, 0.0, k, d

    def step(self, dt):
        a = self.k * (self.t - self.v) - self.d * self.vel
        self.vel += a * dt
        self.v += self.vel * dt
        if abs(self.t - self.v) < 0.001 and abs(self.vel) < 0.01:
            self.v, self.vel = self.t, 0.0
            return False
        return True


class Sfx:
    """Звуки блока: switch (кнопки), pause (пауза и «в альбом»), exit (пропустить и полный выход)."""

    def __init__(self, cat):
        self.cat, self.fx = cat, {}

    def play(self, name):
        try:
            fx = self.fx.get(name)
            if fx is None:
                from PySide6.QtMultimedia import QSoundEffect
                fx = QSoundEffect()
                fx.setSource(QUrl.fromLocalFile(about_dir("sfx", name + ".wav")))
                self.fx[name] = fx
            fx.setVolume(min(1.0, max(0.25, getattr(self.cat, "meow_vol", 0.7)) * 0.8))
            fx.play()
        except Exception as e:
            print("звук «Обо мне» не сыграл:", name, e)


# ---------------- окно-«монитор»: общая основа альбома и видео ----------------
class CrtWindow(QWidget):
    closed = Signal(str)
    M = 14              # поле под тень

    def __init__(self, sfx, w, h):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.sfx = sfx
        self.resize(w, h)
        self.hot = None                 # ключ кнопки под курсором
        self.btns = {}                  # ключ → QRectF (заполняется при рисовании)
        self.hk = {}                    # ключ → плавность подсветки 0..1
        self.drag = None
        self.mpos = self.mvel = self.mtgt = None
        self.anim = None
        self._closing = False
        self.t_last = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)

    # --- появление / исчезновение ---
    LIFT = 0                    # насколько поднять окно над центром (под альбомом — плеер с песнями)

    def show_centered(self):
        scr = QGuiApplication.screenAt(ui.QCursor.pos()) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        end = QPoint(a.center().x() - self.width() // 2, max(a.top() + 4, a.center().y() - self.height() // 2 - self.LIFT))
        self._float(end)

    # --- кэш неподвижного фона (корпус, экран, развёртка, шапка): перелистывание и наведение не тормозят
    def static_bg(self, paint_fn):
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr)
        cache = self.__dict__.get("_bg_cache")
        if cache is None or cache[0] != key:
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            paint_fn(q)
            q.end()
            cache = self._bg_cache = (key, pm)
        return cache[1]

    def _float(self, end):
        start = QPoint(end.x(), end.y() + 30)
        self.setWindowOpacity(0.0)
        self.move(start)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        g = QParallelAnimationGroup(self)
        for prop, a, b, ms, curve in ((b"pos", start, end, 520, QEasingCurve.OutBack),
                                      (b"windowOpacity", 0.0, 1.0, 320, QEasingCurve.OutCubic)):
            an = QPropertyAnimation(self, prop, g)
            an.setDuration(ms); an.setStartValue(a); an.setEndValue(b); an.setEasingCurve(curve)
            g.addAnimation(an)
        self.anim = g
        g.start()

    def close_with(self, reason, ms=320):
        if self._closing:
            return
        self._closing = True
        ui.retire_anim(self.anim)
        self.anim = None
        an = QPropertyAnimation(self, b"windowOpacity", self)
        an.setDuration(ms); an.setStartValue(self.windowOpacity()); an.setEndValue(0.0)
        an.setEasingCurve(QEasingCurve.InCubic)

        def done():
            self.hide()
            self.timer.stop()
            self.closed.emit(reason)
            self.deleteLater()
        an.finished.connect(done)
        self.anim = an
        an.start()

    # --- кнопки ---
    def button(self, p, key, r, text, f=None, primary=False):
        """Прямоугольная неоновая кнопка; наведение — плавная заливка неоном."""
        self.btns[key] = r
        k = self.hk.get(key, 0.0)
        if k < 0.02 and not primary:
            fill = QColor(10, 30, 36, 150)
        else:
            fill = QColor(CL)
            fill.setAlphaF(min(1.0, (0.22 if primary else 0.12) + 0.88 * k))
        neon_rect(p, r, 1.0, fill)
        col = QColor(CL)
        if k > 0.5:
            col = QColor("#061215")
        neon_text(p, r, Qt.AlignCenter, text, f or tfont(15), col, 0.0 if k > 0.5 else 0.5)

    def hit(self, pos):
        for key, r in self.btns.items():
            if r.contains(pos):
                return key
        return None

    # --- перетаскивание за шапку на пружинке ---
    def header_rect(self):
        return QRectF(0, 0, self.width(), 110)

    def mousePressEvent(self, e):
        key = self.hit(e.position())
        if key is not None and e.button() == Qt.LeftButton:
            self.press(key, e.position())
            return
        if e.button() == Qt.LeftButton and self.header_rect().contains(e.position()) and not self.isFullScreen():
            self.drag = e.globalPosition().toPoint() - self.pos()
            self.mpos = QPointF(self.pos())
            self.mtgt = QPointF(self.pos())
            self.mvel = QPointF(0, 0)
            return
        self.press_free(e)

    def mouseMoveEvent(self, e):
        if self.drag is not None and (e.buttons() & Qt.LeftButton):
            self.mtgt = QPointF(e.globalPosition().toPoint() - self.drag)
            return
        key = self.hit(e.position())
        if key != self.hot:
            self.hot = key
            self.setCursor(Qt.PointingHandCursor if key is not None else Qt.ArrowCursor)
        self.move_free(e)

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.release_free(e)

    def leaveEvent(self, e):
        self.hot = None

    def press(self, key, pos):
        pass

    def press_free(self, e):
        pass

    def move_free(self, e):
        pass

    def release_free(self, e):
        pass

    def step(self, dt):
        return False

    def _tick(self):
        now = time.time()
        dt = max(0.001, min(0.05, now - self.t_last))
        self.t_last = now
        busy = False
        for key in set(self.btns) | set(self.hk):
            want = 1.0 if key == self.hot else 0.0
            cur = self.hk.get(key, 0.0)
            if abs(want - cur) > 0.003:
                rate = 14.0 if want > cur else 6.0          # загорается быстро, гаснет мягко
                self.hk[key] = cur + (want - cur) * min(1.0, dt * rate)
                busy = True
            else:
                self.hk[key] = want
        if self.mtgt is not None and self.mpos is not None:
            d = self.mtgt - self.mpos
            self.mvel += (d * 170.0 - self.mvel * 17.0) * dt
            self.mpos += self.mvel * dt
            self.move(self.mpos.toPoint())
            if self.drag is None and abs(d.x()) + abs(d.y()) < 0.5 and abs(self.mvel.x()) + abs(self.mvel.y()) < 5:
                self.move(self.mtgt.toPoint())
                self.mtgt = self.mpos = None
        moving = self.mpos is not None
        if self.step(dt) or busy or moving:
            self.update()


# ---------------- видео ----------------
def fmt_t(ms):
    s = max(0, int(ms // 1000))
    return "%d:%02d" % (s // 60, s % 60)


class VideoWindow(CrtWindow):
    """Наш плеер: играть/пауза, перемотка, громкость, на весь экран, «Пропустить» / «В альбом» / «‹ Назад»."""
    SEGS = 48

    def __init__(self, sfx, path, title, n=1, mode="first", vol=0.8):
        a = (QGuiApplication.screenAt(ui.QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        vw = int(max(640, min(860, a.width() * 0.72, (a.height() * 0.86 - 270) * 16 / 9)))
        vh = int(vw * 9 / 16)
        super().__init__(sfx, vw + 2 * (self.M + 20 + 28), vh + 2 * (self.M + 20) + 96 + 160)
        self.vw, self.vh = vw, vh
        self.path, self.title, self.n, self.mode = path, title, n, mode     # mode: first / album / again
        self.img = None
        self.pos_ms, self.dur_ms = 0, 0
        self.playing = False
        self.vol = vol
        self.seeking = self.vdrag = False
        self.fs = False
        self.ui_k = 1.0                 # в полноэкранном — плавно прячем кнопки
        self.last_move = time.time()
        self.err = ""
        self.player = None
        self._setup()

    def _setup(self):
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.audio.setVolume(self.vol)
            self.sink = QVideoSink(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.sink)
            self.sink.videoFrameChanged.connect(self._frame)
            self.player.positionChanged.connect(self._pos)
            self.player.durationChanged.connect(self._dur)
            self.player.mediaStatusChanged.connect(self._status)
            self.player.errorOccurred.connect(self._error)
            self.player.setSource(QUrl.fromLocalFile(self.path))
        except Exception as e:
            self.err = _tr("Видео не открылось") + f": {e}"
            self.player = None

    def start(self):
        self.show_centered()
        if self.player is not None:
            QTimer.singleShot(380, self._play)

    def _play(self):
        if self.player is not None and not self._closing:
            self.player.play()
            self.playing = True

    def _frame(self, frame):
        try:
            img = frame.toImage()
            if not img.isNull():
                self.img = img
        except Exception:
            pass

    def _pos(self, ms):
        if not self.seeking:
            self.pos_ms = ms

    def _dur(self, ms):
        self.dur_ms = ms

    def _status(self, st):
        try:
            from PySide6.QtMultimedia import QMediaPlayer
            if st == QMediaPlayer.MediaStatus.EndOfMedia:
                self.playing = False
                self.finish("end")
        except Exception:
            pass

    def _error(self, *a):
        self.err = _tr("Видео не открылось") + (": " + str(a[-1]) if a else "")

    def toggle(self):
        if self.player is None:
            return
        self.sfx.play("pause")
        if self.playing:
            self.player.pause()
        else:
            self.player.play()
        self.playing = not self.playing

    def finish(self, reason):
        if self._closing:
            return
        if self.player is not None:
            self.player.stop()
        if self.fs:
            self.showNormal()
        self.close_with(reason)

    def set_fs(self, on):
        if on == self.fs:
            return
        self.sfx.play("switch")
        self.fs = on
        self.last_move = time.time()
        if on:
            self._norm_geo = self.geometry()
            self.showFullScreen()
        else:
            self.showNormal()
            if getattr(self, "_norm_geo", None) is not None:
                self.setGeometry(self._norm_geo)
            self.setCursor(Qt.ArrowCursor)

    # --- геометрия ---
    def _rects(self):
        if self.fs:
            r = QRectF(self.rect())
            bar = QRectF(0, r.bottom() - 96, r.width(), 96)
            return dict(video=r, seg=QRectF(30, bar.y() + 16, r.width() - 60, 14), row=bar.y() + 44, x0=30, x1=r.width() - 30)
        o = QRectF(self.rect()).adjusted(self.M, self.M, -self.M, -self.M)
        scr = o.adjusted(20, 20, -20, -20)
        v = QRectF(scr.x() + 28, scr.y() + 96, self.vw, self.vh)
        return dict(outer=o, scr=scr, video=v, seg=QRectF(v.x(), v.bottom() + 16, v.width(), 18),
                    row=v.bottom() + 50, x0=v.x(), x1=v.right(), foot=scr.bottom() - 34)

    def header_rect(self):
        return QRectF(0, 0, self.width(), self.M + 20 + 90)

    # --- мышь и клавиши ---
    def press(self, key, pos):
        if key == "play":
            self.toggle()
        elif key == "fs":
            self.set_fs(not self.fs)
        elif key == "skip":
            self.sfx.play("exit" if self.mode == "first" else "pause")
            self.finish("skip")
        elif key == "back":
            self.sfx.play("switch")
            self.finish("back")

    def press_free(self, e):
        R = self._rects()
        pos = e.position()
        seg = R["seg"].adjusted(0, -6, 0, 6)
        if seg.contains(pos) and self.dur_ms > 0:
            self.seeking = True
            self._seek_to(pos)
            return
        vr = self.__dict__.get("_vol_rect")
        if vr is not None and vr.adjusted(-4, -8, 4, 8).contains(pos):
            self.vdrag = True
            self._vol_to(pos)
            return
        if R["video"].contains(pos):
            self.toggle()

    def move_free(self, e):
        self.last_move = time.time()
        if self.fs:
            self.setCursor(Qt.ArrowCursor if self.hot is None else Qt.PointingHandCursor)
        if self.seeking:
            self._seek_to(e.position())
        elif self.vdrag:
            self._vol_to(e.position())

    def release_free(self, e):
        if self.seeking and self.player is not None:
            self.player.setPosition(int(self.pos_ms))
        self.seeking = self.vdrag = False

    def _seek_to(self, pos):
        s = self._rects()["seg"]
        k = max(0.0, min(1.0, (pos.x() - s.x()) / max(1.0, s.width())))
        self.pos_ms = int(k * self.dur_ms)
        if self.player is not None:
            self.player.setPosition(self.pos_ms)

    def _vol_to(self, pos):
        r = self._vol_rect
        self.vol = max(0.0, min(1.0, (pos.x() - r.x()) / max(1.0, r.width())))
        try:
            self.audio.setVolume(self.vol)
        except Exception:
            pass

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape:
            if self.fs:
                self.set_fs(False)
            else:
                self.sfx.play("exit")
                self.finish("close")
        elif k == Qt.Key_Space:
            self.toggle()
        elif k == Qt.Key_F:
            self.set_fs(not self.fs)
        elif k in (Qt.Key_Left, Qt.Key_Right) and self.player is not None:
            self.player.setPosition(max(0, min(self.dur_ms, self.pos_ms + (5000 if k == Qt.Key_Right else -5000))))

    def mouseDoubleClickEvent(self, e):
        if self._rects()["video"].contains(e.position()):
            self.toggle()              # второй клик двойного вернул паузу — возвращаем как было
            self.set_fs(not self.fs)

    def step(self, dt):
        want = 1.0 if (not self.fs or time.time() - self.last_move < 2.5 or not self.playing) else 0.0
        if abs(want - self.ui_k) > 0.002:
            self.ui_k += (want - self.ui_k) * min(1.0, dt * (8.0 if want > self.ui_k else 3.0))
            if self.fs and self.ui_k < 0.05:
                self.setCursor(Qt.BlankCursor)
            return True
        return self.playing

    # --- рисование ---
    def paintEvent(self, _):
        p = begin_clear(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        self.btns = {}
        R = self._rects()
        if self.fs:
            p.fillRect(self.rect(), QColor(0, 0, 0))
            self._paint_video(p, R["video"], fit=True)
            if self.ui_k > 0.01:
                p.setOpacity(self.ui_k)
                bar = QRectF(0, self.height() - 110, self.width(), 110)
                g = QLinearGradient(bar.topLeft(), bar.bottomLeft())
                g.setColorAt(0, QColor(0, 8, 10, 0)); g.setColorAt(1, QColor(0, 8, 10, 235))
                p.fillRect(bar, QBrush(g))
                self._paint_controls(p, R)
                p.setOpacity(1.0)
            p.end()
            return
        def bg(q):
            s2, sp2 = paint_screen(q, R["outer"])
            paint_scan(q, sp2, s2)        # развёртка — только на экране, под кадром (видео без эффектов)
        p.drawPixmap(0, 0, self.static_bg(bg))
        scr = R["outer"].adjusted(20, 20, -20, -20)
        # шапка
        hb = QRectF(scr.x() + 16, scr.y() + 14, scr.width() - 32, 66)
        neon_rect(p, hb, 1.0)
        x = hb.x() + 20
        if self.mode == "album":
            fm = QFontMetrics(tfont(14))
            bw = fm.horizontalAdvance(_tr("‹ НАЗАД")) + 26
            self.button(p, "back", QRectF(x - 6, hb.center().y() - 17, bw, 34), _tr("‹ НАЗАД"), tfont(14))
            x += bw + 12
        neon_text(p, QRectF(x, hb.y(), 360, hb.height()), Qt.AlignVCenter, _tr("ВИДЕОЗАПИСЬ"), tfont(28, 106))
        x += QFontMetrics(tfont(28, 106)).horizontalAdvance(_tr("ВИДЕОЗАПИСЬ")) + 22
        neon_text(p, QRectF(x, hb.y(), 220, hb.height()), Qt.AlignVCenter, _tr("ЛИЧНЫЙ АРХИВ"), tfont(11, 110))
        self._paint_logo(p, hb)
        # кадр
        v = R["video"]
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0))
        p.drawRect(v)
        self._paint_video(p, v, fit=True)
        neon_rect(p, v.adjusted(-1, -1, 1, 1), 1.0)
        if self.playing:
            neon_text(p, QRectF(v.x() + 12, v.y() + 8, 120, 20), Qt.AlignVCenter,
                      "● REC" if int(time.time() * 1.6) % 2 == 0 else "  REC", tfont(11))
        elif not self.err:
            bw = 170
            self.button(p, "play_big", QRectF(v.center().x() - bw / 2, v.center().y() - 24, bw, 48),
                        _tr("▶ СМОТРЕТЬ"), tfont(20), primary=True)
            self.btns.pop("play_big", None)        # клик по кадру и так ставит на паузу/играет
        if self.err:
            neon_text(p, v.adjusted(20, 20, -20, -20), Qt.AlignCenter | Qt.TextWordWrap, self.err, jfont(15), CL_TXT, 0.2)
        self._paint_controls(p, R)
        # низ
        fy = R["foot"]
        neon_text(p, QRectF(scr.x() + 28, fy - 14, scr.width() * 0.6, 28), Qt.AlignVCenter,
                  ("▶ " + (self.title if _tr("ЗАПИСЬ") in self.title.upper()
                           else _tr("ЗАПИСЬ") + f" {self.n} — {self.title}")).upper(), tfont(14))
        if self.mode != "album":
            lab = _tr("ПРОПУСТИТЬ  ›") if self.mode == "first" else _tr("В АЛЬБОМ  ›")
            fm = QFontMetrics(tfont(14))
            bw = fm.horizontalAdvance(lab) + 28
            self.button(p, "skip", QRectF(scr.right() - 28 - bw, fy - 16, bw, 32), lab, tfont(14))
        p.end()

    def _paint_logo(self, p, hb):
        c = QPointF(hb.right() - 52, hb.y() + 24)
        g = QColor(GLOW); g.setAlphaF(0.35)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(paw_path(c, 1.45))
        p.setBrush(CL)
        p.drawPath(paw_path(c, 1.2))
        neon_text(p, QRectF(hb.right() - 100, hb.y() + 38, 96, 20), Qt.AlignCenter, _tr("ТИМОША"), tfont(10, 112))

    def _paint_video(self, p, r, fit):
        if self.img is None or self.img.isNull():
            return
        iw, ih = self.img.width(), self.img.height()
        k = min(r.width() / iw, r.height() / ih) if fit else max(r.width() / iw, r.height() / ih)
        tw, th = iw * k, ih * k
        tgt = QRectF(r.center().x() - tw / 2, r.center().y() - th / 2, tw, th)
        p.save()
        p.setClipRect(r)
        p.drawImage(tgt, self.img)
        p.restore()

    def _paint_controls(self, p, R):
        s = R["seg"]
        n = self.SEGS
        gap = 3.0
        w = (s.width() - gap * (n - 1)) / n
        frac = self.pos_ms / self.dur_ms if self.dur_ms > 0 else 0.0
        for i in range(n):
            on = (i + 0.5) / n <= frac
            r = QRectF(s.x() + i * (w + gap), s.y(), w, s.height())
            if on:
                g = QColor(GLOW); g.setAlphaF(0.28)
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawRect(r.adjusted(-1.5, -1.5, 1.5, 1.5))
            c = QColor(CL); c.setAlphaF(1.0 if on else 0.18)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRect(r)
        y = R["row"]
        x = R["x0"]
        lab = _tr("❚❚ ПАУЗА") if self.playing else _tr("▶ ИГРАТЬ")
        self.button(p, "play", QRectF(x, y, 124, 36), lab, tfont(15))
        x += 140
        neon_text(p, QRectF(x, y, 140, 36), Qt.AlignVCenter, f"{fmt_t(self.pos_ms)} / {fmt_t(self.dur_ms)}", tfont(15))
        x1 = R["x1"]
        # громкость справа
        vol_w = 120
        pct = f"{int(round(self.vol * 100))}%"
        neon_text(p, QRectF(x1 - 44, y, 44, 36), Qt.AlignVCenter | Qt.AlignRight, pct, tfont(14))
        vr = QRectF(x1 - 54 - vol_w, y + 15, vol_w, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(143, 233, 255, 60))
        p.drawRect(vr)
        p.setBrush(CL)
        p.drawRect(QRectF(vr.x(), vr.y(), vr.width() * self.vol, vr.height()))
        kx = vr.x() + vr.width() * self.vol
        g = QColor(GLOW); g.setAlphaF(0.5)
        p.setBrush(g)
        p.drawRect(QRectF(kx - 7, vr.y() - 9, 14, 24))
        p.setBrush(CL)
        p.drawRect(QRectF(kx - 5, vr.y() - 7, 10, 20))
        neon_text(p, QRectF(vr.x() - 60, y, 52, 36), Qt.AlignVCenter | Qt.AlignRight, _tr("ЗВУК"), tfont(14))
        lab = _tr("⛶ СВЕРНУТЬ  Esc") if self.fs else _tr("⛶ НА ВЕСЬ ЭКРАН")
        fm = QFontMetrics(tfont(13))
        bw = fm.horizontalAdvance(lab) + 26
        self.button(p, "fs", QRectF(vr.x() - 76 - bw, y + 2, bw, 32), lab, tfont(13))
        self._vol_rect = vr


# ---------------- альбом ----------------
class AlbumWindow(CrtWindow):
    """«О Тимоше»: меню слева (История / Фото / Видео), справа — содержимое, просмотр фото с «‹ Назад»."""
    TABS = ("story", "photo", "video")

    def __init__(self, sfx, tab="story", songs=None):
        a = (QGuiApplication.screenAt(ui.QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        w = int(min(1180, a.width() * 0.9))
        h = int(min(760, a.height() * 0.9))
        super().__init__(sfx, w, h)
        self.songs = songs                 # 2.20: плеер с тремя песнями — внизу, рядом с «Выход»
        self.list_k = Spring(0.0, 170, 20)
        self.sdrag = None                  # "seek" / "vol" — тянем ползунок плеера
        self.tab = tab
        self.sel = Spring(self.TABS.index(tab))
        self.fade = Spring(1.0, 120, 18)
        self.photos = photo_files()
        self.videos = video_items()
        self.thumbs = {}
        self.scroll = {t: Spring(0.0, 140, 20) for t in self.TABS}
        self.big = -1
        self.lb = Spring(0.0, 150, 20)
        self.big_pm = None
        self.big_cache = {}                # (индекс, w, h) → готовая картинка нужного размера
        self.prev_big = -1                 # с какого фото перелистнули (плавная смена)
        self.swap = Spring(1.0, 260, 26)
        self.swap_dir = 1
        self.cells = []                    # (индекс, QRectF) для клика
        self.hover_cell = -1
        self.cell_k = {}

    # --- геометрия ---
    def _geo(self):
        o = QRectF(self.rect()).adjusted(self.M, self.M, -self.M, -self.M)
        scr = o.adjusted(20, 20, -20, -20)
        content = QRectF(scr.x() + 284, scr.y() + 100, scr.right() - 28 - (scr.x() + 284), scr.bottom() - 62 - (scr.y() + 100))
        return o, scr, content

    def header_rect(self):
        return QRectF(0, 0, self.width(), self.M + 20 + 90)

    # --- действия ---
    def set_tab(self, t):
        if t == self.tab:
            return
        self.sfx.play("switch")
        self.tab = t
        self.sel.t = self.TABS.index(t)
        self.fade.v = 0.0
        self.fade.t = 1.0

    def _lb_area(self):
        _, scr, _ = self._geo()
        return scr.adjusted(70, 74, -70, -50)

    def _big_scaled(self, i):
        """Фото сразу нужного размера (с учётом плотности экрана) — рисуется без пересчёта на каждом кадре."""
        n = len(self.photos)
        if not n:
            return None
        i %= n
        area = self._lb_area()
        dpr = self.devicePixelRatioF()
        key = (i, int(area.width()), int(area.height()), dpr)
        pm = self.big_cache.get(key)
        if pm is None:
            src = QPixmap(self.photos[i])
            if src.isNull():
                return None
            pm = src.scaled(int(area.width() * dpr), int(area.height() * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            if len(self.big_cache) > 12:
                self.big_cache.clear()
            self.big_cache[key] = pm
        return pm

    def _preload(self):
        if self.big >= 0:
            for j in (self.big + 1, self.big - 1):
                self._big_scaled(j)

    def open_big(self, i):
        if not self.photos:
            return
        self.sfx.play("switch")
        new = i % len(self.photos)
        if self.big >= 0 and self.lb.v > 0.5 and new != self.big:      # листаем: старое уезжает, новое въезжает
            self.prev_big = self.big
            self.swap_dir = 1 if (i > self.big) else -1
            self.swap.v, self.swap.vel, self.swap.t = 0.0, 0.0, 1.0
        self.big = new
        self.big_pm = self._big_scaled(new)
        self.lb.t = 1.0
        QTimer.singleShot(0, self._preload)              # соседние фото готовим заранее

    def close_big(self):
        self.sfx.play("switch")
        self.lb.t = 0.0

    def press(self, key, pos):
        if key.startswith("tab:"):
            self.set_tab(key[4:])
        elif key == "exit":
            self.sfx.play("exit")
            self.close_with("exit")
        elif key == "lb_back":
            self.close_big()
        elif key in ("lb_prev", "lb_next"):
            self.open_big(self.big + (1 if key == "lb_next" else -1))
        elif key.startswith("vid:"):
            self.sfx.play("switch")
            self.close_with("video:" + key[4:], 220)
        elif key.startswith("sp_") or key.startswith("song:"):
            self._song_press(key)

    def _song_press(self, key):
        sp = self.songs
        if sp is None:
            return
        self._poke()
        if key == "sp_play":
            self.sfx.play("pause")
            sp.toggle()
            return
        self.sfx.play("switch")
        if key == "sp_prev":
            sp.play_index(sp.idx - 1 if sp.pos_ms < 3000 else sp.idx)
        elif key == "sp_next":
            sp.play_index(sp.idx + 1)
        elif key == "sp_list":
            self.list_k.t = 0.0 if self.list_k.t > 0.5 else 1.0
        elif key.startswith("song:"):
            sp.play_index(int(key[5:]))
            self.list_k.t = 0.0

    def press_free(self, e):
        pos = e.position()
        sr, vr = self.__dict__.get("_sp_seek"), self.__dict__.get("_sp_vol")
        if self.songs is not None and sr is not None and sr.adjusted(0, -7, 0, 7).contains(pos) and self.songs.dur_ms > 0:
            self.sdrag = "seek"
            self.songs.seeking = True
            self._sp_drag(pos)
            return
        if self.songs is not None and vr is not None and vr.adjusted(-4, -9, 4, 9).contains(pos):
            self.sdrag = "vol"
            self._sp_drag(pos)
            return
        if self.list_k.t > 0.5:                      # клик мимо плейлиста — он прячется
            self.list_k.t = 0.0
        if self.lb.t > 0.5:
            return
        for i, r in self.cells:
            if r.contains(e.position()):
                self.open_big(i)
                return

    def _poke(self, sec=0.8):
        """2.22: перерисовать сразу и ещё чуть-чуть — плеер меняется и без движения мыши
        (раньше на паузе ползунок звука и кнопка «играть» «зависали», пока не уведёшь курсор)."""
        self.poke_until = max(self.__dict__.get("poke_until", 0.0), time.time() + sec)
        self.update()

    def _sp_drag(self, pos):
        self._poke()
        r = self._sp_seek if self.sdrag == "seek" else self._sp_vol
        k = max(0.0, min(1.0, (pos.x() - r.x()) / max(1.0, r.width())))
        if self.sdrag == "seek":
            self.songs.seek_frac(k)
        else:
            self.songs.set_volume(k)

    def release_free(self, e):
        self._poke()
        if self.sdrag == "seek" and self.songs is not None:
            self.songs.seeking = False
            self.songs.seek_frac(self.songs.pos_ms / max(1, self.songs.dur_ms))
        self.sdrag = None

    def move_free(self, e):
        if self.sdrag is not None:
            self._sp_drag(e.position())
            return
        hc = -1
        if self.lb.t < 0.5:
            for i, r in self.cells:
                if r.contains(e.position()):
                    hc = i
                    break
        if hc != self.hover_cell:
            self.hover_cell = hc
            if self.hot is None:
                self.setCursor(Qt.PointingHandCursor if hc >= 0 else Qt.ArrowCursor)

    def wheelEvent(self, e):
        if self.lb.t > 0.5:
            return
        sc = self.scroll[self.tab]
        sc.t = max(0.0, min(self._max_scroll(), sc.t - e.angleDelta().y() * 0.9))

    def keyPressEvent(self, e):
        k = e.key()
        if self.lb.t > 0.5:
            if k in (Qt.Key_Escape, Qt.Key_Backspace):
                self.close_big()
            elif k in (Qt.Key_Left, Qt.Key_Right):
                self.open_big(self.big + (1 if k == Qt.Key_Right else -1))
            return
        if k == Qt.Key_Escape:
            self.sfx.play("exit")
            self.close_with("exit")
        elif k in (Qt.Key_Up, Qt.Key_Down):
            i = self.TABS.index(self.tab) + (1 if k == Qt.Key_Down else -1)
            if 0 <= i < len(self.TABS):
                self.set_tab(self.TABS[i])

    def step(self, dt):
        busy = self.sel.step(dt)
        busy = self.fade.step(dt) or busy
        busy = self.lb.step(dt) or busy
        busy = self.swap.step(dt) or busy
        busy = self.list_k.step(dt) or busy
        if self.songs is not None and self.songs.playing:
            busy = True                              # время, полоса и эквалайзер плеера
        if time.time() < self.__dict__.get("poke_until", 0.0):
            busy = True
        for sc in self.scroll.values():
            busy = sc.step(dt) or busy
        for i in set(self.cell_k) | {self.hover_cell}:
            want = 1.0 if i == self.hover_cell else 0.0
            cur = self.cell_k.get(i, 0.0)
            if abs(want - cur) > 0.003:
                self.cell_k[i] = cur + (want - cur) * min(1.0, dt * (14 if want > cur else 6))
                busy = True
        if self.lb.t == 0.0 and self.lb.v < 0.01 and self.big >= 0:
            self.big, self.big_pm, self.prev_big = -1, None, -1
        return busy

    # --- содержимое: высота для прокрутки ---
    def _content_h(self):
        _, _, c = self._geo()
        if self.tab == "photo":
            cw = (c.width() - 18 - 3 * 14) / 4
            rows = (len(self.photos) + 3) // 4
            return rows * (cw * 9 / 16 + 14)
        if self.tab == "video":
            cw = (c.width() - 18 - 16) / 2
            return ((len(self.videos) + 2) // 2) * (cw * 9 / 16 + 44)
        return self._story_h(c.width())

    def _max_scroll(self):
        _, _, c = self._geo()
        return max(0.0, self._content_h() - c.height() + 8)

    def _story_photo_size(self, w):
        pw = min(440.0, (w - 62 - 40) * 0.62)
        return pw, pw * 9 / 16

    def _story_h(self, w):
        h = 0.0
        fm = QFontMetrics(qfont())
        for i, (text, _, _) in enumerate(QUOTES):
            h += text_h(fm, w - 62 - 40, text) + 16 + 14 + 30 + 22
            if self._story_pm(i, w) is not None:
                h += self._story_photo_size(w)[1] + 18
        return h

    def _story_pm(self, i, w):
        if i >= len(STORY_PHOTOS):
            return None
        path = about_dir("story", STORY_PHOTOS[i])
        if not os.path.exists(path):
            return None
        pw, ph = self._story_photo_size(w)
        pm = self._thumb(path, pw, ph)
        return None if pm.isNull() else pm

    def _thumb(self, path, w, h):
        key = (path, int(w), int(h))
        pm = self.thumbs.get(key)
        if pm is None:
            src = QPixmap(path)
            dpr = self.devicePixelRatioF()
            if not src.isNull():
                pm = src.scaled(int(w * dpr), int(h * dpr), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
            else:
                pm = QPixmap()
            self.thumbs[key] = pm
        return pm

    # --- рисование ---
    def paintEvent(self, _):
        p = begin_clear(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        self.btns = {}
        self.cells = []
        o, scr, c = self._geo()

        def bg(q):
            _, sp2 = paint_screen(q, o)
            paint_scan(q, sp2, scr)       # развёртка под содержимым: фото без эффектов
            hb = QRectF(scr.x() + 16, scr.y() + 14, scr.width() - 32, 66)
            neon_rect(q, hb, 1.0)
            neon_text(q, QRectF(hb.x() + 22, hb.y(), 320, hb.height()), Qt.AlignVCenter, _tr("О ТИМОШЕ"), tfont(30, 106))
            tw = QFontMetrics(tfont(30, 106)).horizontalAdvance(_tr("О ТИМОШЕ"))
            neon_text(q, QRectF(hb.x() + 46 + tw, hb.y(), 240, hb.height()), Qt.AlignVCenter, _tr("ДОСТУП РАЗРЕШЁН"),
                      tfont(11, 110))
            VideoWindow._paint_logo(self, q, hb)
            dv = QColor(CL); dv.setAlphaF(0.35)
            q.setPen(QPen(dv, 2))
            q.drawLine(QPointF(scr.x() + 258, scr.y() + 104), QPointF(scr.x() + 258, scr.bottom() - 58))
        p.drawPixmap(0, 0, self.static_bg(bg))
        sp = QPainterPath()
        sp.addRoundedRect(scr, 16, 16)
        # меню
        names = {"story": _tr("ИСТОРИЯ"), "photo": _tr("ФОТО"), "video": _tr("ВИДЕО")}
        mx, my = scr.x() + 28, scr.y() + 112
        sy = my + self.sel.v * 56
        neon_rect(p, QRectF(mx, sy, 210, 44), 1.0, QColor(80, 210, 255, 22))
        for i, t in enumerate(self.TABS):
            r = QRectF(mx, my + i * 56, 210, 44)
            self.btns["tab:" + t] = r
            k = self.hk.get("tab:" + t, 0.0)
            if k > 0.01 and t != self.tab:
                c0 = QColor(CL); c0.setAlphaF(0.4 * k)
                p.setPen(QPen(c0, 2))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r)
            neon_text(p, r.adjusted(16, 0, 0, 0), Qt.AlignVCenter, names[t], tfont(22, 104))
        # содержимое
        p.save()
        p.setClipRect(c.adjusted(-6, -1, 6, 4))
        p.setOpacity(max(0.0, min(1.0, self.fade.v)))
        off = self.scroll[self.tab].v
        dy = (1.0 - min(1.0, self.fade.v)) * 14
        if self.tab == "story":
            self._paint_story(p, c, off, dy)
        elif self.tab == "photo":
            self._paint_photos(p, c, off, dy)
        else:
            self._paint_videos(p, c, off, dy)
        p.restore()
        # полоса прокрутки
        mx_s = self._max_scroll()
        if mx_s > 1:
            tr = QRectF(c.right() + 10, c.y(), 6, c.height())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(143, 233, 255, 30))
            p.drawRect(tr)
            hgt = max(40.0, tr.height() * c.height() / (c.height() + mx_s))
            ty = tr.y() + (tr.height() - hgt) * min(1.0, self.scroll[self.tab].v / mx_s)
            p.setBrush(CL)
            p.drawRect(QRectF(tr.x(), ty, tr.width(), hgt))
        # низ: плеер с песнями и «Выход»
        fy = scr.bottom() - 32
        lab = _tr("ВЫХОД  Esc")
        bw = QFontMetrics(tfont(14)).horizontalAdvance(lab) + 26
        exit_r = QRectF(scr.right() - 28 - bw, fy - 16, bw, 32)
        foot = {"story": _tr("▶ ИСТОРИЯ — две записи"),
                "photo": _tr("▶ ФОТО — {n} шт.").format(n=len(self.photos)),
                "video": _tr("▶ ВИДЕО — {n} записи").format(n=len(self.videos))}[self.tab].upper()
        ff = tfont(13)
        neon_text(p, QRectF(scr.x() + 28, fy - 14, scr.width() * 0.5, 28), Qt.AlignVCenter, foot, ff)
        if self.songs is not None and self.songs.songs:     # плеер — между надписью и «Выход»
            left = scr.x() + 28 + QFontMetrics(ff).horizontalAdvance(foot) + 8
            self._paint_songs(p, scr, fy, left, exit_r.x() - 20)
        self.button(p, "exit", exit_r, lab, tfont(14))
        if self.lb.v > 0.01 and self.big >= 0:
            self._paint_lightbox(p, scr, sp)
        p.end()

    def _paint_songs(self, p, scr, fy, left, right):
        """Плеер внизу альбома: назад / играть / вперёд, название и исполнитель, перемотка, эквалайзер,
        «Плейлист» (три песни выезжают вверх) и громкость."""
        sp = self.songs
        lab = "♪ " + _tr("ПЛЕЙЛИСТ")
        lw = QFontMetrics(tfont(12)).horizontalAdvance(lab) + 24
        vw = 76.0
        fixed = 144 + 14 + 36 + lw + 18 + vw            # всё, кроме полосы с названием
        tw = max(110.0, min(230.0, right - left - fixed))
        total = fixed + tw
        x = left + max(0.0, (right - left - total) / 2)   # плеер по центру между надписью и «Выход»
        y = fy - 17
        self.button(p, "sp_prev", QRectF(x, y, 36, 34), "|◀", tfont(12))
        self.button(p, "sp_play", QRectF(x + 42, y, 44, 34), "❚❚" if sp.playing else "▶", tfont(15))
        self.button(p, "sp_next", QRectF(x + 92, y, 36, 34), "▶|", tfont(12))
        tx = x + 144
        title = sp.songs[sp.idx][1].upper()
        neon_text(p, QRectF(tx, y - 3, tw, 20), Qt.AlignVCenter, title, tfont(14))
        neon_text(p, QRectF(tx, y + 15, tw + 40, 14), Qt.AlignVCenter,
                  SONG_ARTIST.upper() + "  ·  %s / %s" % (fmt_t(sp.pos_ms), fmt_t(sp.dur_ms)), tfont(9, 110), CL, 0.25)
        seg = QRectF(tx, y + 31, tw, 5)
        self._sp_seek = seg
        n, gap = max(12, int(tw / 8)), 2.0
        sw = (seg.width() - gap * (n - 1)) / n
        frac = sp.pos_ms / sp.dur_ms if sp.dur_ms > 0 else 0.0
        p.setPen(Qt.NoPen)
        for i in range(n):
            c = QColor(CL); c.setAlphaF(1.0 if (i + .5) / n <= frac else 0.18)
            p.setBrush(c)
            p.drawRect(QRectF(seg.x() + i * (sw + gap), seg.y(), sw, seg.height()))
        ex = tx + tw + 14
        for j in range(5):
            hgt = (4 + 16 * abs(math.sin(time.time() * (2.6 + j * 0.7) + j))) if sp.playing else 3
            p.fillRect(QRectF(ex + j * 6, y + 30 - hgt, 4, hgt), CL)
        lr = QRectF(ex + 36, y + 1, lw, 32)
        self.button(p, "sp_list", lr, lab, tfont(12))
        vx = lr.right() + 18
        vr = QRectF(vx, y + 20, vw, 5)
        self._sp_vol = vr
        neon_text(p, QRectF(vx, y - 2, vw + 40, 16), Qt.AlignVCenter, _tr("ЗВУК") + " %d%%" % int(sp.vol * 100),
                  tfont(9, 110), CL, 0.25)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(143, 233, 255, 60))
        p.drawRect(vr)
        p.setBrush(CL)
        p.drawRect(QRectF(vr.x(), vr.y(), vr.width() * sp.vol, vr.height()))
        p.drawRect(QRectF(vr.x() + vr.width() * sp.vol - 4, vr.y() - 6, 8, 17))
        # плейлист выезжает вверх над кнопкой
        k = self.list_k.v
        if k > 0.02:
            rows = len(sp.songs)
            pw = 360
            ph = (rows * 44 + 14) * k
            box = QRectF(min(lr.x(), scr.right() - 28 - pw), y - 10 - ph, pw, ph)
            path = QPainterPath()
            path.addRoundedRect(box, 10, 10)
            p.save()
            p.setOpacity(min(1.0, k * 1.4))
            neon_path(p, path, 2.0, 1.0, QColor(8, 22, 26, 242))
            p.setClipPath(path)
            for i, (_, name) in enumerate(sp.songs):
                r = QRectF(box.x() + 7, box.bottom() - 7 - 44 * (rows - i), pw - 14, 38)
                key = "song:%d" % i
                self.btns[key] = r
                hk = self.hk.get(key, 0.0)
                cur = i == sp.idx
                if cur or hk > 0.02:
                    cc = QColor(CL); cc.setAlphaF(0.18 if cur else 0.1 * hk)
                    p.fillRect(r, cc)
                    if cur:
                        neon_rect(p, r, 0.8)
                neon_text(p, QRectF(r.x() + 12, r.y(), 24, r.height()), Qt.AlignVCenter, "%d" % (i + 1), tfont(14))
                neon_text(p, QRectF(r.x() + 38, r.y(), 170, r.height()), Qt.AlignVCenter, name.upper(), tfont(14))
                if cur and sp.playing:
                    for j in range(4):
                        hgt = 5 + 10 * abs(math.sin(time.time() * (3 + j) + j))
                        p.fillRect(QRectF(r.right() - 40 + j * 7, r.center().y() + 8 - hgt, 4, hgt), CL)
                else:
                    neon_text(p, QRectF(r.right() - 150, r.y(), 140, r.height()), Qt.AlignVCenter | Qt.AlignRight,
                              SONG_ARTIST.upper(), tfont(10, 110), CL, 0.2)
            p.restore()
            if k < 0.5:
                for i in range(rows):
                    self.btns.pop("song:%d" % i, None)

    def _paint_story(self, p, c, off, dy):
        y = c.y() - off + dy
        fq = qfont()
        fm = QFontMetrics(fq)
        for qi, (text, who, sub) in enumerate(QUOTES):
            th = text_h(fm, c.width() - 62 - 40, text)
            h = th + 16 + 14 + 30
            spm = self._story_pm(qi, c.width())
            pw, ph = self._story_photo_size(c.width())
            if spm is not None:
                h += ph + 18
            box = QRectF(c.x(), y, c.width() - 20, h)
            g = QLinearGradient(box.topLeft(), box.topRight())
            g.setColorAt(0, QColor(80, 210, 255, 20)); g.setColorAt(0.7, QColor(80, 210, 255, 0))
            p.fillRect(box, QBrush(g))
            lc = QColor(CL); lc.setAlphaF(0.5)
            p.setPen(QPen(lc, 2))
            p.drawLine(box.topLeft(), box.bottomLeft())
            neon_text(p, QRectF(box.x() + 6, box.y() - 6, 56, 80), Qt.AlignHCenter | Qt.AlignTop, "“", tfont(84, 100), CL, 0.9)
            p.setFont(fq)
            p.setPen(CL_TXT)
            p.drawText(QRectF(box.x() + 68, box.y() + 16, c.width() - 62 - 40, th + 4), Qt.TextWordWrap, text)
            ay = box.y() + 16 + th + 10
            neon_text(p, QRectF(box.x() + 68, ay, 200, 22), Qt.AlignVCenter, who, tfont(13, 112))
            if sub:
                wx = QFontMetrics(tfont(13, 112)).horizontalAdvance(who) + 8
                p.setOpacity(p.opacity() * 0.6)
                neon_text(p, QRectF(box.x() + 68 + wx, ay, 300, 22), Qt.AlignVCenter, sub, tfont(13, 112))
                p.setOpacity(p.opacity() / 0.6)
            if spm is not None:                  # фото в рамке с тонкой неоновой линией
                fr = QRectF(box.x() + 68, ay + 32, pw, ph)
                p.save()
                p.setClipRect(fr, Qt.IntersectClip)
                p.drawPixmap(fr, spm, QRectF(spm.rect()))
                p.restore()
                path = QPainterPath()
                path.addRect(fr.adjusted(-5, -5, 5, 5))
                neon_path(p, path, 1.2, 0.85)
            y += h + 22

    def _paint_photos(self, p, c, off, dy):
        if not self.photos:
            neon_text(p, c, Qt.AlignCenter, _tr("Положи фото в папку assets/about/photos"), jfont(16), CL_TXT, 0.2)
            return
        cw = (c.width() - 18 - 3 * 14) / 4
        ch = cw * 9 / 16
        for i, path in enumerate(self.photos):
            r = QRectF(c.x() + (i % 4) * (cw + 14) + 2, c.y() + (i // 4) * (ch + 14) - off + dy + 2, cw, ch)
            if r.bottom() < c.y() - 10 or r.y() > c.bottom() + 10:
                continue
            k = self.cell_k.get(i, 0.0)
            rr = r.adjusted(-3 * k, -3 * k, 3 * k, 3 * k)
            pm = self._thumb(path, cw, ch)
            p.save()
            p.setClipRect(rr, Qt.IntersectClip)
            if not pm.isNull():
                p.drawPixmap(QRectF(rr.center().x() - rr.width() / 2, rr.center().y() - rr.height() / 2, rr.width(), rr.height()),
                             pm, QRectF(pm.rect()))
            p.restore()
            neon_rect(p, rr, 0.45 + 0.55 * k)
            vis = r.intersected(c)
            if vis.height() > ch * 0.5:
                self.cells.append((i, vis))

    def _paint_videos(self, p, c, off, dy):
        cw = (c.width() - 18 - 16) / 2
        ch = cw * 9 / 16
        for j, (n, path, title, poster) in enumerate(self.videos):
            r = QRectF(c.x() + (j % 2) * (cw + 16) + 2, c.y() + (j // 2) * (ch + 44) - off + dy + 2, cw, ch)
            pm = self._thumb(poster, cw, ch) if os.path.exists(poster) else QPixmap()
            key = "vid:%d" % n
            self.btns[key] = r
            k = self.hk.get(key, 0.0)
            rr = r.adjusted(-3 * k, -3 * k, 3 * k, 3 * k)
            p.save()
            p.setClipRect(rr, Qt.IntersectClip)
            if not pm.isNull():
                p.drawPixmap(rr, pm, QRectF(pm.rect()))
            p.fillRect(rr, QColor(0, 10, 14, int(90 * (1 - k))))
            p.restore()
            neon_rect(p, rr, 0.5 + 0.5 * k)
            lab = "▶ " + _tr("ЗАПИСЬ") + " %d" % n
            bw = QFontMetrics(tfont(16)).horizontalAdvance(lab) + 30
            br = QRectF(rr.center().x() - bw / 2, rr.center().y() - 19, bw, 38)
            fill = QColor(CL)
            fill.setAlphaF(0.85 * k)
            neon_rect(p, br, 1.0, fill if k > 0.02 else QColor(8, 22, 26, 200))
            neon_text(p, br, Qt.AlignCenter, lab, tfont(16), QColor("#061215") if k > 0.5 else CL, 0.0 if k > 0.5 else 0.5)
            neon_text(p, QRectF(r.x(), r.bottom() + 8, r.width(), 22), Qt.AlignVCenter, title.upper(), tfont(12, 110))

    def _paint_lightbox(self, p, scr, sp):
        k = max(0.0, min(1.0, self.lb.v))
        p.save()
        p.setClipPath(sp)
        p.setOpacity(k)
        p.fillRect(scr, QColor(3, 10, 12, 235))
        area = self._lb_area()
        sw = max(0.0, min(1.0, self.swap.v))

        def photo(pm, alpha, dx):
            if pm is None or pm.isNull() or alpha <= 0.01:
                return
            dpr = pm.devicePixelRatio() or 1.0
            w, h = pm.width() / dpr, pm.height() / dpr
            s = 0.94 + 0.06 * k
            w, h = w * s, h * s
            tgt = QRectF(area.center().x() - w / 2 + dx, area.center().y() - h / 2, w, h)
            p.save()
            p.setOpacity(p.opacity() * alpha)
            p.drawPixmap(tgt, pm, QRectF(pm.rect()))
            neon_rect(p, tgt, 1.0)
            p.restore()
        if sw < 0.999 and self.prev_big >= 0:
            photo(self._big_scaled(self.prev_big), 1.0 - sw, -40 * sw * self.swap_dir)
        photo(self.big_pm, sw if self.prev_big >= 0 and sw < 0.999 else 1.0,
              40 * (1.0 - sw) * self.swap_dir if self.prev_big >= 0 and sw < 0.999 else 0.0)
        bw = QFontMetrics(tfont(15)).horizontalAdvance(_tr("‹ НАЗАД")) + 28
        self.button(p, "lb_back", QRectF(scr.x() + 24, scr.y() + 20, bw, 36), _tr("‹ НАЗАД"), tfont(15))
        neon_text(p, QRectF(scr.right() - 200, scr.y() + 20, 176, 36), Qt.AlignVCenter | Qt.AlignRight,
                  _tr("ФОТО {i} / {n}").format(i=self.big + 1, n=len(self.photos)), tfont(12, 110))
        if len(self.photos) > 1:
            self.button(p, "lb_prev", QRectF(scr.x() + 18, area.center().y() - 26, 40, 52), "‹", tfont(24))
            self.button(p, "lb_next", QRectF(scr.right() - 58, area.center().y() - 26, 40, 52), "›", tfont(24))
        p.restore()
        if k < 0.5:
            for key in ("lb_back", "lb_prev", "lb_next"):
                self.btns.pop(key, None)


# ---------------- облачко с вопросом у головы Тимоши ----------------
class AskCloud(QWidget):
    """Реплика Тимоши в его обычном облачке + кнопки-пилюли под ним (или без кнопок)."""
    picked = Signal(int)
    CLOUD_H, TAIL = 80, 30

    def __init__(self, sfx=None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.sfx = sfx
        self.text = ""
        self.left_tail = True
        self.f = font(17, QFont.DemiBold)
        self.btns = []
        self.anim = None

    def show_for(self, cat, text, labels=()):
        for b in self.btns:
            b.deleteLater()
        self.btns = []
        self.text = text
        fm = QFontMetrics(self.f)
        cw = max(fm.horizontalAdvance(text) + 2 * 36 + 10, 240)
        bh = 40 if labels else 0
        for i, lab in enumerate(labels):
            b = PillButton(lab, "paw" if i == 0 and len(labels) > 1 else ("fwd" if len(labels) == 1 else "close"),
                           parent=self, primary=(i == 0), click_sound=self.sfx is not None)
            b.setFixedHeight(38)
            b.clicked.connect(lambda i=i: self._pick(i))
            self.btns.append(b)
        bw = sum(QFontMetrics(font(14, QFont.Bold)).horizontalAdvance(lab) + 64 for lab in labels) + 10 * max(0, len(labels) - 1)
        w = max(cw, bw + 70)
        h = self.CLOUD_H + self.TAIL + (bh + 10 if labels else 0)
        self.setFixedSize(int(w), int(h))
        x0 = 54
        for b, lab in zip(self.btns, labels):
            bwi = QFontMetrics(font(14, QFont.Bold)).horizontalAdvance(lab) + 64
            b.setGeometry(int(x0), self.CLOUD_H + 8, int(bwi), 38)
            b.show()
            x0 += bwi + 10
        k = cat.k
        right = cat.mapToGlobal(QPoint(int(300 * k), int(78 * k)))
        scr = QGuiApplication.screenAt(right) or QGuiApplication.primaryScreen()
        area = scr.availableGeometry()
        self.left_tail = right.x() + w - 10 <= area.right()
        x = right.x() - 12 if self.left_tail else cat.mapToGlobal(QPoint(int(140 * k), 0)).x() - w + 12
        y = max(area.top() + 2, right.y() - h)
        x = max(area.left() + 2, min(x, area.right() - w - 2))
        end, start = QPoint(int(x), int(y)), QPoint(int(x), int(y) + 14)
        ui.retire_anim(self.anim)
        self.anim = None
        self.setWindowOpacity(0.0)
        self.move(start)
        self.show()
        self.raise_()
        g = QParallelAnimationGroup(self)
        for prop, a, b, ms, curve in ((b"pos", start, end, 440, QEasingCurve.OutBack),
                                      (b"windowOpacity", 0.0, 1.0, 260, QEasingCurve.OutCubic)):
            an = QPropertyAnimation(self, prop, g)
            an.setDuration(ms); an.setStartValue(a); an.setEndValue(b); an.setEasingCurve(curve)
            g.addAnimation(an)
        self.anim = g
        g.start()
        self.update()

    def _pick(self, i):
        if self.sfx is not None:
            self.sfx.play("switch")
        self.picked.emit(i)

    def fade_out(self, ms=260):
        if not self.isVisible():
            return
        ui.retire_anim(self.anim)
        self.anim = None
        an = QPropertyAnimation(self, b"windowOpacity", self)
        an.setDuration(ms); an.setStartValue(self.windowOpacity()); an.setEndValue(0.0)
        an.finished.connect(self.hide)
        self.anim = an
        an.start()

    def paintEvent(self, _):
        p = begin_clear(self)
        w = self.width()
        r = QRectF(4, 4, w - 8, self.CLOUD_H - 6)
        paint_cloud(p, r, long=True)
        # хвостик пузырьками — к голове Тимоши (под кнопками, если они есть — слева от них)
        by = self.height() - self.TAIL
        bx = (22, 12) if self.left_tail else (w - 22, w - 12)
        for (cx, cy, rr) in ((bx[0], by + 6, 7.0), (bx[1], by + 20, 4.5)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(80, 70, 90, 30))
            p.drawEllipse(QPointF(cx, cy + 2), rr, rr)
            p.setBrush(CREAM)
            p.setPen(QPen(EDGE, 1.2))
            p.drawEllipse(QPointF(cx, cy), rr, rr)
        p.setFont(self.f)
        p.setPen(INK)
        p.drawText(r.adjusted(0, 2, 0, 0), Qt.AlignCenter, self.text)


# ---------------- маленький плеер с тремя песнями (внизу экрана, пока открыт альбом) ----------------
SONGS = (("1_gvozd.mp3", _tr("Гвоздь")), ("2_hodim.mp3", _tr("Ходим по краю")), ("3_raduga.mp3", _tr("Радуга")))
SONG_ARTIST = _tr("Дмитрий Блинов")


def song_items():
    return [(about_dir("music", fn), title) for fn, title in SONGS if os.path.exists(about_dir("music", fn))]


class SongPlayer(QObject):
    """Три песни для «Обо мне». Живёт в сценарии (не в окне), поэтому музыка не прерывается,
    когда открываешь видео из альбома и возвращаешься."""

    def __init__(self, cat=None):
        super().__init__()
        self.cat = cat
        self.songs = song_items()
        self.idx = 0
        self.pos_ms = self.dur_ms = 0
        self.playing = False
        self.vol = 0.6
        self.player = None
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.audio.setVolume(self.vol)
            self.player.setAudioOutput(self.audio)
            self.player.positionChanged.connect(self._pos)
            self.player.durationChanged.connect(lambda ms: setattr(self, "dur_ms", ms))
            self.player.mediaStatusChanged.connect(self._status)
            if self.songs:
                self.player.setSource(QUrl.fromLocalFile(self.songs[0][0]))
        except Exception as e:
            print("плеер песен не запустился:", e)
            self.player = None
        self.seeking = False

    def _pos(self, ms):
        if not self.seeking:
            self.pos_ms = ms

    def _status(self, st):
        try:
            from PySide6.QtMultimedia import QMediaPlayer
            if st == QMediaPlayer.MediaStatus.EndOfMedia:
                self.play_index(self.idx + 1)          # по кругу: Гвоздь → Ходим по краю → Радуга → …
        except Exception:
            pass

    def _pause_others(self):
        """Музыка Тимоши (Мои треки / ТимошаPlay) на паузу, чтобы не играли вместе."""
        try:
            pl = self.cat.music.playing_player() if self.cat is not None else None
            if pl is not None and pl.playing():
                pl.play_pause()
        except Exception:
            pass

    def play_index(self, i):
        if not self.songs or self.player is None:
            return
        self.idx = i % len(self.songs)
        self.player.setSource(QUrl.fromLocalFile(self.songs[self.idx][0]))
        self.pos_ms = 0
        self._pause_others()
        self.player.play()
        self.playing = True

    def toggle(self):
        if self.player is None or not self.songs:
            return
        if self.playing:
            self.player.pause()
        else:
            self._pause_others()
            self.player.play()
        self.playing = not self.playing

    def pause(self):
        if self.player is not None and self.playing:
            self.player.pause()
            self.playing = False

    def stop(self):
        self.pause()

    def seek_frac(self, k):
        self.pos_ms = int(max(0.0, min(1.0, k)) * self.dur_ms)
        if self.player is not None:
            self.player.setPosition(self.pos_ms)

    def set_volume(self, v):
        self.vol = max(0.0, min(1.0, v))
        try:
            self.audio.setVolume(self.vol)
        except Exception:
            pass


# ---------------- сценарий ----------------
class AboutFlow(QObject):
    """Весь блок «Обо мне» от нажатия лапки до выхода."""

    def __init__(self, cat):
        super().__init__()
        self.cat = cat
        self.sfx = Sfx(cat)
        self.ask = AskCloud(self.sfx)
        self.ask.picked.connect(self._picked)
        self.on_pick = None
        self.active = False
        self.win = None
        self.songs = None                 # 2.20: три песни — плеер внизу альбома
        self.wait_t0 = 0.0
        self.poll = QTimer(self)
        self.poll.timeout.connect(self._poll)

    # --- начало: убрать вещи под стол ---
    def start(self):
        if self.active:
            if self.win is not None:
                self.win.raise_()
                self.win.activateWindow()
            return
        self.active = True
        self.sfx.play("switch")
        cat = self.cat
        cat.about_mode = True
        try:
            cat._close_popups()
        except Exception:
            pass
        try:
            cat.speech.fade_out()
        except Exception:
            pass
        cat.y2k.clear = True
        cat.last_activity = time.time()
        self.first = not cat.about_seen
        self.wait_t0 = time.time()
        self.poll.start(100)

    def _poll(self):
        y = self.cat.y2k
        cleared = not y.props and y.swap is None and y.hp <= 0.02 and y.glasses <= 0.001
        if cleared or time.time() - self.wait_t0 > 7.0:
            self.poll.stop()
            QTimer.singleShot(450, self._hello)

    def _talk(self, text, labels=(), cb=None, hold=0):
        """Реплика: «мяу», рот говорит, облачко всплывает. hold — через сколько мс убрать (без кнопок)."""
        cat = self.cat
        cat.play_meow(force=True)
        now = time.time()
        cat.speak_until = now + 1.1
        cat.greet_until = now + 30
        cat.last_activity = now
        self.on_pick = cb
        self.ask.show_for(cat, text, labels)
        if hold:
            QTimer.singleShot(hold, lambda: (self.ask.fade_out(), cb() if cb else None))
            self.on_pick = None

    def _picked(self, i):
        cb, self.on_pick = self.on_pick, None
        if cb:
            cb(i)

    def _hello(self):
        if not self.active:
            return
        self._talk(_tr("Мяу! Привет, это я — Тимоша.") if self.first else _tr("Мяу! Снова привет."),
                   (_tr("Дальше"),), lambda i: self._ask())

    def _ask(self):
        self._talk(_tr("Хочешь узнать обо мне побольше?") if self.first else _tr("Хочешь посмотреть, узнать обо мне побольше?"),
                   (_tr("Да"), _tr("Не сейчас")), self._answer)

    def _answer(self, i):
        if i == 0:
            if self.first:
                self._talk(_tr("Мур! Тогда смотри — вот моя история."), (), lambda: self._video(1, "first"), hold=1700)
            else:
                self._talk(_tr("Мяу! Пойдём, покажу альбом."), (), lambda: self._album("story"), hold=1500)
        else:
            self._talk(_tr("Хорошо, может, в другой раз. Мяу."), (), self.finish, hold=1600)

    # --- окна ---
    def _video(self, n, mode):
        items = {k: (path, title) for k, path, title, _ in video_items()}
        if n not in items:
            if mode == "first":
                self._seen()
            self._album("video" if mode == "album" else "story", autoplay=(mode == "first"))
            return
        path, title = items[n]
        self.ask.fade_out()
        if self.songs is not None:
            self.songs.pause()             # видео со своим звуком — песни на паузу
        self._hush()                       # 2.24: и музыку, что играла до «Обо мне», тоже
        vol = 0.4 if mode == "first" else min(1.0, max(0.3, self.cat.meow_vol))    # 2.24: первый показ — 40%
        w = VideoWindow(self.sfx, path, title, n, mode, vol=vol)
        w.closed.connect(lambda reason: self._video_done(mode, reason))
        self.win = w
        w.start()

    def _hush(self):
        """Ставим на паузу то, что играет: плеер Тимоши (Мои треки / ТимошаPlay) и музыку в Windows."""
        try:
            m = self.cat.music
            pl = m.playing_player()
            if pl is not None and pl.playing():
                pl.play_pause()
            elif (m.media.info or {}).get("playing"):
                m.media.play_pause()
        except Exception:
            pass

    def _video_done(self, mode, reason):
        self.win = None
        if mode == "first":
            self._seen()
        if reason == "close":                     # Esc — полный выход из блока
            self.finish()
        elif mode == "album":
            self._album("video")
        else:
            self._album("story", autoplay=(mode == "first"))

    def _album(self, tab, autoplay=False):
        """autoplay — 2.22: сразу после первого показа видео играет «Гвоздь»; в другие разы — нет."""
        self.ask.fade_out()
        if self.songs is None and song_items():
            self.songs = SongPlayer(self.cat)
        w = AlbumWindow(self.sfx, tab, self.songs)
        w.closed.connect(self._album_done)
        self.win = w
        w.show_centered()
        if autoplay and self.songs is not None and not self.songs.playing:
            sp = self.songs

            def go():
                if self.win is w and not sp.playing:
                    sp.set_volume(0.4)               # 2.23.1: первый раз — тихо, 40%
                    sp.play_index(0)
                    w._poke()
            QTimer.singleShot(450, go)              # когда окно уже проявилось

    def _album_done(self, reason):
        self.win = None
        if reason.startswith("video:"):
            self._video(int(reason[6:]), "album")
        else:
            self.finish()

    def _seen(self):
        if not self.cat.about_seen:
            self.cat.about_seen = True
            try:
                self.cat._save()
            except Exception:
                pass

    def finish(self):
        """Выход: облачко прячется, вещи возвращаются на стол."""
        self.ask.fade_out()
        self.poll.stop()
        cat = self.cat
        cat.y2k.clear = False
        cat.about_mode = False
        cat.greet_until = time.time() + 2.0
        cat.last_activity = time.time()
        self.active = False
        self.win = None
        if self.songs is not None:
            self.songs.stop()
