"""Read models built with PostgreSQL aggregates and window functions."""
from fastapi import APIRouter
from psycopg2.extras import RealDictCursor

from db.connection import transaction
from db.event_management import UserID

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/user/me/events")
def get_my_events(user_id: UserID):
    with transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT e.id, e.title, e.starts_at, r.created_at AS rsvp_date,
                   ROW_NUMBER() OVER (ORDER BY e.starts_at, e.id) AS event_rank,
                   COUNT(*) OVER () AS total_rsvps
            FROM rsvps r JOIN events e ON e.id = r.event_id
            WHERE r.attendee_id = %s
            ORDER BY e.starts_at, e.id
            """,
            (user_id,),
        )
        events = cursor.fetchall()
    return {"events": events}
