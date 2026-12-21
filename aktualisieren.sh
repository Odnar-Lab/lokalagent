#!/bin/sh
# Aktualisiert LokalAgent: prüft auf eine neuere Version und fragt, wie aktualisiert werden soll.
# Optionen: --check (nur nachsehen), --yes (ohne Rückfrage automatisch aktualisieren)
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo "Python 3.10 oder neuer wird gebraucht (python.org oder die Paketverwaltung des Systems)."
  exit 1
fi
exec "$PY" -m lokalagent.updater "$@"
