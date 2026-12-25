import random
import uuid

from game_engine import (
    LOOT_BONUS,
    calculate_round_scores,
    create_deck,
    evaluate_trick,
    is_legal_move,
    max_rounds_for,
    normalize_tigress_choice,
    opens_without_suit,
)

MIN_PLAYERS = 2
MAX_PLAYERS = 8
MAX_NAME_LEN = 15


class RoomManager:
    def __init__(self, room_code="SKULL"):
        self.room_code = room_code
        self.players = {}
        self.turn_order = []          # ids de socket de los jugadores de la ronda (orden fijo, incluye desconectados)
        self.host_socket_id = None
        self.host_is_player = False
        self.state = "LOBBY"  # LOBBY, BIDDING, PLAYING, TRICK_RESULT, ROUND_RESULT, GAME_OVER
        self.include_expansions = True
        self.bonus_14s = True
        self.pirate_abilities = True
        self.max_rounds = 10
        self.current_round = 1
        self.current_deck = []
        self.trick_leader_index = 0
        self.current_turn_index = 0
        self.current_trick = []
        self.led_suit = None
        self.lead_no_suit = False
        self.alliances = []           # (ganador_id, jugador_botin_id) de la ronda actual
        self.trick_history = []
        self.round_history = []
        self.last_trick_result = None

    # ------------------------------------------------------------------ jugadores
    def register_host(self, socket_id="HOST"):
        if socket_id not in self.players:
            self.players[socket_id] = {
                "id": socket_id, "pid": "host", "user_id": "host", "name": "Host (Mesa)", "avatar": "🏆",
                "score": 0, "bid": None, "tricks_won": 0, "hand": [], "bonus_earned": 0,
                "is_host": True, "connected": True,
            }
        self.players[socket_id]["connected"] = True
        self.host_socket_id = socket_id

    def _non_host_players(self):
        return [p for p in self.players.values() if not p["is_host"]]

    def _remap_id(self, old_id, new_id):
        self.players = {(new_id if k == old_id else k): v for k, v in self.players.items()}
        self.players[new_id]["id"] = new_id
        self.turn_order = [new_id if x == old_id else x for x in self.turn_order]
        for item in self.current_trick:
            if item["player_id"] == old_id:
                item["player_id"] = new_id
        self.alliances = [tuple(new_id if x == old_id else x for x in pair) for pair in self.alliances]
        if self.last_trick_result:
            for item in self.last_trick_result["trick"]:
                if item["player_id"] == old_id:
                    item["player_id"] = new_id
            if self.last_trick_result.get("winner_id") == old_id:
                self.last_trick_result["winner_id"] = new_id

    def add_player(self, socket_id, name, avatar="🏴‍☠️", is_host=False, user_id=None):
        """Añade o reconecta a un jugador. Devuelve dict con 'error' si no se puede."""
        name = (str(name) or "Pirata").strip()[:MAX_NAME_LEN] or "Pirata"
        avatar = (str(avatar) or "🏴‍☠️")[:8]

        existing_id = None
        for p_id, p in self.players.items():
            if p["is_host"]:
                continue
            if (user_id and p["user_id"] == user_id) or (
                not p["connected"] and p["name"].lower() == name.lower()
            ):
                existing_id = p_id
                break

        if existing_id:
            if existing_id != socket_id:
                self._remap_id(existing_id, socket_id)
            player = self.players[socket_id]
            player["connected"] = True
            if avatar:
                player["avatar"] = avatar
            return {"reconnected": True, "user_id": player["user_id"], "pid": player["pid"]}

        if self.state != "LOBBY":
            return {"error": "La partida ya ha comenzado. Espera a la siguiente."}
        if len(self._non_host_players()) >= MAX_PLAYERS:
            return {"error": f"La sala está llena (máximo {MAX_PLAYERS} jugadores)."}

        if not user_id:
            user_id = str(uuid.uuid4())

        existing_names = [p["name"] for p in self.players.values()]
        final_name = name
        counter = 2
        while final_name in existing_names:
            final_name = f"{name} ({counter})"
            counter += 1

        self.players[socket_id] = {
            "id": socket_id,
            "pid": uuid.uuid4().hex[:8],
            "user_id": user_id,
            "name": final_name,
            "avatar": avatar,
            "score": 0,
            "bid": None,
            "tricks_won": 0,
            "hand": [],
            "bonus_earned": 0,
            "is_host": False,
            "connected": True,
        }
        return {"reconnected": False, "user_id": user_id, "pid": self.players[socket_id]["pid"]}

    def remove_player(self, socket_id):
        """Un socket se ha cerrado."""
        if socket_id in self.players and not self.players[socket_id]["is_host"]:
            if self.state == "LOBBY":
                del self.players[socket_id]
            else:
                self.players[socket_id]["connected"] = False

    def kick_player(self, socket_id):
        """Expulsa a un jugador. Devuelve 'removed' | 'restarted' | 'lobby' | 'unknown'."""
        if socket_id not in self.players or self.players[socket_id]["is_host"]:
            return "unknown"

        del self.players[socket_id]
        if self.state == "LOBBY":
            return "removed"

        self.turn_order = [x for x in self.turn_order if x != socket_id]
        if len(self.turn_order) < MIN_PLAYERS:
            self.reset_to_lobby()
            return "lobby"

        # La ronda en curso se reparte de nuevo con los jugadores restantes
        self.max_rounds = max_rounds_for(len(self.turn_order), self.include_expansions, self.max_rounds)
        self.current_round = min(self.current_round, self.max_rounds)
        self.start_round(self.current_round)
        return "restarted"

    def get_player_order(self):
        if self.state == "LOBBY":
            return [p_id for p_id, p in self.players.items() if p["connected"] and not p["is_host"]]
        return list(self.turn_order)

    def reset_to_lobby(self):
        self.state = "LOBBY"
        self.current_round = 1
        self.current_deck = []
        self.current_trick = []
        self.turn_order = []
        self.led_suit = None
        self.lead_no_suit = False
        self.alliances = []
        self.trick_history = []
        self.round_history = []
        self.last_trick_result = None

        self.players = {p_id: p for p_id, p in self.players.items() if p["connected"]}

        for p in self.players.values():
            p["score"] = 0
            p["bid"] = None
            p["tricks_won"] = 0
            p["hand"] = []
            p["bonus_earned"] = 0

    # ------------------------------------------------------------------ partida
    def start_game(self, include_expansions=True, bonus_14s=True, pirate_abilities=True, host_is_player=False, max_rounds=10):
        """Inicia la partida. Devuelve dict {'success': bool, 'error': str?}."""
        if self.state != "LOBBY":
            return {"success": False, "error": "Ya hay una partida en curso."}

        self.players = {p_id: p for p_id, p in self.players.items() if p["connected"] or p["is_host"]}
        n_players = len(self._non_host_players())
        if n_players < MIN_PLAYERS:
            return {"success": False, "error": f"Se necesitan al menos {MIN_PLAYERS} jugadores para empezar."}
        if n_players > MAX_PLAYERS:
            return {"success": False, "error": f"Máximo {MAX_PLAYERS} jugadores."}

        self.include_expansions = bool(include_expansions)
        self.bonus_14s = bool(bonus_14s)
        self.pirate_abilities = bool(pirate_abilities)
        self.host_is_player = False
        self.max_rounds = max_rounds_for(n_players, self.include_expansions, max_rounds)
        self.current_round = 1
        self.round_history = []

        for p in self.players.values():
            p["score"] = 0
            p["tricks_won"] = 0
            p["bonus_earned"] = 0
            p["bid"] = None

        self.start_round(1)
        return {"success": True}

    def start_round(self, round_num):
        self.current_round = round_num
        self.state = "BIDDING"
        self.current_deck = create_deck(self.include_expansions)
        random.shuffle(self.current_deck)

        self.turn_order = [p_id for p_id, p in self.players.items() if not p["is_host"]]

        for p_id in self.turn_order:
            p = self.players[p_id]
            p["tricks_won"] = 0
            p["bonus_earned"] = 0
            p["bid"] = None
            p["hand"] = [self.current_deck.pop() for _ in range(round_num)]

        n = len(self.turn_order)
        self.trick_leader_index = (round_num - 1) % n if n else 0
        self.current_turn_index = self.trick_leader_index
        self.current_trick = []
        self.led_suit = None
        self.lead_no_suit = False
        self.alliances = []
        self.last_trick_result = None

    def submit_bid(self, socket_id, bid):
        """Devuelve {'success', 'error'?, 'all_bidded'}."""
        if self.state != "BIDDING":
            return {"success": False, "error": "No es la fase de apuestas."}
        if socket_id not in self.turn_order:
            return {"success": False, "error": "No participas en esta partida."}
        player = self.players[socket_id]
        if player["bid"] is not None:
            return {"success": False, "error": "Ya has hecho tu apuesta."}
        try:
            bid = int(bid)
        except Exception:
            return {"success": False, "error": "Apuesta no válida."}
        if bid < 0 or bid > self.current_round:
            return {"success": False, "error": f"La apuesta debe estar entre 0 y {self.current_round}."}

        player["bid"] = bid

        all_bidded = all(self.players[p_id]["bid"] is not None for p_id in self.turn_order)
        if all_bidded:
            self.state = "PLAYING"
            self.current_trick = []
            self.led_suit = None
            self.lead_no_suit = False
            self.current_turn_index = self.trick_leader_index
        return {"success": True, "all_bidded": all_bidded}

    def play_card(self, socket_id, card_id, tigress_choice=None):
        if self.state != "PLAYING":
            return {"success": False, "error": "No estamos en fase de juego o la baza está evaluándose."}

        order = self.turn_order
        if not order or self.current_turn_index >= len(order):
            return {"success": False, "error": "Error en turno de jugador."}

        if socket_id != order[self.current_turn_index]:
            return {"success": False, "error": "No es tu turno."}

        if any(item["player_id"] == socket_id for item in self.current_trick):
            return {"success": False, "error": "Ya has tirado una carta en esta baza."}

        player = self.players[socket_id]
        card_to_play = next((c for c in player["hand"] if c.id == card_id), None)

        if not card_to_play:
            return {"success": False, "error": "Carta no encontrada en tu mano."}

        if not is_legal_move(player["hand"], card_to_play, self.led_suit):
            return {"success": False, "error": f"Debes asistir al palo de arrastre ({self.led_suit}) si tienes cartas."}

        choice = None
        if card_to_play.type == "TIGRESS":
            choice = "pirate" if normalize_tigress_choice(tigress_choice) == "PIRATE" else "escape"

        player["hand"] = [c for c in player["hand"] if c.id != card_id]

        if not self.current_trick:
            self.lead_no_suit = opens_without_suit(card_to_play, choice)
        if self.led_suit is None and not self.lead_no_suit and card_to_play.type == "SUIT":
            self.led_suit = card_to_play.suit

        self.current_trick.append({
            "player_id": socket_id,
            "player_name": player["name"],
            "card": card_to_play,
            "choice": choice
        })

        if len(self.current_trick) < len(order):
            self.current_turn_index = (self.current_turn_index + 1) % len(order)
            return {"success": True, "trick_complete": False}

        # Baza completa
        self.state = "TRICK_RESULT"
        rules_cfg = {
            "include_expansions": self.include_expansions,
            "bonus_14s": self.bonus_14s,
            "pirate_abilities": self.pirate_abilities
        }
        eval_res = evaluate_trick(self.current_trick, rules_cfg)

        winner_id = eval_res["winner_id"]
        if winner_id and winner_id in self.players:
            self.players[winner_id]["tricks_won"] += 1
            for p_id, bonus_val in eval_res["bonuses"].items():
                if p_id in self.players:
                    self.players[p_id]["bonus_earned"] += bonus_val
            self.trick_leader_index = order.index(winner_id)

            for item in self.current_trick:
                if item["card"].type == "LOOT" and item["player_id"] != winner_id:
                    self.alliances.append((winner_id, item["player_id"]))

        self.current_turn_index = self.trick_leader_index
        self.last_trick_result = {
            "trick": [
                {
                    "player_id": item["player_id"],
                    "player_name": item["player_name"],
                    "card": item["card"].to_dict(),
                    "choice": item["choice"]
                } for item in self.current_trick
            ],
            "winner_id": winner_id,
            "winner_name": self.players[winner_id]["name"] if winner_id and winner_id in self.players else "Nadie (Kraken)",
            "reason": eval_res["reason"],
            "bonus": eval_res["bonuses"].get(winner_id, 0) if winner_id else 0
        }

        return {"success": True, "trick_complete": True, "result": self.last_trick_result}

    def finish_trick_and_continue(self):
        if self.state != "TRICK_RESULT":
            return {"skipped": True}

        order = self.turn_order
        if not order:
            self.reset_to_lobby()
            return {"round_over": True, "game_over": True}

        if len(self.players[order[0]]["hand"]) == 0:
            self.state = "ROUND_RESULT"

            exact = {p_id: self.players[p_id]["bid"] == self.players[p_id]["tricks_won"] for p_id in order}
            loot_bonus = {p_id: 0 for p_id in order}
            for a, b in self.alliances:
                if a in exact and b in exact and exact[a] and exact[b]:
                    loot_bonus[a] += LOOT_BONUS
                    loot_bonus[b] += LOOT_BONUS

            p_data = {
                self.players[p_id]["pid"]: {
                    "bid": self.players[p_id]["bid"],
                    "tricks_won": self.players[p_id]["tricks_won"],
                    "bonus_earned": self.players[p_id]["bonus_earned"],
                    "loot_bonus": loot_bonus[p_id],
                } for p_id in order
            }
            rules_cfg = {
                "include_expansions": self.include_expansions,
                "bonus_14s": self.bonus_14s,
                "pirate_abilities": self.pirate_abilities
            }
            round_calc = calculate_round_scores(p_data, self.current_round, rules_cfg)

            for p_id in order:
                self.players[p_id]["score"] += round_calc[self.players[p_id]["pid"]]["points"]

            self.round_history.append({
                "round": self.current_round,
                "results": round_calc,
                "leaderboard": [
                    {"name": p["name"], "score": p["score"], "avatar": p["avatar"]}
                    for p in sorted((self.players[i] for i in order), key=lambda x: x["score"], reverse=True)
                ]
            })

            if self.current_round >= self.max_rounds:
                self.state = "GAME_OVER"

            return {"round_over": True, "game_over": self.state == "GAME_OVER", "scores": round_calc}

        self.state = "PLAYING"
        self.current_trick = []
        self.led_suit = None
        self.lead_no_suit = False
        return {"round_over": False}

    def next_round(self):
        if self.state != "ROUND_RESULT":
            return False
        self.start_round(self.current_round + 1)
        return True

    # ------------------------------------------------------------------ estado
    def get_game_state(self, socket_id=None):
        current_turn_player_id = None
        if self.state in ("PLAYING", "TRICK_RESULT") and self.current_turn_index < len(self.turn_order):
            current_turn_player_id = self.turn_order[self.current_turn_index]

        if self.state == "LOBBY":
            visible = [p for p in self.players.values() if p["connected"] and not p["is_host"]]
        else:
            visible = [self.players[i] for i in self.turn_order if i in self.players]

        state_dict = {
            "room_code": self.room_code,
            "state": self.state,
            "current_round": self.current_round,
            "max_rounds": self.max_rounds,
            "include_expansions": self.include_expansions,
            "bonus_14s": self.bonus_14s,
            "pirate_abilities": self.pirate_abilities,
            "host_is_player": self.host_is_player,
            "current_turn_id": current_turn_player_id,
            "led_suit": self.led_suit,
            "players": [
                {
                    "id": p["id"],
                    "pid": p["pid"],
                    "name": p["name"],
                    "avatar": p["avatar"],
                    "score": p["score"],
                    "bid": p["bid"],
                    "tricks_won": p["tricks_won"],
                    "is_host": p["is_host"],
                    "connected": p["connected"],
                    "cards_left": len(p["hand"])
                } for p in visible
            ],
            "current_trick": [
                {
                    "player_id": item["player_id"],
                    "player_name": item["player_name"],
                    "card": item["card"].to_dict(),
                    "choice": item["choice"]
                } for item in self.current_trick
            ],
            "last_trick_result": self.last_trick_result,
            "round_history": self.round_history
        }

        if socket_id and socket_id in self.players and not self.players[socket_id]["is_host"]:
            me = self.players[socket_id]
            state_dict["private_hand"] = [c.to_dict() for c in me["hand"]]
            state_dict["my_bid"] = me["bid"]
            state_dict["my_id"] = socket_id
            state_dict["my_user_id"] = me["user_id"]

        return state_dict
