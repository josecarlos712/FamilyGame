"""Resolve the local review queue through validated changes to category files."""

import json
import re
import tomllib
from pathlib import Path
from tempfile import NamedTemporaryFile

from familygame.categories import question_key, slugify
from familygame.editor import toml_out
from familygame.editor.service import EditorError, EditorService
from familygame.questions.base import QuestionFormatError
from familygame.questions.registry import normalize_key
from familygame.review import ReviewBank

QUESTION_HEADER = re.compile(r"(?m)^[ \t]*\[\[\s*pregunta\s*\]\][ \t]*(?:#.*)?$")


class ReviewEditor:
    def __init__(self, service: EditorService, bank: ReviewBank):
        self.service = service
        self.bank = bank

    def pending(self) -> list[dict]:
        if not self.bank.path.exists():
            return []
        with self.bank.connect() as db:
            rows = db.execute("SELECT * FROM reviews WHERE status='pending' ORDER BY date DESC, key")
            return [self._entry(dict(row)) for row in rows]

    def _entry(self, entry: dict) -> dict:
        entry.pop("original")
        raw = json.loads(entry.pop("raw"))
        entry["variant"] = bool(json.loads(entry.pop("sources")))
        entry["text"] = toml_out.question(raw)
        return entry

    def resolve(self, key: str, action: str, text: str = "") -> None:
        if action not in {"restore", "delete", "edit"}:
            raise EditorError("Acción desconocida")
        with self.bank.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            entry = db.execute("SELECT * FROM reviews WHERE key=? AND status='pending'", (key,)).fetchone()
            if entry is None:
                raise EditorError("Esta pregunta ya no está pendiente")
            variant = bool(json.loads(entry["sources"]))
            if variant and action == "restore":
                # Keep an earlier correction only if this question had been edited.
                if entry["raw"] == entry["original"]:
                    db.execute("DELETE FROM reviews WHERE key=?", (key,))
                else:
                    db.execute("UPDATE reviews SET status='corrected', reason='' WHERE key=?", (key,))
                return
            if variant and action == "edit":
                replaced = self._validated(text, entry["key"].partition(":")[0])
                cls = self.service.registry.get(replaced.get("tipo", "test"))
                if "id" in replaced:
                    raise EditorError("No añadas un id a la variante. Se conserva el vínculo con su origen.")
                if cls is None or cls.type_id != entry["type"]:
                    raise EditorError("Conserva la mecánica de la variante")
                db.execute("UPDATE reviews SET status='corrected', raw=?, reason='' WHERE key=?",
                           (json.dumps(replaced, ensure_ascii=False), key))
                return
            if action in {"edit", "delete"} and not variant:
                self._write(dict(entry), action, text)
            if variant:
                db.execute("UPDATE reviews SET status='discarded', raw='{}', original='{}', prompt='', reason='' WHERE key=?", (key,))
            else:
                db.execute("DELETE FROM reviews WHERE key=?", (key,))

    def _validated(self, text: str, category: str) -> dict:
        try:
            document = tomllib.loads(text)
            rows = document.get("pregunta")
            if set(document) != {"pregunta"} or not isinstance(rows, list) or len(rows) != 1:
                raise EditorError("Escribe un solo bloque [[pregunta]]")
            raw = rows[0]
            cls = self.service.registry.get(raw.get("tipo", "test"))
            if cls is None:
                raise EditorError("Mecánica desconocida")
            cls(raw, question_key(category, raw.get("enunciado", "")))
            toml_out.question(raw)
            return raw
        except (tomllib.TOMLDecodeError, QuestionFormatError, TypeError, AttributeError) as exc:
            raise EditorError(str(exc)) from exc

    def _write(self, entry: dict, action: str, text: str) -> None:
        path = self.service.resolve(entry["file"])
        current = path.read_text(encoding="utf-8-sig")
        before = tomllib.loads(current)
        originals = before.get("pregunta", [])
        replacement = self._validated(text, slugify(path.stem)) if action == "edit" else None
        positions = [i for i, raw in enumerate(originals) if
                     normalize_key(raw.get("enunciado", "")) == normalize_key(entry["prompt"])]
        if len(positions) != 1:
            raise EditorError("La pregunta de origen ha cambiado o está duplicada en la categoría")
        match = positions[0]
        if originals[match] != json.loads(entry["raw"]):
            raise EditorError("El original cambió desde el rechazo. Revisa la categoría antes de modificarlo.")
        if replacement and replacement.get("id") != originals[match].get("id"):
            raise EditorError("Conserva el identificador de la pregunta original")
        if replacement and before.get("categoria", {}).get("especialista"):
            cls = self.service.registry.get(replacement.get("tipo", "test"))
            if not cls.standalone:
                raise EditorError("La pregunta de especialista debe poder jugarse solo en el móvil")
        remaining = [raw for i, raw in enumerate(originals) if i != match]
        if replacement:
            prompt = normalize_key(replacement["enunciado"])
            if any(normalize_key(raw.get("enunciado", "")) == prompt for raw in remaining):
                raise EditorError("Ya hay una pregunta con ese enunciado en la categoría")

        headers = list(QUESTION_HEADER.finditer(current))
        if len(headers) != len(originals):
            raise EditorError("El formato de la categoría no permite editar el bloque con seguridad")
        start = headers[match].start()
        end = headers[match + 1].start() if match + 1 < len(headers) else len(current)
        segment = current[start:end]
        old_block = tomllib.loads(segment)
        if old_block != {"pregunta": [originals[match]]}:
            raise EditorError("El bloque de origen contiene otras tablas. Revísalo en el archivo")
        trailing = re.search(r"(?m)(?:^[ \t]*(?:#[^\n]*)?\n)+\Z", segment)
        suffix = trailing.group() if trailing else ""
        new_block = toml_out.question(replacement) if replacement else ""
        result = current[:start] + new_block + suffix + current[end:]
        expected = list(originals)
        expected[match:match + 1] = [replacement] if replacement else []

        after = tomllib.loads(result)
        if after.get("pregunta", []) != expected or (
            {k: v for k, v in after.items() if k != "pregunta"} !=
            {k: v for k, v in before.items() if k != "pregunta"}
        ):
            raise EditorError("La edición afectaría a otros bloques de la categoría")
        self.service._backup(path)
        with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False, suffix=".tmp") as tmp:
            tmp.write(result)
        staged = Path(tmp.name)
        try:
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
