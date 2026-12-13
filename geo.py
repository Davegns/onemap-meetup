"""Geometry helpers for finding a fair meeting point."""

from __future__ import annotations

import math
from dataclasses import dataclass

EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True)
class Point:
    lat: float
    lng: float


def haversine_km(a: Point, b: Point) -> float:
    """Great-circle distance in kilometres."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    dlat = lat2 - lat1
    dlng = math.radians(b.lng - a.lng)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(h)))


def centroid(points: list[Point]) -> Point:
    """Arithmetic mean position (fast, but skewed by outliers)."""
    if not points:
        raise ValueError("no points")
    return Point(sum(p.lat for p in points) / len(points),
                 sum(p.lng for p in points) / len(points))


def _total_distance(candidate: Point, points: list[Point]) -> float:
    return sum(haversine_km(candidate, p) for p in points)


def geometric_median(points: list[Point], tolerance: float = 1e-7,
                     max_iterations: int = 500) -> Point:
    """Weiszfeld iteration: the point minimising total travel distance."""
    if not points:
        raise ValueError("no points")
    if len(points) == 1:
        return points[0]

    guess = centroid(points)
    for _ in range(max_iterations):
        numerator_lat = numerator_lng = 0.0
        denominator = 0.0
        for point in points:
            distance = haversine_km(guess, point)
            if distance < 1e-9:
                return point
            weight = 1.0 / distance
            numerator_lat += point.lat * weight
            numerator_lng += point.lng * weight
            denominator += weight
        new = Point(numerator_lat / denominator, numerator_lng / denominator)
        if haversine_km(guess, new) < tolerance:
            return new
        guess = new
    return guess


def minimax_center(points: list[Point], start: Point | None = None,
                   step_km: float = 1.0, min_step_km: float = 0.002) -> Point:
    """Hill-climb to the point that minimises the furthest member's distance."""
    if not points:
        raise ValueError("no points")
    if len(points) == 1:
        return points[0]

    def score(candidate: Point) -> float:
        return max(haversine_km(candidate, p) for p in points)

    current = start or centroid(points)
    best = score(current)
    step = step_km
    while step > min_step_km:
        improved = False
        for dlat, dlng in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            candidate = Point(current.lat + dlat * step / 111.0,
                              current.lng + dlng * step / 111.0)
            value = score(candidate)
            if value < best - 1e-9:
                current, best, improved = candidate, value, True
                break
        if not improved:
            step /= 2
    return current


@dataclass
class MeetingSolution:
    center: Point
    distances: list[float]

    @property
    def total_km(self) -> float:
        return sum(self.distances)

    @property
    def average_km(self) -> float:
        return self.total_km / len(self.distances) if self.distances else 0.0

    @property
    def max_km(self) -> float:
        return max(self.distances) if self.distances else 0.0


def solve(points: list[Point], strategy: str = "median") -> MeetingSolution:
    if strategy == "centroid":
        center = centroid(points)
    elif strategy == "minimax":
        center = minimax_center(points)
    else:
        center = geometric_median(points)
    return MeetingSolution(center=center,
                           distances=[haversine_km(center, p) for p in points])


def format_km(km: float) -> str:
    if km < 1:
        return f"{km * 1000:.0f} m"
    return f"{km:.1f} km"
