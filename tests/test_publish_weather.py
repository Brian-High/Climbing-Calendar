import importlib.util
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.areas import Area
from src.weather import ClimateProfile

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


publish = _load("publish_weather", ROOT / "scripts" / "publish_weather.py")
fixture_mod = _load("write_js_fixture", ROOT / "scripts" / "write_js_fixture.py")


def _area(area_id: str = "red-rocks") -> Area:
    return Area(
        id=area_id,
        name="Red Rocks",
        ring=2,
        region="Las Vegas",
        state="NV",
        lat=36.135,
        lon=-115.427,
        elevation_m=1200,
        types=["sport"],
        peak_months=[3, 4, 10, 11],
        style_offset_f=0.0,
        rain_sensitive=False,
    )


def _climate(fetched_at: str) -> dict:
    return {
        "t_opt_f": 70.0,
        "sigma_f": 12.0,
        "climate": {
            "fetched_at": fetched_at,
            "doy_high": [60.0] * 365,
            "doy_low": [40.0] * 365,
            "doy_precip": [0.01] * 365,
            "source": "climate",
        },
        "forecast": [{"date": "2026-12-20", "high": 55, "low": 40, "precip": 0}],
        "seasonal": [{"date": "2026-12-21", "kind": "weekly", "anomaly": 1, "precip": 0}],
    }


class PublishWeatherTests(unittest.TestCase):
    def test_fresh_climate_is_not_downloaded_again(self):
        now = datetime(2026, 12, 20, 5, tzinfo=timezone.utc)
        fetched = (now - timedelta(days=2)).isoformat().replace("+00:00", "Z")
        calls = {"climate": 0}

        def climate_for(_area):
            calls["climate"] += 1
            return None

        document = publish.assemble(
            [_area()],
            {"areas": {"red-rocks": _climate(fetched)}},
            now=now,
            forecast_for=lambda _area: [{"date": "2026-12-20", "high": 61, "low": 40, "precip": 0}],
            seasonal_for=lambda _area: [],
            climate_for=climate_for,
        )
        self.assertEqual(calls["climate"], 0)
        self.assertEqual(document["areas"]["red-rocks"]["t_opt_f"], 70.0)
        self.assertEqual(document["areas"]["red-rocks"]["forecast"][0]["high"], 61)

    def test_a_failed_forecast_keeps_the_previous_series(self):
        now = datetime(2026, 12, 20, 5, tzinfo=timezone.utc)
        fetched = (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        previous = _climate(fetched)
        document = publish.assemble(
            [_area()],
            {"areas": {"red-rocks": previous}},
            now=now,
            forecast_for=lambda _area: None,
            seasonal_for=lambda _area: None,
            climate_for=lambda _area: None,
        )
        saved = document["areas"]["red-rocks"]
        self.assertEqual(saved["forecast"], previous["forecast"])
        self.assertEqual(saved["seasonal"], previous["seasonal"])
        self.assertEqual(saved["climate"]["doy_high"], previous["climate"]["doy_high"])

    def test_stale_climate_uses_the_new_profile(self):
        now = datetime(2026, 12, 20, 5, tzinfo=timezone.utc)
        fetched = (now - timedelta(days=31)).isoformat().replace("+00:00", "Z")
        profile = ClimateProfile(80.0, 14.0, [1.0] * 365, [0.0] * 365, [0.0] * 365, "climate")
        document = publish.assemble(
            [_area()],
            {"areas": {"red-rocks": _climate(fetched)}},
            now=now,
            forecast_for=lambda _area: [],
            seasonal_for=lambda _area: [],
            climate_for=lambda _area: profile,
        )
        saved = document["areas"]["red-rocks"]
        self.assertEqual(saved["t_opt_f"], 80.0)
        self.assertEqual(saved["climate"]["doy_high"][0], 1.0)
        self.assertEqual(saved["climate"]["fetched_at"], "2026-12-20T05:00:00Z")

    def test_refuses_to_replace_a_file_with_an_empty_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "weather.json"
            path.write_text('{"areas":{"keep":1}}')
            with self.assertRaises(RuntimeError):
                publish.write_document(path, {"generated_at": "x", "areas": {}}, {"areas": {"keep": 1}})
            self.assertEqual(path.read_text(), '{"areas":{"keep":1}}')

    def test_unchanged_series_are_not_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "weather.json"
            path.write_text("ORIGINAL")
            areas = {"red-rocks": {"t_opt_f": 1}}
            wrote = publish.write_document(
                path,
                {"generated_at": "new", "areas": areas},
                {"areas": areas},
            )
            self.assertFalse(wrote)
            self.assertEqual(path.read_text(), "ORIGINAL")

    def test_from_cache_reads_local_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache / "climate").mkdir()
            (cache / "forecast").mkdir()
            climate = {
                "t_opt_f": 54.0,
                "sigma_f": 12.0,
                "doy_high": [1] * 365,
                "doy_low": [0] * 365,
                "doy_precip": [0] * 365,
                "source": "climate",
            }
            (cache / "climate" / "red-rocks.json").write_text(json.dumps(climate))
            (cache / "forecast" / "red-rocks.json").write_text("[]")
            now = datetime(2026, 12, 20, tzinfo=timezone.utc)
            document = publish.document_from_cache([_area()], cache, now)
            self.assertEqual(document["areas"]["red-rocks"]["t_opt_f"], 54.0)
            self.assertEqual(document["areas"]["red-rocks"]["forecast"], [])
            self.assertEqual(len(document["areas"]["red-rocks"]["climate"]["doy_high"]), 365)


class WorkflowContractTests(unittest.TestCase):
    def test_weather_workflow_can_dry_run_without_pushing(self):
        text = (ROOT / ".github" / "workflows" / "weather.yml").read_text()
        self.assertIn('cron: "0 5 * * *"', text)
        self.assertIn('cron: "0 17 * * *"', text)
        self.assertIn("dry_run", text)
        self.assertIn("inputs.dry_run != true", text)
        self.assertIn("[skip ci]", text)
        self.assertNotIn("\n  push:", text)

    def test_pages_workflow_deploys_web(self):
        text = (ROOT / ".github" / "workflows" / "pages.yml").read_text()
        self.assertIn("path: web", text)
        self.assertIn("pages: write", text)


class JsFixtureTests(unittest.TestCase):
    def test_checked_in_fixture_matches_score_weeks(self):
        path = ROOT / "web" / "test" / "fixtures" / "parity.json"
        saved = json.loads(path.read_text())
        self.assertEqual(saved, fixture_mod.build_fixture())
