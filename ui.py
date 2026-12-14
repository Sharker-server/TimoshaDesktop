# -*- coding: utf-8 -*-
"""Интерфейс Тимоши: облачка, строка поиска, плеер и настройки."""
import math, os, re, sys, threading, time
from i18n import _tr
from datetime import datetime
from urllib.parse import quote_plus

from PySide6.QtCore import (Qt, QTimer, QPointF, QPoint, QRectF, QRect, QUrl, QByteArray, Signal, QObject,
                            QPropertyAnimation, QParallelAnimationGroup, QEasingCurve, QVariantAnimation,
                            QAbstractAnimation, QEvent, QSize, QSizeF)
from PySide6.QtGui import (QFontMetricsF, QPainter, QColor, QPen, QPainterPath, QFont, QFontMetrics, QImage,
                           QDesktopServices, QGuiApplication, QBrush, QCursor, QRadialGradient, QRegion)
from PySide6.QtWidgets import (QApplication, QWidget, QLineEdit, QHBoxLayout, QVBoxLayout, QLabel, QSlider,
                               QGraphicsOpacityEffect, QFileDialog)
from PySide6.QtSvg import QSvgRenderer

import skin
from skin import Reveal


VOICE_LANG = ["ru-RU"]              # язык голосового ввода — из настроек («Общие»)


def _voice_query():
    from voice_input import VoiceQuery
    return VoiceQuery(voice_lang)


def voice_lang():
    return VOICE_LANG[0]

# ---------------- темы и палитра ----------------
THEMES = {
    "light": dict(bg="#fffdfb", edge="#ece4de", ink="#2f2a2c", text="#4e4752", body="#3f3a39", muted="#8d858f",
                  hint="#9a9298", soft="#f3ede8", soft2="#f6efe9", field="#f5efea", line="#f1eae4",
                  track="#efe7e1", tog_off="#e2dbd6", mic_bg="#ece5df", mic_fg="#6c6470", icon="#5a5258",
                  cloud_icon="#5a525e", scroll="#e2d8d1", chip_bg="#f6edc9", chip_fg="#8a6f3a",
                  seg_on="#ffffff", seg_off="#7c7480", knob="#ffffff", artist="#7c7480",
                  danger="#c4566a", danger_edge="#f0c9cd", danger_edge_h="#e9b3ba", danger_bg_h="#fff4f5",
                  btn_bg="#ffffff", btn_bg_h="#f3ede8", neutral_edge="#e8e0da", neutral_edge_h="#ddd3cc",
                  err_bg="#fdecee", err_fg="#a8475a", code_bg="#2f2a2c", code_fg="#f3ede8", shadow="#50465a"),
    "dark": dict(bg="#26232b", edge="#3b3642", ink="#f4eef3", text="#dcd4de", body="#ece6ee", muted="#9c93a3",
                 hint="#8d8494", soft="#34303a", soft2="#3c3743", field="#2f2b35", line="#36313d",
                 track="#423c49", tog_off="#4a4451", mic_bg="#3a3540", mic_fg="#cfc6d3", icon="#d6cdd9",
                 cloud_icon="#dcd4de", scroll="#4d4655", chip_bg="#4a4130", chip_fg="#ead39a",
                 seg_on="#4b4553", seg_off="#a39aa9", knob="#ffffff", artist="#a79eae",
                 danger="#f08fa0", danger_edge="#6b3a46", danger_edge_h="#8a4757", danger_bg_h="#3a2a31",
                 btn_bg="#2c2831", btn_bg_h="#36313d", neutral_edge="#46404d", neutral_edge_h="#5a5362",
                 err_bg="#4a2a33", err_fg="#f5aab8", code_bg="#18161b", code_fg="#efe9f1", shadow="#000000"),
}
ACCENTS = {   # название, основной, тёмный (для наведения и «живых» элементов)
    "pink": (_tr("Розовый"), "#e7a1a5", "#d9707e"),
    "peach": (_tr("Персиковый"), "#f0ad78", "#dc8644"),
    "lime": (_tr("Оливковый"), "#b7c75a", "#8fa236"),
    "mint": (_tr("Мятный"), "#7cc4a4", "#4b9f80"),
    "sky": (_tr("Голубой"), "#8bbde6", "#5596cf"),
    "lavender": (_tr("Лавандовый"), "#b2a1df", "#8a74cc"),
}


class T:
    """Текущие цвета интерфейса. Это ОДНИ и те же объекты QColor на всё время работы —
    при смене темы они перекрашиваются на месте, и всё, что их использует, меняется само."""
    dark = False


for _k in list(THEMES["light"]) + ["accent", "accent_d", "accent_soft", "accent_soft2", "accent_sel", "on_accent"]:
    setattr(T, _k, QColor(THEMES["light"].get(_k, "#000000")))

_themed = []        # (виджет, функция-стиль) — перекрашиваем при смене темы


def _mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


def hexc(c):
    return QColor(c).name()


def retire_anim(an):
    """2.24.1: старую анимацию не просто останавливаем, а удаляем — раньше каждая
    новая (открыть/закрыть окно, фраза Тимоши, прилипание) копилась в памяти до выхода."""
    if an is None:
        return
    try:
        an.stop()
        an.deleteLater()
    except RuntimeError:
        pass


def _alive(w):
    try:
        import shiboken6
        return shiboken6.isValid(w)
    except Exception:
        return True


def themed(widget, css_fn):
    """Задать стиль, который сам пересчитается при смене темы."""
    widget.setStyleSheet(css_fn())
    if len(_themed) > 400:                 # 2.24.1: выкидываем записи об уже удалённых виджетах
        _themed[:] = [(w, f) for w, f in _themed if _alive(w)]
    _themed.append((widget, css_fn))
    return widget


def system_dark():
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
        except OSError:
            pass
    return False


_LAST_THEME = ["light", "pink"]
CLICK_SFX = [None]              # звук нажатия в стилях CHROME X и Аква (ставит desk_cat)


def click_sfx():
    if CLICK_SFX[0] is not None:
        try:
            CLICK_SFX[0]()
        except Exception:
            pass


def set_skin(name, bg="full"):
    """Стиль окон: normal / chrome / lagoon / aqua / memory; bg — живой фон full / calm / off."""
    skin.CUR["name"] = name if name in skin.NAMES else "normal"
    skin.CUR["bg"] = bg if bg in ("full", "calm", "off") else "full"
    apply_theme(*_LAST_THEME)
    skin.TICK.restart()


def apply_theme(mode="light", accent="pink"):
    """mode: light / dark / system; accent: ключ из ACCENTS. В стилях Y2K палитру задаёт стиль."""
    _LAST_THEME[:] = [mode, accent]
    sk = skin.name()
    dark = system_dark() if mode == "system" else mode == "dark"
    if sk != "normal":
        dark = sk != "maslenitsa"
    T.dark = dark
    pal = skin.PALETTES[sk] if sk != "normal" else THEMES["dark" if dark else "light"]
    for k, v in pal.items():
        getattr(T, k).setRgba(QColor(v).rgba())
    _, a, ad = ACCENTS.get(accent, ACCENTS["pink"])
    if sk != "normal":
        a, ad = skin.ACCENT[sk][0], skin.ACCENT[sk][1]
    T.accent.setRgba(QColor(a).rgba())
    T.accent_d.setRgba(QColor(ad).rgba())
    base = pal["bg"]
    T.accent_soft.setRgba(_mix(a, base, 0.72 if dark else 0.62).rgba())
    T.accent_soft2.setRgba(_mix(a, base, 0.6 if dark else 0.5).rgba())
    T.accent_sel.setRgba(_mix(a, base, 0.45).rgba())
    if sk != "normal":
        for k, v in zip(("accent_soft", "accent_soft2", "accent_sel"), skin.ACCENT_SOFT[sk]):
            getattr(T, k).setRgba(QColor(v).rgba())
    T.on_accent.setRgba(QColor(skin.ACCENT[sk][2] if sk != "normal" else "#ffffff").rgba())
    alive = []
    for w, fn in _themed:
        try:
            w.setStyleSheet(fn())
            alive.append((w, fn))
        except RuntimeError:          # виджет уже удалён (например, старый пузырь чата)
            pass
    _themed[:] = alive
    try:
        from PySide6.QtWidgets import QApplication
        for w in QApplication.topLevelWidgets():
            w.update()
    except Exception:
        pass


# старые имена — те же самые объекты
CREAM, EDGE, INK, TEXT, MUTED, SOFT = T.bg, T.edge, T.ink, T.text, T.muted, T.soft
PINK, PINK_D, OLIVE = T.accent, T.accent_d, T.accent
LABEL_TEXT = QColor("#4e4752")      # подписи на обоях — от темы не зависят
FONT = "Segoe UI" if sys.platform == "win32" else "Inter"


def font(px, weight=QFont.Normal):
    f = QFont(FONT)
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def dfont(px, weight=QFont.Bold):
    """Шрифт заголовков: в стилях — свой (Exo 2 / Comfortaa / Nunito или похожий из Windows)."""
    return skin.dfont(FONT, px, weight) if skin.styled() else font(px, weight)


# ---------------- иконки (SVG, рисуются через QtSvg) ----------------
ICONS = {
    "pin": '<path d="M9 3.5h6l-1 5.5 3.2 3v2H6.8v-2L10 9z"/><path d="M12 14v6.5"/>',
    "cathead": ('<path d="M5.2 9.6 4.6 4l4.6 3.2h5.6L19.4 4l-.6 5.6c1 1.2 1.6 2.6 1.6 4.2 0 3.9-3.8 6.2-8.4 6.2s-8.4-2.3-8.4-6.2c0-1.6.6-3 1.6-4.2z"/>'
                '<circle cx="9.3" cy="13" r=".9" fill="{c}" stroke="none"/><circle cx="14.7" cy="13" r=".9" fill="{c}" stroke="none"/>'
                '<path d="M11.2 15.6h1.6l-.8.8z" fill="{c}"/>'),
    "detach": '<path d="M14 4h6v6M20 4l-8 8"/><path d="M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>',
    "dice": ('<rect x="4" y="4" width="16" height="16" rx="4"/><circle cx="8.6" cy="8.6" r="1.25" fill="{c}" stroke="none"/>'
             '<circle cx="15.4" cy="8.6" r="1.25" fill="{c}" stroke="none"/><circle cx="12" cy="12" r="1.25" fill="{c}" stroke="none"/>'
             '<circle cx="8.6" cy="15.4" r="1.25" fill="{c}" stroke="none"/><circle cx="15.4" cy="15.4" r="1.25" fill="{c}" stroke="none"/>'),
    "backdrop": '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8" cy="9" r="1.5"/><path d="m4 17 5-5 3 3 3-4 5 6"/>',
    "expand": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "gamepad": ('<path d="M7 8h10a4 4 0 0 1 4 4v1.5a3 3 0 0 1-5.4 1.8L14.5 14h-5l-1.1 1.3A3 3 0 0 1 3 13.5V12a4 4 0 0 1 4-4z"/>'
                '<path d="M8 10.5v3M6.5 12h3"/><circle cx="15.5" cy="11.2" r=".9" fill="{c}" stroke="none"/>'
                '<circle cx="17.6" cy="13.2" r=".9" fill="{c}" stroke="none"/>'),
    "eye_off": '<path d="M3 12s3.5-6.5 9-6.5c2 0 3.7.8 5.1 1.8M21 12s-3.5 6.5-9 6.5c-2 0-3.7-.8-5.1-1.8"/><path d="M4 20L20 4"/>',
    'search': '<circle cx="11" cy="11" r="7"/><path d="M16.5 16.5 L21 21"/>',
    'music': '<path d="M9 18 V5 l11 -2 v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    'gear': ('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1'
             'a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3'
             'l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1'
             'a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9'
             'a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1'
             'a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1'
             'a1.7 1.7 0 0 0-1.5 1z"/>'),
    'prev': '<path d="M19 20 L9 12 L19 4 Z" fill="{c}"/><path d="M5 19 V5"/>',
    'next': '<path d="M5 4 L15 12 L5 20 Z" fill="{c}"/><path d="M19 5 V19"/>',
    'pause': ('<rect x="6" y="4.5" width="4" height="15" rx="1.2" fill="{c}" stroke="none"/>'
              '<rect x="14" y="4.5" width="4" height="15" rx="1.2" fill="{c}" stroke="none"/>'),
    'play': '<path d="M8 4.5 L19.5 12 L8 19.5 Z" fill="{c}"/>',
    'enter': '<path d="M5 12 H19 M13 6 L19 12 L13 18"/>',
    'close': '<path d="M6 6 L18 18 M18 6 L6 18"/>',
    'power': '<path d="M12 3 V12"/><path d="M6.3 7.3 a8 8 0 1 0 11.4 0"/>',
    'paw': ('<ellipse cx="12" cy="15.5" rx="4.6" ry="3.8" fill="{c}" stroke="none"/>'
            '<ellipse cx="6" cy="10" rx="1.9" ry="2.4" fill="{c}" stroke="none"/>'
            '<ellipse cx="9.6" cy="6.6" rx="1.9" ry="2.4" fill="{c}" stroke="none"/>'
            '<ellipse cx="14.4" cy="6.6" rx="1.9" ry="2.4" fill="{c}" stroke="none"/>'
            '<ellipse cx="18" cy="10" rx="1.9" ry="2.4" fill="{c}" stroke="none"/>'),
    'note': '<path d="M9 18 V5 l11 -2 v13"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    'list': ('<path d="M9 6 H20 M9 12 H20 M9 18 H20"/><circle cx="4.5" cy="6" r="1.3" fill="{c}"/>'
             '<circle cx="4.5" cy="12" r="1.3" fill="{c}"/><circle cx="4.5" cy="18" r="1.3" fill="{c}"/>'),
    'folder': '<path d="M3 7.5 a2 2 0 0 1 2-2 h4 l2 2 h8 a2 2 0 0 1 2 2 v8 a2 2 0 0 1-2 2 H5 a2 2 0 0 1-2-2 Z"/>',
    'tray': '<path d="M4 14 V19 H20 V14"/><path d="M12 4 V14 M8 10 L12 14 L16 10"/>',
    'mic': ('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11 a6.5 6.5 0 0 0 13 0"/>'
            '<path d="M12 17.5 V21 M8.5 21 H15.5"/>'),
    'stop': '<rect x="6.5" y="6.5" width="11" height="11" rx="2.5" fill="{c}" stroke="none"/>',
    'chat': ('<path d="M4 5.5 H20 a1.5 1.5 0 0 1 1.5 1.5 V16 a1.5 1.5 0 0 1 -1.5 1.5 H10 L5.5 21 V17.5 H4 '
             'a1.5 1.5 0 0 1 -1.5 -1.5 V7 A1.5 1.5 0 0 1 4 5.5 Z"/><path d="M7.5 10 H16.5 M7.5 13.5 H13"/>'),
    'refresh': '<path d="M20 12 a8 8 0 1 1 -2.4 -5.7"/><path d="M20 4 V9 H15"/>',
    'key': '<circle cx="8" cy="15" r="4"/><path d="M11 12 L20 3 M17 6 L19.5 8.5 M15 8 L17 10"/>',
    'bell': '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    'shuffle': ('<path d="M2 18h1.4c1.3 0 2.5-.6 3.3-1.7l6.1-8.6c.7-1.1 2-1.7 3.3-1.7H22"/><path d="M18 2 L22 6 L18 10"/>'
                '<path d="M2 6h1.9c1.5 0 2.9.9 3.6 2.2"/><path d="M22 18h-5.9c-1.3 0-2.6-.7-3.3-1.8l-.5-.8"/>'
                '<path d="M18 14 L22 18 L18 22"/>'),
    'repeat': ('<path d="M17 2 L21 6 L17 10"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="M7 22 L3 18 L7 14"/>'
               '<path d="M21 13v1a4 4 0 0 1-4 4H3"/>'),
    'vol': ('<path d="M11 5 L6 9 H2 V15 H6 L11 19 Z" fill="{c}"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/>'
            '<path d="M19 5a10 10 0 0 1 0 14"/>'),
    'mute': '<path d="M11 5 L6 9 H2 V15 H6 L11 19 Z" fill="{c}"/><path d="M16 9 L22 15 M22 9 L16 15"/>',
    'back': '<path d="M15 5 L8 12 L15 19"/>',
    'clock': '<circle cx="12" cy="12" r="9"/><path d="M12 7 V12 L15 14"/>',
    'user': '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    'palette': ('<circle cx="13.5" cy="6.5" r="1.3" fill="{c}"/><circle cx="17.5" cy="10.5" r="1.3" fill="{c}"/>'
                '<circle cx="8.5" cy="7.5" r="1.3" fill="{c}"/><circle cx="6.5" cy="12.5" r="1.3" fill="{c}"/>'
                '<path d="M12 2a10 10 0 0 0 0 20c1 0 1.7-.8 1.7-1.7 0-.4-.2-.8-.4-1.1-.3-.3-.4-.7-.4-1.1 '
                '0-.9.8-1.7 1.7-1.7h2A5.6 5.6 0 0 0 22 11c0-5-4.5-9-10-9z"/>'),
    'eye': '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    'kbd': ('<rect x="2" y="6" width="20" height="12" rx="2.5"/>'
            '<path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>'),
    'info': '<circle cx="12" cy="12" r="9"/><path d="M12 11 V16 M12 8 h.01"/>',
    'plus': '<path d="M12 5 V19 M5 12 H19"/>',
    'minus': '<path d="M5 12 H19"/>',
    'up': '<path d="M6 15 L12 9 L18 15"/>',
    'down': '<path d="M6 9 L12 15 L18 9"/>',
    'fwd': '<path d="M9 5 L16 12 L9 19"/>',
    'check': '<path d="M5 12.5 L9.5 17 L19 7.5"/>',
    'cal': '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10 H21 M8 3 V7 M16 3 V7"/>',
    'ext': ('<path d="M14 4 H20 V10"/><path d="M20 4 L11 13"/>'
            '<path d="M18 14 V19 a1 1 0 0 1 -1 1 H5 a1 1 0 0 1 -1 -1 V7 a1 1 0 0 1 1 -1 H10"/>'),
    'spark': ('<path d="M12 3 L13.8 7.6 L18.5 9 L13.8 10.4 L12 15 L10.2 10.4 L5.5 9 L10.2 7.6 Z"/>'
              '<path d="M19 15 L19.8 17 L21.8 17.8 L19.8 18.6 L19 20.6 L18.2 18.6 L16.2 17.8 L18.2 17 Z"/>'),
    'gen': ('<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1"/>'
            '<circle cx="12" cy="12" r="3.5"/>'),
    'upload': '<path d="M12 15 V3 M7 8 L12 3 L17 8"/><path d="M4 15 V19 a2 2 0 0 0 2 2 H18 a2 2 0 0 0 2 -2 V15"/>',
    'download': '<path d="M12 4 V15 M7 10 L12 15 L17 10"/><path d="M4 17 V19 a2 2 0 0 0 2 2 H18 a2 2 0 0 0 2 -2 V17"/>',
    'reset': '<path d="M4 12 a8 8 0 1 0 2.4 -5.7"/><path d="M4 4 V9 H9"/>',
    'edit': '<path d="M4 20 H8 L19 9 L15 5 L4 16 Z"/>',
    'film': '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M7 5 V19 M17 5 V19 M3 9.5 H7 M3 14.5 H7 M17 9.5 H21 M17 14.5 H21"/>',
    'camera': '<rect x="3" y="6" width="18" height="14" rx="4"/><circle cx="12" cy="13" r="3.6"/><path d="M8 6 L9.5 3.5 H14.5 L16 6"/>',
    'tv': '<rect x="3" y="5" width="18" height="12" rx="2.5"/><path d="M8 21 H16 M12 17 V21"/>',
    'globe': '<circle cx="12" cy="12" r="9"/><path d="M3 12 H21 M12 3 C15 6.2 15 17.8 12 21 M12 3 C9 6.2 9 17.8 12 21"/>',
    'heart': '<path d="M12 20 C5 15 3 11.5 3 8.5 A4.5 4.5 0 0 1 12 6.5 A4.5 4.5 0 0 1 21 8.5 C21 11.5 19 15 12 20 Z"/>',
    'book': '<path d="M4 5 a2 2 0 0 1 2 -2 H20 V19 H6 a2 2 0 0 0 -2 2 Z"/><path d="M4 19 V21 M8 7 H16"/>',
    'win': '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M3 8.5 H21"/>',
    'grip': '<path d="M9 6 h.01 M15 6 h.01 M9 12 h.01 M15 12 h.01 M9 18 h.01 M15 18 h.01"/>',
    'trash': '<path d="M4 7 H20 M10 11 V17 M14 11 V17 M6 7 L7 20 H17 L18 7 M9 7 V4 H15 V7"/>',
    'notepad': '<rect x="5" y="3.5" width="14" height="17" rx="3"/><path d="M9 8.5 H15 M9 12 H15 M9 15.5 H12.5"/>',
    'checklist': '<path d="M4 7 L5.6 8.6 L8.4 5.6 M4 13 L5.6 14.6 L8.4 11.6 M11 7 H20 M11 13 H20 M5 19 H8 M11 19 H20"/>',
    "apps": ('<rect x="4" y="4" width="6.5" height="6.5" rx="1.8"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.8"/>'
             '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.8"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.8"/>'),
    "link": ('<path d="M10 14 a4 4 0 0 0 5.7 0 l3 -3 a4 4 0 0 0 -5.7 -5.7 l-1 1"/>'
             '<path d="M14 10 a4 4 0 0 0 -5.7 0 l-3 3 a4 4 0 0 0 5.7 5.7 l1 -1"/>'),
}
_svg_cache = {}


def draw_icon(p, name, rect, color, width=2.1):
    c = QColor(color).name()
    key = (name, c, width)
    r = _svg_cache.get(key)
    if r is None:
        body = ICONS[name].replace("{c}", c)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" '
               f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
        r = QSvgRenderer(QByteArray(svg.encode()))
        if len(_svg_cache) > 240:          # 2.24.1: цвета при наведении плавно меняются — кэш не должен расти вечно
            _svg_cache.clear()
        _svg_cache[key] = r
    r.render(p, QRectF(rect))


# ---------------- облако ----------------
CLOUD = ('M34,78 C14,78 6,62 14,50 C6,36 20,20 38,26 C42,10 66,4 78,18 '
         'C90,6 114,12 114,32 C130,34 136,54 124,64 C130,76 116,86 102,80 '
         'C94,90 74,90 66,82 C58,90 40,88 34,78 Z')                  # 140 x 92
LONG_CLOUD = ('M40,88 C14,88 4,66 16,52 C2,36 18,14 42,22 C52,4 84,2 96,14 C120,0 150,4 160,16 '
              'C190,2 230,4 240,16 C270,0 310,4 320,16 C350,2 392,6 398,24 C424,24 436,46 424,60 '
              'C436,78 414,94 396,86 C380,96 346,96 334,88 C310,98 270,96 256,88 C230,98 190,96 176,88 '
              'C150,98 112,96 100,88 C80,98 52,96 40,88 Z')               # 440 x 96


def svg_path(d, sx=1.0, sy=1.0, ox=0.0, oy=0.0):
    """Мини-парсер путей из M / C / Z (абсолютные координаты)."""
    toks = re.findall(r'[MCZ]|-?\d+\.?\d*', d)
    p = QPainterPath()
    i, cmd = 0, None
    def pt(j):
        return QPointF(float(toks[j]) * sx + ox, float(toks[j + 1]) * sy + oy)
    while i < len(toks):
        t = toks[i]
        if t in 'MCZ':
            cmd = t
            i += 1
            if t == 'Z':
                p.closeSubpath()
            continue
        if cmd == 'M':
            p.moveTo(pt(i)); i += 2
        elif cmd == 'C':
            p.cubicTo(pt(i), pt(i + 2), pt(i + 4)); i += 6
    return p


def paint_cloud(p, rect, long=False, alpha=1.0, edge=None, edge_w=1.5):
    base = (440, 96) if long else (140, 92)
    path = svg_path(LONG_CLOUD if long else CLOUD, rect.width() / base[0], rect.height() / base[1],
                    rect.x(), rect.y())
    # мягкая тень
    for i, a in enumerate((18, 12, 7)):
        p.setPen(Qt.NoPen)
        sh = QColor(T.shadow); sh.setAlpha(int(a * alpha * (2.2 if T.dark else 1)))
        p.setBrush(sh)
        p.drawPath(path.translated(0, 3 + i * 2))
    c = QColor(CREAM); c.setAlphaF(alpha)
    se = skin.cloud_edge(alpha)
    e = QColor(edge if edge is not None else (se if se is not None else EDGE)); e.setAlphaF(alpha)
    fill = skin.cloud_fill(rect, alpha)
    p.setBrush(fill if fill is not None else c)
    p.setPen(QPen(e, edge_w))
    p.drawPath(path)
    skin.cloud_gloss(p, path, rect, alpha)
    return path


def begin_clear(widget):
    """QPainter для прозрачного окна, который сначала стирает прошлый кадр."""
    p = QPainter(widget)
    p.setCompositionMode(QPainter.CompositionMode_Source)
    p.fillRect(widget.rect(), Qt.transparent)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    p.setRenderHint(QPainter.Antialiasing)
    return p


def sample_dark(rects):
    """Тёмный ли фон рабочего стола под каждым прямоугольником (глобальные координаты)."""
    out = []
    shots = {}
    for r in rects:
        try:
            scr = QGuiApplication.screenAt(r.center()) or QGuiApplication.primaryScreen()
            if scr not in shots:
                shots[scr] = scr.grabWindow(0).toImage()
            img = shots[scr]
            g = scr.geometry()
            if img.isNull() or g.width() <= 0:
                out.append(False)
                continue
            sx, sy = img.width() / g.width(), img.height() / g.height()
            tot = n = 0
            for i in range(14):
                for j in range(4):
                    x = int((r.x() - g.x() + r.width() * (i + 0.5) / 14) * sx)
                    y = int((r.y() - g.y() + r.height() * (j + 0.5) / 4) * sy)
                    if 0 <= x < img.width() and 0 <= y < img.height():
                        c = img.pixelColor(x, y)
                        tot += 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()
                        n += 1
            out.append(n > 0 and tot / n < 150)
        except Exception:
            out.append(False)
    return out


def draw_label(p, rect, text, dark_bg, alpha=1.0, align=Qt.AlignHCenter):
    """Подпись, которая читается и на светлом, и на тёмном фоне."""
    if dark_bg:
        fg, halo = QColor(255, 255, 255), QColor(20, 16, 24)
        halo.setAlphaF(0.55 * alpha)
    else:
        fg, halo = QColor(LABEL_TEXT), QColor(255, 255, 255)
        halo.setAlphaF(0.85 * alpha)
    fg.setAlphaF(alpha)
    p.setPen(halo)
    for dx, dy in ((0, 1), (1, 0), (-1, 0), (0, -1), (1, 1), (-1, 1)):
        p.drawText(rect.translated(dx, dy), align, text)
    p.setPen(fg)
    p.drawText(rect, align, text)


def ease_out_back(t, s=1.6):
    t -= 1
    return t * t * ((s + 1) * t + s) + 1


def place_above(widget, cat, w, h, gap_k=62):
    """Позиция окна над головой котика. Возвращает (QPoint, стрелка_вниз)."""
    k = cat.k
    anchor = cat.mapToGlobal(QPoint(int(220 * k), int(gap_k * k)))
    scr = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
    area = scr.availableGeometry()
    x = anchor.x() - w // 2
    y = anchor.y() - h
    arrow = True
    if y < area.top() + 4:
        y = area.top() + 4
        arrow = False
    x = max(area.left() + 4, min(x, area.right() - w - 4))
    return QPoint(x, y), arrow


# ===================================================================

def set_geo_keep_bottom(win, w, h):
    """2.24: меняем размер окна ОДНИМ вызовом, низ (стрелка у Тимоши) остаётся на месте.
    Раньше было setFixedSize + move — два шага, и при уменьшении окно на миг «прыгало»."""
    w, h = int(w), int(h)
    if not win.isVisible():
        win.setFixedSize(w, h)
        return
    if win.width() == w and win.height() == h:
        return
    bottom = win.y() + win.height()
    win.setMinimumSize(0, 0)
    win.setMaximumSize(16777215, 16777215)
    win.setGeometry(win.x(), bottom - h, w, h)
    win.setFixedSize(w, h)


def smooth_card_h(win, cw, h, ms=260, step=None):
    """Меняем карточку внутри прозрачной поверхности, сохраняя положение её низа."""
    extra = 24 + win.ARROW
    an = win.__dict__.get("_ch_anim")
    if an is not None:
        an.stop()
    cur = int(win.card.height())
    win._ch_cw, win._ch_step = cw, step
    reserve = getattr(win, "RESERVED_CARD_H", 0)

    def layout(hh):
        top = win.height() - hh - extra + 8
        shift = top - int(win.card.y())
        win.card = QRectF(12, top, win._ch_cw, hh)
        if win._ch_step:
            win._ch_step()
        elif shift:
            for child in win.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
                if not child.isWindow():
                    child.move(child.x(), child.y() + shift)
        win.update()

    if not win.isVisible() or ms == 0 or abs(h - cur) <= 2:
        set_geo_keep_bottom(win, cw + 24, max(h, reserve) + extra)
        layout(h)
        return
    if an is None:
        an = win._ch_anim = QVariantAnimation(win)
        an.setEasingCurve(QEasingCurve.InOutCubic)
        an.valueChanged.connect(layout)

        def compact():
            if getattr(win, "RESERVED_CARD_H", 0):
                return
            hh = int(win.card.height())
            set_geo_keep_bottom(win, win._ch_cw + 24, hh + extra)
            layout(hh)
        an.finished.connect(compact)
    if h + extra > win.height():
        set_geo_keep_bottom(win, cw + 24, h + extra)
        layout(cur)
    an.blockSignals(True)
    an.setDuration(ms)
    an.setStartValue(cur)
    an.setEndValue(h)
    an.setCurrentTime(0)
    an.blockSignals(False)
    an.start()


class FloatWindow(QWidget):
    """Окно-всплывашка: прозрачное, закрывается кликом мимо или Esc, плавно появляется."""

    def __init__(self, w, h, popup=True):
        flags = (Qt.Popup if popup else (Qt.Tool | Qt.WindowStaysOnTopHint)) | Qt.FramelessWindowHint | \
            Qt.NoDropShadowWindowHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFixedSize(w, h)
        self.anim = None
        self.closing = False
        self.hidden_at = 0.0

    def hideEvent(self, e):
        self.hidden_at = time.time()

    def _animate(self, start, end, op0, op1, ms, curve, done=None):
        retire_anim(self.anim)
        self.anim = None
        g = QParallelAnimationGroup(self)
        for prop, a, b in ((b"pos", start, end), (b"windowOpacity", op0, op1)):
            an = QPropertyAnimation(self, prop, g)
            an.setDuration(ms); an.setStartValue(a); an.setEndValue(b); an.setEasingCurve(curve)
            g.addAnimation(an)
        if done:
            g.finished.connect(done)
        self.anim = g
        g.start()

    def float_in(self, pos, dy=40, ms=480):
        self.closing = False
        start = QPoint(pos.x(), pos.y() + dy)
        self.setWindowOpacity(0.0)
        self.move(start)
        self.show()
        self.raise_()
        self.activateWindow()
        self._animate(start, pos, 0.0, 1.0, ms, QEasingCurve.OutCubic)

    def float_out(self, dy=18, ms=220):
        if not self.isVisible() or self.closing:
            return
        self.closing = True
        p = self.pos()
        self._animate(p, QPoint(p.x(), p.y() + dy), self.windowOpacity(), 0.0, ms, QEasingCurve.InCubic,
                      done=self._done_out)

    def _done_out(self):
        if self.closing:
            self.closing = False
            QWidget.hide(self)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.float_out()
        else:
            super().keyPressEvent(e)


# ===================================================================
class Card(FloatWindow):
    """Кремовая карточка со стрелкой к котику."""
    ARROW = 12

    def __init__(self, w, h, popup=True):
        super().__init__(w + 24, h + 24 + self.ARROW, popup)
        self.card = QRectF(12, 8, w, h)
        self.arrow = True
        self.tail_x = None                # где хвостик (по x окна); плавно догоняет цель
        self.tail_k = 1.0                 # 0..1 — длина хвостика (прячется, если Тимоша не под окном)
        self.tail_dx = 0.0                # наклон кончика к Тимоше, когда хвостик упёрся в край
        self._tail_goal = (None, 1.0, 0.0)
        self.tail_timer = QTimer(self)
        self.tail_timer.timeout.connect(self._tail_step)
    def open_over(self, cat):
        pos, self.arrow = place_above(self, cat, self.width(), self.height())
        self._tail_snap(cat, pos)
        self.float_in(pos)

    def anchored_position(self, cat):
        h = int(self.card.height()) + 24 + self.ARROW if getattr(self, "RESERVED_CARD_H", 0) else self.height()
        pos, arrow = place_above(self, cat, self.width(), h)
        return pos - QPoint(0, self.height() - h), arrow

    # ---------- хвостик к Тимоше ----------
    def _tail_goal_for(self, cat, pos):
        k = cat.k
        head = cat.mapToGlobal(QPoint(int(220 * k), int(62 * k)))
        r = self.card
        want = head.x() - pos.x()
        x = max(r.x() + 30, min(want, r.right() - 30))
        dx = max(-14.0, min(14.0, (want - x) * 0.25))
        below = head.y() > pos.y() + r.bottom() - 6
        return x, (1.0 if (below and self.arrow) else 0.0), dx

    def _tail_snap(self, cat, pos):
        self._tail_goal = self._tail_goal_for(cat, pos)
        self.tail_x, self.tail_k, self.tail_dx = self._tail_goal
        self.tail_timer.stop()

    def tail_follow(self, cat):
        """Тимоша сдвинулся (окно закреплено) — хвостик плавно поворачивается за ним."""
        if cat is None or not self.isVisible():
            return
        g = self._tail_goal_for(cat, self.pos())
        if g != self._tail_goal:
            self._tail_goal = g
            if not self.tail_timer.isActive():
                self.tail_timer.start(16)

    def _tail_step(self):
        gx, gk, gd = self._tail_goal
        cx = self.tail_x if self.tail_x is not None else gx
        nx = cx + (gx - cx) * 0.16
        nk = self.tail_k + (gk - self.tail_k) * 0.14
        nd = self.tail_dx + (gd - self.tail_dx) * 0.16
        done = abs(nx - gx) < 0.3 and abs(nk - gk) < 0.01 and abs(nd - gd) < 0.2
        if done:
            nx, nk, nd = gx, gk, gd
            self.tail_timer.stop()
        self.tail_x, self.tail_k, self.tail_dx = nx, nk, nd
        r = self.card
        self.update(QRect(0, int(r.bottom() - 30), self.width(), self.height() - int(r.bottom()) + 30))

    def _card_radius(self):
        return 12 if skin.name() == "memory" else 26

    def paintEvent(self, _):
        p = begin_clear(self)
        try:
            self._paint_card(p)
        finally:
            p.end()

    def _paint_card(self, p):
        r = self.card
        path = QPainterPath()
        rad = self._card_radius()          # T-Memory — почти прямые углы, как у экрана
        path.addRoundedRect(r, rad, rad)
        tk = self.tail_k if self.arrow else 0.0
        if tk > 0.03:
            tip = QPainterPath()
            cx = self.tail_x if self.tail_x is not None else r.center().x()
            by, ln, d = r.bottom(), self.ARROW * tk, self.tail_dx * tk
            tip.moveTo(cx - 13, by - 2)
            tip.quadTo(cx - 3 + d * 0.5, by + ln - 2, cx + d, by + ln)
            tip.quadTo(cx + 3 + d * 0.5, by + ln - 2, cx + 13, by - 2)
            tip.closeSubpath()
            path = path.united(tip)
        for i, a in enumerate((22, 14, 8, 4)):
            p.setPen(Qt.NoPen)
            sh = QColor(T.shadow); sh.setAlpha(int(a * (2.2 if T.dark else 1)))
            p.setBrush(sh)
            p.drawPath(path.translated(0, 2 + i * 2.5))
        if skin.styled():
            skin.TICK.watch_bg(self)
            p.setPen(Qt.NoPen)
            p.setBrush(CREAM)
            p.drawPath(path)
            self._paint_skin(p, path, r)
        else:
            p.setBrush(CREAM)
            p.setPen(QPen(EDGE, 1.5))
            p.drawPath(path)
        self.paint_content(p)

    def _paint_skin(self, p, path, r, *, embroidery=True):
        objects = self.bg_objects()
        scene = self._background_rect(r)
        p.save()
        bg_path, bg_rect = path, r
        if scene is not None:
            # The playlist reveals a slice of one bottom-anchored scene.
            p.translate(scene.topLeft())
            bg_path = path.translated(-scene.topLeft())
            bg_rect = QRectF(QPointF(), scene.size())
        skin.card_bg(p, bg_path, bg_rect, time.time(), objects=objects, particles=objects, obj_k=self.bg_obj_k(),
                     busy=self.bg_busy(), lagoon_player=getattr(self, "LAGOON_PLAYER_PALETTE", False),
                     body_rect=r.translated(-scene.topLeft()) if scene is not None else None, embroidery=embroidery)
        p.restore()

    def bg_objects(self):
        return True

    def _background_rect(self, card):
        return None

    def bg_obj_k(self):
        return 1.0

    def bg_busy(self):
        return False

    def paint_content(self, p):
        pass


# ===================================================================
class Pinnable:
    """2.25.1: «Закрепить над Тимошей» / «Отцепить от Тимоши» — как у чата, для погоды, игр и «Напомнить».
    ПКМ по свободному месту окна — меню. За любое свободное место (не кнопка, не поле игры — см. pin_active)
    окно можно перетащить, как плеер: оно плывёт на пружинке; поднесёшь к Тимоше —
    примагнитится, отпустишь подальше — останется там (отцепится). Всплывашка (Popup), пока закреплена или
    отцеплена, становится обычным окном поверх всех — иначе клик мимо закрыл бы её."""
    PIN_PASS = ()                       # имена дочерних виджетов-«подложек», сквозь которые тоже можно тянуть

    def pin_setup(self, key, as_popup):
        self.pin_key = key
        self._pn_popup = bool(as_popup)          # обычное состояние окна — всплывашка (закрывается кликом мимо)?
        self._pn_mode = "tool"
        if as_popup:
            # 2.26.1: всегда обычное окно поверх всех, как плеер. «Клик мимо — закрыться» делаем сами
            # (_pn_outside), поэтому тип окна никогда не меняется на лету и Windows не мигает им.
            self.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self._pn_shown = 0.0
        self._pn_out = QTimer(self)
        self._pn_out.timeout.connect(self._pn_outside)
        self.free = self.stick = self.docked = False
        self.free_pos = None
        self._pn_press = None
        self._pn_cwd = None
        self._pn_hand = False
        self._pn_pos = self._pn_tgt = QPointF(0, 0)
        self._pn_vel = QPointF(0, 0)
        self._pn_t = time.time()
        self._pn_timer = QTimer(self)
        self._pn_timer.timeout.connect(self._pn_step)
        self.pn_menu = PillMenu(self)
        self.pn_menu.picked.connect(self._pn_pick)
        self.pin_load()

    # ---------- настройки ----------
    def _pn_set(self):
        return getattr(getattr(self, "cat", None), "settings", None)

    def pin_load(self):
        st = self._pn_set()
        if st is None:
            return

        def flag(v):
            return v is True or str(v).lower() in ("true", "1")
        self.free = flag(st.value(self.pin_key + "_free", False))
        self.stick = flag(st.value(self.pin_key + "_stick", False)) and not self.free
        self.docked = flag(st.value(self.pin_key + "_docked", False))
        self.free_pos = None
        try:
            x, y = str(st.value(self.pin_key + "_pos", "") or "").split(",")
            self.free_pos = QPoint(int(x), int(y))
        except (TypeError, ValueError):
            pass

    def _pn_save(self):
        st = self._pn_set()
        if st is None:
            return
        st.setValue(self.pin_key + "_free", "true" if self.free else "false")
        st.setValue(self.pin_key + "_stick", "true" if self.stick else "false")
        st.setValue(self.pin_key + "_docked", "true" if self.docked else "false")
        if self.free_pos is not None:
            st.setValue(self.pin_key + "_pos", "%d,%d" % (self.free_pos.x(), self.free_pos.y()))

    # ---------- режимы ----------
    @property
    def pinned(self):
        return self.free or self.stick

    def follows_cat(self):
        return self.stick or (self.free and self.docked)

    def _pn_apply_flags(self, after=None):
        """2.26.1: тип окна больше не меняется (было Popup ↔ Tool — отсюда мигание). Закреплённое или отцеплённое
        окно просто перестаёт закрываться кликом мимо."""
        self._pn_watch()
        if after:
            after()

    # ---------- клик мимо — закрыться ----------
    def _pn_dismiss_on_outside(self):
        return self._pn_popup and not self.pinned

    def _pn_watch(self):
        if self._pn_dismiss_on_outside() and self.isVisible() and not self.closing:
            if not self._pn_out.isActive():
                self._pn_out.start(40)
        else:
            self._pn_out.stop()

    def _pn_content_contains(self, pt):
        return self.frameGeometry().contains(pt)

    def _pn_inside_mine(self, pt):
        if self._pn_content_contains(pt):
            return True
        for w in self.findChildren(QWidget):              # свои всплывашки (меню, выбор даты…) — не «мимо»
            if w.isWindow() and w.isVisible() and w.frameGeometry().contains(pt):
                return True
        return False

    def _pn_close_outside(self):
        self.hidden_at = time.time()            # клик по Тимоше в этот момент не откроет облачка заново
        self.float_out()

    def _pn_outside(self):
        if not self.isVisible() or self.closing or not self._pn_dismiss_on_outside():
            self._pn_out.stop()
            return
        if time.time() - self._pn_shown < 0.3:
            return
        import winsys
        if winsys.mouse_down() and not self._pn_inside_mine(QCursor.pos()):
            self._pn_close_outside()

    def showEvent(self, e):
        super().showEvent(e)
        self._pn_shown = time.time()
        self._pn_watch()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self._pn_dismiss_on_outside() and not self.isActiveWindow() and \
                self.isVisible() and not self.closing and time.time() - self._pn_shown > 0.3 and \
                not self._pn_inside_mine(QCursor.pos()):
            self._pn_close_outside()             # переключились на другое окно — уходим, как плеер

    def pin_open(self, cat, focus=None):
        """Открыть над Тимошей — или на своём месте, если окно отцеплено."""
        self.pin_load()
        self._pn_apply_flags()
        if self.isVisible() and self.pinned and not self.closing:
            self.raise_()
            self.activateWindow()
            if focus is not None:
                focus.setFocus()
            return
        pos, self.arrow = self.anchored_position(cat)
        self._tail_snap(cat, pos)
        if self.free and not self.docked and self.free_pos is not None:
            pos = self._pn_fit(self.free_pos)
            self.arrow = False
        self.float_in(pos)
        if focus is not None:
            focus.setFocus()

    def open_over(self, cat):
        self.pin_open(cat)

    def follow_cat(self):
        cat = getattr(self, "cat", None)
        if not self.isVisible() or not self.follows_cat() or cat is None or self._pn_cwd is not None or self.closing:
            return
        if self.anim is not None and self.anim.state() == QAbstractAnimation.Running:
            self.anim.stop()
            self.setWindowOpacity(1.0)
        home, self.arrow = self.anchored_position(cat)
        if home != self.pos():
            self.move(home)
        self.tail_follow(cat)

    def _pn_fit(self, pt):
        scr = QGuiApplication.screenAt(pt + QPoint(self.width() // 2, 20)) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        return QPoint(max(a.left(), min(pt.x(), a.right() - self.width())),
                      max(a.top(), min(pt.y(), a.bottom() - self.height())))

    def _pn_glide_home(self, ms=380):
        home, self.arrow = self.anchored_position(self.cat)
        self._tail_goal = Card._tail_goal_for(self, self.cat, home)
        self.tail_timer.start(16)
        self._animate(self.pos(), home, self.windowOpacity(), 1.0, ms, QEasingCurve.OutCubic)

    def set_stick(self, on):
        self.stick = bool(on)
        if on:
            self.free = self.docked = False
        self._pn_save()
        self._pn_apply_flags(after=(self._pn_glide_home if on and self.isVisible() else None))

    def set_free(self, on):
        self.free = bool(on)
        self.stick = False
        self.docked = False
        if on:
            self.free_pos = self.pos()
            self.arrow = False
            self._tail_goal = (self._tail_goal[0], 0.0, 0.0)
            self.tail_timer.start(16)
        self._pn_save()
        self._pn_apply_flags(after=((lambda: self._pn_glide_home(460)) if not on and self.isVisible() else None))

    def _pn_near_home(self):
        h = place_above(self, self.cat, self.width(), self.height())[0]
        return math.hypot(self.x() - h.x(), self.y() - h.y()) < 110

    def _pn_items(self):
        if self.free:
            return [("!stick", _tr("Закрепить над Тимошей"), "pin", False),
                    ("free", _tr("Вернуть к Тимоше"), "cathead", False)]
        return [("stick", _tr("Закрепить над Тимошей"), "pin", self.stick),
                ("free", _tr("Отцепить от Тимоши"), "detach", False)]

    def _pn_pick(self, key):
        if key == "stick":
            self.set_stick(not self.stick)
        elif key == "free":
            self.set_free(not self.free)

    # ---------- перетаскивание за любое свободное место (на пружинке, как у плеера и чата) ----------
    def pin_active(self, pos):
        """Окно говорит, что в этой точке — своя активная зона (поле игры и т. п.). По умолчанию — нет."""
        return False

    def _pn_in_head(self, pos):
        """Свободное место: внутри карточки, не на кнопке/поле ввода и не в активной зоне окна."""
        c = self.card
        if not c.contains(pos) or self.pin_active(pos):
            return False
        ch = self.childAt(QPoint(int(pos.x()), int(pos.y())))
        if ch is None:
            return True
        return any(ch is getattr(self, n, None) for n in self.PIN_PASS)

    def event(self, e):
        t = e.type()
        try:
            if t == QEvent.MouseButtonPress and self._pn_press_ev(e):
                return True
            if t == QEvent.MouseMove:
                if self._pn_move_ev(e):
                    return True
                self._pn_cursor(e.position())
            if t == QEvent.MouseButtonRelease and self._pn_release_ev(e):
                return True
        except AttributeError:          # окно ещё не до конца создано
            pass
        return super().event(e)

    def _pn_press_ev(self, e):
        if self.pn_menu.isVisible():
            self.pn_menu.fade()
        pos = e.position()
        if not self._pn_in_head(pos):
            return False
        if e.button() == Qt.RightButton:
            self.pn_menu.popup(pos, self._pn_items())
            return True
        if e.button() == Qt.LeftButton and self.free:       # 2.26: двигать — только отцеплённое окно (как плеер)
            self._pn_press = e.globalPosition().toPoint()
        return False

    def _pn_move_ev(self, e):
        if self._pn_press is not None and self._pn_cwd is None and (e.buttons() & Qt.LeftButton) and \
                (e.globalPosition().toPoint() - self._pn_press).manhattanLength() > 4:
            self._pn_cwd = self._pn_press - self.pos()
            self._pn_pos = QPointF(self.pos())
            self._pn_tgt = QPointF(self.pos())
            self._pn_vel = QPointF(0, 0)
            self._pn_t = time.time()
            self.docked = False
            self._pn_timer.start(16)
        if self._pn_cwd is not None:
            if not (e.buttons() & Qt.LeftButton):
                self._pn_cwd = None
                self._pn_press = None
                return True
            self._pn_tgt = QPointF(e.globalPosition().toPoint() - self._pn_cwd)
            return True
        return False

    def _pn_cursor(self, pos):
        """Отцеплённое окно: над свободным местом — «ладошка», чтобы было видно, что его можно взять."""
        want = self.free and self._pn_cwd is None and self._pn_in_head(pos)
        if want != self._pn_hand:
            self._pn_hand = want
            if want:
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()

    def _pn_release_ev(self, e):
        dragging = self._pn_cwd is not None
        self._pn_press = None
        self._pn_cwd = None                 # окно доплывёт до места и тогда решит, примагнититься ли
        return dragging

    def _pn_step(self):
        now = time.time()
        dt = min(0.033, max(0.001, now - self._pn_t))
        self._pn_t = now
        d = self._pn_tgt - self._pn_pos
        if self._pn_cwd is None and abs(d.x()) < 0.5 and abs(d.y()) < 0.5 and \
                abs(self._pn_vel.x()) + abs(self._pn_vel.y()) < 8:
            self.move(int(round(self._pn_tgt.x())), int(round(self._pn_tgt.y())))
            self._pn_timer.stop()
            self._pn_done()
            return
        self._pn_vel = self._pn_vel + (d * 170.0 - self._pn_vel * 17.0) * dt
        self._pn_pos = self._pn_pos + self._pn_vel * dt
        np = QPoint(int(round(self._pn_pos.x())), int(round(self._pn_pos.y())))
        if np != self.pos():                       # двигаем окно, но не перерисовываем его без нужды
            self.move(np)

    def _pn_done(self):
        """Отцеплённое окно доплыло: у Тимоши — примагничивается и ездит с ним, подальше — ждёт на своём месте."""
        if self._pn_near_home():
            self.docked = True
            self._pn_glide_home(320)
        else:
            self.docked = False
            self.arrow = False
            self.free_pos = self.pos()
        self._pn_save()


# ---------------- маленькие виджеты ----------------
class IconButton(QWidget):
    clicked = Signal()

    def __init__(self, icon, size, parent=None, bg=SOFT, fg=T.icon, icon_size=None,
                 hover_bg=None, glow=False, stroke=2.1):
        super().__init__(parent)
        self.icon, self.bg, self.fg, self.glow, self.stroke = icon, bg, fg, glow, stroke
        self.hover_bg = hover_bg          # None — считаем от фона в момент рисования (тема могла смениться)
        self.icon_size = icon_size or size * 0.48
        self.hover = False
        self.down = False
        self.active = False
        self.dim = False                  # «недоступно»: бледная и не нажимается
        self.badge = ""                   # маленькая цифра в уголке (повтор одного трека — «1»)
        self.pulse = 0.0                  # 0..1 — «волна» вокруг кнопки (громкость голоса)
        self.setFixedSize(size + (12 if glow else 0), size + (12 if glow else 0))
        self.size_ = size
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.rv = Reveal(self, radius=size * 0.9)

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.down = False; self.update()
        self.rv.leave()

    def mouseMoveEvent(self, e):
        if not self.dim:
            self.rv.move(e.position())

    def mousePressEvent(self, e):
        self.down = True; self.update()

    def mouseReleaseEvent(self, e):
        was = self.down
        self.down = False; self.update()
        if was and not self.dim and self.rect().contains(e.position().toPoint()):
            click_sfx()
            self.clicked.emit()

    def set_size(self, size, icon_size):
        if size == self.size_:
            return
        self.size_, self.icon_size = size, icon_size
        g = 12 if self.glow else 0
        self.setFixedSize(size + g, size + g)
        self.rv.r = size * 0.9
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.dim:
            p.setOpacity(0.38)
        s = self.size_ * (0.94 if self.down and not self.dim else 1.0) - 4    # запас 2 px: обводка и свечение не обрезаются
        c = QPointF(self.width() / 2, self.height() / 2)
        if self.glow:
            warm = skin.name() == "maslenitsa"
            glow_center = c if not warm and self.icon in ("play", "pause") else c + QPointF(0, 3)
            for i, a in enumerate((40, 24, 12)):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(244, 190, 80, a) if warm else QColor(217, 112, 126, a))
                p.drawEllipse(glow_center, s / 2 + 1 + i * 1.5, s / 2 + 1 + i * 1.5)
        p.setPen(Qt.NoPen)
        if self.pulse > 0.01:
            ring = QColor(PINK); ring.setAlphaF(0.35 * self.pulse)
            p.setBrush(ring)
            rr = min(s / 2 + 1 + 5 * self.pulse, min(self.width(), self.height()) / 2 - 0.5)
            p.drawEllipse(c, rr, rr)
        if self.active:
            p.setBrush(T.accent_soft2 if self.hover else T.accent_soft)
        else:
            hb = self.hover_bg if self.hover_bg is not None else \
                (self.bg.lighter(118) if T.dark else self.bg.darker(106))
            p.setBrush(hb if self.hover else self.bg)
        sun = skin.name() == "maslenitsa" and self.glow and self.icon in ("play", "pause")
        isz = self.icon_size * (0.94 if self.down else 1.0)
        if sun:                                   # 3.1: солнышко из макета — восемь лучей и светлый диск
            R = (min(self.width(), self.height()) / 2 - 1.5) * (0.95 if self.down and not self.dim else 1.0)
            skin.draw_folk_sun(p, c, R, None, disk=True, hover=self.hover or self.rv.a > 0.18)
            cp = QPainterPath()
            cp.addEllipse(c, R * 0.5, R * 0.5)
            self.rv.paint(p, cp, QColor("#f4c95d"), 1.0)
            p.setPen(Qt.NoPen)
            isz *= 0.82
            draw_icon(p, self.icon, QRectF(c.x() - isz / 2, c.y() - isz / 2, isz, isz), QColor("#7e1020"), self.stroke)
        else:
            p.drawEllipse(c, s / 2, s / 2)
            cp = QPainterPath()
            cp.addEllipse(c, s / 2, s / 2)
            on_accent = self.bg is PINK
            self.rv.paint(p, cp, T.accent, 1.0, ("#ffffff", "#ffffff") if on_accent else None)
            p.setPen(Qt.NoPen)
            draw_icon(p, self.icon, QRectF(c.x() - isz / 2, c.y() - isz / 2, isz, isz),
                      PINK_D if self.active else self.fg, self.stroke)
        if self.badge:
            bc = QPointF(self.width() - 7, 7)
            p.setPen(Qt.NoPen)
            p.setBrush(PINK_D)
            p.drawEllipse(bc, 6.5, 6.5)
            p.setPen(T.on_accent)
            p.setFont(font(9, QFont.Bold))
            p.drawText(QRectF(bc.x() - 6.5, bc.y() - 6.5, 13, 13), Qt.AlignCenter, self.badge)


class Glowing:
    """Подсветка за курсором для любого виджета (плавно появляется за 0.2 с, гаснет за 0.6 с).
    poll=True — для строк, где мышь бывает над вложенными виджетами."""

    def _glow_init(self, radius=80, poll=False):
        self.setMouseTracking(True)
        self.rv = Reveal(self, radius=radius)
        self._gpoll = None
        if poll:
            self._gpoll = QTimer(self)
            self._gpoll.timeout.connect(self._glow_poll)

    def _glow_poll(self):
        from PySide6.QtGui import QCursor
        pt = self.mapFromGlobal(QCursor.pos())
        if self.rect().contains(pt):
            if pt != self.__dict__.get("_gp_last"):          # 2.24b: мышь стоит — не дёргаем перерисовку
                self._gp_last = pt
                self.rv.move(QPointF(pt))
        else:
            self._gp_last = None
            self._glow_off()

    def _glow_off(self):
        if self._gpoll is not None:
            self._gpoll.stop()
        self.rv.leave()

    def enterEvent(self, e):
        if self._gpoll is not None:
            self._gpoll.start(16)                # следит за курсором так же часто, как карточки стилей

    def leaveEvent(self, e):
        self._glow_off()

    def mouseMoveEvent(self, e):
        self.rv.move(e.position())


class Toggle(Glowing, QWidget):
    toggled = Signal(bool)

    def __init__(self, on, parent=None):
        super().__init__(parent)
        self._glow_init(46)
        self.on = on
        self.pos_ = 1.0 if on else 0.0
        self.setFixedSize(44, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)

    def _step(self, v):
        self.pos_ = v
        self.update()

    def set_on(self, on, emit=True):
        self.on = on
        self.anim.stop()
        self.anim.setStartValue(self.pos_)
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()
        if emit:
            self.toggled.emit(on)

    def mouseReleaseEvent(self, e):
        click_sfx()
        self.set_on(not self.on)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        off, on = T.tog_off, T.accent
        t = self.pos_
        bg = QColor(int(off.red() + (on.red() - off.red()) * t), int(off.green() + (on.green() - off.green()) * t),
                    int(off.blue() + (on.blue() - off.blue()) * t))
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(1, 1, 42, 24), 12, 12)
        x = 4 + 18 * t
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(QRectF(x, 5, 18, 18))
        if skin.name() == "memory":           # 2.19: в T-Memory кругляшок не сливается с неоновой дорожкой
            k0, k1 = QColor("#e9fbff"), QColor("#071316")
            p.setBrush(QColor(int(k0.red() + (k1.red() - k0.red()) * t), int(k0.green() + (k1.green() - k0.green()) * t),
                              int(k0.blue() + (k1.blue() - k0.blue()) * t)))
            p.setPen(QPen(QColor(143, 233, 255, int(90 + 165 * t)), 1.6))
            p.drawEllipse(QRectF(x, 4, 18, 18))
            p.setPen(QPen(QColor(143, 233, 255, 170), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(1.5, 1.5, 41, 23), 11.5, 11.5)
            p.setPen(Qt.NoPen)
        else:
            p.setBrush(T.knob)
            p.drawEllipse(QRectF(x, 4, 18, 18))
        gp = QPainterPath()
        gp.addRoundedRect(QRectF(1, 1, 42, 24), 12, 12)
        self.rv.paint(p, gp, T.accent, 0.9)


class Segmented(Glowing, QWidget):
    changed = Signal(int)

    def __init__(self, options, index, parent=None):
        super().__init__(parent)
        self.opts, self.index = options, index
        self.disabled = set()             # номера вариантов, которые сейчас нельзя выбрать
        self._glow_init(70)
        self.f = font(12)
        self.fb = font(12, QFont.DemiBold)
        fm = QFontMetrics(self.fb)
        self.widths = [fm.horizontalAdvance(o) + 22 for o in options]
        self.setFixedSize(sum(self.widths) + 6, 30)
        self.setCursor(Qt.PointingHandCursor)

    def set_index(self, i):
        self.index = i
        self.update()

    def set_options(self, options):
        """2.26.6: поменять подписи (например «Плеер» ↔ «Сервисы»), ширина подстраивается."""
        if list(options) == list(self.opts):
            return
        self.opts = list(options)
        fm = QFontMetrics(self.fb)
        self.widths = [fm.horizontalAdvance(o) + 22 for o in self.opts]
        self.setFixedSize(sum(self.widths) + 6, 30)
        self.update()

    def mouseReleaseEvent(self, e):
        x = e.position().x() - 3
        for i, w in enumerate(self.widths):
            if x < w:
                if i in self.disabled:
                    return
                if i != self.index:
                    self.index = i
                    self.update()
                    click_sfx()
                    self.changed.emit(i)
                return
            x -= w

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(SOFT)
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 15, 15)
        x = 3
        for i, (o, w) in enumerate(zip(self.opts, self.widths)):
            r = QRectF(x, 3, w, self.height() - 6)
            if i == self.index:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 22))
                p.drawRoundedRect(r.translated(0, 1), 12, 12)
                p.setBrush(T.seg_on)
                p.drawRoundedRect(r, 12, 12)
                p.setPen(INK)
                p.setFont(self.fb)
            else:
                p.setPen(T.seg_off)
                p.setFont(self.f)
            p.setOpacity(0.35 if i in self.disabled else 1.0)
            p.drawText(r, Qt.AlignCenter, o)
            p.setOpacity(1.0)
            x += w
        gp = QPainterPath()
        gp.addRoundedRect(QRectF(0, 0, self.width(), self.height()), 15, 15)
        self.rv.paint(p, gp, T.accent, 0.9)


class PillButton(QWidget):
    clicked = Signal()

    def __init__(self, label, icon, danger=False, parent=None, primary=False, *, click_sound=True):
        super().__init__(parent)
        self.label, self.icon, self.danger, self.primary = label, icon, danger, primary
        self.click_sound = click_sound
        self.dim = False
        self.setFixedHeight(40)
        self.hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.f = font(13, QFont.DemiBold)
        self.setMouseTracking(True)
        self.rv = Reveal(self, radius=70)

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()
        self.rv.leave()

    def mouseMoveEvent(self, e):
        if not self.dim:
            self.rv.move(e.position())

    def mouseReleaseEvent(self, e):
        if not self.dim and self.rect().contains(e.position().toPoint()):
            if self.click_sound:
                click_sfx()
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.dim:
            p.setOpacity(0.45)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.primary:
            edge = bg = PINK_D if self.hover else PINK
            fg = T.on_accent
        elif self.danger:
            edge = T.danger_edge_h if self.hover else T.danger_edge
            bg = T.danger_bg_h if self.hover else T.btn_bg
            fg = T.danger
        else:
            edge = T.neutral_edge_h if self.hover else T.neutral_edge
            bg = T.btn_bg_h if self.hover else T.btn_bg
            fg = T.text
        p.setPen(QPen(edge, 1.5))
        p.setBrush(bg)
        rad = min(19.0, r.height() / 2)
        p.drawRoundedRect(r, rad, rad)
        rp = QPainterPath()
        rp.addRoundedRect(r, rad, rad)
        self.rv.paint(p, rp, T.danger if self.danger else T.accent, 0.8 if self.primary else 1.0)
        w = QFontMetrics(self.f).horizontalAdvance(self.label) + 24
        x0 = r.center().x() - w / 2
        draw_icon(p, self.icon, QRectF(x0, r.center().y() - 8, 16, 16), fg, 2.3)
        p.setFont(self.f)
        p.setPen(fg)
        p.drawText(QRectF(x0 + 24, r.y(), w, r.height()), Qt.AlignVCenter, self.label)


# ===================================================================
class VolSlider(QWidget):
    """Ползунок громкости: клик — бегунок плавно доезжает ровно туда, тянуть — идёт за мышкой.
    Кругляшок никогда не вылезает за края."""
    valueChanged = Signal(int)
    R = 7

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lo, self.hi = 0, 100
        self.v = 0.0
        self.goal = None
        self.down = False
        self.hover = False
        self.fast = False
        self._last = time.time()
        self.setFixedHeight(20)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.t = QTimer(self)
        self.t.timeout.connect(self._step)

    def setRange(self, lo, hi):
        self.lo, self.hi = lo, hi

    def value(self):
        return int(round(self.goal if self.goal is not None else self.v))

    def isSliderDown(self):
        return self.down or self.goal is not None

    def setValue(self, v):
        v = max(self.lo, min(self.hi, float(v)))
        if self.signalsBlocked():             # обновление извне (громкость изменили в Windows) — сразу
            self.v, self.goal = v, None
            self.update()
            return
        self.fast = False
        self._go(v)

    def _go(self, v):
        self.goal = v
        if not self.t.isActive():
            self._last = time.time()
            self.t.start(16)

    def _step(self):
        if self.goal is None:
            self.t.stop()
            return
        now = time.time()
        dt = min(0.05, now - self._last)
        self._last = now
        nv = self.v + (self.goal - self.v) * min(1.0, dt * (30 if self.fast else 11))
        done = abs(self.goal - nv) < 0.5
        if done:
            nv = self.goal
        old = int(round(self.v))
        self.v = nv
        if done:
            self.goal = None
            if not self.down:
                self.t.stop()
        if int(round(nv)) != old or done:
            self.valueChanged.emit(int(round(nv)))
        self.update()

    def _val_at(self, x):
        w = max(1.0, self.width() - 2 * self.R)
        f = max(0.0, min(1.0, (x - self.R) / w))
        return self.lo + f * (self.hi - self.lo)

    def mousePressEvent(self, e):
        if not self.isEnabled():
            return
        self.down = True
        self.fast = False                     # клик: плавно доезжает до места
        self._go(self._val_at(e.position().x()))

    def mouseMoveEvent(self, e):
        if self.down:
            self.fast = True                  # тянем: идёт за мышкой
            self._go(self._val_at(e.position().x()))

    def mouseReleaseEvent(self, e):
        self.down = False

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.4)
        R = self.R
        cy = self.height() / 2
        w = self.width() - 2 * R
        if w < 4:
            return
        f = (self.v - self.lo) / max(1, (self.hi - self.lo))
        p.setPen(Qt.NoPen)
        p.setBrush(T.track)
        p.drawRoundedRect(QRectF(R, cy - 2.5, w, 5), 2.5, 2.5)
        p.setBrush(PINK)
        p.drawRoundedRect(QRectF(R, cy - 2.5, w * f, 5), 2.5, 2.5)
        kx = R + w * f
        big = self.hover or self.down
        if big:
            gl = QColor(PINK); gl.setAlpha(60)
            p.setBrush(gl)
            p.drawEllipse(QPointF(kx, cy), R, R)
        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(PINK, 2.2))
        p.drawEllipse(QPointF(kx, cy), R - 1.6 if big else R - 2.4, R - 1.6 if big else R - 2.4)


# ===================================================================
class TrackList(QWidget):
    """Плейлист: клик — играть, тянуть — поменять порядок. Взятая строка парит за курсором,
    остальные плавно расступаются, отпустил — мягко встаёт на место (как плитки сервисов)."""
    picked = Signal(int)
    moved = Signal(int, int)
    ROW = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items, self.tips, self.cur = [], [], -1
        self.scroll = self.scroll_t = 0.0
        self.hover = -1
        self.press = None
        self.drag = None
        self.grab = 0.0
        self.cy = 0.0
        self.drag_y = self.drag_ty = 0.0
        self.tilt = 0.0
        self.off = []
        self.f, self.fb = font(13), font(13, QFont.DemiBold)
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self._t = time.time()

    # ---- данные ----
    def set_items(self, items, cur, tips=None, center=False):
        changed = list(items) != self.items
        self.items = list(items)
        self.tips = list(tips or [])
        self.cur = cur
        if changed or len(self.off) != len(self.items):
            self.off = [0.0] * len(self.items)
        if center and 0 <= cur < len(self.items) and self.drag is None:
            self.scroll_t = self._clamp(cur * self.ROW - self.height() / 2 + self.ROW / 2)
            self._kick()
        self.scroll_t = self._clamp(self.scroll_t)
        self.update()

    def _max(self):
        return max(0.0, len(self.items) * self.ROW - self.height())

    def _clamp(self, v):
        return max(0.0, min(self._max(), v))

    def _row_at(self, y):
        r = int((y + self.scroll) // self.ROW)
        return r if 0 <= r < len(self.items) else -1

    def _kick(self):
        if not self.timer.isActive():
            self._t = time.time()
            self.timer.start(16)

    def _slot(self):
        return max(0, min(len(self.items) - 1, int(self.drag_y // self.ROW)))

    # ---- кадр ----
    def _step(self):
        now = time.time()
        dt = min(0.05, now - self._t)
        self._t = now
        moving = False
        if self.drag is not None:                       # у краёв — сама прокручивается
            h = self.height()
            if self.cy < 26:
                self.scroll_t = self._clamp(self.scroll_t - (26 - self.cy) * 0.6)
            elif self.cy > h - 26:
                self.scroll_t = self._clamp(self.scroll_t + (self.cy - h + 26) * 0.6)
        ds = self.scroll_t - self.scroll
        if abs(ds) > 0.3:
            self.scroll += ds * min(1.0, dt * 14)
            moving = True
        else:
            self.scroll = self.scroll_t
        if self.drag is not None:
            self.drag_ty = max(self.ROW / 2, min(len(self.items) * self.ROW - self.ROW / 2, self.cy + self.scroll - self.grab))
            prev = self.drag_y
            self.drag_y += (self.drag_ty - self.drag_y) * min(1.0, dt * 20)
            want = max(-4.0, min(4.0, (self.drag_y - prev) / max(dt, 0.001) * 0.012))
            self.tilt += (want - self.tilt) * min(1.0, dt * 10)
            moving = True
        else:
            self.tilt += (0.0 - self.tilt) * min(1.0, dt * 10)
        slot = self._slot() if self.drag is not None else -1
        for i in range(len(self.off)):
            t = 0.0
            if self.drag is not None and i != self.drag:
                if self.drag < i <= slot:
                    t = -self.ROW
                elif slot <= i < self.drag:
                    t = self.ROW
            d = t - self.off[i]
            if abs(d) > 0.2:
                self.off[i] += d * min(1.0, dt * 15)
                moving = True
            else:
                self.off[i] = t
        if abs(self.tilt) > 0.05:
            moving = True
        self.update()
        if not moving:
            self.timer.stop()

    # ---- мышь ----
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        r = self._row_at(e.position().y())
        if r >= 0:
            self.press = (r, e.position().y())

    def mouseMoveEvent(self, e):
        y = e.position().y()
        self.cy = y
        if self.press is not None and self.drag is None and (e.buttons() & Qt.LeftButton) and abs(y - self.press[1]) > 5:
            r = self.press[0]
            self.drag = r
            self.drag_y = self.drag_ty = r * self.ROW + self.ROW / 2
            self.grab = self.press[1] + self.scroll - self.drag_y
            self.setCursor(Qt.ClosedHandCursor)
        if self.drag is not None:
            self._kick()
            return
        h = self._row_at(y)
        if h != self.hover:
            self.hover = h
            self.setToolTip(self.tips[h] if 0 <= h < len(self.tips) else "")
            self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            a, b = self.drag, self._slot()
            land = (self.drag_y - self.ROW / 2) - b * self.ROW
            self.drag = None
            self.press = None
            self.setCursor(Qt.ArrowCursor)
            self.off = [0.0] * len(self.items)
            if a != b:
                self.moved.emit(a, b)
            if 0 <= b < len(self.off):
                self.off[b] = land                       # отпущенная строка мягко встаёт на место
            self._kick()
            return
        if self.press is not None:
            r = self._row_at(e.position().y())
            if r == self.press[0]:
                self.picked.emit(r)
        self.press = None

    def wheelEvent(self, e):
        self.scroll_t = self._clamp(self.scroll_t - e.angleDelta().y() / 120 * self.ROW * 1.6)
        self._kick()

    def leaveEvent(self, e):
        if self.hover != -1:
            self.hover = -1
            self.update()

    # ---- рисование ----
    def _row(self, p, i, y, lifted=False):
        r = QRectF(4, y + 2, self.width() - 14, self.ROW - 4)
        p.setPen(Qt.NoPen)
        if lifted:
            for k, a in enumerate((34, 20, 10)):
                sh = QColor(T.shadow); sh.setAlpha(a)
                p.setBrush(sh)
                p.drawRoundedRect(r.translated(0, 3 + k * 2), 10, 10)
            p.setBrush(T.bg)
            p.drawRoundedRect(r, 10, 10)
            p.setPen(QPen(PINK, 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 10, 10)
        elif i == self.cur:
            p.setBrush(T.accent_soft)
            p.drawRoundedRect(r, 10, 10)
        elif i == self.hover:
            hb = QColor(PINK); hb.setAlphaF(0.14)
            p.setBrush(hb)
            p.drawRoundedRect(r, 10, 10)
        cur = i == self.cur
        p.setFont(self.fb if cur else self.f)
        p.setPen(PINK_D if cur else T.text)
        txt = QFontMetrics(p.font()).elidedText(self.items[i], Qt.ElideRight, int(r.width() - 20))
        p.drawText(r.adjusted(10, 0, -10, 0), Qt.AlignVCenter, txt)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setClipRect(self.rect())
        h = self.height()
        for i in range(len(self.items)):
            if i == self.drag:
                continue
            y = i * self.ROW - self.scroll + (self.off[i] if i < len(self.off) else 0.0)
            if y > h or y + self.ROW < 0:
                continue
            self._row(p, i, y)
        if self.drag is not None:
            y = self.drag_y - self.ROW / 2 - self.scroll
            p.save()
            c = QPointF(self.width() / 2, y + self.ROW / 2)
            p.translate(c)
            p.rotate(self.tilt)
            p.scale(1.02, 1.02)
            p.translate(-c)
            self._row(p, self.drag, y, lifted=True)
            p.restore()
        mx = self._max()
        if mx > 0:                                       # тонкая полоска прокрутки
            vis = h / (h + mx)
            bh = max(24.0, h * vis)
            by = (h - bh) * (self.scroll / mx)
            sc = QColor(T.scroll)
            p.setPen(Qt.NoPen)
            p.setBrush(sc)
            p.drawRoundedRect(QRectF(self.width() - 5, by, 3, bh), 1.5, 1.5)



class EqBars(QWidget):
    """«Тимоша слушает с тобой»: маленький эквалайзер в такт музыке.
    level() — громкость сейчас (0..1) или None (тогда просто «пританцовывает»)."""
    N = 7

    def __init__(self, level, playing, parent=None, label=None):
        super().__init__(parent)
        self.level, self.playing = level, playing
        self.label = label or (lambda: _tr("Тимоша слушает с тобой"))
        self.h = [0.15] * self.N
        self.gain = 0.25           # автоусиление: под самую громкую точку последних секунд
        self.quiet = 0.0           # сколько уже «играет», а уровень нулевой
        self.f = font(12)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.setFixedSize(186, 24)

    def showEvent(self, e):
        self.timer.start(33 if self.height() > 24 else 50)

    def hideEvent(self, e):
        self.timer.stop()

    def resizeEvent(self, e):
        interval = 33 if self.height() > 24 else 50
        if self.timer.isActive() and self.timer.interval() != interval:
            self.timer.start(interval)

    def _tick(self):
        t = time.time()
        step = self.timer.interval() / 50 or 1.0
        on = self.playing()
        lv = self.level() if on else 0.0
        if on and lv is not None:
            self.quiet = self.quiet + 0.05 * step if lv < 0.004 else 0.0
            self.gain = max(lv, self.gain * 0.995 ** step, 0.08)
            lv = min(1.0, lv / self.gain)
        if lv is None or (on and self.quiet > 0.35):   # уровень не знаем (или он «молчит») — пританцовывает
            lv = 0.55 + 0.25 * math.sin(t * 2.1)
        lv = min(1.0, lv ** 0.72 * 1.25) if on else 0.0
        for i in range(self.N):
            wob = 0.5 + 0.5 * math.sin(t * (7.3 + i * 1.9) + i * 2.4) * math.sin(t * (3.1 + i * 0.7))
            target = 0.12 + 0.88 * lv * (0.18 + 0.82 * wob) if on else 0.12
            decay = 0.45 if target > self.h[i] else 0.75
            self.h[i] += (target - self.h[i]) * (1 - decay ** step)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.playing()
        p.setPen(Qt.NoPen)
        p.setBrush(PINK if on else T.hint)
        if self.height() > 24:
            from PySide6.QtGui import QGradient, QLinearGradient
            panel = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            folk = skin.name() == "maslenitsa"
            if folk:                               # 3.1: на льне — тёплая подложка с золотой кромкой
                p.setPen(QPen(QColor(216, 154, 43, 70), 1))
                p.setBrush(QColor(255, 244, 214, 120))
            else:
                p.setPen(QPen(QColor(255, 255, 255, 30), 1))
                p.setBrush(QColor(0, 0, 0, 34))
            p.drawRoundedRect(panel, 13, 13)
            p.setPen(Qt.NoPen)
            accent = QColor("#e9ad3e" if on and folk else (PINK if on else T.hint))
            count = 36
            step = (self.width() - 24) / count
            width = max(2.0, step * (0.62 if folk else 0.56))
            bottom = self.height() - 10
            gradient = QLinearGradient(0, 0, 0, 1)
            gradient.setCoordinateMode(QGradient.ObjectBoundingMode)
            if folk and on:                        # светлый верх, тёплое золото к низу — как свечка
                gradient.setColorAt(0, QColor("#fff6cf"))
                gradient.setColorAt(0.35, QColor("#f8d878"))
                gradient.setColorAt(1, QColor("#e9a93a"))
            else:
                foot = QColor(accent)
                foot.setAlpha(42 if on else 90)
                gradient.setColorAt(0, accent.lighter(113))
                gradient.setColorAt(0.55, accent)
                gradient.setColorAt(1, foot)
            halo = QColor(246, 196, 83, 55) if folk else QColor(accent)
            if not folk:
                halo.setAlpha(34)
            for i in range(count):
                phase = i * (self.N - 1) / (count - 1)
                left = min(self.N - 2, int(phase))
                value = self.h[left] + (self.h[left + 1] - self.h[left]) * (phase - left)
                hh = max(2.5, (self.height() - 22) * value)
                bar = QRectF(12 + i * step + (step - width) / 2, bottom - hh, width, hh)
                if on:
                    p.setBrush(halo)
                    if folk:                       # мягкое свечение вокруг каждого столбика
                        p.drawRoundedRect(bar.adjusted(-3.5, -3.5, 3.5, 1), width / 2 + 3, width / 2 + 3)
                    p.drawRoundedRect(bar.adjusted(-2.5, -2, 2.5, 0), 4, 4)
                p.setBrush(gradient)
                p.drawRoundedRect(bar, width / 2, width / 2)
            return
        if on and skin.name() == "maslenitsa":
            from PySide6.QtGui import QGradient, QLinearGradient
            gg = QLinearGradient(0, 0, 0, 1)
            gg.setCoordinateMode(QGradient.ObjectBoundingMode)
            gg.setColorAt(0, QColor("#fbe08a"))
            gg.setColorAt(1, QColor("#e2a136"))
            p.setBrush(gg)
        bh = 16
        for i, v in enumerate(self.h):
            hh = max(2.5, bh * v)
            p.drawRoundedRect(QRectF(i * 5, 4 + bh - hh, 3, hh), 1.2, 1.2)
        p.setPen(T.hint)
        if self.width() < 60:                       # в челке — одни столбики
            return
        text = self.label() if on else _tr("Тимоша ждёт музыку")
        room = self.width() - (self.N * 5 + 8) - 2
        # 2.24: узкий плеер — надпись мельче (не залезает на громкость), широкий — не крупнее обычной
        f = QFont(self.f)
        size = f.pixelSize() if f.pixelSize() > 0 else 12
        while size > 8 and QFontMetrics(f).horizontalAdvance(text) > room:
            size -= 1
            f.setPixelSize(size)
        p.setFont(f)
        p.drawText(QRectF(self.N * 5 + 8, 0, room + 2, self.height()), Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(text, Qt.ElideRight, int(room)))


class Swatches(QWidget):
    """Кружочки-цвета для акцента."""
    changed = Signal(str)
    D, GAP = 24, 8

    def __init__(self, current, parent=None):
        super().__init__(parent)
        self.keys = list(ACCENTS)
        self.cur = current if current in ACCENTS else "pink"
        self.hover = None
        self.setFixedSize(len(self.keys) * (self.D + self.GAP) - self.GAP + 6, self.D + 6)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def _at(self, x):
        i = int((x - 3) // (self.D + self.GAP))
        return self.keys[i] if 0 <= i < len(self.keys) else None

    def mouseMoveEvent(self, e):
        h = self._at(e.position().x())
        if h != self.hover:
            self.hover = h
            self.setToolTip(ACCENTS[h][0] if h else "")
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        k = self._at(e.position().x())
        if k and k != self.cur:
            self.cur = k
            self.update()
            self.changed.emit(k)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i, k in enumerate(self.keys):
            c = QPointF(3 + i * (self.D + self.GAP) + self.D / 2, 3 + self.D / 2)
            r = self.D / 2 - (0 if self.hover == k else 1.5)
            if k == self.cur:
                p.setPen(QPen(T.ink, 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, self.D / 2 + 1.5, self.D / 2 + 1.5)
                r = self.D / 2 - 3.5
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ACCENTS[k][1]))
            p.drawEllipse(c, r, r)


def edit_css():
    return (f"QLineEdit{{background:transparent;color:{hexc(T.body)};border:none;"
            f"selection-background-color:{hexc(T.accent_sel)};selection-color:{hexc(T.ink)};}}")


def SLIDER_CSS():
    return f"""
QSlider {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 6px; background: {hexc(T.track)}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {hexc(T.accent)}; border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 9px;
    background: {hexc(T.knob)}; border: 2.5px solid {hexc(T.accent)}; }}
QSlider::handle:horizontal:hover {{ border-color: {hexc(T.accent_d)}; }}
"""


# ===================================================================
class CloudMenu(FloatWindow):
    """Облачка вокруг Тимоши: Поиск, Поболтать, Музыка, Напомнить, Настройки
    («Поболтать» нет в Lite и когда его выключили в настройках).
    Если над Тимошей нет места —
    облачка зеркально опоясывают его снизу."""
    CW, CH = 140.0, 92.0                 # облачко при размере 100 %
    LABEL = 22.0                         # подпись под облачком
    MARGIN = 26                          # запас по краям окна: облачко подрастает и светится
    # центры облачков относительно макушки Тимоши — как было в 2.4–2.8
    FULL = (("search", _tr("Поиск"), (-280.0, -112.0)), ("chat", _tr("Поболтать"), (-140.0, -178.0)),
            ("music", _tr("Музыка"), (0.0, -204.0)), ("bell", _tr("Напомнить"), (140.0, -178.0)),
            ("gear", _tr("Настройки"), (280.0, -112.0)))
    LITE = (("search", _tr("Поиск"), (-210.0, -112.0)), ("music", _tr("Музыка"), (-72.0, -182.0)),
            ("bell", _tr("Напомнить"), (72.0, -182.0)), ("gear", _tr("Настройки"), (210.0, -112.0)))
    BUBBLES_REL = (((6.0, -18.0), 8.0), ((-5.0, -42.0), 5.5))

    picked = Signal(str, QRect)        # имя облачка и его прямоугольник на экране

    def __init__(self, with_chat=True, popup=True):
        super().__init__(720, 270, popup)
        self.setMouseTracking(True)
        self.t0 = 0.0
        self.hover = None
        self.mouse = None                 # где мышь (для реакции на приближение)
        self.near = {}                    # 0..1 — насколько близко курсор к значку облачка (плавно)
        self.last = time.time()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._frame)
        self.lab = font(13, QFont.DemiBold)
        self.custom = {}                  # свои места облачков {имя: (x, y)} — из настроек
        self.scale = 1.0
        self.dist = 1.0
        self.below = False
        self.CLOUDS, self.BUBBLES = (), ()
        self.weather = None                # 2.25: данные погоды для чипа над головой (или None — чипа нет)
        self.svc_mode = False              # 2.26.6: облачко «Музыка» показывается как «Сервисы»
        self.CHIP = None                   # прямоугольник чипа в окне
        self.set_items(with_chat)

    # ---------- раскладка ----------
    def set_items(self, with_chat):
        """С облачком «Поболтать» или без него."""
        self.defaults = self.FULL if with_chat else self.LITE
        self.items = [(n, t) for n, t, _ in self.defaults]
        self.dark = [False] * len(self.items)
        self.near = {n: 0.0 for n, _ in self.items}
        self._layout(False)

    def configure(self, layout=None, scale=1.0, dist=1.0):
        """Свои места, размер (0.8..1.3) и дальность (0.8..1.3) из настроек."""
        self.custom = {}
        for n, xy in (layout or {}).items():
            try:
                self.custom[n] = (float(xy[0]), float(xy[1]))
            except (TypeError, ValueError, IndexError):
                pass
        self.scale = max(0.8, min(1.3, float(scale or 1.0)))
        self.dist = max(0.8, min(1.3, float(dist or 1.0)))
        self._layout(self.below)

    def rel_of(self, name):
        if name in self.custom:
            return self.custom[name]
        return next(xy for n, _, xy in self.defaults if n == name)

    def box_size(self):
        return self.CW * self.scale, self.CH * self.scale

    def _layout(self, below):
        """Облачка в координатах окна; якорь (макушка или лапки Тимоши) — self.anchor."""
        self.below = below
        w, h = self.box_size()
        sy = -1.0 if below else 1.0
        rects = []
        for n, t in self.items:
            x, y = self.rel_of(n)
            cx, cy = x * self.dist, y * self.dist * sy
            rects.append((n, t, QRectF(cx - w / 2, cy - h / 2, w, h)))
        bubs = [(QPointF(x, y * sy), r) for (x, y), r in self.BUBBLES_REL]
        left = min([r.x() for _, _, r in rects] + [b.x() - rr for b, rr in bubs])
        top = min([r.y() for _, _, r in rects] + [b.y() - rr for b, rr in bubs])
        right = max([r.right() for _, _, r in rects] + [b.x() + rr for b, rr in bubs])
        bottom = max([r.bottom() + self.LABEL for _, _, r in rects] + [b.y() + rr for b, rr in bubs])
        m = self.MARGIN
        ox, oy = m - left, m - top
        self.anchor = QPointF(ox, oy)
        self.CLOUDS = tuple((n, t, r.translated(ox, oy)) for n, t, r in rects)
        self.BUBBLES = tuple((b + QPointF(ox, oy), rr) for b, rr in bubs)
        self.W, self.H = int(right - left + 2 * m), int(bottom - top + 2 * m)
        self.setFixedSize(self.W, self.H)

    @staticmethod
    def anchor_global(cat, below):
        k = cat.k
        return cat.mapToGlobal(QPoint(int(220 * k), int((370 if below else 70) * k)))

    def place(self, cat):
        """Куда поставить окно: над головой, а если сверху не влезает — зеркально под Тимошей."""
        self._layout(False)
        a = self.anchor_global(cat, False)
        scr = QGuiApplication.screenAt(a) or QGuiApplication.primaryScreen()
        area = scr.availableGeometry()
        if a.y() - self.anchor.y() < area.top() + 4:
            self._layout(True)
            a = self.anchor_global(cat, True)
        x = int(a.x() - self.anchor.x())
        y = int(a.y() - self.anchor.y())
        x = max(area.left() + 2, min(x, area.right() - self.W - 2))
        y = max(area.top() + 2, min(y, area.bottom() - self.H - 2))
        self._aim_bubbles(QPointF(a.x() - x, a.y() - y))
        return QPoint(x, y)

    def set_weather(self, d):
        """2.25.1: погода обновилась, пока облачка открыты (сменился город, единицы) — чип перестраивается сразу."""
        self.weather = d
        if self.isVisible() and getattr(self, "_aim_head", None) is not None:
            self._aim_bubbles(self._aim_head)
            self.update()

    def _aim_bubbles(self, head):
        """2.22: кружочки-«мысли» тянутся от головы Тимоши к облачкам — и сверху, и снизу,
        и когда окно прижато к краю экрана (тогда голова не в середине).
        2.25.1: чип погоды стоит ровно по центру дуги облачков (под верхним облачком).
        2.26.5: кружочки при этом не трогаем — они такие же, как без погоды."""
        self._aim_head = QPointF(head)
        if not self.CLOUDS:
            return
        m = 10.0
        self.CHIP = None
        if self.weather is not None:
            import weather as _W
            w, h = float(_W.chip_width(self.weather)), 40.0
            rs = [r for _, _, r in self.CLOUDS]
            cx = (min(r.center().x() for r in rs) + max(r.center().x() for r in rs)) / 2
            if self.below:                                  # дуга вниз: чип над самым нижним облачком
                apex = max(rs, key=lambda r: r.bottom())
                cy = apex.y() - 14 - h / 2
                step = -6.0
            else:                                           # дуга вверх: чип под подписью верхнего облачка
                apex = min(rs, key=lambda r: r.y())
                cy = apex.bottom() + self.LABEL + 14 + h / 2
                step = 6.0
            for _ in range(12):                             # не наезжаем на облачка — отходим к Тимоше
                r = QRectF(cx - w / 2, cy - h / 2, w, h)
                if not any(r.intersects(cr.adjusted(-4, -4, 4, self.LABEL)) for cr in rs):
                    break
                cy += step
            cx = max(m + w / 2, min(self.W - m - w / 2, cx))
            cy = max(m + h / 2, min(self.H - m - h / 2, cy))
            self.CHIP = QRectF(cx - w / 2, cy - h / 2, w, h)
            # 2.26.5: кружочки остаются как в базовом режиме (ниже), чип просто появляется
        cs = [r.center() for _, _, r in self.CLOUDS]
        near = min(cs, key=lambda c: (c.x() - head.x()) ** 2 + (c.y() - head.y()) ** 2)
        mid = QPointF(sum(c.x() for c in cs) / len(cs), sum(c.y() for c in cs) / len(cs))
        goal = QPointF((near.x() + mid.x()) / 2, (near.y() + mid.y()) / 2)
        dx, dy = goal.x() - head.x(), goal.y() - head.y()
        ln = math.hypot(dx, dy) or 1.0
        ux, uy = dx / ln, dy / ln
        px, py = -uy, ux                                # поперёк — лёгкий зигзаг, как у мыслей
        if px < 0:
            px, py = -px, -py
        out = []
        for (dist, side), (_, rr) in zip(((20.0, 5.0), (44.0, -4.0)), self.BUBBLES_REL):
            cx = head.x() + ux * dist + px * side
            cy = head.y() + uy * dist + py * side
            cx = max(m + rr, min(self.W - m - rr, cx))
            cy = max(m + rr, min(self.H - m - rr, cy))
            out.append((QPointF(cx, cy), rr))
        self.BUBBLES = tuple(out)
        if self.CHIP is not None:                       # чип не наезжает на кружочки — отходит к облачкам
            step = 6.0 if self.below else -6.0
            for _ in range(10):
                if not any(self.CHIP.adjusted(-6, -6, 6, 6).contains(c) or
                           self.CHIP.adjusted(-rr - 4, -rr - 4, rr + 4, rr + 4).contains(c) for c, rr in self.BUBBLES):
                    break
                self.CHIP.translate(0, step)

    def open_over(self, cat):
        pos = self.place(cat)
        self.dark = sample_dark([QRect(pos.x() + int(r.x()), pos.y() + int(r.bottom()), int(r.width()), 22)
                                 for _, _, r in self.CLOUDS])
        self.closing = False
        self.t0 = time.time()
        self.hover = None
        self.mouse = None
        self.near = {name: 0.0 for name, _, _ in self.CLOUDS}
        # 2.24: показываем прозрачным и «проявляем» после первого кадра — иначе Windows на миг
        # показывал старую картинку облачков (резкая вспышка дерева при повторном открытии)
        self.setWindowOpacity(0.0)
        self.move(pos)
        self.update()
        self.show()
        QTimer.singleShot(24, lambda: self.setWindowOpacity(1.0) if self.isVisible() and not self.closing else None)
        self.raise_()
        self.activateWindow()
        self.last = time.time()
        self.timer.start(16)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()

    def _progress(self, i):
        """Облачка «всплывают» по очереди: сначала пузырьки, потом облака."""
        t = (time.time() - self.t0 - 0.08 - i * 0.07) / 0.38
        return max(0.0, min(1.0, t))

    @staticmethod
    def _icon_y(r):
        return r.y() + r.height() * 0.54

    def _target(self, r):
        """Насколько близко мышь к значку: 1 — на значке, 0 — дальше ~170 px. Плавная кривая."""
        if self.mouse is None:
            return 0.0
        c = QPointF(r.center().x(), self._icon_y(r))
        d = math.hypot(self.mouse.x() - c.x(), self.mouse.y() - c.y())
        k = max(0.0, min(1.0, 1.0 - (d - 26) / 150.0))
        return k * k * (3 - 2 * k)

    def _frame(self):
        """Кадр: облачка плавно догоняют цель. Когда всё всплыло и замерло — таймер спит."""
        now = time.time()
        dt = min(0.05, now - self.last)
        self.last = now
        moving = now - self.t0 < 0.08 + len(self.CLOUDS) * 0.07 + 0.45
        for name, _, r in self.CLOUDS:
            tgt = self._target(r)
            cur = self.near.get(name, 0.0)
            k = min(1.0, dt / (0.09 if tgt > cur else 0.22))     # подлетает быстрее, отпускает мягче
            nv = cur + (tgt - cur) * k
            if abs(nv - tgt) < 0.002:
                nv = tgt
            if nv != cur:
                moving = True
            self.near[name] = nv
        if self.CHIP is not None or skin.name() == "newyear":
            if self.CHIP is not None:
                tgt = self._target_chip()
                cur = self.near.get("weather", 0.0)
                k = min(1.0, dt / (0.09 if tgt > cur else 0.22))
                nv = cur + (tgt - cur) * k
                if abs(nv - tgt) < 0.002:
                    nv = tgt
                self.near["weather"] = nv
                moving = moving or nv != cur
            self.update()                                    # иконка погоды и гирлянда живые — рисуем, пока окно открыто
            if self.timer.interval() != 33 and not moving:
                self.timer.start(33)
            return
        if moving:
            self.update()
        else:
            self.timer.stop()

    def _target_chip(self):
        if self.mouse is None or self.CHIP is None:
            return 0.0
        c = self.CHIP.center()
        d = math.hypot(self.mouse.x() - c.x(), self.mouse.y() - c.y())
        k = max(0.0, min(1.0, 1.0 - (d - 30) / 120.0))
        return k * k * (3 - 2 * k)

    def _wake(self):
        if not self.timer.isActive():
            self.last = time.time()
            self.timer.start(16)
        elif self.timer.interval() != 16:
            self.timer.start(16)

    def _hit(self, pos):
        for name, label, r in self.CLOUDS:
            near = self.near.get(name, 0.0)
            # Подсвеченное облачко растёт относительно нижнего края и сдвигается вверх.
            side = r.width() * 0.045 * near
            top = (5 + r.height() * 0.09) * near
            if r.adjusted(-side, -top, side, self.LABEL).contains(QPointF(pos)):
                return name
        if self.CHIP is not None and self.CHIP.adjusted(-3, -3, 3, 3).contains(QPointF(pos)):
            return "weather"
        return None

    def mouseMoveEvent(self, e):
        self.mouse = QPointF(e.position())
        h = self._hit(e.position())
        if h != self.hover:
            self.hover = h
            self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)
        self._wake()

    def leaveEvent(self, e):
        self.mouse = None
        self.hover = None
        self._wake()

    def mouseReleaseEvent(self, e):
        name = self._hit(e.position())
        if name is None:
            self.float_out()
            return
        r = self.CHIP if name == "weather" else [c[2] for c in self.CLOUDS if c[0] == name][0]
        g = QRect(self.mapToGlobal(r.topLeft().toPoint()), r.size().toSize())
        click_sfx()
        self.picked.emit(name, g)

    # ---------- рисование ----------
    def _paint_bubbles(self, p, bt):
        for c, r in self.BUBBLES:
            rr = r * ease_out_back(bt) if bt > 0 else 0
            if rr <= 0:
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(80, 70, 90, 30))
            p.drawEllipse(c + QPointF(0, 2), rr, rr)
            br = QRectF(c.x() - rr, c.y() - rr, rr * 2, rr * 2)
            fill = skin.cloud_fill(br)
            p.setBrush(fill if fill is not None else CREAM)
            se = skin.cloud_edge()
            if se is not None:
                p.setPen(QPen(se, 1.2))
            p.drawEllipse(c, rr, rr)

    def _paint_cloud(self, p, name, label, r, t, k, dark=False, tilt=0.0, lift=0.0):
        """Одно облачко: t — «всплытие» 0..1, k — близость курсора 0..1."""
        icon = name
        if name == "music" and self.svc_mode:      # 2.26.6: настройка «Кнопка в облачках: Сервисы»
            icon, label = "apps", _tr("Сервисы")
        glow_c = QColor(skin.REVEAL.get(skin.name(), (None, None))[0] or hexc(PINK))
        s = ease_out_back(t) * (1.0 + 0.09 * k)
        al = min(1.0, t * 1.6)
        p.save()
        c = QPointF(r.center().x(), r.bottom())
        p.translate(0, -5 * k - lift)               # приподнимается навстречу курсору
        p.translate(c)
        p.rotate(tilt)
        p.scale(s, s)
        p.translate(-c)
        if k > 0.01:                                # мягкое свечение вокруг облачка
            path = svg_path(CLOUD, r.width() / 140, r.height() / 92, r.x(), r.y())
            p.setBrush(Qt.NoBrush)
            for w, a in ((16, 0.10), (9, 0.16), (4, 0.24)):
                gc = QColor(glow_c); gc.setAlphaF(a * k * al)
                p.setPen(QPen(gc, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)
        base = QColor(skin.cloud_edge() or EDGE)
        acc = QColor(glow_c if skin.styled() else PINK)
        ec = QColor(int(base.red() + (acc.red() - base.red()) * k), int(base.green() + (acc.green() - base.green()) * k),
                    int(base.blue() + (acc.blue() - base.blue()) * k))
        paint_cloud(p, r, alpha=al, edge=ec if k > 0.01 else None, edge_w=1.5 + 1.0 * k)
        col = QColor(T.cloud_icon)
        if not skin.styled() and k > 0.01:
            pd = QColor(PINK_D)
            col = QColor(int(col.red() + (pd.red() - col.red()) * k), int(col.green() + (pd.green() - col.green()) * k),
                         int(col.blue() + (pd.blue() - col.blue()) * k))
        col.setAlphaF(al)
        isz = (34 + 4 * k) * (r.height() / 92)
        draw_icon(p, icon, QRectF(r.center().x() - isz / 2, self._icon_y(r) - isz / 2, isz, isz), col, 2.9)
        p.setFont(self.lab)
        draw_label(p, QRectF(r.x() - 10, r.bottom() + 2, r.width() + 20, 18), label, dark, al)
        p.restore()

    def paintEvent(self, _):
        p = begin_clear(self)
        self._paint_bubbles(p, max(0.0, min(1.0, (time.time() - self.t0) / 0.18)))
        if self.CHIP is not None:                        # 2.25: погода — после кружочков, до облаков
            import weather as _W
            ct = max(0.0, min(1.0, (time.time() - self.t0 - 0.06) / 0.34))
            if ct > 0:
                k = self.near.get("weather", 0.0)
                s = ease_out_back(ct) * (1.0 + 0.06 * k)
                c = self.CHIP.center()
                p.save()
                p.translate(c.x(), c.y() - 3 * k)
                p.scale(s, s)
                p.translate(-c.x(), -c.y())
                _W.paint_chip(p, self.CHIP, self.weather, time.time() - self.t0, k, min(1.0, ct * 1.6))
                p.restore()
        for i, (name, label, r) in enumerate(self.CLOUDS):
            t = self._progress(i)
            if t <= 0:
                continue
            k = self.near.get(name, 0.0) if t >= 1 else 0.0
            self._paint_cloud(p, name, label, r, t, k, self.dark[i] if i < len(self.dark) else False)
        if skin.name() == "newyear" and len(self.CLOUDS) > 1:  # 2.28: гирлянда между облачками
            import xmas
            ga = min(self._progress(i) for i in range(len(self.CLOUDS)))
            if ga > 0:
                rects = [r.translated(0, -5 * self.near.get(name, 0.0)) for name, _, r in self.CLOUDS]
                xmas.paint_garland(p, rects, time.time(), min(1.0, ga * 1.4))


# ===================================================================
class SpeechCloud(QWidget):
    """Облачко с репликой Тимоши («Привет, я соскучился!»). Сквозь него можно кликать."""
    PAD_X, CLOUD_H, TAIL = 34, 76, 30

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.NoDropShadowWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.text = ""
        self.left_tail = True
        self.f = font(17, QFont.DemiBold)
        self.anim = None
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.fade_out)

    def say(self, cat, text, ms=3500, game=None):
        """game — прямоугольник открытого окна игры (2.25.2). Если облачко его закрыло бы (кнопку «Ещё разок»),
        оно встаёт слева от Тимоши, вплотную к голове и ниже окна игры. В остальных случаях — как всегда."""
        self.text = text
        w = QFontMetrics(self.f).horizontalAdvance(text) + self.PAD_X * 2 + 10
        h = self.CLOUD_H + self.TAIL
        self.setFixedSize(w, h)
        k = cat.k
        right = cat.mapToGlobal(QPoint(int(300 * k), int(78 * k)))         # у правого уха
        left = cat.mapToGlobal(QPoint(int(140 * k), int(78 * k)))          # у левого уха
        scr = QGuiApplication.screenAt(right) or QGuiApplication.primaryScreen()
        area = scr.availableGeometry()
        self.left_tail = right.x() + w - 10 <= area.right()
        if self.left_tail:
            x = right.x() - 12
        else:
            x = left.x() - w + 12                                          # не влезает справа — слева от головы
        y = max(area.top() + 2, right.y() - h)
        x = max(area.left() + 2, min(x, area.right() - w - 2))
        if game is not None and game.isValid() and QRect(x, y, w, h).intersects(game):
            gy = min(max(y, game.bottom() + 6), area.bottom() - h - 2)     # ниже окна игры, на уровне головы
            lx = left.x() - w - 14                                         # слева от головы, не на лбу (2.26.1)
            if lx >= area.left() + 2:
                x, y, self.left_tail = lx, gy, False
            else:                                                          # слева экран кончился — справа
                x, y, self.left_tail = min(right.x() + 14, area.right() - w - 2), gy, True
        end = QPoint(x, y)
        start = QPoint(x, y + 14)
        retire_anim(self.anim)
        self.anim = None
        self.setWindowOpacity(0.0)
        self.move(start)
        self.show()
        self.raise_()
        g = QParallelAnimationGroup(self)
        for prop, a, b, ms_, curve in ((b"pos", start, end, 420, QEasingCurve.OutBack),
                                       (b"windowOpacity", 0.0, 1.0, 260, QEasingCurve.OutCubic)):
            an = QPropertyAnimation(self, prop, g)
            an.setDuration(ms_); an.setStartValue(a); an.setEndValue(b); an.setEasingCurve(curve)
            g.addAnimation(an)
        self.anim = g
        g.start()
        self.hide_timer.start(ms)

    def fade_out(self, ms=300):
        if not self.isVisible():
            return
        retire_anim(self.anim)
        self.anim = None
        an = QPropertyAnimation(self, b"windowOpacity", self)
        an.setDuration(ms); an.setStartValue(self.windowOpacity()); an.setEndValue(0.0)
        an.finished.connect(self.hide)
        self.anim = an
        an.start()

    def paintEvent(self, _):
        p = begin_clear(self)
        w = self.width()
        r = QRectF(4, 4, w - 8, self.CLOUD_H - 6)
        paint_cloud(p, r, long=True)
        # хвостик из пузырьков — к голове Тимоши
        bx = (22, 12) if self.left_tail else (w - 22, w - 12)
        for (cx, cy, rr) in ((bx[0], self.CLOUD_H + 6, 7.0), (bx[1], self.CLOUD_H + 20, 4.5)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(80, 70, 90, 30))
            p.drawEllipse(QPointF(cx, cy + 2), rr, rr)
            p.setBrush(CREAM)
            p.setPen(QPen(EDGE, 1.2))
            p.drawEllipse(QPointF(cx, cy), rr, rr)
        p.setFont(self.f)
        p.setPen(INK)
        p.drawText(r.adjusted(0, 2, 0, 0), Qt.AlignCenter, self.text)


# ===================================================================
REMINDER_SNOOZE_MINUTES = (1, 5, 10, 15)


class ReminderAlert(QWidget):
    """Сработавшая напоминалка: облачко у головы Тимоши с кнопками «Готово» и «Отложить».
    Висит, пока не нажмёшь (в отличие от обычной реплики)."""
    done = Signal(str)             # id
    snooze = Signal(str)

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.rid, self.text, self.left_tail = "", "", True
        self.f = font(16, QFont.Bold)
        self.anim = None
        self.f_sub = font(12)
        self.when = ""
        self.b_done = PillButton(_tr("Готово"), "check", parent=self, primary=True)
        self.b_snooze = PillButton("", "clock", parent=self)
        self.set_snooze_minutes(5)
        for b in (self.b_done, self.b_snooze):
            b.setFixedHeight(38)
        self.b_done.clicked.connect(lambda: self._finish(self.done))
        self.b_snooze.clicked.connect(lambda: self._finish(self.snooze))

    def set_snooze_minutes(self, minutes):
        self.b_snooze.label = _tr("Отложить на {minutes} мин").format(minutes=minutes)
        self.b_snooze.update()

    def show_for(self, cat, rid, text):
        self.rid, self.text = rid, text
        self.set_snooze_minutes(cat.remind_snooze)
        self.when = _tr("Тимоша напоминает · ") + time.strftime("%H:%M")
        fm = QFontMetrics(self.f)
        tw = min(max(fm.horizontalAdvance(self.text), QFontMetrics(self.f_sub).horizontalAdvance(self.when)), 400)
        snooze_label = _tr("Отложить на {minutes} мин").format(minutes=max(REMINDER_SNOOZE_MINUTES))
        button_w = QFontMetrics(self.b_snooze.f).horizontalAdvance(snooze_label) + 42
        w = max(tw + 92, 2 * button_w + 56, 300)
        h = 126 + 14
        self.setFixedSize(w, h)
        bw = (w - 12 - 36 - 8) // 2                  # две одинаковые кнопки на одной линии
        self.b_done.setGeometry(24, 72, bw, 38)
        self.b_snooze.setGeometry(24 + bw + 8, 72, bw, 38)
        k = cat.k
        right = cat.mapToGlobal(QPoint(int(300 * k), int(70 * k)))
        scr = QGuiApplication.screenAt(right) or QGuiApplication.primaryScreen()
        area = scr.availableGeometry()
        self.left_tail = right.x() + w - 10 <= area.right()
        x = right.x() - 30 if self.left_tail else cat.mapToGlobal(QPoint(int(140 * k), 0)).x() - w + 30
        y = max(area.top() + 2, right.y() - h)
        x = max(area.left() + 2, min(x, area.right() - w - 2))
        end, start = QPoint(x, y), QPoint(x, y + 14)
        retire_anim(self.anim)
        self.anim = None
        self.setWindowOpacity(0.0)
        self.move(start)
        self.show()
        self.raise_()
        g = QParallelAnimationGroup(self)
        for prop, a, b, ms_, curve in ((b"pos", start, end, 420, QEasingCurve.OutBack),
                                       (b"windowOpacity", 0.0, 1.0, 260, QEasingCurve.OutCubic)):
            an = QPropertyAnimation(self, prop, g)
            an.setDuration(ms_); an.setStartValue(a); an.setEndValue(b); an.setEasingCurve(curve)
            g.addAnimation(an)
        self.anim = g
        g.start()

    def _finish(self, sig):
        rid = self.rid
        self.hide()
        sig.emit(rid)

    def paintEvent(self, _):
        p = begin_clear(self)
        r = QRectF(6, 4, self.width() - 12, self.height() - 22)
        path = QPainterPath()
        path.addRoundedRect(r, 24, 24)
        tx = r.x() + 46 if self.left_tail else r.right() - 46
        tip = QPainterPath()
        tip.moveTo(tx - 10, r.bottom() - 2)
        tip.lineTo(tx + (-4 if self.left_tail else 4), r.bottom() + 13)
        tip.lineTo(tx + 10, r.bottom() - 2)
        tip.closeSubpath()
        path = path.united(tip)
        for i, a in enumerate((22, 12, 6)):
            p.setPen(Qt.NoPen)
            sh = QColor(T.shadow); sh.setAlpha(int(a * (2.2 if T.dark else 1)))
            p.setBrush(sh)
            p.drawPath(path.translated(0, 2 + i * 2))
        p.setBrush(CREAM)
        p.setPen(QPen(PINK, 2))
        p.drawPath(path)
        bc = QPointF(r.x() + 34, r.y() + 34)              # колокольчик в кружке
        p.setPen(Qt.NoPen)
        p.setBrush(T.accent_soft)
        p.drawEllipse(bc, 16, 16)
        draw_icon(p, "bell", QRectF(bc.x() - 9, bc.y() - 9, 18, 18), PINK_D, 2.3)
        tx = r.x() + 60
        tw = r.right() - 18 - tx
        p.setFont(self.f)
        p.setPen(INK)
        txt = QFontMetrics(self.f).elidedText(self.text, Qt.ElideRight, int(tw))
        p.drawText(QRectF(tx, r.y() + 12, tw, 24), Qt.AlignVCenter, txt)
        p.setFont(self.f_sub)
        p.setPen(MUTED)
        p.drawText(QRectF(tx, r.y() + 36, tw, 18), Qt.AlignVCenter, self.when)


class ReminderRow(Glowing, QWidget):
    """Строчка в списке «Активные»: что, когда и крестик. done=True — выполненная (бледная, с галочкой)."""
    removed = Signal(str)
    popped = Signal(str)               # клик по выполненной — лопается

    def __init__(self, item, parent=None, done=False):
        super().__init__(parent)
        self.item, self.done = item, done
        if done:
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip(_tr("Нажми — лопнет"))
        self.setFixedHeight(48)
        self.hover_x = False
        self._glow_init(130)
        self.f1 = font(13, QFont.DemiBold)
        self.f2 = font(12)

    def _x_rect(self):
        return QRectF(self.width() - 34, 12, 24, 24)

    def mouseMoveEvent(self, e):
        self.rv.move(e.position())
        h = not self.done and self._x_rect().contains(e.position())
        if h != self.hover_x:
            self.hover_x = h
            self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if self.done:
            if self.rect().contains(e.position().toPoint()):
                self.popped.emit(self.item["id"])
        elif self._x_rect().contains(e.position()):
            self.removed.emit(self.item["id"])

    def paintEvent(self, _):
        from reminders import when_text, done_text
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.done:
            p.setOpacity(0.55)
        r = QRectF(0, 2, self.width(), self.height() - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(T.soft2)
        p.drawRoundedRect(r, 14, 14)
        gp = QPainterPath()
        gp.addRoundedRect(r, 14, 14)
        self.rv.paint(p, gp, T.accent, 0.7)
        p.setPen(Qt.NoPen)
        p.setBrush(T.accent_soft)
        p.drawEllipse(QPointF(25, r.center().y()), 15, 15)
        draw_icon(p, "check" if self.done else "clock", QRectF(17, r.center().y() - 8, 16, 16), PINK_D, 2.2)
        tw = self.width() - 54 - 40
        p.setFont(self.f1)
        p.setPen(INK)
        p.drawText(QRectF(50, r.y() + 5, tw, 20), Qt.AlignVCenter,
                   QFontMetrics(self.f1).elidedText(self.item["text"], Qt.ElideRight, int(tw)))
        p.setFont(self.f2)
        p.setPen(MUTED)
        if self.done:
            sub = done_text(self.item)
        elif self.item.get("fired"):
            sub = _tr("сейчас · ждёт «Готово»")
        else:
            sub = when_text(self.item["at"])
        p.drawText(QRectF(50, r.y() + 23, tw, 18), Qt.AlignVCenter, sub)
        if not self.done:
            draw_icon(p, "close", self._x_rect().adjusted(5, 5, -5, -5), PINK_D if self.hover_x else T.hint, 2.2)


class PopFx(QWidget):
    """«Пуф!» — выполненная напоминалка лопается розовыми брызгами."""

    def __init__(self, rect, parent):
        super().__init__(parent)
        import random
        self.r0 = QRectF(rect)
        pad = 60
        self.setGeometry(rect.adjusted(-pad, -pad, pad, pad))
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        rnd = random.Random()
        self.bits = [(rnd.uniform(0, 2 * math.pi), rnd.uniform(40, 120), rnd.uniform(3, 7)) for _ in range(22)]
        self.u = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(420)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.anim.start()

    def _step(self, v):
        self.u = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        u = self.u
        r = self.r0.translated(-self.x(), -self.y())
        c = r.center()
        if u < 0.35:                                    # надувается
            k = u / 0.35
            g = r.adjusted(-8 * k, -6 * k, 8 * k, 6 * k)
            p.setOpacity(1 - 0.3 * k)
            p.setPen(QPen(PINK, 2))
            p.setBrush(T.soft2)
            p.drawRoundedRect(g, g.height() / 2, g.height() / 2)
        p.setOpacity(max(0.0, 1 - u))
        p.setPen(Qt.NoPen)
        p.setBrush(PINK)
        k = min(1.0, max(0.0, (u - 0.2) / 0.8))
        for a, d, sz in self.bits:                       # брызги
            x = c.x() + math.cos(a) * (r.width() / 2 * 0.7 + d * k)
            y = c.y() + math.sin(a) * (r.height() / 2 * 0.7 + d * 0.45 * k)
            p.drawEllipse(QPointF(x, y), sz * (1 - 0.5 * k), sz * (1 - 0.5 * k))
        if u > 0.3:
            p.setOpacity(max(0.0, 1 - (u - 0.3) / 0.7))
            p.setFont(font(18, QFont.Black))
            p.setPen(PINK_D)
            p.drawText(QRectF(c.x() - 80, c.y() - 16 - 10 * k, 160, 32), Qt.AlignCenter, _tr("Пуф! ✨"))


class WideSeg(Glowing, QWidget):
    """Широкий переключатель на две половины с иконками («Через» / «Ко времени»)."""
    changed = Signal(int)

    def __init__(self, items, index=0, parent=None):
        super().__init__(parent)
        self.items, self.index = items, index
        self.setFixedHeight(38)
        self.setCursor(Qt.PointingHandCursor)
        self.f, self.fb = font(13), font(13, QFont.DemiBold)
        self._glow_init(90)

    def mouseReleaseEvent(self, e):
        i = 0 if e.position().x() < self.width() / 2 else 1
        if i != self.index:
            self.index = i
            self.update()
            click_sfx()
            self.changed.emit(i)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(SOFT)
        p.drawRoundedRect(QRectF(self.rect()), 19, 19)
        gp = QPainterPath()
        gp.addRoundedRect(QRectF(self.rect()), 19, 19)
        self.rv.paint(p, gp, T.accent, 0.8)
        p.setPen(Qt.NoPen)
        hw = self.width() / 2
        for i, (icon, label) in enumerate(self.items):
            r = QRectF(3 + i * hw, 3, hw - 6, self.height() - 6)
            on = i == self.index
            if on:
                p.setBrush(QColor(0, 0, 0, 22))
                p.drawRoundedRect(r.translated(0, 1), 16, 16)
                p.setBrush(T.seg_on)
                p.drawRoundedRect(r, 16, 16)
            p.setFont(self.fb if on else self.f)
            w = QFontMetrics(p.font()).horizontalAdvance(label) + 22
            x0 = r.center().x() - w / 2
            col = INK if on else T.seg_off
            draw_icon(p, icon, QRectF(x0, r.center().y() - 7.5, 15, 15), col, 2.2)
            p.setPen(col)
            p.drawText(QRectF(x0 + 21, r.y(), w, r.height()), Qt.AlignVCenter, label)


class NumWheel(Glowing, QWidget):
    """Барабан: по центру число, сверху и снизу соседние — бледнее. Крутится колёсиком мыши
    (с плавной доводкой, тачпад тоже), стрелками ▲▼; клик по центру — выбор из сетки."""
    step = Signal(int)          # +1 / -1
    pick = Signal()             # открыть выбор

    def __init__(self, big=True, width=None, parent=None):
        super().__init__(parent)
        self.big = big
        self.text = "00"
        self.neighbor = lambda k: ""        # текст соседнего значения (k = -2…2)
        self.sel = False
        self.hover = None
        self.f = font(38 if big else 22, QFont.Black if big else QFont.Bold)
        self.fs = font(22 if big else 15, QFont.Bold)
        self.row = 44 if big else 30
        self.box_w = width or (82 if big else 58)
        self.box_h = self.row * 3
        self.setFixedSize(self.box_w + 8, self.box_h + 36)
        self.setMouseTracking(True)
        self.offset = 0.0                   # сдвиг барабана в строках (анимируется к 0)
        self.acc = 0                        # накопленный поворот колёсика
        self.scroll_end = QTimer(self)
        self.scroll_end.setSingleShot(True)
        self.scroll_end.setInterval(120)
        self.scroll_end.timeout.connect(self._settle_scroll)
        self.anim = QVariantAnimation(self)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._set_off)
        self._glow_init(80)

    def _set_off(self, v):
        self.offset = float(v)
        self.update()

    def roll(self, d):
        """Значение уже сменили снаружи — плавно докручиваем барабан."""
        start = max(-2.5, min(2.5, self.offset + d))
        self.anim.stop()
        self.anim.setDuration(int(170 + 60 * min(2.0, abs(start))))
        self.anim.setStartValue(start)
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _zone(self, y):
        if y < 18:
            return "up"
        if y > self.height() - 18:
            return "down"
        return "box"

    def mouseMoveEvent(self, e):
        self.rv.move(e.position())
        z = self._zone(e.position().y())
        if z != self.hover:
            self.hover = z
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip(_tr("Колёсико мыши или клик — выбрать") if z == "box" else "")
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        self._glow_off()
        self.update()

    def mouseReleaseEvent(self, e):
        z = self._zone(e.position().y())
        if e.button() != Qt.LeftButton:
            return
        self._settle_scroll()
        if z == "up":
            self.step.emit(-1)
        elif z == "down":
            self.step.emit(1)
        else:
            self.pick.emit()

    def wheelEvent(self, e):
        pixels = e.pixelDelta().y()
        self.acc += pixels * 120 / self.row if pixels else e.angleDelta().y()
        while abs(self.acc) >= 120:          # один «щелчок» колёсика — одно значение
            d = -1 if self.acc > 0 else 1
            self.acc -= 120 if self.acc > 0 else -120
            self.step.emit(d)
        self.scroll_end.start()
        self.update()
        e.accept()

    def _settle_scroll(self):
        offset, self.acc = self.acc / 120, 0
        if offset:
            self.roll(offset)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        box = QRectF((w - self.box_w) / 2, 18, self.box_w, self.box_h)
        rad = 16 if self.big else 12
        p.setPen(Qt.NoPen)
        p.setBrush(T.field if self.hover != "box" else T.soft2)
        p.drawRoundedRect(box, rad, rad)
        clip = QPainterPath()
        clip.addRoundedRect(box, rad, rad)
        self.rv.paint(p, clip, T.accent, 0.7)
        p.save()
        p.setClipPath(clip)
        cy = box.center().y()
        for k in range(-2, 3):
            y = cy + (k + self.offset + self.acc / 120) * self.row
            dist = min(1.0, abs(y - cy) / (self.row * 1.4))
            t = self.text if k == 0 else self.neighbor(k)
            if not t:
                continue
            p.setOpacity(1.0 - 0.8 * dist)
            f_ = self.f if dist < 0.5 else self.fs
            fm_ = QFontMetricsF(f_)
            tp = QPainterPath()                     # 3.2: цифры — векторным контуром, края гладкие при любом масштабе
            tp.addText(QPointF(box.center().x() - fm_.horizontalAdvance(t) / 2,
                               y + (fm_.ascent() - fm_.descent()) / 2), f_, t)
            p.setPen(Qt.NoPen)
            p.fillPath(tp, PINK_D if (self.sel and k == 0) else INK)
        p.restore()
        p.setOpacity(1.0)
        sel = QRectF(box.x() + 5, cy - self.row / 2, box.width() - 10, self.row)
        p.setPen(QPen(PINK, 2.2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(sel, 10, 10)
        for z, name, y in (("up", "up", 1), ("down", "down", self.height() - 17)):
            draw_icon(p, name, QRectF(w / 2 - 8, y, 16, 16), PINK_D if self.hover == z else T.hint, 2.4)


class PickCell(QWidget):
    clicked = Signal()

    def __init__(self, text, on=False, off=False, now=False, header=False, parent=None):
        super().__init__(parent)
        self.text, self.on, self.off, self.now, self.header = text, on, off, now, header
        self.hover = False
        self.setFixedHeight(22 if header else 34)
        if not (off or header):
            self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()

    def mouseReleaseEvent(self, e):
        if not (self.off or self.header) and self.text:
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.header:
            p.setFont(font(11, QFont.DemiBold))
            p.setPen(T.hint)
            p.drawText(r, Qt.AlignCenter, self.text)
            return
        if not self.text:
            return
        if self.off:
            p.setOpacity(0.32)
        p.setPen(QPen(PINK, 1.5) if self.now and not self.on else Qt.NoPen)
        p.setBrush(PINK if self.on else (T.soft if self.hover and not self.off else T.soft2))
        p.drawRoundedRect(r, 9, 9)
        p.setFont(font(14, QFont.DemiBold))
        p.setPen(T.on_accent if self.on else T.body)
        p.drawText(r, Qt.AlignCenter, self.text)


class PickerPopup(FloatWindow):
    """Окошко выбора под числом: «Часы», «Минуты», «День», «Месяц», «Год»."""
    picked = Signal(str, int)          # что выбрали (kind) и значение
    MONTHS = (_tr("Январь"), _tr("Февраль"), _tr("Март"), _tr("Апрель"), _tr("Май"), _tr("Июнь"), _tr("Июль"), _tr("Август"), _tr("Сентябрь"), _tr("Октябрь"),
              _tr("Ноябрь"), _tr("Декабрь"))
    MON3 = (_tr("Янв"), _tr("Фев"), _tr("Мар"), _tr("Апр"), _tr("Май"), _tr("Июн"), _tr("Июл"), _tr("Авг"), _tr("Сен"), _tr("Окт"), _tr("Ноя"), _tr("Дек"))

    def __init__(self):
        super().__init__(300, 300)
        self.kind = ""
        self.body = None
        self.year_page = datetime.now().year
        self._args = None
        self.b_prev = IconButton("back", 26, self, bg=SOFT, fg=T.icon, icon_size=13, stroke=2.4)
        self.b_next = IconButton("fwd", 26, self, bg=SOFT, fg=T.icon, icon_size=13, stroke=2.4)
        self.b_prev.clicked.connect(lambda: self._page(-12))
        self.b_next.clicked.connect(lambda: self._page(12))
        self.f_t, self.f_h = font(14, QFont.Bold), font(11)
        self.title = self.hint = ""
        self.arrow_x = 150

    def _page(self, d):
        self.year_page = max(datetime.now().year, self.year_page + d)
        if self._args:
            self.open_for(*self._args, keep_page=True)

    def open_for(self, kind, wheel, dt, now, keep_page=False, val=None):
        """dt — выбранные дата/время (datetime), now — сейчас (datetime).
        kind «ih»/«im» — «через»: часы 0–72 и минуты, val — текущее значение."""
        from PySide6.QtWidgets import QGridLayout
        self._args = (kind, wheel, dt, now)
        if kind == "y" and not keep_page:
            self.year_page = now.year + ((dt.year - now.year) // 12) * 12
        self.kind = kind
        if self.body is not None:
            self.body.deleteLater()
        self.body = QWidget(self)
        g = QGridLayout(self.body)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(4)
        today = dt is not None and dt.date() == now.date()
        cur_min = val if kind == "im" else (dt.minute if dt is not None else 0)

        def cell(text, value, row, col, on=False, off=False, cur=False):
            c = PickCell(text, on, off, cur)
            c.clicked.connect(lambda v=value: self._choose(v))
            g.addWidget(c, row, col)

        w = 286
        if kind == "ih":
            self.title, self.hint = _tr("Через, часов"), ""
            hours = list(range(13)) + [18, 24, 36, 48, 72]
            for i, h in enumerate(hours):
                cell(str(h), h, i // 6, i % 6, on=h == val)
        elif kind == "h":
            self.title, self.hint = _tr("Часы"), _tr("прошедшие — бледные") if today else ""
            for h in range(24):
                cell(f"{h:02d}", h, h // 6, h % 6, on=h == dt.hour, off=today and h < now.hour)
        elif kind in ("m", "im"):
            self.title, self.hint = _tr("Минуты"), _tr("шаг 5 минут")
            for i, m in enumerate(range(0, 60, 5)):
                cell(f"{m:02d}", m, i // 6, i % 6, on=m == cur_min)
            row = QHBoxLayout()
            lab = QLabel(_tr("или точно:"))
            lab.setFont(font(12))
            themed(lab, lambda: "color:%s;background:transparent;" % hexc(T.muted))
            self.exact = QLineEdit()
            self.exact.setFixedSize(56, 30)
            self.exact.setMaxLength(2)
            self.exact.setAlignment(Qt.AlignCenter)
            self.exact.setFont(font(15, QFont.Bold))
            self.exact.setText(f"{cur_min:02d}")
            themed(self.exact, lambda: "QLineEdit{background:%s;border:1.5px solid %s;border-radius:10px;color:%s;"
                   "selection-background-color:%s;}" % (hexc(T.field), hexc(T.accent), hexc(T.ink), hexc(T.accent_sel)))
            self.exact.returnPressed.connect(self._exact)
            unit = QLabel(_tr("мин"))
            unit.setFont(font(12))
            themed(unit, lambda: "color:%s;background:transparent;" % hexc(T.muted))
            ok = PillButton(_tr("ОК"), "check", primary=True)
            ok.setFixedSize(72, 30)
            ok.clicked.connect(self._exact)
            row.addWidget(lab)
            row.addWidget(self.exact)
            row.addWidget(unit)
            row.addStretch(1)
            row.addWidget(ok)
            g.addLayout(row, 2, 0, 1, 6)
        elif kind == "d":
            import calendar
            self.title, self.hint = _tr("День"), self.MONTHS[dt.month - 1] + " " + str(dt.year)
            for i, wd in enumerate((_tr("Пн"), _tr("Вт"), _tr("Ср"), _tr("Чт"), _tr("Пт"), _tr("Сб"), _tr("Вс"))):
                g.addWidget(PickCell(wd, header=True), 0, i)
            first, n = calendar.monthrange(dt.year, dt.month)
            same_month = (dt.year, dt.month) == (now.year, now.month)
            for d in range(1, n + 1):
                k = first + d - 1
                cell(str(d), d, 1 + k // 7, k % 7, on=d == dt.day, off=same_month and d < now.day,
                     cur=same_month and d == now.day)
            w = 300
        elif kind == "mo":
            self.title, self.hint = _tr("Месяц"), str(dt.year)
            for i in range(12):
                cell(self.MON3[i], i + 1, i // 4, i % 4, on=i + 1 == dt.month,
                     off=dt.year == now.year and i + 1 < now.month)
            w = 264
        else:
            self.title, self.hint = _tr("Год"), ""
            y0 = self.year_page
            for i in range(12):
                y = y0 + i
                cell(str(y), y, i // 4, i % 4, on=y == dt.year, off=y < now.year)
            w = 264
        self.b_prev.setVisible(kind == "y")
        self.b_next.setVisible(kind == "y")
        if kind == "y":
            self.hint = f"{self.year_page}–{self.year_page + 11}"
        self.body.adjustSize()
        bh = max(40, self.body.sizeHint().height())
        h = 12 + 10 + 36 + bh + 14
        self.setFixedSize(w + 16, h)
        self.body.setGeometry(20, 12 + 10 + 34, w - 24, bh)
        self.b_prev.move(w + 16 - 6 - 14 - 26 - 30, 20)
        self.b_next.move(w + 16 - 6 - 14 - 26, 20)
        self.b_prev.dim = self.year_page <= now.year
        # под колёсиком, по центру, не вылезая за экран
        anchor = wheel.mapToGlobal(QPoint(wheel.width() // 2, wheel.height() - 6))
        scr = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        x = max(a.left() + 4, min(anchor.x() - self.width() // 2, a.right() - self.width() - 4))
        self.arrow_x = anchor.x() - x
        self.move(x, min(anchor.y(), a.bottom() - self.height() - 4))
        self.setWindowOpacity(1.0)
        self.closing = False
        self.show()
        self.raise_()
        self.activateWindow()
        if kind in ("m", "im"):
            self.exact.setFocus()
            self.exact.selectAll()

    def _exact(self):
        t = self.exact.text().strip()
        if t.isdigit() and 0 <= int(t) <= 59:
            self._choose(int(t))

    def _choose(self, v):
        self.picked.emit(self.kind, int(v))
        self.hide()

    def paintEvent(self, _):
        p = begin_clear(self)
        r = QRectF(6, 10, self.width() - 12, self.height() - 16)
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        tip = QPainterPath()
        ax = max(r.x() + 20, min(self.arrow_x, r.right() - 20))
        tip.moveTo(ax - 9, r.y() + 1)
        tip.lineTo(ax, r.y() - 8)
        tip.lineTo(ax + 9, r.y() + 1)
        tip.closeSubpath()
        path = path.united(tip)
        for i, a in enumerate((26, 14, 7)):
            p.setPen(Qt.NoPen)
            sh = QColor(T.shadow); sh.setAlpha(int(a * (2.2 if T.dark else 1)))
            p.setBrush(sh)
            p.drawPath(path.translated(0, 3 + i * 2))
        p.setBrush(CREAM)
        p.setPen(QPen(EDGE, 1.5))
        p.drawPath(path)
        p.setFont(self.f_t)
        p.setPen(INK)
        p.drawText(QRectF(20, 20, 150, 26), Qt.AlignVCenter, self.title)
        p.setFont(self.f_h)
        p.setPen(T.hint)
        right = r.right() - (80 if self.kind == "y" else 14)
        p.drawText(QRectF(right - 176, 20, 176, 26), Qt.AlignVCenter | Qt.AlignRight, self.hint)


class ReminderPanel(Pinnable, Card):
    """Окно «Напомнить»: что; «Через» (число и мин/ч) или «Ко времени» (часы, минуты, дата);
    ниже — «Активные» и выполненные за сутки."""
    CW = 380
    MAX_ROWS = 5
    RESERVED_CARD_H = 556 + 30 + MAX_ROWS * 52 + 22 + 8
    IN_MAX = 72 * 60 + 59                      # «через» — до 72 ч 59 мин

    def __init__(self, cat):
        super().__init__(self.CW, 420)
        self.cat = cat
        self.pin_setup("pin_rem", True)
        self.f_title = font(19, QFont.Bold)
        self.f_lab = font(12)
        self.f_num = font(44, QFont.Black)
        self.mode = 0                          # 0 — через, 1 — ко времени
        self.in_min = 20                       # «через» — в минутах (0:20)
        self.at = None                         # datetime для «ко времени»
        self.msg = ""
        self.crv = Reveal(self, radius=170)         # мягкое свечение за курсором, как в плеере
        self.setMouseTracking(True)
        self.b_close = IconButton("close", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.float_out)
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText(_tr("Что напомнить?"))
        self.edit.setFrame(False)
        self.edit.setFont(font(15))
        themed(self.edit, edit_css)
        self.edit.returnPressed.connect(self.create)
        self.edit.textEdited.connect(lambda _: self._update_button())
        if cat.chat_enabled:
            self.mic_btn = IconButton("mic", 32, self, bg=T.mic_bg, fg=T.mic_fg, icon_size=18, stroke=2.2)
            self.mic_btn.setToolTip(_tr("Сказать голосом: «через 20 минут выключить чайник»"))
            self.mic_btn.clicked.connect(self.toggle_voice)
        self.seg = WideSeg((("clock", _tr("Через")), ("cal", _tr("Ко времени"))), 0, self)
        self.seg.changed.connect(self._mode)
        # «через»: барабаны часы : минуты и быстрые кнопки
        self.wi = {"ih": NumWheel(True, parent=self), "im": NumWheel(True, parent=self)}
        for k, wdg in self.wi.items():
            wdg.neighbor = lambda n, k=k: self._in_neighbor(k, n)
            wdg.step.connect(lambda s, k=k: self._in_wheel(k, s))
            wdg.pick.connect(lambda k=k: self._open_in_pick(k))
        # «ко времени»
        self.w = {"h": NumWheel(True, parent=self), "m": NumWheel(True, parent=self),
                  "d": NumWheel(False, parent=self), "mo": NumWheel(False, parent=self),
                  "y": NumWheel(False, width=78, parent=self)}
        for k, wdg in self.w.items():
            wdg.neighbor = lambda n, k=k: self._neighbor(k, n)
            wdg.step.connect(lambda s, k=k: self._wheel(k, s))
            wdg.pick.connect(lambda k=k: self._open_pick(k))
        self.picker = PickerPopup()
        self.picker.setParent(self, self.picker.windowFlags())
        self.picker.picked.connect(self._picked)
        self.go = PillButton(_tr("Напомнить"), "bell", parent=self, primary=True)
        self.go.clicked.connect(self.create)
        self.rows = []
        self._more, self._list_top = 0, 308
        self.voice = _voice_query() if cat.chat_enabled else None
        if self.voice is not None:
            self.vtimer = QTimer(self)
            self.vtimer.timeout.connect(self._voice_tick)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self._refresh)

    # ---------- значения ----------
    def _when(self):
        if self.mode == 0:
            return time.time() + self.in_min * 60
        return self.at.timestamp()

    # ---------- «через»: барабаны ----------
    @staticmethod
    def _dur(m):
        """20 → «20 мин», 60 → «1 ч», 90 → «1 ч 30 мин»."""
        h, mm = divmod(int(m), 60)
        if not h:
            return _tr("{m} мин").format(m=mm)
        return _tr("{h} ч").format(h=h) + (_tr(" {m} мин").format(m=mm) if mm else "")

    def _in_value(self, k, total):
        if not 1 <= total <= self.IN_MAX:
            return ""
        return str(total // 60) if k == "ih" else f"{total % 60:02d}"

    def _in_neighbor(self, k, n):
        if k == "ih":
            h = self.in_min // 60 + n
            return str(h) if 0 <= h <= 72 else ""
        return self._in_value(k, self.in_min + n)

    def _set_in(self, total, roll=True):
        """Новое «через»; барабаны плавно докручиваются на разницу."""
        total = max(1, min(self.IN_MAX, int(total)))
        old = self.in_min
        dh, dm = total // 60 - old // 60, total - old
        self.in_min = total
        self._sync_in()
        if roll:
            if dh:
                self.wi["ih"].roll(max(-3, min(3, dh)))
            if total % 60 != old % 60:
                self.wi["im"].roll(dm if abs(dm) <= 3 else (3 if dm > 0 else -3))

    def _in_wheel(self, k, s):
        if k == "ih":
            h = self.in_min // 60 + s
            if not 0 <= h <= 72:
                return
            self._set_in(max(1, h * 60 + self.in_min % 60))
        else:
            if not 1 <= self.in_min + s <= self.IN_MAX:
                return
            self._set_in(self.in_min + s)

    def _open_in_pick(self, k):
        for key, wdg in self.wi.items():
            wdg.sel = key == k
            wdg.update()
        self.picker.open_for(k, self.wi[k], None, datetime.now(),
                             val=self.in_min // 60 if k == "ih" else self.in_min % 60)

    def _sync_in(self):
        self.wi["ih"].text = str(self.in_min // 60)
        self.wi["im"].text = f"{self.in_min % 60:02d}"
        for wdg in self.wi.values():
            wdg.update()
        self._update_button()

    def _fix_day(self, y, mo, d):
        import calendar
        return min(d, calendar.monthrange(y, mo)[1])

    def _shift(self, a, k, s):
        """Дата/время после поворота колеса k на s шагов (без ограничения по году; не раньше этого года)."""
        from datetime import timedelta
        if k == "h":
            a = a.replace(hour=(a.hour + s) % 24)
        elif k == "m":
            a = a + timedelta(minutes=s)
        elif k == "d":
            a = a + timedelta(days=s)
        elif k == "mo":
            mo = (a.month - 1 + s) % 12 + 1
            a = a.replace(month=mo, day=self._fix_day(a.year, mo, a.day))
        else:
            y = a.year + s
            if y < datetime.now().year:
                return None
            a = a.replace(year=y, day=self._fix_day(y, a.month, a.day))
        return a

    @staticmethod
    def _fmt(k, a):
        return {"h": f"{a.hour:02d}", "m": f"{a.minute:02d}", "d": f"{a.day:02d}", "mo": f"{a.month:02d}",
                "y": str(a.year)}[k]

    def _neighbor(self, k, n):
        a = self._shift(self.at, k, n) if self.at else None
        return self._fmt(k, a) if a else ""

    def _wheel(self, k, s):
        a = self._shift(self.at, k, s)
        if a is None:
            return
        self.at = a
        self._sync_wheels()
        self.w[k].roll(s)

    def _open_pick(self, k):
        for key, wdg in self.w.items():
            wdg.sel = key == k
            wdg.update()
        self.picker.open_for(k, self.w[k], self.at, datetime.now())

    def _picked(self, k, v):
        if k in ("ih", "im"):
            for wdg in self.wi.values():
                wdg.sel = False
            h, m = divmod(self.in_min, 60)
            self._set_in(v * 60 + m if k == "ih" else h * 60 + v)
            return
        a = self.at
        if k == "h":
            a = a.replace(hour=v)
        elif k == "m":
            a = a.replace(minute=v)
        elif k == "d":
            a = a.replace(day=v)
        elif k == "mo":
            a = a.replace(month=v, day=self._fix_day(a.year, v, a.day))
        else:
            a = a.replace(year=v, day=self._fix_day(v, a.month, a.day))
        self.at = a
        for wdg in self.w.values():
            wdg.sel = False
        self._sync_wheels()

    def _sync_wheels(self):
        a = self.at
        for k, t in (("h", f"{a.hour:02d}"), ("m", f"{a.minute:02d}"), ("d", f"{a.day:02d}"),
                     ("mo", f"{a.month:02d}"), ("y", str(a.year))):
            self.w[k].text = t
            self.w[k].update()
        self._update_button()

    def _update_button(self):
        from reminders import parse_phrase
        ph = parse_phrase(self.edit.text())
        at = ph[1] if ph else self._when()
        now = time.time()
        self.go.dim = at <= now + 5
        if self.go.dim:
            self.go.label = _tr("Это время уже прошло")
        else:
            lt, ln = time.localtime(at), time.localtime(now)
            same = (lt.tm_year, lt.tm_yday) == (ln.tm_year, ln.tm_yday)
            day = "" if same else time.strftime("%d.%m " if lt.tm_year == ln.tm_year else "%d.%m.%Y ", lt)
            if self.mode == 0 and not ph:
                self.go.label = _tr("Через {d} · {day}в {hm}").format(d=self._dur(self.in_min), day=day,
                                                                      hm=time.strftime("%H:%M", lt))
            else:
                self.go.label = _tr("Напомнить ") + day + _tr("в ") + time.strftime("%H:%M", lt)
        self.go.update()

    def _mode(self, i):
        if i == self.mode:
            return
        self.mode = i
        self._layout()
        an = self.__dict__.get("_ch_anim")
        if an is not None and an.state() == QAbstractAnimation.Running:
            if not getattr(self, "_mode_switch", False):
                an.finished.connect(self._finish_mode_switch)
            self._mode_switch = True
            for widget in (*self.wi.values(), *self.w.values(), self.go, *self.rows):
                widget.hide()
        elif getattr(self, "_mode_switch", False):
            self._finish_mode_switch()

    def _finish_mode_switch(self):
        self._ch_anim.finished.disconnect(self._finish_mode_switch)
        self._mode_switch = False
        for wheel in self.wi.values():
            wheel.setVisible(self.mode == 0)
        for wheel in self.w.values():
            wheel.setVisible(self.mode != 0)
        for widget in (self.go, *self.rows):
            widget.show()
        self.update()

    # ---------- раскладка ----------
    def _layout(self):
        items = self.cat.reminders.upcoming()
        done = self.cat.reminders.recent_done()
        rows = (items + done)[:self.MAX_ROWS]
        more = len(items) + len(done) - len(rows)
        top = 410 if self.mode == 0 else 556
        list_h = (30 + len(rows) * 52 + (22 if more else 0)) if rows else 34
        h = int(top + list_h + 8)
        smooth_card_h(self, self.CW, h)                 # 2.24: «через / ко времени» — окно меняется плавно
        c = QRectF(12, self.card.y(), self.CW, h)
        cx = c.center().x()
        self.b_close.move(int(c.right() - 42), int(c.y() + 15))
        self.field = QRectF(c.x() + 18, c.y() + 62, c.width() - 36, 42)
        f = self.field
        self.edit.setGeometry(int(f.x() + 16), int(f.y() + 6), int(f.width() - (64 if self.voice else 32)), 30)
        if self.voice is not None:
            self.mic_btn.move(int(f.right() - 37), int(f.y() + 5))
        self.seg.setGeometry(int(c.x() + 18), int(c.y() + 116), int(c.width() - 36), 38)
        in_mode = self.mode == 0
        for wdg in self.wi.values():
            wdg.setVisible(in_mode)
        for wdg in self.w.values():
            wdg.setVisible(not in_mode)
        if in_mode:
            hw, mw = self.wi["ih"], self.wi["im"]
            hw.move(int(cx - 14 - hw.width()), int(c.y() + 158))
            mw.move(int(cx + 14), int(c.y() + 158))
            self.go.setGeometry(int(c.x() + 18), int(c.y() + 350), int(c.width() - 36), 42)
            self._sync_in()
        else:
            hw, mw = self.w["h"], self.w["m"]
            hw.move(int(cx - 14 - hw.width()), int(c.y() + 158))
            mw.move(int(cx + 14), int(c.y() + 158))
            dw, mow, yw = self.w["d"], self.w["mo"], self.w["y"]
            total = dw.width() + mow.width() + yw.width() + 28
            x = cx - total / 2
            for wdg in (dw, mow, yw):
                wdg.move(int(x), int(c.y() + 346))
                x += wdg.width() + 14
            self.go.setGeometry(int(c.x() + 18), int(c.y() + 494), int(c.width() - 36), 42)
            self._sync_wheels()
        for r in self.rows:
            r.hide()
            r.deleteLater()
        self.rows = []
        y = c.y() + top + 28
        for it in rows:
            row = ReminderRow(it, self, done=it in done)
            row.setGeometry(int(c.x() + 18), int(y), int(c.width() - 36), 48)
            row.removed.connect(self._remove)
            row.popped.connect(self._pop)
            row.show()
            self.rows.append(row)
            y += 52
        self._more = more
        self._list_top = top
        self._update_button()
        self.update()

    def _refresh(self):
        for r in self.rows:
            r.update()
        self._update_button()

    # ---------- открытие ----------
    def open_over(self, cat):
        from reminders import round_up
        self.msg = ""
        self.edit.clear()
        self.in_min = 20
        self.at = datetime.fromtimestamp(round_up(time.time()))       # ближайшее ровное время
        self._layout()
        self.pin_open(cat, focus=self.edit)          # 2.25.1: можно отцепить / закрепить, как чат
        self.tick.start(15000)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.voice is not None:
            self.voice.cancel()
            self.vtimer.stop()
        self.tick.stop()
        self.picker.hide()

    # ---------- действия ----------
    def create(self):
        from reminders import parse_phrase
        text = self.edit.text().strip()
        ph = parse_phrase(text)
        if ph:
            text, at = ph
        else:
            at = self._when()
        if not text:
            self.msg = _tr("Напиши, о чём напомнить")
            self.edit.setFocus()
            self.update()
            return
        if at <= time.time() + 5:
            self.msg = _tr("Это время уже прошло")
            self.update()
            return
        self.cat.add_reminder(text[0].upper() + text[1:], at)
        self.float_out()

    def _remove(self, rid):
        self.cat.reminders.remove(rid)
        self._layout()

    def _pop(self, rid):
        """Выполненная лопается, а всё, что выше, мягко падает на её место."""
        row = next((r for r in self.rows if r.item["id"] == rid), None)
        if row is None or getattr(self, "_popping", False):
            return
        self._popping = True
        PopFx(row.geometry(), self)
        row.hide()

        def finish():
            self._popping = False
            self.cat.reminders.dismiss(rid)
            old = self.pos()
            self._layout()                      # окно стало ниже на одну строку (низ на месте)
            new = self.pos()
            if new != old:
                self.move(old)
                an = QPropertyAnimation(self, b"pos", self)
                an.setDuration(480)
                an.setStartValue(old)
                an.setEndValue(new)
                an.setEasingCurve(QEasingCurve.OutBounce)
                an.start(QPropertyAnimation.DeleteWhenStopped)
        QTimer.singleShot(380, finish)

    # ---------- голос ----------
    def toggle_voice(self):
        if self.voice is None:
            return
        st = self.voice.state
        if st == "listening":
            self.voice.stop()
            return
        if st == "recognizing":
            return
        self.edit.clear()
        self.edit.setPlaceholderText(_tr("Говори — я слушаю…"))
        self.msg = ""
        self.voice.start()
        self.vtimer.start(30)

    def _voice_tick(self):
        from reminders import parse_phrase
        v = self.voice
        st = v.state
        self.mic_btn.active = st in ("listening", "recognizing")
        self.mic_btn.icon = "stop" if st == "listening" else "mic"
        target = v.level if st == "listening" else (0.35 + 0.25 * math.sin(time.time() * 6) if st == "recognizing" else 0)
        self.mic_btn.pulse += (target - self.mic_btn.pulse) * 0.35
        self.mic_btn.update()
        if st == "recognizing":
            self.edit.setPlaceholderText(_tr("Распознаю…"))
        elif st == "done":
            v.state = "idle"
            self.edit.setPlaceholderText(_tr("Что напомнить?"))
            self.edit.setText(v.text[:1].upper() + v.text[1:])
            if parse_phrase(v.text):                 # сказали и время — сразу ставим
                self.create()
                return
            self._update_button()
        elif st == "error":
            v.state = "idle"
            self.edit.setPlaceholderText(_tr("Что напомнить?"))
            self.msg = v.error
            self.update()
        if v.state == "idle" and self.mic_btn.pulse < 0.02:
            self.vtimer.stop()
            self.mic_btn.pulse = 0.0
            self.mic_btn.active = False
            self.mic_btn.icon = "mic"

    # ---------- рисование ----------
    def mouseMoveEvent(self, e):
        self.crv.move(e.position())
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self.crv.leave()

    def paint_content(self, p):
        c = self.card
        cpath = QPainterPath()
        cpath.addRoundedRect(c, 26, 26)
        self.crv.paint(p, cpath, T.accent, 0.35)
        pc = QPointF(c.x() + 22 + 17, c.y() + 32)
        p.setPen(Qt.NoPen)
        p.setBrush(T.accent_soft)
        p.drawEllipse(pc, 17, 17)
        draw_icon(p, "bell", QRectF(pc.x() - 9, pc.y() - 9, 18, 18), PINK_D, 2.3)
        p.setFont(self.f_title)
        p.setPen(INK)
        p.drawText(QRectF(pc.x() + 27, c.y() + 16, 260, 32), Qt.AlignVCenter, _tr("Напомнить"))
        f = QRectF(c.x() + 18, c.y() + 62, c.width() - 36, 42)
        p.setPen(QPen(PINK, 1.5))
        p.setBrush(T.field)
        p.drawRoundedRect(f, 21, 21)
        if getattr(self, "_mode_switch", False):
            return
        p.setFont(self.f_lab)
        hw, mw = (self.wi["ih"], self.wi["im"]) if self.mode == 0 else (self.w["h"], self.w["m"])
        p.setFont(self.f_lab)
        p.setPen(T.hint)
        p.drawText(QRectF(hw.x() - 10, hw.y() + hw.height() - 2, hw.width() + 20, 16), Qt.AlignCenter, _tr("часы"))
        p.drawText(QRectF(mw.x() - 10, mw.y() + mw.height() - 2, mw.width() + 20, 16), Qt.AlignCenter, _tr("минуты"))
        if self.mode == 0:
            hcy = hw.y() + 18 + hw.box_h / 2
            p.setFont(font(30, QFont.Bold))
            p.setPen(INK)
            p.drawText(QRectF(hw.x() + hw.width(), hcy - 30, mw.x() - hw.x() - hw.width(), 56), Qt.AlignCenter, ":")
        else:
            p.setFont(font(13, QFont.Bold))
            for a, b in (("d", "mo"), ("mo", "y")):
                wa, wb = self.w[a], self.w[b]
                dcy = wa.y() + 18 + wa.box_h / 2
                p.drawText(QRectF(wa.x() + wa.width(), dcy - 19, wb.x() - wa.x() - wa.width(), 38), Qt.AlignCenter, ".")
            hcy = hw.y() + 18 + hw.box_h / 2
            p.setFont(font(30, QFont.Bold))
            p.setPen(INK)
            p.drawText(QRectF(hw.x() + hw.width(), hcy - 30, mw.x() - hw.x() - hw.width(), 56), Qt.AlignCenter, ":")
            p.setFont(self.f_lab)
            p.setPen(T.hint)
            dw = self.w["d"]
            p.drawText(QRectF(c.x(), dw.y() + dw.height() - 2, c.width(), 16), Qt.AlignCenter, _tr("день · месяц · год"))
        p.setFont(self.f_lab)
        if self.msg:
            p.setPen(T.err_fg)
            p.drawText(QRectF(c.x() + 18, c.y() + 104, c.width() - 36, 12), Qt.AlignRight | Qt.AlignVCenter,
                       QFontMetrics(self.f_lab).elidedText(self.msg, Qt.ElideRight, int(c.width() - 60)))
        y = c.y() + self._list_top
        n = len(self.cat.reminders.upcoming())
        if self.rows:
            p.setPen(MUTED)
            p.drawText(QRectF(c.x() + 18, y + 4, 200, 18), Qt.AlignVCenter, _tr("Активные · {n}").format(n=n))
            if self._more:
                p.drawText(QRectF(c.x() + 18, y + 28 + len(self.rows) * 52, c.width() - 36, 18), Qt.AlignVCenter,
                           _tr("и ещё {n}").format(n=self._more))
        else:
            p.setPen(T.hint)
            p.drawText(QRectF(c.x() + 18, y + 6, c.width() - 36, 18), Qt.AlignCenter,
                       _tr("Можно и голосом: «через 20 минут выключить чайник»") if self.voice else _tr("Нет активных напоминаний"))


# ===================================================================
class SearchBar(FloatWindow):
    """Облачко «Поиск» раздвигается в длинную строку."""
    W, H = 480, 136
    BAR = QRectF(20, 10, 440, 96)
    ENGINES = {"yandex": "https://yandex.ru/search/?text={}",
               "google": "https://www.google.com/search?q={}"}

    def __init__(self, get_engine, *, voice_enabled=True):
        super().__init__(self.W, self.H)
        self.get_engine = get_engine
        self.p = 1.0
        self.from_rect = QRectF(self.BAR)
        self.edit = QLineEdit(self)
        self.edit.setPlaceholderText(_tr("Спроси у Тимоши…"))
        self.edit.setFrame(False)
        self.edit.setFont(font(16))
        themed(self.edit, edit_css)
        self.edit.returnPressed.connect(self.go)
        self.fx = QGraphicsOpacityEffect(self.edit)
        self.edit.setGraphicsEffect(self.fx)
        self.go_btn = IconButton("enter", 32, self, bg=PINK, fg=T.on_accent, hover_bg=PINK_D, icon_size=19,
                                 stroke=2.4)
        self.go_btn.clicked.connect(self.go)
        if voice_enabled:
            self.mic_btn = IconButton("mic", 32, self, bg=T.mic_bg, fg=T.mic_fg, icon_size=18,
                                      stroke=2.2)
            self.mic_btn.setToolTip(_tr("Сказать запрос голосом"))
            self.mic_btn.clicked.connect(self.toggle_voice)
        self.edit.textEdited.connect(self._typed)
        self.voice = _voice_query() if voice_enabled else None
        if self.voice is not None:
            self.vtimer = QTimer(self)
            self.vtimer.timeout.connect(self._voice_tick)
        self.auto_go_at = 0.0
        self.status = ""
        self.anim = None
        self.grow = QVariantAnimation(self)
        self.grow.setDuration(520)
        self.grow.setEasingCurve(QEasingCurve.OutCubic)
        self.grow.valueChanged.connect(self._step)
        self.hint = font(12)
        self.hint_dark = False
        self._layout()

    def open_from(self, cloud_rect, cat):
        x = cat.mapToGlobal(QPoint(int(220 * cat.k), 0)).x() - self.W // 2
        y = cloud_rect.y() - 10
        scr = QGuiApplication.screenAt(cloud_rect.center()) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        x = max(a.left() + 4, min(x, a.right() - self.W - 4))
        y = max(a.top() + 4, y)
        self.closing = False
        self.hint_dark = sample_dark([QRect(x + 60, y + int(self.BAR.bottom()) + 4, self.W - 120, 20)])[0]
        self.move(x, y)
        self.from_rect = QRectF(cloud_rect.x() - x, cloud_rect.y() - y, cloud_rect.width(), cloud_rect.height())
        self.edit.clear()
        self.edit.setPlaceholderText(_tr("Спроси у Тимоши…"))
        self.status = ""
        self.p = 0.0
        self._layout()
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.grow.stop()
        self.grow.setStartValue(0.0)
        self.grow.setEndValue(1.0)
        self.grow.start()
        self.edit.setFocus()

    def _step(self, v):
        self.p = v
        self._layout()
        self.update()
        if v >= 1.0:
            self.edit.setFocus()

    def _rect(self):
        a, b, t = self.from_rect, self.BAR, self.p
        return QRectF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t,
                      a.width() + (b.width() - a.width()) * t, a.height() + (b.height() - a.height()) * t)

    def _field(self):
        r = self._rect()
        return QRectF(r.x() + 46 * r.width() / 440, r.y() + r.height() * 0.29, r.width() - 92 * r.width() / 440, 42)

    def _layout(self):
        f = self._field()
        self.edit.setGeometry(int(f.x() + 44), int(f.y() + 6), max(10, int(f.width() - (128 if self.voice else 90))), 30)
        self.go_btn.move(int(f.right() - 37), int(f.y() + 5))
        if self.voice is not None:
            self.mic_btn.move(int(f.right() - 37 - 38), int(f.y() + 5))
        op = max(0.0, (self.p - 0.55) / 0.45)
        self.fx.setOpacity(op)
        self.go_btn.setVisible(op > 0.05)
        if self.voice is not None:
            self.mic_btn.setVisible(op > 0.05)

    # ---------- голосовой запрос ----------
    def toggle_voice(self):
        if self.voice is None:
            return
        st = self.voice.state
        if st == "listening":
            self.voice.stop()                     # второе нажатие — «я договорил»
            return
        if st == "recognizing":
            return
        self.auto_go_at = 0.0
        self.edit.clear()
        self.edit.setPlaceholderText(_tr("Говори — я слушаю…"))
        self.status = _tr("Скажи запрос — Тимоша сам поймёт, когда ты закончишь")
        self.voice.start()
        self.vtimer.start(30)
        self.update()

    def _typed(self, _):
        if self.auto_go_at:                       # начал править — не открываем сам
            self.auto_go_at = 0.0
            self.status = _tr("Enter — открыть в браузере")
            self.update()

    def _voice_tick(self):
        v = self.voice
        st = v.state
        self.mic_btn.active = st in ("listening", "recognizing")
        self.mic_btn.icon = "stop" if st == "listening" else "mic"
        target = v.level if st == "listening" else (0.35 + 0.25 * math.sin(time.time() * 6) if st == "recognizing" else 0)
        self.mic_btn.pulse += (target - self.mic_btn.pulse) * 0.35
        self.mic_btn.update()
        if st == "recognizing":
            self.edit.setPlaceholderText(_tr("Распознаю…"))
            self.status = _tr("Распознаю…")
        elif st == "done":
            v.state = "idle"
            self.edit.setText(v.text)
            self.edit.setPlaceholderText(_tr("Спроси у Тимоши…"))
            self.edit.setFocus()
            self.auto_go_at = time.time() + 2.0
        elif st == "error":
            v.state = "idle"
            self.edit.setPlaceholderText(_tr("Спроси у Тимоши…"))
            self.status = v.error
            self.mic_btn.pulse = 0.0
        if self.auto_go_at:
            left = self.auto_go_at - time.time()
            if left <= 0:
                self.auto_go_at = 0.0
                self.go()
                return
            self.status = _tr("Открою через {n} с · Enter — сразу · правка текста — отмена").format(n=math.ceil(left))
        if v.state == "idle" and not self.auto_go_at and self.mic_btn.pulse < 0.02:
            self.vtimer.stop()
            self.mic_btn.pulse = 0.0
            self.mic_btn.active = False
            self.mic_btn.icon = "mic"
        self.update()

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.voice is not None:
            self.voice.cancel()
            self.vtimer.stop()
            self.auto_go_at = 0.0
            self.mic_btn.pulse = 0.0
            self.mic_btn.active = False
            self.mic_btn.icon = "mic"

    def go(self):
        q = self.edit.text().strip()
        self.auto_go_at = 0.0
        if not q:
            return
        if re.match(r'^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$', q) and " " not in q:
            url = q if q.startswith("http") else "https://" + q
        else:
            url = self.ENGINES.get(self.get_engine(), self.ENGINES["yandex"]).format(quote_plus(q))
        QDesktopServices.openUrl(QUrl(url))
        self.float_out()

    def paintEvent(self, _):
        p = begin_clear(self)
        r = self._rect()
        t = self.p
        if t < 1:
            paint_cloud(p, r, long=False, alpha=1 - t)
        paint_cloud(p, r, long=True, alpha=min(1.0, t * 1.5))
        op = max(0.0, (t - 0.45) / 0.55)
        if op > 0:
            f = self._field()
            p.setOpacity(op)
            p.setPen(QPen(PINK, 1.5))
            p.setBrush(T.field)
            p.drawRoundedRect(f, 21, 21)
            draw_icon(p, "search", QRectF(f.x() + 14, f.y() + 10, 22, 22), T.hint, 2.4)
            p.setFont(self.hint)
            p.setOpacity(1.0)
            hint = self.status or (_tr("Enter — открыть в браузере · микрофон — сказать голосом · Esc — закрыть")
                                   if self.voice else _tr("Enter — открыть в браузере · Esc — закрыть"))
            hint = QFontMetrics(self.hint).elidedText(hint, Qt.ElideRight, self.W - 20)
            draw_label(p, QRectF(0, r.bottom() + 6, self.W, 18), hint, self.hint_dark, op)


# ===================================================================
def LIST_CSS():
    return f"""
QListWidget {{ background: transparent; border: none; outline: none; color: {hexc(T.text)}; }}
QListWidget::item {{ padding: 5px 10px; border-radius: 10px; margin: 1px 0; }}
QListWidget::item:hover {{ background: {hexc(T.soft2)}; }}
QListWidget::item:selected {{ background: {hexc(T.accent_soft)}; color: {hexc(T.ink)}; }}
""" + SCROLL_CSS()


def SCROLL_CSS():
    return f"""
QScrollBar:vertical {{ width: 6px; background: transparent; margin: 4px 0; }}
QScrollBar::handle:vertical {{ background: {hexc(T.scroll)}; border-radius: 3px; min-height: 24px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""



from PySide6.QtWidgets import QScrollArea as _QScrollArea


class SmoothScroll(_QScrollArea):
    """2.24b: колесо прокручивает плавно, полоска видна только пока крутишь или навёл на неё;
    вбок список никогда не сдвигается (даже если что-то чуть шире окна)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._an = QVariantAnimation(self)
        self._an.setDuration(260)
        self._an.setEasingCurve(QEasingCurve.OutCubic)
        self._an.valueChanged.connect(lambda v: self.verticalScrollBar().setValue(int(round(v))))
        self._goal = None
        self._shown = None
        self._hide_t = QTimer(self)
        self._hide_t.setSingleShot(True)
        self._hide_t.timeout.connect(lambda: self._bar(False))
        sb = self.verticalScrollBar()
        sb.valueChanged.connect(lambda _: self._poke())
        hb = self.horizontalScrollBar()
        hb.rangeChanged.connect(lambda *_: hb.setValue(0))
        hb.valueChanged.connect(lambda v: hb.setValue(0) if v else None)
        self._bar(False)

    def _bar(self, on):
        if on == self._shown:
            return
        self._shown = on
        c = hexc(T.scroll) if on else "transparent"
        self.verticalScrollBar().setStyleSheet(
            "QScrollBar:vertical{width:6px;background:transparent;margin:4px 0;}"
            "QScrollBar::handle:vertical{background:%s;border-radius:3px;min-height:24px;}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}" % c)

    def _poke(self):
        self._bar(True)
        self._hide_t.start(1100)

    def wheelEvent(self, e):
        sb = self.verticalScrollBar()
        if sb.maximum() <= 0:
            e.ignore()
            return
        d = e.angleDelta().y()
        if not d:
            return super().wheelEvent(e)
        base = self._goal if (self._goal is not None and self._an.state() == QVariantAnimation.Running) else sb.value()
        self._goal = max(sb.minimum(), min(sb.maximum(), base - d / 120.0 * 72))
        self._an.stop()
        self._an.setStartValue(float(sb.value()))
        self._an.setEndValue(float(self._goal))
        self._an.start()
        e.accept()

    def enterEvent(self, e):
        super().enterEvent(e)
        if self.verticalScrollBar().maximum() > 0:
            self._poke()


class PillMenu(QWidget):
    """Маленькое меню у курсора: плавно появляется и тает. items — [(key, текст, иконка, отмечен?)], None — черта."""
    picked = Signal(str)

    def __init__(self, parent, floating=False):
        flags = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint if floating else Qt.Widget
        super().__init__(parent, flags)
        if floating:
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.items = []
        self.hover = -1
        self.f = font(13, QFont.DemiBold)
        self.fh = font(11, QFont.Bold)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.eff)
        self.anim = QPropertyAnimation(self.eff, b"opacity", self)
        self.anim.finished.connect(self._done)
        self.hide()

    ROW = 32

    def popup(self, pos, items):
        self.items = items
        fm = QFontMetrics(self.f)
        w = max([fm.horizontalAdvance(t) for it in items if it for (_, t, _, _) in [it]] + [80]) + 84
        if any(it and it[0].startswith("~") for it in items):
            w = max(w, 300)
        self._sl = None
        h = sum(self.ROW if it else 9 for it in items) + 12
        par = self.parent()
        if self.isWindow():
            anchor = par.mapToGlobal(QPointF(pos).toPoint())
            screen = QGuiApplication.screenAt(anchor) or par.screen()
            area = screen.availableGeometry()
            x = max(area.left(), min(anchor.x() - 20, area.right() - w + 1))
            y = max(area.top(), min(anchor.y() - 12, area.bottom() - h + 1))
        else:
            x = max(14, min(int(pos.x()) - 20, par.width() - w - 14))
            y = max(10, min(int(pos.y()) - 12, par.height() - h - 10))
        self.setGeometry(x, y, w, h)
        self.hover = -1
        self.anim.stop()
        self.anim.setDuration(260)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.eff.setOpacity(0.0)
        self.show()
        self.raise_()
        self.anim.start()

    def fade(self):
        if not self.isVisible() or (self.anim.state() == QPropertyAnimation.Running
                                    and self.anim.endValue() == 0.0):
            return
        self.anim.stop()
        self.anim.setDuration(200)
        self.anim.setStartValue(self.eff.opacity())
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _done(self):
        if self.anim.endValue() == 0.0:
            self.hide()

    def _row_at(self, y):
        yy = 6
        for i, it in enumerate(self.items):
            h = self.ROW if it else 9
            if yy <= y < yy + h:
                return i if it and it[0] and not it[0].startswith("!") else -1
            yy += h
        return -1

    def _slider_track(self, rr):
        return QRectF(rr.x() + 132, rr.center().y() - 2.5, rr.width() - 132 - 52, 5)

    def _row_rect(self, idx):
        yy = 6
        for i, it in enumerate(self.items):
            h = self.ROW if it else 9
            if i == idx:
                return QRectF(6, yy, self.width() - 12, self.ROW)
            yy += h
        return QRectF()

    def _slide_to(self, x):
        i = self._sl
        key, text, icon, v = self.items[i]
        tr = self._slider_track(self._row_rect(i))
        nv = 0.3 + 0.7 * max(0.0, min(1.0, (x - tr.x()) / max(1.0, tr.width())))
        self.items[i] = (key, text, icon, nv)
        self.picked.emit("%s:%.3f" % (key, nv))
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        i = self._row_at(e.position().y())
        if i >= 0 and self.items[i][0].startswith("~"):     # ползунок: двигается сразу, меню не закрывается
            self._sl = i
            self._slide_to(e.position().x())

    def mouseMoveEvent(self, e):
        if self.__dict__.get("_sl") is not None and (e.buttons() & Qt.LeftButton):
            self._slide_to(e.position().x())
            return
        i = self._row_at(e.position().y())
        if i != self.hover:
            self.hover = i
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.RightButton:
            self.fade()
            return
        if e.button() != Qt.LeftButton:
            return
        if self.__dict__.get("_sl") is not None:
            self._sl = None
            return
        i = self._row_at(e.position().y())
        if i >= 0 and self.items[i][0].startswith("~"):
            return
        if i >= 0:
            click_sfx()
            key = self.items[i][0]
            if key.startswith("ambient_cover:"):
                self.items = [(k, text, icon, k == key) if k.startswith("ambient_cover:") else (k, text, icon, on)
                              for k, text, icon, on in self.items]
                self.update()
            else:
                self.fade()
            self.picked.emit(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawRoundedRect(r.translated(0, 3), 16, 16)
        bg = QColor(T.bg); bg.setAlphaF(0.96)
        p.setBrush(bg)
        acc = QColor(PINK); acc.setAlphaF(0.55)
        p.setPen(QPen(acc, 1.2))
        p.drawRoundedRect(r, 16, 16)
        y = 6
        for i, it in enumerate(self.items):
            if not it:
                p.setPen(QPen(T.line, 1))
                p.drawLine(QPointF(14, y + 4.5), QPointF(self.width() - 14, y + 4.5))
                y += 9
                continue
            key, text, icon, on = it
            rr = QRectF(6, y, self.width() - 12, self.ROW)
            if key.startswith("~"):                        # ползунок, как у прозрачности Тимоши
                p.setFont(self.f)
                p.setPen(INK)
                p.drawText(rr.adjusted(12, 0, 0, 0), Qt.AlignVCenter, text)
                tr = self._slider_track(rr)
                f = (float(on) - 0.3) / 0.7
                p.setPen(Qt.NoPen)
                p.setBrush(T.track)
                p.drawRoundedRect(tr, 2.5, 2.5)
                p.setBrush(PINK)
                p.drawRoundedRect(QRectF(tr.x(), tr.y(), tr.width() * f, 5), 2.5, 2.5)
                kx = tr.x() + tr.width() * f
                if i == self.hover or self.__dict__.get("_sl") == i:
                    gl = QColor(PINK); gl.setAlpha(60)
                    p.setBrush(gl)
                    p.drawEllipse(QPointF(kx, tr.center().y()), 9, 9)
                p.setBrush(QColor("#ffffff"))
                p.setPen(QPen(PINK, 2))
                p.drawEllipse(QPointF(kx, tr.center().y()), 6, 6)
                p.setPen(MUTED)
                p.drawText(QRectF(tr.right() + 8, rr.y(), 44, rr.height()), Qt.AlignVCenter, "%d%%" % round(float(on) * 100))
                y += self.ROW
                continue
            if i == self.hover and key:
                p.setPen(Qt.NoPen)
                hb = QColor(PINK); hb.setAlphaF(0.22)
                p.setBrush(hb)
                p.drawRoundedRect(rr, 10, 10)
            if not key:                                   # подзаголовок
                p.setFont(self.fh)
                p.setPen(MUTED)
                p.drawText(rr.adjusted(10, 0, 0, 0), Qt.AlignVCenter, text)
            else:
                p.setOpacity(0.38 if key.startswith("!") else 1.0)       # недоступный пункт — бледный
                if isinstance(icon, QImage):
                    p.drawImage(QRectF(rr.x() + 9, rr.center().y() - 10, 20, 20), icon)
                elif icon:
                    draw_icon(p, icon, QRectF(rr.x() + 10, rr.center().y() - 8, 16, 16), INK, 2.2)
                p.setFont(self.f)
                p.setPen(INK)
                p.drawText(rr.adjusted(34, 0, -24, 0), Qt.AlignVCenter, text)
                p.setOpacity(1.0)
                if on:
                    p.setPen(Qt.NoPen)
                    p.setBrush(PINK)
                    p.drawEllipse(QPointF(rr.right() - 14, rr.center().y()), 4.5, 4.5)
            y += self.ROW


AMB_EQ = (("bars", _tr("Хромовые столбики")), ("mirror", _tr("Зеркальный")), ("wave", _tr("Волна")),
          ("bolt", _tr("Бегущий импульс")), ("retro", _tr("Ретро-индикатор")))


class MusicPanel(Card):
    """Плеер: «Сейчас играет» (браузер и другие программы) и «Мои треки» (свой проигрыватель Тимоши)."""
    LAGOON_PLAYER_PALETTE = True
    CW = 380            # ширина карточки
    BASE = 296          # высота без плейлиста (с нижней строкой: повтор, перемешать, громкость)
    LIST = 236          # высота раскрытого плейлиста

    NOW_COVERS = {
        "chrome": ("C5", "04", "03", "C2"),
        "aqua": ("A2", "A1", "A3", "A4"),
        "lagoon": ("base", "L1", "L2", "L3"),
        "memory": ("09", "M2", "T1", "T2", "T3"),
        "newyear": ("N1", "W1", "W2", "W3"),
        "maslenitsa": ("MS1", "MS2", "MS3", "MS4"),
    }

    NOW_COVER_NAMES = {
        "C5": "Неоновый тоннель", "04": "Сияние над горами", "03": "Мост в тумане", "C2": "Ночной экспресс",
        "A2": "Стеклянная сфера", "A1": "Солнечные холмы", "A3": "Водопад в саду", "A4": "Остров в капле",
        "base": "Тихая вода", "L1": "Бухта на закате", "L2": "Лунная лагуна", "L3": "Причал в тумане",
        "09": "Дождь за окном поезда", "M2": "Голубой экран", "T1": "Вечерний трамвай",
        "T2": "Компьютер из нулевых", "T3": "Радио на кухне",
        "MS1": "Масленичная ярмарка", "MS2": "Блины на ярмарке",
        "MS3": "Чай у окна", "MS4": "Последний зимний закат",
        "N1": "Камин над деревней", "W1": "Ёлка на мансарде", "W2": "Какао у окна", "W3": "Имбирные пряники",
    }

    folder_changed = Signal(str)

    def __init__(self, media, local):
        super().__init__(self.CW, self.BASE, popup=False)
        self.cw = self.CW                  # ширина карточки (у отцепленного плеера меняется за край)
        self.list_full = self.LIST         # высота раскрытого плейлиста (у отцепленного — тоже)
        self.media, self.local = media, local
        self.my_local = local              # «Мои треки»
        self.tplay = None                  # ТимошаPlay (ставит desk_cat)
        self._spin, self._spin_t = 0.0, time.time()
        self.cover_reveal = Reveal(self, radius=130)
        self.crv = Reveal(self, radius=170)    # мягкое свечение за курсором по всему плееру
        self.mode = "system"
        self.last_src = "system"           # какой музыкой управляли последней: system / local
        self._was_playing = (False, False)
        self.list_h = 0.0
        self.list_open = False
        self.cat = None
        self.dragging = None             # доля 0..1, пока тянем ползунок

        self.tabs = TabBar([_tr("Сейчас играет"), _tr("Мои треки"), _tr("Сервисы")], 0, self._anything_playing, self)
        self.tabs.changed.connect(lambda i: self.set_mode(("system", "local", "services")[i]))
        self.sview = ServicesView(self)
        self.sview.hide()
        self._watch = (None, 0.0, False)        # «смотрит» или «слушает»: (ключ, когда проверить снова, ответ)
        self.b_close = IconButton("close", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self._close_btn)
        # режимы (правый клик): обычный у Тимоши / закреплён над Тимошей / отцеплен (живёт сам по себе)
        self.free = False                   # отцеплен — постоянно, пока не вернёшь
        self.stick = False                  # закреплён над Тимошей: не закрывается и ездит вместе с ним
        self.docked = False                 # отцеплен, но примагничен к Тимоше (поднесли) — ездит с ним
        self.b_pin = IconButton("pin", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.2)
        self.b_pin.hide()                   # кнопки нет — всё правым кликом
        self._wdrag = None                  # запасной способ переноса (если система не умеет)
        self._moving = False                # плеер переносится системой (как обычное окно)
        self._rs = None                     # тянем край: (края, курсор, ширина, плейлист, геометрия)
        self.free_pos = None                # где стоит отцепленный плеер
        self.shown_at = 0.0
        self.move_timer = QTimer(self)
        self.move_timer.timeout.connect(self._move_poll)
        self._press = None                  # нажали на свободное место отцепленного: перенос — только после сдвига
        # челка у края экрана (отцепленный плеер поднесли к верху или к низу)
        self.bar_side = None                # None / "top" / "bottom"
        self.bar_k, self.bar_v, self.bar_kT = 0.0, 0.0, 0.0
        self.bar_w, self.bar_wv, self.bar_wT = 720.0, 0.0, 720.0
        self.bar_cx = None
        self.bar_area = None
        self.bar_from = None                # окно-карточка, из которого / в которое перетекаем
        self.vol_k = 0.0                    # громкость в челке: кнопка разъезжается в ползунок
        self._bdrag = None
        self.bar_pull, self.bar_pv = 0.0, 0.0     # насколько челку оттянули от края (пружинит обратно)
        # прятаться за край: bar_h 0 — видна, 1 — спрятана (остаётся ручка); всё на пружинке
        self.bar_h, self.bar_hv, self.bar_hT = 0.0, 0.0, 0.0
        self.bar_auto = False                 # «Автоскрытие»: уезжает, когда курсор ушёл; выезжает к курсору у края
        self.bar_grip = True                  # ручка на видимой челке (у спрятанной — всегда)
        self.bar_alpha = 1.0                  # прозрачность фона челки (только у челки)
        self._bar_a = 1.0
        self._hdrag = None                    # тянем ручку спрятанной челки
        self._away_t = None
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self._bar_watch)
        self._bt = time.time()
        self.bar_timer = QTimer(self)
        self.bar_timer.timeout.connect(self._bar_step)
        self.out_timer = QTimer(self)       # клик мимо — закрыться (сами, без Qt.Popup)
        self.out_timer.timeout.connect(self._outside_poll)
        self._res_timer = QTimer(self)
        self._res_timer.setSingleShot(True)
        self._res_timer.setInterval(16)
        self._res_timer.timeout.connect(self._res_step)
        self._rs_goal = None
        self._rs_surface = None
        self._page_surface = False
        self._rs_velocity = (0.0, 0.0)
        self.b_mix = IconButton("dice", 26, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.0)
        self.b_mix.setToolTip(_tr("Перемешать весь плейлист и включить первый"))
        self.b_mix.clicked.connect(self._shuffle_all)
        self.b_mix.hide()
        # фоновый режим: вместо плеера — атмосфера, название трека и эквалайзер
        self.ambient = False
        self.amb_k = 0.0                    # 0 — плеер, 1 — фон (плавный переход)
        self.amb_anim = QVariantAnimation(self)
        self.amb_anim.setDuration(650)
        self.amb_anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.amb_anim.valueChanged.connect(self._amb_step)
        self.amb_timer = QTimer(self)
        self.amb_timer.timeout.connect(lambda: self.update(self.card.toRect()))
        self.amb_bars = [0.0] * 20
        self.amb_flies = []
        self.pill = PillMenu(self, floating=True)
        self.pill.picked.connect(self._pill_pick)
        self.pill_watch = QTimer(self)
        self.pill_watch.timeout.connect(self._poll_pill_click)
        self.b_prev = IconButton("prev", 46, self, icon_size=22)
        self.b_play = IconButton("pause", 62, self, bg=PINK, fg=T.on_accent, hover_bg=PINK_D,
                                 icon_size=26, glow=True)
        self.b_next = IconButton("next", 46, self, icon_size=22)
        self.b_list = IconButton("list", 38, self, icon_size=19, stroke=2.3)
        self.b_folder = IconButton("folder", 38, self, icon_size=18, stroke=2.2)
        self.b_prev.clicked.connect(lambda: self._act("prev"))
        self.b_next.clicked.connect(lambda: self._act("next"))
        self.b_play.clicked.connect(lambda: self._act("play_pause"))
        self.b_list.clicked.connect(self.toggle_list)
        self.b_folder.clicked.connect(self.choose_folder)
        self.b_list.setToolTip(_tr("Плейлист"))
        self.b_folder.setToolTip(_tr("Выбрать папку с музыкой"))
        # нижняя строка: слева повтор и перемешать, справа громкость
        self.b_repeat = IconButton("repeat", 32, self, bg=CREAM, fg=T.icon, icon_size=17, stroke=2.2)
        self.b_shuffle = IconButton("shuffle", 32, self, bg=CREAM, fg=T.icon, icon_size=17, stroke=2.2)
        self.b_vol = IconButton("vol", 32, self, bg=CREAM, fg=T.icon, icon_size=17, stroke=2.0)
        self.b_repeat.clicked.connect(self._cycle_repeat)
        self.b_shuffle.clicked.connect(self._toggle_shuffle)
        self.b_vol.clicked.connect(self._toggle_mute)
        # «Сейчас играет»: вместо повтора/перемешать (браузер и Яндекс Музыка их не дают) — эквалайзер
        self.eq = EqBars(self._eq_level, lambda: bool(self._info().get("playing")), self,
                         label=lambda: _tr("Тимоша смотрит с тобой") if self._watching() else _tr("Тимоша слушает с тобой"))
        self.vol = VolSlider(self)
        self.vol.setRange(0, 100)
        self.vol.setFixedWidth(118)
        self.vol.valueChanged.connect(self._set_volume)
        from winsys import AppVolume
        self.appvol = AppVolume()
        self._vol_read_at = 0.0
        self._vol_master = False
        self._unmute = 70
        self.repeat_mode = "off"

        self.listw = TrackList(self)
        self.listw.picked.connect(self._pick_row)
        self.listw.moved.connect(self._move_row)
        self.listw.hide()

        self.grow = QVariantAnimation(self)
        self.grow.setDuration(320)
        self.grow.setEasingCurve(QEasingCurve.OutCubic)
        self.grow.valueChanged.connect(self._grow_step)
        self.page_resize = QVariantAnimation(self)
        self.page_resize.setDuration(260)
        self.page_resize.setEasingCurve(QEasingCurve.InOutCubic)
        self.page_resize.valueChanged.connect(self._page_height_step)
        self._system_extra = 0.0
        self._clipped_controls = set()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.spin_timer = QTimer(self)
        self.spin_timer.timeout.connect(lambda: self.update(self._player_cover_rect().adjusted(-6, -6, 6, 8).toAlignedRect()))
        self.hide_at = 0
        self.hovered = False
        self._cover = None
        self._cover_src = None
        self._cover_size = 84
        self._now_fallbacks = {}
        self._ambient_backdrops = {}
        self._ambient_source = (None, None)
        self._list_sig = None
        self.f_title = font(17, QFont.Bold)
        self.f_artist = font(13)
        self.f_chip = font(11, QFont.DemiBold)
        self.f_time = font(11)
        self.f_small = font(12)
        self.setMouseTracking(True)
        self._relayout()

    # ---------- источник ----------
    def _track_last(self):
        """Если какой-то источник САМ начал играть (а другой молчит) — он становится «последним»."""
        lp, sp = self.local.playing(), bool(self.media.info.get("playing"))
        was_l, was_s = self._was_playing
        if lp and not was_l and not sp:
            self.last_src = "local"
        elif sp and not was_s and not lp:
            self.last_src = "system"
        self._was_playing = (lp, sp)

    def _auto_mode(self):
        self._track_last()
        if self._tp_outside():
            return "system"
        if self.local.playing() and not self.media.info.get("playing"):
            return "local"
        if self.media.info.get("playing") and not self.local.playing():
            return "system"
        return self.last_src if (self.last_src == "system" or self.local.has_track()) else "system"

    def _anything_playing(self):
        return bool(self.media.info.get("playing")) or self.local.playing() or self._tp_outside()

    def _watching(self):
        """Видео (YouTube, Rutube, VK Видео, Кинопоиск), а не музыка? Проверяем раз в 2 с."""
        if self._src() is self.local:
            return False
        i = self.media.info
        key = (i.get("app_id", ""), i.get("title", ""))
        k0, until, ans = self._watch
        if key == k0 and time.time() < until:
            return ans
        from winsys import is_video
        ans = is_video(key[0], key[1])
        self._watch = (key, time.time() + 2.0, ans)
        return ans

    # ---------- ТимошаPlay ----------
    def set_tplay(self, tp):
        self.tplay = tp

    def tp_active(self):
        cat = self.cat
        return self.tplay is not None and cat is not None and cat.tp_enabled() and cat.tp_replace

    def _sync_local(self):
        """Вкладка 2 — «Мои треки» или ТимошаPlay (если включено «вместо «Мои треки»» или открыли плиткой)."""
        want = self.tplay if self.tp_active() else self.my_local
        if want is not None and want is not self.local:
            old = self.local
            if old.playing():
                old.stop()
            want.set_volume(old.volume)
            want.set_shuffle(old.shuffle)
            want.repeat = old.repeat
            self.local = want
            self._list_sig = None
            self._cover_src = object()
        is_tp = self.tplay is not None and self.local is self.tplay
        self.tabs.set_label(1, "ТимошаPlay" if is_tp else _tr("Мои треки"))

    def is_tplay(self):
        return self.tplay is not None and self.local is self.tplay

    def _tp_outside(self):
        """ТимошаPlay играет «сам по себе» (вкладку не подменяет) — показываем его во «Сейчас играет»."""
        return self.tplay is not None and self.local is not self.tplay and self.tplay.playing()

    def playing_player(self):
        """Какой свой плеер Тимоши сейчас играет (для комментариев и наушников); None — никакой."""
        if self._tp_outside():
            return self.tplay
        return self.local if self.local.playing() else None

    def now_track(self):
        """2.22: что сейчас играет — для экрана планшета на столе Тимоши (T-Memory)."""
        src = self.playing_player()
        info = src.info() if src is not None else (self.media.info or {})
        if src is None:
            src = self.media
        try:
            pos, end = src.position() if hasattr(src, "position") else (0, 0)
        except Exception:
            pos, end = 0, 0
        return {"title": info.get("title") or "", "artist": info.get("artist") or "",
                "frac": (pos / end) if end else None, "playing": bool(info.get("playing"))}

    def play_tplay(self):
        """Плитка ТимошаPlay: играет сам Тимоша; «Мои треки» при этом останавливаем."""
        if self.tplay is None or not self.tplay.tracks:
            return
        if self.local is not self.tplay and self.local.playing():
            self.local.stop()
        if not self.tplay.playing():
            self.tplay.set_volume(self.local.volume)
            self.tplay.play_pause()
        self.last_src = "local"

    def refresh_services(self):
        if self.mode == "services":
            self._apply_height()
            self.sview.update()

    def set_mode(self, mode):
        was = getattr(self, "mode", None)
        if was == mode:
            if self.cat is not None:
                self._sync_local()
            self.tabs.set_index({"system": 0, "local": 1, "services": 2}[mode])
            return
        if self._rs_goal is not None:
            self._end_resize(exact=True)
        self.page_resize.stop()
        self.grow.stop()
        start = self.card.height()
        if was == "system":
            self._system_extra = self.list_h
        self.mode = mode
        if self.cat is not None:
            self._sync_local()
        self.tabs.set_index({"system": 0, "local": 1, "services": 2}[mode])
        self._cover_src = object()
        self.list_open = False
        self.list_h = self._system_extra if mode == "system" and self.free else 0.0
        if not self.isVisible() or self.bar_side or self.closing:
            self._apply_height()
            return
        self._prepare_page_surface()
        target = self._target_card_height()
        if start == target:
            self._apply_height()
            return
        self.page_resize.blockSignals(True)
        self.page_resize.setStartValue(start)
        self.page_resize.setEndValue(float(target))
        self.page_resize.setCurrentTime(0)
        self.page_resize.blockSignals(False)
        self._page_height_step(start)
        self.page_resize.start()

    def _page_height_step(self, height):
        self._display_height(int(round(height)))

    def _local_now(self):
        """Показывать ли во вкладке «Сейчас играет» трек самого Тимоши (Windows о нём не знает).
        Играет только он — да; играет только браузер/плеер — нет; на паузе оба (или играют оба) —
        то, чем управляли последним. Так пауза в браузере не «перепрыгивает» на локальный трек."""
        if not self.local.has_track():
            return False
        lp, sp = self.local.playing(), bool(self.media.info.get("playing"))
        if lp != sp:
            return lp
        return self.last_src == "local"

    def _src(self):
        if self.mode == "local":
            return self.local
        if self.mode != "services" and self._tp_outside():
            return self.tplay
        if self.mode != "services" and self._local_now():
            return self.local
        return self.media

    def _info(self):
        if self.mode == "local":
            return self.local.info()
        if self._tp_outside():
            return self.tplay.info()
        if self._local_now():
            i = dict(self.local.info())
            i["chip"] = _tr("Тимоша играет · ") + self.local.folder_name()
            return i
        info = self.media.info
        if not info.get("ready"):
            return {"title": _tr("Ищу, что играет…"), "artist": "", "chip": "", "playing": False, "cover": None}
        if info.get("error"):
            return {"title": _tr("Песню не видно"), "artist": info["error"], "chip": _tr("кнопки работают"),
                    "playing": False, "cover": None}
        if not info.get("title"):
            return {"title": _tr("Сейчас ничего не играет"), "artist": _tr("включи музыку или открой «Мои треки»"),
                    "chip": "", "playing": False, "cover": None}
        return {"title": info["title"], "artist": info.get("artist", ""), "chip": info.get("app", ""),
                "playing": info.get("playing"), "cover": info.get("thumb")}

    def toggle_play(self):
        """Пауза/играть с горячей клавиши — для того, что играло или чем управляли последним."""
        self.mode = self._auto_mode()
        src = self._src()
        self.last_src = "local" if src is self.local else "system"
        src.play_pause()

    def _act(self, what):
        src = self._src()
        self.last_src = "local" if src is self.local else "system"
        getattr(src, what)()
        self.hide_at = time.time() + 20
        self.update()

    # ---------- открытие / закрытие ----------
    def open_over(self, cat, mode=None, show_list=None):
        self.cat = cat
        self._sync_local()
        if self.pinned and self.isVisible() and not self.closing:
            self.raise_()
            self.activateWindow()
            return
        if self.ambient:
            self.amb_timer.start(33 if skin.motion() >= 1 else 50)
        self.media.ensure_running()
        requested = mode or "system"
        keep_height = self.free and requested == self.mode == "system"
        self.set_mode(requested)
        if show_list is not None:
            self.list_open = show_list
        self.list_open = self.list_open and self.mode == "local"
        if not keep_height:
            self.list_h = self.list_full if self.list_open else 0.0
        self._apply_height()
        self._fill_list()
        self.hide_at = time.time() + 20
        self._vol_read_at = 0.0
        self._sync_opts()
        if self.bar_side:                           # челка у края — сразу на своём месте
            self._bar_open()
            self.timer.start(100)
            return
        # Resolve the anchor in the final canvas, including transparent resize margins.
        self._prepare_page_surface()
        pos, self.arrow = self._visible_home()
        if self.free and not self.docked and not self.stick and self.free_pos is not None:
            pos = self._fit(self.free_pos) - self.card.topLeft().toPoint() + QPoint(12, 8)
        self._tail_snap(cat, pos)
        self.float_in(pos)
        self.timer.start(100)

    def hideEvent(self, e):
        super().hideEvent(e)
        self.timer.stop()
        self.spin_timer.stop()
        self.amb_timer.stop()
        self.out_timer.stop()
        self.move_timer.stop()
        self.bar_timer.stop()
        self.auto_timer.stop()
        self._bdrag = None
        self._hdrag = None
        self._press = None
        self._moving = False
        self._wdrag = None
        self._rs = None
        self._rs_goal = None
        self._res_timer.stop()
        self.grow.stop()
        self.page_resize.stop()
        self._compact_resize_surface()
        self.pill.hide()
        self.dragging = None

    def enterEvent(self, e):
        self.hovered = True

    def leaveEvent(self, e):
        self.hovered = False
        self.hide_at = max(self.hide_at, time.time() + 8)
        self.crv.leave()
        self.cover_reveal.leave()

    def _tick(self):
        self._track_last()
        if self.pinned and not self._moving:
            self.tail_follow(self.cat)
        if self.mode == "services":
            self.hide_at = max(self.hide_at, time.time() + 2) if self.hovered else self.hide_at
        if (not self.hovered and self.dragging is None and time.time() > self.hide_at and not self.pinned):
            self.float_out()
            return
        self.b_play.icon = "pause" if self._info().get("playing") else "play"
        self.b_play.update()
        spin = self.tplay is not None and self.tplay.playing() and self._src() is self.tplay and self.mode != "services"
        note = False
        if self.ambient or skin.bg_animating() or not (spin or note):
            self.spin_timer.stop()                 # живой фон и так рисует 30 кадров в секунду — второй таймер даёт рывки
        elif not self.spin_timer.isActive() or self.spin_timer.interval() != 33:
            self.spin_timer.start(33)              # крутим только квадратик обложки, не весь плеер
        self._sync_opts()
        if self.list_open:
            self._fill_list()
        sig = (self._info().get("title"), self._info().get("artist"), self._info().get("playing"), self.mode,
               int(self._src().position()[0]) if hasattr(self._src(), "position") else 0)
        if sig != self.__dict__.get("_tick_sig"):          # перерисовываем, только если что-то поменялось
            self._tick_sig = sig
            self.update()

    # ---------- повтор, перемешать, громкость ----------
    def _own(self, src):
        """Играет сам Тимоша — «Мои треки» или ТимошаPlay (даже если открыта вкладка «Сейчас играет»)."""
        return src is self.local or (self.tplay is not None and src is self.tplay) or src is self.my_local

    def _own_volume(self, v):
        """2.22: одна громкость Тимоши на оба его плеера — ползунки во вкладках не спорят."""
        for pl in {id(x): x for x in (self.local, self.my_local, self.tplay) if x is not None}.values():
            pl.set_volume(v)

    def _sync_opts(self):
        src = self._src()
        if self._own(src):
            shuffle, rep, can_s, can_r = src.shuffle, src.repeat, True, True
            vol, tip = src.volume, _tr("Громкость Тимоши")
            self._vol_master = False
            vol_ok = src.ok
        else:
            i = self.media.info
            shuffle, rep = bool(i.get("shuffle")), i.get("repeat", "off")
            can_s, can_r = bool(i.get("can_shuffle")), bool(i.get("can_repeat"))
            vol, vol_ok, tip = None, self.appvol.ok, ""
            if vol_ok and time.time() >= self._vol_read_at and not self.vol.isSliderDown():
                self._vol_read_at = time.time() + 1.0
                vol, self._vol_master = self.appvol.get(i.get("app_id", ""))
                if vol is not None and not self._vol_master and abs(vol - self.local.volume) > 0.01:
                    self._own_volume(vol)           # 2.25: одна громкость — плеер Тимоши подстраивается под программу
            app = i.get("app") or _tr("программы")
            tip = _tr("Громкость Windows (эту программу в микшере не нашёл)") if self._vol_master else _tr("Громкость: {app}").format(app=app)
            if not self.appvol.ok:
                tip = _tr("Громкость другой программы недоступна (нет модуля pycaw)")
        self.repeat_mode = rep
        self.b_repeat.badge = "1" if rep == "one" else ""
        self.b_shuffle.active, self.b_shuffle.dim = shuffle, not can_s
        self.b_repeat.active, self.b_repeat.dim = rep != "off", not can_r
        no = "" if self._own(src) else _tr(" — эта программа не даёт менять")
        self.b_shuffle.setToolTip((_tr("Перемешать: вкл") if shuffle else _tr("Перемешать")) + ("" if can_s else no))
        self.b_repeat.setToolTip({"off": _tr("Повтор выключен"), "all": _tr("Повтор: весь список"),
                                  "one": _tr("Повтор: этот трек")}[rep] + ("" if can_r else no))
        if vol is not None and not self.vol.isSliderDown() and round(vol * 100) != self.vol.value():
            self.vol.blockSignals(True)
            self.vol.setValue(round(vol * 100))
            self.vol.blockSignals(False)
        self.vol.setEnabled(bool(vol_ok))
        self.vol.setToolTip(tip)
        icon = "mute" if self.vol.value() == 0 else "vol"
        dim = not vol_ok
        if (self.b_vol.icon, self.b_vol.dim) != (icon, dim):
            self.b_vol.icon, self.b_vol.dim = icon, dim
            self.b_vol.update()
        for b in (self.b_shuffle, self.b_repeat):
            b.update()

    def _eq_level(self):
        """Громкость того, что играет сейчас (для эквалайзера); None — не знаем."""
        if self._own(self._src()):
            return None
        return self.appvol.peak(self.media.info.get("app_id", ""))

    def _toggle_shuffle(self):
        src = self._src()
        if self._own(src):
            src.set_shuffle(not src.shuffle)
        else:
            self.media.set_shuffle(not self.media.info.get("shuffle"))
        self._opts_changed()

    def _cycle_repeat(self):
        self._src().cycle_repeat()
        self._opts_changed()

    def _set_volume(self, v):
        """2.25: ползунок один на всех — «Сейчас играет», «Мои треки» и ТимошаPlay двигаются вместе."""
        src = self._src()
        self._own_volume(v / 100)
        app_id = (self.media.info or {}).get("app_id", "")
        if self.appvol.ok and app_id and not self.__dict__.get("_vol_master", False):
            self.appvol.set(app_id, v / 100)
            self._vol_read_at = time.time() + 1.5
        if v > 0:
            self._unmute = v
        self.b_vol.icon = "mute" if v == 0 else "vol"
        self.b_vol.update()
        self.hide_at = max(self.hide_at, time.time() + 20)
        if self.cat is not None:
            self.cat.save_player()

    def _toggle_mute(self):
        self.vol.setValue(0 if self.vol.value() > 0 else max(10, self._unmute))

    def _opts_changed(self):
        self.hide_at = time.time() + 20
        if self.cat is not None:
            self.cat.save_player()
        self._sync_opts()
        self.update()

    # ---------- плейлист ----------
    def toggle_list(self):
        if self._rs_surface is not None and not self._page_surface:
            self._end_resize(exact=True)
        if not self.list_open and self.mode != "local":
            self.set_mode("local")
        if self.page_resize.state() == QAbstractAnimation.Running:
            self.list_h = self.card.height() - self.BASE
        self.page_resize.stop()
        self.list_open = not self.list_open
        self._fill_list()
        self.grow.stop()
        self._prepare_page_surface()
        self.grow.blockSignals(True)
        self.grow.setStartValue(float(self.list_h))
        self.grow.setEndValue(float(self.list_full if self.list_open else 0))
        self.grow.setCurrentTime(0)
        self.grow.blockSignals(False)
        self.grow.start()
        self.hide_at = time.time() + 30

    def _prepare_page_surface(self):
        """Одна прозрачная поверхность для всех вкладок, включая раскрытый плейлист."""
        if (self._rs_surface is not None and not self._page_surface) or self.bar_side:
            return
        height = int(max(self.BASE + self.MAX_LIST, self.card.height(),
                         72 + self.sview.need_h())) + 24 + self.ARROW
        needed = max(self.BASE + self.list_full, 72 + self.sview.need_h()) + 8
        if (self._page_surface and self.card.bottom() >= needed
                and self.width() >= self.MAX_W + 24 and self.height() >= height):
            return
        visible = self._visible_player_geometry()
        # Keep the native backing store stable even when the user changes drag edges.
        height = max(height, self.height())
        width = max(self.width(), self.MAX_W + 24)
        below = min(90, max(0, int(height - needed - 16 - self.ARROW)))
        rect = QRect(visible.center().x() - (width - 1) // 2,
                     visible.bottom() - height + 1 + below, width, height)
        self._page_surface = True
        if rect != self.geometry():
            self._reserve_resize_surface(rect)
        else:
            self._rs_surface = rect

    def _background_rect(self, card):
        # The animation period of the paw trails depends on the scene width.
        # Keep the scene fixed and reveal it through the current card outline.
        w, h = 1000, self.BASE + self.MAX_LIST
        return QRectF(card.center().x() - w / 2, card.bottom() - h, w, h)

    def _grow_step(self, v):
        self.list_h = v
        self._apply_height()

    def _apply_height(self):
        """Меняем высоту карточки, оставляя низ (стрелку у котика) на месте."""
        if self.bar_side is not None or self.bar_k > 0.001:
            self._bar_apply()
            return
        self.page_resize.stop()
        if self._page_surface:
            self._prepare_page_surface()
        self._display_height(self._target_card_height())

    def _target_card_height(self):
        if self.mode == "services":
            return 72 + self.sview.need_h()
        return int(self.BASE + self.list_h)

    def _display_height(self, h):
        total_h = h + 24 + self.ARROW
        if self._page_surface and total_h <= self.height():
            self.card = QRectF(self.card.left(), self.card.bottom() - h, self.cw, h)
        else:
            self.card = QRectF(12, 8, self.cw, h)
            set_geo_keep_bottom(self, int(self.cw) + 24, total_h)
        self._relayout()
        self.update()

    def _fill_list(self):
        sig = (self.local.folder, tuple(self.local.tracks), self.local.index)
        if sig == self._list_sig:
            return
        old = self._list_sig
        self._list_sig = sig
        items = [f"{t}  ·  {a}" if a else t for t, a in self.local.list_items()]
        center = old is None or old[0] != sig[0] or old[2] != sig[2]
        self.listw.set_items(items, self.local.index, list(self.local.tracks), center=center)

    def _pick_row(self, row):
        self.last_src = "local"
        self.set_mode("local")
        self.local.play_index(row)
        self.hide_at = time.time() + 30
        self._fill_list()

    def _move_row(self, a, b):
        """Трек перетащили в плейлисте — новый порядок запоминается (и у «Моих треков», и у ТимошаPlay)."""
        self.local.move_track(a, b)
        self._save_order()
        self._fill_list()
        self.hide_at = time.time() + 30

    def _save_order(self):
        if self.cat is not None:
            self.cat.save_track_order(self.local.folder, [os.path.basename(t) for t in self.local.tracks])

    def choose_folder(self):
        cat = self.cat
        self.hide()                       # всплывашка мешает системному окну выбора папки
        d = QFileDialog.getExistingDirectory(None, _tr("Папка с музыкой"), self.local.folder)
        if d:
            self.local.set_folder(d)
            self.folder_changed.emit(d)
            self._list_sig = None
        if cat is not None:
            self.open_over(cat, mode="local", show_list=True)

    # ---------- раскладка ----------
    def _relayout(self):
        if self.bar_side is not None or self.bar_k > 0.001:
            self._bar_children()
            return
        for child in self._clipped_controls:
            child.clearMask()
        self._clipped_controls.clear()
        c = self.card
        self.tabs.move(int(c.x() + 18), int(c.y() + 14))
        self.tabs.fit_width(int(c.width()) - 66)
        self.b_close.move(int(c.right() - 42), int(c.y() + 15))
        self.b_pin.move(int(c.right() - 76), int(c.y() + 15))
        wide = self._now_wide()
        cy = c.y() + (191 if wide else 212)
        mid = self._bar_rect().center().x() if wide else c.center().x()
        self.b_play.move(int(mid - self.b_play.width() / 2), int(cy - self.b_play.height() / 2))
        self.b_prev.move(int(mid - 31 - 20 - 46), int(cy - 23))
        self.b_next.move(int(mid + 31 + 20), int(cy - 23))
        self.b_list.move(int(c.x() + 18), int(cy - 19))
        self.b_folder.move(int(c.right() - 18 - 38), int(cy - 19))
        expanded = self.mode == "system" and c.height() >= self.BASE + (52 if wide else 44)
        lift = 7 if skin.name() == "maslenitsa" else 0          # 3.1: не наезжать на вышитую кайму внизу
        by = c.bottom() - 38 - lift if expanded else c.y() + 273 - lift
        if expanded and wide:
            by = max(by, self._player_cover_rect().bottom() + 24)
            by = min(by, c.bottom() - 38 - lift)
        self.b_repeat.move(int(c.x() + 14), int(by - 16))
        self.b_shuffle.move(int(c.x() + 50), int(by - 16))
        self.vol.setGeometry(int(c.right() - 18 - 118), int(by - 10), 118, 20)
        self.b_vol.move(int(c.right() - 18 - 118 - 38), int(by - 16))
        if expanded:
            eq_left = self._bar_rect().left() if wide else c.x() + 18
            eq_top = max(self.b_play.geometry().bottom() + 14, int(c.y() + (234 if wide else 260)))
            row_top = by - 22                                    # 3.2: над строкой громкости, с зазором
            eq_bottom = min(self._player_cover_rect().bottom(), row_top) if wide else row_top
            eq_height = min(105, int(eq_bottom) - eq_top)
            eq_top = int(eq_bottom) - eq_height
            self.eq.setFixedSize(int(c.right() - 18 - eq_left), eq_height)
            self.eq.move(int(eq_left), int(eq_top))
        else:
            self.eq.move(int(c.x() + 18), int(by - 12))
            self.eq.setFixedSize(int(max(60, min(186, c.width() - 200))), 24)
        svc = self.mode == "services"
        for wdg in (self.b_prev, self.b_play, self.b_next, self.b_vol, self.vol):
            wdg.setVisible(not svc)
        if svc:
            for wdg in (self.b_list, self.b_folder, self.b_repeat, self.b_shuffle, self.eq, self.listw, self.b_mix):
                wdg.hide()
            pad = self.sview.TOP_PAD
            self.sview.setGeometry(int(c.x() + 18), int(c.y() + 60 - pad),
                                   int(c.width() - 36), min(self.sview.need_h() + pad, max(0, int(c.height()) - 68 + pad)))
            self.sview.show()
            return
        self.sview.hide()
        local = self.mode == "local"
        self.b_list.setVisible(local)
        self.b_folder.setVisible(local and not self.is_tplay())     # у ТимошаPlay папку не выбирают
        self.b_repeat.setVisible(local)          # у браузера и Яндекс Музыки повтор/перемешать не работают
        self.b_shuffle.setVisible(local)
        self.eq.setVisible(not local and (not wide or expanded))
        self.b_list.active = self.list_open
        self.b_list.update()
        lh = self.list_h - 34 if local else 0
        if lh > 20:
            self.listw.setGeometry(int(c.x() + 12), int(c.y() + self.BASE + 24), int(c.width() - 24), int(lh))
            self.listw.show()
            self.b_mix.move(int(c.right() - 18 - 26), int(c.y() + self.BASE - 2))
            self.b_mix.setVisible(local and len(self.local.tracks) > 1)
        else:
            self.listw.hide()
            self.b_mix.hide()
        if self.ambient:                              # 2.24: в фоновом режиме плейлист не наезжает на название
            self.listw.hide()
            self.b_mix.hide()
        if self.ambient and self.amb_k >= 0.999:      # в фоновом режиме кнопок нет
            for w in self._amb_kids():
                w.hide()

        if c.height() < self.BASE:
            for child in self._amb_kids():
                if child.isHidden():
                    continue
                visible = child.geometry().intersected(c.toRect())
                if visible.isEmpty():
                    child.hide()
                elif visible != child.geometry():
                    child.setMask(QRegion(visible.translated(-child.pos())))
                    self._clipped_controls.add(child)

    def _now_wide(self):
        return self.mode == "system" and self.card.width() >= 510

    def _cover_clickable(self, pos):
        return (self.free and not self.stick and not self.bar_side and not self.ambient
                and self.mode == "system" and self._player_cover_rect().contains(pos))

    def _cover_resize_pos(self, start, size, area):
        if self.docked and self.cat is not None:
            return place_above(self, self.cat, size.width(), size.height())[0]
        return self._fit_in_area(start.topLeft(), size, area)

    def _player_cover_rect(self):
        c = self.card
        size = min(272, int(c.width() * 0.41), int(c.height() - 106)) if self._now_wide() else 84
        return QRectF(c.x() + 18, c.y() + 56, size, size)

    def _bar_rect(self):
        if self.bar_side and self.bar_k > 0.5:
            L = self._bar_layout()
            return QRectF(L["xt"], L["y0"] + 45, L["tw"], 6)
        c = self.card
        if self._now_wide():
            left = self._player_cover_rect().right() + 22
            return QRectF(left, c.y() + 132, c.right() - 18 - left, 6)
        return QRectF(c.x() + 18, c.y() + 160, c.width() - 36, 6)

    # ---------- перемотка ----------
    def _can_seek(self):
        pos, end = self._src().position()
        if end <= 1:
            return False
        return self.mode == "local" or self.media.info.get("seekable", True)

    def _frac_at(self, x):
        b = self._bar_rect()
        return max(0.0, min(1.0, (x - b.x()) / b.width()))

    def mousePressEvent(self, e):
        b = self._bar_rect().adjusted(-8, -10, 8, 10)
        if e.button() == Qt.RightButton and self.card.contains(e.position()) and self.mode != "services":
            e.accept()                          # правый клик по свободному месту — меню (в mouseRelease)
            return
        if self.pill.isVisible():
            self.pill.fade()
            if self.card.contains(e.position()):
                return
        on_bar = self.mode != "services" and b.contains(e.position()) and self._can_seek() and not self.ambient
        edges = self._edges_at(e.position()) if e.button() == Qt.LeftButton else ""
        if edges:                                    # тянем край отцепленного плеера — меняем размер
            if self._rs_goal is not None:
                self._end_resize(exact=True)
            self.page_resize.stop()
            self.grow.stop()
            start = self._visible_player_geometry()
            self._rs_surface = None
            self._page_surface = False
            self._rs = (edges, e.globalPosition().toPoint(), self.cw, self.list_h, start)
            self._rs_velocity = (0.0, 0.0)
            return
        if self.bar_side and e.button() == Qt.LeftButton and self.bar_h > 0.5 and self._handle_rect().contains(e.position()):
            self._hdrag = (e.globalPosition().toPoint(), False)    # ручка: нажать — выедет, потянуть — выезжает за мышкой
            self._hcx0 = self.__dict__.get("bar_cxT") or self.bar_cx
            self._hdir = None
            return
        if self.bar_side and e.button() == Qt.LeftButton and self.bar_h < 0.5 and self._grip_rect().contains(e.position()):
            self._bdir = None                                      # ручка видимой челки — тянется как сама челка
            self._bdrag = ("pull", e.globalPosition().toPoint(), self.bar_wT, self.bar_cx)
            return
        if self.bar_side and e.button() == Qt.LeftButton and self.card.contains(e.position()) and not on_bar:
            be = self._bar_edge(e.position())
            self._bdir = None
            self._bdrag = (be or "pull", e.globalPosition().toPoint(), self.bar_wT, self.bar_cx)
            return
        if e.button() == Qt.LeftButton and self._cover_clickable(e.position()):
            self._press = e.globalPosition().toPoint()
            return
        if self.free and e.button() == Qt.LeftButton and self.card.contains(e.position()) and not on_bar:
            self._press = e.globalPosition().toPoint()   # перенос начнётся, когда мышь сдвинется
            return
        if self.ambient and self.card.contains(e.position()):
            return
        if on_bar:
            self.dragging = self._frac_at(e.position().x())
            self.update()
        else:
            super().mousePressEvent(e)          # обычное поведение: клик мимо окошка его закрывает

    def mouseMoveEvent(self, e):
        self.crv.move(e.position())
        if self.mode == "system" and not self.ambient and not self.bar_side and self._player_cover_rect().contains(e.position()):
            self.cover_reveal.move(e.position())
        elif self.cover_reveal.on:
            self.cover_reveal.leave()
        if self._hdrag is not None:
            if not (e.buttons() & Qt.LeftButton):
                self._hdrag = None
                return
            start, _m = self._hdrag
            g = e.globalPosition().toPoint()
            out = (g.y() - start.y()) if self.bar_side == "top" else (start.y() - g.y())
            dx = g.x() - start.x()
            if self.__dict__.get("_hdir") is None and (abs(dx) > 6 or abs(out) > 6):
                self._hdir = "h" if (abs(dx) > abs(out) and not self.bar_auto) else "v"
            if self.__dict__.get("_hdir") == "h":       # вдоль края — ручка (и спрятанная челка) едут за мышкой
                a = self.bar_area or self._area()
                half = (self.bar_w + 24) / 2
                self.bar_cxT = max(a.left() + half, min(a.right() - half, self._hcx0 + dx))
                self._hdrag = (start, True)
                self._bar_kick()
                return
            out = max(0.0, out)
            # рывком челку только вытаскиваем: дальше края она лишь чуть пружинит, в карточку не превращается
            lim = self.BAR_H + 4
            vis = out if out <= lim else lim + (out - lim) * 0.12
            self.bar_h = max(0.0, 1.0 - min(vis, lim) / lim)
            self.bar_pull = max(0.0, vis - lim)
            self._hdrag = (start, _m or out > 4)
            self._bar_kick()
            return
        if self._bdrag is not None:
            if not (e.buttons() & Qt.LeftButton):
                self._bdrag = None
            else:
                self._bar_drag(e)
            return
        if self._press is not None:
            if not (e.buttons() & Qt.LeftButton):
                self._press = None
            elif (e.globalPosition().toPoint() - self._press).manhattanLength() > 5:
                self._press = None
                if self.free:
                    self._start_move(e)
            return
        if self.bar_side and not e.buttons():
            ph = self._bar_rect().adjusted(-6, -10, 6, 8).contains(e.position())
            if ph != self.__dict__.get("_prog_hover", False):
                self._prog_hover = ph
                self.update()
            ed = self._bar_edge(e.position())
            self.setCursor(Qt.SizeHorCursor if ed else Qt.ArrowCursor)
            if ed != self.__dict__.get("_edge_hover", ""):
                self._edge_hover = ed
                self.update()
            return
        if self._rs is not None:
            if not (e.buttons() & Qt.LeftButton):
                self._end_resize()
                return
            self._resize_to(e.globalPosition().toPoint())
            return
        if self._wdrag is not None:
            self._move_target_at(e.globalPosition().toPoint())
            return
        if self.dragging is None and not e.buttons():
            ed = self._edges_at(e.position())
            if ed:
                self.setCursor(self._edge_cursor(ed))
                return
        if self.dragging is not None:
            self.dragging = self._frac_at(e.position().x())
            self.update()
        else:
            hit = (self.mode != "services" and self._bar_rect().adjusted(-8, -10, 8, 10).contains(e.position())
                   and self._can_seek())
            self.setCursor(Qt.PointingHandCursor if hit or self._cover_clickable(e.position()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.RightButton and self.card.contains(e.position()) and self.mode != "services":
            if self.mode == "system" and not self.bar_side and not self.ambient and self._player_cover_rect().contains(e.position()):
                if self._open_now_cover_menu(e.globalPosition().toPoint()):
                    return
            self._open_pill(e.position())
            return
        press, self._press = self._press, None
        if (e.button() == Qt.LeftButton and press is not None and not self._wdrag
                and (e.globalPosition().toPoint() - press).manhattanLength() <= 6
                and self._cover_clickable(e.position())
                and self._cover_clickable(QPointF(self.mapFromGlobal(press)))):
            if self._rs_goal is not None:
                return
            if self._now_wide():
                self.open_full()
            else:
                if self.docked:
                    self.follow_cat()
                self.page_resize.stop()
                start = self._visible_player_geometry()
                self._page_surface = False
                area = self._area(start.center())
                w = min(self.MAX_W, max(self.cw, area.width() - 24))
                extra = min(90, max(0, area.height() - self.BASE - self.ARROW - 24))
                self._rs_goal = (w, extra, "cover", start)
                self._rs_time = time.monotonic()
                self._res_timer.start()
            return
        if self._hdrag is not None:
            start, moved = self._hdrag
            self._hdrag = None
            if self.__dict__.get("_hdir") == "h":       # подвинули вдоль края — остаётся спрятанной
                self._hdir = None
                if self.cat is not None:
                    self.cat.save_player_bar(self.bar_side, self.bar_cxT, self.bar_wT)
                return
            if not moved or self.bar_h < 0.62:
                self.bar_hide(False)                 # нажали или вытянули хотя бы на треть — выезжает
                self._away_t = None
            else:
                self.bar_hide(True)
            return
        if self._bdrag is not None and self.__dict__.get("_bdir") == "hide":
            self._bdrag = None
            self._bdir = None
            self.bar_hide(self.bar_h > 0.42)          # дотянул к краю — спряталась, нет — вернулась
            return
        if self._bdrag is not None:
            self._bdrag = None
            self.bar_wT = max(self.BAR_MIN, min(self._bar_max(), self.bar_wT))
            self._bar_kick()
            if self.cat is not None and self.bar_side:
                self.cat.save_player_bar(self.bar_side, self.__dict__.get("bar_cxT") or self.bar_cx, self.bar_wT)
            return
        if self._rs is not None:
            self._resize_to(e.globalPosition().toPoint())
            self._end_resize()
            return
        if self._wdrag is not None:
            self._move_target_at(e.globalPosition().toPoint())
            self._release_move()
            return
        if self.dragging is not None:
            src = self._src()
            self.last_src = "local" if src is self.local else "system"
            pos, end = src.position()
            src.seek(self.dragging * end)
            self.dragging = None
            self.hide_at = time.time() + 20
            self.update()
        else:
            super().mouseReleaseEvent(e)

    # ---------- режимы плеера ----------
    @property
    def pinned(self):
        """Не закрывается кликом мимо и сам не прячется: отцеплен или закреплён над Тимошей."""
        return self.free or self.stick

    def follows_cat(self):
        return self.stick or (self.free and self.docked)

    def follow_cat(self):
        """Тимоша сдвинулся — закреплённый (или примагниченный) плеер едет вместе с ним, без задержки."""
        if not self.isVisible() or not self.follows_cat() or self.cat is None or self._moving or self._rs or (self._rs_surface is not None and not self._page_surface):
            return
        if self.closing:                              # уже уходит — не мешаем
            return
        home, self.arrow = self._visible_home()
        if self.anim is not None and self.anim.state() == QAbstractAnimation.Running:
            if self.anim.animationAt(0).endValue() == home:
                return
            self.anim.stop()                          # не ждём конца анимации — иначе плеер «отстаёт» и встаёт криво
            self.setWindowOpacity(1.0)
            self.closing = False
        if home != self.pos():
            self.move(home)
        self.tail_follow(self.cat)

    def set_stick(self, on):
        self.stick = on
        if on and self.isVisible():
            self._glide_home()
        self.hide_at = time.time() + 20

    def _visible_home(self):
        size = self.card.size().toSize() + QSize(24, 24 + self.ARROW)
        pos, arrow = place_above(self, self.cat, size.width(), size.height())
        return pos - self.card.topLeft().toPoint() + QPoint(12, 8), arrow

    def _glide_home(self, ms=380):
        home, self.arrow = self._visible_home()
        self._tail_goal = Card._tail_goal_for(self, self.cat, home)
        self.tail_timer.start(16)
        self.closing = False
        self._animate(self.pos(), home, self.windowOpacity(), 1.0, ms, QEasingCurve.OutCubic)

    def set_free(self, on):
        """Отцепить от Тимоши (постоянно, переживает перезапуск) или вернуть к нему."""
        if on == self.free:
            return
        self.free = on
        self.stick = False
        cat = self.cat
        if cat is not None:
            cat.set_option("player_free", on)
        if on:
            self.docked = False
            self.free_pos = (self.pos() + self.card.topLeft().toPoint() - QPoint(12, 8)
                             if self.isVisible() else self.free_pos)
            if cat is not None and self.free_pos is not None:
                cat.save_player_pos(self.free_pos)
            self._tail_goal = (self._tail_goal[0], 0.0, 0.0)
            self.tail_timer.start(16)
            return
        self.docked = False
        if self.bar_side:
            self._leave_bar_now()
        self._res_timer.stop()
        self._rs = self._rs_goal = None
        self._rs_velocity = (0.0, 0.0)
        self.setCursor(Qt.ArrowCursor)
        self.grow.stop()
        self.page_resize.stop()
        if not self._page_surface:
            self._compact_resize_surface()
        self.cw, self.list_full = self.CW, self.LIST
        self.list_h = 0.0
        self.list_open = False
        self._apply_height()
        if self.isVisible() and cat is not None:
            self._glide_home(460)
        self.hide_at = time.time() + 20

    def restore_free(self, pos, w=None, lst=None, docked=False):
        """При запуске: плеер был отцеплен — таким и остаётся."""
        self.free = True
        self.free_pos = pos
        self.docked = docked
        if w:
            self.cw = max(self.MIN_W, min(self.MAX_W, int(w)))
        if lst:
            self.list_full = max(self.MIN_LIST, min(self.MAX_LIST, int(lst)))
        self._apply_height()

    # ---------- клик мимо (раньше это делал Qt.Popup) ----------
    def _outside_poll(self):
        if not self.isVisible() or self.pinned or self.closing:
            self.out_timer.stop()
            return
        if time.time() - self.shown_at < 0.3 or self.pill.isVisible():
            return
        import winsys
        inside = (self.card.adjusted(-2, -2, 2, self.ARROW).contains(QPointF(self.mapFromGlobal(QCursor.pos())))
                  if self._page_surface else self.frameGeometry().contains(QCursor.pos()))
        if winsys.mouse_down() and not inside:
            self.float_out()

    def changeEvent(self, e):
        super().changeEvent(e)
        if (e.type() == QEvent.ActivationChange and not self.isActiveWindow() and self.isVisible()
                and not self.pinned and time.time() - self.shown_at > 0.3
                and not self.frameGeometry().contains(QCursor.pos())):
            self.float_out()               # переключились на другое окно — уходим, как раньше

    def showEvent(self, e):
        super().showEvent(e)
        self.shown_at = time.time()
        if not self.pinned:
            self.out_timer.start(40)

    # ---------- отцепленный плеер: перенос и края ----------
    MIN_W, MAX_W = 340, 640
    MIN_LIST, MAX_LIST = 120, 560
    EDGE_PX = 7

    def _close_btn(self):
        self.float_out()                        # отцепленный остаётся отцепленным: откроется на том же месте

    def _home_pos(self):
        cat = self.cat
        if cat is None:
            return None
        return self._visible_home()[0]

    def _near_home(self):
        h = self._home_pos()
        return h is not None and math.hypot(self.x() - h.x(), self.y() - h.y()) < 110

    def _edge_dock_enabled(self):
        return self.cat is None or self.cat.player_edge_dock

    @staticmethod
    def _fit_in_area(point, size, area):
        return QPoint(max(area.left(), min(point.x(), area.right() + 1 - size.width())),
                      max(area.top(), min(point.y(), area.bottom() + 1 - size.height())))

    def _fit(self, pt):
        size = self._visible_player_geometry().size()
        scr = QGuiApplication.screenAt(pt + QPoint(size.width() // 2, 20)) or QGuiApplication.primaryScreen()
        return self._fit_in_area(pt, size, scr.availableGeometry())

    def _tail_goal_for(self, cat, pos):
        x, k, dx = super()._tail_goal_for(cat, pos)
        if self.free and not self.docked and not self.stick and not (self._moving and self._near_home()):
            k = 0.0                              # отцеплен — без хвостика (поднесли к Тимоше — тянется к нему)
        return x, k, dx

    def _start_move(self, e):
        """Перенос отцепленного плеера: окно мягко догоняет курсор (как облачка и плитки), без рывков."""
        if self.anim is not None and self.anim.state() == QAbstractAnimation.Running:
            self.anim.stop()
            self.setWindowOpacity(1.0)
            self.closing = False
        self.stick = self.docked = False
        self._moving = True
        self._move_area = self._area(e.globalPosition().toPoint())
        self._wdrag = e.globalPosition().toPoint() - self.pos()
        self._mpos = QPointF(self.pos())
        self._mtgt = QPointF(self.pos())
        self._mvel = QPointF(0, 0)
        self._mt = time.time()
        self.move_timer.start(16)

    def _move_target_at(self, cursor):
        tgt = cursor - self._wdrag
        area = self._area(cursor)
        offset = self.card.topLeft().toPoint() - QPoint(12, 8)
        size = self.card.size().toSize() + QSize(24, 24 + self.ARROW)
        if self.bar_side and self.bar_kT == 0:
            # During undock the drag anchor belongs to the destination card.
            offset = QPoint()
            size = self.bar_from.size()
        if self._edge_dock_enabled():
            tgt.setX(max(area.left() - 12, min(tgt.x() + offset.x(), area.right() + 13 - size.width())) - offset.x())
        else:
            self._move_area = area
            tgt = self._fit_in_area(tgt + offset, size, area) - offset
        self._mtgt = QPointF(tgt)
        if self.bar_side and self.bar_from is not None:
            self.bar_from.moveTopLeft(tgt)
            self._mpos = QPointF(tgt)
            self._bar_kick()

    def _release_move(self):
        self._wdrag = None                       # дальше окно само доплывает до места и тогда «встаёт»

    def _move_poll(self):
        if not self._moving:
            self.move_timer.stop()
            return
        if self._wdrag is not None:
            from winsys import left_mouse_down
            down = left_mouse_down()
            if down is None:
                down = bool(QGuiApplication.mouseButtons() & Qt.LeftButton)
            self._move_target_at(QCursor.pos())
            if not down:
                self._release_move()
        if self.bar_side:                        # ещё перетекаем из челки — цель двигает мышь
            if self._wdrag is None:
                self.move_timer.stop()  # finish once the card has its final coordinates
            return
        now = time.time()
        dt = min(0.033, max(0.001, now - self.__dict__.get("_mt", now - 0.016)))
        self._mt = now
        cur = self.__dict__.get("_mpos") or QPointF(self.pos())
        tgt = self.__dict__.get("_mtgt") or cur
        vel = self.__dict__.get("_mvel") or QPointF(0, 0)
        d = tgt - cur
        if self._wdrag is None and abs(d.x()) < 0.5 and abs(d.y()) < 0.5 and abs(vel.x()) + abs(vel.y()) < 8:
            self.move(int(round(tgt.x())), int(round(tgt.y())))
            self.move_timer.stop()
            self._finish_move()
            return
        vel = vel + (d * 170.0 - vel * 17.0) * dt        # пружинка: окно плывёт за курсором и мягко докатывается
        cur = cur + vel * dt
        if not self._edge_dock_enabled():
            offset = self.card.topLeft().toPoint() - QPoint(12, 8)
            size = self.card.size().toSize() + QSize(24, 24 + self.ARROW)
            fitted = self._fit_in_area(cur.toPoint() + offset, size, self._move_area) - offset
            if fitted.x() != cur.toPoint().x():
                cur.setX(fitted.x())
                vel.setX(0)
            if fitted.y() != cur.toPoint().y():
                cur.setY(fitted.y())
                vel.setY(0)
        self._mvel = vel
        self._mpos = cur
        self.move(int(round(cur.x())), int(round(cur.y())))
        self.tail_follow(self.cat)

    def _finish_move(self):
        if not self._moving:
            return
        self._moving = False
        self._wdrag = None
        self.setCursor(Qt.ArrowCursor)
        side = None if self.__dict__.get("_from_bar") else self._edge_side()
        self._from_bar = False
        if side and not self._near_home():       # поднесли к верху или к низу экрана — превращаемся в челку
            if self.ambient:
                self.set_ambient(False)
            self.dock_bar(side)
            return
        if self._near_home():                    # поднесли к Тимоше — примагничивается (и ездит с ним)
            self.docked = True
            self._glide_home(320)
        else:
            self.docked = False
            self.free_pos = self.pos() + self.card.topLeft().toPoint() - QPoint(12, 8)
            self.tail_follow(self.cat)
        if self.cat is not None:
            self.cat.save_player_pos(self.pos() + self.card.topLeft().toPoint() - QPoint(12, 8), self.docked)

        if not self.docked:
            self._prepare_page_surface()
        elif self.anim is not None:
            self.anim.finished.connect(self._prepare_page_surface)

    def moveEvent(self, e):
        super().moveEvent(e)
        if self._moving:
            if not self._near_home() and self.tail_k:
                self.tail_k = 0.0
                self.update()
            self.tail_follow(self.cat)

    def _edges_at(self, pos):
        """Какой край карточки под курсором (только у отцепленного): l, r, t, b."""
        if not self.free or self.bar_side:
            return ""
        c, m = self.card, self.EDGE_PX
        x, y = pos.x(), pos.y()
        if not c.adjusted(-m, -m, m, m).contains(pos):
            return ""
        e = ""
        if x <= c.x() + m:
            e += "l"
        elif x >= c.right() - m:
            e += "r"
        if self.mode != "services":
            if y <= c.y() + m:
                e += "t"
            elif y >= c.bottom() - m:
                e += "b"
        return e

    @staticmethod
    def _edge_cursor(e):
        if e in ("l", "r"):
            return Qt.SizeHorCursor
        if e in ("t", "b"):
            return Qt.SizeVerCursor
        if e in ("lt", "rb"):
            return Qt.SizeFDiagCursor
        if e in ("rt", "lb"):
            return Qt.SizeBDiagCursor
        return Qt.ArrowCursor

    def _resize_to(self, gpos):
        """На ближайшем кадре применяем последнюю позицию мыши."""
        edges, start, w0, l0, g0 = self._rs
        dx, dy = gpos.x() - start.x(), gpos.y() - start.y()
        w = w0
        if "r" in edges:
            w = w0 + dx
        elif "l" in edges:
            w = w0 - dx
        w = max(self.MIN_W, min(self.MAX_W, int(w)))
        grow = dy if "b" in edges else (-dy if "t" in edges else 0)
        limit = 90 if self.mode == "system" else self.MAX_LIST
        height = 0.0 if self.mode == "services" else max(0.0, min(limit, l0 + grow))
        if self.mode == "system" and w >= 510:
            height = max(52.0, height)
        self._rs_goal = (w, height, edges, g0)
        if not self._res_timer.isActive():
            self._rs_time = time.monotonic()
            self._res_timer.start()

    def _res_step(self, exact=False):
        goal = self._rs_goal
        if goal is None:
            return
        target_w, target_h, edges, g0 = goal

        now = time.monotonic()
        dt = max(0.001, min(0.033, now - self._rs_time))
        self._rs_time = now
        w, height = self.cw, self.list_h
        vw, vh = self._rs_velocity
        count = int(dt / 0.004) + 1
        step = dt / count
        for _ in range(count):
            vw += ((target_w - w) * 620 - vw * 46) * step
            vh += ((target_h - height) * 620 - vh * 46) * step
            w += vw * step
            height += vh * step
        w = max(self.MIN_W, min(self.MAX_W, w))
        height = max(0.0, min(self.MAX_LIST, height))
        done = exact or (abs(w - target_w) < 0.5 and abs(height - target_h) < 0.5 and abs(vw) + abs(vh) < 6)
        if done:
            w, height = target_w, target_h
            self._rs_goal = None
            vw = vh = 0.0
        else:
            self._res_timer.start()
        self._rs_velocity = (vw, vh)
        want_open = self.mode == "local" and height > 0
        if want_open != self.list_open:
            self.list_open = want_open
            self._fill_list()
        self.cw, self.list_h = w, height
        # 2.24: размер и место — одним вызовом (раньше два шага за кадр: окно подёргивалось)
        h = int(self.BASE + self.list_h)
        if self.mode == "services":
            h = 64 + self.sview.need_h() + 8
        W, H = int(self.cw) + 24, h + 24 + self.ARROW
        x = g0.x() + (g0.width() - W if "l" in edges else 0)
        anchor_bottom = "t" in edges or self.follows_cat()
        y = g0.y() + (g0.height() - H if anchor_bottom else 0)
        area = self._area(g0.center()) if edges == "cover" or not self._edge_dock_enabled() else None
        if edges == "cover":
            pos = self._cover_resize_pos(g0, QSize(W, H), area)
            x, y = pos.x(), pos.y()
        elif area is not None:
            pos = self._fit_in_area(QPoint(x, y), QSize(W, H), area)
            x, y = pos.x(), pos.y()
        # Only shift the transparent canvas if the new card would be clipped.
        # Never lay out the previous card using the next frame's width.
        sw, sh = max(self.width(), W), max(self.height(), H)
        sx = min(x, max(self.x(), x + W - sw))
        sy = min(y, max(self.y(), y + H - sh))
        if sw != self.width() or sh != self.height():
            self.setFixedSize(sw, sh)
        if sx != self.x() or sy != self.y():
            self.move(sx, sy)
        self._rs_surface = self.geometry()
        self.card = QRectF(x - self.x() + 12, y - self.y() + 8, self.cw, h)
        self._relayout()
        self.update()
        if done and self._rs is None:
            self._finish_resize()

    def _reserve_resize_surface(self, rect):
        self.card.translate(QPointF(self.pos() - rect.topLeft()))
        self._rs_surface = rect
        self._relayout()
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        self.setGeometry(rect)
        self.setFixedSize(rect.size())
        self.update()

    def _compact_resize_surface(self):
        if self._rs_surface is None:
            return
        self._rs_surface = None
        self._page_surface = False
        x = self.x() + int(self.card.x()) - 12
        y = self.y() + int(self.card.y()) - 8
        w = int(self.card.width()) + 24
        h = int(self.card.height()) + 24 + self.ARROW
        if self.geometry() == QRect(x, y, w, h):
            return
        self.card.moveTopLeft(QPointF(12, 8))
        self._relayout()
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        self.setGeometry(x, y, w, h)
        self.setFixedSize(w, h)
        self.update()

    # ---------- рыбки прячутся, пока окно меняет размер ----------
    def _busy(self):
        self._busy_until = time.time() + 0.35

    def bg_busy(self):
        return time.time() < self.__dict__.get("_busy_until", 0.0)

    def bg_obj_k(self):
        now = time.time()
        last = self.__dict__.get("_obj_t", now)
        k = self.__dict__.get("_obj_k", 1.0)
        tgt = 0.0 if self.bg_busy() else 1.0
        k += (tgt - k) * min(1.0, (now - last) * (14 if tgt < k else 3.5))     # прячутся быстро, возвращаются мягко
        self._obj_t, self._obj_k = now, k
        if abs(tgt - k) > 0.01:
            QTimer.singleShot(33, self.update)
        return k

    # ---------- челка у края экрана ----------
    BAR_H, BAR_S, BAR_MIN, BAR_PAD = 58, 0, 400, 480
    EDGE_IN = 16                           # зона, за которую тянут бока челки

    def _bar_max(self):
        a = self.bar_area or self._area()
        return min(980, a.width() - 2 * self.BAR_S - 40)

    def _area(self, pt=None):
        pt = pt or self.frameGeometry().center()
        scr = QGuiApplication.screenAt(pt) or QGuiApplication.primaryScreen()
        return scr.availableGeometry()

    def _edge_side(self):
        """У верхнего края экрана или у нижнего (над панелью задач)?"""
        if not self._edge_dock_enabled():
            return None
        a = self._area()
        g = self.geometry()
        if g.y() + self.card.y() <= a.top() + 26:
            return "top"
        if g.y() + self.card.bottom() >= a.bottom() - 26:
            return "bottom"
        return None

    def _card_rect_at(self, top_left):
        h = int(self.BASE + self.list_h)
        if self.mode == "services":
            h = 64 + self.sview.need_h() + 8
        return QRect(top_left, QSize(int(self.cw) + 24, h + 24 + self.ARROW))

    def _bar_geom(self, w=None):
        """Окно челки (с прозрачным запасом под меню) и форма внутри."""
        w = self.bar_w if w is None else w
        T = w + 2 * self.BAR_S
        a = self.bar_area or self._area()
        ww, hh = int(T + 24), self.BAR_H + 14 + self.BAR_PAD
        x = int(max(a.left(), min(self.bar_cx - ww / 2, a.right() - ww + 1)))
        top = self.bar_side == "top"
        y = a.top() if top else a.bottom() - hh + 1
        y += int(self.bar_pull) if top else -int(self.bar_pull)
        inner = QRectF(12, 0 if top else hh - self.BAR_H, T, self.BAR_H)
        return QRect(x, y, ww, hh), inner

    def _visible_player_geometry(self):
        return QRect(self.pos() + self.card.topLeft().toPoint() - QPoint(12, 8),
                     self.card.size().toSize() + QSize(24, 24 + self.ARROW))

    def dock_bar(self, side):
        start = self._visible_player_geometry()
        # Capture the actual controls before the bar layout replaces them.
        self._transition_card = self.grab(self.card.toAlignedRect())
        self._page_surface = False
        self._rs_surface = None
        self.auto_timer.start(80)
        self.bar_h = self.bar_hT = 0.0
        self._away_t = time.time() if self.bar_auto else None
        self.bar_area = self._area()
        self.bar_side = side
        self.bar_cx = start.center().x()
        self.bar_cxT = self.bar_cx
        self.bar_from = start
        self.bar_wT = max(self.BAR_MIN, min(self._bar_max(), self.bar_wT))
        self.bar_kT = 1.0
        self.pill.hide()
        self.tail_k = 0.0
        self.docked = False
        if self.cat is not None:
            self.cat.save_player_bar(side, self.bar_cx, self.bar_wT)
        self._bar_kick()

    def undock_bar(self, cursor=None):
        """Оторвали от края — плавно снова карточка (рядом с курсором, если тянули мышкой)."""
        if not self.bar_side:
            return
        self.auto_timer.stop()
        self.bar_h = self.bar_hT = 0.0
        g, inner = self._bar_geom()
        cur = cursor or QPoint(int(self.bar_cx), g.y() + (90 if self.bar_side == "top" else g.height() - 90))
        card = self._card_rect_at(QPoint(0, 0))
        tl = QPoint(cur.x() - card.width() // 2, cur.y() - (30 if self.bar_side == "top" else card.height() - 60))
        a = self.bar_area or self._area()
        tl = QPoint(max(a.left(), min(tl.x(), a.right() - card.width())), max(a.top(), min(tl.y(), a.bottom() - card.height())))
        self.bar_from = QRect(tl, card.size())
        # Allocate once for both endpoints. Keep this surface for subsequent resizes.
        needed = max(self.BASE + self.MAX_LIST, 72 + self.sview.need_h()) + 24 + self.ARROW
        page = QRect(tl.x(), self.bar_from.bottom() + 1 - int(needed),
                     self.MAX_W + 24, int(needed))
        self._exit_surface = page.united(g)
        self.bar_kT = 0.0
        if self.cat is not None:
            self.cat.save_player_bar(None, 0, self.bar_wT)
        self._bar_kick()

    def _leave_bar_now(self):
        self.setWindowOpacity(1.0)
        self.bar_side = None
        self.bar_k = self.bar_kT = self.bar_v = 0.0
        self.bar_timer.stop()
        self.vol.setFixedWidth(118)
        self.eq.setFixedSize(186, 24)
        for b, sz, ic in ((self.b_prev, 46, 22), (self.b_next, 46, 22), (self.b_play, 62, 26)):
            b.set_size(sz, ic)
        if self.cat is not None:
            self.cat.save_player_bar(None, 0, self.bar_wT)

    def restore_bar(self, side, cx, w, auto=False, grip=True, alpha=1.0, hidden=False):
        self.bar_auto, self.bar_grip = bool(auto), bool(grip)
        self.bar_alpha = max(0.3, min(1.0, float(alpha or 1.0)))
        self._bar_a = self.bar_alpha
        self.bar_h = self.bar_hT = 1.0 if (hidden or auto) else 0.0
        self.bar_side = side
        self.bar_cx = cx or None
        self.bar_cxT = self.bar_cx
        self.bar_w = self.bar_wT = max(self.BAR_MIN, min(980, float(w or 720)))
        self.bar_k = self.bar_kT = 1.0

    def _bar_open(self):
        """Открыли плеер, а он челкой — сразу у края."""
        if self.bar_cx is None:
            self.bar_cx = self._area().center().x()
        self.bar_cxT = self.bar_cx
        self.bar_area = self._area(QPoint(int(self.bar_cx), self._area().center().y()))
        self.bar_k = self.bar_kT = 1.0
        if self.bar_from is None:
            self.bar_from = self._card_rect_at(self.free_pos or QPoint(int(self.bar_cx) - 200, 200))
        g, inner = self._bar_geom()
        self.setFixedSize(g.size())
        self.card = inner
        self._bar_children()
        self.float_in(g.topLeft(), dy=(-16 if self.bar_side == "top" else 16), ms=360)
        self.vol_k = 0.0
        self.auto_timer.start(80)
        self.bar_timer.start(16)

    def _bar_kick(self):
        if not self.bar_timer.isActive():
            self._bt = time.monotonic()
            self.bar_timer.start(16)

    @staticmethod
    def _spring(x, v, t, k, d, dt):
        v += (k * (t - x) - d * v) * dt
        return x + v * dt, v

    def _bar_step(self):
        now = time.monotonic()
        dt = min(0.033, max(0.0, now - self._bt))
        self._bt = now
        self.bar_k, self.bar_v = self._spring(self.bar_k, self.bar_v, self.bar_kT, 170, 19, dt)
        cxT = self.__dict__.get("bar_cxT")
        steps = int(dt / 0.004) + 1
        for _ in range(steps):
            self.bar_w, self.bar_wv = self._spring(self.bar_w, self.bar_wv, self.bar_wT, 740, 48, dt / steps)
            if cxT is not None and self.bar_cx is not None:
                self.bar_cx, self._bar_cxv = self._spring(
                    self.bar_cx, self.__dict__.get("_bar_cxv", 0.0), cxT, 900, 54, dt / steps
                )
        if cxT is not None and self.bar_cx is not None:      # челку двигают вдоль края — плывёт за мышкой
            if abs(self.bar_cx - cxT) < 0.3 and abs(self._bar_cxv) < 0.5:
                self.bar_cx, self._bar_cxv = cxT, 0.0
        if self._hdrag is None and not (self._bdrag is not None and self.__dict__.get("_bdir") == "hide"):
            self.bar_h, self.bar_hv = self._spring(self.bar_h, self.bar_hv, self.bar_hT, 140, 16, dt)
        hov = self.bar_side and (self._bar_hovered() or self._grip_hover())
        pill = self.pill.isVisible() and self.pill.__dict__.get("_sl") is None
        at = 1.0 if (hov or pill or self._bdrag is not None or self._hdrag is not None) else self.bar_alpha
        if self.pill.isVisible() and self.pill.__dict__.get("_sl") is not None:
            at = self.bar_alpha                       # тянут ползунок прозрачности — показываем как будет
        self._bar_a += (at - self._bar_a) * min(1.0, dt * (9 if at > self._bar_a else 4))
        gt = 1.0 if self._grip_hover() or self._hdrag is not None else 0.0
        self._gk = self.__dict__.get("_gk", 0.0)
        self._gk += (gt - self._gk) * min(1.0, dt * (10 if gt > self._gk else 6))
        self._apply_alpha()
        if self._bdrag is None:                    # отпустили, не оторвав — челка пружинит обратно к краю
            self.bar_pull, self.bar_pv = self._spring(self.bar_pull, self.bar_pv, 0.0, 260, 18, dt)
        vt = 0.0
        if self.bar_side and self.bar_k > 0.8:
            z = self._vol_zone()
            vt = 1.0 if z.contains(QPointF(self.mapFromGlobal(QCursor.pos()))) else 0.0
        self.vol_k += (vt - self.vol_k) * min(1.0, dt * (14 if vt > self.vol_k else 8))
        calm = (abs(self.bar_k - self.bar_kT) < 0.001 and abs(self.bar_v) < 0.01 and abs(self.bar_w - self.bar_wT) < 0.3
                and abs(self.bar_wv) < 0.5 and abs(self.vol_k - vt) < 0.01 and self._bdrag is None
                and abs(self.bar_pull) < 0.3 and abs(self.bar_pv) < 0.5
                and abs((self.__dict__.get("bar_cxT") or self.bar_cx or 0) - (self.bar_cx or 0)) < 0.5
                and abs(self.bar_h - self.bar_hT) < 0.002 and abs(self.bar_hv) < 0.02 and self._hdrag is None
                and abs(self._bar_a - at) < 0.01 and abs(self._gk - gt) < 0.01)
        if calm:
            self.bar_k, self.bar_w, self.vol_k = self.bar_kT, self.bar_wT, vt
            self.bar_v = self.bar_wv = self.bar_pull = self.bar_pv = 0.0
            self.bar_h, self.bar_hv, self._bar_a, self._gk = self.bar_hT, 0.0, at, gt
            self._apply_alpha()
        self._bar_apply()
        if calm and self.bar_kT == 0.0 and self.bar_side:          # снова карточка
            self.bar_side = None
            self.setWindowOpacity(1.0)
            self.vol.setFixedWidth(118)
            for b, sz, ic in ((self.b_prev, 46, 22), (self.b_next, 46, 22), (self.b_play, 62, 26)):
                b.set_size(sz, ic)
            self.eq.setFixedSize(186, 24)               # снова с подписью «Тимоша слушает с тобой»
            self._page_surface = True
            self._rs_surface = self.geometry()
            self.free_pos = self._visible_player_geometry().topLeft()
            self._relayout()
            self.tabs.show()
            self.b_close.show()
            self._transition_card = None
            if self._moving:
                self._mpos = self._mtgt = QPointF(self.pos())
                self._mvel = QPointF()
                if self._wdrag is not None:
                    self._wdrag += self.free_pos - self.pos()
                else:
                    self._finish_move()
            elif self.cat is not None:
                self.cat.save_player_pos(self.free_pos, False)
            self.update()
        if calm and not (self.bar_side and self.isVisible()):
            self.bar_timer.stop()

    def _bar_apply(self):
        """Окно и форма — между карточкой и челкой (bar_k: 0 — карточка, 1 — челка)."""
        if self.bar_from is None:
            self.bar_from = self._card_rect_at(self.pos())
        k = max(0.0, min(1.0, self.bar_k))
        g1, in1 = self._bar_geom() if self.bar_side or self.bar_cx else (self.bar_from, None)
        if in1 is not None and self.bar_side and self.bar_h > 0.0005:
            sh = (self.BAR_H + 4) * self.bar_h
            in1 = in1.translated(0, -sh if self.bar_side == "top" else sh)
        g0 = self.bar_from
        h0 = g0.height() - 24 - self.ARROW
        in0 = QRectF(12, 8, self.cw, h0)
        if in1 is None:
            in1 = in0
        lr = lambda a, b: a + (b - a) * k
        win = QRect(int(lr(g0.x(), g1.x())), int(lr(g0.y(), g1.y())),
                    max(60, int(lr(g0.width(), g1.width()))), max(60, int(lr(g0.height(), g1.height()))))
        self.card = QRectF(lr(in0.x(), in1.x()), lr(in0.y(), in1.y()), max(40.0, lr(in0.width(), in1.width())),
                           max(40.0, lr(in0.height(), in1.height())))
        if self.bar_side and self.bar_kT == 0:
            # Animate only the visible card. Keep enough space above it for the playlist.
            surface = self._exit_surface
            left = min(win.x(), max(surface.x(), win.x() + win.width() - surface.width()))
            top = min(win.y(), max(surface.y(), win.y() + win.height() - surface.height()))
            if k == 0:
                top = min(top, win.y() + 8 + int(self.card.height())
                          - int(max(self.BASE + self.list_full, 72 + self.sview.need_h())) - 8)
            surface.moveTopLeft(QPoint(left, top))
            self.card.translate(win.x() - left, win.y() - top)
            if self.size() != surface.size():
                self.setMinimumSize(0, 0)
                self.setMaximumSize(16777215, 16777215)
                self.setGeometry(surface)
                self.setFixedSize(surface.size())
            elif self.pos() != surface.topLeft():
                self.move(surface.topLeft())
            self._bar_children()
            self.update()
            return
        # Keep the native window fitted to the bar at both ends of the animation.
        if self.size() != win.size():
            self.setFixedSize(win.size())
        if self.pos() != win.topLeft():
            self.move(win.topLeft())
        self._bar_children()
        self.update()

    def _bar_layout(self):
        c, S = self.card, self.BAR_S * max(0.0, min(1.0, self.bar_k))
        L, R = c.x() + S, c.right() - S
        w = R - L
        L, R = L + 10, R - 10                      # по краям — место, за которое тянут бока
        w = R - L
        local = self._src() is self.local
        sr = local and w > 560
        tm = w > 650
        vol_x = R - 12 - 32
        eq_w = EqBars.N * 5 + 4
        eq_x = vol_x - 10 - eq_w
        time_x = eq_x - 12 - 74
        xt = L + 148 + (72 if sr else 0)
        tw = max(40.0, (time_x if tm else eq_x) - 12 - xt)
        return dict(L=L, R=R, EL=L - 10, ER=R + 10, y0=c.y(), sr=sr, tm=tm, vol_x=vol_x, eq_x=eq_x, time_x=time_x,
                    xt=xt, tw=tw)

    def _vol_zone(self):
        """Где ловим наведение на громкость: сама кнопка, а когда разъехалась — вся «пилюля»."""
        L = self._bar_layout()
        left = L["vol_x"] - 2 - (86 * self.vol_k if self.vol_k > 0.05 else 0.0)
        return QRectF(left, L["y0"] + self.BAR_H / 2 - 17, L["vol_x"] + 34 - left, 34)

    def _apply_alpha(self, force=False):
        """Прозрачность челки — всё окно целиком: фон, кнопки и текст как одно целое."""
        if self.anim is not None and self.anim.state() == QAbstractAnimation.Running and not force:
            return
        a = self._bar_a if (self.bar_side and self.bar_k > 0.5) else 1.0
        if abs(self.windowOpacity() - a) > 0.004:
            self.setWindowOpacity(a)

    def _grip_rect(self):
        """Ручка на видимой челке: у верхней — под челкой (за неё удобно взяться), у нижней — над текстом."""
        if not self.bar_side or not self.bar_grip:
            return QRectF()
        c = self.card
        if self.bar_side == "top":
            return QRectF(c.center().x() - 70, c.bottom() - 2, 140, 18)
        return QRectF(c.center().x() - 70, c.y() - 2, 140, 12)

    def _grip_hover(self):
        if not self.isVisible() or not self.bar_side:
            return False
        lp = QPointF(self.mapFromGlobal(QCursor.pos()))
        if self.bar_h > 0.5:
            return self._handle_rect().contains(lp)
        return self._grip_rect().contains(lp)

    def _bar_set(self, key, val):
        if self.cat is not None:
            self.cat.settings.setValue(key, ("true" if val else "false") if isinstance(val, bool) else val)

    def _bar_hovered(self):
        if not self.isVisible():
            return False
        c = self.card.adjusted(-6, -6, 6, 6)
        return c.contains(QPointF(self.mapFromGlobal(QCursor.pos())))

    def _handle_rect(self):
        """Ручка у края экрана (у спрятанной челки) — за неё тянут и на неё нажимают."""
        if not self.bar_side:
            return QRectF()
        c = self.card
        cx = c.center().x()
        if self.bar_side == "top":
            return QRectF(cx - 90, 0, 180, 18)
        return QRectF(cx - 90, self.height() - 18, 180, 18)

    def bar_hide(self, on, save=True):
        self.bar_hT = 1.0 if on else 0.0
        self._away_t = None
        self._bar_kick()
        if save and self.cat is not None:
            self.cat.settings.setValue("player_bar_hidden", "true" if on else "false")

    def _bar_watch(self):
        """Автоскрытие: курсор ушёл — через миг уезжаем; курсор у края над ручкой — выезжаем."""
        if not (self.bar_side and self.isVisible()) or self.bar_k < 0.9:
            return
        hs = (self._bar_hovered(), self._grip_hover())
        if self.__dict__.get("_bar_hov_last") != hs:
            self._bar_hov_last = hs
            self._bar_kick()                       # прозрачность и ручка плавно откликаются на наведение
        if not self.bar_auto or self._bdrag is not None or self._hdrag is not None or self.pill.isVisible():
            return
        gp = QCursor.pos()
        lp = QPointF(self.mapFromGlobal(gp))
        # The transparent window spans the screen. Only the handle inside the
        # current work area should react to the cursor.
        in_work_area = self._area(gp).contains(gp)
        over_handle = (self.bar_h > 0.02 and in_work_area
                       and self._handle_rect().contains(lp))
        if self.bar_hT >= 1.0:
            if over_handle:
                self.bar_hide(False, save=False)
            return
        if over_handle or (in_work_area and self._bar_hovered()):
            self._away_t = None
            return
        now = time.time()
        if self._away_t is None:
            self._away_t = now
        elif now - self._away_t > 0.9:
            self.bar_hide(True, save=False)

    def _bar_edge(self, pos):
        if not self.bar_side or self.bar_k < 0.9:
            return ""
        L = self._bar_layout()
        x = pos.x()
        if L["EL"] - 2 <= x <= L["EL"] + self.EDGE_IN:
            return "l"
        if L["ER"] - self.EDGE_IN <= x <= L["ER"] + 2:
            return "r"
        return ""

    def _bar_drag(self, e):
        kind, start, w0, cx0 = self._bdrag
        g = e.globalPosition().toPoint()
        if kind in ("l", "r"):
            raw = w0 + 2 * (g.x() - start.x()) * (1 if kind == "r" else -1)
            lo, hi = self.BAR_MIN, self._bar_max()
            self.bar_wT = lo - (lo - raw) * 0.3 if raw < lo else (hi + (raw - hi) * 0.3 if raw > hi else raw)
            self._bar_kick()
            return
        away = (g.y() - start.y()) if self.bar_side == "top" else (start.y() - g.y())
        dx = g.x() - start.x()
        if not self.__dict__.get("_bdir"):          # куда тянут — решаем по первым пикселям и больше не путаемся
            if abs(dx) < 6 and abs(away) < 6:
                return
            self._bdir = "h" if abs(dx) >= abs(away) else ("hide" if away < 0 else "v")
        if self._bdir == "hide":                    # к своему краю — уезжает за край вслед за мышкой
            self.bar_h = max(0.0, min(1.0, -away / (self.BAR_H + 4)))
            self.bar_hT = self.bar_h
            self._bar_kick()
            return
        if self._bdir == "h":                       # вдоль края — свободно, без попыток оторваться
            a = self.bar_area or self._area()
            half = (self.bar_w + 24) / 2
            self.bar_cxT = max(a.left() + half, min(a.right() - half, cx0 + dx))
            self._bar_kick()
            return
        self.bar_pull = max(0.0, away) * 0.45       # от края — сначала тянется с сопротивлением
        self._bar_kick()
        if away > 70:                              # потянули сильнее — отрываемся и тащим карточку дальше
            self._bdrag = None
            self.bar_pull = 0.0
            self.undock_bar(g)
            self._from_bar = True                  # только что оторвали — сразу обратно не прилипаем
            self._moving = True
            self._wdrag = QPoint(self.bar_from.width() // 2, 30 if self.bar_side == "top" else self.bar_from.height() - 60)
            self._mtgt = self._mpos = QPointF(self.bar_from.topLeft())
            self.move_timer.start(16)

    def _bar_children(self):
        k = self.bar_k
        bar = self.bar_side is not None and k >= 0.85
        card_kids = (self.tabs, self.b_close, self.b_list, self.b_folder, self.listw, self.sview, self.b_mix,
                     self.b_prev, self.b_play, self.b_next, self.b_repeat, self.b_shuffle, self.b_vol, self.vol, self.eq)
        if not bar:
            for w in card_kids:
                w.hide()
            return
        for w in (self.tabs, self.b_close, self.b_list, self.b_folder, self.listw, self.sview, self.b_mix):
            w.hide()
        L = self._bar_layout()
        cy = L["y0"] + self.BAR_H / 2
        for b, sz, ic in ((self.b_prev, 36, 17), (self.b_next, 36, 17), (self.b_play, 44, 19)):
            b.set_size(sz, ic)
        def put(w, x):
            w.move(int(x), int(cy - w.height() / 2))
            w.show()
        put(self.b_prev, L["L"] + 10)
        put(self.b_play, L["L"] + 52 - (self.b_play.width() - 44) / 2)
        put(self.b_next, L["L"] + 102)
        for w, x in ((self.b_shuffle, L["L"] + 148), (self.b_repeat, L["L"] + 184)):
            if L["sr"]:
                put(w, x)
            else:
                w.hide()
        put(self.b_vol, L["vol_x"])
        vk = self.vol_k
        if vk > 0.05:                              # кнопка громкости разъехалась — внутри ползунок
            sw = int(78 * vk)
            self.vol.setFixedWidth(max(8, sw))
            self.vol.setGeometry(int(L["vol_x"] - 6 - sw), int(cy - 10), max(8, sw), 20)
            self.vol.show()
            self.eq.hide()
        else:
            self.vol.hide()
            self.eq.setFixedSize(EqBars.N * 5 + 4, 24)
            put(self.eq, L["eq_x"])

    def paintEvent(self, e):
        if self.bar_side is None and self.bar_k <= 0.001:
            return super().paintEvent(e)
        p = begin_clear(self)
        path = self._shape_path()
        k = max(0.0, min(1.0, self.bar_k))
        direction = 1 - 2 * k if self.bar_side == "bottom" else 1
        for i, a in enumerate((22, 14, 8, 4 * (1 - k))):
            p.setPen(Qt.NoPen)
            sh = QColor(T.shadow); sh.setAlpha(int(a * (2.2 if T.dark else 1)))
            p.setBrush(sh)
            p.drawPath(path.translated(0, (2 + i * 2.5) * direction))
        if skin.styled():
            skin.TICK.watch_bg(self)
            p.setPen(Qt.NoPen)
            p.setBrush(CREAM)
            p.drawPath(path)
            self._paint_skin(p, path, self.card, embroidery=False)
        else:
            p.setBrush(CREAM)
            p.setPen(QPen(EDGE, 1.5))
            p.drawPath(path)
        p.save()
        p.setClipPath(path, Qt.IntersectClip)
        preview = getattr(self, "_transition_card", None)
        if k < 1 and preview is not None and not preview.isNull():
            p.setOpacity(1 - k)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            size = preview.deviceIndependentSize()
            target = QRectF(self.card.topLeft(), size)
            target.moveCenter(self.card.center())
            p.drawPixmap(target, preview, QRectF(preview.rect()))
        if self.bar_side:
            p.setOpacity(k)
            self._paint_bar(p)
        p.restore()
        p.setOpacity(1.0)
        self._paint_grips(p)

    def _paint_grips(self, p):
        """Ручка: у спрятанной челки — всегда у края экрана; у видимой — по настройке. При наведении
        плавно становится шире, толще и ярче."""
        if not self.bar_side or self.bar_k < 0.85:
            return
        gk = self.__dict__.get("_gk", 0.0)
        col = QColor(T.accent)

        def pill(cx, y, w, th, a):
            p.setPen(Qt.NoPen)
            for k, ga in ((4, 40), (2, 80)):
                gl = QColor(col); gl.setAlpha(int(ga * a * (0.6 + 0.4 * gk)))
                p.setBrush(gl)
                p.drawRoundedRect(QRectF(cx - w / 2 - k, y - k, w + 2 * k, th + 2 * k), th / 2 + k, th / 2 + k)
            c2 = QColor(col); c2.setAlphaF(a)
            p.setBrush(c2)
            p.drawRoundedRect(QRectF(cx - w / 2, y, w, th), th / 2, th / 2)

        if self.bar_h > 0.02:
            r = self._handle_rect()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 1))           # почти невидимая подложка: за ручку легко ухватиться
            p.drawRect(r)
            th = 5 + 2 * gk
            y = r.y() + 4 if self.bar_side == "top" else r.bottom() - 4 - th
            pill(r.center().x(), y, 110 + 46 * gk, th, min(1.0, self.bar_h * 1.4))
        if self.bar_grip and self.bar_h < 0.98:
            g = self._grip_rect()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 1))
            p.drawRect(g)
            th = 4 + 2 * gk
            y = g.y() + 6 if self.bar_side == "top" else g.y() + 4
            pill(g.center().x(), y, 64 + 40 * gk, th, (0.5 + 0.45 * gk) * (1 - self.bar_h))

    def _shape_path(self):
        """Interpolate to the same rounded contour used by Card._paint_card."""
        k = max(0.0, min(1.0, self.bar_k)) if self.bar_side else 0.0
        c = self.card
        radius = self._card_radius()
        path = QPainterPath()
        if k == 0:
            path.addRoundedRect(c, radius, radius)
            return path
        x0, y0, W, H = c.x(), c.y(), c.width(), c.height()
        a = radius * (1 - k)
        b = radius + (22 - radius) * k
        # Qt quarter circle at the card end, original quadratic at the bar end.
        control = 0.5522847498 * (1 - k) + (2 / 3) * k
        da, db = a * (1 - control), b * (1 - control)
        path.moveTo(x0 + a, y0)
        path.lineTo(x0 + W - a, y0)
        path.cubicTo(x0 + W - da, y0, x0 + W, y0 + da, x0 + W, y0 + a)
        path.lineTo(x0 + W, y0 + H - b)
        path.cubicTo(x0 + W, y0 + H - db, x0 + W - db, y0 + H, x0 + W - b, y0 + H)
        path.lineTo(x0 + b, y0 + H)
        path.cubicTo(x0 + db, y0 + H, x0, y0 + H - db, x0, y0 + H - b)
        path.lineTo(x0, y0 + a)
        path.cubicTo(x0, y0 + da, x0 + da, y0, x0 + a, y0)
        path.closeSubpath()
        if self.bar_side == "bottom":              # снизу — прямые углы внизу
            from PySide6.QtGui import QTransform
            tr = QTransform()
            tr.translate(0, 2 * y0 + H)
            tr.scale(1, -1)
            path = tr.map(path)
        return path

    def _paint_bar(self, p):
        L = self._bar_layout()
        info = self._info()
        y0 = L["y0"]
        fb = self.__dict__.get("_bar_fonts")
        if fb is None:
            fb = self._bar_fonts = (font(14, QFont.Bold), font(12), font(11, QFont.DemiBold))
        fm = QFontMetrics(fb[0])
        p.setFont(fb[0])
        p.setPen(INK)
        p.drawText(QRectF(L["xt"], y0 + 7, L["tw"], 20), Qt.AlignVCenter,
                   fm.elidedText(info.get("title") or "", Qt.ElideRight, int(L["tw"])))
        p.setFont(fb[1])
        p.setPen(MUTED)
        p.drawText(QRectF(L["xt"], y0 + 26, L["tw"], 16), Qt.AlignVCenter,
                   QFontMetrics(fb[1]).elidedText(info.get("artist") or "", Qt.ElideRight, int(L["tw"])))
        src = self._src()
        pos, end = src.position() if hasattr(src, "position") else (0, 0)
        frac = (self.dragging if self.dragging is not None else (pos / end if end else 0.0)) or 0.0
        tr = QRectF(L["xt"], y0 + 47, L["tw"], 3)
        p.setPen(Qt.NoPen)
        p.setBrush(T.track)
        p.drawRoundedRect(tr, 1.5, 1.5)
        p.setBrush(T.accent)
        p.drawRoundedRect(QRectF(tr.x(), tr.y(), tr.width() * max(0.0, min(1.0, frac)), 3), 1.5, 1.5)
        if self.__dict__.get("_prog_hover") or self.dragging is not None:     # кружочек — удобно перематывать
            kx = tr.x() + tr.width() * max(0.0, min(1.0, frac))
            gl = QColor(T.accent); gl.setAlpha(70)
            p.setBrush(gl)
            p.drawEllipse(QPointF(kx, tr.center().y()), 8, 8)
            p.setBrush(QColor("#ffffff"))
            p.setPen(QPen(T.accent, 2))
            p.drawEllipse(QPointF(kx, tr.center().y()), 5, 5)
            p.setPen(Qt.NoPen)
        if L["tm"] and end:
            p.setFont(fb[2])
            p.setPen(MUTED)
            p.drawText(QRectF(L["time_x"], y0 + 19, 74, 20), Qt.AlignVCenter | Qt.AlignRight,
                       f"{self._fmt(frac * end)} / {self._fmt(end)}")
        hv = self.__dict__.get("_edge_hover", "")
        if hv:                                      # бок под курсором — показываем ручку
            hx = L["EL"] + 7 if hv == "l" else L["ER"] - 7
            hc = QColor(T.accent); hc.setAlphaF(0.85)
            p.setPen(Qt.NoPen)
            p.setBrush(hc)
            p.drawRoundedRect(QRectF(hx - 2, y0 + self.BAR_H / 2 - 11, 4, 22), 2, 2)
        vk = self.vol_k
        if vk > 0.02:                               # кнопка громкости разъезжается в «пилюлю» с ползунком
            bw = 32 + 84 * vk
            r = QRectF(L["vol_x"] + 32 - bw, y0 + self.BAR_H / 2 - 16, bw, 32)
            col = QColor(T.btn_bg); col.setAlphaF(0.9 * vk)
            p.setBrush(col)
            p.drawRoundedRect(r, 16, 16)

    def _end_resize(self, exact=False):
        self._rs = None
        self.setCursor(Qt.ArrowCursor)
        if exact and self._rs_goal is not None:
            self._res_timer.stop()
            self._res_step(exact=True)
        elif self._rs_goal is None:
            self._finish_resize()

    def _finish_resize(self):
        if self.mode == "local" and self.list_h > 0:
            self.list_full = max(self.MIN_LIST, self.list_h)
        self._page_surface = True
        self._rs_surface = self.geometry()
        self.follow_cat()
        self.free_pos = self._visible_player_geometry().topLeft()
        if self.cat is not None:
            self.cat.save_player_size(self.cw, self.list_full)
            self.cat.save_player_pos(self.free_pos, self.docked)

    def _shuffle_all(self):
        click_sfx()
        self.local.shuffle_all()
        self._save_order()
        self.last_src = "local"
        self._list_sig = None
        self._fill_list()
        self.hide_at = time.time() + 30
        self.update()

    # ---------- фоновый режим ----------
    def bg_objects(self):
        return not self.ambient or self._particles(False)

    def _glow_enabled(self):
        return self.cat is None or self.cat.settings.value("player_ambient_glow", True, type=bool)

    def _background_menu_items(self, fullscreen):
        items = [None, ("", _tr("ФОН И АНИМАЦИИ"), None, False)]
        if skin.name() in self.NOW_COVERS:
            items.append(("ambient_bg", _tr("Выбрать фон"), "backdrop", False))
        items.append(("ambient_glow", _tr("Подсветка в такт музыке"), "spark", self._glow_enabled()))
        if skin.styled():
            key = "ambient_particles" if fullscreen else "hidden_particles"
            items.append((key, _tr("Частицы фона"), "spark", self._particles(fullscreen)))
        if fullscreen and self.cat is not None and skin.name() in self.NOW_COVERS:
            rotate = self.cat.settings.value("player_ambient_rotate", False, type=bool)
            items.append(("ambient_rotate", _tr("Менять фон каждые 30 сек"), "repeat", rotate))
        return items

    def _open_pill(self, pos):
        if self.pill.isVisible():
            self.pill.fade()
            return
        cat = self.cat
        cur = getattr(cat, "amb_eq", "bars") if cat is not None else "bars"
        if self.free:
            in_tray = bool(getattr(cat, "tray_hidden", False)) if cat is not None else False
            modes = [("!stick" if in_tray or self.bar_side or cat is None else "stick",
                      _tr("Закрепить над Тимошей"), "pin", self.stick),
                     ("!free" if (in_tray or self.bar_side) else "free", _tr("Вернуть к Тимоше"), "cathead", False)]
            if self.bar_side:
                modes = [("unbar", _tr("Оторвать от края"), "eye", False)] + modes + [
                    None,
                    ("bar_show" if self.bar_hT >= 1.0 else "bar_hide",
                     _tr("Показать челку") if self.bar_hT >= 1.0 else _tr("Спрятать за край"), "eye_off", False),
                    ("bar_auto", _tr("Автоскрытие"), None, self.bar_auto),
                    ("bar_grip", _tr("Ручка"), None, self.bar_grip),
                    ("~a", _tr("Прозрачность"), None, self.bar_alpha)]
        else:
            modes = [("stick", _tr("Закрепить над Тимошей"), "pin", self.stick), ("free", _tr("Отцепить от Тимоши"), "detach", False)]
        if self.ambient:
            items = [("show", _tr("Показать плеер"), "eye", False), ("full", _tr("На весь экран"), "expand", False)] + \
                modes + self._background_menu_items(False)
            items.extend([None, ("", _tr("ЭКВАЛАЙЗЕР"), None, False)])
            items += [("eq:" + k, t, None, k == cur) for k, t in AMB_EQ]
        else:
            items = ([] if self.bar_side else [("hide", _tr("Скрыть плеер"), "eye_off", False)]) + modes
        self._popup_player_menu(pos, items)

    def _popup_player_menu(self, pos, items):
        self.pill.popup(pos, items)
        if not self.pill_watch.isActive():
            QGuiApplication.instance().installEventFilter(self)
            self.pill_watch.start(20)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and self.pill.isVisible():
            pos = self.mapFromGlobal(event.globalPosition().toPoint())
            if not self.pill.rect().contains(self.pill.mapFromGlobal(event.globalPosition().toPoint())):
                # ПКМ над плеером обработает mouseReleaseEvent, не открывая меню заново.
                if event.button() != Qt.RightButton or not self.card.contains(QPointF(pos)):
                    self.pill.fade()
        return super().eventFilter(watched, event)

    def _poll_pill_click(self):
        if not self.pill.isVisible():
            self.pill_watch.stop()
            QGuiApplication.instance().removeEventFilter(self)
            return
        import winsys
        pos = self.mapFromGlobal(QCursor.pos())
        if not self.pill.rect().contains(self.pill.mapFromGlobal(QCursor.pos())) and not self.card.contains(QPointF(pos)) and winsys.mouse_down():
            self.pill.fade()

    def _pill_pick(self, key):
        if key == "unbar":
            self.undock_bar()
        elif key in ("bar_hide", "bar_show"):
            self.bar_hide(key == "bar_hide")
        elif key == "bar_auto":
            self.bar_auto = not self.bar_auto
            self._bar_set("player_bar_auto", self.bar_auto)
            if self.bar_auto:
                self._away_t = time.time()
        elif key == "bar_grip":
            self.bar_grip = not self.bar_grip
            self._bar_set("player_bar_grip", self.bar_grip)
            self.update()
        elif key.startswith("~a:"):
            self.bar_alpha = max(0.3, min(1.0, float(key[3:])))
            self._bar_set("player_bar_alpha", round(self.bar_alpha, 3))
            self._bar_a = self.bar_alpha              # пока тянешь ползунок — видно сразу
            self._apply_alpha(force=True)
        elif key == "free":
            self.set_free(not self.free)
        elif key == "stick":
            self.set_stick(not self.stick)
        elif key == "hide":
            self.set_ambient(True)
        elif key == "show":
            full = getattr(self, "full", None)
            if full is not None and full.isVisible():
                full.close_full()
            self.set_ambient(False)
        elif key == "full":
            self.open_full()
        elif key == "ambient_rotate" and self.cat is not None:
            enabled = not self.cat.settings.value("player_ambient_rotate", False, type=bool)
            self.cat.settings.setValue("player_ambient_rotate", enabled)
            self.full.rotation_start = time.monotonic()
        elif key.startswith("ambient_size:") and self.cat is not None:
            self.cat.settings.setValue("player_ambient_eq_size", key.split(":", 1)[1])
        elif key == "ambient_glow" and self.cat is not None:
            self.cat.settings.setValue("player_ambient_glow", not self._glow_enabled())
        elif key in ("ambient_particles", "hidden_particles") and self.cat is not None:
            self.cat.settings.setValue("player_" + key, not self._particles(key == "ambient_particles"))
        elif key == "ambient_bg":
            self._open_now_cover_menu(QCursor.pos(), ambient=True)
        elif key.startswith(("cover:", "ambient_cover:")) and self.cat is not None:
            _, style, variant = key.split(":", 2)
            variants = self.NOW_COVERS.get(style, ())
            if style == skin.name() and variants and (variant in variants or not variant):
                self.cat.settings.setValue(f"player_cover/{style}", variant)
                full = getattr(self, "full", None)
                if full is not None:
                    full.rotation_start = time.monotonic()
                self.update()
        elif key.startswith("eq:") and self.cat is not None:
            self.cat.set_option("amb_eq", key[3:])
            self.update()

    def open_full(self):
        """2.25: эквалайзер на весь экран (ПКМ → «На весь экран»). Esc, двойной клик или ПКМ — обратно."""
        if self.__dict__.get("full") is None:
            self.full = AmbientFull(self)
        self.full.open()

    def set_ambient(self, on):
        if on == self.ambient:
            return
        self.ambient = on
        if self.list_open:
            self.toggle_list()
        self.amb_anim.stop()
        self.amb_anim.setStartValue(self.amb_k)
        self.amb_anim.setEndValue(1.0 if on else 0.0)
        self.amb_anim.start()
        self._fx_children(True)
        if on:
            fps = 33 if skin.motion() >= 1 else 50
            self.amb_timer.start(fps)
        else:                                   # кнопки возвращаются и плавно проявляются
            for w in (self.tabs, self.b_close):
                w.show()
            self._relayout()
        self.hide_at = time.time() + 30

    def _amb_kids(self):
        return [w for w in (self.tabs, self.b_close, self.b_prev, self.b_play, self.b_next, self.b_list,
                            self.b_folder, self.b_repeat, self.b_shuffle, self.b_vol, self.vol, self.eq)]

    def _fx_children(self, start):
        for w in self._amb_kids():
            if start:
                if w.graphicsEffect() is None:
                    eff = QGraphicsOpacityEffect(w)
                    eff.setOpacity(max(0.0, 1.0 - self.amb_k * 1.6))
                    w.setGraphicsEffect(eff)
            else:
                w.setGraphicsEffect(None)

    def _amb_step(self, v):
        self.amb_k = float(v)
        op = max(0.0, 1.0 - self.amb_k * 1.6)
        for w in self._amb_kids():
            eff = w.graphicsEffect()
            if eff is not None:
                eff.setOpacity(op)
            w.setAttribute(Qt.WA_TransparentForMouseEvents, self.amb_k > 0.4)
        if self.amb_k <= 0.001 and not self.ambient:
            self._fx_children(False)
            self.amb_timer.stop()
            for w in self._amb_kids():
                w.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            self._relayout()
        elif self.amb_k >= 0.999 and self.ambient:
            for w in self._amb_kids():
                w.hide()
        self.update()

    def _amb_level(self, now):
        lv = None
        if self._src() is self.media and self.media.info.get("playing"):
            try:
                lv = self._eq_level()
            except Exception:
                lv = None
            if lv is not None:
                self._amb_gain = max(lv, getattr(self, "_amb_gain", 0.2) * 0.995, 0.06)
                lv = min(1.0, lv / self._amb_gain)
        playing = bool(self._info().get("playing"))
        if not playing:
            return 0.05
        if lv is None or lv < 0.012:
            return 0.32 + 0.5 * abs(math.sin(now * 3.6)) * (0.65 + 0.35 * math.sin(now * 0.9))
        return min(1.0, lv ** 0.68 * 1.18)

    def _ambient_backdrop_for(self, p, rect, style, variant):
        scale = p.deviceTransform().m11()
        width = max(1, round(rect.width() * scale))
        height = max(1, round(rect.height() * scale))
        key = (style, variant, width, height)
        if key not in self._ambient_backdrops:
            image = self._ambient_cover_image(style, variant)
            if image is None:
                return None
            factor = min(image.width() / width, image.height() / height)
            sw, sh = width * factor, height * factor
            source = QRectF((image.width() - sw) / 2, (image.height() - sh) * 0.8, sw, sh)
            backdrop = QImage(width, height, QImage.Format_RGB32)
            painter = QPainter(backdrop)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(QRectF(backdrop.rect()), image, source)
            painter.end()
            if len(self._ambient_backdrops) >= 3:
                self._ambient_backdrops.pop(next(iter(self._ambient_backdrops)))
            self._ambient_backdrops[key] = backdrop
        return self._ambient_backdrops[key]

    def _particles(self, fullscreen):
        if not skin.styled():
            return False
        key = "player_ambient_particles" if fullscreen else "player_hidden_particles"
        variants = self.NOW_COVERS.get(skin.name(), ())
        default = fullscreen or not variants or not self._now_cover_selection(skin.name(), variants)
        return self.cat.settings.value(key, default, type=bool) if self.cat else default

    def _paint_weather_layers(self, p, r, t, style, variant):
        p.save()
        p.translate(r.topLeft())
        w, h = r.width(), r.height()
        particles = QPainterPath()
        if style == "lagoon":
            for i in range(2):
                x = ((t * (4 + i) + w * i * 0.43) % (w + 180)) - 90
                mist = QRadialGradient(QPointF(x, h * (0.48 + i * 0.13)), w * 0.29)
                mist.setColorAt(0, QColor(218, 196, 224, 29))
                mist.setColorAt(1, QColor(218, 196, 224, 0))
                p.fillRect(QRectF(0, 0, w, h), mist)
        elif style in ("memory", "chrome") and (style == "memory" or variant == "C2"):
            for i in range(42):
                x = (w * (i * 0.618 % 1) + t * 11) % w
                y = (h * (i * 0.381 % 1) + t * (44 + i % 9 * 6)) % h
                particles.moveTo(x, y)
                particles.lineTo(x - 2, y + 7 + i % 5)
            p.setPen(QPen(QColor(192, 220, 248, 64), 0.8))
            p.drawPath(particles)
        else:
            bubbles = style == "aqua"
            snow = style in ("newyear", "maslenitsa")
            for i in range(26):
                x = (w * (i * 0.618 % 1) + 6 * math.sin(t * 0.55 + i)) % w
                y = (h * (i * 0.381 % 1) + t * (-13 if bubbles else 10 + i % 7)) % h
                radius = (2.1 if bubbles else 0.75) + i % 4 * 0.42
                particles.addEllipse(QPointF(x, y), radius, radius)
            color = QColor(255, 247, 224, 95) if snow else QColor(179, 237, 255, 85)
            p.setPen(QPen(color, 0.9) if bubbles else Qt.NoPen)
            p.setBrush(Qt.NoBrush if bubbles else QBrush(color))
            p.drawPath(particles)
        p.restore()

    def _paint_ambient(self, p, k, fullscreen=False):
        """Фоновый режим: атмосфера стиля, крупное название, исполнитель, эквалайзер."""
        c = self.card
        now = time.time()
        info = self._info()
        path = QPainterPath()
        if fullscreen:
            path.addRect(c)
        else:
            path.addRoundedRect(c, self._card_radius(), self._card_radius())
        sk = skin.name()
        mo = skin.motion()
        t = now * mo if mo > 0 else 0.0
        p.save()
        p.setOpacity(k)
        p.setClipPath(path)
        variants = self.NOW_COVERS.get(sk, ())
        variant = self._now_cover_selection(sk, variants) if variants else ""
        next_variant, blend = "", 0.0
        if fullscreen and variant and self.cat is not None and self.cat.settings.value("player_ambient_rotate", False, type=bool):
            elapsed = max(0.0, time.monotonic() - self.full.rotation_start)
            cycle, second = divmod(elapsed, 30)
            index = (variants.index(variant) + int(cycle)) % len(variants)
            variant = variants[index]
            next_variant = variants[(index + 1) % len(variants)]
            blend = QEasingCurve(QEasingCurve.InOutCubic).valueForProgress(max(0.0, (second - 28.5) / 1.5))
        image = self._ambient_backdrop_for(p, c, sk, variant) if variant else None
        if image is not None:
            p.drawImage(c, image)
            if blend > 0 and (following := self._ambient_backdrop_for(p, c, sk, next_variant)) is not None:
                p.setOpacity(k * blend)
                p.drawImage(c, following)
                p.setOpacity(k)
            if mo > 0 and sk in ("aqua", "newyear", "maslenitsa") and self._particles(fullscreen):
                self._paint_weather_layers(p, c, t, sk, variant)
            p.fillRect(c, QColor(0, 0, 0, 46))                  # 3.1: фон ярче, затемняем только под надписью
            veil = QRadialGradient(QPointF(c.center().x(), c.y() + c.height() * 0.42), max(c.width() * 0.42, 120))
            veil.setColorAt(0, QColor(0, 0, 0, 92))
            veil.setColorAt(0.6, QColor(0, 0, 0, 40))
            veil.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(c, veil)
            light = QRadialGradient(QPointF(c.center().x() + c.width() * 0.24 * (math.sin(t * 0.24) if fullscreen else 0),
                                           c.y() + c.height() * 0.28), c.width() * 0.55)
            tint = QColor("#ffd27a") if sk == "maslenitsa" else QColor(PINK)
            tint.setAlpha(38)
            light.setColorAt(0, tint)
            tint.setAlpha(0)
            light.setColorAt(1, tint)
            p.fillRect(c, light)
        elif sk == "normal":
            base = QColor(T.bg)
            p.fillRect(c, base)
            for (fx, fy, rr, col, sp, ph) in ((0.25, 0.7, 0.7, PINK, 0.21, 0.0), (0.75, 0.3, 0.75, QColor("#b28bff"), 0.17, 2.0),
                                               (0.5, 0.8, 0.55, QColor("#ffd2aa"), 0.26, 4.0)):
                cx = c.x() + c.width() * (fx + 0.12 * math.sin(t * sp + ph))
                cy = c.y() + c.height() * (fy + 0.08 * math.cos(t * sp * 1.3 + ph))
                g = QRadialGradient(QPointF(cx, cy), c.width() * rr * 0.6)
                cc = QColor(col); cc.setAlphaF(0.42 if T.dark else 0.32)
                c0 = QColor(col); c0.setAlphaF(0.0)
                g.setColorAt(0, cc); g.setColorAt(1, c0)
                p.fillRect(c, g)
        if image is not None and sk in ("chrome", "memory", "lagoon") and mo > 0 and self._particles(fullscreen):
            if sk == "memory":
                self._paint_dust(p, c, t)
            else:
                self._paint_flies(p, c, now, mo)
        lv = self._amb_level(now)
        # свет за названием — дышит в такт
        from PySide6.QtGui import QLinearGradient
        cy = c.y() + c.height() * 0.40
        if self._glow_enabled():
            glow = QColor(skin.REVEAL.get(sk, (None, None))[0] or hexc(PINK))
            g = QRadialGradient(QPointF(c.center().x(), cy), c.width() * (0.32 + 0.06 * lv))
            g0 = QColor(glow); g0.setAlphaF(0.18 + 0.18 * lv)
            g1 = QColor(glow); g1.setAlphaF(0.0)
            g.setColorAt(0, g0); g.setColorAt(1, g1)
            p.fillRect(c, g)
        # название
        title = info.get("title", "") or "—"
        fam = {"chrome": "Exo 2", "lagoon": "Comfortaa", "aqua": "Nunito", "memory": "Tektur"}.get(sk)
        fam = skin.display_family(FONT) if fam or sk == "maslenitsa" else FONT
        f = QFont(fam)
        px = 34
        f.setPixelSize(px)
        f.setWeight(QFont.Black if sk == "chrome" else (QFont.Light if sk in ("normal", "lagoon") else QFont.Bold))
        if sk == "chrome":
            f.setLetterSpacing(QFont.PercentageSpacing, 114)
            title = title.upper()
        fm = QFontMetrics(f)
        while fm.horizontalAdvance(title) > c.width() - 44 and px > 18:
            px -= 2
            f.setPixelSize(px)
            fm = QFontMetrics(f)
        title = fm.elidedText(title, Qt.ElideRight, int(c.width() - 40))
        p.setFont(f)
        tw = fm.horizontalAdvance(title)
        tr = QRectF(c.x(), cy - px * 0.8, c.width(), px * 1.6)
        off = (t * 0.12) % 1.0                            # перелив медленно бежит по буквам
        lg = QLinearGradient(QPointF(c.center().x() - tw / 2 - tw * off * 2, 0), QPointF(c.center().x() + tw * 1.5 - tw * off * 2, 0))
        lg.setSpread(QLinearGradient.RepeatSpread)
        stops = {"chrome": ("#f4f8ff", "#7ff0ff", "#b28bff", "#ff9be1", "#ffe9a8", "#f4f8ff"),
                 "lagoon": ("#ffd6e4", "#ff9fc0", "#ffe3ee", "#8fe9e0", "#ffd6e4"),
                 "aqua": ("#ffffff", "#d2f7ff", "#ffffff", "#e8fbff", "#ffffff"),
                 "memory": ("#8fe9ff", "#c8f5ff", "#5fd2f0", "#8fe9ff"),
                 "maslenitsa": ("#ffe7a3", "#f4c95d", "#fff4cf", "#e9a93a", "#ffe7a3")}.get(sk)
        if stops is None:
            ink = QColor(INK)
            stops = (hexc(ink), hexc(PINK), hexc(ink), "#b28bff", hexc(ink))
        for i, col in enumerate(stops):
            lg.setColorAt(i / (len(stops) - 1), QColor(col))
        sh = QColor(0, 0, 0, 90 if sk != "normal" or T.dark else 30)
        p.setPen(sh)
        p.drawText(tr.translated(0, 2), Qt.AlignCenter, title)
        p.setPen(QPen(QBrush(lg), 1))
        p.drawText(tr, Qt.AlignCenter, title)
        # исполнитель
        art = (info.get("artist", "") or "").upper()
        fa = QFont(fam)
        fa.setPixelSize(12)
        fa.setWeight(QFont.DemiBold)
        fa.setLetterSpacing(QFont.PercentageSpacing, 135)
        p.setFont(fa)
        ac = QColor("#f6d27a" if sk == "maslenitsa" else T.artist); ac.setAlphaF(0.95)
        p.setPen(ac)
        p.drawText(QRectF(c.x() + 20, cy + px * 0.75, c.width() - 40, 20), Qt.AlignCenter,
                   QFontMetrics(fa).elidedText(art, Qt.ElideRight, int(c.width() - 40)))
        # эквалайзер
        kind = getattr(self.cat, "amb_eq", "bars") if self.cat is not None else "bars"
        eq_y = cy + px * 0.75 + 26
        if fullscreen:
            size = self.cat.settings.value("player_ambient_eq_size", "small") if self.cat else "small"
            width = min(c.width() - 40, {"small": 180, "normal": 260, "large": 340}.get(size, 180))
            p.translate(c.center().x() - width / 2, eq_y)
            p.scale(width / 340, width / 340)
            eq_rect = QRectF(0, 0, 340, 48)
        else:
            eq_rect = QRectF(c.x() + 50, eq_y + 4, c.width() - 100, 52)
        self._paint_amb_eq(p, eq_rect, kind, lv, now, sk)
        p.restore()

    def _paint_dust(self, p, rect, t):
        p.save()
        p.setPen(Qt.NoPen)
        for i in range(24):
            phase = i * 2.4
            x = ((i * 0.618 + t * (0.0012 + i % 4 * 0.0003)) % 1.0) * rect.width()
            y = ((i * 0.413 - t * (0.002 + i % 3 * 0.0005)) % 1.0) * rect.height()
            x += 3 * math.sin(t * 0.21 + phase)
            y += 2 * math.cos(t * 0.16 + phase)
            edge = min(x, y, rect.width() - x, rect.height() - y)
            opacity = min(1.0, max(0.0, edge / 14))
            radius = 0.45 + 0.16 * (i % 4)
            p.setBrush(QColor(246, 228, 201, int((48 + i % 5 * 9) * opacity)))
            p.drawEllipse(rect.topLeft() + QPointF(x, y), radius, radius)
        p.restore()

    def _paint_flies(self, p, c, now, mo):
        """Светлячки-фонарики: искорками вдали, разгораясь, проносятся мимо по бокам (летим вперёд)."""
        import random as _r
        from PySide6.QtGui import QRadialGradient
        cols = ("#bff8ff", "#e3d6ff", "#fff1c2", "#a8ecff", "#ffd9f2")
        dt = 0.0 if mo <= 0 else min(0.1, now - getattr(self, "_fly_t", now))
        self._fly_t = now
        if not self.amb_flies:
            for i in range(14):
                a = _r.uniform(0, 6.283)
                if abs(math.cos(a)) < 0.35:
                    a += 0.6
                self.amb_flies.append([a, _r.uniform(0, 1), _r.uniform(0.07, 0.11), _r.uniform(2.2, 4.2), cols[i % 5],
                                       _r.uniform(0, 6)])
        vx, vy = c.center().x(), c.y() + c.height() * 0.46
        for f in self.amb_flies:
            f[1] += dt * f[2] * mo
            if f[1] >= 1.0:
                f[1] = 0.0
                f[0] = _r.uniform(0, 6.283)
                if abs(math.cos(f[0])) < 0.35:
                    f[0] += 0.6
            q = f[1] ** 2.2                                   # ускоряется по мере приближения
            x = vx + math.cos(f[0]) * c.width() * (0.04 + 0.7 * q)
            y = vy + math.sin(f[0]) * c.height() * (0.04 + 0.62 * q)
            r = f[3] * (0.15 + 1.9 * q) * (0.9 + 0.1 * math.sin(now * 2.6 + f[5]))
            al = min(1.0, f[1] * 5) * 0.95
            col = QColor(f[4])
            g = QRadialGradient(QPointF(x, y), r * 3.2)
            cw = QColor(255, 255, 255); cw.setAlphaF(al)
            cc = QColor(col); cc.setAlphaF(al * 0.9)
            ch = QColor(col); ch.setAlphaF(al * 0.28)
            c0 = QColor(col); c0.setAlphaF(0.0)
            g.setColorAt(0, cw); g.setColorAt(0.16, cc); g.setColorAt(0.38, ch); g.setColorAt(1, c0)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(x, y), r * 3.2, r * 3.2)

    def _paint_amb_eq(self, p, r, kind, lv, now, sk):
        from PySide6.QtGui import QLinearGradient
        n = len(self.amb_bars)
        for i in range(n):                                  # у каждого столбика своё дыхание
            tgt = lv * (0.16 + 0.84 * abs(math.sin(now * (2.9 + i * 0.41) + i * 1.7)))
            cur = self.amb_bars[i]
            self.amb_bars[i] = cur + (tgt - cur) * (0.56 if tgt > cur else 0.24)
        a1 = {"chrome": "#7ff0ff", "lagoon": "#ff8fb1", "aqua": "#ffffff", "memory": "#8fe9ff",
              "maslenitsa": "#f4c95d"}.get(sk, hexc(PINK))
        a2 = {"chrome": "#b28bff", "lagoon": "#5ff3e6", "aqua": "#9fe9ff", "memory": "#5fd2f0",
              "maslenitsa": "#e9a93a"}.get(sk, "#b28bff")
        p.save()
        if kind in ("bars", "mirror", "retro"):
            gap = 4.0
            bw = (r.width() - gap * (n - 1)) / n
            g = QLinearGradient(QPointF(0, r.y()), QPointF(0, r.bottom()))
            if sk == "maslenitsa":
                g.setColorAt(0, QColor("#fff6cf")); g.setColorAt(0.4, QColor("#f8d878")); g.setColorAt(1, QColor("#e9a93a"))
            elif sk == "chrome" or kind == "bars":
                g.setColorAt(0, QColor("#f4f8ff")); g.setColorAt(0.45, QColor("#c3cfe4"))
                g.setColorAt(0.6, QColor("#8a9ab8")); g.setColorAt(1, QColor(a1))
            else:
                g.setColorAt(0, QColor(a1)); g.setColorAt(1, QColor(a2))
            for i, v in enumerate(self.amb_bars):
                x = r.x() + i * (bw + gap)
                if kind == "retro":
                    segs = 8
                    sh = (r.height() - (segs - 1) * 2) / segs
                    on = int(round(v * segs))
                    for k2 in range(on):
                        yy = r.bottom() - (k2 + 1) * sh - k2 * 2
                        col = QColor(a1) if k2 < 5 else (QColor("#ffe9a8") if k2 < 7 else QColor("#ff6f91"))
                        p.setPen(Qt.NoPen)
                        p.setBrush(col)
                        p.drawRoundedRect(QRectF(x, yy, bw, sh), 1.5, 1.5)
                    continue
                h = max(3.0, v * r.height())
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                if kind == "mirror":
                    mid = r.center().y()
                    p.drawRoundedRect(QRectF(x, mid - h / 2, bw, h), bw / 2, bw / 2)
                    ref = QColor(a1); ref.setAlphaF(0.18)
                    p.setBrush(ref)
                    p.drawRoundedRect(QRectF(x, mid + h / 2 + 4, bw, h * 0.35), bw / 2, bw / 2)
                else:
                    p.drawRoundedRect(QRectF(x, r.bottom() - h, bw, h), bw / 2, bw / 2)
        elif kind == "wave":
            path = QPainterPath()
            previous, level = getattr(self, "_wave_state", (now, lv))
            dt = max(0.0, min(0.25, now - previous))
            response = 0.20 if lv > level else 0.42
            level += (lv - level) * (-math.expm1(-dt / response))
            self._wave_state = now, level
            amp = r.height() * (0.06 + 0.38 * level)
            ph = now * 1.45
            steps = 48
            for i in range(steps + 1):
                x = r.x() + r.width() * i / steps
                y = r.center().y() + math.sin(i / steps * math.tau * 1.45 - ph) * amp * math.sin(math.pi * i / steps)
                path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, QColor(a1)); g.setColorAt(0.5, QColor(a2)); g.setColorAt(1, QColor("#ff9be1"))
            gl = QColor(a1); gl.setAlphaF(0.25)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(gl, 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
            p.setPen(QPen(QBrush(g), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        elif kind == "bolt":
            self._paint_running_pulse(p, r, lv, now, a1, a2, bool(self._info().get("playing")))
        p.restore()

    def _paint_running_pulse(self, p, r, level, now, accent, glow, playing=True):
        segments = 22
        track = []
        for i in range(segments + 1):
            u = i / segments
            zigzag = 0.64 * math.sin(i * 2.31 + now * 2.1) + 0.36 * math.cos(i * 3.7 - now * 1.5)
            y = r.center().y()
            if playing:
                y += zigzag * math.sin(math.pi * u) * r.height() * (0.25 + 0.08 * level)
            track.append(QPointF(r.x() + r.width() * u, y))
        path = QPainterPath(track[0])
        for point in track[1:]:
            path.lineTo(point)
        color = QColor(accent)
        color.setAlphaF(0.38)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)

        previous, phase = getattr(self, "_pulse_clock", (now, 0.0))
        elapsed = max(0.0, min(0.1, now - previous))
        phase = (phase + elapsed * (0.55 if playing else 0.14)) % 1.0
        self._pulse_clock = now, phase

        # Искра уходит за край, пока хвост затухает, и появляется с другой стороны.
        tail = 6.0
        head = phase * (segments + tail)
        for i in range(segments):
            distance = head - i
            if not 0 <= distance < tail:
                continue
            endpoint = track[i] + (track[i + 1] - track[i]) * min(1.0, distance)
            fade = (1.0 - distance / tail) ** 1.4
            color = QColor(glow)
            color.setAlphaF(fade * (0.55 + 0.28 * level))
            p.setPen(QPen(color, 3.0, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(track[i], endpoint)

        if head < segments:
            i = int(head)
            point = track[i] + (track[i + 1] - track[i]) * (head - i)
            alpha = min(1.0, head, segments - head)
            radius = 2.5 + 1.8 * level
            g = QRadialGradient(point, radius * 3.0)
            outer = QColor(glow)
            outer.setAlphaF(0.65 * alpha)
            inner = QColor(255, 255, 255)
            inner.setAlphaF(alpha)
            g.setColorAt(0.0, inner)
            g.setColorAt(0.24, inner)
            g.setColorAt(0.44, outer)
            g.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(point, radius * 3.0, radius * 3.0)

    # ---------- рисование ----------
    def _cover_img(self, data, size=84):
        if data is self._cover_src and size == self._cover_size:
            return self._cover
        self._cover_src = data
        self._cover_size = size
        if isinstance(data, QImage):
            img = data
        else:
            img = QImage.fromData(data) if data else QImage()
        self._cover = None if img.isNull() else img.scaled(size, size, Qt.KeepAspectRatioByExpanding,
                                                           Qt.SmoothTransformation)
        return self._cover

    def _now_cover_selection(self, style, variants):
        selected = self.cat.settings.value(f"player_cover/{style}", variants[0]) if self.cat else variants[0]
        return selected if selected in ("", *variants) else variants[0]

    def _now_cover_image(self, style, variant):
        key = (style, variant)
        if key not in self._now_fallbacks:
            base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            img = QImage(os.path.join(base, "assets", f"player-{style}-{variant.lower()}.jpg"))
            self._now_fallbacks[key] = None if img.isNull() else img
        return self._now_fallbacks[key]

    def _ambient_cover_image(self, style, variant):
        key = (style, variant)
        if self._ambient_source[0] != key:
            base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            img = QImage(os.path.join(base, "assets", "player-backgrounds", f"{style}-{variant.lower()}.jpg"))
            self._ambient_source = (key, self._now_cover_image(style, variant) if img.isNull() else img)
        return self._ambient_source[1]

    def _now_cover_fallback(self):
        style = skin.name()
        variants = self.NOW_COVERS.get(style)
        if variants and (variant := self._now_cover_selection(style, variants)):
            return self._now_cover_image(style, variant)
        return None

    def _open_now_cover_menu(self, pos, ambient=False):
        style = skin.name()
        variants = self.NOW_COVERS.get(style)
        if not variants or self.cat is None:
            return False
        selected = self._now_cover_selection(style, variants)
        kind = "ambient_cover" if ambient else "cover"
        items = [("", _tr("Выбрать фон") if ambient else _tr("Обложка"), None, False)]
        for variant in ("", *variants):
            img = self._now_cover_image(style, variant) if variant else None
            if variant and img is None:
                continue
            label = _tr(self.NOW_COVER_NAMES[variant]) if variant else _tr("Фон стиля")
            if img is not None:
                img = img.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            items.append((f"{kind}:{style}:{variant}", label, img if variant else "note", variant == selected))
        self.hide_at = time.time() + 30
        self._popup_player_menu(self.pill.parentWidget().mapFromGlobal(pos), items)
        return True

    @staticmethod
    def _fmt(sec):
        sec = max(0, int(sec))
        return f"{sec // 60}:{sec % 60:02d}"

    def paint_content(self, p):
        if self.amb_k > 0.001 and self.mode != "services":
            if self.amb_k < 0.999:
                p.save()
                p.setOpacity(1.0 - self.amb_k)
                self._paint_player(p)
                p.restore()
            self._paint_ambient(p, self.amb_k)
            return
        self._paint_player(p)

    def _paint_player(self, p):
        from PySide6.QtGui import QRadialGradient
        p.setClipRect(self.card, Qt.IntersectClip)
        if self.mode == "services":
            return
        info = self._info()
        c = self.card
        cpath = QPainterPath()
        cpath.addRoundedRect(c, self._card_radius(), self._card_radius())
        if self._now_wide() and skin.name() == "lagoon":
            glow = QRadialGradient(c.right() - c.width() * 0.15, c.bottom(), c.width() * 0.68)
            glow.setColorAt(0, QColor(111, 42, 114, 132))
            glow.setColorAt(0.57, QColor(79, 35, 101, 88))
            glow.setColorAt(1, QColor(79, 35, 101, 0))
            p.fillPath(cpath, glow)
        self.crv.paint(p, cpath, T.accent, 0.35)
        # обложка (у ТимошаPlay — пластинка с Тимошей)
        cov = self._player_cover_rect()
        now = time.time()
        style = skin.name()
        custom_cover = (self.mode == "system" and style in self.NOW_COVERS
                        and self.cat is not None and self.cat.settings.contains(f"player_cover/{style}"))
        if self.mode == "local" and self.is_tplay():
            if info.get("playing"):
                self._spin = (self._spin + (now - self._spin_t) * 72.0) % 360
            self._spin_t = now
            skin.paint_vinyl(p, cov.center(), cov.width() / 2 + 3, self._spin, self.cat.tp_cat_pixmap() if self.cat else None, T.accent)
        else:
            self._spin_t = now
            for i, a in enumerate((20, 10)):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, a))
                p.drawRoundedRect(cov.translated(0, 2 + i * 2), 18, 18)
            clip = QPainterPath()
            clip.addRoundedRect(cov, 18, 18)
            p.save()
            p.setClipPath(clip)
            img = None if custom_cover else self._cover_img(info.get("cover"), int(cov.width()))
            if img is not None:
                p.drawImage(cov.center() - QPointF(img.width() / 2, img.height() / 2), img)
            elif self.mode == "system" and (fallback := self._now_cover_fallback()) is not None:
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                k_ = max(1.0, p.deviceTransform().m11())
                tw_, th_ = max(1, int(cov.width() * k_)), max(1, int(cov.height() * k_))
                ck = (fallback.cacheKey(), tw_, th_)
                if self.__dict__.get("_cov_small", (None,))[0] != ck:
                    self._cov_small = (ck, fallback.scaled(tw_, th_, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                                       if fallback.width() > tw_ * 1.4 else fallback)
                p.drawImage(cov, self._cov_small[1])
            else:
                g = QRadialGradient(cov.x() + cov.width() * 0.3, cov.y() + cov.height() * 0.3, cov.width() + 6)
                g.setColorAt(0, T.accent_sel); g.setColorAt(0.45, PINK_D); g.setColorAt(1, QColor("#6c5a8e"))
                p.fillRect(cov, g)
                draw_icon(p, "note", QRectF(cov.center().x() - 18, cov.center().y() - 18, 36, 36),
                          QColor(255, 255, 255, 220), 2.2)
            p.restore()
        if self.mode == "system":
            cover_path = QPainterPath()
            cover_path.addRoundedRect(cov, 18, 18)
            self.cover_reveal.paint(p, cover_path, T.accent, 0.85)
        # тексты
        tx = cov.right() + (22 if self._now_wide() else 14)
        tw = c.right() - 18 - tx
        y = cov.y() + 2
        chip = info.get("chip") or ""
        if chip:
            p.setFont(self.f_chip)
            fm = QFontMetrics(self.f_chip)
            chip = fm.elidedText(chip, Qt.ElideRight, int(tw - 30))
            cr = QRectF(tx, y, fm.horizontalAdvance(chip) + 30, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(T.chip_bg)
            p.drawRoundedRect(cr, 10, 10)
            draw_icon(p, "paw" if self.mode == "local" else ("tv" if self._watching() else "note"),
                      QRectF(cr.x() + 8, cr.y() + 4, 12, 12),
                      T.chip_fg, 2.4)
            p.setPen(T.chip_fg)
            p.drawText(cr.adjusted(23, 0, 0, 0), Qt.AlignVCenter, chip)
            y += 26
        else:
            y += 12
        title_font = dfont(18) if style == "maslenitsa" else self.f_title
        p.setFont(title_font)
        ttl = QFontMetrics(title_font).elidedText(info.get("title", ""), Qt.ElideRight, int(tw))
        art = QFontMetrics(self.f_artist).elidedText(info.get("artist", ""), Qt.ElideRight, int(tw))
        p.setPen(INK)
        p.drawText(QRectF(tx, y, tw, 24), Qt.AlignVCenter, ttl)
        p.setFont(self.f_artist)
        p.setPen(T.artist)
        p.drawText(QRectF(tx, y + 24, tw, 20), Qt.AlignVCenter, art)
        # полоска времени (тянется мышкой)
        pos, end = self._src().position()
        bar = self._bar_rect()
        if end > 1:
            frac = self.dragging if self.dragging is not None else max(0.0, min(1.0, pos / end))
            p.setPen(Qt.NoPen)
            p.setBrush(T.track)
            p.drawRoundedRect(bar, 3, 3)
            p.setBrush(PINK)
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(6, bar.width() * frac), 6), 3, 3)
            kx = bar.x() + bar.width() * frac
            r = 7.5 if self.dragging is not None else 6
            p.setBrush(T.knob)
            p.setPen(QPen(PINK_D if self.dragging is not None else PINK, 2.5))
            p.drawEllipse(QPointF(kx, bar.center().y()), r, r)
            p.setPen(T.hint)
            p.setFont(self.f_time)
            shown = frac * end if self.dragging is not None else pos
            p.drawText(QRectF(bar.x(), bar.bottom() + 5, 60, 14), Qt.AlignLeft, self._fmt(shown))
            p.drawText(QRectF(bar.right() - 60, bar.bottom() + 5, 60, 14), Qt.AlignRight, self._fmt(end))
        # нижняя строка
        p.setPen(QPen(T.line, 1))
        if not self._now_wide():
            p.drawLine(QPointF(c.x() + 18, c.y() + 250), QPointF(c.right() - 18, c.y() + 250))
        # шапка плейлиста
        if self.mode == "local" and self.list_h > 20:
            y0 = c.y() + self.BASE - 4
            p.setOpacity(min(1.0, (self.list_h - 20) / 60))
            p.setPen(QPen(T.line, 1))
            p.drawLine(QPointF(c.x() + 18, y0), QPointF(c.right() - 18, y0))
            draw_icon(p, "paw" if self.is_tplay() else "folder", QRectF(c.x() + 20, y0 + 7, 14, 14), MUTED, 2.2)
            p.setFont(self.f_small)
            p.setPen(MUTED)
            n = len(self.local.tracks)
            label = f"{self.local.folder_name()} · {n} {self._tracks_word(n)}"
            p.drawText(QRectF(c.x() + 40, y0 + 4, c.width() - 92, 20), Qt.AlignVCenter,
                       QFontMetrics(self.f_small).elidedText(label, Qt.ElideMiddle, int(c.width() - 92)))
            p.setOpacity(1.0)

    @staticmethod
    def _tracks_word(n):
        if n % 10 == 1 and n % 100 != 11:
            return _tr("трек")
        if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
            return _tr("трека")
        return _tr("треков")


# ===================================================================
# ===================================================================
# «Сервисы»: плитки, выбор, настройки сервиса, подгонка своей картинки
_PIX = {}


def service_pixmap(path):
    """Своя картинка плитки (кеш по времени изменения файла)."""
    if not path or not os.path.exists(path):
        return None
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return None
    hit = _PIX.get(path)
    if hit and hit[0] == mt:
        return hit[1]
    from PySide6.QtGui import QPixmap
    pm = QPixmap(path)
    _PIX[path] = (mt, None if pm.isNull() else pm)
    return _PIX[path][1]


def paint_tile(p, r, svc, image=None):
    """Плитка сервиса: скруглённый квадрат с градиентом и белым значком (или своей картинкой)."""
    from PySide6.QtGui import QLinearGradient
    if svc.get("key") == "tplay":
        paint_tp_icon(p, r, svc.get("tp_icon") or "vinyl")
        return
    if svc.get("key") == "games":                    # 2.25: сервис «Игры»
        import games as _G
        _G.paint_games_icon(p, r, svc.get("g_icon") or "face", svc.get("g_cat") or "smile")
        return
    if svc.get("key") == "notes":                    # 2.26: сервис «Заметки»
        import notes as _N
        _N.paint_notes_icon(p, r, svc.get("n_icon") or "face", svc.get("n_cat") or "smile")
        return
    rad = r.width() * 0.28
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    c1, c2 = (svc.get("grad") or ["#f5aab8", "#d9707e"])[:2]
    g.setColorAt(0, QColor(c1))
    g.setColorAt(1, QColor(c2))
    p.save()
    p.setPen(Qt.NoPen)
    sh = QColor(0, 0, 0, 50 if T.dark else 28)
    p.setBrush(sh)
    p.drawPath(path.translated(0, 3))
    p.setBrush(g)
    p.drawPath(path)
    img = image if image is not None else service_pixmap(svc.get("image"))
    if img is not None:
        p.setClipPath(path)
        if isinstance(img, QImage):
            p.drawImage(r, img)
        else:
            p.drawPixmap(r.toRect(), img)
    else:
        k = r.width() * 0.42
        draw_icon(p, svc.get("icon") or "link", QRectF(r.center().x() - k / 2, r.center().y() - k / 2, k, k),
                  QColor("#fefefe"), 2.2)
    p.restore()



class AmbientFull(QWidget):
    """2.25: фоновый плеер на весь экран — та же картинка, что в маленьком окне (живой фон стиля,
    крупное название, исполнитель, эквалайзер), только растянута на экран. Курсор прячется, если мышь стоит."""
    BASE = QSizeF(600, 360)

    def __init__(self, panel):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.panel = panel
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(380)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        self.fade.finished.connect(self._faded)
        self.closing = False
        self.moved_at = time.time()

    def open(self):
        scr = QGuiApplication.screenAt(self.panel.geometry().center()) or QGuiApplication.primaryScreen()
        self.setGeometry(scr.geometry())
        pill = self.panel.pill
        pill.hide()
        pill.setParent(self, pill.windowFlags())
        self.closing = False
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.moved_at = time.time()
        self.rotation_start = time.monotonic()
        self.timer.start(33 if skin.motion() >= 1 else 50)
        self.fade.stop(); self.fade.setStartValue(0.0); self.fade.setEndValue(1.0); self.fade.start()

    def close_full(self):
        if self.closing or not self.isVisible():
            return
        self.closing = True
        pill = self.panel.pill
        pill.hide()
        pill.setParent(self.panel, pill.windowFlags())
        self.fade.stop(); self.fade.setStartValue(self.windowOpacity()); self.fade.setEndValue(0.0); self.fade.start()

    def _faded(self):
        if self.closing:
            self.timer.stop()
            self.unsetCursor()
            QWidget.hide(self)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Escape, Qt.Key_F11):
            self.close_full()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.close_full()
        e.accept()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.close_full()
        elif e.button() == Qt.RightButton:
            if self.panel.pill.isVisible():
                self.panel.pill.fade()
                return
            cur = getattr(self.panel.cat, "amb_eq", "bars")
            items = [("show", _tr("Показать плеер"), "eye", False)]
            items.extend(self.panel._background_menu_items(True))
            items.append(None)
            if self.panel.cat is not None:
                settings = self.panel.cat.settings
                size = settings.value("player_ambient_eq_size", "small")
                items.append(("", _tr("Размер эквалайзера"), None, False))
                items.extend((f"ambient_size:{key}", _tr(label), "expand", key == size)
                             for key, label in (("small", "Маленький"), ("normal", "Средний"), ("large", "Большой")))
            items.append(("", _tr("ЭКВАЛАЙЗЕР"), None, False))
            items.extend(("eq:" + key, label, None, key == cur) for key, label in AMB_EQ)
            self.panel._popup_player_menu(e.position(), items)

    def mouseMoveEvent(self, e):
        self.moved_at = time.time()
        self.unsetCursor()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(self.rect(), QColor(T.bg) if not skin.styled() else QColor("#05080c"))
        sc = min(W / self.BASE.width(), H / self.BASE.height())
        vw, vh = W / sc, H / sc
        v = QRectF(-26, -26, vw + 52, vh + 52)          # закруглённые углы окна уходят за край экрана
        p.scale(sc, sc)
        path = QPainterPath()
        path.addRect(v)
        if skin.styled():
            p.setPen(Qt.NoPen)
            p.setBrush(CREAM)
            p.drawPath(path)
            particles = self.panel._particles(True)
            skin.card_bg(p, path, v, time.time(), objects=particles, particles=particles)
        pc = self.panel.card
        try:
            self.panel.card = QRectF(0, 0, vw, vh)
            self.panel._paint_ambient(p, 1.0, fullscreen=True)
        finally:
            self.panel.card = pc
        if time.time() - self.moved_at > 2.5 and self.cursor().shape() != Qt.BlankCursor:
            self.setCursor(Qt.BlankCursor)
        p.end()

class TabBar(Glowing, QWidget):
    """Вкладки плеера: «Сейчас играет | Мои треки | Сервисы». Если что-то играет, а открыта другая
    вкладка, у «Сейчас играет» прыгают три розовых столбика."""
    changed = Signal(int)

    def __init__(self, options, index, playing, parent=None):
        super().__init__(parent)
        self.opts, self.index, self.playing = options, index, playing
        self.available_width = None
        self.f, self.fb = font(12), font(12, QFont.DemiBold)
        fm = QFontMetrics(self.fb)
        self.widths = [fm.horizontalAdvance(o) + 22 for o in options]
        self.widths[0] += 14                          # место под мини-эквалайзер
        self.setFixedSize(sum(self.widths) + 6, 30)
        self.setCursor(Qt.PointingHandCursor)
        self._glow_init(70)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.ax = None                                # где сейчас подсветка (плавно едет к выбранной)
        self.aw = 0.0
        self.atimer = QTimer(self)
        self.atimer.timeout.connect(self._slide)

    def _tab_rect(self, i):
        x = 3 + sum(self.widths[:i])
        return x, self.widths[i]

    def _slide(self):
        tx, tw = self._tab_rect(self.index)
        if self.ax is None:
            self.ax, self.aw = float(tx), float(tw)
        self.ax += (tx - self.ax) * 0.24
        self.aw += (tw - self.aw) * 0.24
        if abs(tx - self.ax) < 0.3 and abs(tw - self.aw) < 0.3:
            self.ax, self.aw = float(tx), float(tw)
            self.atimer.stop()
        self.update()

    def showEvent(self, e):
        self.timer.start(70)

    def hideEvent(self, e):
        self.timer.stop()

    def set_index(self, i):
        if i != self.index:
            self.index = i
            if self.isVisible() and self.ax is not None:
                self.atimer.start(16)
            else:
                self.ax = None
        self.update()

    def set_label(self, i, text):
        """Подпись вкладки (вместо «Мои треки» бывает «ТимошаPlay»)."""
        if self.opts[i] == text:
            return
        self.opts = list(self.opts)
        self.opts[i] = text
        width = self.available_width or self.width()
        self.available_width = None
        self.fit_width(width)

    def fit_width(self, width):
        if width == self.available_width:
            return
        self.available_width = width
        for px in range(12, 8, -1):
            self.f, self.fb = font(px), font(px, QFont.DemiBold)
            fm = QFontMetrics(self.fb)
            labels = [fm.horizontalAdvance(o) for o in self.opts]
            padding = min(22, (width - 20 - sum(labels)) // len(labels))
            if padding >= 6 or px == 9:
                self.widths = [w + padding for w in labels]
                self.widths[0] += 14
                break
        self.ax = None
        self.setFixedSize(sum(self.widths) + 6, 30)
        self.update()

    def mouseReleaseEvent(self, e):
        x = e.position().x() - 3
        for i, w in enumerate(self.widths):
            if x < w:
                if i != self.index:
                    self.index = i
                    self.atimer.start(16)
                    self.update()
                    click_sfx()
                    self.changed.emit(i)
                return
            x -= w

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(SOFT)
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 15, 15)
        gp = QPainterPath()
        gp.addRoundedRect(QRectF(0, 0, self.width(), self.height()), 15, 15)
        self.rv.paint(p, gp, T.accent, 0.8)
        x = 3
        eq = self.index != 0 and self.playing()
        if self.ax is None or not self.atimer.isActive():
            tx, tw = self._tab_rect(self.index)
            if self.ax is None or abs(self.ax - tx) > 0.3:
                self.ax, self.aw = float(tx), float(tw)
        pill = QRectF(self.ax, 3, self.aw, self.height() - 6)   # подсветка — как кнопка «плей», плавно едет
        p.setPen(Qt.NoPen)
        for k, a in ((3, 26), (1.5, 46)):
            gl = QColor(PINK); gl.setAlpha(a)
            p.setBrush(gl)
            p.drawRoundedRect(pill.adjusted(-k, -k, k, k), 12 + k, 12 + k)
        p.setBrush(PINK)
        p.drawRoundedRect(pill, 12, 12)
        for i, (o, w) in enumerate(zip(self.opts, self.widths)):
            r = QRectF(x, 3, w, self.height() - 6)
            ov = max(0.0, min(r.right(), pill.right()) - max(r.x(), pill.x())) / max(1.0, w)
            if ov > 0.5:
                p.setPen(T.on_accent)
                p.setFont(self.fb)
            else:
                p.setPen(T.seg_off)
                p.setFont(self.f)
            tr = r
            if i == 0:
                if eq:                                 # мини-эквалайзер
                    t = time.time()
                    p.save()
                    p.setPen(Qt.NoPen)
                    p.setBrush(PINK)
                    for j in range(3):
                        h = 3 + 7 * abs(math.sin(t * (6.5 + j * 2.1) + j * 1.7))
                        p.drawRoundedRect(QRectF(r.x() + 10 + j * 4, r.center().y() + 5 - h, 2.6, h), 1, 1)
                    p.restore()
                tr = r.adjusted(14 if eq else 7, 0, 0 if eq else -7, 0)
            p.drawText(tr, Qt.AlignCenter, o)
            x += w


class ServicesView(QWidget):
    """Сетка плиток: клик — открыть, правый клик — меню, тянуть — поменять местами, «+» — добавить."""
    COLS, TILE, CELL_H = 4, 64, 96
    TOP_PAD = 4  # запас над первым рядом для внешнего контура подсветки

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.hover = -1
        self.press = None              # (индекс, точка нажатия)
        self.drag = None               # индекс плитки, которую тянем
        self.drag_pos = QPointF()
        self.target = -1
        self.f = font(12)
        self.fh = font(12)
        self.setMouseTracking(True)
        self.rvs = {}
        self.hint_open = False
        self.hint_hover = False
        # плавное перетаскивание: плитки «плывут» на новые места, взятая — парит за курсором
        self.cur = {}                  # id сервиса → текущий левый верхний угол плитки
        self.fly = None                # центр взятой плитки (догоняет курсор)
        self.tilt = 0.0
        self.alast = time.time()
        self.atimer = QTimer(self)
        self.atimer.timeout.connect(self._anim_step)

    def _targets(self):
        items = self.items()
        out = {}
        for pos_i, idx in enumerate(self._order()):
            if idx is not None:
                out[items[idx]["id"]] = self._tile_rect(pos_i).topLeft()
        return out

    def _kick(self):
        if not self.atimer.isActive():
            self.alast = time.time()
            self.atimer.start(16)

    def _anim_step(self):
        now = time.time()
        dt = min(0.05, now - self.alast)
        self.alast = now
        k = 1 - math.exp(-dt * 13)
        busy = False
        for sid, tgt in self._targets().items():
            c = self.cur.get(sid)
            if c is None:
                self.cur[sid] = QPointF(tgt)
                continue
            d = tgt - c
            if d.manhattanLength() > 0.4:
                self.cur[sid] = c + d * k
                busy = True
            else:
                self.cur[sid] = QPointF(tgt)
        if self.drag is not None:
            if self.fly is None:
                self.fly = QPointF(self.drag_pos)
            d = self.drag_pos - self.fly
            self.fly = self.fly + d * (1 - math.exp(-dt * 16))
            want = max(-14.0, min(14.0, d.x() * 0.35))      # наклон по ходу движения
            self.tilt += (want - self.tilt) * (1 - math.exp(-dt * 10))
            busy = True
        else:
            self.fly = None
            self.tilt = 0.0
        self.update()
        if not busy:
            self.atimer.stop()

    def _rv(self, i):
        rv = self.rvs.get(i)
        if rv is None:
            rv = self.rvs[i] = Reveal(self, radius=60)
        return rv

    def items(self):
        cat = self.panel.cat
        return list(cat.services) if cat is not None else []

    def cell_w(self):
        return self.width() / self.COLS

    def need_h(self):
        n = len(self.items()) + 1
        rows = (n + self.COLS - 1) // self.COLS
        return int(rows * self.CELL_H + 34 + (22 if getattr(self, "hint_open", False) else 0))

    def _hint_rect(self):
        n = len(self._order())
        y = self.TOP_PAD + ((n + 1 + self.COLS - 1) // self.COLS) * self.CELL_H
        return QRectF(0, y, self.width(), 50 if getattr(self, "hint_open", False) else 28)

    def _cell(self, i):
        cw = self.cell_w()
        return QRectF((i % self.COLS) * cw, self.TOP_PAD + (i // self.COLS) * self.CELL_H, cw, self.CELL_H)

    def _tile_rect(self, i):
        c = self._cell(i)
        return QRectF(c.center().x() - self.TILE / 2, c.y() + 6, self.TILE, self.TILE)

    def _at(self, pos):
        n = len(self.items()) + 1
        for i in range(n):
            if self._cell(i).contains(pos):
                return i
        return -1

    def _order(self):
        """Порядок отрисовки во время перетаскивания: пустой слот на месте target."""
        idx = list(range(len(self.items())))
        if self.drag is None:
            return idx
        idx.remove(self.drag)
        t = max(0, min(len(idx), self.target))
        idx.insert(t, None)
        return idx

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.press is not None and self.drag is None:
            i, p0 = self.press
            if i < len(self.items()) and (pos - p0).manhattanLength() > 6:
                self.drag = i
                self.target = i
                self.fly = QPointF(self._tile_rect(i).center())
        if self.drag is not None:
            self.drag_pos = pos
            t = self._at(pos)
            if t >= 0:
                self.target = min(t, len(self.items()) - 1)
            self._kick()
            return
        hh = self._hint_rect().contains(pos)
        if hh != self.hint_hover:
            self.hint_hover = hh
            self.update()
        h = self._at(pos)
        if h != self.hover:
            if self.hover >= 0:
                self._rv(self.hover).leave()
            self.hover = h
            self.setCursor(Qt.PointingHandCursor if h >= 0 else Qt.ArrowCursor)
            self.update()
        if h >= 0:
            self._rv(h).move(pos)

    def leaveEvent(self, e):
        if self.hover >= 0:
            self._rv(self.hover).leave()
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            i = self._at(e.position())
            if i >= 0:
                self.press = (i, e.position())
        e.accept()

    def mouseReleaseEvent(self, e):
        cat = self.panel.cat
        items = self.items()
        if e.button() == Qt.RightButton:
            i = self._at(e.position())
            if 0 <= i < len(items):
                self._menu(items[i], e.globalPosition().toPoint())
            return
        if self.drag is not None:
            sid = items[self.drag]["id"]
            if self.fly is not None:                   # опускается на место из того места, где парила
                self.cur[sid] = QPointF(self.fly.x() - self.TILE / 2, self.fly.y() - self.TILE / 2)
            cat.move_service(sid, self.target)
            self.drag = None
            self.press = None
            self.target = -1
            self._kick()
            return
        if self.press is None and self._hint_rect().contains(e.position()):
            self.hint_open = not self.hint_open          # раскрыть / свернуть подсказку
            click_sfx()
            self.panel._apply_height()
            self.update()
            return
        if self.press is not None:
            i = self.press[0]
            self.press = None
            if i == len(items):
                self.panel.hide()
                cat.open_service_picker()
            elif 0 <= i < len(items):
                self.panel.hide()
                cat.open_service(items[i]["id"])

    def _menu(self, svc, gpos):
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        m.setStyleSheet(MENU_CSS())
        cat = self.panel.cat
        a_set = m.addAction(_tr("Настройки сервиса"))
        a_rm = m.addAction(_tr("Убрать"))
        act = m.exec(gpos)
        m.deleteLater()                            # 2.24.1: меню не копится после каждого правого клика
        cat = self.panel.cat
        if act == a_set:
            self.panel.hide()
            cat.open_service_settings(svc["id"])
        elif act == a_rm:
            cat.remove_service(svc["id"])
            self.panel.refresh_services()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        items = self.items()
        order = self._order()
        if not self.atimer.isActive():             # раскладка поменялась (добавили, убрали) — плывём
            for sid, tgt in self._targets().items():
                cp = self.cur.get(sid)
                if cp is not None and (cp - tgt).manhattanLength() > 0.5:
                    self._kick()
                    break
        slot = 0
        for pos_i, idx in enumerate(order):
            tr = self._tile_rect(pos_i)
            c = self._cell(pos_i)
            if idx is None:                            # пустой слот, куда упадёт плитка
                p.setPen(QPen(QColor(231, 161, 165, 120), 1.5, Qt.DashLine))
                p.setBrush(QColor(231, 161, 165, 20))
                p.drawRoundedRect(tr, 18, 18)
                continue
            svc = items[idx]
            cpos = self.cur.get(svc["id"])
            if cpos is not None:                       # плитка плывёт к своему месту
                tr = QRectF(cpos.x(), cpos.y(), self.TILE, self.TILE)
                c = QRectF(tr.center().x() - c.width() / 2, c.y() + (tr.y() - self._tile_rect(pos_i).y()), c.width(), c.height())
            else:
                self.cur[svc["id"]] = QPointF(tr.topLeft())
            hv = self._rv(pos_i).a if self.drag is None else 0.0
            if hv > 0.01:                              # плавно приподнимается и светится
                k = 2.5 * hv
                tr = tr.adjusted(-k, -k * 1.4, k, k * 0.6)
                gl = QColor(PINK); gl.setAlphaF(0.30 * hv)
                p.setPen(Qt.NoPen)
                p.setBrush(gl)
                p.drawRoundedRect(tr.adjusted(-4, -4, 4, 4), tr.width() * 0.3, tr.width() * 0.3)
            paint_tile(p, tr, svc)
            if hv > 0.01:
                tpth = QPainterPath()
                tpth.addRoundedRect(tr, tr.width() * 0.28, tr.width() * 0.28)
                self._rv(pos_i).paint(p, tpth, T.accent, 1.0, ("#ffffff", "#ffffff"))
            if svc.get("mode") == "app":
                b = QRectF(tr.right() - 16, tr.bottom() - 16, 22, 22)
                p.setPen(Qt.NoPen)
                p.setBrush(CREAM)
                p.drawEllipse(b)
                draw_icon(p, "win", b.adjusted(5, 5, -5, -5), MUTED, 2.0)
            p.setFont(self.f)
            p.setPen(T.text)
            p.drawText(QRectF(c.x() + 2, tr.bottom() + 6, c.width() - 4, 18), Qt.AlignHCenter | Qt.AlignVCenter,
                       QFontMetrics(self.f).elidedText(svc.get("name", ""), Qt.ElideRight, int(c.width() - 6)))
            slot += 1
        # плитка «+»
        n = len(order)
        tr = self._tile_rect(n)
        c = self._cell(n)
        hov = self.hover == n and self.drag is None
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(tr.topLeft(), tr.bottomRight())
        a1, a2 = (86, 56) if hov else (52, 32)
        g.setColorAt(0, QColor(231, 161, 165, a1))
        g.setColorAt(1, QColor(178, 161, 223, a2))
        p.setBrush(g)
        p.setPen(QPen(QColor(231, 161, 165, 230 if hov else 140), 1.5, Qt.DashLine))
        p.drawRoundedRect(tr, 18, 18)
        draw_icon(p, "plus", QRectF(tr.center().x() - 12, tr.center().y() - 12, 24, 24), PINK, 2.4)
        p.setFont(self.f)
        p.setPen(T.text)
        p.drawText(QRectF(c.x(), tr.bottom() + 6, c.width(), 18), Qt.AlignCenter, _tr("Добавить"))
        # подсказка: не влезла — по клику подсвечивается и раскрывается целиком
        p.setFont(self.fh)
        hint = (_tr("правый клик — настройки · перетащи, чтобы поменять местами") if items
                else _tr("Добавь свои сервисы — открою их одним кликом 🐾"))
        hr = self._hint_rect()
        fm = QFontMetrics(self.fh)
        fits = fm.horizontalAdvance(hint) <= self.width() - 8
        if getattr(self, "hint_open", False):
            bg = QColor(T.accent_soft)
            p.setPen(QPen(QColor(PINK), 1))
            p.setBrush(bg)
            p.drawRoundedRect(hr.adjusted(2, 3, -2, -3), 12, 12)
            p.setPen(INK)
            p.drawText(hr.adjusted(12, 4, -12, -4), Qt.AlignCenter | Qt.TextWordWrap, hint)
        else:
            if not fits and self.hint_hover:
                hb = QColor(PINK); hb.setAlphaF(0.14)
                p.setPen(Qt.NoPen)
                p.setBrush(hb)
                p.drawRoundedRect(hr.adjusted(2, 2, -2, -2), 10, 10)
            p.setPen(PINK_D if (not fits and self.hint_hover) else T.hint)
            p.drawText(hr, Qt.AlignCenter, fm.elidedText(hint, Qt.ElideRight, self.width() - 8))
        # плитка, которую тянем
        if self.drag is not None:
            svc = items[self.drag]
            fp = self.fly if self.fly is not None else self.drag_pos
            bob = 2.0 * math.sin(time.time() * 5.0)          # чуть покачивается в воздухе
            p.save()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 45))
            p.drawEllipse(QPointF(fp.x() + 4, fp.y() + self.TILE * 0.62), self.TILE * 0.42, self.TILE * 0.12)
            p.translate(fp.x(), fp.y() + bob)
            p.rotate(-4 + self.tilt)
            p.scale(1.12, 1.12)
            p.setOpacity(0.96)
            paint_tile(p, QRectF(-self.TILE / 2, -self.TILE / 2, self.TILE, self.TILE), svc)
            p.restore()


def MENU_CSS():
    return (f"QMenu{{background:{hexc(T.bg)};border:1px solid {hexc(T.edge)};border-radius:12px;padding:6px;}}"
            f"QMenu::item{{color:{hexc(T.text)};padding:7px 16px;border-radius:8px;}}"
            f"QMenu::item:selected{{background:{hexc(T.accent_soft)};color:{hexc(T.accent_d)};}}")


class SvcRow(Glowing, QWidget):
    """Строка в «Добавить сервис»: плитка, название, адрес, кружок-галочка."""
    clicked = Signal()

    def __init__(self, svc, sub, on, parent=None):
        super().__init__(parent)
        self.svc, self.sub, self.on = svc, sub, on
        self.hover = False
        self.setFixedHeight(48)
        self.setCursor(Qt.PointingHandCursor)
        self.f1, self.f2 = font(13, QFont.DemiBold), font(11)
        self._glow_init(120)

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()
        self._glow_off()

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0, 2, 0, -2)
        if self.hover:
            p.setPen(Qt.NoPen)
            p.setBrush(T.soft2)
            p.drawRoundedRect(r, 12, 12)
        gp = QPainterPath()
        gp.addRoundedRect(r, 12, 12)
        self.rv.paint(p, gp, T.accent, 0.6)
        paint_tile(p, QRectF(r.x() + 8, r.center().y() - 17, 34, 34), self.svc)
        p.setFont(self.f1)
        p.setPen(INK)
        p.drawText(QRectF(r.x() + 54, r.y() + 4, r.width() - 100, 20), Qt.AlignVCenter, self.svc["name"])
        p.setFont(self.f2)
        p.setPen(MUTED)
        p.drawText(QRectF(r.x() + 54, r.y() + 23, r.width() - 100, 16), Qt.AlignVCenter, self.sub)
        c = QPointF(r.right() - 22, r.center().y())
        if self.on:
            p.setPen(Qt.NoPen)
            p.setBrush(PINK)
            p.drawEllipse(c, 11, 11)
            draw_icon(p, "check", QRectF(c.x() - 7, c.y() - 7, 14, 14), T.on_accent, 2.4)
        elif self.svc.get("key") != "custom":
            p.setPen(QPen(T.neutral_edge_h, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 11, 11)
        else:
            draw_icon(p, "fwd", QRectF(c.x() - 7, c.y() - 7, 14, 14), T.hint, 2.4)


class ServicePicker(Card):
    """Окно «Добавить сервис»: категории, галочки у добавленных, внизу «Своя ссылка»."""
    CW = 440

    def __init__(self, cat):
        super().__init__(self.CW, 500, popup=False)
        self.cat = cat
        self.f_title = font(19, QFont.Bold)
        import services as S
        self.S = S
        self.RESERVED_CARD_H = max(self._category_height(key) for key, _ in S.CATEGORIES)
        self.b_close = IconButton("close", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.done)
        self.cats = Segmented([n for _, n in S.CATEGORIES], 0, self)
        self.cats.changed.connect(lambda i: self._fill())
        self.rows = []
        self.ok = PillButton(_tr("Готово"), "check", parent=self, primary=True)
        self.ok.clicked.connect(self.done)
        self._rows_anim = None

    def done(self):
        self.float_out()
        QTimer.singleShot(240, lambda: self.cat.music.open_over(self.cat, mode="services"))

    def open_over(self, cat):
        self._fill()
        pos, self.arrow = self.anchored_position(cat)
        self._tail_snap(cat, pos)
        self.float_in(pos)

    def _category_height(self, key):
        extra_rows = 1 if key == "music" else 2 if key == "games" else 0
        rows = sum(item[2] == key for item in self.S.CATALOG.values())
        return 232 + 48 * (rows + extra_rows)

    def _show_category_rows(self):
        for widget in (*self.rows, self.ok):
            widget.show()

    def _fill(self):
        S = self.S
        key = S.CATEGORIES[self.cats.index][0]
        for r in self.rows:
            r.hide()
            r.deleteLater()
        self.rows = []
        have = {s.get("key") for s in self.cat.services}
        keys = [k for k, v in S.CATALOG.items() if v[2] == key]
        h = self._category_height(key)
        smooth_card_h(self, self.CW, h)                 # 2.24: смена раздела — плавно, как в других окнах
        anim = self.__dict__.get("_ch_anim")
        moving = anim is not None and anim.state() == QAbstractAnimation.Running
        if moving and self._rows_anim is None:
            self._rows_anim = anim
            anim.finished.connect(self._show_category_rows)
        c = QRectF(12, self.card.y(), self.CW, h)
        self.b_close.move(int(c.right() - 42), int(c.y() + 15))
        self.cats.move(int(c.x() + 18), int(c.y() + 62))
        y = c.y() + 104
        if key == "games":                               # 2.25: сервис «Игры»
            gs = {"key": "games", "name": _tr("Игры"), "icon": "play", "grad": ["#a8d8f0", "#b07be0"], "g_icon": "face", "g_cat": "smile"}
            row = SvcRow(gs, _tr("крестики-нолики, шашки, морской бой, мышка — с Тимошей"), "games" in have, self)
            row.setGeometry(int(c.x() + 12), int(y), int(c.width() - 24), 48)
            row.clicked.connect(lambda: self._toggle("games"))
            row.setVisible(not moving)
            self.rows.append(row)
            y += 48
            ns = {"key": "notes", "name": _tr("Заметки"), "icon": "notepad", "grad": ["#ffe7a0", "#ffb36b"],
                  "n_icon": "face", "n_cat": "smile"}               # 2.26: «Заметки» — тоже от Тимоши
            row = SvcRow(ns, _tr("заметки и списки с галочками — сохраняются на компьютере"), "notes" in have, self)
            row.setGeometry(int(c.x() + 12), int(y), int(c.width() - 24), 48)
            row.clicked.connect(lambda: self._toggle("notes"))
            row.setVisible(not moving)
            self.rows.append(row)
            y += 48
        if key == "music":                               # 2.24: ТимошаPlay — только в разделе «Музыка»
            tp = {"key": "tplay", "name": "ТимошаPlay", "icon": "note", "grad": ["#ffd1d6", "#7b4bd6"], "tp_icon": "vinyl"}
            row = SvcRow(tp, _tr("авторский плейлист — играет прямо в Тимоше"), "tplay" in have, self)
            row.setGeometry(int(c.x() + 12), int(y), int(c.width() - 24), 48)
            row.clicked.connect(lambda: self._toggle("tplay"))
            row.setVisible(not moving)
            self.rows.append(row)
            y += 48
        for k in keys:
            name, url, _, icon, c1, c2 = S.CATALOG[k]
            svc = {"key": k, "name": name, "icon": icon, "grad": [c1, c2]}
            sub = url + (_tr(" · есть приложение") if S.has_app(k) else "")
            row = SvcRow(svc, sub, k in have, self)
            row.setGeometry(int(c.x() + 12), int(y), int(c.width() - 24), 48)
            row.clicked.connect(lambda k=k: self._toggle(k))
            row.setVisible(not moving)
            self.rows.append(row)
            y += 48
        own = SvcRow({"key": "custom", "name": _tr("Своя ссылка"), "icon": "link", "grad": ["#cfc6c0", "#9d948f"]},
                     _tr("любой сайт: название и адрес"), False, self)
        own.setGeometry(int(c.x() + 12), int(y), int(c.width() - 24), 48)
        own.clicked.connect(self._custom)
        own.setVisible(not moving)
        self.rows.append(own)
        self.ok.setGeometry(int(c.x() + 18), int(y + 60), int(c.width() - 36), 42)
        self.ok.setVisible(not moving)
        self.update()

    def _toggle(self, key):
        found = next((s for s in self.cat.services if s.get("key") == key), None)
        if found:
            self.cat.remove_service(found["id"])
        else:
            self.cat.add_service(key)
        self._fill()

    def _custom(self):
        self.hide()
        self.cat.open_service_settings(None)

    def paint_content(self, p):
        c = self.card
        p.setFont(self.f_title)
        p.setPen(INK)
        p.drawText(QRectF(c.x() + 22, c.y() + 16, 300, 32), Qt.AlignVCenter, _tr("Добавить сервис"))


class IconPick(Glowing, QWidget):
    """Сетка значков для плитки."""
    changed = Signal(str)

    def __init__(self, icons, parent=None):
        super().__init__(parent)
        self._glow_init(70)                       # 2.24: подсветка за курсором, как везде
        self.icons, self.cur = icons, ""
        self.cols = 6
        rows = (len(icons) + self.cols - 1) // self.cols
        self.setFixedHeight(rows * 46)
        self.setCursor(Qt.PointingHandCursor)

    def set(self, ic):
        self.cur = ic
        self.update()

    def _rect(self, i):
        w = self.width() / self.cols
        return QRectF((i % self.cols) * w + 3, (i // self.cols) * 46 + 3, w - 6, 40)

    def mouseReleaseEvent(self, e):
        for i, n in enumerate(self.icons):
            if self._rect(i).contains(e.position()):
                self.cur = n
                self.update()
                self.changed.emit(n)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i, n in enumerate(self.icons):
            r = self._rect(i)
            on = n == self.cur
            p.setPen(QPen(PINK, 1.5) if on else Qt.NoPen)
            p.setBrush(T.accent_soft if on else T.soft2)
            p.drawRoundedRect(r, 12, 12)
            draw_icon(p, n, QRectF(r.center().x() - 9, r.center().y() - 9, 18, 18), PINK_D if on else T.icon, 2.1)
        gp = QPainterPath()
        for i in range(len(self.icons)):
            gp.addRoundedRect(self._rect(i), 12, 12)
        self.rv.paint(p, gp, T.accent, 0.5)


class GradPick(Glowing, QWidget):
    changed = Signal(int)
    COLS = 7

    def __init__(self, grads, parent=None):
        super().__init__(parent)
        self._glow_init(60)
        self.grads, self.cur = grads, -1
        rows = (len(grads) + self.COLS - 1) // self.COLS
        self.setFixedSize(min(len(grads), self.COLS) * 40, rows * 40 - 2)
        self.setCursor(Qt.PointingHandCursor)

    def set(self, i):
        self.cur = i
        self.update()

    def _cell(self, i):
        return QRectF((i % self.COLS) * 40 + 4, (i // self.COLS) * 40 + 4, 30, 30)

    def mouseReleaseEvent(self, e):
        for i in range(len(self.grads)):
            if self._cell(i).adjusted(-4, -4, 4, 4).contains(e.position()):
                self.cur = i
                self.update()
                self.changed.emit(i)
                return

    def paintEvent(self, _):
        from PySide6.QtGui import QLinearGradient
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        gp = QPainterPath()
        for i, (a, b) in enumerate(self.grads):
            r = self._cell(i)
            gp.addRoundedRect(r.adjusted(-3, -3, 3, 3), 12, 12)
            if i == self.cur:
                p.setPen(QPen(PINK, 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(r.adjusted(-3, -3, 3, 3), 12, 12)
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor(a))
            g.setColorAt(1, QColor(b))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(r, 10, 10)
        self.rv.paint(p, gp, T.accent, 0.5)


class TilePreview(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.svc = {}
        self.image = None
        self.sub = ""
        self.setFixedHeight(84)
        self.f1, self.f2 = font(16, QFont.Bold), font(12)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        paint_tile(p, QRectF(4, 4, 72, 72), self.svc, self.image)
        p.setFont(self.f1)
        p.setPen(INK)
        p.drawText(QRectF(92, 16, self.width() - 96, 24), Qt.AlignVCenter,
                   QFontMetrics(self.f1).elidedText(self.svc.get("name") or _tr("Без названия"), Qt.ElideRight, self.width() - 100))
        p.setFont(self.f2)
        p.setPen(MUTED)
        p.drawText(QRectF(92, 42, self.width() - 96, 20), Qt.AlignVCenter, self.sub)


class ServiceSettings(Card):
    """Настройки сервиса: название, адрес, картинка (значок или своя), фон, как открывать."""
    CW = 440

    def __init__(self, cat):
        super().__init__(self.CW, 600, popup=False)
        from PySide6.QtWidgets import QScrollArea
        import services as S
        self.S = S
        self.cat = cat
        self.svc = None
        self.is_new = False
        self.f_title = font(19, QFont.Bold)
        self.b_close = IconButton("close", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.float_out)
        self.b_back = IconButton("back", 28, self, bg=SOFT, fg=T.icon, icon_size=14, stroke=2.4)   # 2.24: назад
        self.b_back.clicked.connect(self._back)
        self.scroll = SmoothScroll(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        themed(self.scroll, lambda: "QScrollArea{background:transparent;border:none;}" + SCROLL_CSS())
        body = QWidget()
        body.setStyleSheet("background:transparent;")
        v = QVBoxLayout(body)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.prev = TilePreview()
        v.addWidget(self.prev)
        v.addSpacing(6)
        v.addWidget(small_label(_tr("Название"), 12, "hint"))
        self.e_name = QLineEdit()
        self.e_url = QLineEdit()
        for e in (self.e_name, self.e_url):
            e.setFixedHeight(38)
            e.setFont(font(13))
            themed(e, _field_css)
        self.e_name.textEdited.connect(self._name)
        self.e_url.textEdited.connect(self._url)
        self.e_name.textChanged.connect(self._check)
        self.e_url.textChanged.connect(self._check)
        self.e_name.setPlaceholderText(_tr("Например: Мой плейлист"))
        self.e_url.setPlaceholderText(_tr("Вставь ссылку"))
        v.addSpacing(4)
        v.addWidget(self.e_name)
        v.addSpacing(10)
        v.addWidget(small_label(_tr("Адрес"), 12, "hint"))
        v.addSpacing(4)
        v.addWidget(self.e_url)
        v.addSpacing(12)
        v.addWidget(small_label(_tr("Картинка"), 12, "hint"))
        v.addSpacing(4)
        self.icons = IconPick(S.ICON_CHOICES)
        self.icons.changed.connect(self._icon)
        v.addWidget(self.icons)
        row = QHBoxLayout()
        row.setSpacing(8)
        b_img = PillButton(_tr("Своя картинка…"), "upload")
        b_img.setFixedHeight(34)
        b_img.clicked.connect(self._pick_image)
        self.b_fit = PillButton(_tr("Подогнать"), "edit")
        self.b_fit.setFixedHeight(34)
        self.b_fit.clicked.connect(lambda: self._crop(self.svc.get("src") or self.svc.get("image")))
        b_reset = PillButton(_tr("Как было"), "refresh")
        b_reset.setFixedHeight(34)
        b_reset.clicked.connect(self._reset)
        row.addWidget(b_img, 4)
        row.addWidget(self.b_fit, 3)
        row.addWidget(b_reset, 3)
        v.addSpacing(6)
        v.addLayout(row)
        v.addSpacing(12)
        v.addWidget(small_label(_tr("Фон"), 12, "hint"))
        v.addSpacing(2)
        self.grads = GradPick(S.GRADIENTS)
        self.grads.changed.connect(self._grad)
        v.addWidget(self.grads)
        self.mode = Segmented([_tr("в браузере"), _tr("в приложении")], 0)
        self.mode.changed.connect(self._mode)
        self.mode_row = Row(_tr("Открывать"), self.mode, hint=" ")
        v.addSpacing(6)
        v.addWidget(self.mode_row)
        v.addSpacing(8)
        self.save = PillButton(_tr("Сохранить"), "check", primary=True)
        self.save.clicked.connect(self._save)
        v.addWidget(self.save)
        v.addSpacing(10)
        self.remove = PillButton(_tr("Убрать сервис"), "trash", danger=True)
        self.remove.clicked.connect(self._remove)
        v.addWidget(self.remove)
        v.addStretch(1)
        self.body = body
        self.scroll.setWidget(body)
        self.scroll.viewport().setStyleSheet("background:transparent;")

    def edit(self, svc, is_new=False):
        self.svc = dict(svc)
        self.is_new = is_new
        self.prev.image = None
        self.e_name.setText(self.svc.get("name", ""))
        self.e_url.setText(self.svc.get("url", ""))
        self.icons.set("" if self.svc.get("image") else self.svc.get("icon", ""))
        grads = [list(g) for g in self.S.GRADIENTS]
        self.grads.set(grads.index(list(self.svc.get("grad", []))) if list(self.svc.get("grad", [])) in grads else -1)
        key = self.svc.get("key")
        app = self.S.find_app(key) if self.S.has_app(key) else None
        self.mode.disabled = set() if app else {1}
        self.mode.set_index(1 if (self.svc.get("mode") == "app" and app) else 0)
        hint = (_tr("приложение найдено на компьютере") if app else
                _tr("приложение не найдено — только браузер") if self.S.has_app(key) else _tr("у этого сервиса нет приложения"))
        self.mode_row.hint_lab.setText(hint)
        self.save.label = _tr("Добавить") if is_new else _tr("Сохранить")
        self.remove.setVisible(not is_new)
        self._preview()
        self._check()
        h = min(self._max_h(), 64 + self.body.layout().totalSizeHint().height() + 14)

        def place():
            c = self.card
            self.b_close.move(int(c.right() - 42), int(c.y() + 15))
            self.b_back.move(int(c.x() + 16), int(c.y() + 18))
            self.scroll.setGeometry(int(c.x() + 22), int(c.y() + 62), int(c.width() - 36), int(c.height() - 72))
        smooth_card_h(self, self.CW, h, step=place)

    def _max_h(self):
        scr = QGuiApplication.primaryScreen()
        return max(420, min(760, scr.availableGeometry().height() - 120))

    def _preview(self):
        self.prev.svc = self.svc
        self.prev.sub = (_tr("своя картинка") if self.svc.get("image") else
                         _tr("заполни название и адрес") if not (self.svc.get("name") and self.svc.get("url")) else
                         _tr("так плитка выглядит сейчас"))
        self.prev.update()
        self.b_fit.setVisible(bool(self.svc.get("src") or self.svc.get("image")))

    def _name(self, t):
        self.svc["name"] = t
        self._preview()

    def _url(self, t):
        self.svc["url"] = t
        self._preview()

    def _icon(self, n):
        self.svc["icon"] = n
        self.svc["image"] = ""
        self._preview()

    def _grad(self, i):
        self.svc["grad"] = list(self.S.GRADIENTS[i])
        self._preview()

    def _mode(self, i):
        self.svc["mode"] = "app" if i == 1 else "web"

    def _reset(self):
        """«Как было»: значок, фон, своя картинка, название и адрес — как в каталоге (у своей ссылки — пусто)."""
        icon, grad = self.S.defaults(self.svc)
        key = self.svc.get("key")
        name, url = (self.S.CATALOG[key][0], self.S.CATALOG[key][1]) if key in self.S.CATALOG else ("", "")
        self.svc.update(icon=icon, grad=grad, image="", src="", name=name, url=url)
        self.svc.pop("_img", None)
        self.prev.image = None
        self.e_name.setText(name)
        self.e_url.setText(url)
        self.icons.set(icon)
        grads = [list(g) for g in self.S.GRADIENTS]
        self.grads.set(grads.index(grad) if grad in grads else -1)
        self._preview()
        self._check()

    def _check(self, *_):
        """«Сохранить» — только когда есть адрес и название."""
        self.save.dim = not (self.e_name.text().strip() and self.e_url.text().strip())
        self.save.update()

    def _pick_image(self):
        from PySide6.QtCore import QStandardPaths
        start = QStandardPaths.writableLocation(QStandardPaths.PicturesLocation) or os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, _tr("Картинка для плитки"), start,
                                              _tr("Картинки (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"))
        if path:
            self._crop(path)

    def _crop(self, path):
        if not path:
            return
        self.cat.cropper.start(path, self.svc, self._cropped, self)

    def _cropped(self, img, src):
        """Подогнанная картинка (QImage 256×256) — пока только в превью; файл пишем при «Сохранить»."""
        self.svc["_img"] = img
        self.svc["src"] = src
        self.svc["image"] = "pending"
        self.icons.set("")
        self.prev.image = img
        self._preview()
        self.prev.image = img
        self.prev.update()

    def _save(self):
        if self.save.dim:
            return
        s = self.svc
        s["name"] = self.e_name.text().strip() or s.get("name") or _tr("Ссылка")
        s["url"] = self.e_url.text().strip()
        img = s.pop("_img", None)
        own = os.path.join(self.S.image_dir(), s["id"] + ".png")
        if img is None and not s.get("image") and os.path.exists(own):      # «Как было» — своя картинка больше не нужна
            try:
                os.remove(own)
            except OSError:
                pass
        if img is not None:
            path = os.path.join(self.S.image_dir(), s["id"] + ".png")
            img.save(path, "PNG")
            s["image"] = path
        elif s.get("image") == "pending":
            s["image"] = ""
        self.prev.image = None
        if self.is_new:
            self.cat.services.append(s)
            self.cat.save_services()
        else:
            self.cat.update_service(s)
        self.float_out()
        QTimer.singleShot(240, lambda: self.cat.music.open_over(self.cat, mode="services"))

    def _back(self):
        """Назад: новая ссылка — к списку «Добавить сервис», иначе — к плееру со вкладкой «Сервисы»."""
        new = self.is_new
        self.float_out()
        if new:
            QTimer.singleShot(240, lambda: self.cat.svc_picker.open_over(self.cat))
        else:
            QTimer.singleShot(240, lambda: self.cat.music.open_over(self.cat, mode="services"))

    def _remove(self):
        self.cat.remove_service(self.svc["id"])
        self.float_out()
        QTimer.singleShot(240, lambda: self.cat.music.open_over(self.cat, mode="services"))

    def hideEvent(self, e):
        super().hideEvent(e)
        self.prev.image = None

    def paint_content(self, p):
        c = self.card
        p.setFont(self.f_title)
        p.setPen(INK)
        p.drawText(QRectF(c.x() + 54, c.y() + 16, 300, 32), Qt.AlignVCenter,
                   _tr("Своя ссылка") if (self.is_new and self.svc and self.svc.get("key") == "custom") else _tr("Настройки сервиса"))


class CropView(QWidget):
    """Подгонка картинки: рамка в форме плитки; тянуть — сдвинуть, колёсико — приблизить к курсору,
    двойной клик — как было."""
    changed = Signal()
    F = 240                      # размер рамки

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(300, 300)
        self.img = QImage()
        self.s = 1.0
        self.o = QPointF()        # левый верхний угол картинки в координатах виджета
        self.drag = None
        self.setCursor(Qt.OpenHandCursor)

    def frame(self):
        d = (self.width() - self.F) / 2
        return QRectF(d, d, self.F, self.F)

    def set_image(self, img):
        if img.width() > 2000 or img.height() > 2000:          # огромные фото — сначала уменьшаем
            img = img.scaled(2000, 2000, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.img = img
        self.cover()

    def _place(self, s):
        f = self.frame()
        self.s = s
        self.o = QPointF(f.center().x() - self.img.width() * s / 2, f.center().y() - self.img.height() * s / 2)
        self.changed.emit()
        self.update()

    def s_cover(self):
        return max(self.F / max(1, self.img.width()), self.F / max(1, self.img.height()))

    def s_contain(self):
        return min(self.F / max(1, self.img.width()), self.F / max(1, self.img.height()))

    def cover(self):
        self._place(self.s_cover())

    def contain(self):
        self._place(self.s_contain())

    def zoom_to(self, s, at=None):
        s = max(self.s_contain() * 0.6, min(self.s_cover() * 8, s))
        at = at or self.frame().center()
        k = s / self.s
        self.o = QPointF(at.x() - (at.x() - self.o.x()) * k, at.y() - (at.y() - self.o.y()) * k)
        self.s = s
        self.changed.emit()
        self.update()

    def wheelEvent(self, e):
        self.zoom_to(self.s * (1.12 ** (e.angleDelta().y() / 120)), e.position())

    def mousePressEvent(self, e):
        self.drag = (e.position(), QPointF(self.o))
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.drag:
            p0, o0 = self.drag
            self.o = o0 + (e.position() - p0)
            self.changed.emit()
            self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.cover()

    def result(self, size=256):
        """Квадрат size×size из того, что внутри рамки (прозрачные края остаются прозрачными)."""
        out = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        out.fill(Qt.transparent)
        if self.img.isNull():
            return out
        p = QPainter(out)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        f = self.frame()
        k = size / self.F
        p.scale(k, k)
        p.translate(-f.x(), -f.y())
        p.drawImage(QRectF(self.o.x(), self.o.y(), self.img.width() * self.s, self.img.height() * self.s), self.img)
        p.end()
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.setBrush(T.soft2)
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        if not self.img.isNull():
            p.drawImage(QRectF(self.o.x(), self.o.y(), self.img.width() * self.s, self.img.height() * self.s), self.img)
        f = self.frame()
        hole = QPainterPath()
        hole.addRoundedRect(f, self.F * 0.28, self.F * 0.28)
        outside = QPainterPath()
        outside.addRoundedRect(QRectF(self.rect()), 18, 18)
        p.setBrush(QColor(0, 0, 0, 140 if T.dark else 110))
        p.drawPath(outside.subtracted(hole))
        p.setPen(QPen(QColor(255, 255, 255, 200), 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawPath(hole)


class CropDialog(Card):
    """«Подогнать картинку»: рамка-плитка, ползунок приближения, «Вписать целиком», живое превью."""
    CW = 440

    def __init__(self, cat):
        super().__init__(self.CW, 520, popup=False)
        self.cat = cat
        self.svc, self.cb, self.src = {}, None, ""
        self.f_title = font(19, QFont.Bold)
        self.b_close = IconButton("close", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.float_out)
        self.view = CropView(self)
        self.view.changed.connect(self._changed)
        self.zoom = QSlider(Qt.Horizontal, self)
        self.zoom.setRange(0, 1000)
        themed(self.zoom, SLIDER_CSS)
        self.zoom.valueChanged.connect(self._slide)
        self.prev = TilePreview(self)
        self.b_fit = PillButton(_tr("Вписать целиком"), "win", parent=self)
        self.b_fit.clicked.connect(self.view.contain)
        self.b_ok = PillButton(_tr("Готово"), "check", parent=self, primary=True)
        self.b_ok.clicked.connect(self._ok)
        self.b_cancel = PillButton(_tr("Отмена"), "close", parent=self)
        self.b_cancel.clicked.connect(self.float_out)
        h = 64 + 300 + 12 + 30 + 10 + 84 + 10 + 40 + 10 + 40 + 16
        self.card = QRectF(12, 8, self.CW, h)
        self.setFixedSize(self.CW + 24, h + 24 + self.ARROW)
        c = self.card
        self.b_close.move(int(c.right() - 42), int(c.y() + 15))
        self.view.move(int(c.center().x() - 150), int(c.y() + 62))
        y = c.y() + 62 + 300 + 12
        self.zoom.setGeometry(int(c.x() + 60), int(y + 5), int(c.width() - 120), 20)
        y += 40
        self.prev.setGeometry(int(c.x() + 22), int(y), int(c.width() - 44), 84)
        y += 94
        self.b_fit.setGeometry(int(c.x() + 18), int(y), int(c.width() - 36), 40)
        y += 50
        w2 = (c.width() - 36 - 10) / 2
        self.b_cancel.setGeometry(int(c.x() + 18), int(y), int(w2), 40)
        self.b_ok.setGeometry(int(c.x() + 18 + w2 + 10), int(y), int(w2), 40)

    def start(self, path, svc, cb, near):
        img = QImage(path)
        if img.isNull():
            return
        self.svc, self.cb, self.src = dict(svc), cb, path
        self.view.set_image(img)
        self.prev.svc = self.svc
        self.prev.sub = _tr("так будет выглядеть плитка")
        self._changed()
        g = near.geometry()
        self.setWindowOpacity(1.0)
        self.move(g.x() + (g.width() - self.width()) // 2, max(0, g.y() + g.height() - self.height()))
        self.closing = False
        self.show()
        self.raise_()
        self.activateWindow()

    def _lo_hi(self):
        return self.view.s_contain() * 0.6, self.view.s_cover() * 8

    def _changed(self):
        lo, hi = self._lo_hi()
        v = int(1000 * math.log(max(lo, self.view.s) / lo) / math.log(hi / lo)) if hi > lo else 0
        self.zoom.blockSignals(True)
        self.zoom.setValue(v)
        self.zoom.blockSignals(False)
        self.prev.image = self.view.result(144)
        self.prev.update()

    def _slide(self, v):
        lo, hi = self._lo_hi()
        self.view.zoom_to(lo * (hi / lo) ** (v / 1000))

    def _ok(self):
        img = self.view.result(256)
        self.float_out()
        if self.cb:
            self.cb(img, self.src)

    def paint_content(self, p):
        c = self.card
        p.setFont(self.f_title)
        p.setPen(INK)
        p.drawText(QRectF(c.x() + 22, c.y() + 16, 320, 32), Qt.AlignVCenter, _tr("Подогнать картинку"))
        y = c.y() + 62 + 300 + 12
        draw_icon(p, "minus", QRectF(c.x() + 34, y + 7, 16, 16), T.hint, 2.2)
        draw_icon(p, "plus", QRectF(c.right() - 50, y + 7, 16, 16), T.hint, 2.2)


def CHAT_CSS():
    return ("QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }" + SCROLL_CSS())


def BUBBLE_CAT():
    return (f"QLabel{{background:{hexc(T.soft)};color:{hexc(T.body)};border-radius:16px;padding:9px 13px;"
            "border-top-left-radius:6px;}")


def BUBBLE_ME():
    return (f"QLabel{{background:{hexc(T.accent)};color:{hexc(T.on_accent)};border-radius:16px;padding:9px 13px;"
            "border-top-right-radius:6px;}")


def BUBBLE_ERR():
    return (f"QLabel{{background:{hexc(T.err_bg)};color:{hexc(T.err_fg)};border-radius:16px;padding:9px 13px;"
            "border-top-left-radius:6px;}")


def md_to_html(text, light=False):
    """Markdown → HTML для пузыря; блоки кода — тёмные, как в терминале."""
    from PySide6.QtGui import QTextDocument
    doc = QTextDocument()
    doc.setMarkdown(text)
    html = doc.toHtml()
    m = re.search(r"<body[^>]*>(.*)</body>", html, re.S)
    body = m.group(1) if m else html
    code = "background-color:%s;color:%s;" % (hexc(T.code_bg), hexc(T.code_fg))
    body = re.sub(r"<pre([^>]*)style=\"", lambda m: '<pre' + m.group(1) + 'style="' + code, body)
    body = body.replace("<pre>", '<pre style="' + code + '">')
    body = re.sub(r"font-family:'[^']*'", "font-family:'Consolas','Courier New',monospace", body)
    if light:
        body = re.sub(r"color:#[0-9a-fA-F]{6};", "", body)
    return body


class Bubble(QWidget):
    def __init__(self, text, mine=False, error=False):
        super().__init__()
        self.mine, self.error = mine, error
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        self.lab = QLabel()
        self.lab.setWordWrap(True)
        self.lab.setTextFormat(Qt.RichText)
        self.lab.setOpenExternalLinks(True)
        self.lab.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.lab.setFont(font(14))
        self.lab.setMaximumWidth(300)
        themed(self.lab, BUBBLE_ME if mine else (BUBBLE_ERR if error else BUBBLE_CAT))
        self.lab.setCursor(Qt.IBeamCursor)
        if mine:
            lay.addStretch(1)
            lay.addWidget(self.lab)
        else:
            lay.addWidget(self.lab)
            lay.addStretch(1)
        self.set_text(text)

    def set_text(self, text, typing=False):
        if typing:
            self.lab.setText('<span style="color:%s;font-size:18px;">' % hexc(T.hint) + text + "</span>")
        elif self.mine:
            self.lab.setText(text.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>"))
        else:
            self.lab.setText(md_to_html(text))


class ChatSignals(QObject):
    chunk = Signal(str)
    done = Signal(str)
    failed = Signal(str)


class LinkLabel(QLabel):
    """Текст-ссылка («← к разговору»)."""
    clicked = Signal()

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setFont(font(13, QFont.DemiBold))
        self.setCursor(Qt.PointingHandCursor)
        themed(self, lambda: "color:%s;background:transparent;" % hexc(T.accent_d))

    def mouseReleaseEvent(self, e):
        self.clicked.emit()


class FactRow(QWidget):
    """Запомненный факт с крестиком."""
    removed = Signal(int)

    def __init__(self, i, text, parent=None, auto=False):
        super().__init__(parent)
        self.i, self.text, self.auto = i, text, auto
        self.setFixedHeight(40)
        self.hover_x = False
        self.setMouseTracking(True)
        self.f = font(13)

    def _x(self):
        return QRectF(self.width() - 32, 10, 20, 20)

    def mouseMoveEvent(self, e):
        h = self._x().contains(e.position())
        if h != self.hover_x:
            self.hover_x = h
            self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        if self._x().contains(e.position()):
            self.removed.emit(self.i)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 2, self.width(), self.height() - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(T.soft2)
        p.drawRoundedRect(r, 12, 12)
        draw_icon(p, "paw", QRectF(12, r.center().y() - 7, 14, 14), PINK, 2)
        p.setFont(self.f)
        p.setPen(T.body)
        tw = self.width() - 34 - 40 - (52 if self.auto else 0)
        p.drawText(QRectF(34, r.y(), tw, r.height()), Qt.AlignVCenter,
                   QFontMetrics(self.f).elidedText(self.text, Qt.ElideRight, int(tw)))
        if self.auto:
            p.setFont(font(11))
            p.setPen(T.hint)
            p.drawText(QRectF(self.width() - 34 - 56, r.y(), 52, r.height()), Qt.AlignVCenter | Qt.AlignRight, _tr("из чата"))
        draw_icon(p, "close", self._x().adjusted(4, 4, -4, -4), PINK_D if self.hover_x else T.hint, 2.2)


def _field_css():
    return ("QLineEdit{background:%s;border:1.5px solid %s;border-radius:19px;padding:0 14px;color:%s;"
            "selection-background-color:%s;selection-color:%s;}"
            "QLineEdit:focus{border-color:%s;}" % (hexc(T.field), hexc(T.neutral_edge), hexc(T.body),
                                                  hexc(T.accent_sel), hexc(T.ink), hexc(T.accent)))


class AboutPage(QWidget):
    """«Что Тимоша о тебе знает»: имя, запомненные факты, «предлагать запомнить»."""
    back = Signal()

    def __init__(self, cat, parent=None):
        super().__init__(parent)
        self.cat = cat
        self.setStyleSheet("background:transparent;")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        link = LinkLabel(_tr("‹  к разговору"))
        link.clicked.connect(self.back.emit)
        v.addWidget(link)
        title = QLabel(_tr("Что Тимоша о тебе знает"))
        title.setFont(font(18, QFont.Bold))
        themed(title, lambda: "color:%s;background:transparent;" % hexc(T.ink))
        v.addWidget(title)
        v.addSpacing(4)
        v.addWidget(self._lab(_tr("Как тебя зовут")))
        self.name = QLineEdit()
        self.name.setPlaceholderText(_tr("Имя"))
        self.name.setFont(font(14))
        self.name.setMinimumHeight(38)
        themed(self.name, _field_css)
        self.name.editingFinished.connect(self._save_name)
        v.addWidget(self.name)
        v.addSpacing(4)
        v.addWidget(self._lab(_tr("Запомнил")))
        self.facts_box = QWidget()
        self.facts_v = QVBoxLayout(self.facts_box)
        self.facts_v.setContentsMargins(0, 0, 0, 0)
        self.facts_v.setSpacing(4)
        from PySide6.QtWidgets import QScrollArea
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        themed(self.scroll, CHAT_CSS)
        self.scroll.setWidget(self.facts_box)
        self.scroll.setMinimumHeight(140)
        v.addWidget(self.scroll, 1)
        self.add = QLineEdit()
        self.add.setPlaceholderText(_tr("+ добавить: «люблю чай», «мама любит цветы»"))
        self.add.setFont(font(13))
        self.add.setMinimumHeight(38)
        themed(self.add, lambda: _field_css().replace("solid", "dashed", 1))
        self.add.returnPressed.connect(self._add_fact)
        v.addWidget(self.add)
        row = QHBoxLayout()
        row.setContentsMargins(0, 6, 0, 0)
        lab = QLabel(_tr("Запоминать сам"))
        lab.setFont(font(14))
        themed(lab, lambda: "color:%s;background:transparent;" % hexc(T.text))
        self.suggest = Toggle(cat.mem_suggest)
        self.suggest.toggled.connect(lambda on: cat.set_option("mem_suggest", on))
        row.addWidget(lab, 1)
        row.addWidget(self.suggest)
        v.addLayout(row)
        note = QLabel(_tr("Всё хранится только на этом компьютере. Тимоша учитывает это в каждом разговоре "
                      "и сам запоминает, когда ты рассказываешь о себе и близких."))
        note.setWordWrap(True)
        note.setFont(font(11))
        themed(note, lambda: "color:%s;background:transparent;" % hexc(T.hint))
        v.addWidget(note)
        fr = QHBoxLayout()
        fr.setContentsMargins(0, 4, 0, 0)
        self.forget_btn = PillButton(_tr("Забыть всё"), "trash", danger=True)
        self.forget_btn.setFixedHeight(32)
        self.forget_btn.clicked.connect(lambda: self._ask(True))
        fr.addStretch(1)
        fr.addWidget(self.forget_btn)
        fr.addStretch(1)
        v.addLayout(fr)
        self.confirm = ConfirmBox(_tr("Забыть всё о тебе?"),
                                  _tr("Имя, все факты и сегодняшний разговор. Вернуть не получится."), _tr("Забыть"))
        self.confirm.yes.connect(self._forget_all)
        self.confirm.no.connect(lambda: self._ask(False))
        self.confirm.hide()
        v.addWidget(self.confirm)

    def _ask(self, on):
        self.confirm.setVisible(on)
        self.forget_btn.setVisible(not on)

    def _forget_all(self):
        self._ask(False)
        self.cat.forget_all()

    def _lab(self, t):
        lab = QLabel(t)
        lab.setFont(font(12))
        themed(lab, lambda: "color:%s;background:transparent;" % hexc(T.muted))
        return lab

    def refresh(self):
        self._ask(False)
        self.name.setText(self.cat.profile.get("name", ""))
        self.suggest.set_on(self.cat.mem_suggest, emit=False)
        while self.facts_v.count() > 0:
            it = self.facts_v.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        facts = self.cat.profile.get("facts", [])
        auto = set(self.cat.profile.get("auto", []))
        for i, f in enumerate(facts):
            row = FactRow(i, f[:1].upper() + f[1:], auto=f in auto)
            row.removed.connect(self._remove)
            self.facts_v.addWidget(row)
        if not facts:
            empty = QLabel(_tr("Пока ничего. Расскажи о себе в чате — или добавь сам ниже."))
            empty.setWordWrap(True)
            empty.setFont(font(12))
            themed(empty, lambda: "color:%s;background:transparent;" % hexc(T.hint))
            self.facts_v.addWidget(empty)
        self.facts_v.addStretch(1)

    def _save_name(self):
        self.cat.remember("name", self.name.text().strip())

    def _add_fact(self):
        from chat import normalize_fact
        t = self.add.text().strip()
        if t:
            self.cat.remember("fact", normalize_fact(t))
            self.add.clear()
            self.refresh()

    def _remove(self, i):
        self.cat.forget_fact(i)
        self.refresh()


class KeyHint(QWidget):
    """Сообщение Тимоши «нужен ключик» с кнопкой «Открыть настройки»."""

    def __init__(self, text, on_open):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        box = QWidget()
        box.setObjectName("kh")
        themed(box, lambda: "QWidget#kh{background:%s;border-radius:16px;border-top-left-radius:6px;}" % hexc(T.soft))
        v = QVBoxLayout(box)
        v.setContentsMargins(13, 10, 13, 11)
        v.setSpacing(9)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextFormat(Qt.RichText)
        lab.setFont(font(14))
        lab.setMaximumWidth(276)
        themed(lab, lambda: "color:%s;background:transparent;" % hexc(T.body))
        v.addWidget(lab)
        btn = PillButton(_tr("Открыть настройки"), "gear", primary=True)
        btn.setFixedSize(186, 32)
        btn.clicked.connect(on_open)
        v.addWidget(btn)
        lay.addWidget(box)
        lay.addStretch(1)


class MemoLine(QWidget):
    """Тихая строчка под сообщением: «🐾 Запомнил: … · отменить»."""

    def __init__(self, cat, items):
        super().__init__()
        self.cat, self.items = cat, list(items)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 4, 2)
        lay.addStretch(1)
        what = ", ".join((_tr("зовут {v}").format(v=v) if k == "name" else v[:1].lower() + v[1:]) for k, v in self.items)
        self.lab = QLabel(_tr("🐾 <b>Запомнил:</b> {what} · <a href='#undo'>отменить</a>").format(what=what))
        self.lab.setFont(font(12))
        self.lab.setWordWrap(True)
        self.lab.setMaximumWidth(330)
        self.lab.setAlignment(Qt.AlignRight)
        self.lab.linkActivated.connect(self._undo)
        themed(self.lab, lambda: "QLabel{color:%s;background:transparent;} b{color:%s;}" % (hexc(T.muted), hexc(T.accent_d)))
        lay.addWidget(self.lab)

    def _undo(self, _):
        for k, v in self.items:
            self.cat.forget(k, v)
        self.lab.setText(_tr("🐾 Хорошо, не запоминаю"))


class ChatPanel(Card):
    """«Поболтать» — чат с Тимошей. Это обычное окно (не исчезает от клика мимо),
    чтобы можно было переключиться в терминал и скопировать команду."""
    CW, CH = 400, 540
    GREETING = _tr("Мур. Я тут 🐾 О чём хочешь поболтать?")
    NO_KEY = (_tr("Мур! Чтобы болтать, мне нужен ключик 🔑<br><br>Загляни в настройки: нажми на меня "
              "<b>правой кнопкой</b> → <b>Настройки</b> → <b>Чат</b> → <b>«Ключик для Тимоши»</b>. "
              "Там всё по шагам.<br><br>Жду тебя тут 🐾"))
    BAD_KEY = (_tr("Мур… ключик не подошёл 😿<br><br>Проверь его в настройках: <b>Настройки</b> → <b>Чат</b> → "
               "<b>«Ключик для Тимоши»</b> — нужен именно «Ключ авторизации», длинный.<br><br>Жду тебя тут 🐾"))

    def __init__(self, cat):
        super().__init__(self.CW, self.CH, popup=False)
        self.cat = cat
        self.free = self.stick = self.docked = False
        self.free_pos = None
        self._cwd = None
        self._cpos = self._ctgt = QPointF(0, 0)
        self._cvel = QPointF(0, 0)
        self._ct = time.time()
        self.ctimer = QTimer(self)
        self.ctimer.timeout.connect(self._cstep)
        self.cpill = PillMenu(self)
        self.cpill.picked.connect(self._chat_pick)
        c = self.card
        self.history = []                 # [{"role": "user"/"assistant", "content": ...}]
        self.busy = False
        self.cancel = False
        self.cur_bubble = None
        self.cur_text = ""
        self.sig = ChatSignals()
        self.sig.chunk.connect(self._on_chunk)
        self.sig.done.connect(self._on_done)
        self.sig.failed.connect(self._on_fail)
        self.status = _tr("рядом")
        self.dots = 0
        self.f_name = font(17, QFont.Bold)
        self.f_status = font(12)
        self.drag = None
        self.paw_hover = False
        self.paw_rv = Reveal(self, radius=40)       # лапка: плавная подсветка при наведении
        self.crv = Reveal(self, radius=170)         # мягкое свечение за курсором по всему чату
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setInterval(20)
        self._cursor_timer.timeout.connect(self._follow_chat_cursor)
        self.ab_anim = QVariantAnimation(self)
        self.ab_anim.setDuration(420)
        self.ab_anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.ab_anim.valueChanged.connect(self._ab_step)
        self.ab_target = False
        self.has_key_view = None          # что сейчас показано: приветствие (True) или «нужен ключик» (False)
        self.setMouseTracking(True)

        self.b_close = IconButton("close", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.4)
        self.b_close.move(int(c.right() - 42), int(c.y() + 16))
        self.b_close.clicked.connect(self.float_out)
        self.b_new = IconButton("refresh", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.3)
        self.b_new.move(int(c.right() - 76), int(c.y() + 16))
        self.b_new.setToolTip(_tr("Начать разговор заново"))
        self.b_new.clicked.connect(self.new_chat)

        # --- переписка ---
        from PySide6.QtWidgets import QScrollArea
        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        themed(self.scroll, CHAT_CSS)
        self.scroll.setGeometry(int(c.x() + 12), int(c.y() + 66), int(c.width() - 24), int(c.height() - 66 - 70))
        holder = QWidget()
        holder.setStyleSheet("background:transparent;")
        self.vbox = QVBoxLayout(holder)
        self.vbox.setContentsMargins(6, 6, 6, 6)
        self.vbox.setSpacing(6)
        self.vbox.addStretch(1)
        self.scroll.setWidget(holder)
        self.scroll.verticalScrollBar().rangeChanged.connect(
            lambda a, b: self.scroll.verticalScrollBar().setValue(b))

        # --- поле ввода ---
        self.field = QRectF(c.x() + 16, c.bottom() - 58, c.width() - 32, 42)
        f = self.field
        self.edit = QLineEdit(self)
        self.edit.setFrame(False)
        self.edit.setFont(font(15))
        themed(self.edit, edit_css)
        self.edit.setGeometry(int(f.x() + 16), int(f.y() + 6), int(f.width() - 100), 30)
        self.edit.returnPressed.connect(self.send)
        self.mic_btn = IconButton("mic", 32, self, bg=T.mic_bg, fg=T.mic_fg, icon_size=18, stroke=2.2)
        self.mic_btn.move(int(f.right() - 37 - 38), int(f.y() + 5))
        self.mic_btn.setToolTip(_tr("Сказать голосом"))
        self.mic_btn.clicked.connect(self.toggle_voice)
        self.send_btn = IconButton("enter", 32, self, bg=PINK, fg=T.on_accent, hover_bg=PINK_D, icon_size=19,
                                   stroke=2.4)
        self.send_btn.move(int(f.right() - 37), int(f.y() + 5))
        self.send_btn.clicked.connect(self.send)
        self.voice = _voice_query()
        self.vtimer = QTimer(self)
        self.vtimer.timeout.connect(self._voice_tick)

        # --- «Обо мне» (клик по лапке) ---
        self.about = AboutPage(self.cat, self)
        self.about.setGeometry(int(c.x() + 22), int(c.y() + 74), int(c.width() - 44), int(c.height() - 90))
        self.about.back.connect(lambda: self.show_about(False))
        self.about.hide()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._anim)
        self.key_changed()

    # ---------- ключик ----------
    def key_changed(self, bad=False):
        """Ключик появился / пропал: начинаем разговор заново с нужного сообщения."""
        has = bool(self.cat.chat_key())
        if has == self.has_key_view and not bad:
            return
        self.has_key_view = has
        self._clear()
        if has:
            self._add(self.GREETING, mine=False)
        else:
            self.vbox.addWidget(KeyHint(self.BAD_KEY if bad else self.NO_KEY, self.cat.open_key_settings))
        self.edit.setEnabled(has)
        self.send_btn.dim = self.mic_btn.dim = not has
        self.edit.setPlaceholderText(_tr("Напиши Тимоше…") if has else _tr("Сначала ключик в настройках…"))
        self.update()

    # ---------- открытие ----------
    def open_over(self, cat):
        if self.isVisible() and (self.free or self.stick):
            self.raise_()
            self.activateWindow()
            self.edit.setFocus()
            return
        pos, self.arrow = place_above(self, cat, self.width(), self.height())
        self._tail_snap(cat, pos)
        if self.free and not self.docked and self.free_pos is not None:   # отцеплен — на своём месте, без хвостика
            pos = self._fit(self.free_pos)
            self.arrow = False
        self.float_in(pos)
        self.edit.setFocus()

    # ---------- режимы чата (как у плеера) ----------
    @property
    def pinned(self):
        return self.free or self.stick

    def follows_cat(self):
        return self.stick or (self.free and self.docked)

    def follow_cat(self):
        if not self.isVisible() or not self.follows_cat() or self.cat is None or self._cwd is not None:
            return
        if self.closing:                              # уже уходит — не мешаем
            return
        if self.anim is not None and self.anim.state() == QAbstractAnimation.Running:
            self.anim.stop()
            self.setWindowOpacity(1.0)
            self.closing = False
        home, self.arrow = place_above(self, self.cat, self.width(), self.height())
        if home != self.pos():
            self.move(home)
        self.tail_follow(self.cat)

    def _fit(self, pt):
        scr = QGuiApplication.screenAt(pt + QPoint(self.width() // 2, 20)) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        return QPoint(max(a.left(), min(pt.x(), a.right() - self.width())), max(a.top(), min(pt.y(), a.bottom() - self.height())))

    def _glide_home(self, ms=380):
        home, self.arrow = place_above(self, self.cat, self.width(), self.height())
        self._tail_goal = Card._tail_goal_for(self, self.cat, home)
        self.tail_timer.start(16)
        self._animate(self.pos(), home, self.windowOpacity(), 1.0, ms, QEasingCurve.OutCubic)

    def set_stick(self, on):
        self.stick = on
        if on and self.isVisible():
            self._glide_home()

    def set_free(self, on):
        self.free = on
        self.stick = False
        self.docked = False
        self.cat.set_option("chat_free", on)
        if on:
            self.free_pos = self.pos()
            self._save_pos()
            self.arrow = False
            self._tail_goal = (self._tail_goal[0], 0.0, 0.0)
            self.tail_timer.start(16)
        elif self.isVisible():
            self._glide_home(460)

    def _save_pos(self):
        self.cat.settings.setValue("chat_pos", "%d,%d" % (self.pos().x(), self.pos().y()))
        self.cat.settings.setValue("chat_docked", "true" if self.docked else "false")

    def _near_home(self):
        h = place_above(self, self.cat, self.width(), self.height())[0]
        return math.hypot(self.x() - h.x(), self.y() - h.y()) < 110

    def _cstep(self):
        """Чат плывёт за курсором на пружинке и мягко докатывается."""
        now = time.time()
        dt = min(0.033, max(0.001, now - self._ct))
        self._ct = now
        d = self._ctgt - self._cpos
        if self._cwd is None and abs(d.x()) < 0.5 and abs(d.y()) < 0.5 and abs(self._cvel.x()) + abs(self._cvel.y()) < 8:
            self.move(int(round(self._ctgt.x())), int(round(self._ctgt.y())))
            self.ctimer.stop()
            self._cdone()
            return
        self._cvel = self._cvel + (d * 170.0 - self._cvel * 17.0) * dt
        self._cpos = self._cpos + self._cvel * dt
        self.move(int(round(self._cpos.x())), int(round(self._cpos.y())))
        self.tail_follow(self.cat)

    def _cdone(self):
        if self._near_home():                       # поднесли к Тимоше — примагничивается
            self.docked = self.free
            self._glide_home(320)
        else:
            self.docked = False
            self.arrow = False
            self.free_pos = self.pos()
            self.tail_follow(self.cat)
        if self.free:
            self._save_pos()

    def _chat_menu(self, pos):
        in_tray = bool(getattr(self.cat, "tray_hidden", False))
        if self.free:
            items = [("!stick", _tr("Закрепить над Тимошей"), "pin", False),
                     ("!free" if in_tray else "free", _tr("Вернуть к Тимоше"), "cathead", False)]
        else:
            items = [("stick", _tr("Закрепить над Тимошей"), "pin", self.stick), ("free", _tr("Отцепить от Тимоши"), "detach", False)]
        self.cpill.popup(pos, items)

    def _chat_pick(self, key):
        if key == "stick":
            self.set_stick(not self.stick)
        elif key == "free":
            self.set_free(not self.free)

    def show_about(self, on, animate=True):
        """«Что Тимоша о тебе знает»: переписка плавно тает, блок мягко выплывает (и обратно)."""
        if on:
            self.about.refresh()
        self.ab_target = on
        if not animate or not self.isVisible():
            self.about.setVisible(on)
            for w in (self.scroll, self.edit, self.mic_btn, self.send_btn):
                w.setVisible(not on)
                w.setGraphicsEffect(None)
            self.about.setGraphicsEffect(None)
            self.update()
            return
        for w in (self.scroll, self.edit, self.mic_btn, self.send_btn, self.about):
            if w.graphicsEffect() is None:
                w.setGraphicsEffect(QGraphicsOpacityEffect(w))
        self.ab_anim.stop()
        self.ab_anim.setStartValue(0.0)
        self.ab_anim.setEndValue(1.0)
        self.ab_anim.start()

    def _ab_step(self, u):
        u = float(u)
        on = self.ab_target
        old = [self.scroll, self.edit, self.mic_btn, self.send_btn] if on else [self.about]
        new = [self.about] if on else [self.scroll, self.edit, self.mic_btn, self.send_btn]
        c = self.card
        if u < 0.4:
            for w in old:
                eff = w.graphicsEffect()
                if eff is not None:
                    eff.setOpacity(1.0 - u / 0.4)
            for w in new:
                w.setVisible(False)
        else:
            k = (u - 0.4) / 0.6
            for w in old:
                w.setVisible(False)
            for w in new:
                w.setVisible(True)
                eff = w.graphicsEffect()
                if eff is not None:
                    eff.setOpacity(k)
            if on:
                self.about.move(int(c.x() + 22), int(c.y() + 74 + 14 * (1 - k)))
        if u >= 1.0:
            for w in (self.scroll, self.edit, self.mic_btn, self.send_btn, self.about):
                w.setGraphicsEffect(None)
            self.about.move(int(c.x() + 22), int(c.y() + 74))
        self.update()

    def _paw_rect(self):
        c = self.card
        return QRectF(c.x() + 22, c.y() + 14, 36, 36)

    def _clear(self):
        if self.busy:
            self.cancel = True
        self.history = []
        while self.vbox.count() > 1:
            it = self.vbox.takeAt(1)
            if it.widget():
                it.widget().deleteLater()

    def new_chat(self):
        self.has_key_view = None
        self.key_changed()

    # ---------- переписка ----------
    def _add(self, text, mine, error=False):
        b = Bubble(text, mine, error)
        self.vbox.addWidget(b)
        return b

    def _remember_from(self, items):
        """Запомнить новое (имя, факты) и показать тихую строчку «Запомнил»."""
        if not self.cat.mem_suggest:
            return
        new = [(k, v) for k, v in items if not self.cat.knows(k, v)]
        for k, v in new:
            self.cat.remember(k, v, auto=True)
        if new:
            self.vbox.addWidget(MemoLine(self.cat, new))

    def send(self, text=None):
        from chat import extract_facts
        q = (text if isinstance(text, str) else self.edit.text()).strip()
        if not q or self.busy:
            return
        if self._maybe_reminder(q):
            return
        if not self.cat.chat_key():
            self.key_changed()
            return
        self.edit.clear()
        self._add(q, mine=True)
        self._remember_from(extract_facts(q))
        self.history.append({"role": "user", "content": q})
        self.history = self.history[-16:]
        self.cur_bubble = self._add("•", mine=False)
        self.cur_text = ""
        self.busy, self.cancel = True, False
        self.status = _tr("думает")
        self.cat.chat_state("think")
        self.timer.start(350)
        from chat import build_prompt, explain
        msgs = [{"role": "system", "content": build_prompt(self.cat.profile, self.cat.mem_suggest)}] + list(self.history)
        client = self.cat.chat_client()

        def work():
            try:
                full = client.stream(msgs, self.sig.chunk.emit, stop=lambda: self.cancel)
                self.sig.done.emit(full)
            except Exception as e:
                self.sig.failed.emit(explain(e))
        threading.Thread(target=work, daemon=True).start()

    def _on_chunk(self, piece):
        if self.cancel or self.cur_bubble is None:
            return
        from chat import visible_text
        self.cur_text += piece
        shown = visible_text(self.cur_text)
        if shown:
            self.cur_bubble.set_text(shown)
        self.status = _tr("печатает")
        self.cat.chat_state("talk")

    def _on_done(self, full):
        self.busy = False
        self.timer.stop()
        self.status = _tr("рядом")
        if self.cancel:
            return
        from chat import visible_text, extract_memory
        raw = (full or self.cur_text).strip()
        text = visible_text(raw) or _tr("Мур… что-то я задумался. Спроси ещё раз?")
        if self.cur_bubble is not None:
            self.cur_bubble.set_text(text)
        self.history.append({"role": "assistant", "content": text})
        self.cur_bubble = None
        self.cat.chat_state("smile")
        self._remember_from(extract_memory(raw))           # что заметил сам GigaChat
        self.update()

    def _maybe_reminder(self, q):
        """«Напомни через 20 минут выключить чайник» — ставим напоминалку сами, без ключика."""
        from reminders import parse_phrase, when_text
        if not re.search(r"напомни|напоминани|remind", q, re.I):
            return False
        ph = parse_phrase(q)
        if not ph:
            return False
        text, at = ph
        self.edit.clear()
        self._add(q, mine=True)
        self.cat.add_reminder(text, at, speak=False)
        w = when_text(at)
        w = _tr("в ") + w.split(" · ")[1] if " · " in w else w
        answer = _tr("Хорошо! Напомню {w}: «{text}» ⏰").format(w=w, text=text)
        self._add(answer, mine=False)
        self.history += [{"role": "user", "content": q}, {"role": "assistant", "content": answer}]
        self.cat.chat_state("smile")
        return True

    def _on_fail(self, msg):
        self.busy = False
        self.timer.stop()
        self.status = _tr("рядом")
        if self.history and self.history[-1]["role"] == "user":
            self.history.pop()
        if self.cur_bubble is not None:
            self.cur_bubble.deleteLater()
            self.cur_bubble = None
        self.cat.chat_state("sad")
        if "ключ" in msg:                                  # ключик не подошёл — просим заглянуть в настройки
            self.cat.set_chat_key("", notify=False)
            self.key_changed(bad=True)
            return
        self._add(_tr("Ой… ") + _tr(msg).replace("GigaChat", _tr("мой «мозг»")), mine=False, error=True)
        self.update()

    def _anim(self):
        self.dots = (self.dots + 1) % 4
        if self.cur_bubble is not None and not self.cur_text:
            self.cur_bubble.set_text("•" * (self.dots + 1) + "<span style='color:transparent'>" +
                                     "•" * (3 - self.dots) + "</span>", typing=True)
        self.update()

    # ---------- голос ----------
    def toggle_voice(self):
        if not self.cat.chat_key():
            return
        st = self.voice.state
        if st == "listening":
            self.voice.stop()
            return
        if st == "recognizing" or self.busy:
            return
        self.edit.clear()
        self.edit.setPlaceholderText(_tr("Говори — я слушаю…"))
        self.voice.start()
        self.vtimer.start(30)

    def _voice_tick(self):
        v = self.voice
        st = v.state
        self.mic_btn.active = st in ("listening", "recognizing")
        self.mic_btn.icon = "stop" if st == "listening" else "mic"
        target = v.level if st == "listening" else (0.35 + 0.25 * math.sin(time.time() * 6) if st == "recognizing" else 0)
        self.mic_btn.pulse += (target - self.mic_btn.pulse) * 0.35
        self.mic_btn.update()
        if st == "recognizing":
            self.edit.setPlaceholderText(_tr("Распознаю…"))
        elif st == "done":
            v.state = "idle"
            self.edit.setPlaceholderText(_tr("Напиши Тимоше…"))
            self.send(v.text)
        elif st == "error":
            v.state = "idle"
            self.edit.setPlaceholderText(v.error)
        if v.state == "idle" and self.mic_btn.pulse < 0.02:
            self.vtimer.stop()
            self.mic_btn.pulse = 0.0
            self.mic_btn.active = False
            self.mic_btn.icon = "mic"

    def hideEvent(self, e):
        super().hideEvent(e)
        self.voice.cancel()
        self.vtimer.stop()

    def showEvent(self, e):
        super().showEvent(e)
        self._cursor_timer.start()

    def _follow_chat_cursor(self):
        if not self.isVisible():
            self._cursor_timer.stop()
            self._last_chat_cursor = None
            self.crv.leave()
            return
        pos = self.mapFromGlobal(QCursor.pos())
        tracked = pos if self.card.contains(QPointF(pos)) else None
        if tracked == getattr(self, "_last_chat_cursor", None):
            return
        self._last_chat_cursor = tracked
        if tracked is None:
            self.crv.leave()
        else:
            self.crv.move(QPointF(tracked))

    # ---------- лапка и перетаскивание за шапку (на пружинке) ----------
    def mousePressEvent(self, e):
        if self.cpill.isVisible():
            self.cpill.fade()
        if e.button() == Qt.RightButton and e.position().y() < self.card.y() + 60:
            self._chat_menu(e.position())
            return
        if self._paw_rect().contains(e.position()):
            self.show_about(not self.ab_target)
            return
        if e.button() == Qt.LeftButton and e.position().y() < self.card.y() + 60:
            self.drag = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        if self.drag is not None and self._cwd is None and (e.buttons() & Qt.LeftButton) and \
                (e.globalPosition().toPoint() - self.drag).manhattanLength() > 4:
            self._cwd = self.drag - self.pos()
            self._cpos = QPointF(self.pos())
            self._ctgt = QPointF(self.pos())
            self._cvel = QPointF(0, 0)
            self._ct = time.time()
            self.docked = False
            self.ctimer.start(16)
        if self._cwd is not None:
            if not (e.buttons() & Qt.LeftButton):
                self._cwd = None
                self.drag = None
                return
            self._ctgt = QPointF(e.globalPosition().toPoint() - self._cwd)
            return
        self.crv.move(e.position())
        h = self._paw_rect().contains(e.position())
        if h:
            self.paw_rv.move(e.position())
        elif self.paw_hover:
            self.paw_rv.leave()
        if h != self.paw_hover:
            self.paw_hover = h
            self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)
            self.setToolTip(_tr("Что Тимоша о тебе знает") if h else "")
            self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None
        self._cwd = None                            # чат доплывёт до места и тогда решит, примагнититься ли

    # ---------- рисование ----------
    def paint_content(self, p):
        c = self.card
        cpath = QPainterPath()
        cpath.addRoundedRect(c, 26, 26)
        self.crv.paint(p, cpath, T.accent, 0.3)
        pc = QPointF(c.x() + 22 + 18, c.y() + 32)
        ring = max(self.paw_rv.a, 1.0 if self.ab_target else 0.0)
        if ring > 0.01:                                       # лапка — кнопка «Обо мне», кольцо плавно
            rc = QColor(PINK); rc.setAlphaF(ring)
            p.setPen(QPen(rc, 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(pc, 20 + 1.5 * ring, 20 + 1.5 * ring)
        p.setPen(Qt.NoPen)
        p.setBrush(T.accent_soft2 if self.paw_hover else T.accent_soft)
        p.drawEllipse(pc, 18 + 1.2 * self.paw_rv.a, 18 + 1.2 * self.paw_rv.a)
        pp = QPainterPath()
        pp.addEllipse(pc, 18, 18)
        self.paw_rv.paint(p, pp, T.accent, 1.0, ("#ffffff", "#ffffff"))
        draw_icon(p, "paw", QRectF(pc.x() - 10, pc.y() - 10, 20, 20), PINK_D)
        p.setFont(self.f_name)
        p.setPen(INK)
        p.drawText(QRectF(pc.x() + 28, c.y() + 12, 200, 24), Qt.AlignVCenter, _tr("Тимоша"))
        online = self.status == _tr("рядом")
        p.setBrush(OLIVE if online else PINK)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(pc.x() + 32, c.y() + 46), 3.5, 3.5)
        p.setFont(self.f_status)
        p.setPen(MUTED)
        st = self.status if online else self.status + "." * (self.dots % 3 + 1)
        p.drawText(QRectF(pc.x() + 40, c.y() + 37, 200, 18), Qt.AlignVCenter, st)
        p.setPen(QPen(T.line, 1))
        p.drawLine(QPointF(c.x() + 18, c.y() + 64), QPointF(c.right() - 18, c.y() + 64))
        if not self.about.isVisible():
            f = self.field
            p.setPen(QPen(PINK if self.edit.isEnabled() else T.neutral_edge, 1.5))
            p.setBrush(T.field)
            p.drawRoundedRect(f, 21, 21)


# ===================================================================
class Row(Glowing, QWidget):
    """Строка настроек с тонкой линией сверху (и мелкой подсказкой под названием, если есть)."""

    def __init__(self, label, control, parent=None, hint="", line=True):
        super().__init__(parent)
        self._glow_init(120, poll=True)          # 2.23.1: свечение 1 в 1 как у карточек в «Стиле»
        self.line = line
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 9, 8, 9)
        lay.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(1)
        lab = QLabel(label)
        lab.setFont(font(14))
        lab.setWordWrap(True)
        themed(lab, lambda: "color:%s;background:transparent;" % hexc(T.text))
        col.addWidget(lab)
        self.hint_lab = None
        if hint:
            h = QLabel(hint)
            h.setFont(font(11))
            h.setWordWrap(True)
            themed(h, lambda: "color:%s;background:transparent;" % hexc(T.hint))
            col.addWidget(h)
            self.hint_lab = h
        lay.addLayout(col, 1)
        if control is not None:
            lay.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)
            # Длинный переключатель занимает отдельную строку в карточке настроек.
            if lay.minimumSize().width() > 372:
                lay.setDirection(QHBoxLayout.TopToBottom)
                lay.setSpacing(5)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.line:
            p.setPen(QPen(T.line, 1))
            p.drawLine(0, 0, self.width(), 0)
        gp = QPainterPath()
        gp.addRoundedRect(QRectF(self.rect()).adjusted(1, 3, -1, -3), 12, 12)
        self.rv.paint(p, gp, T.accent)


def section_label(text):
    """2.25.1: заголовок блока в настройках — жирный, цветом акцента."""
    lab = QLabel(text)
    lab.setFont(font(14, QFont.Bold))
    lab.setWordWrap(False)
    themed(lab, lambda: "color:%s;background:transparent;" % hexc(T.accent))
    return lab


def small_label(text, size=11, color="hint", wrap=True, align=None):
    lab = QLabel(text)
    lab.setFont(font(size))
    lab.setWordWrap(wrap)
    if align is not None:
        lab.setAlignment(align)
    themed(lab, lambda: "color:%s;background:transparent;" % hexc(getattr(T, color)))
    return lab


class Tile(QWidget):
    """Плитка раздела настроек: значок, название, текущее значение."""
    clicked = Signal()

    def __init__(self, icon, title, parent=None):
        super().__init__(parent)
        self.icon, self.title, self.sub = icon, title, ""
        self.hover = False
        self.setFixedHeight(86)
        self.setCursor(Qt.PointingHandCursor)
        self.f1 = font(14, QFont.Bold)
        self.f2 = font(11)
        self.setMouseTracking(True)
        self.rv = Reveal(self, radius=110)

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()
        self.rv.leave()

    def mouseMoveEvent(self, e):
        self.rv.move(e.position())

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            click_sfx()
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(EDGE, 1.5))
        bg = QColor(T.btn_bg)
        if skin.styled():
            bg.setAlphaF(0.72)          # сквозь плитку чуть виден живой фон
        p.setBrush(bg)
        p.drawRoundedRect(r, 18, 18)
        tp = QPainterPath()
        tp.addRoundedRect(r, 18, 18)
        self.rv.paint(p, tp, T.accent)
        ib = QRectF(r.x() + 13, r.y() + 12, 32, 32)
        p.setPen(Qt.NoPen)
        p.setBrush(T.accent_soft)
        p.drawRoundedRect(ib, 10, 10)
        draw_icon(p, self.icon, ib.adjusted(7, 7, -7, -7), PINK_D, 2.2)
        p.setFont(dfont(14) if skin.styled() else self.f1)
        p.setPen(INK)
        p.drawText(QRectF(r.x() + 14, r.y() + 48, r.width() - 24, 18), Qt.AlignVCenter, self.title)
        p.setFont(self.f2)
        p.setPen(MUTED)
        p.drawText(QRectF(r.x() + 14, r.y() + 66, r.width() - 24, 15), Qt.AlignVCenter,
                   QFontMetrics(self.f2).elidedText(self.sub, Qt.ElideRight, int(r.width() - 24)))


class MagicButton(QWidget):
    """«Волшебная кнопка» под размером: переливается, а что будет по нажатию — решает Тимоша."""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(46)
        self.hover = False
        self.press = False
        self.f = font(14, QFont.Bold)
        self.setCursor(Qt.PointingHandCursor)
        self.t0 = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)

    def showEvent(self, e):
        self.timer.start(40)

    def hideEvent(self, e):
        self.timer.stop()

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()

    def mousePressEvent(self, e):
        self.press = True; self.update()

    def mouseReleaseEvent(self, e):
        self.press = False
        self.update()
        if self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, _):
        from PySide6.QtGui import QLinearGradient
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -4 if not self.press else -2)
        if self.press:
            r.translate(0, 2)
        t = (time.time() - self.t0) * 0.35
        g = QLinearGradient(r.topLeft(), r.topRight())
        a, b, c = QColor(PINK), QColor("#b48ce0"), QColor("#7fb4f0")
        sh = (math.sin(t * 2 * math.pi) + 1) / 2
        g.setColorAt(0, _mix(a, b, sh * 0.5))
        g.setColorAt(0.5, _mix(b, c, sh * 0.6))
        g.setColorAt(1, _mix(c, a, 0.3 + sh * 0.4))
        if not self.press:
            sd = QColor(T.shadow)
            sd.setAlpha(60)
            p.setPen(Qt.NoPen)
            p.setBrush(sd)
            p.drawRoundedRect(r.translated(0, 3), r.height() / 2, r.height() / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        # блик бежит по кнопке
        x = r.x() + ((t * 0.8) % 1.6 - 0.3) * r.width()
        hl = QLinearGradient(QPointF(x - 40, 0), QPointF(x + 40, 0))
        hl.setColorAt(0, QColor(255, 255, 255, 0))
        hl.setColorAt(0.5, QColor(255, 255, 255, 90 if self.hover else 55))
        hl.setColorAt(1, QColor(255, 255, 255, 0))
        clip = QPainterPath()
        clip.addRoundedRect(r, r.height() / 2, r.height() / 2)
        p.save()
        p.setClipPath(clip)
        p.fillRect(r, hl)
        p.restore()
        label = _tr("Волшебная кнопка")
        w = QFontMetrics(self.f).horizontalAdvance(label) + 28
        x0 = r.center().x() - w / 2
        white = QColor(255, 255, 255)
        draw_icon(p, "spark", QRectF(x0, r.center().y() - 10, 20, 20), white, 1.9)
        p.setFont(self.f)
        p.setPen(white)
        p.drawText(QRectF(x0 + 28, r.y(), w, r.height()), Qt.AlignVCenter, label)


class Confetti(QWidget):
    """Конфетти над котиком (третий клик по волшебной кнопке). Сквозь него можно кликать."""
    COLORS = ("#e7a1a5", "#f5c56b", "#8fd0a6", "#7fb4f0", "#b48ce0", "#f28f6b")

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                         Qt.NoDropShadowWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.bits = []
        self.t0 = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)

    def burst(self, cat, n=90):
        import random
        k = cat.k
        top = cat.mapToGlobal(QPoint(int(220 * k), int(120 * k)))
        scr = QGuiApplication.screenAt(top) or QGuiApplication.primaryScreen()
        a = scr.availableGeometry()
        w, h = int(max(360, 560 * k)), int(max(420, 620 * k))
        x = max(a.left(), min(top.x() - w // 2, a.right() - w))
        y = max(a.top(), top.y() - h + int(260 * k))
        self.setGeometry(x, y, w, h)
        ox, oy = top.x() - x, top.y() - y
        self.bits = []
        for _ in range(n):
            ang = random.uniform(-math.pi * 0.92, -math.pi * 0.08)
            sp = random.uniform(260, 620)
            self.bits.append([ox + random.uniform(-20, 20), oy, math.cos(ang) * sp, math.sin(ang) * sp,
                              random.uniform(0, 360), random.uniform(-540, 540),
                              QColor(random.choice(self.COLORS)), random.uniform(5, 9), random.random() < 0.3])
        self.t0 = self.last = time.time()
        self.show()
        self.raise_()
        self.timer.start(16)

    def _step(self):
        now = time.time()
        dt = min(0.05, now - self.last)
        self.last = now
        for b in self.bits:
            b[3] += 900 * dt                  # тяжесть
            b[2] *= 0.985
            b[3] *= 0.985
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[4] += b[5] * dt
        if now - self.t0 > 2.6:
            self.timer.stop()
            self.hide()
            return
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fade = max(0.0, min(1.0, (2.6 - (time.time() - self.t0)) / 0.7))
        p.setOpacity(fade)
        p.setPen(Qt.NoPen)
        for x, y, _, _, rot, _, col, s, round_ in self.bits:
            p.save()
            p.translate(x, y)
            p.rotate(rot)
            p.setBrush(col)
            if round_:
                p.drawEllipse(QPointF(0, 0), s * 0.45, s * 0.45)
            else:
                p.drawRect(QRectF(-s / 2, -s * 0.22, s, s * 0.44))
            p.restore()


class NoteBar(QWidget):
    """Плашка под «Перенести Тимошу»: «Сохранено: …  Показать» (зелёная) или ошибка (розовая)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.text, self.ok, self.path = "", True, ""
        self.setFixedHeight(40)
        self.f = font(12)
        self.fb = font(12, QFont.DemiBold)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.setMouseTracking(True)

    def show_note(self, text, ok=True, path=""):
        self.text, self.ok, self.path = text, ok, path
        self.show()
        self.update()
        self.timer.start(12000)

    def _link(self):
        return QRectF(self.width() - 86, 0, 80, self.height()) if self.path else QRectF()

    def mouseMoveEvent(self, e):
        self.setCursor(Qt.PointingHandCursor if self._link().contains(e.position()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if self.path and self._link().contains(e.position()):
            import subprocess
            try:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(self.path)])
            except Exception:
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.path)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 4, -1, -2)
        if self.ok:
            bg, edge, fg = (QColor("#2b3a2b"), QColor("#4d6b3d"), QColor("#d6efc6")) if T.dark else \
                (QColor("#eef7e9"), QColor("#cfe5bf"), QColor("#3d5a2f"))
        else:
            bg, edge, fg = T.danger_bg_h, T.danger_edge, T.danger
        p.setPen(QPen(edge, 1.3))
        p.setBrush(bg)
        p.drawRoundedRect(r, 11, 11)
        draw_icon(p, "check" if self.ok else "close", QRectF(r.x() + 10, r.center().y() - 7, 14, 14), fg, 2.3)
        tw = r.width() - 34 - (88 if self.path else 10)
        p.setFont(self.f)
        p.setPen(fg)
        p.drawText(QRectF(r.x() + 30, r.y(), tw, r.height()), Qt.AlignVCenter,
                   QFontMetrics(self.f).elidedText(self.text, Qt.ElideMiddle, int(tw)))
        if self.path:
            p.setFont(self.fb)
            p.setPen(PINK_D)
            p.drawText(self._link().adjusted(0, 4, -8, -2), Qt.AlignVCenter | Qt.AlignRight, _tr("Показать"))


class Expander(QWidget):
    """Сворачиваемая строка: «Горячие клавиши    Alt+T и ещё 1  ▾»."""
    toggled = Signal(bool)

    def __init__(self, label, body, parent=None):
        super().__init__(parent)
        self.label, self.body = label, body
        self.summary = ""
        self.open = False
        self.hover = False
        self.setFixedHeight(50)
        self.setCursor(Qt.PointingHandCursor)
        self.f, self.fs = font(14), font(12)
        body.hide()

    def set_open(self, on):
        self.open = on
        self.body.setVisible(on)
        self.update()
        self.toggled.emit(on)

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.set_open(not self.open)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(T.line, 1))
        p.drawLine(0, 0, self.width(), 0)
        p.setFont(self.f)
        p.setPen(PINK_D if self.hover else T.text)
        p.drawText(QRectF(0, 0, self.width() - 160, self.height()), Qt.AlignVCenter, self.label)
        p.setFont(self.fs)
        p.setPen(MUTED)
        p.drawText(QRectF(self.width() - 200, 0, 172, self.height()), Qt.AlignVCenter | Qt.AlignRight, self.summary)
        draw_icon(p, "up" if self.open else "down", QRectF(self.width() - 20, self.height() / 2 - 8, 16, 16),
                  PINK_D if self.hover else T.hint, 2.4)


class StatusBox(QWidget):
    """Плашка состояния: «Ключик загружен · добавлен 22.10.2026» (зелёная) или «Ключика нет»."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ok, self.title, self.sub = False, "", ""
        self.setFixedHeight(58)
        self.f1, self.f2 = font(13, QFont.DemiBold), font(11)

    def set(self, ok, title, sub):
        self.ok, self.title, self.sub = ok, title, sub
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.ok:
            bg, edge, fg, sub, dot = ((QColor("#2b3a2b"), QColor("#4d6b3d"), QColor("#d6efc6"), QColor("#9fb894"), QColor("#8fbf6f"))
                                      if T.dark else (QColor("#eef7e9"), QColor("#cfe5bf"), QColor("#3d5a2f"),
                                                      QColor("#6f8a62"), QColor("#8fbf6f")))
        else:
            bg, edge, fg, sub, dot = T.soft2, EDGE, T.text, T.hint, T.neutral_edge_h
        p.setPen(QPen(edge, 1.4))
        p.setBrush(bg)
        p.drawRoundedRect(r, 14, 14)
        c = QPointF(r.x() + 26, r.center().y())
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        p.drawEllipse(c, 13, 13)
        draw_icon(p, "check" if self.ok else "key", QRectF(c.x() - 7, c.y() - 7, 14, 14),
                  QColor("#1e2a1c") if self.ok else T.text, 2.4)
        p.setFont(self.f1)
        p.setPen(fg)
        p.drawText(QRectF(r.x() + 50, r.y() + 9, r.width() - 60, 20), Qt.AlignVCenter, self.title)
        p.setFont(self.f2)
        p.setPen(sub)
        p.drawText(QRectF(r.x() + 50, r.y() + 29, r.width() - 60, 18), Qt.AlignVCenter, self.sub)


class KeyCheck(QObject):
    done = Signal(str, str)            # ключ, ошибка ("" — подошёл; "net:…" — не проверить)


class ConfirmBox(QWidget):
    """Мягкое подтверждение прямо в настройках: «Сбросить все настройки?» [Сбросить] [Отмена]."""
    yes = Signal()
    no = Signal()

    def __init__(self, title, text, yes_label, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(6)
        t = QLabel(title)
        t.setFont(font(14, QFont.Bold))
        themed(t, lambda: "color:%s;background:transparent;" % hexc(T.ink))
        v.addWidget(t)
        self.text_lab = small_label(text, 12, "body")
        v.addWidget(self.text_lab)
        if yes_label is None:                  # просто сообщение об ошибке
            return
        v.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(10)
        b_yes = PillButton(yes_label, "trash" if yes_label in ("Удалить", _tr("Удалить"), "Забыть", _tr("Забыть")) else "reset", danger=True)
        b_no = PillButton(_tr("Отмена"), "close")
        b_yes.clicked.connect(self.yes.emit)
        b_no.clicked.connect(self.no.emit)
        row.addWidget(b_yes)
        row.addWidget(b_no)
        v.addLayout(row)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(T.danger_edge, 1.5))
        p.setBrush(T.danger_bg_h)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)


class MicMeter(QWidget):
    """«Проверка»: живой уровень микрофона и метка порога чувствительности."""

    def __init__(self, cat, parent=None):
        super().__init__(parent)
        self.cat = cat
        self.lvl = 0.0
        self.peak = 0.0
        self.setFixedSize(180, 26)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    @staticmethod
    def frac(x):
        return max(0.0, min(1.0, (math.log10(max(x, 1e-4)) + 4) / 3.2))

    def showEvent(self, e):
        self.timer.start(40)

    def hideEvent(self, e):
        self.timer.stop()

    def _tick(self):
        mic = self.cat.mic
        v = self.frac(mic.level) if (self.cat.mic_on and mic.ok) else 0.0
        self.lvl += (v - self.lvl) * (0.6 if v > self.lvl else 0.2)
        self.peak = max(self.lvl, self.peak - 0.01)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 8, self.width(), 10)
        p.setPen(Qt.NoPen)
        p.setBrush(T.track)
        p.drawRoundedRect(r, 5, 5)
        if not (self.cat.mic_on and self.cat.mic.ok):
            p.setFont(font(11))
            p.setPen(T.hint)
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, _tr("микрофон выключен"))
            return
        th = self.frac(self.cat.sens)
        loud = self.lvl >= th
        p.setBrush(PINK if loud else T.hint)
        p.drawRoundedRect(QRectF(r.x(), r.y(), max(10, r.width() * self.lvl), r.height()), 5, 5)
        p.setBrush(QColor(T.ink))
        x = r.x() + r.width() * th
        p.drawRoundedRect(QRectF(x - 1.5, 3, 3, 20), 1.5, 1.5)


def COMBO_CSS():
    return f"""
QComboBox {{ background: {hexc(T.field)}; border: 1.5px solid {hexc(T.neutral_edge)}; border-radius: 14px;
    padding: 0 30px 0 12px; color: {hexc(T.text)}; min-height: 28px; }}
QComboBox:hover {{ border-color: {hexc(T.accent)}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; border-left: 5px solid transparent;
    border-right: 5px solid transparent; border-top: 6px solid {hexc(T.hint)}; margin-right: 10px; }}
QComboBox QAbstractItemView {{ background: {hexc(T.bg)}; color: {hexc(T.text)}; border: 1px solid {hexc(T.edge)};
    selection-background-color: {hexc(T.accent_soft)}; selection-color: {hexc(T.ink)}; outline: none; padding: 4px; }}
"""


class KeyCapture(QWidget):
    """Сочетание клавиш: показывает «Alt + T», по клику ждёт новое сочетание."""

    def __init__(self, cat, name, parent=None):
        super().__init__(parent)
        self.cat, self.name = cat, name
        self.capturing = False
        self.note = ""
        self.setFixedSize(176, 30)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.f = font(12, QFont.DemiBold)

    def mouseReleaseEvent(self, e):
        if not self.capturing:
            self.capturing = True
            self.note = ""
            self.cat.hotkeys.pause()            # иначе наше же сочетание перехватит Windows
            self.setFocus()
            self.update()

    def _finish(self):
        self.capturing = False
        self.cat.hotkeys.restart()
        self.update()

    def focusOutEvent(self, e):
        if self.capturing:
            self._finish()

    def keyPressEvent(self, e):
        if not self.capturing:
            return super().keyPressEvent(e)
        from winsys import qt_to_binding
        k = e.key()
        if k == Qt.Key_Escape:
            self._finish()
            return
        if k in (Qt.Key_Backspace, Qt.Key_Delete) and not e.modifiers():
            self.cat.set_hotkey(self.name, None)
            self.capturing = False
            self.update()
            return
        try:
            nvk = e.nativeVirtualKey()
        except Exception:
            nvk = 0
        b = qt_to_binding(e.modifiers(), k, nvk)
        if b is None:
            return                                  # пока зажат только Ctrl/Alt — ждём букву
        mods, vk = b
        if not mods and not 0x70 <= vk <= 0x87:
            self.note = _tr("добавь Ctrl, Alt или Shift")
            self.update()
            return
        self.cat.set_hotkey(self.name, [mods, vk])
        self.capturing = False
        self.update()

    def paintEvent(self, _):
        from winsys import combo_parts
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self.f)
        fm = QFontMetrics(self.f)
        if self.capturing:
            r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
            p.setPen(QPen(PINK, 1.5))
            p.setBrush(T.btn_bg)
            p.drawRoundedRect(r, 10, 10)
            p.setPen(PINK_D)
            p.drawText(r, Qt.AlignCenter, self.note or _tr("Нажми сочетание…"))
            return
        b = self.cat.hotkey_keys.get(self.name)
        if not b:
            p.setPen(T.hint)
            p.drawText(QRectF(self.rect()), Qt.AlignRight | Qt.AlignVCenter, _tr("не задано  ·  задать"))
            return
        parts = combo_parts(*b)
        busy = self.name in self.cat.hotkeys.failed
        x = self.width()
        for i, t in enumerate(reversed(parts)):
            w = fm.horizontalAdvance(t) + 16
            x -= w
            r = QRectF(x, 2, w, 25)
            p.setPen(QPen(T.err_fg if busy else T.neutral_edge, 1.5))
            p.setBrush(T.btn_bg)
            p.drawRoundedRect(r, 7, 7)
            p.setPen(QPen(T.err_fg if busy else T.neutral_edge, 3))
            p.drawLine(QPointF(r.x() + 5, r.bottom()), QPointF(r.right() - 5, r.bottom()))
            p.setPen(T.err_fg if busy else T.body)
            p.drawText(r.adjusted(0, -1, 0, -1), Qt.AlignCenter, t)
            if i < len(parts) - 1:
                x -= 14
                p.setPen(T.hint)
                p.drawText(QRectF(x, 2, 14, 25), Qt.AlignCenter, "+")
        if busy:
            p.setPen(T.err_fg)
            p.setFont(font(11))
            p.drawText(QRectF(0, 2, x - 6, 25), Qt.AlignRight | Qt.AlignVCenter, _tr("занято"))


# ---------------- стили (2.4) ----------------
STYLE_INFO = {
    "normal": (_tr("Обычный"), _tr("клавиатура и мышка, как всегда")),
    "chrome": ("CHROME X", _tr("диджей в очках, хром и туман")),
    "lagoon": (_tr("Лагуна"), _tr("лава-лампа, кои, уютный неон")),
    "aqua": (_tr("Аква"), _tr("аквариум, гель и пузырьки")),
    "memory": ("T-Memory", _tr("неоновая консоль и следы лапок")),
    "newyear": (_tr("Новогодний"), _tr("снег, ёлочка и колпак")),
    "maslenitsa": (_tr("Масленица"), _tr("вышивка, самовар и балалайка")),
}
STYLE_FONTS = {"chrome": ["Michroma", "Exo 2", "Bahnschrift"], "lagoon": ["Comfortaa", "Candara"],
               "aqua": ["Varela Round", "Nunito", "Trebuchet MS"], "memory": ["Tektur", "Bahnschrift"],
               "newyear": ["Nunito", "Comfortaa", "Segoe UI"]}
STYLE_FONTS["maslenitsa"] = ["Lora", "PT Serif", "Georgia"]
_prev_cache = {}


def asset_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


_scaled_cache = {}


def scaled_pixmap(pm, w, h):
    """3.1: заранее уменьшенная картинка (Qt.SmoothTransformation) — мелкие детали не пикселятся."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    if pm.isNull() or (pm.width() <= w * 1.4 and pm.height() <= h * 1.4):
        return pm
    key = (pm.cacheKey(), w, h)
    out = _scaled_cache.get(key)
    if out is None:
        out = pm.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if len(_scaled_cache) > 64:
            _scaled_cache.clear()
        _scaled_cache[key] = out
    return out


def style_preview(st):
    """Картинка Тимоши в стиле (assets/y2k/prev/*.png)."""
    pm = _prev_cache.get(st)
    if pm is None:
        from PySide6.QtGui import QPixmap
        pm = QPixmap(asset_path(f"y2k/prev/{st}.png"))
        _prev_cache[st] = pm
    return pm


LATIN_ONLY = ("Michroma", "Varela Round")     # в этих шрифтах нет кириллицы


def style_font(st, px, text=""):
    from PySide6.QtGui import QFontDatabase
    try:
        have = set(QFontDatabase.families())
    except Exception:
        have = set()
    cyr = bool(re.search("[а-яА-ЯёЁ]", text))
    fam = FONT
    for f_ in STYLE_FONTS.get(st, []):
        if f_ in have and not (cyr and f_ in LATIN_ONLY):
            fam = f_
            break
    f = QFont(fam)
    f.setPixelSize(px)
    f.setWeight(QFont.Normal if fam in LATIN_ONLY else QFont.Bold)
    return f


class StyleCard(QWidget):
    """Живое превью стиля: фон стиля с рыбками/кубиками и Тимоша в его вещах."""
    clicked = Signal(str)

    def __init__(self, style, parent=None, banner=False):
        super().__init__(parent)
        self.style, self.banner = style, banner
        self.selected = False
        self.sub_text = ""
        self.setFixedHeight(70 if banner else 124)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.rv = Reveal(self, radius=120)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.f2 = font(11, QFont.DemiBold)
        self.f3 = font(10, QFont.Bold)

    def showEvent(self, e):
        self.timer.start(40)

    def hideEvent(self, e):
        self.timer.stop()

    def mouseMoveEvent(self, e):
        self.rv.move(e.position())

    def leaveEvent(self, e):
        self.rv.leave()

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.style)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        st = skin.CUR["name"] if self.banner else self.style
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        rad = 16 if self.banner else 18
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        if self.banner and st == "normal":
            bg = QColor(T.btn_bg)
            p.setPen(QPen(EDGE, 1.5))
            p.setBrush(bg)
            p.drawPath(path)
        else:
            skin.preview_bg(p, path, r, st, time.time())
        pm = style_preview(st)
        if not pm.isNull():
            side = r.height() + 8 if self.banner else 132
            pr = QRectF(r.right() - side + 4, r.bottom() - side + 10, side, side) if not self.banner else \
                QRectF(r.x() + 2, r.y() - 4, side - 6, side - 6)
            p.save()
            p.setClipPath(path)
            dk = max(1.0, p.deviceTransform().m11())
            spm = scaled_pixmap(pm, pr.width() * dk, pr.height() * dk)
            p.drawPixmap(pr, spm, QRectF(spm.rect()))
            p.restore()
        light_text = st != "maslenitsa" and not (self.banner and st == "normal" and not T.dark)   # у превью фон всегда тёмный
        ink = QColor("#651d2c") if st == "maslenitsa" else QColor("#ffffff") if light_text else QColor(INK)
        sub = QColor("#814b42") if st == "maslenitsa" else QColor(255, 255, 255, 190) if light_text else QColor(MUTED)
        name, desc = STYLE_INFO[st]
        if self.banner:
            x = r.x() + r.height() + 6
            p.setFont(dfont(15) if skin.styled() else font(15, QFont.Bold))
            p.setPen(ink)
            p.drawText(QRectF(x, r.y() + 12, r.width() - x - 30, 22), Qt.AlignVCenter, _tr("Стиль"))
            p.setFont(self.f2)
            p.setPen(sub)
            p.drawText(QRectF(x, r.y() + 36, r.width() - x - 30, 18), Qt.AlignVCenter,
                       QFontMetrics(self.f2).elidedText(self.sub_text or (_tr("сейчас: ") + name),
                                                        Qt.ElideRight, int(r.width() - x - 34)))
            draw_icon(p, "fwd", QRectF(r.right() - 26, r.center().y() - 8, 16, 16), sub, 2.4)
        else:
            p.setFont(style_font(st, 15 if st == "chrome" else 17, name))
            p.setPen(ink)
            p.drawText(QRectF(r.x() + 14, r.y() + 12, r.width() - 20, 24), Qt.AlignVCenter, name)
            p.setFont(self.f2)
            p.setPen(sub)
            p.drawText(QRectF(r.x() + 14, r.y() + 38, r.width() * 0.52, 44), Qt.TextWordWrap, desc)
            if self.selected:
                fm = QFontMetrics(self.f3)
                lab = _tr("выбран")
                w = fm.horizontalAdvance(lab) + 16
                pill = QRectF(r.x() + 14, r.bottom() - 30, w, 20)
                acc = {"chrome": "#7ff0ff", "lagoon": "#ff8fb1", "aqua": "#ffffff", "memory": "#8fe9ff",
                       "maslenitsa": "#a12339"}.get(st, hexc(T.accent))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(acc))
                p.drawRoundedRect(pill, 10, 10)
                p.setFont(self.f3)
                p.setPen(QColor("#fff5e3") if st == "maslenitsa" else QColor("#0b1426") if st != "normal" else T.on_accent)
                p.drawText(pill, Qt.AlignCenter, lab)
        if self.selected and not self.banner:
            p.setPen(QPen(QColor("#a12339") if st == "maslenitsa" else QColor(255, 255, 255, 230) if st != "normal" else T.accent,
                          2.6 if st == "maslenitsa" else 2.2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        self.rv.paint(p, path, T.accent, 1.0, skin.REVEAL.get(st))
        if st == "maslenitsa":                     # 3.2: на светлом льне золотой край ярче
            self.rv.paint(p, path, T.accent, 0.8, skin.REVEAL.get(st))


def style_page(panel, v):
    """Раздел «Стиль»: карточки стилей и настройки."""
    from PySide6.QtWidgets import QGridLayout
    cat = panel.cat
    grid = QGridLayout()
    grid.setSpacing(10)
    panel.style_cards = {}
    panel.style_grid = grid
    for i, st in enumerate(skin.NAMES):
        c = StyleCard(st)
        c.clicked.connect(lambda name: (cat.set_style(name), panel._style_sync()))
        grid.addWidget(c, i // 2, i % 2)
        panel.style_cards[st] = c
    # Parent each control before setVisible can create a top-level window.
    v.addLayout(grid)
    panel.style_cards["newyear"].setVisible(cat.xmas_show)      # 2.28: появляется, когда включён «Новогодний стиль»
    panel.style_cards["maslenitsa"].setVisible(cat.maslenitsa_show)
    if not cat.xmas_show:
        grid.addWidget(panel.style_cards["maslenitsa"], 2, 1)
    v.addSpacing(8)
    bgs = ["full", "calm", "off"]
    panel.style_bg = Segmented([_tr("Полный"), _tr("Спокойный"), _tr("Выкл")],
                               bgs.index(cat.style_bg) if cat.style_bg in bgs else 0)
    panel.style_bg.changed.connect(lambda i: cat.set_option("style_bg", bgs[i]))
    v.addWidget(Row(_tr("Живой фон"), panel.style_bg, line=False,
                    hint=_tr("плавающие рыбки, пузырьки и кубики на фоне окон")))
    tos = [60, 300, 600]
    panel.style_to = Segmented([_tr("1 мин"), _tr("5 мин"), _tr("10 мин")],
                               tos.index(cat.style_timeout) if cat.style_timeout in tos else 1)
    panel.style_to.changed.connect(lambda i: cat.set_option("style_timeout", tos[i]))
    v.addWidget(Row(_tr("Убрать вещи после музыки"), panel.style_to,
                    hint=_tr("через сколько Тимоша снимет наушники и вернёт всё на место")))
    snd = ["off", "quiet", "on"]
    panel.style_snd = Segmented([_tr("Выкл"), _tr("Тихие"), _tr("Обычные")],
                                snd.index(cat.style_snd) if cat.style_snd in snd else 1)
    panel.style_snd.changed.connect(lambda i: cat.set_option("style_snd", snd[i]))
    v.addWidget(Row(_tr("Звуки стиля"), panel.style_snd,
                    hint=_tr("CHROME X и Аква: включение режима и нажатия; при запуске — тихо, вместе с мяу")))
    panel.style_hp = Toggle(cat.style_hp)
    panel.style_hp.toggled.connect(lambda on: cat.set_option("style_hp", on))
    v.addWidget(Row(_tr("Наушники, когда играет музыка"), panel.style_hp))
    panel.style_night = Toggle(cat.style_night)
    panel.style_night.toggled.connect(lambda on: cat.set_option("style_night", on))
    v.addWidget(Row(_tr("Ночью включать Лагуну"), panel.style_night,
                    hint=_tr("с 22:00 до 7:00, а утром вернётся твой стиль")))
    xmas_block(panel, v)
    maslenitsa_block(panel, v)


def maslenitsa_block(panel, v):
    """3.1: блок «Масленица» внизу страницы «Стиль» — как у Нового года: включаешь стиль, появляется его карточка
    и настройки ниже."""
    cat = panel.cat
    v.addSpacing(10)
    v.addWidget(section_label(_tr("Масленица")))
    enabled = Toggle(cat.maslenitsa_show)
    v.addWidget(Row(_tr("Стиль «Масленица»"), enabled, line=False,
                    hint=_tr("добавит в выбор стилей «Масленица»: косоворотка, самовар, балалайка")))
    rows = []
    outs = ["white", "red", "none"]
    outfit = Segmented([_tr("Белая"), _tr("Красная"), _tr("Без")],
                       outs.index(cat.maslenitsa_outfit) if cat.maslenitsa_outfit in outs else 0)
    outfit.changed.connect(lambda i: cat.set_option("maslenitsa_outfit", outs[i]))
    rows.append(Row(_tr("Наряд"), outfit, hint=_tr("белая косоворотка, красная рубаха или без наряда")))
    hats = ["ochelye", "venok", "kartuz", "none"]
    hat = Segmented([_tr("Очелье"), _tr("Венок"), _tr("Картуз"), _tr("Без")],
                    hats.index(cat.maslenitsa_hat) if cat.maslenitsa_hat in hats else 0)
    hat.changed.connect(lambda i: cat.set_option("maslenitsa_hat", hats[i]))
    rows.append(Row(_tr("Убор под музыку"), hat, hint=_tr("надевает, когда убирает клавиатуру и берёт балалайку")))
    for key, label, hint in (
        ("maslenitsa_treats", "Самовар и блины", "стоят рядом, пока Тимоша работает"),
        ("maslenitsa_music", "Балалайка под музыку", "убирает клавиатуру и самовар, играет сам и качает головой"),
    ):
        toggle = Toggle(getattr(cat, key))
        toggle.toggled.connect(lambda on, attr=key: cat.set_option(attr, on))
        rows.append(Row(_tr(label), toggle, hint=_tr(hint)))
    bgs = ["suns", "signs", "all"]
    bg = Segmented([_tr("Солнышки"), _tr("Знаки"), _tr("Всё")],
                   bgs.index(cat.maslenitsa_bg) if cat.maslenitsa_bg in bgs else 2)
    bg.changed.connect(lambda i: cat.set_option("maslenitsa_bg", bgs[i]))
    rows.append(Row(_tr("Что плывёт по фону окон"), bg, hint=_tr("скорость — переключателем «Живой фон» выше")))
    for key, label, hint in (
        ("maslenitsa_greet", "Поздравить с Масленицей", "на масленичной неделе встретит блинами"),
        ("maslenitsa_auto", "Включать на масленичной неделе", "сам переключится на «Масленицу», а после недели вернёт твой стиль"),
    ):
        toggle = Toggle(getattr(cat, key))
        toggle.toggled.connect(lambda on, attr=key: cat.set_option(attr, on))
        rows.append(Row(_tr(label), toggle, hint=_tr(hint)))
    for row in rows:
        v.addWidget(row)
        row.setVisible(cat.maslenitsa_show)

    def toggle_style(on):
        cat.set_maslenitsa_show(on)
        panel.style_cards["maslenitsa"].setVisible(on)
        for row in rows:
            row.setVisible(on)
        panel._style_sync()

    enabled.toggled.connect(toggle_style)


def xmas_block(panel, v):
    """2.28: блок «Новый год» внизу страницы «Стиль». Включаешь «Новогодний стиль» — в выборе стилей
    появляется карточка «Новогодний», а ниже — его настройки."""
    cat = panel.cat
    v.addSpacing(10)
    v.addWidget(section_label(_tr("Новый год")))
    panel.xmas_show = Toggle(cat.xmas_show)
    panel.xmas_show.toggled.connect(lambda on: (cat.set_xmas_show(on), panel._xmas_sync()))
    v.addWidget(Row(_tr("Новогодний стиль"), panel.xmas_show, line=False,
                    hint=_tr("добавит в выбор стилей «Новогодний»: снег, ёлочка, колпак")))
    rows = []
    outs = ["hat", "antlers", "scarf"]
    panel.xmas_outfit = Segmented([_tr("Колпак"), _tr("Рожки"), _tr("Шарф")],
                                  outs.index(cat.xmas_outfit) if cat.xmas_outfit in outs else 0)
    panel.xmas_outfit.changed.connect(lambda i: cat.set_option("xmas_outfit", outs[i]))
    rows.append(Row(_tr("Наряд"), panel.xmas_outfit))
    panel.xmas_snow = Toggle(cat.xmas_snow)
    panel.xmas_snow.toggled.connect(lambda on: (cat.set_option("xmas_snow", on), panel._xmas_sync()))
    rows.append(Row(_tr("Падающий снег"), panel.xmas_snow, hint=_tr("выключи — снега на экране не будет совсем")))
    amts = ["light", "storm"]
    panel.xmas_amount = Segmented([_tr("Немного"), _tr("Метель")],
                                  amts.index(cat.xmas_amount) if cat.xmas_amount in amts else 0)
    panel.xmas_amount.changed.connect(lambda i: cat.set_option("xmas_amount", amts[i]))
    panel.xmas_amount_row = Row(_tr("Сколько снега"), panel.xmas_amount)
    rows.append(panel.xmas_amount_row)
    panel.xmas_balls = Toggle(cat.xmas_balls)
    panel.xmas_balls.toggled.connect(lambda on: cat.set_option("xmas_balls", on))
    rows.append(Row(_tr("Сугроб и снежки"), panel.xmas_balls,
                    hint=_tr("зажми левую кнопку на сугробе и веди — ком растёт; подбрось — разобьётся о экран")))
    panel.xmas_tree = Toggle(cat.xmas_tree)
    panel.xmas_tree.toggled.connect(lambda on: cat.set_option("xmas_tree", on))
    rows.append(Row(_tr("Ёлочка под музыку"), panel.xmas_tree,
                    hint=_tr("Тимоша достаёт её из-под стола, когда играет музыка или видео")))
    panel.xmas_greet = Toggle(cat.xmas_greet)
    panel.xmas_greet.toggled.connect(lambda on: cat.set_option("xmas_greet", on))
    rows.append(Row(_tr("Поздравить в полночь"), panel.xmas_greet, hint=_tr("салют и «С Новым годом!»")))
    for r in rows:
        v.addWidget(r)
    panel.xmas_rows = rows
    panel._xmas_sync()

# ---------------- ТимошаPlay ----------------
TP_ICONS = (("vinyl", _tr("Пластинка")), ("face", _tr("Мордочка")), ("paw", _tr("Лапка")),
            ("phones", _tr("В наушниках")), ("letters", _tr("Буквы")),
            ("st_chrome", "CHROME X"), ("st_lagoon", _tr("Лагуна")), ("st_aqua", _tr("Аква")), ("st_memory", "T-Memory"))
TP_CATS = (("calm", _tr("Спокойный")), ("happy", _tr("Довольный")), ("smile", _tr("Улыбается")), ("sad", _tr("Грустный")),
           ("style", _tr("Как в стиле")), ("chrome", "CHROME X"), ("lagoon", _tr("Лагуна")), ("aqua", _tr("Аква")),
           ("memory", "T-Memory"))
_tp_pm = {}
# 2.24: эмоция Тимоши в пластинке для каждого стиля (правый клик по варианту — следующая)
TP_MOODS = (("smile", _tr("улыбается")), ("happy", _tr("довольный")), ("laugh", _tr("смеётся")),
            ("calm", _tr("спокойный")), ("think", _tr("думает")), ("sleep", _tr("спит")),
            ("sad", _tr("грустный")), ("music", _tr("под музыку")))
TP_MOOD = {}
TP_STYLES = ("normal", "chrome", "lagoon", "aqua", "memory")


def tp_mood(style):
    m = TP_MOOD.get(style, "smile")
    return m if m in dict(TP_MOODS) else "smile"


def tp_pixmap(key):
    """Тимоша для пластинки: calm / happy / smile / sad (обычный) или стиль — с выбранной эмоцией."""
    from PySide6.QtGui import QPixmap
    if key in TP_STYLES:
        name, style = f"{key}_{tp_mood(key)}", key
    else:
        name, style = (key if key in ("calm", "happy", "smile", "sad") else "smile"), "normal"
    pm = _tp_pm.get(name)
    if pm is None:
        pm = QPixmap(asset_path(f"timoshaplay/cats/{name}.png"))
        if pm.isNull() and key in TP_STYLES:
            pm = QPixmap(asset_path(f"y2k/prev/{key}.png"))
        _tp_pm[name] = pm
        skin.PM_STYLE[pm.cacheKey()] = style
    return pm


def draw_cat_head(p, rect, pm, zoom=0.82, cy=0.445):
    """Голова Тимоши из картинки 440-кадра в прямоугольник (обрезка по голове).
    2.24: заранее уменьшаем качественно (сглаживанием по площади) — без «зубчиков» на маленьких кружках."""
    if pm is None or pm.isNull():
        return
    hp = skin.head_px(pm, max(rect.width(), rect.height()) * p.device().devicePixelRatioF(), zoom, cy)
    p.drawPixmap(rect, hp, QRectF(hp.rect()))


def paint_tp_icon(p, r, kind):
    """Плитка ТимошаPlay в «Сервисах» — пять вариантов на выбор."""
    from PySide6.QtGui import QLinearGradient
    grads = {"vinyl": ("#ffd1d6", "#d9707e", "#7b4bd6"), "face": ("#ffd36e", "#ff8fb1"),
             "paw": ("#b28bff", "#5b3fd6"), "phones": ("#1c2f6b", "#050a1e"), "letters": ("#f4f8ff", "#c3cfe4"),
             "st_chrome": ("#24366e", "#0e1b40", "#050a1e"), "st_lagoon": ("#0f4452", "#062631"),
             "st_aqua": ("#7fe3ff", "#2bb3e6", "#0a7fc0"), "st_memory": ("#12292f", "#071316")}
    cols = grads.get(kind, grads["vinyl"])
    rad = r.width() * 0.28
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 50 if T.dark else 28))
    p.drawPath(path.translated(0, 3))
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    for i, c in enumerate(cols):
        g.setColorAt(i / max(1, len(cols) - 1), QColor(c))
    p.setBrush(g)
    p.drawPath(path)
    p.setClipPath(path)
    if kind == "vinyl":
        skin.paint_vinyl(p, r.center(), r.width() * 0.36, 0, tp_pixmap("happy"), T.accent)
    elif kind == "face":
        draw_cat_head(p, r.adjusted(-r.width() * 0.08, r.height() * 0.02, r.width() * 0.08, r.height() * 0.18),
                      tp_pixmap("smile"), 0.92, 0.47)
    elif kind == "paw":
        k = r.width() * 0.5
        draw_icon(p, "paw", QRectF(r.center().x() - k / 2, r.center().y() - k / 2, k, k), QColor("#ffffff"), 2.4)
    elif kind == "phones":
        draw_cat_head(p, r.adjusted(-r.width() * 0.06, r.height() * 0.04, r.width() * 0.06, r.height() * 0.16),
                      tp_pixmap("chrome"), 0.9, 0.46)
    elif kind.startswith("st_"):
        _tp_icon_style(p, r, kind[3:])
    else:
        f = font(max(9, int(r.width() * 0.3)), QFont.Black)
        p.setFont(f)
        p.setPen(QColor("#2b1d22"))
        p.drawText(r, Qt.AlignCenter, "T·P")
    p.restore()


def _tp_icon_style(p, r, st):
    """2.18: плитки ТимошаPlay в наших стилях."""
    from PySide6.QtGui import QLinearGradient, QConicalGradient
    w = r.width()
    c = r.center()
    if st == "chrome":                        # хромовые буквы и переливающееся кольцо
        cg = QConicalGradient(c, 120)
        for at, col in ((0, "#7ff0ff"), (0.25, "#b28bff"), (0.5, "#ff9be1"), (0.75, "#ffe9a8"), (1, "#7ff0ff")):
            cg.setColorAt(at, QColor(col))
        p.setPen(QPen(QBrush(cg), max(1.5, w * 0.05)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, w * 0.34, w * 0.34)
        f = font(max(8, int(w * 0.26)), QFont.Black)
        p.setFont(f)
        lg = QLinearGradient(QPointF(0, c.y() - w * 0.15), QPointF(0, c.y() + w * 0.15))
        for at, col in ((0, "#f4f8ff"), (0.45, "#c3cfe4"), (0.55, "#8a9ab8"), (1, "#e8efff")):
            lg.setColorAt(at, QColor(col))
        p.setPen(QPen(QBrush(lg), 1))
        p.drawText(r, Qt.AlignCenter, "T·P")
    elif st == "lagoon":                      # неоновая розовая лапка
        k = w * 0.52
        box = QRectF(c.x() - k / 2, c.y() - k / 2, k, k)
        for ww, a in ((5.0, 50), (3.2, 90)):
            draw_icon(p, "paw", box, QColor(255, 143, 177, a), ww)
        draw_icon(p, "paw", box, QColor("#ffd6e4"), 2.0)
        p.setPen(QPen(QColor(95, 243, 230, 120), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(3, 3, -3, -3), w * 0.24, w * 0.24)
    elif st == "aqua":                        # пластинка в геле и пузырьки
        skin.paint_vinyl(p, QPointF(c.x(), c.y() + w * 0.04), w * 0.32, 0, tp_pixmap("happy"), QColor("#ffffff"))
        p.setPen(QPen(QColor(255, 255, 255, 170), 1))
        p.setBrush(QColor(255, 255, 255, 40))
        for fx, fy, rr in ((0.2, 0.3, 0.06), (0.8, 0.22, 0.045), (0.78, 0.74, 0.05)):
            p.drawEllipse(QPointF(r.x() + w * fx, r.y() + w * fy), w * rr, w * rr)
        gl = QLinearGradient(r.topLeft(), QPointF(r.x(), r.y() + w * 0.5))
        gl.setColorAt(0, QColor(255, 255, 255, 120)); gl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(gl))
        p.drawRoundedRect(QRectF(r.x() + w * 0.12, r.y() + 3, w * 0.76, w * 0.42), w * 0.2, w * 0.2)
    else:                                     # T-Memory: экран, развёртка, неоновая лапка
        p.setPen(QPen(QColor(0, 0, 0, 60), 1))
        y = r.y() + 1.5
        while y < r.bottom():
            p.drawLine(QPointF(r.x(), y), QPointF(r.right(), y))
            y += 3
        k = w * 0.5
        box = QRectF(c.x() - k / 2, c.y() - k / 2, k, k)
        for ww, a in ((5.5, 45), (3.4, 90)):
            draw_icon(p, "paw", box, QColor(80, 210, 255, a), ww)
        draw_icon(p, "paw", box, QColor("#8fe9ff"), 2.0)
        path = QPainterPath()
        path.addRoundedRect(r.adjusted(2, 2, -2, -2), w * 0.24, w * 0.24)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(80, 210, 255, 70), 4))
        p.drawPath(path)
        p.setPen(QPen(QColor("#8fe9ff"), 1.4))
        p.drawPath(path)


class TpChoice(Glowing, QWidget):
    """Ряд вариантов с подписями: иконка сервиса или Тимоша в пластинке."""
    changed = Signal(str)

    def __init__(self, items, cur, kind, parent=None, style_fn=None, icon_fn=None, moods=True):
        super().__init__(parent)
        self.items, self.cur, self.kind = list(items), cur, kind
        self.style_fn = style_fn or skin.name
        self.icon_fn = icon_fn or paint_tp_icon       # 2.25: свои иконки (сервис «Игры»)
        self.moods = moods                           # правый клик — другая эмоция (только у ТимошаPlay)
        self.S = 50
        self.cell = 66
        self.cols = min(5, len(self.items))           # 2.18: вариантов стало больше — в несколько рядов
        self.row_h = self.S + 34
        self.hover = -1
        rows = (len(self.items) + self.cols - 1) // self.cols
        self.setFixedSize(self.cell * self.cols, self.row_h * rows)
        self.setCursor(Qt.PointingHandCursor)
        self._glow_init(50)
        self.f = font(10, QFont.DemiBold)

    def set(self, key):
        self.cur = key
        self.update()

    def _box(self, i):
        x = (i % self.cols) * self.cell + (self.cell - self.S) / 2
        return QRectF(x, 4 + (i // self.cols) * self.row_h, self.S, self.S)

    def _at(self, pos):
        col, row = int(pos.x() // self.cell), int(pos.y() // self.row_h)
        if not (0 <= col < self.cols):
            return -1
        i = row * self.cols + col
        return i if 0 <= i < len(self.items) else -1

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        i = self._at(e.position())
        if i != self.hover:
            self.hover = i
            self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.hover = -1
        self.update()

    mood_changed = Signal(str, str)

    def _style_of(self, key):
        if key == "style":
            return self.style_fn()
        return key if key in TP_STYLES else None

    def mouseReleaseEvent(self, e):
        i = self._at(e.position())
        if not (0 <= i < len(self.items)):
            return
        key = self.items[i][0]
        if e.button() == Qt.RightButton:
            st = self._style_of(key) if (self.kind == "cat" and self.moods) else None
            if st is None:
                return
            # 2.24: правый клик по Тимоше в стиле — следующая эмоция (только у выбранного варианта)
            if key != self.cur:
                self.cur = key
                self.changed.emit(key)
            ids = [m for m, _ in TP_MOODS]
            nxt = ids[(ids.index(tp_mood(st)) + 1) % len(ids)]
            TP_MOOD[st] = nxt
            click_sfx()
            self.flash = (i, time.time())
            self.mood_changed.emit(st, nxt)
            self.update()
            return
        click_sfx()
        self.cur = key
        self.update()
        self.changed.emit(self.cur)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        fl = self.__dict__.get("flash")
        for i, (key, label) in enumerate(self.items):
            b = self._box(i)
            if i == self.hover:
                b = b.translated(0, -2)
            sel = key == self.cur
            if self.kind == "icon":
                self.icon_fn(p, b, key)
                shape = QPainterPath()
                shape.addRoundedRect(b, b.width() * 0.28, b.width() * 0.28)
            else:
                shape = QPainterPath()
                shape.addEllipse(b)
                from PySide6.QtGui import QRadialGradient
                st = self._style_of(key) or "normal"
                g = skin.label_grad(st, QPointF(b.center().x() + b.width() * 0.2, b.center().y() + b.height() * 0.25), b.width() / 2)
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawPath(shape)
                p.save()
                p.setClipPath(shape)
                draw_cat_head(p, b, tp_pixmap(self.style_fn() if key == "style" else key))
                p.restore()
            if i == self.hover:
                self.rv.paint(p, shape, T.accent, 0.9, ("#ffffff", "#ffffff"))
            if sel:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(PINK, 2.4))
                if self.kind == "icon":
                    p.drawRoundedRect(b.adjusted(-3.5, -3.5, 3.5, 3.5), b.width() * 0.32, b.width() * 0.32)
                else:
                    p.drawEllipse(b.adjusted(-3.5, -3.5, 3.5, 3.5))
            p.setFont(self.f)
            p.setPen(INK if sel else MUTED)
            if self.moods and fl and fl[0] == i and time.time() - fl[1] < 1.6 and self._style_of(key):
                label = dict(TP_MOODS)[tp_mood(self._style_of(key))]       # на миг — какая эмоция теперь
                QTimer.singleShot(1700, self.update)
            p.drawText(QRectF((i % self.cols) * self.cell, b.bottom() + 6, self.cell, 16), Qt.AlignHCenter | Qt.AlignVCenter, label)



class FoldHint(QWidget):
    """2.24b: подсказка в одну строку; не влезла — по клику подсвечивается и плавно раскрывается целиком
    (как подсказка внизу «Сервисов»). Ещё клик — сворачивается."""
    toggled = Signal()

    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.text, self.open, self.hover = text, False, False
        self.f = font(11)
        self.k = 0.0
        self.setMouseTracking(True)
        self.setFixedHeight(26)
        self._an = QVariantAnimation(self)
        self._an.setDuration(240)
        self._an.setEasingCurve(QEasingCurve.OutCubic)
        self._an.valueChanged.connect(self._step)

    def _full_h(self):
        fm = QFontMetrics(self.f)
        r = fm.boundingRect(QRect(0, 0, max(40, self.width() - 24), 2000), int(Qt.TextWordWrap), self.text)
        return r.height() + 18

    def _fits(self):
        return QFontMetrics(self.f).horizontalAdvance(self.text) <= self.width() - 4

    def _step(self, v):
        self.k = float(v)
        self.setFixedHeight(int(26 + (self._full_h() - 26) * self.k))
        self.toggled.emit()
        self.update()

    def enterEvent(self, e):
        self.hover = True; self.update()

    def leaveEvent(self, e):
        self.hover = False; self.update()

    def mouseReleaseEvent(self, e):
        if not self.open and self._fits():
            return
        self.open = not self.open
        click_sfx()
        self._an.stop()
        self._an.setStartValue(self.k)
        self._an.setEndValue(1.0 if self.open else 0.0)
        self._an.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self.f)
        r = QRectF(self.rect())
        fits = self._fits()
        if self.k > 0.01:
            bg = QColor(T.accent_soft); bg.setAlphaF(min(1.0, self.k))
            pc = QColor(PINK); pc.setAlphaF(min(1.0, self.k))
            p.setPen(QPen(pc, 1)); p.setBrush(bg)
            p.drawRoundedRect(r.adjusted(1, 2, -1, -2), 12, 12)
        elif not fits and self.hover:
            hb = QColor(PINK); hb.setAlphaF(0.14)
            p.setPen(Qt.NoPen); p.setBrush(hb)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 10, 10)
        if self.open or self.k > 0.5:
            p.setPen(INK)
            p.drawText(r.adjusted(12, 6, -12, -6), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, self.text)
        else:
            p.setPen(PINK_D if (not fits and self.hover) else T.hint)
            fm = QFontMetrics(self.f)
            p.drawText(r.adjusted(0, 0, -2, 0), Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(self.text, Qt.ElideRight, int(r.width() - 4)))


class TpPreview(QWidget):
    """«Так будет»: крутящаяся пластинка и плитка в «Сервисах»."""

    def __init__(self, cat, parent=None):
        super().__init__(parent)
        self.cat = cat
        self.setFixedHeight(128)
        self.ang = 0.0
        self.t = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.f1, self.f2 = font(14, QFont.Bold), font(12)

    def showEvent(self, e):
        self.t = time.time()
        self.timer.start(33)

    def hideEvent(self, e):
        self.timer.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        now = time.time()
        self.ang = (self.ang + (now - self.t) * 72) % 360
        self.t = now
        skin.paint_vinyl(p, QPointF(62, 62), 56, self.ang, self.cat.tp_cat_pixmap(), T.accent)
        svc = self.cat.tp_service() or {"key": "tplay", "tp_icon": "vinyl"}
        tile = QRectF(150, 22, 56, 56)
        paint_tp_icon(p, tile, svc.get("tp_icon") or "vinyl")
        p.setFont(self.f1)
        p.setPen(INK)
        p.drawText(QRectF(220, 24, self.width() - 224, 22), Qt.AlignVCenter, "ТимошаPlay")
        p.setFont(self.f2)
        p.setPen(MUTED)
        n = len(self.cat.tplay.tracks) if self.cat.tplay is not None else 0
        from player import tracks_word
        p.drawText(QRectF(220, 48, self.width() - 224, 18), Qt.AlignVCenter, f"{n} {tracks_word(n)}")
        p.drawText(QRectF(150, 88, self.width() - 154, 18), Qt.AlignVCenter, _tr("так выглядит плитка в «Сервисах»"))


def tplay_page(panel, v):
    """Настройки ТимошаPlay: иконка, Тимоша в пластинке, «вместо «Мои треки»»."""
    cat = panel.cat
    panel.tp_prev = TpPreview(cat)
    v.addWidget(panel.tp_prev)
    v.addSpacing(6)
    v.addWidget(section_label(_tr("Иконка сервиса")))
    svc = cat.tp_service()
    panel.tp_icon = TpChoice(TP_ICONS, (svc or {}).get("tp_icon") or "vinyl", "icon")
    panel.tp_icon.changed.connect(lambda k: (cat.set_tp_icon(k), panel.tp_prev.update()))
    v.addWidget(panel.tp_icon)
    v.addSpacing(4)
    v.addWidget(section_label(_tr("Тимоша в пластинке")))
    panel.tp_cat = TpChoice(TP_CATS, cat.tp_cat, "cat", style_fn=cat.eff_style)
    panel.tp_cat.changed.connect(lambda k: (cat.set_option("tp_cat", k), panel.tp_prev.update()))
    panel.tp_cat.mood_changed.connect(lambda st, m: (cat.set_tp_mood(st, m), panel.tp_prev.update()))
    v.addWidget(panel.tp_cat)
    fh = FoldHint(_tr("«Как в стиле» — в очках в CHROME X, в наушниках в Лагуне, с капельками в Акве. "
                      "Правый клик по Тимоше в стиле — другая эмоция"))
    fh.toggled.connect(lambda: panel._resize_page())
    v.addWidget(fh)
    panel.tp_rep = Toggle(cat.tp_replace)
    panel.tp_rep.toggled.connect(cat.set_tp_replace)
    v.addWidget(Row(_tr("Показывать вместо «Мои треки»"), panel.tp_rep,
                    hint=_tr("вкладка в плеере станет «ТимошаPlay»")))


class StyleNote(QWidget):
    """«Сейчас действует стиль…» на странице «Внешний вид» и «?» с объяснением."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(44)
        self.f = font(12, QFont.DemiBold)
        self.flash_t = 0.0
        self.q_hover = False
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def flash(self):
        self.flash_t = time.time()
        self.timer.start(33)

    def _tick(self):
        if time.time() - self.flash_t > 1.2:
            self.timer.stop()
        self.update()

    def _q(self):
        return QRectF(self.width() - 30, self.height() / 2 - 10, 20, 20)

    def mouseMoveEvent(self, e):
        hov = self._q().adjusted(-4, -4, 4, 4).contains(e.position())
        if hov != self.q_hover:
            self.q_hover = hov
            self.update()
            if hov:
                from PySide6.QtWidgets import QToolTip
                QToolTip.showText(self.mapToGlobal(self._q().bottomLeft().toPoint()),
                                  _tr("Тему и цвет задаёт стиль. Чтобы настроить их самому, включи стиль "
                                      "«Обычный» в разделе «Стиль»."), self)

    def leaveEvent(self, e):
        self.q_hover = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 2, -1, -2)
        k = max(0.0, 1.0 - (time.time() - self.flash_t) / 1.2)
        bg = QColor(T.accent_soft)
        p.setPen(QPen(QColor(PINK) if k > 0 else QColor(T.line), 1.2 + 1.2 * k))
        p.setBrush(bg)
        p.drawRoundedRect(r, 12, 12)
        p.setFont(self.f)
        p.setPen(INK)
        name = STYLE_INFO.get(skin.name(), ("",))[0]
        p.drawText(r.adjusted(12, 0, -40, 0), Qt.AlignVCenter,
                   QFontMetrics(self.f).elidedText(_tr("Включён стиль «{s}» — тема и цвет только в «Обычном»").format(s=name),
                                                   Qt.ElideRight, int(r.width() - 52)))
        q = self._q()
        p.setPen(QPen(PINK if self.q_hover else MUTED, 1.6))
        p.setBrush(QColor(PINK) if self.q_hover else Qt.NoBrush)
        p.drawEllipse(q)
        p.setPen(T.on_accent if self.q_hover else MUTED)
        p.setFont(font(12, QFont.Bold))
        p.drawText(q, Qt.AlignCenter, "?")


class AboutPaw(QWidget):
    """2.17: лапка в шапке настроек — кнопка «Обо мне». Тёплое свечение «дышит»,
    при наведении — ярче, крупнее и дышит чаще. Цвет свой, во всех стилях одинаковый."""
    clicked = Signal()
    S = 84                                # 2.25: с запасом — свечение больше не обрезается краем
    HIT = 26                              # нажимается только сам кружок, а не весь квадрат

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.S, self.S)
        self.setToolTip(_tr("О Тимоше ♥"))
        self.setMouseTracking(True)
        self.hover = False
        self.k = 0.0                      # плавность наведения 0..1
        self.press_k = 0.0
        self.ph = 0.0                     # фаза «дыхания»
        self.t = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

    def showEvent(self, e):
        self.t = time.time()
        self.timer.start(33)

    def hideEvent(self, e):
        self.timer.stop()

    def _inside(self, pt):
        d = pt - QPointF(self.S / 2, self.S / 2)
        return d.x() * d.x() + d.y() * d.y() <= self.HIT * self.HIT

    def mouseMoveEvent(self, e):
        h = self._inside(e.position())
        if h != self.hover:
            self.hover = h
            self.setCursor(Qt.PointingHandCursor if h else Qt.ArrowCursor)

    def leaveEvent(self, e):
        self.hover = False

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self._inside(e.position()):
            self.press_k = 1.0
        else:
            e.ignore()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._inside(e.position()):
            self.clicked.emit()

    def _tick(self):
        now = time.time()
        dt = max(0.001, min(0.08, now - self.t))
        self.t = now
        want = 1.0 if self.hover else 0.0
        self.k += (want - self.k) * min(1.0, dt * (10.0 if want > self.k else 4.0))
        self.press_k = max(0.0, self.press_k - dt * 5)
        self.ph += dt * (2 * math.pi / (2.8 - 1.7 * self.k))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.S / 2, self.S / 2)
        breath = 0.5 + 0.5 * math.sin(self.ph)
        k = self.k
        sc = 1.0 + 0.14 * k - 0.08 * self.press_k
        # свечение
        rr = min(17 * sc + 6 + 6 * breath, self.S / 2 - 7)
        g = QRadialGradient(c, rr + 6)
        g.setColorAt(0.0, QColor(255, 196, 140, int(110 + 90 * k + 40 * breath)))
        g.setColorAt(0.55, QColor(244, 166, 180, int(55 + 60 * k + 30 * breath)))
        g.setColorAt(1.0, QColor(244, 166, 180, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, rr + 6, rr + 6)
        # кружок
        r0 = 17 * sc
        bg = QRadialGradient(QPointF(c.x(), c.y() - 4), r0 * 1.3)
        bg.setColorAt(0, QColor(255, 226, 190, int(150 + 90 * k)))
        bg.setColorAt(1, QColor(244, 166, 180, int(110 + 100 * k)))
        p.setBrush(bg)
        p.drawEllipse(c, r0, r0)
        ring = QColor(255, 214, 160, int(90 + 120 * breath * (0.6 + 0.4 * k)))
        p.setPen(QPen(ring, 1.6))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, r0 + 3 + 2 * breath, r0 + 3 + 2 * breath)
        ic = 20 * sc
        draw_icon(p, "paw", QRectF(c.x() - ic / 2, c.y() - ic / 2, ic, ic),
                  QColor(140, 70, 60) if k < 0.5 else QColor(120, 50, 50))
        p.end()


class SettingsPanel(Card):
    """Настройки Тимоши: сверху размер и волшебная кнопка, ниже плитки разделов;
    клик по плитке — раздел со стрелкой «назад»."""
    CW = 420
    TITLES = {"gen": _tr("Общие"), "look": _tr("Внешний вид"), "beh": _tr("Поведение"), "mic": _tr("Микрофон"),
              "rem": _tr("Напоминалки"), "chat": _tr("Чат"), "key": _tr("Ключик для Тимоши"),
              "style": _tr("Стиль Тимоши"), "tplay": "ТимошаPlay", "games": _tr("Игры"),
              "notes": _tr("Заметки")}
    ICONS = {"gen": "gen", "look": "palette", "beh": "eye", "mic": "mic", "rem": "bell", "chat": "chat"}
    SITE = "https://developers.sber.ru/studio/workspaces"

    def __init__(self, cat):
        super().__init__(self.CW, 520, popup=False)
        self._outside_timer = QTimer(self)
        self._outside_timer.timeout.connect(self._poll_outside)
        from PySide6.QtWidgets import QScrollArea
        self.cat = cat
        self.page = "home"
        self.f_title = font(19, QFont.Bold)
        self.pages = {}
        self.b_close = IconButton("close", 28, self, bg=SOFT, fg=MUTED, icon_size=15, stroke=2.4)
        self.b_close.clicked.connect(self.float_out)
        self.b_back = IconButton("back", 32, self, bg=SOFT, fg=T.icon, icon_size=17, stroke=2.4)
        self.b_back.clicked.connect(self._go_back)
        self.back_to_services = False     # страницу ТимошаPlay открыли из «Сервисов» — назад вернёмся туда
        self.back_to_games = False        # 2.25: настройки игр открыли из меню игр — назад вернёмся туда
        self.back_to_notes = False        # 2.26: настройки заметок открыли из окна заметок — назад туда
        self.b_back.setToolTip(_tr("Назад"))
        self.about_paw = AboutPaw(self)          # 2.17: лапка — «Обо мне»
        self.about_paw.clicked.connect(self._about)
        self.scroll = SmoothScroll(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        themed(self.scroll, lambda: "QScrollArea{background:transparent;border:none;}" + SCROLL_CSS())
        self.holder = QWidget()
        self.holder.setStyleSheet("background:transparent;")
        self.holder_v = QVBoxLayout(self.holder)
        self.holder_v.setContentsMargins(0, 0, 0, 0)
        self.holder_v.setSpacing(0)
        self.scroll.setWidget(self.holder)
        self.scroll.viewport().setStyleSheet("background:transparent;")
        self._build_home()
        self._build_gen()
        self._build_look()
        self._build_beh()
        self._build_mic()
        self._build_rem()
        style_page(self, self._page("style"))
        tplay_page(self, self._page("tplay"))
        import games as _G                       # 2.25: настройки сервиса «Игры»
        _G.games_page(self, self._page("games"))
        import notes as _N                       # 2.26: настройки сервиса «Заметки»
        _N.notes_page(self, self._page("notes"))
        if cat.chat_enabled:
            self._build_chat()
            self._build_key()
        self.holder_v.addStretch(1)
        self.show_page("home")

    def showEvent(self, e):
        super().showEvent(e)
        self._shown_at = time.time()
        if not self.cat.input_listeners:
            self._outside_timer.start(40)

    def hideEvent(self, e):
        self._outside_timer.stop()
        super().hideEvent(e)

    def _poll_outside(self):
        import winsys
        if time.time() - self._shown_at > 0.3 and winsys.mouse_down():
            self.dismiss_on_desktop_click(time.time())

    def dismiss_on_desktop_click(self, pressed_at):
        if not self.isVisible() or self.closing or pressed_at < self._shown_at:
            return
        if QApplication.activePopupWidget() or QApplication.activeModalWidget():
            return
        if not self.card.contains(self.mapFromGlobal(QCursor.pos())):
            self.float_out(dy=40, ms=320)

    # ---------- помощники ----------
    def _page(self, name):
        w = QWidget()
        w.setStyleSheet("background:transparent;")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.pages[name] = w
        self.holder_v.addWidget(w)
        w.hide()
        return v

    @staticmethod
    def _nearest(vals, v):
        return min(range(len(vals)), key=lambda i: abs(vals[i] - v))

    def _slider(self, lo, hi, step, width=150, value_label=True):
        sw = QWidget()
        sl = QHBoxLayout(sw)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(10)
        s = QSlider(Qt.Horizontal)
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setPageStep(step * 2)
        s.setFixedWidth(width)
        themed(s, SLIDER_CSS)
        s.setCursor(Qt.PointingHandCursor)
        sl.addWidget(s)
        lab = None
        if value_label:
            lab = QLabel()
            lab.setFont(font(12, QFont.DemiBold))
            themed(lab, lambda: "color:%s;background:transparent;" % hexc(T.text))
            lab.setFixedWidth(40)
            lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            sl.addWidget(lab)
        return sw, s, lab

    @staticmethod
    def _pill(label, icon, width=118, **kw):
        b = PillButton(label, icon, **kw)
        b.setFixedSize(width, 34)
        return b

    # ---------- главная ----------
    def _build_home(self):
        from PySide6.QtWidgets import QGridLayout
        v = self._page("home")
        sw, self.size_sl, self.size_lab = self._slider(50, 250, 5)
        self.size_sl.valueChanged.connect(self._size)
        v.addWidget(Row(_tr("Размер"), sw, line=False))
        v.addSpacing(4)
        self.magic = MagicButton()
        self.magic.clicked.connect(self.cat.magic_click)
        v.addWidget(self.magic)
        v.addSpacing(12)
        self.style_banner = StyleCard("normal", banner=True)
        self.style_banner.clicked.connect(lambda _: self.show_page("style"))
        v.addWidget(self.style_banner)
        v.addSpacing(12)
        grid = QGridLayout()
        grid.setSpacing(10)
        names = ["gen", "look", "beh", "mic", "rem"] + (["chat"] if self.cat.chat_enabled else [])
        self.tiles = {}
        for i, name in enumerate(names):
            t = Tile(self.ICONS[name], self.TITLES[name])
            t.clicked.connect(lambda n=name: self.show_page(n))
            grid.addWidget(t, i // 2, i % 2)
            self.tiles[name] = t
        v.addLayout(grid)
        v.addSpacing(14)
        btns = QHBoxLayout()
        btns.setSpacing(10)
        tray_btn = PillButton(_tr("Свернуть в трей"), "tray")
        tray_btn.clicked.connect(self.cat.hide_to_tray)
        quit_btn = PillButton(_tr("Выйти"), "power", danger=True)
        quit_btn.clicked.connect(self.cat.quit_app)
        btns.addWidget(tray_btn, 3)
        btns.addWidget(quit_btn, 2)
        v.addLayout(btns)

    def _subtitles(self):
        cat = self.cat
        eng = _tr("Яндексе") if cat.engine == "yandex" else "Google"
        gen = _tr("Ищет в {eng}").format(eng=eng) + (_tr(" · автозапуск") if cat.autostart_enabled() else "")
        th = {"light": _tr("Светлая"), "dark": _tr("Тёмная"), "system": _tr("Как Windows")}.get(cat.theme_mode, "")
        look = f"{th} · {ACCENTS.get(cat.accent, ACCENTS['pink'])[0].lower()}"
        if cat.opacity < 0.99:
            look += f" · {int(round(cat.opacity * 100))}%"
        if cat.eff_style() != "normal":
            look = _tr("цвета задаёт стиль") + (f" · {int(round(cat.opacity * 100))}%" if cat.opacity < 0.99 else "")
        beh = []
        if cat.antics:
            beh.append(_tr("Шалит"))
        if cat.dnd:
            beh.append(_tr("не мешает в играх"))
        beh = " · ".join(beh) or _tr("Грустит через {n} мин").format(n=cat.idle_min)
        mic = (_tr("Вкл · ") + (cat.mic_device or _tr("по умолчанию"))) if cat.mic_on else _tr("Выключен")
        n = len(cat.reminders.upcoming())
        rem = (_tr("Нет активных") if n == 0 else (_tr("{n} активная") if n % 10 == 1 and n % 100 != 11 else _tr("{n} активных")).format(n=n))
        rem += _tr(" · мяукает") if cat.meow else _tr(" · без звука")
        subs = {"gen": gen, "look": look, "beh": beh, "mic": mic, "rem": rem}
        if cat.chat_enabled:
            subs["chat"] = _tr("Запоминает") if (cat.chat_btn and cat.mem_suggest) else _tr("Не запоминает")
        for name, t in self.tiles.items():
            t.sub = subs.get(name, "")
            t.update()
        st = cat.eff_style()
        txt = _tr("сейчас: ") + STYLE_INFO[st][0]
        if st != cat.style:
            txt += _tr(" · ночная")
        self.style_banner.sub_text = txt + _tr(" · нажми, чтобы сменить")
        self.style_banner.update()

    def _look_lock(self):
        """В стилях тема и цвет не нужны — блёклые и не нажимаются; работают только в «Обычном»."""
        st = skin.styled()
        self.style_note.setVisible(st)
        for row in (self.theme_row, self.accent_row):
            row.setEnabled(not st)
            eff = row.graphicsEffect()
            if st:
                if eff is None:
                    eff = QGraphicsOpacityEffect(row)
                    row.setGraphicsEffect(eff)
                eff.setOpacity(0.38)
            elif eff is not None:
                eff.setOpacity(1.0)

    def _style_note_flash(self):
        """В стиле тема и цвет не видны сразу — подсвечиваем подсказку."""
        if skin.styled():
            self.style_note.show()
            self.style_note.flash()

    def _style_sync(self):
        cat = self.cat
        for st, c in getattr(self, "style_cards", {}).items():
            c.selected = st == cat.style
            c.update()
        self.update()

    def _xmas_sync(self):
        """2.28: строки «Нового года» видны, только когда стиль включён; «Сколько снега» — только со снегом."""
        cat = self.cat
        on = bool(cat.xmas_show)
        for r in getattr(self, "xmas_rows", ()):
            r.setVisible(on)
        if hasattr(self, "xmas_amount_row"):
            self.xmas_amount_row.setVisible(on and bool(cat.xmas_snow))
        c = getattr(self, "style_cards", {}).get("newyear")
        if c is not None:
            c.setVisible(on)
        folk = self.style_cards.get("maslenitsa")
        if folk is not None:
            self.style_grid.removeWidget(folk)
            self.style_grid.addWidget(folk, 3 if on else 2, 0 if on else 1)
        self._style_sync()

    # ---------- «Общие» ----------
    def _build_gen(self):
        from winsys import ACTIONS
        v = self._page("gen")
        cat = self.cat
        import i18n
        self.auto = Toggle(cat.autostart_enabled())
        self.auto.toggled.connect(cat.set_autostart)
        v.addWidget(Row(_tr("Запускать вместе с Windows"), self.auto, line=False))
        self.tray_t = Toggle(cat.start_tray)
        self.tray_t.toggled.connect(lambda on: cat.set_option("start_tray", on))
        v.addWidget(Row(_tr("Запускать в трее"), self.tray_t,
                        hint=_tr("и при старте Windows · позвать — клик по значку")))
        self.top_t = Toggle(cat.on_top)
        self.top_t.toggled.connect(cat.set_on_top)
        v.addWidget(Row(_tr("Поверх всех окон"), self.top_t))
        self.snap_t = Toggle(cat.snap_corners)
        self.snap_t.toggled.connect(lambda on: cat.set_option("snap_corners", on))
        v.addWidget(Row(_tr("Прилипать к углам экрана"), self.snap_t,
                        hint=_tr("отпусти Тимошу у угла — он плавно встанет туда, над панелью задач")))
        self.hover_t = Toggle(cat.hover_open)
        self.hover_t.toggled.connect(lambda on: cat.set_option("hover_open", on))
        v.addWidget(Row(_tr("Облачка при наведении"), self.hover_t,
                        hint=_tr("задержи курсор на Тимоше — сами откроются облачка (или плеер)")))
        self.player_edge_dock = Toggle(cat.player_edge_dock)
        self.player_edge_dock.toggled.connect(lambda on: cat.set_option("player_edge_dock", on))
        v.addWidget(Row(_tr("Чёлка у края экрана"), self.player_edge_dock,
                        hint=_tr("превращать плеер в чёлку у верхнего или нижнего края")))
        v_ = cat.settings.value("weather_chip", True)                     # 2.26.4: погода в облачках — по желанию
        self.wchip_t = Toggle(v_ is True or str(v_).lower() in ("true", "1"))
        self.wchip_t.toggled.connect(cat.set_weather_chip)
        v.addWidget(Row(_tr("Показывать погоду"), self.wchip_t,             # 2.26.6: понятнее, чем «Окошко погоды в облачках»
                        hint=_tr("температура и город над Тимошей, когда открыты облачка")))
        eng = ["yandex", "google"]
        self.engine = Segmented([_tr("Яндекс"), "Google"], eng.index(cat.engine) if cat.engine in eng else 0)
        self.engine.changed.connect(lambda i: cat.set_option("engine", eng[i]))
        v.addWidget(Row(_tr("Искать в"), self.engine))
        self.ui_lang = Segmented(["Русский", "English"], 1 if i18n.LANG == "en" else 0)
        self.ui_lang.changed.connect(lambda i: cat.set_ui_lang(("ru", "en")[i]))
        v.addWidget(Row("Язык / Language", self.ui_lang,
                        hint=_tr("весь интерфейс и реплики Тимоши · Тимоша перезапустится")))
        if cat.chat_enabled:
            langs = ["ru-RU", "en-US"]
            self.lang = Segmented([_tr("Русский"), "English"], langs.index(cat.voice_lang) if cat.voice_lang in langs else 0)
            self.lang.changed.connect(lambda i: cat.set_voice_lang(langs[i]))
            v.addWidget(Row(_tr("Язык голосового ввода"), self.lang))
        self.click = Segmented([_tr("Сервисы") if cat.svc_btn else _tr("Плеер"), _tr("Облачка")], 1 if cat.click_swap else 0)
        self.click.changed.connect(lambda i: cat.set_option("click_swap", i == 1))
        v.addWidget(Row(_tr("Левый клик по Тимоше"), self.click, hint=_tr("правый клик — наоборот")))
        self.svc_seg = Segmented([_tr("Музыка"), _tr("Сервисы")], 1 if cat.svc_btn else 0)   # 2.26.6: сразу под «Левым кликом»
        self.svc_seg.changed.connect(lambda i: cat.set_svc_btn(i == 1))
        v.addWidget(Row(_tr("Кнопка в облачках"), self.svc_seg,
                        hint=_tr("плеер или сервисы — и в облачке, и по клику на Тимошу")))
        # горячие клавиши — свёрнуты
        body = QWidget()
        bv = QVBoxLayout(body)
        bv.setContentsMargins(10, 0, 0, 8)
        bv.setSpacing(0)
        self.key_widgets = []
        for name, label in ACTIONS:
            if name == "chat" and not cat.chat_enabled:
                continue
            kc = KeyCapture(cat, name)
            self.key_widgets.append(kc)
            r = Row(label, kc, line=False)
            r.layout().setContentsMargins(0, 4, 0, 4)
            bv.addWidget(r)
        bv.addWidget(small_label(_tr("Нажми на сочетание, потом новые клавиши. Esc — отмена, Backspace — убрать. "
                                 "Работает в любой программе.")))
        self.keys_exp = Expander(_tr("Горячие клавиши"), body)
        self.keys_exp.toggled.connect(lambda _: self._resize_page())
        v.addWidget(self.keys_exp)
        v.addWidget(body)
        # перенести
        bw = QWidget()
        bl = QHBoxLayout(bw)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        b_exp = self._pill(_tr("Сохранить"), "download", 112)
        b_imp = self._pill(_tr("Загрузить"), "upload", 112)
        b_exp.setToolTip(_tr("Сохранить копию в файл"))
        b_imp.setToolTip(_tr("Загрузить копию из файла"))
        b_exp.clicked.connect(self._export)
        b_imp.clicked.connect(self._import)
        bl.addWidget(b_exp)
        bl.addWidget(b_imp)
        v.addWidget(Row(_tr("Перенести Тимошу"), bw, hint=_tr("копия настроек, напоминалок и памяти — в файл")))
        self.move_note = NoteBar()
        self.move_note.hide()
        v.addWidget(self.move_note)
        b_log = self._pill(_tr("Открыть"), "folder", 112)
        b_log.setToolTip(_tr("Папка с журналом Тимоши"))
        b_log.clicked.connect(self._open_log)
        v.addWidget(Row(_tr("Журнал Тимоши"), b_log,
                        hint=_tr("если Тимоша вдруг пропал — пришли файл timosha.log из этой папки")))
        # сбросить
        self.reset_btn = PillButton(_tr("Сбросить настройки"), "reset", danger=True)
        self.reset_btn.clicked.connect(lambda: self._confirm_reset(True))
        self.confirm = ConfirmBox(_tr("Сбросить все настройки?"),
                                  _tr("Всё вернётся в прежний вид — как при первом запуске. Напоминалки и память "
                                  "о тебе останутся: Тимоша всё сохранит 🐾"), _tr("Сбросить"))
        self.confirm.yes.connect(self.cat.reset_settings)
        self.confirm.no.connect(lambda: self._confirm_reset(False))
        self.confirm.hide()
        v.addSpacing(10)
        v.addWidget(self.reset_btn)
        v.addWidget(self.confirm)
        v.addSpacing(10)
        v.addWidget(small_label(_tr("Тимоша ") + cat.VERSION, 11, "hint", align=Qt.AlignCenter))

    def _keys_summary(self):
        from winsys import combo_text
        cat = self.cat
        k = combo_text(cat.hotkey_keys.get("toggle"))
        more = sum(1 for kk, vv in cat.hotkey_keys.items() if vv and kk != "toggle" and
                   (kk != "chat" or cat.chat_enabled))
        if not k:
            return _tr("заданы: {n}").format(n=more) if more else _tr("не заданы")
        return k.replace(" + ", "+") + (_tr(" и ещё {n}").format(n=more) if more else "")

    def _confirm_reset(self, on):
        self.reset_btn.setVisible(not on)
        self.confirm.setVisible(on)
        self._resize_page()

    def _export(self):
        """Окно настроек — всплывающее: если открыть выбор файла прямо из него, оно закрывается
        и «утаскивает» диалог за собой. Поэтому сначала прячем настройки, потом — окно Windows."""
        self.hide()
        QTimer.singleShot(150, self._export_dialog)

    def _import(self):
        self.hide()
        QTimer.singleShot(150, self._import_dialog)

    def _dialog_parent(self):
        self.cat.raise_()
        self.cat.activateWindow()
        return self.cat

    @staticmethod
    def _docs():
        from PySide6.QtCore import QStandardPaths
        return QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or os.path.expanduser("~")

    def _export_dialog(self):
        start = os.path.join(self._docs(), _tr("Тимоша_%s.json") % time.strftime("%d.%m.%Y"))
        path, _ = QFileDialog.getSaveFileName(self._dialog_parent(), _tr("Сохранить Тимошу"), start, _tr("Тимоша (*.json)"))
        if path:
            if not path.lower().endswith(".json"):
                path += ".json"
            if self.cat.export_settings(path):
                self.move_note.show_note(_tr("Сохранено: ") + path, ok=True, path=path)
            else:
                self.move_note.show_note(_tr("Не получилось сохранить файл"), ok=False)
        self.cat.reopen_settings("gen")

    def _open_log(self):
        import applog
        try:
            os.startfile(applog.log_dir())
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(applog.log_dir()))

    def _import_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self._dialog_parent(), _tr("Загрузить Тимошу"), self._docs(), _tr("Тимоша (*.json)"))
        if path:
            err = self.cat.import_settings(path)          # при успехе Тимоша перезапустится
            if not err:
                return
            self.move_note.show_note(err, ok=False)
        self.cat.reopen_settings("gen")

    # ---------- «Внешний вид» ----------
    def _build_look(self):
        v = self._page("look")
        cat = self.cat
        self.style_note = StyleNote()
        self.style_note.setVisible(skin.styled())
        v.addWidget(self.style_note)
        modes = ["light", "dark", "system"]
        self.theme = Segmented([_tr("Светлая"), _tr("Тёмная"), _tr("Как Windows")], modes.index(cat.theme_mode)
                               if cat.theme_mode in modes else 0)
        self.theme.changed.connect(lambda i: (cat.set_theme(mode=modes[i]), self._style_note_flash()))
        self.theme_row = Row(_tr("Тема"), self.theme, line=False)
        v.addWidget(self.theme_row)
        self.accent = Swatches(cat.accent)
        self.accent.changed.connect(lambda k: (cat.set_theme(accent=k), self._style_note_flash()))
        self.accent_row = Row(_tr("Цвет"), self.accent)
        v.addWidget(self.accent_row)
        sw, self.op_sl, self.op_lab = self._slider(30, 100, 5, 130)
        self.op_sl.valueChanged.connect(self._opacity)
        v.addWidget(Row(_tr("Прозрачность"), sw))

    # ---------- «Поведение» ----------
    def _build_beh(self):
        v = self._page("beh")
        cat = self.cat
        self.antics_t = Toggle(cat.antics)
        self.antics_t.toggled.connect(lambda on: cat.set_option("antics", on))
        v.addWidget(Row(_tr("Шалить, когда скучно"), self.antics_t, line=False,
                        hint=_tr("умывается, чешет ушко, ловит муху, зевает")))
        self.laugh = Toggle(cat.laugh_on)
        self.laugh.toggled.connect(lambda on: cat.set_option("laugh_on", on))
        v.addWidget(Row(_tr("Смеяться вместе со мной"), self.laugh, hint=_tr("когда слышит в микрофоне «ха-ха»")))
        self.meow_hi_t = Toggle(cat.meow_hello)
        self.meow_hi_t.toggled.connect(lambda on: cat.set_option("meow_hello", on))
        v.addWidget(Row(_tr("Мяукать при запуске и уходе"), self.meow_hi_t,
                        hint=_tr("когда здоровается и когда прощается")))
        self.dnd_t = Toggle(cat.dnd)
        self.dnd_t.toggled.connect(cat.set_dnd)
        v.addWidget(Row(_tr("Не мешать"), self.dnd_t, hint=_tr("прятаться, когда игра или видео на весь экран")))
        self.wstart_t = Toggle(cat.weather_on_start)          # 2.26.3: к остальным переключателям
        self.wstart_t.toggled.connect(lambda on: cat.set_option("weather_on_start", on))
        v.addWidget(Row(_tr("Говорить погоду при запуске"), self.wstart_t,
                        hint=_tr("после «соскучился», второй репликой · город — в шестерёнке окна погоды")))
        em = ["sleepy", "sad", "kind"]
        self.eyes = Segmented([_tr("Сонный"), _tr("Грустный"), _tr("Добрый")], em.index(cat.eyes_mode) if cat.eyes_mode in em else 1)
        self.eyes.changed.connect(lambda i: cat.set_option("eyes_mode", em[i]))
        v.addWidget(Row(_tr("Настроение"), self.eyes, hint=_tr("каким Тимоша сидит за работой")))
        idle = [1, 3, 10]
        self.idle = Segmented([_tr("1 мин"), _tr("3 мин"), _tr("10 мин")], self._nearest(idle, cat.idle_min))
        self.idle.changed.connect(lambda i: cat.set_option("idle_min", idle[i]))
        v.addWidget(Row(_tr("Грустит, если скучно"), self.idle))
        lv = ["off", "some", "often"]
        self.comments = Segmented([_tr("Нет"), _tr("Иногда"), _tr("Часто")], lv.index(cat.music_talk) if cat.music_talk in lv else 2)
        self.comments.changed.connect(lambda i: cat.set_option("music_talk", lv[i]))
        v.addWidget(Row(_tr("Комментировать песни"), self.comments))

    # ---------- «Микрофон» ----------
    def _build_mic(self):
        from PySide6.QtWidgets import QComboBox
        v = self._page("mic")
        cat = self.cat
        self.mic_on = Toggle(cat.mic_on)
        self.mic_on.toggled.connect(cat.set_mic)
        v.addWidget(Row(_tr("Микрофон"), self.mic_on, line=False))
        sw = QWidget()
        sl = QHBoxLayout(sw)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(8)
        self.sens_sl = QSlider(Qt.Horizontal)
        self.sens_sl.setRange(0, 100)
        self.sens_sl.setFixedWidth(120)
        themed(self.sens_sl, SLIDER_CSS)
        self.sens_sl.setCursor(Qt.PointingHandCursor)
        self.sens_sl.valueChanged.connect(lambda x: cat.set_sens_level(x / 100))
        sl.addWidget(small_label(_tr("тихо"), 11, "hint", wrap=False))
        sl.addWidget(self.sens_sl)
        sl.addWidget(small_label(_tr("чутко"), 11, "hint", wrap=False))
        v.addWidget(Row(_tr("Чувствительность"), sw))
        self.dev = QComboBox()
        self.dev.setFixedWidth(200)
        self.dev.setFont(font(12))
        self.dev.setCursor(Qt.PointingHandCursor)
        themed(self.dev, COMBO_CSS)
        self.dev.activated.connect(self._dev_picked)
        v.addWidget(Row(_tr("Какой микрофон"), self.dev))
        self.meter = MicMeter(cat)
        v.addWidget(Row(_tr("Проверка"), self.meter, hint=_tr("скажи что-нибудь — полоска дойдёт до метки")))

    def _fill_devices(self):
        import audio
        self.dev.blockSignals(True)
        self.dev.clear()
        self.dev.addItem(_tr("Как в Windows (по умолчанию)"), "")
        names = [n for _, n in audio.input_devices()]
        for n in names:
            self.dev.addItem(n, n)
        cur = self.cat.mic_device
        if cur and cur not in names:
            self.dev.addItem(cur + _tr(" (не подключён)"), cur)
        i = self.dev.findData(cur or "")
        self.dev.setCurrentIndex(max(0, i))
        self.dev.setToolTip(self.dev.currentText())
        self.dev.blockSignals(False)

    def _dev_picked(self, i):
        self.cat.set_mic_device(self.dev.itemData(i) or "")
        self.dev.setToolTip(self.dev.currentText())

    # ---------- «Напоминалки» ----------
    def _build_rem(self):
        v = self._page("rem")
        cat = self.cat
        self.meow_t = Toggle(cat.meow)
        self.meow_t.toggled.connect(lambda on: cat.set_option("meow", on))
        v.addWidget(Row(_tr("Мяукать при напоминании"), self.meow_t, line=False))
        sw = QWidget()
        sl = QHBoxLayout(sw)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(8)
        self.meow_sl = QSlider(Qt.Horizontal)
        self.meow_sl.setRange(0, 100)
        self.meow_sl.setFixedWidth(130)
        themed(self.meow_sl, SLIDER_CSS)
        self.meow_sl.setCursor(Qt.PointingHandCursor)
        self.meow_sl.valueChanged.connect(lambda x: cat.set_option("meow_vol", x / 100))
        test = IconButton("play", 30, bg=SOFT, fg=T.icon, icon_size=14, stroke=2.2)
        test.setToolTip(_tr("Послушать"))
        test.clicked.connect(lambda: cat.play_meow(force=True))
        sl.addWidget(self.meow_sl)
        sl.addWidget(test)
        v.addWidget(Row(_tr("Громкость мяу"), sw, hint=_tr("общая для всех мяу")))
        snooze = REMINDER_SNOOZE_MINUTES
        self.snooze_t = Segmented([_tr("{minutes} мин").format(minutes=m) for m in snooze],
                                  snooze.index(cat.remind_snooze))
        self.snooze_t.changed.connect(lambda i: cat.set_option("remind_snooze", snooze[i]))
        v.addWidget(Row(_tr("Откладывать на"), self.snooze_t))
        self.again = Segmented([_tr("Нет"), _tr("1 мин"), _tr("5 мин")], {0: 0, 1: 1, 5: 2}.get(cat.remind_again, 0))
        self.again.changed.connect(lambda i: cat.set_option("remind_again", (0, 1, 5)[i]))
        v.addWidget(Row(_tr("Напоминать снова"), self.again, hint=_tr("пока не нажмёшь «Готово»")))

    # ---------- «Чат» ----------
    def _build_chat(self):
        v = self._page("chat")
        cat = self.cat
        self.chat_btn_t = Toggle(cat.chat_btn)
        self.chat_btn_t.toggled.connect(cat.set_chat_button)
        v.addWidget(Row(_tr("Кнопка «Поболтать»"), self.chat_btn_t, line=False,
                        hint=_tr("выключи, если чат не нужен — облачко пропадёт")))
        self.mem_t = Toggle(cat.mem_suggest)
        self.mem_t.toggled.connect(lambda on: cat.set_option("mem_suggest", on))
        v.addWidget(Row(_tr("Запоминать сам"), self.mem_t, hint=_tr("имя и то, что ты о себе рассказываешь")))
        me_btn = self._pill(_tr("Открыть"), "user", 112)
        me_btn.clicked.connect(lambda: (self.hide(), cat.open_chat(about=True)))
        self.me_row = Row(_tr("Что Тимоша о тебе знает"), me_btn, hint=" ")
        v.addWidget(self.me_row)
        self.forget_btn = self._pill(_tr("Забыть"), "trash", 112, danger=True)
        self.forget_btn.clicked.connect(lambda: self._forget_ask(True))
        v.addWidget(Row(_tr("Забыть всё обо мне"), self.forget_btn, hint=_tr("имя, факты и разговор в чате")))
        self.forget_confirm = ConfirmBox(_tr("Забыть всё о тебе?"), "", _tr("Забыть"))
        self.forget_confirm.yes.connect(self._forget_all)
        self.forget_confirm.no.connect(lambda: self._forget_ask(False))
        self.forget_confirm.hide()
        v.addWidget(self.forget_confirm)
        self.forget_note = NoteBar()
        self.forget_note.hide()
        v.addWidget(self.forget_note)
        key_btn = self._pill(_tr("Открыть"), "key", 112)
        key_btn.clicked.connect(lambda: self.show_page("key"))
        self.key_row = Row(_tr("Ключик для Тимоши"), key_btn, hint=_tr("нужен, чтобы болтать"))
        v.addWidget(self.key_row)

    def _build_key(self):
        """Страница ключа: состояние (есть / нет), «Заменить», «Удалить», «Открыть сайт».
        Новый ключ сначала проверяется — старый работает, пока новый не подтвердится."""
        v = self._page("key")
        self.key_mode = "none"
        self.key_check = KeyCheck()
        self.key_check.done.connect(self._key_checked)
        self.key_status = StatusBox()
        v.addWidget(self.key_status)
        v.addSpacing(12)
        self.key_steps = QLabel(
            _tr("1. Зайди на <b>developers.sber.ru</b> и войди по Сбер ID.<br>"
            "2. Создай проект <b>GigaChat API</b> (тариф для физлиц бесплатный).<br>"
            "3. Нажми <b>«Получить ключ»</b> и скопируй <b>Ключ авторизации</b>."))
        self.key_steps.setWordWrap(True)
        self.key_steps.setFont(font(13))
        self.key_steps.setTextFormat(Qt.RichText)
        themed(self.key_steps, lambda: "color:%s;background:transparent;" % hexc(T.body))
        v.addWidget(self.key_steps)
        self.key_new_lab = small_label(_tr("Новый ключик"), 12, "hint")
        v.addWidget(self.key_new_lab)
        self.key_gap = QWidget()
        self.key_gap.setFixedHeight(8)
        v.addWidget(self.key_gap)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText(_tr("Вставь ключ авторизации"))
        self.key_edit.setFixedHeight(40)
        self.key_edit.setFont(font(13))
        themed(self.key_edit, _field_css)
        self.key_edit.returnPressed.connect(self._save_key)
        v.addWidget(self.key_edit)
        v.addSpacing(10)
        self.key_save = PillButton(_tr("Сохранить ключик"), "check", primary=True)
        self.key_save.clicked.connect(self._save_key)
        v.addWidget(self.key_save)
        # ключ есть: «Заменить» и «Удалить»
        self.key_have = QWidget()
        hl = QHBoxLayout(self.key_have)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        b_rep = PillButton(_tr("Заменить"), "edit")
        b_rep.clicked.connect(lambda: self._key_state("replace"))
        b_del = PillButton(_tr("Удалить"), "trash", danger=True)
        b_del.clicked.connect(lambda: self._key_del(True))
        hl.addWidget(b_rep)
        hl.addWidget(b_del)
        v.addWidget(self.key_have)
        v.addSpacing(10)
        # нижний ряд: «Отмена» (при замене) и «Открыть сайт»
        low = QWidget()
        ll = QHBoxLayout(low)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(10)
        self.key_cancel = PillButton(_tr("Отмена"), "close")
        self.key_cancel.clicked.connect(lambda: self._key_state("have"))
        site = PillButton(_tr("Открыть сайт"), "link")
        site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.SITE)))
        ll.addStretch(1)
        ll.addWidget(self.key_cancel, 3)
        ll.addWidget(site, 3)
        ll.addStretch(1)
        v.addWidget(low)
        self.key_confirm = ConfirmBox(_tr("Удалить ключик?"), _tr("Тимоша перестанет отвечать в чате, пока ты не добавишь новый. "
                                      "Память о тебе останется."), _tr("Удалить"))
        self.key_confirm.yes.connect(self._key_delete)
        self.key_confirm.no.connect(lambda: self._key_del(False))
        self.key_err = ConfirmBox(_tr("Этот ключик не подошёл"), "", None)
        v.addSpacing(10)
        v.addWidget(self.key_confirm)
        v.addWidget(self.key_err)
        v.addSpacing(10)
        self.key_note = small_label(_tr("Ключик хранится только на этом компьютере в зашифрованном виде."))
        v.addWidget(self.key_note)

    def _key_state(self, mode):
        """none — ключа нет; have — есть; replace — вводим новый (старый пока работает)."""
        self.key_mode = mode
        has = bool(self.cat.chat_key())
        if mode == "have" and not has:
            mode = self.key_mode = "none"
        at = float(self.cat.settings.value("chat_key_at", 0) or 0)
        when = time.strftime(_tr("добавлен %d.%m.%Y"), time.localtime(at)) if at else _tr("добавлен")
        if mode == "none":
            self.key_status.set(False, _tr("Ключика нет"), _tr("вставь новый — и можно болтать"))
        elif mode == "replace":
            self.key_status.set(True, _tr("Ключик загружен"), _tr("сейчас работает старый"))
        else:
            self.key_status.set(True, _tr("Ключик загружен"), when + _tr(" · хранится зашифрованным"))
        entering = mode in ("none", "replace")
        self.key_steps.setVisible(mode == "none")
        self.key_new_lab.setVisible(mode == "replace")
        self.key_gap.setVisible(mode == "replace")
        self.key_edit.setVisible(entering)
        self.key_save.setVisible(entering)
        self.key_save.label = _tr("Сохранить новый") if mode == "replace" else _tr("Сохранить ключик")
        self.key_save.dim = False
        self.key_save.update()
        self.key_have.setVisible(mode == "have")
        self.key_cancel.setVisible(mode == "replace")
        self.key_confirm.hide()
        self.key_err.hide()
        self.key_note.setText(_tr("Старый ключик остаётся, пока Тимоша не проверит новый.") if mode == "replace"
                              else _tr("Ключик хранится только на этом компьютере в зашифрованном виде."))
        themed(self.key_note, lambda: "color:%s;background:transparent;" % hexc(T.hint))
        if entering:
            self.key_edit.clear()
            self.key_edit.setFocus()
        if self.page == "key":
            self._resize_page()

    def _key_del(self, on):
        self.key_confirm.setVisible(on)
        self._resize_page()

    def _key_delete(self):
        self.cat.set_chat_key("")
        self._key_state("none")
        self._key_row_hint()

    def _me_hint(self):
        """«Егор · 7 фактов» / «пока ничего»."""
        if getattr(self, "me_row", None) is None or self.me_row.hint_lab is None:
            return
        pr = self.cat.profile or {}
        n = len(pr.get("facts", []))
        parts = [pr["name"]] if pr.get("name") else []
        if n:
            parts.append(_tr("фактов: {n}").format(n=n))
        self.me_row.hint_lab.setText(" · ".join(parts) or _tr("пока ничего"))

    def _forget_ask(self, on):
        if on:
            pr = self.cat.profile or {}
            n = len(pr.get("facts", []))
            what = _tr("имя") if pr.get("name") else ""
            if n:
                what = (what + _tr(", ") if what else "") + _tr("фактов: {n}").format(n=n)
            self.forget_confirm.text_lab.setText(
                _tr("Тимоша забудет {what} и сегодняшний разговор. Вернуть не получится — разве что из копии "
                    "«Перенести Тимошу». Настройки, напоминалки и ключик останутся.").format(what=what or _tr("всё")))
            self.forget_note.hide()
        self.forget_confirm.setVisible(on)
        self._resize_page()

    def _forget_all(self):
        self.cat.forget_all()
        self.forget_confirm.hide()
        self.forget_note.show_note(_tr("Готово, начинаем знакомство заново 🐾"))
        self._me_hint()
        self._resize_page()

    def _key_row_hint(self):
        if getattr(self, "key_row", None) is not None and self.key_row.hint_lab is not None:
            self.key_row.hint_lab.setText(_tr("✓ загружен") if self.cat.chat_key() else _tr("нужен, чтобы болтать"))

    def _save_key(self):
        key = self.key_edit.text().strip()
        if len(key) < 20:
            self._key_error(_tr("Это не похоже на ключ — скопируй «Ключ авторизации» целиком."))
            return
        self.key_save.dim = True
        self.key_save.label = _tr("Проверяю…")
        self.key_save.update()
        self.key_err.hide()

        def work():
            from chat import GigaChat, ChatError
            err = ""
            try:
                GigaChat(key)._auth()
            except ChatError as e:
                err = str(e) if "ключ" in str(e) else "net:" + str(e)
            except Exception as e:
                err = "net:" + str(e)
            self.key_check.done.emit(key, err)
        threading.Thread(target=work, daemon=True).start()

    def _key_error(self, text):
        self.key_err.text_lab.setText(text)
        self.key_err.show()
        self.key_save.dim = False
        self.key_save.label = _tr("Сохранить новый") if self.key_mode == "replace" else _tr("Сохранить ключик")
        self.key_save.update()
        self._resize_page()

    def _key_checked(self, key, err):
        if err and not err.startswith("net:"):
            old = _tr("Старый ключик на месте, чат работает.") if self.key_mode == "replace" else ""
            self._key_error(_tr("Проверь, что скопирован именно «Ключ авторизации». ") + old)
            return
        replaced = self.key_mode == "replace"
        self.cat.settings.setValue("chat_key_at", time.time())
        self.cat.set_chat_key(key)
        self._key_state("have")
        self._key_row_hint()
        if err:          # проверить не удалось (нет интернета) — сохранили, проверим при первом сообщении
            self.key_status.set(True, _tr("Ключик сохранён"), _tr("проверю, когда будет интернет"))
        else:
            self.key_status.set(True, _tr("Ключик заменён") if replaced else _tr("Ключик загружен"),
                                _tr("проверен · Тимоша на связи 🐾"))
            if not replaced:
                QTimer.singleShot(1100, lambda: (self.hide(), self.cat.open_chat()))

    # ---------- переключение страниц ----------
    def _content_h(self, name):
        w = self.pages[name]
        lay = w.layout()
        width = self.CW - 44 - 8
        if lay.hasHeightForWidth():
            return lay.totalHeightForWidth(width)
        return lay.totalSizeHint().height()

    def _max_h(self):
        scr = QGuiApplication.screenAt(self.cat.mapToGlobal(QPoint(0, 0))) if self.cat else None
        scr = scr or QGuiApplication.primaryScreen()
        return max(360, min(680, scr.availableGeometry().height() - 120))

    def _resize_page(self, animate=False):
        name = self.page
        max_h = self._max_h()
        h = min(max_h, 64 + self._content_h(name) + (32 if skin.name() == "maslenitsa" else 18))
        an = self.__dict__.get("_h_anim")
        if an is not None:
            an.stop()
        if animate and self.isVisible() and abs(h - self.card.height()) > 2:
            if an is None:
                an = self._h_anim = QVariantAnimation(self)
                an.setDuration(240)
                an.setEasingCurve(QEasingCurve.InOutCubic)
                an.valueChanged.connect(self._set_card_h)
            start = int(self.card.height())
            an.blockSignals(True)
            an.setStartValue(start)
            an.setEndValue(h)
            an.setCurrentTime(0)
            an.blockSignals(False)
            an.start()
            return
        if not self.isVisible():
            self.setFixedSize(self.CW + 24, max_h + 24 + self.ARROW)
        self._set_card_h(h)

    def _set_card_h(self, h):
        # Меняем контур внутри прозрачного окна: Windows не пересоздаёт поверхность на каждом кадре.
        top = self.height() - h - 24 - self.ARROW + 8
        if self.cat is not None:
            visible, self.arrow = place_above(self, self.cat, self.width(), int(h) + 24 + self.ARROW)
            surface, _ = place_above(self, self.cat, self.width(), self.height())
            top = visible.y() - surface.y() + 8
        self.card = QRectF(12, top, self.CW, h)
        c = self.card
        self.scroll.setGeometry(int(c.x() + 22), int(c.y() + 62), int(c.width() - 36), int(c.height() - (86 if skin.name() == "maslenitsa" else 72)))
        self.b_close.move(int(c.right() - 40), int(c.y() + 14))
        self.b_back.move(int(c.x() + 18), int(c.y() + 14))
        self.about_paw.move(int(c.x() + 39 - AboutPaw.S / 2), int(c.y() + 36 - AboutPaw.S / 2))
        self.update()

    def _fade_page(self, w):
        """Новая страница мягко проявляется (и заголовок вместе с ней)."""
        if w is None or not self.isVisible():
            return
        old = self.__dict__.get("_pg_eff")
        if old is not None:
            try:
                retire_anim(old[1])
                old[0].setGraphicsEffect(None)
            except RuntimeError:
                pass
        if w.graphicsEffect() is not None:
            return
        eff = QGraphicsOpacityEffect(w)
        eff.setOpacity(0.0)
        w.setGraphicsEffect(eff)
        an = QVariantAnimation(self)
        an.setDuration(260)
        an.setEasingCurve(QEasingCurve.OutCubic)
        an.setStartValue(0.0)
        an.setEndValue(1.0)

        def step(v):
            try:
                eff.setOpacity(v)
                self._title_k = v
                self.update(0, int(self.card.y()), self.width(), 70)
            except RuntimeError:
                pass

        def done():
            try:
                w.setGraphicsEffect(None)
            except RuntimeError:
                pass
            self._pg_eff = None
            self._title_k = 1.0
            self.update()
        an.valueChanged.connect(step)
        an.finished.connect(done)
        self._pg_eff = (w, an)
        an.start()

    def _go_back(self):
        if self.page == "notes" and (self.back_to_notes or self.back_to_services):
            to_notes = self.back_to_notes
            self.back_to_notes = self.back_to_services = False
            cat = self.cat
            self.float_out()
            QTimer.singleShot(240, cat.open_notes if to_notes else (lambda: cat.music.open_over(cat, mode="services")))
            return
        if self.page == "games" and (self.back_to_games or self.back_to_services):
            to_menu = self.back_to_games
            self.back_to_games = self.back_to_services = False
            cat = self.cat
            self.float_out()
            QTimer.singleShot(240, cat.open_games_menu if to_menu else (lambda: cat.music.open_over(cat, mode="services")))
            return
        if self.page == "tplay" and self.back_to_services:
            self.back_to_services = False
            cat = self.cat
            self.float_out()
            QTimer.singleShot(240, lambda: cat.music.open_over(cat, mode="services"))
            return
        self.show_page("chat" if self.page == "key" else "home")

    def show_page(self, name):
        import applog
        applog.step("настройки: " + name)
        if name == "key" and "key" not in self.pages:
            name = "home"
        self.page = name
        if name == "mic":
            self._fill_devices()
        if name == "gen":
            self.keys_exp.summary = self._keys_summary()
            self._confirm_reset(False)
        if name == "key":
            self._key_state("have" if self.cat.chat_key() else "none")
        if name == "style":
            self._style_sync()
        if name == "look":
            self._look_lock()
        if name == "games":
            import games as _G
            _G.sync_games_page(self)
        if name == "notes":
            import notes as _N
            _N.sync_notes_page(self)
        if name == "tplay":
            svc = self.cat.tp_service()
            self.tp_icon.set((svc or {}).get("tp_icon") or "vinyl")
            self.tp_cat.set(self.cat.tp_cat)
            self.tp_rep.set_on(self.cat.tp_replace, emit=False)
        if name == "chat":
            self._key_row_hint()
            self._me_hint()
            self.forget_confirm.hide()
            self.forget_note.hide()
        self._fade_page(self.pages.get(name))
        for n, w in self.pages.items():
            w.setVisible(n == name)
        self.b_back.setVisible(name != "home")
        self.about_paw.setVisible(name == "home")
        if name == "home":
            self._subtitles()
        self.scroll.verticalScrollBar().setValue(0)
        self._resize_page(animate=True)
        if name == "key" and self.key_mode != "have":
            self.key_edit.setFocus()

    def _about(self):
        self.float_out()
        QTimer.singleShot(180, self.cat.open_about)

    def open_over(self, cat, page="home"):
        if page not in ("tplay", "games", "notes"):
            self.back_to_services = False
        if page != "notes":
            self.back_to_notes = False
        if page != "games":
            self.back_to_games = False
        self.sync()
        self.show_page(page)
        visible_height = int(self.card.height()) + 24 + self.ARROW
        pos, self.arrow = place_above(self, cat, self.width(), visible_height)
        pos -= QPoint(0, int(self.card.top()) - 8)
        self._tail_snap(cat, pos)
        self.float_in(pos)

    def mousePressEvent(self, e):
        if e.position().y() < self.card.top() - 8:
            self.float_out()
            return
        super().mousePressEvent(e)

    def sync_svc_btn(self):
        """2.26.6: «Кнопка в облачках» и первый вариант «Левого клика» всегда говорят одно и то же."""
        cat = self.cat
        self.svc_seg.set_index(1 if cat.svc_btn else 0)
        self.click.set_options([_tr("Сервисы") if cat.svc_btn else _tr("Плеер"), _tr("Облачка")])
        self.click.set_index(1 if cat.click_swap else 0)

    def sync(self):
        cat = self.cat
        self.size_sl.blockSignals(True)
        self.size_sl.setValue(int(round(cat.size_percent() / 5) * 5))
        self.size_sl.blockSignals(False)
        self.size_lab.setText(f"{self.size_sl.value()}%")
        self.op_sl.blockSignals(True)
        self.op_sl.setValue(int(round(cat.opacity * 100 / 5) * 5))
        self.op_sl.blockSignals(False)
        self.op_lab.setText(f"{self.op_sl.value()}%")
        for sl, val in ((self.sens_sl, cat.sens_level()), (self.meow_sl, cat.meow_vol)):
            sl.blockSignals(True)
            sl.setValue(int(round(val * 100)))
            sl.blockSignals(False)
        self.mic_on.set_on(cat.mic_on, emit=False)
        self.top_t.set_on(cat.on_top, emit=False)
        self.snap_t.set_on(cat.snap_corners, emit=False)
        self.hover_t.set_on(cat.hover_open, emit=False)
        self.player_edge_dock.set_on(cat.player_edge_dock, emit=False)
        self.wchip_t.set_on(cat.weather_chip_on(), emit=False)
        self.sync_svc_btn()
        self.auto.set_on(cat.autostart_enabled(), emit=False)
        self.tray_t.set_on(cat.start_tray, emit=False)
        self.style_hp.set_on(cat.style_hp, emit=False)
        self.style_night.set_on(cat.style_night, emit=False)
        self.style_snd.set_index(["off", "quiet", "on"].index(cat.style_snd) if cat.style_snd in ("off", "quiet", "on") else 1)
        self._style_sync()
        if cat.chat_enabled:
            self.chat_btn_t.set_on(cat.chat_btn, emit=False)
            self.mem_t.set_on(cat.mem_suggest, emit=False)
        self._subtitles()

    def _size(self, v):
        self.size_lab.setText(f"{v}%")
        self.cat.set_size_percent(v)

    def _opacity(self, v):
        self.op_lab.setText(f"{v}%")
        self.cat.set_opacity(v / 100)

    def paint_content(self, p):
        c = self.card
        if self.page == "home":
            pc = QPointF(c.x() + 22 + 17, c.y() + 36)            # лапку рисует AboutPaw
            title, x = _tr("Настройки Тимоши"), pc.x() + 27
        else:
            title, x = self.TITLES[self.page], c.x() + 60
        p.setFont(dfont(19) if skin.styled() else self.f_title)
        p.setPen(INK)
        tk = self.__dict__.get("_title_k", 1.0)
        p.setOpacity(tk)
        p.drawText(QRectF(x + 8 * (1 - tk), c.y() + 20, 300, 32), Qt.AlignVCenter, title)
        p.setOpacity(1.0)
