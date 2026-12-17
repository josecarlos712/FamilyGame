"""Speak templated lines from recorded pieces ("trozos").

A line with placeholders is recorded once as a carrier sentence (every slot holds a filler); the audio
between the fillers is kept as fixed fragments. Each slot value is recorded apart, in a carrier sentence
that puts it in the same position variant. At play time fragments and values are joined into one WAV.
All or nothing: if any piece is missing the line keeps the browser voice. See ``docs/presentadora.md``.

Pure Python (no numpy): the WAVs are mono, 16-bit, 44100 Hz.
"""

from __future__ import annotations

import array
import json
import logging
import math
import re
import string
import unicodedata
import wave
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable

if TYPE_CHECKING:
    from familygame.host.presenter import Line, Presenter

log = logging.getLogger(__name__)

TROZOS_DIR = "audio/trozos"
VALORES_DIR = "audio/valores"
SAMPLE_RATE = 44100
CROSSFADE = round(0.012 * SAMPLE_RATE)  # 12 ms
GAIN_RANGE = (0.5, 2.0)
VALUE_AIR = 0.08  # seconds of silence put before a value that follows another piece

FIELD_CLASS = {"nombre": "nombre", "nombres": "nombre", "otro": "nombre", "categoria": "categoria", "racha": "numero",
               "ronda": "numero", "premio": "premio"}
FILLERS = {"nombre": "Marta", "nombres": "Marta y Lucía", "otro": "Lucía", "categoria": "Historia", "racha": "siete", "ronda": "dos",
           "premio": "El rayo"}
# Every carrier leaves a pause before the value (so its attack is whole) and a pause or a «t» closure
# after it (so the cut lands in silence, never inside a word).
VALUE_CARRIERS = {
    "ini": "Vale. {v} toca ahora.", "ini_coma": "Vale. {v}, toca ahora.", "ini_fin": "Vale. {v}. Toca ahora.",
    "med": "Madre mía, {v} toca con todo.", "med_coma": "Pues ahora… {v}, toca ya.",
    "med_fin": "Y esto se lo lleva… {v}. Toca ahora.",
    # «y… Marta» made her pause before the «y»; the «t» of «también» closes right after it
    "lista_y": "Pues ahora… {v} y también Marta.", "lista_coma": "Pues ahora… {v}, Marta y Lucía.",
}
LIST_VARIANTS = ("lista_y", "lista_coma")  # names inside a list of several: «Ana, Luis y Marta»
NUMBER_WORDS = (
    "uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete "
    "dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis "
    "veintisiete veintiocho veintinueve treinta"
).split()
OPENING = "«¿¡\"("
CLOSING = "»\"') "
SENTENCE_END = ".!?…"


def slug(value: str) -> str:
    """``"Cine y TV"`` -> ``"cine-y-tv"`` (empty if nothing usable is left)."""
    plain = unicodedata.normalize("NFD", value)
    plain = "".join(c for c in plain if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def spliceable(fields: Iterable[str]) -> bool:
    """True if every field of a line has a slot class."""
    return all(f in FIELD_CLASS for f in fields)


def spoken_number(value: str) -> str | None:
    """Spanish words for an integer 1-30 (``None`` for anything else)."""
    try:
        number = int(str(value).strip())
    except ValueError:
        return None
    return NUMBER_WORDS[number - 1] if 1 <= number <= len(NUMBER_WORDS) else None


def value_key(clase: str, value: str) -> tuple[str, str] | None:
    """``(spoken form, slug)`` of a slot value, or ``None`` if it cannot be recorded."""
    if clase == "numero":
        spoken = spoken_number(value)
        return (spoken, str(int(value))) if spoken else None
    spoken = str(value).strip()
    key = slug(spoken)
    return (spoken, key) if key else None


def split_names(value: str) -> list[str] | None:
    """«Ana y Luis» -> ``["Ana", "Luis"]``; ``None`` if any name is empty."""
    names = [n.strip() for n in re.split(r"\s+y\s+", value.strip())]
    return names if all(names) else None


def line_slots(text: str) -> list[tuple[str, str]]:
    """``(field, variant)`` of every placeholder of ``text``, in text order."""
    parts = list(string.Formatter().parse(text))
    slots = []
    before = ""
    for i, (literal, name, _spec, _conv) in enumerate(parts):
        before += literal
        if name is None:
            continue
        head = before.rstrip()
        while head and head[-1] in OPENING:
            head = head[:-1].rstrip()
        variant = "ini" if not head or head[-1] in SENTENCE_END + ":" else "med"
        if i + 1 >= len(parts):
            variant += "_fin"
        else:
            rest = parts[i + 1][0].lstrip(CLOSING)
            if rest:
                variant += "_coma" if rest[0] == "," else "_fin" if rest[0] in SENTENCE_END else ""
            elif parts[i + 1][1] is None:
                variant += "_fin"
        slots.append((name, variant))
        before += "x"
    return slots


def line_carrier(text: str) -> tuple[str, list[dict[str, str]]] | None:
    """The carrier sentence of a line (fillers in every slot) and its slots; ``None`` if not spliceable."""
    try:
        slots = line_slots(text)
    except ValueError:
        return None
    if not slots or not spliceable(f for f, _ in slots):
        return None
    carrier = text.format_map({f: FILLERS[f] for f, _ in slots})
    huecos = [{"campo": f, "clase": FIELD_CLASS[f], "variante": v, "palabras": FILLERS[f]} for f, v in slots]
    return carrier, huecos


def value_carrier(variante: str, spoken: str) -> str:
    """The sentence that records ``spoken`` in position ``variante``."""
    return VALUE_CARRIERS[variante].format(v=spoken)


class SpliceIndex:
    """What is recorded: the pieces of each line and the value clips, loaded into memory."""

    def __init__(self, folder: Path, values_root: Path | None = None) -> None:
        self.folder = folder
        self.values_root = folder if values_root is None else values_root
        self.metas: dict[str, dict[str, Any]] = {}
        self.values: set[tuple[str, str, str]] = set()
        self.rescan()

    def rescan(self) -> None:
        """Read the folders again."""
        metas: dict[str, dict[str, Any]] = {}
        values: set[tuple[str, str, str]] = set()
        for meta_file in (self.folder / TROZOS_DIR).glob("*/meta.json"):
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                pieces = meta["piezas"]
                ok = isinstance(meta["texto"], str) and all(
                    (meta_file.parent / p["trozo"]).is_file() if "trozo" in p else "rms" in p for p in pieces)
            except (OSError, ValueError, KeyError, TypeError) as exc:
                log.warning("Trozos: meta ilegible en %s: %s", meta_file, exc)
                continue
            if ok:
                metas[meta_file.parent.name] = meta
        for wav in (self.values_root / VALORES_DIR).glob("*/*/*.wav"):
            values.add((wav.parent.parent.name, wav.parent.name, wav.stem))
        self.metas, self.values = metas, values  # swapped at the end: a concurrent pick never sees half

    def add_value(self, clase: str, variante: str, key: str) -> None:
        """Note that a value clip now exists."""
        self.values.add((clase, variante, key))

    def has_recording(self, line: Line) -> bool:
        """True if the line has pieces recorded for its current text."""
        meta = self.metas.get(line.id)
        return bool(meta) and meta["texto"] == line.text

    def parts(self, line: Line, values: dict[str, Any]) -> list[tuple[Any, ...]] | None:
        """The pieces to join to say ``line`` with ``values``, or ``None`` if any is missing.

        Returns:
            ``("trozo", path)`` and ``("valor", path, rms)`` items in speaking order.
        """
        meta = self.metas.get(line.id)
        if meta is None or meta["texto"] != line.text:
            return None
        try:
            slots = line_slots(line.text)
        except ValueError:
            return None
        if not slots or not spliceable(f for f, _ in slots):
            return None
        holes = [p for p in meta["piezas"] if "hueco" in p]
        if len(holes) != len(slots):
            return None
        result: list[tuple[Any, ...]] = []
        todo = iter(slots)
        for piece in meta["piezas"]:
            if "trozo" in piece:
                result.append(("trozo", self.folder / TROZOS_DIR / line.id / piece["trozo"]))
                continue
            field, variant = next(todo)
            clase = FIELD_CLASS[field]
            if piece["clase"] != clase or piece["variante"] != variant or field not in values:
                return None
            names = split_names(str(values[field])) if clase == "nombre" else [str(values[field])]
            if names is None:
                return None
            for j, name in enumerate(names):
                last = len(names) - j
                kind = variant if last == 1 else "lista_y" if last == 2 else "lista_coma"
                found = value_key(clase, name)
                if found is None or (clase, kind, found[1]) not in self.values:
                    return None
                path = self.values_root / VALORES_DIR / clase / kind / f"{found[1]}.wav"
                result.append(("valor", path, float(piece["rms"])))
        return result


def _read(path: Path) -> array.array[int]:
    with wave.open(str(path), "rb") as wav:
        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError(f"{path.name}: hace falta WAV mono, 16 bits, {SAMPLE_RATE} Hz")
        samples = array.array("h")
        samples.frombytes(wav.readframes(wav.getnframes()))
    return samples


def _rms(samples: array.array[int]) -> float:
    return math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768 if samples else 0.0


def assemble(parts: list[tuple[Any, ...]], dest: Path) -> None:
    """Join ``parts`` (see ``SpliceIndex.parts``) into one WAV at ``dest``.

    Value clips are scaled to the RMS of the filler they replace (gain 0.5-2.0); consecutive pieces get a
    12 ms equal-power crossfade.

    Raises:
        ValueError: If there are no parts or a file has the wrong format.
        OSError: If a file cannot be read or written.
    """
    if not parts:
        raise ValueError("no hay trozos que unir")
    out: list[float] = []
    air = [0.0] * round(VALUE_AIR * SAMPLE_RATE)
    for part in parts:
        samples = [float(s) for s in _read(part[1])]
        if part[0] == "valor":
            own = _rms(_read(part[1]))
            gain = min(max(part[2] / own, GAIN_RANGE[0]), GAIN_RANGE[1]) if own > 0 else 1.0
            samples = [s * gain for s in samples]
            # a short breath before the value so it is not rushed in (its clip already ends in >= 200 ms of quiet)
            samples = (air if out else []) + samples
        overlap = min(CROSSFADE, len(out), len(samples)) if out else 0
        for i in range(overlap):
            theta = (math.pi / 2) * i / (overlap - 1) if overlap > 1 else 0.0
            out[len(out) - overlap + i] = out[len(out) - overlap + i] * math.cos(theta) + samples[i] * math.sin(theta)
        out.extend(samples[overlap:])
    pcm = array.array("h", (max(-32768, min(32767, round(s))) for s in out))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(dest), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm.tobytes())


def value_items(clase: str, values: Iterable[str], variants: set[str], index: SpliceIndex,
                seen: set[tuple[str, str, str]], start: int = 1) -> list[dict[str, Any]]:
    """Manifest items for the value clips of ``clase`` that are not recorded yet.

    ``variants`` are the positions lines use for the class; names also get the list variants. A name value
    with « y » («Ana y Luis») is split in its names. ``seen`` collects what was already asked.
    """
    variants = set(variants)
    if clase == "nombre" and variants:
        variants |= set(LIST_VARIANTS)
    items: list[dict[str, Any]] = []
    for value in values:
        for single in (split_names(value) or []) if clase == "nombre" else [value]:
            found = value_key(clase, single)
            if found is None:
                continue
            for variante in sorted(variants):
                key = (clase, variante, found[1])
                if key in index.values or key in seen:
                    continue
                seen.add(key)
                items.append({"n": start + len(items), "tipo": "valor", "clase": clase, "variante": variante,
                              "slug": found[1], "texto": value_carrier(variante, found[0]),
                              "palabras": found[0] + (" y" if variante == "lista_y" else "")}
                              | ({"hasta_siguiente": True} if variante in LIST_VARIANTS else {}))
    return items


def used_variants(presenter: Presenter, clase: str) -> set[str]:
    """The positions in which the spliceable lines of ``presenter`` use slots of ``clase``."""
    found: set[str] = set()
    for lines in presenter.cues.values():
        for line in lines:
            built = line_carrier(line.text) if line.fields else None
            if built is not None:
                found |= {h["variante"] for h in built[1] if h["clase"] == clase}
    return found


def build_manifest(presenter: Presenter, library: Any, names: Iterable[str], folder: Path,
                   award_titles: Iterable[str] | None = None) -> dict[str, int]:
    """Write ``manifest.json`` and ``guion.txt`` in ``folder`` for the alignment tool.

    Lists every spliceable line without a fresh recording and every missing value clip (category names,
    numbers 1-20, award titles and ``names``), only in the variants some line uses for that class.

    Returns:
        Counts: ``lineas`` (spliceable lines), ``grabadas`` (already as pieces), ``frases``, ``valores``.
    """
    if award_titles is None:
        from familygame.game.ceremony import AWARD_TITLES as award_titles
    index = presenter.splice or SpliceIndex(Path())
    items: list[dict[str, Any]] = []
    used: dict[str, set[str]] = {}
    total = recorded = 0
    for lines in presenter.cues.values():
        for line in lines:
            built = line_carrier(line.text) if line.fields else None
            if built is None:
                continue
            total += 1
            for hole in built[1]:
                used.setdefault(hole["clase"], set()).add(hole["variante"])
            if index.has_recording(line):
                recorded += 1
                continue
            items.append({"n": len(items) + 1, "tipo": "frase", "linea": line.id, "texto_linea": line.text,
                          "texto": built[0], "huecos": built[1]})
    frases = len(items)
    wanted: dict[str, list[str]] = {
        "nombre": [n.strip() for n in names if n.strip()],
        "categoria": [c.name for c in library.categories.values()],
        "numero": [str(n) for n in range(1, 21)],
        "premio": list(award_titles),
    }
    seen: set[tuple[str, str, str]] = set()
    for clase, values in wanted.items():
        items += value_items(clase, values, used.get(clase, set()), index, seen, len(items) + 1)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(
        json.dumps({"version": 1, "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / "guion.txt").write_text("".join(i["texto"] + "\n" for i in items), encoding="utf-8")
    return {"lineas": total, "grabadas": recorded, "frases": frases, "valores": len(items) - frases}
