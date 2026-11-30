# -*- coding: utf-8 -*-
"""
Собственный проигрыватель Тимоши: играет музыку из выбранной папки
(по умолчанию — «Загрузки»), с плейлистом, перемоткой и обложками.
"""
import os, random, re
from i18n import _tr

from PySide6.QtCore import QObject, QUrl
from PySide6.QtGui import QImage

try:
    from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QMediaMetaData
    HAVE_MM = True
except Exception as _e:          # нет модуля мультимедиа — проигрыватель просто выключен
    HAVE_MM = False
    MM_ERROR = str(_e)

AUDIO_EXT = {".mp3", ".m4a", ".aac", ".flac", ".wav", ".ogg", ".oga", ".opus", ".wma", ".alac", ".aiff", ".aif"}
COVER_NAMES = ("cover", "folder", "front", "album", "albumart", "albumartsmall")
MAX_FILES = 1500


def default_folder():
    home = os.path.expanduser("~")
    for name in ("Downloads", "Загрузки", "Music", "Музыка"):
        p = os.path.join(home, name)
        if os.path.isdir(p):
            return p
    return home


def nice_name(path):
    """«Исполнитель - Название.mp3» → ("Название", "Исполнитель")."""
    base = os.path.splitext(os.path.basename(path))[0]
    base = re.sub(r"^\d{1,3}[\s._-]+", "", base).replace("_", " ").strip()
    m = re.match(r"^(.+?)\s+[-–—]\s+(.+)$", base)
    if m:
        return m.group(2).strip(), m.group(1).strip()
    return base, ""


def scan(folder, depth=2):
    out = []
    folder = os.path.abspath(folder)
    base_depth = folder.rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(folder):
        if root.count(os.sep) - base_depth >= depth:
            dirs[:] = []
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if os.path.splitext(f)[1].lower() in AUDIO_EXT:
                out.append(os.path.join(root, f))
                if len(out) >= MAX_FILES:
                    break
        if len(out) >= MAX_FILES:
            break
    out.sort(key=lambda p: os.path.basename(p).lower())
    return out


class LocalPlayer(QObject):
    def __init__(self, folder=None):
        super().__init__()
        self.ok = HAVE_MM
        self.error = "" if HAVE_MM else "нет модуля мультимедиа: " + MM_ERROR
        self.folder = folder if folder and os.path.isdir(folder) else default_folder()
        self.tracks = []
        self.index = -1
        self.meta = {"title": "", "artist": "", "cover": None}
        self._dir_cover = {}
        self.shuffle = False
        self.repeat = "all"              # off — до конца папки, all — по кругу, one — один трек
        self.volume = 0.8
        self._back = []                  # история для «назад» при перемешивании
        if self.ok:
            self.out = QAudioOutput()
            self.out.setVolume(self.volume)
            self.mp = QMediaPlayer()
            self.mp.setAudioOutput(self.out)
            self.mp.mediaStatusChanged.connect(self._status)
            self.mp.metaDataChanged.connect(self._metadata)
            self.mp.errorOccurred.connect(self._error)
        self.rescan()

    # ---- плейлист ----
    def rescan(self):
        try:
            self.tracks = scan(self.folder)
        except OSError as e:
            self.tracks = []
            self.error = str(e)
        if self.index >= len(self.tracks):
            self.index = -1
        self._apply_hook()

    order_hook = None                    # desk_cat: папка → сохранённый порядок (имена файлов)

    def _apply_hook(self):
        if self.order_hook is not None:
            try:
                self.apply_order(self.order_hook(self.folder))
            except Exception:
                pass

    def apply_order(self, names):
        """Свой порядок (перетаскивали в плейлисте): известные файлы — как сохранено, новые — в конце."""
        if not names:
            return
        pos = {n: i for i, n in enumerate(names)}
        cur = self.current()
        self.tracks.sort(key=lambda t: pos.get(os.path.basename(t), 10 ** 6))
        if cur in self.tracks:
            self.index = self.tracks.index(cur)

    def move_track(self, a, b):
        """Перетащили трек в плейлисте с места a на место b; играющий трек продолжает играть."""
        if a == b or not (0 <= a < len(self.tracks)) or not (0 <= b < len(self.tracks)):
            return
        cur = self.current()
        t = self.tracks.pop(a)
        self.tracks.insert(b, t)
        if cur in self.tracks:
            self.index = self.tracks.index(cur)

    def set_folder(self, folder):
        self.folder = folder
        was = self.current()
        self.rescan()
        self.index = self.tracks.index(was) if was in self.tracks else -1

    def current(self):
        return self.tracks[self.index] if 0 <= self.index < len(self.tracks) else None

    def has_track(self):
        return self.current() is not None

    def folder_name(self):
        return os.path.basename(self.folder.rstrip("\\/")) or self.folder

    def play_index(self, i):
        if not self.ok or not (0 <= i < len(self.tracks)):
            return
        self.index = i
        path = self.tracks[i]
        t, a = nice_name(path)
        self.meta = {"title": t, "artist": a, "cover": self._folder_cover(path)}
        self.error = ""
        self.mp.setSource(QUrl.fromLocalFile(path))
        self.mp.play()

    def shuffle_all(self):
        """Перемешать весь список и сразу включить первый трек."""
        if len(self.tracks) < 1:
            return
        random.shuffle(self.tracks)
        self._back = []
        self.play_index(0)

    # ---- управление ----
    def playing(self):
        return self.ok and self.mp.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def play_pause(self):
        if not self.ok:
            return
        if self.playing():
            self.mp.pause()
        elif self.has_track():
            self.mp.play()
        elif self.tracks:
            self.play_index(0)

    def _next_index(self):
        n = len(self.tracks)
        if self.shuffle and n > 1:
            return random.choice([i for i in range(n) if i != self.index])
        return (self.index + 1) % n

    def next(self):
        if self.tracks:
            if self.index >= 0:
                self._back = (self._back + [self.index])[-50:]
            self.play_index(self._next_index())

    def prev(self):
        if not self.tracks:
            return
        if self.ok and self.mp.position() > 3000:       # как в обычных плеерах: сначала в начало трека
            self.mp.setPosition(0)
        elif self.shuffle and self._back:
            self.play_index(self._back.pop())
        else:
            self.play_index((self.index - 1) % len(self.tracks))

    def set_shuffle(self, on):
        self.shuffle = bool(on)
        self._back = []

    def cycle_repeat(self):
        self.repeat = {"off": "all", "all": "one", "one": "off"}[self.repeat]
        return self.repeat

    def set_volume(self, v):
        self.volume = max(0.0, min(1.0, float(v)))
        if self.ok:
            self.out.setVolume(self.volume)

    def seek(self, sec):
        if self.ok and self.has_track():
            self.mp.setPosition(int(sec * 1000))

    def position(self):
        if not self.ok or not self.has_track():
            return 0.0, 0.0
        return self.mp.position() / 1000.0, max(0, self.mp.duration()) / 1000.0

    def stop(self):
        if self.ok:
            self.mp.stop()

    # ---- информация для плеера ----
    def info(self):
        if not self.ok:
            return {"title": _tr("Свой проигрыватель недоступен"), "artist": self.error, "chip": "", "playing": False,
                    "cover": None}
        if not self.tracks:
            return {"title": _tr("Здесь нет музыки"), "artist": _tr("папка «{f}» — выбери другую").format(f=self.folder_name()),
                    "chip": "", "playing": False, "cover": None}
        if not self.has_track():
            t, a = nice_name(self.tracks[0])
            return {"title": t, "artist": a or _tr("нажми ▶, чтобы начать"), "chip": _tr("Мои треки · {f}").format(f=self.folder_name()),
                    "playing": False, "cover": self._folder_cover(self.tracks[0])}
        return {"title": self.meta["title"], "artist": self.error or self.meta["artist"],
                "chip": _tr("Мои треки · {f}").format(f=self.folder_name()), "playing": self.playing(), "cover": self.meta["cover"]}

    def list_items(self):
        return [nice_name(p) for p in self.tracks]

    # ---- события ----
    def _status(self, st):
        if st != QMediaPlayer.MediaStatus.EndOfMedia:
            return
        if self.repeat == "one":
            self.mp.setPosition(0)
            self.mp.play()
        elif self.repeat == "off" and not self.shuffle and self.index >= len(self.tracks) - 1:
            pass                                      # папка закончилась — тишина
        else:
            self.next()

    def _error(self, *a):
        self.error = _tr("не получилось открыть: ") + (self.mp.errorString() or _tr("файл"))

    def _metadata(self):
        md = self.mp.metaData()
        def val(key):
            try:
                v = md.value(key)
            except Exception:
                return None
            if isinstance(v, (list, tuple)):
                v = ", ".join(str(x) for x in v if x)
            return v
        title = val(QMediaMetaData.Key.Title)
        artist = val(QMediaMetaData.Key.ContributingArtist) or val(QMediaMetaData.Key.AlbumArtist)
        if isinstance(title, str) and title.strip():
            self.meta["title"] = title.strip()
        if isinstance(artist, str) and artist.strip():
            self.meta["artist"] = artist.strip()
        for key in (QMediaMetaData.Key.CoverArtImage, QMediaMetaData.Key.ThumbnailImage):
            img = val(key)
            if isinstance(img, QImage) and not img.isNull():
                self.meta["cover"] = img
                break

    def _folder_cover(self, path):
        d = os.path.dirname(path)
        if d in self._dir_cover:
            return self._dir_cover[d]
        img = None
        try:
            for f in os.listdir(d):
                n, e = os.path.splitext(f)
                if e.lower() in (".jpg", ".jpeg", ".png") and n.lower() in COVER_NAMES:
                    q = QImage(os.path.join(d, f))
                    if not q.isNull():
                        img = q
                        break
        except OSError:
            pass
        self._dir_cover[d] = img
        return img


def tracks_word(n):
    if n % 10 == 1 and n % 100 != 11:
        return _tr("трек")
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return _tr("трека")
    return _tr("треков")


class TimoshaPlayer(LocalPlayer):
    """ТимошаPlay — статичный авторский плейлист. Лежит в assets/timoshaplay: папка music и playlist.json,
    которые готовит «Собрать ТимошаPlay.bat». Пересобирается только вместе с программой."""
    NAME = "ТимошаPlay"

    def __init__(self, root):
        self.root = root
        self.names = {}
        super().__init__(os.path.join(root, "music"))
        self.folder = os.path.join(root, "music")

    def rescan(self):
        import json
        self.names = {}
        tracks = []
        try:
            with open(os.path.join(self.root, "playlist.json"), encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        for it in data.get("tracks") or []:
            path = os.path.join(self.root, "music", str(it.get("file", "")))
            if os.path.isfile(path):
                tracks.append(path)
                t, a = nice_name(path)
                self.names[path] = (it.get("title") or t, it.get("artist") or a)
        music = os.path.join(self.root, "music")
        if not tracks and os.path.isdir(music):          # плейлиста нет — просто файлы по порядку имён
            tracks = scan(music, 1)
        self.tracks = tracks
        if self.index >= len(self.tracks):
            self.index = -1
        self._apply_hook()

    def set_folder(self, folder):
        pass                                             # папку не меняем: плейлист статичный

    def folder_name(self):
        return self.NAME

    def _name(self, path):
        return self.names.get(path) or nice_name(path)

    def play_index(self, i):
        if not self.ok or not (0 <= i < len(self.tracks)):
            return
        self.index = i
        path = self.tracks[i]
        t, a = self._name(path)
        self.meta = {"title": t, "artist": a, "cover": None}
        self.error = ""
        self.mp.setSource(QUrl.fromLocalFile(path))
        self.mp.play()

    def chip(self):
        n = len(self.tracks)
        return f"{self.NAME} · {n} {tracks_word(n)}"

    def info(self):
        if not self.ok:
            return super().info()
        if not self.tracks:
            return {"title": _tr("ТимошаPlay пока пуст"), "artist": _tr("собери плейлист: «Собрать ТимошаPlay.bat»"),
                    "chip": self.NAME, "playing": False, "cover": None}
        if not self.has_track():
            t, a = self._name(self.tracks[0])
            return {"title": t, "artist": a or _tr("нажми ▶, чтобы начать"), "chip": self.chip(), "playing": False,
                    "cover": None}
        return {"title": self.meta["title"], "artist": self.error or self.meta["artist"], "chip": self.chip(),
                "playing": self.playing(), "cover": None}

    def list_items(self):
        return [self._name(p) for p in self.tracks]

    def _metadata(self):
        pass                                             # названия уже взяты из playlist.json
