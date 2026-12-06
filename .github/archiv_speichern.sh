#!/usr/bin/env bash
# Lädt das verschlüsselte Archiv in den Zweig "daten" hoch – nur wenn es sich geändert hat.
# Wird während des Laufs von radar.py aufgerufen und am Ende noch einmal vom Workflow.
set -e
[ -f daten/archiv.enc ] || exit 0
VORHER="${RUNNER_TEMP:-/tmp}/archiv_vorher"
sha1sum daten/archiv.enc | cmp -s - "$VORHER" && exit 0
cd daten
rm -rf .git
git init -q -b daten
git add archiv.enc
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -q -m "Archiv aktualisiert"
git push -q -f "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" daten:daten
cd ..
sha1sum daten/archiv.enc > "$VORHER"
echo "Archiv gespeichert"
