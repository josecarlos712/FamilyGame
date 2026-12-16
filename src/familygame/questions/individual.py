"""Curated adaptations of existing tests, resolved against the loaded bank."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from familygame.questions.registry import normalize_key

if TYPE_CHECKING:
    from familygame.categories import Category
    from familygame.questions.base import QuestionType

Source = tuple[str, str]


@dataclass(frozen=True)
class Clues:
    source: Source
    prompt: str
    clues: tuple[str, ...]
    related: tuple[Source, ...]


@dataclass(frozen=True)
class Group:
    sources: tuple[Source, ...]
    prompt: str
    options: tuple[str, ...]
    theme: str
    pair: tuple[str, str]


@dataclass(frozen=True)
class Adaptations:
    bluffs: tuple[tuple[Source, str], ...]
    clues: tuple[Clues, ...]
    groups: tuple[Group, ...]


def variants(category: Category) -> Iterator[tuple[dict[str, Any], list[QuestionType]]]:
    """Yield ready-to-parse variants and their live test objects from the same category."""
    data = ADAPTATIONS.get(category.id)
    if category.specialist or data is None:
        return

    tests = [question for question in category.questions if question.type_id == "test"]
    counts = Counter(question.prompt for question in tests)
    bank = {
        (question.prompt, question.options[question.correct_index]): question
        for question in tests
        if counts[question.prompt] == 1
    }
    for source, decoy in data.bluffs:
        original = bank.get(source)
        if original is None or decoy not in original.options:
            continue
        yield {
            "tipo": "mentiroso",
            "enunciado": original.prompt,
            "verdad": source[1],
            "alternativa": decoy,
            "dificultad": original.difficulty,
        }, [original]

    for item in data.clues:
        references = (item.source, *item.related)
        if not all(reference in bank for reference in references):
            continue
        original = bank[item.source]
        options = list(original.options)
        if not 3 <= len(options) <= 5 or any(len(option) > 65 for option in options):
            continue
        if len({normalize_key(option) for option in options}) != len(options):
            continue
        yield {
            "tipo": "pistas",
            "enunciado": item.prompt,
            "pistas": list(item.clues),
            "opciones": options,
            "correcta": item.source[1],
            "dificultad": original.difficulty,
        }, [bank[reference] for reference in references]

    for item in data.groups:
        if not all(reference in bank for reference in item.sources):
            continue
        originals = [bank[reference] for reference in item.sources]
        known_options = {option for original in originals for option in original.options}
        if not set(item.options) <= known_options:
            continue
        yield {"tipo": "conexion", "enunciado": item.prompt, "opciones": list(item.options)}, originals
        yield {
            "tipo": "infiltrado",
            "enunciado": f"{item.theme}. Dad una pista por turno.",
            "palabra": item.pair[0],
            "variante": item.pair[1],
        }, originals.copy()


# Las referencias conservan el enunciado y la respuesta esperada del test fuente.
ADAPTATIONS: dict[str, Adaptations] = {
    'animales-y-naturaleza': Adaptations(
        bluffs=(
            (('¿Cuántas jorobas tiene un dromedario?', 'Una'), 'Dos'),
            (('¿Qué animal tiene el corazón más grande del reino animal?', 'Ballena azul'), 'Cachalote'),
            (('¿Cuál es el ave voladora más grande del mundo por envergadura?', 'Albatros viajero'), 'Cóndor andino'),
        ),
        clues=(
            Clues(('¿Cuál es el felino salvaje más grande que vive en libertad en la península ibérica?', 'Lince ibérico'),
                  '¿Qué felino de la península buscamos?',
                  ('Su población se ha recuperado gracias a programas de cría.', 'Vive en libertad en la península ibérica.', 'Es el mayor felino salvaje de la península.'),
                  ()),
            Clues(('¿Qué animal tiene el corazón más grande del reino animal?', 'Ballena azul'),
                  '¿Qué gigante del mar encaja con las pistas?',
                  ('Su corazón puede pesar unos 180 kilos.', 'Vive en el mar.', 'Es el mamífero más grande del planeta.'),
                  (('¿Qué mamífero marino es el más grande del planeta?', 'Ballena azul'),)),
            Clues(('¿Cuál es el ave voladora más grande del mundo por envergadura?', 'Albatros viajero'),
                  '¿Qué ave tiene semejantes alas?',
                  ('Con las alas abiertas puede superar los tres metros.', 'Es el ave voladora con mayor envergadura.'),
                  ()),
        ),
        groups=(
            Group((('¿Qué primate es el más cercano genéticamente al ser humano?', 'Chimpancé'),),
                  'Si pudieras observar a uno de estos primates en su hábitat, ¿cuál elegirías?',
                  ('Chimpancé', 'Gorila', 'Orangután'), 'Primos entre las ramas', ('Chimpancé', 'Gorila')),
            Group((('¿Qué animal tiene el corazón más grande del reino animal?', 'Ballena azul'),),
                  '¿Qué animal te impresionaría más ver a escasos metros?',
                  ('Ballena azul', 'Elefante africano', 'Jirafa', 'Cachalote'), 'Gigantes del mar', ('Ballena azul', 'Cachalote')),
            Group((('¿Cuál es el ave voladora más grande del mundo por envergadura?', 'Albatros viajero'),),
                  '¿Qué ave te gustaría fotografiar en pleno vuelo?',
                  ('Albatros viajero', 'Cóndor andino', 'Águila real'), 'Alas a contraluz', ('Albatros viajero', 'Cóndor andino')),
        ),
    ),
    'anos-80-90': Adaptations(
        bluffs=(
            (('¿Qué trío formaban Ana Torroja, Nacho Cano y José María Cano?', 'Mecano'), 'Hombres G'),
            (('¿Qué grupo cantaba «Lucha de gigantes»?', 'Nacha Pop'), 'Mecano'),
            (('¿Qué canción de Jarabe de Palo pegó en 1996?', 'La flaca'), 'Depende'),
            (('¿Qué canción de Whitney Houston pegó con «El guardaespaldas» (1992)?', 'I Will Always Love You'), 'My Heart Will Go On'),
            (('¿Qué serie de Antena 3 se ambientaba en una farmacia de barrio?', 'Farmacia de guardia'), 'Médico de familia'),
            (('¿Qué late night presentaba Pepe Navarro?', 'Esta noche cruzamos el Mississippi'), 'Crónicas marcianas'),
        ),
        clues=(
            Clues(('¿Qué trío formaban Ana Torroja, Nacho Cano y José María Cano?', 'Mecano'),
                  '¿Qué trío sonaba en la radio?',
                  ('Era un trío español.', 'Entre sus canciones están «Me colé en una fiesta» e «Hijo de la luna».', 'Lo formaban Ana Torroja y los hermanos Cano.'),
                  (('¿Qué canción de Mecano habla de un torero y la Luna?', 'Hijo de la luna'), ('¿Qué grupo cantaba «Me colé en una fiesta»?', 'Mecano'))),
            Clues(('¿Qué grupo cantaba «Devuélveme a mi chica»?', 'Hombres G'),
                  '¿Qué grupo cantaba estas canciones?',
                  ('Podrías cantarlos antes de salir de fiesta.', 'Firmaron «Voy a pasármelo bien».', 'También cantaban «Devuélveme a mi chica».'),
                  (('¿Qué grupo cantaba «Voy a pasármelo bien»?', 'Hombres G'),)),
            Clues(('¿Qué grupo cantaba «Lucha de gigantes»?', 'Nacha Pop'),
                  '¿Qué grupo grabó estos dos temas?',
                  ('Es un grupo español.', 'Firmó «Lucha de gigantes».', 'También convirtió «La chica de ayer» en un himno.'),
                  (('¿Qué canción de Nacha Pop se convirtió en himno de los 80?', 'La chica de ayer'),)),
            Clues(('¿Qué juego de Nintendo 64 te hacía recoger estrellas en un castillo?', 'Super Mario 64'),
                  '¿A qué juego de Nintendo 64 te llevan las pistas?',
                  ('Se jugaba con cartucho.', 'La aventura transcurría en tres dimensiones.', 'Te hacían recoger estrellas en un castillo.'),
                  (('¿Qué consola de Nintendo usaba cartuchos en 3D a finales de los 90?', 'Nintendo 64'),)),
        ),
        groups=(
            Group((('¿Qué trío formaban Ana Torroja, Nacho Cano y José María Cano?', 'Mecano'), ('¿Qué grupo cantaba «Devuélveme a mi chica»?', 'Hombres G'), ('¿Qué grupo cantaba «Lucha de gigantes»?', 'Nacha Pop'), ('¿Qué grupo cantaba «20 de abril»?', 'Celtas Cortos')),
                  '¿A qué grupo darías el bis en un concierto de nostalgia?',
                  ('Mecano', 'Hombres G', 'Nacha Pop', 'Celtas Cortos'), 'Grupos de la movida y sus años', ('Mecano', 'Hombres G')),
            Group((('¿Qué grupo cantaba «Smells Like Teen Spirit»?', 'Nirvana'), ('¿Qué grupo cantaba «Wannabe»?', 'Spice Girls'), ('¿Qué banda británica rivalizaba con Blur en los 90?', 'Oasis'), ('¿Qué grupo cantaba «Zombie»?', 'The Cranberries')),
                  '¿De qué grupo recuperarías un póster para tu habitación?',
                  ('Nirvana', 'Spice Girls', 'Oasis', 'The Cranberries'), 'Bandas de la radio de los noventa', ('Nirvana', 'Spice Girls')),
            Group((('¿Qué serie de TVE contaba veranos con Chanquete?', 'Verano azul'), ('¿Qué serie de Antena 3 se ambientaba en una farmacia de barrio?', 'Farmacia de guardia'), ('¿Qué serie de instituto emitió Antena 3 a finales de los 90?', 'Compañeros')),
                  'Si volvieran a emitir una de estas series desde el primer capítulo, ¿cuál verías?',
                  ('Verano azul', 'Farmacia de guardia', 'Compañeros'), 'Series de sobremesa y noche', ('Verano azul', 'Farmacia de guardia')),
            Group((('¿Qué juego de Nintendo 64 te hacía recoger estrellas en un castillo?', 'Super Mario 64'), ('¿Qué Zelda de Nintendo 64 se considera de las mejores de la historia?', 'Ocarina of Time')),
                  'Si solo pudieras quedarte con un cartucho de Nintendo 64, ¿cuál sería?',
                  ('Super Mario 64', 'Ocarina of Time'), 'Cartuchos de Nintendo 64', ('Super Mario 64', 'Ocarina of Time')),
        ),
    ),
    'arte': Adaptations(
        bluffs=(
            (('¿A qué deidad griega representa la estatua de «El Coloso de Rodas»?', 'Helios'), 'Zeus'),
            (('¿Qué arquitecto diseñó el Museo Guggenheim de Bilbao?', 'Frank Gehry'), 'Norman Foster'),
        ),
        clues=(
            Clues(('¿Con qué función se construyó originalmente el Louvre?', 'Fortaleza'),
                  '¿Para qué se construyó el edificio que hoy alberga este museo?',
                  ('Hoy es un museo.', 'Está en París.', 'Su primera función era la defensa.'),
                  (('¿Cuál es el museo más visitado del mundo, en París?', 'El Louvre'),)),
        ),
        groups=(
            Group((('¿De quién es la obra «El Nacimiento de Venus»?', 'Sandro Botticelli'), ('¿Qué artista del renacimiento capturó las proporciones humanas perfectas en su cuadro «Hombre de Vitruvio»?', 'Leonardo da Vinci'), ("¿Qué artista escribió las palabras «ceci n'est pas une pipe» (esto no es una pipa) en su cuadro de una pipa?", 'René Magritte')),
                  '¿A qué artista encargarías el cartel de una película?',
                  ('Sandro Botticelli', 'Leonardo da Vinci', 'René Magritte'), 'Pintores de museo', ('Sandro Botticelli', 'Leonardo da Vinci')),
            Group((('¿En qué ciudad está el Museo del Prado?', 'Madrid'), ('¿Dónde está el museo Guggenheim más famoso de España?', 'Bilbao')),
                  'Si solo pudieras hacer una escapada de museos por España, ¿qué ciudad escogerías?',
                  ('Madrid', 'Bilbao'), 'Ciudades españolas con grandes museos', ('Madrid', 'Bilbao')),
            Group((('¿Qué artista del renacimiento capturó las proporciones humanas perfectas en su cuadro «Hombre de Vitruvio»?', 'Leonardo da Vinci'), ("¿Qué artista escribió las palabras «ceci n'est pas une pipe» (esto no es una pipa) en su cuadro de una pipa?", 'René Magritte'), ('¿Qué pintor es famoso por su estilo ornamentado y el uso frecuente del color dorado en sus cuadros?', 'Gustav Klimt')),
                  '¿A qué artista encargarías un retrato para tu salón?',
                  ('Leonardo da Vinci', 'René Magritte', 'Gustav Klimt'), 'Retratos con firma', ('René Magritte', 'Gustav Klimt')),
        ),
    ),
    'ciencia': Adaptations(
        bluffs=(
            (('¿Cuál es el planeta más grande del sistema solar?', 'Júpiter'), 'Saturno'),
            (('¿Cuál es el apellido de la primera persona en pisar la Luna?', 'Armstrong'), 'Aldrin'),
            (('¿Quién fue el primer hombre que viajó al espacio?', 'Yuri Gagarin'), 'Neil Armstrong'),
            (('¿Quién fue la primera mujer en el espacio?', 'Valentina Tereshkova'), 'Sally Ride'),
            (('¿A qué antiguo planeta de nuestro sistema solar se le revocó su título y se le reconoce ahora como un planeta enano?', 'Plutón'), 'Mercurio'),
            (('¿Cómo se llama la lluvia de meteoros cuyo auge de actividad ocurre cada agosto?', 'Perseidas'), 'Leónidas'),
            (('¿Cuál es el nombre en latín de la Estrella del Norte?', 'Polaris'), 'Sirio'),
            (('¿De qué planeta es Europa una luna?', 'Júpiter'), 'Saturno'),
            (('¿Quién fue el primer científico en desarrolar un modelo astronómico completo en el que la Tierra gira alrededor del Sol?', 'Copérnico'), 'Galileo Galilei'),
        ),
        clues=(
            Clues(('¿Qué planeta es conocido como el planeta rojo?', 'Marte'),
                  '¿Qué planeta esconde este paisaje?',
                  ('En su superficie son comunes las dunas.', 'Allí pesarías poco más de un tercio de lo que pesas en la Tierra.', 'Es el planeta rojo.'),
                  (('¿En qué otro planeta de nuestro sistema solar son comunes las dunas?', 'Marte'), ('¿Cuán fuerte es la gravedad de Marte comparada con la de la Tierra aproximadamente?', '0,38'))),
            Clues(('¿Cuál es el planeta más grande del sistema solar?', 'Júpiter'),
                  '¿Alrededor de qué planeta giran estas lunas?',
                  ('Una de sus lunas se llama Europa.', 'Su mayor luna es Ganimedes.', 'Es el mayor planeta del sistema solar.'),
                  (('¿De qué planeta es Europa una luna?', 'Júpiter'), ('¿Cuál es la luna más grande de Júpiter?', 'Ganimedes'))),
            Clues(('¿A qué antiguo planeta de nuestro sistema solar se le revocó su título y se le reconoce ahora como un planeta enano?', 'Plutón'),
                  '¿Qué cuerpo celeste cambió de categoría?',
                  ('Su luna más grande es Caronte.', 'Entre los nombres que se barajaron para él estaba «Percival».', 'Hoy se clasifica como planeta enano.'),
                  (('¿Cuál es la luna más grande de Plutón?', 'Caronte'), ('¿Para qué planeta se sugirieron los nombres «Zeus», «Percival» y «Constance»?', 'Plutón'))),
            Clues(('¿Quién fue el primer hombre que viajó al espacio?', 'Yuri Gagarin'),
                  '¿Quién hizo este viaje en una cápsula?',
                  ('Era piloto de las Fuerzas Aéreas.', 'Su viaje fue a bordo de la Vostok 1.', 'Fue el primer hombre en viajar al espacio.'),
                  (('¿Cuál era la profesión del primer hombre en el espacio?', 'Piloto de las Fuerzas Aéreas'), ('¿Cómo se llamaba la cápsula espacial en la que el primer hombre viajó al espacio?', 'Vostok 1'))),
        ),
        groups=(
            Group((('¿Quién fue el primer hombre que viajó al espacio?', 'Yuri Gagarin'), ('¿Quién fue la primera mujer en el espacio?', 'Valentina Tereshkova')),
                  '¿A quién invitarías a contar su primer viaje al espacio?',
                  ('Yuri Gagarin', 'Valentina Tereshkova'), 'Pioneros del espacio', ('Yuri Gagarin', 'Valentina Tereshkova')),
            Group((('¿Cuál es la luna más grande de Júpiter?', 'Ganimedes'), ('¿Cuál es la luna más grande de Plutón?', 'Caronte'), ('¿Qué luna de Saturno es la única luna con una atmósfera significativa?', 'Titán')),
                  'Si pudieras ver de cerca una luna, ¿cuál escogerías?',
                  ('Ganimedes', 'Caronte', 'Titán'), 'Lunas del sistema solar', ('Ganimedes', 'Caronte')),
            Group((('¿Qué planeta es conocido como el planeta rojo?', 'Marte'), ('¿Cuál es el planeta más grande del sistema solar?', 'Júpiter'), ('¿Cuál de estos planetas tiene anillos?', 'Saturno'), ('¿Qué planeta da la vuelta al sol cada 84 años?', 'Urano')),
                  '¿Qué planeta te gustaría enfocar con un telescopio?',
                  ('Marte', 'Júpiter', 'Saturno', 'Urano'), 'Planetas a la vista', ('Marte', 'Júpiter')),
            Group((('¿A qué antiguo planeta de nuestro sistema solar se le revocó su título y se le reconoce ahora como un planeta enano?', 'Plutón'),),
                  'Si el juego fuera una misión espacial, ¿qué destino elegirías?',
                  ('Plutón', 'Marte', 'Venus', 'Mercurio'), 'Destinos del sistema solar', ('Venus', 'Mercurio')),
            Group((('¿Quién descubrió las 4 lunas más grandes de Júpiter?', 'Galileo Galilei'), ('¿Quién fue el primer científico en desarrolar un modelo astronómico completo en el que la Tierra gira alrededor del Sol?', 'Copérnico')),
                  '¿A quién invitarías a dar una clase de astronomía?',
                  ('Galileo Galilei', 'Copérnico'), 'Astrónomos de otro tiempo', ('Galileo Galilei', 'Copérnico')),
        ),
    ),
    'cine-y-tv': Adaptations(
        bluffs=(
            (('¿Quién dirigió «Parque Jurásico» (1993)?', 'Steven Spielberg'), 'James Cameron'),
            (('¿Cuál fue la primera película en lengua no inglesa en ganar el Óscar a mejor película (2020)?', 'Parásitos'), 'Roma'),
            (('¿En qué ciudad vive la familia Simpson?', 'Springfield'), 'Shelbyville'),
            (('¿Qué serie española trata sobre el atraco a la Fábrica Nacional de Moneda y Timbre?', 'La casa de papel'), 'Vis a vis'),
            (('¿Quién dirigió «Mujeres al borde de un ataque de nervios» (1988)?', 'Pedro Almodóvar'), 'Fernando Trueba'),
            (('¿Qué actriz protagoniza «Volver» (2006), de Almodóvar?', 'Penélope Cruz'), 'Maribel Verdú'),
            (('¿Qué actriz protagoniza «Los otros» (2001), de Amenábar?', 'Nicole Kidman'), 'Naomi Watts'),
            (('¿Quién dirigió «El laberinto del fauno» (2006)?', 'Guillermo del Toro'), 'Alfonso Cuarón'),
            (('¿Qué director aragonés dirigió «Viridiana» (1961)?', 'Luis Buñuel'), 'Carlos Saura'),
        ),
        clues=(
            Clues(('¿Quién dirigió «Mujeres al borde de un ataque de nervios» (1988)?', 'Pedro Almodóvar'),
                  '¿Quién dirigió las películas de las pistas?',
                  ('Una de sus películas fue nominada al Óscar a mejor película de habla no inglesa.', 'Dirigió «Mujeres al borde de un ataque de nervios».', 'Ganó un Óscar por «Todo sobre mi madre».'),
                  (('¿Qué director español ganó el Óscar por «Todo sobre mi madre»?', 'Pedro Almodóvar'),)),
            Clues(('¿Qué actriz protagoniza «Los otros» (2001), de Amenábar?', 'Nicole Kidman'),
                  '¿Qué actriz protagonizó la película descrita?',
                  ('La película se rodó en Cantabria.', 'Ganó siete premios Goya.', 'La dirigió Amenábar y se tituló «Los otros».'),
                  ()),
            Clues(('¿Qué director aragonés dirigió «Viridiana» (1961)?', 'Luis Buñuel'),
                  '¿Qué director compartió proyecto con un pintor?',
                  ('Con una de sus películas ganó la Palma de Oro.', 'Colaboró con Dalí en un cortometraje surrealista.', 'Dirigió «Viridiana».'),
                  (('¿Con qué pintor colaboró Luis Buñuel en «Un perro andaluz» (1929)?', 'Salvador Dalí'),)),
            Clues(('¿Quién dirigió «El laberinto del fauno» (2006)?', 'Guillermo del Toro'),
                  '¿Quién dirigió esta película premiada?',
                  ('Una de sus películas ganó tres Óscar técnicos.', 'Entre los premios estaba el de maquillaje.', 'La película era «El laberinto del fauno».'),
                  ()),
        ),
        groups=(
            Group((('¿Qué director español ganó el Óscar por «Todo sobre mi madre»?', 'Pedro Almodóvar'), ('¿Quién dirigió «Bienvenido, Mister Marshall» (1953)?', 'Luis García Berlanga'), ('¿Qué director aragonés dirigió «Viridiana» (1961)?', 'Luis Buñuel'), ('¿Qué película de Fernando Trueba ganó el Óscar a mejor película de habla no inglesa en 1993?', 'Belle Époque')),
                  '¿Qué director español elegirías para dirigir una película sobre tu familia?',
                  ('Pedro Almodóvar', 'Luis García Berlanga', 'Luis Buñuel', 'Fernando Trueba'), 'Directores del cine español', ('Luis García Berlanga', 'Luis Buñuel')),
            Group((('¿Cómo se llama el muñeco vaquero de «Toy Story»?', 'Woody'),),
                  'Si fueras un juguete de «Toy Story», ¿con quién harías equipo?',
                  ('Woody', 'Buzz', 'Jessie', 'Slinky'), 'Juguetes que cobran vida', ('Woody', 'Buzz')),
            Group((('¿Cómo se llama el padre de Luke Skywalker?', 'Anakin Skywalker'),),
                  '¿Con quién compartirías cabina en una nave de «Star Wars»?',
                  ('Anakin Skywalker', 'Obi-Wan Kenobi', 'Han Solo', 'Yoda'), 'Personajes de «Star Wars»', ('Obi-Wan Kenobi', 'Yoda')),
            Group((('¿Qué serie española trata sobre el atraco a la Fábrica Nacional de Moneda y Timbre?', 'La casa de papel'),),
                  '¿En qué serie española harías un cameo?',
                  ('La casa de papel', 'Élite', 'Vis a vis', 'El ministerio del tiempo'), 'Series españolas', ('La casa de papel', 'Élite')),
        ),
    ),
    'cultura': Adaptations(
        bluffs=(
            (('¿Con qué se hace principalmente el cuscús?', 'Trigo'), 'Arroz'),
            (('¿Qué especia da su color amarillo característico a la paella?', 'Azafrán'), 'Pimentón'),
        ),
        clues=(
            Clues(('¿Qué especia da su color amarillo característico a la paella?', 'Azafrán'),
                  '¿Qué especia sale de esta flor?',
                  ('Se obtiene de los estigmas de una flor.', 'La planta es el Crocus sativus.',
                   'Da su color amarillo característico a la paella.'),
                  ()),
        ),
        groups=(
            Group((('¿Qué especia da su color amarillo característico a la paella?', 'Azafrán'),),
                  '¿Qué especia te costaría más quitar de la cocina?',
                  ('Azafrán', 'Pimentón', 'Orégano', 'Canela'), 'Especias de la despensa', ('Azafrán', 'Pimentón')),
            Group((('¿Con qué se hace principalmente el cuscús?', 'Trigo'), ('¿Cuál es el ingrediente principal de la sopa rusa «Borscht»?', 'Remolacha'), ('¿De qué está hecho el sake?', 'Arroz')),
                  'Si la cena tuviera que girar en torno a un ingrediente, ¿cuál escogerías?',
                  ('Trigo', 'Remolacha', 'Arroz'), 'Ingredientes para la cena', ('Trigo', 'Remolacha')),
            Group((('¿Cómo se le llama a una uva seca?', 'Pasa'), ('¿Cómo se llama la fruta cuyo valor nutricial viene en un 75% de las grasas?', 'Aguacate')),
                  '¿Qué le pondrías a una ensalada para darle un toque distinto?',
                  ('Pasa', 'Aguacate'), 'Un toque para la ensalada', ('Pasa', 'Aguacate')),
        ),
    ),
    'deportes': Adaptations(
        bluffs=(
            (('¿Cuántos Roland Garros ha ganado Rafa Nadal?', '14'), '12'),
            (('¿Qué dorsal llevaba Andrés Iniesta en el FC Barcelona?', '8'), '6'),
            (('¿Qué animal da apodo a los jugadores del Athletic Club?', 'Leones'), 'Lobos'),
            (('¿Qué prueba ganó Ruth Beitia en los JJOO de Río 2016?', 'Salto de altura'), 'Salto con pértiga'),
            (('¿Contra qué selección ganó Argentina la final del Mundial 2022?', 'Francia'), 'Croacia'),
            (('¿Con qué escudería ganó Fernando Alonso sus dos títulos mundiales de F1?', 'Renault'), 'Ferrari'),
            (('¿Quién marcó el gol de la final del Mundial 2010?', 'Andrés Iniesta'), 'David Villa'),
            (('¿A qué selección derrotó España en la final del Mundial 2010?', 'Países Bajos'), 'Alemania'),
        ),
        clues=(
            Clues(('¿Contra qué selección ganó Argentina la final del Mundial 2022?', 'Francia'),
                  '¿Qué selección jugó esta final de infarto?',
                  ('Su delantero marcó tres goles en la final de Catar.', 'El partido terminó 3-3 y se decidió en los penaltis.', 'Perdió contra Argentina la final del Mundial de 2022.'),
                  (('¿Cuántos goles marcó Mbappé en la final del Mundial 2022?', '3'),)),
            Clues(('¿Quién marcó el gol de la final del Mundial 2010?', 'Andrés Iniesta'),
                  '¿Qué jugador marcó el gol de aquella final?',
                  ('Llevaba el dorsal 8 en el Barça.', 'Su gol decidió un partido que se disputó en Johannesburgo.', 'Marcó el gol de la final del Mundial de 2010.'),
                  (('¿Qué dorsal llevaba Andrés Iniesta en el FC Barcelona?', '8'), ('¿En qué ciudad se jugó la final del Mundial 2010?', 'Johannesburgo'))),
            Clues(('¿A qué selección derrotó España en la final del Mundial 2010?', 'Países Bajos'),
                  '¿Qué selección está al otro lado del marcador?',
                  ('La final se jugó en Johannesburgo.', 'Encajó el gol decisivo de Andrés Iniesta.', 'Fue la selección que perdió con España la final del Mundial de 2010.'),
                  (('¿Quién marcó el gol de la final del Mundial 2010?', 'Andrés Iniesta'), ('¿En qué ciudad se jugó la final del Mundial 2010?', 'Johannesburgo'))),
            Clues(('¿Qué ciudad organizó los Juegos Olímpicos de 1992?', 'Barcelona'),
                  '¿Qué ciudad albergó aquellos Juegos de verano?',
                  ('Ese año España consiguió trece oros.', 'Fueron unos Juegos Olímpicos de verano.', 'Se celebraron en 1992.'),
                  (('¿Cuántas medallas de oro ganó España en Barcelona 92?', '13'),)),
        ),
        groups=(
            Group((('¿Qué ciudad organizó los Juegos Olímpicos de 1992?', 'Barcelona'), ('¿En qué ciudad se celebraron los primeros Juegos Olímpicos de la era moderna, en 1896?', 'Atenas'), ('¿Qué ciudad organizó los Juegos Olímpicos de 2012?', 'Londres')),
                  '¿A cuál de estas sedes olímpicas viajarías para pasar un fin de semana?',
                  ('Barcelona', 'Atenas', 'Londres'), 'Sedes olímpicas', ('Barcelona', 'Atenas')),
            Group((('¿Qué prueba ganó Ruth Beitia en los JJOO de Río 2016?', 'Salto de altura'),),
                  '¿En qué prueba de atletismo preferirías competir?',
                  ('Salto de altura', 'Salto con pértiga', 'Triple salto', 'Lanzamiento de jabalina'), 'Saltos de atletismo', ('Salto de altura', 'Salto con pértiga')),
            Group((('¿Contra qué selección ganó Argentina la final del Mundial 2022?', 'Francia'), ('¿Cuántos Mundiales de fútbol ha ganado Brasil?', '5'), ('¿A qué selección derrotó España en la final del Mundial 2010?', 'Países Bajos')),
                  'Si España no jugara la final, ¿a qué selección animarías?',
                  ('Francia', 'Brasil', 'Países Bajos'), 'Selecciones de fútbol', ('Francia', 'Brasil')),
        ),
    ),
    'geografia': Adaptations(
        bluffs=(
            (('¿Cuál es la capital de Australia?', 'Canberra'), 'Sídney'),
            (('¿Cuál es el pico más alto de España?', 'Teide'), 'Mulhacén'),
            (('¿Cuál es la capital de Suiza?', 'Berna'), 'Ginebra'),
            (('¿Cuál es la capital de Turquía?', 'Ankara'), 'Estambul'),
            (('¿Cuál es la capital de Canadá?', 'Ottawa'), 'Toronto'),
            (('¿Cuál es la capital de Brasil?', 'Brasilia'), 'Río de Janeiro'),
            (('¿Cuál es la capital de Extremadura?', 'Mérida'), 'Badajoz'),
        ),
        clues=(
            Clues(('¿Cuál es el río más largo de España?', 'Tajo'),
                  '¿Qué río seguimos por la península?',
                  ('Recorre aproximadamente mil kilómetros.', 'Atraviesa España y Portugal.', 'Es el río más largo de la península ibérica.'),
                  ()),
            Clues(('¿Cuál es el pico más alto de España?', 'Teide'),
                  '¿Qué pico de una isla española buscamos?',
                  ('Se eleva más de 3.700 metros sobre el nivel del mar.', 'Está en la isla de Tenerife.', 'Ningún pico de España lo supera.'),
                  ()),
            Clues(('¿Cuál es la capital de Extremadura?', 'Mérida'),
                  '¿Qué ciudad extremeña encaja con las pistas?',
                  ('Es una capital autonómica del oeste peninsular.',
                   'Su nombre es distinto de los de Cáceres y Badajoz.',
                   'Es la capital de Extremadura.'),
                  ()),
            Clues(('¿Cuál es la capital de Francia?', 'París'),
                  '¿Qué capital tiene ese museo?',
                  ('Allí podrías pasar la tarde en el Louvre.', 'Está en Francia.', 'Es la capital del país.'),
                  (('¿En qué ciudad está el Museo del Louvre?', 'París'),)),
        ),
        groups=(
            Group((('¿Cuál es la capital de Francia?', 'París'), ('¿Cuál es la capital de Italia?', 'Roma'), ('¿Cuál es la capital de Portugal?', 'Lisboa'), ('¿Cuál es la capital de Grecia?', 'Atenas')),
                  '¿En qué capital europea te perderías a pie durante una tarde?',
                  ('París', 'Roma', 'Lisboa', 'Atenas'), 'Capitales de Europa', ('París', 'Roma')),
            Group((('¿Cuál es la capital de Suecia?', 'Estocolmo'), ('¿Cuál es la capital de Noruega?', 'Oslo'), ('¿Cuál es la capital de Dinamarca?', 'Copenhague'), ('¿Cuál es la capital de Finlandia?', 'Helsinki')),
                  '¿Qué capital nórdica escogerías para una escapada?',
                  ('Estocolmo', 'Oslo', 'Copenhague', 'Helsinki'), 'Capitales nórdicas', ('Estocolmo', 'Oslo')),
            Group((('¿Cuál es la capital de Asturias?', 'Oviedo'), ('¿Cuál es la capital de Cantabria?', 'Santander'), ('¿Cuál es la capital de La Rioja?', 'Logroño'), ('¿Cuál es la capital de Navarra?', 'Pamplona')),
                  '¿Dónde empezarías un viaje por el norte de España?',
                  ('Oviedo', 'Santander', 'Logroño', 'Pamplona'), 'Capitales del norte de España', ('Oviedo', 'Santander')),
            Group((('¿Cuál es la capital de Estados Unidos?', 'Washington D. C.'), ('¿Cuál es la capital de Canadá?', 'Ottawa'), ('¿Cuál es la capital de México?', 'Ciudad de México')),
                  '¿En qué capital norteamericana pasarías una semana de vacaciones?',
                  ('Washington D. C.', 'Ottawa', 'Ciudad de México'), 'Capitales de Norteamérica', ('Washington D. C.', 'Ottawa')),
        ),
    ),
    'historia': Adaptations(
        bluffs=(
            (('¿Quién fue el primer emperador de Roma?', 'Augusto'), 'Julio César'),
            (('¿Qué civilización construyó Machu Picchu?', 'Inca'), 'Azteca'),
            (('¿Qué barco se hundió en 1912 tras chocar con un iceberg?', 'Titanic'), 'Lusitania'),
            (('¿Qué faraón tiene la tumba más famosa, descubierta en 1922?', 'Tutankamón'), 'Ramsés II'),
            (('¿En qué provincia se encuentran los yacimientos de Atapuerca?', 'Burgos'), 'Soria'),
            (('¿A qué pueblo prerromano se atribuye la Dama de Elche?', 'Íberos'), 'Fenicios'),
            (('¿Qué ciudad celtíbera resistió el cerco romano hasta su caída en el 133 a. C.?', 'Numancia'), 'Sagunto'),
            (('¿Qué emperador romano nació en Itálica, cerca de la actual Sevilla?', 'Trajano'), 'Vespasiano'),
        ),
        clues=(
            Clues(('¿Quién fue el primer emperador de Roma?', 'Augusto'),
                  '¿Qué gobernante romano se esconde en las pistas?',
                  ('Tuvo su nombre ligado al de Octavio.', 'Julio César fue dictador antes de su etapa.', 'Fue el primer emperador de Roma.'),
                  ()),
            Clues(('¿En qué provincia se encuentran los yacimientos de Atapuerca?', 'Burgos'),
                  '¿En qué provincia buscarías estos yacimientos?',
                  ('Sus yacimientos son Patrimonio de la Humanidad desde el año 2000.', 'Busca una provincia de Castilla y León.', 'Allí está Atapuerca.'),
                  ()),
            Clues(('¿Qué ciudad celtíbera resistió el cerco romano hasta su caída en el 133 a. C.?', 'Numancia'),
                  '¿Qué ciudad resistió este asedio?',
                  ('Escipión Emiliano la rodeó de campamentos y torres.', 'Resistió a los romanos hasta el 133 a. C.', 'Era una ciudad celtíbera.'),
                  ()),
            Clues(('¿En qué comunidad autónoma están las cuevas de Altamira?', 'Cantabria'),
                  '¿En qué comunidad está esta muestra de arte rupestre?',
                  ('Le han llamado la Capilla Sixtina del arte rupestre.', 'Busca una comunidad del norte de España.', 'Allí están las cuevas de Altamira.'),
                  ()),
        ),
        groups=(
            Group((('¿Quién fue el primer emperador de Roma?', 'Augusto'), ('¿Qué emperador romano nació en Itálica, cerca de la actual Sevilla?', 'Trajano')),
                  'Si viajaras a la Roma imperial, ¿a qué emperador querrías entrevistar?',
                  ('Augusto', 'Trajano'), 'Emperadores de Roma', ('Augusto', 'Trajano')),
            Group((('¿A qué pueblo prerromano se atribuye la Dama de Elche?', 'Íberos'),),
                  'Si pudieras visitar un poblado prerromano, ¿de qué pueblo sería?',
                  ('Íberos', 'Celtas', 'Fenicios', 'Tartesios'), 'Pueblos prerromanos', ('Íberos', 'Celtas')),
            Group((('¿Qué ciudad fue la capital del reino visigodo en Hispania?', 'Toledo'), ('¿Qué ciudad fue la capital de Al-Ándalus durante el califato?', 'Córdoba')),
                  'Si pudieras ver una antigua capital de la península en su época de esplendor, ¿cuál sería?',
                  ('Toledo', 'Córdoba'), 'Antiguas capitales de la península', ('Toledo', 'Córdoba')),
        ),
    ),
    'la-que-se-avecina': Adaptations(
        bluffs=(
            (('¿En qué cadena se estrenó «La que se avecina»?', 'Telecinco'), 'Antena 3'),
            (('¿De qué serie toma el relevo, con otro edificio y otros personajes?', 'Aquí no hay quien viva'), 'Aída'),
            (('¿Cómo se llama el edificio del centro de Madrid al que se mudan en la temporada 13?', 'Contubernio 49'), 'Mirador 13'),
            (('¿De qué se dice concejal Enrique Pastor al presentarse?', 'De Juventud y Tiempo Libre'), 'De Urbanismo'),
            (('¿De qué trabajaba Coque al empezar la serie?', 'De jardinero'), 'De portero'),
            (('¿Quién era el portero al empezar la serie?', 'Maxi'), 'Coque'),
            (('¿Quién sale elegido presidente por sorteo en la primera junta?', 'Javi'), 'Antonio'),
            (('¿Cómo se llama la mujer de Antonio Recio?', 'Berta Escobar'), 'Maite Figueroa'),
            (('¿Quién interpreta a Violeta, la hermana de Antonio?', 'Silvia Abril'), 'Paz Padilla'),
        ),
        clues=(
            Clues(('¿Quién era el portero al empezar la serie?', 'Maxi'),
                  '¿Qué vecino de las primeras temporadas buscamos?',
                  ('Vivía en una caravana.', 'Compartía vivienda con Coque.', 'Era el portero al empezar la serie.'),
                  (('¿Dónde vivían Coque y Maxi en la primera temporada?', 'En una caravana'),)),
            Clues(('¿Cómo se llama el edificio del centro de Madrid al que se mudan en la temporada 13?', 'Contubernio 49'),
                  '¿A qué dirección te llevaría la mudanza?',
                  ('Es la dirección de un edificio del centro de Madrid.', 'Sustituyó a Mirador de Montepinar como escenario de la serie.', 'Los vecinos se mudaron allí en la temporada 13.'),
                  ()),
            Clues(('¿Cómo se llama la empresa de pescado de Antonio Recio?', 'Mariscos Recio'),
                  '¿Cómo se llama el negocio de este vecino?',
                  ('El negocio es de Antonio.', 'Su oficio le inspira la frase «¡no limpio pescado!».', 'Vende pescado al por mayor.'),
                  (('¿A qué se dedica Antonio Recio?', 'Es mayorista de pescado'), ('¿Cuál es el latiguillo de Antonio sobre su oficio?', '«Mayorista, ¡no limpio pescado!»'))),
        ),
        groups=(
            Group((('¿Quién era el portero al empezar la serie?', 'Maxi'), ('¿Quién sale elegido presidente por sorteo en la primera junta?', 'Javi')),
                  '¿A qué vecino de Montepinar le dejarías las llaves para que riegue las plantas?',
                  ('Coque', 'Maxi', 'Javi', 'Antonio'), 'Vecinos de Montepinar', ('Coque', 'Maxi')),
            Group((('¿Con qué frase ofrece Amador salami para colarse en casa ajena?', '«¿Quieres salami?»'), ('¿Qué le espeta Amador a Leo cuando se le acerca?', '«¡No toques! ¿Por qué tocas?»'), ('¿Qué suelta Estela Reynolds cuando se siente atacada?', '«¡Qué ataque más gratuito!»')),
                  '¿Qué frase pondrías en una taza para un fan de la serie?',
                  ('«¿Quieres salami?»', '«¡No toques! ¿Por qué tocas?»', '«¡Qué ataque más gratuito!»'), 'Frases que suenan en Montepinar', ('«¿Quieres salami?»', '«¡No toques! ¿Por qué tocas?»')),
            Group((('¿Qué negocio tiene Araceli Madariaga en la urbanización?', 'Una peluquería'),),
                  '¿Qué negocio echarías más de menos si cerrara en tu barrio?',
                  ('Una peluquería', 'Un videoclub', 'Una pescadería', 'Un bar'),
                  'Negocios de barrio', ('Una pescadería', 'Un bar')),
        ),
    ),
    'tecnologia': Adaptations(
        bluffs=(
            (('¿Qué sistema operativo usan los iPhone?', 'iOS'), 'Android'),
            (('¿Quién fabrica los iPhone?', 'Apple'), 'Google'),
            (('¿Qué tienda de apps usa un iPhone?', 'App Store'), 'Play Store'),
            (('¿Qué servicio de Apple guarda fotos en la nube?', 'iCloud'), 'OneDrive'),
        ),
        clues=(
            Clues(('¿Qué empresa es dueña de Android?', 'Google'),
                  '¿Qué empresa está detrás de estos servicios?',
                  ('Tiene un servicio para guardar archivos en la nube.',
                   'También tiene un buscador web.',
                   'También está detrás de Android y de YouTube.'),
                  (('¿Qué servicio de Google guarda archivos en la nube?', 'Google Drive'),
                   ('¿Qué buscador domina internet en España?', 'Google'),
                   ('¿Quién es dueña de YouTube?', 'Google'))),
        ),
        groups=(
            Group((('¿Qué app de mensajería es la más usada en España?', 'WhatsApp'),),
                  '¿Con qué aplicación montarías un chat para organizar una cena?',
                  ('WhatsApp', 'Telegram', 'Signal', 'iMessage'), 'Aplicaciones para chatear', ('WhatsApp', 'Telegram')),
            Group((('¿Qué sistema operativo usan los iPhone?', 'iOS'),),
                  'Si pudieras probar un móvil de otra familia durante una semana, ¿qué sistema escogerías?',
                  ('iOS', 'Android'), 'Sistemas del móvil', ('iOS', 'Android')),
        ),
    ),
}
