"""Read models built with PostgreSQL aggregates and window functions."""
from fastapi import APIRouter, HTTPException
from psycopg2.extras import RealDictCursor

from db.connection import transaction
from db.event_management import UserID, checked_id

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


@router.get("/organisers/{organiser_id}/stats")
def get_organiser_stats(organiser_id: str):
    organiser_id = checked_id(organiser_id)
    with transaction() as conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            WITH attendance_per_event AS (
                SELECT e.id, e.organiser_id, COUNT(r.id) AS attendance
                FROM events e LEFT JOIN rsvps r ON r.event_id = e.id
                GROUP BY e.id, e.organiser_id
            ), organiser_totals AS (
                SELECT organiser_id,
                       COUNT(*) AS total_events,
                       ROUND(AVG(attendance), 1) AS avg_attendance,
                       MAX(attendance) AS best_attended_count
                FROM attendance_per_event
                GROUP BY organiser_id
            ), ranked_organisers AS (
                SELECT *, RANK() OVER (ORDER BY total_events DESC) AS organiser_rank
                FROM organiser_totals
            )
            SELECT ro.organiser_id, u.name, ro.total_events, ro.avg_attendance,
                   ro.best_attended_count, ro.organiser_rank
            FROM ranked_organisers ro JOIN users u ON u.id = ro.organiser_id
            WHERE ro.organiser_id = %s
            """,
            (organiser_id,),
        )
        stats = cursor.fetchone()
    if stats is None:
        raise HTTPException(404, "Organiser not found")
    # Ensure a one-decimal JSON number, including for integral averages.
    stats["avg_attendance"] = float(stats["avg_attendance"])
    return {"stats": stats}
