import bcrypt
import pytest
from psycopg2.errors import UniqueViolation

from db.connection import transaction
from db.seed import records, seed


def seeded_counts():
    with transaction() as conn, conn.cursor() as cursor:
        return {
            table: count(cursor, table)
            for table in ("users", "venues", "events", "rsvps")
        }


def count(cursor, table):
    # Only internal, fixed table names from seeded_counts are passed here.
    cursor.execute(f"SELECT count(*) FROM {table}")
    return cursor.fetchone()[0]


def test_seed_rebuilds_every_table_repeatably(client):
    expected = {table: len(records(table)) for table in ("users", "venues", "events", "rsvps")}
    assert seeded_counts() == expected
    seed()
    assert seeded_counts() == expected
    with transaction() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT id, password FROM users WHERE email = %s", ("alice@example.com",))
        user_id, hashed = cursor.fetchone()
        assert user_id == 1
        assert bcrypt.checkpw(b"password123", hashed.encode())


def test_rsvps_are_unique_per_event_and_attendee(client):
    with pytest.raises(UniqueViolation):
        with transaction() as conn, conn.cursor() as cursor:
            cursor.execute(
                """INSERT INTO rsvps (attendee_id, event_id)
                   SELECT attendee_id, event_id FROM rsvps ORDER BY id LIMIT 1"""
            )
