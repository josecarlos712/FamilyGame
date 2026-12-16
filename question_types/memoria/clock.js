import { serverNow } from "/static/js/ui.js";

export function afterObservation(q, showQuestion) {
  let openAt = q.openAt;
  const timer = setInterval(check, 100);

  function check() {
    if (serverNow() < q.openAt + q.data.duration) return;
    clearInterval(timer);
    showQuestion();
  }

  check();
  return {
    update(question) { openAt = question.openAt; },
    stop() { clearInterval(timer); },
  };
}
