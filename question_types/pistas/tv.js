import { serverNow } from "/static/js/ui.js";
import { card } from "../cronologia/common.js";

export function renderTV(canvas, q, ctx) {
  canvas.classList.add("qt-saber-tv");
  const stack = ctx.h("div.qt-saber-stack");
  canvas.append(stack);
  const clues = q.data.clues;
  const spacing = q.time / (clues.length + 1);
  let shown = 0;
  let wake;
  function update() {
    const elapsed = serverNow() - q.openAt;
    while (shown < clues.length && elapsed >= shown * spacing) {
      stack.append(card(ctx, ctx.h("strong.qt-saber-tag", String(shown + 1)), clues[shown]));
      shown++;
    }
    if (shown < clues.length) wake = setTimeout(update, Math.max(15, (shown * spacing - elapsed) * 1000));
  }
  update();
  return {
    reveal({ solution }) {
      clearTimeout(wake);
      stack.classList.add("qt-saber-solution");
      stack.replaceChildren(card(ctx, ctx.h("strong", solution.text)), ...solution.clues.map(clue => card(ctx, clue)));
    },
    destroy() {
      clearTimeout(wake);
      canvas.classList.remove("qt-saber-tv");
    },
  };
}

