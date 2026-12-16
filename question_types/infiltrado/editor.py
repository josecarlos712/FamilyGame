KEYS = ("palabra", "variante")
OPTIONS = False
HELP = "El enunciado puede orientar con un tema general. Escribe dos palabras relacionadas en «palabra» y «variante»."
EXAMPLE = """
Una pista sobre algo que se come.
palabra: Tortilla
variante: Revuelto
"""


def to_raw(block, raw):
    raw["palabra"] = block.text("palabra")
    raw["variante"] = block.text("variante")
