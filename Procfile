web: gunicorn servipro.wsgi --log-file -
release: python manage.py migrate --noinput && python manage.py seed_demo
