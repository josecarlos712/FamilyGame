import { button, card, phoneRound, solution } from "../cronologia/common.js";

export function showGroups(canvas, ctx, { groups, rows }) {
  const content = groups.map((group, i) => ctx.h("div.qt-saber-pair-col",
    card(ctx, ctx.h("strong.qt-saber-tag", group)),
    rows.filter(([, side]) => side === i).map(([text]) => card(ctx, text)),
  ));
  solution(canvas, ctx, [ctx.h("div.qt-saber-pair", content)]);
}

export function renderPhone(canvas, q, ctx) {
  const { groups, cards } = q.data;
  const answer = [];

  function draw(refresh, submit) {
    const index = answer.length;
    const complete = index === cards.length;
    function assign(side) {
      if (answer.length !== index || complete) return;
      answer.push(side);
      refresh();
    }
    let start;
    const current = ctx.h("div.qt-saber-card.qt-saber-swipe", {
      onpointerdown(event) {
        if (!event.isPrimary || event.button !== 0) return;
        start = [event.clientX, event.clientY];
        event.currentTarget.setPointerCapture(event.pointerId);
      },
      onpointerup(event) {
        if (!event.isPrimary || !start) return;
        const dx = event.clientX - start[0];
        const dy = event.clientY - start[1];
        start = null;
        if (Math.abs(dx) >= 40 && Math.abs(dx) > Math.abs(dy)) assign(dx < 0 ? 0 : 1);
      },
      onpointercancel() { start = null; },
    }, cards[index]);

    const controls = complete
      ? [button(ctx, "Enviar clasificación", () => submit([...answer]), false, { class: "qt-saber-submit" })]
      : [current, ctx.h("div.qt-saber-pair", groups.map((group, side) =>
          button(ctx, side ? `${group} →` : `← ${group}`, () => assign(side), false, { dataset: { side } })))];
    return [
      ctx.h("p.qt-saber-status", { role: "status" }, `${index} de ${cards.length} tarjetas clasificadas`),
      ...controls,
      button(ctx, "Deshacer última", () => { answer.pop(); refresh(); }, index === 0),
    ];
  }

  return phoneRound(canvas, ctx, draw, data => showGroups(canvas, ctx, data));
}
