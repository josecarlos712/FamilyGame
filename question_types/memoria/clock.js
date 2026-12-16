import { serverNow } from "/static/js/ui.js";

// Mantén la figura a la vista y añade el nombre para distinguirla desde el sofá.
export function labelledOptions(q) {
  if (!q.data.cards) return q;
  const names = ["Círculo", "Triángulo", "Cuadrado", "Rombo"];
  const options = q.data.options.map((symbol, i) => symbol + " " + names[i]);
  return { ...q, data: { ...q.data, options } };
}

export function afterObservation(q, showQuestion) {
  const timer = setInterval(check, 100);

  function check() {
    if (serverNow() < q.openAt + q.data.duration) return;
    clearInterval(timer);
    showQuestion();
  }

  check();
  return {
    stop() { clearInterval(timer); },
  };
}
