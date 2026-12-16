import { afterObservation, labelledOptions } from "./clock.js";
import { renderTV as renderOptions } from "../test/tv.js";

export function renderTV(canvas, q, ctx) {
  const { h } = ctx;
  const scene = q.data.cards
    ? h("div.qt-memory-cards", q.data.cardTexts.map((text, i) =>
        h("div.qt-memory-card", { style: { "--oc": ctx.OPTION_COLORS[i] } },
          h("span.qt-memory-symbol", q.data.options[i]),
          h("span", text))))
    : h("img.qt-media-scene", { src: q.data.scene, alt: "Escena que debes memorizar" });
  canvas.append(scene);
  let options;
  function showQuestion() {
    scene.remove();
    if (options) return;
    canvas.append(h("p.qt-media-detail", q.data.question));
    options = renderOptions(canvas, labelledOptions(q), ctx);
  }
  const observation = afterObservation(q, showQuestion);
  return {
    reveal(reveal, players) {
      observation.stop();
      showQuestion();
      if (q.data.cards) {
        const labels = canvas.querySelectorAll(".qt-test-text");
        labels.forEach((label, i) => { label.textContent = q.data.options[i] + "  " + q.data.cardTexts[i]; });
      }
      options.reveal(reveal, players);
    },
    destroy() {
      observation.stop();
      options?.destroy();
    },
  };
}
