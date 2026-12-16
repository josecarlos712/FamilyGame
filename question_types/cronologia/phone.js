import { button, card, phoneRound, solution } from "./common.js";

export function renderPhone(canvas, q, ctx) {
  const order = q.data.cards.map((_, i) => i);

  function draw(refresh, submit) {
    function move(index, step) {
      const target = index + step;
      [order[index], order[target]] = [order[target], order[index]];
      refresh();
      const direction = step < 0 ? 1 : 2;
      canvas.querySelectorAll(".qt-saber-row")[target]?.children[direction]?.focus();
    }
    const rows = order.map((id, i) => ctx.h("div.qt-saber-row",
      card(ctx, ctx.h("strong.qt-saber-tag", String(i + 1)), q.data.cards[id]),
      button(ctx, "↑", () => move(i, -1), i === 0, { "aria-label": "Subir " + q.data.cards[id] }),
      button(ctx, "↓", () => move(i, 1), i === order.length - 1, { "aria-label": "Bajar " + q.data.cards[id] }),
    ));
    return [...rows, button(ctx, "Confirmar orden", () => submit([...order]), false, { class: "qt-saber-submit" })];
  }

  return phoneRound(canvas, ctx, draw, data => showTimeline(canvas, ctx, data));
}

export function showTimeline(canvas, ctx, data) {
  solution(canvas, ctx, data.rows.map(([year, text]) => [
    ctx.h("strong.qt-saber-tag", year < 0 ? `${-year} a. C.` : String(year)), text,
  ]));
}
