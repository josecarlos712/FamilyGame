"""Use real quiz subjects for conversation, visual clues and listening rounds."""

from __future__ import annotations

import re


# The cue is a drawing or a rebus for the source answer. Avoid flag emoji (not
# supported by some Windows TVs). The original options remain the distractors.
PICTURES = {
    "animales-y-naturaleza": {
        "Nutria": "🦦", "Bambú": "🎍", "Murciélago": "🦇", "Águila": "🦅",
        "Loro": "🦜", "Pulpo": "🐙", "Foca": "🦭", "Cangrejo": "🦀",
        "Abeja": "🐝", "Escorpión": "🦂", "Hormiga": "🐜", "Conejo": "🐇",
        "Panda gigante": "🐼", "Delfín": "🐬", "Perro": "🐕", "Rinoceronte": "🦏",
        "Pez globo": "🐡", "Castor": "🦫", "Mariposa": "🦋", "Caracol": "🐌",
    },
    "ciencia": {"Saturno": "🪐", "Sol": "☀️", "ADN": "🧬", "Músculo": "💪",
                "Flores": "💐", "Corazón": "❤️", "Cerebro": "🧠", "Luna": "🌙"},
    "cultura": {"Aguacate": "🥑", "Oveja": "🐑", "Destornillador": "🪛", "Pescado": "🐟",
                "Arroz": "🍚", "Patatas": "🥔", "Té": "🍵", "Uvas": "🍇", "Navidad": "🎄",
                "Tren bala": "🚅", "Paella": "🥘", "Lechuga": "🥬"},
    "deportes": {"Golf": "⛳", "Baloncesto": "🏀", "Curling": "🥌", "Skateboard": "🛹",
                 "Tenis": "🎾", "Rugby": "🏉", "Bádminton": "🏸", "Boxeo": "🥊"},
    "anos-80-90": {"Titanic": "🚢🧊", "El rey león": "👑🦁", "VHS": "📼", "Polaroid": "📷",
                   "Hijo de la luna": "👶🌙", "Dragon Ball": "🐉🟠", "Verano azul": "☀️🔵"},
    "arte": {"Piano": "🎹", "Guitarra": "🎸", "Violín": "🎻", "Trompeta": "🎺"},
    "tecnologia": {"Modo avión": "✈️", "Apple": "🍎", "Windows": "🪟", "Python": "🐍",
                   "Android": "🤖", "AirPods": "🎧", "Google Maps": "🗺️📍"},
    "historia": {"Titanic": "🚢🧊", "Pompeya": "🌋🏛️", "Bisonte": "🦬"},
    "cine-y-tv": {"Pez payaso": "🐠", "La casa de papel": "🏠📄", "Baloncesto": "🏀",
                  "Titanic": "🚢🧊", "El rey león": "👑🦁"},
    "la-que-se-avecina": {"Una cerradura": "🔐", "En una caravana": "🚐", "Una peluquería": "💇"},
}

# Each hypothetical situation is tied to a subject present in the selected file.
VOTES = {
    "animales-y-naturaleza": {
        "Lince ibérico": "¿Quién vería un lince antes que el guía de la excursión?",
        "Loro": "¿A quién imitaría el loro de casa al sonar el teléfono?",
        "Ártico": "¿Quién llevaría bañador a un viaje al Ártico por si acaso?",
    },
    "anos-80-90": {
        "Macarena": "¿Quién se levantaría a bailar la Macarena con los primeros acordes?",
        "Tamagotchi": "¿Quién se despertaría de madrugada para dar de comer a su Tamagotchi?",
        "VHS": "¿Quién tendría todavía una boda familiar grabada en VHS?",
    },
    "arte": {
        "Piano": "¿Quién se sentaría al piano de un hotel aunque solo supiera tocar una canción?",
        "La Mona Lisa": "¿Quién imitaría mejor la sonrisa de la Mona Lisa para una foto?",
        "Salvador Dalí": "¿Quién se dejaría el bigote de Dalí para una fiesta de disfraces?",
    },
    "ciencia": {
        "Marte": "¿Quién se apuntaría al primer viaje a Marte sin preguntar cuánto dura?",
        "Einstein": "¿Quién acabaría explicándole a Einstein su propia teoría?",
        "Saturno": "¿Quién montaría un telescopio en la terraza para ver los anillos de Saturno?",
    },
    "cine-y-tv": {
        "Steven Spielberg": "¿Quién se creería Spielberg al grabar el vídeo de las vacaciones?",
        "Jordi Hurtado": "¿Quién podría sustituir a Jordi Hurtado en un concurso de la tele?",
        "Springfield": "¿Quién sabría llegar a casa de los Simpson sin perderse por Springfield?",
    },
    "cultura": {
        "Paella": "¿Quién se ofrecería a hacer una paella para veinte sin haber hecho una para dos?",
        "Uvas": "¿Quién se comería las uvas durante los cuartos?",
        "Destornillador": "¿Quién montaría un armario sin instrucciones y acabaría con tres tornillos de sobra?",
    },
    "deportes": {
        "Wimbledon": "¿A quién le costaría más guardar silencio durante un partido en Wimbledon?",
        "Golf": "¿Quién celebraría un acierto en el minigolf como si hubiese ganado un mundial?",
        "Miguelón": "¿Quién se pondría a rueda de Induráin y pediría parar en la primera cuesta?",
    },
    "geografia": {
        "París": "¿Quién volvería de París con una maleta llena de cruasanes?",
        "Sáhara": "¿Quién se llevaría un paraguas al Sáhara por si cambia el tiempo?",
        "Roma": "¿Quién planearía una escapada a Roma pensando solo en dónde comer?",
    },
    "historia": {
        "Tutankamón": "¿Quién abriría la tumba de Tutankamón aunque le hablasen de una maldición?",
        "Romanos": "¿Quién organizaría una cena de romanos y exigiría que todos fueran en toga?",
        "Titanic": "¿Quién querría dirigir la evacuación del Titanic con un silbato?",
    },
    "la-que-se-avecina": {
        "Mariscos Recio": "¿Quién le regatearía el precio de las gambas al dueño de Mariscos Recio?",
        "Coque": "¿Quién se quedaría de charla con Coque en el portal toda la mañana?",
        "Amador": "¿Quién acabaría metiéndose en un lío por hacerle un favor a Amador?",
    },
    "tecnologia": {
        "Modo avión": "¿Quién pondría el móvil en modo avión y después se quejaría de que nadie le llama?",
        "Excel": "¿Quién llevaría en Excel la cuenta de quién ha ganado cada partida?",
        "Alexa": "¿Quién acabaría dándole las gracias a Alexa por poner el temporizador?",
    },
}


def variants(category):
    if category.specialist:
        return
    pictures = PICTURES.get(category.id, {}).copy()
    votes = VOTES.get(category.id, {}).copy()
    for q in category.questions:
        if q.type_id != "test" or q.image:
            continue
        answer = q.options[q.correct_index]
        if answer in votes:
            yield {"tipo": "votacion", "enunciado": votes.pop(answer)}, [q]
        if (answer in pictures and q.shuffle and 3 <= len(q.options) <= 4
                and max(map(len, q.options)) <= 25 and len(q.prompt) <= 110):
            yield {
                "tipo": "oculta", "enunciado": q.prompt, "opciones": q.options, "correcta": answer,
                "pictograma": pictures.pop(answer), "dificultad": q.difficulty, "tiempo": 22,
            }, [q]
        if (re.fullmatch("[2-8]", answer) and q.prompt.startswith(("¿Cuánt", "¿Con cuánt"))
                and len(q.prompt) <= 100 and not re.search("hasta hoy|actualmente", q.prompt)):
            yield {
                "tipo": "audio", "enunciado": q.prompt + " Compara la respuesta con las campanadas.",
                "cantidad": int(answer), "dificultad": q.difficulty, "tiempo": 25,
            }, [q]
