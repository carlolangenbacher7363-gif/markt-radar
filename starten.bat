@echo off
REM Doppelklick auf diese Datei startet den Markt-Radar.
cd /d "%~dp0"
.venv\Scripts\python.exe radar.py
pause
