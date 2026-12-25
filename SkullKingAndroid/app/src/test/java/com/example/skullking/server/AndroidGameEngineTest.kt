package com.example.skullking.server

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class AndroidGameEngineTest {

    // ---------------------------------------------------------------- helpers

    private val allCards = AndroidGameEngine().createDeck(true).associateBy { it.id }
    private fun card(id: String) = allCards.getValue(id)
    private fun player(name: String) = Player(id = name, name = name, avatar = "x")
    private fun played(p: Player, id: String, choice: String? = null) = PlayedCardItem(p, card(id), choice)

    private fun eval(vararg items: PlayedCardItem, rules: RulesConfig = RulesConfig()) =
        TrickEvaluator.evaluate(items.toList(), rules)

    private val a = player("a")
    private val b = player("b")
    private val c = player("c")
    private val d = player("d")

    // ---------------------------------------------------------------- mazo

    @Test
    fun deckComposition() {
        val base = AndroidGameEngine().createDeck(false)
        assertEquals(70, base.size)
        assertEquals(56, base.count { it.type == CardType.SUIT })
        assertEquals(5, base.count { it.type == CardType.ESCAPE })
        assertEquals(5, base.count { it.type == CardType.PIRATE })
        assertEquals(2, base.count { it.type == CardType.MERMAID })
        assertEquals(1, base.count { it.type == CardType.SKULL_KING })
        assertEquals(1, base.count { it.type == CardType.TIGRESS })
        val exp = AndroidGameEngine().createDeck(true)
        assertEquals(74, exp.size)
        assertEquals(1, exp.count { it.type == CardType.KRAKEN })
        assertEquals(1, exp.count { it.type == CardType.WHITE_WHALE })
        assertEquals(2, exp.count { it.type == CardType.LOOT })
        assertEquals(exp.size, exp.map { it.id }.toSet().size)
    }

    // ---------------------------------------------------------------- evaluación

    @Test
    fun mermaidBeatsSkullKing() {
        val r = eval(played(a, "skull_king"), played(b, "mermaid_1"), played(c, "yellow_5"))
        assertEquals(b, r.winner!!.player)
        assertEquals(50, r.bonus)
    }

    @Test
    fun skullKingBeatsPiratesWithBonus() {
        val r = eval(played(a, "pirate_1"), played(b, "skull_king"), played(c, "pirate_2"))
        assertEquals(b, r.winner!!.player)
        assertEquals(60, r.bonus)
    }

    @Test
    fun pirateBeatsMermaidWithBonus() {
        val r = eval(played(a, "mermaid_1"), played(b, "pirate_1"), played(c, "mermaid_2"), played(d, "black_14"))
        assertEquals(b, r.winner!!.player)
        assertEquals(40 + 20, r.bonus) // 2 sirenas + 14 negro
    }

    @Test
    fun firstPirateWins() {
        val r = eval(played(a, "pirate_2"), played(b, "pirate_1"))
        assertEquals(a, r.winner!!.player)
    }

    @Test
    fun tigressAsPirateBeatsMermaid() {
        val r = eval(played(a, "mermaid_1"), played(b, "tigress_1", "pirate"))
        assertEquals(b, r.winner!!.player)
        assertEquals(20, r.bonus)
    }

    @Test
    fun tigressAsEscapeOrNullLoses() {
        for (choice in listOf("escape", null, "otra")) {
            val r = eval(played(a, "yellow_2"), played(b, "tigress_1", choice))
            assertEquals(a, r.winner!!.player)
        }
        val r2 = eval(played(a, "tigress_1", "escape"), played(b, "escape_1"))
        assertEquals(a, r2.winner!!.player) // todos escape: gana el primero
    }

    @Test
    fun mermaidBeatsSuitsAndEscapes() {
        val r = eval(played(a, "black_14"), played(b, "escape_1"), played(c, "mermaid_2"))
        assertEquals(c, r.winner!!.player)
    }

    @Test
    fun blackTrumpBeatsOtherSuits() {
        val r = eval(played(a, "yellow_14"), played(b, "black_2"), played(c, "red_13"))
        assertEquals(b, r.winner!!.player)
        assertEquals(10, r.bonus)
    }

    @Test
    fun ledSuitHighestWins() {
        val r = eval(played(a, "red_3"), played(b, "yellow_14"), played(c, "red_9"))
        assertEquals(c, r.winner!!.player)
        assertEquals(10, r.bonus) // 14 amarillo cuenta como bonus aunque no gane
    }

    @Test
    fun bonus14Disabled() {
        val r = eval(played(a, "black_14"), played(b, "yellow_2"), rules = RulesConfig(bonus14s = false))
        assertEquals(0, r.bonus)
        assertEquals(a, r.winner!!.player)
    }

    @Test
    fun escapeLeadFirstSuitSetsSuit() {
        val r = eval(played(a, "escape_1"), played(b, "blue_2"), played(c, "yellow_13"), played(d, "blue_5"))
        assertEquals(d, r.winner!!.player)
    }

    @Test
    fun krakenDestroysTrick() {
        val r = eval(played(a, "skull_king"), played(b, "kraken"), played(c, "pirate_1"))
        assertTrue(r.kraken)
        assertNull(r.winner)
    }

    @Test
    fun whiteWhaleHighestSuitWins() {
        val r = eval(played(a, "skull_king"), played(b, "white_whale"), played(c, "yellow_3"), played(d, "red_4"))
        assertEquals(d, r.winner!!.player)
        assertEquals(0, r.bonus)
    }

    @Test
    fun whiteWhaleNoSuitFirstWins() {
        val r = eval(played(a, "pirate_1"), played(b, "white_whale"), played(c, "mermaid_1"))
        assertEquals(a, r.winner!!.player)
    }

    // ---------------------------------------------------------------- reglas del motor

    private fun newGame(n: Int, expansions: Boolean = false, seed: Int = 1, maxRounds: Int = 10): AndroidGameEngine {
        val e = AndroidGameEngine(Random(seed))
        e.addPlayer("HOST", "Host", "h", isHost = true)
        for (i in 1..n) e.addPlayer("p$i", "P$i", "a", isHost = false, userId = "u$i")
        assertNull(e.startGame(includeExpansions = expansions, maxRounds = maxRounds))
        return e
    }

    private fun bidAll(e: AndroidGameEngine) {
        e.players.filter { !it.isHost }.forEach { assertEquals(true, e.submitBid(it.id, 0)["success"]) }
        assertEquals("PLAYING", e.state)
    }

    @Test
    fun startGameRequiresTwoPlayers() {
        val e = AndroidGameEngine()
        e.addPlayer("HOST", "Host", "h", isHost = true)
        e.addPlayer("p1", "P1", "a", false)
        assertNotNull(e.startGame())
        assertEquals("LOBBY", e.state)
        e.addPlayer("p2", "P2", "a", false)
        assertNull(e.startGame())
        assertEquals("BIDDING", e.state)
    }

    @Test
    fun maxRoundsClamped() {
        val e = newGame(8, expansions = true, maxRounds = 10)
        assertEquals(9, e.maxRounds)
        val e2 = newGame(8, expansions = false, maxRounds = 10)
        assertEquals(8, e2.maxRounds)
        val e3 = newGame(3, maxRounds = 4)
        assertEquals(4, e3.maxRounds)
    }

    @Test
    fun cannotJoinNewPlayerMidGameButReconnectKeepsPosition() {
        val e = newGame(3)
        val r = e.addPlayer("new", "Intruso", "x", false)
        assertEquals("La partida ya ha comenzado", r["error"])
        val order = e.players.filter { !it.isHost }.map { it.userId }
        e.removePlayer("p2")
        assertFalse(e.players.first { it.userId == "u2" }.connected)
        val rr = e.addPlayer("newsock", "P2", "a", false, userId = "u2")
        assertEquals(true, rr["reconnected"])
        assertEquals(order, e.players.filter { !it.isHost }.map { it.userId })
        assertEquals("newsock", e.players.first { it.userId == "u2" }.id)
        // reconexión por nombre
        e.removePlayer("p3")
        val r3 = e.addPlayer("sock3", "p3", "a", false)
        assertEquals(true, r3["reconnected"])
    }

    @Test
    fun bidValidation() {
        val e = newGame(2)
        assertEquals(false, e.submitBid("p1", -1)["success"])
        assertEquals(false, e.submitBid("p1", 2)["success"])
        assertEquals(true, e.submitBid("p1", 1)["success"])
        assertEquals(false, e.submitBid("p1", 0)["success"]) // no se puede cambiar
        assertEquals(1, e.players.first { it.id == "p1" }.bid)
        assertEquals(false, e.submitBid("HOST", 0)["success"])
        assertEquals(true, e.submitBid("p2", 0)["success"])
        assertEquals(false, e.submitBid("p2", 1)["success"]) // ya no es BIDDING
    }

    @Test
    fun finishTrickIgnoredIfNotTrickResult() {
        val e = newGame(2)
        e.resetToLobby()
        assertFalse(e.finishTrickAndContinue())
        assertEquals("LOBBY", e.state)
    }

    @Test
    fun disconnectedPlayersStayInTrickOrder() {
        val e = newGame(3)
        bidAll(e)
        e.removePlayer("p3")
        // Se juega hasta que le toque a p3: el motor debe esperarle
        var guard = 0
        while (e.currentTurnPlayerId() != "p3" && guard++ < 5) {
            val id = e.currentTurnPlayerId()!!
            val p = e.players.first { it.id == id }
            assertEquals(true, e.playCard(id, p.hand[0].id, "pirate")["success"])
        }
        assertEquals("p3", e.currentTurnPlayerId())
        assertEquals("PLAYING", e.state)
        assertEquals(3, e.players.count { !it.isHost })
    }

    @Test
    fun kickMidGameRestartsRound() {
        val e = newGame(3)
        bidAll(e)
        val k = e.kickPlayer("p2")
        assertNotNull(k)
        assertEquals("BIDDING", e.state)
        assertEquals(1, e.currentRound)
        assertEquals(2, e.players.count { !it.isHost })
        e.players.filter { !it.isHost }.forEach {
            assertNull(it.bid)
            assertEquals(1, it.hand.size)
        }
        e.kickPlayer("p1")
        assertEquals("LOBBY", e.state)
    }

    @Test
    fun kickDuringTrickResultIsNotOverriddenByDelayedFinish() {
        val e = newGame(3)
        bidAll(e)
        repeat(3) {
            val id = e.currentTurnPlayerId()!!
            e.playCard(id, e.players.first { it.id == id }.hand[0].id, "escape")
        }
        assertEquals("TRICK_RESULT", e.state)
        val seq = e.trickSeq
        e.kickPlayer("p1")
        assertEquals("BIDDING", e.state)
        assertFalse(e.finishTrickAndContinue(seq))
        assertEquals("BIDDING", e.state)
    }

    // ---------------------------------------------------------------- reglas de palo y turno

    private fun setHands(e: AndroidGameEngine, vararg hands: List<String>) {
        val ord = e.players.filter { !it.isHost }
        ord.forEachIndexed { i, p -> p.hand = hands[i].map { card(it) }.toMutableList() }
    }

    @Test
    fun mustFollowSuitAndPirateLeadFreesSuit() {
        val e = newGame(3)
        bidAll(e)
        // ronda 1: líder p1
        setHands(e, listOf("pirate_1"), listOf("yellow_3"), listOf("red_2"))
        e.playCard("p1", "pirate_1")
        assertNull(e.ledSuit)
        assertEquals(true, e.playCard("p2", "yellow_3")["success"])
        assertNull(e.ledSuit) // pirata abrió: no hay palo aunque se juegue palo
        assertEquals(true, e.playCard("p3", "red_2")["success"])
    }

    @Test
    fun escapeLeadThenFirstSuitSetsLedSuit() {
        val e = AndroidGameEngine(Random(3))
        e.addPlayer("HOST", "Host", "h", true)
        for (i in 1..3) e.addPlayer("p$i", "P$i", "a", false, userId = "u$i")
        e.startGame(includeExpansions = false, maxRounds = 3)
        bidAll(e)
        e.players.filter { !it.isHost }.forEach { it.hand = mutableListOf() }
        // manos manuales de 2 cartas para comprobar obligación
        val ord = e.players.filter { !it.isHost }
        ord[0].hand = mutableListOf(card("escape_1"), card("yellow_1"))
        ord[1].hand = mutableListOf(card("blue_5"), card("red_1"))
        ord[2].hand = mutableListOf(card("blue_7"), card("black_2"))
        assertEquals(true, e.playCard("p1", "escape_1", null)["success"])
        assertNull(e.ledSuit)
        assertEquals(true, e.playCard("p2", "blue_5")["success"])
        assertEquals("blue", e.ledSuit)
        // p3 tiene azul: no puede jugar negro
        assertEquals(false, e.playCard("p3", "black_2")["success"])
        assertEquals(true, e.playCard("p3", "blue_7")["success"])
    }

    @Test
    fun blackIsMandatoryWhenLed() {
        val e = newGame(2)
        bidAll(e)
        setHands(e, listOf("black_3"), listOf("black_1"))
        e.playCard("p1", "black_3")
        assertEquals("black", e.ledSuit)
        assertEquals(true, e.playCard("p2", "black_1")["success"])
    }

    @Test
    fun krakenKeepsLeaderAndNobodyWinsTrick() {
        val e = AndroidGameEngine(Random(5))
        e.addPlayer("HOST", "Host", "h", true)
        for (i in 1..3) e.addPlayer("p$i", "P$i", "a", false, userId = "u$i")
        e.startGame(includeExpansions = true, maxRounds = 5)
        e.nextRoundHack(2)
        bidAll(e)
        val ord = e.players.filter { !it.isHost }
        ord[0].hand = mutableListOf(card("yellow_1"), card("yellow_2"))
        ord[1].hand = mutableListOf(card("kraken"), card("yellow_3"))
        ord[2].hand = mutableListOf(card("yellow_4"), card("yellow_5"))
        // ronda 2: líder = índice 1 (p2)
        assertEquals("p2", e.currentTurnPlayerId())
        e.playCard("p2", "kraken")
        e.playCard("p3", "yellow_4")
        e.playCard("p1", "yellow_1")
        assertEquals("TRICK_RESULT", e.state)
        assertEquals(0, ord.sumOf { it.tricksWon })
        e.finishTrickAndContinue()
        assertEquals("p2", e.currentTurnPlayerId())
    }

    private fun AndroidGameEngine.nextRoundHack(round: Int) { startRound(round) }

    // ---------------------------------------------------------------- Botín y puntuación

    @Test
    fun lootAllianceBonusWhenBothHitBid() {
        val e = AndroidGameEngine(Random(9))
        e.addPlayer("HOST", "Host", "h", true)
        for (i in 1..3) e.addPlayer("p$i", "P$i", "a", false, userId = "u$i")
        e.startGame(includeExpansions = true, maxRounds = 5)
        // ronda 1: líder p1
        val ord = e.players.filter { !it.isHost }
        e.submitBid("p1", 0); e.submitBid("p2", 1); e.submitBid("p3", 0)
        ord[0].hand = mutableListOf(card("loot_1"))
        ord[1].hand = mutableListOf(card("pirate_1"))
        ord[2].hand = mutableListOf(card("escape_1"))
        e.playCard("p1", "loot_1")
        e.playCard("p2", "pirate_1")
        e.playCard("p3", "escape_1")
        e.finishTrickAndContinue()
        assertEquals("ROUND_RESULT", e.state)
        // p1: apuesta 0 acertada: +10 +20 botín; p2: apuesta 1 exacta: 20 + 20 botín; p3: +10
        assertEquals(30, ord[0].score)
        assertEquals(40, ord[1].score)
        assertEquals(10, ord[2].score)
    }

    @Test
    fun lootNoBonusIfOneMissed() {
        val e = AndroidGameEngine(Random(9))
        e.addPlayer("HOST", "Host", "h", true)
        for (i in 1..2) e.addPlayer("p$i", "P$i", "a", false, userId = "u$i")
        e.startGame(includeExpansions = true, maxRounds = 5)
        val ord = e.players.filter { !it.isHost }
        e.submitBid("p1", 1); e.submitBid("p2", 1)
        ord[0].hand = mutableListOf(card("loot_1"))
        ord[1].hand = mutableListOf(card("pirate_1"))
        e.playCard("p1", "loot_1")
        e.playCard("p2", "pirate_1")
        e.finishTrickAndContinue()
        assertEquals(-10, ord[0].score)
        assertEquals(20, ord[1].score)
    }

    @Test
    fun scoringRules() {
        val e = AndroidGameEngine(Random(2))
        e.addPlayer("HOST", "Host", "h", true)
        for (i in 1..2) e.addPlayer("p$i", "P$i", "a", false, userId = "u$i")
        e.startGame(includeExpansions = false, maxRounds = 5)
        e.startRound(3)
        e.submitBid("p1", 0); e.submitBid("p2", 3)
        val ord = e.players.filter { !it.isHost }
        ord[0].hand = mutableListOf(card("yellow_1"), card("yellow_2"), card("yellow_3"))
        ord[1].hand = mutableListOf(card("yellow_10"), card("yellow_11"), card("yellow_14"))
        // p1 lidera ronda 3? (round-1)%2 = 0 => p1
        repeat(3) {
            repeat(2) {
                val id = e.currentTurnPlayerId()!!
                assertEquals(true, e.playCard(id, e.players.first { it.id == id }.hand[0].id)["success"])
            }
            e.finishTrickAndContinue()
        }
        assertEquals("ROUND_RESULT", e.state)
        assertEquals(30, ord[0].score) // 0 acertado ronda 3
        assertEquals(60 + 10, ord[1].score) // 3*20 + bonus 14 amarillo (10)
    }

    // ---------------------------------------------------------------- simulación con bots

    private fun playFullGame(n: Int, expansions: Boolean, seed: Int, chaos: Boolean) {
        val rnd = Random(seed)
        val e = AndroidGameEngine(Random(seed * 31 + 7))
        e.addPlayer("HOST", "Host", "h", true)
        for (i in 1..n) e.addPlayer("p$i", "P$i", "a", false, userId = "u$i")
        assertNull(e.startGame(includeExpansions = expansions, bonus14s = rnd.nextBoolean(), pirateAbilities = rnd.nextBoolean(), maxRounds = 10))
        val expectedMax = minOf(10, (if (expansions) 74 else 70) / n)
        assertEquals(expectedMax, e.maxRounds)

        var steps = 0
        var krakens = 0
        var lastScoreSum = 0
        while (e.state != "GAME_OVER") {
            assertTrue("bucle infinito (n=$n seed=$seed state=${e.state})", steps++ < 20000)
            val ord = e.players.filter { !it.isHost }
            when (e.state) {
                "BIDDING" -> {
                    krakens = 0
                    ord.forEach { assertEquals(e.currentRound, it.hand.size) }
                    // todas las cartas repartidas distintas
                    val ids = ord.flatMap { it.hand }.map { it.id }
                    assertEquals(ids.size, ids.toSet().size)
                    // apuestas inválidas
                    assertEquals(false, e.submitBid(ord[0].id, e.currentRound + 1)["success"])
                    ord.forEach { assertEquals(true, e.submitBid(it.id, rnd.nextInt(e.currentRound + 1))["success"]) }
                    assertEquals("PLAYING", e.state)
                }
                "PLAYING" -> {
                    val id = e.currentTurnPlayerId()!!
                    val p = ord.first { it.id == id }
                    // no es tu turno
                    val other = ord.first { it.id != id }
                    assertEquals(false, e.playCard(other.id, other.hand.firstOrNull()?.id ?: "x")["success"])
                    val led = e.ledSuit
                    val hasLed = led != null && p.hand.any { it.type == CardType.SUIT && it.suit == led }
                    val legal = p.hand.filter { !(led != null && hasLed && it.type == CardType.SUIT && it.suit != led) }
                    val illegal = p.hand - legal.toSet()
                    illegal.forEach {
                        assertEquals(false, e.playCard(id, it.id)["success"])
                    }
                    val chosen = legal[rnd.nextInt(legal.size)]
                    val choice = when (rnd.nextInt(3)) { 0 -> "pirate"; 1 -> "escape"; else -> null }
                    val handBefore = p.hand.size
                    val res = e.playCard(id, chosen.id, choice)
                    assertEquals("carta legal rechazada", true, res["success"])
                    assertEquals(handBefore - 1, p.hand.size)
                    if (res["trick_complete"] == true) {
                        assertEquals("TRICK_RESULT", e.state)
                    }
                }
                "TRICK_RESULT" -> {
                    assertEquals(n, e.currentTrick.size)
                    if (!chaos || rnd.nextInt(4) != 0) {
                        val seqBad = e.trickSeq + 1
                        assertFalse(e.finishTrickAndContinue(seqBad))
                    }
                    val gs = e.getGameState("p1")
                    val ltr = gs.getJSONObject("last_trick_result")
                    if (ltr.getBoolean("kraken")) krakens++
                    assertTrue(e.finishTrickAndContinue())
                    assertFalse(e.finishTrickAndContinue()) // idempotente
                }
                "ROUND_RESULT" -> {
                    ord.forEach { assertTrue(it.hand.isEmpty()) }
                    assertEquals(e.currentRound - krakens, ord.sumOf { it.tricksWon })
                    val scoreSum = ord.sumOf { it.score }
                    lastScoreSum = scoreSum
                    assertTrue(e.currentRound < e.maxRounds)
                    // simular desconexión y reconexión entre rondas
                    if (chaos) {
                        val v = ord[rnd.nextInt(ord.size)]
                        val uid = v.userId
                        e.removePlayer(v.id)
                        assertFalse(v.connected)
                        e.addPlayer("re_${steps}", v.name, "a", false, userId = uid)
                        assertTrue(e.players.first { it.userId == uid }.connected)
                        assertEquals(ord.map { it.userId }, e.players.filter { !it.isHost }.map { it.userId })
                    }
                    assertTrue(e.nextRound())
                }
                else -> throw AssertionError("estado inesperado ${e.state}")
            }
            // estado serializable sin excepciones
            e.getGameState(e.players.firstOrNull { !it.isHost }?.id).toString()
        }
        val ord = e.players.filter { !it.isHost }
        ord.forEach { assertTrue(it.hand.isEmpty()) }
        assertEquals(e.currentRound - krakens, ord.sumOf { it.tricksWon })
        assertEquals(e.maxRounds, e.currentRound)
        assertEquals(e.maxRounds, e.getGameState().getJSONArray("round_history").length())
        assertTrue(lastScoreSum != Int.MIN_VALUE)
    }

    @Test
    fun simulate800RandomGames() {
        var games = 0
        for (n in 2..8) {
            for (exp in listOf(false, true)) {
                for (s in 1..60) {
                    playFullGame(n, exp, s * 1000 + n * 10 + (if (exp) 1 else 0), chaos = s % 2 == 0)
                    games++
                }
            }
        }
        println("PARTIDAS SIMULADAS: $games")
        assertTrue(games >= 200)
    }
}
