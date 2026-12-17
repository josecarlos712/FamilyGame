from collections import Counter
from pathlib import Path
from random import Random

import pytest

from familygame.categories import load_category_file
from familygame.editor.service import EditorPaths, EditorService
from familygame.questions.base import AnswerError, Environment
from familygame.questions.registry import load_question_types

ROOT = Path(__file__).resolve().parents[1]
PLAYERS = {"a": "Ana", "b": "Bruno", "c": "Carlos"}
TYPES = load_question_types(ROOT / "question_types")


def setup(kind, **fields):
    question = TYPES.get(kind)({"enunciado": "Enunciado de la prueba", **fields})
    rng = Random(4)
    state = question.prepare(rng)
    question.begin(state, PLAYERS, rng)
    return question, state, rng


def test_voting_resolves_unique_plurality_and_ties():
    question, state, _ = setup("votacion")
    assert [r.correct for r in question.resolve(state, {"a": 0, "b": 0, "c": 2}).values()] == [True, True, False]
    assert not any(r.correct for r in question.resolve(state, {"a": 0, "b": 1}).values())


def test_bluff_keeps_authors_private_and_scores_their_deception():
    question, state, rng = setup("mentiroso", verdad="Tres", alternativa="Cuatro", equivalentes="3")
    assert question.public_data(state)["options"] == []
    assert question.advance(state, {"a": "Dos", "b": "3"}, rng)
    options = question.public_data(state)["options"]
    assert sorted(options) == ["Cuatro", "Dos", "Tres"]
    with pytest.raises(AnswerError):
        question.normalize_player(options.index("Dos"), state, "a")
    votes = {"b": options.index("Dos"), "c": options.index("Tres")}
    assert not question.advance(state, votes, rng)
    results = question.resolve(state, votes)
    assert results["c"].correct and not results["b"].correct
    assert state["points"] == {"a": 50, "c": 100}


def test_connection_uses_distinct_roles_and_missing_choices():
    question, state, _ = setup("conexion", opciones=["A", "B", "C"])
    first, second = state["pair"]
    other = next(pid for pid in PLAYERS if pid not in state["pair"])
    assert question.private_data(state, other)["options"] == ["Coincidirán", "Elegirán distinto"]
    with pytest.raises(AnswerError):
        question.normalize_player(2, state, other)
    assert all(r.correct for r in question.resolve(state, {first: 2, second: 2, other: 0}).values())
    assert not question.resolve(state, {other: 1})[other].correct


def test_infiltrator_secret_and_vote():
    question, state, rng = setup("infiltrado", palabra="Columpio", variante="Tobogán")
    spy = state["spy"]
    others = [pid for pid in PLAYERS if pid != spy]
    assert "Columpio" not in repr(question.public_data(state))
    assert "Tobogán" not in repr(question.public_data(state))
    assert "Columpio" not in repr(question.private_data(state, spy))
    assert "Tobogán" in repr(question.private_data(state, spy))
    assert all("Columpio" in repr(question.private_data(state, pid)) for pid in others)
    assert question.advance(state, {}, rng)
    with pytest.raises(AnswerError):
        question.normalize_player(state["order"].index(spy), state, spy)
    votes = {pid: state["order"].index(spy) for pid in others}
    votes[spy] = state["order"].index(others[0])
    results = question.resolve(state, votes)
    assert not results[spy].correct
    assert all(results[pid].correct for pid in others)


def test_social_category_and_editor(tmp_path):
    category = load_category_file(ROOT / "preguntas" / "en_familia.toml", TYPES, Environment(), 0)
    assert not category.errors
    assert Counter(q.type_id for q in category.questions) == {
        "votacion": 13, "mentiroso": 13, "conexion": 13, "infiltrado": 13,
    }
    editor = EditorService(EditorPaths(tmp_path, ROOT / "question_types", tmp_path))
    for kind, block in {
        "votacion": "¿Quién volvería a subir a la noria?",
        "mentiroso": "¿Cuántos corazones tiene un pulpo?\nverdad: Tres\nalternativa: Cinco",
        "conexion": "Elegid una estación.\n- Verano\n- Otoño",
        "infiltrado": "Un plato popular.\npalabra: Croquetas\nvariante: Empanadillas",
    }.items():
        [item] = editor.review(block, kind)
        assert not item["errors"], item["errors"]
        assert not item["warnings"], item["warnings"]
