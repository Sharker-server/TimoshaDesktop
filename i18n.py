# -*- coding: utf-8 -*-
"""Язык интерфейса Тимоши: русский (как написано в коде) или английский (словарь EN в i18n_en.py).
Язык читается из настроек один раз при запуске; при смене Тимоша перезапускается."""
import os

APP = os.environ.get("TIMOSHA_APP", "TimoshaDesktop")
LANG = "ru"
try:
    from PySide6.QtCore import QSettings
    LANG = QSettings(APP, APP).value("ui_lang", "ru") or "ru"
except Exception:
    pass
if LANG not in ("ru", "en"):
    LANG = "ru"

EN = {}
if LANG == "en":
    try:
        from i18n_en import EN
    except Exception:
        EN = {}


def _tr(s):
    """Перевод строки интерфейса (по русскому тексту). Нет перевода — остаётся как есть."""
    if LANG == "ru" or not isinstance(s, str):
        return s
    return EN.get(s, s)
