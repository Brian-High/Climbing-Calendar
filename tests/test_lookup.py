import unittest

from src.areas import load_builtin_areas
from src.lookup import FEATURED_AREAS, match_area


class MatchAreaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.areas = load_builtin_areas()

    def test_featured_area_ids_exist(self) -> None:
        ids = {area.id for area in self.areas}
        for area_id, _label in FEATURED_AREAS:
            with self.subTest(area_id=area_id):
                self.assertIn(area_id, ids)

    def test_named_queries_resolve_to_one_area(self) -> None:
        cases = {
            "Red Rocks": "red-rocks",
            "red rock": "red-rocks",
            "red-rocks": "red-rocks",
            "joshua tree": "joshua-tree",
            "yosemite": "yosemite-valley",
            "hueco": "hueco-tanks",
            "Smith Rock": "smith-rock",
        }
        for query, area_id in cases.items():
            with self.subTest(query=query):
                match = match_area(self.areas, query)
                self.assertIsNotNone(match)
                assert match is not None
                self.assertEqual(match.id, area_id)

    def test_empty_unknown_and_ambiguous_queries_are_none(self) -> None:
        for query in ("Las Vegas", "creek", "", "rock"):
            with self.subTest(query=query):
                self.assertIsNone(match_area(self.areas, query))


if __name__ == "__main__":
    unittest.main()
