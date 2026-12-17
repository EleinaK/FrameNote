@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean --onefile --console --name FrameNote --add-data "demo.mp4:." --add-data "index.html:." --collect-all imageio_ffmpeg --collect-all winrt app.py
