@echo off
setlocal
cd /d "%~dp0"
if not exist "support\FrameNote-Base.cmd" (
  echo Prepare assets first with python tools\prepare.py RELEASE_FOLDER
  exit /b 1
)
python -m PyInstaller --noconfirm --distpath dist\Windows FrameNote-R4.spec
if errorlevel 1 exit /b 1
python tools\finish_build.py
exit /b %errorlevel%
