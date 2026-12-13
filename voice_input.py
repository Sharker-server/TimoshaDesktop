"""Optional speech recognition for the full edition."""
import os
import threading
import numpy as np
import audio
from audio import RATE, sd
from i18n import _tr
import io, json, queue, urllib.request, urllib.parse

GOOGLE_URL = ("https://www.google.com/speech-api/v2/recognize?client=chromium&lang={lang}"
              "&key={key}&pFilter=0")


def _speech_key():
    key = os.getenv("TIMOSHA_GOOGLE_SPEECH_API_KEY", "").strip()
    if key or os.name != "nt":
        return key
    import ctypes as ct
    from ctypes import wintypes as wt

    class Credential(ct.Structure):
        # CREDENTIALW through CredentialBlob; Windows owns the buffer.
        _fields_ = [("flags", wt.DWORD), ("type", wt.DWORD),
                    ("target", wt.LPWSTR), ("comment", wt.LPWSTR),
                    ("written", wt.FILETIME), ("size", wt.DWORD), ("blob", ct.c_void_p)]

    api = ct.WinDLL("Advapi32")
    ptr = ct.POINTER(Credential)()
    api.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.POINTER(type(ptr))]
    api.CredReadW.restype = wt.BOOL
    api.CredFree.argtypes = [ct.c_void_p]
    api.CredFree.restype = None
    if not api.CredReadW("TimoshaDesktop/GoogleSpeech", 1, 0, ct.byref(ptr)):
        return ""
    try:
        record = ptr.contents
        if not record.blob or not record.size:
            return ""
        return ct.string_at(record.blob, record.size).decode("utf-16-le").rstrip("\0").strip()
    except UnicodeError:
        return ""
    finally:
        api.CredFree(ptr)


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
    key = _speech_key()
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
        if not _speech_key():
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
            with sd.InputStream(channels=1, samplerate=RATE, blocksize=800, dtype="int16", device=audio.DEVICE,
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
