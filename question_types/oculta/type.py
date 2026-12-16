"""Identify a picture as the curtain moves away."""

from pathlib import Path
from runpy import run_path

_root = Path(__file__).resolve().parents[1]
TestQuestion = run_path(str(_root / "test/type.py"))["TestQuestion"]
image = run_path(str(_root / "_media/resources.py"))["image"]


class HiddenQuestion(TestQuestion):
    type_id = "oculta"
    aliases = ()
    display_name = "Imagen oculta"
    rules = ("La imagen se descubrirá poco a poco.", "Mira la tele y responde en cuanto la reconozcas.")

    def parse(self, fields):
        super().parse(fields)
        self.scene = image(fields, self.type_id)
        self.duration = fields.number("descubrir", min(12, self.time_limit - 1), 1, self.time_limit)

    def tv_data(self, state):
        return {"scene": self.scene, "duration": self.duration}
