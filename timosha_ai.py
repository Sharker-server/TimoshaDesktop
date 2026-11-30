# -*- coding: utf-8 -*-
"""TimoshaDesktop — полная версия (с чатом «Поболтать» через GigaChat)."""
import os
os.environ["TIMOSHA_APP"] = "TimoshaDesktop"          # язык интерфейса читается из настроек этой версии
import desk_cat  # noqa: E402

if __name__ == "__main__":
    desk_cat.main(chat=True)
