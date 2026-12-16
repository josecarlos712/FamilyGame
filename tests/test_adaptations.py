"""Play every derived question with the same contract as the WebSocket bots."""

import json
from importlib.util import module_from_spec, spec_from_file_location
from random import Random

import pytest

from familygame.categories import load_library
from familygame.game.engine import Game
from familygame.game.players import PALETTE_COLORS
from test_party_bots import CASES


@pytest.fixture
def bank(root, registry):
    from familygame.questions.base import Environment
    return load_library(root / "preguntas", registry, Environment(internet=False))


def test_real_categories_have_all_new_formats_and_no_orphan_sources(bank):
    formats = set()
    for c in bank.playable():
        by_key = {q.key: q for q in c.questions}
        assert len(by_key) == len(c.questions)
        originals = [q for q in c.questions if not q.source_keys]
        assert c.summary()["count"] == len(originals)
        assert c.variant_count == len(c.questions) - len(originals)
        if c.specialist:
            assert not c.variant_count
        elif any(q.type_id == "test" for q in originals):
            assert c.variant_count
        for variant in c.questions:
            if variant.source_keys:
                formats.add(variant.type_id)
                assert not variant.warnings
                assert all(by_key[key].type_id in ("test", "slider") for key in variant.source_keys)
                assert not any(variant.unused({key}) for key in variant.source_keys)
    assert formats == set(CASES)


def test_every_variant_through_all_answer_stages(bank, root):
    spec = spec_from_file_location("adaptation_bots", root / "tools/bots.py")
    bots = module_from_spec(spec)
    spec.loader.exec_module(bots)
    game = Game(bank, rng=Random(27), icons={"gato"})
    ids = [game.join(name, PALETTE_COLORS[i], {"kind": "icon", "value": "gato"}, 0).id
           for i, name in enumerate(("Ana", "Luis", "Carmen"))]
    game.chooser_id = ids[0]
    for cat in bank.playable():
        for q in cat.questions:
            if not q.source_keys:
                continue
            game._start_question(cat, q, ids, 1, False)
            assert set(q.source_keys) <= game.used
            assert "data" not in game.tv_view()["question"]
            game.skip_wait(ids[0], 2)
            game.tick(game.deadline)
            for _stage in range(2):
                now = game.current.open_at + q.answer_delay + 1
                tv = game.tv_view()["question"]["data"]
                for i, pid in enumerate(ids):
                    view = game._question_public(pid)
                    assert not {"clues", "picture", "cardTexts", "bells"} & view["data"].keys()
                    game.submit_answer(pid, bots.answer_for(view, i), now)
                game.tick(now)
                if game.phase == "reveal":
                    break
            assert game.phase == "reveal", q.key
            reveal = game.tv_view()["reveal"]
            assert set(reveal["results"]) == set(ids)
            json.dumps(reveal)
            if q.type_id == "audio":
                quantity = q.quantity
                assert reveal["solution"]["index"] == 1 + quantity - tv["bells"]
                assert reveal["results"][ids[0]]["correct"] == (quantity < tv["bells"])
            if q.type_id == "oculta":
                assert tv["picture"] and reveal["solution"]["text"] in tv["options"]


def test_director_respects_selected_category_and_filters_across_rounds(bank):
    game = Game(bank, rng=Random(48), icons={"gato"})
    ids = [game.join(name, PALETTE_COLORS[i], {"kind": "icon", "value": "gato"}, 0).id
           for i, name in enumerate(("Ana", "Luis", "Carmen"))]
    game.chooser_id = ids[0]
    game.settings.disabled_types = {"test", "mapa"}
    seen = set()
    previous = None
    formats = set()
    for i in range(24):
        game._ask("ciencia", i)
        q = game.current.question
        assert game.current.category.id == "ciencia"
        assert q.type_id not in game.settings.disabled_types and q.type_id != previous
        assert seen.isdisjoint([q.key, *q.source_keys])
        seen.update([q.key, *q.source_keys])
        formats.add(q.type_id)
        game.director.record(q, [True, False, True])
        previous = q.type_id
    assert len(formats) >= 8
