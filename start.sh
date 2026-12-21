#!/bin/sh
# Startet LokalAgent als eigenes Fenster (macOS und Linux). Benötigt Python 3.10 oder neuer.
# Verknüpfungen mit Symbol legst du mit installieren.sh oder in LokalAgent unter Einstellungen an.
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Python 3.10 oder neuer wird gebraucht (python.org oder die Paketverwaltung des Systems)."
  exit 1
fi
exec "$PY" -m lokalagent --app
