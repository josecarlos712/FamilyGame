from familygame.editor.values import FormatoError

KEYS = ("pistas",)
OPTIONS = True
HELP = "Escribe «pistas:» y una pista por línea con sangría. Usa «-» para las opciones falsas y «+» para la correcta."
EXAMPLE = """
¿Qué planeta es?
pistas:
  Tiene dos lunas.
  Su superficie tiene un tono rojizo.
- Venus
+ Marte
- Mercurio
"""


def to_raw(block, raw):
    correct = [option.text for option in block.options if option.correct]
    if len(correct) != 1:
        raise FormatoError("marca exactamente una opción con «+»")
    raw["pistas"] = block.lines("pistas")
    raw["opciones"] = [option.text for option in block.options]
    raw["correcta"] = correct[0]
