@echo off
cd /d "%~dp0"
echo Setting up Mochi's brain...
where ollama >nul 2>nul
if errorlevel 1 (
  if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" (
    set "PATH=%LOCALAPPDATA%\Programs\Ollama;%PATH%"
  ) else (
    echo.
    echo Ollama is not installed yet.
    echo Opening the download page. Install it, then run this file again.
    start "" https://ollama.com/download/windows
    pause
    exit /b 1
  )
)
for /f "delims=" %%m in ('.venv\Scripts\python.exe -c "from mochi import config; print(config.brain_settings()['model'])"') do set MODEL=%%m
if "%MODEL%"=="" set MODEL=llama3.2
echo Downloading the "%MODEL%" model (about 2 GB, only needed once)...
ollama pull %MODEL%
if errorlevel 1 (
  echo.
  echo The download didn't finish. Open the Ollama app from the Start menu, then run this file again.
  pause
  exit /b 1
)
echo.
echo Mochi's brain is ready! Restart Mochi with run.bat and say hi.
pause
