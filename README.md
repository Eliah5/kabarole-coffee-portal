# Kabarole Coffee Portal

A Django portal for Kabarole coffee farmers and association staff. It includes
farmer profiles and delivery records, dashboards, public coffee news and
meetings, and a coffee-focused information assistant.

## Run locally

Requirements: Python 3.12 or later.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. The local setup uses SQLite and writes uploaded
profile photos to `media/`.

## Production settings

Set these environment variables in the hosting provider:

- `DJANGO_DEBUG=False`
- `DJANGO_SECRET_KEY` to a new, private random value
- `DJANGO_ALLOWED_HOSTS` to the deployed hostnames
- `CSRF_TRUSTED_ORIGINS` to the corresponding HTTPS origins
- `DATABASE_URL` to a PostgreSQL connection URL
- `MEDIA_ROOT` to a writable media directory

On Render, `RENDER_EXTERNAL_HOSTNAME` is added to allowed hosts and trusted
origins automatically. Static files are served with WhiteNoise. The web
service start command is `gunicorn config.wsgi:application`; run
`python manage.py migrate` and `python manage.py collectstatic --noinput` as
part of deployment.

Profile photos use local filesystem storage. Render's ephemeral filesystem
does not preserve uploads across deploys or restarts, so configure a persistent
disk or external object storage before relying on uploaded photos in
production. A persistent database and media storage may incur hosting costs.

Copy `.env.example` only as a reference; do not publish real secrets or local
database, media, or environment files.
