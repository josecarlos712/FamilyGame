from familygame.editor.values import FormatoError

KEYS = ()
OPTIONS = True
HELP = "Escribe un enunciado que invite a elegir lo mismo. Añade entre 2 y 6 líneas «- opción»."
EXAMPLE = """
Elegid el mismo sabor de helado.
- Chocolate
- Vainilla
- Fresa
- Limón
"""


def to_raw(block, raw):
    if any(option.correct for option in block.options):
        raise FormatoError("usa «-» en todas las opciones")
    raw["opciones"] = [option.text for option in block.options]
