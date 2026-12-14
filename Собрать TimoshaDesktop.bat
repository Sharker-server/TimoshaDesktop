@echo off
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Сначала запусти «Запустить Тимошу.bat».
    goto fail
)
"%PY%" -m pip install -r requirements-lock.txt -r installer\build-lock.txt || goto fail
"%PY%" -m pip check || goto fail
"%PY%" installer\build.py || goto fail
pause
exit /b 0
:fail
echo Ошибка сборки. Не публикуй файлы из незавершённых папок.
pause
exit /b 1
