export function renderPhone(canvas, q, ctx) {
  const { h, submit } = ctx;
  const { options = [], instruction, disabled = [], confirm } = q.data;
  if (instruction) canvas.append(h("p.qt-social-instruction", instruction));
  if (q.stage === "inventar") {
    const input = h("input.qt-social-input", {
      type: "text", maxlength: 64, autocomplete: "off", "aria-label": "Respuesta inventada",
    });
    const button = h("button.qt-social-btn", { type: "submit", disabled: true }, "Enviar respuesta");
    input.addEventListener("input", () => { button.disabled = !input.value.trim(); });
    canvas.append(h("form.qt-social-form", {
      onsubmit: (event) => {
        event.preventDefault();
        if (input.value.trim() && !input.disabled) submit(input.value.trim());
      },
    }, input, button));
    return {
      lock(display) {
        if (typeof display === "string") input.value = display;
        input.disabled = button.disabled = true;
      },
      reveal() {},
      destroy() {},
    };
  }
  const labels = confirm ? [confirm] : options;
  const buttons = labels.map((text, i) => h("button.qt-social-btn", {
    type: "button", disabled: disabled.includes(i),
    onclick: () => submit(i),
  }, text));
  canvas.append(h("div.qt-social-actions", buttons));
  return {
    lock(display) {
      buttons.forEach((button, i) => {
        button.disabled = true;
        button.classList.toggle("is-picked", i === display);
      });
    },
    reveal(reveal) {
      if (!confirm && q.type !== "conexion") {
        for (const index of reveal.solution.right ?? []) buttons[index]?.classList.add("is-right");
      }
    },
    destroy() {},
  };
}

export function renderTV(canvas, q, ctx) {
  const { h, avatar } = ctx;
  const { instruction, lines, options = [] } = q.data;
  if (instruction) canvas.append(h("p.qt-social-instruction", instruction));
  if (q.stage === "inventar") {
    canvas.append(h("p.qt-social-instruction", "Inventad una respuesta creíble en el móvil."));
  }
  const cells = (lines ?? options).map((text) => h("div.qt-social-option",
    h("span", text), h("span.qt-social-voters")));
  canvas.append(h("div.qt-social-grid", cells));
  return {
    reveal(reveal, players) {
      for (const index of reveal.solution.right ?? []) cells[index]?.classList.add("is-right");
      for (const [index, owners] of (reveal.solution.authors || []).entries()) {
        const names = owners.map(id => players.find(p => p.id === id)?.name).filter(Boolean);
        if (names.length && cells[index]) cells[index].firstChild.append(h("small.qt-author", names.join(" · ")));
      }
      if (q.type !== "conexion") {
        for (const [id, index] of Object.entries(reveal.answers)) {
          const player = players.find((candidate) => candidate.id === id);
          if (player && cells[index]) cells[index].lastElementChild.append(avatar(player, 42));
        }
      }
      if (reveal.solution.summary) canvas.append(h("p.qt-social-summary", reveal.solution.summary));
    },
    destroy() {},
  };
}
