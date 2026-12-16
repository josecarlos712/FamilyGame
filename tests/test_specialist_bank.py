"""Specialist packs must work on the phone without the TV plugin."""
import pytest
from familygame.categories import load_category_file
from familygame.editor.service import EditorPaths, EditorService

@pytest.mark.parametrize("stem", ["astronomia", "futbol", "cine"])
def test_specialist_pack(root, registry, env, tmp_path, stem):
    p = root / "preguntas" / f"especialista_{stem}.toml"
    category = load_category_file(p, registry, env)
    assert category.specialist
    assert not category.errors and not category.unavailable
    assert len(category.questions) >= 12
    assert all(q.standalone for q in category.questions)
    service = EditorService(EditorPaths(tmp_path, root / "question_types", tmp_path / "copias"))
    text = "\n\n".join(q.prompt + "\n" + "\n".join(("+ " if i == q.correct_index else "- ") + o for i, o in enumerate(q.options)) for q in category.questions)
    assert all(item["ok"] for item in service.review(text, "test"))
