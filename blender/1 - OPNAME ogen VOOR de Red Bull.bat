@echo off
cd /d "%~dp0.."
set GLOG_minloglevel=3
echo Even geduld, het venster opent zo. De camera blijft uit tot je op spatie drukt.
".venv\Scripts\python.exe" blender\film_eyes.py voor %* 2>nul
echo.
pause
