import unittest
from unittest.mock import patch

import requests

from src.areas import Place, PlaceHit, load_builtin_areas
from src.locate import city_from_ip, city_from_payload
from src.lookup import FEATURED_AREAS
from src.suggestions import clean_saved, lookup_hits, suggestions_for


def _place(name: str, label: str, *, state: str, region: str, lat: float = 1.0, lon: float = 2.0) -> PlaceHit:
    return PlaceHit(
        name=name,
        label=label,
        lat=lat,
        lon=lon,
        elevation_m=None,
        region=region,
        state=state,
    )


class SuggestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.areas = load_builtin_areas()

    def test_red_lists_the_crag_before_cities_and_drops_the_same_name(self) -> None:
        places = (
            _place(
                "Red Rocks",
                "Red Rocks, Nevada, United States",
                state="US",
                region="Nevada, United States",
                lat=39.81,
                lon=-114.4,
            ),
            _place(
                "Las Vegas",
                "Las Vegas, Nevada, United States",
                state="US",
                region="Nevada, United States",
                lat=36.17,
                lon=-115.14,
            ),
        )
        items = suggestions_for("red", self.areas, places=places)
        self.assertEqual((items[0].kind, items[0].label, items[0].area_id), ("crag", "Red Rocks", "red-rocks"))
        self.assertTrue(items[0].detail.startswith("Crag · "))
        labels = [(item.kind, item.label) for item in items]
        self.assertNotIn(("place", "Red Rocks, Nevada"), labels)
        self.assertIn(("place", "Las Vegas, Nevada"), labels)

    def test_creek_keeps_both_crags_after_cities(self) -> None:
        city = _place("Creekside", "Creekside, Oregon, United States", state="US", region="Oregon, United States")
        items = suggestions_for("creek", self.areas, places=(city,))
        self.assertEqual(items[0].kind, "place")
        self.assertEqual(items[0].detail, "City")
        crags = [item.area_id for item in items if item.kind == "crag"]
        self.assertEqual(crags, ["indian-creek", "queen-creek"])

    def test_empty_query_is_near_you_then_featured_crags(self) -> None:
        near = {"label": "Phoenix, Arizona", "lat": 33.45, "lon": -112.07}
        items = suggestions_for("", self.areas, near=near)
        self.assertEqual(items[0].kind, "near")
        self.assertEqual(items[0].detail, "Near you")
        self.assertEqual(items[0].label, "Phoenix, Arizona")
        self.assertEqual([item.area_id for item in items[1:]], [area_id for area_id, _label in FEATURED_AREAS])
        prefixed = suggestions_for("phoe", self.areas, near=near)
        self.assertEqual(prefixed[0].kind, "near")
        unrelated = suggestions_for("zzzz", self.areas, near=near)
        self.assertTrue(all(item.kind != "near" for item in unrelated))

    def test_us_cities_are_shortened_and_listed_before_other_countries(self) -> None:
        places = (
            _place("Paris", "Paris, Île-de-France, France", state="FR", region="Île-de-France, France", lat=48.8, lon=2.3),
            _place(
                "Las Vegas",
                "Las Vegas, Nevada, United States",
                state="US",
                region="Nevada, United States",
                lat=36.17,
                lon=-115.14,
            ),
        )
        items = suggestions_for("zzzz", self.areas, places=places)
        self.assertEqual([(item.kind, item.label, item.detail) for item in items], [
            ("place", "Las Vegas, Nevada", "City"),
            ("place", "Paris, Île-de-France, France", "City"),
        ])

    def test_zip_suggestion_uses_the_injected_hit(self) -> None:
        items = suggestions_for(
            "87102",
            self.areas,
            zip_hit=(35.0844, -106.6504, "Albuquerque, NM 87102"),
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].kind, "zip")
        self.assertEqual(items[0].detail, "ZIP")
        self.assertEqual(items[0].label, "Albuquerque, NM 87102")
        self.assertEqual(items[0].lat, 35.0844)

    def test_clean_saved_roundtrip_and_rejections(self) -> None:
        payload = {
            "kind": "crag",
            "label": "Red Rocks",
            "detail": "Crag · Las Vegas, Nevada",
            "area_id": "red-rocks",
            "lat": "36.135",
            "lon": -115.427,
            "query": "Red Rocks",
        }
        cleaned = clean_saved(payload)
        self.assertIsNotNone(cleaned)
        assert cleaned is not None
        self.assertEqual(cleaned["lat"], 36.135)
        self.assertEqual(cleaned["area_id"], "red-rocks")
        self.assertEqual(clean_saved(cleaned), cleaned)
        self.assertIsNone(clean_saved({**payload, "kind": "town"}))
        self.assertIsNone(clean_saved({**payload, "area_id": ""}))
        self.assertIsNone(clean_saved({**payload, "lat": None}))
        self.assertIsNone(clean_saved({**payload, "lat": 120}))
        self.assertIsNone(clean_saved(None))
        self.assertIsNone(clean_saved("Red Rocks"))
        zip_saved = clean_saved(
            {
                "kind": "zip",
                "label": "Albuquerque, NM 87102",
                "detail": "ZIP",
                "area_id": "",
                "lat": 35.08,
                "lon": -106.65,
                "query": "87102",
            }
        )
        self.assertIsNotNone(zip_saved)
        assert zip_saved is not None
        self.assertEqual(zip_saved["kind"], "zip")
        self.assertEqual(zip_saved["query"], "87102")


class LookupHitTests(unittest.TestCase):
    @patch("src.suggestions.search_places")
    @patch("src.suggestions.resolve_place")
    def test_short_and_partial_numbers_stay_local(self, resolve_place, search_places) -> None:
        for query in ("", "re", "871", "8710"):
            with self.subTest(query=query):
                self.assertEqual(lookup_hits(query), ((), None))
        search_places.assert_not_called()
        resolve_place.assert_not_called()

    @patch("src.suggestions.search_places")
    @patch("src.suggestions.resolve_place")
    def test_full_zip_uses_resolve_place(self, resolve_place, search_places) -> None:
        resolve_place.return_value = Place("found", 35.08, -106.65, "Albuquerque, NM 87102")
        places, zip_hit = lookup_hits("87102")
        self.assertEqual(places, ())
        self.assertEqual(zip_hit, (35.08, -106.65, "Albuquerque, NM 87102"))
        search_places.assert_not_called()
        resolve_place.assert_called_once_with("87102")

    @patch("src.suggestions.search_places", side_effect=requests.RequestException("offline"))
    @patch("src.suggestions.resolve_place")
    def test_place_search_failure_returns_no_cities(self, resolve_place, search_places) -> None:
        self.assertEqual(lookup_hits("Las Vegas"), ((), None))
        search_places.assert_called_once()
        resolve_place.assert_not_called()


class LocateTests(unittest.TestCase):
    def test_payload_reads_city_and_aliases(self) -> None:
        found = city_from_payload(
            {"success": True, "city": "Austin", "region": "Texas", "latitude": 30.27, "longitude": -97.74}
        )
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found["label"], "Austin, Texas")
        self.assertEqual(found["kind"], "near")
        self.assertEqual(found["detail"], "Near you")
        alias = city_from_payload({"city": "Austin", "regionName": "Texas", "lat": 30.2, "lon": -97.7})
        self.assertIsNotNone(alias)
        assert alias is not None
        self.assertEqual(alias["label"], "Austin, Texas")

    def test_payload_rejects_failures(self) -> None:
        self.assertIsNone(city_from_payload({"success": False, "city": "Austin", "latitude": 1, "longitude": 2}))
        self.assertIsNone(city_from_payload({"city": "Austin"}))
        self.assertIsNone(city_from_payload({"success": True, "city": "", "latitude": 1, "longitude": 2}))
        self.assertIsNone(city_from_payload(None))
        self.assertIsNone(city_from_payload([]))

    @patch("src.locate.requests.get")
    def test_missing_and_private_ips_do_not_fetch(self, get) -> None:
        for ip in (None, "", "127.0.0.1", "::1", "10.1.2.3", "192.168.1.9", "172.16.0.4", "172.31.255.1", "not-an-ip"):
            with self.subTest(ip=ip):
                self.assertIsNone(city_from_ip(ip))
        get.assert_not_called()

    @patch("src.locate.requests.get", side_effect=requests.RequestException("offline"))
    def test_public_ip_failure_returns_none(self, get) -> None:
        self.assertIsNone(city_from_ip("8.8.8.8"))
        get.assert_called_once()
        self.assertIn("8.8.8.8", get.call_args.args[0])
        self.assertEqual(get.call_args.kwargs["timeout"], 2.5)


if __name__ == "__main__":
    unittest.main()
