from familygame.editor.values import FormatoError

KEYS = ("parejas",)
OPTIONS = False
HELP = "Escribe «parejas:» y debajo una pareja con sangría por línea, con el formato «izquierda | derecha»."
EXAMPLE = """
Empareja cada elemento con su símbolo.
parejas:
  Oro | Au
  Plata | Ag
  Hierro | Fe
"""


def to_raw(block, raw):
    pairs = []
    for line in block.lines("parejas"):
        left, sep, right = line.partition("|")
        if not sep or not left.strip() or not right.strip():
            raise FormatoError("cada pareja se escribe «izquierda | derecha»")
        pairs.append([left.strip(), right.strip()])
    raw["parejas"] = pairs
