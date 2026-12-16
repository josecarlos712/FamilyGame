import { afterObservation } from "./clock.js";
import { renderTV as renderOptions } from "../test/tv.js";

export function renderTV(canvas, q, ctx) {
  const { h } = ctx;
  const scene = h("img.qt-media-scene", { src: q.data.scene, alt: "Escena que debes memorizar" });
  canvas.append(scene);
  let options;
  function showQuestion() {
    scene.remove();
    if (options) return;
    canvas.append(h("p.qt-media-detail", q.data.question));
    options = renderOptions(canvas, q, ctx);
  }
  const observation = afterObservation(q, showQuestion);
  return {
    update: observation.update,
    reveal(reveal, players) {
      observation.stop();
      showQuestion();
      options.reveal(reveal, players);
    },
    destroy() {
      observation.stop();
      options?.destroy();
    },
  };
}
