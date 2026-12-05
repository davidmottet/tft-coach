#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py ensure_accounts
exec gunicorn coach.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 60 --access-logfile -
