export function card(ctx, ...content) {
  return ctx.h("div.qt-saber-card", content);
}

export function button(ctx, text, onclick, disabled = false, attrs = {}) {
  return ctx.h("button.qt-saber-btn", { type: "button", onclick, disabled, ...attrs }, text);
}

export function solution(canvas, ctx, rows) {
  canvas.replaceChildren(ctx.h("div.qt-saber-stack.qt-saber-solution", rows.map(row => card(ctx, row))));
}

export function phoneRound(canvas, ctx, draw, showSolution) {
  const panel = ctx.h("div.qt-saber-stack");
  canvas.append(panel);
  let locked = false;
  function refresh() {
    if (!locked) panel.replaceChildren(...draw(refresh, submit));
  }
  function lock() {
    locked = true;
    panel.replaceChildren(ctx.h("p.qt-saber-status", { role: "status" }, "Respuesta enviada"));
  }
  function submit(answer) {
    if (locked) return;
    lock();
    ctx.submit(answer);
  }
  refresh();
  return {
    lock,
    reveal(reveal) { locked = true; showSolution(reveal.solution); },
  };
}
