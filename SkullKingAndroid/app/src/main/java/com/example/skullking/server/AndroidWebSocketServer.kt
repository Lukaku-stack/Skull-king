package com.example.skullking.server

import org.java_websocket.WebSocket
import org.java_websocket.handshake.ClientHandshake
import org.java_websocket.server.WebSocketServer
import org.json.JSONObject
import java.net.InetSocketAddress
import java.util.concurrent.ConcurrentHashMap

class AndroidWebSocketServer(
    port: Int = 3001,
    private val gameEngine: AndroidGameEngine,
    private val getLocalIp: () -> String
) : WebSocketServer(InetSocketAddress(port)) {

    private val connectedClients = ConcurrentHashMap<WebSocket, String>()

    override fun onOpen(conn: WebSocket?, handshake: ClientHandshake?) {
        val socketId = conn?.hashCode().toString()
        if (conn != null) {
            connectedClients[conn] = socketId
        }
    }

    override fun onClose(conn: WebSocket?, code: Int, reason: String?, remote: Boolean) {
        if (conn != null) {
            val socketId = connectedClients.remove(conn)
            if (socketId != null) {
                gameEngine.removePlayer(socketId)
                broadcastState()
            }
        }
    }

    override fun onMessage(conn: WebSocket?, message: String?) {
        if (conn == null || message == null) return
        val socketId = connectedClients[conn] ?: conn.hashCode().toString()

        try {
            val data = JSONObject(message)
            val msgType = data.optString("type")
            val payload = data.optJSONObject("payload") ?: JSONObject()

            when (msgType) {
                "REGISTER_HOST" -> {
                    connectedClients[conn] = "HOST"
                    gameEngine.addPlayer("HOST", "Host (Mesa)", "🏆", isHost = true)
                    broadcastState()
                }

                "JOIN_GAME", "RECONNECT_PLAYER" -> {
                    val name = payload.optString("name", "Pirata").ifBlank { "Pirata" }
                    val avatar = payload.optString("avatar", "🏴‍☠️")
                    val userId = if (payload.has("user_id") && !payload.isNull("user_id")) payload.getString("user_id") else null
                    connectedClients[conn] = socketId

                    val resAdd = gameEngine.addPlayer(socketId, name, avatar, isHost = false, userId = userId)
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
                    val expansions = payload.optBoolean("include_expansions", true)
                    val bonus14s = payload.optBoolean("bonus_14s", true)
                    val pirateAbilities = payload.optBoolean("pirate_abilities", true)
                    val hostIsPlayer = payload.optBoolean("host_is_player", false)
                    val maxRounds = payload.optInt("max_rounds", 10)

                    gameEngine.startGame(
                        includeExpansions = expansions,
                        bonus14s = bonus14s,
                        pirateAbilities = pirateAbilities,
                        hostIsPlayer = hostIsPlayer,
                        maxRounds = maxRounds
                    )
                    broadcastState()
                }

                "SUBMIT_BID" -> {
                    val bid = payload.optInt("bid", 0)
                    val allBidded = gameEngine.submitBid(socketId, bid)
                    broadcastState()

                    if (allBidded) {
                        val yoHoHoMsg = JSONObject().put("type", "YO_HO_HO_REVEAL").toString()
                        connectedClients.keys.forEach { ws ->
                            try { ws.send(yoHoHoMsg) } catch (e: Exception) {}
                        }
                    }
                }

                "PLAY_CARD" -> {
                    val cardId = payload.optString("card_id")
                    val tigressChoice = if (payload.has("choice") && !payload.isNull("choice")) payload.getString("choice") else null
                    val res = gameEngine.playCard(socketId, cardId, tigressChoice)

                    val success = res["success"] as? Boolean ?: false
                    if (!success) {
                        val errMsg = JSONObject().apply {
                            put("type", "ERROR")
                            put("message", res["error"])
                        }.toString()
                        conn.send(errMsg)
                    } else {
                        broadcastState()
                        val trickComplete = res["trick_complete"] as? Boolean ?: false
                        if (trickComplete) {
                            Thread {
                                Thread.sleep(3000)
                                gameEngine.finishTrickAndContinue()
                                broadcastState()
                            }.start()
                        }
                    }
                }

                "NEXT_ROUND" -> {
                    if (gameEngine.state == "ROUND_RESULT") {
                        gameEngine.startRound(gameEngine.currentRound + 1)
                        broadcastState()
                    }
                }

                "CANCEL_GAME", "RESTART_GAME" -> {
                    gameEngine.resetToLobby()
                    broadcastState()
                }

                "KICK_PLAYER" -> {
                    val targetId = if (payload.has("player_id") && !payload.isNull("player_id")) payload.getString("player_id") else null
                    if (targetId != null) {
                        var targetWs: WebSocket? = null
                        connectedClients.forEach { (ws, sId) ->
                            if (sId == targetId) {
                                targetWs = ws
                            }
                        }

                        gameEngine.removePlayer(targetId)

                        if (targetWs != null) {
                            try {
                                val kickedMsg = JSONObject().put("type", "KICKED").toString()
                                targetWs?.send(kickedMsg)
                            } catch (e: Exception) {}
                            connectedClients.remove(targetWs)
                        }

                        broadcastState()
                    }
                }
            }
        } catch (e: Exception) {
            e.printStackTrace()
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

        connectedClients.forEach { (ws, socketId) ->
            try {
                val playerId = if (socketId != "HOST") socketId else null
                val gameState = gameEngine.getGameState(playerId)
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
