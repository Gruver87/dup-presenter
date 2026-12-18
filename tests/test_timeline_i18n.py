"""Studio 07 English layer: dictionary/pattern translation, served as static, loaded by the console page."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import console_assets as ca  # noqa: E402

I18N_JS = SCRIPTS / "console_static" / "timeline_i18n.js"

NODE_HARNESS = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
global.MutationObserver = class { constructor(cb) { this.cb = cb; } observe() {} disconnect() {} };
global.NodeFilter = { SHOW_TEXT: 4, SHOW_ELEMENT: 1 };
global.document = {
  readyState: "complete",
  documentElement: { lang: "ru" },
  querySelector: () => null,
  getElementById: () => null,
};
global.window = { confirm: (m) => m, prompt: (m) => m };
eval(src);
const cases = JSON.parse(process.argv[2]);
process.stdout.write(JSON.stringify(cases.map((s) => window.tlI18n.translate(s))));
"""

CASES = {
    "Экспорт видео": "Export video",
    "  Собрать MP4 ": "Build MP4",
    "Видео 3": "Video 3",
    "Печать ProofPack": "ProofPack seal",
    "Готово: out/a-montage.mp4 · 17.513 с · 1280×720 · 31.2 МБ · со звуком · x264 (процессор), 11.4 с":
        "Done: out/a-montage.mp4 · 17.513 s · 1280×720 · 31.2 MB · with audio · x264 (CPU), 11.4 s",
    "Где считать:": "Run on:",
    "Фото → 3D-облёт с озвучкой ☁": "Photo → 3D orbit with voice-over ☁",
    "· клипов: 9 · файлов: 5": "· clips: 9 · files: 5",
    "clip.mp4 · 4.5 с": "clip.mp4 · 4.5 s",
    "Интернет: ON · deepseek-chat": "Internet: ON · deepseek-chat",
}
HONESTY = ("Печать ProofPack = SHA-256 отпечаток этого MP4 на момент сборки. Совпадение при проверке значит только, "
           "что файл побайтно тот же. Это не «подлинник», не авторство, не проверка качества и не PASS.")


@unittest.skipUnless(shutil.which("node"), "node not on PATH")
class TranslateTests(unittest.TestCase):
    def run_cases(self, items: list[str]) -> list:
        run = subprocess.run(["node", "-e", NODE_HARNESS, str(I18N_JS), json.dumps(items, ensure_ascii=False)],
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_exact_and_patterns(self) -> None:
        got = self.run_cases(list(CASES))
        self.assertEqual(dict(zip(CASES, got)), CASES)

    def test_seal_message_translated_including_honesty(self) -> None:
        msg = (f"Печать поставлена: out/proofpacks/a-montage-c901ab28c407.proofpack · SHA-256 c901ab28c4076f7b… · "
               f"сверка байтов: совпадают. {HONESTY}")
        (out,) = self.run_cases([msg])
        self.assertTrue(out.startswith("Seal recorded: out/proofpacks/a-montage-c901ab28c407.proofpack"), out)
        self.assertIn("byte check: match.", out)
        self.assertIn("not authenticity, authorship, a quality check or a PASS", out)
        self.assertNotRegex(out, "[А-Яа-яЁё]")

    def test_project_data_stays_untouched(self) -> None:
        self.assertEqual(self.run_cases(["Наш город", "English already", "T: Сцена 1: Наш город"]), [None, None, None])


class WiringTests(unittest.TestCase):
    def test_served_as_static_js(self) -> None:
        asset = ca.resolve_static_asset("/static/timeline_i18n.js")
        self.assertIsNotNone(asset)
        self.assertEqual(asset.status, 200)
        self.assertIn("javascript", asset.content_type)

    def test_console_page_loads_it_after_timeline_app(self) -> None:
        html = (SCRIPTS / "console_ui.html").read_text(encoding="utf-8")
        self.assertLess(html.index("/static/timeline_app.js"), html.index("/static/timeline_i18n.js"))


if __name__ == "__main__":
    unittest.main()
