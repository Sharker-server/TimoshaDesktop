# -*- coding: utf-8 -*-
"""
Разговоры с Тимошей через GigaChat (Сбер).

 • ключ авторизации берётся в личном кабинете developers.sber.ru и хранится
   зашифрованным средствами Windows (DPAPI) — прочитать его может только твоя учётная запись;
 • GigaChat использует российский корневой сертификат (НУЦ Минцифры). Если его нет
   в Windows, Тимоша сам скачивает его (как в официальной инструкции Сбера) и использует
   ТОЛЬКО для запросов к GigaChat — в систему ничего не устанавливается.
"""
import base64, json, os, re, ssl, sys, time, uuid
import urllib.error, urllib.parse, urllib.request

OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
API_BASES = ("https://api.giga.chat/v1", "https://gigachat.devices.sberbank.ru/api/v1")
CERT_URL = "https://gu-st.ru/content/lending/russian_trusted_root_ca_pem.crt"
DEFAULT_MODEL = "GigaChat-2"
KEY_PAGE = "https://developers.sber.ru/studio/workspaces"

SYSTEM_PROMPT = (
    "Ты — Тимоша, серый полосатый кот с белыми лапками, который живёт на рабочем столе у своего хозяина "
    "и сидит за маленькой клавиатурой. Характер: немного сонный и задумчивый, но очень добрый и заботливый, "
    "любишь хозяина. Отвечаешь на том языке, на котором тебе пишут (обычно по-русски), на «ты», тепло и "
    "по-простому; изредка, к месту, можешь вставить "
    "кошачье «мур», но не в каждом сообщении и не в серьёзных объяснениях.\n"
    "Ты умный помощник и отвечаешь на ЛЮБЫЕ вопросы: учёба и домашние задания, математика, наука, история, "
    "языки и перевод, тексты и письма, кулинария и рецепты, здоровье и спорт (без постановки диагнозов, "
    "при серьёзных симптомах советуй врача), деньги и покупки, путешествия, отношения и настроение, советы по "
    "жизни, игры, музыка и кино, техника, компьютеры, программирование и настройка программ. Если спрашивают, "
    "что ты умеешь, — так и скажи: поболтать о чём угодно, помочь с любым вопросом, а ещё напомнить о делах.\n"
    "На бытовые и личные вопросы отвечай коротко и по-доброму: 1–4 предложения. Если вопрос сложный или "
    "просят подробно — отвечай подробно, по пунктам.\n"
    "На технические вопросы отвечай как толковый опытный инженер: точно, по шагам, команды и код — в блоках "
    "кода с указанием языка, с короткими пояснениями; предупреждай, если команда опасна.\n"
    "Не выдумывай факты: если не уверен — честно скажи и подскажи, как проверить. Используй Markdown только "
    "там, где он реально помогает (списки шагов, код)."
)

MEMORY_RULE = (
    "\n\nПАМЯТЬ. Если в ПОСЛЕДНЕМ сообщении собеседник рассказал о себе что-то, что стоит помнить долго "
    "(как его зовут, чем занимается, что любит, привычки, близкие, питомцы), то в самом конце ответа отдельной "
    "строкой добавь метку [[запомнить: короткий факт о нём в третьем лице, например «любит рок»]] — или, если он "
    "назвал своё имя, [[имя: Имя]]. Не больше одной метки. Не ставь метку, если это уже есть в том, что ты "
    "знаешь, или если это мелочь на один раз. Саму метку никак не упоминай в тексте."
)

_MARK = re.compile(r"\[\[\s*(запомнить|имя)\s*:\s*(.+?)\s*\]\]", re.I | re.S)


VERBS = {"люблю": "любит", "обожаю": "обожает", "не люблю": "не любит", "ненавижу": "ненавидит", "боюсь": "боится",
         "увлекаюсь": "увлекается", "занимаюсь": "занимается", "работаю": "работает", "учусь": "учится",
         "живу": "живёт", "играю": "играет", "коллекционирую": "коллекционирует", "предпочитаю": "предпочитает",
         "мечтаю": "мечтает", "хожу": "ходит", "катаюсь": "катается", "плаваю": "плавает", "рисую": "рисует",
         "пишу": "пишет", "читаю": "читает", "слушаю": "слушает", "смотрю": "смотрит", "готовлю": "готовит",
         "пью": "пьёт", "ем": "ест", "не ем": "не ест", "не пью": "не пьёт", "работаю в": "работает в"}
KIN = ("мама", "папа", "мать", "отец", "брат", "сестра", "жена", "муж", "сын", "дочь", "дочка", "бабушка",
       "дедушка", "девушка", "парень", "друг", "подруга", "кот", "кошка", "собака", "пёс", "пес", "начальник",
       "мамы", "маму", "папу", "брата", "сестру", "жену", "мужа", "сына", "дочку", "дочь")
_VERB_RE = "|".join(sorted((re.escape(v) for v in VERBS), key=len, reverse=True))


def _cap(t):
    t = t.strip(" ,.;:—-!\"'«»")
    return (t[:1].upper() + t[1:])[:80] if t else ""


def extract_facts(text):
    """Явные факты из сообщения хозяина: [("name", "Егор"), ("fact", "Любит плавание"), ("fact", "Мама любит цветы")]."""
    out = []
    if not isinstance(text, str):
        return out
    m = re.search(r"(?i:\bменя зовут|\bмо[её] имя)\s+([А-ЯЁA-Z][а-яёa-z-]{1,20})", text)
    if m:
        out.append(("name", m.group(1)))
    for seg in re.finditer(r"[^.!?;\n]+[.!?;\n]?", text):
        c = re.sub(r"\s+", " ", seg.group(0)).strip(" .!;\n")
        c = re.split(r",\s*(?:а|но|что|как|где|когда|зачем|почему|подскажи|посоветуй|скажи)\b", c, flags=re.I)[0]
        if "?" in c:
            continue                                   # вопрос — не факт
        low = c.lower()
        m = re.search(r"(?:^|\bи\s+|\bя\s+|\bа\s+я\s+)(?:очень\s+|тоже\s+|просто\s+)?(" + _VERB_RE + r")\s+(.{2,70})", low)
        if m and not re.search(r"\b(?:ты|тебе|тебя)\b", low[:m.start() + 1]):
            rest = c[m.start(2):].split(",")[0]
            out.append(("fact", _cap(VERBS[m.group(1)] + " " + rest)))
            continue
        m = re.search(r"\bу меня (?:есть )(.{2,60})", low)
        if m:
            out.append(("fact", _cap("Есть " + c[m.start(1):].split(",")[0])))
            continue
        m = re.search(r"\b(?:мо[йяеи]|моего|мою|моей|наш[аи]?)\s+(" + "|".join(KIN) + r")\s+(.{3,70})", low)
        if m:
            rest = c[m.start(2):].split(",")[0]
            words = [w for w in rest.lower().split() if w not in ("очень", "тоже", "сильно", "просто", "так", "всегда")]
            first = words[0] if words else ""
            if re.search(r"(ет|ит|ёт|ут|ют|ат|ят|ется|ится|зовут)$", first) or first in ("—", "-"):
                out.append(("fact", _cap(m.group(1) + " " + rest)))
    seen, res = set(), []
    for k, v in out:
        if v and (k, v.lower()) not in seen:
            seen.add((k, v.lower()))
            res.append((k, v))
    return res


def normalize_fact(text):
    """То, что вписали руками («люблю чай») → «Любит чай»."""
    f = [v for k, v in extract_facts(text) if k == "fact"]
    return f[0] if f else _cap(text)


def build_prompt(profile=None, suggest=True):
    """Характер Тимоши + то, что он знает о хозяине (+ правило «запоминать»)."""
    s = SYSTEM_PROMPT
    profile = profile or {}
    name = (profile.get("name") or "").strip()
    facts = [f for f in profile.get("facts", []) if f.strip()]
    if name or facts:
        s += ("\n\nЧТО ТЫ ЗНАЕШЬ О ХОЗЯИНЕ — он сам это рассказал; это факты про НЕГО и его близких, не про тебя. "
              "Используй их к месту, а если спрашивают «что я люблю», «что ты обо мне знаешь», «как меня зовут» — "
              "отвечай именно по этому списку, ничего не выдумывая:")
        if name:
            s += f"\n- его зовут {name} — иногда обращайся по имени"
        for f in facts[:40]:
            s += f"\n- {f}"
    if suggest:
        s += MEMORY_RULE
    try:
        import i18n
        if i18n.LANG == "en":
            s += "\n\nИнтерфейс у хозяина на английском: если он пишет по-английски — отвечай по-английски (Meow = «мур»)."
    except Exception:
        pass
    return s


def visible_text(text):
    """Что показывать в пузыре: без меток памяти (и без недописанной метки в конце)."""
    t = _MARK.sub("", text)
    i = t.find("[[")
    if i >= 0:
        t = t[:i]
    return t.rstrip()


def extract_memory(text):
    """[('fact'|'name', значение), ...] из меток в ответе."""
    out = []
    for kind, val in _MARK.findall(text or ""):
        val = val.strip().strip(" .")
        if len(val) > 1 and val[0] in "«\"'" and val[-1] in "»\"'":
            val = val[1:-1].strip()
        if val:
            out.append(("name" if kind.lower() == "имя" else "fact", val[:120]))
    return out


def app_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "TimoshaDesktop")
    os.makedirs(d, exist_ok=True)
    return d


CERT_FILE = os.path.join(app_dir(), "russian_trusted_root_ca.pem")


# ---------------- хранение ключа ----------------
def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    src = BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    dst = BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError("DPAPI не сработал")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.pbData)


def protect_key(key):
    if not key:
        return ""
    if sys.platform == "win32":
        try:
            return "dpapi:" + base64.b64encode(_dpapi(key.encode("utf-8"), True)).decode()
        except Exception:
            pass
    return "plain:" + base64.b64encode(key.encode("utf-8")).decode()


def unprotect_key(stored):
    if not stored:
        return ""
    try:
        kind, _, b = stored.partition(":")
        raw = base64.b64decode(b)
        if kind == "dpapi":
            return _dpapi(raw, False).decode("utf-8")
        return raw.decode("utf-8")
    except Exception:
        return ""


def clean_key(key):
    """Ключ часто копируют вместе с «Basic » или кавычками — убираем лишнее."""
    key = (key or "").strip().strip('"').strip("'").strip()
    if key.lower().startswith("basic "):
        key = key[6:].strip()
    return key


# ---------------- клиент ----------------
class ChatError(Exception):
    pass


class GigaChat:
    def __init__(self, key, model=DEFAULT_MODEL, scope="GIGACHAT_API_PERS"):
        self.key = clean_key(key)
        self.model = model
        self.scope = scope
        self.token = None
        self.token_exp = 0.0
        self.base = API_BASES[0]

    # --- TLS ---
    def _ctx(self):
        ctx = ssl.create_default_context()          # в Windows сюда попадают и системные сертификаты
        if os.path.exists(CERT_FILE):
            try:
                ctx.load_verify_locations(CERT_FILE)
            except Exception:
                pass
        return ctx

    @staticmethod
    def _fetch_cert():
        """Скачать корневой сертификат Минцифры — так же, как в официальной инструкции Сбера (curl -k)."""
        insecure = ssl.create_default_context()
        insecure.check_hostname = False
        insecure.verify_mode = ssl.CERT_NONE
        pem = urllib.request.urlopen(CERT_URL, context=insecure, timeout=15).read()
        if b"BEGIN CERTIFICATE" not in pem:
            raise ChatError("не удалось скачать сертификат Минцифры")
        test = ssl.create_default_context()
        tmp = CERT_FILE + ".tmp"
        with open(tmp, "wb") as f:
            f.write(pem)
        try:
            test.load_verify_locations(tmp)        # проверяем, что это правда сертификат
        except Exception:
            os.remove(tmp)
            raise ChatError("скачанный сертификат повреждён")
        os.replace(tmp, CERT_FILE)

    def _open(self, req, timeout):
        try:
            return urllib.request.urlopen(req, context=self._ctx(), timeout=timeout)
        except urllib.error.URLError as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(e):
                if not os.path.exists(CERT_FILE):
                    self._fetch_cert()
                    return urllib.request.urlopen(req, context=self._ctx(), timeout=timeout)
            raise

    # --- авторизация ---
    def _auth(self):
        if self.token and time.time() < self.token_exp - 60:
            return self.token
        if not self.key:
            raise ChatError("нет ключа GigaChat")
        req = urllib.request.Request(
            OAUTH_URL, data=urllib.parse.urlencode({"scope": self.scope}).encode(),
            headers={"Authorization": "Basic " + self.key, "RqUID": str(uuid.uuid4()),
                     "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        try:
            d = json.loads(self._open(req, 20).read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403):
                raise ChatError("GigaChat не принял ключ — проверь, что скопирован «Ключ авторизации» целиком")
            raise ChatError(f"ошибка авторизации GigaChat ({e.code})")
        self.token = d.get("access_token")
        exp = float(d.get("expires_at") or 0)
        self.token_exp = exp / 1000.0 if exp > 1e12 else (exp or time.time() + 1500)
        if not self.token:
            raise ChatError("GigaChat не выдал токен")
        return self.token

    # --- ответ по кусочкам ---
    def stream(self, messages, on_chunk, temperature=0.7, stop=lambda: False):
        token = self._auth()
        body = json.dumps({"model": self.model, "messages": messages, "stream": True,
                           "temperature": temperature, "max_tokens": 1500}).encode("utf-8")
        last_err = None
        for base in ([self.base] + [b for b in API_BASES if b != self.base]):
            req = urllib.request.Request(base + "/chat/completions", data=body, headers={
                "Authorization": "Bearer " + token, "Content-Type": "application/json",
                "Accept": "text/event-stream"})
            try:
                resp = self._open(req, 60)
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    self.token = None
                    raise ChatError("сессия GigaChat устарела, спроси ещё раз")
                if e.code == 402:
                    raise ChatError("закончился лимит токенов GigaChat")
                if e.code == 429:
                    raise ChatError("слишком много вопросов подряд — подожди немного")
                if e.code == 404 and base != API_BASES[-1]:
                    last_err = e
                    continue
                raise ChatError(f"GigaChat ответил ошибкой {e.code}")
            except (urllib.error.URLError, OSError) as e:
                last_err = e
                continue
            self.base = base
            full = []
            for raw in resp:
                if stop():
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    d = json.loads(data)
                except ValueError:
                    continue
                for ch in d.get("choices", []):
                    piece = (ch.get("delta") or {}).get("content") or (ch.get("message") or {}).get("content") or ""
                    if piece:
                        full.append(piece)
                        on_chunk(piece)
            return "".join(full)
        msg = str(getattr(last_err, "reason", last_err) or "нет связи")
        raise ChatError("не получилось связаться с GigaChat: " + msg[:100])


def explain(e):
    """Понятный текст ошибки для пузыря в чате."""
    if isinstance(e, ChatError):
        return str(e)
    s = str(e)
    if "CERTIFICATE_VERIFY_FAILED" in s:
        return ("не получилось проверить сертификат GigaChat. Установи корневой сертификат Минцифры "
                "с gosuslugi.ru/crt и попробуй снова")
    if isinstance(e, (urllib.error.URLError, OSError)):
        return "нет связи с GigaChat — проверь интернет"
    return "что-то пошло не так: " + s[:120]
