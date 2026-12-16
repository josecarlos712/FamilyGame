"""The presenter: picks what she says at each moment of the match.

Lines live in ``presentadora/frases.toml`` (see ``docs/presentadora.md``). Each table is a
*cue* (``[turno.ruleta]``) and each key inside it is one line with a stable id
(``turno.ruleta.a1``), so recorded audio can be matched to it later. Lines may carry
placeholders such as ``{nombre}``; a line is only used when every placeholder it needs
has a value.

Pure logic: no clock, an injected ``Random``.
"""

from __future__ import annotations

import logging
import string
import tomllib
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from random import Random
from typing import Any, Iterable

log = logging.getLogger(__name__)

RECENT = 40  # lines not repeated until this many others have been said
AUDIO_EXTENSIONS = (".mp3", ".ogg", ".wav")
CHARS_PER_SECOND = 14.0  # rough speaking speed, to give the TV time to say the intro


@dataclass(frozen=True)
class Line:
    """One thing the presenter can say."""

    id: str
    text: str
    fields: frozenset[str]

    @property
    def fixed(self) -> bool:
        """True if it never changes, so it can be recorded once."""
        return not self.fields


def _fields(text: str) -> frozenset[str]:
    """Placeholder names used by ``text`` (raises ValueError on bad braces)."""
    return frozenset(name for _, name, _, _ in string.Formatter().parse(text) if name)


def parse_lines(data: dict[str, Any], prefix: str = "") -> tuple[dict[str, list[Line]], list[str]]:
    """Turn the TOML tables into ``{cue: [Line, ...]}``.

    Returns:
        The lines by cue and a list of problems found (bad entries are skipped).
    """
    cues: dict[str, list[Line]] = {}
    errors: list[str] = []
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            sub, errs = parse_lines(value, path)
            for cue, lines in sub.items():
                cues.setdefault(cue, []).extend(lines)
            errors.extend(errs)
        elif isinstance(value, str) and prefix:
            text = " ".join(value.split())
            try:
                fields = _fields(text)
            except ValueError as exc:
                errors.append(f"{path}: llaves mal cerradas ({exc})")
                continue
            if text:
                cues.setdefault(prefix, []).append(Line(path, text, fields))
        else:
            errors.append(f"{path}: se esperaba un texto dentro de una sección")
    return cues, errors


def speech_seconds(text: str) -> float:
    """Rough time it takes to say ``text`` aloud."""
    return len(text) / CHARS_PER_SECOND


class _Values(dict):  # type: ignore[type-arg]
    def __missing__(self, key: str) -> str:  # pragma: no cover - lines are filtered first
        return ""


class Presenter:
    """Chooses lines for cues without repeating herself."""

    def __init__(
        self, cues: dict[str, list[Line]] | None = None, audio: dict[str, Path] | None = None,
        rng: Random | None = None
    ) -> None:
        self.cues = cues or {}
        self.rng = rng or Random()  # her own, so the match draws stay the same with or without her
        self.audio: dict[str, Path] = dict(audio or {})  # line id -> recorded file in presentadora/audio/
        self.recent: deque[str] = deque(maxlen=RECENT)
        self.errors: list[str] = []

    @classmethod
    def load(cls, folder: Path) -> Presenter:
        """Read ``frases.toml`` (and the recorded audio list) from ``folder``.

        A missing or broken file gives a silent presenter; problems go to the log.
        """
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
        audio_dir = folder / "audio"
        if audio_dir.is_dir():
            presenter.audio = {f.stem: f for f in audio_dir.iterdir() if f.suffix.lower() in AUDIO_EXTENSIONS}
        return presenter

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
            return {
                "id": line.id,
                "cue": cue,
                "text": line.text.format_map(_Values(given)),
                "audio": line.fixed and line.id in self.audio,
            }
        return None
