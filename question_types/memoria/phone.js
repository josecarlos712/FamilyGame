import { afterObservation } from "./clock.js";
import { renderPhone as renderOptions } from "../test/phone.js";

export function renderPhone(canvas, q, ctx) {
  const waiting = ctx.h("p", { role: "status" }, "Memoriza la escena de la tele.");
  canvas.append(waiting);
  let options;
  function showOptions() {
    waiting.remove();
    options ??= renderOptions(canvas, q, ctx);
  }
  const observation = afterObservation(q, showOptions);
  return {
    update: observation.update,
    lock(answer) {
      showOptions();
      options.lock(answer);
    },
    reveal(reveal, result) {
      observation.stop();
      showOptions();
      canvas.prepend(ctx.h("p.qt-media-detail", reveal.solution.question));
      options.reveal(reveal, result);
    },
    destroy() {
      observation.stop();
      options?.destroy();
    },
  };
}
