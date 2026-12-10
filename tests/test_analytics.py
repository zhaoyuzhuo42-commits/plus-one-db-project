from datetime import datetime

from db.seed import records
from tests.test_event_management import auth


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
