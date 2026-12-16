"""Extend the listening and visual rounds with more subjects from the bank."""

import re


PICTURES = {
    "animales-y-naturaleza": {
        "Ballena azul": "🐋🔵", "Elefante": "🐘",
        "Chimpancé": "🐒", "Cerdo doméstico": "🐖", "Camaleón": "🦎",
        "Víbora": "🐍", "Sapo partero": "🐸🥚", "Pez vela": "🐟⛵",
    },
    "anos-80-90": {
        "Parque Jurásico": "🦖🏞️", "La bella y la bestia": "🌹👹",
        "La bola de cristal": "🔮", "Farmacia de guardia": "💊🌙",
        "Eye of the Tiger": "👁️🐅", "Like a Prayer": "🙏🎵",
    },
    "arte": {
        "Fuego": "🔥", "Centauro": "🐴🏹", "Iglú": "🧊🏠",
        "Gran Pirámide de Guiza": "🔺🏜️", "Thor": "🔨⚡",
    },
    "ciencia": {
        "Hongos": "🍄",
        "Lluvia": "🌧️", "Oro": "🥇", "Jirafa": "🦒",
        "Vaca": "🐄", "Oveja": "🐑", "Arcoíris": "🌈",
    },
    "cine-y-tv": {
        "El Gato con Botas": "🐈🥾", "Harry Potter": "🪄⚡",
        "La bella y la bestia": "🌹👹", "Darth Vader": "👤🔴🌌",
        "Central Perk": "☕🛋️",
    },
    "cultura": {
        "Leche": "🥛", "Manzana": "🍎", "Trigo": "🌾",
        "Vacas": "🐄", "Setas": "🍄", "Monedas": "🪙",
        "Vaqueros azules": "👖",
    },
    "deportes": {
        "Fútbol": "⚽", "Motociclismo": "🏍️", "Fútbol americano": "🏈",
        "Ciclismo": "🚴", "Natación": "🏊", "Piragüismo en eslalon": "🛶",
    },
    "la-que-se-avecina": {
        "De jardinero": "🧑‍🌾", "Es pianista": "🎹", "Mariscos Recio": "🦞🦐",
    },
    "tecnologia": {
        "Videollamadas": "📱📹", "El ventilador del PC": "💻💨",
        "Lightning": "⚡🔌", "iCloud": "☁️🍎", "Binario (0 y 1)": "0️⃣1️⃣",
        "Ctrl + V": "📋", ".mp3": "🎵", "Linux": "🐧",
    },
}

# Keep approximate estimates and unit conversions out of the counting game.
COUNT_SLIDER = {
    "animales-y-naturaleza": ("vértebras cervicales",),
    "anos-80-90": ("Tours consecutivos",),
    "arte": ("cuerdas tiene un violín",),
    "cine-y-tv": ("saga cinematográfica de «Harry Potter»", "temporadas tuvo", "hasta 2025"),
    "cultura": ("colores tiene la bandera de España",),
    "deportes": ("hasta 2024", "ganó Miguel Induráin", "Mundial de 2010",
                 "baloncesto en pista", "balonmano en pista", "masculino ha ganado Italia"),
    "geografia": ("islas principales",),
    "historia": ("al heredar el trono en 1833",),
    "la-que-se-avecina": ("Ojos de Pollo", "se incorpora"),
}
COUNT_TEST = re.compile(r"¿(?:En |Cada )cuánt|¿Qué (?:dorsal|número de aros)|¿Cuál es la raíz cuadrada")
SHORT_SUMS = {"2 + 3 =", "4 + 4 =", "10 − 4 =", "8 − 5 ="}


def _quantity(q, rules):
    if q.type_id == "slider":
        answer = q.raw.get("respuesta")
        if type(answer) is int and answer in range(2, 9) and any(rule in q.prompt for rule in rules):
            return answer
    elif q.type_id == "test" and not q.image and (COUNT_TEST.match(q.prompt) or q.prompt in SHORT_SUMS):
        answer = q.options[q.correct_index]
        if re.fullmatch("[2-8]", answer):
            return int(answer)
    return None


def variants(category):
    if category.specialist:
        return
    pictures = PICTURES.get(category.id, {}).copy()
    rules = COUNT_SLIDER.get(category.id, ())
    for q in category.questions:
        if q.type_id == "test" and not q.image and q.shuffle and 3 <= len(q.options) <= 4:
            answer = q.options[q.correct_index]
            if answer in pictures and max(map(len, q.options)) <= 25 and len(q.prompt) <= 110:
                yield {
                    "tipo": "oculta", "enunciado": q.prompt, "opciones": q.options, "correcta": answer,
                    "pictograma": pictures.pop(answer), "dificultad": q.difficulty, "tiempo": 22,
                }, [q]
        quantity = _quantity(q, rules)
        if quantity is not None and not q.image and len(q.prompt) <= 110:
            yield {
                "tipo": "audio", "enunciado": q.prompt + " Compara la respuesta con las campanadas.",
                "cantidad": quantity, "dificultad": q.difficulty, "tiempo": 25,
            }, [q]
