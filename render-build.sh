#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate

if [ -f outputs/normalized_data.json ]; then
  python manage.py import_ssafy_data
else
  echo "outputs/normalized_data.json not found. Skipping data import."
fi
