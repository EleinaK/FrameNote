@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --windowed --name FrameNote42 --add-data "models:models" --add-data "semantic:semantic" --add-data "lesson.mp4:." --add-data "meeting.mp4:." --add-data "index.html:." --collect-all imageio_ffmpeg --collect-all winrt --collect-all sherpa_onnx app.py
if errorlevel 1 exit /b 1
if exist "Writer" xcopy /y /e /i "Writer" "dist\Writer"
if not exist "dist\Writer" echo Copy Writer from the offline package to dist before running.
