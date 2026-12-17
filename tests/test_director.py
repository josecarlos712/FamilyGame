"""Regression tests for the programming of a match, independent of Alicia's voice."""
import json
from random import Random

import pytest

from familygame.game.director import ShowDirector
from familygame.game.engine import GameError
from familygame.game.picker import QuestionHistory, pick_question
from test_engine import Clock, new_game, play
from test_picks import pgame, to_choosing


def test_choice_rotates_recent_categories_without_shrinking_the_offer(registry):
    game, ids = new_game(registry, cats=5)
    clock = Clock()
    game.start(ids[0], clock())
    for _ in range(5):
        assert len(set(game.offered)) == 3
        assert not set(game.offered).intersection(game.director.recent_categories)
        play(game, clock, dict.fromkeys(ids, 1))
    director = ShowDirector(**game.director.snapshot())
    oldest, newest = director.recent_categories
    assert set(director.offer(["x", "y", oldest, newest], 3, game.rng)) == {"x", "y", oldest}
    assert director.offer([newest], 3, game.rng) == [newest]


def test_director_alternates_available_choice_mechanics(registry):
    game, ids = new_game(registry)
    game.settings.mechanics = ["eleccion", "rival"]
    clock = Clock()
    game.start(ids[0], clock())
    for _ in range(6):
        last = game.choice["mechanic"]
        play(game, clock, dict.fromkeys(ids, 1))
        assert game.choice["mechanic"] != last


def test_format_first_even_with_hundreds_of_tests(registry):
    game, _ = new_game(registry, cats=1, per=400, slider=True)
    cat = game.library.categories["c0"]
    director = ShowDirector()
    rng = Random(765)
    for _ in range(10):
        chosen = pick_question(cat, set(), game.history, rng, director=director)
        assert chosen.type_id not in director.recent[-1:]
        director.record(chosen, [True])
    assert director.counts == {"test": 5, "slider": 5}


def test_respite_social_and_difficulty(registry):
    game, _ = new_game(registry, per=3, slider=True)
    easy, hard, long, slider = game.library.categories["c0"].questions
    hard.difficulty, long.time_limit = 3, 60
    vote = registry.get("votacion")({"enunciado": "¿Quién?"}, "v")
    d, rng = ShowDirector(), Random(9)
    assert d.shortlist([vote, easy], rng) == [easy]
    d.record(long, [True])
    assert d.shortlist([long, easy], rng) == [easy]
    d.record(slider, [False, False])
    assert d.shortlist([easy, hard], rng) == [easy]
    d.record(easy, [True])
    assert d.shortlist([easy, hard], rng) == [hard]
    d.record(hard, [True])
    assert d.shortlist([vote, slider], rng) == [vote]
    d.record(vote, [True])
    assert d.shortlist([vote], rng) == [vote]


def test_overlap_is_symmetric_and_history_survives_reload(registry, tmp_path):
    game, _ = new_game(registry, per=4)
    cat = game.library.categories["c0"]
    a, b, ab, bc = cat.questions
    ab.source_keys = (a.key, b.key)
    bc.source_keys = (b.key, "c")
    assert not ab.unused({a.key}) and not bc.unused(set(ab.source_keys))
    assert pick_question(cat, {a.key, b.key}, game.history, game.rng) is None
    history = QuestionHistory(tmp_path / "history.json")
    history.mark(ab.key, 100, ab.source_keys)
    restored = QuestionHistory(history.path)
    assert restored.seen == {ab.key: 100, a.key: 100, b.key: 100}
    assert pick_question(cat, set(), restored, game.rng) is not None


def test_switch_save_and_restart(registry):
    game, ids = new_game(registry)
    clock = Clock()
    game.start(ids[0], clock())
    with pytest.raises(GameError):
        game.set_settings(ids[1], {"director": False})
    with pytest.raises(GameError):
        game.set_settings(ids[0], {"director": 1})
    play(game, clock, dict.fromkeys(ids, 0))
    game.set_settings(ids[0], {"director": False})
    saved = json.loads(json.dumps(game.save_and_exit(ids[0], clock())))
    assert not game.director.recent
    game.saved = saved
    game.resume(ids[0], clock())
    assert game.director.recent == ["test"]
    assert not game.phone_view(ids[0])["settings"]["director"]


@pytest.mark.picks
def test_specialist_requires_a_playable_format(registry):
    game, ids = pgame(registry, slider=True)
    clock = Clock()
    to_choosing(game, clock, {ids[0]: {"specialist": "s0"}})
    assert game._specialist_available()
    game.set_settings(ids[0], {"toggleType": "test"}, clock())
    assert not game._specialist_available()
    game.set_settings(ids[0], {"toggleType": "test"}, clock())
    assert game._specialist_available()
