"""Render the welcome screen without starting a Streamlit server."""

import unittest
from pathlib import Path

from src.areas import USER_CONFIG_PATH

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class WelcomeRenderTests(unittest.TestCase):
    def test_welcome_renders_without_a_saved_place(self) -> None:
        from streamlit.testing.v1 import AppTest

        config_existed = USER_CONFIG_PATH.exists()
        app = AppTest.from_file(str(APP_PATH), default_timeout=30)
        app.run()
        self.assertEqual(list(app.exception), [])
        text = " ".join(block.value for block in app.markdown)
        self.assertIn("When is the", text)
        self.assertIn("rock", text)
        if not config_existed:
            self.assertFalse(
                USER_CONFIG_PATH.exists(),
                "The welcome screen must not create data/user_config.json.",
            )


if __name__ == "__main__":
    unittest.main()
