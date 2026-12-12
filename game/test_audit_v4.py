from itertools import product
import unittest

import engine as game


class AuditRegression(unittest.TestCase):
    def close_envelopes(self, state):
        game.phase(state, "Конверти")
        game.nextstep(state, {}, 0)
        return state["reserve"]

    def test_public_signature_and_collusion(self):
        for flag, audience, expected in [
            ("signature", game.A, game.D),
            ("signature", game.K, game.K),
            ("collusion", game.A, game.D),
            ("collusion", game.K, game.K),
        ]:
            with self.subTest(flag=flag, audience=audience):
                state = game.newgame()
                state.update(r=11, park="Самовільні роботи")
                text = game.writer["П4"] if flag == "signature" else game.cards[452]
                game.give(state, game.F, text, share=True)
                game.player(state, game.F, {"op": "share", "to": audience, "id": 1})
                self.assertEqual(game.flag(state, flag), audience == game.A)
                self.assertEqual(self.close_envelopes(state), expected)

    def test_automatic_revelation_only_if_refused(self):
        for threat in ["Розголос підпису колишнього мера", "Оприлюднення домовленості колишнього мера"]:
            for agreed in [True, False]:
                with self.subTest(threat=threat, agreed=agreed):
                    state = game.newgame()
                    state.update(r=11, park="Самовільні роботи")
                    game.mark(state, "agree", agreed)
                    game.mark(state, "threat", threat)
                    game.opening(state)
                    self.assertEqual(
                        self.close_envelopes(state), game.K if agreed else game.D
                    )

    def test_resolved_park_is_not_open_dispute(self):
        for park in [game.STOP, game.BREAK, game.DEAL, "Огляд зупинено", "Без рішення"]:
            with self.subTest(park=park):
                state = game.newgame()
                state.update(r=12, park=park)
                self.assertEqual(self.close_envelopes(state), game.D)
        for park in [game.STOP, game.BREAK]:
            self.assertEqual(game.parkchoices({"park": park}), ["Захистити заборону"])

    def test_all_pass_matrix(self):
        first_box = {game.D: "Хрест", game.K: "Порт"}
        for preparation in product(range(3), repeat=6):
            prep = {p: game.boxes[p][i - 1] for p, i in zip(game.R, preparation) if i}
            for park, first in [(game.DEAL, game.D), ("Самовільні роботи", game.K)]:
                for answer in (True, False, None):
                    state = game.newgame()
                    state.update(r=12, park=park, prep=prep.copy())
                    self.assertEqual(self.close_envelopes(state), first)
                    if answer is not None:
                        game.player(state, first, {"op": "reserve", "yes": answer})
                    game.nextstep(state, {}, 0)
                    actor = (
                        first if answer else next(p for p in first_box if p != first)
                    )
                    self.assertEqual(state["actor"], actor)
                    self.assertEqual(
                        state["prep"], prep | {actor: prep.get(actor, first_box[actor])}
                    )

    def test_z04_is_interest_without_booking(self):
        for answer in (0, 1, None):
            state = game.newgame()
            state["r"] = 1
            request = dict(
                who=game.G, to=game.Z, code="З04", opts=["А", "Б"], repeat=False
            )
            if answer is not None:
                request["a"] = answer
            state["asks"] = [request]
            game.finish_questions(state)
            game.opening(state)
            self.assertEqual(
                any(x["text"] == game.cards[232] for x in state["logs"][game.Z]),
                answer == 0,
            )
            self.assertFalse(game.flag(state, "booking"))

    def test_early_scene_and_r12_private_reminders(self):
        for refused in (True, False):
            state = game.newgame()
            state.update(r=10, park=game.DEAL)
            game.phase(state, "Подія")
            game.mark(state, "recognition")
            if refused:
                game.player(state, game.J, {"op": "special", "key": "avoid"})
                with self.assertRaises(ValueError):
                    game.player(state, game.J, {"op": "special", "key": "dream"})
            else:
                game.player(state, game.J, {"op": "special", "key": "dream"})
                game.player(
                    state,
                    game.J,
                    {"op": "sceneReply", "scene": "dream", "text": "Покажи майстерню."},
                )
            state.update(r=12, park=game.BREAK)
            game.phase(state, "Вступ")
            game.nextstep(state, {}, 0)
            self.assertEqual(
                sum(x["text"] == game.cards[676] for x in state["logs"][game.J]),
                int(not refused),
            )
            self.assertFalse(
                any(x["text"] == game.cards[677] for x in state["logs"][game.J])
            )
            for role in game.R:
                self.assertEqual(
                    sum(
                        x["src"] == "Нагадування перед вибором"
                        for x in state["logs"][role]
                    ),
                    1,
                )

    def test_excerpt_has_no_extra_text_or_disclosure(self):
        state = game.newgame()
        state["r"] = 11
        original = game.writer["П4"]
        game.give(state, game.F, original, share=True)
        with self.assertRaises(ValueError):
            game.player(
                state,
                game.F,
                {"op": "share", "to": game.A, "id": 1, "excerpt": "Інший текст"},
            )
        excerpt = original.split(".")[0]
        game.player(
            state, game.F, {"op": "share", "to": game.A, "id": 1, "excerpt": excerpt}
        )
        self.assertEqual(state["logs"][game.D][-1]["text"], excerpt)
        self.assertFalse(game.flag(state, "signature"))
