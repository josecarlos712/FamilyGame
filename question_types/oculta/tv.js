import { serverNow } from "/static/js/ui.js";
import { renderTV as renderOptions } from "../test/tv.js";

export function renderTV(canvas, q, ctx) {
  const options = renderOptions(canvas, q, ctx);
  const scene = ctx.h("img.qt-media-scene", { src: q.data.scene, alt: "Imagen por descubrir" });
  const frame = ctx.h("div.qt-hidden-frame", scene);
  canvas.prepend(frame);
  let animation;
  let openAt = q.openAt;
  function draw() {
    const elapsed = Math.max(0, serverNow() - q.openAt);
    const progress = Math.min(1, elapsed / q.data.duration);
    scene.style.clipPath = `inset(0 0 0 ${100 * (1 - progress)}%)`;
    if (progress < 1) animation = requestAnimationFrame(draw);
  }
  draw();
  return {
    update(question) { openAt = question.openAt; },
    reveal(reveal, players) {
      cancelAnimationFrame(animation);
      scene.style.clipPath = "none";
      options.reveal(reveal, players);
    },
    destroy() {
      cancelAnimationFrame(animation);
      options.destroy();
    },
  };
}
