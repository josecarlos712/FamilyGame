"""Vote on which participant fits the prompt."""
from collections import Counter

from familygame.questions.base import AnswerError, Evaluation, QuestionType


class VotingQuestion(QuestionType):
    type_id = "votacion"
    display_name = "¿Quién es más probable?"
    collective = True
    min_players = 3
    rules = ("Puntúa si eliges a quien recibe más votos. Si hay empate, nadie puntúa.",
             "Vota por quien encaje mejor. Puedes votarte.")

    def parse(self, fields):
        pass

    def begin(self, state, players, rng):
        state.update(stage="votar", players=dict(players))

    def public_data(self, state):
        return {"options": list(state.get("players", {}).values())}

    def normalize_answer(self, raw, state):
        players = list(state["players"])
        if type(raw) is not int or not 0 <= raw < len(players):
            raise AnswerError("elige a un jugador")
        return raw

    def normalize_player(self, raw, state, pid):
        return self.normalize_answer(raw, state)

    def advance(self, state, answers, rng):
        return False

    def resolve(self, state, answers):
        counts = Counter(answers.values())
        highest = max(counts.values(), default=0)
        winners = [choice for choice, count in counts.items() if count == highest]
        state["counts"] = dict(counts)
        state["winner"] = winners[0] if len(winners) == 1 else None
        return {pid: self.evaluate(answer, state) for pid, answer in answers.items()}

    def evaluate(self, answer, state):
        correct = answer == state.get("winner")
        return Evaluation(correct, float(correct))

    def solution_data(self, state):
        winner = state.get("winner")
        names = list(state.get("players", {}).values())
        counts = state.get("counts", {})
        return {"right": [] if winner is None else [winner],
                "summary": ("Empate: nadie puntúa." if counts else "Sin votos.")
                if winner is None else f"{names[winner]} · {counts[winner]} votos"}
