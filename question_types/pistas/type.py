from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.registry import normalize_key


class Pistas(QuestionType):
    type_id = "pistas"
    display_name = "Pistas"
    default_time = 24
    rules = ("Las pistas aparecen una a una.", "Mira la tele y elige una respuesta.")

    def parse(self, fields):
        self.clues = self._texts(fields.get("pistas"), "pistas", 2, 4, 115)
        self.options = self._texts(fields.get("opciones"), "opciones", 3, 5, 65)
        correct = normalize_key(fields.text("correcta"))
        try:
            self.correct = [normalize_key(option) for option in self.options].index(correct)
        except ValueError as exc:
            raise QuestionFormatError("«correcta» debe coincidir con una opción") from exc

    @staticmethod
    def _texts(raw, field, minimum, maximum, max_length):
        if not isinstance(raw, list) or not minimum <= len(raw) <= maximum:
            raise QuestionFormatError(f"«{field}» necesita entre {minimum} y {maximum} textos")
        if any(not isinstance(item, str) or not 1 <= len(item.strip()) <= max_length for item in raw):
            raise QuestionFormatError(f"«{field}» contiene un texto vacío o demasiado largo")
        values = [item.strip() for item in raw]
        if len({normalize_key(item) for item in values}) != len(values):
            raise QuestionFormatError(f"«{field}» contiene textos repetidos")
        return values

    def prepare(self, rng):
        return {"order": rng.sample(range(len(self.options)), len(self.options))}

    def public_data(self, state):
        return {"options": [self.options[i] for i in state["order"]]}

    def tv_data(self, state):
        return {"clues": self.clues}

    def normalize_answer(self, raw, state):
        if type(raw) is not int or not 0 <= raw < len(self.options):
            raise AnswerError("elige una respuesta")
        return raw

    def evaluate(self, answer, state):
        correct = state["order"][answer] == self.correct
        return Evaluation(correct, float(correct))

    def solution_data(self, state):
        return {"index": state["order"].index(self.correct), "text": self.options[self.correct], "clues": self.clues}
