"""Write a fake answer, then look for the true one."""
from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.registry import normalize_key


class BluffQuestion(QuestionType):
    type_id = "mentiroso"
    display_name = "Mentiroso"
    collective = True
    multistage = True
    min_players = 3
    default_time = 30
    rules = ("Inventa una respuesta creíble y luego vota la verdadera.",
             "Puntúa si aciertas. Cada voto que reciba tu invención vale la mitad de un acierto.")

    def parse(self, fields):
        self.truth = fields.text("verdad", max_len=64)
        self.decoy = fields.text("alternativa", max_len=64)
        self.truth_aliases = {normalize_key(word.strip(" .!?¿¡")) for word in
                              [self.truth, *fields.text("equivalentes", "").split("|")]}

        if normalize_key(self.decoy.strip(" .!?¿¡")) in self.truth_aliases:
            raise QuestionFormatError("«alternativa» debe ser distinta de la verdad")

    def begin(self, state, players, rng):
        state["stage"] = "inventar"

    def public_data(self, state):
        return {"options": [text for text, _ in state.get("entries", [])]}

    def private_data(self, state, pid):
        return {"disabled": [i for i, (_, owners) in enumerate(state.get("entries", []))
                             if pid in owners]}

    def normalize_answer(self, raw, state):
        if state.get("stage") == "inventar":
            if not isinstance(raw, str) or not 1 <= len(raw.strip()) <= 64:
                raise AnswerError("escribe una respuesta de hasta 64 caracteres")
            return " ".join(raw.split())
        if type(raw) is not int or not 0 <= raw < len(state.get("entries", [])):
            raise AnswerError("elige una respuesta")
        return raw

    def normalize_player(self, raw, state, pid):
        answer = self.normalize_answer(raw, state)
        if state.get("stage") == "votar" and pid in state["entries"][answer][1]:
            raise AnswerError("elige una respuesta distinta de la tuya")
        return answer

    def advance(self, state, answers, rng):
        if state["stage"] != "inventar":
            return False
        lies = {}
        for pid, answer in answers.items():
            key = normalize_key(answer.strip(" .!?¿¡"))
            if not key or key in self.truth_aliases:
                continue
            lies.setdefault(key, (answer, []))[1].append(pid)
        entries = [(self.truth, []), *lies.values()]
        if len(lies) < 2 and normalize_key(self.decoy.strip(" .!?¿¡")) not in lies:
            entries.append((self.decoy, []))
        rng.shuffle(entries)
        state.update(stage="votar", entries=entries, truth=entries.index((self.truth, [])))
        return True

    def resolve(self, state, answers):
        results = {pid: self.evaluate(answer, state) for pid, answer in answers.items()}
        points = {pid: self.base_points for pid, result in results.items() if result.correct}
        for vote in answers.values():
            for owner in state["entries"][vote][1]:
                points[owner] = points.get(owner, 0) + self.base_points // 2
        state["points"] = points
        return results

    def evaluate(self, answer, state):
        correct = answer == state.get("truth")
        return Evaluation(correct, float(correct))

    def solution_data(self, state):
        right = state.get("truth")
        return {"right": [] if right is None else [right],
                "authors": [owners for _, owners in state.get("entries", [])],
                "summary": f"La respuesta verdadera es «{self.truth}»."}
