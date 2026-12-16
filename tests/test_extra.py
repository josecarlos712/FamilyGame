from collections import Counter

from familygame.categories import load_library
from familygame.questions import extra, grouped, individual, salon


def test_extra_catalogue_respects_sources_and_plugin_contracts(root, registry, env):
    bank = load_library(root / "preguntas", registry, env)
    totals = Counter()
    for category in bank.playable():
        known = {
            (raw["tipo"], q.key) for catalogue in (grouped, individual, salon)
            for raw, origins in catalogue.variants(category) for q in origins
        }
        for i, (raw, origins) in enumerate(extra.variants(category)):
            assert not category.specialist
            assert origins
            variant = registry.get(raw["tipo"])(raw, f"extra:{category.id}:{i}")
            assert not variant.warnings
            totals[variant.type_id] += 1
            for source in origins:
                assert source in category.questions
                assert not source.source_keys
                key = variant.type_id, source.key
                assert key not in known, (category.id, key)
                known.add(key)
            if variant.type_id == "mentiroso":
                source, = origins
                assert variant.truth == source.options[source.correct_index]
                assert variant.decoy in source.options
    assert totals.total() >= 454
    assert totals["pistas"] >= 115
    assert totals["parejas"] >= 95
    assert totals["cronologia"] >= 35
    assert totals["clasifica"] >= 66
    assert totals["conexion"] >= 60
    assert totals["infiltrado"] >= 110
