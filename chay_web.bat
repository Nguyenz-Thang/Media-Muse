@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto chuacai
echo Dang kiem tra thu vien...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
echo Dang mo web Tro ly Ads tai http://127.0.0.1:5000 ...
echo (Giu cua so nay mo trong luc dung web. Dong cua so nay = tat web.)
".venv\Scripts\python.exe" app.py
pause
exit /b 0

:chuacai
echo Chua cai dat xong. Hay bam dup cai_dat.bat truoc (cho den khi hien chu XONG).
pause
exit /b 1
