// Shared TV screen: lobby, questions, interlude (scores), category choice, tie-break and podium.
import { connect } from "./net.js";
import {
  h, fill, fmt, avatar, nameTag, secondsLeft, serverNow, freezeClock, loadType, snap, modeText,
  OPTION_COLORS, OPTION_LETTERS,
} from "./ui.js";
import { sound } from "./sound.js";
import { voice } from "./voice.js";
import { ceremonyScreen } from "./ceremony.js";
import { createBubble } from "./bubble.js";
import { choiceStage, choiceOf } from "./choice.js";

const stage = document.getElementById("stage");
const toasts = h("div.toasts");
document.body.append(toasts);
let info = { types: {}, icons: [] };
let state = null;
let screen = null;
let screenKey = "";
let lastLogId = null;
const STAGE_W = 1920;
const STAGE_H = 1080;

// ----- scaling: the stage is always 1920x1080, scaled to the TV ------------------------
function fit() {
  const s = Math.min(innerWidth / STAGE_W, innerHeight / STAGE_H);
  const t = `translate(${(innerWidth - STAGE_W * s) / 2}px, ${(innerHeight - STAGE_H * s) / 2}px) scale(${s})`;
  stage.style.transform = t;
  for (const layer of document.querySelectorAll(".stage-layer")) layer.style.transform = t;
}
addEventListener("resize", fit);
const bubble = createBubble();
fit();

const net = connect("/ws/tv", {
  onStatus: (ok) => { document.getElementById("offline").hidden = ok; if (ok) fresh = true; },
  onMessage(msg) {
    if (msg.t === "welcome") info = msg;
    if (msg.t === "state") render(msg.state);
  },
});

// When a song from musica/ ends, the server picks the next one at random for every screen.
sound.onEnded((track, play) => net.send({ t: "ended", track, play }));

function playerById(id) { return state?.players.find((p) => p.id === id); }
function catById(id) { return state?.categories.find((c) => c.id === id); }

function keyFor(s) {
  if (s.phase === "briefing") return "briefing";
  if (s.phase === "interlude") return "interlude";
  if (s.phase === "lobby") return "lobby";
  if (s.phase === "finished") return "finished";
  if (s.phase === "tiebreak") return "tiebreak:" + s.tiebreakPlayers.join(",");
  if (s.phase === "picking") return "picking";
  if (["reading", "answering", "reveal"].includes(s.phase) && s.question.specialist) return "sp:" + s.question.key + ":" + s.question.number;
  if (["reading", "answering", "reveal"].includes(s.phase)) return "q:" + s.question.key + ":" + s.question.number + ":" + s.question.tiebreak + ":" + s.question.stage;
  return "choosing";
}

function render(s) {
  document.documentElement.dataset.size = s.settings.textSize;
  document.documentElement.dataset.motion = s.settings.motion;
  const prev = state;
  state = s;
  sound.apply(s.question?.quietMusic && s.phase === "answering" ? { ...s.settings, musicVolume: 0, sfx: false } : s.settings);
  soundCues(prev, s);
  presenterCues(prev, s);
  const key = keyFor(s);
  if (key !== screenKey) {
    screen?.destroy?.();
    screenKey = key;
    const make = { briefing: briefingScreen, interlude: interludeScreen, lobby: lobbyScreen, finished: finishedScreen, choosing: choosingScreen, picking: pickingScreen, sp: specialistScreen }[key.split(":")[0]]
      || (key.startsWith("q:") ? questionScreen : tiebreakScreen);
    screen = make();
    fill(stage, screen.el);
  }
  freezeClock(s.paused ? s.pausedAt : null);
  screen.update(s);
  showPause(s);
  showToasts(s.log);
  toasts.hidden = s.ceremonyPage >= 0;
}

// ----- pause overlay ------------------------------------------------------------------------
const pauseEl = h("div.pause-tv", { hidden: true });
document.body.append(pauseEl);
function showPause(s) {
  pauseEl.hidden = !s.paused;
  if (!s.paused) return;
  const by = playerById(s.pausedBy);
  const afk = s.afk.map(playerById).filter(Boolean);
  fill(pauseEl, h("div.pause-tv-card",
    h("p.pause-tv-icon", "⏸"),
    h("h1", s.pausedReason === "review" ? "Revisando la pregunta" : "Partida en pausa"),
    s.pausedReason === "noQuestions"
      ? h("p", "No hay preguntas compatibles. Esperad a que vuelva alguien o cambiad las categorías o los tipos de pregunta.")
      : s.pausedReason === "afk"
      ? h("p", afk.length ? afk.map((p) => h("span.pause-name", { style: { "--c": p.color } }, avatar(p, 48), nameTag(p))) : "Alguien no responde",
        h("small", "no responde: móvil bloqueado, pestaña oculta o sin conexión"))
      : h("p", `${by ? by.name : "Alguien"} ha pausado la partida`),
    h("small.pause-hint", "El anfitrión puede reanudar desde su móvil")));
}

// ----- sound ------------------------------------------------------------------------------
// Effects are decided here by comparing the previous and the new state; the music is on from
// the lobby to the podium and is only quieter while a question is open.
const LOG_SOUNDS = { close: "estrella", warn: "fallo" };

function soundCues(prev, s) {
  sound.duck(["reading", "answering"].includes(s.phase));
  if (!prev) return; // first state after loading: nothing happened yet
  if (prev.phase !== s.phase) {
    if (s.phase === "choosing") sound.play("turno");
    else if (s.phase === "reading" || (s.phase === "answering" && prev.phase !== "reading")) sound.play("empieza");
    else if (s.phase === "reveal") {
      const results = Object.values(s.reveal?.results || {});
      sound.play("revelar");
      setTimeout(() => sound.play(results.some((r) => r.correct) ? "acierto" : "fallo"), 450);
    } else if (s.phase === "tiebreak") sound.play("desempate");
    else if (s.phase === "finished") sound.play("fanfarria");
    else if (s.phase === "interlude") [0, 250, 500].forEach((d) => setTimeout(() => sound.play("paso"), d));
  } else if (s.phase === "lobby" && s.players.length > prev.players.length) {
    sound.play("jugador");
  } else if (s.phase === "answering") {
    const count = (st) => st.players.filter((p) => p.answered).length;
    if (count(s) > count(prev)) sound.play("respuesta");
  }
}

// ----- presenter (Alicia): voice + speech bubble ----------------------------------------------
// Like soundCues, driven by comparing the previous and the new state. Nothing is spoken on the
// first state after (re)connecting: we only remember where we are.
let fresh = true; // set again on every reconnect
let hostSeq = null;
let readKey = null; // question whose prompt was already queued for reading
let promptPending = false;
window.__voice = voice; // debug: inspect enabled / locked / queued / voiceName from the console
voice.onstart = () => sound.duckVoice(true);
let readingSession = null;
voice.onend = () => {
  sound.duckVoice(false);
  if (readingSession) net.sendLive({ t: "readingEnd", readingId: readingSession });
  readingSession = null;
};

function presenterCues(prev, s) {
  const st = s.settings;
  const on = !!st.presenter;
  const voiceOn = on && !!st.presenterVoice;
  const q = s.question;
  const qid = q?.readingId;
  voice.setEnabled(voiceOn);
  voice.setVolume((st.volume ?? 70) / 100);
  bubble.setEnabled(on && s.phase !== "lobby");
  bubble.setMode(["reading", "answering", "reveal"].includes(s.phase) ? "compact" : s.phase === "briefing" ? "brief" : "big");
  const first = fresh || !prev;
  fresh = false;
  if (first) {
    hostSeq = s.host?.seq ?? null;
    readKey = ["reading", "answering", "reveal"].includes(s.phase) ? qid : null;
    promptPending = false;
    return;
  }
  if (["reveal", "interlude", "choosing"].includes(s.phase) && promptPending) { voice.stop(); promptPending = false; }
  if (s.host && s.host.seq !== hostSeq) {
    hostSeq = s.host.seq;
    if (on && s.host.lines.length) bubble.show(s.host.lines.map((l) => l.text));
    if (voiceOn) { voice.say(s.host.lines); promptPending = false; }
  }
  const repeat = s.phase === "answering" && q?.repeat && q.repeat !== prev?.question?.repeat;
  if (s.phase === "answering" && prev?.phase === "reading" && readingSession) voice.stop();
  if ((s.phase === "reading" && qid !== readKey) || repeat) {
    readKey = qid;
    if (voiceOn && q.prompt && !q.specialist && st.narration !== "none") {
      if (repeat || q.repeat) voice.stop();
      // only Alicia's recordings are heard: without one the server must not wait for the reading
      const heard = voice.playable(q.reading);
      if (!repeat && voice.audible && heard) {
        readingSession = qid;
        net.sendLive({ t: "readingStart", readingId: qid });
      }
      // a stock lead-in ("Vamos a ver…"), a breath, then the question itself; the lead-in alone,
      // with no recorded reading after it, would announce a question nobody reads
      if (heard && q.lead && !q.repeat) { voice.queue(q.lead); voice.queue({ pause: q.lead.gap || 600 }); }
      voice.queue(q.reading || q.prompt);
      q.spokenOptions?.forEach((option, i) => voice.queue(OPTION_LETTERS[i] + ". " + option));
      promptPending = true;
    }
  }
  if (s.phase === "answering" && q?.quietMusic) { voice.stop(); promptPending = false; }
}

// last seconds of a question: one tick per second
let lastTick = null;
setInterval(() => {
  if (state?.phase !== "answering" || !state.question || state.question.unlimited) { lastTick = null; return; }
  const left = secondsLeft(state.question.deadline);
  const whole = Math.ceil(left);
  if (left > 0 && whole <= 3 && whole !== lastTick) { lastTick = whole; sound.play(whole === 1 ? "ticfinal" : "tic"); }
}, 200);

// event messages from the log (close calls, warnings...) also make a sound
function logSound(entry) {
  const name = LOG_SOUNDS[entry.kind];
  if (name) sound.play(name);
}

// a small badge asks for a click while the browser still blocks audio; M mutes this TV only
const soundBadge = h("div.sound-badge", { hidden: true }, "🔊 Pulsa una tecla o haz clic para activar el sonido");
document.body.append(soundBadge);
sound.onLock((blocked) => { soundBadge.hidden = !blocked; });
addEventListener("keydown", (e) => {
  if (e.key.toLowerCase() !== "m" || e.ctrlKey || e.altKey || e.metaKey) return;
  const muted = sound.toggleLocalMute();
  voice.setMuted(muted);
  soundBadge.textContent = muted ? "🔇 Sonido silenciado en esta tele (M para activarlo)" : "🔊 Sonido activado";
  soundBadge.hidden = false;
  clearTimeout(soundBadge._t);
  soundBadge._t = setTimeout(() => { soundBadge.hidden = true; }, 2500);
});

// ----- toasts -----------------------------------------------------------------------
function showToasts(log) {
  if (lastLogId === null) { lastLogId = log.at(-1)?.id ?? 0; return; }
  for (const entry of log) {
    if (entry.id <= lastLogId) continue;
    lastLogId = entry.id;
    logSound(entry);
    if (entry.kind === "choose" || (entry.kind === "close" && state.phase === "reveal")) continue; // already shown on screen
    const p = entry.player && playerById(entry.player);
    const t = h(`div.toast.k-${entry.kind}`, p ? avatar(p, 40) : null, h("span", entry.text));
    toasts.append(t);
    setTimeout(() => t.classList.add("is-out"), 4200);
    setTimeout(() => t.remove(), 4700);
  }
}

// ----- timers (one rAF loop for the whole page) --------------------------------------------
const timers = new Set();
function timer(barEl, numEl, getRange) {
  const t = { barEl, numEl, getRange };
  timers.add(t);
  return () => timers.delete(t);
}
(function loop() {
  for (const t of timers) {
    const mark = state.phase === "answering" && state.question?.unlimited ? "∞"
      : state.phase === "reading" && state.question?.speaking ? "…" : "";
    if (mark) {
      if (t.numEl) t.numEl.textContent = mark;
      if (t.barEl) t.barEl.firstChild.style.transform = "scaleX(1)";
      continue;
    }
    const range = t.getRange();
    if (!range) continue;
    const [start, end] = range;
    const left = secondsLeft(end);
    const frac = Math.max(0, Math.min(1, left / Math.max(0.1, end - start)));
    if (t.barEl) {
      t.barEl.firstChild.style.transform = `scaleX(${frac})`;
      t.barEl.classList.toggle("is-low", left < 4);
    }
    if (t.numEl) t.numEl.textContent = Math.ceil(left);
  }
  requestAnimationFrame(loop);
})();

// ----- lobby ------------------------------------------------------------------------
function lobbyScreen() {
  const seats = h("div.seats");
  const issues = h("div.issues");
  const cats = h("div.lobby-cats");
  const mode = h("span.chip.mode-chip");
  const el = h("div.lobby",
    h("div.lobby-brand",
      h("div.logo", h("span.logo-dice", "🎲"), h("span", "Family", h("b", "Game"))),
      h("p.lobby-tag", "Todos responden a la vez desde su móvil")),
    h("div.join-card",
      h("img.qr", { src: "/qr.svg", alt: "Código QR para entrar" }),
      h("div", h("p.join-title", "Escanea para jugar"), h("p.join-url", info.joinUrl || location.origin), mode)),
    seats, cats, issues);

  return {
    el,
    update(s) {
      fill(seats, Array.from({ length: s.maxPlayers }, (_, i) => {
        const p = s.players[i];
        if (!p) return h("div.seat.is-empty", h("span.seat-ring"), h("span.seat-name", "Libre"));
        return h("div.seat", { style: { "--c": p.color } },
          avatar(p, 132), h("span.seat-name", nameTag(p)),
          p.host ? h("span.seat-badge", "👑 Anfitrión") : null,
          !p.connected ? h("span.seat-badge.is-off", "Desconectado") : null);
      }));
      mode.textContent = s.saved
        ? `💾 Partida guardada · ronda ${s.saved.round} · el anfitrión puede continuarla`
        : modeText(s.settings);
      const enabled = s.categories.filter((c) => c.enabled && !c.specialist);
      const specialists = s.categories.filter(c => c.enabled && c.specialist && c.available);
      const total = enabled.reduce((n, c) => n + c.count, 0);
      fill(cats,
        h("p.cats-title", `${enabled.length} categorías · ${total} preguntas${s.settings.picks && specialists.length ? " · 🎓 " + specialists.length + " especialidades" : ""}`),
        h("div.cat-strip", enabled.map((c) => h("span.cat-chip", { style: { "--cc": c.color } }, c.icon, " ", c.name, h("small", c.count)))));
      const problems = [];
      for (const err of info.typeErrors || []) problems.push(["⚠️", err]);
      for (const c of s.categories) {
        if (c.errorCount) problems.push(["📄", `${c.file}: ${c.errorCount} ${c.errorCount === 1 ? "error" : "errores"} — ${c.errors[0]}`]);
        else if (!c.playable && c.unavailable) problems.push(["📵", `${c.icon} ${c.name}: no disponible (${c.unavailableReasons.join(", ")})`]);
        else if (c.unavailable) problems.push(["📵", `${c.icon} ${c.name}: ${c.unavailable} preguntas no disponibles (${c.unavailableReasons.join(", ")})`]);
      }
      issues.hidden = !problems.length;
      fill(issues, problems.slice(0, 5).map(([icon, text]) => h("p", h("span", icon), " ", text)),
        problems.length > 5 ? h("p.more", `y ${problems.length - 5} avisos más`) : null);
    },
  };
}

// ----- ranking (used while choosing the category) ----------------------------------------------
function rankRows(s, { compact = false } = {}) {
  const order = s.ranking.map(playerById).filter(Boolean);
  return order.map((p, i) => {
    const badges = [];
    if (!p.connected) badges.push(h("span.badge.b-off", "off"));
    const closed = s.settings.mode === "categories" || p.closed.length
      ? h("span.closed", p.closed.map((cid) => { const c = catById(cid); return h("span.closed-dot", { style: { "--cc": c?.color || "#888" }, title: c?.name }, c?.icon || "•"); }))
      : null;
    return h("div.rank-row", { style: { "--c": p.color }, class: s.chooserId === p.id ? "is-chooser" : "" },
      h("span.rank-pos", s.ranks[p.id]), avatar(p, compact ? 48 : 56),
      h("span.rank-name", nameTag(p), badges, closed),
      h("span.rank-pts", fmt(p.points)));
  });
}

// ----- choosing a category ----------------------------------------------------------------
function choosingScreen() {
  let stage = null; // choice stage (wheel/coin/...) kept across state updates so animations survive
  let stageSig = "";
  const rank = h("div.rank");
  const panel = h("div.panel");
  const round = h("p.round-info");
  const el = h("div.choosing", h("div.center-left", round, rank), panel);

  function roundText(s) {
    const r = s.round;
    return r.rounds ? `Ronda ${r.round} de ${r.rounds}` : `Ronda ${r.round} · ${modeText(s.settings)}`;
  }

  return {
    el,
    update(s) {
      round.textContent = roundText(s);
      fill(rank, rankRows(s, { compact: s.players.length > 5 }));
      if (s.phase !== "choosing") return;
      if (s.pausedReason === "noQuestions") {
        timers.clear();
        stage?.destroy();
        stage = null;
        stageSig = "";
        fill(panel);
        return;
      }
      const chooser = playerById(s.chooserId);
      const num = h("span.big-timer");
      const bar = h("div.timebar", h("i"));
      const c = choiceOf(s);
      const actor = playerById(c.actorId);
      if (!stage || stageSig !== `${c.mechanic}:${c.introUntil}`) {
        stage?.destroy();
        stageSig = `${c.mechanic}:${c.introUntil}`;
        stage = choiceStage({
          size: "big", catById, playerById, play: (n) => sound.play(n),
          body: (ch) => h("div.offer", ch.mechanic === "rival"
            ? [h("p.rival-line", "😈 ", actor ? nameTag(actor) : "Alguien", " está eligiendo por ", chooser ? nameTag(chooser) : "ti", "…")]
            : [],
          ch.offered.map((id) => {
            const cat = catById(id);
            return cat && h("span.cat-chip.big", { dataset: { cat: id }, style: { "--cc": cat.color } }, cat.icon, " ", cat.name);
          })),
        });
      }
      stage.update(c);
      fill(panel,
        chooser
          ? h("div.choose-head", avatar(chooser, 96), h("div", h("p.kicker", "Elige categoría"), h("p.choose-name", nameTag(chooser))), num)
          : h("div.choose-head", h("p.choose-name", "Categoría al azar…"), num),
        bar, stage.el);
      timers.clear();
      timer(bar, num, () => [s.deadline - (chooser ? s.chooseTime : 1.5), s.deadline]);
    },
    destroy() { timers.clear(); stage?.destroy(); },
  };
}

// ----- personal categories: picking screen and specialist round ------------------------------------
const tasteMark = (r) => r?.taste === "estrella" ? h("span.taste.t-estrella", { title: "Categoría estrella" }, "⭐")
  : r?.taste === "peor" ? h("span.taste.t-peor", { title: "Peor categoría" }, "👎") : null;

function pickingScreen() {
  let total = 1;
  const num = h("span.q-timer");
  const bar = h("div.timebar.q-bar", h("i"));
  const grid = h("div.pick-grid");
  const rules = h("div.pick-rules");
  const el = h("main.picking", h("header.pick-head", h("div", h("p.kicker", "Antes de empezar"), h("h1", "Elegid vuestras categorías")), num), bar, rules, grid);
  const pick = (mark, id) => {
    const c = id && catById(id);
    return h("span.pick-slot", { class: c ? "is-set" : "", style: { "--cc": c?.color || "#888" } }, mark, " ", c ? [c.icon, " ", c.name] : "pensando…");
  };
  return {
    el,
    update(s) {
      total = Math.max(total, secondsLeft(s.deadline));
      timers.clear();
      timer(bar, num, () => [s.deadline - total, s.deadline]);
      const eligible = new Set(s.categories.filter(c => c.tasteEligible).map(c => c.id));
      const hasTaste = eligible.size >= 2;
      const specs = new Set(s.categories.filter(c => c.specialist && c.enabled && c.available && !c.special).map(c => c.id));
      const hasSpec = specs.size > 0;
      fill(rules,
        hasTaste && h("p", h("b", "⭐ Estrella"), " aciertas ×1,5 · fallas −50 %"),
        hasTaste && h("p", h("b", "👎 Peor"), " aciertas ×0,5 · fallas +25 %"),
        hasSpec && h("p", h("b", "🎓 Especialidad"), " preguntas de nicho solo para ti"));
      fill(grid, s.players.map((p) => {
        const ready = (!hasTaste || (eligible.has(p.star) && eligible.has(p.worst))) && (!hasSpec || specs.has(p.specialist));
        return h("div.pick-card", { style: { "--c": p.color }, class: ready ? "is-ready" : "" },
          h("div.pick-who", avatar(p, 72), h("span.pick-name", nameTag(p)), h("span.pick-tick", ready ? "✓" : "")),
          hasTaste && pick("⭐", eligible.has(p.star) && p.star), hasTaste && pick("👎", eligible.has(p.worst) && p.worst),
          hasSpec && pick("🎓", specs.has(p.specialist) && p.specialist));
      }));
    },
    destroy() { timers.clear(); },
  };
}

function specialistScreen() {
  const num = h("span.q-timer");
  const bar = h("div.timebar.q-bar", h("i"));
  const meta = h("span.q-meta");
  const parts = h("div.spec-parts");
  const resting = h("p.spec-rest");
  const el = h("div.spec", h("header.q-head", h("span.cat-chip.big", { style: { "--cc": "var(--accent)" } }, "🎓 Ronda de especialistas"), meta, num), bar,
    h("p.spec-sub", "Cada uno responde en su móvil"), parts, resting);

  const answerText = (a) => typeof a === "string" ? a : "";
  const solutionText = (sol) => typeof sol === "string" ? sol : typeof sol?.text === "string" ? sol.text : "";
  function playerLine(s, p, rp) {
    const r = s.reveal?.results?.[p.id];
    let status;
    if (r) {
      const total = (r.points || 0) + (r.bonus || 0);
      status = r.exempt ? h("span.st.st-skip", "—")
        : h(r.correct || total > 0 ? "span.st.st-good" : "span.st.st-bad", r.correct || total ? `${total >= 0 ? "+" : "−"}${fmt(Math.abs(total))}` : r.answered ? "✗" : "⏱");
    } else status = p.answered ? h("span.st.st-done", "✓") : h("span.st.st-wait", h("i"), h("i"), h("i"));
    const ans = s.reveal ? (rp?.answerTexts?.[p.id] ?? answerText(s.reveal.answers?.[p.id])) : "";
    return h("div.spec-player", { style: { "--c": p.color }, class: r?.correct ? "is-good" : r ? "is-bad" : p.answered ? "is-done" : "" },
      avatar(p, 56), h("span.spec-pname", nameTag(p), tasteMark(r), ans ? h("small", ans) : null), status);
  }
  return {
    el,
    update(s) {
      const q = s.question;
      meta.textContent = `Pregunta ${q.number}` + (s.round.rounds ? ` · Ronda ${s.round.round}/${s.round.rounds}` : "");
      timers.clear();
      if (s.phase === "reading") timer(bar, num, () => [q.openAt - q.read, q.openAt]);
      else if (s.phase === "answering") timer(bar, num, () => [q.openAt, q.deadline]);
      else { num.textContent = ""; bar.firstChild.style.transform = "scaleX(0)"; }
      const rev = s.phase === "reveal" ? s.reveal?.parts || [] : [];
      fill(parts, (q.parts || []).map((part, i) => {
        const rp = rev.find((x) => x.category?.id === part.category.id) || rev[i];
        const c = part.category;
        return h("section.spec-part", { style: { "--cc": c.color } },
          h("div.spec-part-head", h("span.cat-chip.big", { style: { "--cc": c.color } }, c.icon, " ", c.name), h("small", part.title)),
          rp?.prompt ? h("p.spec-prompt", rp.prompt) : null,
          part.players.map(playerById).filter(Boolean).map((p) => playerLine(s, p, rp)),
          solutionText(rp?.solution) ? h("p.spec-solution", "✔ ", solutionText(rp.solution)) : null,
          rp?.explanation ? h("p.spec-explain", "💡 ", rp.explanation) : null);
      }));
      const rest = (q.resting || []).map(playerById).filter(Boolean);
      fill(resting, rest.length ? ["😴 Descansan: ", rest.map((p, i) => [i ? ", " : "", nameTag(p)])] : null);
      resting.hidden = !rest.length;
    },
    destroy() { timers.clear(); },
  };
}

// ----- question -------------------------------------------------------------------------
function briefingScreen() {
  const q = state.question;
  const cat = q.category;
  const foot = h("footer");
  const el = h("main.briefing", { style: { "--cc": cat.color } },
    h("div.brief-top", h("span", cat.icon, " ", cat.name),
      h("span", q.tiebreak ? "Desempate" : "Pregunta " + q.number)),
    h("h1", q.title),
    h("div.brief-steps", q.rules.map((rule, i) =>
      h("div.brief-step", h("b", i + 1), h("span", rule)))),
    foot);
  return { el, update(s) {
    const host = playerById(s.hostId);
    fill(foot, h("strong", q.unlimited ? "Sin límite de tiempo" : q.time + " s para responder"),
      q.advance === "auto" ? "Empezamos en unos segundos" : host && h("span", nameTag(host), ", pulsa «Empezar» cuando estéis listos"));
  } };
}

// ----- interlude: scoreboard after each question, with awards at the end of a round ---------------
const AWARDS = {
  puntos: ["🏆", "Más puntos de la ronda", (v) => `${fmt(v)} pts`],
  aciertos: ["🎯", "Más aciertos", (v) => `${v} ${v === 1 ? "acierto" : "aciertos"}`],
  rapido: ["⚡", "Velocidad punta", (v) => `${v} ${v === 1 ? "vez" : "veces"} el más rápido`],
  gafe: ["🙈", "Gafe oficial", (v) => `${v} ${v === 1 ? "fallo" : "fallos"}`],
};

function interludeScreen() {
  let disposed = false;
  let sig = "";
  let animated = false;
  const title = h("h1");
  const list = h("div.il-list");
  const awardsEl = h("div.il-awards");
  const foot = h("footer");
  const el = h("main.interlude", title, list, awardsEl, foot);

  // FLIP: rows are laid out in the new order, drawn first at the old one, then slid into place
  function flip(changes) {
    const rows = [...list.children];
    if (rows.length < 2) return;
    const pitch = rows[1].offsetTop - rows[0].offsetTop;
    rows.forEach((row) => {
      const ch = changes[row.dataset.pid];
      const d = ch ? ch.from - ch.to : 0;
      row.style.transition = "none";
      row.style.transform = `translateY(${d * pitch}px)`;
      row.style.zIndex = d > 0 ? 1 : 0;
    });
    void list.offsetWidth;
    setTimeout(() => {
      if (disposed) return;
      rows.forEach((row) => {
        row.style.transition = "transform 700ms var(--ease)";
        row.style.transform = "";
      });
    }, 600);
  }

  return {
    el,
    update(s) {
      const il = s.interlude || { round: s.round.round, roundEnd: false, changes: {}, awards: [] };
      const changes = il.changes || {};
      title.textContent = il.roundEnd ? `Fin de la ronda ${il.round}` : "Marcador";
      el.classList.toggle("is-compact", s.players.length > 5);
      const size = s.players.length > 5 ? 50 : 64;
      const newSig = s.ranking.map((id) => { const p = playerById(id); return `${id}:${p?.points}:${p?.streak}`; }).join(",") + il.round;
      if (newSig !== sig) {
        sig = newSig;
        fill(list, s.ranking.map(playerById).filter(Boolean).map((p, i) => {
          const ch = changes[p.id];
          const moved = ch ? ch.from - ch.to : 0;
          const streak = p.streak || 0;
          return h("div.il-row", { dataset: { pid: p.id }, style: { "--c": p.color }, class: s.chooserId === p.id ? "is-chooser" : "" },
            h("span.il-pos", ch ? ch.to : s.ranks[p.id]), avatar(p, size),  // ties share the place
            h("span.il-name", nameTag(p), tasteMark(s.reveal?.results?.[p.id]),
              streak >= 3 ? h("span.il-streak.is-hot", "🔥", streak) : null,
              streak <= -3 ? h("span.il-streak.is-cold", "❄", -streak) : null),
            ch && ch.gained ? h("span.il-gain", (ch.gained > 0 ? "+" : "−") + fmt(Math.abs(ch.gained))) : h("span"),
            h(moved > 0 ? "span.il-move.up" : moved < 0 ? "span.il-move.down" : "span.il-move", moved > 0 ? "▲" + moved : moved < 0 ? "▼" + -moved : ""),
            h("span.il-pts", fmt(p.points)));
        }));
        if (!animated) { animated = true; flip(changes); }
      }
      const awards = il.roundEnd ? (il.awards || []).filter((a) => AWARDS[a.kind] && playerById(a.player)) : [];
      fill(awardsEl, awards.map((a) => {
        const [icon, label, text] = AWARDS[a.kind];
        const p = playerById(a.player);
        return h("div.il-award", { class: "k-" + a.kind },
          h("span.il-award-icon", icon),
          h("div.il-award-body", h("small", label), h("div.il-award-who", avatar(p, 52), nameTag(p)), h("b", text(a.value))));
      }));
      awardsEl.hidden = !awards.length;
      const nextP = playerById(s.nextChooser) || playerById(s.hostId);
      fill(foot,
        nextP ? h("span", "Le toca elegir a ", h("b", nameTag(nextP))) : h("span"),
        s.waitingNext && nextP ? h("span.il-wait", "Esperando a que ", nameTag(nextP), " o el anfitrión pulse «Continuar»") : h("span"));
    },
    destroy() { disposed = true; },
  };
}

function questionScreen() {
  let disposed = false;
  let mod = null;
  let loading = false;
  let revealed = false;
  const s0 = state;
  const q = s0.question;
  const cat = q.category;
  const num = h("span.q-timer");
  const bar = h("div.timebar.q-bar", h("i"));
  const canvas = h("div.q-canvas");
  const side = h("aside.q-side");
  const explain = h("p.q-explain");
  const prompt = h("h1.q-prompt", q.prompt);
  const flash = q.flash ? h("p.q-flash", "⚡ ¡Pregunta relámpago! ", h("small", `Solo ${q.time} s para responder`)) : null;
  const meta = h("span.q-meta", q.tiebreak ? "⚡ Desempate" : `Pregunta ${q.number}` + (q.flash ? " · ⚡ Relámpago" : "") + (s0.round.rounds ? ` · Ronda ${s0.round.round}/${s0.round.rounds}` : ""));
  const pts = h("span.q-points", q.tiebreak ? "" : `${q.points} pts`);
  const about = h("p.q-about"); // questions about a player: who they are about and what is going on
  const main = h("main.q-main", flash, prompt, about, q.image ? h("img.q-image", { src: q.image, alt: "" }) : null, canvas, explain);
  const el = h("div.qscreen", { style: { "--cc": cat.color } },
    h("header.q-head", h("span.cat-chip.big", { style: { "--cc": cat.color } }, cat.icon, " ", cat.name), meta, pts, num),
    bar, main, side);

  async function ensureModule(s) {
    if (mod || loading) return;
    loading = true;
    try {
      const m = await loadType(q.type, "tv", info.types);
      if (disposed) return;
      mod = m.renderTV(canvas, q, ctx());
    } catch (err) {
      console.error(err);
      canvas.append(h("p.q-error", "No se pudo cargar este tipo de pregunta en la tele"));
      mod = { reveal() {}, destroy() {} };
    }
    loading = false;
    update(state);
  }

  function ctx() {
    return { h, fmt, snap, avatar, OPTION_COLORS, OPTION_LETTERS, mapsKey: info.mapsKey, players: state.players,
      get volume() { return state.settings.volume / 100; }, muted: sound.muted };
  }

  function sideRows(s) {
    const res = s.reveal?.results || {};
    const ids = s.question.tiebreak ? s.tiebreakPlayers : s.ranking;
    return ids.map(playerById).filter(Boolean).map((p) => {
      let status;
      const r = res[p.id];
      const isSubject = p.id === s.question.subject;
      if (r) {
        if (r.exempt) status = h("span.st.st-skip", "—");
        else if (isSubject || (!q.tiebreak && (r.points || r.bonus))) {
          const total = r.points + r.bonus;
          status = h(total >= 0 ? "span.st.st-good" : "span.st.st-bad", `${total >= 0 ? "+" : "−"}${Math.abs(total)}`);
        } else if (r.correct) status = h("span.st.st-good", q.tiebreak ? "✓" : `+${r.points + Math.max(0, r.bonus)}`);
        else status = h("span.st.st-bad", r.answered ? "✗" : "⏱");
      } else if (!p.participant) status = h("span.st.st-skip", "espera");
      else if (p.exempt) status = h("span.st.st-skip", "exento");
      else if (s.question.stage === "subject" && !isSubject) status = h("span.st.st-skip", "espera");
      else if (p.answered) status = h("span.st.st-done", isSubject ? "🔒" : "✓");
      else status = h("span.st.st-wait", h("i"), h("i"), h("i"));
      const marks = [];
      if (r?.closed) marks.push(h("span.badge.b-subject", "🔒"));
      if (isSubject) marks.push(h("span.badge.b-subject", "🎯"));
      return h("div.side-row", { style: { "--c": p.color }, class: r?.correct ? "is-good" : r ? "is-bad" : p.answered ? "is-done" : "" },
        avatar(p, 58), h("span.side-name", nameTag(p), marks, tasteMark(r)), status);
    });
  }

  function aboutLine(s) {
    const subject = s.question.subject ? playerById(s.question.subject) : null;
    if (!subject) return null;
    if (s.reveal?.void) return h("span", "Pregunta anulada: ", nameTag(subject), " no eligió");
    if (s.phase === "reveal") return h("span", "Lo que eligió ", nameTag(subject), ":");
    if (s.phase === "reading") return h("span", avatar(subject, 64), " Pregunta sobre ", nameTag(subject));
    if (s.question.stage === "subject") return h("span", avatar(subject, 64), " ", nameTag(subject), " elige en secreto…");
    return h("span", avatar(subject, 64), " ¿Qué habrá elegido ", nameTag(subject), "? ¡Adivinad!");
  }

  function update(s) {
    if (disposed || !s.question) return;
    Object.assign(q, s.question);
    el.classList.toggle("is-reading", s.phase === "reading");
    el.classList.toggle("is-reveal", s.phase === "reveal");
    fill(side, h("p.side-title", s.phase === "reveal" ? "Resultados" : "Respuestas"), sideRows(s));
    if (q.family) {
      fill(meta, q.tiebreak ? "Desempate" : "Pregunta " + q.number,
        "   ·   ", { reading: "Leemos juntos", answering: "Responde en el móvil", reveal: "Solución" }[s.phase]);
      if (s.phase === "reading") side.append(h("p.side-next", "Espera a que aparezcan los controles en tu móvil."));
    }
    const closed = Object.values(s.reveal?.results || {}).filter(r => r.closed);
    if (closed.length) side.append(h("p.close-note", "🔒 Categoría cerrada · +100"));
    fill(about, aboutLine(s));
    timers.clear();
    if (s.phase === "reading") timer(bar, num, () => [s.question.openAt - s.question.read, s.question.openAt]);
    if (s.phase === "answering") timer(bar, num, () => [s.question.openAt, s.question.deadline]);
    if (s.phase === "reveal") { num.textContent = ""; bar.firstChild.style.transform = "scaleX(0)"; }
    if (s.phase !== "reading") ensureModule(s);
    if (s.phase === "reveal" && mod && !revealed && s.reveal) {
      revealed = true;
      mod.reveal(s.reveal, s.players);
      if (s.reveal.explanation) explain.textContent = "💡 " + s.reveal.explanation;
    }
  }

  return { el, update, destroy() { disposed = true; timers.clear(); mod?.destroy?.(); } };
}

// ----- tie-break intro -------------------------------------------------------------------
function tiebreakScreen() {
  const faces = h("div.tb-faces");
  const el = h("div.tiebreak", h("p.kicker", "Hay empate"), h("h1.tb-title", "¡Desempate!"), faces,
    h("p.tb-rule", state.settings.answerTime === "unlimited" || state.settings.speedBonus === "off"
      ? "Gana quien acierte o más se acerque. La rapidez no cuenta."
      : "Gana quien acierte o más se acerque. A igual precisión gana la respuesta más rápida."));
  return {
    el,
    update(s) {
      fill(faces, s.tiebreakPlayers.map(playerById).filter(Boolean).map((p) =>
        h("div.tb-face", avatar(p, 150), nameTag(p), h("small", `${fmt(p.points)} pts`))));
    },
  };
}

// ----- podium ---------------------------------------------------------------------------
function finishedScreen() {
  const el = h("div.finished");
  return {
    el,
    update(s) {
      if (s.ceremonyPage >= 0) {
        const card = ceremonyScreen(s, { h, playerById });
        fill(el, card);
        // Long shared prizes must fit the fixed TV stage, even with six long names.
        for (let size = 32; card.scrollHeight > card.clientHeight + 1 && size >= 18; size -= 2) {
          card.style.fontSize = size + "px";
        }
        return;
      }
      const ranked = s.ranking.map(playerById).filter(Boolean);
      const winners = s.winners.map(playerById).filter(Boolean);
      const podium = [ranked[1], ranked[0], ranked[2]];
      const heights = [300, 400, 220];
      fill(el,
        h("p.kicker", "Fin de la partida"),
        h("h1.win-title", winners.length > 1 ? "¡Victoria compartida!" : "¡Tenemos ganador!"),
        h("div.podium", podium.map((p, i) => p ? h("div.step", { style: { "--c": p.color, "--hgt": heights[i] + "px" }, class: s.winners.includes(p.id) ? "is-winner" : "" },
          s.winners.includes(p.id) ? h("span.crown", "👑") : null,
          avatar(p, i === 1 ? 170 : 130), h("span.step-name", nameTag(p)),
          h("div.step-block", h("b", s.ranks[p.id]), h("span", `${fmt(p.points)} pts`), h("small", `${p.correct}/${p.asked} aciertos`)))
          : h("div.step.is-empty"))),
        ranked.length > 3 ? h("div.rest", ranked.slice(3).map((p, i) => h("span.rest-item", `${s.ranks[p.id]}.`, avatar(p, 44), nameTag(p), h("small", fmt(p.points))))) : null,
        h("p.finish-hint", "El anfitrión puede abrir los premios y el resumen desde su móvil"));
    },
  };
}
