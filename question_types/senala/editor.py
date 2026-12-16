from familygame.editor.values import number

KEYS = ("recurso", "x", "y", "radio")
HELP = "Indica recurso, x, y y radio en proporciones de 0 a 1. El origen está arriba a la izquierda."
EXAMPLE = """Marca el centro de la figura redonda.
recurso: formas-1.png
x: 0.25
y: 0.36
radio: 0.09
"""


def to_raw(block, raw):
    raw["recurso"] = block.text("recurso")
    for key in ("x", "y", "radio"):
        if block.has(key):
            raw[key] = number(block.text(key), key)
