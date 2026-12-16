"""Choose a point in an image, using normalized coordinates."""

from math import hypot, isfinite
from pathlib import Path
from runpy import run_path

from familygame.questions.base import AnswerError, Evaluation, QuestionType

image = run_path(str(Path(__file__).resolve().parents[1] / "_media/resources.py"))["image"]


class PointQuestion(QuestionType):
    type_id = "senala"
    display_name = "Señala en la imagen"
    standalone = True  # the phone shows the whole question
    tiebreak_priority = 1
    rules = ("Localiza el objetivo en la imagen.", "Toca la imagen y confirma tu punto.")

    def parse(self, fields):
        self.scene = image(fields, self.type_id)
        self.target = {axis: fields.number(axis, minimum=0, maximum=1) for axis in ("x", "y")}
        self.radius = fields.number("radio", .08, .01, .5)

    def public_data(self, state):
        return {"scene": self.scene}

    def normalize_answer(self, raw, state):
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
        distance = hypot(answer["x"] - self.target["x"], answer["y"] - self.target["y"])
        return Evaluation(distance <= self.radius, max(0, 1 - distance / hypot(1, 1)))

    def solution_data(self, state):
        return {"target": self.target, "radius": self.radius}
