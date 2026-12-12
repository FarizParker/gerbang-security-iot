@echo off
cd /d "%~dp0"
echo Membuat virtual environment Python 3.10 ...
py -3.10 -m venv .venv
if errorlevel 1 (
  echo Python 3.10 tidak ditemukan. Instal dari python.org lalu ulangi.
  pause
  exit /b 1
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Selesai. Jalankan program dengan jalankan_windows.bat
pause
