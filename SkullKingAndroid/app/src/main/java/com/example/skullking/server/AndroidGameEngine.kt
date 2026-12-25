package com.example.skullking.server

import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID
import kotlin.math.abs
import kotlin.random.Random

/** Resultado de evaluar una baza. */
data class TrickEvaluation(
    val winner: PlayedCardItem?, // null => Kraken (nadie gana)
    val kraken: Boolean,
    val bonus: Int, // puntos de bonus para el ganador (50 sirena, 30/pirata, 20/sirena, 14s)
    val reason: String
)

/** Configuración de reglas relevante para evaluar. */
data class RulesConfig(
    val includeExpansions: Boolean = true,
    val bonus14s: Boolean = true,
    val pirateAbilities: Boolean = true
)

object TrickEvaluator {
    /**
     * Evalúa una baza completa (en orden de juego). Función pura.
     */
    fun evaluate(trick: List<PlayedCardItem>, rules: RulesConfig = RulesConfig()): TrickEvaluation {
        if (trick.isEmpty()) return TrickEvaluation(null, false, 0, "Baza vacía")

        if (rules.includeExpansions) {
            if (trick.any { it.card.type == CardType.KRAKEN }) {
                return TrickEvaluation(null, true, 0, "¡El Kraken destruyó la baza! Nadie se la lleva.")
            }
            if (trick.any { it.card.type == CardType.WHITE_WHALE }) {
                var winner: PlayedCardItem? = null
                var best = -1
                for (item in trick) {
                    if (item.card.type == CardType.SUIT && (item.card.value ?: 0) > best) {
                        best = item.card.value ?: 0
                        winner = item
                    }
                }
                val w = winner ?: trick.first()
                val bonus = bonus14(trick, rules)
                return TrickEvaluation(w, false, bonus, "¡La Ballena Blanca anuló las cartas especiales! Ganó ${w.player.name}.")
            }
        }

        val hasSk = trick.any { it.effectiveType == CardType.SKULL_KING }
        val hasMermaid = trick.any { it.effectiveType == CardType.MERMAID }
        val piratesCount = trick.count { it.effectiveType == CardType.PIRATE }
        val mermaidCount = trick.count { it.effectiveType == CardType.MERMAID }

        var bonus = 0
        val winner: PlayedCardItem
        val reason: String

        if (hasSk && hasMermaid && rules.pirateAbilities) {
            winner = trick.first { it.effectiveType == CardType.MERMAID }
            bonus += 50
            reason = "¡La Sirena sedujo al Skull King y ganó la baza (+50 pts)!"
        } else if (hasSk) {
            winner = trick.first { it.effectiveType == CardType.SKULL_KING }
            if (piratesCount > 0 && rules.pirateAbilities) {
                bonus += piratesCount * 30
                reason = "¡El Skull King capturó a $piratesCount Pirata(s) (+${piratesCount * 30} pts)!"
            } else {
                reason = "El Skull King domina la baza."
            }
        } else if (piratesCount > 0) {
            winner = trick.first { it.effectiveType == CardType.PIRATE }
            if (mermaidCount > 0 && rules.pirateAbilities) {
                bonus += mermaidCount * 20
                reason = "¡El Pirata capturó a $mermaidCount Sirena(s) (+${mermaidCount * 20} pts)!"
            } else {
                reason = "El Pirata se lleva la baza."
            }
        } else if (hasMermaid) {
            winner = trick.first { it.effectiveType == CardType.MERMAID }
            reason = "La Sirena reina sobre los mares."
        } else {
            val suitCards = trick.filter { it.card.type == CardType.SUIT }
            val ledSuit = suitCards.firstOrNull()?.card?.suit
            val trumps = suitCards.filter { it.card.suit == "black" }
            if (trumps.isNotEmpty()) {
                winner = trumps.maxByOrNull { it.card.value ?: 0 }!!
                reason = "Triunfo con ${winner.card.name}."
            } else if (ledSuit != null) {
                winner = suitCards.filter { it.card.suit == ledSuit }.maxByOrNull { it.card.value ?: 0 }!!
                reason = "Gana el palo de arrastre con ${winner.card.name}."
            } else {
                winner = trick.first()
                reason = "Todos mostraron bandera blanca o botín. Gana el primero en jugar."
            }
        }

        bonus += bonus14(trick, rules)
        return TrickEvaluation(winner, false, bonus, reason)
    }

    private fun bonus14(trick: List<PlayedCardItem>, rules: RulesConfig): Int {
        if (!rules.bonus14s) return 0
        var b = 0
        trick.forEach {
            if (it.card.type == CardType.SUIT && it.card.value == 14) {
                b += if (it.card.suit == "black") 20 else 10
            }
        }
        return b
    }
}

class AndroidGameEngine(private val random: Random = Random.Default) {

    companion object {
        const val MIN_PLAYERS = 2
        const val MAX_PLAYERS = 8
        const val HOST_ID = "HOST"
    }

    @Volatile var state: String = "LOBBY" // LOBBY, BIDDING, PLAYING, TRICK_RESULT, ROUND_RESULT, GAME_OVER
        private set
    private val playerList = mutableListOf<Player>()
    val players: List<Player> get() = synchronized(this) { playerList.toList() }
    var currentRound: Int = 1
        private set
    var maxRounds: Int = 10
        private set
    private var requestedMaxRounds: Int = 10
    var ledSuit: String? = null
        private set
    private var suitLocked = false // la baza abrió con carta especial fuerte: no hay palo

    private val currentTrickItems = mutableListOf<PlayedCardItem>()
    val currentTrick: List<PlayedCardItem> get() = synchronized(this) { currentTrickItems.toList() }
    private var lastTrickResult: JSONObject? = null
    private val roundHistory = mutableListOf<JSONObject>()
    private val alliances = mutableSetOf<Set<String>>() // pares de user_id

    private var trickLeaderIndex = 0
    private var currentTurnIndex = 0

    /** Se incrementa cada vez que se completa una baza o cambia la ronda; protege el retardo de 3s. */
    var trickSeq: Int = 0
        private set

    // Config options
    var includeExpansions: Boolean = true
        private set
    var bonus14s: Boolean = true
        private set
    var pirateAbilities: Boolean = true
        private set
    val hostIsPlayer: Boolean = false // el host nunca juega (igual que el motor Python)

    private fun rules() = RulesConfig(includeExpansions, bonus14s, pirateAbilities)

    /** Orden de turnos: todos los no-host (conectados o no). */
    private fun order(): List<Player> = playerList.filter { !it.isHost }

    // ------------------------------------------------------------------ Jugadores

    @Synchronized
    fun addPlayer(id: String, name: String, avatar: String, isHost: Boolean, userId: String? = null): Map<String, Any> {
        if (isHost) {
            val host = playerList.find { it.isHost }
            if (host != null) {
                host.id = id
                host.connected = true
                return mapOf("user_id" to host.userId, "reconnected" to true)
            }
            val h = Player(id = id, name = name, avatar = avatar, isHost = true, userId = UUID.randomUUID().toString())
            playerList.add(0, h)
            return mapOf("user_id" to h.userId, "reconnected" to false)
        }

        val existing = playerList.find {
            !it.isHost && ((!userId.isNullOrBlank() && it.userId == userId) ||
                (!it.connected && it.name.equals(name, ignoreCase = true)))
        }
        if (existing != null) {
            existing.id = id
            existing.connected = true
            if (avatar.isNotBlank()) existing.avatar = avatar
            return mapOf("user_id" to existing.userId, "reconnected" to true)
        }

        if (state != "LOBBY") {
            return mapOf("error" to "La partida ya ha comenzado", "reconnected" to false)
        }
        if (playerList.count { !it.isHost } >= MAX_PLAYERS) {
            return mapOf("error" to "La sala está llena (máximo $MAX_PLAYERS jugadores)", "reconnected" to false)
        }

        val usedNames = playerList.map { it.name }
        var finalName = name
        var counter = 2
        while (finalName in usedNames) {
            finalName = "$name ($counter)"
            counter++
        }
        val effectiveUserId = if (!userId.isNullOrBlank()) userId else UUID.randomUUID().toString()
        val player = Player(id = id, name = finalName, avatar = avatar, userId = effectiveUserId)
        playerList.add(player)
        return mapOf("user_id" to effectiveUserId, "reconnected" to false)
    }

    /** Desconexión de un socket. En el lobby elimina al jugador; en partida lo marca desconectado. */
    @Synchronized
    fun removePlayer(id: String) {
        val p = playerList.find { it.id == id } ?: return
        if (p.isHost) {
            p.connected = false
            return
        }
        if (state == "LOBBY") playerList.remove(p) else p.connected = false
    }

    fun disconnectPlayer(id: String) = removePlayer(id)

    @Synchronized
    fun findPlayer(idOrUserId: String): Player? =
        playerList.find { it.id == idOrUserId } ?: playerList.find { !it.isHost && it.userId == idOrUserId }

    @Synchronized
    fun isHostId(id: String): Boolean = playerList.any { it.isHost && it.id == id }

    @Synchronized
    fun connectedPlayerCount(): Int = playerList.count { !it.isHost && it.connected }

    /**
     * Expulsa a un jugador. En partida reinicia la ronda actual con los restantes;
     * si quedan menos de 2 vuelve al lobby. Devuelve el jugador expulsado (o null si no existe / es host).
     */
    @Synchronized
    fun kickPlayer(idOrUserId: String): Player? {
        val p = findPlayer(idOrUserId) ?: return null
        if (p.isHost) return null
        playerList.remove(p)
        if (state != "LOBBY") {
            if (order().size < MIN_PLAYERS) {
                resetToLobby()
            } else {
                recomputeMaxRounds()
                // En ROUND_RESULT/GAME_OVER la ronda ya está puntuada: no se reinicia.
                if (state == "BIDDING" || state == "PLAYING" || state == "TRICK_RESULT") {
                    startRound(currentRound)
                }
            }
        }
        return p
    }

    // ------------------------------------------------------------------ Inicio de partida / rondas

    private fun deckSize(expansions: Boolean) = if (expansions) 74 else 70

    private fun recomputeMaxRounds() {
        val n = order().size.coerceAtLeast(1)
        maxRounds = minOf(requestedMaxRounds, deckSize(includeExpansions) / n).coerceAtLeast(1)
    }

    /** @return null si OK, o mensaje de error. */
    @Synchronized
    fun startGame(
        includeExpansions: Boolean = true,
        bonus14s: Boolean = true,
        pirateAbilities: Boolean = true,
        hostIsPlayer: Boolean = false,
        maxRounds: Int = 10
    ): String? {
        if (state != "LOBBY" && state != "GAME_OVER") return "La partida ya está en curso"
        // Quitar desconectados (no host)
        playerList.removeAll { !it.isHost && !it.connected }
        val n = order().size
        if (n < MIN_PLAYERS) return "Se necesitan al menos $MIN_PLAYERS jugadores para empezar"
        if (n > MAX_PLAYERS) return "Máximo $MAX_PLAYERS jugadores"

        this.includeExpansions = includeExpansions
        this.bonus14s = bonus14s
        this.pirateAbilities = pirateAbilities
        this.requestedMaxRounds = if (maxRounds < 1) 10 else maxRounds
        recomputeMaxRounds()

        playerList.forEach {
            it.score = 0
            it.bid = null
            it.tricksWon = 0
            it.bonusEarned = 0
            it.hand = mutableListOf()
        }
        roundHistory.clear()
        startRound(1)
        return null
    }

    @Synchronized
    fun nextRound(): Boolean {
        if (state != "ROUND_RESULT") return false
        startRound(currentRound + 1)
        return true
    }

    @Synchronized
    fun startRound(roundNum: Int) {
        currentRound = roundNum
        state = "BIDDING"
        trickSeq++
        currentTrickItems.clear()
        lastTrickResult = null
        ledSuit = null
        suitLocked = false
        alliances.clear()

        val ord = order()
        val deck = createDeck(includeExpansions)
        deck.shuffle(random)

        ord.forEach {
            it.bid = null
            it.tricksWon = 0
            it.bonusEarned = 0
            it.hand = mutableListOf()
        }
        for (i in 0 until roundNum) {
            ord.forEach { p -> if (deck.isNotEmpty()) p.hand.add(deck.removeAt(deck.size - 1)) }
        }

        trickLeaderIndex = if (ord.isEmpty()) 0 else (roundNum - 1) % ord.size
        currentTurnIndex = trickLeaderIndex
    }

    fun createDeck(expansions: Boolean): MutableList<Card> {
        val deck = mutableListOf<Card>()
        val suits = listOf(
            Triple("yellow", "Sol Dorado", "☀️"),
            Triple("red", "Loro Pirata", "🦜"),
            Triple("blue", "Cofre del Tesoro", "💎"),
            Triple("black", "Bandera Negra", "☠️")
        )
        suits.forEach { (key, nm, sym) ->
            for (v in 1..14) deck.add(Card("${key}_$v", CardType.SUIT, key, v, "$v de $nm", sym))
        }
        for (i in 1..5) deck.add(Card("escape_$i", CardType.ESCAPE, name = "Bandera Blanca (Escape)", imageSymbol = "🏳️"))
        val pirates = listOf("Harry el Gigante" to "🏴‍☠️", "Rosie de Lanza" to "🗡️", "Juanita Jade" to "💎",
            "Alzaroth el Hechicero" to "🔮", "Rascal Rex" to "👑")
        pirates.forEachIndexed { i, (nm, sym) -> deck.add(Card("pirate_${i + 1}", CardType.PIRATE, name = "Pirata ($nm)", imageSymbol = sym)) }
        for (i in 1..2) deck.add(Card("mermaid_$i", CardType.MERMAID, name = "Sirena", imageSymbol = "🧜‍♀️"))
        deck.add(Card("skull_king", CardType.SKULL_KING, name = "Skull King", imageSymbol = "☠️👑"))
        deck.add(Card("tigress_1", CardType.TIGRESS, name = "La Tigresa", imageSymbol = "🐯"))
        if (expansions) {
            deck.add(Card("kraken", CardType.KRAKEN, name = "El Kraken", imageSymbol = "🦑"))
            deck.add(Card("white_whale", CardType.WHITE_WHALE, name = "Ballena Blanca", imageSymbol = "🐋"))
            for (i in 1..2) deck.add(Card("loot_$i", CardType.LOOT, name = "Carta de Botín #$i", imageSymbol = "💰"))
        }
        return deck
    }

    // ------------------------------------------------------------------ Apuestas

    /** @return mapa con success, error?, all_bidded */
    @Synchronized
    fun submitBid(playerId: String, bidVal: Int): Map<String, Any> {
        if (state != "BIDDING") return mapOf("success" to false, "error" to "No es el momento de apostar", "all_bidded" to false)
        val p = playerList.find { it.id == playerId && !it.isHost }
            ?: return mapOf("success" to false, "error" to "Jugador no encontrado", "all_bidded" to false)
        if (p.bid != null) return mapOf("success" to false, "error" to "Ya has hecho tu apuesta", "all_bidded" to false)
        if (bidVal < 0 || bidVal > currentRound) {
            return mapOf("success" to false, "error" to "La apuesta debe estar entre 0 y $currentRound", "all_bidded" to false)
        }
        p.bid = bidVal
        val ord = order()
        val allBidded = ord.isNotEmpty() && ord.all { it.bid != null }
        if (allBidded) {
            state = "PLAYING"
            currentTrickItems.clear()
            ledSuit = null
            suitLocked = false
            currentTurnIndex = trickLeaderIndex
        }
        return mapOf("success" to true, "all_bidded" to allBidded)
    }

    // ------------------------------------------------------------------ Jugar cartas

    private fun isLegal(hand: List<Card>, card: Card): Boolean {
        val led = ledSuit ?: return true
        if (card.type != CardType.SUIT) return true
        if (card.suit == led) return true
        return hand.none { it.type == CardType.SUIT && it.suit == led }
    }

    @Synchronized
    fun playCard(playerId: String, cardId: String, tigressChoice: String? = null): Map<String, Any> {
        if (state != "PLAYING") return mapOf("success" to false, "error" to "No estamos en fase de juego o la baza está evaluándose.")
        val ord = order()
        if (ord.isEmpty() || currentTurnIndex >= ord.size) return mapOf("success" to false, "error" to "Error en turno de jugador.")
        val p = playerList.find { it.id == playerId && !it.isHost }
            ?: return mapOf("success" to false, "error" to "Jugador no encontrado")
        if (ord[currentTurnIndex] !== p) return mapOf("success" to false, "error" to "No es tu turno.")
        if (currentTrickItems.any { it.player === p }) return mapOf("success" to false, "error" to "Ya has tirado una carta en esta baza.")

        val idx = p.hand.indexOfFirst { it.id == cardId }
        if (idx == -1) return mapOf("success" to false, "error" to "Carta no encontrada en tu mano.")
        val card = p.hand[idx]
        if (!isLegal(p.hand, card)) {
            return mapOf("success" to false, "error" to "Debes asistir al palo de arrastre ($ledSuit) si tienes cartas.")
        }

        p.hand.removeAt(idx)
        val item = PlayedCardItem(p, card, tigressChoice)

        // Palo de arrastre
        if (currentTrickItems.isEmpty()) {
            when (item.effectiveType) {
                CardType.PIRATE, CardType.MERMAID, CardType.SKULL_KING -> suitLocked = true
            }
        }
        if (!suitLocked && ledSuit == null && card.type == CardType.SUIT) {
            ledSuit = card.suit
        }

        currentTrickItems.add(item)

        if (currentTrickItems.size < ord.size) {
            currentTurnIndex = (currentTurnIndex + 1) % ord.size
            return mapOf("success" to true, "trick_complete" to false)
        }

        // Baza completa (todos los jugadores del orden, incluidos desconectados)
        val eval = TrickEvaluator.evaluate(currentTrickItems, rules())
        val winner = eval.winner?.player
        if (winner != null) {
            winner.tricksWon++
            winner.bonusEarned += eval.bonus
            trickLeaderIndex = ord.indexOf(winner).coerceAtLeast(0)
            // Botín: alianza entre ganador y quien jugó el botín
            currentTrickItems.filter { it.card.type == CardType.LOOT }.forEach {
                if (it.player !== winner) alliances.add(setOf(winner.userId, it.player.userId))
            }
        }
        // Kraken: trickLeaderIndex no cambia
        currentTurnIndex = trickLeaderIndex

        lastTrickResult = JSONObject().apply {
            put("trick", currentTrickItems.toList().toJsonArray())
            put("winner_id", winner?.id ?: JSONObject.NULL)
            put("winner_name", winner?.name ?: "Nadie (Kraken)")
            put("reason", eval.reason)
            put("bonus", eval.bonus)
            put("kraken", eval.kraken)
        }
        state = "TRICK_RESULT"
        trickSeq++
        return mapOf("success" to true, "trick_complete" to true, "trick_seq" to trickSeq)
    }

    /**
     * Pasa de TRICK_RESULT a PLAYING / ROUND_RESULT / GAME_OVER.
     * @param expectedSeq si no es null, solo actúa si coincide con [trickSeq].
     * @return true si cambió el estado.
     */
    @Synchronized
    fun finishTrickAndContinue(expectedSeq: Int? = null): Boolean {
        if (state != "TRICK_RESULT") return false
        if (expectedSeq != null && expectedSeq != trickSeq) return false
        val ord = order()
        currentTrickItems.clear()
        ledSuit = null
        suitLocked = false
        if (ord.isEmpty()) {
            resetToLobby()
            return true
        }
        if (ord.all { it.hand.isEmpty() }) {
            calculateRoundScores(ord)
            state = if (currentRound >= maxRounds) "GAME_OVER" else "ROUND_RESULT"
        } else {
            state = "PLAYING"
            currentTurnIndex = trickLeaderIndex
        }
        return true
    }

    private fun calculateRoundScores(ord: List<Player>) {
        val lootBonus = mutableMapOf<String, Int>()
        alliances.forEach { pair ->
            val members = pair.mapNotNull { uid -> ord.find { it.userId == uid } }
            if (members.size == 2 && members.all { it.bid != null && it.bid == it.tricksWon }) {
                members.forEach { lootBonus[it.userId] = (lootBonus[it.userId] ?: 0) + 20 }
            }
        }

        val results = JSONObject()
        ord.forEach { p ->
            val bid = p.bid ?: 0
            val won = p.tricksWon
            val loot = lootBonus[p.userId] ?: 0
            var points: Int
            val breakdown: String
            if (bid == won) {
                if (bid == 0) {
                    points = 10 * currentRound
                    breakdown = "¡Apuesta 0 acertada! (+$points pts)"
                } else {
                    points = 20 * bid + p.bonusEarned
                    breakdown = "¡Apuesta $bid exacta! (+${20 * bid} base +${p.bonusEarned} bonus = $points pts)"
                }
                points += loot
            } else {
                points = if (bid == 0) -10 * currentRound else -10 * abs(bid - won)
                breakdown = "Falló apuesta $bid (ganó $won). ($points pts)"
            }
            p.score += points
            results.put(p.id, JSONObject().apply {
                put("points", points)
                put("breakdown", if (loot > 0) "$breakdown +$loot botín" else breakdown)
                put("bid", bid)
                put("tricks_won", won)
                put("bonus_earned", if (bid == won && bid != 0) p.bonusEarned else 0)
                put("loot_bonus", loot)
            })
        }

        val leaderboard = JSONArray()
        ord.sortedByDescending { it.score }.forEach {
            leaderboard.put(JSONObject().put("name", it.name).put("score", it.score).put("avatar", it.avatar))
        }
        roundHistory.add(JSONObject().apply {
            put("round", currentRound)
            put("results", results)
            put("leaderboard", leaderboard)
        })
    }

    // ------------------------------------------------------------------ Estado

    @Synchronized
    fun currentTurnPlayerId(): String? {
        if (state != "PLAYING" && state != "TRICK_RESULT") return null
        val ord = order()
        return if (currentTurnIndex < ord.size) ord[currentTurnIndex].id else null
    }

    @Synchronized
    fun getGameState(forPlayerId: String? = null): JSONObject {
        val json = JSONObject()
        json.put("state", state)
        json.put("current_round", currentRound)
        json.put("max_rounds", maxRounds)
        json.put("include_expansions", includeExpansions)
        json.put("bonus_14s", bonus14s)
        json.put("pirate_abilities", pirateAbilities)
        json.put("host_is_player", false)
        json.put("current_turn_id", currentTurnPlayerId() ?: JSONObject.NULL)
        json.put("led_suit", ledSuit ?: JSONObject.NULL)

        val playersArray = JSONArray()
        order().forEach { playersArray.put(it.toJsonObject()) }
        json.put("players", playersArray)
        json.put("current_trick", currentTrickItems.toList().toJsonArray())
        json.put("last_trick_result", lastTrickResult ?: JSONObject.NULL)
        val historyArray = JSONArray()
        roundHistory.forEach { historyArray.put(it) }
        json.put("round_history", historyArray)

        val me = if (forPlayerId != null) playerList.find { it.id == forPlayerId } else null
        if (me != null && !me.isHost) {
            val hand = JSONArray()
            me.hand.forEach { hand.put(it.toJsonObject()) }
            json.put("private_hand", hand)
            json.put("my_bid", me.bid ?: JSONObject.NULL)
            json.put("my_user_id", me.userId)
        }
        return json
    }

    @Synchronized
    fun resetToLobby() {
        state = "LOBBY"
        trickSeq++
        currentRound = 1
        currentTrickItems.clear()
        lastTrickResult = null
        roundHistory.clear()
        alliances.clear()
        ledSuit = null
        suitLocked = false
        trickLeaderIndex = 0
        currentTurnIndex = 0
        playerList.removeAll { !it.isHost && !it.connected }
        playerList.forEach {
            it.score = 0
            it.bid = null
            it.tricksWon = 0
            it.bonusEarned = 0
            it.hand = mutableListOf()
        }
    }
}
