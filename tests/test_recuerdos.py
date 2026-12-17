"""Alicia's match callbacks and their lifetime."""

import json
import tomllib

from test_engine import Clock
from test_picks import ask
from test_presenter import new_game

from familygame.host.memory import MatchMemory, Performance
from familygame.host.presenter import Presenter, parse_lines


def test_star_callback_survives_save_and_respects_pause(registry, root):
    phrases = tomllib.loads((root / "presentadora" / "personalidades" / "tia-navidad" / "frases.toml").read_text(encoding="utf-8"))
    cues, errors = parse_lines({"recuerdo": phrases["recuerdo"]})
    assert not errors
    game, (ana, luis) = new_game(registry, Presenter(cues))
    clock = Clock()
    game.start(ana, clock())
    game.players[ana].star = "c0"
    ask(game, clock, "c0", {ana: 1, luis: 0})

    snapshot = json.loads(json.dumps(game.save_and_exit(ana, clock())))
    assert game.memory.star_misses == {}
    game.saved = snapshot
    game.resume(ana, clock())

    game._ask("c0", clock())
    game.tick(clock(0.1))
    now = clock(1)
    game.submit_answer(ana, 0, now)
    game.submit_answer(luis, 0, now)
    state = game.rng.getstate()
    game.pause(ana, now)
    game.tick(clock(5))
    assert ana in game.memory.star_misses
    assert not game.memory.spoken
    game.unpause(ana, clock())
    game.tick(clock())
    assert game.rng.getstate() == state
    [line] = game.tv_view()["host"]["lines"]
    assert line["cue"] == "recuerdo.estrella_recuperada"
    assert game.players[ana].name in line["text"]
    assert line["audio"] is False
    assert "presenterMemory" not in game.tv_view()


def test_legacy_snapshot_starts_with_empty_memory(registry):
    game, (ana, _) = new_game(registry, Presenter())
    clock = Clock()
    game.start(ana, clock())
    game.memory.star_misses[ana] = "c0"
    snapshot = game.save_and_exit(ana, clock())
    del snapshot["presenterMemory"]
    game.saved = snapshot
    game.resume(ana, clock())
    assert game.memory == MatchMemory()


def test_cooldown_and_no_repeats_survive_json_round_trip():
    memory = MatchMemory()
    miss = Performance(False, True, False, 3)
    hit = Performance(True, True, False, -3)
    [first] = memory.observe(4, "c0", "Cero", {"a": miss}, {}, {})
    assert first.cue == "recuerdo.racha_rota"
    memory.mark_spoken(4, first)
    memory = MatchMemory(**json.loads(json.dumps(memory.snapshot())))
    assert not memory.observe(5, "c0", "Cero", {"b": hit}, {}, {})
    assert not memory.observe(6, "c0", "Cero", {"b": hit}, {}, {})
    [second] = memory.observe(7, "c0", "Cero", {"a": miss, "b": hit}, {}, {})
    assert second.cue == "recuerdo.bache_superado"
    assert not memory.observe(8, "c0", "Cero", {"b": Performance(False, False, True, 4)}, {}, {})
    assert not memory.star_misses


def test_cumulative_comeback_and_counter_overtake():
    memory = MatchMemory()
    before = {"a": 1, "b": 2, "c": 3}
    middle = {"a": 1, "b": 3, "c": 2}
    after = {"a": 2, "b": 3, "c": 1}
    assert not memory.observe(1, "c0", "Cero", {}, before, middle)
    [comeback] = memory.observe(2, "c0", "Cero", {}, middle, after)
    assert comeback.cue == "recuerdo.remontada"
    assert comeback.players == ("c",)
    [rivals] = memory.observe(3, "c0", "Cero", {}, after, middle)
    assert rivals.cue == "recuerdo.rivalidad"
    assert rivals.players == ("a", "c")


def test_changes_in_roster_and_shared_places_do_not_start_a_comeback():
    memory = MatchMemory()
    tied = {"a": 1, "b": 1, "c": 3}
    middle = {"a": 1, "b": 3, "c": 2}
    expanded = {"a": 1, "b": 4, "c": 2, "d": 3}
    after = {"a": 2, "b": 4, "c": 1, "d": 3}
    assert not memory.observe(1, "c0", "Cero", {}, tied, middle)
    assert not memory.observe(2, "c0", "Cero", {}, middle, expanded)
    assert not memory.observe(3, "c0", "Cero", {}, expanded, after)
    tied = {"a": 1, "b": 2, "c": 2}
    after = {"a": 2, "b": 3, "c": 1}
    assert not memory.observe(4, "c0", "Cero", {}, tied, after)
