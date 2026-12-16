"""Literal readings of the questions, kept apart from the presenter's dialogue.

One folder per category, holding its text file and its recordings::

    presentadora/audio/preguntas/<categoria>/lecturas.toml
    presentadora/audio/preguntas/<categoria>/<clave>.mp3

Each entry of ``lecturas.toml`` is ``<clave> = { texto = "...", audio = "<clave>.mp3" }``, where
``<clave>`` is the question's hash (its key without the category) and ``audio`` is relative to the
folder. ``texto`` starts as the prompt but may be edited (e.g. to spell a hard word the way it is
said). The TV reads ``texto`` with the browser voice until ``audio`` is a real recording.

``sync_readings`` builds and refreshes these files from the question library.
"""

from __future__ import annotations

import json
import logging
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from familygame.categories import CategoryLibrary
from familygame.host.presenter import AUDIO_EXTENSIONS, READINGS_DIR, is_real_audio

log = logging.getLogger(__name__)

FILE_NAME = "lecturas.toml"
ORPHANS = "# --- Preguntas que ya no están en el juego (se conservan por si tienen audio) ---"


@dataclass(frozen=True)
class Reading:
    """How one question is read aloud."""

    key: str  # question key, "<categoria>:<clave>"
    text: str
    pointer: str  # audio file, relative to the category folder
    path: Path
    real: bool  # a real recording is there (else the pointer is only a name)

    @property
    def id(self) -> str:
        """Id used by the TV to ask for the recording (``/voz/<id>``)."""
        return f"pregunta:{self.key}"


def _entry(value: Any, digest: str) -> tuple[str, str] | None:
    if isinstance(value, str):
        return " ".join(value.split()), f"{digest}.mp3"
    if isinstance(value, dict) and isinstance(value.get("texto"), str):
        audio = value.get("audio")
        return " ".join(value["texto"].split()), audio if isinstance(audio, str) else f"{digest}.mp3"
    return None


def load_readings(folder: Path) -> tuple[dict[str, Reading], list[str]]:
    """Read every ``lecturas.toml`` under ``folder/audio/preguntas``.

    Returns:
        Readings by question key, and the problems found (bad entries are skipped).
    """
    readings: dict[str, Reading] = {}
    errors: list[str] = []
    base = folder / READINGS_DIR
    if not base.is_dir():
        return readings, errors
    for file in sorted(base.glob(f"*/{FILE_NAME}")):
        cat = file.parent.name
        try:
            data = tomllib.loads(file.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            errors.append(f"{file.parent.name}/{FILE_NAME}: {exc}")
            continue
        root = file.parent.resolve()
        present = {f.name for f in root.iterdir() if f.is_file()}  # one listing, not a stat per question
        for digest, value in data.items():
            entry = _entry(value, digest)
            if entry is None or not entry[0]:
                errors.append(f"{cat}/{FILE_NAME}: «{digest}» necesita un texto")
                continue
            text, pointer = entry
            if "/" in pointer or "\\" in pointer or ":" in pointer or Path(pointer).suffix.lower() not in AUDIO_EXTENSIONS:
                errors.append(f"{cat}/{FILE_NAME}: «{digest}»: el audio debe ser un .mp3/.ogg/.wav de esta carpeta")
                continue
            target = root / pointer
            key = f"{cat}:{digest}"
            readings[key] = Reading(key, text, pointer, target, pointer in present and is_real_audio(target))
    return readings, errors


def _line(digest: str, text: str, pointer: str) -> str:
    return f"{digest} = {{ texto = {json.dumps(text, ensure_ascii=False)}, audio = {json.dumps(pointer)} }}"


def sync_readings(library: CategoryLibrary, folder: Path) -> dict[str, dict[str, int]]:
    """Create or refresh one ``lecturas.toml`` per category with every question it has.

    Existing entries keep their text and pointer (they may have been edited); new questions are
    added with their prompt; entries of questions no longer in the game are kept at the end.
    Specialist categories are skipped: their questions are never read aloud.

    Returns:
        Per category: how many entries were added, kept and orphaned.
    """
    existing, _errors = load_readings(folder)
    report: dict[str, dict[str, int]] = {}
    for cat in library.categories.values():
        if cat.specialist:
            continue
        questions = [*cat.questions, *(q for q, _ in cat.unavailable)]
        if not questions:
            continue
        cat_dir = folder / READINGS_DIR / cat.id
        old = {k.split(":", 1)[1]: r for k, r in existing.items() if k.split(":", 1)[0] == cat.id}
        lines = [
            f"# Lecturas de «{cat.icon} {cat.name}» ({cat.source.name}): lo que lee la presentadora en cada pregunta.",
            "# clave = { texto = \"lo que lee\", audio = \"clave.mp3\" }   (el audio va en esta misma carpeta)",
            "# Puedes retocar «texto» (p. ej. cómo se pronuncia algo); las claves no se cambian.",
            "# Se actualiza con: .venv\\Scripts\\python tools\\voz.py --sincronizar",
            "",
        ]
        added = kept = 0
        seen: set[str] = set()
        for q in questions:
            digest = q.reading_key.split(":", 1)[1]
            if digest in seen:
                continue
            seen.add(digest)
            if digest in old:
                kept += 1
                lines.append(_line(digest, old[digest].text, old[digest].pointer))
            else:
                added += 1
                lines.append(_line(digest, " ".join(q.prompt.split()), f"{digest}.mp3"))
        orphans = [d for d in old if d not in seen]
        if orphans:
            lines += ["", ORPHANS]
            lines += [_line(d, old[d].text, old[d].pointer) for d in orphans]
        text = "\n".join(lines) + "\n"
        file = cat_dir / FILE_NAME
        if not file.is_file() or file.read_text(encoding="utf-8") != text:
            cat_dir.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
        report[cat.id] = {"added": added, "kept": kept, "orphans": len(orphans)}
    return report
