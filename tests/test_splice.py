"""Splicing templated lines from recorded pieces: variants, index, pick fallbacks, assembly, server route."""

from __future__ import annotations

import array
import json
import math
import wave
from pathlib import Path
from random import Random
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient
from test_server import client  # noqa: F401

from familygame.host import splice
from familygame.host.presenter import Line, Presenter, parse_lines
from familygame.host.splice import SpliceIndex, assemble, build_manifest, line_slots, slug, spoken_number

LINE = "Empieza {nombre}, que alguien tiene que romper el hielo."


def wav(path: Path, n: int, amp: int = 8000) -> Path:
    """A tiny mono 16-bit 44.1 kHz sine of ``n`` samples."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = array.array("h", (round(amp * math.sin(i / 7)) for i in range(n)))
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(44100)
        fh.writeframes(data.tobytes())
    return path


def record(folder: Path, line: Line, rms: float = 0.1, values: tuple[str, ...] = ("ana",)) -> None:
    """Write the pieces of ``line`` and the given value clips (all slots one class/variant each)."""
    slots = line_slots(line.text)
    base = folder / "audio" / "trozos" / line.id
    pieces: list[dict] = []
    for i, (field, variant) in enumerate(slots):
        wav(base / f"{i}.wav", 3000)
        pieces += [{"trozo": f"{i}.wav"}, {"hueco": field, "clase": splice.FIELD_CLASS[field],
                                           "variante": variant, "rms": rms}]
        for key in values:
            wav(folder / "audio" / "valores" / splice.FIELD_CLASS[field] / variant / f"{key}.wav", 4000)
    wav(base / f"{len(slots)}.wav", 3000)
    pieces.append({"trozo": f"{len(slots)}.wav"})
    (base / "meta.json").write_text(json.dumps({"texto": line.text, "piezas": pieces}), encoding="utf-8")


def presenter_for(folder: Path, text: str = LINE) -> tuple[Presenter, Line]:
    cues, _ = parse_lines({"turno": {"ruleta": {"a1": text}}})
    presenter = Presenter(cues, rng=Random(1))
    presenter.splice = SpliceIndex(folder)
    return presenter, cues["turno.ruleta"][0]


# ----- variants, slugs, numbers --------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("{nombre}, a la ruleta.", [("nombre", "ini_coma")]),
    ("Empieza {nombre}, que alguien.", [("nombre", "med_coma")]),
    ("Madre mía, {nombre} va con {categoria} de estrella.", [("nombre", "med"), ("categoria", "med")]),
    ("Esto se lo lleva {nombre}.", [("nombre", "med_fin")]),
    ("¿{nombre}?", [("nombre", "ini_fin")]),
    ("El premio «{premio}» es para {nombre}.", [("premio", "med"), ("nombre", "med_fin")]),
    ("Hola. {nombre} va primero", [("nombre", "ini")]),
])
def test_variants(text: str, expected: list[tuple[str, str]]) -> None:
    assert line_slots(text) == expected


def test_slug_and_numbers() -> None:
    assert slug("Cine y TV") == "cine-y-tv" and slug("Ñandú, Ángel!") == "nandu-angel" and slug("¿?") == ""
    assert spoken_number("1") == "uno" and spoken_number("30") == "treinta" and spoken_number("22") == "veintidós"
    assert spoken_number("0") is None and spoken_number("31") is None and spoken_number("x") is None
    assert splice.value_key("numero", "5") == ("cinco", "5") and splice.value_key("numero", "99") is None
    assert splice.value_key("nombre", "  ") is None
    assert splice.line_carrier("Hola {tipo}.") is None
    carrier, huecos = splice.line_carrier("{nombre}, a la ruleta.") or ("", [])
    assert carrier == "Marta, a la ruleta." and huecos[0]["variante"] == "ini_coma"


# ----- manifest -----------------------------------------------------------------

def test_manifest(tmp_path: Path) -> None:
    presenter, line = presenter_for(tmp_path, LINE)
    presenter.cues["x"] = [Line("x.a", "Mira {tipo}.", frozenset({"tipo"})), Line("x.b", "Fija.", frozenset())]
    library = SimpleNamespace(categories={"h": SimpleNamespace(name="Historia")})
    out = tmp_path / "out"
    res = build_manifest(presenter, library, ["Ana", " "], out, award_titles=["El rayo"])
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    items = manifest["items"]
    assert items[0]["tipo"] == "frase" and items[0]["linea"] == "turno.ruleta.a1"
    assert items[0]["texto"].startswith("Empieza Marta, que")
    assert items[0]["huecos"] == [{"campo": "nombre", "clase": "nombre", "variante": "med_coma", "palabras": "Marta"}]
    values = [i for i in items if i["tipo"] == "valor"]
    assert {(v["clase"], v["variante"], v["slug"]) for v in values} == {  # only classes/variants in use
        ("nombre", v, "ana") for v in ("med_coma", "lista_y", "lista_coma")}
    assert any(v["texto"] == "Pues ahora… Ana, toca ya." for v in values)
    assert (out / "guion.txt").read_text(encoding="utf-8").splitlines() == [i["texto"] for i in items]
    assert res == {"lineas": 1, "grabadas": 0, "frases": 1, "valores": 3}
    record(tmp_path, line)
    presenter.splice.rescan()
    res = build_manifest(presenter, library, ["Ana"], out, award_titles=["El rayo"])
    assert res["grabadas"] == 1 and res["frases"] == 0 and res["valores"] == 2  # lista_y / lista_coma still missing


# ----- pick ---------------------------------------------------------------------

def test_pick_all_or_nothing(tmp_path: Path) -> None:
    presenter, line = presenter_for(tmp_path)
    assert presenter.pick("turno.ruleta", nombre="Ana")["audio"] is False
    record(tmp_path, line)
    presenter.splice.rescan()
    got = presenter.pick("turno.ruleta", nombre="Ana")
    assert got["audio"] is True and got["id"].startswith("turno.ruleta.a1~") and len(got["id"].split("~")[1]) == 12
    assert got["text"] == "Empieza Ana, que alguien tiene que romper el hielo."
    assert got["id"] in presenter.spliced
    assert presenter.pick("turno.ruleta", nombre="Berta")["audio"] is False  # value not recorded
    meta = tmp_path / "audio" / "trozos" / line.id / "meta.json"
    meta.write_text(meta.read_text(encoding="utf-8").replace("Empieza", "Arranca"), encoding="utf-8")
    presenter.splice.rescan()
    assert presenter.pick("turno.ruleta", nombre="Ana")["audio"] is False  # stale recording


def test_pick_unspliceable_field(tmp_path: Path) -> None:
    presenter, line = presenter_for(tmp_path, "Hoy juegan {nombres}.")
    got = presenter.pick("turno.ruleta", nombres="Ana y Luis")
    assert got["audio"] is False and got["id"] == "turno.ruleta.a1"


def test_spliced_memory_is_bounded(tmp_path: Path) -> None:
    presenter, line = presenter_for(tmp_path)
    record(tmp_path, line, values=tuple(f"n{i}" for i in range(splice_limit() + 5)))
    presenter.splice.rescan()
    for i in range(splice_limit() + 5):
        presenter.recent.clear()
        presenter.pick("turno.ruleta", nombre=f"n{i}")
    assert len(presenter.spliced) == splice_limit()


def splice_limit() -> int:
    from familygame.host.presenter import SPLICED_KEPT
    return SPLICED_KEPT


def test_several_names(tmp_path: Path) -> None:
    text = "Esto se lo lleva {nombre}."
    presenter, line = presenter_for(tmp_path, text)
    record(tmp_path, line, values=("marta",))
    presenter.splice.rescan()
    pick = lambda v: presenter.splice.parts(line, {"nombre": v})  # noqa: E731
    assert pick("Ana y Luis") is None
    for kind, key in [("lista_y", "ana"), ("med_fin", "luis")]:
        wav(tmp_path / "audio" / "valores" / "nombre" / kind / f"{key}.wav", 4000)
    presenter.splice.rescan()
    parts = pick("Ana y Luis")
    assert [p[1].parent.name for p in parts if p[0] == "valor"] == ["lista_y", "med_fin"]
    assert pick("Ana y Luis y Marta") is None  # lista_coma/ana and lista_y/luis missing
    wav(tmp_path / "audio" / "valores" / "nombre" / "lista_coma" / "ana.wav", 4000)
    wav(tmp_path / "audio" / "valores" / "nombre" / "lista_y" / "luis.wav", 4000)
    presenter.splice.rescan()
    assert [p[1].parent.name for p in pick("Ana y Luis y Marta") if p[0] == "valor"] == [
        "lista_coma", "lista_y", "med_fin"]
    assert pick("Ana y  y Marta") is None
    got = presenter.pick("turno.ruleta", nombre="Ana y Luis")
    assert got["audio"] is True and got["text"] == "Esto se lo lleva Ana y Luis."
    presenter2, line2 = presenter_for(tmp_path, "Hoy juegan {nombres}.")
    assert splice.line_slots(line2.text) == [("nombres", "med_fin")]
    assert splice.line_carrier(line2.text)[0] == "Hoy juegan Marta y Lucía."


def test_manifest_list_variants(tmp_path: Path) -> None:
    presenter, _ = presenter_for(tmp_path, "Esto se lo lleva {nombre}.")
    library = SimpleNamespace(categories={})
    build_manifest(presenter, library, ["Ana"], tmp_path / "o", award_titles=[])
    values = {v["variante"]: v for v in json.loads((tmp_path / "o" / "manifest.json").read_text(
        encoding="utf-8"))["items"] if v["tipo"] == "valor"}
    assert set(values) == {"med_fin", "lista_y", "lista_coma"}
    assert values["lista_y"]["palabras"] == "Ana y" and values["lista_y"]["hasta_siguiente"] is True
    assert values["lista_coma"]["texto"] == "Pues ahora… Ana, Marta y Lucía." and "hasta_siguiente" not in values["med_fin"]


# ----- assemble -----------------------------------------------------------------

def read(path: Path) -> array.array:
    with wave.open(str(path), "rb") as fh:
        data = array.array("h")
        data.frombytes(fh.readframes(fh.getnframes()))
    return data


def rms(data: array.array) -> float:
    return math.sqrt(sum(s * s for s in data) / len(data)) / 32768


def test_assemble_length_and_scaling(tmp_path: Path) -> None:
    a, b = wav(tmp_path / "a.wav", 3000), wav(tmp_path / "b.wav", 4000, amp=4000)
    c = wav(tmp_path / "c.wav", 3000)
    own = rms(read(b))
    out = tmp_path / "o.wav"
    assemble([("trozo", a), ("valor", b, own * 1.5), ("trozo", c)], out)
    data = read(out)
    air = round(splice.VALUE_AIR * splice.SAMPLE_RATE)
    assert len(data) == 3000 + air + 4000 + 3000 - 2 * splice.CROSSFADE
    middle = data[3000 + air + 100: 3000 + air + 4000 - 2 * splice.CROSSFADE - 100]
    assert rms(middle) == pytest.approx(own * 1.5, rel=0.05)
    assemble([("valor", b, own * 10)], out)  # gain is clipped to 2.0
    assert rms(read(out)) == pytest.approx(own * 2.0, rel=0.01)
    with pytest.raises(ValueError):
        assemble([], out)


# ----- server route -------------------------------------------------------------

def test_route_serves_spliced_wav(client: TestClient, tmp_path: Path) -> None:  # noqa: F811
    folder = tmp_path / "pres"
    presenter, line = presenter_for(folder)
    record(folder, line)
    presenter.splice.rescan()
    got = presenter.pick("turno.ruleta", nombre="Ana")
    server_game = client.app.routes  # noqa: F841  (the app keeps its own game; patch its presenter)
    game = next(r for r in client.app.routes if r.path == "/voz/{line}").endpoint.__closure__
    holder = next(c.cell_contents for c in game if hasattr(c.cell_contents, "game"))
    holder.game.presenter = presenter
    holder.paths.data = tmp_path / "data"
    resp = client.get(f"/voz/{got['id']}")
    assert resp.status_code == 200 and resp.headers["content-type"] == "audio/wav"
    assert resp.content[:4] == b"RIFF"
    assert list((tmp_path / "data" / "voz_cache").glob("*.wav"))
    assert client.get("/voz/turno.ruleta.a1~000000000000").status_code == 404
    (folder / "audio" / "valores" / "nombre" / "med_coma" / "ana.wav").unlink()
    cache = next((tmp_path / "data" / "voz_cache").glob("*.wav"))
    cache.unlink()
    assert client.get(f"/voz/{got['id']}").status_code == 404  # piece vanished: browser voice takes over


def test_every_variant_has_a_carrier_with_a_pause_before_the_value() -> None:
    variants = {"ini", "ini_coma", "ini_fin", "med", "med_coma", "med_fin", *splice.LIST_VARIANTS}
    assert set(splice.VALUE_CARRIERS) == variants
    for variant, carrier in splice.VALUE_CARRIERS.items():
        before = carrier.split("{v}")[0]
        assert before.rstrip().endswith((".", ",", "…")), variant


def test_assemble_breathes_before_a_value(tmp_path: Path) -> None:
    def tone(name: str, seconds: float) -> Path:
        path = tmp_path / name
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(splice.SAMPLE_RATE)
            n = round(seconds * splice.SAMPLE_RATE)
            w.writeframes(array.array("h", [8000] * n).tobytes())
        return path
    frag, val = tone("f.wav", 0.1), tone("v.wav", 0.1)
    out = tmp_path / "out.wav"
    assemble([("trozo", frag), ("valor", val, 8000 / 32768)], out)
    with wave.open(str(out)) as w:
        n = w.getnframes()
    expected = 2 * round(0.1 * splice.SAMPLE_RATE) + round(splice.VALUE_AIR * splice.SAMPLE_RATE) - splice.CROSSFADE
    assert n == expected


def test_values_root_is_separate_from_the_personality_folder(tmp_path: Path) -> None:
    shared, mine = tmp_path / "shared", tmp_path / "mine"
    wav(shared / "audio" / "valores" / "nombre" / "med" / "ana.wav", 1000)
    wav(mine / "audio" / "trozos" / "x" / "0.wav", 1000)
    (mine / "audio" / "trozos" / "x" / "meta.json").write_text('{"texto": "t", "piezas": []}', encoding="utf-8")
    idx = SpliceIndex(mine, shared)
    assert idx.values == {("nombre", "med", "ana")} and idx.values_root == shared
    assert SpliceIndex(mine).values == set() and SpliceIndex(mine).values_root == mine
