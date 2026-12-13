@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\installed_v4.flag" (
    echo Сначала один раз запусти "Запустить Тимошу.bat".
    pause
    exit /b
)
".venv\Scripts\python.exe" -m pip install pyinstaller

".venv\Scripts\python.exe" "installer\make_version.py"

echo.
rem 2.4: программа собирается папкой (onedir) — быстрее запуск, меньше ложных тревог антивирусов
if exist "dist\TimoshaDesktop" rmdir /s /q "dist\TimoshaDesktop"
if exist "dist\TimoshaDesktop-Lite" rmdir /s /q "dist\TimoshaDesktop-Lite"
echo [1/3] Собираю TimoshaDesktop (с чатом)...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --noconsole --onedir ^
    --name TimoshaDesktop --icon "assets\icon.ico" --version-file "installer\version_full.txt" ^
    --add-data "assets;assets" --hidden-import pycaw.pycaw --hidden-import comtypes.client ^
    timosha_ai.py
if not exist "dist\TimoshaDesktop\TimoshaDesktop.exe" goto fail

echo.
echo [2/3] Собираю TimoshaDesktop-Lite (без чата и голосового ввода)...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --noconsole --onedir ^
    --name TimoshaDesktop-Lite --icon "assets\icon.ico" --version-file "installer\version_lite.txt" ^
    --add-data "assets;assets" --exclude-module chat --exclude-module voice_input --hidden-import pycaw.pycaw --hidden-import comtypes.client ^
    timosha_lite.py
if not exist "dist\TimoshaDesktop-Lite\TimoshaDesktop-Lite.exe" goto fail

echo.
echo Создаю ярлык Timosha Desktop на рабочем столе...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$exe = Join-Path (Get-Location) 'dist\TimoshaDesktop\TimoshaDesktop.exe';" ^
  "$old = Join-Path ([Environment]::GetFolderPath('Desktop')) 'TimoshaDesktop.lnk'; if (Test-Path $old) { Remove-Item $old };" ^
  "$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Timosha Desktop.lnk';" ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk);" ^
  "$s.TargetPath = $exe; $s.WorkingDirectory = Split-Path $exe; $s.IconLocation = $exe + ',0';" ^
  "$s.Description = 'Котик Тимоша на рабочем столе'; $s.Save()"

echo.
echo [3/3] Собираю установщики...
call :find_iscc
if not defined ISCC (
    where winget >nul 2>nul
    if not errorlevel 1 (
        echo Для установщика нужен бесплатный Inno Setup — ставлю его через winget...
        winget install -e --id JRSoftware.InnoSetup --accept-package-agreements --accept-source-agreements
        call :find_iscc
    )
)
if not defined ISCC goto no_iscc
"%ISCC%" /Q "installer\timosha.iss"
"%ISCC%" /Q /DLITE "installer\timosha.iss"

echo.
echo Готово! В папке dist:
echo   TimoshaDesktop-Setup.exe       — установщик полной версии (его и отдавай людям)
echo   TimoshaDesktop-Lite-Setup.exe  — установщик без чата и голосового ввода
echo   папки TimoshaDesktop и TimoshaDesktop-Lite — то же самое без установки (exe внутри)
copy /y "Как установить Тимошу.txt" "dist\" >nul 2>nul
explorer dist
pause
exit /b

:find_iscc
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
exit /b

:no_iscc
echo.
echo exe собраны (папка dist), но установщик не собран: нет программы Inno Setup.
echo Сейчас откроется страница загрузки — поставь Inno Setup 6 и запусти этот файл ещё раз.
start "" "https://jrsoftware.org/isdl.php"
explorer dist
pause
exit /b

:fail
echo Сборка не удалась, посмотри сообщения выше.
pause
