const format = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });

function quantity(award) {
  const singular = { "aciertos seguidos": "acierto seguido", "puestos recuperados": "puesto recuperado",
    "votos conseguidos": "voto conseguido", "aciertos en los últimos 3 s": "acierto en los últimos 3 s" };
  const unit = award.value === 1 ? singular[award.unit] || award.unit : award.unit;
  return format.format(award.value) + " " + unit;
}

function trend(h, chart, playerById) {
  const ids = [...new Set(chart.flatMap(entry => Object.keys(entry.points)))];
  const scores = chart.flatMap(entry => Object.values(entry.points));
  const low = Math.min(0, ...scores);
  const high = Math.max(0, ...scores);
  const target = (high - low || 100) / 4;
  const unit = 10 ** Math.floor(Math.log10(target));
  const step = Math.max(1, [1, 2, 2.5, 5, 10].find(n => n * unit >= target) * unit);
  const bottom = Math.floor(low / step) * step;
  const top = Math.ceil(high / step) * step || (low < 0 ? 0 : step * 4);
  const x = i => chart.length === 1 ? 50 : i * 100 / (chart.length - 1);
  const y = score => (top - score) * 100 / (top - bottom);
  const ticks = Array.from({ length: 1 + Math.round((top - bottom) / step) }, (_, i) => bottom + step * i);
  const lines = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  lines.setAttribute("viewBox", "0 0 100 100");
  lines.setAttribute("preserveAspectRatio", "none");
  const legend = ids.map(id => {
    const player = playerById(id);
    const color = player?.color ?? "white";
    const path = document.createElementNS(lines.namespaceURI, "path");
    let last;
    let connected = false;
    const commands = [];
    chart.forEach((entry, i) => {
      const score = entry.points[id];
      if (!Number.isFinite(score)) { connected = false; return; }
      const point = x(i) + " " + y(score);
      // A zero-length segment with round caps shows isolated scores, too.
      commands.push((connected ? "L" : "M" + point + " L") + point);
      connected = true;
      last = score;
    });
    path.setAttribute("d", commands.join(" "));
    path.setAttribute("stroke", color);
    path.setAttribute("vector-effect", "non-scaling-stroke");
    lines.append(path);
    return h("li", { style: { "--player": color } },
      h("strong", player?.name ?? "Jugador"), h("span", format.format(last) + " pts"));
  });
  return h("section.ceremony-trend",
    h("h2", "Evolución de los puntos"),
    h("div.ceremony-plot", { "aria-hidden": "true" },
      ticks.map(tick => h("div.grid-line", { style: { top: y(tick) + "%" } },
        h("span", format.format(tick)))),
      lines,
      ids.map(id => chart.map((entry, i) => {
        const score = entry.points[id];
        if (!Number.isFinite(score) || (chart.length > 35 && i !== chart.length - 1)) return null;
        return h("i.ceremony-dot", { style: {
          left: x(i) + "%", top: y(score) + "%", "--player": playerById(id)?.color,
        } });
      }))),
    h("div.ceremony-axis", h("span", "Pregunta " + chart[0].number),
      chart.length > 1 && h("span", "Pregunta " + chart.at(-1).number)),
    h("ul.ceremony-legend", legend));
}

function pagesFor({ awards, chart, moments }) {
  const pages = [];
  for (let i = 0; i < awards.length; i += 4) pages.push({ awards: awards.slice(i, i + 4) });
  if (chart.length) pages.push({ chart });
  for (let i = 0; i < moments.length; i += 3) pages.push({ moments: moments.slice(i, i + 3) });
  return pages.length ? pages : [{}];
}

export function ceremonyPageCount(ceremony) {
  return ceremony?.pages ?? 1;
}

export function ceremonyScreen(s, { h, playerById, onBack }) {
  const pages = pagesFor(s.ceremony ?? { awards: [], chart: [], moments: [] });
  const page = Math.max(0, Math.min(pages.length - 1, s.ceremonyPage ?? 0));
  const { awards = [], chart = [], moments = [] } = pages[page];
  const names = ids => ids.map(id => playerById(id)?.name).filter(Boolean).join(" y ");
  return h("div.ceremony",
    h("header.ceremony-header", h("h1", "Así ha sido la partida"),
      onBack && h("button.ceremony-back", { type: "button", onclick: onBack }, "Volver al podio")),
    !awards.length && !chart.length && !moments.length && h("p", "Todavía no hay resultados para el resumen."),
    awards.length ? h("section", h("h2", "Premios de la partida"),
      h("ul.ceremony-awards", awards.map(award => h("li",
        h("span", award.title),
        h("strong", award.winners.map(names).filter(Boolean).join(" · ")),
        h("small", quantity(award)))))) : null,
    chart.length ? trend(h, chart, playerById) : null,
    moments.length ? h("section", h("h2", "Momentos de la partida"),
      h("ol.ceremony-moments", moments.map(moment => h("li",
        h("strong", moment.title), h("span", "Pregunta " + moment.number + " · " + moment.prompt),
        moment.players && h("span", names(moment.players)),
        moment.detail && h("span", moment.detail))))) : null,
    pages.length > 1 && h("p.ceremony-page", (page + 1) + " / " + pages.length));
}
