package com.example.skullking.server

import org.json.JSONArray
import org.json.JSONObject

data class Card(
    val id: String,
    val type: String, // "number", "pirate", "skull_king", "mermaid", "escape", "tigress", "kraken", "white_whale", "loot"
    val suit: String? = null, // "yellow", "red", "blue", "black"
    val value: Int? = null,
    val name: String
) {
    fun toJsonObject(): JSONObject {
        val json = JSONObject()
        json.put("id", id)
        json.put("type", type)
        json.put("suit", suit ?: JSONObject.NULL)
        json.put("value", value ?: JSONObject.NULL)
        json.put("name", name)
        return json
    }
}

data class Player(
    var id: String,
    val name: String,
    val avatar: String,
    val isHost: Boolean = false,
    val userId: String = id,
    var score: Int = 0,
    var bid: Int? = null,
    var tricksWon: Int = 0,
    var hand: MutableList<Card> = mutableListOf()
) {
    fun toJsonObject(forSelf: Boolean = false): JSONObject {
        val json = JSONObject()
        json.put("id", id)
        json.put("name", name)
        json.put("avatar", avatar)
        json.put("is_host", isHost)
        json.put("user_id", userId)
        json.put("score", score)
        json.put("bid", bid ?: JSONObject.NULL)
        json.put("tricks_won", tricksWon)
        json.put("hand_count", hand.size)

        if (forSelf) {
            val handArray = JSONArray()
            hand.forEach { handArray.put(it.toJsonObject()) }
            json.put("hand", handArray)
        }
        return json
    }
}

data class PlayedCardItem(
    val playerId: String,
    val playerName: String,
    val card: Card,
    val tigressChoice: String? = null
) {
    fun toJsonObject(): JSONObject {
        val json = JSONObject()
        json.put("player_id", playerId)
        json.put("player_name", playerName)
        json.put("card", card.toJsonObject())
        json.put("tigress_choice", tigressChoice ?: JSONObject.NULL)
        return json
    }
}
