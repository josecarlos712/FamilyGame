"""The spoken text of a question: numbers, acronyms and symbols as words."""
import pytest

from familygame.host.speech import number_words, speakable


@pytest.mark.parametrize("n, words", [
    (0, "cero"), (16, "dieciséis"), (21, "veintiuno"), (45, "cuarenta y cinco"), (100, "cien"),
    (101, "ciento uno"), (500, "quinientos"), (1000, "mil"), (1492, "mil cuatrocientos noventa y dos"),
    (2000, "dos mil"), (21000, "veintiún mil"), (1_000_000, "un millón"), (250_000_000, "doscientos cincuenta millones"),
])
def test_number_words(n: int, words: str) -> None:
    assert number_words(n) == words


@pytest.mark.parametrize("text, spoken", [
    ("¿Cuánto mide el muro de 119 km?", "¿Cuánto mide el muro de ciento diecinueve kilómetros?"),
    ("¿Qué pasó en 1492?", "¿Qué pasó en mil cuatrocientos noventa y dos?"),
    ("¿Cuánto es el 50 % de 1.000 €?", "¿Cuánto es el cincuenta por ciento de mil euros?"),
    ("¿Hace 3,5 °C?", "¿Hace tres coma cinco grados?"),
    ("¿En qué siglo XV vivió?", "¿En qué siglo quince vivió?"),
    ("¿Quién era Felipe II?", "¿Quién era Felipe segundo?"),
    ("¿Cuándo reinó Isabel II?", "¿Cuándo reinó Isabel segunda?"),
    ("¿Cuándo empezó la II Guerra Mundial?", "¿Cuándo empezó la segunda Guerra Mundial?"),
    ("¿Murió en el 44 a. C.?", "¿Murió en el cuarenta y cuatro antes de Cristo?"),
    ("¿Quién ganó el 1.º premio?", "¿Quién ganó el primer premio?"),
    ("¿Cuál NO es un planeta?", "¿Cuál no es un planeta?"),
    ("¿Qué simboliza la OTAN?", "¿Qué simboliza la Otan?"),
    ("¿Qué animal sale en el logo de WWF?", "¿Qué animal sale en el logo de uve doble uve doble efe?"),
    ("¿Qué contiene el ADN?", "¿Qué contiene el a de ene?"),
    ("¿El puma / león vive en…?", "¿El puma o león vive en…?"),
    ("¿Cuántos km² tiene Doñana?", "¿Cuántos kilómetros cuadrados tiene Doñana?"),
    ("¿Quién ganó en F1 en 2005?", "¿Quién ganó en Fórmula uno en dos mil cinco?"),
    ("¿Duró de 1914-1918?", "¿Duró de mil novecientos catorce a mil novecientos dieciocho?"),
    ("¿Cuánto es 3 x 4?", "¿Cuánto es tres por cuatro?"),
])
def test_speakable(text: str, spoken: str) -> None:
    assert speakable(text) == spoken


def test_plain_text_is_untouched() -> None:
    text = "¿Quién pintó «Las meninas»?"
    assert speakable(text) == text
