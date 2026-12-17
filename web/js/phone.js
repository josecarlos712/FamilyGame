// Phone controller: profile, lobby (host settings), choosing, answering, results.
import { connect } from "./net.js";
import {
  h, fill, fmt, avatar, nameTag, secondsLeft, freezeClock, loadType, snap, modeText,
  OPTION_COLORS, OPTION_LETTERS,
} from "./ui.js";
import { choiceStage, choiceOf, MECHANICS } from "./choice.js";

const app = document.getElementById("app");
const toastBox = document.getElementById("toast");
// ?movil=N (used by /espejo) gives each phone frame on the same PC its own identity
const slot = (new URLSearchParams(location.search).get("movil") || "").replace(/[^0-9a-z]/gi, "").slice(0, 8);
const PREFIX = slot ? `fg.${slot}.` : "fg.";
const store = {
  get(k, d = null) { try { const v = localStorage.getItem(PREFIX + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem(PREFIX + k, JSON.stringify(v)); } catch { /* storage full or blocked */ } },
  del(k) { try { localStorage.removeItem(PREFIX + k); } catch { /* ignore */ } },
};

let info = { icons: [], types: {} };
let state = null;
let myId = null;
let editing = false;
let notice = "";
let gate = null; // screens shown before the profile: claim a seat, kicked, opened in another tab
let showFilters = false;
let showPlayers = false; // the players panel is open
let screen = null;
let screenKey = "";

const net = connect("/ws/phone", {
  onStatus(ok) {
    document.getElementById("offline").hidden = ok;
    if (ok) net.send({ t: "hello", token: store.get("token") });
  },
  onMessage(msg) {
    if (msg.t === "welcome") {
      info = msg;
      myId = msg.id;
      if (msg.id) gate = null;
      else if (msg.kicked) gate = { kind: "kicked" }; // keep the token: the host may readmit
      else {
        if (store.get("token")) store.del("token");
        // someone who left from this same phone/address may take their seat back
        gate = msg.claimable?.length ? { kind: "claim", list: msg.claimable } : null;
      }
    } else if (msg.t === "joined") {
      myId = msg.id;
      store.set("token", msg.token);
      editing = false;
      gate = null;
    } else if (msg.t === "state") {
      state = msg.state;
      if (state.me) { myId = state.me.id; gate = null; }
      render();
    } else if (msg.t === "music") {
      musicCard.setData(msg);
    } else if (msg.t === "reviewSaved") {
      toast("Pregunta apartada para revisión");
    } else if (msg.t === "error") {
      toast(msg.msg);
    } else if (msg.t === "kicked") {
      myId = null;
      gate = { kind: "kicked" };
      render(true);
    } else if (msg.t === "replaced") { // the same player opened the game in another tab
      myId = null;
      gate = { kind: "replaced" };
      render(true);
    } else if (msg.t === "left") {
      store.del("token");
      myId = null;
      notice = "Has salido de la partida. Si vuelves desde este móvil, podrás retomar tus puntos.";
      render(true);
    }
  },
});

function toast(text) {
  const t = h("div.toast-msg", text);
  toastBox.append(t);
  setTimeout(() => t.remove(), 3500);
}

const playerById = (id) => state?.players.find((p) => p.id === id);
const catById = (id) => state?.categories.find((c) => c.id === id);

// ----- countdown loop --------------------------------------------------------------------
const timers = new Set();
(function loop() {
  for (const t of timers) {
    const mark = state.phase === "answering" && state.question?.unlimited ? "∞"
      : state.phase === "reading" && state.question?.speaking ? "…" : "";
    if (mark) {
      document.querySelectorAll("[data-timenum]").forEach(n => n.textContent = mark);
      document.querySelectorAll("[data-timebar] > i").forEach(i => i.style.transform = "scaleX(1)");
      continue;
    }
    const [start, end] = t();
    const left = secondsLeft(end);
    const frac = Math.max(0, Math.min(1, left / Math.max(0.1, end - start)));
    document.querySelectorAll("[data-timebar] > i").forEach((i) => i.style.transform = `scaleX(${frac})`);
    document.querySelectorAll("[data-timebar]").forEach((b) => b.classList.toggle("is-low", left < 4));
    document.querySelectorAll("[data-timenum]").forEach((n) => n.textContent = Math.ceil(left));
  }
  requestAnimationFrame(loop);
})();
function setTimer(fn) { timers.clear(); if (fn) timers.add(fn); }

// ----- routing ---------------------------------------------------------------------------
function keyFor() {
  if (!state) return "loading";
  if (gate && (!state.me || ["replaced", "kicked"].includes(gate.kind))) return "gate:" + gate.kind;
  if (!state.me || editing) return "profile";
  const s = state;
  if (["reading", "answering", "reveal"].includes(s.phase) && s.question) return `q:${s.question.key}:${s.question.number}:${s.question.tiebreak}:${s.question.stage}`;
  return s.phase;
}

function render(force = false) {
  if (state?.settings) {
    document.documentElement.dataset.size = state.settings.textSize;
    document.documentElement.dataset.motion = state.settings.motion;
  }
  const key = keyFor();
  if (force || key !== screenKey) {
    screen?.destroy?.();
    screenKey = key;
    setTimer(null);
    const make = key.startsWith("q:") ? questionScreen : key.startsWith("gate:") ? gateScreen : {
      loading: () => ({ el: h("div.center-msg", "Conectando…"), update() {} }),
      profile: profileScreen, lobby: lobbyScreen, picking: pickingScreen, choosing: choosingScreen,
      briefing: briefingScreen, interlude: interludeScreen, tiebreak: tiebreakScreen, finished: finishedScreen,
    }[key];
    screen = make();
    fill(app, screen.el);
    window.scrollTo(0, 0);
  }
  screen.update?.(state);
  freezeClock(state?.paused ? state.pausedAt : null);
  if (state?.me) updateOverlay(state);
  else { showFilters = false; showPlayers = false; overlay.hidden = true; }
}

// ----- gates: claim a seat, kicked, opened in another tab ------------------------------------------
function gateScreen() {
  const g = gate;
  const again = () => net.send({ t: "hello", token: store.get("token") });
  const newPlayer = () => { gate = null; render(true); };
  let body;
  if (g.kind === "claim") {
    body = [
      h("h1.title", "¿Ya estabas jugando?"),
      h("p.hint.center", "Hemos reconocido este móvil. Si eres uno de estos, recuperas tus puntos y tu sitio:"),
      ...g.list.map((c) => h("button.btn.primary.block", { type: "button", onclick: () => net.send({ t: "claim", player: c.id }) },
        avatar(c, 36), ` Soy ${c.name} · ${fmt(c.points)} pts`)),
      h("button.btn.ghost.block", { type: "button", onclick: newPlayer }, "No, soy nuevo"),
    ];
  } else if (g.kind === "kicked") {
    body = [
      h("h1.title", "Te han sacado de la partida"),
      h("p.hint.center", "Puede que haya sido por un problema técnico. Pide al anfitrión que te readmita y pulsa «Reintentar»: recuperarás tus puntos."),
      h("button.btn.primary.block", { type: "button", onclick: again }, "Reintentar"),
      h("button.btn.ghost.block", { type: "button", onclick: () => { store.del("token"); newPlayer(); } }, "Entrar como jugador nuevo"),
    ];
  } else {
    body = [
      h("h1.title", "Juego abierto en otra pestaña"),
      h("p.hint.center", "Este jugador se ha abierto en otra pestaña o ventana de este móvil, y solo puede estar en una a la vez."),
      h("button.btn.primary.block", { type: "button", onclick: () => { gate = null; again(); } }, "Usar esta pestaña"),
    ];
  }
  return { el: h("div.screen.gate", body), update() {} };
}

// ----- presence: heartbeat + visibility so the match pauses if this phone goes away ------------------
function sendPresence() {
  if (myId) net.sendLive({ t: "ping", visible: !document.hidden });
}
setInterval(sendPresence, 4000);
document.addEventListener("visibilitychange", sendPresence);

// ----- pause overlay (everyone) and players panel -------------------------------------------------------
const overlay = h("div.overlay", { hidden: true });
document.body.append(overlay);

function canResume(s) {
  return s.me?.host || (s.pausedReason === "manual" && s.pausedBy === s.me?.id);
}

// The panel is rebuilt on every state change except the music card, which is kept as it is so the
// search box keeps its text, focus and the list its scroll.
const panelTop = h("div.panel-part");
const panelBottom = h("div.panel-part");
const panelEl = h("div.panel", panelTop, panelBottom);

function filterButton() {
  return h("button.btn.ghost.block", { type: "button", onclick: () => {
    showFilters = true;
    updateOverlay(state);
    overlay.scrollTop = 0;
  } }, "Ritmo, categorías y mecánicas");
}

function reviewButton(s) {
  if (!s.me.host || !s.question) return null;
  const q = s.question;
  const candidates = (q.specialist ? q.parts.map(part => part.category) : [q.category])
    .filter(cat => !s.reviewedCategories?.includes(cat.id));
  if (!candidates.length) return h("p.hint.center", "✓ Apartada para revisión");
  return h("button.btn.ghost.block", { type: "button", onclick: () => {
    const settled = ["reveal", "interlude"].includes(s.phase);
    const category = h("select", candidates.map(cat => h("option", { value: cat.id }, cat.name)));
    const reason = h("select", ["Respuesta incorrecta", "Enunciado ambiguo", "Información desactualizada",
      "Demasiado difícil", "Imagen o sonido", "Fallo de la mecánica", "Otro motivo"].map(text => h("option", text)));
    const note = h("textarea", { rows: 3, maxLength: 190, placeholder: "Detalles opcionales" });
    const dialog = h("dialog.review-dialog", { "aria-label": "Rechazar pregunta" },
      h("h2", "Rechazar pregunta"),
      h("p", settled ? "Se conservarán los puntos ya repartidos." :
        "Se anulará el turno sin puntos y se volverá a elegir." + (q.specialist ? " Solo se apartará la especialidad elegida." : "")),
      h("p.hint", "Quedará fuera del juego hasta que la revises en el editor."),
      h("label", q.specialist ? "Especialidad" : "Categoría", category),
      h("label", "Motivo", reason), h("label", "Nota para el editor", note),
      h("button.btn.danger.block", { type: "button", onclick: () => {
        net.sendLive({ t: "rejectQuestion", category: category.value, readingId: q.readingId, settled,
          reason: [reason.value, note.value.trim()].filter(Boolean).join(" · ") });
        dialog.close();
      } }, "Apartar para revisión"),
      h("button.btn.ghost.block", { type: "button", onclick: () => dialog.close() }, "Cancelar"));
    // Give the host time to explain the problem even during an automatic phase.
    net.sendLive({ t: "reviewPause", readingId: q.readingId });
    dialog.addEventListener("close", () => {
      net.sendLive({ t: "reviewResume", readingId: q.readingId });
      dialog.remove();
    }, { once: true });
    document.body.append(dialog);
    dialog.showModal();
  } }, "Rechazar pregunta");
}

function filters(s, full = true) {
  const send = changes => net.send({ t: "settings", changes });
  const st = s.settings;
  const row = (label, checked, changes, hint = "", disabled = false) =>
    h("label.crow", { class: disabled ? "is-bad" : "" },
      h("input", { type: "checkbox", checked, disabled, onchange: e => {
        e.target.checked = checked;
        send(changes);
      } }), h("span.cname", label, hint && h("small", hint)));
  const setting = (key, label, options) => h("label.access-field", h("span", label),
    h("select", { onchange: event => send({ [key]: event.target.value }) },
      Object.entries(options).map(([value, name]) => h("option", { value, selected: st[key] === value }, name))));
  const count = s.players.filter(p => p.connected).length;
  return [
    h("div.card", h("p.card-title", "Ritmo de la partida"),
      row("Director del concurso", st.director, { director: !st.director },
        "Alterna formatos y dificultad dentro de la categoría elegida. Deja un respiro tras los retos largos."),
      row("Modo familiar", st.family, { family: !st.family },
        "Reglas en la tele, más tiempo y pausas para comentar cada resultado."),
      h("p.hint", full ? "El ritmo se aplica a la siguiente pregunta." : "Desmárcalo para jugar con los tiempos originales.")),
    h("div.card.access-settings", h("p.card-title", "Accesibilidad"),
      setting("answerTime", "Tiempo de respuesta", { default: "Según el ritmo", normal: "Normal", long: "×1,5", double: "×2", unlimited: "Sin límite" }),
      setting("speedBonus", "Premio por rapidez", { normal: "Normal", half: "La mitad", off: "Desactivado" }),
      st.answerTime === "unlimited" && h("p.hint", "Sin límite se desactiva el premio por rapidez."),
      setting("rulesMode", "Mostrar las reglas", { default: "Según el ritmo", always: "Siempre", first: "La primera vez", never: "Nunca" }),
      setting("advance", "Avance de fases", { default: "Según el ritmo", manual: "Manual", auto: "Automático" }),
      setting("narration", "Lectura de Alicia", { none: "Sin lectura", prompt: "Enunciado", options: "Y opciones" }),
      setting("textSize", "Tamaño del texto", { normal: "Normal", large: "Grande", xl: "Extragrande" }),
      setting("motion", "Animaciones", { normal: "Normales", reduced: "Reducidas" })),
    full && h("div.card", h("p.card-title", "Categorías"),
      s.categories.filter(c => !c.special && !c.specialist).map(c => row(c.icon + " " + c.name, c.enabled, { toggleCategory: c.id },
        c.playable ? "" : "Sin preguntas disponibles", !c.playable)),
      s.categories.some(c => !c.special && c.specialist) ? h("p.card-title.sub-title", "Especialistas") : null,
      s.categories.filter(c => !c.special && c.specialist).map(c => row(c.icon + " " + c.name, c.enabled, { toggleCategory: c.id },
        c.playable ? "" : "Sin preguntas disponibles", !c.playable))),
    h("div.card", h("p.card-title", "Tipos de pregunta"),
      (s.questionTypes || []).map(t => row(t.name, !st.disabledTypes.includes(t.id),
        { toggleType: t.id }, t.minimum > count ? "Se necesitan " + t.minimum + " jugadores" : ""))),
    full && h("div.card", h("p.card-title", "Cómo se elige la categoría"),
      Object.entries(MECHANICS).map(([id, m]) => row(m.icon + " " + m.name,
        st.mechanics.includes(id), { toggleMechanic: id }))),
  ];
}

function updateOverlay(s) {
  if (!s.me.host) showFilters = false;
  if (showFilters) {
    overlay.hidden = false;
    const cancellable = ["briefing", "reading", "answering"].includes(s.phase);
    const scroll = overlay.scrollTop;
    fill(overlay, h("div.panel",
      h("div.panel-head", h("h1.title", "Ajustes"),
        h("button.btn.primary", { type: "button", onclick: () => {
          showFilters = showPlayers = false;
          updateOverlay(state);
        } }, "Volver")),
      cancellable && h("div.card", h("p.card-title", s.question.title),
        h("p.hint", "Los cambios respetan la pregunta en curso. Si falla, puedes repetir el turno sin puntuar."),
        h("button.btn.danger.block", { type: "button", onclick: () => {
          if (confirm("¿Anular esta pregunta sin dar puntos?")) {
            showFilters = showPlayers = false;
            net.send({ t: "cancelQuestion" });
          }
        } }, "Anular pregunta")),
      filters(s)));
    overlay.scrollTop = scroll;
    return;
  }
  const panel = showPlayers && s.me;
  const paused = !!(s.paused && s.me);
  overlay.hidden = !(panel || paused);
  if (panel) {
    const [top, bottom] = playersPanel(s);
    fill(panelTop, top);
    fill(panelBottom, bottom);
    if (s.me.host) {
      if (musicCard.el.parentNode !== panelEl) panelEl.insertBefore(musicCard.el, panelBottom);
      musicCard.update(s);
    } else musicCard.el.remove();
    if (panelEl.parentNode !== overlay) fill(overlay, panelEl);
    return;
  }
  if (!paused) { fill(overlay); return; }
  const by = s.players.find((p) => p.id === s.pausedBy);
  const afk = s.afk.map((id) => s.players.find((p) => p.id === id)?.name).filter(Boolean);
  fill(overlay, h("div.pause-card",
    h("p.pause-icon", "⏸"),
    h("h1.title", "Partida en pausa"),
    h("p.hint.center", s.pausedReason === "noQuestions"
      ? "No hay preguntas compatibles con los jugadores conectados. Esperad a que vuelva alguien o pedid al anfitrión que cambie los filtros."
      : s.pausedReason === "afk"
      ? `${afk.length ? afk.join(", ") : "Alguien"} no responde (móvil bloqueado, pestaña oculta o sin conexión).`
      : `${by ? by.name : "Alguien"} ha pausado la partida.`),
    s.me.host && filterButton(),
    canResume(s)
      ? h("button.btn.primary.block", { type: "button", onclick: () => net.send({ t: "unpause" }) }, "▶ Reanudar")
      : h("p.waiting", s.pausedReason === "manual" ? "Esperando a quien la pausó o al anfitrión…" : "Esperando al anfitrión…"),
    h("button.btn.ghost.block", { type: "button", onclick: () => { showPlayers = true; updateOverlay(state); } }, "👥 Jugadores")));
}

function playersPanel(s) {
  const me = s.me;
  const inMatch = !["lobby", "finished"].includes(s.phase);
  const send = (t, extra = {}) => net.send({ t, ...extra });
  const rows = s.players.map((p) => h("div.prow", avatar(p, 40), nameTag(p),
    p.host ? h("span.tag", "👑") : null,
    !p.connected ? h("span.tag.off", "desconectado") : null,
    s.afk.includes(p.id) && p.connected ? h("span.tag.off", "ausente") : null,
    inMatch ? h("small.muted", `${fmt(p.points)} pts`) : null,
    me.host && p.id !== me.id ? h("span.prow-actions",
      p.connected ? h("button.btn.ghost.mini", { type: "button", title: "Dar el mando", onclick: () => {
        if (confirm(`¿Dar el mando de anfitrión a ${p.name}?`)) send("host", { player: p.id });
      } }, "Mando") : null,
      h("button.btn.danger.mini", { type: "button", onclick: () => {
        if (confirm(`¿Sacar a ${p.name} de la partida? Podrás readmitirlo después.`)) send("kick", { player: p.id });
      } }, "Echar")) : null));
  const awayRow = (a) => {
    const sel = h("select", s.players.filter((p) => p.id !== me.id).map((p) => h("option", { value: p.id }, p.name)));
    return h("div.away-row",
      h("div.prow", avatar(a, 40), h("span", a.name),
        h("small.muted", `${fmt(a.points)} pts · ${a.reason === "kicked" ? "echado" : "salió"}`),
        h("span.prow-actions",
          h("button.btn.ghost.mini", { type: "button", onclick: () => send("readmit", { player: a.id }) }, "Readmitir"),
          h("button.btn.danger.mini", { type: "button", onclick: () => {
            if (confirm(`¿Liberar la plaza de ${a.name}? Pierde sus puntos.`)) send("forget", { player: a.id });
          } }, "Liberar"))),
      inMatch && s.players.length > 1 ? h("div.assign",
        h("small.muted", "¿Es alguien que acaba de entrar con otro móvil?"),
        h("span", sel, h("button.btn.ghost.mini", { type: "button", onclick: () => send("assign", { new: sel.value, player: a.id }) }, "Es él"))) : null);
  };
  const away = s.away?.length && me.host ? h("div.card",
    h("p.card-title", "Fuera de la partida"),
    h("p.hint", "Conservan sus puntos y su plaza. Quien se fue por su cuenta vuelve solo desde su móvil."),
    s.away.map(awayRow)) : null;
  const st = s.settings;
  const late = me.host ? h("div.card",
    h("p.card-title", "Quien entre con la partida empezada"),
    h("div.seg",
      ...[["zero", "0 puntos"], ["average", "La media"], ["fixed", "Fijo"]].map(([mode, label]) =>
        h("button.seg-btn", { type: "button", class: st.lateJoin === mode ? "is-on" : "", onclick: () => send("settings", { changes: { lateJoin: mode } }) }, label))),
    st.lateJoin === "fixed" ? stepper("Puntos de inicio", st.latePoints, 0, 5000, 50, (v) => send("settings", { changes: { latePoints: v } })) : null) : null;
  const top = [
    h("div.panel-head", h("h1.title", "Jugadores"),
      h("button.btn.ghost.mini", { type: "button", onclick: () => { showPlayers = false; updateOverlay(state); } }, "✕ Cerrar")),
    me.host && filterButton(),
    h("div.card", h("div.plist", rows)),
  ];
  const bottom = [away, late,
    h("button.btn.danger.block", { type: "button", onclick: () => {
      if (confirm(inMatch ? "¿Salir de la partida? Si vuelves desde este móvil, recuperarás tus puntos." : "¿Salir de la partida?")) {
        showPlayers = false;
        send("leave");
      }
    } }, "Salir de la partida")];
  return [top, bottom];
}

// ----- music (host only, inside the players panel) ------------------------------------------------
// The songs come from the server ({t:"music"}) when the panel opens and after a favourite changes.
// Tapping a song plays it on the TV; tapping the one playing pauses or resumes it.
const fold = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

const musicCard = (() => {
  let data = null; // { tracks: [{id, name, folder}], favorites: [id] }
  let asked = false;
  let current = { track: "", music: true, volume: 100 };
  const search = h("input.music-search", {
    type: "search", placeholder: "Buscar canción…", autocomplete: "off", "aria-label": "Buscar canción",
    oninput: () => drawList(),
  });
  const nowPlaying = h("div.music-now");
  // volume of the music only (the master volume is in the lobby): sent while dragging, at most every 120 ms
  let lastSent = 0;
  let timer = 0;
  const sendVolume = (value) => { lastSent = Date.now(); net.send({ t: "settings", changes: { musicVolume: value } }); };
  const volLabel = h("output.music-vol-value", "100%");
  const volume = h("input.music-vol", {
    type: "range", min: 0, max: 100, step: 5, value: 100, "aria-label": "Volumen de la música",
    oninput: () => {
      const v = Number(volume.value);
      volLabel.textContent = `${v}%`;
      clearTimeout(timer);
      if (Date.now() - lastSent > 120) sendVolume(v);
      else timer = setTimeout(() => sendVolume(v), 120); // the last position always arrives
    },
  });
  const volRow = h("label.music-volrow", h("span.music-vol-icon", { "aria-hidden": "true" }, "🔈"), volume, volLabel);
  const list = h("div.music-list", { role: "list" });
  const count = h("small.muted");
  const refresh = h("button.btn.ghost.mini", { type: "button", title: "Volver a leer la carpeta musica/", onclick: () => net.send({ t: "music" }) }, "↻");
  const el = h("div.card.music-card",
    h("div.music-head", h("p.card-title", "Música de la tele"), refresh),
    nowPlaying, volRow, search, list, count);

  const setMusic = (changes) => net.send({ t: "settings", changes });
  const nameOf = (id) => data?.tracks.find((t) => t.id === id)?.name || (id ? id.split("/").pop() : "Melodía tranquila (de serie)");

  function drawNow() {
    const playing = current.music;
    fill(nowPlaying,
      h("span.music-note", { "aria-hidden": "true" }, playing ? "♪" : "⏸"),
      h("span.music-title", nameOf(current.track)),
      h("button.btn.mini", { type: "button", class: playing ? "ghost" : "primary", onclick: () => setMusic({ music: !playing }) },
        playing ? "⏸ Parar" : "▶ Reanudar"));
  }

  function drawList() {
    if (!data) { fill(list, h("p.hint", "Cargando canciones…")); fill(count); return; }
    const favs = new Set(data.favorites);
    const q = fold(search.value.trim());
    const rows = data.tracks
      .filter((t) => !q || fold(`${t.name} ${t.folder}`).includes(q))
      .sort((a, b) => (favs.has(b.id) - favs.has(a.id)) || (!a.id ? -1 : !b.id ? 1 : 0));
    fill(list, rows.length ? rows.map((t) => {
      const on = t.id === current.track;
      const fav = favs.has(t.id);
      return h("div.music-row", { role: "listitem", class: on ? "is-on" : "" },
        h("button.music-pick", {
          type: "button", "aria-pressed": on ? "true" : "false",
          onclick: () => setMusic(on ? { music: !current.music } : { track: t.id, music: true }),
        },
        h("span.music-icon", { "aria-hidden": "true" }, on ? (current.music ? "♪" : "⏸") : "▶"),
        h("span.music-name", t.name, t.folder ? h("small", t.folder) : null)),
        h("button.music-fav", {
          type: "button", class: fav ? "is-fav" : "", "aria-pressed": fav ? "true" : "false",
          "aria-label": fav ? `Quitar ${t.name} de favoritas` : `Marcar ${t.name} como favorita`,
          onclick: () => net.send({ t: "musicFav", track: t.id }),
        }, fav ? "★" : "☆"));
    }) : h("p.hint", "Ninguna canción coincide con la búsqueda."));
    const files = data.tracks.length - 1;
    fill(count, files ? `${files} canciones en la carpeta musica/` : "Mete MP3 u OGG en la carpeta musica/ del juego y pulsa ↻.");
  }

  return {
    el,
    setData(msg) { data = { tracks: msg.tracks || [], favorites: msg.favorites || [] }; drawNow(); drawList(); },
    update(s) {
      const next = { track: s.settings.track || "", music: !!s.settings.music, volume: s.settings.musicVolume ?? 100 };
      if (document.activeElement !== volume && next.volume !== current.volume) { // not while it is being dragged
        volume.value = next.volume;
        volLabel.textContent = `${next.volume}%`;
      }
      const changed = next.track !== current.track || next.music !== current.music;
      current = next;
      if (!asked) { asked = true; net.send({ t: "music" }); }
      if (changed || !nowPlaying.firstChild) { drawNow(); drawList(); }
    },
    reset() { asked = false; }, // ask again next time (new songs may have been added)
  };
})();

// ----- header ------------------------------------------------------------------------------
// My personal categories as tiny chips (⭐ star, 🎓 speciality, 👎 worst)
function pickChips(p) {
  const chips = [["⭐", p.star], ["🎓", p.specialist], ["👎", p.worst]]
    .map(([mark, id]) => [mark, id && catById(id)]).filter(([, c]) => c)
    .map(([mark, c]) => h("span.pick-chip", { title: c.name, style: { "--cc": c.color } }, mark, c.icon, " ", c.name));
  return chips.length ? h("span.pick-chips", chips) : null;
}

const TASTE = { estrella: "⭐ Categoría estrella", peor: "👎 Peor categoría" };
const tasteBadge = (r) => r?.taste && TASTE[r.taste] ? h("span.taste-badge", { class: "t-" + r.taste }, TASTE[r.taste]) : null;

function header(s, extra) {
  const me = s.me;
  const rank = s.ranks[me.id];
  return h("header.bar", { style: { "--c": me.color } },
    avatar(me, 44),
    h("div.bar-who", nameTag(me), h("small", s.phase === "lobby" ? (me.host ? "👑 Anfitrión" : "En el lobby") : `#${rank} · ${fmt(me.points)} pts`)),
    extra || null,
    pauseButton(s),
    h("button.btn.ghost.mini", { type: "button", "aria-label": "Jugadores", onclick: () => { showPlayers = true; musicCard.reset(); updateOverlay(state); } }, "👥"),
    presenterButton(s),
    soundButton(s),
    ["lobby", "finished"].includes(s.phase) ? null : pickChips(playerById(me.id) || me)); // own line under the bar
}

// The host cycles the presenter from any screen: voice -> text only -> off -> voice.
function presenterButton(s) {
  if (!s.me.host || s.phase === "lobby") return null;
  const { presenter, presenterVoice } = s.settings;
  const mode = !presenter ? "off" : presenterVoice ? "voice" : "text";
  const next = { voice: { presenter: true, presenterVoice: false },
    text: { presenter: false }, off: { presenter: true, presenterVoice: true } }[mode];
  const label = { voice: "Presentadora con voz (pulsa para solo texto)",
    text: "Presentadora solo con texto (pulsa para apagarla)", off: "Presentadora apagada (pulsa para encenderla con voz)" }[mode];
  return h("button.btn.ghost.mini", { type: "button", "aria-label": label, title: label,
    onclick: () => net.send({ t: "settings", changes: next }) }, { voice: "🗣", text: "💬", off: "🤐" }[mode]);
}

function pauseButton(s) {
  if (["lobby", "finished"].includes(s.phase) || s.paused) return null;
  return h("button.btn.ghost.mini", { type: "button", "aria-label": "Pausar la partida", onclick: () => net.send({ t: "pause" }) }, "⏸");
}

// The host mutes or unmutes the music on the TV from any screen.
function soundButton(s) {
  if (!s.me.host) return null;
  const on = s.settings.music && s.settings.volume > 0;
  return h("button.btn.ghost.mini.sound-btn", {
    type: "button", "aria-label": on ? "Silenciar la música de la tele" : "Activar la música de la tele",
    onclick: () => net.send({ t: "settings", changes: { music: !on, ...(!on && s.settings.volume === 0 ? { volume: 70 } : {}) } }),
  }, on ? "🔊" : "🔇");
}

// «Continuar»: the host, or whoever chooses next, moves the match on (it never moves on by itself)
function hostBar(s, label = "Continuar ▸") {
  if (!s.canContinue) return null;
  const cls = s.waitingNext || s.question?.family ? "button.btn.primary.block" : "button.btn.ghost.block";
  return h("div.host-bar", h(cls, { type: "button", onclick: () => net.send({ t: "next" }) }, label));
}

function waitingLine(s) {
  if (!s.waitingNext) return null;
  if (s.canContinue) {
    return h("p.wait-next", s.nextChooser === s.me.id ? "Te toca elegir: pulsa Continuar cuando estéis listos" : "Pulsa Continuar cuando estéis listos");
  }
  const next = playerById(s.nextChooser);
  return h("p.wait-next", "⏳ Esperando a que ", next ? nameTag(next) : "el anfitrión", " pulse Continuar");
}

function hostEnd(s) {
  if (!s.me?.host) return null;
  return h("div.end-bar",
    h("button.btn.ghost.small-end", { type: "button", onclick: () => {
      if (confirm("¿Guardar la partida y volver al menú? Podréis continuarla más tarde.")) net.send({ t: "save" });
    } }, "💾 Guardar y volver al menú"),
    h("button.btn.danger.small-end", { type: "button", onclick: () => {
      if (confirm("¿Terminar la partida y volver al lobby? Se pierden los puntos.")) net.send({ t: "lobby" });
    } }, "Terminar sin guardar"));
}

// ----- profile -----------------------------------------------------------------------------
async function resizePhoto(file) {
  const bitmap = await createImageBitmap(file).catch(() => null);
  let src = bitmap;
  if (!src) {
    src = await new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = reject;
      img.src = URL.createObjectURL(file);
    });
  }
  const size = 256;
  const w = src.width, hgt = src.height, side = Math.min(w, hgt);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  canvas.getContext("2d").drawImage(src, (w - side) / 2, (hgt - side) / 2, side, side, 0, 0, size, size);
  return canvas.toDataURL("image/jpeg", 0.82);
}

function profileScreen() {
  const saved = store.get("profile", {});
  const me = state?.me;
  const draft = {
    name: me?.name || saved.name || "",
    color: me?.color || saved.color || null,
    avatar: saved.avatar || { kind: "icon", value: info.icons[Math.floor(Math.random() * info.icons.length)] || "gato" },
  };
  if (me?.avatar?.kind === "icon") draft.avatar = me.avatar;

  const preview = h("div.preview");
  const nameInput = h("select.name-input", { autocomplete: "nickname", "aria-label": "Nombre" });
  const icons = h("div.icon-grid");
  const colors = h("div.color-grid");
  const fileInput = h("input", { type: "file", accept: "image/*", hidden: true });
  const submit = h("button.btn.primary.block.big", { type: "button" }, me ? "Guardar cambios" : "Entrar en la partida");

  function drawPreview() {
    const p = { name: draft.name || "Tu nombre", color: draft.color || "#6b7080", avatar: draft.avatar };
    fill(preview, avatar(p, 112), h("span.preview-name", { style: { color: p.color } }, p.name));
  }
  function drawIcons() {
    fill(icons,
      h("button.icon-btn.photo-btn", { type: "button", class: draft.avatar.kind === "photo" ? "is-on" : "", "aria-label": "Subir foto", onclick: () => fileInput.click() },
        draft.avatar.kind === "photo" ? h("img", { src: draft.avatar.data, alt: "" }) : h("span", "📷")),
      info.icons.map((name) => h("button.icon-btn", {
        type: "button", "aria-label": name, class: draft.avatar.kind === "icon" && draft.avatar.value === name ? "is-on" : "",
        onclick: () => { draft.avatar = { kind: "icon", value: name }; drawIcons(); drawPreview(); },
      }, h("img", { src: `/static/icons/${name}.svg`, alt: "" }))));
  }
  let shownNames;
  function drawNames() {
    const names = state?.availableNames || [];
    const signature = JSON.stringify(names);
    if (signature !== shownNames) {
      shownNames = signature;
      if (!names.includes(draft.name)) draft.name = "";
      fill(nameInput, h("option", { value: "" }, names.length ? "Elige tu nombre" : "No quedan nombres disponibles"),
        names.map(name => h("option", { value: name }, name)));
      nameInput.value = draft.name;
    }
    nameInput.disabled = !names.length;
    submit.disabled = !names.length || (isFull() && !me);
  }
  function drawColors() {
    const taken = new Set(state?.takenColors || []);
    if (draft.color && taken.has(draft.color)) draft.color = null;
    fill(colors, (state?.palette || []).map(({ color, name }) => h("button.color-btn", {
      type: "button", "aria-label": name, disabled: taken.has(color), title: taken.has(color) ? `${name} (cogido)` : name,
      class: draft.color === color ? "is-on" : "", style: { "--c": color },
      onclick: () => { draft.color = color; drawColors(); drawPreview(); },
    })));
  }
  nameInput.addEventListener("change", () => { draft.name = nameInput.value; drawPreview(); });
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    try {
      draft.avatar = { kind: "photo", data: await resizePhoto(file) };
      drawIcons();
      drawPreview();
    } catch {
      toast("No se pudo leer esa foto");
    }
  });
  submit.addEventListener("click", () => {
    if (!draft.name.trim()) return toast("Elige tu nombre");
    if (!draft.color) return toast("Elige un color");
    store.set("profile", draft);
    const payload = { name: draft.name, color: draft.color, avatar: draft.avatar };
    if (me) {
      net.send({ t: "profile", ...payload });
      editing = false;
      render(true);
    } else net.send({ t: "join", ...payload });
  });

  const isFull = () => state && !state.me && state.players.length + (state.away?.length || 0) >= state.maxPlayers;
  const full = isFull();
  const el = h("div.screen.profile",
    notice ? h("p.notice", notice) : null,
    h("h1.title", me ? "Tu perfil" : "¿Quién eres?"),
    preview,
    h("label.field", h("span", "Nombre"), nameInput),
    h("div.field", h("span", "Icono o foto"), icons, fileInput,
      h("small.hint", "La foto se guarda solo en tu móvil y se envía únicamente a esta partida.")),
    h("div.field", h("span", "Tu color"), colors),
    full ? h("p.notice", "Todas las plazas están ocupadas o reservadas.") : null,
    submit,
    me ? h("button.btn.ghost.block", { type: "button", onclick: () => { editing = false; render(true); } }, "Cancelar") : null);
  drawNames(); drawPreview(); drawIcons(); drawColors();
  notice = "";
  return { el, update() { drawNames(); drawColors(); drawPreview(); } };
}

// ----- lobby ---------------------------------------------------------------------------------
function stepper(label, value, min, max, step, onChange, format = fmt) {
  return h("div.stepper", h("span.stepper-label", label),
    h("button.btn.step-btn", { type: "button", "aria-label": "Menos", disabled: value <= min, onclick: () => onChange(Math.max(min, value - step)) }, "−"),
    h("output.stepper-value", format(value)),
    h("button.btn.step-btn", { type: "button", "aria-label": "Más", disabled: value >= max, onclick: () => onChange(Math.min(max, value + step)) }, "+"));
}

function lobbyScreen() {
  const el = h("div.screen.lobby");
  const send = (changes) => net.send({ t: "settings", changes });
  return {
    el,
    update(s) {
      const me = s.me;
      const st = s.settings;
      const host = playerById(s.hostId);
      const players = h("div.card",
        h("p.card-title", `Jugadores ${s.players.length}/${s.maxPlayers}`),
        h("div.plist", s.players.map((p) => h("div.prow", avatar(p, 40), nameTag(p),
          p.host ? h("span.tag", "👑") : null, !p.connected ? h("span.tag.off", "desconectado") : null,
          me.host && p.id !== me.id ? h("button.kick", { type: "button", "aria-label": `Sacar a ${p.name}`, onclick: () => {
            if (confirm(`¿Sacar a ${p.name} de la partida?`)) net.send({ t: "kick", player: p.id });
          } }, "✕") : null))));
      const lobbyCats = s.categories.filter((c) => !c.special);
      const enabled = lobbyCats.filter((c) => c.enabled && !c.specialist);
      let settings;
      if (me.host) {
        const modeBtn = (mode, label) => h("button.seg-btn", { type: "button", class: st.mode === mode ? "is-on" : "", onclick: () => send({ mode }) }, label);
        const modeRow = {
          points: stepper("Puntos para ganar", st.targetPoints, 250, 10000, 250, (v) => send({ targetPoints: v })),
          rounds: stepper("Rondas (cada uno elige una vez)", st.rounds, 1, 15, 1, (v) => send({ rounds: v })),
          categories: h("div",
            stepper("Categorías a cerrar", st.categoriesToClose, 1, Math.max(1, enabled.length), 1, (v) => send({ categoriesToClose: v })),
            stepper("Aciertos para cerrar una", st.hitsToClose, 1, 8, 1, (v) => send({ hitsToClose: v }))),
        }[st.mode];
        settings = h("div.card",
          h("p.card-title", "Cómo se gana"),
          h("div.seg", modeBtn("points", "Puntos"), modeBtn("rounds", "Rondas"), modeBtn("categories", "Categorías")),
          modeRow,
          h("p.hint", st.mode === "categories"
            ? "Una categoría se cierra con esos aciertos."
            : "Cerrar una categoría con esos aciertos da +100 puntos."),
          h("label.crow", h("input", { type: "checkbox", checked: !!st.picks, onchange: (e) => { e.target.checked = !!st.picks; send({ picks: !st.picks }); } }),
            h("span.cicon", "⭐"), h("span.cname", "Categorías personales (estrella, peor y especialista)")),
          h("p.card-title", "Cómo se elige la categoría"),
          h("div.mech-row", Object.entries(MECHANICS).map(([id, m]) => h("button.mech-chip", {
            type: "button", class: (st.mechanics || []).includes(id) ? "is-on" : "", onclick: () => send({ toggleMechanic: id }),
          }, h("span", m.icon), h("span", m.name)))));
      }
      const sv = s.saved;
      const savedCard = sv ? h("div.card.saved-card",
        h("p.card-title", "💾 Partida guardada"),
        h("p.hint", `${sv.players.join(", ")} · ronda ${sv.round} · ${modeText({ ...st, mode: sv.mode })}`),
        me.host ? h("button.btn.primary.block", { type: "button", onclick: () => net.send({ t: "resume" }) }, "▶ Continuar partida guardada") : h("p.waiting", "El anfitrión puede continuarla"),
        me.host ? h("button.btn.danger.block", { type: "button", onclick: () => {
          if (confirm("¿Descartar la partida guardada? No se puede recuperar.")) net.send({ t: "discard" });
        } }, "Descartar partida guardada") : null) : null;
      const sendSound = (changes) => net.send({ t: "settings", changes });
      const soundCard = me.host ? h("div.card",
        h("p.card-title", "Sonido de la tele"),
        h("label.crow", h("input", { type: "checkbox", checked: st.music, onchange: (e) => sendSound({ music: e.target.checked }) }),
          h("span.cicon", "🎵"), h("span.cname", "Música de fondo")),
        h("label.crow", h("input", { type: "checkbox", checked: st.sfx, onchange: (e) => sendSound({ sfx: e.target.checked }) }),
          h("span.cicon", "🔔"), h("span.cname", "Efectos de sonido")),
        h("label.crow", h("input", { type: "checkbox", checked: st.presenter, onchange: (e) => sendSound({ presenter: e.target.checked }) }),
          h("span.cicon", "👵"), h("span.cname", "Presentadora")),
        h("label.crow", h("span.cicon", "🎭"), h("span.cname", "Personalidad"),
          h("select", { onchange: (e) => sendSound({ personality: e.target.value }) },
            (s.personalities || []).map((p) => h("option", { value: p.id, selected: p.id === st.personality }, p.name)))),
        h("label.crow", h("input", { type: "checkbox", checked: st.presenterVoice, disabled: !st.presenter, onchange: (e) => sendSound({ presenterVoice: e.target.checked }) }),
          h("span.cicon", "🗣️"), h("span.cname", "Voz de la presentadora")),
        stepper("Volumen", st.volume, 0, 100, 10, (v) => sendSound({ volume: v }), (v) => `${v}%`)) : null;
      const cats = h("div.card",
        h("p.card-title", `Categorías (${enabled.length} activas)`),
        h("div.clist", [...lobbyCats.filter((c) => !c.specialist), ...(lobbyCats.some((c) => c.specialist) ? [null] : []), ...lobbyCats.filter((c) => c.specialist)].map((c) => {
          if (!c) return h("p.card-title.sub-title", "Especialistas");
          const reason = c.errorCount && !c.playable ? `archivo con errores` : !c.playable ? (c.unavailableReasons[0] || "sin preguntas") : "";
          const row = h("label.crow", { class: !c.playable ? "is-bad" : "" },
            h("input", { type: "checkbox", checked: c.enabled, disabled: !me.host || !c.playable,
              onchange: () => send({ toggleCategory: c.id }) }),
            h("span.cicon", c.icon),
            h("span.cname", c.name, h("small", reason || `${c.count} preguntas` +
              (c.variants ? ` · ${c.variants} adaptaciones` : "") + (c.errorCount ? ` · ${c.errorCount} con errores` : ""))));
          return row;
        })),
        me.host ? h("button.btn.ghost.block", { type: "button", onclick: () => net.send({ t: "reload" }) }, "↻ Recargar preguntas") : null);
      const actions = me.host
        ? h("button.btn.primary.block.big", { type: "button", disabled: !enabled.length, onclick: () => net.send({ t: "start" }) }, "Empezar partida")
        : h("p.waiting", `Esperando a que ${host ? host.name : "el anfitrión"} empiece… · ${modeText(st)}`);
      fill(el,
        header(s, h("button.btn.ghost.mini", { type: "button", onclick: () => { editing = true; render(true); } }, "Editar")),
        savedCard, actions, players, settings || null, me.host && filters(s, false), soundCard, cats,
        h("button.btn.danger.block", { type: "button", onclick: () => { if (confirm("¿Salir de la partida?")) net.send({ t: "leave" }); } }, "Salir de la partida"));
    },
  };
}

// ----- picking: star, worst and speciality categories ---------------------------------------------
function pickingScreen() {
  const el = h("div.screen.picking");
  let total = 1;
  return {
    el,
    update(s) {
      total = Math.max(total, secondsLeft(s.deadline));
      setTimer(() => [s.deadline - total, s.deadline]);
      const me = playerById(s.me.id) || s.me;
      const regular = s.categories.filter((c) => c.tasteEligible);
      const hasTaste = regular.length >= 2;
      const special = s.categories.filter((c) => c.enabled && c.specialist && c.available && !c.special);
      const group = (key, other, icon, title, rule, cats) => h("div.card.pick-group", h("p.card-title", `${icon} ${title}`), h("p.hint", rule),
        h("div.cat-grid", cats.map((c) => h("button.cat-btn.pick-btn", {
          type: "button", class: me[key] === c.id ? "is-on" : "", "aria-pressed": me[key] === c.id ? "true" : "false",
          disabled: !!other && me[other] === c.id, style: { "--cc": c.color },
          onclick: () => net.send({ t: "picks", [key]: me[key] === c.id ? null : c.id }),
        }, h("span.cat-icon", c.icon), h("span", c.name)))));
      const ready = (!hasTaste || (regular.some((c) => c.id === me.star) && regular.some((c) => c.id === me.worst)))
        && (!special.length || special.some((c) => c.id === me.specialist));
      fill(el, header(s),
        h("h1.title", "Tus categorías"),
        h("div.timebar", { dataset: { timebar: "" } }, h("i")),
        h("p.hint.center", "Quedan ", h("b", { dataset: { timenum: "" } }), " s"),
        ready ? h("p.sent", "Listo ✓") : null,
        hasTaste ? h("p.hint", "La estrella y la peor categoría no cuentan en las pruebas colectivas ni en «¿Cuánto conoces…?».") : null,
        hasTaste ? group("star", "worst", "⭐", "Tu categoría estrella", "Si aciertas, ganas ×1,5. Si fallas, pierdes la mitad de lo que vale la pregunta.", regular) : null,
        hasTaste ? group("worst", "star", "👎", "Tu peor categoría", "Si aciertas, ganas la mitad. Si fallas, te llevas un cuarto de lo que vale (si has respondido).", regular) : null,
        special.length ? group("specialist", null, "🎓", "Tu especialidad", "Preguntas de nicho solo para ti.", special) : null,
        s.me.host ? h("button.btn.primary.block", { type: "button", onclick: () => net.send({ t: "next" }) }, "Empezar ya") : null);
    },
  };
}

// ----- choosing -------------------------------------------------------------------------------
function choosingScreen() {
  const el = h("div.screen.choosing");
  let sig = "";
  let stage = null;
  return {
    el,
    update(s) {
      if (s.pausedReason === "noQuestions") {
        stage?.destroy();
        stage = null;
        sig = "";
        setTimer(null);
        fill(el, header(s));
        return;
      }
      const c = choiceOf(s);
      const me = s.me.id;
      const acting = c.actorId === me;
      const next = `${c.mechanic}:${c.introUntil}:${c.chooserId}:${c.actorId}`;
      setTimer(() => [s.deadline - (s.chooserId ? s.chooseTime : 1.5), s.deadline]);
      if (s.settings.family && !acting) {
        stage?.destroy();
        stage = null;
        sig = "";
        const actor = playerById(c.actorId);
        fill(el, header(s), h("div.center-msg", h("p.big", "Mira la tele"),
          actor && h("p", nameTag(actor), " elige la categoría")), hostEnd(s));
        return;
      }
      if (next !== sig) {
        sig = next;
        stage?.destroy();
        const chooser = playerById(c.chooserId);
        const actor = playerById(c.actorId);
        const title = {
          ruleta: acting ? "¡Gira la ruleta!" : null,
          moneda: acting ? "¡Lanza la moneda!" : null,
          rival: acting ? ["Elige la categoría para ", chooser ? nameTag(chooser) : "ti", " 😈"] : null,
          eleccion: acting ? "Elige una de tres" : null,
        }[c.mechanic];
        const waiting = c.mechanic === "rival" && c.chooserId === me
          ? h("p.waiting", actor ? nameTag(actor) : "Alguien", " está eligiendo por ti…")
          : c.mechanic === "rival" && !acting
            ? h("p.waiting", actor ? nameTag(actor) : "Alguien", " está eligiendo por ", chooser ? nameTag(chooser) : "…")
            : !acting && (c.mechanic === "eleccion")
              ? h("p.waiting", chooser ? nameTag(chooser) : "Alguien", " está eligiendo categoría…") : null;
        stage = choiceStage({
          size: acting && (c.mechanic === "ruleta" || c.mechanic === "moneda") ? "big" : "small",
          catById, playerById,
          onSpin: acting && (c.mechanic === "ruleta" || c.mechanic === "moneda") ? () => net.send({ t: "spin" }) : null,
          body: (ch) => acting
            ? h("div.cat-grid", ch.offered.map((id) => {
              const cat = catById(id);
              return cat && h("button.cat-btn", { type: "button", dataset: { cat: id }, style: { "--cc": cat.color },
                disabled: !!ch.result, onclick: () => net.send({ t: "choose", category: id }) },
              h("span.cat-icon", cat.icon), h("span", cat.name));
            }))
            : h("div.cat-grid.is-view", ch.offered.map((id) => {
              const cat = catById(id);
              return cat && h("div.cat-btn", { dataset: { cat: id }, style: { "--cc": cat.color } }, h("span.cat-icon", cat.icon), h("span", cat.name));
            })),
        });
        const timebar = h("div.timebar", { dataset: { timebar: "" } }, h("i"));
        fill(el, header(s), title ? h("h1.title", title) : null, timebar, stage.el, waiting,
          h("p.hint.center", "Quedan ", h("b", { dataset: { timenum: "" } }), " s; si no, se actúa al azar"), hostEnd(s));
      }
      stage.update(c);
    },
    destroy() { stage?.destroy(); },
  };
}

// ----- question ---------------------------------------------------------------------------------
function briefingScreen() {
  const el = h("div.screen");
  return { el, update(s) {
    fill(el, header(s), h("div.center-msg", h("p.q-cat", s.question.category.name),
      h("p.big", s.question.title), h("p", "Mirad las reglas en la tele."),
      !s.me.host && h("p.hint", "El anfitrión dará paso a la pregunta.")),
      hostBar(s, "Empezar"), reviewButton(s), s.me.host && filterButton(), hostEnd(s));
  } };
}

function questionScreen() {
  const s0 = state;
  const q = s0.question;
  const canvas = h("div.q-canvas");
  const status = h("div.q-status");
  const result = h("div.q-result");
  const prompt = h("h1.q-prompt", q.family && !q.specialist ? "Mira la tele" : q.prompt);
  const flash = q.flash ? h("p.q-flash", "⚡ ¡Pregunta relámpago!") : null;
  const qcat = h("p.q-cat"); // category, or «Tu especialidad» in a specialist round
  const hint = h("p.q-about"); // questions about a player: whose answer counts
  const timebar = h("div.timebar", { dataset: { timebar: "" } }, h("i"));
  const qnum = h("span.q-num", { dataset: { timenum: "" } });
  let head = header(s0, qnum);
  const controls = h("div.question-actions");
  const endSlot = h("div.end-slot"); // host: save and leave the match from any moment
  const el = h("div.screen.question", { style: { "--cc": q.category.color } },
    head,
    qcat,
    flash, prompt, hint, (!q.family || q.specialist) && q.image ? h("img.q-image", { src: q.image, alt: "" }) : null, timebar, result, canvas, status, controls, endSlot);
  let disposed = false;
  let mod = null;
  let loading = false;
  let locked = false;
  let revealed = false;

  async function ensureModule() {
    if (mod || loading || !q.type) return;
    loading = true;
    try {
      const m = await loadType(q.type, "phone", info.types);
      if (disposed) return;
      mod = m.renderPhone(canvas, q, {
        h, fmt, snap, avatar, OPTION_COLORS, OPTION_LETTERS, me: state.me, mapsKey: info.mapsKey,
        submit: (value) => net.send({ t: "answer", readingId: q.readingId, stage: q.stage, value }),
        unavailable: (reason) => net.send({ t: "unavailable", readingId: q.readingId, stage: q.stage, reason }),
      });
    } catch (err) {
      console.error(err);
      canvas.replaceChildren(h("p.notice", "Este móvil no puede mostrar este tipo de pregunta. No te cuenta."));
      net.send({ t: "unavailable", readingId: q.readingId, stage: q.stage, reason: "módulo" });
      mod = { lock() {}, reveal() {}, destroy() {} };
    }
    loading = false;
    update(state);
  }

  function resultBanner(s) {
    const r = s.reveal?.results?.[s.me.id];
    if (!r) return h("p.res.res-none", s.participant ? "Sin respuesta" : "No participabas en esta pregunta");
    const subject = s.reveal.subject ? playerById(s.reveal.subject) : null;
    if (s.reveal.void && s.reveal.subject !== s.me.id) {
      return h("p.res.res-none", "Pregunta anulada: ", subject ? nameTag(subject) : "el jugador", " no eligió");
    }
    if (r.exempt) return h("p.res.res-none", "Esta pregunta no te cuenta");
    if (s.reveal.subject === s.me.id) { // the question was about me: points for each friend who knew me
      const total = r.points + r.bonus;
      return h("div", h(total >= 0 ? "p.res.res-good" : "p.res.res-bad", `${total >= 0 ? "+" : "−"}${Math.abs(total)} puntos`),
        r.detail ? h("p.res-detail", r.detail) : null,
        r.closed ? h("p.res-extra.star", `¡Cierras ${r.closed}! +100`) : null);
    }
    const lines = [];
    if (r.closed) lines.push(h("p.res-extra.star", `¡Cierras ${r.closed}! +100`));
    if (r.detail) lines.push(h("p.res-detail", r.detail));
    return h("div", r.correct
      ? h("p.res.res-good", q.tiebreak ? "✓ ¡Correcto!" : `✓ ¡Correcto! +${r.points}`, r.fastest && !q.tiebreak ? h("small", " ⚡ el más rápido") : null)
      : r.points ? h("p.res.res-good", "+" + r.points + " puntos")
      : h("p.res.res-bad", r.answered ? "✗ Fallaste" : "⏱ Se acabó el tiempo"), lines);
  }

  function update(s) {
    if (disposed || !s.question) return;
    Object.assign(q, s.question);
    const my = q.myCategory;
    const active = s.phase === "reading" || s.phase === "answering";
    const action = (t, label) => h("button.btn.ghost.block", { type: "button", onclick: () =>
      net.sendLive({ t, readingId: s.question.readingId }) }, label);
    fill(controls, reviewButton(s), s.me.host && active && [
      !q.specialist && s.settings.presenter && s.settings.presenterVoice && s.settings.narration !== "none" &&
        !(q.quietMusic && s.phase === "answering") && action("repeat", "Repetir pregunta"),
      s.phase === "reading" && action("skipReading", "Pasar a las respuestas"),
      s.phase === "answering" && q.unlimited && action("closeAnswers", "Cerrar respuestas"),
      filterButton(),
    ]);
    const newHead = header(s, qnum);
    head.replaceWith(newHead);
    head = newHead;
    if (q.specialist) el.style.setProperty("--cc", (my || q.category).color);
    fill(qcat, q.specialist
      ? (q.type && my ? `🎓 Tu especialidad: ${my.icon} ${my.name}` : "🎓 Ronda de especialistas")
      : [q.category.icon, " ", q.category.name, q.tiebreak ? " · Desempate" : ""]);
    if (q.specialist && !q.type) { // resting this round: no speciality, no question for this phone
      fill(endSlot, hostEnd(s));
      prompt.hidden = canvas.hidden = hint.hidden = true;
      timebar.hidden = s.phase === "reveal";
      qnum.textContent = "";
      setTimer(s.phase === "reveal" ? null : () => [s.question.openAt - s.question.read, s.question.deadline]);
      fill(status, h("div.center-msg", h("p.big", "Esta ronda descansas"),
        h("p", q.resting?.includes(s.me.id) ? "No tienes especialidad: mira la tele." : "Mira la tele.")));
      fill(result, s.phase === "reveal" ? [hostBar(s, "Ver marcador"), s.me.host && filterButton()] : null);
      return;
    }
    if (q.family && !q.specialist) {
      prompt.hidden = s.phase !== "reading";
      if (s.phase === "reveal") {
        timebar.hidden = true;
        setTimer(null);
        qnum.textContent = "";
        canvas.hidden = status.hidden = hint.hidden = true;
        fill(result, h("div.center-msg", h("p.big", "Mira la tele"),
          h("p", "Ahí tenéis la solución y los puntos de cada uno.")),
          hostBar(s, q.tiebreak ? "Ver resultado" : "Ver marcador"), s.me.host && filterButton());
        mod?.destroy?.();
        mod = null;
        return;
      }
    }
    fill(endSlot, q.tiebreak ? null : hostEnd(s));
    el.classList.toggle("is-reading", s.phase === "reading");
    const subject = s.question.subject ? playerById(s.question.subject) : null;
    const isSubject = s.question.subject === s.me.id;
    if (s.phase === "reading") {
      setTimer(() => [s.question.openAt - s.question.read, s.question.openAt]);
      if (subject) fill(hint, isSubject ? "🎯 Pregunta sobre ti" : h("span", "🎯 Pregunta sobre ", nameTag(subject)));
      fill(status, h("p.hint.center", q.family ? "Ahora leemos. Los controles aparecerán aquí." : s.question.flash ? `⚡ Prepárate: solo ${s.question.time} s para responder` : "¡Atento! Ya casi…"));
      return;
    }
    if (s.phase === "answering") setTimer(() => [s.question.openAt, s.question.deadline]);
    if (s.phase === "reveal") { setTimer(null); timebar.hidden = true; qnum.textContent = ""; }
    if (!s.participant) {
      canvas.hidden = true;
      fill(status, h("p.notice", q.tiebreak ? "Desempate: mira la tele" : "Te unes en la siguiente pregunta"));
    } else if (s.exempt && s.phase === "answering") {
      fill(status, h("p.notice", "Esta pregunta no te cuenta"));
    } else if (subject && !isSubject && s.phase === "answering" && s.question.stage === "subject") {
      canvas.hidden = true; // the subject picks first; the options open for me afterwards
      fill(status, h("p.notice", "⏳ ", nameTag(subject), " está eligiendo en secreto…"));
    } else {
      canvas.hidden = false;
      ensureModule();
      if (mod && s.myAnswer && !locked) {
        locked = true;
        mod.lock(s.myAnswer.display);
      }
      let sent = null;
      if (s.myAnswer && s.phase === "answering") {
        sent = h("p.sent", isSubject ? "🔒 Elegido. Ahora adivinan los demás" : "✓ Respuesta enviada");
      }
      if (q.family && !q.specialist && sent) {
        canvas.hidden = true;
        sent.append(h("p.hint", "Sigue la partida en la tele."));
      }
      fill(status, sent);
    }
    if (subject && s.phase !== "reveal") {
      fill(hint, isSubject
        ? (s.question.stage === "subject" ? "🎯 Pregunta sobre ti: elige lo que de verdad prefieres" : "🎯 Pregunta sobre ti")
        : h("span", "🎯 ¿Qué habrá elegido ", nameTag(subject), "?"));
    } else fill(hint);
    if (s.phase === "reveal" && s.reveal) {
      if (mod && !revealed) { revealed = true; mod.reveal(s.reveal, s.reveal.results?.[s.me.id]); }
      fill(result, resultBanner(s), h("p.taste", tasteBadge(s.reveal.results?.[s.me.id])), s.reveal.explanation ? h("p.explain", "💡 ", s.reveal.explanation) : null, hostBar(s));
    }
  }
  return { el, update, destroy() { disposed = true; mod?.destroy?.(); } };
}

// ----- interlude (standings between questions) ------------------------------------------------
const AWARD_LABELS = { puntos: "Más puntos de la ronda", aciertos: "Más aciertos", rapido: "Velocidad punta", gafe: "Gafe oficial" };
function interludeScreen() {
  const el = h("div.screen.interlude");
  return {
    el,
    update(s) {
      const il = s.interlude || {};
      const ch = il.changes?.[s.me.id];
      const rank = ch ? ch.to : s.ranks[s.me.id];  // ties share the place
      const moved = ch ? ch.from - ch.to : 0;
      const streak = s.me.streak || 0;
      const awards = (il.awards || []).filter((a) => a.player === s.me.id);
      fill(el, header(s), h("div.center-msg.il",
        h("p.il-rank", rank ? `#${rank} de ${s.ranking.length}` : "—"),
        h("p.il-points", `${fmt(s.me.points)} puntos`, tasteBadge(s.reveal?.results?.[s.me.id]), ch && ch.gained ? h("small.il-gain", ` ${ch.gained > 0 ? "+" : "−"}${Math.abs(ch.gained)}`) : null),
        moved ? h("p.il-move" + (moved > 0 ? ".up" : ".down"), `${moved > 0 ? "▲ Subes" : "▼ Bajas"} ${Math.abs(moved)} ${Math.abs(moved) === 1 ? "puesto" : "puestos"}`) : null,
        streak >= 3 ? h("p.il-streak", `🔥 ${streak} seguidas`) : streak <= -3 ? h("p.il-streak", `🔥 ${-streak} fallos seguidos`) : null,
        awards.map((a) => h("p.il-award", `🏅 ${AWARD_LABELS[a.kind] || a.kind}`)),
        h("p.hint", "👀 Mira la tele"), waitingLine(s)),
        hostBar(s), reviewButton(s), s.me.host && filterButton(), hostEnd(s));
    },
  };
}

// ----- tie-break ---------------------------------------------------------------------------------
function tiebreakScreen() {
  const el = h("div.screen");
  return {
    el,
    update(s) {
      const inIt = s.tiebreakPlayers.includes(s.me.id);
      const names = s.tiebreakPlayers.map(playerById).filter(Boolean);
      fill(el, header(s), h("div.center-msg",
        h("p.big", inIt ? "¡Desempate!" : "Desempate"),
        h("p", inIt ? "Gana quien acierte o más se acerque." : "Entre ", names.map((p, i) => [i ? " y " : "", nameTag(p)]))),
        hostBar(s, "Empezar ya ▸"));
    },
  };
}

// ----- finished ----------------------------------------------------------------------------------
function finishedScreen() {
  const el = h("div.screen.finished");
  return {
    el,
    update(s) {
      const pos = s.ranks[s.me.id];
      const page = s.ceremonyPage;
      const pages = s.ceremony.pages;
      const go = (n, label, primary = false) => h(primary ? "button.btn.primary.block.big" : "button.btn.ghost.block",
        { type: "button", onclick: () => net.sendLive({ t: "ceremony", page: n }) }, label);
      if (page >= 0) {
        fill(el, header(s), h("div.center-msg", h("p.big", "Así ha sido la partida"),
          h("p", "Mira la tele · Página " + (page + 1) + " de " + pages)),
          s.me.host && [page + 1 < pages && go(page + 1, "Siguiente", true),
            page > 0 && go(page - 1, "Anterior"), go(-1, "Volver al podio", page + 1 === pages)]);
        return;
      }
      const won = s.winners.includes(s.me.id);
      const winners = s.winners.map(playerById).filter(Boolean);
      fill(el, header(s), h("div.center-msg",
        h("p.big", won ? "🏆 ¡Has ganado!" : `Quedas ${pos}º`),
        !won && winners.length ? h("p", "Gana ", winners.map((p, i) => [i ? " y " : "", nameTag(p)])) : null,
        h("p.hint", `${s.me.correct} aciertos de ${s.me.asked} preguntas · ${fmt(s.me.points)} puntos`)),
        s.me.host && (s.ceremony.chart.length || s.ceremony.awards.length || s.ceremony.moments.length) > 0 && go(0, "Premios y resumen", true),
        s.me.host
          ? h("button.btn.ghost.block", { type: "button", onclick: () => net.send({ t: "lobby" }) }, "Volver al lobby")
          : h("p.waiting", "El anfitrión decidirá si echáis otra"));
    },
  };
}
