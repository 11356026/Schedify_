#!/usr/bin/env bash
set -euo pipefail
# First-time and repeat deployments use the same database. Never delete it.
python src/manage.py migrate --noinput
python src/manage.py init_student
python src/manage.py seed_catalog
python src/manage.py check --deploy
exec gunicorn --chdir src config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 4 --timeout 60 --access-logfile - --error-logfile -
