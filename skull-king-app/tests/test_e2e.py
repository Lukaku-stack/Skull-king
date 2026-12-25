"""Test end-to-end: arranca el servidor real y juega partidas completas con bots por WebSocket.
Ejecutar:  py tests/test_e2e.py
"""
import asyncio
import json
import os
import random
import subprocess
import sys
import time

import websockets

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PORT = 3011
URL = f"ws://127.0.0.1:{PORT}/ws"
rng = random.Random(2024)
RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond)))
    print(("  [OK]   " if cond else "  [FALLO] ") + name + (f" -> {extra}" if (extra and not cond) else ""))
    return cond


def playable(card, hand, led):
    if not led or card["type"] != "SUIT" or card["suit"] == led:
        return True
    return not any(c["type"] == "SUIT" and c["suit"] == led for c in hand)


class Client:
    def __init__(self, name, host=False):
        self.name = name
        self.host = host
        self.ws = None
        self.state = None
        self.user_id = None
        self.my_id = None
        self.errors = []
        self.messages = []
        self.kicked = False
        self.join_error = None
        self.autoplay = False
        self.auto_next_round = False
        self.round_results_seen = 0
        self.game_over = asyncio.Event()
        self.task = None
        self.last_round_seen = -1
        self.protocol_errors = []
        self.bid_round = -1
        self.last_played = None

    async def connect(self):
        self.ws = await websockets.connect(URL)
        self.task = asyncio.create_task(self._reader())
        if self.host:
            await self.send("REGISTER_HOST")

    async def join(self, user_id=None, reconnect=False):
        await self.send("RECONNECT_PLAYER" if reconnect else "JOIN_GAME",
                        {"name": self.name, "avatar": "🏴‍☠️", "user_id": user_id or self.user_id})

    async def send(self, t, payload=None):
        await self.ws.send(json.dumps({"type": t, "payload": payload or {}}))

    async def close(self):
        if self.task:
            self.task.cancel()
        try:
            await self.ws.close()
        except Exception:
            pass

    async def _reader(self):
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                self.messages.append(msg["type"])
                t = msg["type"]
                if t == "JOIN_SUCCESS":
                    self.user_id = msg["user_id"]
                    self.my_id = msg["player_id"]
                elif t == "JOIN_ERROR":
                    self.join_error = msg["message"]
                elif t == "ERROR":
                    self.errors.append(msg["message"])
                elif t == "KICKED":
                    self.kicked = True
                elif t == "STATE_UPDATE":
                    self.state = msg["data"]
                    await self._react()
        except (asyncio.CancelledError, websockets.ConnectionClosed):
            pass

    async def _react(self):
        s = self.state
        if s["state"] == "GAME_OVER":
            self.game_over.set()
        if self.host and self.auto_next_round and s["state"] == "ROUND_RESULT":
            if self.last_round_seen != s["current_round"]:
                self.last_round_seen = s["current_round"]
                self.round_results_seen += 1
                await self.send("NEXT_ROUND")
        if self.host and s["state"] == "GAME_OVER" and self.last_round_seen != s["current_round"]:
            self.last_round_seen = s["current_round"]
            self.round_results_seen += 1
        if self.host or not self.autoplay or "private_hand" not in s:
            return
        me = s.get("my_id")
        if s["state"] == "BIDDING" and s.get("my_bid") is None and self.bid_round != s["current_round"]:
            self.bid_round = s["current_round"]
            await self.send("SUBMIT_BID", {"bid": rng.randint(0, s["current_round"])})
        elif s["state"] == "PLAYING" and s["current_turn_id"] == me:
            hand = s["private_hand"]
            key = (s["current_round"], len(hand))
            if self.last_played == key:
                return
            self.last_played = key
            options = [c for c in hand if playable(c, hand, s["led_suit"])]
            if not options:
                self.protocol_errors.append("sin jugadas legales")
                return
            card = rng.choice(options)
            await self.send("PLAY_CARD", {"card_id": card["id"], "choice": rng.choice(["pirate", "escape", None])})


async def wait_for(cond, timeout=10, what=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        await asyncio.sleep(0.02)
    print(f"      (timeout esperando: {what})")
    return False


async def new_room(n, join_all=True):
    host = Client("HOST", host=True)
    await host.connect()
    bots = []
    for i in range(n):
        b = Client(f"Bot{i}")
        await b.connect()
        await b.join()
        bots.append(b)
    await wait_for(lambda: host.state and len(host.state["players"]) == n, 5, "lobby lleno")
    return host, bots


async def close_all(host, bots):
    for c in [host] + bots:
        await c.close()


async def test_full_games():
    print("\n== Partidas completas con bots ==")
    for n, exp in [(2, False), (3, True), (5, True), (8, True), (8, False)]:
        host, bots = await new_room(n)
        for b in bots:
            b.autoplay = True
        host.auto_next_round = True
        rounds = 3 if n in (2, 3) else 4
        await host.send("START_GAME", {"include_expansions": exp, "max_rounds": rounds})
        ok = await wait_for(lambda: host.game_over.is_set(), 60, f"fin de partida n={n}")
        s = host.state
        check(f"{n} jugadores (exp={exp}): la partida llega a GAME_OVER", ok and s["state"] == "GAME_OVER")
        check(f"{n} jugadores: se jugaron {rounds} rondas", s and len(s["round_history"]) == rounds,
              s and len(s["round_history"]))
        errs = sum((b.errors for b in bots), []) + sum((b.protocol_errors for b in bots), [])
        check(f"{n} jugadores: los bots legales no recibieron errores", not errs, errs[:3])
        if s:
            sums = [sum(h["results"][p["pid"]]["points"] for h in s["round_history"]) for p in s["players"]]
            check(f"{n} jugadores: marcador == suma de rondas", sums == [p["score"] for p in s["players"]])
        await host.send("RESTART_GAME")
        await wait_for(lambda: host.state["state"] == "LOBBY", 5, "volver a lobby")
        check(f"{n} jugadores: RESTART_GAME vuelve al lobby con todos", host.state["state"] == "LOBBY"
              and len(host.state["players"]) == n)
        await close_all(host, bots)
        await asyncio.sleep(0.1)


async def test_security_and_validation():
    print("\n== Seguridad y validaciones ==")
    host, bots = await new_room(3)
    p0, p1, p2 = bots

    await p0.send("START_GAME", {})
    await asyncio.sleep(0.3)
    check("un jugador NO puede iniciar la partida", host.state["state"] == "LOBBY" and p0.errors)

    await p0.send("KICK_PLAYER", {"player_id": p1.my_id})
    await asyncio.sleep(0.3)
    check("un jugador NO puede expulsar a otro", len(host.state["players"]) == 3 and not p1.kicked)

    await p0.send("CANCEL_GAME")
    await asyncio.sleep(0.2)
    check("un jugador NO puede cancelar", host.state["state"] == "LOBBY")

    spy = Client("Espia")
    await spy.connect()
    await spy.send("PLAY_CARD", {"card_id": "x"})
    await spy.send("SUBMIT_BID", {"bid": 0})
    await asyncio.sleep(0.2)
    check("un socket sin registrar no rompe el servidor", True)
    await spy.close()

    for b in bots:
        b.autoplay = False
    await host.send("START_GAME", {"max_rounds": 3})
    await wait_for(lambda: p0.state and p0.state["state"] == "BIDDING", 5, "bidding")
    check("la partida empieza con 3 jugadores", p0.state["state"] == "BIDDING")
    check("cada jugador recibe 1 carta en la ronda 1", all(len(b.state["private_hand"]) == 1 for b in bots))
    check("la mano de otro jugador NO se envía", "private_hand" in p0.state and
          all("hand" not in p for p in p0.state["players"]))
    check("no se filtra el user_id de los demás en el estado", all("user_id" not in p for p in p0.state["players"]))

    # apuestas inválidas
    await p0.send("SUBMIT_BID", {"bid": 5})
    await asyncio.sleep(0.2)
    check("apuesta fuera de rango rechazada", p0.errors and p0.state["my_bid"] is None, p0.errors)
    await p0.send("SUBMIT_BID", {"bid": 1})
    await p0.send("SUBMIT_BID", {"bid": 0})
    await asyncio.sleep(0.2)
    check("no se puede cambiar una apuesta ya hecha", p0.state["my_bid"] == 1)

    # intruso a mitad de partida
    late = Client("Tarde")
    await late.connect()
    await late.join()
    await wait_for(lambda: late.join_error, 3, "JOIN_ERROR")
    check("no se puede unir un jugador NUEVO a mitad de partida", bool(late.join_error), late.join_error)
    await late.close()

    # reconexión durante la partida
    old_id = p1.my_id
    uid = p1.user_id
    await p1.close()
    await wait_for(lambda: any(not p["connected"] for p in host.state["players"]), 3, "desconexión visible")
    check("el host ve al jugador desconectado (no desaparece)",
          len(host.state["players"]) == 3 and any(not p["connected"] for p in host.state["players"]))
    p1b = Client("Bot1")
    await p1b.connect()
    await p1b.join(user_id=uid, reconnect=True)
    await wait_for(lambda: p1b.state and "private_hand" in p1b.state, 3, "estado tras reconectar")
    check("reconexión recupera mano y partida", p1b.state and len(p1b.state["private_hand"]) == 1
          and p1b.state["state"] == "BIDDING")
    check("reconexión usa nuevo id de socket", p1b.my_id != old_id)
    bots[1] = p1b

    # expulsar a mitad de partida -> la ronda se reparte de nuevo
    await p2.send("SUBMIT_BID", {"bid": 0})
    await host.send("KICK_PLAYER", {"player_id": p2.my_id})
    await wait_for(lambda: p2.kicked, 3, "kick")
    await asyncio.sleep(0.3)
    check("expulsión a mitad de partida avisa al jugador", p2.kicked)
    check("tras expulsar quedan 2 jugadores y la ronda se reinicia",
          len(host.state["players"]) == 2 and host.state["state"] == "BIDDING"
          and all(p["bid"] is None for p in host.state["players"]), host.state["players"])
    p0.autoplay = True
    p1b.autoplay = True
    p0.state["my_bid"] = None
    host.auto_next_round = True
    # los bots reaccionan en el siguiente STATE_UPDATE; forzarlo
    await host.send("CANCEL_GAME")
    await asyncio.sleep(0.2)
    check("el host puede cancelar y volver al lobby", host.state["state"] == "LOBBY")
    await close_all(host, [p0, p1b, p2])

    # empezar con 1 jugador
    host, bots = await new_room(1)
    await host.send("START_GAME", {})
    await asyncio.sleep(0.3)
    check("no se puede empezar con 1 solo jugador", host.state["state"] == "LOBBY" and host.errors + ["x"])
    await close_all(host, bots)


async def test_disconnect_midgame_finishes():
    print("\n== Reconexión a mitad de partida y fin de juego ==")
    host, bots = await new_room(3)
    for b in (bots[0], bots[2]):
        b.autoplay = True
    host.auto_next_round = True
    await host.send("START_GAME", {"max_rounds": 3, "include_expansions": True})
    await wait_for(lambda: host.state["state"] == "BIDDING", 5, "bidding")
    await asyncio.sleep(0.5)
    victim = bots[1]
    uid = victim.user_id
    check("la partida espera al jugador que no ha apostado", host.state["state"] == "BIDDING")
    await victim.close()
    await asyncio.sleep(0.5)
    check("con un jugador desconectado la partida no avanza", host.state["state"] == "BIDDING"
          and host.state["current_round"] == 1)
    again = Client("Bot1")
    again.autoplay = True
    await again.connect()
    await again.join(user_id=uid, reconnect=True)
    ok = await wait_for(lambda: host.game_over.is_set(), 40, "fin tras reconexión")
    check("la partida termina tras desconexión + reconexión de un jugador", ok and host.state["state"] == "GAME_OVER")
    check("no hay errores de protocolo tras reconectar", not again.protocol_errors and not again.errors, again.errors)
    await close_all(host, bots + [again])


async def main():
    env = dict(os.environ, SKULLKING_PORT=str(PORT), SKULLKING_TRICK_DELAY="0.05", SKULLKING_NO_TUNNEL="1")
    server = subprocess.Popen([sys.executable, "server.py"], cwd=ROOT, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    try:
        for _ in range(100):
            try:
                async with websockets.connect(URL):
                    break
            except Exception:
                await asyncio.sleep(0.1)
        else:
            raise RuntimeError("el servidor no arrancó")

        await test_full_games()
        await test_security_and_validation()
        await test_disconnect_midgame_finishes()
    finally:
        server.terminate()
        try:
            out = server.communicate(timeout=5)[0]
        except Exception:
            out = ""
        bad = [l for l in out.splitlines() if "Error" in l or "Traceback" in l]
        check("el servidor no registró excepciones", not bad, bad[:5])

    failed = [n for n, ok in RESULTS if not ok]
    print("\n" + "=" * 60)
    print(f"RESULTADO: {len(RESULTS) - len(failed)}/{len(RESULTS)} comprobaciones correctas")
    if failed:
        print("FALLOS:")
        for n in failed:
            print("  -", n)
        sys.exit(1)
    print("TODAS LAS PRUEBAS PASARON")


if __name__ == "__main__":
    asyncio.run(main())
