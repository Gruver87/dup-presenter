from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from director_engine import ARCHETYPES, direct_idea  # noqa: E402
from idea_engine import idea_to_deck  # noqa: E402
from build_deck import validate_deck  # noqa: E402


class DirectorEngineTests(unittest.TestCase):
    def _idea(self) -> dict:
        return {
            "title": "Проверяемая тема",
            "genre": "case_study",
            "theme": "quantum_ledger",
            "aspect": "16:9",
            "lang": "ru",
            "slides": [
                {"type": "hero_3d", "title": "Начало", "subtitle": "Тема", "voice_text": "Начинаем разбор."},
                {"type": "timeline", "title": "Первый этап", "subtitle": "Проверка", "voice_text": "Сначала проверяем входные данные и описываем исходные условия перед основным этапом."},
                {"type": "kpi", "title": "Второй этап", "subtitle": "Результат", "voice_text": "Затем выполняем обработку и проверяем результат."},
                {"type": "quote", "title": "Главная мысль", "subtitle": "Итог", "voice_text": "Фиксируем итог и ограничения."},
                {"type": "outro_3d", "title": "Финал", "subtitle": "Готово", "voice_text": "Это завершение."},
            ],
        }

    def test_all_archetypes_validate_and_avoid_adjacent_reuse(self) -> None:
        for archetype in ARCHETYPES:
            with self.subTest(archetype=archetype):
                directed = direct_idea(self._idea(), archetype, aspect="1:1")
                deck = idea_to_deck(directed, slug=f"wizard-{archetype}")
                validate_deck(deck, check_assets=False)
                self.assertEqual(deck["director_archetype"], archetype)
                self.assertEqual(deck["aspect"], "1:1")
                for left, right in zip(deck["slides"], deck["slides"][1:]):
                    self.assertNotEqual(left["template_id"], right["template_id"])
                    self.assertNotEqual(left["camera_variant"], right["camera_variant"])
                self.assertEqual(deck["slides"][0]["type"], "hero_3d")
                self.assertEqual(deck["slides"][-1]["type"], "outro_3d")


if __name__ == "__main__":
    unittest.main()
