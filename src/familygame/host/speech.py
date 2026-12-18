"""Rewrite a question so the TTS can read it aloud: numbers, acronyms and symbols as words.

Only the spoken text changes (``lecturas.toml``); the prompt on screen stays as written.
"""

from __future__ import annotations

import re

_UNITS = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
          "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho", "diecinueve",
          "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis",
          "veintisiete", "veintiocho", "veintinueve"]
_TENS = {30: "treinta", 40: "cuarenta", 50: "cincuenta", 60: "sesenta", 70: "setenta", 80: "ochenta", 90: "noventa"}
_HUNDREDS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos",
             6: "seiscientos", 7: "setecientos", 8: "ochocientos", 9: "novecientos"}
_ORDINALS = ["", "primero", "segundo", "tercero", "cuarto", "quinto", "sexto", "séptimo", "octavo", "noveno", "décimo"]

_LETTERS = {"A": "a", "B": "be", "C": "ce", "D": "de", "E": "e", "F": "efe", "G": "ge", "H": "hache", "I": "i",
            "J": "jota", "K": "ka", "L": "ele", "M": "eme", "N": "ene", "Ñ": "eñe", "O": "o", "P": "pe", "Q": "cu",
            "R": "erre", "S": "ese", "T": "te", "U": "u", "V": "uve", "W": "uve doble", "X": "equis",
            "Y": "i griega", "Z": "zeta"}
# Acronyms said in a special way, whatever the general rule would do.
_ACRONYMS = {"EEUU": "Estados Unidos", "EE": "", "UU": "", "PSOE": "Pesoe", "URSS": "u erre ese ese",
             "TV": "tele", "CO": "ce o", "ADN": "a de ene", "DNI": "de ene i", "ARN": "a erre ene",
             "UCI": "uci", "SA": "ese a", "RAE": "Rae", "NBA": "ene be a", "UFC": "u efe ce"}
# Words written in capitals for emphasis («¿Cuál NO es…?»): said as words, never spelled.
_EMPHASIS = {"NO", "SÍ", "SI", "NI", "NUNCA", "SOLO", "SÓLO", "MÁS", "MENOS", "TODOS", "TODAS", "FALSA", "FALSO",
             "VERDADERA", "VERDADERO", "CIERTO", "CIERTA", "EXCEPTO", "INCORRECTA", "INCORRECTO", "CORRECTA",
             "CORRECTO", "MAYOR", "MENOR", "PRIMERO", "PRIMERA", "ÚLTIMO", "ÚLTIMA", "NINGUNO", "NINGUNA"}
# Names with digits, said as people say them.
_CODES = {"F1": "Fórmula uno", "GP": "Gran Premio", "MotoGP": "Moto ge pe", "TV3": "te uve tres", "K2": "ka dos",
          "Super3": "Súper tres", "MoMA": "Moma", "4x4": "cuatro por cuatro", "3D": "tres de", "2D": "dos de",
          "COVID-19": "covid diecinueve", "Covid-19": "covid diecinueve", "MP3": "eme pe tres", "H2O": "hache dos o",
          "CO2": "ce o dos", "G7": "ge siete", "G20": "ge veinte", "U2": "u dos", "R2-D2": "erre dos de dos",
          "C-3PO": "ce tres pe o", "PS5": "pe ese cinco", "PS4": "pe ese cuatro", "4G": "cuatro ge", "5G": "cinco ge",
          "USB": "u ese be", "PC": "pe ce", "CD": "cedé", "DVD": "deuvedé", "UE": "Unión Europea", "OK": "vale", "M*A*S*H": "Mash"}
_VOWELS = set("AEIOUÁÉÍÓÚ")
_CLUSTERS = {"BL", "BR", "CL", "CR", "DR", "FL", "FR", "GL", "GR", "PL", "PR", "TR"}

_UNIT_WORDS = {  # symbol: (singular, plural)
    "km/h": ("kilómetro por hora", "kilómetros por hora"), "km²": ("kilómetro cuadrado", "kilómetros cuadrados"),
    "m²": ("metro cuadrado", "metros cuadrados"), "m³": ("metro cúbico", "metros cúbicos"),
    "km": ("kilómetro", "kilómetros"), "kg": ("kilo", "kilos"), "cm": ("centímetro", "centímetros"),
    "mm": ("milímetro", "milímetros"), "ml": ("mililitro", "mililitros"), "°C": ("grado", "grados"),
    "ºC": ("grado", "grados"), "°": ("grado", "grados"), "º": ("grado", "grados"), "€": ("euro", "euros"),
    "$": ("dólar", "dólares"), "%": ("por ciento", "por ciento"), "m": ("metro", "metros"), "g": ("gramo", "gramos"),
    "l": ("litro", "litros"), "h": ("hora", "horas"), "s": ("segundo", "segundos"), "km/s": ("kilómetro por segundo", "kilómetros por segundo"),
}


def number_words(n: int) -> str:
    """Cardinal number in Spanish words (``21`` -> ``veintiuno``, ``1992`` -> ``mil novecientos noventa y dos``)."""
    if n < 0:
        return "menos " + number_words(-n)
    if n < 30:
        return _UNITS[n]
    if n < 100:
        tens, unit = divmod(n, 10)
        return _TENS[tens * 10] + ("" if unit == 0 else " y " + _UNITS[unit])
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        if n == 100:
            return "cien"
        return _HUNDREDS[hundreds] + ("" if rest == 0 else " " + number_words(rest))
    if n < 1_000_000:
        thousands, rest = divmod(n, 1000)
        head = "mil" if thousands == 1 else _apocope(number_words(thousands)) + " mil"
        return head + ("" if rest == 0 else " " + number_words(rest))
    if n < 1_000_000_000_000:
        millions, rest = divmod(n, 1_000_000)
        head = "un millón" if millions == 1 else _apocope(number_words(millions)) + " millones"
        return head + ("" if rest == 0 else " " + number_words(rest))
    return " ".join(_LETTERS.get(d, d) if not d.isdigit() else _UNITS[int(d)] for d in str(n))


def _apocope(words: str) -> str:
    """``uno`` before a noun or «mil» becomes ``un`` (``veintiuno`` -> ``veintiún``)."""
    if words.endswith("veintiuno"):
        return words[:-len("veintiuno")] + "veintiún"
    if words.endswith("uno"):
        return words[:-3] + "un"
    return words


def ordinal_words(n: int, feminine: bool = False) -> str:
    """Ordinal up to ten (``2`` -> ``segundo``); beyond that, the cardinal, as usually said in Spanish."""
    if 1 <= n <= 10:
        word = _ORDINALS[n]
        return word[:-1] + "a" if feminine else word
    return number_words(n)


def roman_value(token: str) -> int | None:
    """Value of a Roman numeral, or ``None`` if the token is not a well-formed one."""
    if not token or not re.fullmatch(r"M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})", token):
        return None
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    for a, b in zip(token, token[1:] + " "):
        v = values[a]
        total += -v if b != " " and values.get(b, 0) > v else v
    return total


def acronym_words(token: str) -> str:
    """How an acronym is said: as a word if Spanish can pronounce it (``OTAN``), else spelled (``WWF``)."""
    if token in _ACRONYMS:
        return _ACRONYMS[token]
    if token in _EMPHASIS:
        return token.lower()
    plain = token.replace(".", "")
    if _pronounceable(plain):
        return plain.capitalize()
    return " ".join(_LETTERS.get(ch, ch.lower()) for ch in plain)


def _pronounceable(word: str) -> bool:
    if len(word) < 3 or not any(ch in _VOWELS for ch in word):
        return False
    if word[0] not in _VOWELS and word[1] not in _VOWELS and word[:2] not in _CLUSTERS:
        return False
    if word[-1] not in _VOWELS and word[-2] not in _VOWELS:
        return False
    run = 0
    for ch in word:
        run = 0 if ch in _VOWELS else run + 1
        if run >= 3:
            return False
    return True


_NUM = r"\d{1,3}(?:\.\d{3})+|\d+"
_ROMAN_CTX = re.compile(r"\b(siglos?|Siglos?)\s+([IVXLCDM]+)\b")
_ROMAN_AFTER_NAME = re.compile(r"\b([A-ZÁÉÍÓÚ][a-záéíóúñ]+) ([IVXLCDM]+)\b(?!\.)")
_ROMAN_BEFORE_NAME = re.compile(r"\b([IVXLCDM]+) (?=([A-ZÁÉÍÓÚ][a-záéíóúñ]+))")


def _int(text: str) -> int:
    return int(text.replace(".", ""))


def _ordinal_match(m: re.Match[str]) -> str:
    n, mark = _int(m.group(1)), m.group(2)
    word = ordinal_words(n, feminine=mark in ("ª", "a"))
    if word in ("primero", "tercero") and _noun_follows(m):
        word = word[:-1]
    return word


def _unit_match(m: re.Match[str]) -> str:
    number, decimals, unit = m.group(1), m.group(2), m.group(3)
    said = _say_number(number, decimals, before_noun=True)
    singular, plural = _UNIT_WORDS[unit]
    one = not decimals and _int(number) == 1
    return f"{said} {singular if one else plural}"


def _say_number(number: str, decimals: str | None, before_noun: bool = False) -> str:
    whole = number_words(_int(number))
    if before_noun and not decimals:
        whole = _apocope(whole)
    if decimals:
        frac = decimals.lstrip("0")
        zeros = len(decimals) - len(frac)
        tail = " ".join(["cero"] * zeros + ([number_words(int(frac))] if frac else []))
        return f"{whole} coma {tail}"
    return whole


def speakable(text: str) -> str:
    """Rewrite ``text`` so it can be read aloud: numbers, units, ordinals, Roman numerals, acronyms and symbols."""
    t = text
    # Names with digits or a fixed way of saying them
    for code in sorted(_CODES, key=len, reverse=True):
        t = re.sub(r"(?<![\w-])" + re.escape(code) + r"(?![\w-])", _CODES[code], t)
    # File extensions («.BAK»)
    t = re.sub(r"(?<![\w])\.([A-Za-z]{2,4})\b", lambda m: "punto " + m.group(1).lower(), t)
    # Eras and abbreviations
    t = re.sub(r"\ba\.\s?C\.", "antes de Cristo", t)
    t = re.sub(r"\bd\.\s?C\.", "después de Cristo", t)
    t = re.sub(r"\bn\.?\s?º", "número", t)
    t = re.sub(r"\bEE\.\s?UU\.?", "Estados Unidos", t)
    # Roman numerals in known contexts
    t = _ROMAN_CTX.sub(lambda m: f"{m.group(1)} {number_words(roman_value(m.group(2)) or 0)}"
                       if roman_value(m.group(2)) else m.group(0), t)
    t = _ROMAN_BEFORE_NAME.sub(lambda m: _roman_ordinal(m.group(1), m.group(2)), t)
    t = _ROMAN_AFTER_NAME.sub(lambda m: f"{m.group(1)} {_roman_after_name(m.group(2), m.group(1) in _QUEENS)}", t)
    # Ordinals 1.º 2.ª 3º
    t = re.sub(r"\b(\d+)\.?\s?([ºª])(?![CF])", _ordinal_match, t)
    # Percentages, units and currencies
    t = re.sub(r"\$\s?(" + _NUM + r")(?:,(\d+))?", lambda m: _unit_match_parts(m.group(1), m.group(2), "$"), t)
    units = "|".join(re.escape(u) for u in sorted(_UNIT_WORDS, key=len, reverse=True) if u != "$")
    t = re.sub(r"(" + _NUM + r")(?:,(\d+))?\s?(" + units + r")(?![A-Za-zÁÉÍÓÚáéíóúñ])", _unit_match, t)
    # Units without a number («¿Cuántos °C…?», «(km/h)», «m/s2»)
    t = re.sub(r"m/s2|m/s²", "metros por segundo al cuadrado", t)
    for unit in ("km/h", "km/s", "km²", "m²", "m³", "°C", "ºC", "kg", "km", "cm", "mm", "ml"):
        t = re.sub(r"(?<![\wº°])" + re.escape(unit) + r"(?![\w²³])", _UNIT_WORDS[unit][1], t)
    # Letters glued to numbers (A380, M87): letters spelled, then the number
    t = re.sub(r"\b([A-Z]{1,3})-?(\d+)\b", lambda m: f"{acronym_words(m.group(1))} {m.group(2)}", t)
    # Ranges 1914-1918 and fractions 1/2
    t = re.sub(r"(\d)\s?[-–]\s?(\d)", r"\1 a \2", t)
    t = re.sub(r"\b(\d+)/(\d+)\b", lambda m: _fraction(int(m.group(1)), int(m.group(2))), t)
    # Times 10:30
    t = re.sub(r"\b(\d{1,2}):(\d{2})\b", lambda m: f"{number_words(int(m.group(1)))} {number_words(int(m.group(2)))}"
               if m.group(2) != "00" else f"{number_words(int(m.group(1)))} en punto", t)
    # Multiplication 3 x 4
    t = re.sub(r"(\d)\s?[x×]\s?(\d)", r"\1 por \2", t)
    # Remaining numbers (with decimals)
    t = re.sub(r"(?<![\w.])(" + _NUM + r")(?:,(\d+))?(?![\d])", lambda m: _say_number(m.group(1), m.group(2), _noun_follows(m)), t)
    # Acronyms
    t = re.sub(r"\b[A-ZÁÉÍÓÚÑ]{2,}\b", lambda m: _acronym_or_roman(m.group(0)), t)
    # Symbols
    t = re.sub(r"\s*/\s*", " o ", t)
    t = t.replace("&", " y ").replace("+", " más ").replace("=", " igual a ").replace("×", " por ").replace("−", "menos ")
    t = t.replace("#", "número ").replace("@", " arroba ").replace("*", "")
    return re.sub(r"\s{2,}", " ", t).replace(" ,", ",").replace(" ?", "?").strip()


def _unit_match_parts(number: str, decimals: str | None, unit: str) -> str:
    said = _say_number(number, decimals, before_noun=True)
    singular, plural = _UNIT_WORDS[unit]
    return f"{said} {singular if not decimals and _int(number) == 1 else plural}"


def _noun_follows(m: re.Match[str]) -> bool:
    rest = m.string[m.end():]
    return bool(re.match(r"\s[a-záéíóúñ]", rest)) and not re.match(
        r"\s(y|e|o|u|a|al|de|del|en|por|para|con|sin|que|es|son|fue|era|antes|después|más|menos|entre|hasta|desde|"
        r"como|se|lo|la|le|los|las|ha|han|hay|veces|mil|millones)\b", rest)


def _fraction(a: int, b: int) -> str:
    names = {2: ("medio", "medios"), 3: ("tercio", "tercios"), 4: ("cuarto", "cuartos")}
    if b in names:
        return f"{_apocope(number_words(a))} {names[b][0] if a == 1 else names[b][1]}"
    return f"{number_words(a)} de cada {number_words(b)}"


def _roman_ordinal(token: str, following: str) -> str:
    value = roman_value(token)
    if value is None or value > 30:
        return token + " "
    feminine = following.lower().endswith("a")
    word = ordinal_words(value, feminine)
    if not feminine and word in ("primero", "tercero"):
        word = word[:-1]
    return word + " "


_QUEENS = {"Isabel", "María", "Juana", "Catalina", "Victoria", "Ana", "Leonor", "Cristina", "Urraca", "Berenguela",
           "Blanca", "Carlota", "Margarita", "Sofía", "Beatriz", "Mariana", "Luisa", "Teresa"}


def _roman_after_name(token: str, feminine: bool = False) -> str:
    value = roman_value(token)
    if value is None or value > 30 or (len(token) == 1 and token not in ("I", "V", "X")):
        return token
    return ordinal_words(value, feminine) if value <= 10 else number_words(value)


def _acronym_or_roman(token: str) -> str:
    if token not in _ACRONYMS and set(token) <= set("IVX") and roman_value(token):
        return number_words(roman_value(token) or 0)
    return acronym_words(token)
