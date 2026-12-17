"""Run three phone bots through each new plugin using the WebSocket protocol."""

from contextlib import ExitStack
from importlib.util import module_from_spec, spec_from_file_location
from types import SimpleNamespace
import tomllib

import pytest
from starlette.testclient import TestClient

from familygame import server
from familygame.config import AppConfig
from test_server import _join, recv_until
from familygame.game.players import FAMILY_NAMES


CASES = (
    "votacion", "mentiroso", "conexion", "infiltrado",
    "cronologia", "parejas", "clasifica", "pistas", "senala", "oculta", "audio", "memoria",
)


def next_state(phone, predicate):
    for _ in range(60):
        event = phone.receive_json()
        assert event["t"] != "error", event
        if event["t"] == "state" and predicate(event["state"]):
            return event["state"]
    raise AssertionError("El servidor no alcanzó el estado esperado")


@pytest.mark.parametrize("kind", CASES)
def test_three_bots_complete_new_question(root, tmp_path, monkeypatch, kind):
    spec = spec_from_file_location("party_bots", root / "tools" / "bots.py")
    bots = module_from_spec(spec)
    spec.loader.exec_module(bots)
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(server, "time", SimpleNamespace(time=lambda: clock.now))
    monkeypatch.setattr(server, "TICK_SECONDS", .01)

    paths = server.Paths.from_root(root)
    paths.data = tmp_path / "data"
    paths.questions = tmp_path / "preguntas"
    paths.questions.mkdir()
    for source in (root / "preguntas").glob("*.toml"):
        if source.name.startswith("_"):
            continue
        chunks = source.read_text(encoding="utf-8-sig").split("[[pregunta]]")
        found = [chunk for chunk in chunks[1:]
                 if tomllib.loads("[[pregunta]]" + chunk)["pregunta"][0].get("tipo") == kind]
        if found:
            (paths.questions / source.name).write_text(
                chunks[0] + "[[pregunta]]" + found[0], encoding="utf-8",
            )
            break
    else:
        pytest.fail(f"Falta una pregunta del tipo {kind}")

    app = server.create_app(AppConfig(remember_questions=False), paths, check_internet=False)
    with TestClient(app) as client, ExitStack() as stack:
        monkeypatch.setattr(bots, "BOT_NAMES", set(FAMILY_NAMES[:3]))
        connections = [_join(client, stack, name, bots.COLORS[i]) for i, name in enumerate(FAMILY_NAMES[:3])]
        host = connections[0][0]
        for mechanic in ("ruleta", "moneda", "rival"):
            host.send_json({"t": "settings", "changes": {"toggleMechanic": mechanic}})
        host.send_json({"t": "start"})
        choosing = next_state(host, lambda state: state["phase"] == "choosing")
        clock.now = choosing["deadline"] + .01
        chosen = next_state(host, lambda state: state["phase"] == "choosing" and state["choice"]["result"])
        clock.now = chosen["deadline"] + .01
        briefing = next_state(host, lambda state: state["phase"] == "briefing")
        assert bots.can_continue(briefing, connections[0][2]["id"])
        host.send_json({"t": "next"})
        reading = next_state(host, lambda state: state["phase"] == "reading")
        clock.now = reading["deadline"] + .01

        stages = {
            "mentiroso": ["inventar", "votar"], "infiltrado": ["pistas", "votar"],
            "conexion": ["elegir"], "votacion": ["votar"],
        }.get(kind, [""])
        for stage in stages:
            for i, (phone, _, joined) in enumerate(connections):
                state = next_state(phone, lambda state: state["phase"] == "answering"
                                   and state["question"]["stage"] == stage)
                assert bots.should_answer(state, joined["id"])
                question = state["question"]
                if kind == "memoria":
                    clock.now = question["openAt"] + question["data"]["duration"] + .01
                message = {"t": "answer", "value": bots.answer_for(question, i),
                           "readingId": question["readingId"], "stage": stage}
                if i == 0 and kind == "mentiroso":
                    for stale in ({"readingId": "anterior"}, {"stage": "inventar" if stage == "votar" else "votar"},
                                  {"t": "unavailable", "readingId": "anterior"}):
                        phone.send_json({**message, **stale})
                        assert "descartado" in recv_until(phone, "error")["msg"]
                    phone.send_json({"t": "answer", "value": message["value"]})
                    assert "descartado" in recv_until(phone, "error")["msg"]
                phone.send_json(message)
        reveal = next_state(host, lambda state: state["phase"] == "reveal")
        assert len(reveal["reveal"]["answers"]) == 3
        for phone, _, joined in connections:
            state = reveal if phone is host else next_state(phone, lambda s: s["phase"] == "reveal")
            if bots.can_continue(state, joined["id"]):
                phone.send_json({"t": "next"})
                break
        else:
            pytest.fail("No hubo un bot autorizado a continuar la revelación")
        interlude = next_state(host, lambda state: state["phase"] == "interlude")
        clock.now = (interlude["deadline"] or clock.now) + .01
        waiting = next_state(host, lambda state: state["waitingNext"])
        assert waiting["deadline"] is None

        eligible = []
        for phone, _, joined in connections:
            state = waiting if phone is host else next_state(phone, lambda s: s["waitingNext"])
            if bots.can_continue(state, joined["id"]):
                eligible.append(phone)
        assert len(eligible) == 1
        eligible[0].send_json({"t": "next"})
        next_state(host, lambda state: state["phase"] == "choosing")
