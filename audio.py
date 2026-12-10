# -*- coding: utf-8 -*-
"""
Микрофон: громкость (для рта) и распознавание смеха.

Как узнаём смех: «ха-ха-ха» — это серия коротких громких всплесков,
идущих очень ровно, примерно 3–7 раз в секунду. Обычная речь тоже
состоит из слогов, но они идут неровно. Поэтому смотрим на огибающую
громкости за последние ~1.5 секунды и проверяем:
  1) было ли хотя бы 3 отдельных всплеска,
  2) повторяются ли они периодично (автокорреляция огибающей),
  3) достаточно ли громко и есть ли «провалы» между всплесками.
"""
import collections, os, threading
from i18n import _tr
import numpy as np

try:
    import sounddevice as sd
except Exception:
    sd = None

RATE = 16000
DEVICE = None                  # выбранный микрофон (номер устройства sounddevice); None — как в Windows


def input_devices():
    """Микрофоны, которые видит Windows: [(номер, название)] — без дублей из разных звуковых систем."""
    if sd is None:
        return []
    try:
        devs = sd.query_devices()
        try:
            api = sd.query_devices(kind="input")["hostapi"]
        except Exception:
            api = None
        out, seen = [], set()
        for i, d in enumerate(devs):
            if d.get("max_input_channels", 0) <= 0 or (api is not None and d.get("hostapi") != api):
                continue
            name = str(d.get("name", "")).strip()
            low = name.lower()
            if not name or low in seen or "переназначение" in low or "sound mapper" in low or "primary" in low:
                continue
            seen.add(low)
            out.append((i, name))
        return out
    except Exception:
        return []


def find_device(name):
    """Номер микрофона по сохранённому названию (номера между запусками могут меняться)."""
    if not name:
        return None
    for i, n in input_devices():
        if n == name:
            return i
    return None
BLOCK = 256                    # 16 мс на кадр → 62.5 кадра в секунду
FPS = RATE / BLOCK
WINDOW = int(FPS * 1.5)        # анализируем последние 1.5 секунды


def _bursts(e, hi):
    """Всплески громкости с гистерезисом: [(начало, конец), ...] в кадрах."""
    on_t, off_t = hi * 0.5, hi * 0.28
    out, start = [], None
    for i, v in enumerate(e):
        if start is None and v > on_t:
            start = i
        elif start is not None and v < off_t:
            out.append((start, i))
            start = None
    return out


def laugh_score(env, floor):
    """env — огибающая громкости (RMS по кадрам), floor — порог «тишины».
    Возвращает 0..1: насколько это похоже на смех."""
    e = np.asarray(env, dtype=np.float32)
    if len(e) < WINDOW:
        return 0.0
    hi = float(np.percentile(e, 95))
    if hi < floor * 1.5:
        return 0.0
    b = _bursts(e, hi)
    if len(b) < 4:
        return 0.0
    starts = np.array([s for s, _ in b], dtype=np.float32)
    lens = np.array([f - s for s, f in b], dtype=np.float32) / FPS
    gaps = np.diff(starts) / FPS
    best = 0.0
    # ищем серию из >=3 интервалов подряд: ровный ритм 2.8..8 «ха» в секунду
    for i in range(len(gaps) - 2):
        for j in range(i + 3, len(gaps) + 1):
            g = gaps[i:j]
            if g.min() < 0.12 or g.max() > 0.36:
                break
            cv = float(g.std() / g.mean())
            if cv > 0.22:
                continue
            seg_lens = lens[i:j + 1]
            duty = float(seg_lens.mean() / g.mean())          # «ха» короче паузы между ними
            if duty > 0.75:
                continue
            # провалы: между всплесками почти тишина
            lo = []
            for k in range(i, j):
                a_, b_ = b[k][1], b[k + 1][0]
                if b_ > a_:
                    lo.append(float(e[a_:b_].min()))
            if not lo or max(lo) > hi * 0.3:
                continue
            n = j - i
            score = min(1.0, 0.45 + 0.15 * (n - 3)) * (1 - cv * 2)
            best = max(best, score)
    return best


class Mic:
    """Слушает микрофон: level — текущая громкость, laugh() — насколько похоже на смех.
    Микрофон можно выключить — тогда поток закрывается и Windows перестаёт показывать значок микрофона."""

    def __init__(self, enabled=True):
        self.level = 0.0
        self.ok = False            # микрофон есть и сейчас слушается
        self.available = sd is not None
        self.stream = None
        self.env = collections.deque(maxlen=WINDOW)
        self.lock = threading.Lock()
        if enabled:
            self.set_enabled(True)

    def set_enabled(self, on):
        if on and self.stream is None and sd is not None:
            try:
                self.stream = sd.InputStream(channels=1, samplerate=RATE, blocksize=BLOCK, callback=self._cb,
                                             device=DEVICE)
                self.stream.start()
                self.ok = True
            except Exception as e:
                self.stream = None
                self.ok = False
                print("Микрофон недоступен:", e)
        elif not on and self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
            self.ok = False
        if not self.ok:
            self.level = 0.0
            with self.lock:
                self.env.clear()

    def set_device(self, index):
        """Сменить микрофон на ходу."""
        global DEVICE
        DEVICE = index
        if self.stream is not None:
            self.set_enabled(False)
            self.set_enabled(True)

    def _cb(self, indata, frames, t, status):
        rms = float(np.sqrt(np.mean(indata.astype("float32") ** 2)))
        self.level = rms
        with self.lock:
            self.env.append(rms)

    def laugh(self, floor):
        with self.lock:
            env = list(self.env)
        return laugh_score(env, floor)


# ===================================================================
#   Голосовой запрос для строки поиска
# ===================================================================
import io, json, queue, urllib.request, urllib.parse

GOOGLE_URL = ("https://www.google.com/speech-api/v2/recognize?client=chromium&lang={lang}"
              "&key={key}&pFilter=0")


def _flac_or_l16(pcm):
    """Звук для распознавания: FLAC (через soundfile), иначе «сырой» 16-битный звук."""
    try:
        import soundfile as sf
        buf = io.BytesIO()
        sf.write(buf, pcm, RATE, format="FLAC", subtype="PCM_16")
        return buf.getvalue(), "audio/x-flac; rate=%d" % RATE
    except Exception:
        return pcm.astype(">i2").tobytes(), "audio/l16; rate=%d" % RATE


def recognize_google(pcm, lang="ru-RU", timeout=12):
    key = os.getenv("TIMOSHA_GOOGLE_SPEECH_API_KEY", "").strip()
    if not key:
        raise RuntimeError(_tr("Для распознавания речи нужен ключ Google Speech"))
    data, ctype = _flac_or_l16(pcm)
    req = urllib.request.Request(GOOGLE_URL.format(lang=urllib.parse.quote(lang, safe=""),
                                                   key=urllib.parse.quote(key, safe="")), data=data,
                                 headers={"Content-Type": ctype, "User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace")
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        for r in d.get("result", []):
            alts = r.get("alternative", [])
            if alts and alts[0].get("transcript"):
                return alts[0]["transcript"].strip()
    return ""


class SpeechEnd:
    """Понимает, когда человек начал и закончил говорить (по громкости)."""
    SILENCE_AFTER = 1.1      # столько секунд тишины после речи — конец фразы
    NO_SPEECH = 6.0          # если за это время ничего не сказали — сдаёмся
    MAX_LEN = 12.0

    def __init__(self):
        self.t = 0.0
        self.floor = None
        self.calib = []
        self.speech = 0.0
        self.quiet = 0.0
        self.heard = False

    def feed(self, rms, dt):
        """Возвращает None — слушаем дальше, 'done' — фраза закончилась, 'nothing' — тишина."""
        self.t += dt
        if self.t < 0.25:                    # первые доли секунды — меряем шум комнаты
            self.calib.append(rms)
            return None
        if self.floor is None:
            self.floor = float(np.median(self.calib)) if self.calib else 0.003
        thr = max(0.012, self.floor * 3.0)
        if rms > thr:
            self.speech += dt
            self.quiet = 0.0
            if self.speech > 0.15:
                self.heard = True
        else:
            self.quiet += dt
            if not self.heard:
                self.speech = 0.0
        if self.heard and self.quiet >= self.SILENCE_AFTER:
            return "done"
        if not self.heard and self.t >= self.NO_SPEECH:
            return "nothing"
        if self.t >= self.MAX_LEN:
            return "done" if self.heard else "nothing"
        return None


class VoiceQuery:
    """Записывает фразу с микрофона и распознаёт её в фоне.
    state: idle → listening → recognizing → done / error"""

    def __init__(self, lang="ru-RU"):
        self.lang = lang
        self.state = "idle"
        self.text = ""
        self.error = ""
        self.level = 0.0
        self._stop = False

    def start(self):
        if self.state in ("listening", "recognizing"):
            return
        if not os.getenv("TIMOSHA_GOOGLE_SPEECH_API_KEY", "").strip():
            self.state, self.text, self.error, self.level = "error", "", _tr("Для распознавания речи нужен ключ Google Speech"), 0.0
            return
        self.state, self.text, self.error, self.level, self._stop = "listening", "", "", 0.0, False
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        """Досрочно закончить запись (второе нажатие на микрофон)."""
        self._stop = True

    def cancel(self):
        self._stop = True
        self.state = "idle"

    def _run(self):
        if sd is None:
            self.state, self.error = "error", _tr("нет библиотеки для микрофона")
            return
        q = queue.Queue()
        frames = []
        det = SpeechEnd()
        try:
            with sd.InputStream(channels=1, samplerate=RATE, blocksize=800, dtype="int16", device=DEVICE,
                                callback=lambda d, f, t, s: q.put(d.copy())):
                result = None
                while result is None:
                    try:
                        block = q.get(timeout=1.0)
                    except queue.Empty:
                        continue
                    frames.append(block[:, 0])
                    rms = float(np.sqrt(np.mean((block.astype(np.float32) / 32768.0) ** 2)))
                    self.level = min(1.0, rms * 12)
                    result = det.feed(rms, len(block) / RATE)
                    if self._stop:
                        result = "done" if det.heard or det.t > 0.6 else "nothing"
        except Exception as e:
            self.state, self.error = "error", _tr("микрофон недоступен: %s") % e
            return
        self.level = 0.0
        if self.state == "idle":                 # отменили
            return
        if result == "nothing":
            self.state, self.error = "error", _tr("Ничего не услышал — попробуй ещё раз")
            return
        self.state = "recognizing"
        try:
            lang = self.lang() if callable(self.lang) else self.lang
            text = recognize_google(np.concatenate(frames), lang)
        except Exception:
            self.state, self.error = "error", _tr("Не получилось распознать речь. Проверь интернет и настройки голосового поиска")
            return
        if self.state == "idle":
            return
        if not text:
            self.state, self.error = "error", _tr("Не расслышал — попробуй ещё раз")
            return
        self.text, self.state = text, "done"
