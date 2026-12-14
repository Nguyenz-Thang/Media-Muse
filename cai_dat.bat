@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Cai dat Tro ly Ads (chi can chay 1 lan) ===
where python >nul 2>nul || (echo Chua co Python. Dang cai...& winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements)
where ffmpeg >nul 2>nul || (echo Chua co FFmpeg. Dang cai...& winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements)
python -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
echo.
echo Xong! Neu vua cai Python hoac FFmpeg lan dau, hay TAT cua so nay roi chay lai cai_dat.bat 1 lan nua.
echo Sau do bam dup chay_web.bat de mo web.
pause
