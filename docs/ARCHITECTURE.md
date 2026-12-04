# Architecture

How the Strike Zone site is built and why. The diagrams use [Mermaid](https://mermaid.js.org/) and render on GitHub.

## System overview

```mermaid
flowchart LR
    user([Player / organizer])
    api_client([API client])
    subgraph server [Server: Docker Compose]
        nginx[nginx<br/>static, media, security headers]
        web[Gunicorn + Django<br/>site and REST API /api/v1/]
        db[(PostgreSQL)]
        media[(media/ files)]
    end
    tg[Telegram Bot API]
    mail[SMTP server]
    cron[cron: reminders, backups]

    user -->|HTTP/HTTPS| nginx
    api_client -->|JSON, Token auth| nginx
    nginx -->|/static/, /media/| media
    nginx -->|proxy| web
    web --> db
    web --> media
    web -->|notifications| tg
    web -->|notifications| mail
    tg -->|webhook, secret header| nginx
    cron -->|send_game_reminders| web
    cron -->|backup.sh| db
```

- **One Django project, three layers**: server-rendered pages (`main`), a JSON API (`api`, Django REST framework) and the Telegram webhook. All of them reuse the same models and business rules, so the site and the API cannot disagree.
- **Containers run as an unprivileged user**; HTTPS hardening is switched on with environment variables (see the Security section of the README).

## Data model

```mermaid
erDiagram
    USER ||--o| PROFILE : has
    USER ||--o{ GAME_REGISTRATION : makes
    USER ||--o{ PLAYER_GEAR : owns
    USER ||--o{ GAME_COMMENT : writes
    USER ||--o{ GAME_RATING : gives
    USER ||--o{ GAME_PHOTO : uploads
    USER ||--o{ FAVORITE_ITEM : marks
    USER ||--o{ NEWS : authors
    AIRSOFT_GAME ||--o{ GAME_REGISTRATION : has
    AIRSOFT_GAME ||--o{ GAME_TEAM : has
    AIRSOFT_GAME ||--o{ GAME_COMMENT : has
    AIRSOFT_GAME ||--o{ GAME_RATING : has
    AIRSOFT_GAME ||--o{ GAME_PHOTO : has
    GAME_TEAM |o--o{ GAME_REGISTRATION : groups
    PLAYER_GEAR ||--o{ CHRONO_MEASUREMENT : has
    FAVORITE_ITEM }o--|| CATALOG_ITEM : "points to (generic relation)"

    AIRSOFT_GAME {
        string name UK
        date date
        int max_players
        int registered_players
        decimal latitude
        decimal longitude
        bool teams_published
    }
    GAME_REGISTRATION {
        string participation_status "yes / no / unknown"
        bool is_waitlisted
        datetime waitlisted_at
        bool attended "null = not marked"
    }
    PROFILE {
        string callsign
        bool notify_email
        bool notify_telegram
        bool notify_news
        string notification_language
    }
    CHRONO_MEASUREMENT {
        decimal velocity_ms
        decimal bb_weight_g
        date measured_at
    }
```

`CATALOG_ITEM` stands for the four catalog models (guns, equipment, accessories, 3D modules): favorites use Django's generic foreign key (`ContentType`) so one model serves all of them.

## Registration, capacity and the waiting list

```mermaid
sequenceDiagram
    participant P as Player (site or API)
    participant R as GameRegistration.save()
    participant G as AirsoftGame row
    participant N as Notifications

    P->>R: register ("yes")
    R->>G: SELECT ... FOR UPDATE (lock the game)
    alt places left
        R->>R: is_waitlisted = false
    else game is full
        R->>R: is_waitlisted = true, waitlisted_at = now
    end
    R-->>P: saved
    R->>N: transaction.on_commit(notify)
    Note over N: sent only after the transaction is committed,<br/>to the player's channels and language
    P->>R: cancel
    R->>G: lock, promote the first waiting player
    R->>N: on_commit(place freed)
```

Decisions worth knowing:

- **Locking the game row** (`select_for_update`) makes two simultaneous registrations for the last place safe: only one gets it, the other joins the queue.
- **Only `participation_status = "yes"` occupies a place**; "no" and "unknown" never count. A player leaving a team or the game also clears the team.
- **Notifications run in `transaction.on_commit`**, so nobody is told about a registration that was rolled back, and an error in Telegram or email never breaks the request. Tests use `django_capture_on_commit_callbacks`.
- **Each player picks the channels (email, Telegram) and the language** of the notifications; the text is rendered in that language, independent of the request.
- **News is announced once** per item (`notified_at`), so toggling "published" does not send it again.

## Internationalization

Russian is the source language (message ids are Russian), English and Japanese are translations in `locale/`. `scripts/translations.py` extracts, compiles and checks the catalogs with the standard library only (no GNU gettext needed) and CI fails when a string is untranslated.

## Delivery pipeline

```mermaid
flowchart LR
    pr[Pull request] --> checks
    subgraph checks [GitHub Actions]
        t[tests: flake8, translations,<br/>migrations, pytest + coverage,<br/>manage.py check --deploy]
        q[quality: pip-audit,<br/>Docker build, non-root check, Trivy]
    end
    checks -->|merge into main| deploy
    subgraph deploy [Deploy job]
        img[Build and push image<br/>to Docker Hub]
        ts[Tailscale connection]
        ssh[SSH: git pull, compose up,<br/>migrate, collectstatic]
        img --> ts --> ssh
    end
    ssh --> tgn[Telegram: success or failure]
```

- The server is reached **through Tailscale**, so no SSH port is exposed to the internet.
- `quality.yml` also runs **every Monday**: a new vulnerability can appear in a dependency without any change in the code.
- Backups (`scripts/backup.sh`) keep database dumps only when they are complete, and `scripts/verify_backup.sh` proves a copy can be restored into a temporary database.

## Testing approach

- About 420 tests, ~90 % coverage; the database is PostgreSQL in CI (SQLite is enough for quick local runs).
- Business rules are tested at the model level (capacity, waiting list, attendance, statistics) and through both entry points (site views and API) so the two stay consistent.
- Scripts (backups) are tested against a fake `docker` command; settings are checked in a subprocess with different environment variables.
