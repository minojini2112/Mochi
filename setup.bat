@echo off
cd /d "%~dp0"
echo Setting up Mochi...
if not exist .venv\Scripts\python.exe (
  python -m venv .venv || (echo Python 3.10+ is required. Get it from https://www.python.org/downloads/ & pause & exit /b 1)
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Some packages failed to install. Check your internet connection and run setup.bat again.
  pause
  exit /b 1
)
echo.
echo Installing the offline wake-word listener ("Hey Mochi")...
pip install vosk
if errorlevel 1 echo The wake word couldn't be installed. Mochi still works with Ctrl+Alt+M and the mic button.
python -m mochi.voice.download_model
echo.
echo Done! Double-click run.bat to wake Mochi up.
echo Optional extras (Gmail/Calendar, phone remote): see README.md.
pause
