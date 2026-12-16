"""Presenter: line parsing and choice, director cues, engine hooks and the real phrase file."""

from __future__ import annotations

import re
from pathlib import Path
from random import Random

import pytest
from test_engine import C, ICON, Clock, act, make_library  # noqa: F401

from familygame.config import TimingConfig
from familygame.game import engine as E
from familygame.game.engine import Game, GameError
from familygame.host.director import Outcome, Standing, interlude_cues, reveal_cues
from familygame.host.presenter import Presenter, parse_lines
from familygame.questions.registry import TypeRegistry


# ----- parse_lines ------------------------------------------------------------

def test_parse_nested_ids_and_fields() -> None:
    cues, errors = parse_lines({"turno": {"ruleta": {"a1": "Hola {nombre}", "a2": "Gira"}}, "x": {"b": "  a   b "}})
    assert errors == []
    assert [line.id for line in cues["turno.ruleta"]] == ["turno.ruleta.a1", "turno.ruleta.a2"]
    assert cues["turno.ruleta"][0].fields == {"nombre"} and not cues["turno.ruleta"][0].fixed
    assert cues["turno.ruleta"][1].fixed
    assert cues["x"][0].text == "a b"


def test_parse_reports_bad_braces_and_non_strings() -> None:
    cues, errors = parse_lines({"a": {"ok": "bien", "mal": "{nombre"}, "suelta": "texto", "n": {"k": 3}})
    assert [line.id for line in cues["a"]] == ["a.ok"]
    assert len(errors) == 3
    assert any(e.startswith("a.mal") for e in errors)
    assert any(e.startswith("suelta") for e in errors)
    assert any(e.startswith("n.k") for e in errors)


# ----- Presenter.pick ---------------------------------------------------------

def make(data: dict, audio: dict | None = None) -> Presenter:
    cues, errors = parse_lines(data)
    assert errors == []
    return Presenter(cues, audio=audio, rng=Random(1))


def test_pick_tries_cues_in_order_and_formats() -> None:
    p = make({"a": {"x": "A {nombre}"}, "b": {"y": "B"}})
    assert p.pick(["z", "a", "b"], nombre="Ana")["text"] == "A Ana"
    assert p.pick(["a", "b"])["cue"] == "b"  # no value: the first cue has nothing usable
    assert p.pick("nada") is None


def test_pick_treats_none_and_empty_as_missing() -> None:
    p = make({"a": {"x": "A {nombre}"}})
    assert p.pick("a", nombre=None) is None
    assert p.pick("a", nombre="") is None
    assert p.pick("a", nombre=0)["text"] == "A 0"


def test_pick_does_not_repeat_until_others_used() -> None:
    p = make({"a": {"x1": "uno", "x2": "dos", "x3": "tres"}})
    assert len({p.pick("a")["id"] for _ in range(3)}) == 3


def test_pick_audio_only_for_fixed_lines_with_a_file() -> None:
    p = make({"a": {"x": "fija"}, "b": {"y": "con {nombre}"}, "c": {"z": "sin audio"}},
             audio={"a.x": Path("a.x.mp3"), "b.y": Path("b.y.mp3")})
    assert p.pick("a")["audio"] is True
    assert p.pick("b", nombre="Ana")["audio"] is False
    assert p.pick("c")["audio"] is False


# ----- Presenter.load ---------------------------------------------------------

def test_load_missing_file(tmp_path: Path) -> None:
    p = Presenter.load(tmp_path)
    assert p.count() == 0 and p.pick("a") is None


def test_load_broken_toml(tmp_path: Path) -> None:
    (tmp_path / "frases.toml").write_text("[a\nx = ", encoding="utf-8")
    p = Presenter.load(tmp_path)
    assert p.count() == 0 and p.errors


def test_load_detects_audio(tmp_path: Path) -> None:
    (tmp_path / "frases.toml").write_text('[x]\na1 = "hola"\n', encoding="utf-8")
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "x.a1.mp3").write_bytes(b"")
    (tmp_path / "audio" / "notas.txt").write_bytes(b"")
    p = Presenter.load(tmp_path)
    assert p.count() == 1 and set(p.audio) == {"x.a1"}
    assert p.pick("x")["audio"] is True


# ----- director.reveal_cues ---------------------------------------------------

NAMES = {"a": "Ana", "b": "Biel", "c": "Cora"}
BEFORE = {"a": 1, "b": 2, "c": 3}


def outs(*flags: bool) -> list[Outcome]:
    return [Outcome(pid, ok, True, 2.0) for pid, ok in zip("abc", flags)]


def test_reveal_nobody_and_everybody() -> None:
    cues, _ = reveal_cues(outs(False, False, False), NAMES, BEFORE, "a", "Cine", Random(0))
    assert cues[0] == "revelar.nadie" and cues[-1] == "revelar.mixto"
    cues, _ = reveal_cues(outs(True, True, True), NAMES, BEFORE, "a", "Cine", Random(0))
    assert cues[0] == "revelar.todos" and cues[-1] == "revelar.mixto"


def test_reveal_leader_fails() -> None:
    firsts = set()
    for seed in range(10):
        cues, values = reveal_cues(outs(False, True, True), NAMES, BEFORE, None, "Cine", Random(seed))
        firsts.add(cues[0])
        assert cues[-1] == "revelar.mixto"
        if cues[0] == "revelar.lider_falla":
            assert values["nombre"] == "Ana"
    assert "revelar.lider_falla" in firsts


def test_reveal_single_player() -> None:
    cues, values = reveal_cues([Outcome("a", True, True)], NAMES, {"a": 1}, "a", "Cine", Random(0))
    assert cues == ["revelar.solitario.bien", "revelar.mixto"] and values["nombre"] == "Ana"
    cues, _ = reveal_cues([Outcome("a", False, True)], NAMES, {"a": 1}, "a", "Cine", Random(0))
    assert cues[0] == "revelar.solitario.mal"


# ----- director.interlude_cues ------------------------------------------------

def st(pid: str, name: str, points: int, rank: int, before: int, streak: int = 0) -> Standing:
    return Standing(pid, name, points, rank, before, streak)


def test_interlude_round_end_new_leader_streak() -> None:
    stands = [st("b", "Biel", 200, 1, 2), st("a", "Ana", 100, 2, 1)]
    seen_first = set()
    for seed in range(10):
        cues, values = interlude_cues(stands, 2, True, [], Random(seed))
        seen_first.add(cues[0])
        assert cues[-1] == "intermedio.cotilleo"
    assert seen_first <= {"intermedio.fin_ronda", "intermedio.lider_nuevo"}
    for seed in range(10):  # new leader is the only strong candidate, plus the gossip ones
        cues, values = interlude_cues(stands, 2, False, [], Random(seed))
        if cues[0] == "intermedio.lider_nuevo":
            assert values["nombre"] == "Biel" and values["otro"] == "Ana"
            break
    else:
        pytest.fail("lider_nuevo never chosen")
    hot = [st("a", "Ana", 300, 1, 1, streak=3), st("b", "Biel", 100, 2, 2)]
    results = [interlude_cues(hot, 1, False, [], Random(seed)) for seed in range(20)]
    rachas = [values for cues, values in results if cues[0] == "intermedio.racha"]
    assert rachas and all(v["racha"] == 3 and v["nombre"] == "Ana" for v in rachas)
    cues, values = interlude_cues([], 1, False, [], Random(0))
    assert cues == ["intermedio.cotilleo"]


# ----- engine integration -----------------------------------------------------

LINES = {
    "partida": {"inicio": {"a1": "Empezamos, {nombre}"}},
    "turno": {"a1": "Turno de {nombre}"},
    "pregunta": {"a1": "A ver esta"},
    "revelar": {"mixto": {"a1": "Pues eso"}, "nadie": {"a1": "Nadie"}, "todos": {"a1": "Todos"}},
    "intermedio": {"cotilleo": {"a1": "Cotilleo"}},
}


def new_game(registry: TypeRegistry, presenter: Presenter | None) -> tuple[Game, list[str]]:
    game = Game(make_library(registry), timing=TimingConfig(), rng=Random(1), icons={"gato"}, presenter=presenter)
    game.settings.family = False
    ids = [game.join(f"Jugador {i}", C[i], ICON, 0).id for i in range(2)]
    game.settings.mechanics = ["eleccion"]
    return game, ids


def seq(game: Game) -> int:
    return game.tv_view()["host"]["seq"]


def test_engine_host_lines_follow_phases(registry: TypeRegistry) -> None:
    game, (a, b) = new_game(registry, Presenter(parse_lines(LINES)[0], rng=Random(0)))
    clock = Clock()
    assert game.tv_view()["host"] is None
    game.start(a, clock())
    host = game.tv_view()["host"]
    assert host["lines"] and host["lines"][0]["text"].startswith("Empezamos")
    seqs = [host["seq"]]
    act(game, clock)
    assert game.phase in (E.BRIEFING, E.READING, E.ANSWERING)
    seqs.append(seq(game))
    while game.phase != E.ANSWERING:  # the spoken intro lengthens the reading
        game.tick(clock(1))
    game.submit_answer(a, 0, clock(1))
    game.submit_answer(b, 1, clock(1))
    game.tick(clock())
    assert game.phase == E.REVEAL
    seqs.append(seq(game))
    assert game.tv_view()["host"]["lines"]
    game.tick(clock(game.timing.reveal))
    assert game.phase == E.INTERLUDE
    seqs.append(seq(game))
    assert game.tv_view()["host"]["lines"][0]["text"] == "Cotilleo"
    assert seqs == sorted(set(seqs)) and len(seqs) == 4


def test_engine_empty_presenter_stays_silent(registry: TypeRegistry) -> None:
    game, (a, b) = new_game(registry, Presenter())
    clock = Clock()
    game.start(a, clock())
    assert game.tv_view()["host"] is None
    act(game, clock)
    game.tick(clock())
    game.submit_answer(a, 0, clock(1))
    game.submit_answer(b, 0, clock(1))
    game.tick(clock())
    assert game.phase == E.REVEAL and game.tv_view()["host"] is None
    game.tick(clock(game.timing.reveal))
    assert game.phase == E.INTERLUDE and game.tv_view()["host"] is None


def test_presenter_settings_toggle_during_match(registry: TypeRegistry) -> None:
    game, (a, _) = new_game(registry, Presenter(parse_lines(LINES)[0], rng=Random(0)))
    game.start(a, Clock()())
    game.set_settings(a, {"presenter": False, "presenterVoice": False})
    assert game.settings.presenter is False and game.settings.presenter_voice is False
    game.set_settings(a, {"presenter": True})
    assert game.settings.presenter is True
    for key in ("presenter", "presenterVoice"):
        with pytest.raises(GameError):
            game.set_settings(a, {key: "si"})


# ----- the real phrase file ---------------------------------------------------

ALLOWED = [  # longest prefix first
    ("partida.inicio", {"nombre"}),
    ("elegir", {"nombre", "categoria"}),
    ("especialista", {"nombre"}),
    ("turno", {"nombre", "otro"}),
    ("desempate.pregunta", {"categoria", "tipo"}),
    ("desempate", {"nombres"}),
    ("pregunta", {"categoria", "tipo", "nombre"}),
    ("revelar", {"nombre", "categoria"}),
    ("intermedio", {"nombre", "otro", "categoria", "racha", "ronda"}),
    ("final.ganador", {"nombre"}),
    ("final.empate", {"nombres"}),
]


def test_real_frases_file_is_valid() -> None:
    folder = Path(__file__).resolve().parent.parent / "presentadora"
    if not (folder / "frases.toml").is_file():
        pytest.skip("no hay presentadora/frases.toml")
    p = Presenter.load(folder)
    assert p.errors == [] and p.count() > 0
    for cue, lines in p.cues.items():
        rule = next((fields for prefix, fields in ALLOWED
                     if cue == prefix or cue.startswith(prefix + ".")), None)
        assert rule is not None, f"señal desconocida: {cue}"
        for line in lines:
            assert line.fields <= rule, f"{line.id}: huecos no permitidos {set(line.fields) - rule}"


def test_tied_start_has_no_leader_or_last() -> None:
    """At the start everyone shares 1st place: no jab about a leader or the last one."""
    outcomes = [Outcome("a", False, True, 3.0), Outcome("b", True, True, 2.0), Outcome("c", True, True, 4.0)]
    names = {"a": "Ana", "b": "Luis", "c": "Eva"}
    for seed in range(30):
        cues, _ = reveal_cues(outcomes, names, {"a": 1, "b": 1, "c": 1}, None, "Cine", Random(seed))
        assert "revelar.lider_falla" not in cues and "revelar.ultimo_acierta" not in cues


def test_round_awards_skip_ties(registry) -> None:
    """A prize shared by several players is not given (nobody gets every award by join order)."""
    game = Game(make_library(registry), timing=TimingConfig(), rng=Random(1), icons={"gato"})
    a, b = (game.join(f"Jugador {i}", C[i], ICON, 0).id for i in range(2))
    game.round_stats = {
        a: {"hits": 2, "misses": 1, "points": 300, "fastest": 1},
        b: {"hits": 2, "misses": 1, "points": 200, "fastest": 0},
    }
    awards = {award["kind"]: award["player"] for award in game._round_awards()}
    assert awards == {"puntos": a, "rapido": a}
