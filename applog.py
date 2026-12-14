# -*- coding: utf-8 -*-
"""Журнал Тимоши: %APPDATA%\\TimoshaDesktop\\timosha.log.
Пишет ошибки Python (в том числе из потоков), падения (faulthandler) и предупреждения Qt —
чтобы понять, почему Тимоша вдруг пропал. Exe собран без консоли, поэтому без журнала
ошибки просто исчезали."""
import faulthandler, os, sys, threading, time, traceback

_FILE = None
PATH = ""
FLAG = ""
PREV_CRASH = False        # прошлый запуск закончился не через «Выйти» (пропал, упал, выключили компьютер)
_qt_seen = {}


def log_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, os.environ.get("TIMOSHA_APP", "TimoshaDesktop"))
    os.makedirs(d, exist_ok=True)
    return d


def log(*parts):
    if _FILE is None:
        return
    try:
        _FILE.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in parts) + "\n")
        _FILE.flush()
    except Exception:
        pass


class _Tee:
    """Всё, что печатается (print, ошибки Qt-слотов), попадает и в журнал."""

    def __init__(self, orig):
        self.orig = orig
        self.buf = ""

    def write(self, s):
        if self.orig is not None:
            try:
                self.orig.write(s)
            except Exception:
                pass
        self.buf += s
        if "\n" in self.buf and _FILE is not None:          # в журнал — целыми строками
            lines, self.buf = self.buf.rsplit("\n", 1)
            try:
                _FILE.write(lines + "\n")
                _FILE.flush()
            except Exception:
                pass

    def flush(self):
        pass


def setup(app_name, version):
    global _FILE, PATH
    try:
        PATH = os.path.join(log_dir(), "timosha.log" if "Lite" not in app_name else "timosha-lite.log")
        if os.path.exists(PATH) and os.path.getsize(PATH) > 1_000_000:     # не даём журналу разрастись
            os.replace(PATH, PATH + ".old")
        _FILE = open(PATH, "a", encoding="utf-8", buffering=1)
    except Exception:
        _FILE = None
        return
    log("=" * 12, app_name, version, "запуск", "=" * 12)
    global FLAG, PREV_CRASH
    try:
        system = sys.platform
        if system == "win32":
            win = sys.getwindowsversion()
            system = f"Windows {win.major}.{win.minor}.{win.build}"
        log("система:", system, "| python", sys.version.split()[0])
    except Exception:
        pass
    try:
        FLAG = os.path.join(log_dir(), ("running" if "Lite" not in app_name else "running-lite") + ".flag")
        if os.path.exists(FLAG):
            PREV_CRASH = True
            try:
                with open(FLAG, encoding="utf-8") as f:
                    last = f.read().strip()
            except OSError:
                last = ""
            log("ВНИМАНИЕ: прошлый запуск закончился неожиданно" + (f" (последнее: {last})" if last else ""))
        with open(FLAG, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " запуск")
    except Exception:
        pass
    try:
        faulthandler.enable(_FILE, all_threads=True)          # настоящие падения (segfault и т.п.)
    except Exception:
        pass
    sys.stdout = _Tee(sys.stdout)
    sys.stderr = _Tee(sys.stderr)

    def hook(et, ev, tb):
        log("ОШИБКА:\n" + "".join(traceback.format_exception(et, ev, tb)))
        try:
            sys.__excepthook__(et, ev, tb)
        except Exception:
            pass
    sys.excepthook = hook

    def thook(args):
        log("ОШИБКА в потоке", getattr(args.thread, "name", "?") + ":\n" +
            "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
    threading.excepthook = thook
    try:
        from PySide6.QtCore import qInstallMessageHandler, QtMsgType

        def qt_handler(mode, ctx, msg):
            if mode in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
                log("Qt:", msg)
            elif mode == QtMsgType.QtWarningMsg:          # предупреждения — по разу на текст, без потопа
                n = _qt_seen.get(msg, 0)
                _qt_seen[msg] = n + 1
                if n < 3:
                    log("Qt (предупреждение):", msg)
        qInstallMessageHandler(qt_handler)
    except Exception:
        pass


def step(what):
    """Отметка «что Тимоша делал последним» — если он пропадёт, при следующем запуске будет видно, на чём."""
    if not FLAG:
        return
    try:
        with open(FLAG, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(what))
    except Exception:
        pass


def clean_exit():
    """Нормальный выход («Выйти», перезапуск) — отметку убираем."""
    log("нормальный выход")
    try:
        if FLAG and os.path.exists(FLAG):
            os.remove(FLAG)
    except Exception:
        pass
