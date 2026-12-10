# NC Plus One

NC Plus One is a portfolio REST API for a community-events platform. It uses Python,
FastAPI and PostgreSQL. It includes event browsing, user accounts, RSVPs and
organiser-only event management, plus attendance and organiser analytics in SQL.
Account passwords are hashed with bcrypt and protected routes use signed bearer tokens.

## Local setup

Prerequisites: Python 3.11+ and a running PostgreSQL instance (development and
tests are designed for separate databases).

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

In `.env`, set `DATABASE_URL` to your own development PostgreSQL URL, for example
`postgresql://YOUR_USER:YOUR_PASSWORD@localhost:5432/nc_plus_one`. Set `JWT_SECRET`
to the random value generated above. Do not commit `.env`.

Create the database using `createdb nc_plus_one` with a PostgreSQL role that can
create databases. For a **disposable local database only**, the equivalent reset
script is `psql -d postgres -f db/setup.sql`; it drops and recreates `nc_plus_one`.

```sh
python -m db.seed
python -m uvicorn main:app --reload
```

Seeding replaces the four project tables with fixture data. Never point it at a
database with data you want to keep. Open the interactive API docs at
<http://127.0.0.1:8000/docs>.

| Method and path | What it does |
| --- | --- |
| `GET /api/events` | Lists events in start-time order, breaking ties by ID. |
| `GET /api/events/{id}` | Gets one event with its venue details. |
| `POST /api/auth/register` | Creates an account without returning its password. |
| `POST /api/auth/login` | Returns a one-hour signed JWT for valid credentials. |
| `POST /api/events/{id}/rsvp` | Records the signed-in user's attendance. |
| `DELETE /api/events/{id}/rsvp/me` | Cancels only the signed-in user's RSVP. |
| `POST /api/events` | Creates an event with the signed-in user as organiser. |
| `PATCH /api/events/{id}` | Updates only the supplied fields; organiser only. |
| `GET /api/events/{id}/attendees` | Lists attendees; organiser only. |
| `GET /api/user/me/events` | Returns the signed-in user's RSVPs, starting with the earliest event, plus rank and RSVP count. |
| `GET /api/organisers/{id}/stats` | Returns an organiser's event count, attendance aggregates and rank across organisers. |


Send protected requests with `Authorization: Bearer <token>`. Event timestamps
must include a timezone, and the end must be later than the start. The database
enforces one RSVP per user per event.

### Example

With the local seed data, sign in as the sample user and save the token:

```sh
TOKEN=$(curl -fsS http://127.0.0.1:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"alice@example.com","password":"password123"}' \
  | python -c 'import json, sys; print(json.load(sys.stdin)["token"])')
curl -fsS http://127.0.0.1:8000/api/user/me/events \
  -H "Authorization: Bearer $TOKEN"
curl -fsS http://127.0.0.1:8000/api/organisers/1/stats
```

The analytics calculations run in PostgreSQL. Personal RSVP rank uses
`ROW_NUMBER()` with an event-ID tie-breaker, and `COUNT(*) OVER ()` supplies the
personal total. Organiser stats count RSVPs per event before aggregation, including
events with zero RSVPs; `RANK()` ranks organisers by total events, with shared
places for ties. An organiser without any events has no stats and returns 404.



## Tests

Create a disposable database named `nc_plus_one_test` and provide its connection
URL. The integration suite resets this separate database with known fixtures.

```sh
python -m pip install -r requirements-dev.txt
createdb nc_plus_one_test
export NC_TEST_DATABASE_URL='postgresql://YOUR_USER:YOUR_PASSWORD@localhost:5432/nc_plus_one_test'
python -m pytest -q
```

The same suite runs against PostgreSQL 16 in GitHub Actions. It covers successful
requests as well as validation, authentication, ownership, duplicate RSVPs and
attendance aggregates.

This is a local portfolio demo. The seeded accounts are examples, not a
production sign-in system. Do not deploy with the sample dataset or a shared JWT secret.
