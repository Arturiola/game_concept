import unittest
from unittest.mock import patch

from engine import (
    A,
    D,
    F,
    G,
    J,
    K,
    Z,
    DEAL,
    OWN,
    PUB,
    R,
    boxes,
    card,
    cards,
    city,
    dispatch,
    dream,
    finish_questions,
    flag,
    mark,
    newgame,
    nextstep,
    opening,
    options,
    phase,
    player,
    quote,
)


class StoryRegressions(unittest.TestCase):
    def test_z01_only_reaches_dominic(self):
        s = newgame()
        s.update(r=1, menu={F: options(dict(s, r=1), F)}, choices={F: [2, 0, False]})
        dispatch(s)
        self.assertEqual([q["to"] for q in s["asks"]], [D])
        self.assertTrue(s["logs"][D])
        self.assertFalse(s["logs"][G])
        self.assertNotIn(quote(223), [x["text"] for x in s["logs"][G]])

    def test_theatre_card_requires_interest_or_ticket(self):
        for booking, ticket in [(False, False), (True, False), (False, True)]:
            with self.subTest(booking=booking, ticket=ticket):
                s = newgame()
                s.update(r=1, targets={Z: "Вбережи кар’єру."})
                mark(s, "booking", booking)
                opening(s)
                nextstep(s, {"flags": ["ticketSeen"] if ticket else []}, 0)
                self.assertEqual(
                    sum(c["text"] == cards[232] for c in s["logs"][Z]),
                    int(booking or ticket),
                )

    def test_gate_trigger_requires_consent_or_later_entry(self):
        for key, expected in [("420", False), ("421", 4)]:
            s = newgame()
            s["r"] = 4
            with patch("engine.secrets.choice", side_effect=lambda values: values[0]):
                city(s, key, "")
            self.assertEqual(flag(s, "gate"), expected)
        s["r"] = 6
        mark(s, "gate", False)
        with patch("engine.secrets.choice", side_effect=lambda values: values[0]):
            opening(s)
        self.assertEqual(flag(s, "gate"), 8)

    def test_park_inspection_has_private_result(self):
        s = newgame()
        s.update(r=6, park=DEAL)
        city(s, "620", "Огляд парку")
        self.assertEqual(s["park"], DEAL)
        self.assertEqual(s["logs"][K][-1]["src"], "Огляд парку")
        self.assertIn(DEAL, s["logs"][K][-1]["text"])
        self.assertFalse(s["logs"][G])

    def test_dream_is_single_and_refusal_is_binding(self):
        for refused in [False, True]:
            s = newgame()
            s["r"] = 12
            phase(s, "Вступ")
            if refused:
                player(s, J, {"op": "special", "key": "avoid"})
            nextstep(s, {}, 0)
            dream(s)
            self.assertEqual(
                sum(c["text"] in (cards[676], cards[677]) for c in s["logs"][J]),
                int(not refused),
            )

    def test_protests_announced_before_show(self):
        s = newgame()
        s.update(r=12, calls={D: "Цирк"})
        phase(s, "Біля дверей")
        nextstep(s, {"flags": ["support" + D]}, 0)
        self.assertTrue(
            s["logs"][F][-1]["text"].startswith("Підтримані вимоги перед прогоном")
        )
        self.assertFalse(s["stage"])
        nextstep(s, {}, 0)
        self.assertEqual(len(s["stage"]), 1)
        nextstep(s, {}, 0)
        self.assertFalse(flag(s, "support" + D))

    def test_choir_decisions_are_exclusive(self):
        s = newgame()
        s["r"] = 12
        phase(s, "Подія")
        with self.assertRaises(ValueError):
            nextstep(s, {"flags": ["independent", "left"]}, 0)
        self.assertFalse(flag(s, "independent") or flag(s, "left"))
        nextstep(s, {"flags": ["left"]}, 0)
        self.assertTrue(flag(s, "left"))
        self.assertFalse(flag(s, "independent"))

    def test_reserve_and_explicit_public_disclosure(self):
        for park, first, other in [(DEAL, D, K), ("Самовільні роботи", K, D)]:
            for answer in [True, False, None]:
                with self.subTest(park=park, answer=answer):
                    s = newgame()
                    s.update(
                        r=12, park=park, prep={first: boxes[first][1]}, stage=["Зрив"]
                    )
                    phase(s, "Конверти")
                    nextstep(s, {}, 0)
                    self.assertEqual(s["phase"], "Ультиматум")
                    self.assertEqual(s["reserve"], first)
                    self.assertNotIn("actor", s)
                    if answer is not None:
                        with self.assertRaises(ValueError):
                            player(s, other, {"op": "reserve", "yes": True})
                        player(s, first, {"op": "reserve", "yes": answer})
                    nextstep(s, {}, 0)
                    self.assertEqual(s["actor"], first if answer else other)
                    self.assertEqual(flag(s, "reserveLoss"), False if answer else first)
                    self.assertEqual(s["prep"][first], boxes[first][1])
                    nextstep(s, {}, 0)
                    self.assertEqual(s["phase"], "Результати ночі")
                    actor = s["actor"]
                    self.assertEqual(
                        [
                            p
                            for p in R
                            if any(x["src"] == "Результат ночі" for x in s["logs"][p])
                        ],
                        [actor],
                    )
                    nextstep(s, {}, 0)
                    self.assertEqual(s["phase"], "Виявлення")
                    recipient = D if actor == F else F
                    self.assertEqual(
                        [
                            p
                            for p in R
                            if any(
                                x["src"] == "Приватна знахідка" for x in s["logs"][p]
                            )
                        ],
                        [recipient],
                    )
                    self.assertFalse(
                        any(
                            (
                                "Сайрус загинув" in x["text"]
                                or "Він не дихає" in x["text"]
                            )
                            and x["cat"] == PUB
                            for p in R
                            for x in s["logs"][p]
                        )
                    )

    def test_z33_shares_receipt_without_granting_guarantee(self):
        s = newgame()
        s.update(
            r=10,
            asks=[
                dict(
                    who=Z,
                    to=G,
                    code="З33",
                    a=0,
                    opts=["Згода", "Відмова"],
                    repeat=False,
                )
            ],
        )
        finish_questions(s)
        self.assertIn("Театр · З33А", [x["src"] for x in s["logs"][G]])
        self.assertIn("Театр · З33А", [x[3] for x in s["later"]])
        self.assertFalse(flag(s, "guarantee"))
