from collections import Counter

from familygame.categories import load_library
from familygame.questions import salon, sensory
from familygame.questions.base import Environment


def test_sensory_questions_extend_salon_and_validate(root, registry):
    library = load_library(root / "preguntas", registry, Environment(internet=False))
    added = Counter()
    for category in library.playable():
        existing = {(raw["tipo"], q.key) for raw, (q,) in salon.variants(category)}
        for raw, (source,) in sensory.variants(category):
            kind = raw["tipo"]
            identity = (kind, source.key)
            assert identity not in existing
            existing.add(identity)
            q = registry.get(kind)(raw)
            assert not q.warnings
            if kind == "audio":
                answer = int(source.options[source.correct_index]) if source.type_id == "test" else source.raw["respuesta"]
                assert q.quantity == answer and 2 <= answer <= 8
            else:
                assert q.options == source.options
                assert q.correct_index == source.correct_index
            added[kind] += 1
    assert added["oculta"] >= 29
    assert added["audio"] >= 26
