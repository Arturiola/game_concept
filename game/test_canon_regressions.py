import unittest
from pathlib import Path

from story import raw


class CanonRegressions(unittest.TestCase):
    def test_claudine_is_the_incumbent_mayor(self):
        self.assertIn("Ти мерка містечка", raw)
        self.assertIn("балотуєшся на переобрання", raw)
        self.assertIn("Колишній мер, чоловік Клодін", raw)
        self.assertNotIn("Ти дружина мера", raw)
        self.assertNotIn("Причетність дружини не успадковується", raw)
        self.assertIn("Клодін чула обіцянку колишнього мера", raw)
        engine = Path(__file__).with_name("engine.py").read_text(encoding="utf-8")
        self.assertIn("Розголос підпису колишнього мера", engine)
        self.assertNotIn("Розголос підпису мера", engine)

    def test_leroux_executions_precede_colombas_death(self):
        self.assertIn(
            "перш ніж вона встигла б пов’язати живого Жуля зі справою Леру й викрити давнє викрадення",
            raw,
        )
        self.assertNotIn(
            "поки нитка від живого Жуля не привела до страти Леру",
            raw,
        )
        self.assertIn("Двадцять шість років тому зник шестирічний Жуль", raw)
        self.assertIn("Десять років тому, коли загинула Коломба, йому було 22", raw)


if __name__ == "__main__":
    unittest.main()
