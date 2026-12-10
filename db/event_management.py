"""Authenticated event management and RSVP routes."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Response
from psycopg2 import sql
from psycopg2.extras import RealDictCursor

from db.auth import authenticated_user, text_field
from db.connection import transaction

router = APIRouter(prefix="/api/events", tags=["events"])
UserID = Annotated[int, Depends(authenticated_user)]
EVENT_FIELDS = (
    "id", "title", "description", "starts_at", "ends_at",
    "venue_id", "organiser_id", "created_at",
)
RETURNING = sql.SQL(", ").join(map(sql.Identifier, EVENT_FIELDS))
WRITABLE = {"title", "description", "starts_at", "ends_at", "venue_id"}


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


def require_organiser(cursor, event_id, user_id):
    if event_exists(cursor, event_id) != user_id:
        raise HTTPException(403, "Only the organiser can access this resource")


def venue_exists(cursor, venue_id):
    cursor.execute("SELECT 1 FROM venues WHERE id = %s", (venue_id,))
    if cursor.fetchone() is None:
        raise HTTPException(400, "Unknown venue_id")


def event_fields(data, *, partial=False):
    if not isinstance(data, dict):
        raise HTTPException(400, "The request body must be a JSON object")
    # Identity and other server-managed fields are never read from the body.
    fields = {key: value for key, value in data.items() if key in WRITABLE}
    required = {"title", "starts_at", "ends_at", "venue_id"}
    if not partial and not required <= fields.keys():
        raise HTTPException(400, "title, starts_at, ends_at and venue_id are required")
    if "title" in fields:
        fields["title"] = text_field(fields, "title", 255).strip()
    description = fields.get("description")
    if description is not None and (not isinstance(description, str) or len(description) > 255):
        raise HTTPException(400, "description must be a string of at most 255 characters")
    if "venue_id" in fields:
        venue_id = fields["venue_id"]
        if type(venue_id) is not int or not 0 < venue_id <= 2_147_483_647:
            raise HTTPException(400, "venue_id must be a positive integer")
    for key in ("starts_at", "ends_at"):
        if key not in fields:
            continue
        try:
            instant = datetime.fromisoformat(fields[key])
            if instant.utcoffset() is None:
                raise ValueError
        except (ValueError, TypeError):
            raise HTTPException(400, f"{key} must be an ISO 8601 timestamp with a timezone") from None
        fields[key] = instant
    return fields


def check_range(starts_at, ends_at):
    if ends_at <= starts_at:
        raise HTTPException(400, "ends_at must be after starts_at")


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


@router.post("", status_code=201)
def create_event(user_id: UserID, data: Annotated[object, Body()] = None):
    values = event_fields(data)
    check_range(values["starts_at"], values["ends_at"])
    with transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        venue_exists(cursor, values["venue_id"])
        cursor.execute(
            sql.SQL(
                """INSERT INTO events (title, description, starts_at, ends_at, venue_id, organiser_id)
                   VALUES (%s, %s, %s, %s, %s, %s) RETURNING {}"""
            ).format(RETURNING),
            (
                values["title"], values.get("description"), values["starts_at"],
                values["ends_at"], values["venue_id"], user_id,
            ),
        )
        event = cursor.fetchone()
    return {"event": event}


@router.patch("/{event_id}")
def update_event(event_id: str, user_id: UserID, data: Annotated[object, Body()] = None):
    event_id = checked_id(event_id)
    with transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SELECT * FROM events WHERE id = %s FOR UPDATE", (event_id,))
        original = cursor.fetchone()
        if original is None:
            raise HTTPException(404, "Event not found")
        if original["organiser_id"] != user_id:
            raise HTTPException(403, "Only the organiser can update this event")
        values = event_fields(data, partial=True)
        check_range(values.get("starts_at", original["starts_at"]), values.get("ends_at", original["ends_at"]))
        if "venue_id" in values:
            venue_exists(cursor, values["venue_id"])
        if not values:
            return {"event": original}
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(key)) for key in values
        )
        cursor.execute(
            sql.SQL("UPDATE events SET {} WHERE id = %s RETURNING {}").format(assignments, RETURNING),
            (*values.values(), event_id),
        )
        updated = cursor.fetchone()
    return {"event": updated}


@router.get("/{event_id}/attendees")
def get_attendees(event_id: str, user_id: UserID):
    event_id = checked_id(event_id)
    with transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        require_organiser(cursor, event_id, user_id)
        cursor.execute(
            """
            SELECT u.id, u.name, u.email
            FROM rsvps r JOIN users u ON u.id = r.attendee_id
            WHERE r.event_id = %s
            ORDER BY u.name, u.id
            """,
            (event_id,),
        )
        attendees = cursor.fetchall()
    return {"attendees": attendees}
