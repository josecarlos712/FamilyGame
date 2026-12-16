"""Give spoken clues and vote for the participant who received a different word."""
from collections import Counter

from familygame.questions.base import AnswerError, Evaluation, QuestionFormatError, QuestionType
from familygame.questions.registry import normalize_key


class InfiltratorQuestion(QuestionType):
    type_id = "infiltrado"
    display_name = "El infiltrado"
    collective = True
    multistage = True
    min_players = 3
    default_time = 45
    quiet_music = True
    rules = ("Dad una pista por turno y votad a quien creáis que recibió una palabra distinta.",
             "Acierta el que descubre al infiltrado. Si escapa, puntúa el infiltrado si ha votado.")

    def parse(self, fields):
        self.word = fields.text("palabra", max_len=60)
        self.other_word = fields.text("variante", max_len=60)
        if normalize_key(self.word) == normalize_key(self.other_word):
            raise QuestionFormatError("«variante» debe ser distinta de «palabra»")

    def begin(self, state, players, rng):
        order = list(players)
        rng.shuffle(order)
        state.update(stage="pistas", order=order, names=[players[pid] for pid in order],
                     spy=rng.choice(order))

    def public_data(self, state):
        names = state.get("names", [])
        if state.get("stage") == "pistas":
            return {"instruction": "Orden de las pistas", "lines": names}
        return {"instruction": "¿Quién es el infiltrado?", "options": names}

    def private_data(self, state, pid):
        if state["stage"] == "pistas":
            word = self.other_word if pid == state["spy"] else self.word
            turn = state["order"].index(pid) + 1
            return {"instruction": f"Tu palabra es «{word}». Te toca en el turno {turn}.", "confirm": "Ya he dado mi pista"}
        return {"disabled": [state["order"].index(pid)]}

    def normalize_answer(self, raw, state):
        if type(raw) is not int:
            raise AnswerError("respuesta no válida")
        if state["stage"] == "pistas" and raw == 0:
            return raw
        if state["stage"] == "votar" and 0 <= raw < len(state["order"]):
            return raw
        raise AnswerError("respuesta no válida")

    def normalize_player(self, raw, state, pid):
        answer = self.normalize_answer(raw, state)
        if state["stage"] == "votar" and state["order"][answer] == pid:
            raise AnswerError("vota por otro jugador")
        return answer

    def advance(self, state, answers, rng):
        if state["stage"] != "pistas":
            return False
        state["stage"] = "votar"
        return True

    def resolve(self, state, answers):
        spy = state["order"].index(state["spy"])
        votes = Counter(answers.values())
        caught = votes[spy] > max((votes[i] for i in votes if i != spy), default=0)
        state["caught"] = caught
        results = {}
        for pid, answer in answers.items():
            correct = not caught if pid == state["spy"] else answer == spy
            results[pid] = Evaluation(correct, float(correct))
        return results

    def evaluate(self, answer, state):
        return Evaluation(answer == state["order"].index(state["spy"]))

    def solution_data(self, state):
        spy = state["order"].index(state["spy"])
        return {"right": [spy], "summary": f"{state['names'][spy]} era el infiltrado · {self.word} / {self.other_word}."}
