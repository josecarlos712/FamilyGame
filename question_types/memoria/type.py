"""Recall a detail after the scene disappears."""

from pathlib import Path
from runpy import run_path

from familygame.questions.base import QuestionFormatError
from familygame.questions.visual import SYMBOLS

_root = Path(__file__).resolve().parents[1]
TestQuestion = run_path(str(_root / "test/type.py"))["TestQuestion"]
image = run_path(str(_root / "_media/resources.py"))["image"]


class MemoryQuestion(TestQuestion):
    type_id = "memoria"
    aliases = ()
    display_name = "Memoria visual"
    rules = ("Fíjate en la escena. Después aparecerá la pregunta.", "Mira la tele y espera a que se oculte la escena.")

    def parse(self, fields):
        super().parse(fields)
        self.cards = fields.get("modo") == "tarjetas"
        if self.cards and len(self.options) != len(SYMBOLS):
            raise QuestionFormatError("«tarjetas» necesita cuatro opciones")
        if self.cards:
            self.rules = ("Memoriza los símbolos de las tarjetas.", "Toca el símbolo de la respuesta correcta.")
        self.scene = None if self.cards else image(fields, self.type_id)
        self.question = fields.text("detalle")
        self.answer_delay = fields.number("observar", 6, 2, min(12, self.time_limit - 1))

    def public_data(self, state):
        if self.cards:
            return {"options": SYMBOLS, "duration": self.answer_delay, "question": self.question, "cards": True}
        return {**super().public_data(state), "duration": self.answer_delay}

    def tv_data(self, state):
        if self.cards:
            return {"cardTexts": super().public_data(state)["options"]}
        return {"scene": self.scene, "question": self.question}

    def solution_data(self, state):
        return {**super().solution_data(state), "question": self.question}
