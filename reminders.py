# -*- coding: utf-8 -*-
"""
Напоминалки Тимоши.

 • Reminders — список напоминаний (хранится в настройках, переживает перезапуск);
 • parse_phrase() — понимает фразы вроде
       «напомни через 20 минут выключить чайник»
       «через полчаса позвонить маме»
       «напомни в 18:30 забрать посылку», «завтра в 9 утра — стоматолог»
   и возвращает (что напомнить, когда — время в секундах эпохи).
"""
import json, re, time, uuid
from datetime import datetime, timedelta
from i18n import _tr

WORDS = {
    "одну": 1, "одна": 1, "один": 1, "минуту": 1, "две": 2, "два": 2, "пару": 2, "три": 3, "четыре": 4,
    "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10, "пятнадцать": 15,
    "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50, "полтора": 1.5, "полторы": 1.5,
}
_NUM = r"(\d+(?:[.,]\d+)?|" + "|".join(WORDS) + r")"
_UNIT = r"(сек\w*|с\b|мин\w*|м\b|час\w*|ч\b)"

TRIGGER = re.compile(r"^\s*(?:тимоша[,!]?\s*)?(?:пожалуйста\s+)?(?:напомни(?:те)?|напоминание|поставь\s+напоминание)"
                     r"(?:\s+мне)?(?:\s+пожалуйста)?[\s,:—-]*", re.I)
FILLER = re.compile(r"^\s*(?:[,:—-]\s*)*(?:о\s+том\s*,?\s*что(?:бы)?|что(?:бы)?)?\s+", re.I)


def _num(s):
    s = s.lower().replace(",", ".")
    if s in WORDS:
        return WORDS[s]
    try:
        return float(s)
    except ValueError:
        return None


def _unit_sec(u):
    u = u.lower()
    if u.startswith("с"):
        return 1
    if u.startswith("ч"):
        return 3600
    return 60


def _clean_text(t):
    t = TRIGGER.sub("", t)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,.;:—-")
    t = FILLER.sub("", " " + t).strip(" ,.;:—-") if t else t
    t = EN_TRIGGER.sub("", t).strip(" ,.;:—-") if t else t
    t = re.sub(r"^(?:to|that)\s+", "", t, flags=re.I) if t else t
    if not t:
        return _tr("Напоминание")
    return t[0].upper() + t[1:]


EN_TRIGGER = re.compile(r"^\s*(?:timosha[,!]?\s*)?(?:please\s+)?(?:remind(?:\s+me)?|set\s+a\s+reminder)(?:\s+please)?[\s,:—-]*",
                        re.I)
EN_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15,
            "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}


def _parse_en(text, low, now):
    """English: «in 20 minutes …», «in half an hour», «in an hour», «at 6:30 pm», «tomorrow at 9 am»."""
    m = re.search(r"\bin\s+(half\s+an\s+hour|an\s+hour|a\s+minute)\b", low)
    if m:
        sec = {"half an hour": 1800, "an hour": 3600, "a minute": 60}[re.sub(r"\s+", " ", m.group(1))]
        return m.span(), now + sec
    num = r"(\d+(?:[.,]\d+)?|" + "|".join(EN_WORDS) + r")"
    unit = r"(sec\w*|s\b|min\w*|m\b|hour\w*|hr\w*|h\b)"
    m = re.search(r"\bin\s+" + num + r"\s*" + unit, low)
    if m:
        n = EN_WORDS.get(m.group(1))
        if n is None:
            n = float(m.group(1).replace(",", "."))
        u = m.group(2)
        sec = n * (1 if u.startswith("s") else 3600 if u.startswith("h") else 60)
        if sec > 0:
            return m.span(), now + sec
    m = re.search(r"(tomorrow\s+|today\s+)?at\s+(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?(?=\s|$|[,.!?])", low)
    if m and (m.group(3) or m.group(4) or m.group(1)):
        h, mi = int(m.group(2)), int(m.group(3) or 0)
        ap = (m.group(4) or "").replace(".", "")
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        if h <= 23 and mi <= 59:
            t = datetime.fromtimestamp(now).replace(hour=h, minute=mi, second=0, microsecond=0)
            if (m.group(1) or "").strip() == "tomorrow" or t.timestamp() <= now + 5:
                t += timedelta(days=1)
            return m.span(), t.timestamp()
    return None, None


def parse_phrase(text, now=None):
    """(текст, когда) или None, если во фразе нет времени."""
    if not isinstance(text, str) or not text.strip():
        return None
    now = now or time.time()
    low = text.lower()
    span, at = None, None

    # «через полчаса», «через час», «через полтора часа»
    m = re.search(r"через\s+(пол\s*часа|полчаса|час|полтора\s+часа|полторы\s+минуты|минуту|пару\s+минут)\b", low)
    if m:
        w = m.group(1).replace(" ", "")
        sec = {"полчаса": 1800, "час": 3600, "полторачаса": 5400, "полторыминуты": 90, "минуту": 60,
               "паруминут": 120}.get(w, 60)
        span, at = m.span(), now + sec
    if at is None:
        # «через 20 минут», «через 1,5 часа», «через 2 ч 15 мин»
        m = re.search(r"через\s+" + _NUM + r"\s*" + _UNIT + r"(?:\s*(?:и\s+)?" + _NUM + r"\s*" + _UNIT + r")?", low)
        if m:
            n1 = _num(m.group(1))
            sec = (n1 or 0) * _unit_sec(m.group(2))
            if m.group(3):
                sec += (_num(m.group(3)) or 0) * _unit_sec(m.group(4))
            if sec > 0:
                span, at = m.span(), now + sec
    if at is None:
        # «в 18:30», «в 7 вечера», «завтра в 9 утра», «в 18 часов»
        m = re.search(r"(завтра\s+|сегодня\s+)?в\s+(\d{1,2})(?:[:.\s](\d{2}))?\s*(час\w*)?\s*(утра|дня|вечера|ночи)?"
                      r"(?=\s|$|[,.!?])", low)
        if m and (m.group(3) or m.group(4) or m.group(5) or m.group(1)):
            h, mi = int(m.group(2)), int(m.group(3) or 0)
            part = m.group(5)
            if part in ("дня", "вечера") and h < 12:
                h += 12
            if part == "ночи" and h == 12:
                h = 0
            if h <= 23 and mi <= 59:
                base = datetime.fromtimestamp(now)
                t = base.replace(hour=h, minute=mi, second=0, microsecond=0)
                if (m.group(1) or "").strip() == "завтра":
                    t += timedelta(days=1)
                elif t.timestamp() <= now + 5:
                    t += timedelta(days=1)
                span, at = m.span(), t.timestamp()
    if at is None:
        span, at = _parse_en(text, low, now)
    if at is None:
        return None
    rest = (text[:span[0]] + " " + text[span[1]:])
    return _clean_text(rest), at


def when_text(at, now=None):
    """«через 20 мин · 20:37», «сегодня в 21:00», «завтра в 09:00»."""
    now = now or time.time()
    d = datetime.fromtimestamp(at)
    hm = d.strftime("%H:%M")
    left = at - now
    if left < 0:
        return _tr("сейчас")
    if left < 3600:
        mins = max(1, int(round(left / 60)))
        return _tr("через {n} мин · {hm}").format(n=mins, hm=hm)
    day = (d.date() - datetime.fromtimestamp(now).date()).days
    if day == 0:
        return _tr("сегодня в {hm}").format(hm=hm)
    if day == 1:
        return _tr("завтра в {hm}").format(hm=hm)
    return _tr("{d} в {hm}").format(d=d.strftime("%d.%m"), hm=hm)


class Reminders:
    """Напоминания. Активные (в т.ч. уже сработавшие, но ещё не закрытые «Готово») и выполненные —
    выполненные показываются бледными сутки и потом исчезают. save — функция, которой отдаём JSON."""
    DONE_KEEP = 24 * 3600

    def __init__(self, raw="", save=None):
        self.items, self.done = [], []
        self._save = save or (lambda s: None)
        try:
            d = json.loads(raw or "[]")
            act, done = (d, []) if isinstance(d, list) else (d.get("active", []), d.get("done", []))
            for it in act:
                if it.get("text") and float(it.get("at", 0)) > 0:
                    self.items.append({"id": str(it.get("id") or uuid.uuid4().hex), "text": str(it["text"]),
                                       "at": float(it["at"]), "fired": bool(it.get("fired"))})
            for it in done:
                if it.get("text") and float(it.get("done_at", 0)) > 0:
                    self.done.append({"id": str(it.get("id") or uuid.uuid4().hex), "text": str(it["text"]),
                                      "at": float(it.get("at", 0)), "done_at": float(it["done_at"])})
        except (ValueError, TypeError, AttributeError):
            self.items, self.done = [], []
        self.items.sort(key=lambda r: r["at"])

    def dump(self):
        return json.dumps({"active": self.items, "done": self.done}, ensure_ascii=False)

    def _changed(self):
        self.items.sort(key=lambda x: x["at"])
        self._save(self.dump())

    def add(self, text, at):
        r = {"id": uuid.uuid4().hex, "text": text.strip() or _tr("Напоминание"), "at": float(at), "fired": False}
        self.items.append(r)
        self._changed()
        return r

    def get(self, rid):
        return next((r for r in self.items if r["id"] == rid), None)

    def remove(self, rid):
        self.items = [r for r in self.items if r["id"] != rid]
        self._changed()

    def pop_due(self, now=None):
        """Подошло время — отмечаем как «сработала» (она остаётся активной, пока не нажмут «Готово»)."""
        now = now or time.time()
        due = [r for r in self.items if r["at"] <= now and not r["fired"]]
        for r in due:
            r["fired"] = True
        if due:
            self._changed()
        return due

    def unfinished(self):
        """Сработавшие, но не закрытые (например, Тимошу закрыли, пока висело облачко)."""
        return [r for r in self.items if r["fired"]]

    def mark_done(self, rid, now=None):
        r = self.get(rid)
        if r is None:
            return
        self.items.remove(r)
        self.done.append({"id": r["id"], "text": r["text"], "at": r["at"], "done_at": now or time.time()})
        self._changed()

    def snooze(self, rid, sec, now=None):
        r = self.get(rid)
        if r is not None:
            r["at"], r["fired"] = (now or time.time()) + sec, False
            self._changed()

    def upcoming(self):
        return list(self.items)

    def dismiss(self, rid):
        """Выполненную лопнули кликом — убираем из списка."""
        self.done = [d for d in self.done if d["id"] != rid]
        self._save(self.dump())

    def recent_done(self, now=None):
        now = now or time.time()
        keep = [d for d in self.done if now - d["done_at"] < self.DONE_KEEP]
        if len(keep) != len(self.done):
            self.done = keep
            self._save(self.dump())
        return sorted(keep, key=lambda d: -d["done_at"])


def done_text(d, now=None):
    """«было сегодня в 18:00» / «было вчера в 21:30»."""
    now = now or time.time()
    t = datetime.fromtimestamp(d.get("at") or d["done_at"])
    day = (datetime.fromtimestamp(now).date() - t.date()).days
    when = _tr("сегодня") if day == 0 else _tr("вчера") if day == 1 else t.strftime("%d.%m")
    return _tr("было {when} в {hm}").format(when=when, hm=t.strftime("%H:%M"))


def round_up(ts, step_min=10):
    """Ближайшее «ровное» время вперёд: 21:21 → 21:30."""
    d = datetime.fromtimestamp(ts).replace(second=0, microsecond=0)
    add = (step_min - d.minute % step_min) % step_min or step_min
    return (d + timedelta(minutes=add)).timestamp()
