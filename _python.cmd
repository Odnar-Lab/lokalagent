@echo off
rem Hilfsdatei fuer start.cmd und Installieren.cmd. Sucht Python 3.10 oder neuer und setzt PY (mit Konsole) und PYW (ohne Konsole, kann leer sein).
rem Der Platzhalter aus dem Microsoft Store zaehlt nicht als Python: Er liefert beim Aufruf mit Argumenten nur einen Fehler.
set "PY="
set "PYW="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PY=py -3"
if defined PY (where pyw >nul 2>nul && set "PYW=pyw -3") & goto :found
python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul && set "PY=python"
if defined PY (where pythonw >nul 2>nul && set "PYW=pythonw") & goto :found
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_python-fehlt.ps1"
exit /b 1
:found
exit /b 0
