let ws;
let myPlayerId = null;
let myUserId = localStorage.getItem("sk_user_id") || null;
let savedName = localStorage.getItem("sk_player_name") || "";
let selectedAvatar = localStorage.getItem("sk_avatar") || "🏴‍☠️";

let currentGameState = null;
let selectedCard = null;
let lastKnownHand = [];
let isConnecting = false;

function initClient() {
  const avatarBtns = document.querySelectorAll(".avatar-btn");
  avatarBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      avatarBtns.forEach(b => b.classList.remove("selected"));
      btn.classList.add("selected");
      selectedAvatar = btn.dataset.avatar;
    });
  });

  if (savedName) {
    document.getElementById("inputName").value = savedName;
  }

  document.getElementById("btnJoin").onclick = joinGame;
  document.getElementById("btnModalClose").onclick = closeCardDetailModal;

  const modalCardDetail = document.getElementById("modalCardDetail");
  if (modalCardDetail) {
    modalCardDetail.addEventListener("click", (e) => {
      if (e.target.id === "modalCardDetail") closeCardDetailModal();
    });
  }

  if (!isConnecting && (!ws || ws.readyState !== WebSocket.OPEN)) {
    startClientWsConnection();
  }
}

function startClientWsConnection() {
  isConnecting = true;
  const hostname = window.location.hostname || "192.168.68.135";
  const wsProtocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  
  let urlsToTry = [];
  if (window.location.host) {
    urlsToTry.push(`${wsProtocol}//${window.location.host}/ws`);
    urlsToTry.push(`ws://${hostname}:3001`);
  } else {
    urlsToTry.push(`ws://${hostname}:3001`);
    urlsToTry.push(`ws://${hostname}:3000/ws`);
  }

  tryNextClientWsUrl(urlsToTry, 0, hostname);
}

function tryNextClientWsUrl(urls, index, hostname) {
  if (index >= urls.length) {
    console.error("No se pudo conectar a ningún servidor WebSocket Cliente. Reintentando en 3s...");
    isConnecting = false;
    setTimeout(startClientWsConnection, 3000);
    return;
  }

  const targetUrl = urls[index];
  console.log("Probando conexión WebSocket a:", targetUrl);

  try {
    const tempWs = new WebSocket(targetUrl);
    let connected = false;

    tempWs.onopen = () => {
      connected = true;
      ws = tempWs;
      isConnecting = false;
      console.log("¡WebSocket Cliente conectado con éxito a:", targetUrl);

      if (myUserId && savedName) {
        ws.send(JSON.stringify({
          type: "RECONNECT_PLAYER",
          payload: {
            user_id: myUserId,
            name: savedName,
            avatar: selectedAvatar
          }
        }));
      }

      ws.onmessage = handleWsMessage;
      ws.onclose = () => {
        console.log("Conexión WebSocket cerrada. Reintentando...");
        setTimeout(startClientWsConnection, 2500);
      };
    };

    tempWs.onerror = () => {
      if (!connected) {
        try { tempWs.close(); } catch (e) {}
        tryNextClientWsUrl(urls, index + 1, hostname);
      }
    };
  } catch (e) {
    tryNextClientWsUrl(urls, index + 1, hostname);
  }
}

function handleWsMessage(event) {
  try {
    const msg = JSON.parse(event.data);
    if (msg.type === "JOIN_SUCCESS") {
      myPlayerId = msg.player_id;
      if (msg.user_id) {
        myUserId = msg.user_id;
        localStorage.setItem("sk_user_id", myUserId);
      }
    } else if (msg.type === "STATE_UPDATE") {
      currentGameState = msg.data;
      renderClientState(msg.data);
    } else if (msg.type === "KICKED") {
      myPlayerId = null;
      myUserId = null;
      lastKnownHand = [];
      localStorage.removeItem("sk_user_id");
      showScreen("screenRegister");
      alert("🚫 Has sido expulsado de la sala por el Host.");
    } else if (msg.type === "JOIN_ERROR") {
      myPlayerId = null;
      showScreen("screenRegister");
      if (!msg.silent) alert("⚠️ " + msg.message);
    } else if (msg.type === "NOTICE") {
      showToast(msg.message);
    } else if (msg.type === "ERROR") {
      showToast("⚠️ " + msg.message);
    }
  } catch (e) {
    console.error("Error procesando mensaje WS:", e);
  }
}

function joinGame() {
  const nameInput = document.getElementById("inputName").value.trim();
  if (!nameInput) {
    alert("Por favor ingresa tu apodo de pirata.");
    return;
  }

  savedName = nameInput;
  localStorage.setItem("sk_player_name", savedName);
  localStorage.setItem("sk_avatar", selectedAvatar);

  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({
      type: "JOIN_GAME",
      payload: {
        name: savedName,
        avatar: selectedAvatar,
        user_id: myUserId
      }
    }));
  } else {
    alert("⌛ Conectando al servidor... Intenta de nuevo en 2 segundos.");
    startClientWsConnection();
  }
}

function showToast(text) {
  let t = document.getElementById("skToast");
  if (!t) {
    t = document.createElement("div");
    t.id = "skToast";
    t.style.cssText = "position:fixed;left:50%;bottom:24px;transform:translateX(-50%);max-width:90%;background:rgba(15,23,42,0.96);border:1px solid var(--primary-gold);color:#fff;padding:12px 18px;border-radius:12px;z-index:2000;font-weight:600;text-align:center;box-shadow:0 6px 24px rgba(0,0,0,0.6);";
    document.body.appendChild(t);
  }
  t.textContent = text;
  t.style.display = "block";
  clearTimeout(t._timer);
  t._timer = setTimeout(() => { t.style.display = "none"; }, 3500);
}

function updateWaitScreen(state, me) {
  const title = document.querySelector("#screenLobbyWait h2");
  const text = document.querySelector("#screenLobbyWait p");
  if (state.state === "LOBBY") {
    title.textContent = "¡Estás Conectado!";
    text.textContent = "Esperando que el Host inicie la partida en la pantalla principal...";
    return;
  }
  const last = state.round_history && state.round_history[state.round_history.length - 1];
  const mine = last && last.results ? (last.results[me.pid] || last.results[me.id]) : null;
  const ranking = state.players.slice().sort((a, b) => b.score - a.score);
  const pos = ranking.findIndex(p => p.id === me.id) + 1;
  if (state.state === "GAME_OVER") {
    title.textContent = pos === 1 ? "🏆 ¡HAS GANADO!" : `Partida terminada (puesto ${pos}º)`;
  } else {
    title.textContent = `Resultados de la Ronda ${state.current_round}`;
  }
  const breakdown = mine ? mine.breakdown : "";
  text.textContent = `${breakdown}  Puntos totales: ${me.score} (puesto ${pos}º de ${ranking.length}). Mira la pantalla del Host para el marcador completo.`;
}

function renderClientState(state) {
  const me = state.players.find(p => (state.my_id && p.id === state.my_id) || p.id === myPlayerId || (myUserId && p.user_id && p.user_id === myUserId));

  if (!me) {
    showScreen("screenRegister");
    return;
  }

  myPlayerId = me.id;

  if (state.private_hand && Array.isArray(state.private_hand)) {
    me.hand = state.private_hand;
  }

  if (me.hand && me.hand.length > 0) {
    lastKnownHand = me.hand;
  } else if (!me.hand || me.hand.length === 0) {
    me.hand = lastKnownHand;
  }

  if (state.state === "LOBBY") {
    lastKnownHand = [];
    showScreen("screenLobbyWait");
    updateWaitScreen(state, me);
  } else if (state.state === "BIDDING") {
    showScreen("screenBidding");
    renderBiddingScreen(state, me);
  } else if (state.state === "PLAYING" || state.state === "TRICK_RESULT") {
    showScreen("screenPlaying");
    renderPlayingScreen(state, me);
  } else if (state.state === "ROUND_RESULT" || state.state === "GAME_OVER") {
    showScreen("screenLobbyWait");
    updateWaitScreen(state, me);
  }
}

function showScreen(screenId) {
  ["screenRegister", "screenLobbyWait", "screenBidding", "screenPlaying"].forEach(id => {
    document.getElementById(id).style.display = (id === screenId) ? "block" : "none";
  });
}

function renderBiddingScreen(state, me) {
  document.getElementById("bidRoundNum").textContent = state.current_round;
  document.getElementById("maxBidNum").textContent = state.current_round;

  const biddingContainer = document.getElementById("biddingHandContainer");
  biddingContainer.innerHTML = "";
  const handToRender = (me.hand && me.hand.length > 0) ? me.hand : lastKnownHand;

  if (handToRender && handToRender.length > 0) {
    handToRender.forEach(card => {
      const cardEl = createCardHTMLElement(card, {
        onClick: (c) => openCardDetailModal(c, false)
      });
      biddingContainer.appendChild(cardEl);
    });
  }

  const grid = document.getElementById("bidBtnGrid");
  grid.innerHTML = "";

  const btnConfirm = document.getElementById("btnSubmitBid");

  if (me.bid !== null) {
    btnConfirm.textContent = `Apuesta Confirmada (${me.bid})`;
    btnConfirm.className = "btn btn-gold btn-disabled";
    btnConfirm.onclick = null;

    grid.innerHTML = `<p style="grid-column: 1/-1; text-align: center; color: var(--primary-gold); font-weight: 600;">Esperando a los demás piratas...</p>`;
  } else {
    btnConfirm.textContent = "🔒 Confirmar Apuesta (¡RON, RON, RON!)";
    btnConfirm.className = "btn btn-gold btn-disabled";

    let selectedBid = null;

    for (let b = 0; b <= state.current_round; b++) {
      const btn = document.createElement("button");
      btn.className = "bid-btn";
      btn.textContent = b;
      btn.onclick = () => {
        document.querySelectorAll(".bid-btn").forEach(el => el.classList.remove("selected"));
        btn.classList.add("selected");
        selectedBid = b;
        btnConfirm.classList.remove("btn-disabled");
      };
      grid.appendChild(btn);
    }

    btnConfirm.onclick = () => {
      if (selectedBid !== null && ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({
          type: "SUBMIT_BID",
          payload: { bid: selectedBid }
        }));
      }
    };
  }
}

function renderPlayingScreen(state, me) {
  const isMyTurn = state.current_turn_id === me.id;
  const banner = document.getElementById("turnStatusBanner");

  if (state.state === "TRICK_RESULT") {
    banner.className = "status-banner banner-wait";
    banner.textContent = "Evaluando baza ganadora...";
  } else if (isMyTurn) {
    banner.className = "status-banner banner-my-turn pop-in";
    banner.textContent = "⚡ ¡ES TU TURNO! Elige una carta para jugar";
  } else {
    banner.className = "status-banner banner-wait";
    const currentTurnPlayer = state.players.find(p => p.id === state.current_turn_id);
    banner.textContent = `Esperando a ${currentTurnPlayer ? currentTurnPlayer.name : 'otro pirata'}...`;
  }

  document.getElementById("myBidVal").textContent = me.bid !== null ? me.bid : "-";
  document.getElementById("myWonVal").textContent = me.tricks_won;

  const handContainer = document.getElementById("handContainer");
  handContainer.innerHTML = "";

  const handToRender = (me.hand && me.hand.length > 0) ? me.hand : lastKnownHand;
  if (handToRender && handToRender.length > 0) {
    handToRender.forEach(card => {
      const cardEl = createCardHTMLElement(card, {
        onClick: (c) => selectCardToPlay(c, cardEl, state, me)
      });
      if (isMyTurn && state.state === "PLAYING" && !isCardPlayable(card, handToRender, state.led_suit)) {
        cardEl.style.opacity = "0.38";
        cardEl.style.filter = "grayscale(0.7)";
      }
      handContainer.appendChild(cardEl);
    });
  }

  const sel = document.getElementById("selectedCardName");
  if (sel) sel.textContent = "Toca una carta para ver detalles o jugarla";
  const btnPlayReset = document.getElementById("btnPlayCard");
  btnPlayReset.className = "btn btn-gold btn-disabled";
  btnPlayReset.onclick = null;
}

function isCardPlayable(card, hand, ledSuit) {
  if (!ledSuit) return true;
  if (String(card.type).toUpperCase() !== "SUIT" && String(card.type).toUpperCase() !== "NUMBER") return true;
  if (card.suit === ledSuit) return true;
  const hasLed = (hand || []).some(c => (String(c.type).toUpperCase() === "SUIT" || String(c.type).toUpperCase() === "NUMBER") && c.suit === ledSuit);
  return !hasLed;
}

function selectCardToPlay(card, cardEl, state, me) {
  selectedCard = card;
  document.querySelectorAll(".card-item").forEach(el => el.classList.remove("selected-card"));
  cardEl.classList.add("selected-card");

  document.getElementById("selectedCardName").textContent = `Seleccionada: ${card.name}`;
  document.getElementById("tigressChoiceBox").style.display = "none";

  const isMyTurn = state.current_turn_id === me.id && state.state === "PLAYING";
  const hand = me.hand || [];
  const playable = isMyTurn && isCardPlayable(card, hand, state.led_suit);

  const btnPlay = document.getElementById("btnPlayCard");
  if (playable) {
    btnPlay.className = "btn btn-gold pop-in";
    btnPlay.onclick = () => openCardDetailModal(card, true, null);
  } else {
    btnPlay.className = "btn btn-gold btn-disabled";
    btnPlay.onclick = null;
  }

  openCardDetailModal(card, playable, null, isMyTurn && !playable ? "No puedes jugar esta carta: debes asistir al palo de arrastre." : null);
}

function highlightTigressBtn(choice) {
  const btnE = document.getElementById("btnTigressEscape");
  const btnP = document.getElementById("btnTigressPirate");
  if (choice === "escape") {
    btnE.style.border = "2px solid var(--primary-gold)";
    btnP.style.border = "1px solid rgba(255,255,255,0.2)";
  } else {
    btnP.style.border = "2px solid var(--primary-gold)";
    btnE.style.border = "1px solid rgba(255,255,255,0.2)";
  }
}

function playCardAction(cardId, tigressChoice) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({
      type: "PLAY_CARD",
      payload: {
        card_id: cardId,
        choice: tigressChoice
      }
    }));
    closeCardDetailModal();
  }
}

function openCardDetailModal(card, canPlayNow = false, tigressChoice = null, warning = null) {
  const modal = document.getElementById("modalCardDetail");
  if (!modal) return;
  document.getElementById("modalCardTitle").textContent = card.name || "Carta";
  document.getElementById("modalCardDesc").textContent = getCardDescription(card.type, card.suit) + (warning ? "\n\n⚠️ " + warning : "");
  document.getElementById("modalCardDesc").style.whiteSpace = "pre-line";

  const visualBox = document.getElementById("modalCardVisual");
  visualBox.innerHTML = "";
  visualBox.appendChild(createCardHTMLElement(card));

  const modalTigressBox = document.getElementById("modalTigressChoiceBox");
  const normType = String(card.type || "").toUpperCase();
  let currentChoice = tigressChoice;

  if (normType === "TIGRESS" && canPlayNow) {
    if (modalTigressBox) {
      modalTigressBox.style.display = "flex";
      const btnME = document.getElementById("btnModalTigressEscape");
      const btnMP = document.getElementById("btnModalTigressPirate");

      const updateModalTigressUI = () => {
        if (currentChoice === "escape") {
          btnME.style.border = "2px solid var(--primary-gold)";
          btnMP.style.border = "1px solid rgba(255,255,255,0.2)";
          highlightTigressBtn("escape");
        } else if (currentChoice === "pirate") {
          btnMP.style.border = "2px solid var(--primary-gold)";
          btnME.style.border = "1px solid rgba(255,255,255,0.2)";
          highlightTigressBtn("pirate");
        }
      };

      btnME.onclick = () => { currentChoice = "escape"; updateModalTigressUI(); };
      btnMP.onclick = () => { currentChoice = "pirate"; updateModalTigressUI(); };
      updateModalTigressUI();
    }
  } else if (modalTigressBox) {
    modalTigressBox.style.display = "none";
  }

  const btnPlayModal = document.getElementById("btnModalPlay");
  if (canPlayNow) {
    btnPlayModal.style.display = "block";
    btnPlayModal.onclick = () => {
      if (normType === "TIGRESS" && !currentChoice) {
        alert("Elige si usar la Tigresa como Pirata o como Escape.");
        return;
      }
      playCardAction(card.id, currentChoice);
    };
  } else {
    btnPlayModal.style.display = "none";
  }

  modal.style.display = "flex";
}

function closeCardDetailModal() {
  document.getElementById("modalCardDetail").style.display = "none";
}

window.onload = initClient;
