// The presenter's voice (TV only): speechSynthesis, or a recorded clip for lines with audio: true.
//
//   voice.say(lines)       cancel everything, then speak lines in order ({id, text, audio} or plain strings)
//   voice.queue(text)      append one more thing to say ({pause: ms} = a short silence)
//   voice.stop()           silence and empty the queue
//   voice.setEnabled(on)   off = stop and ignore everything
//   voice.setVolume(0..1)  voice.setMuted(bool) for the local mute (key M)
//   voice.speaking         true while anything is being said; voice.onstart / voice.onend callbacks
//
// Browsers only allow speech after a click or key press: lines that arrive before that are dropped
// (stale speech would be worse than silence).
import { sound } from "./sound.js";

const synth = window.speechSynthesis || null;
const GOOD_NAMES = /helena|laura|elvira|luc[ií]a|google espa[ñn]ol/i;

let enabled = true;
let muted = false;
let volume = 0.7;
let unlocked = false;
let chosen = null;
let token = 0; // bumped by stop(): callbacks of older utterances are ignored
let items = [];
let busy = false;
let audioEl = null;
const keep = new Set(); // utterances must stay referenced or Chrome may drop their events

function pickVoice() {
  const all = synth ? synth.getVoices() : [];
  const es = all.filter((v) => /^es([-_]|$)/i.test(v.lang));
  const spain = es.filter((v) => /^es[-_]ES$/i.test(v.lang));
  chosen = spain.find((v) => GOOD_NAMES.test(v.name)) || es.find((v) => GOOD_NAMES.test(v.name))
    || spain[0] || es[0] || null;
}
if (synth) {
  pickVoice();
  synth.addEventListener?.("voiceschanged", pickVoice);
}

const unlockNow = () => { unlocked = true; };
if (navigator.userActivation?.hasBeenActive) unlocked = true;
for (const ev of ["pointerdown", "keydown", "touchstart"]) addEventListener(ev, unlockNow, { passive: true });
sound.onLock((blocked) => { if (!blocked) unlocked = true; });

/** Split into sentences: long utterances get cut off by Chrome. */
// Short words that end in a dot without ending the sentence ("Mambo No. 5", "J. R. R. Tolkien").
const ABBR = /(?:^|[\s(«"])(?:n[oº]|núm|sr|sra|srta|dr|dra|ud|uds|etc|p[aá]g|vol|cap|st|mr|mrs|ms|jr|vs|av|[a-záéíóúñ])$/i;

// Split into sentences only where a new one clearly starts (capital letter, ¿ or ¡ after the stop).
export function sentences(text) {
  const s = String(text);
  const out = [];
  let start = 0;
  for (const m of s.matchAll(/[.!?…]+(?=\s+["«“'(¿¡]?[A-ZÁÉÍÓÚÜÑ¿¡])/g)) {
    if (m[0] === "." && ABBR.test(s.slice(start, m.index))) continue;
    const end = m.index + m[0].length;
    out.push(s.slice(start, end));
    start = end;
  }
  out.push(s.slice(start));
  return out.map((x) => x.trim()).filter(Boolean);
}

function level() { return muted ? 0 : volume; }

function finish(t) {
  if (t !== token) return;
  busy = false;
  pump();
}

function speakText(text, t, done) {
  const parts = sentences(text);
  const next = () => {
    if (t !== token) return;
    const part = parts.shift();
    if (part === undefined) { done(); return; }
    const u = new SpeechSynthesisUtterance(part);
    if (chosen) { u.voice = chosen; u.lang = chosen.lang; } else u.lang = "es-ES";
    u.rate = 1.05;
    u.pitch = 1.15;
    u.volume = level();
    let over = false;
    let dog = 0;
    const end = () => { if (over) return; over = true; clearTimeout(dog); keep.delete(u); next(); };
    u.onend = end;
    u.onerror = end;
    keep.add(u);
    // Chrome drops an utterance spoken in the same tick as cancel(): speak one tick later.
    setTimeout(() => {
      if (t !== token) return;
      if (!chosen) pickVoice();
      if (chosen && !u.voice) { u.voice = chosen; u.lang = chosen.lang; }
      synth.resume();
      synth.speak(u);
      // if Chrome never fires onend/onerror, don't block the queue forever
      dog = setTimeout(end, 4000 + part.length * 150);
    }, 0);
  };
  next();
}

function playClip(item, t, done) {
  audioEl = new Audio(`/voz/${encodeURIComponent(item.id)}`);
  audioEl.volume = level();
  const a = audioEl;
  a.onended = () => { if (t === token) done(); };
  a.onerror = () => { if (t === token) (synth && item.text ? speakText(item.text, t, done) : done()); };
  a.play().catch(() => a.onerror());
}

function pump() {
  if (busy || !enabled || !items.length) {
    if (!busy && voice.speaking) { voice.speaking = false; voice.onend?.(); }
    return;
  }
  const item = items.shift();
  busy = true;
  if (!voice.speaking) { voice.speaking = true; voice.onstart?.(); }
  const t = token;
  const done = () => finish(t);
  if (item.pause) setTimeout(() => { if (t === token) done(); }, item.pause);
  else if (item.audio && item.id) playClip(item, t, done);
  else if (synth && item.text) speakText(item.text, t, done);
  else done();
}

export const voice = {
  speaking: false,
  get enabled() { return enabled; },
  get locked() { return !unlocked; },
  get audible() { return enabled && unlocked && level() > 0 && !!synth; },
  get queued() { return items.length; },
  get voiceName() { return chosen ? chosen.name : null; },
  onstart: null,
  onend: null,
  say(lines) {
    voice.stop();
    for (const l of lines || []) voice.queue(l);
  },
  queue(line) {
    const item = typeof line === "string" ? { text: line } : line;
    if (!enabled || !unlocked || (!item?.text && !item?.audio && !item?.pause)) return;
    items.push(item);
    pump();
  },
  stop() {
    token++;
    items = [];
    busy = false;
    keep.clear();
    if (synth) synth.cancel();
    if (audioEl) { audioEl.onended = audioEl.onerror = null; audioEl.pause(); audioEl = null; }
    if (voice.speaking) { voice.speaking = false; voice.onend?.(); }
  },
  setEnabled(on) {
    enabled = !!on;
    if (!enabled) voice.stop();
  },
  setVolume(v) {
    volume = Math.max(0, Math.min(1, v));
    if (audioEl) audioEl.volume = level();
  },
  setMuted(on) {
    muted = !!on;
    if (audioEl) audioEl.volume = level();
    if (muted) voice.stop();
  },
};
