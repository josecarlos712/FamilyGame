"""Grouped variants assembled from the answers in the original category."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from familygame.questions.base import QuestionType
from familygame.questions.registry import normalize_key

if TYPE_CHECKING:
    from familygame.categories import Category

# Only question families whose wording can be shortened without changing the fact.
_DATE_RULES = {
    "historia": (r".+", "hechos históricos", (1500, 1800, 1900, 1950, 1975, 2000)),
    "deportes": (r"(?:ganó|se fundó|se celebraron|se inauguró|se disputó|se jugó).+",
                 "hitos deportivos", (1900, 1950, 1980, 2000, 2010)),
    "ciencia": (r".+", "hitos de la ciencia", (1850, 1900, 1950, 1970, 2000)),
    "tecnologia": (r"(?:presentó Apple|se fundó Facebook|Microsoft lanzó).{0,60}",
                   "hitos tecnológicos", (2010,)),
    "anos-80-90": (r".+", "hitos de los ochenta y noventa", (1990,)),
    "cultura": (r"(?:se inauguró|empezó a funcionar|se fundó|llegó el AVE|abrió su primera tienda|se creó).+",
                "hitos de la vida cotidiana", (1900, 1950, 1980, 2000)),
}
# Questions that describe approximate, legendary or ill-defined dates.
_UNCERTAIN = re.compile(
    r"aprox|más o menos|según |suele fechar|Covadonga|Lutero|Guadalete|Balboa|"
    r"unificó Italia|inventó|se popularizó|nació la World Wide Web|nació el buscador|"
    r"año a\. C\.|propuesta|primer mamífero clonado|Bolonia|peste negra|descubrió el océano|"
    r"El Corte Inglés|primera página web|Lazarillo|Celestina|La Regenta|Fortunata y Jacinta|"
    r"pegó «Macarena»|Sevilla FC|Athletic Club|Correos en España|Galileo apuntó|Mayo del 68",
    re.IGNORECASE,
)

_PAIR_RULES = {
    "geografia": (
        (r"¿Cuál es la capital (?:de |del )(.+?)\?", "Cada territorio con su capital"),
        (r"¿Cuál es la moneda (?:de |del )(.+?)\?", "Cada país con su moneda"),
    ),
    "arte": (
        (r"¿Quién pintó [^«]*«([^»]+)»\?", "Cada cuadro con su pintor"),
        (r"¿Quién escribió (?:la novela |la )?«([^»]+)»(?: en \d{4})?\?", "Cada libro con su autor"),
    ),
    "cine-y-tv": (
        (r"¿Quién dirigió «([^»]+)»(?: \(\d{4}\))?(?:, con [^?]+)?\?", "Cada película con su director"),
        (r"¿Qué actor interpreta a (.+?) en «[^»]+»(?: \(\d{4}\))?\?", "Cada personaje con su actor"),
    ),
    "ciencia": (
        (r"¿Cuál es el símbolo(?: químico)? (?:de |del )(.+?)\?", "Cada elemento con su símbolo"),
    ),
}

# Capitales inequívocas. Las preguntas originales aportan los nombres en castellano.
_EXCLUDED_CAPITALS = {
    normalize_key(name) for name in (
        "Suiza", "Sudáfrica", "Bolivia", "Países Bajos", "Sri Lanka", "Malasia",
        "Benín", "Costa de Marfil", "Esuatini", "Tanzania", "Montenegro",
        "Israel", "Palestina", "Indonesia", "Myanmar", "Birmania", "Nauru",
        "Yemen", "Honduras", "Burundi", "Kazajistán", "Castilla y León",
    )
}
_EXCLUDED_TITLES = {normalize_key(name) for name in ("El grito", "Los girasoles", "Odisea")}
Record = tuple[str, Any, QuestionType]


def _answer(question: QuestionType) -> str:
    return question.options[question.correct_index]


def _unique(records: Iterator[Record]) -> Iterator[Record]:
    seen = set()
    for title, answer, question in records:
        key = normalize_key(title)
        if key in seen:
            continue
        seen.add(key)
        yield title, answer, question


def _pairs(questions: list[QuestionType], pattern: str) -> Iterator[Record]:
    for question in questions:
        match = re.fullmatch(pattern, question.prompt)
        if not match:
            continue
        title = match[1]
        if title.startswith("la provincia de ") or len(title) > 65:
            continue
        answer = _answer(question)
        if (
            len(answer) > 65
            or normalize_key(title) in _EXCLUDED_CAPITALS | _EXCLUDED_TITLES
        ):
            continue
        yield title, answer, question


def _dated(questions: list[QuestionType], pattern: str) -> Iterator[Record]:
    for question in questions:
        match = re.fullmatch(rf"¿En qué año ({pattern})\?", question.prompt)
        if not match or _UNCERTAIN.search(question.prompt):
            continue
        answer = _answer(question) if question.type_id == "test" else str(question.answer)
        if not re.fullmatch(r"[1-9][0-9]{2,3}(?:\.0)?", answer):
            continue
        title = match[1]
        if len(title) <= 65:
            yield title[0].upper() + title[1:], int(float(answer)), question


def _pack(kind: str, prompt: str, records: list[Record], **fields):
    originals = [question for _, _, question in records]
    return {
        "tipo": kind, "enunciado": prompt, "tiempo": 30,
        "dificultad": max(question.difficulty for question in originals), **fields,
    }, originals


def _date_variants(records: list[Record], topic: str, cutoffs: tuple[int, ...]):
    # Keep one representative per year within a family. This also suppresses
    # many near-duplicate prompts in the source files about the same event.
    by_year = {}
    for record in records:
        by_year.setdefault(record[1], record)
    records = list(by_year.values())
    for i in range(0, len(records) - 2, 3):
        group = records[i:i + 3]
        yield _pack(
            "cronologia", f"Ordena por fecha estos {topic}.",
            group, eventos=[[year, title] for title, year, _ in group],
        )

    # Each fact appears in at most one classification within this family.
    for year in cutoffs:
        before = [record for record in records if record[1] < year]
        after = [record for record in records if record[1] >= year]
        count = min(len(before), len(after)) // 2
        for offset in range(0, 2 * count, 2):
            left = before[offset:offset + 2]
            right = after[offset:offset + 2]
            yield _pack(
                "clasifica",
                f"Clasifica estos {topic}. ¿Ocurrieron antes de {year} o a partir de ese año?",
                left + right, izquierda=f"Antes de {year}", derecha=f"Desde {year}",
                grupo_izquierda=[title for title, _, _ in left],
                grupo_derecha=[title for title, _, _ in right],
            )
        used = {record[0] for record in before[:2 * count] + after[:2 * count]}
        records = [record for record in records if record[0] not in used]


def variants(category: Category) -> Iterator[tuple[dict[str, Any], list[QuestionType]]]:
    """Yield the plugin fields and the corresponding original question objects."""
    if category.specialist:
        return
    questions = [question for question in category.questions if question.type_id == "test"]
    rules = _PAIR_RULES.get(category.id, ())
    for pattern, instruction in rules:
        group = []
        answers = set()
        for record in _unique(_pairs(questions, pattern)):
            key = normalize_key(record[1])
            if key in answers:
                continue
            group.append(record)
            answers.add(key)
            if len(group) == 3:
                yield _pack(
                    "parejas", f"{instruction}.",
                    group, parejas=[[title, answer] for title, answer, _ in group],
                )
                group = []
                answers.clear()

    dated_questions = questions + [question for question in category.questions if question.type_id == "slider"]
    date_rule = _DATE_RULES.get(category.id)
    if date_rule:
        pattern, topic, cutoffs = date_rule
        yield from _date_variants(list(_unique(_dated(dated_questions, pattern))), topic, cutoffs)

    if category.id == "arte":
        painting_rule, book_rule = rules
        paintings = list(_unique(_pairs(questions, painting_rule[0])))
        books = list(_unique(_pairs(questions, book_rule[0])))
        for i in range(0, min(len(paintings), len(books)) - 1, 2):
            left, right = paintings[i:i + 2], books[i:i + 2]
            yield _pack(
                "clasifica", "Separa las pinturas de las obras literarias.",
                left + right, izquierda="Pinturas", derecha="Obras literarias",
                grupo_izquierda=[title for title, _, _ in left],
                grupo_derecha=[title for title, _, _ in right],
            )
        for pattern, topic, cutoffs in (
            (r"se publicó .+", "hitos editoriales", (1900, 1950)),
            (r"se inauguró .+", "actos de inauguración", (1900, 1950)),
            (r"recibió .+ el Nobel de Literatura", "premios Nobel de Literatura", (1970,)),
            (r"(?:se estrenó|estrenó Ravel|se compuso).+", "hitos de las artes escénicas", (1900, 1950)),
        ):
            yield from _date_variants(list(_unique(_dated(dated_questions, pattern))), topic, cutoffs)
    if category.id == "cine-y-tv":
        pattern = r"(?:se estrenó|se emitió por primera vez|empezó a emitirse).+"
        yield from _date_variants(
            list(_unique(_dated(dated_questions, pattern))), "estrenos de cine y televisión", (2000, 2010),
        )
