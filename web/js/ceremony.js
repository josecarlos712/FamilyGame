const format = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 2 });

function quantity(award) {
  const singular = { "aciertos seguidos": "acierto seguido", "puestos recuperados": "puesto recuperado",
    "votos conseguidos": "voto conseguido", "aciertos en los últimos 3 s": "acierto en los últimos 3 s" };
  const unit = award.value === 1 ? singular[award.unit] || award.unit : award.unit;
  return format.format(award.value) + " " + unit;
}

function trend(h, chart, playerById) {
  const ids = [...new Set(chart.flatMap(entry => Object.keys(entry.ranks)))];
  const maxRank = Math.max(2, ...chart.flatMap(entry => Object.values(entry.ranks)));
  const x = i => chart.length < 2 ? 50 : i * 100 / (chart.length - 1);
  const y = rank => (rank - 1) * 100 / (maxRank - 1);
  return h("section.ceremony-trend",
    h("h2", "Evolución de la clasificación"),
    h("div.ceremony-plot", { "aria-hidden": "true" },
      h("div.ceremony-grid", Array.from({ length: maxRank }, (_, i) =>
        h("span", { style: { top: y(i + 1) + "%" } }, i + 1))),
      ids.map(id => {
        const color = playerById(id)?.color ?? "white";
        return chart.map((entry, i) => {
          const rank = entry.ranks[id];
          if (!rank) return null;
          const previous = chart[i - 1]?.ranks[id];
          const endpoint = h("i.ceremony-dot", { style: {
            left: x(i) + "%", top: y(rank) + "%", "--player": color,
          } });
          return previous ? [endpoint, h("i.ceremony-segment", { style: {
            left: x(i - 1) + "%", top: Math.min(y(previous), y(rank)) + "%",
            width: x(i) - x(i - 1) + "%", height: Math.abs(y(rank) - y(previous)) + "%",
            "--player": color, "--diagonal": rank >= previous ? "to top right" : "to bottom right",
          } })] : endpoint;
        });
      })),
    h("div.ceremony-axis", "Pregunta " + chart[0].number,
      h("span", chart.length > 1 ? "Pregunta " + chart.at(-1).number : "")),
    h("ul.ceremony-legend", ids.map(id => {
      const player = playerById(id);
      const ranks = chart.map(entry => entry.ranks[id]).filter(Boolean);
      return h("li", { style: { "--player": player?.color ?? "white" } },
        h("strong", player?.name ?? "Jugador"),
        h("span", ranks[0] === ranks.at(-1) ? "Puesto final · " + ranks[0] : "Del puesto " + ranks[0] + " al " + ranks.at(-1)));
    })));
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
