"""The presenter: picks what she says at each moment of the match.

Lines live in ``presentadora/personalidades/<id>/frases.toml``, one folder per personality with
its own ``audio/`` (see ``docs/presentadora.md``). Each table is a
*cue* (``[turno.ruleta]``) and each key inside it is one line with a stable id
(``turno.ruleta.a1``)::

    a1 = { texto = "Gira la ruleta.", audio = "audio/turno/ruleta/a1.mp3" }

``audio`` points to the recording of that line (made later, e.g. with IndexTTS). Until a real
audio file is there the pointer is just a name and the TV uses the browser voice. A plain
string (``a1 = "Gira la ruleta."``) is also accepted and points to the default path. Lines may
carry placeholders such as ``{nombre}``; a line is only used when every placeholder it needs
has a value. Such lines use the browser voice unless every piece to splice them is recorded
(``splice.py``).

The literal reading of each question lives apart, one file per category with its recordings:
``audio/preguntas/<categoria>/lecturas.toml`` (see ``readings.py``).

Pure logic: no clock, an injected ``Random``.
"""

from __future__ import annotations

import hashlib
import logging
import string
import tomllib
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from random import Random
from typing import Any, Iterable

from familygame.host.splice import SpliceIndex

log = logging.getLogger(__name__)

SPLICED_KEPT = 300  # spliced lines remembered so the server can assemble them on request
RECENT = 40  # lines not repeated until this many others have been said
AUDIO_EXTENSIONS = (".mp3", ".ogg", ".wav")
MIN_AUDIO_BYTES = 512  # anything smaller is a placeholder, not a recording
CHARS_PER_SECOND = 14.0  # rough speaking speed, to give the TV time to say the intro


@dataclass(frozen=True)
class Line:
    """One thing the presenter can say."""

    id: str
    text: str
    fields: frozenset[str]
    audio: str = ""  # pointer to its recording, relative to the presenter folder

    @property
    def fixed(self) -> bool:
        """True if it never changes, so it can be recorded once."""
        return not self.fields


def _fields(text: str) -> frozenset[str]:
    """Placeholder names used by ``text`` (raises ValueError on bad braces)."""
    return frozenset(name for _, name, _, _ in string.Formatter().parse(text) if name)


# Audio folder of each situation (longest cue prefix wins); the rest of the cue becomes subfolders.
SITUATION_FOLDERS = {
    "partida.inicio": "inicio", "elegir": "eleccion", "turno": "turno", "pregunta": "entradilla",
    "especialista": "especialista", "revelar": "solucion", "intermedio": "marcador",
    "desempate": "desempate", "final": "final",
}
READINGS_DIR = "audio/preguntas"  # literal question readings: <categoria>/lecturas.toml + recordings


def default_audio(cue: str, key: str) -> str:
    """Where the recording of a line goes when the file does not say.

    ``turno.ruleta`` / ``a1`` -> ``audio/turno/ruleta/a1.mp3``; ``revelar.nadie`` -> ``audio/solucion/nadie/...``.
    """
    prefix = max((p for p in SITUATION_FOLDERS if cue == p or cue.startswith(p + ".")), key=len, default="")
    rest = cue[len(prefix):].strip(".").split(".") if prefix else ["otras", *cue.split(".")]
    folders = [SITUATION_FOLDERS[prefix]] if prefix else []
    return "/".join(["audio", *folders, *[r for r in rest if r], f"{key}.mp3"])


def _audio_pointer(value: Any, cue: str, key: str, path: str, errors: list[str]) -> str:
    if value is None:
        return default_audio(cue, key)
    pointer = value.strip().replace("\\", "/") if isinstance(value, str) else ""
    parts = pointer.split("/")
    if (not pointer or pointer.startswith("/") or ":" in pointer or ".." in parts
            or Path(pointer).suffix.lower() not in AUDIO_EXTENSIONS):
        errors.append(f"{path}: «audio» debe ser una ruta relativa a .mp3, .ogg o .wav (se usa la de siempre)")
        return default_audio(cue, key)
    return pointer


def parse_lines(data: dict[str, Any], prefix: str = "") -> tuple[dict[str, list[Line]], list[str]]:
    """Turn the TOML tables into ``{cue: [Line, ...]}``.

    A line is either a string or an inline table ``{ texto = "...", audio = "..." }``; any other
    table is a deeper cue.

    Returns:
        The lines by cue and a list of problems found (bad entries are skipped).
    """
    cues: dict[str, list[Line]] = {}
    errors: list[str] = []
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict) and "texto" not in value:
            sub, errs = parse_lines(value, path)
            for cue, lines in sub.items():
                cues.setdefault(cue, []).extend(lines)
            errors.extend(errs)
            continue
        raw = value.get("texto") if isinstance(value, dict) else value
        if not isinstance(raw, str) or not prefix:
            errors.append(f"{path}: se esperaba un texto dentro de una sección")
            continue
        if isinstance(value, dict) and set(value) - {"texto", "audio"}:
            errors.append(f"{path}: campos desconocidos {sorted(set(value) - {'texto', 'audio'})}")
        text = " ".join(raw.split())
        try:
            fields = _fields(text)
        except ValueError as exc:
            errors.append(f"{path}: llaves mal cerradas ({exc})")
            continue
        if not text:
            continue
        audio = _audio_pointer(value.get("audio") if isinstance(value, dict) else None, prefix, key, path, errors)
        cues.setdefault(prefix, []).append(Line(path, text, fields, audio))
    return cues, errors


def is_real_audio(path: Path) -> bool:
    """True if ``path`` holds an actual recording, not a missing file or a placeholder.

    Checks the size and the file signature (MP3, Ogg, WAV or FLAC), whatever the extension says.
    """
    try:
        if not path.is_file() or path.stat().st_size < MIN_AUDIO_BYTES:
            return False
        with path.open("rb") as fh:
            head = fh.read(12)
    except OSError:
        return False
    if head.startswith((b"ID3", b"OggS", b"fLaC")):
        return True
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return True
    return len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0  # bare MPEG audio frame


def speech_seconds(text: str) -> float:
    """Rough time it takes to say ``text`` aloud."""
    return len(text) / CHARS_PER_SECOND


class _Values(dict):  # type: ignore[type-arg]
    def __missing__(self, key: str) -> str:  # pragma: no cover - lines are filtered first
        return ""


DEFAULT_PERSONALITY = "tia-navidad"


def personalities(root: Path) -> dict[str, str]:
    """Available personalities under ``root/personalidades``: ``{id: nombre}``, default first."""
    found: dict[str, str] = {}
    base = root / "personalidades"
    for folder in sorted(base.iterdir()) if base.is_dir() else []:
        if not (folder / "frases.toml").is_file():
            continue
        name = folder.name
        try:
            name = str(tomllib.loads((folder / "personalidad.toml").read_text(encoding="utf-8")).get("nombre") or name)
        except (OSError, tomllib.TOMLDecodeError):
            pass
        found[folder.name] = name
    return dict(sorted(found.items(), key=lambda kv: (kv[0] != DEFAULT_PERSONALITY, kv[0])))


class Presenter:
    """Chooses lines for cues without repeating herself."""

    def __init__(
        self, cues: dict[str, list[Line]] | None = None, audio: dict[str, Path] | None = None,
        rng: Random | None = None
    ) -> None:
        self.cues = cues or {}
        self.rng = rng or Random()  # her own, so the match draws stay the same with or without her
        self.audio: dict[str, Path] = dict(audio or {})  # line id -> its real recording
        self.recent: deque[str] = deque(maxlen=RECENT)
        self.readings: dict[str, Any] = {}  # question key -> Reading (see readings.py)
        self.errors: list[str] = []
        self.splice: SpliceIndex | None = None  # recorded pieces of templated lines
        self.spliced: dict[str, tuple[Line, dict[str, str]]] = {}  # spliced id -> (line, values)

    @classmethod
    def load(cls, folder: Path, shared: Path | None = None) -> Presenter:
        """Read ``frases.toml`` (and the recorded audio list) from ``folder``.

        ``shared`` (default ``folder``) holds what all personalities share: question readings
        and value clips.

        A missing or broken file gives a silent presenter; problems go to the log.
        """
        shared = folder if shared is None else shared
        file = folder / "frases.toml"
        presenter = cls()
        if not file.is_file():
            log.warning("No hay frases de la presentadora en %s", file)
            return presenter
        try:
            data = tomllib.loads(file.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            log.error("No se pudo leer %s: %s", file, exc)
            presenter.errors.append(str(exc))
            return presenter
        presenter.cues, presenter.errors = parse_lines(data)
        for err in presenter.errors:
            log.warning("Presentadora: %s", err)
        presenter.audio = {
            line.id: target for line, target, real in presenter.audio_status(folder) if real
        }
        from familygame.host.readings import load_readings  # here to avoid an import cycle

        presenter.splice = SpliceIndex(folder, shared)
        presenter.readings, errors = load_readings(shared)
        presenter.errors.extend(errors)
        for reading in presenter.readings.values():
            if reading.real:
                presenter.audio[reading.id] = reading.path
        return presenter

    def reading(self, question_key: str) -> dict[str, Any] | None:
        """How to read a question aloud: its text in ``lecturas.toml`` and whether it is recorded."""
        found = self.readings.get(question_key)
        if found is None:
            return None
        return {"id": found.id, "text": found.text, "audio": found.real}

    def audio_status(self, folder: Path) -> list[tuple[Line, Path, bool]]:
        """Every line with the file its pointer names and whether a real recording is there.

        Pointers that leave ``folder`` count as missing.
        """
        root = folder.resolve()
        status = []
        for lines in self.cues.values():
            for line in lines:
                target = (root / line.audio).resolve()
                inside = target == root or root in target.parents
                status.append((line, target, inside and is_real_audio(target)))
        return status

    def count(self) -> int:
        return sum(len(lines) for lines in self.cues.values())

    def has(self, cue: str) -> bool:
        return bool(self.cues.get(cue))

    def pick(self, cues: str | Iterable[str], **values: Any) -> dict[str, Any] | None:
        """A line for the first cue (in order) that has one usable with ``values``.

        Args:
            cues: One cue or several, most specific first.
            **values: Placeholder values (``None`` counts as missing).

        Returns:
            ``{"id", "cue", "text", "audio"}`` or ``None`` if nothing fits.
        """
        given = {k: str(v) for k, v in values.items() if v is not None and v != ""}
        for cue in [cues] if isinstance(cues, str) else cues:
            usable = [line for line in self.cues.get(cue, ()) if line.fields <= given.keys()]
            if not usable:
                continue
            fresh = [line for line in usable if line.id not in self.recent] or usable
            line = self.rng.choice(fresh)
            self.recent.append(line.id)
            line_id, audio = line.id, line.fixed and line.id in self.audio
            if line.fields and self.splice is not None:
                used = {k: given[k] for k in line.fields}
                if self.splice.parts(line, used) is not None:
                    digest = hashlib.sha1("|".join(sorted(f"{k}={v}" for k, v in used.items())).encode()).hexdigest()
                    line_id, audio = f"{line.id}~{digest[:12]}", True
                    self.spliced[line_id] = (line, used)
                    while len(self.spliced) > SPLICED_KEPT:
                        del self.spliced[next(iter(self.spliced))]
            return {
                "id": line_id,
                "cue": cue,
                "text": line.text.format_map(_Values(given)),
                "audio": audio,
            }
        return None
