# -*- coding: utf-8 -*-
"""2.26.6: паспорт exe для Windows (версия, имя «Timosha Desktop»).

Запускается из «Собрать TimoshaDesktop.bat» перед PyInstaller и пишет два файла:
installer/version_full.txt и installer/version_lite.txt. Благодаря им в Диспетчере задач,
в свойствах файла и в уведомлениях Windows виден «Timosha Desktop», а не «TimoshaDesktop.exe».
Номер версии берётся из desk_cat.py (строка VERSION = "..."), руками ничего менять не нужно.
"""
import os, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

TPL = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}), prodvers=({v}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041904B0', [
      StringStruct('CompanyName', 'Sharker'),
      StringStruct('FileDescription', '{name}'),
      StringStruct('FileVersion', '{dot}'),
      StringStruct('InternalName', '{exe}'),
      StringStruct('LegalCopyright', 'Sharker'),
      StringStruct('OriginalFilename', '{exe}.exe'),
      StringStruct('ProductName', '{name}'),
      StringStruct('ProductVersion', '{dot}')])]),
    VarFileInfo([VarStruct('Translation', [0x0419, 1200])])
  ]
)
"""


def main():
    src = open(os.path.join(ROOT, "desk_cat.py"), encoding="utf-8").read()
    dot = re.search(r'^VERSION\s*=\s*"([\d.]+)"', src, re.M).group(1)
    iss = open(os.path.join(HERE, "timosha.iss"), encoding="utf-8-sig").read()
    if not re.search(r'^#define AppVersion "' + re.escape(dot) + r'"\s*$', iss, re.M):
        raise SystemExit("Версия installer/timosha.iss отличается от desk_cat.py")
    nums = [int(x) for x in dot.split(".")][:4]
    nums += [0] * (4 - len(nums))
    v = ", ".join(map(str, nums))
    for fname, name, exe in (("version_full.txt", "Timosha Desktop", "TimoshaDesktop"),
                             ("version_lite.txt", "Timosha Desktop Lite", "TimoshaDesktop-Lite")):
        with open(os.path.join(HERE, fname), "w", encoding="utf-8") as f:
            f.write(TPL.format(v=v, dot=dot, name=name, exe=exe))
    print("Паспорт exe: Timosha Desktop", dot)


if __name__ == "__main__":
    main()
