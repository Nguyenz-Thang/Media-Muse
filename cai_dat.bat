@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Cai dat Tro ly Ads (chi can chay 1 lan) ===
echo.

call :timpython
if defined PY goto copython
echo [1/3] Chua co Python that tren may. Dang cai Python 3.12 (mat 1-3 phut)...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
call :timpython
if defined PY goto copython
echo.
echo KHONG cai duoc Python tu dong.
echo Hay vao https://www.python.org/downloads/ tai Python 3.12, khi cai nho TICH o "Add python.exe to PATH".
echo Cai xong thi chay lai file cai_dat.bat nay.
pause
exit /b 1

:copython
echo [1/3] Dung Python: %PY%

echo [2/3] Kiem tra FFmpeg...
call :timffmpeg
if defined FF goto coffmpeg
echo       Chua co FFmpeg. Dang cai...
winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
call :timffmpeg
:coffmpeg
if not defined FF echo       CANH BAO: chua tim thay FFmpeg. Web van mo duoc nhung chua dung duoc video.
if defined FF echo       FFmpeg: %FF%

echo [3/3] Tao moi truong va cai thu vien (mat vai phut)...
if not exist ".venv\Scripts\python.exe" "%PY%" -m venv .venv
if not exist ".venv\Scripts\python.exe" goto loivenv
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto loipip

echo.
echo ===== XONG! Bam dup chay_web.bat de mo web. =====
pause
exit /b 0

:loivenv
echo.
echo LOI: khong tao duoc moi truong .venv. Chup man hinh nay gui lai nhe.
pause
exit /b 1

:loipip
echo.
echo LOI khi cai thu vien (thuong do mang). Chay lai cai_dat.bat, neu van loi thi chup man hinh gui lai.
pause
exit /b 1

rem ---- Tim Python THAT (bo qua loi tat Microsoft Store) ----
:timpython
set "PY="
for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if defined PY if exist "%PY%" goto :eof
set "PY="
for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%i"
if defined PY if exist "%PY%" goto :eof
set "PY="
for /d %%d in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%d\python.exe" set "PY=%%d\python.exe"
if defined PY if exist "%PY%" goto :eof
set "PY="
for /d %%d in ("%ProgramFiles%\Python3*") do if exist "%%d\python.exe" set "PY=%%d\python.exe"
if defined PY if exist "%PY%" goto :eof
set "PY="
goto :eof

rem ---- Tim FFmpeg (ke ca khi vua cai bang winget, chua kip vao PATH) ----
:timffmpeg
set "FF="
where ffmpeg >nul 2>nul && set "FF=ffmpeg"
if defined FF goto :eof
if exist "%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe" set "FF=%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe"
if defined FF goto :eof
for /d %%d in ("%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*") do for /d %%e in ("%%d\ffmpeg-*") do if exist "%%e\bin\ffmpeg.exe" set "FF=%%e\bin\ffmpeg.exe"
goto :eof
