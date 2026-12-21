#!/bin/sh
# Legt Verknüpfungen mit Symbol an (macOS: App im Ordner „Programme“ des Benutzers und auf dem Schreibtisch,
# Linux: Eintrag im Anwendungsmenü und auf dem Schreibtisch) und startet LokalAgent.
# Benötigt Python 3.10 oder neuer. Es werden nur diese Verknüpfungen angelegt, sonst nichts am System verändert.
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Python 3.10 oder neuer wird gebraucht (python.org oder die Paketverwaltung des Systems)."
  exit 1
fi
"$PY" -m lokalagent --install-shortcuts || { echo "Die Verknüpfungen konnten nicht angelegt werden."; exit 1; }
echo
echo "Fertig. LokalAgent steht jetzt im Anwendungsmenü (macOS: im Ordner Programme des Benutzers) und auf dem Schreibtisch."
nohup "$PY" -m lokalagent --app >/dev/null 2>&1 &
