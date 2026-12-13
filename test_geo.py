import unittest

from geo import Point, geometric_median, haversine_km, solve


class GeometryTests(unittest.TestCase):
    def test_identical_points_return_the_point(self) -> None:
        point = Point(1.3521, 103.8198)
        self.assertEqual(geometric_median([point, point]), point)

    def test_two_points_median_is_between_them(self) -> None:
        result = geometric_median([Point(1.0, 103.0), Point(1.1, 103.1)])
        self.assertGreater(result.lat, 1.0)
        self.assertLess(result.lat, 1.1)
        self.assertGreater(result.lng, 103.0)
        self.assertLess(result.lng, 103.1)

    def test_haversine_distance_is_positive(self) -> None:
        distance = haversine_km(
            Point(1.3521, 103.8198),
            Point(1.290270, 103.851959),
        )
        self.assertGreater(distance, 5)
        self.assertLess(distance, 9)

    def test_solve_returns_distances_for_every_point(self) -> None:
        points = [Point(1.0, 103.0), Point(1.1, 103.1)]
        solution = solve(points)
        self.assertEqual(len(solution.distances), 2)
        self.assertAlmostEqual(solution.average_km,
                               sum(solution.distances) / 2)


if __name__ == "__main__":
    unittest.main()
