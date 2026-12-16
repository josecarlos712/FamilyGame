from collections import Counter
from random import Random

import pytest

from familygame.categories import load_library
from familygame.questions.base import AnswerError
from familygame.questions.visual import CAP, SYMBOLS, variants, word_locations


def test_generated_visual_variants_keep_their_source_and_work(root, registry, env):
    library = load_library(root / "preguntas", registry, env)
    totals = Counter()
    for category in library.categories.values():
        items = list(variants(category))
        assert items == list(variants(category))
        if category.specialist:
            assert not items
        counts = Counter()
        for raw, [origin] in items:
            assert origin in category.questions
            kind = raw["tipo"]
            counts[kind] += 1
            question = registry.get(kind)(raw, f"{category.id}:visual")
            assert not question.warnings
            state = question.prepare(Random(1))
            solution = question.solution_data(state)
            if kind == "memoria":
                assert raw["detalle"] == origin.prompt
                assert question.public_data(state)["options"] == SYMBOLS
                assert "cardTexts" not in question.public_data(state)
                assert set(question.tv_data(state)["cardTexts"]) == set(origin.options)
                assert solution["text"] == origin.options[origin.correct_index]
                answer = question.normalize_answer(solution["index"], state)
                assert question.evaluate(answer, state).correct
            else:
                assert question.prompt == origin.prompt
                rows = question.public_data(state)["rows"]
                assert "text" not in question.public_data(state)
                for option in origin.options:
                    assert len(word_locations(rows, option.upper())) == 1
                assert solution["text"] == origin.options[origin.correct_index].upper()
                for index in range(len(rows) * len(rows[0])):
                    answer = question.normalize_answer(index, state)
                    assert question.evaluate(answer, state).correct == (index in solution["cells"])
                with pytest.raises(AnswerError):
                    question.normalize_answer({"x": 0.5, "y": 0.5}, state)
        assert all(count <= CAP for count in counts.values())
        totals.update(counts)
    assert totals["memoria"] and totals["senala"]
