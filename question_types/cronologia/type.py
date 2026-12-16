from itertools import combinations

from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.registry import normalize_key


class Cronologia(QuestionType):
    type_id = "cronologia"
    aliases = ("cronología",)
    display_name = "Cronología"
    standalone = True  # the phone shows the whole question
    default_time = 32
    rules = ("Ordena los hechos del más antiguo al más reciente.", "Mueve las tarjetas con las flechas y confirma el orden.")

    def parse(self, fields):
        events = fields.get("eventos")
        if not isinstance(events, list) or not 3 <= len(events) <= 5:
            raise QuestionFormatError("«eventos» necesita entre 3 y 5 pares de año y texto")
        if any(
            not isinstance(row, list) or len(row) != 2
            or type(row[0]) is not int or not -9999 <= row[0] <= 9999 or row[0] == 0
            or not isinstance(row[1], str) or not 1 <= len(row[1].strip()) <= 80
            for row in events
        ):
            raise QuestionFormatError("cada evento necesita un año y un texto de hasta 80 caracteres")
        years = {year for year, _ in events}
        titles = {normalize_key(title) for _, title in events}
        if len(years) != len(events) or len(titles) != len(events):
            raise QuestionFormatError("los años y textos de «eventos» deben ser distintos")
        self.events = [(year, title.strip()) for year, title in events]

    def prepare(self, rng):
        order = rng.sample(range(len(self.events)), len(self.events))
        if all(self.events[a][0] < self.events[b][0] for a, b in zip(order, order[1:])):
            order[0], order[1] = order[1], order[0]
        return {"order": order}

    def public_data(self, state):
        return {"cards": [self.events[i][1] for i in state["order"]]}

    def normalize_answer(self, raw, state):
        expected = set(range(len(self.events)))
        if (
            not isinstance(raw, list) or len(raw) != len(expected)
            or any(type(i) is not int for i in raw) or set(raw) != expected
        ):
            raise AnswerError("ordena todas las tarjetas una sola vez")
        return raw

    def evaluate(self, answer, state):
        years = [self.events[state["order"][i]][0] for i in answer]
        comparisons = list(combinations(years, 2))
        ordered = sum(a < b for a, b in comparisons)
        return Evaluation(ordered == len(comparisons), ordered / len(comparisons),
                          f"{ordered} de {len(comparisons)} comparaciones en orden")

    def solution_data(self, state):
        return {"rows": sorted(self.events)}
