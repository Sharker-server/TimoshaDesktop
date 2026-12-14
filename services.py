# -*- coding: utf-8 -*-
"""Вкладка «Сервисы»: каталог сервисов, поиск их приложений на компьютере и открытие."""
import glob, json, os, subprocess, sys, time, uuid, webbrowser

from i18n import _tr

WIN = sys.platform == "win32"

CATEGORIES = (("music", _tr("Музыка")), ("video", _tr("Видео")), ("social", _tr("Общение")),
              ("books", _tr("Книги и подкасты")), ("games", _tr("Тимоша")))

# ключ: (название, адрес, категория, значок, цвет1, цвет2)
CATALOG = {
    "ym": ("Яндекс Музыка", "music.yandex.ru", "music", "note", "#ffd84d", "#ff9f1a"),
    "vkm": ("VK Музыка", "vk.com/audio", "music", "note", "#4f9cff", "#2464d8"),
    "zvuk": ("Звук", "zvuk.com", "music", "note", "#b07cff", "#6a3bd6"),
    "ytm": ("YouTube Music", "music.youtube.com", "music", "note", "#ff6b6b", "#b3122a"),
    "sc": ("SoundCloud", "soundcloud.com", "music", "note", "#ffa05a", "#ff5500"),
    "sp": ("Spotify", "open.spotify.com", "music", "note", "#4fe07f", "#16a34a"),
    "yt": ("YouTube", "youtube.com", "video", "play", "#ff5a5a", "#c4162a"),
    "rt": ("Rutube", "rutube.ru", "video", "play", "#2c3e66", "#14203a"),
    "vkv": ("VK Видео", "vkvideo.ru", "video", "play", "#3f86f5", "#1c4fb8"),
    "kp": ("Кинопоиск", "hd.kinopoisk.ru", "video", "film", "#ffb04a", "#ff5f00"),
    "okko": ("Okko", "okko.tv", "video", "film", "#a07cff", "#5b2fd6"),
    "ivi": ("Иви", "ivi.ru", "video", "film", "#ff5c8a", "#d1124e"),
    "wink": ("Wink", "wink.ru", "video", "film", "#ffb35c", "#ff6a00"),
    "premier": ("Premier", "premier.one", "video", "film", "#5a6b8c", "#2a3550"),
    "kion": ("Кион", "kion.ru", "video", "film", "#ff6a6a", "#e01e2b"),
    "twitch": ("Twitch", "twitch.tv", "video", "tv", "#a970ff", "#6a2fd6"),
    "vk": ("ВКонтакте", "vk.com", "social", "chat", "#4f9cff", "#2464d8"),
    "tg": ("Telegram", "web.telegram.org", "social", "chat", "#5cc8ff", "#1e96d6"),
    "ig": ("Instagram", "instagram.com", "social", "camera", "#ffb35c", "#c13584"),
    "tt": ("TikTok", "tiktok.com", "social", "play", "#3a3a44", "#111116"),
    "ok": ("Одноклассники", "ok.ru", "social", "chat", "#ffae4a", "#ee8208"),
    "dzen": ("Дзен", "dzen.ru", "social", "globe", "#4a4a55", "#1f1f26"),
    "pin": ("Pinterest", "pinterest.com", "social", "heart", "#ff6b7d", "#cb1f3a"),
    "litres": ("Литрес", "litres.ru", "books", "book", "#ff8a5c", "#e8501a"),
    "stroki": ("Строки", "stroki.mts.ru", "books", "book", "#ff6a6a", "#d81e2e"),
    "pods": ("Подкасты", "music.yandex.ru/non-music", "books", "mic", "#ffd84d", "#ff9f1a"),
}

CATALOG = {k: (_tr(v[0]),) + v[1:] for k, v in CATALOG.items()}

ICON_CHOICES = ("note", "play", "film", "chat", "camera", "tv", "book", "mic", "heart", "globe", "paw", "link")
GRADIENTS = (("#ff5a5a", "#c4162a"), ("#ffd84d", "#ff9f1a"), ("#4f9cff", "#2464d8"), ("#b07cff", "#6a3bd6"),
             ("#4fe07f", "#16a34a"), ("#f5aab8", "#d9707e"), ("#3a3440", "#211d26"),
             # 2.24: нежные и «стильные» фоны
             ("#5ff3e6", "#139e98"), ("#c7ecff", "#6cbcf0"), ("#cff7dc", "#6fd69a"),
             ("#2a6170", "#0a1619"), ("#ff8fb1", "#0f4a58"), ("#8ff0ff", "#1690c8"), ("#b28bff", "#13245a"))

# приложения для Windows: как найти (ярлык в меню «Пуск», exe, протокол) и как запустить
APPS = {
    "ym": dict(names=("Яндекс Музыка", "Yandex Music"), scheme="yandexmusic",
               exe=(r"%LOCALAPPDATA%\Programs\YandexMusic\Яндекс Музыка.exe",
                    r"%LOCALAPPDATA%\Programs\YandexMusic\Yandex Music.exe")),
    "pods": dict(names=("Яндекс Музыка", "Yandex Music"), scheme="yandexmusic",
                 exe=(r"%LOCALAPPDATA%\Programs\YandexMusic\Яндекс Музыка.exe",)),
    "sp": dict(names=("Spotify",), scheme="spotify", exe=(r"%APPDATA%\Spotify\Spotify.exe",)),
    "tg": dict(names=("Telegram",), scheme="tg", exe=(r"%APPDATA%\Telegram Desktop\Telegram.exe",)),
    "kp": dict(names=("Кинопоиск", "Kinopoisk"), scheme=None,
               exe=(r"%LOCALAPPDATA%\Programs\kinopoisk\Кинопоиск.exe",
                    r"%LOCALAPPDATA%\Programs\Kinopoisk\Kinopoisk.exe")),
}
_found = {}


def _start_menu_links(names):
    dirs = [os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
            os.path.expandvars(r"%PROGRAMDATA%\Microsoft\Windows\Start Menu\Programs")]
    for d in dirs:
        for lnk in glob.glob(os.path.join(d, "**", "*.lnk"), recursive=True):
            base = os.path.splitext(os.path.basename(lnk))[0].lower()
            if any(n.lower() in base for n in names):
                return lnk
    return None


def _scheme_ok(scheme):
    try:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_CLASSES_ROOT):
            try:
                with winreg.OpenKey(root, (r"Software\Classes\%s" if root == winreg.HKEY_CURRENT_USER else "%s") % scheme):
                    return True
            except OSError:
                pass
    except Exception:
        pass
    return False


def find_app(key):
    """Как запустить приложение сервиса: ("exe"|"lnk"|"scheme", путь) или None. Результат кешируется на минуту."""
    if not WIN or key not in APPS:
        return None
    hit = _found.get(key)
    if hit and time.time() < hit[0]:
        return hit[1]
    a = APPS[key]
    res = None
    for p in a.get("exe", ()):
        p = os.path.expandvars(p)
        if os.path.exists(p):
            res = ("exe", p)
            break
    if res is None:
        lnk = _start_menu_links(a["names"])
        if lnk:
            res = ("lnk", lnk)
    if res is None and a.get("scheme") and _scheme_ok(a["scheme"]):
        res = ("scheme", a["scheme"] + ":")
    _found[key] = (time.time() + 60, res)
    return res


def has_app(key):
    return key in APPS          # у сервиса бывает приложение для Windows


def new_service(key):
    name, url, cat, icon, c1, c2 = CATALOG[key]
    return {"id": uuid.uuid4().hex[:10], "key": key, "name": name, "url": url, "icon": icon,
            "grad": [c1, c2], "image": "", "mode": "app" if find_app(key) else "web"}


TPLAY_ICONS = ("vinyl", "face", "paw", "phones", "letters")


def tplay_service():
    """ТимошаPlay — особый сервис: авторский плейлист, играет прямо в Тимоше."""
    return {"id": uuid.uuid4().hex[:10], "key": "tplay", "name": "ТимошаPlay", "url": "", "icon": "note",
            "grad": ["#ffd1d6", "#7b4bd6"], "image": "", "mode": "tplay", "tp_icon": "vinyl"}


def custom_service(name, url, grad=None):
    return {"id": uuid.uuid4().hex[:10], "key": "custom", "name": name or _tr("Ссылка"), "url": url, "icon": "link",
            "grad": list(grad or GRADIENTS[5]), "image": "", "mode": "web"}


def defaults(svc):
    """Значок и цвета «как было» (для «Как было»)."""
    if svc.get("key") == "tplay":
        return "note", ["#ffd1d6", "#7b4bd6"]
    if svc.get("key") == "games":
        return "play", ["#a8d8f0", "#b07be0"]
    if svc.get("key") == "notes":
        return "notepad", ["#ffe7a0", "#ffb36b"]
    if svc.get("key") in CATALOG:
        _, _, _, icon, c1, c2 = CATALOG[svc["key"]]
        return icon, [c1, c2]
    return "link", list(GRADIENTS[5])


def full_url(url):
    url = (url or "").strip()
    if not url:
        return ""
    return url if "://" in url else "https://" + url


def open_service(svc):
    """Открыть: в приложении (если выбрано и найдено) или сайт в браузере. Возвращает, где открыли."""
    if svc.get("key") == "tplay":
        return "tplay"                    # играет сам Тимоша — это делает desk_cat
    if svc.get("key") == "games":
        return "games"                    # 2.25: игры открывает сам Тимоша
    if svc.get("key") == "notes":
        return "notes"                    # 2.26: заметки — окно Тимоши
    if svc.get("mode") == "app":
        app = find_app(svc.get("key"))
        if app:
            kind, path = app
            try:
                if kind == "exe":
                    subprocess.Popen([path])
                else:
                    os.startfile(path)
                return "app"
            except Exception:
                pass
    url = full_url(svc.get("url"))
    if url:
        webbrowser.open(url)
    return "web"


def load(raw):
    try:
        d = json.loads(raw or "[]")
        return [x for x in d if isinstance(x, dict) and x.get("id") and x.get("name")]
    except (ValueError, TypeError):
        return []


def dump(items):
    return json.dumps(items, ensure_ascii=False)


def image_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, os.environ.get("TIMOSHA_APP", "TimoshaDesktop"), "service-icons")
    os.makedirs(d, exist_ok=True)
    return d

def migrate_icons(items):
    """Keep the former shared originals available to either edition."""
    import shutil
    legacy = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                          "TimoshaDesktop", "services")
    changed = False
    for item in items:
        src = item.get("image")
        if not isinstance(src, str) or not src.lower().endswith(".png"):
            continue
        if os.path.normcase(os.path.dirname(os.path.abspath(src))) != os.path.normcase(legacy):
            continue
        try:
            dest = os.path.join(image_dir(), os.path.basename(src))
            if not os.path.exists(dest):
                with open(src, "rb") as f, open(dest, "xb") as out:
                    shutil.copyfileobj(f, out)
            item["image"] = dest
            changed = True
        except OSError:
            continue
    return changed
