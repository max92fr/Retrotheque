#!/bin/sh
# Lance Retrothèque et ouvre l'interface dans le navigateur (Linux, macOS).
cd "$(dirname "$0")" || exit 1
exec python3 retrotheque.py "$@"
