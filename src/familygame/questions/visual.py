"""Adapt short, self-contained test questions to observation games."""

from __future__ import annotations

from random import Random
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from familygame.categories import Category

CAP = 12
SYMBOLS = ("●", "▲", "■", "◆")
ALPHABET = "ABCDEFGHIJKLMNÑOPQRSTUVWXYZ"


def word_locations(rows: list[str], word: str) -> list[list[int]]:
    """Find every horizontal, vertical or diagonal occurrence, in either direction."""
    height, width = len(rows), len(rows[0])
    found = []
    for y, row in enumerate(rows):
        for x, letter in enumerate(row):
            if letter != word[0]:
                continue
            for dx, dy in ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)):
                last_x, last_y = x + dx * (len(word) - 1), y + dy * (len(word) - 1)
                if not (0 <= last_x < width and 0 <= last_y < height):
                    continue
                coords = [(x + dx * i, y + dy * i) for i in range(len(word))]
                if all(rows[cy][cx] == char for (cx, cy), char in zip(coords, word)):
                    cells = sorted(cy * width + cx for cx, cy in coords)
                    if cells not in found:
                        found.append(cells)
    return found


def _puzzle(words: list[str], key: str) -> list[str] | None:
    rng = Random(key)
    width, height = 8, 5
    for _ in range(8):
        rows = [[rng.choice(ALPHABET) for _ in range(width)] for _ in range(height)]
        for word, row in zip(words, rng.sample(rows, len(words))):
            start = rng.randrange(width - len(word) + 1)
            row[start:start + len(word)] = word
        grid = ["".join(row) for row in rows]
        if all(len(word_locations(grid, word)) == 1 for word in words):
            return grid
    return None


def _spread(items):
    count = min(CAP, len(items))
    for i in range(count):
        yield items[(2 * i + 1) * len(items) // (2 * count)]


def variants(category: Category):
    """Yield each plugin's raw data and the source test it replaces."""
    if category.specialist:
        return
    memory, word_search = [], []
    for question in category.questions:
        if (question.type_id != "test" or question.image or len(question.prompt) > 160
                or len(question.options) != 4):
            continue
        options = question.options
        common = {
            "dificultad": question.difficulty, "puntos": question.base_points,
            "explicacion": question.explanation,
        }
        if all(len(option) <= 23 for option in options):
            memory.append(({
                **common, "tipo": "memoria", "modo": "tarjetas",
                "enunciado": "Memoriza qué símbolo acompaña a cada respuesta.",
                "detalle": question.prompt, "opciones": options.copy(),
                "correcta": question.correct_index + 1,
                "tiempo": min(300, max(question.time_limit + 7, 24)), "observar": 7,
            }, [question]))
        words = [option.upper() for option in options]
        if (all(word.isalpha() and 3 <= len(word) <= 8 for word in words)
                and all(left not in right and left not in right[::-1]
                        for i, left in enumerate(words) for j, right in enumerate(words) if i != j)):
            word_search.append((words, common, question))
    yield from _spread(memory)
    for words, common, question in _spread(word_search):
        if grid := _puzzle(words, question.key):
            yield ({
                **common, "tipo": "senala", "modo": "sopa",
                "enunciado": question.prompt, "cuadricula": grid,
                "palabra": words[question.correct_index], "tiempo": max(20, question.time_limit),
            }, [question])
