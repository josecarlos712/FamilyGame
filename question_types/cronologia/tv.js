import { card } from "./common.js";
import { showTimeline } from "./phone.js";

export function renderTV(canvas, q, ctx) {
  canvas.classList.add("qt-saber-tv");
  canvas.append(ctx.h("div.qt-saber-stack", q.data.cards.map(text => card(ctx, text))));
  return {
    reveal(reveal) { showTimeline(canvas, ctx, reveal.solution); },
    destroy() { canvas.classList.remove("qt-saber-tv"); },
  };
}
