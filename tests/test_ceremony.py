import json
from types import SimpleNamespace as NS

from familygame.game.ceremony import Ceremony


def round_(number, kind, answers, *, void="", tiebreak=False, collective=False,
           multistage=False, ranks=None, before=None, state=None):
    question = NS(type_id=kind, collective=collective, multistage=multistage,
                  about_chooser=False, prompt="Texto de prueba", answer_delay=0)
    return NS(
        number=number, question=question, void=void, tiebreak=tiebreak, subject_id=None,
        duration=20, parts={}, results={pid: NS(correct=correct, exempt=False)
                                      for pid, (correct, *_rest) in answers.items()},
        answers={pid: NS(elapsed=elapsed, value=value, evaluation=NS(closeness=score))
                 for pid, (_, elapsed, value, score) in answers.items()},
        state=state or {}, before=before or {"a": (1, 0), "b": (2, 0)},
    ), ranks or {"a": 1, "b": 2}


def add(ceremony, *data, unlimited=False, **kwargs):
    cur, ranks = round_(*data, **kwargs)
    cur.unlimited = unlimited
    ceremony.record(cur, ranks, lambda c, _pid: (c.question, c.state))


def test_statistics_use_real_results_and_survive_snapshot():
    c = Ceremony()
    a, b = {"a": (True, 18, 12, 1.0), "b": (False, 4, 5, 0.4)}, {"a": (True, 4, 1, 1), "b": (True, 2, 1, 1)}
    add(c, 1, "slider", a, before={"a": (2, 0), "b": (1, 0)})
    add(c, 2, "mapa", b)
    add(c, 3, "memoria", a)
    add(c, 4, "votacion", b, collective=True)
    add(c, 5, "votacion", b, collective=True)
    add(c, 6, "mentiroso", {"a": (True, 4, 0, 1), "b": (False, 2, 1, 0)},
        collective=True, multistage=True,
        state={"entries": [("Verdad", []), ("Un invento", ["a"])]})
    summary = Ceremony.restore(json.loads(json.dumps(c.snapshot()))).public(["a", "b"])
    assert len(summary["chart"]) == 6
    awards = {a["title"]: (a["winners"], a["value"]) for a in summary["awards"]}
    assert len(awards) == 10
    assert awards["El enciclopédico"] == ([["a"]], 100)
    assert awards["Almas gemelas"] == ([["a", "b"]], 100)
    assert awards["El rayo"] == ([["b"]], 2)
    assert awards["Sin prisas"] == ([["a"]], 2)
    assert {m["title"] for m in summary["moments"]} == {
        "Un solo acierto", "Cambio de líder", "La mentira más convincente", "La respuesta más alejada",
    }


def test_cancelled_and_tiebreak_rounds_are_excluded_and_no_duplicate():
    c = Ceremony()
    answers = {"a": (True, 19, 3, 1.0)}
    add(c, 1, "test", answers, void="gone")
    add(c, 2, "test", answers, tiebreak=True)
    add(c, 3, "test", answers, unlimited=True)
    add(c, 3, "test", answers)
    assert [r["number"] for r in c.rounds] == [3]
    assert all(a["title"] != "Sin prisas" for a in c.public(["a"])["awards"])
    c.discard(3)
    assert c.public(["a"]) == {"pages": 1, "awards": [], "chart": [], "moments": []}


def test_host_controls_tv_after_finish_and_stats_resume(registry):
    import pytest
    from test_engine import new_game, play, Clock
    from familygame.game.engine import GameError

    g, (a, b) = new_game(registry)
    clock = Clock()
    g.set_settings(a, {"mode": "rounds", "rounds": 1})
    g.start(a, clock())
    play(g, clock, {a: 0, b: 1})
    assert "ceremony" not in g.phone_view(b)
    g.save_and_exit(a, clock())
    g.resume(a, clock())
    play(g, clock, {a: 0, b: 0})
    assert g.phase == "finished"
    result = g.tv_view()
    assert result["ranks"] == g.phone_view(a)["ranks"] == {a: 1, b: 2}
    assert len(result["ceremony"]["chart"]) == 2
    assert result["ceremonyPage"] == -1
    with pytest.raises(GameError):
        g.show_ceremony(b, 0)
    with pytest.raises(GameError):
        g.show_ceremony(a, result["ceremony"]["pages"])
    for page in range(result["ceremony"]["pages"]):
        g.show_ceremony(a, page)
        assert g.tv_view()["ceremonyPage"] == g.phone_view(b)["ceremonyPage"] == page
    g.show_ceremony(a, -1)
    assert g.tv_view()["winners"] == [a]
    g.back_to_lobby(a)
    assert g.ceremony.snapshot() == []
