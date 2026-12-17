"""Specialist packs must work on the phone without the TV plugin."""
from familygame.categories import load_category_file, load_library
from familygame.editor.service import EditorPaths, EditorService


def test_specialist_categories_only_hold_phone_questions(root, registry, env):
    library = load_library(root / "preguntas", registry, env)
    specialists = [c for c in library.categories.values() if c.specialist]
    assert specialists
    for category in specialists:
        assert not category.errors and not category.unavailable, category.id
        assert all(q.standalone for q in category.questions), category.id
        assert len(category.questions) >= 100, category.id


def test_astronomy_pack_passes_editor_review(root, registry, env, tmp_path):
    category = load_category_file(root / "preguntas" / "especialista_astronomia.toml", registry, env)
    assert category.specialist
    assert len(category.questions) >= 12
    service = EditorService(EditorPaths(tmp_path, root / "question_types", tmp_path / "copias"))
    text = "\n\n".join(q.prompt + "\n" + "\n".join(("+ " if i == q.correct_index else "- ") + o for i, o in enumerate(q.options)) for q in category.questions if q.type_id == "test")
    assert all(item["ok"] for item in service.review(text, "test"))
