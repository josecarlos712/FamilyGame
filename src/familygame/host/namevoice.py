"""Generate the voice clips of player names in the background, while the game runs.

Names are user input: they only travel in files (``manifest.json`` and ``guion.txt``), never as command-line
arguments. The work needs the GPU, so it only runs when almost no VRAM is in use. Nothing here ever raises into
the game: a failure is logged and the names keep the browser voice until the next request.
"""

from __future__ import annotations

import json
import logging
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Iterable

from familygame.host.splice import SpliceIndex, used_variants, value_items

if TYPE_CHECKING:
    from familygame.config import VoiceConfig
    from familygame.host.presenter import Presenter

log = logging.getLogger(__name__)

DEBOUNCE_SECONDS = 8.0
MAX_VRAM_MIB = 3000
TTS_TIMEOUT = 1800
CUT_TIMEOUT = 900
VOICE = "familygame_narradora"
NVIDIA_SMI = ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"]


class NameVoice:
    """Collects new player names and records their clips in one background job at a time."""

    def __init__(
        self,
        config: VoiceConfig,
        root: Path,
        presenter: Presenter,
        runner: Callable[..., Any] = subprocess.run,
        timer_factory: Callable[[float, Callable[[], None]], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.config = config
        self.root = root
        self.presenter = presenter  # replaced by the server when the presenter is reloaded
        self._run = runner
        self._timer_factory = timer_factory or self._thread_timer
        self._clock = clock
        self._now = now
        self._pending: set[str] = set()
        self._timer: Any = None
        self._lock = threading.Lock()  # guards _pending and _timer
        self._job = threading.Lock()  # one job at a time
        self._warned = False

    @staticmethod
    def _thread_timer(seconds: float, fn: Callable[[], None]) -> threading.Timer:
        timer = threading.Timer(seconds, fn)
        timer.daemon = True
        return timer

    def _index(self) -> SpliceIndex:
        return self.presenter.splice or SpliceIndex(Path())

    def _items(self, names: Iterable[str]) -> list[dict[str, Any]]:
        """Manifest items for the clips of ``names`` that are still missing."""
        return value_items("nombre", names, used_variants(self.presenter, "nombre"), self._index(), set())

    def request(self, names: Iterable[str]) -> None:
        """Ask for the clips of ``names``; the work starts 8 s after the last request."""
        if not self.config.live_names:
            return
        try:
            wanted = [n for n in names if isinstance(n, str)]
            if not self._items(wanted):
                return
            with self._lock:
                self._pending.update(wanted)
                if self._timer is not None:
                    self._timer.cancel()
                self._timer = self._timer_factory(DEBOUNCE_SECONDS, self._flush)
                self._timer.start()
        except (OSError, ValueError) as exc:
            log.warning("Voz de nombres: no se pudo preparar la petición: %s", exc)

    def _flush(self) -> None:
        with self._lock:
            names, self._pending, self._timer = sorted(self._pending), set(), None
        if not names:
            return
        with self._job:  # a second batch waits for the running one
            try:
                self._generate(names)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                log.warning("Voz de nombres: fallo inesperado: %s", exc)

    def _usable(self) -> bool:
        cfg = self.config
        root_tool = self.root / "tools" / "voz_cortar.py"
        if cfg.live_names and Path(cfg.tts).is_file() and Path(cfg.aligned_python).is_file() and root_tool.is_file():
            return True
        if not self._warned:
            self._warned = True
            log.warning("Voz de nombres desactivada: faltan tts, python_alineado o tools/voz_cortar.py")
        return False

    def _vram_free(self) -> bool:
        try:
            out = self._run(NVIDIA_SMI, capture_output=True, text=True, timeout=30)
            used = max(int(line) for line in out.stdout.split() if line.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            used = None
        if used is None or used > MAX_VRAM_MIB:
            log.warning("GPU ocupada: los nombres siguen sin voz")
            return False
        return True

    def _generate(self, names: list[str]) -> None:
        if not self._usable() or not self._vram_free():
            return
        items = self._items(names)  # an earlier job may have produced some already
        # tts.py skips lines starting with "#" (and blank ones): one would shift every later clip
        items = [i for i in items if i["texto"].strip() and not i["texto"].lstrip().startswith("#")
                 and "\n" not in i["texto"] and "\r" not in i["texto"]]
        if not items:
            return
        for i, item in enumerate(items, 1):
            item["n"] = i
        out_dir = self.root / "data" / "voz_nombres" / self._now().strftime("%Y%m%d-%H%M%S")
        out_dir.mkdir(parents=True, exist_ok=True)
        manifest, script = out_dir / "manifest.json", out_dir / "guion.txt"
        manifest.write_text(json.dumps({"version": 1, "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
        script.write_text("".join(i["texto"] + "\n" for i in items), encoding="utf-8")
        start = self._clock()
        log.info("Voz de nombres: empiezo con %d nombre(s)", len(names))
        steps = [
            [self.config.tts, "--voice", VOICE, "-f", str(script), "--lines", "-o", str(out_dir)],
            [self.config.aligned_python, str(self.root / "tools" / "voz_cortar.py"), str(manifest), str(out_dir),
             str(self._index().values_root)],
        ]
        for cmd, timeout in zip(steps, (TTS_TIMEOUT, CUT_TIMEOUT)):
            result = self._run(cmd, timeout=timeout)
            if getattr(result, "returncode", 0):
                log.warning("Voz de nombres: «%s» terminó con código %s", Path(cmd[0]).name, result.returncode)
                return
        if self.presenter.splice is not None:
            self.presenter.splice.rescan()
        log.info("Voz de nombres: listo (%d nombre(s), %.0f s)", len(names), self._clock() - start)
