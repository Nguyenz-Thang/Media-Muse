@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Chua cai dat. Hay chay cai_dat.bat truoc.& pause & exit /b)
echo Dang mo web Tro ly Ads tai http://127.0.0.1:5000 ... (dong cua so nay de tat web)
.venv\Scripts\python app.py
pause
