@echo off
rem Legt Verknuepfungen mit Symbol im Startmenue und auf dem Desktop an und startet LokalAgent.
rem Benoetigt Python 3.10 oder neuer (python.org). Fehlt Python, erscheint ein Hinweis mit dem Link zur Download-Seite.
rem Es werden keine Daten ausserhalb dieser Verknuepfungen veraendert.
cd /d "%~dp0"
call "%~dp0_python.cmd"
if errorlevel 1 exit /b 1
%PY% -m lokalagent --install-shortcuts
if errorlevel 1 (
  echo Die Verknuepfungen konnten nicht angelegt werden.
  pause
  exit /b 1
)
echo.
echo Fertig. LokalAgent steht jetzt im Startmenue und auf dem Desktop.
echo Zum Anheften an die Taskleiste: starten, dann Rechtsklick auf das Symbol in der Taskleiste.
if defined PYW (start "" %PYW% -m lokalagent --app & exit /b)
%PY% -m lokalagent --app
