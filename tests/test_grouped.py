from collections import Counter

from familygame.categories import load_library
from familygame.questions.grouped import variants


def test_grouped_variants_are_playable_unique_and_traceable(root, registry, env):
    library = load_library(root / "preguntas", registry, env)
    counts = Counter()
    for category in library.categories.values():
        generated = list(variants(category))
        assert generated == list(variants(category))
        if category.specialist:
            assert not generated
        combinations = set()
        for raw, originals in generated:
            kind = raw["tipo"]
            registry.get(kind)(raw, f"{category.id}:adapted")
            identity = kind, tuple(q.key for q in originals)
            assert identity not in combinations
            combinations.add(identity)
            assert 3 <= len(originals) <= 5
            assert len({id(question) for question in originals}) == len(originals)
            assert all(question.type_id in {"test", "slider"} and question in category.questions for question in originals)
            counts[kind] += 1
    assert all(counts[kind] >= 20 for kind in ("cronologia", "parejas", "clasifica")), counts
