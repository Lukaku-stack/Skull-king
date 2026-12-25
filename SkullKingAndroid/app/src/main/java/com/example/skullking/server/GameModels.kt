package com.example.skullking.server

import org.json.JSONArray
import org.json.JSONObject

/** Tipos de carta (mismos nombres que el motor Python). */
object CardType {
    const val SUIT = "SUIT"
    const val ESCAPE = "ESCAPE"
    const val PIRATE = "PIRATE"
    const val MERMAID = "MERMAID"
    const val SKULL_KING = "SKULL_KING"
    const val TIGRESS = "TIGRESS"
    const val KRAKEN = "KRAKEN"
    const val WHITE_WHALE = "WHITE_WHALE"
    const val LOOT = "LOOT"
}

data class Card(
    val id: String,
    val type: String,
    val suit: String? = null,
    val value: Int? = null,
    val name: String,
    val imageSymbol: String = ""
) {
    fun toJsonObject(): JSONObject {
        val json = JSONObject()
        json.put("id", id)
        json.put("type", type)
        json.put("suit", suit ?: JSONObject.NULL)
        json.put("value", value ?: JSONObject.NULL)
        json.put("name", name)
        json.put("image_symbol", imageSymbol)
        return json
    }
}

class Player(
    var id: String,
    var name: String,
    var avatar: String,
    val isHost: Boolean = false,
    val userId: String = id,
    var connected: Boolean = true,
    var score: Int = 0,
    var bid: Int? = null,
    var tricksWon: Int = 0,
    var bonusEarned: Int = 0,
    var hand: MutableList<Card> = mutableListOf()
) {
    fun toJsonObject(): JSONObject {
        val json = JSONObject()
        json.put("id", id)
        json.put("user_id", userId)
        json.put("name", name)
        json.put("avatar", avatar)
        json.put("score", score)
        json.put("bid", bid ?: JSONObject.NULL)
        json.put("tricks_won", tricksWon)
        json.put("is_host", isHost)
        json.put("connected", connected)
        json.put("cards_left", hand.size)
        json.put("hand_count", hand.size)
        return json
    }
}

/** Carta jugada en la baza. Referencia al Player para sobrevivir a cambios de id por reconexión. */
data class PlayedCardItem(
    val player: Player,
    val card: Card,
    val choice: String? = null
) {
    val playerId: String get() = player.id

    /** Tipo efectivo de la carta (la Tigresa actúa como Pirata solo si choice == "pirate"). */
    val effectiveType: String
        get() = if (card.type == CardType.TIGRESS) {
            if (choice == "pirate") CardType.PIRATE else CardType.ESCAPE
        } else card.type

    fun toJsonObject(): JSONObject {
        val json = JSONObject()
        json.put("player_id", player.id)
        json.put("player_name", player.name)
        json.put("card", card.toJsonObject())
        json.put("choice", choice ?: JSONObject.NULL)
        json.put("tigress_choice", choice ?: JSONObject.NULL)
        return json
    }
}

internal fun List<PlayedCardItem>.toJsonArray(): JSONArray {
    val arr = JSONArray()
    forEach { arr.put(it.toJsonObject()) }
    return arr
}
