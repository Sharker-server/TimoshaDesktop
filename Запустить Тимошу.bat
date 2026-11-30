@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem --- уже всё установлено: просто запускаем ---
if exist ".venv\installed_v4.flag" if exist ".venv\Scripts\pythonw.exe" goto run

rem --- ищем настоящий Python (а не заглушку из Microsoft Store) ---
set "PY="
py -3 -c "import sys" >nul 2>nul && set "PY=py -3"
if not defined PY (
    python -c "import sys" >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo.
    echo Python не установлен. Сейчас откроется страница загрузки.
    echo  1. Скачай и запусти установщик Python.
    echo  2. ВНИЗУ первого окна поставь галочку "Add python.exe to PATH".
    echo  3. Нажми "Install Now", а потом снова запусти этот файл.
    echo.
    start "" "https://www.python.org/downloads/windows/"
    pause
    exit /b
)

echo Ставлю нужные библиотеки, это займёт минуту-две...
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if not exist ".venv\Scripts\python.exe" (
    echo Не получилось создать окружение Python.
    pause
    exit /b
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt
if errorlevel 1 (
    echo Не получилось установить библиотеки. Проверь интернет и попробуй ещё раз.
    pause
    exit /b
)
type nul > ".venv\installed_v4.flag"

:run
start "" ".venv\Scripts\pythonw.exe" timosha_ai.py
