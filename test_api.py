from fastapi.testclient import TestClient

import api
import onemap
from onemap import Place, Resolved


class FakeClient:
    def __init__(self) -> None:
        self.places = {
            "238823": Place("238823", "Location A", "Address A", 1.0, 103.0, "238823"),
            "238824": Place("238824", "Location B", "Address B", 1.2, 103.2, "238824"),
        }

    def resolve(self, raw: str) -> Resolved:
        place = self.places.get(raw)
        return Resolved(raw, raw, place, None if place else "not found")

    def revgeocode(self, lat: float, lng: float) -> str:
        return "Test address"


def test_health(monkeypatch) -> None:
    client = TestClient(api.app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_meeting_point_returns_one_coordinate(monkeypatch) -> None:
    monkeypatch.setattr(api.onemap, "OneMapClient", FakeClient)
    client = TestClient(api.app)

    response = client.post(
        "/meeting-point",
        json={"locations": ["238823", "238824"], "strategy": "centroid"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["coordinate"] == {"latitude": 1.1, "longitude": 103.1}
    assert body["resolved_count"] == 2
    assert body["address"] == "Test address"
    assert "lat=1.100000&lng=103.100000" in body["onemap_url"]


def test_empty_location_list_is_rejected() -> None:
    client = TestClient(api.app)
    response = client.post("/meeting-point", json={"locations": []})
    assert response.status_code == 422


def test_more_than_ten_locations_is_rejected() -> None:
    client = TestClient(api.app)
    response = client.post(
        "/meeting-point",
        json={"locations": ["238823"] * (onemap.MAX_LOCATIONS + 1)},
    )
    assert response.status_code == 422


def test_unresolved_location_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(api.onemap, "OneMapClient", FakeClient)
    client = TestClient(api.app)
    response = client.post(
        "/meeting-point",
        json={"locations": ["238823", "unknown-place"]},
    )
    assert response.status_code == 422
    assert "Could not resolve every location" in response.json()["detail"]
