#!/usr/bin/env bash
# Script de construcción para Render (y cualquier servidor similar).
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py seed_demo      # servicios + cuenta de la empresa (+ demo si SEED_DEMO=true)
