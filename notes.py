# -*- coding: utf-8 -*-
"""2.26 — «Заметки» Тимоши.

• NotesStore — заметки в файле notes.json в папке текущей версии (не пропадают при перезапуске
  и при «Сбросить настройки»). Запись — через временный файл, чтобы не потерять при сбое.
• NotesPanel — окно над Тимошей в текущем стиле: новая заметка сверху (Enter), заметки-карточки:
  клик — правка прямо в карточке; закреп сверху; цветная метка; списки с галочками; поиск;
  перетаскивание (соседи плавно расступаются); удаление с «Вернуть».
• paint_notes_icon / notes_page — плитка в «Сервисах» и её настройки (как у «Игр»).
"""
import json, math, os, time, uuid
import shutil
import tempfile

from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, QEvent, Signal
from PySide6.QtGui import (QPainter, QColor, QPen, QPainterPath, QFont, QFontMetrics, QLinearGradient, QBrush,
                           QTextCursor)
from PySide6.QtWidgets import QWidget, QLineEdit, QPlainTextEdit, QFrame

from i18n import _tr
import skin
import ui
from ui import T, Card, IconButton, PillButton, Toggle, Row, font, draw_icon

try:
    from applog import log as _log
except Exception:                                   # pragma: no cover
    def _log(*a):
        pass

# цветные метки: 0 — без метки
COLORS = (None, "#ff8fa3", "#ffb35c", "#ffd75c", "#7fd88f", "#6cc6ff", "#b48cff")
COLOR_NAMES = (_tr("Без метки"), _tr("Розовая"), _tr("Оранжевая"), _tr("Жёлтая"), _tr("Зелёная"), _tr("Голубая"),
               _tr("Сиреневая"))
MONTHS = (_tr("янв"), _tr("фев"), _tr("мар"), _tr("апр"), _tr("мая"), _tr("июн"), _tr("июл"), _tr("авг"), _tr("сен"),
          _tr("окт"), _tr("ноя"), _tr("дек"))


def ease(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 3


def notes_path(app="TimoshaDesktop"):
    base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), app)
    try:
        os.makedirs(base, exist_ok=True)
    except OSError:
        pass
    return os.path.join(base, "notes.json")


def _copy_legacy_notes(path):
    if os.path.exists(path):
        return
    try:
        with open(notes_path(), "rb") as source, tempfile.NamedTemporaryFile(
            dir=os.path.dirname(path), delete=False
        ) as temporary:
            try:
                shutil.copyfileobj(source, temporary)
                temporary.close()
                os.link(temporary.name, path)
            finally:
                temporary.close()
                os.unlink(temporary.name)
    except (FileNotFoundError, FileExistsError):
        pass
    except OSError as exc:
        _log("заметки Lite: не удалось скопировать прежний файл —", repr(exc))


# ===================================================================
class NotesStore:
    """Список заметок: {id, title, text, items | None, color, pinned, t, u}. items — [{"t": текст, "done": bool}].
    2.26.1: у заметки есть название; text — сам текст (у списка — пусто, вместо него items)."""

    def __init__(self, path=None, *, app="TimoshaDesktop"):
        self.path = path or notes_path(app)
        if not path and app == "TimoshaDesktop-Lite":
            _copy_legacy_notes(self.path)
        self.notes = []
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            notes = data.get("notes") if isinstance(data, dict) else data
            self.notes = [self._clean(n) for n in (notes or []) if isinstance(n, dict)]
        except FileNotFoundError:
            self.notes = []
        except Exception as e:
            _log("заметки: не прочитались —", repr(e)[:120])
            try:                                        # битый файл не затираем — откладываем рядом
                os.replace(self.path, self.path + ".broken")
            except OSError:
                pass
            self.notes = []

    @staticmethod
    def _clean(n):
        items = n.get("items")
        if items is not None:
            items = [{"t": str(i.get("t", "")), "done": bool(i.get("done"))} for i in items if isinstance(i, dict)]
        title, text = n.get("title"), str(n.get("text") or "")
        if title is None:                                # заметки из 2.26: у списка в text было название
            title, text = (text, "") if items is not None else ("", text)
        return {"id": str(n.get("id") or uuid.uuid4().hex[:10]), "title": str(title or ""), "text": text, "items": items,
                "color": max(0, min(len(COLORS) - 1, int(n.get("color") or 0))), "pinned": bool(n.get("pinned")),
                "t": float(n.get("t") or time.time()), "u": float(n.get("u") or n.get("t") or time.time())}

    def save(self):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"v": 2, "notes": self.notes}, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except Exception as e:
            _log("заметки: не сохранились —", repr(e)[:120])

    def get(self, nid):
        return next((n for n in self.notes if n["id"] == nid), None)

    def ordered(self):
        """Как показывать: закреплённые сверху, внутри групп — в порядке списка."""
        return [n for n in self.notes if n["pinned"]] + [n for n in self.notes if not n["pinned"]]

    def add(self, title="", items=None, text=""):
        n = self._clean({"title": title, "text": text, "items": items, "t": time.time()})
        i = next((k for k, x in enumerate(self.notes) if not x["pinned"]), len(self.notes))
        self.notes.insert(i, n)                         # новая — первой среди незакреплённых
        return n

    def remove(self, nid):
        for i, n in enumerate(self.notes):
            if n["id"] == nid:
                del self.notes[i]
                return n, i
        return None, -1

    def restore(self, n, i):
        self.notes.insert(max(0, min(i, len(self.notes))), n)

    def touch(self, n):
        n["u"] = time.time()

    def move(self, nid, before_id):
        """Переставить nid перед before_id (или в конец своей группы, если before_id is None)."""
        n = self.get(nid)
        if n is None:
            return
        self.notes.remove(n)
        if before_id is None:
            grp = [k for k, x in enumerate(self.notes) if x["pinned"] == n["pinned"]]
            i = (grp[-1] + 1) if grp else (0 if n["pinned"] else len(self.notes))
        else:
            i = next((k for k, x in enumerate(self.notes) if x["id"] == before_id), len(self.notes))
        self.notes.insert(i, n)


def note_text(n):
    """Весь текст заметки — для поиска."""
    return (n["title"] + " " + n["text"] + " " + " ".join(i["t"] for i in (n["items"] or []))).lower()


def note_title(n):
    """Название; если не задано — первая строка текста или первый пункт."""
    t = n["title"].strip()
    if t:
        return t
    src = n["text"].strip() or next((i["t"] for i in (n["items"] or []) if i["t"].strip()), "")
    first = src.split("\n", 1)[0].strip()
    return first[:80] if first else _tr("Без названия")


_WRAP = {}


def _fit(fm, word, width):
    """Сколько букв слова влезает в ширину — бинарным поиском (не по одной букве)."""
    lo, hi = 1, len(word)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fm.horizontalAdvance(word[:mid]) <= width:
            lo = mid
        else:
            hi = mid - 1
    return max(1, lo)


def wrap(text, fm, width, max_lines=None, key=None):
    """Перенос по словам — только для превью: берём начало текста (не больше, чем нужно на max_lines строк)
    и запоминаем результат. 2.26.1: раньше большой текст переносился целиком на каждой перерисовке — грузило ЦП."""
    if max_lines:
        text = (text or "")[:max(200, int(max_lines * width / 4))]
    ck = (text, int(width), max_lines, key)
    hit = _WRAP.get(ck)
    if hit is not None:
        return hit
    out = []
    for para in (text or "").split("\n"):
        line = ""
        for word in para.split(" "):
            cand = word if not line else line + " " + word
            if fm.horizontalAdvance(cand) <= width:
                line = cand
                continue
            if line:
                out.append(line)
                if max_lines and len(out) > max_lines:
                    break
            while len(word) > 1 and fm.horizontalAdvance(word) > width:
                k = _fit(fm, word, width)
                out.append(word[:k])
                word = word[k:]
                if max_lines and len(out) > max_lines:
                    break
            line = word
        out.append(line)
        if max_lines and len(out) > max_lines:
            break
    if max_lines and len(out) > max_lines:
        out = out[:max_lines]
        last = out[-1].rstrip()
        while last and fm.horizontalAdvance(last + "…") > width:
            last = last[:-1]
        out[-1] = last + "…"
    if len(_WRAP) > 400:
        _WRAP.clear()
    _WRAP[ck] = out
    return out


def when_str(ts):
    lt = time.localtime(ts)
    now = time.localtime()
    hm = time.strftime("%H:%M", lt)
    if lt.tm_year == now.tm_year and lt.tm_yday == now.tm_yday:
        return _tr("сегодня, {t}").format(t=hm)
    if lt.tm_year == now.tm_year and lt.tm_yday == now.tm_yday - 1:
        return _tr("вчера, {t}").format(t=hm)
    return "%d %s, %s" % (lt.tm_mday, MONTHS[lt.tm_mon - 1], hm)


# ===================================================================
class _Body(QPlainTextEdit):
    """Текст раскрытой заметки. Esc — закрыть заметку."""
    esc = Signal()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.esc.emit()
            return
        super().keyPressEvent(e)


class _Title(QLineEdit):
    """Название раскрытой заметки: Enter — к тексту, Esc — закрыть."""
    esc = Signal()
    enter = Signal()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.esc.emit()
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.enter.emit()
            return
        super().keyPressEvent(e)


class _ItemEdit(QLineEdit):
    """Правка пункта списка: Enter — следующий пункт, Esc — готово, Backspace в пустом — удалить пункт."""
    done = Signal(str)                 # "next" / "esc" / "back" / "blur"

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.done.emit("next")
            return
        if e.key() == Qt.Key_Escape:
            self.done.emit("esc")
            return
        if e.key() == Qt.Key_Backspace and not self.text():
            self.done.emit("back")
            return
        super().keyPressEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.done.emit("blur")


# ===================================================================
class NotesPanel(ui.Pinnable, Card):
    """Список заметок-карточек (название, начало текста или первые пункты). Клик — заметка плавно раскрывается
    на всё окно: название, текст (или пункты с галочками), закрепить / цвет / удалить; «←» — обратно."""
    CW, CH = 440, 560
    TOP = 116                          # где начинается список (от верха карточки)
    GAP = 8
    PAD = 12
    ITEM = 24                          # пункт в свёрнутой карточке
    D_ITEM = 32                        # пункт в раскрытой заметке
    PREVIEW = 2                        # строк текста в свёрнутой карточке
    PREV_ITEMS = 3                     # пунктов в свёрнутой карточке

    def __init__(self, cat):
        super().__init__(self.CW, self.CH)
        self.cat = cat
        self.pin_setup("pin_notes", True)
        self.store = cat.notes
        self.f_title = ui.dfont(19, QFont.Bold)
        self.f_txt = font(13)
        self.f_bold = font(14, QFont.DemiBold)
        self.f_small = font(11)
        self.f_hint = font(12)
        self.f_item = font(14)
        self.fm = QFontMetrics(self.f_txt)
        self.fmb = QFontMetrics(self.f_bold)
        self.fmi = QFontMetrics(self.f_item)
        self.query = ""
        self.scroll = self.scroll_t = 0.0
        self.na = {}                   # id → {"y", "h", "a", "dead"} — анимация карточек (НЕ self.anim: занято окном)
        self.lay = []
        self.total = 0.0
        self.hover = None
        self.press = None
        self.drag = None
        self.color_for = None
        self.undo = None
        self.t_last = time.time()
        self._check_t = None
        self._cur = None
        # раскрытая заметка
        self.open_id = None
        self.open_k = 0.0              # 0 — карточка в списке, 1 — на всё окно
        self.open_dir = 0              # +1 раскрывается, −1 сворачивается
        self.open_from = None
        self.d_pal = False             # палитра в раскрытой заметке
        self.d_scroll = 0.0            # прокрутка пунктов списка
        self.d_item = None             # какой пункт правится
        self.d_hover = None
        self._focus = "body"
        self.li = None                 # 2.26.2: правка списка прямо в карточке: ("item", id, i) / ("title", id)
        self.crv = skin.Reveal(self, radius=170)
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self._flush)
        # --- шапка ---
        self.b_close = IconButton("close", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.float_out)
        self.b_gear = IconButton("gear", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=16, stroke=2.0)
        self.b_gear.setToolTip(_tr("Настройки заметок"))
        self.b_gear.clicked.connect(self._settings)
        self.b_search = IconButton("search", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.3)
        self.b_search.setToolTip(_tr("Поиск по заметкам"))
        self.b_search.clicked.connect(self.toggle_search)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(_tr("Найти в заметках…"))
        self.search.setFont(font(14))
        ui.themed(self.search, lambda: ui.edit_css() + "QLineEdit{padding:0 12px;}")
        self.search.textChanged.connect(self._query)
        self.search.hide()
        # --- 2.26.3: «назад» к сервисам и две одинаковые кнопки: «Новая заметка» / «Новый список» ---
        self.b_back = IconButton("back", 28, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.4)
        self.b_back.setToolTip(_tr("Назад к сервисам"))
        self.b_back.clicked.connect(self._back)
        bw = int((self.CW - 36 - 10) / 2)
        self.b_note = PillButton(_tr("Новая заметка"), "notepad", parent=self)
        self.b_note.setFixedSize(bw, 40)
        self.b_note.setToolTip(_tr("Заметка с названием и текстом — откроется сразу"))
        self.b_note.clicked.connect(lambda: self.create(False))
        self.b_list = PillButton(_tr("Новый список"), "checklist", parent=self)
        self.b_list.setFixedSize(bw, 40)
        self.b_list.setToolTip(_tr("Список с галочками — прямо в карточке"))
        self.b_list.clicked.connect(lambda: self.create(True))
        # --- раскрытая заметка ---
        self.d_back = IconButton("back", 32, self, bg=ui.SOFT, fg=T.icon, icon_size=17, stroke=2.4)
        self.d_back.setToolTip(_tr("Назад к заметкам (Esc)"))
        self.d_back.clicked.connect(self.close_note)
        self.d_title = _Title(self)
        self.d_title.setPlaceholderText(_tr("Название"))
        self.d_title.setFont(ui.dfont(17, QFont.Bold))
        self.d_title.setFrame(False)
        ui.themed(self.d_title, lambda: "QLineEdit{background:transparent;border:none;color:%s;selection-background-color:%s;}"
                  % (ui.hexc(ui.INK), ui.hexc(T.accent_soft)))
        self.d_title.esc.connect(self.close_note)
        self.d_title.enter.connect(self._title_enter)
        self.d_title.textEdited.connect(lambda _: self.save_timer.start(800))
        self.d_pin = IconButton("pin", 30, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.1)
        self.d_pin.setToolTip(_tr("Закрепить сверху"))
        self.d_pin.clicked.connect(lambda: self.open_id and self.toggle_pin(self.open_id))
        self.d_color = IconButton("palette", 30, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.1)
        self.d_color.setToolTip(_tr("Цветная метка"))
        self.d_color.clicked.connect(self._toggle_pal)
        self.d_del = IconButton("trash", 30, self, bg=ui.SOFT, fg=ui.MUTED, icon_size=15, stroke=2.1)
        self.d_del.setToolTip(_tr("Удалить заметку"))
        self.d_del.clicked.connect(self._del_open)
        self.d_body = _Body(self)
        self.d_body.setFont(font(14))
        self.d_body.setFrameShape(QFrame.NoFrame)
        self.d_body.setPlaceholderText(_tr("Текст заметки…"))
        ui.themed(self.d_body, lambda: ("QPlainTextEdit{background:transparent;border:none;color:%s;"
                                        "selection-background-color:%s;}" % (ui.hexc(ui.INK), ui.hexc(T.accent_soft)))
                  + ui.SCROLL_CSS())
        self.d_body.esc.connect(self.close_note)
        self.d_body.textChanged.connect(lambda: self.save_timer.start(800))
        self.ied = _ItemEdit(self)
        self.ied.setFont(self.f_item)
        self.ied.setFrame(False)
        ui.themed(self.ied, lambda: ("QLineEdit{background:%s;color:%s;border:1.5px solid %s;border-radius:9px;padding:0 6px;"
                                     "selection-background-color:%s;}" % (ui.hexc(T.field), ui.hexc(ui.INK),
                                                                          ui.hexc(T.accent), ui.hexc(T.accent_soft))))
        self.ied.done.connect(lambda how: self._li_done(how) if self.li else self._item_done(how))
        self.d_widgets = (self.d_back, self.d_title, self.d_pin, self.d_color, self.d_del, self.d_body)
        for w in self.d_widgets + (self.ied,):
            w.hide()
        # --- «Удалено · Вернуть» ---
        self.b_undo = PillButton(_tr("Вернуть"), "reset", parent=self)
        self.b_undo.setFixedSize(116, 32)
        self.b_undo.clicked.connect(self.do_undo)
        self.b_undo.hide()
        self.undo_timer = QTimer(self)
        self.undo_timer.setSingleShot(True)
        self.undo_timer.timeout.connect(self._undo_gone)
        self._place()

    # ---------- общее ----------
    def _place(self):
        c = QRectF(12, 8, self.CW, self.CH)
        self.card = c
        self.b_close.move(int(c.right() - 42), int(c.y() + 15))
        self.b_gear.move(int(c.right() - 76), int(c.y() + 15))
        self.b_search.move(int(c.right() - 110), int(c.y() + 15))
        self.b_back.move(int(c.x() + 16), int(c.y() + 15))
        self.search.setGeometry(int(c.x() + 52), int(c.y() + 13), int(c.width() - 52 - 120), 32)
        y = int(c.y() + 62)
        self.b_note.move(int(c.x() + 18), y)
        self.b_list.move(int(c.x() + 18 + self.b_note.width() + 10), y)
        self.b_undo.move(int(c.right() - 22 - 116), int(c.bottom() - 52))

    def list_rect(self):
        c = self.card
        return QRectF(c.x() + 10, c.y() + self.TOP, c.width() - 20, c.height() - self.TOP - 12)

    def detail_rect(self):
        c = self.card
        return QRectF(c.x() + 12, c.y() + 56, c.width() - 24, c.height() - 68)

    def open_over(self, cat):
        self.store = cat.notes
        self.query = ""
        self.search.blockSignals(True)
        self.search.setText("")
        self.search.blockSignals(False)
        self.search.hide()
        self.color_for = None
        if self.open_id:
            self._close_now()
        self.li = None
        self.ied.hide()
        self._top_row(True)
        self.scroll = self.scroll_t = 0.0
        self.na = {}
        self.relayout(snap=True)
        super().open_over(cat)
        QTimer.singleShot(260, self.setFocus)

    def hideEvent(self, e):
        if self.li:
            self.li_commit(relayout=False)
        if self.open_id:
            self._close_now()
        super().hideEvent(e)
        self.timer.stop()
        self._flush()

    def _flush(self):
        """Забрать текст из полей раскрытой заметки и записать файл (не на каждую букву — через паузу)."""
        self.save_timer.stop()
        self._sync_open()
        self.store.save()

    def changed(self, now=False):
        if now:
            self._flush()
        else:
            self.save_timer.start(500)
        self.cat.notes_changed()

    def _back(self):
        """← в шапке: обратно в «Сервисы» плеера (откуда заметки и открывают)."""
        cat = self.cat
        self.float_out()
        QTimer.singleShot(240, lambda: cat.music.open_over(cat, mode="services"))

    def _settings(self):
        cat = self.cat
        self.float_out()
        QTimer.singleShot(220, lambda: cat.open_notes_settings(from_panel=True))

    # ---------- раскладка списка ----------
    def shown(self):
        notes = self.store.ordered()
        if self.query:
            q = self.query.lower()
            notes = [n for n in notes if q in note_text(n)]
        return notes

    def text_w(self):
        return self.list_rect().width() - 12 - self.PAD * 2 - 10

    def _preview(self, n):
        return wrap(n["text"], self.fm, self.text_w(), self.PREVIEW, "p") if n["text"].strip() else []

    def note_h(self, n):
        h = self.PAD + 22
        if n["items"] is None:
            h += len(self._preview(n)) * 18
        else:                                              # список — целиком в карточке, как в 2.26
            h += len(n["items"]) * self.ITEM + 24
        return h + 6 + 15 + self.PAD - 2

    def relayout(self, snap=False):
        notes = self.shown()
        lay, y = [], 4.0
        pinned = [n for n in notes if n["pinned"]]
        rest = [n for n in notes if not n["pinned"]]
        for title, grp in ((_tr("Закреплённые"), pinned), (_tr("Заметки"), rest)):
            if not grp:
                continue
            if pinned and rest:
                lay.append((("hdr", title), y, 22.0))
                y += 24
            for n in grp:
                h = self.note_h(n)
                lay.append((n["id"], y, h))
                y += h + self.GAP
        self.lay = lay
        self.total = y
        alive = set()
        for key, yy, hh in lay:
            if isinstance(key, tuple):
                continue
            alive.add(key)
            a = self.na.get(key)
            if a is None or snap:
                self.na[key] = {"y": yy if snap or a is None else a["y"], "h": hh, "a": 1.0 if snap else 0.0, "dead": False}
                if not snap and a is None:
                    self.na[key]["y"] = yy - 10
            else:
                a["dead"] = False
        for k, a in self.na.items():
            if k not in alive:
                a["dead"] = True
        self._clamp()
        self._kick()

    def _clamp(self):
        mx = max(0.0, self.total - self.list_rect().height() + 8)
        self.scroll_t = max(0.0, min(mx, self.scroll_t))

    def target(self, nid):
        return next(((y, h) for k, y, h in self.lay if k == nid), None)

    def _kick(self):
        if not self.timer.isActive():
            self.t_last = time.time()
            self.timer.start(16)
        self.update()

    def _step(self):
        """Кадр анимации. Таймер работает, только пока что-то движется, — потом сам останавливается."""
        now = time.time()
        dt = min(0.05, max(0.001, now - self.t_last))
        self.t_last = now
        k = 1 - math.exp(-dt * 16)
        moving = False
        for key, yy, hh in self.lay:
            if isinstance(key, tuple):
                continue
            a = self.na.get(key)
            if a is None:
                continue
            if self.drag and self.drag["id"] == key:
                a["y"] = self.drag["y"]
            else:
                a["y"] += (yy - a["y"]) * k
            a["h"] += (hh - a["h"]) * k
            a["a"] += (1.0 - a["a"]) * k
            if abs(yy - a["y"]) > 0.3 or abs(hh - a["h"]) > 0.3 or a["a"] < 0.995:
                moving = True
            else:
                a["y"], a["h"], a["a"] = yy, hh, 1.0
        for key in list(self.na):
            a = self.na[key]
            if a["dead"]:
                a["a"] -= dt / 0.22
                if a["a"] <= 0:
                    del self.na[key]
                else:
                    moving = True
        self.scroll += (self.scroll_t - self.scroll) * k
        if abs(self.scroll_t - self.scroll) > 0.3:
            moving = True
        else:
            self.scroll = self.scroll_t
        if self.drag:                                       # у краёв списка — сам прокручивается
            lr = self.list_rect()
            my = self.drag.get("mouse_y", lr.center().y())
            if my < lr.y() + 30:
                self.scroll_t -= 400 * dt
                moving = True
            elif my > lr.bottom() - 30:
                self.scroll_t += 400 * dt
                moving = True
            self._clamp()
        if self.li:
            self._place_li()
        if self.open_dir:                                   # раскрытие / сворачивание заметки
            self.open_k = max(0.0, min(1.0, self.open_k + self.open_dir * dt / 0.26))
            moving = True
            if self.open_dir > 0 and self.open_k >= 1.0:
                self.open_dir = 0
                self._show_detail()
            elif self.open_dir < 0 and self.open_k <= 0.0:
                self.open_dir = 0
                self.open_id = None
                self._top_row(True)
                self.relayout()
        self.update()
        if not moving and not self.drag:
            self.timer.stop()

    # ---------- где что (список) ----------
    def card_rect(self, nid):
        a = self.na.get(nid)
        if a is None:
            return None
        lr = self.list_rect()
        return QRectF(lr.x() + 6, lr.y() + a["y"] - self.scroll, lr.width() - 12, a["h"])

    def zones(self, n, r):
        """Активные места свёрнутой карточки: кнопки справа сверху, галочки первых пунктов, палитра."""
        z = []
        bx = r.right() - 10
        for key in ("del", "color", "pin"):
            z.append((key, QRectF(bx - 26, r.y() + 7, 26, 26), -1))
            bx -= 28
        if self.color_for == n["id"]:
            cw = len(COLORS) * 24 + 12
            z.insert(0, ("pal", QRectF(r.right() - 10 - cw, r.y() + 36, cw, 28), -1))
            for i in range(len(COLORS)):
                z.insert(0, ("pick", QRectF(r.right() - 10 - cw + 6 + i * 24, r.y() + 38, 24, 24), i))
        if n["items"] is not None:
            tx = r.x() + self.PAD + 6
            z.append(("ltitle", QRectF(tx, r.y() + self.PAD, self.text_w() - 90, 20), -1))
            y = r.y() + self.PAD + 22
            for i in range(len(n["items"])):
                z.append(("check", QRectF(tx - 4, y, 24, self.ITEM), i))
                z.append(("litem", QRectF(tx + 24, y, self.text_w() - 24, self.ITEM), i))
                y += self.ITEM
            z.append(("ladd", QRectF(tx, y, 120, 22), -1))
        return z

    def hit(self, pos):
        lr = self.list_rect()
        if self.open_id or not lr.contains(pos):
            return None
        for key, yy, hh in self.lay:
            if isinstance(key, tuple):
                continue
            r = self.card_rect(key)
            if r is None or not r.contains(pos):
                continue
            n = self.store.get(key)
            if n is None:
                return None
            show_btn = self.hover is not None and self.hover[0] == key
            for zk, zr, idx in self.zones(n, r):
                if zk in ("del", "color", "pin") and not show_btn and not (zk == "pin" and n["pinned"]):
                    continue
                if zr.contains(pos):
                    return (key, zk, idx)
            return (key, "body", -1)
        return None

    def pin_active(self, pos):
        """Список и раскрытая заметка — свои зоны: за них окно не тянется."""
        return self.list_rect().contains(pos) or (self.open_id is not None and self.detail_rect().contains(pos))

    # ---------- создание ----------
    def create(self, as_list):
        title = ""
        n = self.store.add(title, [] if as_list else None)
        if self.query:
            self.toggle_search()
        if not any(x["pinned"] for x in self.store.notes):
            self.scroll_t = 0.0
        self.relayout(snap=True)
        self.changed()
        if as_list:                     # список — прямо в карточке: сначала название, Enter — первый пункт
            QTimer.singleShot(0, lambda: self.li_edit(n["id"], None))
        else:                           # заметка раскрывается, курсор — в названии
            self.open_note(n["id"], focus="title")

    # ---------- раскрыть / свернуть ----------
    def _top_row(self, on):
        """Поле «Название новой заметки…», кнопки «Заметка»/«Список», поиск — видны только в списке заметок.
        2.26.2: в раскрытой заметке они просвечивали сквозь название."""
        for w in (self.b_back, self.b_note, self.b_list, self.b_search):
            w.setVisible(on)
        if not on:
            self.search.hide()
            self.b_undo.hide()
        elif self.query:
            self.search.show()

    def open_note(self, nid, focus="body"):
        if self.store.get(nid) is None:
            return
        if self.li:
            self.li_commit()
        self._top_row(False)
        self.color_for = None
        self.hover = None
        self.open_id = nid
        self.open_from = self.card_rect(nid) or self.detail_rect()
        self.open_dir = 1
        self.d_pal = False
        self.d_scroll = 0.0
        self.d_item = None
        self._focus = focus
        self._kick()

    def _show_detail(self):
        n = self.store.get(self.open_id)
        if n is None:
            self._close_now()
            return
        self.d_title.setText(n["title"])
        is_list = n["items"] is not None
        if not is_list:
            self.d_body.blockSignals(True)
            self.d_body.setPlainText(n["text"])
            self.d_body.blockSignals(False)
        for w in self.d_widgets:
            w.setVisible(not (w is self.d_body and is_list))
        self._sync_detail_btns()
        self._place_detail()
        f = self._focus
        if f == "title" or (not n["title"] and not n["text"] and not n["items"] and f != "body"):
            self.d_title.setFocus()
        elif is_list:
            if not n["items"]:
                n["items"].append({"t": "", "done": False})
            self.edit_item(len(n["items"]) - 1 if f == "body" and not n["items"][-1]["t"] else -1)
        else:
            self.d_body.setFocus()
            cur = self.d_body.textCursor()
            cur.movePosition(QTextCursor.End)
            self.d_body.setTextCursor(cur)
        self.update()

    def _place_detail(self):
        R = self.detail_rect()
        self.d_back.move(int(R.x() + 10), int(R.y() + 10))
        bx = R.right() - 10
        for b in (self.d_del, self.d_color, self.d_pin):
            b.move(int(bx - 30), int(R.y() + 11))
            bx -= 36
        self.d_title.setGeometry(int(R.x() + 50), int(R.y() + 8), int(bx - R.x() - 50 - 4), 36)
        top = self._d_top()
        self.d_body.setGeometry(int(R.x() + 14), int(top), int(R.width() - 24), int(R.bottom() - 30 - top))
        if self.d_item is not None:
            self._place_item_edit()

    def _d_top(self):
        R = self.detail_rect()
        return R.y() + 54 + (36 if self.d_pal else 0)

    def _sync_detail_btns(self):
        n = self.store.get(self.open_id) if self.open_id else None
        if n is None:
            return
        self.d_pin.fg = T.accent_d if n["pinned"] else ui.MUTED
        self.d_pin.setToolTip(_tr("Открепить") if n["pinned"] else _tr("Закрепить сверху"))
        self.d_color.fg = QColor(COLORS[n["color"]]) if n["color"] else ui.MUTED
        for b in (self.d_pin, self.d_color):
            b.update()

    def _title_enter(self):
        n = self.store.get(self.open_id) if self.open_id else None
        if n is None:
            return
        self._sync_open()
        if n["items"] is not None:
            if not n["items"] or n["items"][-1]["t"]:
                n["items"].append({"t": "", "done": False})
            self.edit_item(len(n["items"]) - 1)
        else:
            self.d_body.setFocus()

    def _sync_open(self):
        """Текст из полей — в заметку (без сохранения файла)."""
        n = self.store.get(self.open_id) if self.open_id else None
        if n is None or self.open_k < 1.0 or self.open_dir:
            return
        t = self.d_title.text().strip()
        if t != n["title"]:
            n["title"] = t
            self.store.touch(n)
        if n["items"] is None:
            b = self.d_body.toPlainText()
            if b != n["text"]:
                n["text"] = b
                self.store.touch(n)
        if self.d_item is not None and n["items"] is not None and self.d_item < len(n["items"]):
            n["items"][self.d_item]["t"] = self.ied.text()

    def close_note(self):
        if not self.open_id or self.open_dir < 0:
            return
        self._sync_open()
        self.d_item = None
        self.ied.hide()
        n = self.store.get(self.open_id)
        if n is not None and n["items"] is not None:
            n["items"] = [i for i in n["items"] if i["t"].strip()]
        for w in self.d_widgets:
            w.hide()
        self.d_pal = False
        self.store.save()
        self.cat.notes_changed()
        if n is not None and not n["title"] and not n["text"].strip() and not n["items"]:
            nid = self.open_id
            self.open_id = None
            self.open_k = 0.0
            self.open_dir = 0
            self._top_row(True)
            self._drop(nid)                                # пустую заметку не храним
            self.setFocus()
            return
        self.relayout(snap=True)
        self.open_from = self.card_rect(self.open_id) or self.detail_rect()
        self.open_dir = -1
        self._kick()
        self.setFocus()

    def _close_now(self):
        self._sync_open()
        n = self.store.get(self.open_id) if self.open_id else None
        if n is not None and n["items"] is not None:
            n["items"] = [i for i in n["items"] if i["t"].strip()]
        for w in self.d_widgets + (self.ied,):
            w.hide()
        empty = n is not None and not n["title"] and not n["text"].strip() and not n["items"]
        nid = self.open_id
        self.open_id, self.open_k, self.open_dir, self.d_item = None, 0.0, 0, None
        self._top_row(True)
        if empty:
            self.store.remove(nid)
        self.store.save()

    def _toggle_pal(self):
        self.d_pal = not self.d_pal
        self._place_detail()
        self.update()

    def _del_open(self):
        nid = self.open_id
        if not nid:
            return
        for w in self.d_widgets + (self.ied,):
            w.hide()
        self.open_id, self.open_k, self.open_dir, self.d_item = None, 0.0, 0, None
        self._top_row(True)
        self.delete(nid)
        self.setFocus()

    # ---------- пункты в раскрытой заметке ----------
    def _items_rect(self):
        R = self.detail_rect()
        top = self._d_top()
        return QRectF(R.x() + 12, top, R.width() - 24, R.bottom() - 30 - top)

    def _d_rows(self, n):
        """Строки раскрытого списка: [(зона, индекс, прямоугольник)] — пункт, галочка, крестик, «+ пункт»."""
        ir = self._items_rect()
        y = ir.y() - self.d_scroll
        out = []
        for i, it in enumerate(n["items"]):
            row = QRectF(ir.x(), y, ir.width(), self.D_ITEM)
            out.append(("check", i, QRectF(row.x(), row.y() + 4, 28, 24)))
            out.append(("x", i, QRectF(row.right() - 28, row.y() + 4, 24, 24)))
            out.append(("item", i, QRectF(row.x() + 32, row.y(), row.width() - 32 - 32, self.D_ITEM)))
            y += self.D_ITEM
        out.append(("add", -1, QRectF(ir.x(), y + 2, 140, 26)))
        return out

    def _d_hit(self, pos):
        if not self.open_id or self.open_k < 1.0:
            return None
        n = self.store.get(self.open_id)
        if n is None:
            return None
        R = self.detail_rect()
        if self.d_pal:
            for i in range(len(COLORS)):
                cr = QRectF(R.x() + 54 + i * 30, R.y() + 52, 28, 28)
                if cr.contains(pos):
                    return ("pick", i)
        if n["items"] is not None and self._items_rect().contains(pos):
            for zk, i, r in self._d_rows(n):
                if r.contains(pos):
                    return (zk, i)
        return None

    def edit_item(self, i):
        n = self.store.get(self.open_id) if self.open_id else None
        if n is None or n["items"] is None:
            return
        if i < 0:
            self.d_item = None
            self.ied.hide()
            return
        if self.d_item is not None and self.d_item != i and self.d_item < len(n["items"]):
            n["items"][self.d_item]["t"] = self.ied.text()
        if not 0 <= i < len(n["items"]):
            return
        self.d_item = i
        self.ied.setText(n["items"][i]["t"])
        ir = self._items_rect()                             # пункт под полем ввода — виден целиком
        y = i * self.D_ITEM
        if y - self.d_scroll < 0:
            self.d_scroll = y
        elif y + self.D_ITEM - self.d_scroll > ir.height() - 30:
            self.d_scroll = y + self.D_ITEM - ir.height() + 30
        self._place_item_edit()
        self.ied.show()
        self.ied.setFocus()
        self.update()

    def _place_item_edit(self):
        n = self.store.get(self.open_id) if self.open_id else None
        if n is None or self.d_item is None:
            return
        for zk, i, r in self._d_rows(n):
            if zk == "item" and i == self.d_item:
                self.ied.setGeometry(int(r.x() - 4), int(r.y() + 2), int(r.width() + 4), self.D_ITEM - 4)
                return

    def _item_done(self, how):
        n = self.store.get(self.open_id) if self.open_id else None
        i = self.d_item
        if n is None or i is None or n["items"] is None or i >= len(n["items"]):
            return
        if how == "blur":
            QTimer.singleShot(0, lambda: self._item_blur(i))
            return
        t = self.ied.text()
        n["items"][i]["t"] = t
        self.store.touch(n)
        if how == "next":
            if not t.strip():
                return
            n["items"].insert(i + 1, {"t": "", "done": False})
            self.edit_item(i + 1)
        elif how == "back":
            del n["items"][i]
            self.d_item = None
            self.ied.hide()
            if i > 0:
                self.edit_item(i - 1)
        else:
            self.d_item = None
            self.ied.hide()
        self.save_timer.start(500)
        self.update()

    def _item_blur(self, i):
        if self.d_item != i or self.ied.hasFocus():
            return
        n = self.store.get(self.open_id) if self.open_id else None
        if n is not None and n["items"] is not None and i < len(n["items"]):
            n["items"][i]["t"] = self.ied.text()
        self.d_item = None
        self.ied.hide()
        self.save_timer.start(500)
        self.update()

    # ---------- список прямо в карточке (как в 2.26) ----------
    def li_edit(self, nid, i=None):
        """Правка пункта i (или названия, если i is None) прямо в карточке списка."""
        n = self.store.get(nid)
        if n is None or n["items"] is None:
            return
        if self.li and self.li != (("title", nid) if i is None else ("item", nid, i)):
            self.li_commit(relayout=False)
            n = self.store.get(nid)
            if n is None:
                return
        if i is not None and not 0 <= i < len(n["items"]):
            return
        self.color_for = None
        self.li = ("title", nid) if i is None else ("item", nid, i)
        self.ied.setText(n["title"] if i is None else n["items"][i]["t"])
        self.ied.setPlaceholderText(_tr("Название") if i is None else _tr("пункт"))
        self._li_scroll_into_view()
        self._place_li()
        self.ied.show()
        self.ied.raise_()
        self.ied.setFocus()
        self.update()

    def _li_rect(self):
        if not self.li:
            return None
        n = self.store.get(self.li[1])
        r = self.card_rect(self.li[1])
        if n is None or r is None:
            return None
        for zk, zr, idx in self.zones(n, r):
            if self.li[0] == "title" and zk == "ltitle":
                return zr
            if self.li[0] == "item" and zk == "litem" and idx == self.li[2]:
                return zr
        return None

    def _place_li(self):
        zr = self._li_rect()
        if zr is None:
            return
        lr = self.list_rect()
        vis = zr.y() >= lr.y() - 2 and zr.bottom() <= lr.bottom() + 2      # вне видимой части — прячем, не выпирает
        self.ied.setVisible(vis)
        self.ied.setGeometry(int(zr.x() - 6), int(zr.y() + 1), int(zr.width() + 6), int(zr.height() - 2))

    def _li_scroll_into_view(self):
        if not self.li:
            return
        t = self.target(self.li[1])
        if t is None:
            return
        n = self.store.get(self.li[1])
        off = self.PAD + 22 + (self.li[2] * self.ITEM if self.li[0] == "item" else -22)
        y = t[0] + off
        lr = self.list_rect()
        if y - self.scroll_t < 4:
            self.scroll_t = y - 4
        elif y + self.ITEM + 30 - self.scroll_t > lr.height():
            self.scroll_t = y + self.ITEM + 30 - lr.height()
        self._clamp()
        self._kick()

    def li_commit(self, relayout=True):
        e, self.li = self.li, None
        self.ied.hide()
        if not e:
            return
        n = self.store.get(e[1])
        if n is None or n["items"] is None:
            return
        t = self.ied.text().strip()
        if e[0] == "title":
            if t != n["title"]:
                n["title"] = t
                self.store.touch(n)
        elif e[2] < len(n["items"]):
            if t:
                if t != n["items"][e[2]]["t"]:
                    n["items"][e[2]]["t"] = t
                    self.store.touch(n)
            else:
                del n["items"][e[2]]                       # пустой пункт не храним
        if not n["items"] and not n["title"]:
            self._drop(n["id"])                            # совсем пустой список — убираем
            return
        if relayout:
            self.relayout()
        self.changed()

    def _li_done(self, how):
        e = self.li
        if not e:
            return
        if how == "blur":
            QTimer.singleShot(0, lambda: self.li_commit() if self.li == e and not self.ied.hasFocus() else None)
            return
        if e[0] == "title":
            n = self.store.get(e[1])
            if how == "next" and n is not None and n["items"] is not None and \
                    (not n["items"] or n["items"][-1]["t"]):
                n["items"].append({"t": "", "done": False})      # Enter в названии — к первому (новому) пункту
            self.li_commit()
            if how == "next" and n is not None and self.store.get(e[1]) is not None:
                QTimer.singleShot(0, lambda: self.li_edit(e[1], len(n["items"]) - 1))
            return
        nid, i = e[1], e[2]
        n = self.store.get(nid)
        if n is None or n["items"] is None or i >= len(n["items"]):
            self.li_commit()
            return
        t = self.ied.text().strip()
        if how == "next":
            if not t:
                self.li_commit()
                return
            n["items"][i]["t"] = t
            n["items"].insert(i + 1, {"t": "", "done": False})
            self.store.touch(n)
            self.li = None
            self.relayout()
            self.changed()
            QTimer.singleShot(0, lambda: self.li_edit(nid, i + 1))
            return
        if how == "back":                                  # Backspace в пустом пункте — удалить его
            self.li = None
            self.ied.hide()
            del n["items"][i]
            if not n["items"] and not n["title"]:
                self._drop(nid)
                return
            self.relayout()
            self.changed()
            if i > 0:
                QTimer.singleShot(0, lambda: self.li_edit(nid, i - 1))
            return
        self.li_commit()

    def li_add(self, nid):
        n = self.store.get(nid)
        if n is None or n["items"] is None:
            return
        if self.li:
            self.li_commit(relayout=False)
            n = self.store.get(nid)
            if n is None:
                return
        n["items"].append({"t": "", "done": False})
        self.relayout()
        QTimer.singleShot(0, lambda: self.li_edit(nid, len(n["items"]) - 1))

    # ---------- действия ----------
    def toggle_pin(self, nid):
        n = self.store.get(nid)
        if n is None:
            return
        n["pinned"] = not n["pinned"]
        self.store.notes.remove(n)                         # в начало своей новой группы
        i = 0 if n["pinned"] else next((k for k, x in enumerate(self.store.notes) if not x["pinned"]),
                                       len(self.store.notes))
        self.store.notes.insert(i, n)
        if self.open_id:
            self._sync_detail_btns()
        else:
            self.relayout()
        self.changed()

    def set_color(self, nid, ci):
        n = self.store.get(nid)
        if n is not None:
            n["color"] = ci
            self.store.touch(n)
            self.changed()
        self.color_for = None
        if self.open_id:
            self.d_pal = False
            self._sync_detail_btns()
            self._place_detail()
        self.update()

    def toggle_check(self, nid, i):
        n = self.store.get(nid)
        if n is None or n["items"] is None or not 0 <= i < len(n["items"]):
            return
        n["items"][i]["done"] = not n["items"][i]["done"]
        self.store.touch(n)
        self._check_t = (nid, i, time.time())
        self._kick()
        self.changed()

    def _drop(self, nid):
        """Убрать без «Вернуть» (пустая заметка)."""
        self.store.remove(nid)
        self.relayout()
        self.changed()

    def delete(self, nid):
        if self.li and self.li[1] == nid:
            self.li = None
            self.ied.hide()
        n, i = self.store.remove(nid)
        if n is None:
            return
        self.undo = (n, i, time.time())
        self.color_for = None
        self.relayout()
        self.changed()
        self.b_undo.show()
        self.b_undo.raise_()
        self.undo_timer.start(5000)

    def do_undo(self):
        if not self.undo:
            return
        n, i, _ = self.undo
        self.undo = None
        self.store.restore(n, i)
        self.na.pop(n["id"], None)
        self.b_undo.hide()
        self.undo_timer.stop()
        self.relayout()
        self.changed()

    def _undo_gone(self):
        self.undo = None
        self.b_undo.hide()
        self.update()

    # ---------- поиск ----------
    def toggle_search(self):
        if self.open_id:
            self.close_note()
        on = not self.search.isVisible()
        self.search.setVisible(on)
        if on:
            self.search.setFocus()
        else:
            self.search.setText("")
            self.setFocus()
        self.update()

    def _query(self, t):
        if self.li:
            self.li_commit(relayout=False)
        self.query = t.strip()
        self.scroll_t = 0.0
        self.relayout()

    # ---------- мышь ----------
    def wheelEvent(self, e):
        if self.li:
            self.li_commit()
        if self.open_id:
            n = self.store.get(self.open_id)
            if n is not None and n["items"] is not None and self._items_rect().contains(e.position()):
                full = (len(n["items"]) + 1) * self.D_ITEM + 10
                self.d_scroll = max(0.0, min(max(0.0, full - self._items_rect().height()),
                                             self.d_scroll - e.angleDelta().y() * 0.5))
                self._place_item_edit()
                self.update()
            return
        if self.list_rect().contains(e.position()):
            self.scroll_t -= e.angleDelta().y() * 0.6
            self._clamp()
            self._kick()
            return
        super().wheelEvent(e)

    def mousePressEvent(self, e):
        pos = e.position()
        if self.open_id:
            if e.button() == Qt.LeftButton and self.open_k >= 1.0:
                self.press = {"pos": QPointF(pos), "d": self._d_hit(pos), "hit": None, "moved": False}
            return super().mousePressEvent(e)
        if self.li and not self.ied.geometry().contains(pos.toPoint()):
            self.li_commit()
        h = self.hit(pos)
        if self.color_for and (h is None or h[1] not in ("pick", "pal", "color")):
            self.color_for = None
            self.update()
        if h is None or e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        self.press = {"pos": QPointF(pos), "hit": h, "moved": False, "d": None}

    def mouseMoveEvent(self, e):
        pos = e.position()
        self.crv.move(pos)
        if self.open_id:
            dh = self._d_hit(pos)
            if dh != self.d_hover:
                self.d_hover = dh
                self.update()
                self.setCursor(Qt.PointingHandCursor if dh and dh[0] in ("check", "x", "add", "pick") else
                               (Qt.IBeamCursor if dh and dh[0] == "item" else Qt.ArrowCursor))
            return super().mouseMoveEvent(e)
        pr = self.press
        if pr is not None and pr["hit"] is not None and (e.buttons() & Qt.LeftButton):
            if not pr["moved"] and (abs(pos.x() - pr["pos"].x()) + abs(pos.y() - pr["pos"].y())) > 5 and \
                    pr["hit"][1] in ("body", "ltitle", "litem") and not self.query:
                pr["moved"] = True
                if self.li:
                    self.li_commit(relayout=False)
                nid = pr["hit"][0]
                a = self.na.get(nid)
                if a is not None:
                    self.drag = {"id": nid, "dy": pos.y() - (self.list_rect().y() + a["y"] - self.scroll),
                                 "y": a["y"], "mouse_y": pos.y()}
                    self.setCursor(Qt.ClosedHandCursor)
                    self._kick()
            if self.drag:
                self._drag_to(pos)
                return
        h = self.hit(pos)
        if h != self.hover:
            self.hover = h
            self.update()
        want = None if h is None else ("text" if h[1] in ("ltitle", "litem") else
                                       ("open" if h[1] == "body" else "point"))
        if h is not None and h[1] == "body":
            n = self.store.get(h[0])
            if n is not None and n["items"] is not None:
                want = "hand"                                 # список не раскрывается — за него только тянут
        if want != self._cur:
            self._cur = want
            if want is None:
                self.unsetCursor()
            else:
                self.setCursor({"text": Qt.IBeamCursor, "hand": Qt.OpenHandCursor}.get(want, Qt.PointingHandCursor))
        super().mouseMoveEvent(e)

    def _drag_to(self, pos):
        d = self.drag
        lr = self.list_rect()
        d["mouse_y"] = pos.y()
        d["y"] = pos.y() - lr.y() + self.scroll - d["dy"]
        n = self.store.get(d["id"])
        if n is None:
            return
        hh = (self.na.get(d["id"]) or {"h": 40})["h"]
        own = self.target(d["id"])
        # тянем вверх — смотрим на верхний край карточки, вниз — на нижний
        cy = d["y"] + min(24, hh / 2) if own is None or d["y"] < own[0] else d["y"] + hh - min(24, hh / 2)
        grp = [x for x in self.store.ordered() if x["pinned"] == n["pinned"] and x["id"] != d["id"]]
        before = None
        for x in grp:
            t = self.target(x["id"])
            if t is not None and cy < t[0] + t[1] / 2:
                before = x["id"]
                break
        idx = [x["id"] for x in self.store.ordered() if x["pinned"] == n["pinned"]]
        want = [x["id"] for x in grp]
        k = want.index(before) if before is not None else len(want)
        want.insert(k, d["id"])
        if want != idx:
            self.store.move(d["id"], before)
            self.relayout()
        self._kick()

    def mouseReleaseEvent(self, e):
        pr, self.press = self.press, None
        if self.drag:
            self.drag = None
            self.unsetCursor()
            self._cur = None
            self.relayout()
            self.changed()
            return
        if pr is None or e.button() != Qt.LeftButton:
            return super().mouseReleaseEvent(e)
        if self.open_id:
            d = self._d_hit(e.position())
            if d is None or d != pr.get("d"):
                return
            zk, i = d
            if zk == "pick":
                self.set_color(self.open_id, i)
            elif zk == "check":
                self.toggle_check(self.open_id, i)
            elif zk == "x":
                n = self.store.get(self.open_id)
                if n is not None and i < len(n["items"]):
                    if self.d_item is not None:
                        self._item_done("esc")
                    del n["items"][i]
                    self.save_timer.start(500)
                    self.update()
            elif zk == "item":
                self.edit_item(i)
            elif zk == "add":
                n = self.store.get(self.open_id)
                if n is not None:
                    if self.d_item is not None:
                        self._item_done("esc")
                    if not n["items"] or n["items"][-1]["t"].strip():
                        n["items"].append({"t": "", "done": False})
                    self.edit_item(len(n["items"]) - 1)
            return
        h = self.hit(e.position())
        if h is None or h[:2] != pr["hit"][:2]:
            return
        nid, zone, idx = h
        if zone == "del":
            self.delete(nid)
        elif zone == "pin":
            self.toggle_pin(nid)
        elif zone == "color":
            self.color_for = None if self.color_for == nid else nid
            self.update()
        elif zone == "pick":
            self.set_color(nid, idx)
        elif zone == "check":
            self.toggle_check(nid, idx)
        elif zone == "litem":
            self.li_edit(nid, idx)
        elif zone == "ltitle":
            self.li_edit(nid, None)
        elif zone == "ladd":
            self.li_add(nid)
        elif zone == "body":
            n = self.store.get(nid)
            if n is not None and n["items"] is None:      # заметка раскрывается; список — нет (он и так весь виден)
                self.open_note(nid)

    def leaveEvent(self, e):
        self.crv.leave()
        if self.hover is not None or self.d_hover is not None:
            self.hover = self.d_hover = None
            self.update()
        super().leaveEvent(e)

    # ---------- рисование ----------
    def _card_fill(self, st, hover, lifted):
        if st == "memory":
            return QColor(143, 233, 255, 22 if hover or lifted else 12), QPen(QColor(143, 233, 255, 150 if hover else 100), 1.2)
        if st == "aqua":                                   # на светлой воде — тёмное стекло, чтобы текст читался
            return QColor(6, 52, 96, 92 if hover or lifted else 70), QPen(QColor(255, 255, 255, 90), 1)
        if skin.styled():
            return QColor(255, 255, 255, 40 + (14 if hover or lifted else 0)), Qt.NoPen
        return QColor(T.accent_soft if hover or lifted else T.field), QPen(QColor(T.line), 1)

    def _detail_fill(self, st):
        """Раскрытая заметка — плотнее карточки, чтобы список под ней не просвечивал."""
        if st == "memory":
            return QColor(6, 20, 26, 245), QPen(QColor(143, 233, 255, 150), 1.2)
        if st == "aqua":
            return QColor(8, 58, 104, 238), QPen(QColor(255, 255, 255, 110), 1)
        if st == "lagoon":
            return QColor(8, 40, 50, 240), QPen(QColor(95, 243, 230, 90), 1)
        if st == "chrome":
            return QColor(14, 22, 52, 240), QPen(QColor(178, 139, 255, 90), 1)
        return QColor(T.field), QPen(QColor(T.line), 1)

    def paint_content(self, p):
        c = self.card
        st = skin.name()
        p.setRenderHint(QPainter.Antialiasing)
        cpath = QPainterPath()
        rad = 12 if st == "memory" else 26
        cpath.addRoundedRect(c, rad, rad)
        self.crv.paint(p, cpath, T.accent, 0.3)
        if not self.search.isVisible():
            p.setFont(self.f_title)
            p.setPen(ui.INK)
            p.drawText(QRectF(c.x() + 54, c.y() + 12, 200, 34), Qt.AlignVCenter, _tr("Заметки"))
            n = len(self.store.notes)
            if n:
                tw = QFontMetrics(self.f_title).horizontalAdvance(_tr("Заметки"))
                p.setFont(self.f_hint)
                p.setPen(ui.MUTED)
                p.drawText(QRectF(c.x() + 66 + tw, c.y() + 14, 80, 32), Qt.AlignVCenter, str(n))
        k = ease(self.open_k)
        if self.open_id is None or k < 0.999:
            p.save()
            p.setOpacity(1.0 - 0.85 * k)
            self._paint_list(p, st)
            p.restore()
        if self.open_id is not None:
            self._paint_detail(p, st, k)
        if self.undo:
            br = QRectF(c.x() + 18, c.bottom() - 58, c.width() - 36, 44)
            path = QPainterPath()
            path.addRoundedRect(br, 16, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 20, 26, 225) if T.dark or skin.styled() else QColor(60, 50, 58, 230))
            p.drawPath(path)
            p.setPen(QColor("#ffffff"))
            p.setFont(self.f_bold)
            p.drawText(br.adjusted(16, 0, -140, 0), Qt.AlignVCenter, _tr("Заметка удалена"))

    def _paint_list(self, p, st):
        lr = self.list_rect()
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(lr, 14, 14)
        p.setClipPath(clip)
        notes = {n["id"]: n for n in self.store.notes}
        if self.undo:
            notes[self.undo[0]["id"]] = self.undo[0]
        drag_id = self.drag["id"] if self.drag else None
        for key, yy, hh in self.lay:
            if isinstance(key, tuple):
                y = lr.y() + yy - self.scroll
                if lr.y() - 30 < y < lr.bottom():
                    p.setFont(font(11, QFont.Bold))
                    p.setPen(ui.MUTED)
                    p.drawText(QRectF(lr.x() + 12, y, lr.width() - 24, hh), Qt.AlignVCenter, key[1].upper())
        for key, a in sorted(self.na.items(), key=lambda kv: kv[0] == drag_id):
            if key == self.open_id:
                continue
            n = notes.get(key)
            r = self.card_rect(key)
            if n is None or r is None or r.bottom() < lr.y() - 4 or r.y() > lr.bottom() + 4:
                continue                                  # за краем списка — не рисуем
            self._paint_note(p, n, r, max(0.0, min(1.0, a["a"])), st, key == drag_id)
        p.restore()
        if not self.lay:
            p.setPen(ui.MUTED)
            p.setFont(font(15, QFont.DemiBold))
            msg = _tr("Ничего не нашлось") if self.query else _tr("Здесь пока пусто")
            p.drawText(QRectF(lr.x(), lr.y() + 70, lr.width(), 26), Qt.AlignCenter, msg)
            p.setFont(self.f_hint)
            p.setPen(T.hint)
            sub = _tr("попробуй другое слово") if self.query else _tr("нажми «Новая заметка» или «Новый список»")
            p.drawText(QRectF(lr.x(), lr.y() + 98, lr.width(), 20), Qt.AlignCenter, sub)
            pc = QPointF(lr.center().x(), lr.y() + 40)
            p.setPen(Qt.NoPen)
            p.setBrush(T.accent_soft)
            p.drawEllipse(pc, 20, 20)
            draw_icon(p, "paw", QRectF(pc.x() - 11, pc.y() - 11, 22, 22), T.accent_d)
        if self.total > lr.height():                      # тень у краёв, когда есть что прокрутить
            for top in (True, False):
                if (top and self.scroll < 2) or (not top and self.scroll > self.total - lr.height() - 2):
                    continue
                g = QLinearGradient(QPointF(0, lr.y() if top else lr.bottom()), QPointF(0, lr.y() + 14 if top else lr.bottom() - 14))
                sh = QColor(T.shadow)
                sh.setAlpha(60)
                g.setColorAt(0, sh)
                sh.setAlpha(0)
                g.setColorAt(1, sh)
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(g))
                p.drawRect(QRectF(lr.x() + 8, lr.y() if top else lr.bottom() - 14, lr.width() - 16, 14))

    def _paint_note(self, p, n, r, alpha, st, lifted):
        hover = self.hover is not None and self.hover[0] == n["id"]
        p.save()
        p.setOpacity(p.opacity() * alpha)
        rad = 6 if st == "memory" else 14
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        if lifted:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawPath(path.translated(0, 5))
        fill, pen = self._card_fill(st, hover, lifted)
        p.setBrush(fill)
        p.setPen(pen)
        p.drawPath(path)
        if n["color"]:
            strip = QPainterPath()
            strip.addRoundedRect(QRectF(r.x() + 5, r.y() + 10, 4, r.height() - 20), 2, 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS[n["color"]]))
            p.drawPath(strip)
        tx = r.x() + self.PAD + 6
        y = r.y() + self.PAD
        tw = self.text_w()
        room = tw - (90 if hover else (26 if n["pinned"] else 0))
        ed = self.li if self.li and self.li[1] == n["id"] else None
        if not (ed and ed[0] == "title"):
            p.setFont(self.f_bold)
            p.setPen(ui.INK if (n["title"] or n["items"] is None) else T.hint)
            ttl = note_title(n) if n["items"] is None else (n["title"] or _tr("Список"))
            p.drawText(QRectF(tx, y, room, 20), Qt.AlignVCenter, self.fmb.elidedText(ttl, Qt.ElideRight, int(room)))
        y += 22
        if n["items"] is None:
            p.setFont(self.f_txt)
            p.setPen(ui.MUTED)
            for ln in self._preview(n):
                p.drawText(QRectF(tx, y, tw, 18), Qt.AlignVCenter, ln)
                y += 18
        else:
            ck = self._check_t
            for i, it in enumerate(n["items"]):
                u = 1.0
                if ck and ck[0] == n["id"] and ck[1] == i:
                    u = ease((time.time() - ck[2]) / 0.24)
                hot = hover and self.hover[1] == "check" and self.hover[2] == i
                self._paint_check(p, QRectF(tx, y + 4, 15, 15), it["done"], u, st, hot)
                if ed and ed[0] == "item" and ed[2] == i:          # этот пункт сейчас правится в поле
                    y += self.ITEM
                    continue
                p.setFont(self.f_txt)
                col = QColor(ui.MUTED if it["done"] else ui.TEXT)
                p.setPen(col)
                tr_ = QRectF(tx + 24, y, tw - 24, self.ITEM)
                txt = self.fm.elidedText(it["t"] or " ", Qt.ElideRight, int(tr_.width()))
                p.drawText(tr_, Qt.AlignVCenter, txt)
                if it["done"] and it["t"]:
                    wv = self.fm.horizontalAdvance(txt)
                    p.setPen(QPen(col, 1.2))
                    p.drawLine(QPointF(tr_.x(), tr_.center().y()), QPointF(tr_.x() + wv, tr_.center().y()))
                y += self.ITEM
            hot_add = hover and self.hover[1] == "ladd"                # «+ пункт» — добавить прямо здесь
            col = T.accent_d if hot_add else T.hint
            draw_icon(p, "plus", QRectF(tx + 1, y + 4, 13, 13), col, 2.2)
            p.setFont(self.f_hint)
            p.setPen(col)
            p.drawText(QRectF(tx + 24, y, 120, 22), Qt.AlignVCenter, _tr("пункт"))
        p.setFont(self.f_small)
        p.setPen(T.hint)
        extra = ""
        if n["items"]:
            extra = "  ·  " + _tr("{a} из {b}").format(a=sum(1 for i in n["items"] if i["done"]), b=len(n["items"]))
        elif n["items"] is not None:
            extra = "  ·  " + _tr("список")
        p.drawText(QRectF(tx, r.bottom() - self.PAD - 15, tw, 15), Qt.AlignVCenter, when_str(n["u"]) + extra)
        for zk, zr, idx in self.zones(n, r):
            if zk not in ("del", "color", "pin"):
                continue
            if not hover and not (zk == "pin" and n["pinned"]):
                continue
            hot = hover and self.hover[1] == zk
            if hot:
                p.setPen(Qt.NoPen)
                p.setBrush(T.accent_soft2 if zk != "del" else QColor(255, 120, 130, 60))
                p.drawEllipse(zr.center(), 12, 12)
            icon = {"del": "trash", "color": "palette", "pin": "pin"}[zk]
            colr = T.accent_d if (zk == "pin" and n["pinned"]) or hot else ui.MUTED
            if zk == "color" and n["color"]:
                colr = QColor(COLORS[n["color"]])
            draw_icon(p, icon, QRectF(zr.center().x() - 8, zr.center().y() - 8, 16, 16), colr, 2.0)
        if self.color_for == n["id"]:
            zs = sorted(self.zones(n, r), key=lambda z: z[0] != "pal")
            for zk, zr, idx in zs:
                if zk == "pal":
                    pp = QPainterPath()
                    pp.addRoundedRect(zr, 14, 14)
                    p.setPen(QPen(QColor(T.line), 1))
                    p.setBrush(QColor(T.field) if not skin.styled() else QColor(20, 30, 40, 230))
                    p.drawPath(pp)
                elif zk == "pick":
                    hot = self.hover is not None and self.hover[1] == "pick" and self.hover[2] == idx
                    self._paint_dot(p, zr.center(), idx, n["color"] == idx, hot)
        p.restore()

    def _paint_dot(self, p, cc, idx, sel, hot):
        rr = 7.5 + (1.5 if hot else 0)
        if COLORS[idx]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS[idx]))
            p.drawEllipse(cc, rr, rr)
        else:
            p.setPen(QPen(ui.MUTED, 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(cc, rr - 1, rr - 1)
            p.drawLine(QPointF(cc.x() - 4, cc.y() + 4), QPointF(cc.x() + 4, cc.y() - 4))
        if sel:
            p.setPen(QPen(ui.INK, 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(cc, rr + 3, rr + 3)

    def _paint_detail(self, p, st, k):
        n = self.store.get(self.open_id)
        if n is None:
            return
        A = self.open_from or self.detail_rect()
        B = self.detail_rect()
        R = QRectF(A.x() + (B.x() - A.x()) * k, A.y() + (B.y() - A.y()) * k,
                   A.width() + (B.width() - A.width()) * k, A.height() + (B.height() - A.height()) * k)
        rad = (6 if st == "memory" else 14) + (4 if st != "memory" else 2) * k
        path = QPainterPath()
        path.addRoundedRect(R, rad, rad)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, int(36 * k)))
        p.drawPath(path.translated(0, 4))
        f0, pen0 = self._card_fill(st, False, False)
        f1, pen1 = self._detail_fill(st)
        fill = QColor(int(f0.red() + (f1.red() - f0.red()) * k), int(f0.green() + (f1.green() - f0.green()) * k),
                      int(f0.blue() + (f1.blue() - f0.blue()) * k), int(f0.alpha() + (f1.alpha() - f0.alpha()) * k))
        p.setBrush(fill)
        p.setPen(pen1 if k > 0.5 else pen0)
        p.drawPath(path)
        if n["color"]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(COLORS[n["color"]]))
            p.drawRoundedRect(QRectF(R.x() + 5, R.y() + 10, 4, R.height() - 20), 2, 2)
        if k < 0.999 or self.open_dir:                     # пока летит — только название, без полей
            p.setOpacity(1.0 - abs(k - 0.5) * 2 if k > 0.5 else 1.0)
            p.setFont(self.f_bold)
            p.setPen(ui.INK)
            p.drawText(QRectF(R.x() + self.PAD + 6 + 38 * k, R.y() + self.PAD + 4 * k, R.width() - 120, 20), Qt.AlignVCenter,
                       self.fmb.elidedText(note_title(n), Qt.ElideRight, int(R.width() - 140)))
            p.restore()
            return
        # готово: палитра, пункты списка, дата
        if self.d_pal:
            for i in range(len(COLORS)):
                cr = QRectF(R.x() + 54 + i * 30, R.y() + 52, 28, 28)
                self._paint_dot(p, cr.center(), i, n["color"] == i, self.d_hover == ("pick", i))
        p.setPen(QPen(QColor(T.line), 1))
        top = self._d_top()
        p.drawLine(QPointF(R.x() + 14, top - 6), QPointF(R.right() - 14, top - 6))
        if n["items"] is not None:
            ir = self._items_rect()
            p.save()
            p.setClipRect(ir)
            ck = self._check_t
            for zk, i, r in self._d_rows(n):
                if r.bottom() < ir.y() or r.y() > ir.bottom():
                    continue
                if zk == "check":
                    it = n["items"][i]
                    u = ease((time.time() - ck[2]) / 0.24) if ck and ck[0] == n["id"] and ck[1] == i else 1.0
                    self._paint_check(p, QRectF(r.x() + 4, r.y() + 3, 18, 18), it["done"], u, st, self.d_hover == ("check", i))
                elif zk == "item" and i != self.d_item:
                    it = n["items"][i]
                    p.setFont(self.f_item)
                    col = QColor(ui.MUTED if it["done"] else ui.INK)
                    p.setPen(col)
                    txt = self.fmi.elidedText(it["t"] or " ", Qt.ElideRight, int(r.width()))
                    p.drawText(r, Qt.AlignVCenter, txt)
                    if it["done"] and it["t"]:
                        wv = self.fmi.horizontalAdvance(txt)
                        p.setPen(QPen(col, 1.3))
                        p.drawLine(QPointF(r.x(), r.center().y()), QPointF(r.x() + wv, r.center().y()))
                elif zk == "x" and (self.d_hover is not None and self.d_hover[1] == i and self.d_hover[0] in ("item", "x", "check")):
                    draw_icon(p, "close", QRectF(r.center().x() - 7, r.center().y() - 7, 14, 14),
                              T.accent_d if self.d_hover == ("x", i) else T.hint, 2.1)
                elif zk == "add":
                    hot = self.d_hover == ("add", -1)
                    draw_icon(p, "plus", QRectF(r.x() + 5, r.y() + 5, 16, 16), T.accent_d if hot else T.hint, 2.2)
                    p.setFont(self.f_hint)
                    p.setPen(T.accent_d if hot else T.hint)
                    p.drawText(QRectF(r.x() + 32, r.y(), 120, r.height()), Qt.AlignVCenter, _tr("пункт"))
            p.restore()
        p.setFont(self.f_small)
        p.setPen(T.hint)
        info = when_str(n["u"])
        if n["items"]:
            info += "  ·  " + _tr("{a} из {b}").format(a=sum(1 for i in n["items"] if i["done"]), b=len(n["items"]))
        p.drawText(QRectF(R.x() + 18, R.bottom() - 26, R.width() - 36, 18), Qt.AlignVCenter, info)
        p.restore()

    def _paint_check(self, p, r, done, u, st, hot):
        c = r.center()
        rr = r.width() / 2
        acc = QColor("#8fe9ff") if st == "memory" else QColor(T.accent)
        if done:
            p.setPen(Qt.NoPen)
            p.setBrush(acc)
            k = 0.6 + 0.4 * u
            p.drawEllipse(c, rr * k + (0.8 if hot else 0), rr * k + (0.8 if hot else 0))
            pth = QPainterPath()
            pth.moveTo(c.x() - rr * 0.45, c.y() + 0.5)
            pth.lineTo(c.x() - rr * 0.1, c.y() + rr * 0.38)
            pth.lineTo(c.x() + rr * 0.5, c.y() - rr * 0.35)
            p.setPen(QPen(QColor("#ffffff") if st != "memory" else QColor("#06171c"), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            if u >= 0.999:
                p.drawPath(pth)
            else:
                p.save()
                p.setClipRect(QRectF(c.x() - rr, c.y() - rr, rr * 2 * u, rr * 2))
                p.drawPath(pth)
                p.restore()
        else:
            p.setPen(QPen(acc if hot else ui.MUTED, 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, rr - 0.8, rr - 0.8)


# ===================================================================
# плитка в «Сервисах» и её настройки
N_ICONS = (("face", _tr("Мордочка")), ("pad", _tr("Блокнот")), ("check", _tr("Список")), ("paw", _tr("Лапка")),
           ("st_chrome", "CHROME X"), ("st_lagoon", _tr("Лагуна")), ("st_aqua", _tr("Аква")), ("st_memory", "T-Memory"))


def notes_service():
    return {"id": uuid.uuid4().hex[:10], "key": "notes", "name": _tr("Заметки"), "url": "", "icon": "notepad",
            "grad": ["#ffe7a0", "#ffb36b"], "image": "", "mode": "notes", "n_icon": "face", "n_cat": "smile"}


def paint_notes_icon(p, r, kind, cat_key="smile", style_fn=None):
    """Плитка «Заметки»: 8 вариантов (как у «Игр»)."""
    grads = {"face": ("#ffe7a0", "#ffc27a", "#ff9f7a"), "pad": ("#fff1b8", "#ffd36b"), "check": ("#bff0d4", "#5fc7a0"),
             "paw": ("#ffc2d4", "#e5708f"), "st_chrome": ("#24366e", "#0e1b40", "#050a1e"),
             "st_lagoon": ("#0f4452", "#062631"), "st_aqua": ("#7fe3ff", "#2bb3e6", "#0a7fc0"),
             "st_memory": ("#12292f", "#071316")}
    cols = grads.get(kind, grads["face"])
    w = r.width()
    c = r.center()
    rad = w * 0.28
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 50 if T.dark else 28))
    p.drawPath(path.translated(0, 3))
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    for i, col in enumerate(cols):
        g.setColorAt(i / max(1, len(cols) - 1), QColor(col))
    p.setBrush(QBrush(g))
    p.drawPath(path)
    p.setClipPath(path)
    if kind == "face":
        key = (style_fn() if style_fn else skin.name()) if cat_key == "style" else cat_key
        ui.draw_cat_head(p, r.adjusted(-w * 0.06, w * 0.04, w * 0.06, w * 0.16), ui.tp_pixmap(key), 0.9, 0.46)
        b = QRectF(r.right() - w * 0.42, r.bottom() - w * 0.40, w * 0.32, w * 0.34)     # листочек в уголке
        p.setBrush(QColor("#fffdfc"))
        p.setPen(QPen(QColor(0, 0, 0, 30), 1))
        p.drawRoundedRect(b, w * 0.05, w * 0.05)
        p.setPen(QPen(QColor("#f0a35e"), max(1.0, w * 0.025), Qt.SolidLine, Qt.RoundCap))
        for i in range(3):
            yy = b.y() + b.height() * (0.3 + i * 0.22)
            p.drawLine(QPointF(b.x() + b.width() * 0.2, yy), QPointF(b.right() - b.width() * (0.2 if i < 2 else 0.4), yy))
    elif kind == "pad":
        k = w * 0.6
        draw_icon(p, "notepad", QRectF(c.x() - k / 2, c.y() - k / 2, k, k), QColor("#ffffff"), 2.3)
    elif kind == "check":
        k = w * 0.58
        draw_icon(p, "checklist", QRectF(c.x() - k / 2, c.y() - k / 2, k, k), QColor("#ffffff"), 2.3)
    elif kind == "paw":
        import games as _G
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawPath(_G.paw_path(c, w * 0.5))
    elif kind == "st_memory":
        p.setPen(QPen(QColor(0, 0, 0, 60), 1))
        y = r.y() + 1.5
        while y < r.bottom():
            p.drawLine(QPointF(r.x(), y), QPointF(r.right(), y))
            y += 3
        k = w * 0.52
        box = QRectF(c.x() - k / 2, c.y() - k / 2, k, k)
        for ww, a in ((5.5, 45), (3.4, 90)):
            draw_icon(p, "notepad", box, QColor(80, 210, 255, a), ww)
        draw_icon(p, "notepad", box, QColor("#8fe9ff"), 2.0)
        fr = QPainterPath()
        fr.addRoundedRect(r.adjusted(2, 2, -2, -2), w * 0.24, w * 0.24)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(80, 210, 255, 70), 4)); p.drawPath(fr)
        p.setPen(QPen(QColor("#8fe9ff"), 1.4)); p.drawPath(fr)
    else:
        k = w * 0.5
        box = QRectF(c.x() - k / 2, c.y() - k / 2, k, k)
        if kind == "st_chrome":
            from PySide6.QtGui import QConicalGradient
            cg = QConicalGradient(c, 120)
            for at, col in ((0, "#7ff0ff"), (0.25, "#b28bff"), (0.5, "#ff9be1"), (0.75, "#ffe9a8"), (1, "#7ff0ff")):
                cg.setColorAt(at, QColor(col))
            p.setPen(QPen(QBrush(cg), max(1.5, w * 0.05)))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, w * 0.34, w * 0.34)
            draw_icon(p, "notepad", box.adjusted(w * 0.03, w * 0.03, -w * 0.03, -w * 0.03), QColor("#e9eefc"), 2.2)
        elif kind == "st_lagoon":
            for ww, a in ((5.0, 50), (3.2, 90)):
                draw_icon(p, "notepad", box, QColor(255, 143, 177, a), ww)
            draw_icon(p, "notepad", box, QColor("#ffd6e4"), 1.8)
            p.setPen(QPen(QColor(95, 243, 230, 120), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(3, 3, -3, -3), w * 0.24, w * 0.24)
        else:                                          # Аква
            draw_icon(p, "notepad", box, QColor("#ffffff"), 2.4)
            p.setPen(QPen(QColor(255, 255, 255, 170), 1))
            p.setBrush(QColor(255, 255, 255, 40))
            for fx, fy, rr in ((0.2, 0.3, 0.06), (0.8, 0.22, 0.045), (0.78, 0.74, 0.05)):
                p.drawEllipse(QPointF(r.x() + w * fx, r.y() + w * fy), w * rr, w * rr)
            gl = QLinearGradient(r.topLeft(), QPointF(r.x(), r.y() + w * 0.5))
            gl.setColorAt(0, QColor(255, 255, 255, 120)); gl.setColorAt(1, QColor(255, 255, 255, 0))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(gl))
            p.drawRoundedRect(QRectF(r.x() + w * 0.12, r.y() + 3, w * 0.76, w * 0.42), w * 0.2, w * 0.2)
    p.restore()


class NotesPreview(QWidget):
    def __init__(self, cat, parent=None):
        super().__init__(parent)
        self.cat = cat
        self.setFixedHeight(104)
        self.f1, self.f2 = font(15, QFont.Bold), font(12)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        svc = self.cat.notes_svc() or {}
        paint_notes_icon(p, QRectF(8, 10, 80, 80), svc.get("n_icon") or "face", svc.get("n_cat") or "smile",
                         self.cat.eff_style)
        p.setFont(self.f1)
        p.setPen(ui.INK)
        p.drawText(QRectF(106, 18, self.width() - 110, 24), Qt.AlignVCenter, _tr("Заметки"))
        p.setFont(self.f2)
        p.setPen(ui.MUTED)
        n = len(self.cat.notes.notes)
        p.drawText(QRectF(106, 44, self.width() - 110, 18), Qt.AlignVCenter,
                   _tr("заметок: {n}").format(n=n) if n else _tr("пока ни одной"))
        p.drawText(QRectF(106, 66, self.width() - 110, 18), Qt.AlignVCenter, _tr("так выглядит плитка в «Сервисах»"))


def notes_page(panel, v):
    cat = panel.cat
    panel.n_prev = NotesPreview(cat)
    v.addWidget(panel.n_prev)
    v.addSpacing(4)
    v.addWidget(ui.section_label(_tr("Иконка сервиса")))
    svc = cat.notes_svc() or {}
    panel.n_icon = ui.TpChoice(N_ICONS, svc.get("n_icon") or "face", "icon",
                               icon_fn=lambda p, b, k: paint_notes_icon(p, b, k, (cat.notes_svc() or {}).get("n_cat") or "smile",
                                                                        cat.eff_style))
    panel.n_icon.changed.connect(lambda k: (cat.set_notes_icon(n_icon=k), panel.n_prev.update()))
    v.addWidget(panel.n_icon)
    v.addSpacing(4)
    import games as _G
    v.addWidget(ui.section_label(_tr("Тимоша на иконке «Мордочка»")))
    panel.n_cat = ui.TpChoice(_G.G_CATS, svc.get("n_cat") or "smile", "cat", style_fn=cat.eff_style, moods=False)
    panel.n_cat.changed.connect(lambda k: (cat.set_notes_icon(n_cat=k), panel.n_prev.update(), panel.n_icon.update()))
    v.addWidget(panel.n_cat)
    v.addSpacing(8)
    v.addWidget(ui.section_label(_tr("Хранение")))
    b = PillButton(_tr("Открыть папку"), "folder")
    b.setFixedSize(150, 34)

    def open_dir():
        try:
            os.startfile(os.path.dirname(cat.notes.path))
        except Exception:
            pass
    b.clicked.connect(open_dir)
    v.addWidget(Row(_tr("Файл заметок"), b, line=False,
                    hint=_tr("notes.json на этом компьютере · не пропадает при «Сбросить настройки»")))


def sync_notes_page(panel):
    cat = panel.cat
    svc = cat.notes_svc() or {}
    if hasattr(panel, "n_icon"):
        panel.n_icon.set(svc.get("n_icon") or "face")
        panel.n_cat.set(svc.get("n_cat") or "smile")
        panel.n_prev.update()
