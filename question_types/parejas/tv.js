import { card } from "../cronologia/common.js";
import { showPairs } from "./phone.js";

export function renderTV(canvas, q, ctx) {
  canvas.classList.add("qt-saber-tv");
  const column = items => ctx.h("div.qt-saber-stack", items.map(text => card(ctx, text)));
  canvas.append(ctx.h("div.qt-saber-pair", column(q.data.left), column(q.data.right)));
  return {
    reveal(reveal) { showPairs(canvas, ctx, reveal.solution); },
    destroy() { canvas.classList.remove("qt-saber-tv"); },
  };
}
