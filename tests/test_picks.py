"""Personal categories: star / worst / specialist picks and the specialist round."""

from __future__ import annotations

import json
from pathlib import Path
from random import Random

import pytest
from test_engine import C, ICON, Clock, make_library

from familygame.categories import Category, load_category_file
from familygame.config import TimingConfig
from familygame.game import engine as E
from familygame.game.engine import Game, GameError
from familygame.host.presenter import Presenter, parse_lines
from familygame.questions.base import Environment
from familygame.questions.registry import TypeRegistry

pytestmark = pytest.mark.picks


@pytest.fixture
def clock() -> Clock:
    return Clock()


def special_category(registry: TypeRegistry, cid: str, right: str, per: int = 4) -> Category:
    """A specialist category whose questions are all answered by option ``right``."""
    test_cls = registry.get("test")
    qs = [
        test_cls(
            {"enunciado": f"{cid} pregunta {i}", "opciones": ["bien", "mal", "peor"],
             "correcta": right, "barajar": False, "tiempo": 10, "lectura": 0},
            f"{cid}:{i}",
        )
        for i in range(per)
    ]
    return Category(cid, f"Esp {cid}", "🎓", "#ffffff", "", Path(f"{cid}.toml"), qs, specialist=True)


def pgame(registry: TypeRegistry, players: int = 3, specials: int = 2, **kw) -> tuple[Game, list[str]]:
    """A game with picks on: c0..c2 normal categories, s0 (right = 0) and s1 (right = 1) specialist."""
    game = Game(make_library(registry, **kw), timing=TimingConfig(), rng=Random(1), icons={"gato"})
    game.settings.family = False
    ids = [game.join(f"Jugador {i}", C[i], ICON, 0).id for i in range(players)]
    game.settings.mechanics = ["eleccion"]
    for n, right in enumerate(("bien", "mal")[:specials]):
        game.library.categories[f"s{n}"] = special_category(registry, f"s{n}", right)
    return game, ids


def to_choosing(game: Game, clock: Clock, picks: dict[str, dict] | None = None) -> None:
    """Start, set everyone's picks and let the host skip the picking phase."""
    host = game.host_id
    game.start(host, clock())
    assert game.phase == E.PICKING
    for pid, changes in (picks or {}).items():
        game.set_picks(pid, changes, clock())
    game.skip_wait(host, clock())
    assert game.phase == E.CHOOSING


def ask(game: Game, clock: Clock, cat: str, answers: dict[str, int | None]) -> None:
    """Ask ``cat`` straight away, answer and go to REVEAL."""
    game._ask(cat, clock())
    game.tick(clock(0.1))
    assert game.phase == E.ANSWERING
    at = clock(1)  # everybody answers at the same moment: equal speed bonus
    for pid, value in answers.items():
        if value is not None:
            game.submit_answer(pid, value, at)
    game.tick(clock(0 if all(v is not None for v in answers.values()) else 60))
    assert game.phase == E.REVEAL


# ----- starting ------------------------------------------------------------------


def test_start_goes_to_picking(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    game.start(a, clock())
    assert game.phase == E.PICKING and game.deadline == pytest.approx(clock() + E.PICK_TIME, abs=1)
    assert game.phone_view(b)["settings"]["picks"] is True


def test_picks_off_goes_straight_to_choosing(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    game.settings.picks = False
    game.start(a, clock())
    assert game.phase == E.CHOOSING


def test_one_enabled_category_skips_picking(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    game.settings.disabled = {"c1", "c2"}
    game.start(a, clock())
    assert game.phase == E.CHOOSING


# ----- set_picks -----------------------------------------------------------------


def test_set_picks_validation(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    with pytest.raises(GameError):
        game.set_picks(a, {"star": "c0"}, clock())  # not the picking phase
    game.start(a, clock())
    with pytest.raises(GameError):
        game.set_picks(a, {"star": "c0", "worst": "c0"}, clock())
    with pytest.raises(GameError):
        game.set_picks(a, {"star": "s0"}, clock())  # a specialist category is not a star
    with pytest.raises(GameError):
        game.set_picks(a, {"worst": "s0"}, clock())
    with pytest.raises(GameError):
        game.set_picks(a, {"specialist": "c0"}, clock())  # a normal category is not a speciality
    with pytest.raises(GameError):
        game.set_picks(a, {"star": "nope"}, clock())
    game.set_picks(a, {"star": "c0"}, clock())
    with pytest.raises(GameError):
        game.set_picks(a, {"worst": "c0"}, clock())  # same as the star already picked
    game.set_picks(a, {"worst": "c1", "specialist": "s0"}, clock())
    p = game.players[a]
    assert (p.star, p.worst, p.specialist) == ("c0", "c1", "s0")
    game.set_picks(a, {"specialist": None}, clock())
    assert game.players[a].specialist is None and game.players[a].star == "c0"
    pub = game.phone_view(b)["players"][0]
    assert pub["star"] == "c0" and pub["worst"] == "c1"


def test_set_picks_rejected_after_picking(registry: TypeRegistry, clock: Clock) -> None:
    game, _ = pgame(registry)
    to_choosing(game, clock)
    with pytest.raises(GameError):
        game.set_picks(game.host_id, {"star": "c0"}, clock())


@pytest.mark.parametrize("reason", ["collective", "about_chooser", "min_players", "disabled"])
def test_taste_excludes_categories_without_eligible_questions(
    registry: TypeRegistry, clock: Clock, monkeypatch: pytest.MonkeyPatch, reason: str,
) -> None:
    game, (host, *_others) = pgame(registry)
    mixed = game.library.categories["c0"].questions
    for q in [mixed[0], *game.library.categories["c2"].questions]:
        if reason == "disabled":
            monkeypatch.setattr(q, "type_id", "disabled")
        else:
            monkeypatch.setattr(q, reason, 4 if reason == "min_players" else True)
    game.settings.disabled_types = {"disabled"}
    game.start(host, clock())
    available = {c["id"] for c in game.phone_view(host)["categories"] if c.get("tasteEligible")}
    assert available == {"c0", "c1"}
    with pytest.raises(GameError, match="Categoría estrella no válida"):
        game.set_picks(host, {"star": "c2"}, clock())
    game.set_picks(host, {"star": "c0", "worst": "c1"}, clock())


def test_disconnect_updates_taste_options_and_finishes_picking(
    registry: TypeRegistry, clock: Clock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    game, (host, other, leaving) = pgame(registry, specials=0)
    for cid in ("c1", "c2"):
        for q in game.library.categories[cid].questions:
            monkeypatch.setattr(q, "min_players", 3)
    game.start(host, clock())
    game.set_picks(host, {"star": "c2"}, clock())
    game.disconnect(leaving, clock())
    game.tick(clock())
    assert game.deadline == pytest.approx(clock() + E.PICK_DONE)
    available = {c["id"] for c in game.phone_view(other)["categories"] if c.get("tasteEligible")}
    assert available == {"c0"}
    game.tick(clock(E.PICK_DONE + 0.1))
    assert game.phase == E.CHOOSING
    assert game.players[host].star is None


# ----- ending the phase ------------------------------------------------------------


def test_everyone_ready_shortens_the_deadline(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    game.start(a, clock())
    for pid in (a, b):
        game.set_picks(pid, {"star": "c0", "worst": "c1", "specialist": "s0"}, clock())
    assert game.deadline > clock() + E.PICK_DONE + 1  # c is not ready
    game.set_picks(c, {"star": "c0", "worst": "c1"}, clock())
    assert game.deadline > clock() + E.PICK_DONE + 1  # specialist missing while some exist
    now = clock()
    game.set_picks(c, {"specialist": "s1"}, now)
    assert game.deadline == pytest.approx(now + E.PICK_DONE)
    game.tick(clock(E.PICK_DONE + 0.1))
    assert game.phase == E.CHOOSING


def test_no_specialist_needed_without_specialist_categories(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b) = pgame(registry, players=2, specials=0)
    game.start(a, clock())
    now = clock()
    for pid in (a, b):
        game.set_picks(pid, {"star": "c0", "worst": "c1"}, now)
    assert game.deadline == pytest.approx(now + E.PICK_DONE)


def test_host_next_skips_picking_and_others_cannot(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    game.start(a, clock())
    with pytest.raises(GameError):
        game.skip_wait(b, clock())
    assert game.phase == E.PICKING
    game.skip_wait(a, clock())
    assert game.phase == E.CHOOSING


def test_deadline_ends_picking(registry: TypeRegistry, clock: Clock) -> None:
    game, _ = pgame(registry)
    game.start(game.host_id, clock())
    game.tick(clock(E.PICK_TIME - 1))
    assert game.phase == E.PICKING
    game.tick(clock(2))
    assert game.phase == E.CHOOSING


# ----- star / worst scoring ---------------------------------------------------------


def test_star_hit_pays_one_and_a_half(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b) = pgame(registry, players=2, specials=0)
    to_choosing(game, clock, {a: {"star": "c0", "worst": "c1"}})
    ask(game, clock, "c0", {a: 0, b: 0})
    normal = game.current.results[b].points
    assert normal > 0
    assert game.current.results[a].points == round(normal * E.STAR_HIT)
    assert game.current.results[a].public()["taste"] == "estrella"
    assert game.current.results[b].public()["taste"] == ""
    assert game.players[a].points == round(normal * 1.5)


def test_star_miss_loses_half_the_base_but_never_below_zero(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b) = pgame(registry, players=2, specials=0)
    to_choosing(game, clock, {a: {"star": "c0", "worst": "c1"}, b: {"star": "c0", "worst": "c1"}})
    base = game.library.categories["c0"].questions[0].base_points
    game.players[a].points = 100
    game.players[b].points = 0
    ask(game, clock, "c0", {a: 1, b: 1})
    assert game.current.results[a].points == -round(base * E.STAR_MISS)
    assert game.players[a].points == 100 - round(base * E.STAR_MISS)
    assert game.players[b].points == 0  # nothing to lose


def test_star_without_answer_also_loses(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b) = pgame(registry, players=2, specials=0)
    to_choosing(game, clock, {a: {"star": "c0", "worst": "c1"}})
    base = game.library.categories["c0"].questions[0].base_points
    game.players[a].points = 100
    ask(game, clock, "c0", {a: None, b: 0})
    assert game.players[a].points == 100 - round(base * E.STAR_MISS)
    assert game.current.results[a].public()["taste"] == "estrella"


def test_exempt_star_player_gets_nothing(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b) = pgame(registry, players=2, specials=0)
    to_choosing(game, clock, {a: {"star": "c0", "worst": "c1"}})
    game.players[a].points = 100
    game._ask("c0", clock())
    game.tick(clock(0.1))
    game.report_unavailable(a, clock())
    game.submit_answer(b, 0, clock(1))
    game.tick(clock())
    assert game.phase == E.REVEAL
    assert game.current.results[a].exempt and game.current.results[a].points == 0
    assert game.players[a].points == 100


def test_worst_pays_half_and_a_quarter_for_trying(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry, specials=0)
    to_choosing(game, clock, {p: {"star": "c0", "worst": "c1"} for p in (a, b, c)})
    base = game.library.categories["c1"].questions[0].base_points
    ask(game, clock, "c1", {a: 0, b: 1, c: None})
    hit = game.current.results[a]
    assert hit.points == round((base + round(base * E.SPEED_BONUS * (1 - hit.elapsed / game.current.duration)))
                               * E.WORST_HIT)
    assert hit.public()["taste"] == "peor"
    assert game.current.results[b].points == round(base * E.WORST_MISS)
    assert game.current.results[c].points == 0


# ----- specialist round ---------------------------------------------------------------


def specialist_round(registry: TypeRegistry, clock: Clock) -> tuple[Game, list[str]]:
    game, ids = pgame(registry, players=4)
    a, b, c, d = ids
    to_choosing(game, clock, {
        a: {"star": "c0", "worst": "c1", "specialist": "s0"},
        b: {"star": "c0", "worst": "c1", "specialist": "s0"},
        c: {"star": "c0", "worst": "c1", "specialist": "s1"},
        d: {"star": "c0", "worst": "c1"},
    })
    game._ask(E.SPECIALIST_ID, clock())
    assert game.current.parts
    game.tick(clock(10))
    assert game.phase == E.ANSWERING
    return game, ids


def test_specialist_questions_per_speciality(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c, d) = specialist_round(registry, clock)
    key = {p: game.phone_view(p)["question"]["key"] for p in (a, b, c)}
    assert key[a] == key[b] and key[a] != key[c]
    assert key[a].startswith("s0:") and key[c].startswith("s1:")
    tv = game.tv_view()["question"]
    assert tv["specialist"] is True and len(tv["parts"]) == 2 and tv["resting"] == [d]
    assert game.phone_view(d)["exempt"] is True


def test_specialist_answers_are_judged_against_own_question(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c, d) = specialist_round(registry, clock)
    game.players[d].points = 50
    game.submit_answer(a, 0, clock(1))  # s0: right = option 0
    game.submit_answer(b, 1, clock(1))  # wrong
    game.submit_answer(c, 1, clock(1))  # s1: right = option 1
    game.tick(clock())
    assert game.phase == E.REVEAL
    res = game.current.results
    assert res[a].correct and not res[b].correct and res[c].correct
    assert res[a].points > 0 and res[b].points == 0 and res[c].points > 0
    assert res[a].public()["taste"] == "" and res[c].public()["taste"] == ""  # no star/worst in a speciality
    assert res[d].exempt and res[d].points == 0 and game.players[d].points == 50
    reveal = game.tv_view()["reveal"]
    assert reveal["specialist"] is True and len(reveal["parts"]) == 2
    assert {tuple(p["players"]) for p in reveal["parts"]} == {(a, b), (c,)}


def test_specialist_questions_never_come_from_normal_picks(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b) = pgame(registry, players=2, per=3)
    assert {c.id for c in game.enabled_categories()} == {"c0", "c1", "c2"}
    to_choosing(game, clock, {p: {"star": "c0", "worst": "c1", "specialist": "s0"} for p in (a, b)})
    for _ in range(3):
        ask(game, clock, "c0", {a: 0, b: 0})
        assert not game.current.category.specialist and game.current.question.key.startswith("c0:")
        game.tick(clock(game.timing.reveal))
        game.tick(clock(30))
        if game.waiting_next:
            game.skip_wait(game.host_id, clock())
        if game.phase != E.CHOOSING:
            break
        assert all(not game.library.categories[cid].specialist for cid in game.offered if cid != E.SPECIALIST_ID)


def test_specialist_not_offered_without_a_speciality(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b) = pgame(registry, players=2)
    to_choosing(game, clock, {p: {"star": "c0", "worst": "c1"} for p in (a, b)})
    assert E.SPECIALIST_ID not in game.offered
    assert not game._specialist_available()
    game.players[a].specialist = "s0"
    assert game._specialist_available()


def test_specialist_category_with_a_non_standalone_question(registry: TypeRegistry, tmp_path: Path) -> None:
    assert registry.get("test").standalone and not registry.get("pistas").standalone
    path = tmp_path / "rareza.toml"
    path.write_text(
        '[categoria]\nnombre = "Rareza"\nespecialista = true\n\n'
        '[[pregunta]]\ntipo = "test"\nenunciado = "¿Uno?"\nopciones = ["a", "b"]\ncorrecta = "a"\n\n'
        '[[pregunta]]\ntipo = "pistas"\nenunciado = "¿Dos?"\npistas = ["x", "y"]\n'
        'opciones = ["a", "b", "c"]\ncorrecta = "a"\n',
        encoding="utf-8",
    )
    cat = load_category_file(path, registry, Environment(internet=True, google_maps_api_key="x"))
    assert cat.specialist and not cat.errors
    assert [q.type_id for q in cat.questions] == ["test"]
    assert [q.type_id for q, _ in cat.unavailable] == ["pistas"]


# ----- save / resume ------------------------------------------------------------------


def test_snapshot_and_resume_keep_the_picks(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    to_choosing(game, clock, {
        a: {"star": "c0", "worst": "c1", "specialist": "s0"}, b: {"star": "c2", "worst": "c0"},
    })
    snapshot = json.loads(json.dumps(game.save_and_exit(a, clock())))
    assert snapshot["settings"]["picks"] is True
    game.saved = snapshot
    game.resume(a, clock())
    assert (game.players[a].star, game.players[a].worst, game.players[a].specialist) == ("c0", "c1", "s0")
    assert (game.players[b].star, game.players[b].worst, game.players[b].specialist) == ("c2", "c0", None)
    assert game.phase == E.CHOOSING


def test_old_save_without_picks_still_loads(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c) = pgame(registry)
    to_choosing(game, clock, {a: {"star": "c0", "worst": "c1"}})
    snapshot = json.loads(json.dumps(game.save_and_exit(a, clock())))
    del snapshot["settings"]["picks"]
    for p in snapshot["players"]:
        del p["picks"]
    game.saved = snapshot
    game.resume(a, clock())
    assert game.phase == E.CHOOSING
    assert all(p.star is None and p.worst is None and p.specialist is None for p in game.players.values())


def test_specialist_reveal_has_answer_and_solution_texts(registry: TypeRegistry, clock: Clock) -> None:
    game, (a, b, c, _d) = specialist_round(registry, clock)
    game.submit_answer(a, 0, clock(1))
    game.submit_answer(b, 1, clock(1))
    game.tick(clock(60))
    for part in game.tv_view()["reveal"]["parts"]:
        options = set(game.current.parts[part["category"]["id"]].question.options)
        assert part["solution"]["text"] in options
        assert set(part["answerTexts"]) <= set(part["players"])
        assert all(text in options for text in part["answerTexts"].values())
    texts = {p: t for part in game.tv_view()["reveal"]["parts"] for p, t in part["answerTexts"].items()}
    assert set(texts) == {a, b}


def test_presenter_fills_the_specialist_wait_once(registry: TypeRegistry, clock: Clock) -> None:
    """While the specialists answer, Alicia says one ``especialista.espera`` line, only once."""
    game, ids = pgame(registry, players=4)
    a, b, c, d = ids
    game.presenter = Presenter(parse_lines({"especialista": {"espera": {"t1": "Qué silencio."}}})[0], rng=Random(0))
    to_choosing(game, clock, {
        a: {"star": "c0", "worst": "c1", "specialist": "s0"},
        b: {"star": "c0", "worst": "c1", "specialist": "s0"},
        c: {"star": "c0", "worst": "c1", "specialist": "s1"},
        d: {"star": "c0", "worst": "c1"},
    })
    game._ask(E.SPECIALIST_ID, clock())
    game.current.deadline = game.current.open_at + 30
    game.tick(clock(E.SPECIALIST_INTRO + 1))
    assert game.phase == E.ANSWERING and not game.current.chatted
    game.tick(clock(E.SPECIALIST_CHATTER_AFTER))
    assert game.current.chatted
    assert game.host_line["lines"][-1]["cue"] == "especialista.espera"
    seq = game.host_seq
    game.tick(clock(3))
    assert game.host_seq == seq


def test_no_specialist_wait_line_when_time_is_short(registry: TypeRegistry, clock: Clock) -> None:
    game, ids = specialist_round(registry, clock)  # deadline only a few seconds away
    game.presenter = Presenter(parse_lines({"especialista": {"espera": {"t1": "Qué silencio."}}})[0], rng=Random(0))
    game.tick(clock(1))
    assert all(line["cue"] != "especialista.espera" for line in (game.host_line or {}).get("lines", []))
