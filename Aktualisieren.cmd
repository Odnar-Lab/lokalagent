@echo off
rem Aktualisiert LokalAgent: prueft auf eine neuere Version und fragt, wie aktualisiert werden soll.
rem Optionen: --check (nur nachsehen), --yes (ohne Rueckfrage automatisch aktualisieren)
cd /d "%~dp0"
call "%~dp0_python.cmd" || exit /b 1
%PY% -m lokalagent.updater %*
echo.
pause
