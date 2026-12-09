"""Authenticated event management and RSVP routes."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg2.extras import RealDictCursor

from db.auth import authenticated_user
from db.connection import transaction

router = APIRouter(prefix="/api/events", tags=["events"])
UserID = Annotated[int, Depends(authenticated_user)]


def checked_id(raw):
    try:
        value = int(raw)
    except (ValueError, TypeError):
        raise HTTPException(400, "id is not a valid integer") from None
    if not -(2**31) <= value < 2**31:
        raise HTTPException(400, "id is outside the supported integer range")
    return value


def event_exists(cursor, event_id):
    cursor.execute("SELECT organiser_id FROM events WHERE id = %s", (event_id,))
    event = cursor.fetchone()
    if event is None:
        raise HTTPException(404, "Event not found")
    return event["organiser_id"]


@router.post("/{event_id}/rsvp", status_code=201)
def create_rsvp(event_id: str, user_id: UserID):
    event_id = checked_id(event_id)
    with transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        event_exists(cursor, event_id)
        cursor.execute(
            """
            INSERT INTO rsvps (attendee_id, event_id) VALUES (%s, %s)
            ON CONFLICT (attendee_id, event_id) DO NOTHING
            RETURNING id, attendee_id, event_id, created_at
            """,
            (user_id, event_id),
        )
        rsvp = cursor.fetchone()
        if rsvp is None:
            raise HTTPException(409, "You have already RSVPed to this event")
    return {"rsvp": rsvp}


@router.delete("/{event_id}/rsvp/me", status_code=204)
def delete_own_rsvp(event_id: str, user_id: UserID):
    event_id = checked_id(event_id)
    with transaction() as conn, conn.cursor() as cursor:
        cursor.execute(
            "DELETE FROM rsvps WHERE event_id = %s AND attendee_id = %s",
            (event_id, user_id),
        )
        if cursor.rowcount == 0:
            raise HTTPException(404, "RSVP not found")
    return Response(status_code=204)
