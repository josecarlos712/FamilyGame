"""Reescribe para leer en voz alta las lecturas con cifras, siglas o símbolos que aún no tienen audio.

Uso:
    .venv\\Scripts\\python tools\\voz_normalizar.py              muestra los cambios (no escribe nada)
    .venv\\Scripts\\python tools\\voz_normalizar.py --aplicar    los guarda en presentadora/audio/preguntas/*/lecturas.toml

Solo cambia el «texto» que lee la presentadora; el enunciado de la pregunta no se toca. Las lecturas
ya grabadas tampoco: su audio dice el texto que tenían. Después, voz_noche.py las graba como las demás.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from familygame.host.readings import READINGS_DIR, load_readings  # noqa: E402
from familygame.host.speech import speakable  # noqa: E402
from voz_noche import is_clean, read_aloud_keys  # noqa: E402

LINE = re.compile(r'^(?P<digest>\w+) = \{ texto = (?P<text>"(?:[^"\\]|\\.)*"), audio = (?P<audio>"[^"]*") \}$')


def rewrite(file: Path, cat: str, todo: set[str]) -> list[tuple[str, str]]:
    """New text for the readings of ``todo`` in one file, as (before, after) pairs; lines are changed in place."""
    changes: list[tuple[str, str]] = []
    lines = file.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        m = LINE.match(line)
        if not m or f"{cat}:{m['digest']}" not in todo:
            continue
        before = json.loads(m["text"])
        after = speakable(before)
        if after != before:
            changes.append((before, after))
            lines[i] = f"{m['digest']} = {{ texto = {json.dumps(after, ensure_ascii=False)}, audio = {m['audio']} }}"
    if changes:
        file.with_suffix(".tmp").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aplicar", action="store_true", help="guarda los cambios en los lecturas.toml")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]

    folder = ROOT / "presentadora"
    readings, _ = load_readings(folder)
    keys = read_aloud_keys()
    todo = {k for k, r in readings.items() if k in keys and not r.real and not is_clean(r.text)}
    total, unclean = 0, []
    for file in sorted((folder / READINGS_DIR).glob("*/lecturas.toml")):
        changes = rewrite(file, file.parent.name, todo)
        tmp = file.with_suffix(".tmp")
        if not changes:
            continue
        total += len(changes)
        unclean += [after for _, after in changes if not is_clean(after)]
        print(f"{file.parent.name:24} {len(changes):4} reescritas")
        if args.aplicar:
            tmp.replace(file)
        else:
            tmp.unlink()
            for before, after in changes[:2]:
                print(f"    {before}\n    -> {after}")
    print(f"Total: {total} reescritas de {len(todo)} con cifras, siglas o símbolos sin grabar.")
    for text in unclean:
        print("  sigue sin poder leerse:", text)
    if not args.aplicar:
        print("Nada guardado. Añade --aplicar para guardar.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
