import { button, phoneRound, solution } from "../cronologia/common.js";

function letter(index) {
  return String.fromCharCode(65 + index);
}

export function showPairs(canvas, ctx, data) {
  solution(canvas, ctx, data.rows.map(([left, right]) => `${left} — ${right}`));
}

export function renderPhone(canvas, q, ctx) {
  const { left, right } = q.data;
  const links = left.map(() => -1);
  let selected = -1;

  function draw(refresh, submit) {
    const leftColumn = ctx.h("div.qt-saber-stack", left.map((text, i) =>
      button(ctx, `${letter(i)} · ${text}`, () => {
        selected = selected === i ? -1 : i;
        refresh();
      }, false, { "aria-pressed": String(i === selected) })));
    const rightColumn = ctx.h("div.qt-saber-stack", right.map((text, i) => {
      const linked = links.indexOf(i);
      return button(ctx, linked < 0 ? text : `${letter(linked)} · ${text}`, () => {
        if (linked >= 0) links[linked] = -1;
        links[selected] = linked === selected ? -1 : i;
        selected = -1;
        refresh();
      }, selected < 0);
    }));
    const paired = links.filter(index => index >= 0).length;
    return [
      ctx.h("div.qt-saber-pair", leftColumn, rightColumn),
      ctx.h("p.qt-saber-status", { role: "status" }, `${paired} de ${left.length} parejas`),
      button(ctx, "Enviar parejas", () => submit([...links]), paired < left.length, { class: "qt-saber-submit" }),
    ];
  }

  return phoneRound(canvas, ctx, draw, data => showPairs(canvas, ctx, data));
}
