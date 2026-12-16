import { renderTV as renderOptions } from "../test/tv.js";

const cues = {
  timbre: [[0, 660, 660, .34], [.39, 880, 880, .45], [1.25, 660, 660, .34], [1.64, 880, 880, .45]],
  sirena: [[0, 480, 1000, .6], [.6, 1000, 480, .6], [1.2, 480, 1000, .6], [1.8, 1000, 480, .6]],
  reloj: Array.from({ length: 5 }, (_, i) => [i * .5, i % 2 ? 520 : 750, 230, .065]),
};

export function renderTV(canvas, q, ctx) {
  const options = renderOptions(canvas, q, ctx);
  const tones = q.data.bells
    ? Array.from({ length: q.data.bells }, (_, i) => [i * .75, 784, 784, .58])
    : cues[q.data.sound];
  let audio;
  let playing = false;
  let finished = false;
  let levelFrame;
  const button = ctx.h("button.qt-audio-play", {
    type: "button", onclick: () => { void play(); },
  }, "Reproducir sonido");
  canvas.prepend(button);

  async function play() {
    const level = () => ctx.muted() ? 0 : ctx.volume;
    if (playing || finished || !level()) return;
    try {
      audio ??= new AudioContext();
      if (audio.state !== "running" && !navigator.userActivation?.isActive) return;
      await audio.resume();
      if (finished || playing || audio.state !== "running") return;
      playing = true;
      button.disabled = true;
      const master = audio.createGain();
      master.gain.value = level();
      master.connect(audio.destination);
      function syncLevel() {
        master.gain.setTargetAtTime(level(), audio.currentTime, .02);
        levelFrame = requestAnimationFrame(syncLevel);
      }
      syncLevel();
      const start = audio.currentTime + 0.02;
      for (const [offset, from, to, duration] of tones) {
        const osc = audio.createOscillator();
        const volume = audio.createGain();
        const at = start + offset;
        osc.type = q.data.bells || q.data.sound === "timbre" ? "sine" : "triangle";
        osc.frequency.setValueAtTime(from, at);
        osc.frequency.exponentialRampToValueAtTime(to, at + duration);
        volume.gain.setValueAtTime(0.001, at);
        volume.gain.exponentialRampToValueAtTime(.17, at + .012);
        volume.gain.exponentialRampToValueAtTime(.001, at + duration);
        osc.connect(volume).connect(master);
        osc.start(at);
        osc.stop(at + duration);
        osc.onended = () => {
          osc.disconnect();
          volume.disconnect();
          if (offset === tones.at(-1)[0]) {
            cancelAnimationFrame(levelFrame);
            master.disconnect();
            playing = false;
            button.disabled = false;
            button.textContent = "Volver a escuchar";
          }
        };
      }
    } catch (error) {
      console.warn("No se pudo reproducir el sonido", error);
      button.textContent = "Reintentar sonido";
    }
  }

  function stop() {
    finished = true;
    cancelAnimationFrame(levelFrame);
    if (audio && audio.state !== "closed") void audio.close().catch(() => {});
    button.remove();
  }
  if (navigator.userActivation?.hasBeenActive) void play();
  return {
    reveal(reveal, players) {
      stop();
      options.reveal(reveal, players);
      const { quantity, bells } = reveal.solution;
      if (bells) canvas.prepend(ctx.h("p.qt-audio-answer",
        "Respuesta correcta: " + quantity + "   ·   Campanadas: " + bells));
    },
    destroy() {
      stop();
      options.destroy();
    },
  };
}
