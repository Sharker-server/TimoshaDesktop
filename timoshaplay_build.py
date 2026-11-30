# -*- coding: utf-8 -*-
"""Собирает ТимошаPlay — статичный авторский плейлист.

Кладёшь музыку в папку «ТимошаPlay\\Музыка» (рядом с этим файлом), запускаешь «Собрать ТимошаPlay.bat».
Скрипт копирует треки в assets\\timoshaplay\\music, берёт из файлов название и исполнителя и пишет
assets\\timoshaplay\\playlist.json. Порядок — по имени файла (01_, 02_ …).
Потом собери Тимошу заново («Собрать TimoshaDesktop.bat») — плейлист попадёт в программу и установщик.
"""
import datetime, json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "ТимошаPlay", "Музыка")
DST = os.path.join(HERE, "assets", "timoshaplay")
EXT = (".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wav", ".wma")


def from_name(fn):
    base = os.path.splitext(fn)[0]
    base = re.sub(r"^\d{1,3}[\s._-]+", "", base).replace("_", " ").strip()
    m = re.match(r"^(.+?)\s+[-–—]\s+(.+)$", base)
    return (m.group(2).strip(), m.group(1).strip()) if m else (base, "")


def tags(path):
    """(название, исполнитель, длительность в секундах) из тегов, если есть mutagen."""
    try:
        import mutagen
        f = mutagen.File(path, easy=True)
    except Exception:
        return None, None, 0
    if f is None:
        return None, None, 0

    def first(k):
        v = f.get(k) if hasattr(f, "get") else None
        return str(v[0]).strip() if v else None
    dur = int(getattr(getattr(f, "info", None), "length", 0) or 0)
    return first("title"), first("artist"), dur


def main():
    if not os.path.isdir(SRC):
        os.makedirs(SRC, exist_ok=True)
        print("Создал папку", SRC, "— положи туда музыку и запусти ещё раз.")
        return 1
    files = sorted((f for f in os.listdir(SRC) if f.lower().endswith(EXT)), key=str.lower)
    if not files:
        print("В папке «ТимошаPlay\\Музыка» нет музыки (mp3, m4a, flac, ogg, wav).")
        return 1
    music = os.path.join(DST, "music")
    if os.path.isdir(music):
        shutil.rmtree(music)
    os.makedirs(music)
    tracks, total = [], 0
    for i, fn in enumerate(files, 1):
        ext = os.path.splitext(fn)[1].lower()
        out = f"{i:03d}{ext}"
        shutil.copy2(os.path.join(SRC, fn), os.path.join(music, out))
        t0, a0 = from_name(fn)
        t, a, dur = tags(os.path.join(SRC, fn))
        tracks.append({"file": out, "title": t or t0, "artist": a or a0, "duration": dur})
        total += dur
        print(f"  {i:>3}. {t or t0}" + (f" — {a or a0}" if (a or a0) else ""))
    data = {"title": "ТимошаPlay", "built": datetime.date.today().isoformat(), "tracks": tracks}
    with open(os.path.join(DST, "playlist.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    mins = total // 60
    n = len(tracks)
    word = "трек" if n % 10 == 1 and n % 100 != 11 else ("трека" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "треков")
    print(f"\nГотово: {n} {word}" + (f", {mins // 60} ч {mins % 60} мин" if total else "") + ".")
    print("Теперь собери Тимошу заново — «Собрать TimoshaDesktop.bat».")
    return 0


if __name__ == "__main__":
    sys.exit(main())
