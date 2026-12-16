from pathlib import Path
from runpy import run_path

from familygame.editor.values import number

_test = run_path(str(Path(__file__).resolve().parents[1] / "test/editor.py"))
KEYS = (*_test["KEYS"], "recurso", "detalle", "observar")
OPTIONS = True
HELP = "Escribe el aviso inicial y las opciones. Indica recurso, detalle (la pregunta posterior) y observar (segundos)."
EXAMPLE = """Fíjate en lo que hay sobre la mesa.
recurso: mesa-1.png
detalle: ¿De qué color era la taza?
observar: 6
+ Verde
- Roja
- Azul
"""


def to_raw(block, raw):
    _test["to_raw"](block, raw)
    for key in ("recurso", "detalle"):
        raw[key] = block.text(key)
    if block.has("observar"):
        raw["observar"] = number(block.text("observar"), "observar")
