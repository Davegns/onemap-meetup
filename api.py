"""FastAPI endpoint for calculating a meeting point from OneMap locations."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import onemap
from geo import Point, solve


app = FastAPI(
    title="OneMap Meeting Point API",
    version="1.0.0",
)


class MeetingRequest(BaseModel):
    locations: list[str] = Field(
        min_length=1,
        max_length=onemap.MAX_LOCATIONS,
        description="Postal codes or addresses, for example ['238823', 'Marina Bay Sands'].",
    )
    strategy: Literal["centroid", "median", "minimax"] = "centroid"


class Coordinate(BaseModel):
    latitude: float
    longitude: float


class MeetingResponse(BaseModel):
    coordinate: Coordinate
    resolved_count: int
    address: str | None = None
    onemap_url: str


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "onemap-meeting-point", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/meeting-point", response_model=MeetingResponse)
def meeting_point(request: MeetingRequest) -> MeetingResponse:
    locations = [location.strip() for location in request.locations if location.strip()]
    if not locations:
        raise HTTPException(status_code=422, detail="At least one location is required.")

    try:
        client = onemap.OneMapClient()
        resolved = [client.resolve(location) for location in locations]
    except onemap.AuthError as exc:
        raise HTTPException(
            status_code=503,
            detail="OneMap authentication is not configured. Set ONEMAP_TOKEN.",
        ) from exc
    except onemap.OneMapError as exc:
        raise HTTPException(status_code=502, detail=f"OneMap request failed: {exc}") from exc

    failures = [item for item in resolved if item.place is None]
    if failures:
        details = "; ".join(
            f"{item.raw}: {item.error or 'not found'}" for item in failures
        )
        raise HTTPException(
            status_code=422,
            detail=f"Could not resolve every location. {details}",
        )

    points = [
        Point(item.place.lat, item.place.lng)
        for item in resolved
        if item.place is not None
    ]
    solution = solve(points, request.strategy)

    try:
        address = client.revgeocode(solution.center.lat, solution.center.lng) or None
    except Exception:
        address = None

    latitude = solution.center.lat
    longitude = solution.center.lng
    return MeetingResponse(
        coordinate=Coordinate(latitude=latitude, longitude=longitude),
        resolved_count=len(points),
        address=address,
        onemap_url=(
            f"https://www.onemap.gov.sg/?lat={latitude:.6f}&lng={longitude:.6f}"
        ),
    )
