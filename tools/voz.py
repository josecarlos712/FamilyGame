"""Estado de las grabaciones de la presentadora.

Uso:
    .venv\\Scripts\\python tools\\voz.py                 resumen por situación y por categoría
    .venv\\Scripts\\python tools\\voz.py --sincronizar   crea/actualiza audio/preguntas/<categoria>/lecturas.toml
    .venv\\Scripts\\python tools\\voz.py --pendientes    lo que aún no tiene audio real (texto y ruta)
    .venv\\Scripts\\python tools\\voz.py --csv voz.csv   lo pendiente en CSV (id;texto;ruta) para IndexTTS
    .venv\\Scripts\\python tools\\voz.py --crear-vacios  crea un archivo vacío en cada ruta que falte
    .venv\\Scripts\\python tools\\voz.py --trozos DIR [--nombres "Ana,Luis"]
                                                        escribe DIR/manifest.json y DIR/guion.txt: lo que hay que grabar
                                                        para decir las frases con huecos a trozos (ver docs/presentadora.md)
    (añade --preguntas a --pendientes/--csv/--crear-vacios para incluir las lecturas de preguntas, que son miles)

Diálogo: presentadora/personalidades/<id>/frases.toml, audios en .../<id>/audio/<situación>/... (--personalidad)
Lecturas de preguntas: presentadora/audio/preguntas/<categoria>/lecturas.toml y sus audios al lado.

Una frase tiene audio cuando el archivo al que apunta su campo «audio» en frases.toml
existe y es una grabación de verdad (MP3, OGG, WAV o FLAC). Si no (no existe, está vacío o es otra
cosa), es solo un puntero: no se reproduce y la tele usa la voz del navegador. Las frases con huecos ({nombre}...) se dicen a trozos si están grabados (--trozos); si no, con esa voz.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from familygame.categories import load_library  # noqa: E402
from familygame.host.presenter import Presenter  # noqa: E402
from familygame.host.readings import sync_readings  # noqa: E402
from familygame.host.splice import build_manifest, line_carrier  # noqa: E402
from familygame.questions.base import Environment  # noqa: E402
from familygame.questions.registry import load_question_types  # noqa: E402

FOLDER = ROOT / "presentadora"


def sync() -> None:
    registry = load_question_types(ROOT / "question_types")
    library = load_library(ROOT / "preguntas", registry, Environment(internet=True, google_maps_api_key=""))
    report = sync_readings(library, FOLDER)
    for cat, r in report.items():
        extra = f", {r['orphans']} ya no están en el juego" if r["orphans"] else ""
        print(f"{cat:28} {r['added']:5} nuevas, {r['kept']:5} sin cambios{extra}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pendientes", action="store_true", help="lista las frases fijas sin audio real")
    parser.add_argument("--csv", type=Path, help="guarda las pendientes en este CSV (id;texto;ruta)")
    parser.add_argument("--sincronizar", action="store_true", help="crea o actualiza las lecturas de preguntas")
    parser.add_argument("--preguntas", action="store_true", help="incluye las lecturas de preguntas en la lista")
    parser.add_argument("--crear-vacios", action="store_true", help="crea archivos vacíos donde falte el audio")
    parser.add_argument("--trozos", type=Path, help="escribe aquí manifest.json y guion.txt para grabar a trozos")
    parser.add_argument("--nombres", default="", help="nombres de jugadores a grabar con --trozos (separados por comas)")
    parser.add_argument("--personalidad", default="tia-navidad", help="personalidad a revisar (carpeta de presentadora/personalidades)")
    args = parser.parse_args()
    folder = FOLDER / "personalidades" / args.personalidad

    if args.sincronizar:
        sync()
        return 0
    presenter = Presenter.load(folder, FOLDER)
    for err in presenter.errors:
        print(f"⚠ {err}")
    if args.trozos:
        library = load_library(ROOT / "preguntas", load_question_types(ROOT / "question_types"),
                               Environment(internet=True, google_maps_api_key=""))
        res = build_manifest(presenter, library, args.nombres.split(","), args.trozos)
        skipped = sum(1 for lines in presenter.cues.values() for line in lines
                      if line.fields and line_carrier(line.text) is None)
        print(f"{args.trozos}: {res['frases']} frases y {res['valores']} valores por grabar "
              f"({res['grabadas']} de {res['lineas']} frases con huecos ya a trozos; "
              f"{skipped} con huecos sin trozos posibles: siguen con la voz del navegador)")
        return 0
    status = presenter.audio_status(folder)
    pending = [(line, path) for line, path, real in status if line.fixed and not real]
    if args.preguntas:
        pending += [(r, r.path) for r in presenter.readings.values() if not r.real]

    if args.crear_vacios:
        made = 0
        targets = [path for line, path, _real in status]  # templated lines too: the folder shows them
        if args.preguntas:
            targets += [r.path for r in presenter.readings.values()]
        for path in targets:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                made += 1
        print(f"{made} archivos vacíos creados (los que ya había no se tocan)")
        return 0
    if args.csv:
        with args.csv.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, delimiter=";")
            writer.writerow(["id", "texto", "ruta"])
            writer.writerows([line.id, line.text, str(path)] for line, path in pending)
        print(f"{len(pending)} frases pendientes guardadas en {args.csv}")
        return 0
    if args.pendientes:
        for line, path in pending:
            print(f"{line.id}\n  «{line.text}»\n  → {path.relative_to(folder.resolve())}")
        print(f"\n{len(pending)} frases fijas sin grabar")
        return 0

    by_cue: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # grabadas, sin grabar, con huecos
    for line, _path, real in status:
        cue = line.id.rsplit(".", 1)[0]
        by_cue[cue][2 if not line.fixed else 0 if real else 1] += 1
    print(f"{'Situación':32} {'grabadas':>9} {'pendientes':>11} {'con huecos':>11}")
    for cue, (done, todo, holes) in by_cue.items():
        print(f"{cue:32} {done:9} {todo:11} {holes:11}")
    totals = [sum(v[i] for v in by_cue.values()) for i in range(3)]
    print(f"{'TOTAL':32} {totals[0]:9} {totals[1]:11} {totals[2]:11}   ({sum(totals)} frases)")

    by_cat: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for reading in presenter.readings.values():
        by_cat[reading.key.split(":", 1)[0]][0 if reading.real else 1] += 1
    if not by_cat:
        print("\nLecturas de preguntas: aún no hay ninguna (créalas con --sincronizar)")
        return 0
    print(f"\n{'Lecturas de preguntas':32} {'grabadas':>9} {'pendientes':>11}")
    for cat, (done, todo) in sorted(by_cat.items()):
        print(f"{cat:32} {done:9} {todo:11}")
    print(f"{'TOTAL':32} {sum(v[0] for v in by_cat.values()):9} {sum(v[1] for v in by_cat.values()):11}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
