import { card } from "../cronologia/common.js";
import { showGroups } from "./phone.js";

export function renderTV(canvas, q, ctx) {
  canvas.classList.add("qt-saber-tv");
  canvas.append(ctx.h("div.qt-saber-stack",
    ctx.h("div.qt-saber-pair", q.data.groups.map((group, i) =>
      card(ctx, i ? `${group} →` : `← ${group}`))),
    ctx.h("div.qt-saber-pair", q.data.cards.map(text => card(ctx, text))),
  ));
  return {
    reveal(reveal) { showGroups(canvas, ctx, reveal.solution); },
    destroy() { canvas.classList.remove("qt-saber-tv"); },
  };
}
