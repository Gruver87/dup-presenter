"""Console UI wiring for peer-steal VO trim + contact-sheet pins."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "scripts" / "console_ui.html").read_text(encoding="utf-8")
JS = (ROOT / "scripts" / "console_static" / "console_app.js").read_text(encoding="utf-8")


class TestConsolePeerStealUi(unittest.TestCase):
    def test_html_has_vo_trim_and_pin_controls(self) -> None:
        for needle in (
            'id="compVoiceTrimBtn"',
            'id="compApiScript"',
            'id="qaPinsBox"',
            'id="qaLbPinBtn"',
            'id="qaLbPinNote"',
            'id="qaPinsReloadBtn"',
        ):
            self.assertIn(needle, HTML, msg=needle)

    def test_js_wires_apis(self) -> None:
        self.assertIn('/api/voice/trim', JS)
        self.assertIn('/api/qa/contact-sheet/pin', JS)
        self.assertIn('/api/qa/contact-sheet/init', JS)
        self.assertIn("compVoiceTrimBtn", JS)
        self.assertIn("qaLbPinBtn", JS)
        self.assertIn("renderQaPins", JS)


if __name__ == "__main__":
    unittest.main()
