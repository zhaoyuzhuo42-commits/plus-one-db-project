# NC Plus One

NC Plus One is a portfolio REST API for a community-events platform. It uses Python,
FastAPI and PostgreSQL. The current API includes event browsing and user accounts
with bcrypt password hashes and signed bearer tokens.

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

## Tests

Create a disposable database named `nc_plus_one_test` and provide its connection
URL. The integration suite resets this separate database with known fixtures.

```sh
python -m pip install -r requirements-dev.txt
createdb nc_plus_one_test
export NC_TEST_DATABASE_URL='postgresql://YOUR_USER:YOUR_PASSWORD@localhost:5432/nc_plus_one_test'
python -m pytest -q
```
