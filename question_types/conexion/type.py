"""Two players aim to match, while everyone else predicts the result."""
from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.registry import normalize_key


class ConnectionQuestion(QuestionType):
    type_id = "conexion"
    display_name = "Conexión"
    collective = True
    min_players = 3
    rules = ("Puntúa si coincides con tu pareja o aciertas si la pareja coincidirá.",
             "Elige o predice en secreto según el papel que te haya tocado.")

    def parse(self, fields):
        options = fields.get("opciones")
        if not isinstance(options, list) or not 2 <= len(options) <= 6 or not all(
            isinstance(option, str) and 1 <= len(option.strip()) <= 80 for option in options
        ):
            raise QuestionFormatError("«opciones» debe tener entre 2 y 6 textos de hasta 80 caracteres")
        self.options = [option.strip() for option in options]
        if len({normalize_key(option) for option in self.options}) != len(self.options):
            raise QuestionFormatError("hay opciones repetidas")

    def begin(self, state, players, rng):
        pair = rng.sample(list(players), 2)
        state.update(stage="elegir", pair=pair, names=[players[pid] for pid in pair])

    def public_data(self, state):
        return {"options": self.options, "instruction": " y ".join(state.get("names", []))}

    def private_data(self, state, pid):
        if pid in state["pair"]:
            return {"instruction": "Elige la opción que crees que elegirá tu pareja."}
        return {"options": ["Coincidirán", "Elegirán distinto"],
                "instruction": "¿Crees que la pareja elegirá lo mismo?"}

    def normalize_answer(self, raw, state):
        if type(raw) is not int or not 0 <= raw < len(self.options):
            raise AnswerError("elige una opción válida")
        return raw

    def normalize_player(self, raw, state, pid):
        index = self.normalize_answer(raw, state)
        if pid not in state["pair"] and index > 1:
            raise AnswerError("elige una predicción válida")
        return index

    def advance(self, state, answers, rng):
        return False

    def resolve(self, state, answers):
        selected = [answers.get(pid) for pid in state["pair"]]
        state["selected"] = selected
        if None in selected:
            return {pid: Evaluation(False, detail="Falta una elección de la pareja.") for pid in answers}
        matched = selected[0] == selected[1]
        results = {}
        for pid, answer in answers.items():
            correct = matched if pid in state["pair"] else answer == int(not matched)
            results[pid] = Evaluation(correct, float(correct))
        return results

    def evaluate(self, answer, state):
        return Evaluation(False)

    def solution_data(self, state):
        selected = state.get("selected", [None, None])
        if None in selected:
            return {"summary": "Falta una elección de la pareja."}
        choices = [self.options[i] for i in selected]
        return {"summary": f"{state['names'][0]}: {choices[0]} · {state['names'][1]}: {choices[1]}",
                "right": sorted(set(selected))}
