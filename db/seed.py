"""Rebuild the local development tables and bulk-load the example dataset."""
import json
from pathlib import Path

import bcrypt
from psycopg2.extras import execute_values

from db.connection import transaction

DATA = Path(__file__).with_name("data")
SCHEMA = """
DROP TABLE IF EXISTS rsvps, events, venues, users;
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE venues (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    address TEXT,
    capacity INT NOT NULL CHECK (capacity >= 0)
);
CREATE TABLE events (
    id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    description VARCHAR(255),
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL CHECK (ends_at > starts_at),
    organiser_id INTEGER NOT NULL REFERENCES users(id),
    venue_id INTEGER NOT NULL REFERENCES venues(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE rsvps (
    id SERIAL PRIMARY KEY,
    attendee_id INTEGER NOT NULL REFERENCES users(id),
    event_id INTEGER NOT NULL REFERENCES events(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (attendee_id, event_id)
);
CREATE INDEX rsvps_event_id_idx ON rsvps (event_id);
CREATE INDEX events_organiser_id_idx ON events (organiser_id);
"""


def records(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def seed():
    users = [
        (user["name"], user["email"],
         bcrypt.hashpw(user["password"].encode(), bcrypt.gensalt()).decode())
        for user in records("users")
    ]
    venues = [(venue["name"], venue["address"], venue["capacity"]) for venue in records("venues")]
    event_fields = ("title", "description", "starts_at", "ends_at", "organiser_id", "venue_id")
    events = [tuple(event[key] for key in event_fields) for event in records("events")]
    rsvps = [(rsvp["attendee_id"], rsvp["event_id"]) for rsvp in records("rsvps")]
    with transaction() as conn, conn.cursor() as cursor:
        cursor.execute(SCHEMA)
        execute_values(cursor, "INSERT INTO users (name, email, password) VALUES %s", users)
        execute_values(cursor, "INSERT INTO venues (name, address, capacity) VALUES %s", venues)
        execute_values(
            cursor,
            """INSERT INTO events (title, description, starts_at, ends_at, organiser_id, venue_id)
               VALUES %s""",
            events,
        )
        execute_values(cursor, "INSERT INTO rsvps (attendee_id, event_id) VALUES %s", rsvps)


if __name__ == "__main__":
    seed()
    print("Seeded NC Plus One.")
