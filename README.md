# StrikeZone 🎯


A web portal for an airsoft community: news, a catalog of games and gear, game registration and player profiles.
The interface is available in Russian, English and Japanese. Architecture notes and diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Test deployment: <https://szw.tailf3363e.ts.net/>

## Features

- **News feed.** Staff and moderators can publish news.
- **Catalog.** Games, modules, guns, accessories and equipment.
- **Game registration.** Players register for a game and set their participation status (yes / no / unknown) and can change it at any time or cancel.
- **Capacity and waiting list.** Only players who answered "yes" take a place. When the game is full, new "yes" registrations join a waiting list and are promoted automatically (in order) when someone cancels or the limit is raised.
- **Game calendar.** `/calendar/` shows games by month; every game can be added to Google/Apple/Outlook calendar as an `.ics` file, and `/calendar.ics` is a subscribable feed of upcoming games.
- **Notifications.** Email and Telegram messages to registered players: registration or waiting-list confirmation, a place freed from the waiting list, a changed date/place, a cancelled game and a reminder the day before. Every player chooses the channels and the language in the profile.
- **Attendance and statistics.** After a game (from the game day on) an organizer with the "can add games" permission marks who came on the game page ("Mark attendance"). The profile page shows games played, missed, attendance rate, upcoming games and achievements (Rookie, Fighter, Veteran, Legend).
- **Catalog search and favorites.** Every catalog section has search, price range, in-stock/upcoming filter and sorting (GET parameters, broken values are ignored). Logged-in users can add guns, accessories, equipment and 3D modules to favorites with the heart button; they are listed on the "Favorites" page.
- **Teams (sides).** An organizer with the "can add games" permission creates teams on the game page ("Teams"), assigns confirmed players by hand or shuffles them evenly, and publishes the result. Players then see their team on the game page and get a notification.
- **Report, comments and rating.** An organizer writes a report on the game page; logged-in users leave comments (the author or an organizer can delete them); players marked as attended give the game a rating from 1 to 5, the average is shown on the page.
- **Game photos.** Organizers and players marked as attended upload photos to a game (JPEG/PNG/WebP, up to 10 MB). Images are downscaled to 1600 px and stripped of metadata (EXIF, GPS); the uploader or an organizer can delete a photo.
- **My gear.** `/gear/`: a player keeps a list of weapons and adds chronograph measurements (velocity in m/s or fps and BB weight); muzzle energy in joules is calculated (E = m·v²/2) and the history is shown per weapon.
- **News subscription.** In the profile a user can opt in to news notifications; when a news item is published, subscribers get it by email and/or Telegram (once per item, never again if it is unpublished and published again).
- **Map.** An organizer can set the latitude and longitude of a game; the game page then shows an OpenStreetMap map with links to open it and to build a route in Yandex Maps or Google Maps, and the `.ics` event gets a `GEO` property.
- **Installable app (PWA).** `/manifest.webmanifest`, icons and a service worker (`/sw.js`, served from the site root) let the site be installed on a phone or desktop. Without a connection an offline page is shown; pages themselves are never cached, so personal data is not stored on the device.
- **REST API (read).** `/api/v1/` serves games, news and the catalog as JSON (pagination, the same search/filter/sort parameters as the site) with interactive OpenAPI documentation at `/api/v1/docs/`. See the API section below.
- **Participant list.** Per-game list with a status filter and search by first name, last name, callsign or phone number.
- **Player profiles.** Avatar, callsign and contact details.
- **Roles.** Regular players, a `moderators` group (created by a management command) and staff.
- **Languages.** Russian (default), English and Japanese. The language is chosen in the header and remembered in a cookie; the first visit follows the browser language.
- **Health check.** `GET /health/` returns 200 `{"status": "ok"}` when the app can reach the database and 503 otherwise; Docker Compose uses it as the `web` container healthcheck (nginx starts only after `web` is healthy).
- **New-user alerts.** Administrators listed in `ADMIN_NOTIFY_EMAILS` get an email when a new user registers; a Telegram message is sent too if the bot is configured (both optional).

## Tech stack

| Area | Technology |
| --- | --- |
| Backend | Python 3.11 (Docker) / 3.12 (CI), Django 5.2 |
| REST API | Django REST framework, drf-spectacular (OpenAPI / Swagger) |
| Database | PostgreSQL (SQLite is supported for quick local development) |
| Frontend | Django templates, Bootstrap 5 |
| Serving | Gunicorn behind Nginx |
| Containers | Docker, Docker Compose |
| Quality | pytest + pytest-django + pytest-cov, flake8, pip-audit, Trivy image scan |
| CI/CD | GitHub Actions, Docker Hub, Tailscale + SSH deployment, Telegram deploy notifications |

## Quick start with Docker

```bash
git clone https://github.com/IvanP1astun/Strike_Zone_Web.git
cd Strike_Zone_Web

cp .env.example .env          # then edit .env: SECRET_KEY, database password, allowed hosts

docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py setup_permissions
docker compose exec web python manage.py createsuperuser
```

The site is available at <http://localhost> (served by Nginx). The application container and the database
are published only on `127.0.0.1` (ports 8000 and 5432).

## Local development (without Docker)

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env
# In .env set DEBUG=True and DB_ENGINE=sqlite for the simplest setup,
# or point POSTGRES_* / DB_HOST at a local PostgreSQL instance.

python manage.py migrate
python manage.py setup_permissions
python manage.py runserver
```

With `DEBUG=True` Django Debug Toolbar is enabled automatically (it is a dev-only dependency).

## Running tests and linting

```bash
pytest
python -m flake8 main/ strikezoneweb/
python manage.py makemigrations --check --dry-run
```

The tests use the database configured in `.env` (PostgreSQL by default, SQLite with `DB_ENGINE=sqlite`).

## Configuration

All settings come from environment variables (a `.env` file is loaded automatically).

| Variable | Description | Default |
| --- | --- | --- |
| `SECRET_KEY` | Django secret key. **Required** when `DEBUG` is off. | – |
| `DEBUG` | `True` enables debug mode. | `False` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated list of allowed hosts. | `localhost,127.0.0.1` |
| `DB_ENGINE` | `postgres` or `sqlite`. | `postgres` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | PostgreSQL credentials. | `strikezone`, `postgres`, empty |
| `DB_HOST`, `DB_PORT` | PostgreSQL host and port (Compose sets `db:5432`). | `localhost`, `5432` |
| `LOG_DIR` | Directory for `django.log`. | `./logs` |
| `ADMIN_NOTIFY_EMAILS` | Comma-separated emails that get a message about every new user (needs the `EMAIL_*` settings below). | empty (disabled) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Enable Telegram notifications. | empty (disabled) |

## Notifications (email and Telegram)

Only players with a site account can be notified. Everything is optional: without settings nothing is sent
(email is then only written to the log).

**Email.** Set `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`
and `DEFAULT_FROM_EMAIL` in `.env`.

**Telegram for players.**
1. Create a bot in @BotFather and set `TELEGRAM_BOT_TOKEN` (the same bot may be used for admin messages),
   `TELEGRAM_BOT_USERNAME` (without `@`), `TELEGRAM_WEBHOOK_SECRET` (any long random string) and
   `SITE_URL` (public `https://` address of the site).
2. After deploy register the webhook once: `docker compose exec web python manage.py set_telegram_webhook`
   (`--delete` removes it). The site must be reachable over HTTPS.
3. A player opens the profile, presses "Connect Telegram", follows the one-time link and presses Start.
   `/stop` in the chat disconnects.

**Reminders** (the day before a game) are sent by a command that you run once a day, for example from cron
on the server:

```cron
0 10 * * * cd /path/to/Strike_Zone_Web && docker compose exec -T web python manage.py send_game_reminders
```

Each game is reminded only once, running the command more often is safe.

## Translations (i18n)

Russian is the source language: the strings in the code and templates are the original Russian text and
`locale/<lang>/LC_MESSAGES/django.po` holds the English (`en`) and Japanese (`ja`) translations.
GNU gettext is **not** required, a small standard-library script does the work and the compiled `.mo` files are committed:

```bash
python scripts/translations.py extract   # add new strings to the .po files (empty msgstr)
# ...fill in the new msgstr values in locale/en and locale/ja...
python scripts/translations.py compile   # build django.mo
python scripts/translations.py check     # same check as CI: everything translated, .mo up to date
```

Rules for new text: in templates use `{% translate "..." %}` or `{% blocktranslate %}`, in Python use
`gettext_lazy` (models, forms, class-level code) or `gettext` (inside views). To add a language, add it to
`LANGUAGES` in `strikezoneweb/settings.py` and in `scripts/translations.py`.

## REST API

Version 1 is served under `/api/v1/` (Django REST framework, schema by drf-spectacular). Interactive documentation (Swagger UI): `/api/v1/docs/`, OpenAPI schema: `/api/v1/schema/`.

| Endpoint | Content |
|---|---|
| `GET /api/v1/games/`, `/games/{id}/` | active games with places left and the average rating; the detail adds the report, photos and, once published by the organizer, the teams (call signs only, no phone numbers or surnames) |
| `GET /api/v1/news/`, `/news/{id}/` | published news |
| `GET /api/v1/guns/`, `/equipment/`, `/accessories/`, `/modules/` | catalog sections |

Endpoints for a logged-in user (header `Authorization: Token <token>`; the token comes from `POST /api/v1/auth/token/` with `username` and `password`, login attempts are limited to `API_AUTH_THROTTLE`, default `10/min`; `POST /api/v1/auth/token/revoke/` deletes it):

| Endpoint | Content |
|---|---|
| `GET`, `PATCH /api/v1/me/` | profile, statistics and notification settings |
| `GET /api/v1/me/registrations/` | my registrations |
| `GET`, `POST`, `PATCH`, `DELETE /api/v1/games/{id}/register/` | see, create, change or cancel my registration: the same rules as the site (limit of places, waiting list, notifications) |
| `/api/v1/me/gear/`, `/me/gear/{id}/measurements/`, `/me/measurements/{id}/` | my weapons and chronograph measurements (energy in joules is calculated) |

List endpoints take the same parameters as the site catalog: `q` (search), `min_price`, `max_price`, `sort`, `in_stock` (products) and `upcoming` (games), plus `page` and `page_size` (up to 100). Anonymous requests are limited to `API_ANON_THROTTLE` (default `120/min`).

```bash
curl "https://example.com/api/v1/games/?upcoming=1&sort=price_asc"
```

## Backups

Scripts in `scripts/` (run on the server, next to `docker-compose.yml`):

| Script | What it does |
|---|---|
| `scripts/backup.sh` | Dumps the PostgreSQL database (`pg_dump`, gzip) and archives `media/` into `backups/`. A truncated or failed dump is never saved, so it cannot replace a good copy. Copies older than `BACKUP_KEEP_DAYS` (default 14) are deleted. Files are readable only by their owner. |
| `scripts/verify_backup.sh [file]` | Proves that a copy can be restored: loads it into a temporary database next to the real one, checks the tables and the Django migrations table, then drops it. The real database is not touched. Defaults to the newest copy. |
| `scripts/restore.sh <file> [--yes]` | Replaces the database with a copy (asks for confirmation, stops the `web` container during the restore). Media: `tar -xzf backups/media-....tar.gz`. |

Example crontab (a backup every night at 03:00, a restore check on Sundays):

```cron
0 3 * * *  cd /home/USER/Strike_Zone_Web && scripts/backup.sh >> backups/backup.log 2>&1
30 3 * * 0 cd /home/USER/Strike_Zone_Web && scripts/verify_backup.sh >> backups/backup.log 2>&1
```

Keep at least one copy **off the server** (another machine or cloud storage, for example `rsync -a backups/ user@host:/path/` or `rclone copy backups remote:strikezone`): a backup on the same disk does not survive the loss of the server. `backups/` is excluded from git and from the Docker image. The scripts are covered by tests that run them against a fake `docker` command.

## Security and HTTPS

- **Container runs as an unprivileged user.** `docker-entrypoint.sh` starts as root only to fix the owner of the mounted `media`, `staticfiles` and `logs` directories, then drops to the `app` user (UID 10001) with `setpriv`; gunicorn never runs as root.
- **HTTPS mode** is switched on with `USE_HTTPS=True`: secure session and CSRF cookies, redirect from HTTP to HTTPS (the `/health/` check is exempt), HSTS, and trust in `X-Forwarded-Proto` from the proxy. Put the site origin in `CSRF_TRUSTED_ORIGINS` (`https://example.com`). HSTS starts at one hour (`SECURE_HSTS_SECONDS=3600`); raise it to `31536000` after you have checked that everything works over HTTPS. It is off by default so a plain-HTTP setup keeps working.
- **Always on:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `HttpOnly` and `SameSite=Lax` cookies; nginx adds the same headers, hides its version and keeps `X-Forwarded-Proto` from an HTTPS proxy in front of it. TLS itself is not terminated by the bundled nginx: use a proxy/load balancer or add certificates to `nginx.conf`.
- CI runs `python manage.py check --deploy --fail-level WARNING` with the HTTPS settings enabled, so a regression in the security settings fails the build.

## CI/CD

The workflow in `.github/workflows/deploy.yml` runs on every push to `main` and on pull requests:

1. **tests**: installs dependencies, runs flake8, checks that all translations are complete, checks that no model changes are missing migrations and runs pytest
   against a PostgreSQL service container. This job also runs on pull requests.
2. **build-and-deploy** (only on `main`): builds the Docker image and pushes it to Docker Hub, connects to the
   server through Tailscale, pulls the latest code over SSH, rebuilds the containers with Docker Compose and applies migrations.
3. **notify-telegram** (only on `main`): reports the deployment result to a Telegram chat.

A second workflow, `.github/workflows/quality.yml`, runs on pull requests, on `main` and **every Monday** (new vulnerabilities appear without any code change):

- **Dependency audit**: `pip-audit` checks `requirements.txt` against the known-vulnerability database.
- **Docker image**: builds the image (without pushing it), checks that the application runs as an unprivileged user (UID 10001) and scans the image with Trivy for fixable HIGH/CRITICAL vulnerabilities.
- Test **coverage** is measured in the `tests` job (`pytest --cov`, settings in `.coveragerc`); the table is shown in the job summary and `coverage.xml` is saved as an artifact.

A third workflow, `.github/workflows/uptime.yml`, **opens `<SITE_URL>/health/` every 15 minutes** from the outside. If the site does not answer, the run fails (GitHub emails the owner) and a Telegram message is sent once when the state changes (down / back up). The deploy step also checks that the deploy script reaches its last line, so a half-finished deploy can not look green.

Required repository secrets: `DOCKER_USERNAME`, `DOCKER_PASSWORD`, `TAILSCALE_AUTHKEY`, `SSH_PRIVATE_KEY`,
`SERVER_HOST`, `SERVER_USER`, `TELEGRAM_CHAT_ID`, `TELEGRAM_TOKEN`. For the uptime check also add `SITE_URL` (the public address of the site, without a path).

## Project structure

```text
.
├── main/                     # Main Django app: models, views, forms, templates, tests
│   ├── management/commands/  # setup_permissions, update_game_status
│   ├── templates/            # HTML templates
│   └── tests/                # pytest tests (auth, forms, models, views, notifications)
├── api/                      # REST API v1 (DRF): serializers, views, tests
├── docs/                     # ARCHITECTURE.md: diagrams and design decisions
├── locale/                   # Translations (en, ja): django.po sources and compiled django.mo
├── scripts/translations.py   # extract / compile / check translations (no gettext needed)
├── scripts/backup.sh, restore.sh, verify_backup.sh   # database and media backups
├── strikezoneweb/            # Project settings, URLs, WSGI/ASGI
├── nginx.conf                # Nginx configuration (static, media, proxy to Gunicorn)
├── Dockerfile
├── docker-compose.yml        # web (Gunicorn), db (PostgreSQL), nginx
├── requirements.txt          # Runtime dependencies
└── requirements-dev.txt      # Development and CI dependencies
```

## Management commands

- `python manage.py setup_permissions` creates the `moderators` group with its permissions.
- `python manage.py update_game_status` recalculates the status of all games (can be scheduled with cron).
- `python manage.py seed_demo --yes` adds demo games (with coordinates and a finished game with a report), news and catalog items so that an empty site can be shown or photographed. It can be repeated safely, does not notify subscribers and never touches your own data; `--clear` removes only the demo items.
