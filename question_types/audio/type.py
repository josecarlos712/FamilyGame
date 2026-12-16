"""Identify a short sound played on the television."""

from pathlib import Path
from runpy import run_path
from familygame.questions.base import Evaluation

_root = Path(__file__).resolve().parents[1]
TestQuestion = run_path(str(_root / "test/type.py"))["TestQuestion"]


class AudioQuestion(TestQuestion):
    type_id = "audio"
    aliases = ()
    display_name = "Reconoce el sonido"
    quiet_music = True
    rules = ("Escucha el sonido de la tele.", "Elige la opción que mejor encaje con el sonido.")

    def parse(self, fields):
        self.quantity = None
        if fields.has("cantidad"):
            self.quantity = fields.integer("cantidad", minimum=2, maximum=8)
            self.options = ["La respuesta es menor", "Es igual al número de campanadas", "La respuesta es mayor"]
            self.shuffle = False
            self.rules = ("Cuenta las campanadas y piensa la respuesta a la pregunta.",
                          "Indica si tu respuesta es menor, igual o mayor que el número de campanadas.")
            return
        super().parse(fields)
        self.sound = fields.choice("sonido", ("timbre", "sirena", "reloj"), "")

    def prepare(self, rng):
        state = super().prepare(rng)
        if self.quantity is not None:
            index = rng.randrange(3)
            state.update(index=index, bells=self.quantity + 1 - index)
        return state

    def tv_data(self, state):
        if self.quantity is not None:
            return {"sound": "campanas", "bells": state["bells"]}
        return {"sound": self.sound}

    def evaluate(self, answer, state):
        if self.quantity is None:
            return super().evaluate(answer, state)
        correct = answer == state["index"]
        return Evaluation(correct, float(correct))

    def solution_data(self, state):
        if self.quantity is None:
            return super().solution_data(state)
        return {"index": state["index"], "text": self.options[state["index"]],
                "quantity": self.quantity, "bells": state["bells"]}
