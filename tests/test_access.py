"""Timing, voice acknowledgement and independent accessibility controls."""
import pytest

from familygame.game.engine import GameError
from test_engine import new_game


def ask(game, ids, now=100):
    cat = game.library.categories["c0"]
    game.chooser_id = ids[0]
    game._start_question(cat, cat.questions[0], ids, now, False)
    return game.current


def test_voice_waits_for_tv_and_ignores_stale_repeats(registry):
    g, ids = new_game(registry)
    g.set_settings(ids[0], {"family": True, "rulesMode": "never", "narration": "options"})
    cur = ask(g, ids)
    assert g.tv_view()["question"]["spokenOptions"] == ["bien", "mal", "peor"]
    assert "spokenOptions" not in g.phone_view(ids[0])["question"]
    old = cur.reading_id
    g.reading_signal(old, True, 101)
    g.tick(113)
    assert g.phase == "reading"
    with pytest.raises(GameError):
        g.host_question_action(ids[1], "repeat", old, 114)
    g.host_question_action(ids[0], "repeat", old, 114)
    g.reading_signal(cur.reading_id, True, 115)
    g.reading_signal(old, False, 116)
    assert g.phase == "reading"
    g.reading_signal(cur.reading_id, False, 120)
    assert g.phase == "answering" and cur.deadline == 140


@pytest.mark.parametrize("factor,points", [("normal", 125), ("half", 112), ("off", 100)])
def test_speed_and_manual_reveal(registry, factor, points):
    g, ids = new_game(registry)
    g.set_settings(ids[0], {"speedBonus": factor, "answerTime": "double", "advance": "manual"})
    cur = ask(g, ids)
    g.tick(100)
    assert cur.duration == 20
    for pid in ids:
        g.submit_answer(pid, 0, 110)
    g.tick(111)
    assert g.phase == "reveal" and g.deadline is None
    assert cur.results[ids[0]].points == points


def test_unlimited_without_speed_and_host_can_close(registry):
    g, ids = new_game(registry)
    g.set_settings(ids[0], {"answerTime": "unlimited"})
    cur = ask(g, ids)
    g.tick(100)
    g.tick(300)
    assert g.phase == "answering"
    g.submit_answer(ids[0], 0, 301)
    with pytest.raises(GameError):
        g.host_question_action(ids[1], "closeAnswers", cur.reading_id, 302)
    g.host_question_action(ids[0], "closeAnswers", cur.reading_id, 303)
    assert g.phase == "reveal" and cur.results[ids[0]].points == cur.question.base_points


def test_auto_and_first_rules_persist(registry):
    g, ids = new_game(registry)
    g.set_settings(ids[0], {"advance": "auto", "rulesMode": "first", "textSize": "xl"})
    g.start(ids[0], 99)
    ask(g, ids)
    assert g.phase == "briefing"
    g.tick(g.deadline)
    assert g.phase == "answering"
    g.tick(g.deadline + 1)
    g.tick(g.deadline)
    g.tick(g.deadline)
    assert g.phase == "choosing"
    saved = g.snapshot(150, ids[0])
    assert saved["shownRules"] == ["test"] and saved["settings"]["access"]["textSize"] == "xl"
    ask(g, ids, 155)
    assert g.phase == "reading"
