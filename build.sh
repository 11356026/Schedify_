#!/usr/bin/env bash
set -euo pipefail
python -m pip install -r requirements.txt
python src/manage.py collectstatic --noinput
