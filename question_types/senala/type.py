"""Choose a point in an image, using normalized coordinates."""

from math import hypot, isfinite
from pathlib import Path
from runpy import run_path

from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.visual import word_locations

image = run_path(str(Path(__file__).resolve().parents[1] / "_media/resources.py"))["image"]


class PointQuestion(QuestionType):
    type_id = "senala"
    display_name = "Señala en la imagen"
    standalone = True  # the phone shows the whole question
    tiebreak_priority = 1
    rules = ("Localiza el objetivo en la imagen.", "Toca la imagen y confirma tu punto.")

    def parse(self, fields):
        self.word_search = fields.get("modo") == "sopa"
        if self.word_search:
            self.display_name = "Señala la palabra"
            self.rules = ("Busca la respuesta en la sopa de letras.", "Toca cualquier letra de la palabra correcta.")
            self.rows = fields.get("cuadricula")
            self.word = fields.text("palabra", max_len=8).upper()
            if (not isinstance(self.rows, list) or not 1 <= len(self.rows) <= 5
                    or not all(isinstance(row, str) and 1 <= len(row) <= 8 and row.isalpha()
                               for row in self.rows)
                    or len({len(row) for row in self.rows}) != 1
                    or not self.word.isalpha() or len(self.word) < 3):
                raise QuestionFormatError("«sopa» necesita una cuadrícula rectangular de letras y una palabra")
            matches = word_locations(self.rows, self.word)
            if len(matches) != 1:
                raise QuestionFormatError("la palabra de «sopa» debe aparecer una sola vez")
            self.cells = matches[0]
            return
        self.scene = image(fields, self.type_id)
        self.target = {axis: fields.number(axis, minimum=0, maximum=1) for axis in ("x", "y")}
        self.radius = fields.number("radio", .08, .01, .5)

    def public_data(self, state):
        if self.word_search:
            return {"rows": self.rows}
        return {"scene": self.scene}

    def normalize_answer(self, raw, state):
        if self.word_search:
            if type(raw) is not int or not 0 <= raw < len(self.rows) * len(self.rows[0]):
                raise AnswerError("toca una letra de la cuadrícula")
            return raw
        if not isinstance(raw, dict):
            raise AnswerError("toca un punto de la imagen")
        point = {}
        for axis in ("x", "y"):
            value = raw.get(axis)
            if type(value) not in (int, float) or not 0 <= value <= 1 or not isfinite(value):
                raise AnswerError("el punto está fuera de la imagen")
            point[axis] = float(value)
        return point

    def evaluate(self, answer, state):
        if self.word_search:
            correct = answer in self.cells
            return Evaluation(correct, float(correct))
        distance = hypot(answer["x"] - self.target["x"], answer["y"] - self.target["y"])
        return Evaluation(distance <= self.radius, max(0, 1 - distance / hypot(1, 1)))

    def solution_data(self, state):
        if self.word_search:
            return {"cells": self.cells, "text": self.word}
        return {"target": self.target, "radius": self.radius}
