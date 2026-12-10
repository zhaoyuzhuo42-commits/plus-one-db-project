import pytest

EVENT = {
    "title": "Summer Rooftop Social",
    "description": "Networking and live music.",
    "starts_at": "2027-06-19T18:30:00+01:00",
    "ends_at": "2027-06-19T20:30:00+01:00",
    "venue_id": 2,
}


def auth(client, user="alice"):
    reply = client.post(
        "/api/auth/login", json={"email": f"{user}@example.com", "password": "password123"},
    )
    assert reply.status_code == 200, reply.text
    return {"Authorization": "Bearer " + reply.json()["token"]}


def test_create_rsvp_and_reject_duplicate(client):
    headers = auth(client)
    response = client.post("/api/events/1/rsvp", headers=headers, json={"attendee_id": 5})
    assert response.status_code == 201
    assert response.json()["rsvp"]["attendee_id"] == 1
    assert response.json()["rsvp"]["event_id"] == 1
    assert client.post("/api/events/1/rsvp", headers=headers).status_code == 409
    assert client.post("/api/events/999/rsvp", headers=headers).status_code == 404


def test_cancel_only_own_rsvp(client):
    headers = auth(client)
    assert client.delete("/api/events/1/rsvp/me", headers=headers).status_code == 404
    assert client.post("/api/events/1/rsvp", headers=headers).status_code == 201
    removed = client.delete("/api/events/1/rsvp/me", headers=headers)
    assert removed.status_code == 204
    assert removed.content == b""
    assert client.delete("/api/events/1/rsvp/me", headers=headers).status_code == 404
    all_for_event = client.get("/api/events/1/attendees", headers=headers).json()["attendees"]
    assert all_for_event
    assert 1 not in {user["id"] for user in all_for_event}


def test_create_event_organiser_always_from_token(client):
    headers = auth(client)
    response = client.post("/api/events", headers=headers, json={**EVENT, "organiser_id": 2})
    assert response.status_code == 201
    event = response.json()["event"]
    assert event["organiser_id"] == 1
    assert event["venue_id"] == 2
    assert client.get(f"/api/events/{event['id']}").json()["event"]["title"] == EVENT["title"]


@pytest.mark.parametrize("values", [
    {},
    {**EVENT, "starts_at": "yesterday"},
    {**EVENT, "starts_at": "2027-06-19T18:30:00"},
    {**EVENT, "ends_at": EVENT["starts_at"]},
    {**EVENT, "venue_id": True},
    {**EVENT, "venue_id": 999},
])
def test_create_event_validation(client, values):
    assert client.post("/api/events", headers=auth(client), json=values).status_code == 400


def test_organiser_can_patch_one_field_and_not_change_organiser(client):
    headers = auth(client)
    original = client.get("/api/events/1").json()["event"]
    reply = client.patch(
        "/api/events/1", headers=headers, json={"description": "Updated text", "organiser_id": 2},
    )
    assert reply.status_code == 200
    result = reply.json()["event"]
    assert result["description"] == "Updated text"
    assert result["organiser_id"] == 1
    assert result["title"] == original["title"]
    assert result["starts_at"] == original["starts_at"]
    assert result["ends_at"] == original["ends_at"]


def test_patch_validates_full_resulting_date_range(client):
    headers = auth(client)
    assert client.patch("/api/events/1", headers=headers, json={"starts_at": "invalid"}).status_code == 400
    assert client.patch(
        "/api/events/1", headers=headers, json={"ends_at": "2000-06-19T20:30:00+01:00"},
    ).status_code == 400
    assert client.patch("/api/events/999", headers=headers, json={}).status_code == 404


def test_attendees_visible_only_to_organiser_and_no_passwords(client):
    alice = auth(client)
    event = client.get("/api/events/1/attendees", headers=alice)
    assert event.status_code == 200
    attendees = event.json()["attendees"]
    assert attendees
    assert all(set(item) == {"id", "name", "email"} for item in attendees)
    assert client.get("/api/events/999/attendees", headers=alice).status_code == 404
    # Event 2 belongs to a different seeded user.
    assert client.get("/api/events/2/attendees", headers=alice).status_code == 403
    assert client.patch("/api/events/2", headers=alice, json={"title": "Updated"}).status_code == 403


@pytest.mark.parametrize(("method", "path"), [
    ("post", "/api/events"),
    ("post", "/api/events/1/rsvp"),
    ("delete", "/api/events/1/rsvp/me"),
    ("patch", "/api/events/1"),
    ("get", "/api/events/1/attendees"),
])
def test_protected_routes_reject_missing_or_invalid_token(client, method, path):
    request = getattr(client, method)
    assert request(path).status_code == 401
    assert request(path, headers={"Authorization": "Bearer not-a-token"}).status_code == 401
