from collections import Counter
from datetime import datetime

import pytest

from db.seed import records
from tests.test_event_management import EVENT, auth


def test_my_events_only_returns_my_rsvps_with_rank_and_count(client):
    response = client.get("/api/user/me/events", headers=auth(client))
    assert response.status_code == 200
    actual = response.json()["events"]
    fields = {"id", "title", "starts_at", "rsvp_date", "event_rank", "total_rsvps"}
    events = {i: e for i, e in enumerate(records("events"), start=1)}
    expected = sorted(
        (rsvp["event_id"] for rsvp in records("rsvps") if rsvp["attendee_id"] == 1),
        key=lambda identifier: (datetime.fromisoformat(events[identifier]["starts_at"]), identifier),
    )
    assert actual
    assert [event["id"] for event in actual] == expected
    assert [event["event_rank"] for event in actual] == list(range(1, len(actual) + 1))
    for event in actual:
        assert set(event) == fields
        assert event["title"] == events[event["id"]]["title"]
        assert event["total_rsvps"] == len(expected)
        assert datetime.fromisoformat(event["rsvp_date"]).utcoffset() is not None


def test_my_events_requires_authentication_and_can_be_empty(client):
    assert client.get("/api/user/me/events").status_code == 401
    assert client.get(
        "/api/user/me/events", headers={"Authorization": "Bearer not-a-token"},
    ).status_code == 401
    account = {"name": "New User", "email": "new@example.org", "password": "demo-password"}
    assert client.post("/api/auth/register", json=account).status_code == 201
    token = client.post("/api/auth/login", json=account).json()["token"]
    reply = client.get("/api/user/me/events", headers={"Authorization": f"Bearer {token}"})
    assert reply.status_code == 200
    assert reply.json() == {"events": []}


@pytest.mark.parametrize("organiser_id", [1, 2, 3])
def test_organiser_stats_compares_with_all_organisers(client, organiser_id):
    events = dict(enumerate(records("events"), start=1))
    event_counts = Counter(event["organiser_id"] for event in events.values())
    event_attendance = Counter(rsvp["event_id"] for rsvp in records("rsvps"))
    attendance = [event_attendance[i] for i, e in events.items() if e["organiser_id"] == organiser_id]
    response = client.get(f"/api/organisers/{organiser_id}/stats")
    assert response.status_code == 200
    assert response.json()["stats"] == {
        "organiser_id": organiser_id,
        "name": records("users")[organiser_id - 1]["name"],
        "total_events": len(attendance),
        "avg_attendance": round(sum(attendance) / len(attendance), 1),
        "best_attended_count": max(attendance),
        "organiser_rank": 1 + sum(n > len(attendance) for n in event_counts.values()),
    }


def test_organiser_stats_include_events_with_no_attendees(client):
    user = {"name": "New Organiser", "email": "organiser@example.org", "password": "demo-password"}
    new = client.post("/api/auth/register", json=user).json()["user"]
    url = f"/api/organisers/{new['id']}/stats"
    assert client.get(url).status_code == 404
    assert client.get("/api/organisers/999/stats").status_code == 404
    token = client.post("/api/auth/login", json=user).json()["token"]
    created = client.post("/api/events", json=EVENT, headers={"Authorization": f"Bearer {token}"})
    assert created.status_code == 201
    stats = client.get(url).json()["stats"]
    assert (stats["total_events"], stats["avg_attendance"], stats["best_attended_count"]) == (1, 0.0, 0)
