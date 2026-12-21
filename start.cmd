@echo off
rem Startet LokalAgent als eigenes Fenster (ohne Konsole). Benoetigt Python 3.10 oder neuer (python.org).
rem Fehlt Python, erscheint ein Hinweis mit dem Link zur Download-Seite.
rem Verknuepfungen mit Symbol legst du in LokalAgent unter Einstellungen an.
cd /d "%~dp0"
call "%~dp0_python.cmd"
if errorlevel 1 exit /b 1
if defined PYW (start "" %PYW% -m lokalagent --app & exit /b)
%PY% -m lokalagent --app
pause
