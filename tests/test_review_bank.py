import tomllib

import pytest
from starlette.testclient import TestClient

from familygame.categories import CategoryLibrary, load_category_file
from familygame.editor.reviews import ReviewEditor
from familygame.editor.app import create_editor_app
from familygame.editor.service import EditorError, EditorPaths, EditorService, REVIEW_ENV
from familygame.review import ReviewBank


@pytest.fixture
def queue(tmp_path, root, registry):
    folder = tmp_path / "preguntas"
    folder.mkdir()
    path = folder / "ciencia.toml"
    path.write_text('''
[categoria]
nombre = "Ciencia"

[[pregunta]]
enunciado = "¿El agua hierve a 100 grados al nivel del mar?"
opciones = ["Sí", "No"]
correcta = "Sí"

# Comentario de la pregunta siguiente.
[[pregunta]]
enunciado = "¿Qué planeta tiene anillos?"
opciones = ["Saturno", "Mercurio"]
correcta = "Saturno"
''', encoding="utf-8")
    cat = load_category_file(path, registry, REVIEW_ENV)
    service = EditorService(EditorPaths(folder, root / "question_types", tmp_path / "data/editor_copias"))
    bank = ReviewBank(tmp_path)
    return bank, ReviewEditor(service, bank), cat, path


def test_original_is_quarantined_and_can_be_edited_and_deleted(queue):
    bank, editor, cat, path = queue
    original, untouched = cat.questions
    assert bank.reject(cat, original, "Falta indicar la escala")
    assert not bank.reject(cat, original, "Repetida")
    assert bank.apply(CategoryLibrary({cat.id: cat})).categories[cat.id].questions == [untouched]
    saved = editor.pending()[0]
    assert saved["reason"] == "Falta indicar la escala"
    with pytest.raises(EditorError):
        editor.resolve(original.key, "edit", "[[pregunta]]")
    editor.resolve(original.key, "edit", saved["text"].replace("grados", "grados Celsius"))
    assert not editor.pending()
    assert "Comentario de la pregunta siguiente." in path.read_text(encoding="utf-8")
    assert "grados Celsius" in tomllib.loads(path.read_text(encoding="utf-8"))["pregunta"][0]["enunciado"]
    fresh = editor.service._load(path)
    fixed = fresh.questions[0]
    bank.reject(fresh, fixed, "Eliminar")
    editor.resolve(fixed.key, "delete")
    assert len(editor.service._load(path).questions) == 1
    assert len(list(editor.service.paths.backups.glob("*.toml"))) == 2


def test_rejected_variant_leaves_original_available_and_can_be_corrected(queue):
    bank, editor, cat, _ = queue
    original = cat.questions[0]
    variant = type(original)(original.raw, "ciencia:variante")
    variant.source_keys = (original.key,)
    cat.questions.append(variant)
    bank.reject(cat, variant, "Opción errónea")
    assert original in bank.apply(CategoryLibrary({cat.id: cat})).categories[cat.id].questions
    assert variant not in cat.questions
    item = editor.pending()[0]
    assert item["variant"]
    editor.resolve(variant.key, "edit", item["text"].replace("100", "cien"))
    cat.questions.append(variant)
    bank.apply(CategoryLibrary({cat.id: cat}))
    fixed = cat.questions[-1]
    assert fixed.source_keys == (original.key,)
    assert fixed.key == variant.key and "cien" in fixed.prompt
    bank.reject(cat, fixed, "Retirar")
    editor.resolve(fixed.key, "delete")
    bank.apply(CategoryLibrary({cat.id: cat}))
    assert cat.questions[-1].key != fixed.key
    assert not editor.pending()


def test_original_rejection_blocks_adaptations_and_restore_unblocks(queue):
    bank, editor, cat, _ = queue
    original = cat.questions[0]
    variant = type(original)(original.raw, "ciencia:variante")
    variant.source_keys = (original.key,)
    cat.questions.append(variant)
    bank.reject(cat, original, "Revisar")
    bank.apply(CategoryLibrary({cat.id: cat}))
    assert original not in cat.questions and variant not in cat.questions
    editor.resolve(original.key, "restore")
    cat.questions.extend([original, variant])
    bank.apply(CategoryLibrary({cat.id: cat}))
    assert original in cat.questions and variant in cat.questions


def test_editor_http_requires_explicit_deletion_confirmation(queue, root):
    bank, editor, cat, path = queue
    q = cat.questions[0]
    bank.reject(cat, q, "Motivo de prueba")
    client = TestClient(create_editor_app(root, editor.service.paths))
    url = "/api/banco-revision"
    response = client.get(url)
    assert response.status_code == 200 and response.json()["items"][0]["key"] == q.key
    request = {"key": q.key, "action": "delete"}
    assert client.post(url, json=request).status_code == 400
    assert "agua hierve" in path.read_text(encoding="utf-8")
    assert client.post(url, json={**request, "confirm": True}).status_code == 200
    assert client.get(url).json() == {"items": []}
