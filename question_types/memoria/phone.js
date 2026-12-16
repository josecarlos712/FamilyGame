import { afterObservation, labelledOptions } from "./clock.js";
import { renderPhone as renderOptions } from "../test/phone.js";

export function renderPhone(canvas, q, ctx) {
  const waiting = ctx.h("p", { role: "status" },
    q.data.cards ? "Memoriza los símbolos de la tele." : "Memoriza la escena de la tele.");
  canvas.append(waiting);
  let options;
  let detail;
  function showOptions() {
    waiting.remove();
    if (q.data.cards && !detail) {
      detail = ctx.h("p.qt-media-detail", q.data.question);
      canvas.append(detail);
    }
    options ??= renderOptions(canvas, labelledOptions(q), ctx);
  }
  const observation = afterObservation(q, showOptions);
  return {
    lock(answer) {
      showOptions();
      options.lock(answer);
    },
    reveal(reveal, result) {
      observation.stop();
      showOptions();
      if (!detail) canvas.prepend(ctx.h("p.qt-media-detail", reveal.solution.question));
      options.reveal(reveal, result);
    },
    destroy() {
      observation.stop();
      options?.destroy();
    },
  };
}
