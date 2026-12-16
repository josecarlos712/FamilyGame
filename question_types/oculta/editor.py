from pathlib import Path
from runpy import run_path

from familygame.editor.values import number

_test = run_path(str(Path(__file__).resolve().parents[1] / "test/editor.py"))
KEYS = (*_test["KEYS"], "recurso", "descubrir")
OPTIONS = True
HELP = "Escribe el enunciado y las opciones. Indica recurso y, si quieres, los segundos de revelado en descubrir."
EXAMPLE = """Identifica el país de la imagen.
recurso: bandera-1.png
descubrir: 10
+ Japón
- Francia
- Ucrania
"""


def to_raw(block, raw):
    _test["to_raw"](block, raw)
    raw["recurso"] = block.text("recurso")
    if block.has("descubrir"):
        raw["descubrir"] = number(block.text("descubrir"), "descubrir")
