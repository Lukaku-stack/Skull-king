import random
import uuid

from game_engine import (
    Card,
    calculate_round_scores,
    create_deck,
    evaluate_trick,
    is_legal_move,
)


class RoomManager:
    def __init__(self, room_code="SKULL"):
        self.room_code = room_code
        self.players = {}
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
        self.trick_history = []
        self.round_history = []
        self.last_trick_result = None

    def add_player(self, socket_id, name, avatar="🏴‍☠️", is_host=False, user_id=None):
        if not user_id:
            user_id = str(uuid.uuid4())

        # Check for reconnecting player by user_id or name
        existing_p_id = None
        for p_id, p in self.players.items():
            if p.get("user_id") == user_id or (p["name"].lower() == name.lower() and not p["connected"]):
                existing_p_id = p_id
                break

        if existing_p_id:
            # Reconnect existing player under new socket_id
            player_data = self.players.pop(existing_p_id)
            player_data["id"] = socket_id
            player_data["connected"] = True
            if avatar:
                player_data["avatar"] = avatar
            self.players[socket_id] = player_data

            # Update trick references if reconnecting during active trick
            for item in self.current_trick:
                if item["player_id"] == existing_p_id:
                    item["player_id"] = socket_id

            if is_host:
                self.host_socket_id = socket_id
            return {"reconnected": True, "user_id": player_data["user_id"]}

        # New Player
        existing_names = [p["name"] for p in self.players.values() if p["connected"]]
        final_name = name
        counter = 2
        while final_name in existing_names:
            final_name = f"{name} ({counter})"
            counter += 1

        self.players[socket_id] = {
            "id": socket_id,
            "user_id": user_id,
            "name": final_name,
            "avatar": avatar,
            "score": 0,
            "bid": None,
            "tricks_won": 0,
            "hand": [],
            "bonus_earned": 0,
            "is_host": is_host,
            "connected": True
        }
        if is_host:
            self.host_socket_id = socket_id

        return {"reconnected": False, "user_id": user_id}

    def remove_player(self, socket_id):
        if socket_id in self.players:
            if self.state == "LOBBY":
                del self.players[socket_id]
            else:
                self.players[socket_id]["connected"] = False

    def kick_player(self, socket_id):
        if socket_id in self.players:
            del self.players[socket_id]

    def get_player_order(self):
        return [p_id for p_id, p in self.players.items() if p["connected"] and not p["is_host"]]

    def reset_to_lobby(self):
        self.state = "LOBBY"
        self.current_round = 1
        self.current_deck = []
        self.current_trick = []
        self.led_suit = None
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

    def start_game(self, include_expansions=True, bonus_14s=True, pirate_abilities=True, host_is_player=False, max_rounds=10):
        self.include_expansions = include_expansions
        self.bonus_14s = bonus_14s
        self.pirate_abilities = pirate_abilities
        self.host_is_player = False
        self.max_rounds = max_rounds
        self.current_round = 1
        self.round_history = []
        
        self.players = {p_id: p for p_id, p in self.players.items() if p["connected"]}

        for p in self.players.values():
            p["score"] = 0
            p["tricks_won"] = 0
            p["bonus_earned"] = 0
            p["bid"] = None
            
        self.start_round(1)

    def start_round(self, round_num):
        self.current_round = round_num
        self.state = "BIDDING"
        self.current_deck = create_deck(self.include_expansions)
        random.shuffle(self.current_deck)
        
        player_ids = self.get_player_order()
        if not player_ids:
            return
            
        for p_id in player_ids:
            self.players[p_id]["tricks_won"] = 0
            self.players[p_id]["bonus_earned"] = 0
            self.players[p_id]["bid"] = None
            hand = []
            for _ in range(round_num):
                if self.current_deck:
                    hand.append(self.current_deck.pop())
            self.players[p_id]["hand"] = hand

        self.trick_leader_index = (round_num - 1) % len(player_ids)
        self.current_turn_index = self.trick_leader_index
        self.current_trick = []
        self.led_suit = None

    def submit_bid(self, socket_id, bid):
        if self.state != "BIDDING":
            return False
            
        if socket_id in self.players:
            try:
                self.players[socket_id]["bid"] = int(bid)
            except Exception:
                self.players[socket_id]["bid"] = 0
            
        player_ids = self.get_player_order()
        all_bidded = len(player_ids) > 0 and all(self.players[p_id]["bid"] is not None for p_id in player_ids)
        
        if all_bidded:
            self.state = "PLAYING"
            self.current_trick = []
            self.led_suit = None
            return True
            
        return False

    def play_card(self, socket_id, card_id, tigress_choice=None):
        if self.state != "PLAYING":
            return {"success": False, "error": "No estamos en fase de juego o la baza está evaluándose."}

        player_ids = self.get_player_order()
        if not player_ids or self.current_turn_index >= len(player_ids):
            return {"success": False, "error": "Error en turno de jugador."}

        current_player_id = player_ids[self.current_turn_index]
        
        if socket_id != current_player_id:
            return {"success": False, "error": "No es tu turno."}

        if any(item["player_id"] == socket_id for item in self.current_trick):
            return {"success": False, "error": "Ya has tirado una carta en esta baza."}

        player = self.players[socket_id]
        card_to_play = next((c for c in player["hand"] if c.id == card_id), None)
        
        if not card_to_play:
            return {"success": False, "error": "Carta no encontrada en tu mano."}

        if not is_legal_move(player["hand"], card_to_play, self.led_suit):
            return {"success": False, "error": f"Debes asistir al palo de arrastre ({self.led_suit}) si tienes cartas."}

        player["hand"] = [c for c in player["hand"] if c.id != card_id]

        if self.led_suit is None and card_to_play.type == "SUIT":
            self.led_suit = card_to_play.suit

        self.current_trick.append({
            "player_id": socket_id,
            "player_name": player["name"],
            "card": card_to_play,
            "choice": tigress_choice
        })

        if len(self.current_trick) < len(player_ids):
            self.current_turn_index = (self.current_turn_index + 1) % len(player_ids)
            return {"success": True, "trick_complete": False}
        else:
            self.state = "TRICK_RESULT"
            rules_cfg = {
                "include_expansions": self.include_expansions,
                "bonus_14s": self.bonus_14s,
                "pirate_abilities": self.pirate_abilities
            }
            eval_res = evaluate_trick(self.current_trick, rules_cfg)
            
            winner_id = eval_res["winner_id"]
            if winner_id and winner_id in player_ids:
                self.players[winner_id]["tricks_won"] += 1
                for p_id, bonus_val in eval_res["bonuses"].items():
                    if p_id in self.players:
                        self.players[p_id]["bonus_earned"] += bonus_val
                self.trick_leader_index = player_ids.index(winner_id)
                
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
                "reason": eval_res["reason"]
            }
            
            return {"success": True, "trick_complete": True, "result": self.last_trick_result}

    def finish_trick_and_continue(self):
        player_ids = self.get_player_order()
        if not player_ids:
            self.reset_to_lobby()
            return {"round_over": True, "game_over": True}

        sample_player = self.players[player_ids[0]]
        if len(sample_player["hand"]) == 0:
            self.state = "ROUND_RESULT"
            p_data = {
                p_id: {
                    "bid": self.players[p_id]["bid"],
                    "tricks_won": self.players[p_id]["tricks_won"],
                    "bonus_earned": self.players[p_id]["bonus_earned"]
                } for p_id in player_ids
            }
            rules_cfg = {
                "include_expansions": self.include_expansions,
                "bonus_14s": self.bonus_14s,
                "pirate_abilities": self.pirate_abilities
            }
            round_calc = calculate_round_scores(p_data, self.current_round, rules_cfg)
            
            for p_id, res in round_calc.items():
                if p_id in self.players:
                    self.players[p_id]["score"] += res["points"]
                
            self.round_history.append({
                "round": self.current_round,
                "results": round_calc,
                "leaderboard": [
                    { "name": p["name"], "score": p["score"], "avatar": p["avatar"] }
                    for p in sorted(self.players.values(), key=lambda x: x["score"], reverse=True) if p["connected"] and not p["is_host"]
                ]
            })
            
            if self.current_round >= self.max_rounds:
                self.state = "GAME_OVER"
                
            return {"round_over": True, "game_over": self.state == "GAME_OVER", "scores": round_calc}
        else:
            self.state = "PLAYING"
            self.current_trick = []
            self.led_suit = None
            return {"round_over": False}

    def get_game_state(self, socket_id=None):
        player_ids = self.get_player_order()
        current_turn_player_id = player_ids[self.current_turn_index] if player_ids and self.current_turn_index < len(player_ids) else None
        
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
                    "user_id": p["user_id"],
                    "name": p["name"],
                    "avatar": p["avatar"],
                    "score": p["score"],
                    "bid": p["bid"],
                    "tricks_won": p["tricks_won"],
                    "is_host": p["is_host"],
                    "connected": p["connected"],
                    "cards_left": len(p["hand"])
                } for p in self.players.values() if p["connected"] and not p["is_host"]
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
        
        if socket_id and socket_id in self.players:
            state_dict["private_hand"] = [c.to_dict() for c in self.players[socket_id]["hand"]]
            state_dict["my_bid"] = self.players[socket_id]["bid"]
            state_dict["my_user_id"] = self.players[socket_id]["user_id"]
            
        return state_dict
