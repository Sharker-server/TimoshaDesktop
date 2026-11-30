@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Собрать ТимошаPlay
echo.
echo  ТимошаPlay — собираю плейлист из папки «ТимошаPlay\Музыка»
echo.
set PY=python
if exist ".venv\Scripts\python.exe" set PY=".venv\Scripts\python.exe"
%PY% -m pip install --quiet mutagen >nul 2>nul
%PY% timoshaplay_build.py
echo.
pause
