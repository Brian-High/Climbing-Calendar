import unittest

import folium

from src.pin_map import US_CENTER, build_pin_map, click_move


class PinMapTests(unittest.TestCase):
    def test_default_map_is_the_us_without_a_marker(self) -> None:
        canvas = build_pin_map(None, None)
        self.assertEqual(list(canvas.location), list(US_CENTER))
        self.assertEqual(canvas.options.get("zoom"), 4)
        self.assertFalse(any(isinstance(child, folium.Marker) for child in canvas._children.values()))

    def test_pin_centers_the_map_and_adds_a_marker(self) -> None:
        canvas = build_pin_map(36.135, -115.427, zoom=8)
        self.assertEqual(list(canvas.location), [36.135, -115.427])
        self.assertEqual(canvas.options.get("zoom"), 8)
        self.assertTrue(any(isinstance(child, folium.Marker) for child in canvas._children.values()))

    def test_custom_center_when_there_is_no_pin(self) -> None:
        canvas = build_pin_map(None, None, center_lat=35.08, center_lon=-106.65, zoom=5)
        self.assertEqual(list(canvas.location), [35.08, -106.65])
        self.assertEqual(canvas.options.get("zoom"), 5)

    def test_click_move_ignores_the_current_pin(self) -> None:
        self.assertIsNone(click_move(36.135, -115.427, {"lat": 36.135, "lng": -115.427}))
        self.assertEqual(
            click_move(36.135, -115.427, {"lat": 36.2, "lng": -115.5}),
            (36.2, -115.5),
        )
        self.assertEqual(click_move(None, None, {"lat": 40.0, "lng": -105.0}), (40.0, -105.0))
        self.assertIsNone(click_move(None, None, None))
