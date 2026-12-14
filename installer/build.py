"""Build both editions in a fresh directory. Only publish a complete pair."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "installer"


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def compiler():
    for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if key not in os.environ:
            continue
        base = Path(os.environ[key])
        if key == "LOCALAPPDATA":
            base /= "Programs"
        exe = base / "Inno Setup 6" / "ISCC.exe"
        if exe.is_file():
            return exe
    raise SystemExit("Для сборки нужен Inno Setup 6.7.3 (https://jrsoftware.org/isdl.php)")


def verify(folder, lite):
    from PyInstaller.archive.readers import CArchiveReader
    exe = folder / (folder.name + ".exe")
    modules = CArchiveReader(str(exe)).open_embedded_archive("PYZ.pyz").toc
    for name in ("desk_cat", "ui", "player", "audio", "chat", "voice_input"):
        expected = not lite or name not in ("chat", "voice_input")
        if (name in modules) != expected:
            raise RuntimeError(f"Ошибка комплектации {folder.name}: {name}")
    for source in (ROOT / "assets").rglob("*"):
        if source.is_file() and sha(source) != sha(folder / "_internal" / source.relative_to(ROOT)):
            raise RuntimeError(f"Повреждён ресурс {source}")


def main():
    if sys.version_info < (3, 11) or sys.maxsize <= 2**32:
        raise SystemExit("Нужен 64-битный Python 3.11 или выше")
    iscc = compiler()
    run(sys.executable, TOOLS / "make_version.py")
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT, prefix="build-") as tmp:
        stage = Path(tmp)
        payload = stage / "dist"
        sums = []
        for lite in (False, True):
            name = "TimoshaDesktop" + ("-Lite" if lite else "")
            kind = "lite" if lite else "full"
            entry = "timosha_lite.py" if lite else "timosha_ai.py"
            exclude = ["--exclude-module", "chat", "--exclude-module", "voice_input"] if lite else []
            run(sys.executable, "-m", "PyInstaller", "--distpath", payload,
                "--workpath", stage / "build", "--specpath", stage, "--noconsole", "--onedir",
                "--name", name, "--icon", ROOT / "assets/icon.ico",
                "--version-file", TOOLS / f"version_{kind}.txt", "--add-data", f"{ROOT / 'assets'};assets",
                "--hidden-import", "pycaw.pycaw", "--hidden-import", "comtypes.client",
                *exclude, ROOT / entry)
            verify(payload / name, lite)
            run(iscc, "/Q", *(["/DLITE"] if lite else []), f"/DPayload={payload}",
                f"/O{payload}", TOOLS / "timosha.iss")
            setup = payload / (name + "-Setup.exe")
            if setup.stat().st_size <= 0:
                raise RuntimeError(setup)
            sums.append(f"{sha(setup)}  {setup.name}\n")
        (payload / "SHA256SUMS.txt").write_text("".join(sums), encoding="ascii")
        shutil.copy2(ROOT / "Как установить Тимошу.txt", payload)
        target = output / ("Timosha-" + stage.name)
        payload.rename(target)
    print("Готово!", target)
    os.startfile(target)


if __name__ == "__main__":
    main()
