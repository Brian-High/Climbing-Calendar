import unittest

from src.coverage import assess_coverage, weather_answer


class AssessCoverageTests(unittest.TestCase):
    def test_lexington_far_nearest_is_empty_loud(self):
        cov = assess_coverage(0, 0, 1100, place="Lexington", max_distance=400)
        self.assertEqual(cov.kind, "empty")
        self.assertEqual(cov.prompt_add, "loud")
        self.assertFalse(cov.show_chart)
        self.assertEqual(cov.headline, "No climbing areas near Lexington yet.")
        self.assertIn("1100 miles", cov.detail)
        self.assertEqual(
            cov.detail,
            "Add the crag you came for. Search for the place or drop a pin on the map. "
            "The nearest saved area is 1100 miles away.",
        )

    def test_no_catalog_does_not_mention_nearest_saved(self):
        cov = assess_coverage(0, 0, None, place="Lexington", max_distance=400)
        self.assertEqual(cov.kind, "empty")
        self.assertEqual(cov.prompt_add, "loud")
        self.assertNotIn("nearest saved", cov.detail)
        self.assertEqual(
            cov.detail,
            "Add the crag you came for. Search for the place or drop a pin on the map.",
        )

    def test_albuquerque_just_outside_slider_is_distance(self):
        cov = assess_coverage(0, 0, 80, place="Albuquerque", max_distance=50)
        self.assertEqual(cov.kind, "distance")
        self.assertEqual(cov.prompt_add, "quiet")
        self.assertFalse(cov.show_chart)
        self.assertIn("50 miles", cov.headline)
        self.assertEqual(cov.headline, "Nothing within 50 miles of Albuquerque.")
        self.assertEqual(
            cov.detail,
            "The nearest area is 80 miles away. Raise the distance to see it.",
        )

    def test_filters_hide_a_full_nearby_set(self):
        cov = assess_coverage(12, 0, 12, place="Las Vegas", max_distance=200)
        self.assertEqual(cov.kind, "filtered")
        self.assertEqual(cov.prompt_add, "quiet")
        self.assertFalse(cov.show_chart)
        self.assertEqual(cov.headline, "Nothing matches these filters.")
        self.assertEqual(
            cov.detail,
            "Change the climbing type or the area search. The areas are still on the list.",
        )

    def test_few_areas_near_las_vegas_are_sparse_banner(self):
        cov = assess_coverage(2, 2, 18, place="Las Vegas", max_distance=200)
        self.assertEqual(cov.kind, "sparse")
        self.assertEqual(cov.prompt_add, "banner")
        self.assertTrue(cov.show_chart)
        self.assertEqual(cov.headline, "Only a few areas near Las Vegas.")
        self.assertEqual(cov.detail, "Missing one? Add it. It takes a minute.")

    def test_sparse_hidden_by_filters(self):
        cov = assess_coverage(2, 0, 18, place="Las Vegas", max_distance=200)
        self.assertEqual(cov.kind, "sparse")
        self.assertFalse(cov.show_chart)
        self.assertIn("filters", cov.detail)
        self.assertEqual(
            cov.detail,
            "Missing one? Add it. It takes a minute. "
            "These filters hide the areas that are nearby.",
        )

    def test_enough_areas_are_ready(self):
        cov = assess_coverage(8, 8, 12, place="Las Vegas", max_distance=200)
        self.assertEqual(cov.kind, "ready")
        self.assertEqual(cov.headline, "")
        self.assertEqual(cov.detail, "")
        self.assertTrue(cov.show_chart)
        self.assertEqual(cov.prompt_add, "quiet")

    def test_distance_includes_exactly_250_miles(self):
        cov = assess_coverage(0, 0, 250, place="Denver", max_distance=100)
        self.assertEqual(cov.kind, "distance")
        self.assertEqual(cov.prompt_add, "quiet")
        self.assertEqual(
            cov.detail,
            "The nearest area is 250 miles away. Raise the distance to see it.",
        )

    def test_beyond_250_miles_is_empty_loud(self):
        cov = assess_coverage(0, 0, 251, place="Denver", max_distance=100)
        self.assertEqual(cov.kind, "empty")
        self.assertEqual(cov.prompt_add, "loud")
        self.assertIn("251 miles", cov.detail)


class WeatherAnswerTests(unittest.TestCase):
    def test_red_rocks_in_the_pocket(self):
        self.assertEqual(
            weather_answer("Red Rocks", 68.2, "right"),
            "Red Rocks · this week · 68° high · in the pocket",
        )

    def test_zion_cold_band(self):
        answer = weather_answer("Zion", 40, "cold")
        self.assertIn("cold", answer)
        self.assertEqual(answer, "Zion · this week · 40° high · cold")


if __name__ == "__main__":
    unittest.main()
