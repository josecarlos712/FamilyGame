from collections import Counter
from random import Random

import pytest

from familygame.categories import load_category_file
from familygame.editor.service import EditorPaths, EditorService
from familygame.questions.base import AnswerError, QuestionFormatError


MEDIA_TYPES = {"memoria", "oculta", "senala", "audio"}


def test_local_media_category(registry, root, env):
    category = load_category_file(root / "preguntas/observacion.toml", registry, env)
    assert not category.errors and not category.unavailable
    assert category.summary()["count"] == 28
    assert Counter(question.type_id for question in category.questions) == dict.fromkeys(MEDIA_TYPES, 7)
    assert all(not question.requires_internet for question in category.questions)


def test_media_editor_examples(root):
    editor = EditorService(EditorPaths.from_root(root))
    for info in editor.types():
        if info["id"] in MEDIA_TYPES:
            items = editor.review(info["example"], info["id"])
            assert items and items[0]["ok"], items


def test_tv_clues_and_solutions_stay_off_phones(registry):
    from random import Random

    cases = (
        ("memoria", {"recurso": "mesa-1.png", "detalle": "¿Qué color?"}, {"scene", "question"}),
        ("oculta", {"recurso": "bandera-1.png"}, {"scene"}),
        ("audio", {"sonido": "reloj"}, {"sound"}),
    )
    for kind, fields, private_fields in cases:
        question = registry.get(kind)(
            {"enunciado": "Mira la tele", "opciones": ["A", "B"], "correcta": "A", **fields}, kind
        )
        state = question.prepare(Random(4))
        data = question.public_data(state)
        assert private_fields.isdisjoint(data)
        assert private_fields <= question.tv_data(state).keys()
        assert "index" not in data
        shown = question.solution_data(state)["index"]
        assert question.evaluate(question.normalize_answer(shown, state), state).correct


def test_point_boundary_and_validation(registry):
    question_type = registry.get("senala")
    fields = {"enunciado": "Marca el círculo", "recurso": "formas-1.png", "x": .25, "y": .36}
    question = question_type(fields, "circle")
    center = question.evaluate(question.normalize_answer({"x": .25, "y": .36}, {}), {})
    edge = question.evaluate(question.normalize_answer({"x": .29, "y": .39}, {}), {})
    miss = question.evaluate(question.normalize_answer({"x": .80, "y": .75}, {}), {})
    assert center.correct and center.closeness == 1
    assert edge.correct and center.closeness > edge.closeness > miss.closeness
    assert not miss.correct
    for invalid in ({}, {"x": True, "y": 0}, {"x": float("nan"), "y": 0}, {"x": -1, "y": 0}):
        with pytest.raises(AnswerError):
            question.normalize_answer(invalid, {})
    with pytest.raises(QuestionFormatError, match="recurso"):
        question_type({**fields, "recurso": "../formas-1.png"}, "bad")
