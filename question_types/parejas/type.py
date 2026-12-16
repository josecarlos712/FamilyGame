from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.registry import normalize_key


class Parejas(QuestionType):
    type_id = "parejas"
    display_name = "Parejas"
    standalone = True  # the phone shows the whole question
    default_time = 32
    rules = ("Relaciona los elementos de las dos columnas.", "Toca un elemento de cada lado para unirlos. Envía al terminar.")

    def parse(self, fields):
        pairs = fields.get("parejas")
        if not isinstance(pairs, list) or not 3 <= len(pairs) <= 5:
            raise QuestionFormatError("«parejas» necesita entre 3 y 5 pares de textos")
        if any(
            not isinstance(pair, list) or len(pair) != 2
            or any(not isinstance(item, str) or not 1 <= len(item.strip()) <= 65 for item in pair)
            for pair in pairs
        ):
            raise QuestionFormatError("cada pareja debe tener dos textos de hasta 65 caracteres")
        self.pairs = [(left.strip(), right.strip()) for left, right in pairs]
        for column in zip(*self.pairs):
            if len({normalize_key(item) for item in column}) != len(self.pairs):
                raise QuestionFormatError("cada columna debe contener textos distintos")

    def prepare(self, rng):
        indexes = range(len(self.pairs))
        left = rng.sample(indexes, len(indexes))
        right = rng.sample(indexes, len(indexes))
        if left == right:
            right[0], right[1] = right[1], right[0]
        return {"left": left, "right": right}

    def public_data(self, state):
        return {
            "left": [self.pairs[i][0] for i in state["left"]],
            "right": [self.pairs[i][1] for i in state["right"]],
        }

    def normalize_answer(self, raw, state):
        expected = set(range(len(self.pairs)))
        if (
            not isinstance(raw, list) or len(raw) != len(expected)
            or any(type(i) is not int for i in raw) or set(raw) != expected
        ):
            raise AnswerError("forma todas las parejas sin repetir tarjetas")
        return raw

    def evaluate(self, answer, state):
        hits = sum(left == state["right"][right] for left, right in zip(state["left"], answer))
        total = len(self.pairs)
        return Evaluation(hits == total, hits / total, f"{hits} de {total} parejas")

    def solution_data(self, state):
        return {"rows": [self.pairs[i] for i in state["left"]]}
