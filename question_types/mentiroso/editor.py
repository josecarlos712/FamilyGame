KEYS = ("verdad", "alternativa", "equivalentes")
OPTIONS = False
HELP = "Pon la respuesta real en «verdad» y una falsa de reserva en «alternativa». Separa las variantes de «equivalentes» con |."
EXAMPLE = """
¿De qué color se ve el resplandor alrededor del Sol al atardecer en Marte?
verdad: Azul
alternativa: Verde
equivalentes: Azul claro | Azulado
"""


def to_raw(block, raw):
    raw["verdad"] = block.text("verdad")
    raw["alternativa"] = block.text("alternativa")
    if block.has("equivalentes"):
        raw["equivalentes"] = block.text("equivalentes")
