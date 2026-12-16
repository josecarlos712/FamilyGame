// Speech bubble of the presenter: shows her lines one after another, typed out at ~14 characters
// per second. Lives in its own layer (scaled like the stage); body[data-bubble] tells the CSS
// whether it is showing and how much room it needs ("big", "compact" or "brief").
import { h } from "./ui.js";

const CPS = 14;
const LINGER = 3000; // after the last line is complete
const GAP = 700; // between lines

export function createBubble() {
  const text = h("p.pres-text");
  const el = h("div.pres-bubble", { hidden: true },
    h("span.pres-label", h("span.pres-icon", "🎙"), "Alicia"), text);
  const layer = h("div.stage-layer", el);
  document.body.append(layer);

  let lines = [];
  let index = 0;
  let start = 0;
  let timer = 0;
  let mode = "big";
  let enabled = true;

  function paint() {
    document.body.dataset.bubble = el.hidden ? "" : mode;
    el.dataset.mode = mode;
  }

  function hide() {
    clearTimeout(timer);
    clearInterval(timer);
    lines = [];
    el.hidden = true;
    paint();
  }

  function tick() {
    const line = lines[index];
    const reduced = document.documentElement.dataset.motion === "reduced";
    const shown = reduced ? line.length : Math.floor(((performance.now() - start) / 1000) * CPS);
    text.textContent = line.slice(0, shown);
    if (shown < line.length) return;
    clearInterval(timer);
    text.textContent = line;
    const last = index === lines.length - 1;
    timer = setTimeout(() => (last ? hide() : playLine(index + 1)), (last ? LINGER : GAP) + (reduced ? line.length * 1000 / CPS : 0));
  }

  function playLine(i) {
    index = i;
    start = performance.now();
    text.textContent = "";
    el.hidden = false;
    el.classList.remove("is-new");
    void el.offsetWidth; // restart the pop-in animation
    el.classList.add("is-new");
    paint();
    clearInterval(timer);
    timer = setInterval(tick, 60);
  }

  return {
    /** Replace whatever is showing with these lines (strings). */
    show(next) {
      hide();
      lines = next.filter(Boolean);
      if (enabled && lines.length) playLine(0);
    },
    hide,
    /** Hide while off (presenter disabled or lobby). */
    setEnabled(on) { enabled = on; if (!on) hide(); },
    setMode(next) { mode = next; paint(); },
  };
}
