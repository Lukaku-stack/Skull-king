package com.example.skullking.server

import org.json.JSONArray
import org.json.JSONObject
import kotlin.math.abs

class AndroidGameEngine {

    var state: String = "LOBBY" // LOBBY, BIDDING, PLAYING, TRICK_RESULT, ROUND_RESULT, GAME_OVER
    val players = mutableListOf<Player>()
    var currentRound: Int = 1
    var maxRounds: Int = 10
    var currentTurnId: String? = null
    var roundLeadId: String? = null
    var ledSuit: String? = null

    val currentTrick = mutableListOf<PlayedCardItem>()
    var lastTrickResult: JSONObject? = null
    val roundHistory = mutableListOf<JSONObject>()

    // Config options
    var includeExpansions: Boolean = true
    var bonus14s: Boolean = true
    var pirateAbilities: Boolean = true
    var hostIsPlayer: Boolean = false

    fun addPlayer(id: String, name: String, avatar: String, isHost: Boolean, userId: String? = null): Map<String, Any> {
        val effectiveUserId = if (!userId.isNullOrBlank()) userId else id
        val existing = players.find { it.userId == effectiveUserId }

        if (existing != null) {
            existing.id = id // Update active socket ID
            return mapOf("user_id" to existing.userId, "reconnected" to true)
        }

        if (state != "LOBBY") {
            return mapOf("error" to "La partida ya ha comenzado", "reconnected" to false)
        }

        val player = Player(
            id = id,
            name = name,
            avatar = avatar,
            isHost = isHost,
            userId = effectiveUserId
        )
        players.add(player)
        return mapOf("user_id" to effectiveUserId, "reconnected" to false)
    }

    fun removePlayer(id: String) {
        val p = players.find { it.id == id || it.userId == id }
        if (p != null && state == "LOBBY") {
            players.remove(p)
        }
    }

    fun startGame(
        includeExpansions: Boolean = true,
        bonus14s: Boolean = true,
        pirateAbilities: Boolean = true,
        hostIsPlayer: Boolean = false,
        maxRounds: Int = 10
    ) {
        this.includeExpansions = includeExpansions
        this.bonus14s = bonus14s
        this.pirateAbilities = pirateAbilities
        this.hostIsPlayer = hostIsPlayer
        this.maxRounds = maxRounds

        if (!hostIsPlayer) {
            val hostP = players.find { it.isHost }
            if (hostP != null) players.remove(hostP)
        }

        players.forEach { it.score = 0 }
        currentRound = 1
        roundHistory.clear()
        startRound(1)
    }

    fun startRound(roundNum: Int) {
        currentRound = roundNum
        state = "BIDDING"
        currentTrick.clear()
        lastTrickResult = null
        ledSuit = null

        players.forEach {
            it.bid = null
            it.tricksWon = 0
            it.hand.clear()
        }

        val deck = createDeck()
        deck.shuffle()

        val activePlayers = players.filter { !it.isHost || hostIsPlayer }
        for (i in 0 until roundNum) {
            activePlayers.forEach { p ->
                if (deck.isNotEmpty()) {
                    p.hand.add(deck.removeAt(0))
                }
            }
        }

        val leadIndex = (roundNum - 1) % activePlayers.size
        roundLeadId = activePlayers[leadIndex].id
        currentTurnId = roundLeadId
    }

    private fun createDeck(): MutableList<Card> {
        val deck = mutableListOf<Card>()
        val suits = listOf("yellow" to "Sol Dorado", "red" to "Loro Pirata", "blue" to "Cofre del Tesoro", "black" to "Bandera Negra")

        var idCounter = 1
        suits.forEach { (suitKey, suitName) ->
            for (valNum in 1..14) {
                deck.add(Card(id = "card_${idCounter++}", type = "number", suit = suitKey, value = valNum, name = "$suitName $valNum"))
            }
        }

        for (i in 1..5) deck.add(Card(id = "card_${idCounter++}", type = "pirate", name = "Pirata $i"))
        deck.add(Card(id = "card_${idCounter++}", type = "skull_king", name = "Skull King 👑"))
        for (i in 1..2) deck.add(Card(id = "card_${idCounter++}", type = "mermaid", name = "Sirena $i 🧜‍♀️"))
        for (i in 1..5) deck.add(Card(id = "card_${idCounter++}", type = "escape", name = "Escape 🏳️"))
        deck.add(Card(id = "card_${idCounter++}", type = "tigress", name = "Tigre de las Esferas 🐯"))

        if (includeExpansions) {
            deck.add(Card(id = "card_${idCounter++}", type = "kraken", name = "Kraken 🐙"))
            deck.add(Card(id = "card_${idCounter++}", type = "white_whale", name = "Ballena Blanca 🐋"))
            deck.add(Card(id = "card_${idCounter++}", type = "loot", name = "Botín 🪙 1"))
            deck.add(Card(id = "card_${idCounter++}", type = "loot", name = "Botín 🪙 2"))
        }

        return deck
    }

    fun submitBid(playerId: String, bidVal: Int): Boolean {
        val p = players.find { it.id == playerId || it.userId == playerId } ?: return false
        p.bid = bidVal

        val activePlayers = players.filter { !it.isHost || hostIsPlayer }
        val allBidded = activePlayers.all { it.bid != null }

        if (allBidded) {
            state = "PLAYING"
            currentTurnId = roundLeadId
        }
        return allBidded
    }

    fun playCard(playerId: String, cardId: String, tigressChoice: String? = null): Map<String, Any> {
        if (state != "PLAYING") return mapOf("success" to false, "error" to "No es el momento de jugar cartas")

        val p = players.find { it.id == playerId || it.userId == playerId } ?: return mapOf("success" to false, "error" to "Jugador no encontrado")

        if (currentTurnId != p.id && currentTurnId != p.userId) {
            return mapOf("success" to false, "error" to "No es tu turno")
        }

        val cardIndex = p.hand.indexOfFirst { it.id == cardId }
        if (cardIndex == -1) return mapOf("success" to false, "error" to "No tienes esa carta")

        val cardToPlay = p.hand[cardIndex]

        if (ledSuit != null && cardToPlay.type == "number" && cardToPlay.suit != ledSuit) {
            val hasLedSuit = p.hand.any { it.type == "number" && it.suit == ledSuit }
            if (hasLedSuit) {
                return mapOf("success" to false, "error" to "Debes asistir al palo de arrastre ($ledSuit)")
            }
        }

        p.hand.removeAt(cardIndex)

        if (ledSuit == null) {
            if (cardToPlay.type == "number" && cardToPlay.suit != null) {
                ledSuit = cardToPlay.suit
            }
        }

        currentTrick.add(PlayedCardItem(p.id, p.name, cardToPlay, tigressChoice))

        val activePlayers = players.filter { !it.isHost || hostIsPlayer }
        if (currentTrick.size < activePlayers.size) {
            val currentIndex = activePlayers.indexOfFirst { it.id == p.id }
            val nextIndex = (currentIndex + 1) % activePlayers.size
            currentTurnId = activePlayers[nextIndex].id
            return mapOf("success" to true, "trick_complete" to false)
        } else {
            val winnerInfo = evaluateTrick(currentTrick, ledSuit)
            val winnerId = winnerInfo["winner_id"] as String
            val winner = players.find { it.id == winnerId }
            winner?.tricksWon = (winner?.tricksWon ?: 0) + 1

            lastTrickResult = JSONObject().apply {
                put("winner_id", winnerId)
                put("winner_name", winner?.name ?: "")
                val trickArray = JSONArray()
                currentTrick.forEach { trickArray.put(it.toJsonObject()) }
                put("trick", trickArray)
            }

            state = "TRICK_RESULT"
            return mapOf("success" to true, "trick_complete" to true)
        }
    }

    fun finishTrickAndContinue() {
        val winnerId = lastTrickResult?.optString("winner_id")
        currentTrick.clear()
        ledSuit = null

        val activePlayers = players.filter { !it.isHost || hostIsPlayer }
        val handEmpty = activePlayers.all { it.hand.isEmpty() }

        if (handEmpty) {
            calculateRoundScores()
            if (currentRound >= maxRounds) {
                state = "GAME_OVER"
            } else {
                state = "ROUND_RESULT"
            }
        } else {
            state = "PLAYING"
            currentTurnId = winnerId ?: roundLeadId
        }
    }

    private fun evaluateTrick(trick: List<PlayedCardItem>, leadSuit: String?): Map<String, Any> {
        val krakenPlayed = trick.any { it.card.type == "kraken" }
        val whiteWhalePlayed = trick.any { it.card.type == "white_whale" }

        if (krakenPlayed) {
            return mapOf("winner_id" to trick.first().playerId)
        }

        var effectiveTrick = trick
        if (whiteWhalePlayed) {
            effectiveTrick = trick.map {
                if (it.card.type == "number") it.copy(card = it.card.copy(type = "escape")) else it
            }
        }

        var winnerItem = effectiveTrick.first()
        for (i in 1 until effectiveTrick.size) {
            val candidate = effectiveTrick[i]
            if (compareCards(candidate, winnerItem, leadSuit) > 0) {
                winnerItem = candidate
            }
        }

        return mapOf("winner_id" to winnerItem.playerId)
    }

    private fun compareCards(c1: PlayedCardItem, c2: PlayedCardItem, leadSuit: String?): Int {
        val rank1 = getCardRank(c1, leadSuit)
        val rank2 = getCardRank(c2, leadSuit)

        if (rank1 != rank2) return rank1.compareTo(rank2)

        if (c1.card.type == "number" && c2.card.type == "number") {
            return (c1.card.value ?: 0).compareTo(c2.card.value ?: 0)
        }

        return 0
    }

    private fun getCardRank(item: PlayedCardItem, leadSuit: String?): Int {
        val card = item.card
        val type = card.type

        if (type == "skull_king") {
            val hasMermaidInTrick = currentTrick.any { it.card.type == "mermaid" }
            return if (pirateAbilities && hasMermaidInTrick) 1 else 100
        }

        if (type == "mermaid") return 90

        if (type == "pirate" || (type == "tigress" && item.tigressChoice != "escape")) return 80

        if (type == "number") {
            if (card.suit == "black") return 50 + (card.value ?: 0)
            if (card.suit == leadSuit) return 20 + (card.value ?: 0)
            return card.value ?: 0
        }

        return 0 // escape
    }

    private fun calculateRoundScores() {
        val roundResJson = JSONObject()
        val activePlayers = players.filter { !it.isHost || hostIsPlayer }

        activePlayers.forEach { p ->
            val bid = p.bid ?: 0
            val won = p.tricksWon
            var points = 0

            if (bid == 0) {
                points = if (won == 0) currentRound * 10 else -currentRound * 10
            } else {
                if (won == bid) {
                    points = bid * 20
                } else {
                    points = -10 * abs(won - bid)
                }
            }

            p.score += points

            val playerRes = JSONObject().apply {
                put("bid", bid)
                put("tricks_won", won)
                put("points", points)
            }
            roundResJson.put(p.id, playerRes)
        }

        val historyEntry = JSONObject().apply {
            put("round", currentRound)
            put("results", roundResJson)
        }
        roundHistory.add(historyEntry)
    }

    fun getGameState(forPlayerId: String? = null): JSONObject {
        val json = JSONObject()
        json.put("state", state)
        json.put("current_round", currentRound)
        json.put("max_rounds", maxRounds)
        json.put("current_turn_id", currentTurnId ?: JSONObject.NULL)
        json.put("round_lead_id", roundLeadId ?: JSONObject.NULL)
        json.put("led_suit", ledSuit ?: JSONObject.NULL)

        val playersArray = JSONArray()
        players.forEach { p ->
            val isForSelf = (forPlayerId != null && (p.id == forPlayerId || p.userId == forPlayerId))
            playersArray.put(p.toJsonObject(forSelf = isForSelf))
        }
        json.put("players", playersArray)

        val trickArray = JSONArray()
        currentTrick.forEach { trickArray.put(it.toJsonObject()) }
        json.put("current_trick", trickArray)
        json.put("last_trick_result", lastTrickResult ?: JSONObject.NULL)

        val historyArray = JSONArray()
        roundHistory.forEach { historyArray.put(it) }
        json.put("round_history", historyArray)

        return json
    }

    fun resetToLobby() {
        state = "LOBBY"
        currentRound = 1
        currentTrick.clear()
        lastTrickResult = null
        roundHistory.clear()
        players.forEach {
            it.score = 0
            it.bid = null
            it.tricksWon = 0
            it.hand.clear()
        }
    }
}
