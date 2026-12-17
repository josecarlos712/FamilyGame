// The presenter's voice (TV only): Alicia's recorded clips and nothing else.
//
// Only lines with a recording ({id, audio: true}, served by /voz/<id>) are spoken. Lines without one
// (plain strings, or {text, audio: false}) are skipped in silence: there is no browser voice (the
// speechSynthesis fallback was removed on purpose). A clip that fails to load is skipped too.
//
//   voice.say(lines)       cancel everything, then play lines in order
//   voice.queue(line)      append one more line ({pause: ms} = a short silence)
//   voice.playable(line)   true if the line has a recording (it would be heard)
//   voice.stop()           silence and empty the queue
//   voice.setEnabled(on)   off = stop and ignore everything
//   voice.setVolume(0..1)  voice.setMuted(bool) for the local mute (key M)
//   voice.speaking         true while anything is playing; voice.onstart / voice.onend callbacks
//
// Browsers only allow audio after a click or key press: lines that arrive before that are dropped
// (stale speech would be worse than silence).
import { sound } from "./sound.js";

let enabled = true;
let muted = false;
let volume = 0.7;
let unlocked = false;
let token = 0; // bumped by stop(): callbacks of older clips are ignored
let items = [];
let busy = false;
let audioEl = null;

const unlockNow = () => { unlocked = true; };
if (navigator.userActivation?.hasBeenActive) unlocked = true;
for (const ev of ["pointerdown", "keydown", "touchstart"]) addEventListener(ev, unlockNow, { passive: true });
sound.onLock((blocked) => { if (!blocked) unlocked = true; });

function level() { return muted ? 0 : volume; }

function playable(line) {
  return !!(line && typeof line === "object" && line.audio && line.id);
}

function finish(t) {
  if (t !== token) return;
  busy = false;
  pump();
}

function playClip(item, t, done) {
  audioEl = new Audio(`/voz/${encodeURIComponent(item.id)}`);
  audioEl.volume = level();
  const a = audioEl;
  a.onended = () => { if (t === token) done(); };
  a.onerror = () => { if (t === token) done(); }; // no recording after all: say nothing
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
  else playClip(item, t, done);
}

export const voice = {
  speaking: false,
  get enabled() { return enabled; },
  get locked() { return !unlocked; },
  get audible() { return enabled && unlocked && level() > 0; },
  get queued() { return items.length; },
  get voiceName() { return "Alicia (grabada)"; },
  onstart: null,
  onend: null,
  playable,
  say(lines) {
    voice.stop();
    for (const l of lines || []) voice.queue(l);
  },
  queue(line) {
    if (!enabled || !unlocked || !line) return;
    if (line.pause) {
      // a pause only makes sense between clips: skip it when nothing is playing or waiting
      if (!busy && !items.length) return;
      items.push({ pause: line.pause });
    } else if (playable(line)) items.push(line);
    else return;
    pump();
  },
  stop() {
    token++;
    items = [];
    busy = false;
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
