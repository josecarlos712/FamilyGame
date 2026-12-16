"""Additional adaptations based on explicit relations in the source questions."""

from collections import Counter
from itertools import combinations
import re

from familygame.questions import grouped, individual, salon
from familygame.questions.registry import normalize_key


# The label describes the answer type, and the final hint restates the tested relation.
_RELATIONS = {
    "animales-y-naturaleza": (
        (r"¿(?:Qué animal|Cuál es el animal) ([^?]+)\?", "Animales", ""),
    ),
    "geografia": (
        (r"¿Cuál es la capital (?:de |del )(.+?)\?", "Capitales", "Se pregunta por la capital de"),
        (r"¿Cuál es la moneda (?:de |del )(.+?)\?", "Monedas", "Se pregunta por la moneda de"),
    ),
    "arte": (
        (r"¿Quién pintó [^«]*«([^»]+)»\?", "Pintura", "Firmó el cuadro"),
        (r"¿Quién escribió (?:la novela |la )?«([^»]+)»(?: en \d{4})?\?", "Literatura", "Escribió la obra"),
    ),
    "cine-y-tv": (
        (r"¿Quién dirigió «([^»]+)»(?: \(\d{4}\))?(?:, con [^?]+)?\?", "Dirección de cine", "Dirigió"),
        (r"¿Qué actor interpreta a (.+? en «[^»]+»)(?: \(\d{4}\))?\?", "Interpretación", "Interpreta a"),
    ),
    "la-que-se-avecina": (
        (r"¿Qui[eé]n interpreta a ([^?]+)\?", "Reparto de La que se avecina", "Interpreta a"),
    ),
    "ciencia": (
        (r"¿Cuál es el símbolo(?: químico)? (?:de |del )(.+?)\?", "Símbolos químicos", "Es el símbolo de"),
    ),
    "deportes": (
        (r"¿Qué ciudad organizó (los Juegos Olímpicos de \d{4})\?", "Sedes olímpicas", "Fue sede de"),
        (r"¿Qué apodo (?:tiene|tenía|recibe|recibía) ([^?]+)\?", "Apodos deportivos", "Fue el apodo de"),
        (r"¿Qué selección ganó (el Mundial [^?]+|la Eurocopa [^?]+)\?", "Selecciones campeonas", "Ganó"),
    ),
}

# Select single-answer prompts with short named answers. The test already supplies
# the believable wrong answer. Starting with an open question avoids yes/no and
# composite answers which do not suit the two-stage guessing mechanic.
_BLUFF = re.compile(
    r"¿(?:Quién (?:pintó|escribió|dirigió|compuso|interpretó|fundó|creó)|"
    r"Cuál es la capital|Qué (?:actor|actriz|grupo|artista|cantante|científico|escritora))\b"
)
_UNSTABLE = re.compile(r"actual|según|aprox|hasta (?:el |hoy)|desde 20\d\d|por primera vez en la historia", re.I)


def _records(questions, pattern):
    yield from grouped._unique(grouped._pairs(questions, pattern))


def _distinct(records):
    seen = set()
    for record in records:
        key = normalize_key(record[1])
        if key not in seen:
            seen.add(key)
            yield record


def _chunks(items, width):
    for start in range(0, len(items) - width + 1, width):
        yield items[start:start + width]


def _clue(title, answer, original, label, final):
    # The answer length counts letters, keeping spaces and punctuation out of the rule.
    option = normalize_key(answer)
    letters = sum(ch.isalpha() for ch in option)
    distinct = {normalize_key(word) for word in original.options}
    if not (3 <= len(original.options) <= 5 and len(distinct) == len(original.options)
            and max(map(len, original.options)) <= 55 and option[:1].isalpha()
            and letters >= 3):
        return None
    return {
        "tipo": "pistas", "enunciado": f"{label}. ¿Cuál es la respuesta?",
        "pistas": [f"{final} {title}.", f"Tiene {letters} letras.",
                   f"Empieza por la letra {answer[0].upper()}."],
        "opciones": original.options, "correcta": answer, "dificultad": original.difficulty,
    }


def variants(category):
    if category.specialist:
        return
    originals = [q for q in category.questions if q.type_id == "test" and not q.image]
    counts = Counter(q.prompt for q in originals)
    questions = [q for q in originals if counts[q.prompt] == 1 and not _UNSTABLE.search(q.prompt)]
    existing = {
        (fields["tipo"], q.key) for generator in (grouped, individual, salon)
        for fields, sources in generator.variants(category) for q in sources
    }
    emitted = set()

    def fresh(kind, sources):
        if any((kind, q.key) in existing or (kind, q.key) in emitted for q in sources):
            return False
        emitted.update((kind, q.key) for q in sources)
        return True

    social_prompts = {
        "Animales": "¿Cuál de estos animales os gustaría ver en un documental?",
        "Apodos deportivos": "¿Cuál de estos apodos elegiríais para un equipo familiar?",
        "Interpretación": "¿Con quién compartiríais una escena de comedia?",
        "Capitales": "¿En cuál de estas capitales os gustaría pasar un puente?",
        "Pintura": "¿A quién elegiríais para pintar un retrato de vuestra familia?",
        "Literatura": "¿De quién os gustaría recibir una recomendación de lectura?",
        "Dirección de cine": "¿A quién le encargaríais rodar una película sobre vuestra familia?",
        "Sedes olímpicas": "¿A cuál de estas ciudades iríais a ver unos Juegos Olímpicos?",
        "Reparto de La que se avecina": "¿A quién invitaríais a comer el domingo?",
    }
    families = []
    for pattern, label, final in _RELATIONS.get(category.id, ()):
        records = list(_records(questions, pattern))
        families.append((label, list(_distinct(records))))
        for title, answer, original in records:
            if sum(kind == "pistas" for kind, _ in emitted) >= 30:
                break
            if final and (raw := _clue(title, answer, original, label, final)) and fresh("pistas", [original]):
                yield raw, [original]
        if label in social_prompts:
            pool = list(_distinct(record for record in records if ("conexion", record[2].key) not in existing))
            for group in _chunks(pool, 3):
                sources = [q for _, _, q in group]
                if fresh("conexion", sources):
                    yield {
                        "tipo": "conexion", "enunciado": social_prompts[label],
                        "opciones": [answer for _, answer, _ in group],
                    }, sources
        for kind, width in (("parejas", 3), ("infiltrado", 2)):
            if kind == "parejas" and label == "Animales":
                # These prompts describe attributes, not names of the left column.
                continue
            pool = list(_distinct(record for record in records if (kind, record[2].key) not in existing))
            for group in _chunks(pool, width):
                sources = [q for _, _, q in group]
                if not fresh(kind, sources):
                    continue
                if kind == "parejas":
                    yield grouped._pack(kind, f"{label}. Relaciona cada elemento con su pareja.",
                                        group, parejas=[[title, answer] for title, answer, _ in group])
                else:
                    yield {"tipo": kind, "enunciado": f"{label}. Dad una pista por turno.",
                           "palabra": group[0][1], "variante": group[1][1]}, sources

    if category.id == "geografia":
        # These bank families explicitly identify the geographical kind.
        patterns = (
            (r"¿Cuál es el río [^?]+\?", "Ríos"),
            (r"¿Cuál es el lago [^?]+\?", "Lagos"),
            (r"¿Cuál es el (?:monte|pico) [^?]+\?", "Montañas"),
            (r"¿Cuál es el (?:[a-z]+ )?país [^?]+\?", "Países"),
        )
        for pattern, label in patterns:
            records = list(_distinct(
                (q.prompt, grouped._answer(q), q) for q in questions
                if re.fullmatch(pattern, q.prompt) and len(grouped._answer(q)) <= 55
            ))
            families.append((label, records))
            unused = [record for record in records if ("infiltrado", record[2].key) not in existing]
            for first, last in _chunks(unused, 2):
                sources = [first[2], last[2]]
                if fresh("infiltrado", sources):
                    yield {
                        "tipo": "infiltrado", "enunciado": f"{label}. Dad una pista por turno.",
                        "palabra": first[1], "variante": last[1],
                    }, sources

    # Use disjoint groups so a fact only appears once per mechanic in this catalogue.
    if category.id in ("geografia", "ciencia", "deportes"):
        # Geography has several precise kinds with uneven counts. Reuse unused
        # records to offer additional combinations of kinds as well.
        pairings = combinations(families, 2) if category.id == "geografia" else _chunks(families, 2)
        for (left, first), (right, second) in pairings:
            if "Capitales" in (left, right) and "Países" in (left, right):
                # For example, a capital may also be a sovereign city-state.
                continue
            unavailable = existing | emitted
            available_left = [r for r in first if ("clasifica", r[2].key) not in unavailable]
            available_right = [r for r in second if ("clasifica", r[2].key) not in unavailable]
            for a, b in zip(_chunks(available_left, 2), _chunks(available_right, 2)):
                pool = a + b
                if len({normalize_key(record[1]) for record in pool}) != 4:
                    continue
                if fresh("clasifica", [q for _, _, q in pool]):
                    yield grouped._pack(
                        "clasifica", "Clasifica cada respuesta por su tipo.", pool,
                        izquierda=left, derecha=right, grupo_izquierda=[answer for _, answer, _ in a],
                        grupo_derecha=[answer for _, answer, _ in b],
                    )

    dated = list(grouped._unique(grouped._dated(
        [q for q in category.questions if q.type_id in ("test", "slider")], ".+",
    )))
    years = sorted({year for _, year, _ in dated})
    for title, year, q in dated:
        if sum(kind == "pistas" for kind, _ in emitted) >= 24:
            break
        near = sorted((value for value in years if value != year), key=lambda value: abs(value - year))
        if len(near) < 3 or not fresh("pistas", [q]):
            continue
        # Give everyone the event first, then narrow the options gradually.
        parity = "impar" if year % 2 else "par"
        yield {
            "tipo": "pistas", "enunciado": "¿En qué año ocurrió?",
            "pistas": [title + ".", f"El año es {parity}.", f"Termina en {year % 10}."],
            "opciones": [str(value) for value in sorted([year, *near[:3]])],
            "correcta": str(year), "dificultad": q.difficulty,
        }, [q]

    all_dates = dated
    unique_years = {}
    for record in dated:
        unique_years.setdefault(record[1], record)
    dated = list(unique_years.values())
    for batch in _chunks(dated, 3):
        if fresh("parejas", [q for _, _, q in batch]):
            yield grouped._pack(
                "parejas", "Relaciona cada hecho con su año.", batch,
                parejas=[[title, str(year)] for title, year, _ in batch],
            )
    dates_by_year = {}
    for record in all_dates:
        if ("cronologia", record[2].key) not in existing:
            dates_by_year.setdefault(record[1], []).append(record)
    # Each timeline needs distinct years. Choose years with more waiting events
    # first so an unusually eventful year does not leave a large unpaired tail.
    while len(dates_by_year) >= 3:
        years = sorted(dates_by_year, key=lambda year: (-len(dates_by_year[year]), year))[:3]
        batch = [dates_by_year[year].pop(0) for year in years]
        dates_by_year = {year: records for year, records in dates_by_year.items() if records}
        if fresh("cronologia", [q for _, _, q in batch]):
            yield grouped._pack(
                "cronologia", "Ordena por fecha estos hechos.", batch,
                eventos=[[year, title] for title, year, _ in batch],
            )
    # A classification can use separate events from the same year because
    # each card is judged against the cut-off, independently of other cards.
    unpublished = [record for record in all_dates if ("clasifica", record[2].key) not in existing]
    if len(unpublished) >= 4:
        pivot = sorted(year for _, year, _ in unpublished)[len(unpublished) // 2]
        before = [record for record in unpublished if record[1] < pivot]
        after = [record for record in unpublished if record[1] >= pivot]
        for first, last in zip(_chunks(before, 2), _chunks(after, 2)):
            pool = first + last
            if fresh("clasifica", [q for _, _, q in pool]):
                yield grouped._pack(
                    "clasifica", f"¿Ocurrió antes de {pivot} o a partir de ese año?", pool,
                    izquierda=f"Antes de {pivot}", derecha=f"Desde {pivot}",
                    grupo_izquierda=[title for title, _, _ in first],
                    grupo_derecha=[title for title, _, _ in last],
                )

    for q in questions:
        if sum(kind == "mentiroso" for kind, _ in emitted) >= 9:
            break
        if not _BLUFF.match(q.prompt) or len(q.prompt) > 105 or not q.shuffle:
            continue
        answer = grouped._answer(q)
        words = normalize_key(answer).split()
        if not words or not (2 <= len(answer) <= 48) or not answer[0].isupper() or " y " in answer:
            continue
        alternatives = [
            option for option in q.options if option != answer and 2 <= len(option) <= 48
            and option[0].isupper() and not (set(words) & set(normalize_key(option).split()))
        ]
        if alternatives and fresh("mentiroso", [q]):
            # Numerical answers, aliases, and statements with a named answer embedded
            # in the question are deliberately outside the candidate families.
            yield {"tipo": "mentiroso", "enunciado": q.prompt, "verdad": answer,
                   "alternativa": alternatives[0], "dificultad": q.difficulty}, [q]
