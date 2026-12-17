"""Grabación nocturna desatendida de lecturas de preguntas con IndexTTS.

Uso:
    .venv\\Scripts\\python tools\\voz_noche.py [--hasta 09:00] --pausa 05:30-06:15 [--tanda 150] [--dry-run]

Sin --hasta sigue hasta acabar las lecturas o hasta que se pare con Ctrl+C.

Graba por tandas las lecturas «limpias» (sin números, siglas ni símbolos) que aún no tienen audio
real, repartidas por categorías, solo cuando la GPU está libre y fuera de las pausas. Estado, guiones
y registros en data/voz_noche/. Los fallos repetidos (2) se saltan.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from familygame.categories import load_library  # noqa: E402
from familygame.host.presenter import Presenter  # noqa: E402
from familygame.host.readings import Reading  # noqa: E402
from familygame.questions.base import Environment  # noqa: E402
from familygame.questions.registry import load_question_types  # noqa: E402

log = logging.getLogger("voz_noche")

DEFAULT_TTS = r"D:\JoseCarlos\Programacion\Python\Claude\TTS\tts.bat"
DATA = ROOT / "data" / "voz_noche"
GPU_MAX_MIB = 3000
GPU_WAIT = 60.0
POLL = 5.0
MIN_BYTES = 1000
MAX_FAILS = 2
MAX_EMPTY_BATCHES = 3
NO_LIMIT = datetime(9999, 12, 31)  # --hasta not given: run until done or stopped
FORBIDDEN = set("=/+°×*−%&@#~^<>|_[]{}")
ACRONYM = re.compile(r"[A-ZÁÉÍÓÚÜÑ]{2,}")
FFMPEG_FILTER = (
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12,areverse,"
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.12,areverse"
)


def is_clean(text: str) -> bool:
    """Whether a reading can be sent to the TTS as is (no digits, acronyms or symbols)."""
    if not text.strip() or "\n" in text or "\r" in text:
        return False
    if any(c.isdigit() or c in FORBIDDEN for c in text):
        return False
    return ACRONYM.search(text) is None


def category(reading: Reading) -> str:
    """Category folder of a reading (``<categoria>:<clave>``)."""
    return reading.key.split(":", 1)[0]


def round_robin(readings: list[Reading]) -> list[Reading]:
    """Interleave readings across categories, keeping the file order inside each."""
    groups: dict[str, list[Reading]] = defaultdict(list)
    for r in readings:
        groups[category(r)].append(r)
    return [r for row in zip_longest(*groups.values()) for r in row if r is not None]


def parse_hhmm(value: str) -> tuple[int, int]:
    """Parse ``HH:MM``."""
    h, m = value.split(":")
    if not (0 <= int(h) < 24 and 0 <= int(m) < 60):
        raise ValueError(f"hora no válida: {value}")
    return int(h), int(m)


def parse_pause(value: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """Parse ``HH:MM-HH:MM``."""
    a, b = value.split("-")
    return parse_hhmm(a), parse_hhmm(b)


def next_occurrence(now: datetime, hm: tuple[int, int]) -> datetime:
    """First moment after ``now`` with this hour and minute."""
    t = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
    return t if t > now else t + timedelta(days=1)


def pause_windows(now: datetime, pauses: list[tuple[tuple[int, int], tuple[int, int]]]) -> list[tuple[datetime, datetime]]:
    """Concrete pause windows around ``now`` (yesterday, today and tomorrow), crossing midnight if needed."""
    out = []
    for (a, b) in pauses:
        for d in (-1, 0, 1):
            day = (now + timedelta(days=d)).replace(hour=0, minute=0, second=0, microsecond=0)
            start = day.replace(hour=a[0], minute=a[1])
            end = day.replace(hour=b[0], minute=b[1])
            if end <= start:
                end += timedelta(days=1)
            out.append((start, end))
    return sorted(out)


def pause_end(now: datetime, pauses: list[tuple[tuple[int, int], tuple[int, int]]]) -> datetime | None:
    """End of the pause window ``now`` is inside, if any."""
    ends = [e for s, e in pause_windows(now, pauses) if s <= now < e]
    return max(ends) if ends else None


def next_stop(now: datetime, hasta: datetime, pauses: list[tuple[tuple[int, int], tuple[int, int]]]) -> datetime:
    """Next moment GPU work must stop: the start of the next pause or ``hasta``."""
    starts = [s for s, _ in pause_windows(now, pauses) if s > now]
    return min([hasta, *starts])


def read_aloud_keys() -> set[str]:
    """Reading keys of the questions the presenter reads aloud: those of non-specialist categories.

    Specialist questions are answered on the phone and never read, and readings of questions that
    left the game stay in the files as orphans: recording either would waste GPU time.
    """
    registry = load_question_types(ROOT / "question_types")
    library = load_library(ROOT / "preguntas", registry, Environment(internet=True, google_maps_api_key=""))
    return {
        q.reading_key
        for cat in library.categories.values() if not cat.specialist
        for q in [*cat.questions, *(q for q, _ in cat.unavailable)]
    }


def only_read_aloud(readings: dict[str, Reading], keys: set[str]) -> dict[str, Reading]:
    """Keep the readings whose question is read aloud in the game."""
    return {k: r for k, r in readings.items() if r.key in keys}


def load_pending(readings: dict[str, Reading], fails: dict[str, int]) -> tuple[list[Reading], int]:
    """Clean readings still to record (round-robin) and how many unrecorded ones were excluded."""
    todo = [r for r in readings.values() if not r.real and fails.get(r.id, 0) < MAX_FAILS]
    clean = [r for r in todo if is_clean(r.text)]
    return round_robin(clean), len(todo) - len(clean)


@dataclass
class Night:
    """The overnight loop; every side effect is injectable so it can be tested."""

    hasta: datetime
    pauses: list[tuple[tuple[int, int], tuple[int, int]]]
    tanda: int
    tts: str
    data: Path
    get_readings: Callable[[], dict[str, Reading]]
    now: Callable[[], datetime] = datetime.now
    sleep: Callable[[float], None] = time.sleep
    gpu_used: Callable[[], int | None] = field(default=None)  # type: ignore[assignment]
    popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen
    kill: Callable[[int], None] = field(default=None)  # type: ignore[assignment]
    trim: Callable[[Path, Path], bool] = field(default=None)  # type: ignore[assignment]
    placed: Counter[str] = field(default_factory=Counter)

    def __post_init__(self) -> None:
        self.gpu_used = self.gpu_used or gpu_used_mib
        self.kill = self.kill or kill_tree
        self.trim = self.trim or ffmpeg_trim
        self.state_file = self.data / "estado.json"

    # -- state --
    def fails(self) -> dict[str, int]:
        """Failure count per reading id."""
        try:
            return dict(json.loads(self.state_file.read_text(encoding="utf-8")).get("fallos", {}))
        except (OSError, ValueError):
            return {}

    def _save_fails(self, fails: dict[str, int]) -> None:
        self.data.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps({"fallos": fails}, ensure_ascii=False, indent=1), encoding="utf-8")

    # -- loop --
    def run(self) -> None:
        """Record batches until ``hasta``, nothing is left, or three batches in a row place nothing."""
        empty = 0
        while True:
            now = self.now()
            if now >= self.hasta:
                log.info("Hora límite alcanzada.")
                return
            end = pause_end(now, self.pauses)
            if end is not None:
                log.info("En pausa hasta las %s.", end.strftime("%H:%M"))
                self.sleep(max(1.0, min((end - now).total_seconds(), 60.0)))
                continue
            used = self.gpu_used()
            if used is None or used > GPU_MAX_MIB:
                log.info("GPU ocupada o sin datos (%s MiB): espero %d s.", used, int(GPU_WAIT))
                self.sleep(GPU_WAIT)
                continue
            pending, _ = load_pending(self.get_readings(), self.fails())
            if not pending:
                log.info("No queda nada pendiente limpio.")
                return
            n = self.batch(pending[: self.tanda], next_stop(now, self.hasta, self.pauses))
            empty = 0 if n else empty + 1
            if empty >= MAX_EMPTY_BATCHES:
                log.error("%d tandas seguidas sin colocar nada: paro.", empty)
                return

    def batch(self, items: list[Reading], stop_at: datetime) -> int:
        """Run one TTS call on ``items`` and place what it produced. Returns files placed."""
        out_dir = self.data / self.now().strftime("%Y%m%d-%H%M%S")
        out_dir.mkdir(parents=True, exist_ok=True)
        guion = out_dir / "guion.txt"
        guion.write_text("".join(r.text + "\n" for r in items), encoding="utf-8")
        cmd = [self.tts, "--voice", "familygame_narradora", "-f", str(guion), "--lines", "-o", str(out_dir)]
        limit = "sin hora de parada" if stop_at >= NO_LIMIT else f"hasta las {stop_at:%H:%M}"
        log.info("Tanda de %d líneas en %s (%s).", len(items), out_dir.name, limit)
        killed = False
        code: int | None = None
        try:
            with (out_dir / "tts.log").open("wb") as fh:
                proc = self.popen(cmd, stdout=fh, stderr=subprocess.STDOUT)
                while True:
                    code = proc.poll()
                    if code is not None:
                        break
                    if self.now() >= stop_at:
                        log.info("Hora de parar: mato el proceso %s.", proc.pid)
                        self.kill(proc.pid)
                        killed = True
                        break
                    self.sleep(POLL)
        except OSError as exc:
            log.error("No se pudo lanzar el TTS: %s", exc)
            return 0
        if code not in (0, None):
            log.warning("El TTS terminó con código %s.", code)
        return self.place(items, out_dir, killed, finished_ok=(code == 0 and not killed))

    def place(self, items: list[Reading], out_dir: Path, killed: bool, finished_ok: bool) -> int:
        """Copy ``es_NNN.mp3`` files to the audio path of their readings; count failures."""
        files = {i: out_dir / f"es_{i:03d}.mp3" for i in range(1, len(items) + 1)}
        existing = {i: f for i, f in files.items() if f.is_file()}
        if killed and existing:
            newest = max(existing, key=lambda i: existing[i].stat().st_mtime)
            log.info("Ignoro el último archivo (puede estar a medias): %s", existing[newest].name)
            del existing[newest]
        fails = self.fails()
        ok = bad = 0
        for i, reading in enumerate(items, 1):
            src = existing.get(i)
            if src is not None and src.stat().st_size > MIN_BYTES:
                reading.path.parent.mkdir(parents=True, exist_ok=True)
                if self.trim(src, reading.path):
                    ok += 1
                    self.placed[category(reading)] += 1
                else:
                    log.error("ffmpeg falló con %s", reading.id)
                    fails[reading.id] = fails.get(reading.id, 0) + 1
                    bad += 1
            elif finished_ok:
                fails[reading.id] = fails.get(reading.id, 0) + 1
                bad += 1
        self._save_fails(fails)
        log.info("Colocados %d, fallidos %d.", ok, bad)
        return ok


def gpu_used_mib() -> int | None:
    """GPU memory in use according to nvidia-smi, or None if it cannot be read."""
    try:
        res = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=30, check=True,
        )
        return max(int(x) for x in res.stdout.split())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def kill_tree(pid: int) -> None:
    """Kill a process and its children (Windows)."""
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, check=False)


def ffmpeg_trim(src: Path, dest: Path) -> bool:
    """Trim silence at both ends to 0.12 s and re-encode to ``dest``."""
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af", FFMPEG_FILTER,
           "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "256k", str(dest)]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        log.error("ffmpeg: %s", exc)
        return False
    if res.returncode != 0:
        log.error("ffmpeg: %s", res.stderr.strip())
    return res.returncode == 0 and dest.is_file()


def summary(night: Night) -> None:
    """Print what was placed and what remains."""
    readings = night.get_readings()
    pending, excluded = load_pending(readings, {})
    left = sum(1 for r in pending if night.fails().get(r.id, 0) < MAX_FAILS)
    log.info("== Resumen ==")
    for cat, n in sorted(night.placed.items()):
        log.info("  %-28s %5d colocadas", cat, n)
    log.info("Total colocadas: %d · quedan limpias: %d · con números/siglas/símbolos: %d",
             sum(night.placed.values()), left, excluded)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hasta", help="hora de parada HH:MM (la siguiente que llegue); sin ella, hasta acabar")
    parser.add_argument("--pausa", action="append", default=[], help="ventana sin GPU HH:MM-HH:MM (repetible)")
    parser.add_argument("--tanda", type=int, default=150, help="líneas por llamada al TTS")
    parser.add_argument("--tts", default=DEFAULT_TTS, help="ruta de tts.bat")
    parser.add_argument("--dry-run", action="store_true", help="muestra el plan y no ejecuta nada")
    args = parser.parse_args()
    try:
        pauses = [parse_pause(p) for p in args.pausa]
        hasta = next_occurrence(datetime.now(), parse_hhmm(args.hasta)) if args.hasta else NO_LIMIT
    except ValueError as exc:
        parser.error(str(exc))

    folder = ROOT / "presentadora"
    keys = read_aloud_keys()
    night = Night(hasta, pauses, args.tanda, args.tts, DATA,
                  lambda: only_read_aloud(Presenter.load(folder / "personalidades" / "tia-navidad", folder).readings, keys))

    if args.dry_run:
        now = datetime.now()
        everything = Presenter.load(folder / "personalidades" / "tia-navidad", folder).readings
        unused = sum(1 for r in everything.values() if not r.real and r.key not in keys)
        pending, excluded = load_pending(night.get_readings(), night.fails())
        print(f"Pendientes limpias: {len(pending)} · excluidas (números/siglas/símbolos): {excluded}"
              f" · sin grabar por no leerse (especialidades o retiradas): {unused}")
        for cat, n in sorted(Counter(category(r) for r in pending).items()):
            print(f"  {cat:24} {n:5}")
        print("Primeras 10:")
        for r in pending[:10]:
            print(f"  [{category(r)}] {r.text}")
        until = "hasta acabar o Ctrl+C" if hasta >= NO_LIMIT else f"hasta {hasta:%d/%m %H:%M}"
        print(f"Ahora {now:%d/%m %H:%M} -> {until}, tandas de {args.tanda}")
        for s, e in pause_windows(now, pauses):
            if e > now and s < hasta:
                print(f"  pausa {s:%d/%m %H:%M} - {e:%H:%M}")
        return 0

    DATA.mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(), logging.FileHandler(DATA / f"{datetime.now():%Y%m%d}.log", encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=handlers)
    try:
        night.run()
    except KeyboardInterrupt:
        log.info("Interrumpido.")
    finally:
        summary(night)
    return 0


if __name__ == "__main__":
    sys.exit(main())
