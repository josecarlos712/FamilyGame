"""Identify a short sound played on the television."""

from pathlib import Path
from runpy import run_path

_root = Path(__file__).resolve().parents[1]
TestQuestion = run_path(str(_root / "test/type.py"))["TestQuestion"]


class AudioQuestion(TestQuestion):
    type_id = "audio"
    aliases = ()
    display_name = "Reconoce el sonido"
    quiet_music = True
    rules = ("Escucha el sonido de la tele.", "Elige la opción que mejor encaje con el sonido.")

    def parse(self, fields):
        super().parse(fields)
        self.sound = fields.choice("sonido", ("timbre", "sirena", "reloj"), "")

    def tv_data(self, state):
        return {"sound": self.sound}
