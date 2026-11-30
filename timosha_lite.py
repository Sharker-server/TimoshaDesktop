# -*- coding: utf-8 -*-
"""TimoshaDesktop Lite — без облачка «Поболтать» и без кода чата."""
import os
os.environ["TIMOSHA_APP"] = "TimoshaDesktop-Lite"          # язык интерфейса читается из настроек этой версии
import desk_cat  # noqa: E402

if __name__ == "__main__":
    desk_cat.main(chat=False)
