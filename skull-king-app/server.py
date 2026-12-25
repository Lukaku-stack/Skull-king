import asyncio
import json
import os
import re
import socket
import uuid
import qrcode
from io import BytesIO
import base64
from aiohttp import web
from room_manager import RoomManager


def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


LOCAL_IP = get_local_ip()
PORT = int(os.environ.get("SKULLKING_PORT", 3000))
TRICK_DELAY = float(os.environ.get("SKULLKING_TRICK_DELAY", 3.0))
ENABLE_TUNNEL = os.environ.get("SKULLKING_NO_TUNNEL", "0") != "1"
LOCAL_CLIENT_URL = f"http://{LOCAL_IP}:{PORT}/client.html"
GLOBAL_TUNNEL_URL = None

game_room = RoomManager()
CONNECTED_CLIENTS = {}  # ws -> socket_id ("HOST" para la mesa)
HOST_REMOTE = None      # IP remota de la mesa host registrada
_QR_CACHE = {}


def generate_qr_data_url(text):
    if text in _QR_CACHE:
        return _QR_CACHE[text]
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    _QR_CACHE[text] = f"data:image/png;base64,{img_str}"
    return _QR_CACHE[text]


async def start_global_tunnel():
    global GLOBAL_TUNNEL_URL
    print("Iniciando Tunel Global seguro (localhost.run)...")
    try:
        cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ServerAliveInterval=30", "-R", f"80:localhost:{PORT}", "nokey@localhost.run"]
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT
        )
        while True:
            line = await process.stdout.readline()
            if not line:
                break
            line_str = line.decode('utf-8', errors='ignore').strip()
            match = re.search(r'https://[a-zA-Z0-9\.\-]+\.lhr\.life', line_str)
            if not match:
                match = re.search(r'https://[a-zA-Z0-9\.\-]+\.localhost\.run', line_str)
            if match:
                GLOBAL_TUNNEL_URL = match.group(0)
                print(f"TUNEL GLOBAL ACTIVADO CON EXITO: {GLOBAL_TUNNEL_URL}")
                await broadcast_state()
                break
    except Exception as e:
        print(f"No se pudo iniciar el tunel global automatico: {e}. Se usara la IP local.")


async def safe_send(ws, payload):
    try:
        await ws.send_str(json.dumps(payload))
        return True
    except Exception:
        return False


async def broadcast_state():
    if not CONNECTED_CLIENTS:
        return

    for ws, socket_id in list(CONNECTED_CLIENTS.items()):
        p_id = socket_id if socket_id != "HOST" else None
        state = game_room.get_game_state(p_id)
        state["local_ip"] = LOCAL_IP
        state["global_tunnel_url"] = GLOBAL_TUNNEL_URL
        state["client_url"] = LOCAL_CLIENT_URL
        state["qr_code"] = generate_qr_data_url(LOCAL_CLIENT_URL)
        await safe_send(ws, {"type": "STATE_UPDATE", "data": state})


async def delayed_finish_trick(delay=TRICK_DELAY):
    await asyncio.sleep(delay)
    res = game_room.finish_trick_and_continue()
    if not res.get("skipped"):
        await broadcast_state()


async def websocket_handler(request):
    global HOST_REMOTE
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)

    socket_id = uuid.uuid4().hex
    remote = request.remote

    def is_host():
        return CONNECTED_CLIENTS.get(ws) == "HOST"

    def is_player():
        p = game_room.players.get(socket_id)
        return CONNECTED_CLIENTS.get(ws) == socket_id and p is not None and not p["is_host"]

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    msg_type = data.get("type")
                    payload = data.get("payload") or {}

                    if msg_type == "REGISTER_HOST":
                        existing_host_alive = any(
                            v == "HOST" and not w.closed and w is not ws for w, v in CONNECTED_CLIENTS.items()
                        )
                        if existing_host_alive and HOST_REMOTE != remote:
                            await safe_send(ws, {"type": "ERROR", "message": "Ya hay una mesa Host activa."})
                            continue
                        for w, v in list(CONNECTED_CLIENTS.items()):
                            if v == "HOST" and w is not ws:
                                del CONNECTED_CLIENTS[w]
                        CONNECTED_CLIENTS[ws] = "HOST"
                        HOST_REMOTE = remote
                        game_room.register_host("HOST")
                        await broadcast_state()

                    elif msg_type == "JOIN_GAME" or msg_type == "RECONNECT_PLAYER":
                        player_name = str(payload.get("name", "Pirata")).strip() or "Pirata"
                        avatar = payload.get("avatar", "🏴‍☠️")
                        user_id = payload.get("user_id")
                        res_add = game_room.add_player(socket_id, player_name, avatar, is_host=False, user_id=user_id)
                        if res_add.get("error"):
                            await safe_send(ws, {
                                "type": "JOIN_ERROR",
                                "message": res_add["error"],
                                "silent": msg_type == "RECONNECT_PLAYER"
                            })
                            continue
                        CONNECTED_CLIENTS[ws] = socket_id
                        await safe_send(ws, {
                            "type": "JOIN_SUCCESS",
                            "player_id": socket_id,
                            "user_id": res_add["user_id"],
                            "reconnected": res_add["reconnected"]
                        })
                        await broadcast_state()

                    elif msg_type == "START_GAME":
                        if not is_host():
                            await safe_send(ws, {"type": "ERROR", "message": "Solo el Host puede iniciar la partida."})
                            continue
                        res = game_room.start_game(
                            include_expansions=payload.get("include_expansions", True),
                            bonus_14s=payload.get("bonus_14s", True),
                            pirate_abilities=payload.get("pirate_abilities", True),
                            host_is_player=payload.get("host_is_player", False),
                            max_rounds=payload.get("max_rounds", 10)
                        )
                        if not res["success"]:
                            await safe_send(ws, {"type": "ERROR", "message": res["error"]})
                        else:
                            await broadcast_state()

                    elif msg_type == "SUBMIT_BID":
                        if not is_player():
                            continue
                        res = game_room.submit_bid(socket_id, payload.get("bid", 0))
                        if not res["success"]:
                            await safe_send(ws, {"type": "ERROR", "message": res["error"]})
                            continue
                        await broadcast_state()
                        if res["all_bidded"]:
                            for client_ws in list(CONNECTED_CLIENTS.keys()):
                                await safe_send(client_ws, {"type": "YO_HO_HO_REVEAL"})

                    elif msg_type == "PLAY_CARD":
                        if not is_player():
                            continue
                        res = game_room.play_card(socket_id, payload.get("card_id"), payload.get("choice"))
                        if not res["success"]:
                            await safe_send(ws, {"type": "ERROR", "message": res["error"]})
                        else:
                            await broadcast_state()
                            if res.get("trick_complete"):
                                asyncio.create_task(delayed_finish_trick(TRICK_DELAY))

                    elif msg_type == "NEXT_ROUND":
                        if is_host() and game_room.next_round():
                            await broadcast_state()

                    elif msg_type == "CANCEL_GAME" or msg_type == "RESTART_GAME":
                        if is_host():
                            game_room.reset_to_lobby()
                            await broadcast_state()

                    elif msg_type == "KICK_PLAYER":
                        if not is_host():
                            continue
                        target_id = payload.get("player_id")
                        if target_id:
                            target_ws = None
                            for client_ws, s_id in list(CONNECTED_CLIENTS.items()):
                                if s_id == target_id:
                                    target_ws = client_ws
                                    break

                            outcome = game_room.kick_player(target_id)

                            if target_ws:
                                await safe_send(target_ws, {"type": "KICKED"})
                                if target_ws in CONNECTED_CLIENTS:
                                    del CONNECTED_CLIENTS[target_ws]

                            await broadcast_state()
                            if outcome in ("restarted", "lobby"):
                                note = ("Se expulsó a un jugador: la ronda se reparte de nuevo."
                                        if outcome == "restarted"
                                        else "Quedan muy pocos jugadores: se vuelve a la sala.")
                                for client_ws in list(CONNECTED_CLIENTS.keys()):
                                    await safe_send(client_ws, {"type": "NOTICE", "message": note})

                except Exception as ex:
                    print(f"Error procesando mensaje: {ex}")

            elif msg.type == web.WSMsgType.ERROR:
                print(f"WebSocket conexión cerrada con error {ws.exception()}")

    finally:
        was_registered = ws in CONNECTED_CLIENTS
        if was_registered:
            del CONNECTED_CLIENTS[ws]
        game_room.remove_player(socket_id)
        await broadcast_state()

    return ws


async def handle_info_api(request):
    return web.json_response({
        "local_ip": LOCAL_IP,
        "global_tunnel_url": GLOBAL_TUNNEL_URL,
        "client_url": LOCAL_CLIENT_URL,
        "qr_code": generate_qr_data_url(LOCAL_CLIENT_URL)
    })


@web.middleware
async def no_cache_middleware(request, handler):
    response = await handler(request)
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


async def on_startup_task(app):
    if ENABLE_TUNNEL:
        asyncio.create_task(start_global_tunnel())


def create_app():
    app = web.Application(middlewares=[no_cache_middleware])
    app.on_startup.append(on_startup_task)
    app.router.add_get('/ws', websocket_handler)
    app.router.add_get('/api/info', handle_info_api)

    public_dir = os.path.join(os.path.dirname(__file__), 'public')
    app.router.add_static('/', public_dir, show_index=True)
    return app


if __name__ == '__main__':
    print("=======================================================")
    print("SERVIDOR LOCAL Y GLOBAL SKULL KING ACTIVADO")
    print(f"IP Local: http://{LOCAL_IP}:{PORT}/host.html")
    print("=======================================================")

    app = create_app()
    web.run_app(app, host='0.0.0.0', port=PORT)
