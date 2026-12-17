const CARD_ARTWORK_VERSION = "3.1";

function createCardHTMLElement(card, options = {}) {
  const cardEl = document.createElement("div");
  const normType = (card.type || "").toUpperCase();
  const normSuit = (card.suit || "").toLowerCase();

  cardEl.className = `card-item type-${normType} ${normSuit ? 'suit-' + normSuit : ''}`;
  cardEl.dataset.id = card.id;

  const imgUrl = getCardArtworkImage(card.type, card.suit);
  if (imgUrl) {
    const artImg = document.createElement("img");
    artImg.className = "card-full-art";
    artImg.src = imgUrl;
    artImg.alt = card.name || "Carta";
    artImg.onerror = () => {
      console.warn("No se pudo cargar la imagen:", imgUrl);
      artImg.remove();
      cardEl.classList.remove("has-bg-art");
    };
    cardEl.appendChild(artImg);
    cardEl.classList.add("has-bg-art");
  }

  const valText = (card.value !== null && card.value !== undefined) ? card.value : getShortTypeLabel(card.type);

  // 4 Corner Badges Only (Clean Artwork View)
  const cornerTL = document.createElement("div");
  cornerTL.className = "card-corner corner-tl";
  cornerTL.textContent = valText;

  const cornerTR = document.createElement("div");
  cornerTR.className = "card-corner corner-tr";
  cornerTR.textContent = valText;

  const cornerBL = document.createElement("div");
  cornerBL.className = "card-corner corner-bl";
  cornerBL.textContent = valText;

  const cornerBR = document.createElement("div");
  cornerBR.className = "card-corner corner-br";
  cornerBR.textContent = valText;

  cardEl.appendChild(cornerTL);
  cardEl.appendChild(cornerTR);
  cardEl.appendChild(cornerBL);
  cardEl.appendChild(cornerBR);

  if (options.onClick) {
    cardEl.style.cursor = "pointer";
    cardEl.addEventListener("click", (e) => {
      e.stopPropagation();
      options.onClick(card, cardEl);
    });
  }

  return cardEl;
}

function getCardArtworkImage(type, suit) {
  if (!type) return null;
  const t = String(type).toUpperCase();
  const s = suit ? String(suit).toLowerCase() : null;

  let path = null;
  // Special Cards
  if (t === "SKULL_KING") path = "img/cards/skull_king.jpg";
  else if (t === "PIRATE") path = "img/cards/pirate.jpg";
  else if (t === "MERMAID") path = "img/cards/mermaid.jpg";
  else if (t === "KRAKEN") path = "img/cards/kraken.jpg";
  else if (t === "WHITE_WHALE") path = "img/cards/white_whale.jpg";
  else if (t === "ESCAPE") path = "img/cards/escape.jpg";
  else if (t === "LOOT") path = "img/cards/loot.jpg";
  else if (t === "TIGRESS") path = "img/cards/tigress.jpg";
  // Suit / Number Cards (handles "SUIT", "NUMBER", or any card with a suit)
  else if (t === "SUIT" || t === "NUMBER" || s !== null) {
    if (s === "yellow") path = "img/cards/suit_yellow.jpg";
    else if (s === "red") path = "img/cards/suit_red.jpg";
    else if (s === "blue") path = "img/cards/suit_blue.jpg";
    else if (s === "black") path = "img/cards/suit_black.jpg";
    else if (s === "green") path = "img/cards/suit_green.jpg";
    else if (s === "purple") path = "img/cards/suit_purple.jpg";
  }

  return path ? `${path}?v=${CARD_ARTWORK_VERSION}` : null;
}

function getShortTypeLabel(type) {
  if (!type) return "";
  const t = String(type).toUpperCase();
  if (t === "ESCAPE") return "🏳️";
  if (t === "PIRATE") return "☠️";
  if (t === "MERMAID") return "🧜";
  if (t === "SKULL_KING") return "👑";
  if (t === "TIGRESS") return "🐯";
  if (t === "KRAKEN") return "🦑";
  if (t === "WHITE_WHALE") return "🐋";
  if (t === "LOOT") return "💰";
  return "";
}

function getSymbolForType(type, suit) {
  const t = type ? String(type).toUpperCase() : "";
  const s = suit ? String(suit).toLowerCase() : null;

  if (t === "SUIT" || t === "NUMBER") {
    if (s === "yellow") return "☀️";
    if (s === "red") return "🦜";
    if (s === "blue") return "💎";
    if (s === "black") return "☠️";
    if (s === "green") return "🟢";
    if (s === "purple") return "🟣";
  }
  if (t === "ESCAPE") return "🏳️";
  if (t === "PIRATE") return "🏴‍☠️";
  if (t === "MERMAID") return "🧜‍♀️";
  if (t === "SKULL_KING") return "☠️👑";
  if (t === "TIGRESS") return "🐯";
  if (t === "KRAKEN") return "🦑";
  if (t === "WHITE_WHALE") return "🐋";
  if (t === "LOOT") return "💰";
  return "🃏";
}

function getCardDescription(type, suit) {
  if (!type) return "Carta de juego Skull King.";
  const t = String(type).toUpperCase();
  const s = suit ? String(suit).toLowerCase() : null;

  if (t === "SUIT" || t === "NUMBER" || s !== null) {
    if (s === "black") {
      return "Palo de Triunfo (Bandera Negra ☠️): Gana a cualquier carta de los palos amarillo, rojo y azul. Si hay varios triunfos, gana el número más alto.";
    }
    if (s === "yellow") {
      return "Palo Sol Dorado (☀️): Si este palo inicia la baza, los demás jugadores deben asistirlo obligatoriamente.";
    }
    if (s === "red") {
      return "Palo Loro Pirata (🦜): Si este palo inicia la baza, los demás jugadores deben asistirlo obligatoriamente.";
    }
    if (s === "blue") {
      return "Palo Cofre del Tesoro (💎): Si este palo inicia la baza, los demás jugadores deben asistirlo obligatoriamente.";
    }
    if (s === "green") {
      return "Palo Esmeralda (🟢): Si este palo inicia la baza, los demás jugadores deben asistirlo obligatoriamente.";
    }
    if (s === "purple") {
      return "Palo Púrpura (🟣): Si este palo inicia la baza, los demás jugadores deben asistirlo obligatoriamente.";
    }
    return "Carta de palo numerada. Si se inicia la baza con este palo, los demás jugadores deben asistirlo obligatoriamente si tienen.";
  }
  if (t === "ESCAPE") {
    return "Bandera Blanca (Escape 🏳️): Pierde contra cualquier otra carta del juego. Es la carta perfecta para no llevarte ninguna baza si apostaste 0.";
  }
  if (t === "PIRATE") {
    return "Pirata (☠️): Vence a las Sirenas (+20 pts de bonificación por Sirena capturada) y a todas las cartas numeradas. Si se juegan varios piratas, gana el primero tirado a la mesa.";
  }
  if (t === "MERMAID") {
    return "Sirena (🧜‍♀️): Vence a todas las cartas numeradas y a los Escapes. ¡Seduce y vence al temible Skull King ganando +50 pts de bonificación!";
  }
  if (t === "SKULL_KING") {
    return "Skull King (☠️👑): El rey pirata. Vence a todos los Piratas (+30 pts por cada pirata capturado) y a todas las cartas de palo. Su única debilidad es la Sirena.";
  }
  if (t === "TIGRESS") {
    return "La Tigresa (🐯): Carta comodín. Al jugarla eliges si actúa como Bandera Blanca (Escape 🏳️) o como Pirata (🏴‍☠️).";
  }
  if (t === "KRAKEN") {
    return "El Kraken (🐙 - Expansión): Destruye la baza entera de inmediato. Todas las cartas se van al fondo del mar y nadie se lleva la baza ni suma puntos.";
  }
  if (t === "WHITE_WHALE") {
    return "Ballena Blanca (🐋 - Expansión): Anula y destruye los poderes de todas las cartas especiales. La carta numerada más alta gana la baza.";
  }
  if (t === "LOOT") {
    return "Botín (💰 - Expansión): Carta de alianza. Si ganas la baza y cumples tu apuesta exacta al final de la ronda, tú y el jugador que jugó el botín ganáis +20 pts extra.";
  }
  return "Carta de juego Skull King.";
}

// Alias for compatibility
const getCardRuleDescription = getCardDescription;
