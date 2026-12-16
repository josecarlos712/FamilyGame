from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.registry import normalize_key


class Clasifica(QuestionType):
    type_id = "clasifica"
    display_name = "Clasifica"
    standalone = True  # the phone shows the whole question
    default_time = 38
    rules = ("Coloca cada tarjeta en uno de los dos grupos.", "Desliza la tarjeta o toca un grupo. Envía al terminar.")

    def parse(self, fields):
        self.groups = [fields.text(key, max_len=45) for key in ("izquierda", "derecha")]
        if normalize_key(self.groups[0]) == normalize_key(self.groups[1]):
            raise QuestionFormatError("los nombres de grupo deben ser distintos")
        self.cards = []
        for side, key in enumerate(("grupo_izquierda", "grupo_derecha")):
            group = fields.get(key)
            if not isinstance(group, list) or not 1 <= len(group) <= 4:
                raise QuestionFormatError(f"«{key}» necesita entre 1 y 4 textos")
            if any(not isinstance(item, str) or not 1 <= len(item.strip()) <= 65 for item in group):
                raise QuestionFormatError(f"«{key}» contiene un texto vacío o demasiado largo")
            self.cards.extend((item.strip(), side) for item in group)
        if not 4 <= len(self.cards) <= 7:
            raise QuestionFormatError("hacen falta entre 4 y 7 tarjetas en total")
        if len({normalize_key(text) for text, _ in self.cards}) != len(self.cards):
            raise QuestionFormatError("las tarjetas deben ser distintas")

    def prepare(self, rng):
        return {"order": rng.sample(range(len(self.cards)), len(self.cards))}

    def public_data(self, state):
        return {"groups": self.groups, "cards": [self.cards[i][0] for i in state["order"]]}

    def normalize_answer(self, raw, state):
        if (
            not isinstance(raw, list) or len(raw) != len(self.cards)
            or any(type(side) is not int or side not in (0, 1) for side in raw)
        ):
            raise AnswerError("clasifica todas las tarjetas")
        return raw

    def evaluate(self, answer, state):
        hits = sum(side == self.cards[i][1] for side, i in zip(answer, state["order"]))
        total = len(self.cards)
        return Evaluation(hits == total, hits / total, f"{hits} de {total} tarjetas")

    def solution_data(self, state):
        return {"groups": self.groups, "rows": [self.cards[i] for i in state["order"]]}
