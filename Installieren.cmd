@echo off
rem Legt Verknuepfungen mit Symbol im Startmenue und auf dem Desktop an und startet LokalAgent.
rem Benoetigt Python 3.10 oder neuer (python.org). Es werden keine Daten ausserhalb dieser Verknuepfungen veraendert.
cd /d "%~dp0"
python --version >nul 2>nul
if errorlevel 1 (
  echo Python wurde nicht gefunden. Bitte von https://www.python.org/downloads/ installieren
  echo und dabei "Add python.exe to PATH" ankreuzen. Danach diese Datei erneut starten.
  pause
  exit /b 1
)
python -m lokalagent --install-shortcuts
if errorlevel 1 (
  echo Die Verknuepfungen konnten nicht angelegt werden.
  pause
  exit /b 1
)
echo.
echo Fertig. LokalAgent steht jetzt im Startmenue und auf dem Desktop.
echo Zum Anheften an die Taskleiste: starten, dann Rechtsklick auf das Symbol in der Taskleiste.
where pythonw >nul 2>nul && (start "" pythonw -m lokalagent --app & exit /b)
python -m lokalagent --app
