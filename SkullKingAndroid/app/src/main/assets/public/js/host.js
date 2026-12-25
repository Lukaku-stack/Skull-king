let ws;
let currentGameState = null;
let isHostConnecting = false;

const HOST_PORT = window.location.port || "3000";

async function fetchInfoOnLoad() {
  try {
    const res = await fetch('/api/info');
    if (res.ok) {
      const data = await res.json();
      document.getElementById("ipDisplay").textContent = `IP Local: http://${data.local_ip}:${HOST_PORT}`;
      document.getElementById("qrImage").src = data.qr_code;
      document.getElementById("clientUrlText").textContent = data.client_url;
    } else {
      fallbackOfflineInfo();
    }
  } catch (e) {
    fallbackOfflineInfo();
  }
}

function fallbackOfflineInfo() {
  const host = window.location.hostname && window.location.hostname !== "" && window.location.hostname !== "localhost" ? window.location.hostname : "192.168.68.135";
  const clientUrl = `http://${host}:3000/client.html`;
  document.getElementById("ipDisplay").textContent = `IP Local: http://${host}:3000`;
  document.getElementById("clientUrlText").textContent = clientUrl;
  document.getElementById("qrImage").src = `https://api.qrserver.com/v1/create-qr-code/?size=250x250&data=${encodeURIComponent(clientUrl)}`;
}

function initHost() {
  fetchInfoOnLoad();

  if (!isHostConnecting && (!ws || ws.readyState !== WebSocket.OPEN)) {
    startHostWsConnection();
  }
}

function startHostWsConnection() {
  isHostConnecting = true;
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

  tryNextHostWsUrl(urlsToTry, 0, hostname);
}

function tryNextHostWsUrl(urls, index, hostname) {
  if (index >= urls.length) {
    console.error("No se pudo conectar a ningún WebSocket Host. Reintentando en 3s...");
    isHostConnecting = false;
    setTimeout(startHostWsConnection, 3000);
    return;
  }

  const targetUrl = urls[index];
  console.log("Probando conexión Host WebSocket a:", targetUrl);

  try {
    const tempWs = new WebSocket(targetUrl);
    let connected = false;

    tempWs.onopen = () => {
      connected = true;
      ws = tempWs;
      isHostConnecting = false;
      console.log("¡WebSocket Host conectado con éxito a:", targetUrl);
      ws.send(JSON.stringify({ type: "REGISTER_HOST" }));

      ws.onmessage = handleHostWsMessage;
      ws.onclose = () => {
        console.log("Conexión Host WebSocket cerrada. Reintentando...");
        setTimeout(startHostWsConnection, 2500);
      };
    };

    tempWs.onerror = () => {
      if (!connected) {
        try { tempWs.close(); } catch (e) {}
        tryNextHostWsUrl(urls, index + 1, hostname);
      }
    };
  } catch (e) {
    tryNextHostWsUrl(urls, index + 1, hostname);
  }
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

function sendKick(playerId, name) {
  if (!confirm(`¿Echar a ${name} de la partida?`)) return;
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "KICK_PLAYER", payload: { player_id: playerId } }));
  }
}

function showHostToast(text) {
  let t = document.getElementById("hostToast");
  if (!t) {
    t = document.createElement("div");
    t.id = "hostToast";
    t.style.cssText = "position:fixed;left:50%;bottom:24px;transform:translateX(-50%);max-width:80%;background:rgba(15,23,42,0.96);border:1px solid var(--primary-gold);color:#fff;padding:14px 22px;border-radius:12px;z-index:2000;font-weight:600;text-align:center;box-shadow:0 6px 24px rgba(0,0,0,0.6);";
    document.body.appendChild(t);
  }
  t.textContent = text;
  t.style.display = "block";
  clearTimeout(t._timer);
  t._timer = setTimeout(() => { t.style.display = "none"; }, 4000);
}

function handleHostWsMessage(event) {
  try {
    const msg = JSON.parse(event.data);
    if (msg.type === "STATE_UPDATE") {
      currentGameState = msg.data;
      renderHostState(msg.data);
    } else if (msg.type === "YO_HO_HO_REVEAL") {
      triggerYoHoHoAnimation();
    } else if (msg.type === "ERROR" || msg.type === "NOTICE") {
      showHostToast(msg.message);
    }
  } catch (e) {
    console.error("Error procesando mensaje Host WS:", e);
  }
}

function renderHostState(state) {
  if (state.local_ip && state.qr_code) {
    document.getElementById("ipDisplay").textContent = `IP Local: http://${state.local_ip}:${HOST_PORT}`;
    document.getElementById("qrImage").src = state.qr_code;
    document.getElementById("clientUrlText").textContent = state.client_url;
  }

  const viewLobby = document.getElementById("viewLobby");
  const viewGameBoard = document.getElementById("viewGameBoard");
  const viewRoundResult = document.getElementById("viewRoundResult");
  const roundBadge = document.getElementById("roundBadge");

  if (state.state === "LOBBY") {
    viewLobby.style.display = "grid";
    viewGameBoard.style.display = "none";
    viewRoundResult.style.display = "none";
    roundBadge.style.display = "none";

    renderLobby(state);
  } else if (state.state === "BIDDING" || state.state === "PLAYING" || state.state === "TRICK_RESULT") {
    viewLobby.style.display = "none";
    viewGameBoard.style.display = "block";
    viewRoundResult.style.display = "none";
    roundBadge.style.display = "block";

    document.getElementById("currentRoundNum").textContent = state.current_round;
    document.getElementById("maxRoundsNum").textContent = state.max_rounds;

    renderGameBoard(state);
  } else if (state.state === "ROUND_RESULT" || state.state === "GAME_OVER") {
    viewLobby.style.display = "none";
    viewGameBoard.style.display = "none";
    viewRoundResult.style.display = "block";
    roundBadge.style.display = "block";

    renderRoundResults(state);
  }
}

function renderLobby(state) {
  document.getElementById("playerCount").textContent = state.players.length;
  const grid = document.getElementById("lobbyPlayerGrid");
  grid.innerHTML = "";

  state.players.forEach(p => {
    const card = document.createElement("div");
    card.className = "player-card";
    card.innerHTML = `
      <div class="player-avatar">${escapeHtml(p.avatar)}</div>
      <div style="font-weight: 600;">${escapeHtml(p.name)}</div>
      ${p.is_host ? '<span style="font-size: 0.75rem; color: var(--primary-gold);">[Mesa Host]</span>' : 
        `<button class="btn btn-secondary btn-kick" style="font-size: 0.75rem; padding: 4px 8px; margin-top: 6px; background: rgba(220, 38, 38, 0.3); border-color: var(--accent-red); color: #f87171;">🚫 Echar</button>`}
    `;

    const kickBtn = card.querySelector(".btn-kick");
    if (kickBtn) {
      kickBtn.onclick = (e) => {
        e.stopPropagation();
        sendKick(p.id, p.name);
      };
    }

    grid.appendChild(card);
  });
}

function renderGameBoard(state) {
  const phaseTitle = document.getElementById("phaseTitle");
  if (state.state === "BIDDING") {
    phaseTitle.textContent = "FASE DE APUESTAS (¡RON, RON, RON!)";
  } else {
    phaseTitle.textContent = `RONDA ${state.current_round} - JUGANDO BAZAS`;
  }

  const ledBadge = document.getElementById("ledSuitBadge");
  if (state.led_suit) {
    ledBadge.style.display = "block";
    document.getElementById("ledSuitName").textContent = getSuitName(state.led_suit);
  } else {
    ledBadge.style.display = "none";
  }

  const grid = document.getElementById("boardPlayerGrid");
  grid.innerHTML = "";

  state.players.forEach(p => {
    const isCurrentTurn = p.id === state.current_turn_id;
    const card = document.createElement("div");
    card.className = `player-card ${isCurrentTurn ? 'active-turn glow-active' : ''}`;

    let bidStatus = "";
    if (state.state === "BIDDING") {
      bidStatus = p.bid !== null ? "¡Apuesta lista! 🔒" : "Pensando apuesta...";
    } else {
      bidStatus = `Apuesta ${p.bid !== null ? p.bid : '-'} · Bazas ${p.tricks_won}`;
    }

    card.innerHTML = `
      <div class="player-avatar">${escapeHtml(p.avatar)}</div>
      <div style="font-weight: 700;">${escapeHtml(p.name)}${p.connected === false ? ' 🔌' : ''}</div>
      <div style="font-size: 0.85rem; color: var(--primary-gold); white-space: nowrap;">${bidStatus}</div>
      <div style="font-size: 0.75rem; color: var(--text-muted); white-space: nowrap;">Pts ${p.score} · 🃏 ${p.cards_left ?? p.hand_count ?? '-'}</div>
      ${p.connected === false ? '<div style="font-size: 0.75rem; color: #f87171; margin-top: 4px;">Desconectado: la partida espera a que vuelva</div>' : ''}
      <button class="btn btn-secondary btn-kick-game" style="font-size: 0.7rem; padding: 3px 8px; margin-top: 6px; background: rgba(220, 38, 38, 0.25); border-color: var(--accent-red); color: #f87171;">🚫 Echar</button>
    `;
    card.querySelector(".btn-kick-game").onclick = (e) => { e.stopPropagation(); sendKick(p.id, p.name); };
    grid.appendChild(card);
  });

  const trickContainer = document.getElementById("trickContainer");
  trickContainer.innerHTML = "";

  if (state.current_trick && state.current_trick.length > 0) {
    state.current_trick.forEach(item => {
      const wrapper = document.createElement("div");
      wrapper.className = "played-item pop-in";

      const cardEl = createCardHTMLElement(item.card);
      const lastRes = state.state === "TRICK_RESULT" ? state.last_trick_result : null;
      if (lastRes && item.player_id === lastRes.winner_id) {
        cardEl.style.boxShadow = "0 0 25px var(--accent-cyan)";
        cardEl.style.borderColor = "var(--accent-cyan)";
      }
      const label = document.createElement("div");
      label.style.fontWeight = "600";
      label.style.color = "var(--primary-gold)";
      label.textContent = item.player_name;

      wrapper.appendChild(cardEl);
      wrapper.appendChild(label);
      trickContainer.appendChild(wrapper);
    });
    if (state.state === "TRICK_RESULT" && state.last_trick_result) {
      const res0 = state.last_trick_result;
      const banner0 = document.createElement("div");
      banner0.style.cssText = "width:100%;text-align:center;margin-top:10px;font-weight:700;color:var(--accent-cyan);font-size:1.1rem;";
      banner0.textContent = `🏆 ${res0.winner_name}: ${res0.reason}`;
      trickContainer.appendChild(banner0);
    }
  } else if (state.state === "TRICK_RESULT" && state.last_trick_result) {
    state.last_trick_result.trick.forEach(item => {
      const wrapper = document.createElement("div");
      wrapper.className = "played-item";

      const cardEl = createCardHTMLElement(item.card);
      if (item.player_id === state.last_trick_result.winner_id) {
        cardEl.style.boxShadow = "0 0 25px var(--accent-cyan)";
        cardEl.style.borderColor = "var(--accent-cyan)";
      }

      const label = document.createElement("div");
      label.style.fontWeight = "600";
      label.textContent = item.player_name;

      wrapper.appendChild(cardEl);
      wrapper.appendChild(label);
      trickContainer.appendChild(wrapper);
    });
    const res = state.last_trick_result;
    const banner = document.createElement("div");
    banner.style.cssText = "width:100%;text-align:center;margin-top:10px;font-weight:700;color:var(--accent-cyan);";
    banner.textContent = `🏆 ${res.winner_name}: ${res.reason}`;
    trickContainer.appendChild(banner);
  } else {
    trickContainer.innerHTML = '<p style="color: var(--text-muted);">Esperando que los jugadores tiren sus cartas...</p>';
  }
}

function renderRoundResults(state) {
  document.getElementById("resRoundNum").textContent = state.current_round;
  const tbody = document.getElementById("scoreTableBody");
  tbody.innerHTML = "";

  const lastHistory = state.round_history[state.round_history.length - 1];
  if (!lastHistory) return;

  const rows = state.players.slice();
  if (state.state === "GAME_OVER") rows.sort((a, b) => b.score - a.score);

  rows.forEach((p, idx) => {
    const res = lastHistory.results[p.pid] || lastHistory.results[p.id] || { bid: "-", tricks_won: "-", points: 0, breakdown: "" };
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td style="font-weight: 700;">${state.state === "GAME_OVER" ? ["🥇", "🥈", "🥉"][idx] || (idx + 1) + "º" : ""} ${escapeHtml(p.avatar)} ${escapeHtml(p.name)}</td>
      <td>${res.bid}</td>
      <td>${res.tricks_won}</td>
      <td style="color: ${res.points >= 0 ? '#10b981' : '#ef4444'}; font-weight: 700;" title="${escapeHtml(res.breakdown || '')}">
        ${res.points >= 0 ? '+' : ''}${res.points}
        <div style="font-size: 0.7rem; font-weight: 400; color: var(--text-muted);">${escapeHtml(res.breakdown || '')}</div>
      </td>
      <td style="font-weight: 900; color: var(--primary-gold);">${p.score}</td>
    `;
    tbody.appendChild(tr);
  });

  const btnNext = document.getElementById("btnNextRound");
  if (state.state === "GAME_OVER") {
    btnNext.textContent = "🏆 Partida Finalizada (Volver a la Sala)";
    btnNext.onclick = () => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "RESTART_GAME" }));
      }
    };
  } else {
    btnNext.textContent = "➡️ Comenzar Siguiente Ronda";
    btnNext.onclick = () => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "NEXT_ROUND" }));
      }
    };
  }
}

function triggerYoHoHoAnimation() {
  const overlay = document.getElementById("overlayYoHoHo");
  const text = document.getElementById("yoHoHoText");
  overlay.style.display = "flex";

  let count = 3;
  text.textContent = "¡RON...!";

  const interval = setInterval(() => {
    count--;
    if (count === 2) {
      text.textContent = "¡...RON...!";
    } else if (count === 1) {
      text.textContent = "¡...RON! 🍹🏴‍☠️";
    } else {
      clearInterval(interval);
      setTimeout(() => {
        overlay.style.display = "none";
      }, 800);
    }
  }, 700);
}

function getSuitName(suit) {
  if (suit === "yellow") return "Sol Dorado (Amarillo ☀️)";
  if (suit === "red") return "Loro Pirata (Rojo 🦜)";
  if (suit === "blue") return "Cofre del Tesoro (Azul 💎)";
  if (suit === "black") return "Bandera Negra (Triunfo ☠️)";
  return suit;
}

document.getElementById("btnStartGame").addEventListener("click", () => {
  const expansions = document.getElementById("chkExpansions") ? document.getElementById("chkExpansions").checked : true;
  const bonus14s = document.getElementById("chkBonus14s") ? document.getElementById("chkBonus14s").checked : true;
  const pirateAbilities = document.getElementById("chkPirateAbilities") ? document.getElementById("chkPirateAbilities").checked : true;
  const maxRoundsInput = document.getElementById("numMaxRounds");
  const rounds = parseInt(maxRoundsInput ? maxRoundsInput.value : 10) || 10;

  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({
      type: "START_GAME",
      payload: {
        include_expansions: expansions,
        bonus_14s: bonus14s,
        pirate_abilities: pirateAbilities,
        host_is_player: false,
        max_rounds: rounds
      }
    }));
  }
});

document.getElementById("btnCancelGame").addEventListener("click", () => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "CANCEL_GAME" }));
  }
});

window.onload = initHost;
