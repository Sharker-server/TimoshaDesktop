# -*- coding: utf-8 -*-
"""
Системные штучки Windows:
 • Hotkeys — глобальные горячие клавиши (RegisterHotKey): срабатывают в любой программе;
 • fullscreen_app() — открыта ли сейчас чужая программа на весь экран (игра, видео);
 • AppVolume — громкость конкретной программы в микшере Windows (через pycaw);
 • AppVolume.peak() — насколько громко программа играет прямо сейчас (для эквалайзера в плеере).
Везде, где что-то недоступно, функции тихо возвращают «нет» — Тимоша работает и без них.
"""
import json, os, sys, threading
from i18n import _tr

WIN = sys.platform == "win32"
MOD_ALT, MOD_CTRL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012

# что можно назначить и что стоит по умолчанию (только Alt+T — остальные по желанию)
ACTIONS = (("toggle", _tr("Показать / спрятать Тимошу")), ("search", _tr("Поиск")), ("chat", _tr("Поболтать")),
           ("remind", _tr("Напомнить")), ("music", _tr("Музыка старт/стоп")))
DEFAULT_KEYS = {"toggle": [MOD_ALT, ord("T")]}

_VK_NAMES = {0x20: "Space", 0x0D: "Enter", 0x09: "Tab", 0x08: "Backspace", 0x2E: "Delete", 0x2D: "Insert",
             0x24: "Home", 0x23: "End", 0x21: "PageUp", 0x22: "PageDown", 0x25: "←", 0x26: "↑", 0x27: "→",
             0x28: "↓", 0xC0: "`", 0xBD: "-", 0xBB: "=", 0xDB: "[", 0xDD: "]", 0xDC: "\\", 0xBA: ";",
             0xDE: "'", 0xBC: ",", 0xBE: ".", 0xBF: "/", 0x13: "Pause", 0x2C: "PrtSc"}


def vk_name(vk):
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return "F%d" % (vk - 0x6F)
    if 0x60 <= vk <= 0x69:
        return "Num%d" % (vk - 0x60)
    return _VK_NAMES.get(vk, "0x%02X" % vk)


def combo_parts(mods, vk):
    """[«Ctrl», «Alt», «T»] — для отрисовки клавиш-кнопочек."""
    out = []
    for m, n in ((MOD_CTRL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"), (MOD_WIN, "Win")):
        if mods & m:
            out.append(n)
    out.append(vk_name(vk))
    return out


def combo_text(binding):
    return " + ".join(combo_parts(*binding)) if binding else ""


def load_keys(raw):
    """Из настроек: {"toggle": [mods, vk], ...}; пустой список — сочетание убрали."""
    keys = {k: list(v) for k, v in DEFAULT_KEYS.items()}
    try:
        d = json.loads(raw) if raw else {}
        for name, _ in ACTIONS:
            if name in d:
                v = d[name]
                keys[name] = [int(v[0]), int(v[1])] if v else []
    except (ValueError, TypeError, IndexError):
        pass
    return keys


def dump_keys(keys):
    return json.dumps({k: (list(v) if v else []) for k, v in keys.items()})


def qt_to_binding(qt_mods, qt_key, native_vk):
    """Нажатие в окне Qt → (mods, vk) для RegisterHotKey. None — одиночный модификатор."""
    from PySide6.QtCore import Qt
    mods = 0
    if qt_mods & Qt.ControlModifier:
        mods |= MOD_CTRL
    if qt_mods & Qt.AltModifier:
        mods |= MOD_ALT
    if qt_mods & Qt.ShiftModifier:
        mods |= MOD_SHIFT
    if qt_mods & Qt.MetaModifier:
        mods |= MOD_WIN
    if qt_key in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr):
        return None
    vk = int(native_vk or 0)
    if not vk:
        k = int(qt_key)
        if 0x30 <= k <= 0x39 or 0x41 <= k <= 0x5A:
            vk = k
        elif int(Qt.Key_F1) <= k <= int(Qt.Key_F24):
            vk = 0x70 + k - int(Qt.Key_F1)
        elif k == int(Qt.Key_Space):
            vk = 0x20
    if not vk or vk in (0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5):
        return None                                   # нажат только Ctrl / Alt / Shift / Win
    return mods, vk


class Hotkeys:
    """Глобальные сочетания. on_fire(name) вызывается из фонового потока —
    снаружи его нужно передать в главный поток (сигналом Qt)."""

    def __init__(self, on_fire, on_status=None):
        self.on_fire = on_fire
        self.on_status = on_status or (lambda failed: None)
        self.keys = {}
        self.thread = None
        self.tid = 0
        self.failed = set()

    def set_keys(self, keys):
        self.keys = {k: list(v) for k, v in keys.items() if v}
        self.restart()

    def pause(self):
        self._stop()

    def restart(self):
        self._stop()
        if not WIN or not self.keys:
            self.failed = set()
            return
        ready = threading.Event()
        self.thread = threading.Thread(target=self._run, args=(dict(self.keys), ready), daemon=True)
        self.thread.start()
        ready.wait(2.0)

    def _stop(self):
        if WIN and self.thread is not None and self.tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)
            self.thread.join(1.0)
        self.thread, self.tid = None, 0

    def _run(self, keys, ready):
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        self.tid = kernel32.GetCurrentThreadId()
        names, failed = {}, set()
        for i, (name, (mods, vk)) in enumerate(keys.items(), start=1):
            if user32.RegisterHotKey(None, i, mods | MOD_NOREPEAT, vk):
                names[i] = name
            else:
                failed.add(name)              # такое сочетание уже заняла другая программа
        self.failed = failed
        ready.set()
        self.on_status(failed)
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in names:
                try:
                    self.on_fire(names[msg.wParam])
                except Exception:
                    pass
        for i in names:
            user32.UnregisterHotKey(None, i)


# ---------------- «не мешать»: чужая программа на весь экран ----------------
LAST_FULL = ("", "")        # класс и заголовок окна, из-за которого Тимоша спрятался (для журнала)
_SHELL = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "XamlExplorerHostIslandWindow",
          "Windows.UI.Core.CoreWindow", "MultitaskingViewFrame", "ForegroundStaging", "TaskListThumbnailWnd",
          "LockScreenBackstopFrame", "NotifyIconOverflowWindow", "TopLevelWindowForOverflowXamlIsland")


def left_mouse_down():
    """Состояние левой кнопки вне окна, либо None без системного опроса."""
    if WIN:
        try:
            import ctypes
            return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
        except Exception:
            pass
    return None


def mouse_down():
    """Нажата ли сейчас кнопка мыши — где угодно на экране (чтобы закрыть плеер кликом мимо)."""
    if not WIN:
        return False
    try:
        import ctypes
        u = ctypes.windll.user32
        return bool((u.GetAsyncKeyState(0x01) & 0x8000) or (u.GetAsyncKeyState(0x02) & 0x8000))
    except Exception:
        return False


def fullscreen_app(near=None):
    """True, если активное окно другой программы занимает весь монитор.
    near — точка (x, y) экрана, где сидит Тимоша: считаем только этот монитор."""
    if not WIN:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
        user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
        user32.GetWindowRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid():
            return False
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value in _SHELL:
            return False                      # рабочий стол, панель задач, Alt+Tab, меню «Пуск»…
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        mon = user32.MonitorFromWindow(hwnd, 2)
        user32.GetMonitorInfoW.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MONITORINFO))
        if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return False
        m = mi.rcMonitor
        if near is not None and not (m.left <= near[0] < m.right and m.top <= near[1] < m.bottom):
            return False                      # игра на другом мониторе — Тимоше не мешает
        full = r.left <= m.left and r.top <= m.top and r.right >= m.right and r.bottom >= m.bottom
        if full:
            global LAST_FULL
            n = user32.GetWindowTextLengthW(hwnd)
            t = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, t, n + 1)
            LAST_FULL = (cls.value, t.value[:80])
        return full
    except Exception:
        return False


# ---------------- громкость программы ----------------
_PROC_HINTS = {          # кусок ID медиа-сессии → имя процесса (порядок важен: сначала точные)
    "music.yandex": "yandex music", "yandexmusic": "yandex music", "yandex.music": "yandex music",
    "chrome": "chrome", "msedge": "msedge", "edge": "msedge", "firefox": "firefox", "308046b0af4a39cb": "firefox",
    "opera": "opera", "yandex": "browser", "spotify": "spotify", "vlc": "vlc",
    "aimp": "aimp", "foobar": "foobar2000", "zunemusic": "microsoft.media.player", "mediaplayer": "microsoft.media.player",
    "telegram": "telegram",
}


def _log(*parts):
    try:
        from applog import log
        log(*parts)
    except Exception:
        pass


class AppVolume:
    """Громкость программы по ID её медиа-сессии (микшер Windows, через pycaw).

    2.25: Тимоша влияет на звук ТОЛЬКО пока он запущен.
    • общую громкость Windows не трогаем никогда (раньше, если программу не находили,
      ползунок двигал громкость всей системы — и она так и оставалась после перезагрузки);
    • перед первым изменением громкости программы запоминаем, какой она была,
      а при выходе Тимоши (и когда программа перестаёт играть в плеере) возвращаем как было;
    • запомненное сразу пишется в настройки: если Тимошу закрыли аварийно,
      при следующем запуске он вернёт громкость, как только программа снова зазвучит."""

    def __init__(self):
        self.ok = False
        self.orig = {}                   # имя процесса → громкость до Тимоши
        self.store = None                # куда сохранять self.orig (функция от dict)
        try:
            from pycaw.pycaw import AudioUtilities       # noqa: F401
            self.ok = WIN
        except Exception:
            self.ok = False

    @staticmethod
    def _pname(s):
        try:
            return (s.Process.name() if s.Process else "").lower()
        except Exception:
            return ""

    def _save(self):
        if self.store is not None:
            try:
                self.store(dict(self.orig))
            except Exception:
                pass

    def load_pending(self, d):
        """Незавершённые изменения из прошлого запуска — вернём, когда программа найдётся."""
        for k, v in (d or {}).items():
            try:
                self.orig.setdefault(str(k), max(0.0, min(1.0, float(v))))
            except (TypeError, ValueError):
                pass

    def restore(self, only=None):
        """Вернуть программам громкость, какой она была до Тимоши. only — имена процессов
        (None — все). Невернувшиеся (программа сейчас не звучит) остаются в списке."""
        if not self.ok or not self.orig:
            return
        try:
            from pycaw.pycaw import AudioUtilities
            done = set()
            for s in AudioUtilities.GetAllSessions():
                n = self._pname(s)
                if n in self.orig and (only is None or n in only):
                    try:
                        s.SimpleAudioVolume.SetMasterVolume(self.orig[n], None)
                        done.add(n)
                    except Exception:
                        pass
            for n in done:
                self.orig.pop(n, None)
            if done:
                self._save()
        except Exception:
            pass

    def _sessions(self, app_id):
        from pycaw.pycaw import AudioUtilities
        want = _want_proc(app_id)
        out = []
        for s in AudioUtilities.GetAllSessions():
            try:
                name = (s.Process.name() if s.Process else "").lower().replace(".exe", "")
            except Exception:
                continue
            if want and name and (name == want or want in name or name in want):
                out.append(s)
        return out

    def _master(self):
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        from comtypes import CLSCTX_ALL
        from ctypes import cast, POINTER
        dev = AudioUtilities.GetSpeakers()
        try:
            return dev.EndpointVolume
        except AttributeError:
            iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            return cast(iface, POINTER(IAudioEndpointVolume))

    def peak(self, app_id):
        """Пиковый уровень звука программы прямо сейчас (0..1) или None. Сессии ищем раз в 3 с —
        перебирать их каждый кадр дорого."""
        if not self.ok or not app_id:
            return None
        import time as _t
        try:
            now = _t.time()
            cache = getattr(self, "_meters", None)
            if cache is None or cache[0] != app_id or now > cache[1]:
                from pycaw.pycaw import IAudioMeterInformation
                ss = self._sessions(app_id)
                meters = []
                for s in ss:
                    try:
                        vol = float(s.SimpleAudioVolume.GetMasterVolume())
                    except Exception:
                        vol = 1.0
                    meters.append((s._ctl.QueryInterface(IAudioMeterInformation), vol))
                self._meters = cache = (app_id, now + 3.0, meters)
                if not meters and getattr(self, "_peak_logged", None) != app_id:
                    self._peak_logged = app_id
                    _log("эквалайзер: нет аудиосессии для", app_id, "→", _want_proc(app_id))
            # уровень считается уже ПОСЛЕ ползунка громкости программы — возвращаем его к «полному»
            vals = [m.GetPeakValue() / max(0.05, v) for m, v in cache[2]]
            return min(1.0, max(vals)) if vals else None
        except Exception:
            self._meters = None
            return None

    def get(self, app_id):
        """(громкость 0..1, master) или (None, False), если ничего не получилось."""
        if not self.ok:
            return None, False
        try:
            ss = self._sessions(app_id) if app_id else []
            if ss:
                return float(ss[0].SimpleAudioVolume.GetMasterVolume()), False
            return None, False                       # 2.25: общую громкость Windows не показываем и не трогаем
        except Exception:
            return None, False

    def set(self, app_id, v):
        if not self.ok:
            return False
        v = max(0.0, min(1.0, float(v)))
        try:
            ss = self._sessions(app_id) if app_id else []
            if not ss:
                return False                         # 2.25: никакого «тогда двигаем всю систему»
            changed = False
            for x in ss:
                n = self._pname(x)
                if n and n not in self.orig:
                    self.orig[n] = float(x.SimpleAudioVolume.GetMasterVolume())
                    changed = True
                x.SimpleAudioVolume.SetMasterVolume(v, None)
            if changed:
                self._save()
            return True
        except Exception:
            return False


# ---------------- какая программа по ID медиа-сессии ----------------
def _want_proc(app_id):
    low = (app_id or "").lower()
    for key, proc in _PROC_HINTS.items():
        if key in low:
            return proc
    return low.split("!")[0].split("\\")[-1].replace(".exe", "").split("_")[0]


# ---------------- видео или музыка: «Тимоша смотрит с тобой» ----------------
VIDEO_MARKS = ("youtube", "rutube", "vk видео", "vk video", "vkvideo", "кинопоиск", "kinopoisk")


def app_window_titles(app_id):
    """Заголовки видимых окон программы, где играет музыка/видео (по ID медиа-сессии)."""
    if not WIN or not app_id:
        return []
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        want = _want_proc(app_id)
        if not want:
            return []
        names, out = {}, []

        def proc_name(pid):
            if pid not in names:
                name = ""
                h = kernel32.OpenProcess(0x1000, False, pid)
                if h:
                    buf = ctypes.create_unicode_buffer(520)
                    size = wintypes.DWORD(520)
                    if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                        name = buf.value.split("\\")[-1].lower().replace(".exe", "")
                    kernel32.CloseHandle(h)
                names[pid] = name
            return names[pid]

        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            name = proc_name(pid.value)
            if name and (name == want or want in name or name in want):
                t = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, t, n + 1)
                out.append(t.value)
            return True

        user32.EnumWindows(proto(cb), 0)
        return out
    except Exception:
        return []


def is_video(app_id, title=""):
    """Похоже на видео: приложение Кинопоиска или окно браузера с YouTube / Rutube / VK Видео / Кинопоиском.
    Браузер показывает в заголовке только активную вкладку — поэтому сначала ищем окно с названием ролика."""
    low = (app_id or "").lower()
    if "kinopoisk" in low or "кинопоиск" in low:
        return True
    titles = [t.lower() for t in app_window_titles(app_id)]
    t0 = (title or "").lower().strip()
    pool = [t for t in titles if t0[:30] in t] if t0 else titles

    def mark(t):
        if "youtube music" in t:
            return False
        return any(m in t for m in VIDEO_MARKS)
    return any(mark(t) for t in pool)
