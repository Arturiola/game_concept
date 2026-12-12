"""Integration test. Uses an isolated database, HTTP clients and synthetic clock."""

import os, tempfile, unittest, json, sys
from unittest.mock import patch
from fastapi.testclient import TestClient

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATA=tmp.name,
    OWNER_SETUP="test-only-initialization-12345678",
    ORIGIN="https://game.test",
)
import server as api
from engine import *


def client():
    return TestClient(
        api.app, base_url=api.URL, headers={"origin": api.URL, "x-game": "1"}
    )


def get(c):
    r = c.get("/api")
    assert r.status_code == 200
    return r.json()


def post(c, op, ok=True, **d):
    r = c.post("/api", json=dict(op=op, step=get(c).get("step"), **d))
    assert (r.status_code == 200) == ok, (op, r.status_code, r.text)
    return r.json()


class Party(unittest.TestCase):
    def test_active_envelope(self):
        self.play_party(True)

    def test_reserve_envelope(self):
        self.play_party(False)

    def play_party(self, active_envelope):
        api.state = dict(
            setup=api.hashit(os.environ["OWNER_SETUP"]), admin="", room=None
        )
        api.save()
        t = [20000.0]
        with patch("time.time", lambda: t[0]):
            h = client()
            outsider = client()
            secret = "only-for-testing"
            post(h, "setup", key=os.environ["OWNER_SETUP"], new=secret)
            post(outsider, "setup", False, key=os.environ["OWNER_SETUP"], new=secret)
            post(h, "create")
            key = get(h)["join"].split("=")[1]
            assert h.get("/qr").content.startswith(b"\x89PNG")
            self.assertEqual(outsider.get("/book").status_code, 403)
            people = [client() for _ in R]
            for i, x in enumerate(people):
                post(x, "join", key=key, sex="Ч" if i % 2 else "Ж", name=str(i))
                if i == 4:
                    post(h, "start", False)
                    post(outsider, "join", False, key=key, sex="Ж", name="7")
            post(h, "start")
            users = {get(x)["role"]: x for x in people}
            assert set(users) == set(R)
            post(outsider, "join", False, key=key, sex="Ч", name="0")
            for p, x in users.items():
                data = get(x)
                assert (
                    len(data["log"]) == 1
                    and data["log"][0]["text"] == T[71 + R.index(p)]
                )
                post(x, "next", False)
            post(h, "next")
            post(h, "next", flags=["wood"])
            post(h, "next")
            self.assertEqual(get(users[F])["menu"][0], [WORK[1]])
            for p in [F, D, K, G, Z]:
                post(users[p], "choice", i=2, j=0)
            t[0] += 179
            self.assertEqual(get(h)["phase"], "Вибір")
            t[0] += 1
            self.assertEqual(len(get(users[J])["asks"]), 2)
            self.assertEqual(len(get(users[K])["outgoing"]), 1)
            self.assertNotIn("memory", get(users[K])["outgoing"][0])
            post(users[J], "answer", who=K, a=0)
            post(users[J], "answer", False, who=K, a=1)
            t[0] += 120
            for c in [h, *people]:
                self.assertEqual(get(c)["phase"], "Додаткова хвилина")
            t[0] += 40
            post(h, "pause")
            t[0] += 90
            self.assertEqual(get(h)["seconds"], 20)
            saved = api.db.execute("select data from state").fetchone()[0]
            api.state = json.loads(saved)
            self.assertTrue(get(users[F])["paused"])
            old = users[J]
            id = next(x["id"] for x in get(h)["roster"] if x["role"] == J)
            post(h, "rebind", id=id)
            code = get(h)["transfer"]["link"].split("=")[1]
            pin = post(outsider, "move", key=code)["pin"]
            self.assertEqual(get(outsider)["view"], "pending")
            post(h, "approve", pin=pin)
            users[J] = outsider
            self.assertEqual(get(old)["view"], "guest")
            self.assertEqual(get(outsider)["role"], J)
            post(h, "pause")
            t[0] += 19
            self.assertEqual(get(h)["seconds"], 1)
            t[0] += 1
            self.assertEqual(get(h)["phase"], "Подія")
            self.assertTrue(get(outsider)["log"][-1]["text"].endswith("автовибір"))
            for _ in range(120):
                state = get(h)
                n = state["r"]
                ph = state["phase"]
                if ph == "Епілог":
                    break
                if ph == "Вибір":
                    for p, c in users.items():
                        if n == 13:
                            post(c, "choice", who=F, why="Версія")
                        else:
                            i = (
                                2
                                if n == 12
                                else (
                                    1
                                    if (n, p) in [(6, J), (9, F), (9, G), (3, Z)]
                                    else 2 if (n, p) == (11, J) else 0
                                )
                            )
                            post(c, "choice", i=i, j=0)
                    t[0] += 180
                    self.assertEqual(get(h)["phase"], "Запити")
                    t[0] += 120
                else:
                    if ph == "Конверти":
                        for p, c in users.items():
                            post(c, "keep", yes=active_envelope and p == F)
                        self.assertNotIn("actor", get(h))
                    if ph == "Ультиматум":
                        reserve = [c for c in users.values() if get(c).get("reserve")]
                        self.assertEqual(len(reserve), 1)
                        for c in users.values():
                            if c != reserve[0]:
                                self.assertEqual(get(c)["phase"], "Між сценами")
                        reserve_role = get(reserve[0])["role"]
                        self.assertIn(reserve_role, [D, K])
                        self.assertFalse(get(h)["reserveReceived"])
                        self.assertNotIn("reserveReceived", get(reserve[0]))
                        post(reserve[0], "reserve", yes=True)
                        self.assertTrue(get(h)["reserveReceived"])
                        self.assertNotIn("reserveAccepted", get(h))
                        self.assertTrue(get(reserve[0])["done"])
                    if ph in ["Результати ночі", "Виявлення", "Зіставлення"]:
                        actor = F if active_envelope else reserve_role
                        recipient = D if actor == F else F
                        for role, c in users.items():
                            view = get(c)
                            if ph != "Зіставлення":
                                self.assertEqual(view["phase"], "Останній вечір")
                            cards = view["log"]
                            self.assertEqual(
                                any(x["src"] == "Результат ночі" for x in cards),
                                role == actor,
                            )
                            self.assertEqual(
                                any(x["src"] == "Приватна знахідка" for x in cards),
                                role == recipient and ph != "Результати ночі",
                            )
                            self.assertEqual(
                                any(x["src"] == "Висновок огляду" for x in cards),
                                role == recipient and ph == "Зіставлення",
                            )
                    if ph == "Бюлетені":
                        for p, c in users.items():
                            post(c, "vote", who=K)
                        self.assertNotIn("vote", get(h))
                    post(h, "next", flags=[])
            self.assertEqual(get(h)["phase"], "Епілог")
            for c in users.values():
                public_texts = [x["text"] for x in get(c)["log"] if x["cat"] == PUB]
                self.assertFalse(
                    any(
                        "Сайрус загинув" in text
                        or "бажати Сайрусові смерті" in text
                        or text.startswith("Виконавець ·")
                        for text in public_texts
                    )
                )
            self.assertEqual(get(h)["actor"], F if active_envelope else reserve_role)
            self.assertTrue(
                any(i["src"].startswith("Л1") for i in get(users[J])["log"])
            )
            self.assertTrue(any("Клодін 7" in i["text"] for i in get(users[F])["log"]))
            post(h, "reset", **{"pass": secret, "confirm": "СКИНУТИ"})
            self.assertTrue(all(get(c)["view"] == "guest" for c in users.values()))
            post(h, "create")
            post(old, "join", False, key=key, sex="Ч", name="8")


if __name__ == "__main__":
    unittest.main()
