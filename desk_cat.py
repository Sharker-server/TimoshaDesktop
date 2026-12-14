# -*- coding: utf-8 -*-
"""
TimoshaDesktop — котик Тимоша на рабочем столе.

 • лапа с мышкой повторяет движение твоего курсора, при клике жмёт кнопку
 • когда ты говоришь в микрофон, Тимоша открывает рот
 • при нажатии клавиш стучит лапкой по клавиатуре
 • если долго ничего не трогать — грустит, плачет, потом засыпает;
   когда вернёшься — удивляется «о!»
 • погладь его курсором (води туда-сюда по голове) — радуется, летят сердечки
 • смеёшься в микрофон — смеётся вместе с тобой
 • правая кнопка — над головой облачка: Поиск, Поболтать, Музыка, Напомнить, Настройки
 • левый клик — сразу плеер с текущей песней (в настройках можно поменять местами)
 • напоминалки, горячие клавиши, «не мешать» в полноэкранных играх,
   шалости от скуки (умывается, чешет ушко, ловит муху, зевает), комментарии к песням

Управление:
 • перетаскивание левой кнопкой — переместить
 • колёсико над котиком или ползунок в настройках — размер
"""
import sys, os, json, math, random, time, zlib
from i18n import _tr

import applog
from applog import log
import audio
import ui

from PySide6.QtCore import (Qt, QTimer, QPointF, QRectF, QSettings, QPoint, QRect, QPropertyAnimation, QEasingCurve,
                            QObject, Signal, QSize)
from PySide6.QtGui import (QPainter, QColor, QPen, QPainterPath, QLinearGradient, QFont,
                           QCursor, QPixmap, QTransform, QGuiApplication, QIcon, QAction)
from PySide6.QtWidgets import QApplication, QWidget, QSystemTrayIcon, QMenu

from media import Media
from audio import Mic
from player import LocalPlayer, TimoshaPlayer
from ui import (CloudMenu, SearchBar, MusicPanel, SettingsPanel, ChatPanel, SpeechCloud, ReminderPanel,
                ReminderAlert, Confetti, ServicePicker, ServiceSettings, CropDialog, apply_theme)
import services as S
from reminders import Reminders, when_text
from winsys import Hotkeys, fullscreen_app, load_keys, dump_keys, left_mouse_down
from y2k import Y2K
import skin
import xmas

# --- необязательные зависимости: без них котик всё равно работает ---
try:
    from pynput import keyboard as pk_keyboard, mouse as pk_mouse
except Exception:
    pk_keyboard = pk_mouse = None

APP = "TimoshaDesktop"              # в Lite-версии меняется на "TimoshaDesktop-Lite" (свои настройки)
HELLO = _tr("Привет, я соскучился!")
BYE = _tr("Возвращайся скорее!")

# простой: грустит через N минут (в настройках), плачет через 3N, засыпает через 5N
TRAY_BYE = (
    (_tr("Тимоша спрятался 🐾"), _tr("Я тут, в уголке у часов. Нажми на меня — и я вернусь!")),
    (_tr("Мур, я в трее"), _tr("Подремлю рядышком с часами. Позови, когда соскучишься.")),
    (_tr("Тимоша отдыхает"), _tr("Свернулся клубочком в трее. Один клик — и я снова с тобой.")),
    (_tr("Я никуда не делся!"), _tr("Сижу в трее и жду. Нажми на значок, чтобы я вернулся.")),
)
VERSION = "3.2"
MUSIC_TALK = (                       # реплики, когда заиграла новая песня ({a} — исполнитель, {t} — название)
    _tr("О, {a}! Это я люблю 🎵"), _tr("Мур, хорошая песня 🎶"), _tr("«{t}» — отличный выбор!"), _tr("Под это и лапкой постучать можно 🎵"),
    _tr("Ммм, {a}… мурчу в такт 🎶"), _tr("Сделай погромче? 😸"), _tr("Обожаю эту! 🎵"), _tr("О, {a}! Включай ещё 🎶"),
)
MUSIC_EVERY = {"some": 10, "often": 3}         # комментировать каждую N-ю новую песню
MAGIC = (("wary", _tr("Осторожнее с ней… 👀")), ("shock", _tr("Ты точно этого хочешь? 😳")), ("laugh", _tr("Сюрприз! 🎉")))
ANTICS = {"wash": 4.2, "scratch": 3.0, "fly": 5.0, "yawn": 2.8}        # шалости и их длительность, с
RETURN_TIME = 2.5      # сколько секунд удивляется, когда ты вернулся
HAPPY_TIME = 1.2       # сколько ещё радуется после того, как перестали гладить
PET_ENERGY = 90        # сколько нужно «нагладить», чтобы он обрадовался
LAUGH_SCORE = 0.5      # насколько уверенно должен звучать смех
LAUGH_TIME = 1.6       # сколько смеётся после твоего смеха


def asset(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


W = H = 440                  # «логический» размер холста
PAD_T, PAD_R = 46, 40        # 2.24: запас сверху (сердечки) и справа (хвост) — чтобы ничего не обрезалось
FULL = QRectF(0, 0, W, H)
SHOULDER_L = QPointF(112, 330)
SHOULDER_R = QPointF(328, 336)
BASE_K = 0.75                # масштаб, который считается «100%»

# раскладка нарисованной клавиатуры (4 ряда по 10 клавиш) по кодам клавиш Windows
_ROWS = ([0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x30],
         [ord(c) for c in "QWERTYUIOP"],
         [ord(c) for c in "ASDFGHJKL"] + [0xBA],
         [ord(c) for c in "ZXCVBNM"] + [0xBC, 0xBE, 0xBF])
KEYMAP = {vk: r * 10 + c for r, row in enumerate(_ROWS) for c, vk in enumerate(row)}
KEYMAP.update({0x20: 34, 0x0D: 29, 0x08: 9, 0x09: 10, 0x10: 30, 0xA0: 30, 0xA1: 39,
               0x11: 30, 0xA2: 30, 0xA3: 39, 0x12: 31, 0xA4: 31, 0xA5: 38, 0x1B: 0, 0x2E: 19})


def key_name(key):
    """Имя клавиши без учёта Shift/раскладки — чтобы нажатие и отпускание совпадали."""
    vk = getattr(key, "vk", None)
    if vk is None:
        vk = getattr(getattr(key, "value", None), "vk", None)
    return vk if vk is not None else str(key)


def key_index(key):
    """Одна и та же клавиша — всегда одна и та же кнопка на нарисованной клавиатуре."""
    vk = getattr(key, "vk", None)
    if vk is None:
        vk = getattr(getattr(key, "value", None), "vk", None)
    if vk in KEYMAP:
        return KEYMAP[vk]
    return zlib.crc32(str(vk if vk is not None else key).encode()) % 40


def key_center(idx):
    row, col = divmod(idx, 10)
    return QPointF(182 + col * 24.5 + row * 3 + 10, 379 + row * 13.5 + 5)


def rpen(color, width):
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def path_of(points_cmds):
    """Маленький помощник: ('M',x,y), ('Q',cx,cy,x,y), ('L',x,y)."""
    p = QPainterPath()
    for c in points_cmds:
        if c[0] == 'M':
            p.moveTo(c[1], c[2])
        elif c[0] == 'L':
            p.lineTo(c[1], c[2])
        elif c[0] == 'Q':
            p.quadTo(c[1], c[2], c[3], c[4])
    return p


def mirrored(cmds):
    out = []
    for c in cmds:
        c = list(c)
        for i in range(1, len(c), 2):
            c[i] = 440 - c[i]
        out.append(tuple(c))
    return out


def both(cmds):
    p = path_of(cmds)
    p.addPath(path_of(mirrored(cmds)))
    return p


def heart_path(cx, cy, s):
    p = QPainterPath()
    p.moveTo(cx, cy + s * 0.9)
    p.cubicTo(cx - s * 1.6, cy - s * 0.1, cx - s * 0.9, cy - s * 1.3, cx, cy - s * 0.45)
    p.cubicTo(cx + s * 0.9, cy - s * 1.3, cx + s * 1.6, cy - s * 0.1, cx, cy + s * 0.9)
    return p


class _Bridge(QObject):
    """Сигналы из фоновых потоков (горячие клавиши) в главный поток Qt."""
    hotkey = Signal(str)
    hotkey_status = Signal()
    desktop_click = Signal(float)


def _num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _point(v):
    try:
        x, y = str(v).split(",")
        return QPoint(int(x), int(y))
    except (ValueError, TypeError):
        return None


def _flag(v, default):
    if v is None:
        return default
    return v is True or str(v).lower() == "true"


# ===================================================================
def maslenitsa_week(now=None):
    """Масленичная неделя: семь дней до Великого поста (Пасха по православному календарю − 55…49 дней)."""
    import datetime
    d = datetime.date.fromtimestamp(now if now is not None else time.time())
    y = d.year
    a, b, c = y % 4, y % 7, y % 19
    dd = (19 * c + 15) % 30
    e = (2 * a + 4 * b - dd + 34) % 7
    easter = datetime.date(y, (dd + e + 114) // 31, (dd + e + 114) % 31 + 1) + datetime.timedelta(13)
    return easter - datetime.timedelta(55) <= d <= easter - datetime.timedelta(49)


class Timosha(QWidget):
    SENS = {_tr("Тихо"): 0.04, _tr("Средне"): 0.015, _tr("Чутко"): 0.006}
    VERSION = VERSION

    def __init__(self, chat_enabled=True):
        super().__init__()
        self.chat_enabled = chat_enabled
        self.settings = QSettings(APP, APP)
        self.first_run = self.settings.value("scale") is None        # 2.25: самый первый запуск (или после сброса)
        self.k = float(self.settings.value("scale", BASE_K * 0.8))    # 2.24b: при первом запуске и после сброса — 80%
        self.sens = float(self.settings.value("sens", self.SENS[_tr("Средне")]))
        self.on_top = self.settings.value("on_top", "true") == "true"
        self.eyes_mode = self.settings.value("eyes", "sad")
        self.idle_min = int(self.settings.value("idle_min", 1))
        self.engine = self.settings.value("engine", "yandex")
        self.laugh_on = self.settings.value("laugh", "true") == "true"
        self.mic_on = self.settings.value("mic_on", "true") == "true"
        self.music_folder = self.settings.value("music_folder", "") or ""
        self.theme_mode = self.settings.value("theme", "dark") or "dark"
        self.accent = self.settings.value("accent", "pink") or "pink"
        self.opacity = max(0.3, min(1.0, float(self.settings.value("opacity", 1.0))))
        self.dnd = _flag(self.settings.value("dnd"), True)               # прятаться в полноэкранных играх/видео
        self.antics = _flag(self.settings.value("antics"), True)         # шалить от скуки
        self.music_talk = self.settings.value("music_talk", "often") or "often"     # 2.25: после установки — «Часто»
        self.chat_btn = _flag(self.settings.value("chat_btn"), False)     # облачко «Поболтать»
        self.mem_suggest = _flag(self.settings.value("mem_suggest"), True)   # «Запоминать сам»
        self.click_swap = _flag(self.settings.value("click_swap"), False)    # левый клик — облачка, правый — плеер
        self.svc_btn = _flag(self.settings.value("svc_btn"), False)          # 2.26.6: «Музыка» → «Сервисы» (облачко и клик)
        self.voice_lang = self.settings.value("voice_lang", "ru-RU") or "ru-RU"
        ui.VOICE_LANG[0] = self.voice_lang
        self.mic_device = self.settings.value("mic_device", "") or ""        # имя микрофона; "" — как в Windows
        self.meow = _flag(self.settings.value("meow"), True)
        self.meow_hello = _flag(self.settings.value("meow_hello"), True)   # мяу при запуске и уходе
        self.start_tray = _flag(self.settings.value("start_tray"), False)  # запускаться спрятанным в трее
        self.snap_corners = _flag(self.settings.value("snap_corners"), True)  # прилипать к углам экрана
        self.hover_open = _flag(self.settings.value("hover_open"), False)     # окошки при наведении на Тимошу
        self._no_save = False
        self.player_edge_dock = _flag(self.settings.value("player_edge_dock"), True)
        self.player_free = _flag(self.settings.value("player_free"), False)   # плеер отцеплен от Тимоши
        self.amb_eq = self.settings.value("amb_eq", "bars") or "bars"          # эквалайзер в фоновом режиме плеера
        if self.amb_eq not in ("bars", "mirror", "wave", "bolt", "retro"):
            self.amb_eq = "bars"
        # стили 2.4: normal / chrome / lagoon / aqua
        self.style = self.settings.value("style", "normal") or "normal"
        if self.style not in ui.skin.NAMES:
            self.style = "normal"
        # 2.28: Новогодний стиль и его настройки (блок «Новый год» внизу страницы «Стиль»)
        v_ = self.settings.value("xmas_show")
        self.xmas_show = True if v_ is None else _flag(v_, True)          # 2.28.1: по умолчанию включён
        self.maslenitsa_show = _flag(self.settings.value("maslenitsa_show"), True)
        # 3.1: наряд — белая косоворотка / красная рубаха / без наряда (раньше было «да/нет»)
        v_ = self.settings.value("maslenitsa_outfit")
        if v_ in ("white", "red", "none"):
            self.maslenitsa_outfit = v_
        else:
            self.maslenitsa_outfit = "white" if _flag(v_, True) else "none"
        self.maslenitsa_hat = self.settings.value("maslenitsa_hat", "ochelye") or "ochelye"
        if self.maslenitsa_hat not in ("ochelye", "venok", "kartuz", "none"):
            self.maslenitsa_hat = "ochelye"
        self.maslenitsa_treats = _flag(self.settings.value("maslenitsa_treats"), True)
        self.maslenitsa_music = _flag(self.settings.value("maslenitsa_music"), True)
        self.maslenitsa_bg = self.settings.value("maslenitsa_bg", "all") or "all"
        if self.maslenitsa_bg not in ("suns", "signs", "all"):
            self.maslenitsa_bg = "all"
        ui.skin.CUR["maslenitsa_bg"] = self.maslenitsa_bg
        self.maslenitsa_greet = _flag(self.settings.value("maslenitsa_greet"), True)
        self.maslenitsa_auto = _flag(self.settings.value("maslenitsa_auto"), False)
        if self.style == "maslenitsa" and not self.maslenitsa_show:
            self.style = "normal"
        self.xmas_outfit = self.settings.value("xmas_outfit", "hat") or "hat"
        if self.xmas_outfit not in ("hat", "antlers", "scarf"):
            self.xmas_outfit = "hat"
        self.xmas_snow = _flag(self.settings.value("xmas_snow"), True)
        self.xmas_amount = self.settings.value("xmas_amount", "light") or "light"
        if self.xmas_amount not in ("light", "storm"):
            self.xmas_amount = "light"
        self.xmas_balls = _flag(self.settings.value("xmas_balls"), True)
        self.xmas_tree = _flag(self.settings.value("xmas_tree"), True)
        self.xmas_greet = _flag(self.settings.value("xmas_greet"), True)
        self.style_prev = self.settings.value("style_prev", "normal") or "normal"
        if self.style_prev not in ("normal", "chrome", "lagoon", "aqua", "memory"):
            self.style_prev = "normal"
        if self.style == "newyear" and not self.xmas_show:
            self.style = self.style_prev
        self.about_seen = _flag(self.settings.value("about_seen"), False)     # 2.17: видео «Обо мне» уже смотрели
        self.tp_offered = _flag(self.settings.value("tp_offered"), False)     # 2.19: уже предлагал ТимошаPlay
        self.about_mode = False
        self.about_flow = None
        self.style_bg = self.settings.value("style_bg", "full") or "full"        # full / calm / off
        self.style_hp = _flag(self.settings.value("style_hp"), True)             # наушники под музыку
        self.style_night = _flag(self.settings.value("style_night"), False)      # ночью — Лагуна
        # звуки стиля: off / quiet / on (раньше был просто вкл/выкл)
        snd = self.settings.value("style_snd", "")
        if snd not in ("off", "quiet", "on"):
            snd = "quiet" if _flag(self.settings.value("style_sounds"), True) else "off"
        self.style_snd = snd
        # ТимошаPlay
        self.tp_replace = _flag(self.settings.value("tp_replace"), False)        # вместо «Мои треки»
        self.tp_cat = self.settings.value("tp_cat", "style") or "style"          # Тимоша в пластинке
        try:                                                                       # 2.24: эмоции по стилям
            ui.TP_MOOD.update(json.loads(self.settings.value("tp_mood", "") or "{}"))
        except Exception:
            pass
        if self.tp_cat not in ("calm", "happy", "smile", "sad", "style", "chrome", "lagoon", "aqua", "memory"):
            self.tp_cat = "style"
        try:
            self.style_timeout = int(self.settings.value("style_timeout", 300))  # убрать вещи через …
        except (TypeError, ValueError):
            self.style_timeout = 300
        if self.style_timeout not in (60, 300, 600):
            self.style_timeout = 300
        self.greet_pending = False        # запустились в трее — поздороваемся, когда позовут
        self.meow_vol = max(0.0, min(1.0, float(self.settings.value("meow_vol", 0.7))))
        self.remind_again = int(self.settings.value("remind_again", 0) or 0)
        if self.remind_again not in (0, 1, 5):
            self.remind_again = 0
        snooze = str(self.settings.value("remind_snooze", 5))
        self.remind_snooze = next((m for m in ui.REMINDER_SNOOZE_MINUTES if str(m) == snooze), 5)
        try:
            self.profile = json.loads(self.settings.value("profile", "") or "{}")
        except ValueError:
            self.profile = {}
        self.profile.setdefault("name", "")
        self.profile.setdefault("facts", [])
        self.profile.setdefault("auto", [])           # что Тимоша запомнил сам из чата (можно отменить)
        self.hotkey_keys = load_keys(self.settings.value("hotkeys", ""))
        self.reminders = Reminders(self.settings.value("reminders", ""),
                                   save=lambda raw: self.settings.setValue("reminders", raw))
        apply_theme(self.theme_mode, self.accent)          # до создания окошек
        self._chat_key = ""
        if chat_enabled:
            from chat import unprotect_key
            self._chat_key = unprotect_key(self.settings.value("chat_key", "") or "")
        self._client = None
        self.chat_mode = None             # think / talk / smile / sad — что делает в разговоре
        self.chat_until = 0.0

        with open(asset("meta.json"), encoding="utf-8") as f:
            self.meta = json.load(f)
        names = ("tail body ears_up ears_half ears_down head whisk0 whisk1 whisk2 brow1 brow2 "
                 "iris liner lid_sleepy lid_sad lid_vsad eyes_closed eyes_happy tears blush").split()
        self.px = {n: QPixmap(asset(n + ".png")) for n in names}
        c = self.meta["colors"]
        self.C_FUR, self.C_LINE, self.C_CREAM = QColor(c["fur"]), QColor(c["line"]), QColor(c["cream"])
        self.C_MOUTH, self.C_TONGUE = QColor(c["mouth"]), QColor(c["tongue"])
        self.sfx = {}

        self.setWindowTitle(APP)
        self.setWindowIcon(QIcon(asset("icon.ico")))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._apply_flags()
        self._resize()
        pos = self.settings.value("pos")
        if isinstance(pos, QPoint):
            if not _flag(self.settings.value("pad_224"), False):     # 2.24: у окна запас сверху — Тимоша остаётся на месте
                pos = QPoint(pos.x(), pos.y() - int(PAD_T * self.k))
                self.settings.setValue("pad_224", "true")
            self.move(self._edge_limit(pos, rubber=False))         # 2.24b: никогда не стартуем за краем экрана
        else:
            g = QGuiApplication.primaryScreen().availableGeometry()
            self.move(g.right() - self.width() - 40, g.bottom() - self.height() - 20)

        audio.DEVICE = audio.find_device(self.mic_device) if self.mic_device else None
        self.mic = Mic(self.mic_on)
        self.media = Media()
        self.media.ensure_running()        # заранее, чтобы плеер сразу знал песню
        self.local = LocalPlayer(self.music_folder)
        self.local.set_shuffle(_flag(self.settings.value("local_shuffle"), False))
        self.local.repeat = self.settings.value("local_repeat", "all") or "all"
        if self.local.repeat not in ("off", "all", "one"):
            self.local.repeat = "all"
        self.local.set_volume(float(self.settings.value("local_volume", 0.8)))
        self.clouds = CloudMenu(with_chat=chat_enabled and self.chat_btn)
        self.clouds.picked.connect(self._cloud_picked)
        self.clouds.svc_mode = self.svc_btn            # 2.26.6: облачко «Музыка» или «Сервисы»
        self.xmas = xmas.Xmas(self)                    # 2.28: снег, сугроб и снежки Новогоднего стиля
        self.search = SearchBar(lambda: self.engine, voice_enabled=chat_enabled)
        self.music = MusicPanel(self.media, self.local)
        self.music.cat = self
        self._init_appvol_guard()
        if self.player_free:
            self.music.restore_free(_point(self.settings.value("player_pos")), _num(self.settings.value("player_w"), 0),
                                    _num(self.settings.value("player_list"), 0),
                                    _flag(self.settings.value("player_docked"), False))
            side = self.settings.value("player_bar", "") or ""
            if side in ("top", "bottom"):
                self.music.restore_bar(side, _num(self.settings.value("player_bar_x"), 0),
                                       _num(self.settings.value("player_bar_w"), 720),
                                       _flag(self.settings.value("player_bar_auto"), False),
                                       _flag(self.settings.value("player_bar_grip"), True),
                                       _num(self.settings.value("player_bar_alpha"), 1.0),
                                       _flag(self.settings.value("player_bar_hidden"), False))
        self.tplay = TimoshaPlayer(asset("timoshaplay"))
        try:                                     # свой порядок треков (перетаскивали в плейлисте)
            self.track_order = json.loads(self.settings.value("track_order", "") or "{}")
            if not isinstance(self.track_order, dict):
                self.track_order = {}
        except ValueError:
            self.track_order = {}
        for pl in (self.local, self.tplay):
            pl.order_hook = lambda folder: self.track_order.get(os.path.normcase(os.path.abspath(folder)))
            pl._apply_hook()
        self.music.set_tplay(self.tplay)
        self._tp_pm = (None, None)
        self.music.folder_changed.connect(lambda d: self.set_option("music_folder", d))
        self.services = S.load(self.settings.value("services", "") or "")
        if S.migrate_icons(self.services):
            self.settings.setValue("services", S.dump(self.services))
        if not _flag(self.settings.value("tp_seeded"), False):     # 2.22: ТимошаPlay в сервисах по умолчанию (один раз)
            if not any(s.get("key") == "tplay" for s in self.services):
                self.services.insert(0, S.tplay_service())
            self.settings.setValue("services", S.dump(self.services))
            self.settings.setValue("tp_seeded", "true")
        if not _flag(self.settings.value("games_seeded"), False):  # 2.25: «Игры» в сервисах по умолчанию (один раз)
            import games as G
            if not any(s.get("key") == "games" for s in self.services):
                i = 1 if self.services and self.services[0].get("key") == "tplay" else 0
                self.services.insert(i, G.games_service())
            self.settings.setValue("services", S.dump(self.services))
            self.settings.setValue("games_seeded", "true")
        if not _flag(self.settings.value("notes_seeded"), False):  # 2.26: «Заметки» в сервисах по умолчанию (один раз)
            import notes as N
            if not any(s.get("key") == "notes" for s in self.services):
                i = next((k + 1 for k, s in enumerate(self.services) if s.get("key") == "games"), 0)
                self.services.insert(i, N.notes_service())
            self.settings.setValue("services", S.dump(self.services))
            self.settings.setValue("notes_seeded", "true")
        import notes as N
        self.notes = N.NotesStore(app=APP)
        self.notes_panel = None
        import games as G
        self.games_sfx = G.Sfx(self)
        self.games_menu = None
        self.game_wins = {}
        from weather import WeatherService
        self.weather = WeatherService(self.settings)            # 2.25: погода (в фоне, без ключей)
        self.weather_on_start = _flag(self.settings.value("weather_start"), True)
        self.weather_panel = None
        if self.weather.wanted():                               # при запуске место узнаём заново (могли переехать / включить VPN)
            QTimer.singleShot(1500, lambda: self.weather.refresh(relocate=True, max_age=0))
        self.weather.updated.connect(lambda: self.clouds.set_weather(self.weather.data)
                                     if self.clouds.isVisible() and self.weather.data is not None
                                     and self.weather_chip_on() else None)
        self._rain_t = 0.0
        self._rain_timer = QTimer(self)
        self._rain_timer.timeout.connect(self._rain_check)
        self._rain_timer.start(10 * 60 * 1000)
        self.svc_picker = ServicePicker(self)
        self.svc_settings = ServiceSettings(self)
        self.cropper = CropDialog(self)
        self.chat = ChatPanel(self) if chat_enabled else None
        self.chat_free = _flag(self.settings.value("chat_free"), False)
        if self.chat is not None and self.chat_free:          # чат был отцеплен — таким и остаётся
            self.chat.free = True
            self.chat.free_pos = _point(self.settings.value("chat_pos"))
            self.chat.docked = _flag(self.settings.value("chat_docked"), False)
        self.reminder_panel = ReminderPanel(self)
        self.alert = ReminderAlert()
        self.alert.done.connect(self._alert_done)
        self.alert.snooze.connect(self._snooze)
        self.alert_queue = []             # сработавшие напоминалки, которые ещё не показали
        self.alert_cur = None
        self.alert_wave = 0.0
        self.alert_meow = 0.0             # когда снова мяукнуть («Напоминать снова»)
        self.alert_queue += self.reminders.unfinished()      # не закрытые «Готово» в прошлый раз
        self.meow_fx = []                 # три «мяу» настоящего котика (assets/meow1..3.wav)
        self.meow_last = -1
        self.confetti = Confetti()
        self.magic_n = 0                  # сколько раз подряд нажали волшебную кнопку
        self.magic_at = 0.0
        self.magic_mood = None
        self.magic_until = 0.0
        self.head_nod = 0.0
        self.bridge = _Bridge()
        self.bridge.hotkey.connect(self._hotkey)
        self.hotkeys = Hotkeys(self.bridge.hotkey.emit, lambda failed: self.bridge.hotkey_status.emit())
        self.panel = SettingsPanel(self)
        self.bridge.desktop_click.connect(self.panel.dismiss_on_desktop_click, Qt.QueuedConnection)
        self.bridge.hotkey_status.connect(self.panel.update)
        self.popups = (self.clouds, self.search, self.music, self.panel, self.reminder_panel,
                       self.svc_picker, self.svc_settings, self.cropper)  # чат сам не прячется
        self.speech = SpeechCloud()
        self.fix_autostart_path()
        self.y2k = Y2K(self, asset)
        skin.load_fonts(asset("fonts"))
        ui.CLICK_SFX[0] = self.click_sfx
        ui.set_skin(self.eff_style(), self.style_bg)
        try:      # «Как Windows»: перекрашиваемся, когда в Windows переключили светлую/тёмную тему
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_theme_changed)
        except Exception:
            pass
        self.speak_until = 0.0            # «произносит» реплику — рот двигается
        self.greet_until = 0.0            # улыбается после приветствия/прощания
        self.wave_until = 0.0             # машет лапкой
        self.wave_t0 = 0.0
        self.quitting = False
        self.fade = None

        now = time.time()
        self.t0 = now
        self.mouth = 0.0
        self.pad = QPointF(0.5, 0.5)
        self.look = QPointF(0, 0)
        self.last_cursor = QCursor.pos()
        self.last_activity = now
        self.return_until = 0.0
        self.happy_until = 0.0
        self.next_blink = now + random.uniform(2, 5)
        self.blink_t = 0.0
        self.key_t = 0.0
        self.key_idx = 0
        self.held = {}                    # зажатые клавиши: имя -> (кнопка, когда последний раз пришло нажатие)
        self.click_t = 0.0
        self.hearts = []
        self.pet = 0.0
        self.pet_dir = (0, 0)
        self.pet_turns = []
        self.pet_point = QPointF(220, 190)
        self.laugh_until = 0.0
        self.laugh_streak = 0
        self.next_heart = 0.0
        self.head_dy = 0.0
        self.head_tilt = 0.0
        self.drag_from = None
        self.drag_moved = False
        self.drag_target = None          # куда тянут (окно плавно догоняет)
        self.drag_timer = QTimer(self)
        self.drag_timer.timeout.connect(self._drag_step)
        self.snap_anim = None
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self._snap)        # после смены размера: прилипнуть (если у угла) и сохранить
        self.t_start = time.time()
        self.beat = QTimer(self)
        self.beat.timeout.connect(lambda: log(f"жив {int((time.time() - self.t_start) / 60)} мин · размер "
                                              f"{int(self.size_percent())}% · стиль {self.eff_style()}"))
        self.beat.start(10 * 60 * 1000)
        self.dnd_hidden = False           # спрятался сам, потому что игра/видео на весь экран
        self.dnd_override = False         # позвали из трея во время игры — пока не прячемся
        self.tray_hidden = False          # спрятали в трей
        self.antic = None                 # текущая шалость: {"kind", "t0", "dur"}
        self.next_antic = now + random.uniform(20, 40)
        self.fly_look = None
        self.track_key = None             # какая песня играет (для комментариев)
        self.tracks_heard = 0             # сколько новых песен с последнего комментария
        self.next_slow = 0.0              # раз в секунду: напоминалки, «не мешать», музыка

        self.hotkeys.set_keys(self.hotkey_keys)

        self.input_listeners = []
        if pk_keyboard:
            try:
                for listener in (pk_keyboard.Listener(on_press=self._on_key, on_release=self._on_key_up),
                                 pk_mouse.Listener(on_click=self._on_click)):
                    listener.start()
                    self.input_listeners.append(listener)
            except Exception as e:
                print(_tr("Глобальный ввод недоступен:"), e)
        QApplication.instance().aboutToQuit.connect(self._stop_input)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    # ---------- окно ----------
    def _apply_flags(self):
        f = Qt.FramelessWindowHint | Qt.Tool
        if self.on_top:
            f |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(f)

    def _resize(self):
        self.setFixedSize(int((W + PAD_R) * self.k), int((H + PAD_T) * self.k))

    def _save(self):
        if self.__dict__.get("_no_save"):           # «Сбросить настройки»: ничего старого не записываем
            return
        self.settings.setValue("scale", self.k)
        self.settings.setValue("sens", self.sens)
        self.settings.setValue("on_top", "true" if self.on_top else "false")
        self.settings.setValue("eyes", self.eyes_mode)
        self.settings.setValue("laugh", "true" if self.laugh_on else "false")
        self.settings.setValue("idle_min", self.idle_min)
        self.settings.setValue("engine", self.engine)
        self.settings.setValue("mic_on", "true" if self.mic_on else "false")
        self.settings.setValue("music_folder", self.music_folder)
        self.settings.setValue("theme", self.theme_mode)
        self.settings.setValue("accent", self.accent)
        self.settings.setValue("opacity", self.opacity)
        for k in ("dnd", "antics", "chat_btn", "mem_suggest", "click_swap", "svc_btn", "meow", "meow_hello", "start_tray",
                  "style_hp", "style_night", "tp_replace", "snap_corners", "hover_open", "player_free", "player_edge_dock", "chat_free",
                  "xmas_show", "xmas_snow", "xmas_balls", "xmas_tree", "xmas_greet",
                  "maslenitsa_show", "maslenitsa_treats", "maslenitsa_music", "maslenitsa_greet", "maslenitsa_auto"):
            self.settings.setValue(k, "true" if getattr(self, k) else "false")
        self.settings.setValue("music_talk", self.music_talk)
        self.settings.setValue("weather_start", bool(getattr(self, "weather_on_start", True)))
        self.settings.setValue("style", self.style)
        for k in ("xmas_outfit", "xmas_amount", "style_prev", "maslenitsa_outfit", "maslenitsa_hat", "maslenitsa_bg"):
            self.settings.setValue(k, getattr(self, k, ""))
        self.settings.setValue("about_seen", "true" if self.about_seen else "false")
        self.settings.setValue("tp_offered", "true" if self.tp_offered else "false")
        self.settings.setValue("style_bg", self.style_bg)
        self.settings.setValue("style_timeout", self.style_timeout)
        self.settings.setValue("style_snd", self.style_snd)
        self.settings.setValue("tp_cat", self.tp_cat)
        self.settings.setValue("amb_eq", self.amb_eq)
        self.settings.setValue("voice_lang", self.voice_lang)
        self.settings.setValue("mic_device", self.mic_device)
        self.settings.setValue("meow_vol", self.meow_vol)
        self.settings.setValue("remind_again", self.remind_again)
        self.settings.setValue("remind_snooze", self.remind_snooze)
        self.settings.setValue("profile", json.dumps(self.profile, ensure_ascii=False))
        self.settings.setValue("hotkeys", dump_keys(self.hotkey_keys))
        self.settings.setValue("pos", self.pos())
        self.settings.sync()           # сразу на диск: если Тимоша упадёт, выбранное не потеряется

    def save_player(self):
        self.settings.setValue("local_shuffle", "true" if self.local.shuffle else "false")
        self.settings.setValue("local_repeat", self.local.repeat)
        self.settings.setValue("local_volume", self.local.volume)

    # ---------- активность ----------
    def _activity(self):
        now = time.time()
        if now - self.last_activity >= self.idle_min * 60:
            self.return_until = now + RETURN_TIME      # «о! ты вернулся»
        self.last_activity = now
        if self.antic is not None:                     # вернулся — шалости прекращаются
            self.antic = None
            self.fly_look = None
            self.next_antic = now + random.uniform(20, 40)

    def _on_key(self, key):
        now = time.time()
        name = key_name(key)
        if name not in self.held:              # новое нажатие (а не автоповтор зажатой клавиши)
            self.key_t = now
        idx = key_index(key)
        self.held[name] = (idx, now)
        self.key_idx = idx
        self._activity()

    def _on_key_up(self, key):
        self.held.pop(key_name(key), None)
        if self.held:
            self.key_idx = max(self.held.values(), key=lambda v: v[1])[0]

    def _on_click(self, x, y, button, pressed):
        if pressed:
            self.click_t = time.time()
            self._activity()
            self.bridge.desktop_click.emit(self.click_t)

    # ---------- мышь над котиком ----------
    def mapToGlobal(self, pt):
        """Координаты холста (без запаса сверху) → экран."""
        return super().mapToGlobal(QPoint(int(pt.x()), int(pt.y() + PAD_T * self.k)))

    def mapFromGlobal(self, pt):
        q = super().mapFromGlobal(pt)
        return QPoint(q.x(), int(q.y() - PAD_T * self.k))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.snap_anim is not None:
                self.snap_anim.stop()
            self.drag_from = e.globalPosition().toPoint() - self.pos()
            self.drag_start = e.globalPosition().toPoint()
            self.drag_moved = False
            # 2.19: было ли открыто окошко в момент нажатия — тогда клик его прячет, а не открывает заново
            self._open_at_press = self._popup_open() or self._just_closed()

    def mouseMoveEvent(self, e):
        if self.drag_from is not None:
            p = e.globalPosition().toPoint()
            if (p - self.drag_start).manhattanLength() > 4:
                self.drag_moved = True
            if self.drag_moved:
                self.drag_target = p - self.drag_from
                if not self.drag_timer.isActive():
                    self._drag_pos = QPointF(self.pos())
                    self.drag_timer.start(8)
                for w in self.popups:
                    if w.isVisible() and not getattr(w, "pinned", False):
                        w.hide()

    def _drag_step(self):
        """Окно мягко догоняет курсор — перемещение плавное, без рывков."""
        if self.drag_target is None:
            self.drag_timer.stop()
            return
        if self.drag_from is not None:
            cursor = QCursor.pos()
            self.drag_target = cursor - self.drag_from
            if left_mouse_down() is False:
                self._release_drag(cursor)
                if self.drag_target is None:
                    return
        cur = self._drag_pos
        tgt = self._edge_limit(self.drag_target, rubber=self.drag_from is not None)
        d = QPointF(tgt) - cur
        if d.manhattanLength() < 0.6:
            self._drag_pos = QPointF(tgt)
            self.move(tgt)
            if self.drag_from is None:            # отпустили и догнали
                self.drag_timer.stop()
                self.drag_target = None
                self._snap()
            return
        self._drag_pos = cur + d * 0.42
        self.move(self._drag_pos.toPoint())

    def _edge_box(self, pos):
        """Куда можно поставить окно: рабочая область экрана (без панели задач) с учётом прозрачных полей."""
        w, h = self.width(), self.height()
        c = QPoint(pos.x() + w // 2, pos.y() + h // 2)
        scr = QGuiApplication.screenAt(c) or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        mx, top = int(w * 0.03), int(h * 0.05)
        pt, pr = int(PAD_T * self.k), int(PAD_R * self.k)
        return (a.left() - mx, a.top() - top - pt, a.right() + 1 + mx + pr - w, a.bottom() + 1 - h)

    def _edge_limit(self, pos, rubber=True):
        """2.19: Тимоша не уходит за края и под панель задач. Пока тянешь — упирается «резинкой»,
        отпустил — мягко отскакивает обратно (см. _snap)."""
        x0, y0, x1, y1 = self._edge_box(pos)

        def lim(v, lo, hi):
            if v < lo:
                return lo - (min(60.0, (lo - v) * 0.22) if rubber else 0)
            if v > hi:
                return hi + (min(60.0, (v - hi) * 0.22) if rubber else 0)
            return v
        return QPoint(int(lim(pos.x(), x0, max(x0, x1))), int(lim(pos.y(), y0, max(y0, y1))))

    def _snap(self):
        """Прилипание к ближнему углу рабочего стола (над панелью задач), если отпустили рядом с ним."""
        inside = self._edge_limit(self.pos(), rubber=False)
        if inside != self.pos():                  # 2.19: отпустили за краем — отпружинивает внутрь
            ui.retire_anim(self.snap_anim)
            an = QPropertyAnimation(self, b"pos", self)
            an.setDuration(460)
            an.setStartValue(self.pos())
            an.setEndValue(inside)
            an.setEasingCurve(QEasingCurve.OutBack)
            an.finished.connect(self._snap)
            self.snap_anim = an
            an.start()
            return
        if not self.snap_corners:
            self._save()
            return
        g = self.frameGeometry()
        scr = QGuiApplication.screenAt(g.center()) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        w, h = g.width(), g.height()
        pt, pr = int(PAD_T * self.k), int(PAD_R * self.k)
        corners = [QPoint(a.left(), a.top() - pt), QPoint(a.right() - w + 1 + pr, a.top() - pt),
                   QPoint(a.left(), a.bottom() - h + 1), QPoint(a.right() - w + 1 + pr, a.bottom() - h + 1)]
        best = min(corners, key=lambda c: (c - g.topLeft()).manhattanLength())
        reach = max(140, int(min(w, h) * 0.6))
        if abs(best.x() - g.x()) > reach or abs(best.y() - g.y()) > reach:
            self._save()
            return
        ui.retire_anim(self.snap_anim)
        an = QPropertyAnimation(self, b"pos", self)
        an.setDuration(420)
        an.setStartValue(self.pos())
        an.setEndValue(best)
        an.setEasingCurve(QEasingCurve.OutBack)        # мягко «подплывает» и чуть пружинит
        an.finished.connect(self._save)
        self.snap_anim = an
        an.start()
        log("прилип к углу:", best.x(), best.y())

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self.drag_from is None:
            return
        if not self.drag_moved:
            self._activity()
            if self.__dict__.get("_open_at_press") or self._popup_open():
                self._close_popups(smooth=True)  # второй клик по Тимоше прячет открытое окошко — уезжает вниз
            elif not self._just_closed():
                if self.click_swap:
                    self._open_clouds()
                else:
                    self.open_main()
            self.drag_from = None
            return
        if self.drag_from is not None:
            self._release_drag(e.globalPosition().toPoint())

    def _release_drag(self, cursor):
        self.drag_target = cursor - self.drag_from
        self.drag_from = None
        if self._tray_corner(cursor):
            self._to_tray_smooth()
            return
        if not self.drag_timer.isActive():
            self._snap()

    def _tray_corner(self, gp):
        """Тимошу дотащили в правый нижний угол экрана (к часам и трею)."""
        scr = QGuiApplication.screenAt(gp) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        return gp.x() >= a.right() - 56 and gp.y() >= a.bottom() - 56

    def _to_tray_smooth(self):
        """Плавно тает и уходит в трей."""
        self.drag_timer.stop()
        self.drag_target = None
        ui.retire_anim(self.__dict__.get("_tray_anim"))
        an = QPropertyAnimation(self, b"windowOpacity", self)
        an.setDuration(260)
        an.setStartValue(1.0)
        an.setEndValue(0.0)
        an.setEasingCurve(QEasingCurve.InCubic)

        def done():
            self.hide_to_tray()
            self.setWindowOpacity(1.0)
            self._snap()
        an.finished.connect(done)
        an.start()
        self._tray_anim = an

    def wheelEvent(self, e):
        step = 1.08 if e.angleDelta().y() > 0 else 1 / 1.08
        self.set_size_percent(self.size_percent() * step)
        if self.panel.isVisible():
            self.panel.sync()

    def contextMenuEvent(self, e):
        if self._popup_open():                   # правый клик при открытом окошке — просто закрыть
            self._close_popups()
            return
        if self._just_closed():
            return
        if self.click_swap:
            self._close_popups()
            self.open_main()
        else:
            self._open_clouds()

    def _closes_on_cat_click(self, window):
        return ((window is self.weather_panel and not window.free) or
                (window is self.music and not window.bar_side and (window.ambient or window.follows_cat())))

    def _popup_open(self):
        """Открыто (или как раз закрывается) обычное окошко у Тимоши — не отцепленное."""
        for w in self.popups:
            if w.isVisible() and (not getattr(w, "pinned", False) or self._closes_on_cat_click(w)):
                return True
        return False

    # ---------- 2.26.6: «Музыка» или «Сервисы» — одна настройка на облачко и клик ----------
    def open_main(self):
        """Облачко «Музыка»/«Сервисы» и «плеерный» клик по Тимоше — открывают одно и то же."""
        if self.svc_btn:
            self.open_services()
        else:
            self.open_player()

    def set_svc_btn(self, on):
        """Переключили «Музыка ↔ Сервисы» в «Общих» или в «Левый клик» — меняется везде сразу."""
        self.svc_btn = bool(on)
        self._save()
        self.clouds.svc_mode = self.svc_btn
        self.clouds.update()
        if self.panel is not None and hasattr(self.panel, "sync_svc_btn"):
            self.panel.sync_svc_btn()

    def open_services(self):
        """Сервисы живут вкладкой в плеере. Если плеер сейчас челкой у края — там вкладок нет,
        поэтому Тимоша показывает, где челка, и подсказывает, как вернуть плеер к себе."""
        if self._player_in_bar():
            self.music.open_over(self)
            self._player_hint(services=True)
            return
        self.music.open_over(self, mode="services")

    def _player_in_bar(self):
        m = self.music
        return bool(getattr(m, "bar_side", None)) and getattr(m, "bar_k", 0.0) > 0.5

    def _player_hint(self, services=False):
        """2.26.6: плеер спрятан в челке — Тимоша говорит, где он, и челка на миг выглядывает."""
        m = self.music
        hidden = m.bar_hT >= 1.0
        # 2.27: коротко, с лапкой; где именно — показывает сама челка (выглядывает на пару секунд)
        text = _tr("Мяу! Плеер тут 🐾")              # 2.27: одна реплика и для «Сервисов»
        self.head_nod = time.time()
        self.say(text, speak=0.9, wave=0.0, smile=1.8, bubble_ms=3200)
        if hidden:                              # выглядывает на пару секунд, чтобы было видно, где он
            m.bar_hide(False, save=False)
            m._away_t = time.time() + 2.6       # автоскрытие подождёт, пока человек посмотрит

            def back():
                if m.isVisible() and m.bar_side and m.bar_hT < 1.0 and not m._bar_hovered():
                    if not m.bar_auto:          # у автоскрытия своя логика — вернётся само
                        m.bar_hide(True, save=False)
            QTimer.singleShot(3600, back)

    def open_player(self):
        """Открыть плеер. 2.19: в самый первый раз Тимоша предлагает ТимошаPlay — авторский плейлист."""
        if self._player_in_bar() and self.music.bar_hT >= 1.0:
            self.music.open_over(self)          # 2.26.6: челка спрятана за краем — подсказываем, где плеер
            self._player_hint()
            return
        svc = self.tp_service()
        if self.tp_offered or svc is None or self.__dict__.get("about_mode"):
            self.music.open_over(self)
            return
        self.tp_offered = True
        self._save()
        try:
            from about import AskCloud, Sfx
            if self.__dict__.get("tp_ask") is None:
                self.tp_ask = AskCloud(Sfx(self))
                self.tp_ask.picked.connect(self._tp_answer)
            self._tp_stage = "offer"
            self.play_meow(force=True)
            now = time.time()
            self.speak_until, self.greet_until, self.last_activity = now + 1.2, now + 4.0, now
            self.tp_ask.show_for(self, _tr("Мяу! Хочешь послушать мой плейлист? Это ТимошаPlay — его собрал автор"),
                                 (_tr("Включить"), _tr("Позже")))
        except Exception as e:
            log("предложение ТимошаPlay не показалось:", e)
            self.music.open_over(self)

    def _tp_answer(self, i):
        self.tp_ask.fade_out()
        stage = self.__dict__.get("_tp_stage", "offer")
        if stage == "like":
            if i == 0:
                QTimer.singleShot(420, lambda: self._tp_ask_more("pin",
                    _tr("Мур! Закрепить ТимошаPlay вместо «Мои треки»? Тогда он всегда будет в плеере"),
                    (_tr("Закрепить"), _tr("Не надо"))))
            else:
                self._tp_hint()
            return
        if stage == "pin":
            if i == 0:
                self.set_tp_replace(True)
                self.say(_tr("Готово! Теперь ТимошаPlay — прямо в плеере ♪"), speak=1.0, wave=0.0, smile=2.4, bubble_ms=2600)
            else:
                self._tp_hint()
            return
        svc = self.tp_service()
        if i == 0 and svc is not None:
            self.open_service(svc["id"])
            self._tp_tries = 0
            QTimer.singleShot(25000, self._tp_like_check)     # послушал немного — спрашиваем, нравится ли
        else:
            QTimer.singleShot(200, lambda: self.music.open_over(self))

    def _tp_like_check(self):
        """2.22: пока играет ТимошаPlay — «Нравится?». Если сейчас не играет — подождём ещё (до 3 раз)."""
        if self.tp_replace:
            return
        if self.tplay.playing() and not self.__dict__.get("about_mode"):
            self._tp_ask_more("like", _tr("Ну как, нравится мой плейлист?"), (_tr("Да!"), _tr("Не очень")))
        elif self.__dict__.get("_tp_tries", 0) < 3:
            self._tp_tries = self.__dict__.get("_tp_tries", 0) + 1
            QTimer.singleShot(20000, self._tp_like_check)

    def _tp_ask_more(self, stage, text, labels):
        self._tp_stage = stage
        now = time.time()
        self.speak_until, self.greet_until, self.last_activity = now + 1.2, now + 4.0, now
        self.tp_ask.show_for(self, text, labels)

    def _tp_hint(self):
        self.say(_tr("Хорошо! Если передумаешь: Настройки → Сервисы → ⚙ у ТимошаPlay → «Показывать вместо «Мои треки»»"),
                 speak=1.2, wave=0.0, smile=1.6, bubble_ms=5200)

    def weather_chip_on(self):
        v = self.settings.value("weather_chip", True)
        return v is True or str(v).lower() in ("true", "1")

    def set_weather_chip(self, on):
        """2.26.4: «Окошко погоды в облачках» в «Общих» (по умолчанию включено)."""
        self.settings.setValue("weather_chip", bool(on))

    def _open_clouds(self):
        self._close_popups()
        chip = self.weather_chip_on()
        if chip:
            self.weather.refresh(relocate=True)               # заодно проверяем, не сменилось ли место
        self.clouds.weather = self.weather.data if chip else None
        self.clouds.open_over(self)

    def save_player_pos(self, pos, docked=False):
        self.settings.setValue("player_pos", "%d,%d" % (pos.x(), pos.y()))
        self.settings.setValue("player_docked", "true" if docked else "false")

    def save_track_order(self, folder, names):
        self.track_order[os.path.normcase(os.path.abspath(folder))] = list(names)
        self.settings.setValue("track_order", json.dumps(self.track_order, ensure_ascii=False))

    def save_player_bar(self, side, cx, w):
        self.settings.setValue("player_bar", side or "")
        self.settings.setValue("player_bar_x", int(cx or 0))
        self.settings.setValue("player_bar_w", int(w))

    def save_player_size(self, w, lst):
        self.settings.setValue("player_w", int(w))
        self.settings.setValue("player_list", int(lst))

    def moveEvent(self, e):
        super().moveEvent(e)
        ws = [getattr(self, "music", None), getattr(self, "chat", None), getattr(self, "weather_panel", None),
              getattr(self, "reminder_panel", None), getattr(self, "games_menu", None), getattr(self, "notes_panel", None)]
        ws += [w for k, w in (getattr(self, "game_wins", None) or {}).items() if k != "mouse"]
        for w in ws:
            if w is not None and hasattr(w, "follow_cat"):
                w.follow_cat()                  # закреплённые / примагниченные окна едут вместе с Тимошей (2.25.1: и погода, игры, «Напомнить»)

    def _just_closed(self):
        return any(time.time() - w.hidden_at < 0.35 for w in self.popups)

    def _cloud_picked(self, name, rect):
        self._hover_win = None
        self.clouds.setAttribute(Qt.WA_NoMouseReplay)
        self.clouds.hide()
        # Дать Qt завершить обработку отпускания мыши и снять захват предыдущего Popup.
        QTimer.singleShot(0, self, lambda: self._open_cloud_item(name, rect))

    def _open_cloud_item(self, name, rect):
        if self.quitting:
            return
        if name == "search":
            self.search.open_from(rect, self)
        elif name == "music":
            self.open_main()
        elif name == "chat" and self.chat is not None:
            self.chat.open_over(self)
        elif name == "bell":
            self.open_reminders()
        elif name == "weather":
            self.open_weather()
        else:
            self.panel.open_over(self)

    def _close_popups(self, smooth=False):
        for w in self.popups:
            if w.isVisible() and (not getattr(w, "pinned", False) or (smooth and self._closes_on_cat_click(w))):
                if smooth and hasattr(w, "float_out"):
                    w.float_out(dy=40, ms=320)           # обратная анимация открытия
                else:
                    w.hide()

    def open_reminders(self):
        self._ensure_shown()
        self._close_popups()
        self.reminder_panel.open_over(self)

    def open_about(self):
        """2.17: лапка в настройках — «Обо мне»."""
        try:
            if self.about_flow is None:
                from about import AboutFlow
                self.about_flow = AboutFlow(self)
            applog.step("обо мне")
            self.about_flow.start()
        except Exception as e:
            log("«Обо мне» не открылось:", e)

    def open_chat(self, about=False):
        if self.chat is None or not self.chat_btn:
            return
        self._ensure_shown()
        self.chat.open_over(self)
        if about:
            self.chat.show_about(True)

    def open_key_settings(self):
        """Из чата («Открыть настройки»): сразу страница «Ключик для Тимоши»."""
        self.reopen_settings("key")

    def reopen_settings(self, page="home"):
        self._ensure_shown()
        self._close_popups()
        QTimer.singleShot(60, lambda: self.panel.open_over(self, page))

    # ---------- «Сервисы» ----------
    def save_services(self):
        self.settings.setValue("services", S.dump(self.services))

    def add_service(self, key):
        if key == "notes":
            if self.notes_svc() is None:
                import notes as N
                i = next((k + 1 for k, s in enumerate(self.services) if s.get("key") == "games"), 0)
                self.services.insert(i, N.notes_service())
                self.save_services()
            return
        if key == "games":
            if self.games_svc() is None:
                import games as G
                self.services.insert(1 if self.tp_enabled() else 0, G.games_service())
                self.save_services()
            return
        if key == "tplay":
            if self.tp_enabled():
                return
            self.services.insert(0, S.tplay_service())
        else:
            self.services.append(S.new_service(key))
        self.save_services()

    # ---------- 2.26: заметки ----------
    def notes_svc(self):
        return next((s for s in self.services if s.get("key") == "notes"), None)

    def set_notes_icon(self, **kw):
        svc = self.notes_svc()
        if svc is not None:
            self.update_service(dict(svc, **kw))
            self.music.refresh_services()

    def notes_changed(self):
        prev = getattr(self.panel, "n_prev", None)
        if prev is not None:
            prev.update()

    def open_notes(self):
        self._ensure_shown()
        self._close_popups()
        if self.notes_panel is None:
            import notes as N
            self.notes_panel = N.NotesPanel(self)
            self.popups = self.popups + (self.notes_panel,)
        QTimer.singleShot(60, lambda: self.notes_panel.open_over(self))
        self.head_nod = time.time()

    def open_notes_settings(self, from_panel=False):
        self.panel.back_to_notes = bool(from_panel)
        self.panel.back_to_services = not from_panel
        self.reopen_settings("notes")

    # ---------- 2.25: игры ----------
    def games_svc(self):
        return next((s for s in self.services if s.get("key") == "games"), None)

    def set_games_icon(self, **kw):
        svc = self.games_svc()
        if svc is not None:
            self.update_service(dict(svc, **kw))
            self.music.refresh_services()

    def _game_popups(self):
        """Меню игр прячется вместе с другими окошками; сама игра — нет (партия не пропадёт от клика по Тимоше)."""
        if self.games_menu is not None and self.games_menu not in self.popups:
            self.popups = self.popups + (self.games_menu,)

    def open_games_menu(self):
        self._ensure_shown()
        self._close_popups()
        if self.games_menu is None:
            import games as G
            self.games_menu = G.GamesMenu(self)
            self._game_popups()
        QTimer.singleShot(60, lambda: self.games_menu.open_over(self))
        self.head_nod = time.time()

    def start_game(self, key):
        import games as G
        self._ensure_shown()
        self._close_popups()
        if key == "mouse":
            w = self.game_wins.get("mouse")
            if w is None:
                w = self.game_wins["mouse"] = G.MouseHunt(self)
            QTimer.singleShot(80, w.start)
            return
        for k, other in self.game_wins.items():          # одна игра за раз
            if k != key and k != "mouse" and other.isVisible():
                other.float_out()
        w = self.game_wins.get(key)
        if w is None:
            cls = {"ttt": G.TicTacToe, "chk": G.Checkers, "sea": G.Battleship}[key]
            w = self.game_wins[key] = cls(self)
        QTimer.singleShot(60, lambda: w.open_over(self))

    def game_react(self, mood, text="", sec=2.4):
        """Реакция Тимоши в игре: эмоция на пару секунд и (если есть) реплика."""
        now = time.time()
        self.last_activity = now
        if mood == "laugh":
            self.laugh_until, self.happy_until = now + min(sec, 2.6), 0.0
        elif mood == "happy":
            self.happy_until = now + sec
        else:
            self.magic_mood, self.magic_until = mood, now + sec
        if text:
            self.say(text, speak=min(1.4, 0.4 + len(text) * 0.03), wave=0.0, smile=0.0, bubble_ms=int(max(1800, sec * 1000)))

    # ---------- ТимошаPlay ----------
    def tp_service(self):
        return next((s for s in self.services if s.get("key") == "tplay"), None)

    def tp_enabled(self):
        return self.tp_service() is not None

    def set_tp_icon(self, kind):
        svc = self.tp_service()
        if svc is not None:
            svc = dict(svc, tp_icon=kind)
            self.update_service(svc)
            self.music.refresh_services()

    def set_tp_replace(self, on):
        self.tp_replace = bool(on)
        self._save()
        if self.music.isVisible():
            self.music._sync_local()
            self.music.update()

    def tp_cat_pixmap(self):
        """Кто крутится в пластинке: выбранный Тимоша или «как в стиле» (с эмоцией этого стиля)."""
        key = self.eff_style() if self.tp_cat == "style" else self.tp_cat
        ck = (key, ui.tp_mood(key))
        if self._tp_pm[0] != ck:
            self._tp_pm = (ck, ui.tp_pixmap(key))
        return self._tp_pm[1]

    def set_tp_mood(self, style, mood):
        ui.TP_MOOD[style] = mood
        self.settings.setValue("tp_mood", json.dumps(ui.TP_MOOD))
        if self.music.isVisible():
            self.music.update()

    def remove_service(self, sid):
        for s in self.services:
            if s["id"] == sid and os.path.dirname(os.path.abspath(s.get("image") or ".")) == S.image_dir():
                try:
                    os.remove(s["image"])
                except OSError:
                    pass
        self.services = [s for s in self.services if s["id"] != sid]
        self.save_services()

    def update_service(self, svc):
        self.services = [svc if s["id"] == svc["id"] else s for s in self.services]
        self.save_services()

    def move_service(self, sid, index):
        svc = next((s for s in self.services if s["id"] == sid), None)
        if svc is None:
            return
        self.services.remove(svc)
        self.services.insert(max(0, min(len(self.services), index)), svc)
        self.save_services()

    def open_service(self, sid):
        svc = next((s for s in self.services if s["id"] == sid), None)
        if svc is None:
            return
        if svc.get("key") == "games":             # 2.25: меню игр над Тимошей
            self.open_games_menu()
            return
        if svc.get("key") == "notes":             # 2.26: заметки над Тимошей
            self.open_notes()
            return
        if svc.get("key") == "tplay":             # играет сам Тимоша: открываем плеер на ТимошаPlay
            self._ensure_shown()
            self._close_popups()

            def go():
                self.music.cat = self
                self.music.play_tplay()
                self.music.open_over(self, mode="local" if self.music.tp_active() else "system")
            QTimer.singleShot(60, go)
            self.head_nod = time.time()
            return
        S.open_service(svc)
        self.head_nod = time.time()
        self.say(_tr("{name} — открываю ▶").format(name=svc['name']), speak=0.9, wave=0.0, smile=2.2, bubble_ms=2200)

    def open_service_picker(self):
        self._ensure_shown()
        self._close_popups()
        QTimer.singleShot(60, lambda: self.svc_picker.open_over(self))

    def open_service_settings(self, sid):
        svc = next((s for s in self.services if s["id"] == sid), None)
        if svc is not None and svc.get("key") == "notes":
            self.open_notes_settings(from_panel=False)
            return
        if svc is not None and svc.get("key") in ("tplay", "games"):
            self.panel.back_to_services = True        # «назад» вернёт в список сервисов
            self.panel.back_to_games = False
            self.reopen_settings(svc["key"])
            return
        self._ensure_shown()
        self._close_popups()
        new = svc is None
        self.svc_settings.edit(svc or S.custom_service("", ""), is_new=new)
        QTimer.singleShot(60, lambda: self.svc_settings.open_over(self))

    # ---------- волшебная кнопка ----------
    def magic_click(self):
        now = time.time()
        if now - self.magic_at > 4.0:             # пауза — начинаем сначала
            self.magic_n = 0
        self.magic_at = now
        mood, text = MAGIC[min(self.magic_n, 2)]
        self.magic_n += 1
        self.say(text, speak=1.0, wave=0.0, smile=0.0, bubble_ms=2600)
        if mood == "laugh":
            self.magic_n = 0
            self.panel.float_out()
            self.laugh_until = now + 2.6
            self.happy_until = 0.0
            self.confetti.burst(self)
        else:
            self.magic_mood, self.magic_until = mood, now + 2.4

    def set_chat_button(self, on):
        """Выключатель «Поболтать»: без него нет облачка и окна чата."""
        self.chat_btn = on
        self.clouds.set_items(self.chat_enabled and on)
        if not on and self.chat is not None and self.chat.isVisible():
            self.chat.hide()
        self._save()

    # ---------- память о хозяине ----------
    def remember(self, kind, value, auto=False):
        """auto=True — Тимоша запомнил сам из разговора (в списке помечается «из чата»)."""
        value = (value or "").strip()
        if kind == "name":
            self.profile["name"] = value[:40]
        elif value and not self.knows("fact", value):
            self.profile["facts"] = (self.profile.get("facts", []) + [value[:120]])[-30:]
            if auto:
                self.profile["auto"] = (self.profile.get("auto", []) + [value[:120]])[-30:]
        self.profile["auto"] = [f for f in self.profile.get("auto", []) if f in self.profile["facts"]]
        self._save()

    def forget(self, kind, value):
        """«Отменить» под строчкой «🐾 Запомнил: …»."""
        v = (value or "").strip().lower()
        if kind == "name":
            if (self.profile.get("name") or "").strip().lower() == v:
                self.profile["name"] = ""
        else:
            self.profile["facts"] = [f for f in self.profile.get("facts", []) if f.strip().lower() != v]
            self.profile["auto"] = [f for f in self.profile.get("auto", []) if f.strip().lower() != v]
        self._save()

    def forget_all(self):
        """«Забыть всё обо мне»: имя, факты и текущий разговор в чате. Настройки, напоминалки и ключ — на месте."""
        self.profile = {}
        self._save()
        if self.chat is not None:
            self.chat._clear()
            self.chat.about.refresh()
        log("память о хозяине стёрта")

    def forget_fact(self, i):
        facts = self.profile.get("facts", [])
        if 0 <= i < len(facts):
            f = facts.pop(i)
            self.profile["auto"] = [a for a in self.profile.get("auto", []) if a != f]
            self._save()

    def knows(self, kind, value):
        v = (value or "").strip().lower()
        if kind == "name":
            return v == (self.profile.get("name") or "").strip().lower()
        return any(v == f.strip().lower() for f in self.profile.get("facts", []))

    # ---------- напоминалки ----------
    def add_reminder(self, text, at, speak=True):
        r = self.reminders.add(text, at)
        if speak and self.isVisible():
            w = when_text(at)
            w = _tr("в ") + w.split(" · ")[1] if " · " in w else w
            self.say(_tr("Напомню {w} ⏰").format(w=w), speak=1.0, wave=0.0, smile=2.5, bubble_ms=2600)
        return r

    def _check_reminders(self, now):
        due = self.reminders.pop_due(now)
        if due:
            self.alert_queue += due
            if self.isHidden() and getattr(self, "tray", None) is not None:
                for r in due:          # Тимоша спрятан — хотя бы уведомление Windows
                    self.tray.showMessage(_tr("⏰ Тимоша напоминает"), r["text"], QIcon(asset("tray_head.png")), 10000)
        if self.alert_cur is None and self.alert_queue and self.isVisible():
            self._show_alert(self.alert_queue.pop(0))
        if self.alert_cur is not None and self.alert.isVisible():
            if self.remind_again and now >= self.alert_meow:     # «Напоминать снова»: мяу и помахать
                self.alert_meow = now + self.remind_again * 60
                self.play_meow()
                self._wave(2.4)
                self.alert_wave = now
            elif now - self.alert_wave > 20:
                self._wave(2.2)                          # пока не нажали «Готово» — иногда машет снова
                self.alert_wave = now

    def _show_alert(self, r):
        self.alert_cur = r
        self.alert.show_for(self, r["id"], r["text"])
        self.alert_wave = time.time()
        self.alert_meow = time.time() + self.remind_again * 60
        self.play_meow(times=2)
        self.speak_until = time.time() + 1.2
        self._wave(2.8)
        self.greet_until = time.time() + 3.5
        self._activity()

    def _wave(self, sec):
        now = time.time()
        self.wave_until = now + sec
        self.wave_t0 = now

    def play_meow(self, force=False, times=1):
        """«Мяу» напоминалки: каждый раз случайное из трёх, но не то же, что в прошлый раз.
        times=2 — мяукнуть дважды (разными). force — кнопка «послушать» в настройках."""
        if not (self.meow or force):
            return
        try:
            if not self.meow_fx:
                from PySide6.QtMultimedia import QSoundEffect
                from PySide6.QtCore import QUrl
                for i in (1, 2, 3):
                    fx = QSoundEffect(self)
                    fx.setSource(QUrl.fromLocalFile(asset(f"meow{i}.wav")))
                    self.meow_fx.append(fx)
            i = random.choice([k for k in range(len(self.meow_fx)) if k != self.meow_last])
            self.meow_last = i
            fx = self.meow_fx[i]
            fx.setVolume(self.meow_vol)
            fx.play()
            if times > 1:
                QTimer.singleShot(1150, lambda: self.play_meow(force, times - 1))
        except Exception as e:
            print(_tr("Мяу не получилось:"), e)

    def _next_alert(self):
        self.alert_cur = None
        self.last_activity = time.time()

    def _alert_done(self, rid):
        self.reminders.mark_done(rid)
        self._next_alert()

    def _snooze(self, rid):
        self.reminders.snooze(rid, self.remind_snooze * 60)
        self._next_alert()

    # ---------- горячие клавиши ----------
    def set_hotkey(self, name, binding):
        for k, v in list(self.hotkey_keys.items()):     # одно сочетание — одно действие
            if binding and v == list(binding) and k != name:
                self.hotkey_keys[k] = []
        self.hotkey_keys[name] = list(binding) if binding else []
        self._save()
        self.hotkeys.set_keys(self.hotkey_keys)
        self.panel.keys_exp.summary = self.panel._keys_summary()
        self.panel.keys_exp.update()
        self.panel.update()

    def _ensure_shown(self):
        if self.isHidden():
            self.show_from_tray()

    def _hotkey(self, name):
        if self.quitting:
            return
        if name == "toggle":
            if self.isHidden():
                self.show_from_tray()
            else:
                self.hide_to_tray(quiet=True)
        elif name == "search":
            self._ensure_shown()
            self._close_popups()
            k = self.k
            top = self.mapToGlobal(QPoint(int(220 * k), int(40 * k)))
            self.search.open_from(QRect(top.x() - 70, top.y() - 110, 140, 92), self)
        elif name == "chat":
            self.open_chat()
        elif name == "remind":
            self.open_reminders()
        elif name == "music":
            self.music.toggle_play()

    # ---------- прозрачность и «не мешать» ----------
    def set_opacity(self, v):
        self.opacity = max(0.3, min(1.0, v))
        if self.fade is None or self.fade.state() != QPropertyAnimation.State.Running:
            self.setWindowOpacity(self.opacity)
        self._save()

    def set_dnd(self, on):
        self.dnd = on
        if not on and self.dnd_hidden:
            self.dnd_hidden = False
            self.show()
        self._save()

    def _check_dnd(self):
        if not self.dnd or self.quitting or self.tray_hidden:
            return
        c = self.mapToGlobal(QPoint(int(W * self.k / 2), int(H * self.k / 2)))
        full = fullscreen_app((c.x(), c.y()))
        if not full:
            self.dnd_override = False
        if full and not self.dnd_hidden and self.isVisible() and not self.dnd_override:
            self._close_popups()
            self.speech.hide()
            if self.alert.isVisible():
                self.alert.hide()
                if self.alert_cur is not None:          # покажем, когда вернёмся
                    self.alert_queue.insert(0, self.alert_cur)
                    self.alert_cur = None
            self.dnd_hidden = True
            import winsys
            log(_tr("«Не мешать»: спрятался — на весь экран"), winsys.LAST_FULL)
            self.hide()
        elif not full and self.dnd_hidden:
            self.dnd_hidden = False
            log(_tr("«Не мешать»: вернулся"))
            self.setWindowOpacity(self.opacity)
            self.show()

    # ---------- комментарии к песням ----------
    def _check_music(self, now):
        lp_ = self.music.playing_player()
        if lp_ is not None:
            i = lp_.info()
            key = ("local", i.get("title", ""), i.get("artist", ""))
        elif self.media.info.get("playing"):
            i = self.media.info
            key = ("sys", i.get("title", ""), i.get("artist", ""))
        else:
            return
        if key == self.track_key:
            return
        first = self.track_key is None
        self.track_key = key
        if first or self.music_talk not in MUSIC_EVERY or not key[1] or not key[2]:
            return                                       # без исполнителя — скорее видео, а не песня
        self.tracks_heard += 1
        if self.tracks_heard < MUSIC_EVERY[self.music_talk]:     # «Часто» — каждая 3-я, «Иногда» — 10-я
            return
        busy = (self.isHidden() or now - self.last_activity > 90 or self.alert.isVisible() or
                now < self.greet_until or (self.chat is not None and self.chat.isVisible()))
        if busy:
            return                                       # прокомментирует следующую
        self.tracks_heard = 0
        a, t = key[2], key[1]
        if len(t) > 22:
            t = t[:21] + "…"
        if len(a) > 18:
            a = a[:17] + "…"
        self.say(random.choice(MUSIC_TALK).format(a=a, t=t), speak=1.0, wave=0.0, smile=2.5, bubble_ms=3200)

    def _style_tick(self, now):
        if int(now) != int(getattr(self, "_style_sec", 0)):          # раз в секунду — ночная Лагуна
            self._style_sec = now
            if (self.style_night or self.maslenitsa_auto) and self.eff_style() != self.y2k.style:
                self._apply_style(sound=False)
        pl = self.music.playing_player()
        lp = pl is not None
        mp = bool(self.media.info.get("playing"))
        playing = lp or mp
        paused = (not playing) and bool(self.media.info.get("title"))
        if lp:
            i = pl.info()
        else:
            i = self.media.info
        track = (i.get("title", ""), i.get("artist", "")) if playing else None
        level = 0.0
        if playing and self.y2k.style == "lagoon":       # лампа светит в такт громкости
            if now - getattr(self, "_lv_t", 0.0) > 0.05:
                self._lv_t = now
                lv = None
                if mp and not lp:
                    try:
                        lv = self.music._eq_level()
                    except Exception:
                        lv = None
                if lv is not None:
                    self._lv_gain = max(lv, getattr(self, "_lv_gain", 0.2) * 0.995, 0.06)
                    lv = min(1.0, lv / self._lv_gain)
                    self._lv_quiet = getattr(self, "_lv_quiet", 0.0) + 0.05 if lv < 0.01 else 0.0
                if lv is None or getattr(self, "_lv_quiet", 0.0) > 1.5:
                    lv = 0.45 + 0.45 * abs(math.sin(now * 4.2)) * (0.7 + 0.3 * math.sin(now * 0.9))
                self._lv = lv
            level = getattr(self, "_lv", 0.5)
        self.y2k.update(now, playing, paused, track, level)

    # ---------- оформление ----------
    def set_theme(self, mode=None, accent=None):
        if mode:
            self.theme_mode = mode
        if accent:
            self.accent = accent
        apply_theme(self.theme_mode, self.accent)
        self._save()

    def _system_theme_changed(self, *_):
        if self.theme_mode == "system":
            apply_theme("system", self.accent)

    # ---------- разговор ----------
    def chat_key(self):
        return self._chat_key

    def set_chat_key(self, key, notify=True):
        from chat import protect_key
        self._chat_key = key
        self._client = None
        self.settings.setValue("chat_key", protect_key(key) if key else "")
        if notify and self.chat is not None:
            self.chat.key_changed()

    def chat_client(self):
        from chat import GigaChat
        if self._client is None or self._client.key != self._chat_key:
            self._client = GigaChat(self._chat_key)
        return self._client

    def chat_state(self, state):
        """think — задумался, talk — говорит (пока приходит ответ), smile — улыбается после ответа."""
        now = time.time()
        self.chat_mode = state
        self.chat_until = now + {"think": 30.0, "talk": 0.7, "smile": 3.5, "sad": 2.5}.get(state, 1.0)
        self._activity()

    # ---------- настройки (вызываются из панели) ----------
    def set_option(self, attr, v):
        setattr(self, attr, v)
        self._save()
        if attr == "maslenitsa_bg":
            ui.skin.CUR["maslenitsa_bg"] = v
        if attr == "maslenitsa_auto":
            self._apply_style(sound=False)
        if attr == "remind_snooze":
            self.alert.set_snooze_minutes(v)
        if attr in ("style_night", "style_bg"):
            self._apply_style(sound=False)
        if attr.startswith("xmas_"):
            self._xmas_sync()

    # ---------- Новый год (2.28) ----------
    def set_maslenitsa_show(self, on):
        self.maslenitsa_show = bool(on)
        if not on and self.style == "maslenitsa":
            self.set_style("normal")
        else:
            self._save()

    def set_xmas_show(self, on):
        """«Новогодний стиль» в блоке «Новый год»: включили — в выборе стилей появилась карточка;
        выключили, когда он выбран, — возвращаемся к стилю, который был до него."""
        self.xmas_show = bool(on)
        if not on and self.style == "newyear":
            self.set_style(self.style_prev if self.style_prev != "newyear" else "normal")
        self._save()
        self._xmas_sync()

    def _xmas_hidden(self, now=None):
        now = now or time.time()
        if (self.isHidden() or self.quitting or getattr(self, "tray_hidden", False) or getattr(self, "dnd_hidden", False)
                or getattr(self, "about_mode", False)):
            return True
        if now - getattr(self, "_xmas_full_t", 0.0) > 2.0:          # игра или видео на весь экран — снег прячем
            self._xmas_full_t = now
            try:
                c = self.mapToGlobal(QPoint(int(W * self.k / 2), int(H * self.k / 2)))
                self._xmas_full = bool(fullscreen_app((c.x(), c.y())))
            except Exception:
                self._xmas_full = False
        return getattr(self, "_xmas_full", False)

    def _xmas_sync(self):
        x = getattr(self, "xmas", None)
        if x is None:
            return
        try:
            x.sync(self.eff_style() == "newyear", self.xmas_snow, self.xmas_amount, self.xmas_balls, self._xmas_hidden())
        except Exception as e:
            log("новогодний снег:", e)

    def on_snowman(self):
        """Слепили снеговика — Тимоша радуется."""
        self.happy_until = time.time() + 3.0
        self.say(_tr("Мяу! Снеговик! 🐾"), speak=0.9, wave=2.0, smile=3.0, bubble_ms=2600)

    def _xmas_midnight(self, now):
        """В ночь на 1 января, в 00:00 — салют над Тимошей и «С Новым годом!». Если в этот момент открыта игра
        на весь экран, поздравит, когда выйдешь (до 3 часов ночи). Раз в год."""
        if not (self.xmas_show and self.xmas_greet):
            return
        lt = time.localtime(now)
        if not (lt.tm_mon == 1 and lt.tm_mday == 1 and lt.tm_hour < 3):
            return
        try:
            done = int(self.settings.value("xmas_greeted", 0) or 0)
        except (TypeError, ValueError):
            done = 0
        if done == lt.tm_year or self._xmas_hidden(now):
            return
        self.settings.setValue("xmas_greeted", lt.tm_year)
        head = self.mapToGlobal(QPoint(int(220 * self.k), int((PAD_T + 60) * self.k)))
        self.xmas.fireworks(head.x(), head.y())
        self.happy_until = now + 10.0
        self.say(_tr("С Новым годом! Мур-р 🐾"), speak=1.2, wave=3.0, smile=10.0, bubble_ms=6000)

    def _maslenitsa_greet(self, now):
        """3.1: на масленичной неделе раз в год встречает блинами (если Масленица и поздравление включены)."""
        if not (self.maslenitsa_show and self.maslenitsa_greet) or not maslenitsa_week(now):
            return
        year = time.localtime(now).tm_year
        try:
            done = int(self.settings.value("maslenitsa_greeted", 0) or 0)
        except (TypeError, ValueError):
            done = 0
        if done == year or self.isHidden() or self._xmas_hidden(now) or now - self.last_activity > 60:
            return
        self.settings.setValue("maslenitsa_greeted", year)
        self.happy_until = now + 6.0
        self.say(_tr("С Масленицей! Блины уже готовы 🥞"), speak=1.2, wave=2.5, smile=8.0, bubble_ms=6000)

    # ---------- стили (2.4) ----------
    def eff_style(self):
        """Стиль сейчас: выбранный, Масленица на масленичной неделе или Лагуна ночью (с 22:00 до 7:00)."""
        if self.maslenitsa_auto and self.maslenitsa_show and maslenitsa_week():
            return "maslenitsa"
        if self.style_night:
            h = time.localtime().tm_hour
            if h >= 22 or h < 7:
                return "lagoon"
        return self.style

    def set_style(self, st):
        if st not in ui.skin.NAMES or (st == "maslenitsa" and not self.maslenitsa_show):
            return
        if st == "newyear" and self.style != "newyear":
            self.style_prev = self.style                 # 2.28: куда вернуться, если выключат «Новогодний стиль»
        applog.step("стиль " + st)
        self.style = st
        self._save()
        self._apply_style(sound=True)
        log("стиль:", st)

    def _apply_style(self, sound=False):
        st = self.eff_style()
        changed = st != self.y2k.style
        self.y2k.set_style(st)
        ui.set_skin(st, self.style_bg)
        if getattr(self, "panel", None) is not None and self.panel.isVisible() and getattr(self.panel, "page", "") == "look":
            self.panel._look_lock()
        for w in (self.clouds, self.search, self.music, self.panel, self.reminder_panel, self.svc_picker,
                  self.svc_settings, self.chat, self.alert):
            if w is not None:
                w.update()
        self._xmas_sync()
        if changed and sound:
            if st in ("chrome", "aqua", "memory"):
                self.play_sfx(st + "_on")
            self.last_activity = time.time()

    def play_sfx(self, name, gain=1.0):
        """Звуки стилей: chrome_on / aqua_on / memory_on и *_click (assets/y2k/sfx)."""
        if self.style_snd == "off":
            return
        if self.style_snd == "quiet":
            gain *= 0.4
        try:
            fx = self.sfx.get(name)
            if fx is None:
                from PySide6.QtMultimedia import QSoundEffect
                from PySide6.QtCore import QUrl
                fx = QSoundEffect(self)
                fx.setSource(QUrl.fromLocalFile(asset(f"y2k/sfx/{name}.wav")))
                self.sfx[name] = fx
            fx.setVolume(min(1.0, max(0.15, self.meow_vol) * (0.55 if name.endswith("click") else 0.8) * gain))
            fx.play()
        except Exception as e:
            log("звук стиля не сыграл:", name, e)

    def click_sfx(self):
        st = self.y2k.style
        if st in ("chrome", "aqua", "memory"):
            self.play_sfx(st + "_click")

    def typing_now(self, now):
        return (bool(self.held) or now - self.key_t < 0.15) and self.mood(now) != "sleep"

    def set_ui_lang(self, lang):
        """Язык интерфейса: сохраняем и перезапускаемся (все окна строятся заново на новом языке)."""
        self.settings.setValue("ui_lang", lang)
        self.settings.sync()
        QTimer.singleShot(250, lambda: self._restart("lang"))

    def set_voice_lang(self, lang):
        self.voice_lang = lang
        ui.VOICE_LANG[0] = lang
        self._save()

    SENS_LO, SENS_HI = 0.04, 0.005         # «тихо» … «чутко» (порог громкости)

    def sens_level(self):
        """Порог → положение ползунка 0..1 (шкала логарифмическая)."""
        v = max(self.SENS_HI, min(self.SENS_LO, self.sens))
        return math.log(v / self.SENS_LO) / math.log(self.SENS_HI / self.SENS_LO)

    def set_sens_level(self, x):
        self.sens = self.SENS_LO * (self.SENS_HI / self.SENS_LO) ** max(0.0, min(1.0, x))
        self._save()

    def set_mic_device(self, name):
        self.mic_device = name or ""
        self.mic.set_device(audio.find_device(self.mic_device) if self.mic_device else None)
        self._save()

    # ---------- перенести / сбросить ----------
    KEEP = ("reminders", "profile", "chat_key", "chat_key_at", "pos", "pad_224", "services", "tp_seeded", "games_seeded", "notes_seeded", "ui_lang")        # что не трогает «Сбросить настройки»

    def export_settings(self, path):
        """Копия в файл: настройки, напоминалки, память (без ключика — он зашифрован под этот компьютер)."""
        self._save()
        data = {"timosha": VERSION, "app": APP, "settings": {}}
        for k in self.settings.allKeys():
            if k in ("chat_key", "pos", "installed_v4"):
                continue
            v = self.settings.value(k)
            if isinstance(v, (str, int, float, bool)) or v is None:
                data["settings"][k] = v
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            return True
        except OSError:
            return False

    def import_settings(self, path):
        """Загрузить копию; при успехе Тимоша перезапускается. Возвращает текст ошибки или ""."""
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            vals = data["settings"]
            if not isinstance(vals, dict):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            return _tr("Это не файл Тимоши")
        for k, v in vals.items():
            if k not in ("chat_key", "pos") and v is not None:
                self.settings.setValue(k, v)
        self.settings.sync()
        self._restart("import")
        return ""

    def reset_settings(self):
        self._no_save = True
        keep = {k: self.settings.value(k) for k in self.KEEP if self.settings.contains(k)}
        self.settings.clear()
        for k, v in keep.items():
            self.settings.setValue(k, v)
        self.settings.sync()
        self._restart("reset")

    def _restart(self, why):
        log(_tr("перезапуск:"), why)
        """Запускаем Тимошу заново (новые настройки так применяются целиком) и тихо выходим."""
        from PySide6.QtCore import QProcess
        self.quitting = True
        try:
            self.xmas.close()
        except Exception:
            pass
        self.hotkeys.pause()
        if self.panel.isVisible():
            self.panel.hide()
        if getattr(sys, "frozen", False):
            prog, args = sys.executable, []
        else:
            prog, args = sys.executable, [os.path.abspath(sys.argv[0])]
        args += [a for a in sys.argv[1:] if not a.startswith("--after=")] + ["--after=" + why]
        self.music.appvol.restore()
        self._save()
        applog.clean_exit()
        QProcess.startDetached(prog, args)
        self.speech.hide()
        self.media.stop()
        self.local.stop()
        self.tplay.stop()
        if getattr(self, "tray", None) is not None:
            self.tray.hide()
        QApplication.quit()

    def size_percent(self):
        return self.k / BASE_K * 100

    def set_size_percent(self, pct):
        """Меняем размер, оставляя котика стоять на том же месте (по низу и центру)."""
        pct = max(50.0, min(250.0, pct))
        g = self.geometry()
        cx, bottom = g.x() + g.width() / 2, g.y() + g.height()
        self.k = BASE_K * pct / 100
        self._resize()
        self.move(int(cx - self.width() / 2), int(bottom - self.height()))
        applog.step(f"размер {int(pct)}%")
        self.save_timer.start(400)               # сохраняем, когда перестали крутить

    def set_on_top(self, on):
        self.on_top = on
        self._apply_flags()
        self.show()
        self._save()

    def _autostart_cmd(self):
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}"'
        py = sys.executable
        pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
        return f'"{pyw if os.path.exists(pyw) else py}" "{os.path.abspath(__file__)}"'

    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def autostart_enabled(self):
        if sys.platform != "win32":
            return False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                winreg.QueryValueEx(k, APP)
            return True
        except OSError:
            return False

    def fix_autostart_path(self):
        """Тимоша переехал (например, в Program Files) — автозапуск ведём на новое место."""
        if sys.platform != "win32" or not getattr(sys, "frozen", False):
            return
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as k:
                val = winreg.QueryValueEx(k, APP)[0]
        except OSError:
            return
        if os.path.normcase(val.strip().strip('"')) != os.path.normcase(sys.executable):
            log("автозапуск: новый путь", sys.executable)
            self.set_autostart(True)

    def set_autostart(self, on):
        if sys.platform != "win32":
            return
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, self._autostart_cmd())
                else:
                    try:
                        winreg.DeleteValue(k, APP)
                    except OSError:
                        pass
        except OSError as e:
            print(_tr("Автозапуск:"), e)

    def set_mic(self, on):
        self.mic_on = on
        self.mic.set_enabled(on)
        if not on:
            self.mouth = 0.0
        self._save()

    # ---------- трей ----------
    def make_tray(self):
        self.tray = QSystemTrayIcon(QIcon(asset("tray_head.ico")), self)
        self.tray.setToolTip(_tr("Тимоша"))
        menu = QMenu()
        self.tray_toggle = QAction(_tr("Спрятать Тимошу"), menu)
        self.tray_toggle.triggered.connect(lambda: self.show_from_tray() if self.isHidden() else self.hide_to_tray())
        a_music = QAction(_tr("Музыка"), menu)
        a_music.triggered.connect(lambda: (self.show_from_tray(), self.open_player()))
        a_rem = QAction(_tr("Напомнить…"), menu)
        a_rem.triggered.connect(self.open_reminders)
        a_quit = QAction(_tr("Выйти"), menu)
        a_quit.triggered.connect(self.quit_app)
        menu.addAction(self.tray_toggle)
        menu.addAction(a_music)
        menu.addAction(a_rem)
        menu.addSeparator()
        menu.addAction(a_quit)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_click)
        self.tray.show()

    def _tray_click(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isHidden():
                self.show_from_tray()
            else:
                self.hide_to_tray()

    def hide_to_tray(self, quiet=False):
        for w in self.popups:
            if w.isVisible() and not getattr(w, "free", False):      # отцепленные плеер и чат остаются
                w.hide()
        if self.alert.isVisible():
            self.alert.hide()
            if self.alert_cur is not None:
                self.alert_queue.insert(0, self.alert_cur)
                self.alert_cur = None
        self.speech.hide()
        self.hide()
        self.tray_hidden = True
        self.dnd_hidden = False
        self.tray_toggle.setText(_tr("Показать Тимошу"))
        if not quiet and QSystemTrayIcon.supportsMessages():
            title, text = random.choice(TRAY_BYE)
            # сообщение показываем чуть позже: если вызвать сразу при скрытии окна, Windows его иногда теряет
            QTimer.singleShot(250, lambda: self.tray.showMessage(title, text, QIcon(asset("tray_head.png")), 4000))

    def start_in_tray(self):
        """Запуск в трее (и при автозапуске с Windows): окна не показываем, Тимоша ждёт в трее."""
        self.tray_hidden = True
        self.greet_pending = True
        self.tray_toggle.setText(_tr("Показать Тимошу"))
        log("запуск в трее")
        if QSystemTrayIcon.supportsMessages():
            QTimer.singleShot(1200, lambda: self.tray.showMessage(
                _tr("Тимоша в трее 🐾"), _tr("Позови кликом по значку или горячей клавишей"), QIcon(asset("tray_head.png")), 4000))

    def show_from_tray(self):
        if self.greet_pending:              # первый раз после запуска в трее — здороваемся как при запуске
            self.greet_pending = False
            self.tray_hidden = False
            self.tray_toggle.setText(_tr("Спрятать Тимошу"))
            self.last_activity = time.time()
            self.hello()
            return
        self.tray_hidden = False
        if self.dnd_hidden:                 # позвали сами во время игры — не прячемся, пока она не закончится
            self.dnd_override = True
        self.dnd_hidden = False
        if self.isHidden():
            self.setWindowOpacity(self.opacity)
            self.show()
            self.raise_()
            self.last_activity = time.time()
        self.tray_toggle.setText(_tr("Спрятать Тимошу"))

    # ---------- привет и пока ----------
    def say(self, text, speak=1.5, wave=2.6, smile=4.0, bubble_ms=3600):
        """Тимоша говорит фразу: облачко рядом, рот «произносит», машет лапкой, потом улыбается."""
        now = time.time()
        self.speech.say(self, text, bubble_ms, game=self._speech_game())
        self.speak_until = now + speak
        self.wave_until = now + wave
        self.wave_t0 = now
        self.greet_until = now + smile
        self.last_activity = now

    def _speech_game(self):
        """2.25.2: окно игры над Тимошей (если открыто) — облачко с репликой его не закрывает. Только игры."""
        best = None
        wins = list((self.game_wins or {}).items()) + ([("menu", self.games_menu)] if self.games_menu is not None else [])
        for key, w in wins:
            if key == "mouse" or w is None or not w.isVisible() or getattr(w, "closing", False) or not hasattr(w, "card"):
                continue
            c = w.card
            r = QRect(w.mapToGlobal(QPoint(int(c.x()), int(c.y()))), QSize(int(c.width()), int(c.height())))
            best = r if best is None else best.united(r)
        return best

    def _fade(self, start, end, ms, done=None):
        ui.retire_anim(self.fade)
        self.fade = None
        a = QPropertyAnimation(self, b"windowOpacity", self)
        a.setDuration(ms)
        a.setStartValue(start)
        a.setEndValue(end)
        a.setEasingCurve(QEasingCurve.InOutCubic)
        if done:
            a.finished.connect(done)
        self.fade = a
        a.start()

    def hello(self, text=HELLO):
        """При запуске: плавно появляется и здоровается. 2.25: второй репликой — погода
        (не в самый первый запуск: там знакомство; выключается в «Общих»)."""
        self.setWindowOpacity(0.0)
        self.show()
        self._fade(0.0, self.opacity, 450)
        QTimer.singleShot(380, lambda: self.say(text))
        if text == HELLO and not self.first_run and self.weather_on_start:
            QTimer.singleShot(380 + 3900, lambda: self._say_weather(tries=3))
        if self.meow_hello:
            QTimer.singleShot(420, lambda: self.play_meow(force=True))  # разок мяукает вместе с репликой
            st = self.eff_style()
            if st in ("chrome", "aqua", "memory"):    # звук стиля — приглушённо, вместе с мяу
                QTimer.singleShot(420, lambda: self.play_sfx(st + "_on", 0.35))

    # ---------- 2.25: погода ----------
    def _say_weather(self, tries=1):
        if self.quitting or self.isHidden():
            return
        w = self.weather
        if w.data is None:
            if tries > 1:
                if not w.busy:
                    w.refresh()
                QTimer.singleShot(2500, lambda: self._say_weather(tries - 1))
            return
        import weather as W
        txt = W.phrase_start(w.data, w.units()) if _flag(self.settings.value("weather_tips"), True) else \
            _tr("Кстати, на улице {t} и {d}").format(t=W.temp_str(w.data.get("t")), d=W.desc_of(w.data.get("code")).lower())
        self.say(txt, speak=1.6, wave=0.0, smile=3.0, bubble_ms=5200)

    def open_weather(self):
        self._ensure_shown()
        self._close_popups()
        if self.weather_panel is None:
            from weather import WeatherPanel
            self.weather_panel = WeatherPanel(self)
            self.bridge.desktop_click.connect(self.weather_panel.dismiss_on_desktop_click, Qt.QueuedConnection)
            self.popups = self.popups + (self.weather_panel,)
        self.weather_panel.open_over(self)
        self.head_nod = time.time()

    def _rain_check(self):
        """«Предупреждать о дожде»: за час до дождя — облачком (не чаще раза в 3 часа)."""
        if not _flag(self.settings.value("weather_rain"), False) or self.isHidden() or self.quitting or \
                getattr(self, "tray_hidden", False):
            return
        self.weather.refresh()
        d = self.weather.data
        import weather as W
        if not d or W.kind_of(d.get("code")) in ("rain", "drizzle", "storm", "sleet") or time.time() - self._rain_t < 3 * 3600:
            return
        hs = d.get("hours") or []
        if hs and (hs[0].get("pp") or 0) >= 60 and W.kind_of(hs[0].get("code")) in ("rain", "drizzle", "storm", "sleet"):
            self._rain_t = time.time()
            self.say(_tr("Через час дождь — возьми зонтик ☂"), speak=1.2, wave=0.0, smile=2.0, bubble_ms=4200)

    # ---------- 2.25: громкость других программ — только пока Тимоша запущен ----------
    def _init_appvol_guard(self):
        av = self.music.appvol
        try:
            av.load_pending(json.loads(self.settings.value("appvol_orig", "{}") or "{}"))
        except (TypeError, ValueError):
            pass

        def store(d):
            self.settings.setValue("appvol_orig", json.dumps(d))
            self.settings.sync()
        av.store = store
        self._vol_guard = QTimer(self)
        self._vol_guard.timeout.connect(self._guard_appvol)
        self._vol_guard.start(3000)
        QApplication.instance().aboutToQuit.connect(av.restore)

    def _guard_appvol(self):
        """Программа больше не играет в плеере (закрыли, переключились) — сразу возвращаем ей громкость."""
        av = self.music.appvol
        if not av.orig:
            return
        from winsys import _want_proc
        cur = _want_proc((self.media.info or {}).get("app_id", "")) if (self.media.info or {}).get("playing") is not None else ""
        others = [n for n in av.orig if not (cur and (n.replace(".exe", "") == cur or cur in n))]
        if others:
            av.restore(others)

    def quit_app(self):
        """Выход: не исчезает сразу — машет лапкой, говорит «Возвращайся скорее!» и тает."""
        if self.quitting:
            return
        self.quitting = True
        try:
            self.xmas.close()
        except Exception:
            pass
        self._save()
        for w in self.popups + ((self.chat,) if self.chat is not None else ()) + tuple(self.game_wins.values()):
            if w.isVisible():
                w.hide()
        self.alert.hide()
        self.hotkeys.pause()
        if self.isHidden():
            self.setWindowOpacity(self.opacity)
            self.show()
        self.happy_until = self.laugh_until = self.return_until = 0.0
        self.antic = None
        self.say(BYE, speak=1.4, wave=2.7, smile=3.4, bubble_ms=2700)
        log(_tr("выход"))
        if self.meow_hello:
            QTimer.singleShot(1900, lambda: self.play_meow(force=True))  # мяу в конце — и тает
        QTimer.singleShot(2750, lambda: self._fade(self.windowOpacity(), 0.0, 450, self._final_quit))

    def _stop_input(self):
        self.timer.stop()
        self.hotkeys.pause()
        self.mic.set_enabled(False)
        for listener in self.input_listeners:
            listener.stop()
        for listener in self.input_listeners:
            try:
                listener.join(1.0)
            except Exception as e:
                log("input listener:", e)
        self.input_listeners.clear()

    def _final_quit(self):
        self.music.appvol.restore()
        self._save()
        applog.clean_exit()
        self.speech.hide()
        self.media.stop()
        self.local.stop()
        self.tplay.stop()
        if getattr(self, "tray", None) is not None:
            self.tray.hide()
        QApplication.quit()

    # ---------- настроение ----------
    def mood(self, now):
        if self.__dict__.get("about_mode"):     # «Обо мне»: стоит, смотрит на тебя и улыбается
            return "chat_talk" if now < self.speak_until else "smile"
        if now < self.laugh_until:
            return "laugh"
        if now < self.magic_until:
            return self.magic_mood
        if now < self.happy_until:
            return "happy"
        y = self.__dict__.get("y2k")
        if y is not None and y.props == ("mtab",) and y.swap is None:
            return "smile"                       # гладит слоника: улыбается и довольно жмурится
        if now < self.greet_until:             # здоровается / прощается
            return "chat_talk" if now < self.speak_until else "smile"
        if self.chat_mode and now < self.chat_until:
            return {"think": "think", "talk": "chat_talk", "smile": "smile", "sad": "sad"}[self.chat_mode]
        if self.chat_mode == "talk":           # ответ дописан, а «улыбку» ещё не включили — ждём
            return "smile"
        if now < self.return_until:
            return "back"
        idle = now - self.last_activity
        sad = self.idle_min * 60
        if idle >= sad * 5:
            return "sleep"
        if idle >= sad * 3:
            return "very_sad"
        if idle >= sad:
            return "sad"
        return "base"

    MOODS = {
        #            уши      усы       брови    веко          зрачок    рот       dy   наклон
        "base":     ("ears_up", "whisk0", None, "base", None, "flat", 0, 0),
        "sad":      ("ears_half", "whisk1", "brow1", "lid_sad", (11, 17), "frown", 0, 0),
        "very_sad": ("ears_down", "whisk2", "brow2", "lid_vsad", (13, 19), "wobble", 8, 0),
        "sleep":    ("ears_down", "whisk2", None, "closed", None, "sleep", 12, 6),
        "back":     ("ears_up", "whisk0", None, None, (12, 18), "o", -4, 0),
        "happy":    ("ears_up", "whisk0", None, "happy", None, "smile", -3, 0),
        "laugh":    ("ears_up", "whisk0", None, "happy", None, "laugh", -4, 0),
        "think":    ("ears_up", "whisk0", None, "base", None, "flat", -2, -4),
        "chat_talk": ("ears_up", "whisk0", None, "base", None, "flat", -2, 0),
        "smile":    ("ears_up", "whisk0", None, "base", None, "smile", -2, 0),
        "wary":     ("ears_half", "whisk1", "brow1", None, (10, 15), "frown", 2, 5),     # «осторожнее…»
        "shock":    ("ears_up", "whisk0", None, None, (7, 10), "o", -6, 0),             # глаза-блюдца
    }

    # ---------- логика ----------
    def tick(self):
        now = time.time()
        if now - self.__dict__.get("_style_at", 0.0) > 2.0:      # стиль сейчас (ночная Лагуна) — раз в 2 с хватает
            self._style_at, self._style_now = now, self.eff_style()

        # микрофон: рот + голос тоже считается активностью
        lvl = self.mic.level
        target = max(0.0, min(1.0, (lvl - self.sens) / (self.sens * 3)))
        if target > 0.15:
            self._activity()
        if (self.chat_mode == "talk" and now < self.chat_until) or now < self.speak_until:
            # «говорит» ответ: рот живо открывается-закрывается, как будто произносит слоги
            t = now - self.t0
            target = max(target, 0.18 + 0.42 * abs(math.sin(t * 11.0)) * (0.6 + 0.4 * math.sin(t * 2.3)))
        self.mouth += (target - self.mouth) * (0.5 if target > self.mouth else 0.2)

        if now >= self.next_slow:    # раз в секунду: напоминалки, «не мешать», новая песня
            self.next_slow = now + 1.0
            self._check_reminders(now)
            self._check_dnd()
            self._check_music(now)
            self._xmas_sync()                     # 2.28: снег прячется в трее и в играх на весь экран
            self._xmas_midnight(now)
            self._maslenitsa_greet(now)

        # смех: проверяем ритм «ха-ха-ха» ~16 раз в секунду
        if self.isHidden():          # в трее не тратим силы на анимацию
            return
        if self.laugh_on and self.mic.ok and int(now * 16) != int((now - 0.017) * 16):
            if self.mic.laugh(self.sens) >= LAUGH_SCORE:
                self.laugh_streak += 1
            else:
                self.laugh_streak = 0
            if self.laugh_streak >= 6:
                self.laugh_until = now + LAUGH_TIME
                self._activity()

        cur = QCursor.pos()
        moved = cur != self.last_cursor
        if moved:
            self._pet(cur, now)
            self.last_cursor = cur
            self._activity()
        self.pet *= 0.965
        if self.pet > PET_ENERGY and len(self.pet_turns) >= 2:
            self.happy_until = now + HAPPY_TIME
        g = QGuiApplication.primaryScreen().virtualGeometry()
        nx = (cur.x() - g.left()) / max(1, g.width())
        ny = (cur.y() - g.top()) / max(1, g.height())
        self.pad += (QPointF(nx, ny) - self.pad) * 0.35

        c = self.mapToGlobal(QPoint(int(W * self.k / 2), int(H * self.k / 2)))
        dx, dy = cur.x() - c.x(), cur.y() - c.y()
        d = math.hypot(dx, dy) or 1.0
        m = min(1.0, d / 400)
        tgt = QPointF(0.0, 0.25) if self.__dict__.get("about_mode") else QPointF(dx / d * m, dy / d * m)
        self.look += (tgt - self.look) * 0.15

        if now > self.next_blink:
            self.blink_t = now
            self.next_blink = now + random.uniform(2.0, 6.0)
            if random.random() < 0.2:
                self.next_blink = now + 0.35

        if self.held:
            stale = [n for n, (_, t) in list(self.held.items()) if now - t > 1.6]
            for n in stale:
                self.held.pop(n, None)

        mood = self.mood(now)
        self._antics(now, mood)
        _, _, _, _, _, _, tdy, ttilt = self.MOODS[mood]
        an = self._antic_phase(now)
        if an and an[0] == "fly":
            fp, _ = self._fly_pos(now)
            self.fly_look = QPointF(max(-1.0, min(1.0, (fp.x() - 220) / 110)),
                                    max(-1.0, min(1.0, (fp.y() - 175) / 90)))
        if an:
            kind, u = an
            if kind == "wash":
                ttilt += 7
            elif kind == "scratch":
                ttilt += 13
            elif kind == "yawn":
                ttilt -= 3
                tdy -= 5 * math.sin(min(1.0, u / 0.6) * math.pi)
            elif kind == "fly" and self.fly_look is not None:
                ttilt += max(-6, min(6, self.fly_look.x() * 6))
        self._style_tick(now)
        nod = now - self.head_nod
        if nod < 0.9:                                   # кивает: «открываю!»
            self.head_dy = 7 * abs(math.sin(nod / 0.9 * 2 * math.pi))
        else:
            self.head_dy += (tdy - self.head_dy) * 0.06
        self.head_tilt += (ttilt - self.head_tilt) * (0.12 if an else 0.05)

        # сердечки — из-под руки, которая гладит
        if mood == "happy" and now > self.next_heart:
            self.next_heart = now + 0.11
            px, py = self.pet_point.x(), self.pet_point.y()
            self.hearts.append([px + random.uniform(-30, 30), py + random.uniform(-20, 10),
                                random.uniform(-25, 25), now, random.uniform(7, 13)])
        self.hearts = [h for h in self.hearts if now - h[3] < 1.7]

        self._hover_open(now, cur)
        # 2.24.1: процессор. Каждый кадр — это ~10 слоёв 880×880, уменьшенных до размера окна, плюс
        # перерисовка всего прозрачного окна в Windows. Когда Тимоша просто спокойно дышит (курсор далеко
        # или стоит, без шалостей, музыки, моргания и т. п.), рисуем 30 кадров в секунду вместо 60 —
        # медленное дыхание выглядит так же. Любое движение рядом — сразу снова 60.
        if moved and d < 520:
            self._near_move = now
        if self._calm(now, mood, an):
            self._skip = not self.__dict__.get("_skip", False)
            if self._skip:
                return
        else:
            self._skip = False
        self.update()

    def _calm(self, now, mood, an):
        if mood not in ("base", "sad", "very_sad", "sleep") or an is not None:
            return False
        if now - self.__dict__.get("_near_move", 0.0) < 1.5 or now - self.blink_t < 0.25:
            return False
        if self.held or self.hearts or self.drag_from is not None or self.mouth > 0.02:
            return False
        if now < self.wave_until or now - self.key_t < 0.5 or now - self.click_t < 0.5 or now - self.head_nod < 1.0:
            return False
        if abs(self.head_dy - self.MOODS[mood][6]) > 0.3 or abs(self.head_tilt - self.MOODS[mood][7]) > 0.3:
            return False                                       # голова ещё плавно встаёт на место
        y = self.y2k
        if y.playing or y.swap is not None or y.robot > 0.01 or y.style == "aqua" or "deck" in y.props:
            return False                                       # пузыри, робот, крутящаяся пластинка — всегда 60
        for k in ("glasses", "hp", "neck", "buds"):            # очки/наушники ещё надеваются или снимаются
            v = getattr(y, k, 0.0)
            if 0.005 < v < 0.995:
                return False
        return True

    def _hover_open(self, now, cur):
        """Опция «окошки при наведении»: задержал курсор на Тимоше — само открывается меню или плеер."""
        if not self.hover_open or self.drag_from is not None or self.isHidden() or self.__dict__.get("about_mode"):
            self._hover_t = None
            self._hover_win = None
            return
        k = self.k
        body = QRect(self.mapToGlobal(QPoint(int(70 * k), int(120 * k))), QSize(int(300 * k), int(300 * k)))
        win = getattr(self, "_hover_win", None)
        if win is not None:                      # открыли наведением — уводишь курсор, и окошко уходит
            if not win.isVisible() or getattr(win, "pinned", False):
                self._hover_win = None
            elif body.contains(cur) or win.geometry().adjusted(-28, -28, 28, 28).contains(cur):
                self._hover_away = None
            elif win is self.music and (win.pill.isVisible() or
                                        (getattr(win, "full", None) is not None and win.full.isVisible())):
                self._hover_away = None
            elif getattr(self, "_hover_away", None) is None:
                self._hover_away = now
            elif now - self._hover_away > 0.7:
                self._hover_win = None
                win.float_out()
        if not body.contains(cur):
            self._hover_t = None
            self._hover_done = False
            return
        if getattr(self, "_hover_done", False):
            return
        if getattr(self, "_hover_t", None) is None:
            self._hover_t = now
            return
        if now - self._hover_t < 0.40 or any(w.isVisible() for w in self.popups) or self._just_closed():
            return
        self._hover_done = True                  # до следующего захода курсора
        if self.click_swap:
            self._open_clouds()
            self._hover_win = self.clouds
        else:
            self.open_main()
            self._hover_win = self.music
        self._hover_away = None

    # ---------- шалости от скуки ----------
    def _antics(self, now, mood):
        if self.antic is not None:
            if now - self.antic["t0"] >= self.antic["dur"]:
                self.antic = None
                self.fly_look = None
                self.next_antic = now + random.uniform(18, 45)
            return
        if not self.antics or mood not in ("base", "sad") or now < self.next_antic:
            return
        if now - self.last_activity < 12 or self.held or now < self.wave_until or self.alert.isVisible():
            return
        kind = random.choice(list(ANTICS))
        self.antic = {"kind": kind, "t0": now, "dur": ANTICS[kind], "seed": random.random() * 6}

    def _antic_phase(self, now):
        """(вид шалости, доля 0..1) или None."""
        a = self.antic
        if a is None:
            return None
        return a["kind"], max(0.0, min(1.0, (now - a["t0"]) / a["dur"]))

    def _fly_pos(self, now):
        """Где сейчас муха (в координатах холста) и видна ли она."""
        a = self.antic
        t = now - a["t0"]
        u = t / a["dur"]
        sd = a["seed"]
        x = 220 + 150 * math.sin(t * 1.35 + sd) + 6 * math.sin(t * 23)
        y = 105 + 45 * math.sin(t * 2.2 + sd * 0.7) + 5 * math.cos(t * 19)
        if u > 0.84:                                  # шлёп! — муха улетает
            k = (u - 0.84) / 0.16
            x, y = x + 260 * k * k, y - 220 * k * k
        return QPointF(x, y), u < 0.98

    def _pet(self, cur, now):
        """Курсор водят по голове или спинке без нажатых кнопок — это поглаживание."""
        if self.drag_from is not None or QGuiApplication.mouseButtons() != Qt.NoButton:
            return
        a = self.mapFromGlobal(self.last_cursor)
        b = self.mapFromGlobal(cur)
        ax, ay, bx, by = a.x() / self.k, a.y() / self.k, b.x() / self.k, b.y() / self.k
        in_head = ((bx - 220) / 130) ** 2 + ((by - 190 - self.head_dy) / 112) ** 2 <= 1
        in_back = ((bx - 220) / 150) ** 2 + ((by - 320) / 50) ** 2 <= 1
        if not (in_head or in_back):
            return
        dx, dy = bx - ax, by - ay
        d = math.hypot(dx, dy)
        if d < 0.5 or d > 120:
            return
        self.pet += d
        self.pet_point = QPointF(bx, by)
        # считаем развороты руки: гладят туда-сюда
        sx = (dx > 2) - (dx < -2)
        sy = (dy > 2) - (dy < -2)
        px_, py_ = self.pet_dir
        if (sx and px_ and sx != px_) or (sy and py_ and sy != py_):
            self.pet_turns.append(now)
        self.pet_dir = (sx or px_, sy or py_)
        self.pet_turns = [t for t in self.pet_turns if now - t < 1.5]

    # ---------- рисование ----------
    def paintEvent(self, _):
        """Рисование защищено: если что-то пойдёт не так, ошибка уйдёт в журнал, а рисовальщик закроется —
        без этого Qt аварийно закрывал всего Тимошу."""
        p = QPainter(self)
        try:
            self._paint(p)
        except Exception as e:
            now = time.time()
            if now - getattr(self, "_paint_err_t", 0) > 30:
                self._paint_err_t = now
                import traceback
                log("ошибка рисования:", e, traceback.format_exc(limit=4))
        finally:
            p.end()

    def _paint(self, p):
        now = time.time()
        t = now - self.t0
        mood = self.mood(now)
        # прозрачное окно: сначала полностью стираем прошлый кадр, иначе в Windows остаются «следы»
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.scale(self.k, self.k)
        p.translate(0, PAD_T)                    # холст 440×440 ниже запаса для сердечек

        asleep = mood == "sleep"
        breath = math.sin(t * (1.3 if asleep else 2.4)) * (3.0 if asleep else 1.6)
        typing = (bool(self.held) or now - self.key_t < 0.15) and not asleep
        clicking = now - self.click_t < 0.12

        if asleep:
            wag = math.sin(t * 0.6) * 2
        elif mood in ("sad", "very_sad"):
            wag = math.sin(t * 0.9) * 3
        elif mood in ("happy", "laugh"):
            wag = math.sin(t * 9) * 12
        else:
            wag = math.sin(t * 1.7) * 5 + math.sin(t * 7) * 6 * self.mouth
        y = self.y2k
        y.draw_back(p, now)
        self._layer(p, "tail", rot=wag, pivot=self.meta["tail_pivot"])
        shake = math.sin(t * 22) * 2.2 if mood == "laugh" else 0.0      # трясётся от смеха
        self._layer(p, "body", dy=breath * 0.4 + abs(shake) * 0.6)
        y.draw_maslenitsa_outfit(p, breath * 0.4 + abs(shake) * 0.6)
        y.draw_neck_back(p)
        an = self._antic_phase(now)
        self._head(p, now, t, mood, breath, an)
        y.draw_front(p)
        if y.handles_desk():
            y.draw_desk(p, now, typing, clicking, an, lambda pp: self._right_arm(pp, now, typing, an))
        else:
            self._desk(p, typing)
            self._left_arm(p, clicking)
            self._right_arm(p, now, typing, an)
        y.draw_robot(p, now)                     # T-Memory: робот парит рядом под музыку
        if asleep:
            self._zzz(p, t)
        if an and an[0] == "fly":
            self._fly(p, now)
        self._hearts(p, now)
        p.end()

    def _layer(self, p, name, rot=0.0, pivot=(0, 0), dx=0.0, dy=0.0):
        p.save()
        p.translate(pivot[0] + dx, pivot[1] + dy)
        p.rotate(rot)
        p.translate(-pivot[0], -pivot[1])
        px = self._scaled(name) if name == "body" and self.k >= BASE_K * 1.6 else self.px[name]
        p.drawPixmap(FULL, px, QRectF(px.rect()))
        p.restore()

    def _draw(self, p, name):
        """Усы уменьшаем заранее для чёткости, голову и уши при большом размере — для экономии CPU."""
        cache_layer = name.startswith("whisk") or (
            self.k >= BASE_K * 1.6 and (name == "head" or name.startswith("ears"))
        )
        px = self._scaled(name) if cache_layer else self.px[name]
        p.drawPixmap(FULL, px, QRectF(px.rect()))

    def _scaled(self, name):
        try:
            dpr = self.devicePixelRatioF()
        except Exception:
            dpr = 1.0
        key = (round(self.k, 4), round(dpr, 2))
        cache = self.__dict__.get("_px_cache")
        if cache is None or cache[0] != key:
            cache = self._px_cache = (key, {})
        px = cache[1].get(name)
        if px is None:
            src = self.px[name]
            sz = QSize(max(1, round(W * self.k * dpr)), max(1, round(H * self.k * dpr)))
            px = src.scaled(sz, Qt.IgnoreAspectRatio, Qt.SmoothTransformation) if src.width() > sz.width() else src
            cache[1][name] = px
        return px

    @staticmethod
    def _yawn_k(u):
        """Насколько открыт рот при зевке (0..1.15)."""
        if u < 0.35:
            return 1.15 * math.sin(u / 0.35 * math.pi / 2)
        if u < 0.62:
            return 1.15 + 0.05 * math.sin((u - 0.35) * 40)
        if u < 0.85:
            return 1.15 * math.cos((u - 0.62) / 0.23 * math.pi / 2)
        return 0.0

    def _head(self, p, now, t, mood, breath, an=None):
        ears, whisk, brow, lid, pupil, mouth_kind, _, _ = self.MOODS[mood]
        akind, au = an if an else (None, 0.0)
        if akind == "scratch":
            ears = "ears_half"                       # от удовольствия ушки в стороны
        if lid == "base":
            kind = self.eyes_mode == "kind"
            if kind:                                   # «Добрые» — полуприкрытые глаза и улыбка (2.26.3: во всех стилях)
                lid, pupil = "lid_sad", (12, 18)
                if mood == "base":
                    mouth_kind = "smile"
            else:
                lid, pupil = ("lid_sleepy", (9, 15)) if self.eyes_mode == "sleepy" else ("lid_sad", (12, 19))
            if mood in ("chat_talk", "smile", "think"):      # в разговоре глаза чуть живее
                lid, pupil = "lid_sad", (12, 18)
        talking = self.mouth > 0.04 and mood != "sleep"
        laughing = mood == "laugh"
        bob = abs(math.sin(t * 11)) * 5 if laughing else 0.0

        nx, ny = self.meta["neck"]
        sdy, stilt = self.y2k.head_motion(now)
        p.save()
        p.translate(nx, ny + 4 + self.head_dy + sdy + breath * 0.5 - (self.mouth * 2 if talking else 0) - bob)
        p.rotate(self.head_tilt + stilt + (math.sin(t * 0.9) * 1.5 if mood != "sleep" else 0))
        p.translate(-nx, -ny)

        self._draw(p, ears)
        self._draw(p, "head")
        self._draw(p, whisk)
        if brow:
            self._draw(p, brow)

        blinking = now - self.blink_t < 0.14 and mood in ("base", "sad", "very_sad", "back", "think",
                                                          "chat_talk", "smile", "wary")
        if akind in ("wash", "scratch") or (akind == "yawn" and 0.12 < au < 0.82):
            blinking = True                          # жмурится, пока умывается / чешется / зевает
        vibe = self.y2k.vibe_eyes() if mood in ("base", "smile", "back") and not akind else None
        if vibe == "happy":
            lid = "happy"
        if lid == "closed" or blinking or vibe == "closed":
            self._draw(p, "eyes_closed")
            if vibe == "closed":                     # 2.24: под музыку щёчки не пропадают, когда он жмурится
                self._draw(p, "blush")
        elif lid == "happy":
            self._draw(p, "eyes_happy")
            self._draw(p, "blush")
        else:
            self._eyes(p, mood, pupil)
            if lid:
                self._draw(p, lid)
        if mood == "very_sad":
            self._draw(p, "tears")
        if now < self.greet_until and mood in ("smile", "chat_talk"):
            self._draw(p, "blush")

        yk = self._yawn_k(au) if akind == "yawn" else 0.0
        if laughing:      # смеётся: рот прыгает в ритме «ха-ха»
            self._mouth_open(p, max(self.mouth, 0.45 + 0.4 * abs(math.sin(t * 11))))
        elif talking or yk > 0.04:
            self._mouth_open(p, max(self.mouth if talking else 0.0, yk))
        else:
            self._mouth_closed(p, "flat" if akind else mouth_kind, t)
            if akind == "wash" and self._wash_lick(au):
                p.setPen(Qt.NoPen)                   # кончик язычка — облизывает лапку
                p.setBrush(self.C_TONGUE)
                p.drawEllipse(QPointF(225, 236), 5.5, 4.5)
        self.y2k.draw_head(p, now)              # очки, наушники, капельки — двигаются вместе с головой
        p.restore()

    def _eyes(self, p, mood, pupil):
        self._draw(p, "iris")
        erx, ery = self.meta["iris"]
        pw, ph = pupil
        if self.fly_look is not None:           # следит за мухой
            lx, ly = self.fly_look.x() * 7, self.fly_look.y() * 6
        elif mood == "think":                   # задумался: смотрит вверх и в сторону
            lx, ly = 7, -8
        elif mood in ("base", "back", "chat_talk", "smile", "wary", "shock"):
            lx, ly = self.look.x() * 6, self.look.y() * 4 + 3
        else:                                   # грустный взгляд немного вверх
            lx, ly = self.look.x() * 2, -2
        for ex, ey, rot in self.meta["eyes"]:
            clip = QPainterPath()
            clip.addEllipse(QPointF(0, 0), erx, ery)
            clip = QTransform().translate(ex, ey).rotate(rot).map(clip)
            px_, py_ = ex + lx, ey + ly
            p.save()
            p.setClipPath(clip)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(18, 16, 20))
            p.drawEllipse(QPointF(px_, py_), pw, ph)
            p.setBrush(QColor(255, 255, 255))
            p.drawEllipse(QPointF(px_ - pw * 0.45, py_ - 1), 4 + pw * 0.12, 4 + pw * 0.12)
            p.drawEllipse(QPointF(px_ + pw * 0.5, py_ + 9), 2.4, 2.4)
            p.restore()
        self._draw(p, "liner")

    def _mouth_open(self, p, k):
        cx = 220
        w = 14 + 7 * k
        cy = 232 + 1.5 * k
        bot = 236 + 26 * k
        m = path_of([('M', cx, 227), ('Q', cx - 6, cy + 3, cx - w, cy), ('Q', cx - w + 2, bot, cx, bot),
                     ('Q', cx + w - 2, bot, cx + w, cy), ('Q', cx + 6, cy + 3, cx, 227)])
        m.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(self.C_CREAM)
        p.drawEllipse(QPointF(220, bot + 2), w + 4, 5 + 3 * k)
        p.setBrush(self.C_MOUTH)
        p.drawPath(m)
        p.save()
        p.setClipPath(m)
        p.setBrush(self.C_TONGUE)
        p.drawEllipse(QPointF(220, bot - 1), w * 0.72, 4 + 9 * k)
        p.setPen(rpen("#c9566c", 1.4))
        p.drawLine(QPointF(220, bot - 6 - 6 * k), QPointF(220, bot))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255))
        f = 4 + 4 * k
        p.drawPath(path_of([('M', cx - w + 2, cy - 1), ('L', cx - w + 5, cy - 1 + f), ('L', cx - w + 8, cy - 1)]))
        p.drawPath(path_of([('M', cx + w - 2, cy - 1), ('L', cx + w - 5, cy - 1 + f), ('L', cx + w - 8, cy - 1)]))
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(rpen(self.C_LINE, 2.4))
        p.drawPath(m)

    def _mouth_closed(self, p, kind, t):
        p.setBrush(Qt.NoBrush)
        p.setPen(rpen(self.C_LINE, 2.6))
        if kind == "flat":
            p.drawPath(both([('M', 220, 226), ('Q', 214, 232, 206, 232)]))
        elif kind == "frown":
            p.drawPath(both([('M', 220, 226), ('Q', 213, 231, 206, 237)]))
        elif kind == "sleep":
            p.setPen(rpen(self.C_LINE, 2.4))
            p.drawPath(both([('M', 220, 226), ('Q', 215, 231, 209, 231)]))
        elif kind == "smile":
            p.drawPath(both([('M', 220, 226), ('Q', 212, 236, 202, 233), ('Q', 195, 231, 192, 224)]))
        elif kind == "wobble":
            j = math.sin(t * 14) * 1.2              # губка дрожит
            p.drawPath(path_of([('M', 204, 238), ('Q', 208, 232 + j, 212, 236), ('Q', 216, 240 - j, 220, 232),
                                ('Q', 224, 240 - j, 228, 236), ('Q', 232, 232 + j, 236, 238)]))
            p.setPen(rpen(self.C_LINE, 2.4))
            p.drawLine(QPointF(220, 226), QPointF(220, 232))
        elif kind == "o":
            p.setPen(rpen(self.C_LINE, 2.4))
            p.drawLine(QPointF(220, 226), QPointF(220, 229))
            p.setPen(QPen(self.C_LINE, 2.2))
            p.setBrush(self.C_MOUTH)
            p.drawEllipse(QPointF(220, 238), 8, 9)
            p.setPen(Qt.NoPen)
            p.setBrush(self.C_TONGUE)
            p.drawEllipse(QPointF(220, 243), 5, 3.5)

    def _zzz(self, p, t):
        p.setPen(QColor(91, 107, 140))
        for i, (x, y, s) in enumerate(((318, 130, 22), (338, 100, 30), (362, 64, 40))):
            ph = (t * 0.5 + i * 0.33) % 1.0
            f = QFont("Arial")
            f.setBold(True)
            f.setPixelSize(int(s * (0.8 + 0.3 * ph)))
            p.setFont(f)
            col = QColor(91, 107, 140, int(255 * math.sin(ph * math.pi)))
            p.setPen(col)
            p.drawText(QPointF(x + ph * 10, y - ph * 18), "z" if i < 2 else "Z")

    def _hearts(self, p, now):
        for x, y, drift, born, size in self.hearts:
            a = (now - born) / 1.7
            if not 0.0 <= a < 1.0:            # отжившее сердечко (или часы сдвинулись) — не рисуем
                continue
            hx = x + drift * a + math.sin(a * 6 + x) * 6
            hy = y - 130 * a
            alpha = int(255 * (1 - a) ** 0.7)
            s = size * (0.6 + 0.6 * min(1, a * 3))
            path = heart_path(hx, hy, s)
            p.setPen(QPen(QColor(255, 255, 255, alpha), 2))
            p.setBrush(QColor(255, 92, 128, alpha))
            p.drawPath(path)

    # 2.25: коврик и клавиатура не меняются от кадра к кадру — рисуем их один раз в картинку
    # (под текущий размер и экран), а каждый кадр докрашиваем только нажатые клавиши. На вид — то же самое.
    DESK_R = QRectF(0, 362, 440, 78)

    def desk_base(self):
        try:
            dpr = self.devicePixelRatioF()
        except Exception:
            dpr = 1.0
        key = (round(self.k, 4), round(dpr, 2))
        c = self.__dict__.get("_desk_px")
        if c is not None and c[0] == key:
            return c[1]
        r = self.DESK_R
        px = QPixmap(max(1, round(r.width() * self.k * dpr)), max(1, round(r.height() * self.k * dpr)))
        px.fill(Qt.transparent)
        q = QPainter(px)
        q.setRenderHint(QPainter.Antialiasing)
        q.scale(px.width() / r.width(), px.height() / r.height())
        q.translate(-r.x(), -r.y())
        q.setPen(QPen(QColor(15, 15, 20), 2)); q.setBrush(QColor(30, 30, 38))
        q.drawRoundedRect(QRectF(8, 370, 152, 64), 10, 10)
        q.setBrush(QColor(38, 38, 46))
        q.drawRoundedRect(QRectF(172, 372, 262, 62), 10, 10)
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(62, 62, 74))
        for row in range(4):
            for col in range(10):
                q.drawRoundedRect(QRectF(182 + col * 24.5 + row * 3, 379 + row * 13.5, 20, 10.5), 2.5, 2.5)
        q.end()
        self._desk_px = (key, px)
        return px

    def _desk(self, p, typing):
        px = self.desk_base()
        p.drawPixmap(self.DESK_R, px, QRectF(px.rect()))
        lit_keys = {v[0] for v in list(self.held.values())}
        if typing:
            lit_keys.add(self.key_idx)
        if not lit_keys:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(140, 220, 255))
        for idx in lit_keys:
            if 0 <= idx < 40:
                row, col = divmod(idx, 10)
                p.drawRoundedRect(QRectF(182 + col * 24.5 + row * 3, 379 + row * 13.5, 20, 10.5), 2.5, 2.5)

    def _arm(self, p, a, b, width):
        y = getattr(self, "y2k", None)
        if y is not None and y.sleeves() and y.shirt >= 1:               # 3.1 Масленица: рукав косоворотки
            y.draw_sleeve(p, a, b, width)
            return
        path = QPainterPath(a)
        path.lineTo(b)
        p.setBrush(Qt.NoBrush)
        p.setPen(rpen(self.C_LINE, width + 6))
        p.drawPath(path)
        p.setPen(rpen(self.C_FUR, width))
        p.drawPath(path)

        if y is not None and y.sleeves():
            p.save()
            p.setOpacity(p.opacity() * (y.shirt * y.shirt * (3 - 2 * y.shirt)))
            y.draw_sleeve(p, a, b, width)
            p.restore()

    def _paw(self, p, c):
        """Белая лапка, вид сверху (центр c)."""
        x, y = c.x(), c.y()
        path = QPainterPath()
        path.moveTo(x - 24, y - 8)
        path.cubicTo(x - 26, y - 26, x + 26, y - 26, x + 24, y - 8)
        path.lineTo(x + 24, y + 6)
        path.quadTo(x + 22, y + 22, x + 12, y + 20)
        path.quadTo(x + 6, y + 26, x, y + 22)
        path.quadTo(x - 6, y + 26, x - 12, y + 20)
        path.quadTo(x - 22, y + 22, x - 24, y + 6)
        path.closeSubpath()
        p.setPen(QPen(QColor("#b5aea9"), 2.5))
        p.setBrush(QColor("#faf8f5"))
        p.drawPath(path)
        p.setPen(rpen("#b5aea9", 2))
        for dx, top in ((-12, 11), (0, 12), (12, 11)):
            p.drawLine(QPointF(x + dx, y + 20), QPointF(x + dx * 0.9, y + top))

    def _mouse_pos(self):
        return QPointF(38 + self.pad.x() * 92, 388 + self.pad.y() * 30)

    def _left_arm(self, p, clicking):
        m = self._mouse_pos()
        press = 2.5 if clicking else 0
        mr = QRectF(m.x() - 18, m.y() - 23 + press, 36, 46)
        mg = QLinearGradient(mr.topLeft(), mr.bottomRight())
        mg.setColorAt(0, QColor(72, 72, 84)); mg.setColorAt(1, QColor(28, 28, 34))
        p.setPen(QPen(QColor(12, 12, 16), 1.5)); p.setBrush(mg)
        p.drawRoundedRect(mr, 17, 20)
        paw = QPointF(m.x() + 2, m.y() - 12 + press)
        self._arm(p, SHOULDER_L, paw - QPointF(0, 6), 40)
        self._paw(p, paw)

    def _wave_paw(self, p, c, tilt):
        """Поднятая лапка подушечками к зрителю."""
        p.save()
        p.translate(c)
        p.rotate(tilt)
        p.setPen(QPen(QColor("#b5aea9"), 2.5))
        p.setBrush(QColor("#faf8f5"))
        p.drawEllipse(QRectF(-27, -30, 54, 58))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#e7a1a5"))
        p.drawEllipse(QRectF(-12, 0, 24, 18))
        for bx, by in ((-17, -11), (-6, -19), (6, -19), (17, -11)):
            p.drawEllipse(QPointF(bx, by), 5.2, 6.2)
        p.restore()

    @staticmethod
    def _wash_lick(u):
        """Умывание: лапка у рта (облизывает) или на щеке."""
        return 0.1 < u < 0.9 and math.sin((u - 0.1) / 0.8 * math.pi * 3) > 0.3

    def _antic_paw(self, now, kind, u):
        """Где правая лапка во время шалости (None — лежит как обычно)."""
        rest = QPointF(316, 382)
        lift = min(1.0, u / 0.12, (1 - u) / 0.12)
        if kind == "wash":
            s = math.sin((u - 0.1) / 0.8 * math.pi * 3)        # лизнуть — провести по щеке, 3 раза
            target = QPointF(246 + 34 * (1 - s) / 2, 236 - 62 * (1 - s) / 2)
            return rest + (target - rest) * max(0.0, lift), -25 - 15 * (1 - s) / 2
        if kind == "scratch":
            j = now * 26
            target = QPointF(330 + 5 * math.cos(j), 126 + 6 * math.sin(j))
            return rest + (target - rest) * max(0.0, lift), -35
        if kind == "fly" and u > 0.72:                         # шлёп по мухе
            fp, _ = self._fly_pos(now)
            k = min(1.0, (u - 0.72) / 0.12) if u < 0.9 else max(0.0, (1 - u) / 0.1)
            target = QPointF(max(250, min(380, fp.x())), max(60, fp.y() + 30))
            return rest + (target - rest) * k, 10
        return None

    def _fly(self, p, now):
        pos, visible = self._fly_pos(now)
        if not visible:
            return
        x, y = pos.x(), pos.y()
        flap = math.sin(now * 90) * 0.5 + 0.5
        p.setPen(QPen(QColor(120, 130, 150, 160), 1))
        p.setBrush(QColor(220, 232, 245, 170))
        for sx in (-1, 1):                                     # крылышки
            p.save()
            p.translate(x + sx * 3, y - 4)
            p.rotate(sx * (30 + 25 * flap))
            p.drawEllipse(QRectF(-3.5, -9, 7, 10))
            p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(40, 40, 48))
        p.drawEllipse(QPointF(x, y), 5.5, 4.5)
        p.drawEllipse(QPointF(x + 5, y - 1), 3, 3)

    def _right_arm(self, p, now, typing, an=None):
        if an and now >= self.wave_until:
            got = self._antic_paw(now, *an)
            if got is not None:
                hand, tilt = got
                self._arm(p, SHOULDER_R, hand, 38)
                self._wave_paw(p, hand + QPointF(0, -6), tilt)
                return
        if now < self.wave_until:
            # машем: рука поднята у плеча и качается туда-сюда
            t = now - self.wave_t0
            up = min(1.0, t / 0.25, (self.wave_until - now) / 0.25)        # плавно поднять и опустить
            ang = math.radians(28 + 16 * math.sin(t * 10.5))
            raised = SHOULDER_R + QPointF(100 * math.sin(ang), -100 * math.cos(ang))
            rest = QPointF(316, 382)
            hand = rest + (raised - rest) * up
            self._arm(p, SHOULDER_R, hand, 38)
            self._wave_paw(p, hand + QPointF(0, -8), math.degrees(ang) * 0.6)
            return
        if typing:
            # лапка ложится ровно на ту клавишу, которую нажали, и лежит, пока она зажата
            kc = key_center(self.key_idx)
            press = 2.0 if now - self.key_t < 0.09 else 0.0
            paw = QPointF(kc.x(), kc.y() - 6 + press)
        else:
            paw = QPointF(316, 382)
        self._arm(p, SHOULDER_R, paw - QPointF(0, 6), 38)
        self._paw(p, paw)


def main(chat=True):
    global APP
    if not chat:
        APP = "TimoshaDesktop-Lite"
    if sys.platform == "win32":
        try:      # своя иконка на панели задач, а не иконка Python
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP)
        except Exception:
            pass
    applog.setup(APP, VERSION)
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    # один Тимоша на компьютер: второй запуск просто зовёт уже работающего и выходит
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    restarting = any(a.startswith("--after=") for a in sys.argv[1:])
    deadline = time.time() + (6.0 if restarting else 0.0)
    while True:
        sock = QLocalSocket()
        sock.connectToServer(APP)
        if not sock.waitForConnected(300):
            break                                   # никого нет — мы первые
        if not restarting or time.time() > deadline:
            sock.write(b"show")
            sock.flush()
            sock.waitForBytesWritten(500)
            sock.disconnectFromServer()
            log("Тимоша уже запущен — позвали его и выходим")
            applog.clean_exit()
            return
        sock.disconnectFromServer()
        time.sleep(0.25)                            # перезапуск: ждём, пока старый Тимоша закроется
    QLocalServer.removeServer(APP)
    server = QLocalServer()
    server.listen(APP)
    app.setWindowIcon(QIcon(asset("icon.ico")))
    app.setQuitOnLastWindowClosed(False)
    cat = Timosha(chat_enabled=chat)
    cat.make_tray()
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        # Only the installed path targeted by Setup receives WM_CLOSE.
        class SetupWindow(QWidget):
            def closeEvent(self, event):
                event.ignore()
                cat.quit_app()

        setup_window = SetupWindow()
        setup_window.setWindowTitle("Timosha.Setup." + os.path.abspath(sys.executable))
        setup_window.winId()

    def on_knock():
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.waitForReadyRead(300)
        conn.readAll()
        conn.disconnectFromServer()
        if cat.isHidden():
            cat.show_from_tray()
        else:
            cat.raise_()
            cat.say(_tr("Я тут! 🐾"), speak=1.0, bubble_ms=1800)
    server.newConnection.connect(on_knock)
    after = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--after=")), "")
    if after:
        # старый Тимоша мог ещё не отпустить горячие клавиши — пробуем снова
        QTimer.singleShot(1500, lambda: cat.hotkeys.failed and cat.hotkeys.restart())
        cat.hello({"reset": _tr("Всё как в первый день! А тебя я помню 🐾"),
                   "import": _tr("Я на месте! Всё перенёс 🐾"),
                   "lang": _tr("Привет! Теперь говорю по-русски 🐾")}.get(after, HELLO))
    elif cat.start_tray:
        cat.start_in_tray()
    else:
        cat.hello()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
