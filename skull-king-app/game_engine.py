import random

class Card:
    def __init__(self, card_id, card_type, suit=None, value=None, name="", image_symbol=""):
        self.id = card_id
        self.type = card_type  # 'SUIT', 'ESCAPE', 'PIRATE', 'MERMAID', 'SKULL_KING', 'TIGRESS', 'KRAKEN', 'WHITE_WHALE', 'LOOT'
        self.suit = suit      # 'yellow', 'green', 'purple', 'black', or None
        self.value = value    # 1-14 or None
        self.name = name
        self.image_symbol = image_symbol

    def to_dict(self):
        return {
            "id": self.id,
            "type": self.type,
            "suit": self.suit,
            "value": self.value,
            "name": self.name,
            "image_symbol": self.image_symbol
        }

def create_deck(include_expansions=False):
    deck = []
    
    # Suits: yellow (Sol), red (Loro), blue (Tesoro), black (Bandera Negra / Triunfo)
    suits_config = [
        ("yellow", "Sol Dorado", "☀️"),
        ("red", "Loro Pirata", "🦜"),
        ("blue", "Cofre del Tesoro", "💎"),
        ("black", "Bandera Negra", "☠️")
    ]
    
    for suit_key, suit_name, symbol in suits_config:
        for val in range(1, 15):
            card_id = f"{suit_key}_{val}"
            card_name = f"{val} de {suit_name}"
            deck.append(Card(card_id, "SUIT", suit=suit_key, value=val, name=card_name, image_symbol=symbol))
            
    # Escapes (5)
    for i in range(1, 6):
        deck.append(Card(f"escape_{i}", "ESCAPE", name="Bandera Blanca (Escape)", image_symbol="🏳️"))
        
    # Pirates (5)
    pirates_names = [
        ("Harry el Gigante", "🏴‍☠️"),
        ("Rosie de Lanza", "🗡️"),
        ("Juanita Jade", "💎"),
        ("Alzaroth el Hechicero", "🔮"),
        ("Rascal Rex", "👑")
    ]
    for idx, (p_name, sym) in enumerate(pirates_names, start=1):
        deck.append(Card(f"pirate_{idx}", "PIRATE", name=f"Pirata ({p_name})", image_symbol=sym))
        
    # Mermaids (2)
    for i in range(1, 3):
        deck.append(Card(f"mermaid_{i}", "MERMAID", name="Sirena", image_symbol="🧜‍♀️"))
        
    # Skull King (1)
    deck.append(Card("skull_king", "SKULL_KING", name="Skull King", image_symbol="☠️👑"))
    
    # Tigress / Tigresa (3) - Can be Escape or Pirate
    for i in range(1, 4):
        deck.append(Card(f"tigress_{i}", "TIGRESS", name="La Tigresa", image_symbol="🐯"))
        
    # Expansions (Kraken, White Whale, Loot)
    if include_expansions:
        deck.append(Card("kraken", "KRAKEN", name="El Kraken", image_symbol="🦑"))
        deck.append(Card("white_whale", "Ballena Blanca", name="Ballena Blanca", image_symbol="🐋"))
        for i in range(1, 3):
            deck.append(Card(f"loot_{i}", "LOOT", name=f"Carta de Botín #{i}", image_symbol="💰"))
            
    return deck

def is_legal_move(hand, card_to_play, led_suit):
    if not led_suit:
        return True
        
    card_type = card_to_play.type
    if card_type in ['ESCAPE', 'PIRATE', 'MERMAID', 'SKULL_KING', 'TIGRESS', 'KRAKEN', 'WHITE_WHALE', 'LOOT']:
        return True
        
    if card_to_play.suit == led_suit:
        return True
        
    has_led_suit = any(c.suit == led_suit for c in hand if c.type == 'SUIT')
    if has_led_suit and card_to_play.suit != led_suit:
        return False
        
    return True

def evaluate_trick(trick_cards, rules_config=None):
    if rules_config is None:
        rules_config = {
            "include_expansions": True,
            "bonus_14s": True,
            "pirate_abilities": True
        }

    if not trick_cards:
        return {"winner_id": None, "is_kraken": False, "bonuses": {}, "reason": "Baza vacía"}
        
    bonuses = {item["player_id"]: 0 for item in trick_cards}
    
    # 1. Check for Kraken
    if rules_config.get("include_expansions", True):
        has_kraken = any(item["card"].type == "KRAKEN" for item in trick_cards)
        if has_kraken:
            return {
                "winner_id": None,
                "is_kraken": True,
                "bonuses": bonuses,
                "reason": "¡El Kraken destruyó la baza! Nadie se la lleva."
            }
            
        # 2. Check for White Whale
        has_white_whale = any(item["card"].type == "WHITE_WHALE" for item in trick_cards)
        if has_white_whale:
            highest_suit_val = -1
            winner_item = None
            for item in trick_cards:
                card = item["card"]
                if card.type == "SUIT" and card.value > highest_suit_val:
                    highest_suit_val = card.value
                    winner_item = item
                    
            if not winner_item:
                winner_item = trick_cards[0]
                
            return {
                "winner_id": winner_item["player_id"],
                "is_kraken": False,
                "bonuses": bonuses,
                "reason": f"¡La Ballena Blanca blanqueó las cartas especiales! Ganó {winner_item['player_id']}."
            }

    # Standard Evaluation Hierarchy
    effective_cards = []
    for item in trick_cards:
        card = item["card"]
        eff_type = card.type
        if eff_type == "TIGRESS":
            eff_type = item.get("choice", "ESCAPE")
        effective_cards.append({
            "player_id": item["player_id"],
            "card": card,
            "eff_type": eff_type
        })

    has_sk = any(c["eff_type"] == "SKULL_KING" for c in effective_cards)
    has_mermaid = any(c["eff_type"] == "MERMAID" for c in effective_cards)
    pirates_count = sum(1 for c in effective_cards if c["eff_type"] == "PIRATE")
    
    winner_item = None
    reason = ""
    pirate_abilities = rules_config.get("pirate_abilities", True)
    
    # Rule A: Mermaid beats Skull King
    if has_sk and has_mermaid and pirate_abilities:
        winner_item = next(c for c in effective_cards if c["eff_type"] == "MERMAID")
        bonuses[winner_item["player_id"]] += 50
        reason = "¡La Sirena sedujo al Skull King y ganó la baza (+50 pts)!"
        
    # Rule B: Skull King beats Pirates and everything else
    elif has_sk:
        winner_item = next(c for c in effective_cards if c["eff_type"] == "SKULL_KING")
        if pirates_count > 0 and pirate_abilities:
            sk_bonus = pirates_count * 30
            bonuses[winner_item["player_id"]] += sk_bonus
            reason = f"¡El Skull King capturó a {pirates_count} Pirata(s) (+{sk_bonus} pts)!"
        else:
            reason = "El Skull King domina la baza."
            
    # Rule C: Pirates beat Mermaids & Suit cards
    elif pirates_count > 0:
        winner_item = next(c for c in effective_cards if c["eff_type"] == "PIRATE")
        mermaid_count = sum(1 for c in effective_cards if c["eff_type"] == "MERMAID")
        if mermaid_count > 0 and pirate_abilities:
            p_bonus = mermaid_count * 20
            bonuses[winner_item["player_id"]] += p_bonus
            reason = f"¡El Pirata capturó a {mermaid_count} Sirena(s) (+{p_bonus} pts)!"
        else:
            reason = "El Pirata se lleva la baza."
            
    # Rule D: Mermaids beat Suit cards & Escapes
    elif has_mermaid:
        winner_item = next(c for c in effective_cards if c["eff_type"] == "MERMAID")
        reason = "La Sirena reina sobre los mares."
        
    # Rule E: Suits (Trump vs Led vs Other) & Escapes
    else:
        led_suit = None
        for c in effective_cards:
            if c["card"].type == "SUIT":
                led_suit = c["card"].suit
                break
                
        trumps = [c for c in effective_cards if c["card"].type == "SUIT" and c["card"].suit == "black"]
        if trumps:
            winner_item = max(trumps, key=lambda c: c["card"].value)
            reason = f"Triunfo con {winner_item['card'].name}."
        elif led_suit:
            led_cards = [c for c in effective_cards if c["card"].type == "SUIT" and c["card"].suit == led_suit]
            winner_item = max(led_cards, key=lambda c: c["card"].value)
            reason = f"Gana el palo de arrastre con {winner_item['card'].name}."
        else:
            winner_item = effective_cards[0]
            reason = "Todos mostraron bandera blanca o botín. Gana el primero en jugar."

    # Bonus 14s (if enabled in rules_config)
    if rules_config.get("bonus_14s", True):
        for c in effective_cards:
            card = c["card"]
            if card.type == "SUIT" and card.value == 14:
                if card.suit == "black":
                    bonuses[winner_item["player_id"]] += 20
                else:
                    bonuses[winner_item["player_id"]] += 10

    return {
        "winner_id": winner_item["player_id"],
        "is_kraken": False,
        "bonuses": bonuses,
        "reason": reason
    }

def calculate_round_scores(players_data, round_num, rules_config=None):
    results = {}
    for p_id, p_info in players_data.items():
        bid = p_info["bid"]
        won = p_info["tricks_won"]
        bonus = p_info.get("bonus_earned", 0)
        
        points = 0
        breakdown = ""
        
        if bid == won:
            if bid == 0:
                points = 10 * round_num
                breakdown = f"¡Apuesta 0 acertada! (+{points} pts)"
            else:
                base_pts = 20 * bid
                points = base_pts + bonus
                breakdown = f"¡Apuesta {bid} exacta! (+{base_pts} base +{bonus} bonus = {points} pts)"
        else:
            if bid == 0:
                points = -10 * round_num
                breakdown = f"Falló apuesta 0 (ganó {won}). ({points} pts)"
            else:
                diff = abs(bid - won)
                points = -10 * diff
                breakdown = f"Falló apuesta {bid} (ganó {won}). ({points} pts)"
                
        results[p_id] = {
            "points": points,
            "breakdown": breakdown,
            "bid": bid,
            "tricks_won": won
        }
        
    return results
