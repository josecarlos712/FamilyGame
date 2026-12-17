from collections import Counter
from random import Random

import pytest

from familygame.categories import load_category_file
from familygame.editor.service import EditorPaths, EditorService
from familygame.questions.base import AnswerError, QuestionFormatError


def make(registry, type_id, **fields):
    return registry.get(type_id)({"enunciado": "Prueba", **fields}, "prueba:1")


def test_pistas_reserva_las_pistas_para_la_tele(registry):
    question = make(registry, "pistas", pistas=["Pista A", "Pista B"],
                    opciones=["Sí", "No", "Quizá"], correcta="SI")
    state = question.prepare(Random(4))
    data = question.public_data(state)
    assert set(data) == {"options"}
    assert question.tv_data(state) == {"clues": ["Pista A", "Pista B"]}
    index = data["options"].index("Sí")
    assert question.evaluate(question.normalize_answer(index, state), state).correct
    assert question.solution_data(state)["index"] == index
    with pytest.raises(AnswerError):
        question.normalize_answer(True, state)


def test_cronologia_rechaza_empates_y_puntua_comparaciones(registry):
    with pytest.raises(QuestionFormatError):
        make(registry, "cronologia", eventos=[[1990, "A"], [1990, "B"], [1980, "C"]])
    question = make(registry, "cronologia", eventos=[[2000, "A"], [1980, "B"], [1990, "C"]])
    for seed in range(10):
        state = question.prepare(Random(seed))
        cards = question.public_data(state)["cards"]
        correct = [cards.index(text) for text in "BCA"]
        assert correct != [0, 1, 2]
        assert question.evaluate(question.normalize_answer(correct, state), state).correct
        partial = [cards.index(text) for text in "BAC"]
        assert question.evaluate(partial, state).closeness == pytest.approx(2 / 3)
        assert not question.evaluate(partial, state).correct
        assert question.solution_data(state)["rows"] == [(1980, "B"), (1990, "C"), (2000, "A")]
        with pytest.raises(AnswerError):
            question.normalize_answer([0, 0, 1], state)


def test_parejas_baraja_las_columnas_y_valida_correspondencias(registry):
    question = make(registry, "parejas", parejas=[["A", "1"], ["B", "2"], ["C", "3"]])
    state = question.prepare(Random(8))
    data = question.public_data(state)
    assert set(data) == {"left", "right"}
    right_for = {"A": "1", "B": "2", "C": "3"}
    answer = [data["right"].index(right_for[left]) for left in data["left"]]
    assert answer != [0, 1, 2]
    assert question.evaluate(question.normalize_answer(answer, state), state).correct
    answer[0], answer[1] = answer[1], answer[0]
    assert question.evaluate(answer, state).closeness == pytest.approx(1 / 3)
    with pytest.raises(AnswerError):
        question.normalize_answer([0, False, 2], state)


def test_clasifica_rechaza_tarjetas_ambiguas_y_respuestas_incompletas(registry):
    with pytest.raises(QuestionFormatError):
        make(registry, "clasifica", izquierda="A", derecha="B",
             grupo_izquierda=["café", "té"], grupo_derecha=["cafe", "agua"])
    question = make(registry, "clasifica", izquierda="A", derecha="B",
                    grupo_izquierda=["x", "y"], grupo_derecha=["z", "w"])
    state = question.prepare(Random(1))
    data = question.public_data(state)
    assert set(data) == {"cards", "groups"}
    answer = [int(card in {"z", "w"}) for card in data["cards"]]
    with pytest.raises(AnswerError):
        question.normalize_answer(answer[:-1], state)
    assert question.evaluate(question.normalize_answer(answer, state), state).correct
    answer[-1] ^= 1
    assert question.evaluate(answer, state).closeness == 0.75
    assert not question.evaluate(answer, state).correct


@pytest.mark.parametrize("type_id", ["pistas", "cronologia", "parejas", "clasifica"])
def test_formatos_saber_en_el_editor(root, type_id):
    editor = EditorService(EditorPaths.from_root(root))
    fmt = editor.formats.by_type[type_id]
    assert fmt.custom
    items = editor.review(fmt.example, type_id)
    assert len(items) == 1
    assert items[0]["ok"], items[0]


def test_banco_desafios(root, registry, env):
    category = load_category_file(root / "preguntas" / "desafios.toml", registry, env, 0)
    assert not category.errors
    counts = Counter(question.type_id for question in category.questions)
    assert set(counts) == {"pistas", "cronologia", "parejas", "clasifica"}
    assert min(counts.values()) >= 10
