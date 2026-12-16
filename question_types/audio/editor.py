from pathlib import Path
from runpy import run_path

_test = run_path(str(Path(__file__).resolve().parents[1] / "test/editor.py"))
KEYS = (*_test["KEYS"], "sonido")
OPTIONS = True
HELP = "Escribe el enunciado y las opciones. Los sonidos disponibles son timbre, sirena y reloj."
EXAMPLE = """¿Qué aparato podría hacer este sonido?
sonido: timbre
+ Un timbre
- Una sirena
- Un reloj
"""


def to_raw(block, raw):
    _test["to_raw"](block, raw)
    raw["sonido"] = block.text("sonido")
