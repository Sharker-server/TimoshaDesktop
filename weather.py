# -*- coding: utf-8 -*-
"""2.25 — погода Тимоши.

• WeatherService — узнаёт погоду (Open-Meteo, без ключа) по городу: своему (вписан в настройках)
  или определённому по интернет-адресу. Всё — в фоне, интерфейс не ждёт. Ответ кешируется на 20 минут
  и хранится в настройках, чтобы сразу после запуска было что показать.
• paint_weather_icon — живая иконка погоды (солнце, луна, тучка, дождь, снег, гроза, туман)
  в цветах текущего стиля Тимоши.
• WeatherPanel — окошко над Тимошей: сейчас, по часам, завтра; шестерёнка — город, советы, единицы.
• phrase_* — что Тимоша скажет про погоду.
"""
import datetime, json, math, random, socket, threading, time, urllib.parse, urllib.request

from PySide6.QtCore import Qt, QObject, Signal, QTimer, QRectF, QPointF
from PySide6.QtGui import (QCursor, QPainter, QColor, QPen, QPainterPath, QRadialGradient, QLinearGradient, QFont,
                           QFontMetrics, QBrush)
from PySide6.QtWidgets import QWidget, QLineEdit, QHBoxLayout

from i18n import _tr, LANG
import skin
import ui
from ui import T, Card, IconButton, Toggle, Segmented, PillButton, font, draw_icon, svg_path, CLOUD

try:
    from applog import log as _log
except Exception:                                   # pragma: no cover
    def _log(*a):
        pass

UA = {"User-Agent": "TimoshaDesktop/3.2 (desktop pet; https://t-memory.duckdns.org)"}

# ---------------- коды погоды WMO → вид ----------------
KINDS = {0: "clear", 1: "partly", 2: "partly", 3: "cloudy", 45: "fog", 48: "fog",
         51: "drizzle", 53: "drizzle", 55: "drizzle", 56: "sleet", 57: "sleet",
         61: "rain", 63: "rain", 65: "rain", 66: "sleet", 67: "sleet",
         71: "snow", 73: "snow", 75: "snow", 77: "snow", 80: "rain", 81: "rain", 82: "rain",
         85: "snow", 86: "snow", 95: "storm", 96: "storm", 99: "storm"}
DESC = {0: "Ясно", 1: "Малооблачно", 2: "Переменная облачность", 3: "Пасмурно", 45: "Туман", 48: "Туман",
        51: "Лёгкая морось", 53: "Морось", 55: "Сильная морось", 56: "Ледяная морось", 57: "Ледяная морось",
        61: "Небольшой дождь", 63: "Дождь", 65: "Сильный дождь", 66: "Ледяной дождь", 67: "Ледяной дождь",
        71: "Небольшой снег", 73: "Снег", 75: "Сильный снег", 77: "Мелкий снег",
        80: "Ливень", 81: "Ливень", 82: "Сильный ливень", 85: "Снегопад", 86: "Сильный снегопад",
        95: "Гроза", 96: "Гроза с градом", 99: "Гроза с градом"}


def kind_of(code):
    try:
        return KINDS.get(int(code), "cloudy")
    except (TypeError, ValueError):
        return "cloudy"


def desc_of(code):
    try:
        return _tr(DESC.get(int(code), "Облачно"))
    except (TypeError, ValueError):
        return _tr("Облачно")


def _get_json(url, timeout=8):
    """2.25.2: каждый запрос — со свежими настройками прокси. urllib.request.urlopen запоминает системный
    прокси один раз на всю жизнь программы, поэтому после включения/выключения VPN Тимоша продолжал ходить
    старой дорогой и «застревал» в чужом городе."""
    req = urllib.request.Request(url, headers=UA)
    try:
        px = urllib.request.getproxies()
    except Exception:
        px = {}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(px))
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


# 2.25.1: погода всегда хранится в °C и м/с, а в нужные единицы переводится при показе —
# поэтому смена единиц меняет всё сразу (окно, чип, реплики), без новой загрузки.
_UNITS = ["c"]


def set_units(u):
    _UNITS[0] = "f" if u == "f" else "c"


def units_now():
    return _UNITS[0]


def net_fingerprint():
    """Чем компьютер сейчас выходит в интернет: локальный адрес маршрута по умолчанию и системный прокси.
    Пакетов не шлёт (UDP connect только выбирает маршрут) — можно звать хоть раз в несколько секунд.
    Включил / выключил VPN, сменил Wi-Fi — отпечаток меняется, и Тимоша сразу заново узнаёт, где ты."""
    parts = []
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("1.1.1.1", 53))
        parts.append(s.getsockname()[0])
    except OSError:
        parts.append("-")
    finally:
        if s is not None:
            try:
                s.close()
            except OSError:
                pass
    try:
        px = urllib.request.getproxies()
        parts.append(str(px.get("https") or px.get("http") or ""))
    except Exception:
        parts.append("?")
    return "|".join(parts)


def _km(a, b):
    """Расстояние между двумя точками (км) — чтобы понять, что место правда сменилось."""
    try:
        la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    except (KeyError, TypeError):
        return 1e9
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(min(1.0, math.sqrt(h)))


# ---------------- место по интернет-адресу: все сервисы сразу, кто первый ----------------
def _ip_sources(lang):
    ru = lang == "ru"
    return (("ipwho.is", "https://ipwho.is/?lang=" + ("ru" if ru else "en"),
             lambda j: (j.get("success", True), j.get("city"), j.get("latitude"), j.get("longitude"))),
            ("ipapi.co", "https://ipapi.co/json/",
             lambda j: (not j.get("error"), j.get("city"), j.get("latitude"), j.get("longitude"))),
            ("sypexgeo", "https://api.sypexgeo.net/json/",
             lambda j: (bool(j.get("city")), (j.get("city") or {}).get("name_ru" if ru else "name_en"),
                        (j.get("city") or {}).get("lat"), (j.get("city") or {}).get("lon"))),
            ("freeipapi", "https://freeipapi.com/api/json",
             lambda j: (True, j.get("cityName"), j.get("latitude"), j.get("longitude"))),
            ("geojs", "https://get.geojs.io/v1/ip/geo.json",
             lambda j: (True, j.get("city"), j.get("latitude"), j.get("longitude"))))


def locate_ip(lang, timeout=6):
    """Сначала два основных сервиса одновременно; если за 2,5 с нет результата — подключаем остальные.
    Обычно уходит всего два маленьких запроса, а когда часть сервисов недоступна (без VPN в России) — всё равно
    быстро находим. Возвращает {"city", "lat", "lon", "src"}."""
    res, errs = [], []
    done = threading.Event()
    lock = threading.Lock()
    srcs = _ip_sources(lang)
    started = [0]

    def ask(name, url, conv):
        try:
            ok, city, lat, lon = conv(_get_json(url, timeout))
            if ok and lat not in (None, "") and lon not in (None, ""):
                with lock:
                    res.append({"city": city or "", "lat": float(lat), "lon": float(lon), "src": name})
                done.set()
                return
            raise ValueError("пустой ответ")
        except Exception as e:
            with lock:
                errs.append(name + ": " + repr(e)[:60])
                if len(errs) >= started[0]:
                    done.set()

    def launch(batch):
        with lock:
            started[0] += len(batch)
        for name, url, conv in batch:
            threading.Thread(target=ask, args=(name, url, conv), daemon=True).start()
    launch(srcs[:2])
    done.wait(2.5)
    with lock:
        if res:
            return res[0]
    done.clear()
    launch(srcs[2:])
    done.wait(timeout + 1)
    with lock:
        if res:
            return res[0]
    raise OSError("сервисы места не ответили (" + "; ".join(errs[:3]) + ")")


# ---------------- прогноз: Open-Meteo → MET Norway → wttr.in ----------------
_MET = {"clearsky": 0, "fair": 1, "partlycloudy": 2, "cloudy": 3, "fog": 45,
        "lightrain": 61, "rain": 63, "heavyrain": 65, "lightrainshowers": 80, "rainshowers": 81, "heavyrainshowers": 82,
        "lightsleet": 66, "sleet": 67, "heavysleet": 67, "lightsleetshowers": 66, "sleetshowers": 67, "heavysleetshowers": 67,
        "lightsnow": 71, "snow": 73, "heavysnow": 75, "lightsnowshowers": 71, "snowshowers": 73, "heavysnowshowers": 75}
_WWO = {113: 0, 116: 2, 119: 3, 122: 3, 143: 45, 248: 45, 260: 45, 176: 80, 263: 51, 266: 53, 293: 61, 296: 61,
        299: 63, 302: 63, 305: 65, 308: 65, 353: 80, 356: 81, 359: 82, 179: 71, 182: 66, 185: 66, 281: 56, 284: 57,
        311: 66, 314: 67, 317: 66, 320: 67, 350: 77, 362: 66, 365: 67, 374: 66, 377: 67, 227: 73, 230: 75,
        323: 71, 326: 71, 368: 71, 329: 73, 332: 73, 335: 75, 338: 75, 371: 75, 395: 75,
        200: 95, 386: 95, 389: 95, 392: 95}


def _met_code(sym):
    if not sym:
        return 3
    base = sym.split("_")[0]
    if "thunder" in base:
        return 95
    return _MET.get(base, 3)


def _feels(t, rh, ws):
    """Ощущаемая температура (по Стедману): влажность и ветер."""
    try:
        e = rh / 100.0 * 6.105 * math.exp(17.27 * t / (237.7 + t))
        return t + 0.33 * e - 0.70 * ws - 4.0
    except (TypeError, ValueError, OverflowError):
        return None


def _pick_hours(slots, now):
    """Из списка (время, t, код, день, осадки%) — 6 ближайших после «сейчас», с шагом примерно 1/2/3/5/7/10 ч."""
    fut = sorted((x for x in slots if x[0] > now), key=lambda x: x[0])
    if len(fut) > 1 and (fut[1][0] - fut[0][0]).total_seconds() > 5400:     # сетка по 3 часа — просто 6 ближайших
        return [{"h": x[0].strftime("%H:%M"), "t": x[1], "code": x[2], "day": x[3], "pp": x[4]} for x in fut[:6]]
    out = []
    for step in (1, 2, 3, 5, 7, 10):
        want = now + datetime.timedelta(hours=step)
        best = min(fut, key=lambda x: abs((x[0] - want).total_seconds()), default=None)
        if best is not None and all(best[0] != o[0] for o in out):
            out.append(best)
    out.sort(key=lambda x: x[0])
    return [{"h": x[0].strftime("%H:%M"), "t": x[1], "code": x[2], "day": x[3], "pp": x[4]} for x in out]


def forecast_open_meteo(loc):
    q = {"latitude": round(loc["lat"], 3), "longitude": round(loc["lon"], 3),
         "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,is_day",
         "hourly": "temperature_2m,weather_code,is_day,precipitation_probability",
         "daily": "weather_code,temperature_2m_max,temperature_2m_min,wind_speed_10m_max",
         "timezone": "auto", "forecast_days": 3, "wind_speed_unit": "ms", "temperature_unit": "celsius"}
    j = _get_json("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q), 7)
    cur = j["current"]
    now_iso = cur.get("time", "")
    h = j.get("hourly") or {}
    times = h.get("time") or []
    start = 0
    for i, tm in enumerate(times):                 # первый час после «сейчас»
        if tm > now_iso:
            start = i
            break
    hours = []
    for step in (1, 2, 3, 5, 7, 10):
        i = start + step - 1
        if i < len(times):
            hours.append({"h": times[i][11:16], "t": h["temperature_2m"][i], "code": h["weather_code"][i],
                          "day": bool(h["is_day"][i]), "pp": (h.get("precipitation_probability") or [0] * len(times))[i]})
    dly = j.get("daily") or {}
    tom = {}
    if len(dly.get("time") or []) > 1:
        tom = {"code": dly["weather_code"][1], "tmin": dly["temperature_2m_min"][1],
               "tmax": dly["temperature_2m_max"][1], "wind": dly["wind_speed_10m_max"][1]}
    return {"city": loc.get("city", ""), "t": cur["temperature_2m"], "feels": cur.get("apparent_temperature"),
            "code": cur.get("weather_code", 3), "wind": cur.get("wind_speed_10m", 0), "day": bool(cur.get("is_day", 1)),
            "hours": hours, "tomorrow": tom, "pp1": hours[0]["pp"] if hours else 0}


def forecast_met(loc):
    """MET Norway (yr.no) — бесплатно, без ключа. Время в UTC → переводим в местное время компьютера."""
    j = _get_json("https://api.met.no/weatherapi/locationforecast/2.0/compact?lat=%.3f&lon=%.3f"
                  % (loc["lat"], loc["lon"]), 7)
    ts = (j.get("properties") or {}).get("timeseries") or []
    if not ts:
        raise ValueError("пустой прогноз")
    slots = []
    for x in ts:
        tm = datetime.datetime.fromisoformat(x["time"].replace("Z", "+00:00")).astimezone()
        dd = x.get("data") or {}
        det = (dd.get("instant") or {}).get("details") or {}
        nx = dd.get("next_1_hours") or dd.get("next_6_hours") or {}
        sym = (nx.get("summary") or {}).get("symbol_code") or ""
        rain = (nx.get("details") or {}).get("precipitation_amount") or 0
        day = sym.endswith("_day") or (not sym.endswith(("_night", "_polartwilight")) and 7 <= tm.hour < 18)
        slots.append((tm, det.get("air_temperature"), _met_code(sym), day, 70 if rain >= 0.2 else 10,
                      det.get("wind_speed") or 0, det.get("relative_humidity")))
    now = datetime.datetime.now().astimezone()
    cur = min(slots, key=lambda x: abs((x[0] - now).total_seconds()))
    tomd = (now + datetime.timedelta(days=1)).date()
    td = [x for x in slots if x[0].date() == tomd]
    tom = {}
    if td:
        mid = min(td, key=lambda x: abs(x[0].hour - 13))
        tom = {"code": mid[2], "tmin": min(x[1] for x in td), "tmax": max(x[1] for x in td), "wind": max(x[5] for x in td)}
    hours = _pick_hours([x[:5] for x in slots], now)
    return {"city": loc.get("city", ""), "t": cur[1], "feels": _feels(cur[1], cur[6] or 70, cur[5]),
            "code": cur[2], "wind": cur[5], "day": cur[3], "hours": hours, "tomorrow": tom,
            "pp1": hours[0]["pp"] if hours else 0}


def forecast_wttr(loc):
    j = _get_json("https://wttr.in/%.3f,%.3f?format=j1&lang=ru" % (loc["lat"], loc["lon"]), 8)
    c = (j.get("current_condition") or [{}])[0]
    now = datetime.datetime.now().astimezone()
    slots, days = [], j.get("weather") or []
    for dd in days:
        try:
            base = datetime.datetime.strptime(dd["date"], "%Y-%m-%d").replace(tzinfo=now.tzinfo)
        except (KeyError, ValueError):
            continue
        for hh in dd.get("hourly") or []:
            tm = base + datetime.timedelta(hours=int(hh.get("time", "0")) // 100)
            code = _WWO.get(int(hh.get("weatherCode", 119)), 3)
            slots.append((tm, float(hh.get("tempC", 0)), code, 7 <= tm.hour < 18, int(hh.get("chanceofrain", 0) or 0),
                          float(hh.get("windspeedKmph", 0)) / 3.6))
    tom = {}
    if len(days) > 1:
        d1 = days[1]
        hs = d1.get("hourly") or [{}]
        mid = hs[min(4, len(hs) - 1)]
        tom = {"code": _WWO.get(int(mid.get("weatherCode", 119)), 3), "tmin": float(d1.get("mintempC", 0)),
               "tmax": float(d1.get("maxtempC", 0)),
               "wind": max(float(h.get("windspeedKmph", 0)) for h in hs) / 3.6}
    hours = _pick_hours([x[:5] for x in slots], now)
    return {"city": loc.get("city", ""), "t": float(c.get("temp_C", 0)), "feels": float(c.get("FeelsLikeC", c.get("temp_C", 0))),
            "code": _WWO.get(int(c.get("weatherCode", 119)), 3), "wind": float(c.get("windspeedKmph", 0)) / 3.6,
            "day": 7 <= now.hour < 18, "hours": hours, "tomorrow": tom, "pp1": hours[0]["pp"] if hours else 0}


FORECASTS = (("Open-Meteo", forecast_open_meteo), ("MET Norway", forecast_met), ("wttr.in", forecast_wttr))


# ===================================================================
class WeatherService(QObject):
    """Погода в фоне. data — последний ответ (dict) или None; error — "loc" / "net" или "".
    2.26: место — через Windows (если разрешено в шестерёнке: по Wi-Fi, точно и даже с VPN), иначе по интернет-адресу
    (все сервисы сразу, кто первый ответит). Прогноз — Open-Meteo, запасные — MET Norway и wttr.in.
    diag — что получилось на каждом шаге (видно под «Город» и в журнале)."""
    updated = Signal()
    STALE = 20 * 60                       # саму погоду обновляем не чаще, чем раз в 20 минут
    LOC_AGE = 120                         # место по IP перепроверяем не чаще раза в 2 минуты (смена сети — сразу)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.data = None
        self.error = ""
        self.busy = False
        self.fetched_at = 0.0
        self.loc = None                    # {"city", "lat", "lon", "at", "src"} — где мы
        self.diag = {"loc": "", "fc": "", "loc_err": "", "fc_err": ""}
        self._gen = 0                      # номер запроса: ответ устаревшего запроса не затирает новый
        self._retry = 0                    # после смены сети: сколько раз ещё попробовать, если сеть не поднялась
        self._lock = threading.Lock()
        set_units(self.units())
        try:
            cached = json.loads(settings.value("weather_cache", "") or "null")
            if isinstance(cached, dict) and cached.get("v") == 2 and cached.get("key") == "auto" and \
                    time.time() - float(cached.get("at", 0)) < 3 * 3600:
                self.data = cached
                self.fetched_at = float(cached.get("at", 0))
        except (TypeError, ValueError):
            pass
        self._to_save = None
        self.updated.connect(self._after)          # сигнал из фонового потока приходит сюда уже в основном
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.refresh(relocate=True) if self.wanted() else None)
        self.timer.start(10 * 60 * 1000)
        self._fp = net_fingerprint()
        self.net_timer = QTimer(self)                # сменилась сеть → сразу узнаём место заново
        self.net_timer.timeout.connect(self._net_check)
        self.net_timer.start(5000)

    def _after(self):
        """Основной поток: сохранить ответ; если после смены сети не вышло — повторить через пару секунд."""
        d, self._to_save = self._to_save, None
        if d is not None:
            self._retry = 0
            try:
                self.settings.setValue("weather_cache", json.dumps(d, ensure_ascii=False))
            except Exception:
                pass
        elif self.error and not self.busy and self._retry > 0:
            self._retry -= 1
            QTimer.singleShot(3000, lambda: self.refresh(force=True, win=False))

    def _net_check(self):
        if not self.wanted():
            return
        fp = net_fingerprint()
        if fp != self._fp:
            self._fp = fp
            _log("погода: сменилась сеть — узнаю место заново")
            self._retry = 3
            QTimer.singleShot(1200, lambda: self.refresh(force=True, win=False))   # Windows-место от VPN не зависит

    # ---------- настройки ----------
    def _v(self, k, d):
        v = self.settings.value(k, d)
        return d if v is None else v

    def wanted(self):
        """Погода кому-то нужна: чип в облачках, реплика при запуске или предупреждение о дожде."""
        return _flag(self._v("weather_chip", True), True) or _flag(self._v("weather_start", True), True) or \
            _flag(self._v("weather_rain", False), False)

    def units(self):
        return "f" if self._v("weather_units", "c") == "f" else "c"

    def set_units(self, u):
        self.settings.setValue("weather_units", "f" if u == "f" else "c")
        set_units(u)
        self.updated.emit()                      # всё перерисуется сразу, загружать заново не нужно

    # ---------- загрузка ----------
    def fresh(self):
        return self.data is not None and time.time() - self.fetched_at < self.STALE

    def refresh(self, force=False, relocate=False, max_age=None, win=True):
        """force — заново место и погода; relocate — перепроверить место, если ему больше max_age секунд
        (если место сменилось, погода грузится сразу, даже когда старая ещё свежая).
        2.26.4: место — только по интернет-адресу, само, без настроек (win оставлен для совместимости)."""
        age = self.LOC_AGE if max_age is None else max_age
        need_loc = force or self.loc is None or (relocate and time.time() - self.loc.get("at", 0) >= age)
        if not need_loc and self.fresh():
            return
        if self.busy and not force and not need_loc:
            return
        self._gen += 1
        self.busy = True
        threading.Thread(target=self._run, args=(self._gen, LANG, need_loc, force), daemon=True).start()

    def _locate(self, lang):
        """Место по интернет-адресу (сначала два сервиса, остальные — если те молчат)."""
        x = locate_ip(lang)
        if not x.get("city") and self.loc and _km(self.loc, x) < 30:
            x["city"] = self.loc.get("city", "")
        return x

    def _run(self, gen, lang, relocate, force):
        err = ""
        d = None
        diag = dict(self.diag)
        try:
            loc = self.loc
            if relocate or loc is None:
                try:
                    new = self._locate(lang)
                except Exception as e:
                    diag["loc"], diag["loc_err"] = "", str(e)[:120]
                    raise
                new["at"] = time.time()
                diag["loc"], diag["loc_err"] = new.get("src", ""), ""
                moved = loc is None or _km(loc, new) > 15
                with self._lock:
                    self.loc = new
                if moved:
                    _log("погода: место —", new.get("city") or "?", "(" + new.get("src", "") + ")")
                elif not force and self.data is not None and time.time() - self.fetched_at < self.STALE:
                    if new.get("city") and self.data.get("city") != new.get("city"):
                        self.data = dict(self.data, city=new["city"])
                    return                                     # место то же и погода свежая — ничего не грузим
                loc = new
            errs = []
            for name, fn in FORECASTS:
                try:
                    d = fn(loc)
                    diag["fc"], diag["fc_err"] = name, ""
                    break
                except Exception as e:
                    errs.append(name + ": " + repr(e)[:60])
                    _log("погода: прогноз", name, "—", repr(e)[:120])
            if d is None:
                diag["fc"], diag["fc_err"] = "", "; ".join(errs)[:160]
                raise OSError("прогноз не получен")
            d.update({"at": time.time(), "v": 2, "key": "auto", "src": loc.get("src", ""), "fc": diag["fc"]})
        except Exception as e:                         # нет интернета, сервисы молчат
            _log("погода: не получилось —", repr(e)[:160])
            err = "loc" if diag.get("loc_err") else "net"
        finally:
            with self._lock:
                if gen == self._gen:                   # ответ на устаревший запрос не нужен
                    self.diag = diag
                    if d is not None:
                        self.data, self.error, self.fetched_at = d, "", d["at"]
                        self._to_save = d              # в настройки запишем в основном потоке (см. _after)
                    else:
                        self.error = err
                    self.busy = False
            self.updated.emit()

    def status_line(self):
        """Подпись под «Город»: откуда место, откуда погода и что сломалось — по-человечески."""
        if self.busy:
            return _tr("узнаю, где ты…")
        dg = self.diag
        if self.error == "loc":
            return _tr("не получилось узнать место — сервисы не отвечают")
        if self.error == "net":
            return _tr("место есть, а погода не пришла — сервисы погоды не отвечают")
        city = (self.data or {}).get("city") or (self.loc or {}).get("city") or "—"
        src = (self.loc or {}).get("src", "")
        how = _tr("по Windows") if src == "windows" else _tr("по интернет-адресу")
        at = max(self.fetched_at, float((self.loc or {}).get("at", 0) or 0))
        tail = (" · " + time.strftime("%H:%M", time.localtime(at))) if at > 0 else ""
        return "{c} · {h}{t}".format(c=city, h=how, t=tail)

def _flag(v, d=False):
    if isinstance(v, bool):
        return v
    if v is None:
        return d
    return str(v).lower() in ("1", "true", "yes", "on")


def temp_str(v):
    """Температура (хранится в °C) — в выбранных единицах: «+12°»."""
    try:
        x = float(v)
        if _UNITS[0] == "f":
            x = x * 1.8 + 32
        n = int(round(x))
    except (TypeError, ValueError):
        return "—"
    return ("+" if n > 0 else ("−" if n < 0 else "")) + str(abs(n)) + "°"


def wind_unit(units=None):
    return _tr("миль/ч") if (units or _UNITS[0]) == "f" else _tr("м/с")


def wind_val(v):
    """Ветер (хранится в м/с) — в выбранных единицах, целым числом."""
    try:
        x = float(v or 0)
    except (TypeError, ValueError):
        x = 0.0
    return int(round(x * 2.23694 if _UNITS[0] == "f" else x))


# ===================================================================
# Иконка погоды: рисуется по кусочкам, живёт во времени t (секунды), подстраивается под стиль.
def _pal(st):
    """Цвета деталей иконки под стиль Тимоши."""
    if st == "memory":                     # неон: только контуры со свечением, без заливки
        n = QColor("#8fe9ff")
        return dict(neon=True, sun=n, ray=n, moon=n, star=n, cloud=QColor("#0b1c21"), edge=n, cloud2=QColor("#0b1c21"),
                    rain=n, snow=QColor("#d8f8ff"), bolt=QColor("#cff6ff"), fog=n)
    if st == "chrome":
        return dict(neon=False, sun=QColor("#ffd27a"), ray=QColor("#ff9be1"), moon=QColor("#e3d6ff"), star=QColor("#bff8ff"),
                    cloud=QColor("#eef3ff"), edge=QColor("#8a9ab8"), cloud2=QColor("#c3cfe4"), rain=QColor("#7ff0ff"),
                    snow=QColor("#ffffff"), bolt=QColor("#ffe9a8"), fog=QColor("#c3cfe4"), chrome=True)
    if st == "lagoon":
        return dict(neon=False, sun=QColor("#ffd6a0"), ray=QColor("#ff9fc0"), moon=QColor("#ffd6e4"), star=QColor("#eafcff"),
                    cloud=QColor("#eafcff"), edge=QColor("#5ff3e6"), cloud2=QColor("#b3dde2"), rain=QColor("#5ff3e6"),
                    snow=QColor("#ffffff"), bolt=QColor("#ff8fb1"), fog=QColor("#b3dde2"))
    if st == "aqua":
        return dict(neon=False, sun=QColor("#ffe27a"), ray=QColor("#ffcf4a"), moon=QColor("#fff6c8"), star=QColor("#ffffff"),
                    cloud=QColor("#ffffff"), edge=QColor("#7fc8f0"), cloud2=QColor("#d6efff"), rain=QColor("#bfeaff"),
                    snow=QColor("#ffffff"), bolt=QColor("#ffd84a"), fog=QColor("#d6efff"), gloss=True)
    if st == "maslenitsa":                 # 3.1: лён, золото и красная кромка
        return dict(neon=False, sun=QColor("#f6c14a"), ray=QColor("#d98e1f"), moon=QColor("#f6d27a"), star=QColor("#e9ad3e"),
                    cloud=QColor("#fffaf0"), edge=QColor("#b0182c"), cloud2=QColor("#f4e7cf"), rain=QColor("#c9505c"),
                    snow=QColor("#ffffff"), bolt=QColor("#f4c95d"), fog=QColor("#d9bf93"), folk=True)
    dark = T.dark
    return dict(neon=False, sun=QColor("#ffc65a"), ray=QColor("#ffb347"), moon=QColor("#ffe6a8"),
                star=QColor("#fff2c4" if dark else "#f0c46a"),
                cloud=QColor("#f4f1f7" if dark else "#ffffff"), edge=QColor("#cfc8d8" if dark else "#dcd6e4"),
                cloud2=QColor("#dfdbe8" if dark else "#eef0f6"), rain=QColor("#7fa6d9"), snow=QColor("#ffffff"),
                bolt=QColor("#ffcc3a"), fog=QColor("#c9c3d2"))


def _neon_stroke(p, path, col, w):
    for ww, a in ((w + 5, 0.16), (w + 2.5, 0.32)):
        c = QColor(col); c.setAlphaF(a)
        p.setPen(QPen(c, ww, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
    p.setPen(QPen(col, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)


def _sun(p, c, r, t, pal, s):
    if pal.get("folk"):                    # 3.1: солнышко-оберег с восемью лучами, медленно поворачивается
        p.save()
        g = QRadialGradient(c, r * 2.1)
        gc = QColor(pal["sun"]); gc.setAlphaF(0.32)
        g0 = QColor(pal["sun"]); g0.setAlphaF(0.0)
        g.setColorAt(0.4, gc); g.setColorAt(1, g0)
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g))
        p.drawEllipse(c, r * 2.1, r * 2.1)
        p.translate(c)
        p.rotate(t * 8.0)
        skin.draw_folk_sun(p, QPointF(0, 0), r * 1.75, None, disk=True)
        p.restore()
        return
    p.save()
    if pal["neon"]:
        circ = QPainterPath(); circ.addEllipse(c, r, r)
        p.setBrush(Qt.NoBrush)
        _neon_stroke(p, circ, pal["sun"], max(1.2, s * 0.05))
    else:
        g = QRadialGradient(c, r * 2.0)
        gc = QColor(pal["sun"]); gc.setAlphaF(0.35)
        g0 = QColor(pal["sun"]); g0.setAlphaF(0.0)
        g.setColorAt(0.45, gc); g.setColorAt(1, g0)
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g))
        p.drawEllipse(c, r * 2.0, r * 2.0)
        sg = QRadialGradient(QPointF(c.x() - r * 0.3, c.y() - r * 0.3), r * 1.3)
        sg.setColorAt(0, pal["sun"].lighter(125)); sg.setColorAt(1, pal["sun"])
        p.setBrush(QBrush(sg))
        p.drawEllipse(c, r, r)
    rays = QPainterPath()
    ang0 = t * 12.0                                       # лучи медленно вращаются
    for i in range(8):
        a = math.radians(ang0 + i * 45)
        r1, r2 = r * 1.35, r * (1.62 + 0.06 * math.sin(t * 2.2 + i))
        rays.moveTo(c.x() + math.cos(a) * r1, c.y() + math.sin(a) * r1)
        rays.lineTo(c.x() + math.cos(a) * r2, c.y() + math.sin(a) * r2)
    p.setBrush(Qt.NoBrush)
    if pal["neon"]:
        _neon_stroke(p, rays, pal["ray"], max(1.1, s * 0.045))
    else:
        p.setPen(QPen(pal["ray"], max(1.2, s * 0.05), Qt.SolidLine, Qt.RoundCap))
        p.drawPath(rays)
    p.restore()


def _crescent(c, r, b, rb, n=64):
    """Месяц: часть круга (c, r), не закрытая кругом (b, rb). Точками — так ровно и без булевых операций."""
    outer = []
    for i in range(n):
        a = 2 * math.pi * i / n
        pt = (c.x() + r * math.cos(a), c.y() + r * math.sin(a))
        outer.append((pt, math.hypot(pt[0] - b.x(), pt[1] - b.y()) >= rb))
    k = next((i for i in range(n) if outer[i][1] and not outer[i - 1][1]), 0)    # начало видимой дуги
    arc = []
    for j in range(n):
        pt, vis = outer[(k + j) % n]
        if not vis:
            break
        arc.append(pt)
    a0 = math.atan2(arc[-1][1] - b.y(), arc[-1][0] - b.x())
    a1 = math.atan2(arc[0][1] - b.y(), arc[0][0] - b.x())
    while a1 > a0:
        a1 -= 2 * math.pi
    inner = [(b.x() + rb * math.cos(a0 + (a1 - a0) * j / 24), b.y() + rb * math.sin(a0 + (a1 - a0) * j / 24)) for j in range(25)]
    path = QPainterPath()
    path.moveTo(*arc[0])
    for pt in arc[1:] + inner:
        path.lineTo(*pt)
    path.closeSubpath()
    return path


def _moon(p, c, r, t, pal, s):
    p.save()
    m = _crescent(c, r, QPointF(c.x() + r * 0.55, c.y() - r * 0.35), r * 0.85)
    if pal["neon"]:
        p.setBrush(Qt.NoBrush)
        _neon_stroke(p, m, pal["moon"], max(1.2, s * 0.05))
    else:
        g = QRadialGradient(c, r * 1.8)
        gc = QColor(pal["moon"]); gc.setAlphaF(0.28)
        g0 = QColor(pal["moon"]); g0.setAlphaF(0.0)
        g.setColorAt(0.4, gc); g.setColorAt(1, g0)
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(c, r * 1.8, r * 1.8)
        p.setBrush(pal["moon"]); p.drawPath(m)
    for i, (fx, fy, k) in enumerate(((1.25, -0.9, 0.12), (1.6, 0.25, 0.09), (-1.25, -1.0, 0.08))):
        a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 2.4 + i * 2.1))        # звёзды мерцают
        sc = QColor(pal["star"]); sc.setAlphaF(a)
        p.setPen(Qt.NoPen); p.setBrush(sc)
        p.drawEllipse(QPointF(c.x() + r * fx, c.y() + r * fy), s * k * 0.35, s * k * 0.35)
    p.restore()


def _cloud(p, rect, pal, s, alpha=1.0, back=False):
    path = svg_path(CLOUD, rect.width() / 140, rect.height() / 92, rect.x(), rect.y())
    p.save()
    p.setOpacity(p.opacity() * alpha)
    if pal["neon"]:
        p.setPen(Qt.NoPen); p.setBrush(pal["cloud"]); p.drawPath(path)
        p.setBrush(Qt.NoBrush)
        _neon_stroke(p, path, pal["edge"], max(1.2, s * 0.045))
    else:
        if not back:
            p.setPen(Qt.NoPen)
            sh = QColor(0, 0, 0, 30)
            p.setBrush(sh)
            p.drawPath(path.translated(0, max(1.0, s * 0.03)))
        base = pal["cloud2"] if back else pal["cloud"]
        if pal.get("chrome"):
            g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            g.setColorAt(0, QColor("#ffffff")); g.setColorAt(0.55, base); g.setColorAt(1, pal["cloud2"])
            p.setBrush(QBrush(g))
        else:
            g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            g.setColorAt(0, base.lighter(104)); g.setColorAt(1, base.darker(104))
            p.setBrush(QBrush(g))
        p.setPen(QPen(pal["edge"], max(1.0, s * 0.025)))
        p.drawPath(path)
        if pal.get("gloss") and not back:                 # Аква — гелевый блик
            gl = QLinearGradient(rect.topLeft(), QPointF(rect.x(), rect.center().y()))
            gl.setColorAt(0, QColor(255, 255, 255, 170)); gl.setColorAt(1, QColor(255, 255, 255, 0))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(gl))
            p.drawEllipse(QRectF(rect.x() + rect.width() * 0.28, rect.y() + rect.height() * 0.2,
                                 rect.width() * 0.4, rect.height() * 0.25))
    p.restore()


def _drops(p, area, t, pal, s, n=4, snow=0, kind="rain"):
    """Капли и снежинки падают из-под тучки и тают на лету."""
    p.save()
    p.setClipRect(area.adjusted(-s, 0, s, 0))
    h = area.height()
    for i in range(n):
        ph = (t * (1.25 if kind != "snow" else 0.45) + i / n + (i * 0.37 % 0.2)) % 1.0
        x = area.x() + area.width() * (i + 0.5) / n + (s * 0.04 * math.sin(t * 1.7 + i * 2) if kind == "snow" or i < snow else 0)
        y = area.y() + h * ph
        a = math.sin(ph * math.pi)
        is_snow = kind == "snow" or i < snow
        if is_snow:
            c = QColor(pal["snow"]); c.setAlphaF(a)
            rr = max(1.4, s * 0.035)
            if pal["neon"]:
                p.setPen(QPen(c, 1.2)); p.setBrush(Qt.NoBrush)
            else:
                p.setPen(QPen(QColor(150, 170, 200, int(160 * a)), 0.8)); p.setBrush(c)
            p.drawEllipse(QPointF(x, y), rr, rr)
        else:
            c = QColor(pal["rain"]); c.setAlphaF(a)
            ln = s * (0.09 if kind == "rain" else 0.055)
            p.setPen(QPen(c, max(1.2, s * (0.035 if kind == "rain" else 0.028)), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, y), QPointF(x - ln * 0.25, y + ln))
    p.restore()


def paint_weather_icon(p, r, kind, day=True, t=0.0, st=None, small=False):
    """Иконка в квадрате r. small — для полоски «по часам»: меньше деталей и спокойнее."""
    st = st or skin.name()
    pal = _pal(st)
    s = min(r.width(), r.height())
    c = r.center()
    t = t if skin.motion() > 0 else 0.0
    bob = 0.0 if small else math.sin(t * 1.1) * s * 0.025       # тучка чуть покачивается
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    if kind == "clear":
        (_sun if day else _moon)(p, c, s * 0.24, t, pal, s)
    elif kind in ("partly",):
        (_sun if day else _moon)(p, QPointF(c.x() + s * 0.12, c.y() - s * 0.13), s * 0.19, t, pal, s)
        _cloud(p, QRectF(r.x() + s * 0.06, r.y() + s * 0.34 + bob, s * 0.72, s * 0.47), pal, s)
    elif kind == "fog":
        _cloud(p, QRectF(r.x() + s * 0.14, r.y() + s * 0.16 + bob, s * 0.72, s * 0.46), pal, s, 0.9)
        for i in range(3):
            y = r.y() + s * (0.68 + i * 0.1)
            off = math.sin(t * 0.8 + i) * s * 0.05
            path = QPainterPath()
            path.moveTo(r.x() + s * 0.18 + off, y)
            path.lineTo(r.x() + s * 0.82 + off - i * s * 0.08, y)
            if pal["neon"]:
                _neon_stroke(p, path, pal["fog"], max(1.0, s * 0.03))
            else:
                p.setPen(QPen(pal["fog"], max(1.2, s * 0.04), Qt.SolidLine, Qt.RoundCap))
                p.drawPath(path)
    else:
        cr = QRectF(r.x() + s * 0.12, r.y() + s * 0.12 + bob, s * 0.76, s * 0.5)
        if kind == "cloudy":
            _cloud(p, QRectF(r.x() + s * 0.3, r.y() + s * 0.06 + bob * 0.6, s * 0.6, s * 0.4), pal, s, back=True)
            _cloud(p, QRectF(r.x() + s * 0.08, r.y() + s * 0.3 + bob, s * 0.74, s * 0.48), pal, s)
        else:
            area = QRectF(cr.x() + s * 0.08, cr.bottom() - s * 0.06, cr.width() - s * 0.16, s * 0.36)
            if kind == "storm":
                fl = max(0.0, math.sin(t * 2.3)) ** 14         # молния вспыхивает время от времени
                bolt = QPainterPath()
                bx, by = c.x() + s * 0.02, cr.bottom() - s * 0.04
                bolt.moveTo(bx + s * 0.04, by)
                bolt.lineTo(bx - s * 0.06, by + s * 0.17)
                bolt.lineTo(bx + s * 0.02, by + s * 0.17)
                bolt.lineTo(bx - s * 0.05, by + s * 0.33)
                bolt.lineTo(bx + s * 0.11, by + s * 0.12)
                bolt.lineTo(bx + s * 0.03, by + s * 0.12)
                bolt.lineTo(bx + s * 0.1, by)
                bolt.closeSubpath()
                bc = QColor(pal["bolt"]); bc.setAlphaF(0.55 + 0.45 * fl)
                if pal["neon"]:
                    p.setBrush(Qt.NoBrush); _neon_stroke(p, bolt, bc, max(1.1, s * 0.035))
                else:
                    p.setPen(Qt.NoPen); p.setBrush(bc); p.drawPath(bolt)
                _drops(p, area, t, pal, s, n=3)
            else:
                n = 3 if small else (4 if kind != "drizzle" else 5)
                _drops(p, area, t, pal, s, n=n, snow=(n // 2 if kind == "sleet" else 0),
                       kind="snow" if kind == "snow" else ("drizzle" if kind == "drizzle" else "rain"))
            _cloud(p, cr, pal, s)
    p.restore()


# ===================================================================
# Что скажет Тимоша
def phrase_start(d, units):
    """Вторая реплика при запуске (после «соскучился»)."""
    k = kind_of(d.get("code"))
    t = temp_str(d.get("t"))
    city = d.get("city") or ""
    where = (_tr(" в городе {c}").format(c=city) if city and LANG != "ru" else "")
    desc = desc_of(d.get("code")).lower()
    base = _tr("Кстати, на улице {t} и {d}").format(t=t, d=desc) + where
    return base + " — " + phrase_tip(d, units)


def phrase_tip(d, units):
    k = kind_of(d.get("code"))
    try:
        tc = float(d.get("t"))                     # всегда °C (см. set_units)
    except (TypeError, ValueError):
        tc = 10.0
    if k in ("rain", "drizzle", "storm"):
        return random.choice([_tr("зонтик не забудь!"), _tr("лапки не промочи!"), _tr("хороший день, чтобы посидеть со мной дома")])
    if k in ("snow", "sleet"):
        return random.choice([_tr("оденься потеплее!"), _tr("шарф не забудь!"), _tr("я бы лёг на батарею")])
    if tc <= -10:
        return _tr("очень холодно, береги нос и лапки!")
    if tc <= 3:
        return _tr("оденься потеплее!")
    if tc >= 28:
        return _tr("жарко! Пей водичку")
    if k == "clear":
        return random.choice([_tr("отличная погода, чтобы погулять!"), _tr("солнышко! Я бы погрелся на подоконнике")])
    return random.choice([_tr("хорошего дня!"), _tr("я буду тут, если что")])


def phrase_window(d, units):
    """Короткая реплика рядом с окном погоды."""
    tip = phrase_tip(d, units)
    return tip[:1].upper() + tip[1:]


# ===================================================================
class WeatherPanel(ui.Pinnable, Card):
    """Окно погоды над Тимошей. Внешний вид — из текущего стиля (фон, цвета, шрифты)."""
    CW = 470
    H_MAIN = 336
    PIN_PASS = ("box",)             # сквозь подложку настроек тоже можно тянуть окно
    H_SET = 140                     # шестерёнка: город (по интернет-адресу) + «Обновить», советы, дождь, единицы
    RESERVED_CARD_H = H_MAIN + H_SET

    def __init__(self, cat):
        super().__init__(self.CW, self.H_MAIN)
        self.cat = cat
        self.pin_setup("pin_weather", True)
        self.svc = cat.weather
        self.open_set = False
        self.t0 = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.b_close = IconButton("close", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.float_out)
        self.b_gear = IconButton("gear", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=16, stroke=2.0)
        self.b_gear.setToolTip(_tr("Настройки погоды"))
        self.b_gear.clicked.connect(self.toggle_settings)
        self.retry = PillButton(_tr("Повторить"), "enter", primary=True, parent=self)
        self.retry.setFixedSize(130, 36)
        self.retry.clicked.connect(lambda: self.svc.refresh(force=True))
        self.retry.hide()
        # --- настройки (шестерёнка) ---
        self.box = QWidget(self)
        self.box.setStyleSheet("background:transparent;")
        self.box.hide()
        self.tips = Toggle(_flag(cat.settings.value("weather_tips", True), True), self.box)
        self.tips.toggled.connect(lambda on: cat.settings.setValue("weather_tips", bool(on)))
        self.rain = Toggle(_flag(cat.settings.value("weather_rain", False), False), self.box)
        self.rain.toggled.connect(lambda on: cat.settings.setValue("weather_rain", bool(on)))
        self.units = Segmented(["°C · " + _tr("м/с"), "°F · " + _tr("миль/ч")], 1 if self.svc.units() == "f" else 0, self.box)
        self.units.changed.connect(self._units)
        self.f_big = ui.dfont(58, QFont.Bold)
        self.f_desc = font(15, QFont.DemiBold)
        self.f_sub = font(12)
        self.f_hr = font(12, QFont.DemiBold)
        self.f_hrt = font(14, QFont.Bold)
        self.f_row = font(14)
        self.f_hint = font(11)
        self.svc.updated.connect(self._data)
        self.crv = skin.Reveal(self, radius=170)    # 2.25.1: мягкое свечение за курсором, как в других окнах
        self.setMouseTracking(True)

    # ---------- открыть / закрыть ----------
    def open_over(self, cat):
        self.open_set = False
        self.box.hide()
        self._layout(False)
        self.svc.refresh(relocate=True)          # 2.25.1: место перепроверяется при каждом открытии
        self.t0 = time.time()
        self.timer.start(50 if skin.motion() >= 1 else 80)       # 2.26.1: 20 кадров/с хватает для плавных иконок
        super().open_over(cat)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()

    def _pn_dismiss_on_outside(self):
        return not self.free

    def _pn_content_contains(self, pt):
        return self.card.contains(self.mapFromGlobal(pt))

    def dismiss_on_desktop_click(self, pressed_at):
        if (self._pn_dismiss_on_outside() and self.isVisible() and not self.closing and pressed_at >= self._pn_shown
                and not self._pn_inside_mine(QCursor.pos())):
            self._pn_close_outside()

    def _data(self):
        if self.isVisible():
            self.retry.setVisible(self.svc.data is None and not self.svc.busy and bool(self.svc.error))
            self.update()

    def mouseMoveEvent(self, e):
        self.crv.move(e.position())
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self.crv.leave()
        super().leaveEvent(e)

    def _set_h(self):
        return self.H_SET

    def toggle_settings(self):
        self.open_set = not self.open_set
        self._layout(self.open_set, animate=True)

    def _units(self, i):
        self.svc.set_units("f" if i == 1 else "c")               # без загрузки: всё перерисуется сразу

    # ---------- раскладка ----------
    def _layout(self, with_set, animate=False):
        h = self.H_MAIN + (self._set_h() if with_set else 0)
        if not with_set:
            self.box.hide()
        ui.smooth_card_h(self, self.CW, h, ms=260 if animate else 0, step=self._place_controls)
        self._place_controls()

    def _place_controls(self):
        c = self.card
        self.b_close.move(int(c.right() - 42), int(c.y() + 14))
        self.b_gear.move(int(c.right() - 78), int(c.y() + 14))
        self.retry.move(int(c.center().x() - 65), int(c.y() + 190))
        self.retry.setVisible(self.svc.data is None and not self.svc.busy and bool(self.svc.error))
        y = c.y() + self.H_MAIN - 4
        self.box.setGeometry(int(c.x() + 20), int(y), int(c.width() - 40), self._set_h() - 8)
        self.box.setVisible(self.open_set and c.height() >= self.H_MAIN + self._set_h())
        bw = self.box.width()
        oy = 10                                          # 2.26.4: город и место — сами, без настроек
        self.tips.move(bw - 46, oy + 8)
        self.rain.move(bw - 46, oy + 50)
        self.units.move(bw - self.units.width(), oy + 92 - 2)
        self._rows_y = (oy, oy + 42, oy + 84)

    # ---------- рисование ----------
    def paint_content(self, p):
        c = self.card
        st = skin.name()
        now = time.time()
        t = now - self.t0
        d = self.svc.data
        p.setRenderHint(QPainter.Antialiasing)
        cpath = QPainterPath()
        rad = 12 if st == "memory" else 26                 # как у самой карточки (Card.paintEvent)
        cpath.addRoundedRect(c, rad, rad)
        self.crv.paint(p, cpath, T.accent, 0.35)
        # место
        city = (d or {}).get("city") or (_tr("Погода") if d is None else "")
        p.setFont(font(13, QFont.DemiBold))
        p.setPen(ui.MUTED)
        place = (city + " · " if city else "") + (_tr("обновляю…") if self.svc.busy else _tr("сейчас"))
        p.drawText(QRectF(c.x() + 24, c.y() + 14, c.width() - 140, 28), Qt.AlignVCenter,
                   QFontMetrics(p.font()).elidedText(place, Qt.ElideRight, int(c.width() - 150)))
        if d is None:
            p.setFont(self.f_desc)
            p.setPen(ui.INK)
            msg = _tr("Узнаю погоду…") if self.svc.busy or not self.svc.error else \
                (_tr("Такой город не нашёлся — проверь название в шестерёнке") if self.svc.error == "city"
                 else _tr("Не получилось узнать погоду — проверь интернет"))
            p.drawText(QRectF(c.x() + 30, c.y() + 90, c.width() - 60, 80), Qt.AlignCenter | Qt.TextWordWrap, msg)
            paint_weather_icon(p, QRectF(c.center().x() - 34, c.y() + 46, 68, 50), "cloudy", True, t, st)
            self._paint_settings(p)
            return
        kind = kind_of(d.get("code"))
        # большая иконка
        ir = QRectF(c.x() + 20, c.y() + 50, 132, 112)
        paint_weather_icon(p, ir, kind, d.get("day", True), t, st)
        # температура и описание
        x0 = ir.right() + 14
        p.setFont(self.f_big)
        p.setPen(ui.INK)
        p.drawText(QRectF(x0, c.y() + 46, c.right() - x0 - 20, 70), Qt.AlignLeft | Qt.AlignVCenter, temp_str(d.get("t")))
        p.setFont(self.f_desc)
        p.setPen(ui.TEXT)
        # 2.26.4: описание — своей строкой, «ощущается» и ветер — второй (раньше «ощущается» не влезало)
        avail = int(c.right() - x0 - 18)
        p.drawText(QRectF(x0, c.y() + 116, c.right() - x0 - 18, 22), Qt.AlignVCenter,
                   QFontMetrics(self.f_desc).elidedText(desc_of(d.get("code")), Qt.ElideRight, avail))
        p.setFont(self.f_sub)
        p.setPen(ui.MUTED)
        sub = _tr("ветер {w} {u}").format(w=wind_val(d.get("wind")), u=wind_unit())
        if d.get("feels") is not None:
            sub = _tr("ощущается {t}").format(t=temp_str(d.get("feels"))) + " · " + sub
        p.drawText(QRectF(x0, c.y() + 138, c.right() - x0 - 18, 20), Qt.AlignVCenter,
                   QFontMetrics(self.f_sub).elidedText(sub, Qt.ElideRight, avail))
        # по часам
        hours = d.get("hours") or []
        cells = [{"h": _tr("Сейчас"), "t": d.get("t"), "code": d.get("code"), "day": d.get("day", True)}] + hours[:6]
        n = len(cells)
        y0 = c.y() + 176
        cw = (c.width() - 32) / max(1, n)
        for i, h in enumerate(cells):
            cr = QRectF(c.x() + 16 + i * cw + 2, y0, cw - 4, 92)
            if i == 0:
                self._now_box(p, cr, st)
            p.setFont(self.f_hr)
            p.setPen(ui.MUTED if i else ui.INK)
            p.drawText(QRectF(cr.x(), cr.y() + 6, cr.width(), 18), Qt.AlignCenter, h["h"])
            paint_weather_icon(p, QRectF(cr.center().x() - 17, cr.y() + 27, 34, 34), kind_of(h["code"]), h.get("day", True),
                               t + i * 0.37, st, small=True)
            p.setFont(self.f_hrt)
            p.setPen(ui.INK)
            p.drawText(QRectF(cr.x(), cr.y() + 64, cr.width(), 22), Qt.AlignCenter, temp_str(h.get("t")))
        # завтра
        tom = d.get("tomorrow") or {}
        if tom:
            br = QRectF(c.x() + 16, c.y() + 278, c.width() - 32, 42)
            self._soft_box(p, br, st)
            p.setFont(font(13, QFont.DemiBold))
            p.setPen(ui.TEXT)
            txt = _tr("Завтра: {d} · {a}…{b} · ветер до {w} {u}").format(
                d=desc_of(tom.get("code")).lower(), a=temp_str(tom.get("tmin")), b=temp_str(tom.get("tmax")),
                w=wind_val(tom.get("wind")), u=wind_unit())
            p.drawText(br.adjusted(14, 0, -14, 0), Qt.AlignVCenter,
                       QFontMetrics(p.font()).elidedText(txt, Qt.ElideRight, int(br.width() - 28)))
        self._paint_settings(p)

    def _now_box(self, p, r, st):
        path = QPainterPath()
        rad = 6 if st == "memory" else 16
        path.addRoundedRect(r, rad, rad)
        if st == "memory":
            p.setBrush(QColor(143, 233, 255, 18))
            for w, a in ((5, 40), (2.4, 90)):
                p.setPen(QPen(QColor(143, 233, 255, a), w))
                p.drawPath(path)
            p.setPen(QPen(QColor("#8fe9ff"), 1.3))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        elif st == "maslenitsa":              # 3.1: льняная плашка с красной кромкой и вышитой каймой
            p.setPen(QPen(QColor(176, 24, 44, 150), 1.2))
            p.setBrush(QColor(255, 250, 240, 200))
            p.drawPath(path)
        else:
            bg = QColor(T.accent_soft)
            if skin.styled():
                bg = QColor(255, 255, 255, 34 if st != "aqua" else 70)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawPath(path)

    def _soft_box(self, p, r, st):
        path = QPainterPath()
        rad = 6 if st == "memory" else 16
        path.addRoundedRect(r, rad, rad)
        if st == "memory":
            p.setPen(QPen(QColor(143, 233, 255, 110), 1.2))
            p.setBrush(QColor(143, 233, 255, 14))
        elif st == "maslenitsa":
            p.setPen(QPen(QColor(216, 154, 43, 150), 1.2))
            p.setBrush(QColor(255, 247, 228, 190))
        elif skin.styled():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 30 if st != "aqua" else 60))
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(T.accent_soft)
        p.drawPath(path)

    def _paint_settings(self, p):
        if not self.open_set or not self.box.isVisible():
            return
        c = self.card
        bx = self.box.geometry()
        p.setPen(QPen(T.line, 1))
        p.drawLine(QPointF(c.x() + 20, bx.y() - 2), QPointF(c.right() - 20, bx.y() - 2))
        labels = ((_tr("Советы Тимоши"), _tr("«возьми зонтик», «оденься теплее»")),
                  (_tr("Предупреждать о дожде"), _tr("за час до дождя, облачком")),
                  (_tr("Единицы"), ""))
        for (lab, hint), yy in zip(labels, self._rows_y):
            y = bx.y() + yy
            p.setFont(self.f_row)
            p.setPen(ui.TEXT)
            p.drawText(QRectF(bx.x(), y, 220, 20 if hint else 30), Qt.AlignVCenter, lab)
            if hint:
                p.setFont(self.f_hint)
                p.setPen(T.hint)
                lines = hint if isinstance(hint, tuple) else (hint,)
                room = 250
                for i, ln in enumerate(lines):
                    p.drawText(QRectF(bx.x(), y + 18 + i * 15, 280, 16), Qt.AlignVCenter,
                               QFontMetrics(self.f_hint).elidedText(ln, Qt.ElideRight, room))


# ===================================================================
def paint_chip(p, r, d, t, k=0.0, alpha=1.0):
    """Облачко-чип с погодой в «древе возможностей»: иконка, температура и город."""
    st = skin.name()
    if d is None:
        return
    path = QPainterPath()
    path.addRoundedRect(r, r.height() / 2, r.height() / 2)
    glow_c = QColor(skin.REVEAL.get(st, (None, None))[0] or ui.hexc(ui.PINK))
    p.save()
    p.setOpacity(alpha)
    if k > 0.01:
        for w, a in ((14, 0.10), (8, 0.16), (3.5, 0.24)):
            gc = QColor(glow_c); gc.setAlphaF(a * k)
            p.setPen(QPen(gc, w)); p.setBrush(Qt.NoBrush)
            p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(80, 70, 90, 30))
    p.drawPath(path.translated(0, 2))
    fill = skin.cloud_fill(r)
    p.setBrush(fill if fill is not None else ui.CREAM)
    edge = QColor(skin.cloud_edge() or ui.EDGE)
    if k > 0.01:
        acc = QColor(glow_c if skin.styled() else ui.PINK)
        edge = QColor(int(edge.red() + (acc.red() - edge.red()) * k), int(edge.green() + (acc.green() - edge.green()) * k),
                      int(edge.blue() + (acc.blue() - edge.blue()) * k))
    p.setPen(QPen(edge, 1.4 + 0.8 * k))
    p.drawPath(path)
    skin.cloud_gloss(p, path, r, 1.0)
    ir = QRectF(r.x() + 8, r.y() + (r.height() - 30) / 2, 34, 30)
    paint_weather_icon(p, ir, kind_of(d.get("code")), d.get("day", True), t, st, small=True)
    f = font(15, QFont.Bold)
    p.setFont(f)
    p.setPen(QColor(T.cloud_icon))
    tt = temp_str(d.get("t"))
    tw = QFontMetrics(f).horizontalAdvance(tt)
    p.drawText(QRectF(ir.right() + 4, r.y(), tw + 4, r.height()), Qt.AlignVCenter, tt)
    city = d.get("city") or ""
    if city:
        fc = font(11, QFont.DemiBold)
        p.setFont(fc)
        cc = QColor(T.cloud_icon); cc.setAlphaF(0.7)
        p.setPen(cc)
        p.drawText(QRectF(ir.right() + 10 + tw, r.y(), r.right() - ir.right() - tw - 16, r.height()), Qt.AlignVCenter,
                   QFontMetrics(fc).elidedText(city, Qt.ElideRight, int(r.right() - ir.right() - tw - 16)))
    p.restore()


def chip_width(d):
    if d is None:
        return 0
    tw = QFontMetrics(font(15, QFont.Bold)).horizontalAdvance(temp_str(d.get("t")))
    city = d.get("city") or ""
    cw = min(110, QFontMetrics(font(11, QFont.DemiBold)).horizontalAdvance(city)) if city else 0
    return int(8 + 34 + 4 + tw + (10 + cw if city else 0) + 16)
