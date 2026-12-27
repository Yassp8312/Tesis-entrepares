#!/usr/bin/env bash
# Prepara una versión en el servidor Linux: dependencias fijadas, interfaz y estáticos.
# No migra ni arranca nada; la guía docs/despliegue.md indica el orden completo.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${DJANGO_SETTINGS_MODULE:=config.settings.production}"
export DJANGO_SETTINGS_MODULE
command -v uv >/dev/null || { echo "Falta uv 0.13.6." >&2; exit 1; }
uv sync --locked --no-dev
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python scripts/preparar_web.py
.venv/bin/python backend/manage.py collectstatic --noinput --clear
.venv/bin/python backend/manage.py check --deploy --fail-level ERROR
