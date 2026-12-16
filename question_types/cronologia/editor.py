from familygame.editor.values import FormatoError, number

KEYS = ("eventos",)
OPTIONS = False
HELP = "Escribe «eventos:» y debajo un evento con sangría por línea, con el formato «año | hecho»."
EXAMPLE = """
Ordena estas sedes olímpicas de verano.
eventos:
  1988 | Seúl
  1992 | Barcelona
  2000 | Sídney
"""


def to_raw(block, raw):
    events = []
    for line in block.lines("eventos"):
        year, sep, title = line.partition("|")
        if not sep or not title.strip():
            raise FormatoError("cada evento se escribe «año | hecho»")
        events.append([number(year, "año"), title.strip()])
    raw["eventos"] = events
