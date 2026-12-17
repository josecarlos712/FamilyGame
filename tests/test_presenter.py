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
from familygame.host.presenter import Presenter, is_real_audio, parse_lines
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


FAKE_MP3 = b"ID3" + bytes(1024)


def write_lines(folder: Path, body: str) -> None:
    (folder / "frases.toml").write_text(body, encoding="utf-8")


def test_lines_point_to_their_audio(tmp_path: Path) -> None:
    write_lines(tmp_path, '[x]\na1 = "hola"\na2 = { texto = "adiós", audio = "grabaciones/despedida.ogg" }\n')
    p = Presenter.load(tmp_path)
    audio = {line.id: line.audio for line in p.cues["x"]}
    assert audio == {"x.a1": "audio/otras/x/a1.mp3", "x.a2": "grabaciones/despedida.ogg"}
    assert p.audio == {} and p.pick("x")["audio"] is False  # only pointers so far


def test_only_real_recordings_count(tmp_path: Path) -> None:
    write_lines(tmp_path, '[x]\na1 = { texto = "uno", audio = "audio/x/a1.mp3" }\n'
                          'a2 = { texto = "dos", audio = "audio/x/a2.mp3" }\n'
                          'a3 = { texto = "tres", audio = "audio/x/a3.wav" }\n'
                          'a4 = { texto = "hola {nombre}", audio = "audio/x/a4.mp3" }\n')
    folder = tmp_path / "audio" / "x"
    folder.mkdir(parents=True)
    (folder / "a1.mp3").write_bytes(FAKE_MP3)
    (folder / "a2.mp3").write_text("pendiente de grabar con IndexTTS" * 40, encoding="utf-8")  # a placeholder
    (folder / "a3.wav").write_bytes(b"RIFF\0\0\0\0WAVE" + bytes(1024))
    (folder / "a4.mp3").write_bytes(FAKE_MP3)
    p = Presenter.load(tmp_path)
    assert set(p.audio) == {"x.a1", "x.a3", "x.a4"}
    assert is_real_audio(folder / "a1.mp3") and not is_real_audio(folder / "a2.mp3")
    assert not is_real_audio(folder / "nada.mp3") and not is_real_audio(folder)
    for _ in range(20):
        line = p.pick("x", nombre="Ana")
        assert line["audio"] is (line["id"] in ("x.a1", "x.a3"))  # a line with a name never uses audio


def test_tiny_file_is_not_audio(tmp_path: Path) -> None:
    (tmp_path / "a.mp3").write_bytes(b"ID3")
    assert not is_real_audio(tmp_path / "a.mp3")


def test_bad_audio_pointers_fall_back(tmp_path: Path) -> None:
    write_lines(tmp_path, '[x]\na1 = { texto = "uno", audio = "../fuera.mp3" }\n'
                          'a2 = { texto = "dos", audio = "C:/x.mp3" }\n'
                          'a3 = { texto = "tres", audio = "audio/x/a3.txt" }\n'
                          'a4 = { texto = "cuatro", voz = "rara" }\n')
    p = Presenter.load(tmp_path)
    assert [line.audio for line in p.cues["x"]] == [f"audio/otras/x/a{i}.mp3" for i in range(1, 5)]
    assert len(p.errors) == 4


def test_real_frases_file_has_one_audio_per_line(root: Path) -> None:
    p = Presenter.load(root / "presentadora" / "personalidades" / "tia-navidad", root / "presentadora")
    lines = [line for lines in p.cues.values() for line in lines]
    assert lines and len({line.audio for line in lines}) == len(lines)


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
    ("recuerdo", {"nombre", "otro", "categoria", "racha"}),
    ("partida.inicio", {"nombre"}),
    ("elegir", {"nombre", "categoria"}),
    ("especialista", {"nombre"}),
    ("turno", {"nombre", "otro"}),
    ("desempate.pregunta", {"categoria", "tipo"}),
    ("desempate", {"nombres"}),
    ("pregunta", {"categoria", "tipo", "nombre"}),
    ("revelar", {"nombre", "categoria"}),
    ("intermedio", {"nombre", "otro", "categoria", "racha", "ronda"}),
    ("final.ceremonia", set()),
    ("final.premio", {"nombre", "premio"}),
    ("final.ganador", {"nombre"}),
    ("final.empate", {"nombres"}),
]


@pytest.mark.parametrize("pid", ["tia-navidad", "travieso"])
def test_real_frases_file_is_valid(pid: str) -> None:
    root = Path(__file__).resolve().parent.parent / "presentadora"
    folder = root / "personalidades" / pid
    if not (folder / "frases.toml").is_file():
        pytest.skip(f"no hay frases de {pid}")
    p = Presenter.load(folder, root)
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


# ----- question readings (audio/preguntas/<categoria>/lecturas.toml) -----------------------

def test_readings_sync_keeps_edits_and_orphans(registry, tmp_path: Path) -> None:
    from test_engine import make_library

    from familygame.host.readings import load_readings, sync_readings

    library = make_library(registry)
    report = sync_readings(library, tmp_path)
    readings, errors = load_readings(tmp_path)
    assert not errors and readings and all(not r.real for r in readings.values())
    assert sum(r["added"] for r in report.values()) == len(readings)
    key, first = next(iter(readings.items()))
    cat, digest = key.split(":")
    file = tmp_path / "audio" / "preguntas" / cat / "lecturas.toml"
    file.write_text(file.read_text(encoding="utf-8").replace(first.text, "Texto retocado")
                    + 'viejo00000000 = { texto = "Pregunta borrada", audio = "viejo00000000.mp3" }\n',
                    encoding="utf-8")
    (file.parent / f"{digest}.mp3").write_bytes(FAKE_MP3)
    report = sync_readings(library, tmp_path)
    assert report[cat]["added"] == 0 and report[cat]["orphans"] == 1
    readings, _ = load_readings(tmp_path)
    assert readings[key].text == "Texto retocado" and readings[key].real
    assert f"{cat}:viejo00000000" in readings


def test_presenter_reads_questions_from_their_file(tmp_path: Path) -> None:
    write_lines(tmp_path, '[x]\na1 = "hola"\n')
    folder = tmp_path / "audio" / "preguntas" / "ciencia"
    folder.mkdir(parents=True)
    (folder / "lecturas.toml").write_text(
        'abc = { texto = "¿Qué es el H2O?", audio = "abc.mp3" }\n'
        'def = { texto = "¿Y esto?", audio = "def.mp3" }\n'
        'mal = { texto = "fuera", audio = "../../x.mp3" }\n', encoding="utf-8")
    (folder / "abc.mp3").write_bytes(FAKE_MP3)
    (folder / "def.mp3").write_bytes(b"")  # an empty file is only a pointer
    p = Presenter.load(tmp_path)
    assert p.reading("ciencia:abc") == {"id": "pregunta:ciencia:abc", "text": "¿Qué es el H2O?", "audio": True}
    assert p.reading("ciencia:def")["audio"] is False
    assert p.reading("ciencia:otra") is None and p.reading("ciencia:mal") is None
    assert p.audio["pregunta:ciencia:abc"] == (folder / "abc.mp3").resolve()
    assert any("mal" in e for e in p.errors)


def test_default_audio_folders_by_situation() -> None:
    from familygame.host.presenter import default_audio

    assert default_audio("partida.inicio", "a1") == "audio/inicio/a1.mp3"
    assert default_audio("turno", "a2") == "audio/turno/a2.mp3"
    assert default_audio("turno.ruleta", "a1") == "audio/turno/ruleta/a1.mp3"
    assert default_audio("revelar.solitario.bien", "a3") == "audio/solucion/solitario/bien/a3.mp3"
    assert default_audio("pregunta.tipo.test", "a1") == "audio/entradilla/tipo/test/a1.mp3"
    assert default_audio("rara.cosa", "a1") == "audio/otras/rara/cosa/a1.mp3"


def test_tv_view_carries_the_question_reading(registry) -> None:
    from familygame.host.readings import Reading

    game, (a, _) = new_game(registry, Presenter(parse_lines(LINES)[0], rng=Random(0)))
    keys = [q.key for cat in game.library.categories.values() for q in cat.questions]
    game.presenter.readings = {k: Reading(k, f"Lectura {k}", f"{k}.mp3", Path(f"{k}.mp3"), True) for k in keys}
    clock = Clock()
    game.start(a, clock())
    act(game, clock)
    assert game.phase in (E.BRIEFING, E.READING), game.phase
    key = game.current.question.key
    assert game.tv_view()["question"]["reading"] == {"id": f"pregunta:{key}", "text": f"Lectura {key}", "audio": True}
    assert "reading" not in game.phone_view(a)["question"]


def test_tv_view_carries_a_lead_in_with_a_pause(registry) -> None:
    lines = {**LINES, "pregunta": {**LINES["pregunta"], "muletilla": {"m1": "Vamos a ver…"}}}
    game, (a, _) = new_game(registry, Presenter(parse_lines(lines)[0], rng=Random(0)))
    clock = Clock()
    game.start(a, clock())
    act(game, clock)
    assert game.phase in (E.BRIEFING, E.READING), game.phase
    lead = game.tv_view()["question"]["lead"]
    assert lead["text"] == "Vamos a ver…" and lead["id"] == "pregunta.muletilla.m1" and lead["gap"] == E.LEAD_PAUSE_MS
    assert "lead" not in game.phone_view(a)["question"]


def test_real_category_intros_match_real_categories(registry, env, root: Path) -> None:
    from familygame.categories import load_library

    ids = set(load_library(root / "preguntas", registry, env).categories)
    cues = Presenter.load(root / "presentadora" / "personalidades" / "tia-navidad", root / "presentadora").cues
    named = {c.split(".", 2)[2] for c in cues if c.startswith("pregunta.categoria.")}
    assert named and named <= ids, named - ids
    assert len(cues.get("pregunta.muletilla", [])) >= 10
    assert all(line.fixed for line in cues["pregunta.muletilla"])


# ----- personalities ----------------------------------------------------------

def _personality(root: Path, pid: str, name: str | None = None, body: str = '[a]\nx = "uno"\n') -> None:
    folder = root / "personalidades" / pid
    folder.mkdir(parents=True)
    (folder / "frases.toml").write_text(body, encoding="utf-8")
    if name:
        (folder / "personalidad.toml").write_text(f'nombre = "{name}"\n', encoding="utf-8")


def test_personalities_discovery(tmp_path: Path) -> None:
    from familygame.host.presenter import personalities

    assert personalities(tmp_path) == {}
    _personality(tmp_path, "zeta", "Zeta")
    _personality(tmp_path, "tia-navidad", "Tía Navidad")
    _personality(tmp_path, "alfa")  # no personalidad.toml: the id is the name
    (tmp_path / "personalidades" / "vacia").mkdir()  # no frases.toml: ignored
    assert list(personalities(tmp_path).items()) == [
        ("tia-navidad", "Tía Navidad"), ("alfa", "alfa"), ("zeta", "Zeta")]


def test_set_settings_personality(registry: TypeRegistry) -> None:
    game, (a, b) = new_game(registry, Presenter())
    game.personalities = {"tia-navidad": "Tía Navidad", "travieso": "Travieso"}
    game.set_settings(a, {"personality": "travieso"})
    assert game.settings.personality == "travieso"
    assert game.tv_view()["settings"]["personality"] == "travieso"
    assert {"id": "travieso", "name": "Travieso"} in game.tv_view()["personalities"]
    for bad in ("nadie", 3, None):
        with pytest.raises(GameError, match="Personalidad no válida"):
            game.set_settings(a, {"personality": bad})
    game.start(a, Clock()())
    with pytest.raises(GameError):
        game.set_settings(a, {"personality": "tia-navidad"})


def test_load_reads_readings_from_shared_root(tmp_path: Path) -> None:
    _personality(tmp_path, "uno")
    cat = tmp_path / "audio" / "preguntas" / "cine"
    cat.mkdir(parents=True)
    (cat / "lecturas.toml").write_text('[q1]\ntexto = "Hola"\n', encoding="utf-8")
    own = Presenter.load(tmp_path / "personalidades" / "uno")
    shared = Presenter.load(tmp_path / "personalidades" / "uno", tmp_path)
    assert not own.readings and shared.readings
    assert shared.splice is not None and shared.splice.values_root == tmp_path


def test_real_personalities_share_lines_and_cover_every_cue() -> None:
    import tomllib

    from familygame.host.presenter import personalities

    root = Path(__file__).resolve().parent.parent / "presentadora"
    texts: dict[str, dict[str, str]] = {}
    for pid in personalities(root):
        p = Presenter.load(root / "personalidades" / pid, root)
        texts[pid] = {line.id: line.text for lines in p.cues.values() for line in lines}
        assert tomllib.loads((root / "personalidades" / pid / "personalidad.toml").read_text(encoding="utf-8"))["nombre"]
    ids = list(texts)
    assert "tia-navidad" in ids
    for i, one in enumerate(ids):
        for other in ids[i + 1:]:
            for lid in texts[one].keys() & texts[other].keys():
                assert texts[one][lid] == texts[other][lid], f"{lid}: distinto texto en {one} y {other}"
    cues = {pid: {lid.rsplit(".", 1)[0] for lid in t} for pid, t in texts.items()}
    for pid in ids:
        assert cues["tia-navidad"] <= cues[pid], f"{pid} sin señales: {cues['tia-navidad'] - cues[pid]}"
