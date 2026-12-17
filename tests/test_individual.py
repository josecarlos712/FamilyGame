from collections import Counter
from dataclasses import replace

from familygame.categories import load_library
from familygame.questions.individual import ADAPTATIONS, variants


def test_catalogue_produces_playable_variants_with_live_origins(root, registry, env):
    library = load_library(root / "preguntas", registry, env)
    total = Counter()
    for category in library.categories.values():
        generated = list(variants(category))
        assert generated == list(variants(category))
        data = ADAPTATIONS.get(category.id)
        if data is None or category.specialist:
            assert not generated
            continue

        counts = Counter(raw["tipo"] for raw, _ in generated)
        assert counts == {
            "pistas": len(data.clues),
            "mentiroso": len(data.bluffs),
            "infiltrado": len(data.groups),
            "conexion": len(data.groups),
        }, category.id
        assert len({raw["enunciado"] for raw, _ in generated}) == len(generated)
        for raw, sources in generated:
            plugin = registry.get(raw["tipo"])
            assert plugin is not None
            assert not plugin(raw).warnings
            assert sources
            assert all(source in category.questions and source.type_id == "test" for source in sources)
            source_options = {option for source in sources for option in source.options}
            if raw["tipo"] == "mentiroso":
                original, = sources
                assert raw["verdad"] == original.options[original.correct_index]
                assert raw["alternativa"] in set(original.options) - {raw["verdad"]}
            elif raw["tipo"] == "conexion":
                assert set(raw["opciones"]) <= source_options
            elif raw["tipo"] == "infiltrado":
                assert {raw["palabra"], raw["variante"]} <= source_options
                assert all(raw[field].casefold() not in raw["enunciado"].casefold()
                           for field in ("palabra", "variante"))
            elif raw["tipo"] == "pistas":
                assert raw["correcta"] == sources[0].options[sources[0].correct_index]
                assert all(raw["correcta"].casefold() not in clue.casefold() for clue in raw["pistas"])
        total.update(counts)
    assert all(total[kind] >= 25 for kind in ("pistas", "mentiroso", "infiltrado", "conexion"))


def test_variants_skip_missing_changed_or_ambiguous_origins(root, registry, env):
    category = load_library(root / "preguntas", registry, env).categories["ciencia"]
    adaptations = list(variants(category))
    original = next(sources[0] for raw, sources in adaptations if raw["tipo"] == "pistas")

    assert not list(variants(replace(category, specialist=True)))
    assert not list(variants(replace(category, questions=[])))
    for questions in (
        [question for question in category.questions if question is not original],
        [*category.questions, original],
    ):
        updated = list(variants(replace(category, questions=questions)))
        assert updated
        assert updated == [(raw, sources) for raw, sources in adaptations if original not in sources]

    original.correct_index = (original.correct_index + 1) % len(original.options)
    assert list(variants(category)) == [
        (raw, sources) for raw, sources in adaptations if original not in sources
    ]
