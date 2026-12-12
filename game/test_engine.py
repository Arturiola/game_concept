import unittest, random
from unittest.mock import patch
from engine import *


def play(seed=0):
    rng = random.Random(seed)
    s = newgame()
    phase(s, "Знайомство")
    covered = set()
    for _ in range(90):
        if s["phase"] == "Епілог":
            return s, covered
        if s["phase"] == "Вибір":
            if s["r"] < 13:
                for p in R:
                    i = rng.randrange(3)
                    j = rng.randrange(len(s["menu"][p][i]))
                    covered.add((s["r"], p, i))
                    player(s, p, dict(op="choice", i=i, j=j))
                tick(s, 180)
                for q in s["asks"]:
                    player(
                        s,
                        q["to"],
                        dict(
                            op="answer",
                            who=q["who"],
                            a=rng.randrange(2),
                            doc="Парк",
                            note="Скажу за столом",
                        ),
                    )
            tick(s, 301)
            tick(s, 361)
        else:
            if s["phase"] == "Конверти":
                s["keep"] = {p: rng.choice([True, False]) for p in s["prep"]}
            if s["phase"] == "Бюлетені":
                s["vote"] = {p: rng.choice(candidates(s)) for p in R}
            nextstep(
                s,
                dict(
                    flags=(
                        [
                            "wood",
                            "song",
                            "teach",
                            "went",
                            "asked",
                            "star",
                            "helper",
                            "returnFirst",
                            "pulpit",
                        ]
                        if seed % 2
                        else []
                    )
                ),
                0,
            )
    raise AssertionError(s["phase"])


class Test(unittest.TestCase):
    def test_last_second(self):
        s = newgame()
        phase(s, "Знайомство")
        for _ in range(3):
            nextstep(s, dict(flags=[]), 0)
        tick(s, 180)
        tick(s, 300)
        tick(s, 359)
        player(s, J, dict(op="choice", i=1, j=0))
        tick(s, 360)
        self.assertEqual(s["choices"][J], [1, 0, False])
        for role in R[:-1]:
            self.assertEqual(s["choices"][role], [0, 0, True])

    def test_ballots(self):
        for last, winner in [(K, K), (N, "Ніхто")]:
            s = newgame()
            s.update(r=13, actor=F, syrus=last, vote=dict(zip(R, [K] * 3 + [G] * 3)))
            personal(s)
            self.assertTrue(s["logs"][F][0]["text"].endswith("· " + winner))
            self.assertIn("Версію не подано", s["logs"][F][-1]["text"])
            mark(s, "withdraw")
            self.assertNotIn(G, candidates(s))

    def test_same_envelope(self):
        shared = next(k for k in boxes[J] if k in boxes[F])
        for kept in [[], [J], [F], [J, F]]:
            s = newgame()
            phase(s, "Конверти")
            s.update(r=12, prep={J: shared, F: shared}, keep={p: p in kept for p in R})
            nextstep(s, {}, 0)
            if not kept:
                self.assertEqual(s["phase"], "Ультиматум")
                nextstep(s, {}, 0)
                self.assertIn(s["actor"], [K, D])
            else:
                self.assertIn(s["actor"], kept)
            self.assertEqual(s["phase"], "Бюлетені")
            self.assertGreaterEqual(len(s["prep"]), 2)

    def test_paths(self):
        seen = set()
        cases = set()
        for seed in range(500):
            with patch("engine.secrets.choice", random.Random(seed + 701).choice):
                s, c = play(seed)
            seen |= c
            self.assertEqual(len(s["history"]), 72)
            self.assertEqual(len(s["stage"]), 4)
            self.assertEqual(s["r"], 13)
            cases.add((s["prep"][s["actor"]], s["actor"]))
            self.assertTrue(
                all(
                    not any(x["src"] == "Л1 · лист Коломби" for x in s["logs"][p])
                    for p in R
                    if p != J
                )
            )
        self.assertEqual(len(seen), 216)
        self.assertEqual(cases, set(evidence))


if __name__ == "__main__":
    unittest.main()
