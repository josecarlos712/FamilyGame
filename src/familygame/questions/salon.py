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
        "Lince ibérico": "¿Quién buscaría al lince con unos prismáticos puestos del revés?",
        "Ballena azul": "¿Quién intentaría fotografiar una ballena y acabaría con cien fotos del agua?",
        "Bambú": "¿Quién llenaría el salón de bambú antes de comprobar si cabe el sofá?",
        "Chimpancé": "¿Quién perdería un concurso de hacer muecas contra un chimpancé?",
        "Potro": "¿Quién le pondría al potro un nombre tan largo que no cabría en la cuadra?",
        "Elefante africano": "¿Quién se ofrecería a bañar un elefante con una regadera?",
        "Murciélago": "¿Quién pediría a los murciélagos que bajasen el volumen para dormir?",
        "Ballena jorobada": "¿Quién le haría los coros a una ballena en una excursión en barco?",
        "Lince ibérico": "¿Quién vería un lince antes que el guía de la excursión?",
        "Loro": "¿A quién imitaría el loro de casa al sonar el teléfono?",
        "Ártico": "¿Quién llevaría bañador a un viaje al Ártico por si acaso?",
    },
    "anos-80-90": {
        "Mecano": "¿Quién organizaría un homenaje a Mecano y se reservaría todas las canciones?",
        "Hijo de la luna": "¿Quién cantaría Hijo de la luna mirando dramáticamente por la ventana?",
        "Alaska": "¿Quién aparecería en una cena con un peinado digno de Alaska?",
        "Hombres G": "¿Quién se sabría todo el estribillo de Hombres G y se inventaría las estrofas?",
        "Duncan Dhu": "¿Quién montaría un dúo como Duncan Dhu y discutiría por el nombre antes de ensayar?",
        "La chica de ayer": "¿Quién pediría La chica de ayer tres veces en la misma fiesta?",
        "Macarena": "¿Quién daría una clase de la Macarena y se equivocaría en el primer giro?",
        "Estopa": "¿Quién convertiría un atasco en un concierto de Estopa?",
        "Macarena": "¿Quién se levantaría a bailar la Macarena con los primeros acordes?",
        "Tamagotchi": "¿Quién se despertaría de madrugada para dar de comer a su Tamagotchi?",
        "VHS": "¿Quién tendría todavía una boda familiar grabada en VHS?",
    },
    "arte": {
        "Iglú": "¿Quién decoraría un iglú con una manta para que quedase más acogedor?",
        "Tipi": "¿Quién montaría un tipi en el salón y cobraría entrada?",
        "Fortaleza": "¿Quién convertiría su casa en una fortaleza para evitar visitas inesperadas?",
        "Muro de Adriano": "¿Quién pasearía junto al Muro de Adriano y se quejaría de que no hay atajo?",
        "Gran Pirámide de Guiza": "¿Quién llevaría un metro para comprobar el tamaño de la Gran Pirámide?",
        "Bruselas": "¿Quién volvería de Bruselas con más recuerdos que ropa?",
        "Agra, India": "¿Quién posaría ante el Taj Mahal durante media hora hasta conseguir la foto?",
        "Kuala Lumpur, Malasia": "¿Quién viajaría a Kuala Lumpur y dedicaría el primer día a buscar su desayuno de siempre?",
        "Piano": "¿Quién se sentaría al piano de un hotel aunque solo supiera tocar una canción?",
        "La Mona Lisa": "¿Quién imitaría mejor la sonrisa de la Mona Lisa para una foto?",
        "Salvador Dalí": "¿Quién se dejaría el bigote de Dalí para una fiesta de disfraces?",
    },
    "ciencia": {
        "Marte": "¿Quién organizaría una mudanza a Marte y se olvidaría del cargador?",
        "Júpiter": "¿Quién pediría una habitación con vistas a Júpiter?",
        "Einstein": "¿Quién sacaría una foto de Einstein para convencer de que lleva razón?",
        "Cosmonautas": "¿Quién se apuntaría a una misión espacial pensando que el traje viene incluido?",
        "Vostok 1": "¿Quién querría poner cojines dentro de la Vostok 1?",
        "Vostok 6": "¿Quién se llevaría una maleta de ruedas para entrar en la Vostok 6?",
        "Apollo 11": "¿Quién pediría parar en una tienda de recuerdos durante el viaje del Apollo 11?",
        "Armstrong": "¿Quién ensayaría su frase histórica más veces que Armstrong?",
        "Marte": "¿Quién se apuntaría al primer viaje a Marte sin preguntar cuánto dura?",
        "Einstein": "¿Quién acabaría explicándole a Einstein su propia teoría?",
        "Saturno": "¿Quién montaría un telescopio en la terraza para ver los anillos de Saturno?",
    },
    "cine-y-tv": {
        "Woody": "¿Quién llevaría un sombrero de Woody a una boda si le dejasen?",
        "Anakin Skywalker": "¿Quién intentaría arreglar una discusión familiar con voz de Anakin?",
        "La casa de papel": "¿Quién diseñaría un plan como La casa de papel para repartir las tareas de casa?",
        "Pez payaso": "¿Quién le pondría apellidos y cumpleaños a un pez payaso?",
        "Avatar": "¿Quién querría ir al supermercado caracterizado de Avatar?",
        "Pedro Almodóvar": "¿Quién contaría una compra del pan como una película de Almodóvar?",
        "Penélope Cruz": "¿Quién practicaría su discurso de agradecimiento como si fuese Penélope Cruz?",
        "Guillermo del Toro": "¿Quién le enseñaría a Guillermo del Toro un ruido raro del trastero para inspirarle?",
        "Steven Spielberg": "¿Quién se creería Spielberg al grabar el vídeo de las vacaciones?",
        "Jordi Hurtado": "¿Quién podría sustituir a Jordi Hurtado en un concurso de la tele?",
        "Springfield": "¿Quién sabría llegar a casa de los Simpson sin perderse por Springfield?",
    },
    "cultura": {
        "Pasa": "¿Quién buscaría las pasas de un bizcocho para repartirlas una a una?",
        "Muesli": "¿Quién prepararía un desayuno de muesli con instrucciones para comerlo?",
        "Aguacate": "¿Quién compraría un aguacate y le haría seguimiento diario como a una planta?",
        "Trigo": "¿Quién plantaría trigo en una maceta para presumir de pan casero?",
        "Hígado": "¿Quién se ofrecería a cocinar hígado y luego buscaría discretamente una receta?",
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
        "Canberra": "¿Quién llegaría a Canberra y preguntaría primero dónde se come?",
        "Tajo": "¿Quién prepararía un paseo junto al Tajo con provisiones para una semana?",
        "Teide": "¿Quién subiría al Teide y gastaría toda la batería en fotos antes de llegar?",
        "Pacífico": "¿Quién se metería los pies en el Pacífico y diría que está mejor el agua de su pueblo?",
        "Oporto": "¿Quién se perdería por Oporto siguiendo el olor de una panadería?",
        "Italia": "¿Quién haría una maleta para Italia con sitio extra para traer pasta?",
        "Berlín": "¿Quién planificaría Berlín al minuto y acabaría improvisando desde el desayuno?",
        "Londres": "¿Quién llevaría tres paraguas a Londres y dejaría los tres en el hotel?",
        "París": "¿Quién volvería de París con una maleta llena de cruasanes?",
        "Sáhara": "¿Quién se llevaría un paraguas al Sáhara por si cambia el tiempo?",
        "Roma": "¿Quién planearía una escapada a Roma pensando solo en dónde comer?",
    },
    "historia": {
        "Augusto": "¿Quién se haría llamar Augusto si le diesen la presidencia de la comunidad?",
        "Inca": "¿Quién organizaría una excursión inca y acabaría pidiendo un taxi?",
        "Picasso": "¿Quién colgaría su primer dibujo junto a un Picasso sin ponerse colorado?",
        "Pompeya": "¿Quién preguntaría si en Pompeya hay alguna casa lista para entrar a vivir?",
        "Burgos": "¿Quién organizaría una visita a Burgos guiándose solo por los restaurantes?",
        "Cantabria": "¿Quién iría a Cantabria con tantas capas de ropa que no podría doblar los brazos?",
        "Numancia": "¿Quién resistiría como Numancia antes de reconocer que se ha equivocado?",
        "Viriato": "¿Quién elegiría Viriato como nombre para el grupo familiar del móvil?",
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
        "WhatsApp": "¿Quién mandaría un audio de WhatsApp para explicar por qué no puede mandar un audio?",
        "USB": "¿Quién llevaría diez cables USB y ninguno serviría para lo que necesita?",
        "Lightning": "¿Quién etiquetaría todos sus cables Lightning para que nadie se los llevase?",
        "Android": "¿Quién daría una clase sobre Android y acabaría pidiendo ayuda para cerrar una ventana?",
        "iOS": "¿Quién estrenaría iOS y pasaría una tarde buscando dónde han movido un botón?",
        "Apple": "¿Quién guardaría la caja de Apple con más cuidado que el propio aparato?",
        "Google": "¿Quién buscaría en Google una cosa y terminaría investigando un tema completamente distinto?",
        "iCloud": "¿Quién diría que tiene todo ordenado en iCloud y tardaría media hora en encontrar una foto?",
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
