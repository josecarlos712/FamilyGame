// Shared letter grid. Cell numbers follow reading order on TV and phones.
export function wordGrid(q, ctx, submit) {
  const { h } = ctx;
  const tag = submit ? "button" : "span";
  const cells = q.data.rows.flatMap((row, y) => Array.from(row, (letter, x) => {
    const index = y * row.length + x;
    const attributes = submit ? {
      type: "button",
      "aria-label": `${letter}, fila ${y + 1}, columna ${x + 1}`,
      onclick: () => submit(index),
    } : {};
    return h(`${tag}.qt-word-cell`, attributes, letter);
  }));
  const node = h("div.qt-word-grid", { style: { "--columns": q.data.rows[0].length } }, cells);
  return {
    node,
    pick(index) { cells[index]?.classList.add("is-picked"); },
    lock() { if (submit) cells.forEach((cell) => { cell.disabled = true; }); },
    reveal(solution) { solution.cells.forEach((index) => cells[index].classList.add("is-right")); },
  };
}
