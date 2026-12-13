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
import collections, threading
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
