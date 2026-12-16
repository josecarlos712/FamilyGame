"""Read assets shipped with a question plugin."""

from pathlib import Path
import re

from familygame.questions.base import QuestionFormatError


def image(fields, plugin):
    name = fields.text("recurso")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*\.(png|jpe?g|webp)", name):
        raise QuestionFormatError("«recurso» debe ser un nombre local de imagen (.png, .jpg o .webp)")
    folder = Path(__file__).resolve().parents[1] / plugin / "media"
    if not (folder / name).is_file():
        raise QuestionFormatError(f"No existe «{name}» en {plugin}/media")
    return f"/qtypes/{plugin}/media/{name}"
