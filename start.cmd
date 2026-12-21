@echo off
rem Startet LokalAgent als eigenes Fenster (ohne Konsole). Benötigt Python 3.10 oder neuer (python.org).
rem Verknüpfungen mit Symbol legst du in LokalAgent unter Einstellungen an.
cd /d "%~dp0"
where pythonw >nul 2>nul && (start "" pythonw -m lokalagent --app & exit /b)
python -m lokalagent --app
pause
