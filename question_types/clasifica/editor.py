KEYS = ("izquierda", "derecha", "grupo_izquierda", "grupo_derecha")
OPTIONS = False
HELP = "Pon los nombres en «izquierda:» y «derecha:». Escribe las tarjetas con sangría bajo «grupo_izquierda:» y «grupo_derecha:»."
EXAMPLE = """
¿Planeta rocoso o gigante?
izquierda: Rocosos
derecha: Gigantes
grupo_izquierda:
  Marte
  Venus
grupo_derecha:
  Júpiter
  Saturno
"""


def to_raw(block, raw):
    for key in ("izquierda", "derecha"):
        raw[key] = block.text(key)
    for key in ("grupo_izquierda", "grupo_derecha"):
        raw[key] = block.lines(key)
