"""Jugadores bot para probar partidas sin móviles.

Uso:
    .venv\\Scripts\\python tools\\bots.py [--puerto 8765] [--bots 2] [--jugadores 3]
        [--mecanicas ruleta,moneda,rival,eleccion] [--rondas N] [--continuar 2] [--nombres Mamá,Papá]

El primer bot que entra es el anfitrión: activa solo las mecánicas indicadas y empieza la partida
cuando hay `--jugadores` jugadores (bots + los que entren desde el navegador). Los bots giran la
ruleta, lanzan la moneda o eligen la primera categoría ofrecida. Envían una respuesta
válida para cada etapa usando la información que recibe el móvil.
El bot anfitrión continúa las instrucciones y el desempate. En resultados y tablero
continúa el siguiente bot que elige, o el anfitrión si el siguiente es una persona.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random

import websockets

BOT_NAMES: set[str] = set()  # names the bots joined with (to tell them from people)
PENDING: set[asyncio.Task] = set()  # referencias para que no se recojan las tareas
ALL = ["ruleta", "moneda", "rival", "eleccion"]
COLORS = ["#4dabf7", "#51cf66", "#9c8cff", "#ffa94d", "#3bc9db"]


async def bot(n: int, args: argparse.Namespace) -> None:
    """Conecta un bot y juega hasta que se cierre la conexión."""
    url = f"ws://localhost:{args.puerto}/ws/phone"
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"t": "hello", "token": None}))
        async for raw in ws:
            msg = json.loads(raw)
            if msg["t"] == "state":
                lobby = msg["state"]
                break
        else:
            return
        names = lobby.get("availableNames") or []
        name = args.nombres[n] if n < len(args.nombres) else next(iter(names), "")
        if name not in names:
            print(f"[bot {n + 1}] Nombre no disponible: {name or 'ninguno'}.")
            return
        taken = set(lobby["takenColors"])
        colors = COLORS + [entry["color"] for entry in lobby["palette"]]
        color = next((candidate for candidate in colors if candidate not in taken), None)
        if color is None:
            print(f"[bot {n + 1}] No quedan colores disponibles.")
            return
        await ws.send(json.dumps({"t": "join", "name": name, "color": color,
                                  "avatar": {"kind": "icon", "value": "gato"}}))
        me = None
        configured = started = False
        acted: set[str] = set()
        seen_match = picked = False
        last_choice: dict | None = None
        done_rounds = 0
        answered: set[tuple] = set()
        continued: set[tuple] = set()
        async for raw in ws:
            msg = json.loads(raw)
            if msg["t"] == "joined":
                me = msg["id"]
                BOT_NAMES.add(name)
            if msg["t"] == "error":
                print(f"[bot {n + 1}] error: {msg.get('msg')}")
                if me is None:
                    return
            if msg["t"] != "state" or me is None:
                continue
            s, now = msg["state"], msg["now"]
            phase = s.get("phase")
            if phase == "finished" or (phase == "lobby" and seen_match):
                return
            if phase != "lobby":
                seen_match = True
            if phase == "picking" and not picked:
                picked = True
                await ws.send(json.dumps({"t": "picks", **pick_categories(s.get("categories", []))}))
            choice = s.get("choice") or {}
            if phase == "choosing" and choice.get("result"):
                last_choice = choice
            elif last_choice and phase in ("reading", "answering"):
                if n == 0:
                    names = {p["id"]: p.get("name") for p in s.get("players", [])}
                    c = last_choice
                    print(f"mecánica={c['mechanic']} actor={names.get(c.get('actorId'))} "
                          f"chooser={names.get(c.get('chooserId'))} resultado={c['result']} "
                          f"outcome={c.get('outcome') or '-'} ofrecidas={len(c.get('offered') or [])}", flush=True)
                last_choice = None
                done_rounds += 1
            host = s.get("hostId") == me
            if phase == "lobby" and host and not configured:
                configured = True
                active = set(s.get("settings", {}).get("mechanics", ALL))
                for mech in ALL:
                    if (mech in active) != (mech in args.mecanicas):
                        await ws.send(json.dumps({"t": "settings", "changes": {"toggleMechanic": mech}}))
            if phase == "lobby" and host and not started and len(s.get("players", [])) >= args.jugadores:
                started = True
                await asyncio.sleep(1)
                await ws.send(json.dumps({"t": "start"}))
            key = f"{s.get('round')}-{choice.get('introUntil')}"
            if (phase == "choosing" and choice.get("actorId") == me
                    and not choice.get("result") and not s.get("paused") and key not in acted):
                acted.add(key)
                wait = max(0.0, choice["introUntil"] - now) + 0.1
                task = asyncio.create_task(act(ws, choice, wait))
                PENDING.add(task)
                task.add_done_callback(PENDING.discard)
            question = s.get("question") or {}
            qkey = (question.get("key"), question.get("number"), question.get("stage"))
            if should_answer(s, me) and qkey not in answered:
                answered.add(qkey)
                if question["type"] == "memoria":
                    ready_at = question["openAt"] + question["data"]["duration"]
                    await asyncio.sleep(max(0, ready_at - now))
                await ws.send(json.dumps({"t": "answer", "value": answer_for(question, n)}))
            nkey = (phase, question.get("key"), s.get("round", {}).get("question"))
            if host and args.rondas and phase == "reveal" and done_rounds >= args.rondas:
                await ws.send(json.dumps({"t": "lobby"}))
                return
            if can_continue(s, me) and nkey not in continued:
                continued.add(nkey)
                await press_continue(ws, args.continuar)


def pick_categories(categories: list[dict]) -> dict:
    """Mensaje `picks`: estrella y peor distintas al azar, y una especialidad (o None)."""
    normal = [c["id"] for c in categories if c.get("enabled") and not c.get("specialist") and not c.get("special")]
    special = [c["id"] for c in categories if c.get("enabled") and c.get("specialist") and not c.get("special")]
    star, worst = random.sample(normal, 2) if len(normal) >= 2 else (None, None)
    return {"star": star, "worst": worst, "specialist": random.choice(special) if special else None}


def should_answer(state: dict, player: str) -> bool:
    question = state.get("question") or {}
    return (
        state["phase"] == "answering" and not state.get("paused")
        and state.get("participant") and not state.get("exempt") and not state.get("myAnswer")
        and (question.get("stage") != "subject" or question.get("subject") == player)
        and (question.get("stage") != "guess" or question.get("subject") != player)
    )


def can_continue(state: dict, player: str) -> bool:
    phase = state["phase"]
    question = state.get("question") or {}
    if state.get("paused") or not state.get("canContinue"):
        return False
    if phase in ("briefing", "tiebreak"):
        return state.get("hostId") == player
    if not ((phase == "reveal" and question.get("family"))
            or (phase == "interlude" and state.get("waitingNext"))):
        return False
    chooser = state.get("nextChooser")
    bots = {p["id"] for p in state.get("players", []) if p.get("name", "") in BOT_NAMES}
    return chooser == player or (chooser not in bots and state.get("hostId") == player)


def answer_for(q: dict, n: int = 0) -> object:
    """Valor de respuesta válido según el tipo y la etapa de la pregunta."""
    d = q.get("data") or {}
    kind = q.get("type")
    if kind == "slider":
        return d["min"] + (d["max"] - d["min"]) / 2
    if kind == "rango":
        return [d["min"], min(d["max"], d["min"] + d["step"])]
    if kind == "mapa":
        return {"lat": 40.4, "lng": -3.7}
    if kind == "senala":
        if d.get("rows"):
            return 0
        return {"x": .5, "y": .5}
    if kind == "cronologia":
        return list(range(len(d["cards"])))
    if kind == "parejas":
        return list(range(len(d["right"])))
    if kind == "clasifica":
        return [i % 2 for i, _ in enumerate(d["cards"])]
    if kind == "mentiroso" and q["stage"] == "inventar":
        return f"Una respuesta inventada por el bot {n + 1}"
    if d.get("confirm"):
        return 0
    return next(i for i, _ in enumerate(d["options"]) if i not in d.get("disabled", []))


async def press_continue(ws: websockets.ClientConnection, wait: float) -> None:
    """Espera `wait` segundos y pulsa «Continuar»."""
    await asyncio.sleep(wait)
    await ws.send(json.dumps({"t": "next"}))


async def act(ws: websockets.ClientConnection, choice: dict, wait: float = 0.0) -> None:
    """Espera `wait` segundos y gira, lanza o elige según la mecánica."""
    await asyncio.sleep(wait)
    if choice["mechanic"] in ("ruleta", "moneda"):
        await ws.send(json.dumps({"t": "spin"}))
    else:
        await ws.send(json.dumps({"t": "choose", "category": choice["offered"][0]}))


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--puerto", type=int, default=8765)
    p.add_argument("--bots", type=int, default=2)
    p.add_argument("--jugadores", type=int, default=2)
    p.add_argument("--mecanicas", default=",".join(ALL))
    p.add_argument("--rondas", type=int, default=0)
    p.add_argument("--continuar", type=float, default=2.0, help="segundos antes de pulsar Continuar")
    p.add_argument("--nombres", default="", help="nombres del juego separados por comas (si se omiten, se eligen entre los disponibles)")
    args = p.parse_args()
    args.nombres = [n.strip() for n in args.nombres.split(",") if n.strip()]
    args.mecanicas = args.mecanicas.split(",")
    tasks = []
    for n in range(args.bots):
        tasks.append(asyncio.create_task(bot(n, args)))
        await asyncio.sleep(0.5)
    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
