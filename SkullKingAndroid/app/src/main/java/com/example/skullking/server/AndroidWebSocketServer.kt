package com.example.skullking.server

import org.java_websocket.WebSocket
import org.java_websocket.handshake.ClientHandshake
import org.java_websocket.server.WebSocketServer
import org.json.JSONObject
import java.net.InetSocketAddress
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.ScheduledThreadPoolExecutor
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

class AndroidWebSocketServer(
    port: Int = 3001,
    private val gameEngine: AndroidGameEngine,
    private val getLocalIp: () -> String
) : WebSocketServer(InetSocketAddress(port)) {

    companion object {
        const val HOST_SOCKET_ID = AndroidGameEngine.HOST_ID
        const val TRICK_RESULT_DELAY_MS = 3000L
    }

    private val connectedClients = ConcurrentHashMap<WebSocket, String>()
    private val idCounter = AtomicLong(0)

    /** Serializa el procesado de mensajes (los hilos del WebSocket son concurrentes). */
    private val lock = Any()

    private val scheduler = ScheduledThreadPoolExecutor(1).apply {
        setKeepAliveTime(10, TimeUnit.SECONDS)
        allowCoreThreadTimeOut(true)
        removeOnCancelPolicy = true
    }

    private fun isHost(conn: WebSocket) = connectedClients[conn] == HOST_SOCKET_ID

    override fun onOpen(conn: WebSocket?, handshake: ClientHandshake?) {
        if (conn != null) {
            connectedClients[conn] = "s" + idCounter.incrementAndGet()
        }
    }

    override fun onClose(conn: WebSocket?, code: Int, reason: String?, remote: Boolean) {
        if (conn == null) return
        synchronized(lock) {
            val socketId = connectedClients.remove(conn) ?: return
            // Si el socket ya fue sustituido por una reconexión, el motor no encontrará ese id y no hará nada.
            gameEngine.removePlayer(socketId)
            broadcastState()
        }
    }

    private fun sendError(conn: WebSocket, message: String) {
        try {
            conn.send(JSONObject().put("type", "ERROR").put("message", message).toString())
        } catch (e: Exception) {
        }
    }

    override fun onMessage(conn: WebSocket?, message: String?) {
        if (conn == null || message == null) return
        try {
            val data = JSONObject(message)
            val msgType = data.optString("type")
            val payload = data.optJSONObject("payload") ?: JSONObject()
            synchronized(lock) { handleMessage(conn, msgType, payload) }
        } catch (e: Exception) {
            e.printStackTrace()
        }
    }

    private fun handleMessage(conn: WebSocket, msgType: String, payload: JSONObject) {
        val socketId = connectedClients[conn] ?: return
        val fromHost = socketId == HOST_SOCKET_ID

        when (msgType) {
            "REGISTER_HOST" -> {
                // Evitar que otro dispositivo secuestre el host mientras hay uno conectado
                val existingHost = connectedClients.entries.firstOrNull { it.value == HOST_SOCKET_ID && it.key !== conn }
                if (existingHost != null) {
                    val sameAddress = existingHost.key.remoteSocketAddress?.address == conn.remoteSocketAddress?.address
                    if (!sameAddress) {
                        sendError(conn, "Ya hay un host conectado")
                        return
                    }
                    connectedClients.remove(existingHost.key)
                    try { existingHost.key.close() } catch (e: Exception) {}
                }
                connectedClients[conn] = HOST_SOCKET_ID
                gameEngine.addPlayer(HOST_SOCKET_ID, "Host (Mesa)", "🏆", isHost = true)
                broadcastState()
            }

            "JOIN_GAME", "RECONNECT_PLAYER" -> {
                if (fromHost) return
                val name = payload.optString("name", "Pirata").ifBlank { "Pirata" }.take(30)
                val avatar = payload.optString("avatar", "🏴‍☠️")
                val userId = if (payload.has("user_id") && !payload.isNull("user_id")) payload.optString("user_id") else null

                val resAdd = gameEngine.addPlayer(socketId, name, avatar, isHost = false, userId = userId)
                val error = resAdd["error"] as? String
                if (error != null) {
                    conn.send(JSONObject().put("type", "JOIN_ERROR").put("message", error).toString())
                    return
                }
                val reply = JSONObject().apply {
                    put("type", "JOIN_SUCCESS")
                    put("player_id", socketId)
                    put("user_id", resAdd["user_id"])
                    put("reconnected", resAdd["reconnected"])
                }
                conn.send(reply.toString())
                broadcastState()
            }

            "START_GAME" -> {
                if (!fromHost) { sendError(conn, "Solo el host puede iniciar la partida"); return }
                val err = gameEngine.startGame(
                    includeExpansions = payload.optBoolean("include_expansions", true),
                    bonus14s = payload.optBoolean("bonus_14s", true),
                    pirateAbilities = payload.optBoolean("pirate_abilities", true),
                    hostIsPlayer = false,
                    maxRounds = payload.optInt("max_rounds", 10)
                )
                if (err != null) {
                    sendError(conn, err)
                    return
                }
                broadcastState()
            }

            "SUBMIT_BID" -> {
                if (fromHost) return
                val bid = payload.optInt("bid", -1)
                val res = gameEngine.submitBid(socketId, bid)
                if (res["success"] != true) {
                    sendError(conn, res["error"] as? String ?: "Apuesta inválida")
                    return
                }
                broadcastState()
                if (res["all_bidded"] == true) {
                    val msg = JSONObject().put("type", "YO_HO_HO_REVEAL").toString()
                    connectedClients.keys.forEach { ws -> try { ws.send(msg) } catch (e: Exception) {} }
                }
            }

            "PLAY_CARD" -> {
                if (fromHost) return
                val cardId = payload.optString("card_id")
                val choice = if (payload.has("choice") && !payload.isNull("choice")) payload.optString("choice") else null
                val res = gameEngine.playCard(socketId, cardId, choice)
                if (res["success"] != true) {
                    sendError(conn, res["error"] as? String ?: "Jugada inválida")
                    return
                }
                broadcastState()
                if (res["trick_complete"] == true) {
                    val seq = res["trick_seq"] as? Int ?: gameEngine.trickSeq
                    scheduler.schedule({
                        try {
                            synchronized(lock) {
                                if (gameEngine.finishTrickAndContinue(seq)) broadcastState()
                            }
                        } catch (e: Exception) {
                            e.printStackTrace()
                        }
                    }, TRICK_RESULT_DELAY_MS, TimeUnit.MILLISECONDS)
                }
            }

            "NEXT_ROUND" -> {
                if (!fromHost) { sendError(conn, "Solo el host puede avanzar de ronda"); return }
                if (gameEngine.nextRound()) broadcastState()
            }

            "CANCEL_GAME", "RESTART_GAME" -> {
                if (!fromHost) { sendError(conn, "Solo el host puede cancelar o reiniciar la partida"); return }
                gameEngine.resetToLobby()
                broadcastState()
            }

            "KICK_PLAYER" -> {
                if (!fromHost) { sendError(conn, "Solo el host puede expulsar jugadores"); return }
                val targetId = if (payload.has("player_id") && !payload.isNull("player_id")) payload.optString("player_id") else return
                val target = gameEngine.findPlayer(targetId)
                if (target == null || target.isHost) return
                val targetSocketId = target.id
                val targetWs = connectedClients.entries.firstOrNull { it.value == targetSocketId }?.key

                gameEngine.kickPlayer(targetId)

                if (targetWs != null) {
                    try { targetWs.send(JSONObject().put("type", "KICKED").toString()) } catch (e: Exception) {}
                    connectedClients.remove(targetWs)
                    try { targetWs.close() } catch (e: Exception) {}
                }
                broadcastState()
            }
        }
    }

    override fun onError(conn: WebSocket?, ex: Exception?) {
        ex?.printStackTrace()
    }

    override fun onStart() {
        println("Android WebSocket Server iniciado en puerto: $port")
    }

    fun broadcastState() {
        val ip = getLocalIp()
        val clientUrl = "http://$ip:3000/client.html"
        val qrCodeUrl = "https://api.qrserver.com/v1/create-qr-code/?size=250x250&data=${clientUrl}"

        connectedClients.entries.toList().forEach { (ws, socketId) ->
            try {
                val gameState = gameEngine.getGameState(socketId)
                gameState.put("local_ip", ip)
                gameState.put("client_url", clientUrl)
                gameState.put("qr_code", qrCodeUrl)
                val msg = JSONObject().apply {
                    put("type", "STATE_UPDATE")
                    put("data", gameState)
                }.toString()
                ws.send(msg)
            } catch (e: Exception) {
                e.printStackTrace()
            }
        }
    }
}
