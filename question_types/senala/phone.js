import { frame, marker } from "./scene.js";
import { wordGrid } from "./words.js";

export function renderPhone(canvas, q, ctx) {
  if (q.data.rows) {
    const grid = wordGrid(q, ctx, (index) => {
      lock(index);
      ctx.submit(index);
    });
    function lock(index) {
      grid.pick(index);
      grid.lock();
    }
    canvas.append(ctx.h("p.qt-word-help", "Toca una letra de la respuesta."), grid.node);
    return {
      lock,
      reveal(reveal) {
        grid.lock();
        grid.reveal(reveal.solution);
      },
    };
  }
  const stage = frame(ctx, q.data.scene, "Imagen donde debes señalar el objetivo");
  const image = stage.firstElementChild;
  const confirm = ctx.h("button.qt-point-confirm", {
    type: "button", disabled: true, onclick: () => {
      if (!point || locked) return;
      lock(point);
      ctx.submit(point);
    },
  }, "Confirmar punto");
  let point;
  let pin;
  let locked = false;
  function select(value) {
    point = value;
    pin?.remove();
    pin = marker(ctx, point, ".is-picked");
    stage.append(pin);
    confirm.disabled = false;
  }
  function lock(value) {
    select(value);
    locked = true;
    stage.tabIndex = -1;
    confirm.disabled = true;
    confirm.textContent = "Punto confirmado";
  }
  stage.tabIndex = 0;
  stage.setAttribute("aria-label", "Elige un punto. También puedes usar las flechas del teclado.");
  stage.addEventListener("click", (event) => {
    if (locked || !image.naturalWidth) return;
    const rect = image.getBoundingClientRect();
    select({
      x: (event.clientX - rect.left) / rect.width,
      y: (event.clientY - rect.top) / rect.height,
    });
  });
  const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  stage.addEventListener("keydown", (event) => {
    const delta = arrows[event.key];
    if (locked || !delta || !image.naturalWidth) return;
    event.preventDefault();
    const from = point ?? { x: .5, y: .5 };
    const clamp = (value) => Math.min(1, Math.max(0, value));
    select({ x: clamp(from.x + delta[0] * .03), y: clamp(from.y + delta[1] * .03) });
  });
  image.addEventListener("error", () => {
    if (!locked) ctx.unavailable("No se pudo cargar la imagen");
  });
  canvas.append(stage, confirm);
  return {
    lock,
    reveal(reveal) {
      locked = true;
      stage.tabIndex = -1;
      confirm.disabled = true;
      stage.append(marker(ctx, reveal.solution.target, ".is-target", 2 * reveal.solution.radius));
    },
  };
}
