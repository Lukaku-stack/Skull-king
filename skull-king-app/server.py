import asyncio
import json
import os
import re
import socket
import subprocess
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
PORT = 3000
LOCAL_CLIENT_URL = f"http://{LOCAL_IP}:{PORT}/client.html"
GLOBAL_TUNNEL_URL = None

game_room = RoomManager()
CONNECTED_CLIENTS = {}  # ws -> socket_id

def generate_qr_data_url(text):
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffered = BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode()
    return f"data:image/png;base64,{img_str}"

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

async def broadcast_state():
    if not CONNECTED_CLIENTS:
        return

    active_client_url = LOCAL_CLIENT_URL

    for ws, socket_id in list(CONNECTED_CLIENTS.items()):
        try:
            p_id = socket_id if socket_id != "HOST" else None
            state = game_room.get_game_state(p_id)
            state["local_ip"] = LOCAL_IP
            state["global_tunnel_url"] = GLOBAL_TUNNEL_URL
            state["client_url"] = active_client_url
            state["qr_code"] = generate_qr_data_url(active_client_url)
            await ws.send_str(json.dumps({"type": "STATE_UPDATE", "data": state}))
        except Exception as e:
            print(f"Error enviando broadcast: {e}")

async def delayed_finish_trick(delay=3.0):
    await asyncio.sleep(delay)
    game_room.finish_trick_and_continue()
    await broadcast_state()

async def websocket_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    socket_id = str(id(ws))

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    msg_type = data.get("type")
                    payload = data.get("payload", {})

                    if msg_type == "REGISTER_HOST":
                        CONNECTED_CLIENTS[ws] = "HOST"
                        game_room.add_player("HOST", "Host (Mesa)", avatar="🏆", is_host=True)
                        await broadcast_state()

                    elif msg_type == "JOIN_GAME" or msg_type == "RECONNECT_PLAYER":
                        player_name = payload.get("name", "Pirata").strip() or "Pirata"
                        avatar = payload.get("avatar", "🏴‍☠️")
                        user_id = payload.get("user_id")
                        CONNECTED_CLIENTS[ws] = socket_id
                        res_add = game_room.add_player(socket_id, player_name, avatar, is_host=False, user_id=user_id)
                        await ws.send_str(json.dumps({
                            "type": "JOIN_SUCCESS",
                            "player_id": socket_id,
                            "user_id": res_add["user_id"],
                            "reconnected": res_add["reconnected"]
                        }))
                        await broadcast_state()

                    elif msg_type == "START_GAME":
                        expansions = payload.get("include_expansions", True)
                        bonus_14s = payload.get("bonus_14s", True)
                        pirate_abilities = payload.get("pirate_abilities", True)
                        host_plays = payload.get("host_is_player", False)
                        max_rounds = payload.get("max_rounds", 10)
                        game_room.start_game(
                            include_expansions=expansions,
                            bonus_14s=bonus_14s,
                            pirate_abilities=pirate_abilities,
                            host_is_player=host_plays,
                            max_rounds=max_rounds
                        )
                        await broadcast_state()

                    elif msg_type == "SUBMIT_BID":
                        bid = payload.get("bid", 0)
                        all_bidded = game_room.submit_bid(socket_id, bid)
                        await broadcast_state()
                        if all_bidded:
                            for client_ws in list(CONNECTED_CLIENTS.keys()):
                                try:
                                    await client_ws.send_str(json.dumps({"type": "YO_HO_HO_REVEAL"}))
                                except Exception:
                                    pass

                    elif msg_type == "PLAY_CARD":
                        card_id = payload.get("card_id")
                        tigress_choice = payload.get("choice")
                        res = game_room.play_card(socket_id, card_id, tigress_choice)
                        if not res["success"]:
                            await ws.send_str(json.dumps({"type": "ERROR", "message": res["error"]}))
                        else:
                            await broadcast_state()
                            if res.get("trick_complete"):
                                asyncio.create_task(delayed_finish_trick(3.0))

                    elif msg_type == "NEXT_ROUND":
                        if game_room.state == "ROUND_RESULT":
                            game_room.start_round(game_room.current_round + 1)
                            await broadcast_state()

                    elif msg_type == "CANCEL_GAME" or msg_type == "RESTART_GAME":
                        game_room.reset_to_lobby()
                        await broadcast_state()

                    elif msg_type == "KICK_PLAYER":
                        target_id = payload.get("player_id")
                        if target_id:
                            target_ws = None
                            for client_ws, s_id in list(CONNECTED_CLIENTS.items()):
                                if s_id == target_id:
                                    target_ws = client_ws
                                    break

                            game_room.kick_player(target_id)

                            if target_ws:
                                try:
                                    await target_ws.send_str(json.dumps({"type": "KICKED"}))
                                except Exception:
                                    pass
                                if target_ws in CONNECTED_CLIENTS:
                                    del CONNECTED_CLIENTS[target_ws]

                            await broadcast_state()

                except Exception as ex:
                    print(f"Error procesando mensaje: {ex}")

            elif msg.type == web.WSMsgType.ERROR:
                print(f"WebSocket conexión cerrada con error {ws.exception()}")

    finally:
        if ws in CONNECTED_CLIENTS:
            del CONNECTED_CLIENTS[ws]
        game_room.remove_player(socket_id)
        await broadcast_state()

    return ws

async def handle_info_api(request):
    active_client_url = LOCAL_CLIENT_URL
    return web.json_response({
        "local_ip": LOCAL_IP,
        "global_tunnel_url": GLOBAL_TUNNEL_URL,
        "client_url": active_client_url,
        "qr_code": generate_qr_data_url(active_client_url)
    })

@web.middleware
async def no_cache_middleware(request, handler):
    response = await handler(request)
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

async def on_startup_task(app):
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
    print("Generando enlace global publico para acceso mundial...")
    print("=======================================================")

    app = create_app()
    web.run_app(app, host='0.0.0.0', port=PORT)
