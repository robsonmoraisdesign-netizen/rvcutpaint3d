@echo off
setlocal
cd /d "%~dp0"
set "QT_PLUGIN_PATH=%CD%\runtime\PySide6\plugins"
set "QT_QPA_PLATFORM_PLUGIN_PATH=%QT_PLUGIN_PATH%\platforms"
set "PATH=%CD%\runtime;%CD%\runtime\PySide6;%CD%\runtime\shiboken6;%PATH%"
runtime\python.exe -B main.py
if errorlevel 1 pause
