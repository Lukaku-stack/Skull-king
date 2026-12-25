"""Tests del motor de Skull King (sin red). Ejecutar:  py -m unittest discover -s tests -v"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from game_engine import (  # noqa: E402
    Card, calculate_round_scores, create_deck, deck_size, evaluate_trick, is_legal_move, max_rounds_for,
)
from room_manager import RoomManager  # noqa: E402


def suit(s, v):
    return Card(f"{s}_{v}", "SUIT", suit=s, value=v, name=f"{v} {s}")


def sp(t, cid=None):
    return Card(cid or t.lower(), t, name=t)


def trick(*items):
    """items: (player, card[, choice])"""
    return [{"player_id": i[0], "player_name": i[0], "card": i[1], "choice": i[2] if len(i) > 2 else None} for i in items]


class DeckTests(unittest.TestCase):
    def test_deck_sizes_and_unique_ids(self):
        for exp in (False, True):
            d = create_deck(exp)
            self.assertEqual(len(d), deck_size(exp))
            self.assertEqual(len({c.id for c in d}), len(d), "ids de carta duplicados")
        types = [c.type for c in create_deck(True)]
        self.assertEqual(types.count("TIGRESS"), 1)
        self.assertEqual(types.count("WHITE_WHALE"), 1)
        self.assertEqual(types.count("LOOT"), 2)
        self.assertEqual(types.count("KRAKEN"), 1)

    def test_max_rounds_cap(self):
        self.assertEqual(max_rounds_for(8, False, 10), 8)   # 70 // 8
        self.assertEqual(max_rounds_for(8, True, 10), 9)    # 74 // 8
        self.assertEqual(max_rounds_for(2, True, 10), 10)
        self.assertEqual(max_rounds_for(3, True, 0), 1)


class EvalTests(unittest.TestCase):
    def test_mermaid_beats_skull_king(self):
        r = evaluate_trick(trick(("a", sp("SKULL_KING")), ("b", sp("MERMAID")), ("c", suit("red", 3))))
        self.assertEqual(r["winner_id"], "b")
        self.assertEqual(r["bonuses"]["b"], 50)

    def test_skull_king_captures_pirates(self):
        r = evaluate_trick(trick(("a", sp("PIRATE")), ("b", sp("SKULL_KING")), ("c", sp("PIRATE", "p2"))))
        self.assertEqual(r["winner_id"], "b")
        self.assertEqual(r["bonuses"]["b"], 60)

    def test_pirate_beats_mermaid(self):
        r = evaluate_trick(trick(("a", sp("MERMAID")), ("b", sp("PIRATE"))))
        self.assertEqual(r["winner_id"], "b")
        self.assertEqual(r["bonuses"]["b"], 20)

    def test_tigress_as_pirate_wins(self):
        r = evaluate_trick(trick(("a", suit("black", 14)), ("b", sp("TIGRESS"), "pirate")))
        self.assertEqual(r["winner_id"], "b")

    def test_tigress_as_escape_loses(self):
        for choice in ("escape", None, "loquesea"):
            r = evaluate_trick(trick(("a", suit("red", 1)), ("b", sp("TIGRESS"), choice)))
            self.assertEqual(r["winner_id"], "a", choice)

    def test_tigress_pirate_loses_to_skull_king(self):
        r = evaluate_trick(trick(("a", sp("TIGRESS"), "pirate"), ("b", sp("SKULL_KING"))))
        self.assertEqual(r["winner_id"], "b")
        self.assertEqual(r["bonuses"]["b"], 30)

    def test_trump_beats_led_suit(self):
        r = evaluate_trick(trick(("a", suit("red", 13)), ("b", suit("black", 2)), ("c", suit("red", 14))))
        self.assertEqual(r["winner_id"], "b")

    def test_led_suit_highest_wins_offsuit_ignored(self):
        r = evaluate_trick(trick(("a", suit("red", 5)), ("b", suit("blue", 14)), ("c", suit("red", 9))))
        self.assertEqual(r["winner_id"], "c")

    def test_escape_lead_then_suit(self):
        r = evaluate_trick(trick(("a", sp("ESCAPE")), ("b", suit("blue", 2)), ("c", suit("red", 9))))
        self.assertEqual(r["winner_id"], "b")  # el primer palo jugado manda

    def test_all_escapes_first_wins(self):
        r = evaluate_trick(trick(("a", sp("ESCAPE")), ("b", sp("ESCAPE", "e2")), ("c", sp("LOOT"))))
        self.assertEqual(r["winner_id"], "a")

    def test_kraken_destroys(self):
        r = evaluate_trick(trick(("a", sp("KRAKEN")), ("b", sp("SKULL_KING"))))
        self.assertIsNone(r["winner_id"])
        self.assertTrue(r["is_kraken"])

    def test_white_whale_highest_number(self):
        r = evaluate_trick(trick(("a", sp("SKULL_KING")), ("b", sp("WHITE_WHALE")), ("c", suit("red", 4)), ("d", suit("blue", 9))))
        self.assertEqual(r["winner_id"], "d")

    def test_white_whale_without_numbers_first_wins(self):
        r = evaluate_trick(trick(("a", sp("PIRATE")), ("b", sp("WHITE_WHALE"))))
        self.assertEqual(r["winner_id"], "a")

    def test_bonus_14(self):
        r = evaluate_trick(trick(("a", suit("red", 14)), ("b", suit("black", 14))))
        self.assertEqual(r["winner_id"], "b")
        self.assertEqual(r["bonuses"]["b"], 30)
        r = evaluate_trick(trick(("a", suit("red", 14)), ("b", suit("red", 2))),
                           {"include_expansions": True, "bonus_14s": False, "pirate_abilities": True})
        self.assertEqual(r["bonuses"]["a"], 0)

    def test_pirate_abilities_off(self):
        cfg = {"include_expansions": True, "bonus_14s": True, "pirate_abilities": False}
        r = evaluate_trick(trick(("a", sp("SKULL_KING")), ("b", sp("MERMAID"))), cfg)
        self.assertEqual(r["winner_id"], "a")
        self.assertEqual(r["bonuses"]["a"], 0)

    def test_legal_moves(self):
        hand = [suit("red", 3), suit("blue", 4), sp("PIRATE")]
        self.assertFalse(is_legal_move(hand, hand[1], "red"))
        self.assertTrue(is_legal_move(hand, hand[0], "red"))
        self.assertTrue(is_legal_move(hand, hand[2], "red"))
        self.assertTrue(is_legal_move([suit("blue", 4)], suit("blue", 4), "red"))
        self.assertTrue(is_legal_move(hand, hand[1], None))


class ScoreTests(unittest.TestCase):
    def test_scores(self):
        res = calculate_round_scores({
            "a": {"bid": 0, "tricks_won": 0, "bonus_earned": 30},
            "b": {"bid": 0, "tricks_won": 1},
            "c": {"bid": 2, "tricks_won": 2, "bonus_earned": 30},
            "d": {"bid": 3, "tricks_won": 1, "bonus_earned": 50},
            "e": {"bid": 1, "tricks_won": 1, "bonus_earned": 0, "loot_bonus": 20},
        }, 4)
        self.assertEqual(res["a"]["points"], 40)    # 0 acertado: 10*ronda, sin bonus
        self.assertEqual(res["b"]["points"], -40)
        self.assertEqual(res["c"]["points"], 70)    # 40 + 30
        self.assertEqual(res["d"]["points"], -20)   # sin bonus al fallar
        self.assertEqual(res["e"]["points"], 40)    # 20 + botín 20


def legal_cards(player, led_suit):
    return [c for c in player["hand"] if is_legal_move(player["hand"], c, led_suit)]


def play_full_game(n_players, expansions, rng, max_rounds=10):
    room = RoomManager()
    room.register_host("HOST")
    for i in range(n_players):
        r = room.add_player(f"s{i}", f"P{i}", user_id=f"u{i}")
        assert not r.get("error"), r
    res = room.start_game(include_expansions=expansions, max_rounds=max_rounds)
    assert res["success"], res

    seen_rounds = 0
    guard = 0
    while room.state != "GAME_OVER":
        guard += 1
        assert guard < 5000, "bucle infinito"
        if room.state == "BIDDING":
            for p_id in list(room.turn_order):
                r = room.submit_bid(p_id, rng.randint(0, room.current_round))
                assert r["success"], r
            assert room.state == "PLAYING"
        elif room.state == "PLAYING":
            kraken_tricks = 0
            cur_round = room.current_round
            total_won_before = sum(room.players[i]["tricks_won"] for i in room.turn_order)
            assert total_won_before == 0
            while room.state in ("PLAYING", "TRICK_RESULT"):
                if room.state == "TRICK_RESULT":
                    if room.last_trick_result["winner_id"] is None:
                        kraken_tricks += 1
                    r = room.finish_trick_and_continue()
                    if r.get("round_over"):
                        break
                    continue
                pid = room.turn_order[room.current_turn_index]
                p = room.players[pid]
                options = legal_cards(p, room.led_suit)
                assert options, "sin jugadas legales"
                c = rng.choice(options)
                r = room.play_card(pid, c.id, rng.choice(["pirate", "escape", None]))
                assert r["success"], r
            assert room.state in ("ROUND_RESULT", "GAME_OVER")
            won = sum(room.players[i]["tricks_won"] for i in room.turn_order)
            assert won + kraken_tricks == cur_round, (won, kraken_tricks, cur_round)
            for i in room.turn_order:
                assert room.players[i]["hand"] == []
            seen_rounds += 1
        elif room.state == "ROUND_RESULT":
            assert room.next_round()
        else:
            raise AssertionError(f"estado inesperado {room.state}")
    assert seen_rounds == room.max_rounds
    assert len(room.round_history) == room.max_rounds
    return room


class SimulationTests(unittest.TestCase):
    def test_random_games_all_player_counts(self):
        rng = random.Random(12345)
        games = 0
        for n in range(2, 9):
            for expansions in (False, True):
                for _ in range(40):
                    room = play_full_game(n, expansions, rng)
                    games += 1
                    # el marcador acumulado coincide con la suma de las rondas
                    for p_id in room.turn_order:
                        p = room.players[p_id]
                        total = sum(h["results"][p["pid"]]["points"] for h in room.round_history)
                        self.assertEqual(total, p["score"])
        self.assertEqual(games, 7 * 2 * 40)
        print(f"\n[sim] {games} partidas completas simuladas sin errores")

    def test_max_players_deal_never_runs_out(self):
        rng = random.Random(7)
        room = play_full_game(8, True, rng, max_rounds=10)
        self.assertEqual(room.max_rounds, 9)


class RoomRulesTests(unittest.TestCase):
    def make_room(self, n=3):
        room = RoomManager()
        room.register_host("HOST")
        for i in range(n):
            room.add_player(f"s{i}", f"P{i}", user_id=f"u{i}")
        return room

    def test_cannot_start_alone(self):
        room = self.make_room(1)
        self.assertFalse(room.start_game()["success"])

    def test_no_new_player_mid_game_but_reconnect_ok(self):
        room = self.make_room(3)
        room.start_game()
        self.assertTrue(room.add_player("new", "Intruso").get("error"))
        room.remove_player("s1")
        self.assertFalse(room.players["s1"]["connected"])
        r = room.add_player("s1b", "P1", user_id="u1")
        self.assertTrue(r["reconnected"])
        self.assertEqual(room.turn_order, ["s0", "s1b", "s2"])
        self.assertEqual(len(room.players["s1b"]["hand"]), 1)

    def test_reconnect_keeps_turn_and_trick(self):
        room = self.make_room(3)
        room.start_game()
        for pid in room.turn_order:
            room.submit_bid(pid, 0)
        first = room.turn_order[room.current_turn_index]
        card = room.players[first]["hand"][0]
        room.play_card(first, card.id)
        room.remove_player(first)
        room.add_player("again", "x", user_id=room.players[first]["user_id"])
        self.assertEqual(room.current_trick[0]["player_id"], "again")
        nxt = room.turn_order[room.current_turn_index]
        self.assertNotEqual(nxt, "again")

    def test_bid_validation(self):
        room = self.make_room(2)
        room.start_game()
        self.assertFalse(room.submit_bid("s0", 5)["success"])
        self.assertFalse(room.submit_bid("s0", -1)["success"])
        self.assertTrue(room.submit_bid("s0", 1)["success"])
        self.assertFalse(room.submit_bid("s0", 0)["success"])   # no se puede cambiar
        self.assertFalse(room.submit_bid("HOST", 0)["success"])
        r = room.submit_bid("s1", 0)
        self.assertTrue(r["all_bidded"])
        self.assertFalse(room.submit_bid("s1", 0)["success"])   # ya no es la fase

    def test_wrong_turn_rejected(self):
        room = self.make_room(3)
        room.start_game()
        for pid in room.turn_order:
            room.submit_bid(pid, 0)
        other = room.turn_order[(room.current_turn_index + 1) % 3]
        card = room.players[other]["hand"][0]
        self.assertFalse(room.play_card(other, card.id)["success"])

    def test_kick_midgame_restarts_round_or_lobby(self):
        room = self.make_room(3)
        room.start_game()
        self.assertEqual(room.kick_player("s2"), "restarted")
        self.assertEqual(room.state, "BIDDING")
        self.assertEqual(room.turn_order, ["s0", "s1"])
        self.assertEqual(room.kick_player("s1"), "lobby")
        self.assertEqual(room.state, "LOBBY")

    def test_finish_trick_ignored_if_cancelled(self):
        room = self.make_room(2)
        room.start_game()
        room.reset_to_lobby()
        self.assertTrue(room.finish_trick_and_continue().get("skipped"))
        self.assertEqual(room.state, "LOBBY")

    def test_loot_alliance_bonus(self):
        room = self.make_room(2)
        room.start_game(include_expansions=True)
        a, b = room.turn_order
        # montar una mano controlada: a gana con un 14 negro, b tira el botín
        room.players[a]["hand"] = [suit("black", 14)]
        room.players[b]["hand"] = [sp("LOOT", "loot_1")]
        room.submit_bid(a, 1)
        room.submit_bid(b, 0)
        room.state = "PLAYING"
        room.current_turn_index = room.turn_order.index(a)
        room.trick_leader_index = room.current_turn_index
        room.play_card(a, "black_14")
        room.play_card(b, "loot_1")
        self.assertEqual(room.alliances, [(a, b)])
        room.finish_trick_and_continue()
        last = room.round_history[-1]["results"]
        pa, pb = room.players[a]["pid"], room.players[b]["pid"]
        # a: 20 base + 20 (14 negro) + 20 botín = 60 ; b: 10*1 + 20 botín = 30 (ronda 1, apuesta 0)
        self.assertEqual(last[pa]["points"], 60)
        self.assertEqual(last[pb]["points"], 30)

    def test_lead_pirate_sets_no_led_suit(self):
        room = self.make_room(3)
        room.start_game()
        for pid in room.turn_order:
            room.submit_bid(pid, 0)
        order = room.turn_order
        room.players[order[0]]["hand"] = [sp("PIRATE", "p1")]
        room.players[order[1]]["hand"] = [suit("red", 5)]
        room.players[order[2]]["hand"] = [suit("blue", 6)]
        room.current_turn_index = 0
        room.trick_leader_index = 0
        room.play_card(order[0], "p1")
        room.play_card(order[1], "red_5")
        self.assertIsNone(room.led_suit)


if __name__ == "__main__":
    unittest.main(verbosity=2)
