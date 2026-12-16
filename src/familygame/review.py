"""Local quarantine shared by the game and the question editor."""

from contextlib import contextmanager, closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from familygame.categories import Category, CategoryLibrary
    from familygame.questions.base import QuestionType


class ReviewBank:
    def __init__(self, root: Path, data_dir: Path | None = None):
        self.questions = root / "preguntas"
        self.path = (data_dir if data_dir is not None else root / "data") / "revision.sqlite3"

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""
                CREATE TABLE IF NOT EXISTS reviews (
                    key TEXT PRIMARY KEY, category TEXT NOT NULL, file TEXT NOT NULL,
                    type TEXT NOT NULL, prompt TEXT NOT NULL, raw TEXT NOT NULL, original TEXT NOT NULL,
                    sources TEXT NOT NULL, reason TEXT NOT NULL, date TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                )
            """)
            yield db

    def reject(self, category: "Category", question: "QuestionType", reason: str) -> bool:
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 250:
            raise ValueError("Indica un motivo de hasta 250 caracteres")
        try:
            source = category.source.relative_to(self.questions).as_posix()
        except ValueError:
            source = category.source.name
        with self.connect() as db:
            raw = json.dumps(question.raw, ensure_ascii=False, default=str)
            return bool(db.execute("""
                INSERT INTO reviews (key, category, file, type, prompt, raw, original, sources, reason, date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET raw=excluded.raw, prompt=excluded.prompt,
                    reason=excluded.reason, date=excluded.date, status='pending'
                WHERE reviews.status='corrected'
            """,
                  (question.key, category.name, source, question.type_id, question.prompt,
                  raw, raw, json.dumps(question.source_keys),
                  reason.strip(), datetime.now().astimezone().isoformat(timespec="seconds"))).rowcount)

    def apply(self, library: "CategoryLibrary") -> "CategoryLibrary":
        if not self.path.exists():
            return library
        with self.connect() as db:
            records = list(db.execute("SELECT key, status, raw FROM reviews"))
        blocked = {r["key"] for r in records if r["status"] != "corrected"}
        corrected = {r["key"]: r["raw"] for r in records if r["status"] == "corrected"}
        for cat in library.categories.values():
            cat.questions[:] = [
                self._corrected(q, corrected[q.key]) if q.key in corrected else q
                for q in cat.questions if q.key not in blocked and blocked.isdisjoint(q.source_keys)
            ]
            cat.unavailable[:] = [(q, why) for q, why in cat.unavailable if q.key not in blocked]
            cat.variant_count = sum(bool(q.source_keys) for q in cat.questions)
        return library

    @staticmethod
    def _corrected(question: "QuestionType", raw: str) -> "QuestionType":
        replacement = type(question)(json.loads(raw), question.key)
        replacement.source_keys = question.source_keys
        if replacement.prompt == question.prompt:
            replacement.reading_key = question.reading_key
        else:
            from familygame.categories import question_key
            replacement.reading_key = question_key(question.key.partition(":")[0], replacement.prompt)
        return replacement
