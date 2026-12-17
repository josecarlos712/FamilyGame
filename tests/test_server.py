"""Server: routes, asset safety and the WebSocket protocol."""

from __future__ import annotations

import base64
import contextlib
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from familygame.config import AppConfig
from familygame.server import Paths, create_app, decode_photo
from familygame.game.engine import GameError

JPEG = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 100).decode()


@pytest.fixture
def client(root: Path, tmp_path: Path) -> TestClient:
    paths = Paths.from_root(root)
    paths.data = tmp_path  # keep the question history out of the repo
    paths.music = tmp_path / "musica"
    paths.music.mkdir()
    (paths.music / "Tema_de_prueba.mp3").write_bytes(b"ID3" + b"0" * 64)
    (paths.music / "Otro_tema.mp3").write_bytes(b"ID3" + b"1" * 64)
    (paths.music / "notas.txt").write_text("no es audio", encoding="utf-8")
    config = AppConfig()
    config.timing.choose = 0.1  # the engine acts for the chooser right after the intro
    app = create_app(config, paths, check_internet=False)
    with TestClient(app) as c:
        yield c


def recv_until(ws, kind: str, limit: int = 20) -> dict:
    for _ in range(limit):
        msg = ws.receive_json()
        if msg["t"] == kind:
            return msg
    raise AssertionError(f"no llegó {kind}")


def test_pages_and_assets(client: TestClient) -> None:
    assert client.get("/").status_code == 200
    assert client.get("/tv").status_code == 200
    assert client.get("/qr.svg").headers["content-type"].startswith("image/svg")
    assert client.get("/qtypes/test/tv.js").status_code == 200
    assert client.get("/qtypes/test/type.py").status_code == 404  # python source not served
    assert client.get("/qtypes/test/..%2F..%2Fconfig.toml").status_code == 404
    assert client.get("/media/../config.toml").status_code == 404
    assert client.get("/static/icons/gato.svg").status_code == 200
    info = client.get("/api/info").json()
    assert "test" in info["types"] and "gato" in info["icons"]


def test_photo_validation() -> None:
    raw, mime = decode_photo(JPEG)
    assert mime == "image/jpeg" and raw.startswith(b"\xff\xd8")
    with pytest.raises(GameError):
        decode_photo("data:image/jpeg;base64," + base64.b64encode(b"<svg>").decode())
    with pytest.raises(GameError):
        decode_photo("data:text/html;base64,AAAA")


def test_join_start_and_answer_over_websockets(client: TestClient) -> None:
    with client.websocket_connect("/ws/tv") as tv, client.websocket_connect("/ws/phone") as phone:
        assert recv_until(tv, "welcome")["joinUrl"].startswith("http://")
        phone.send_json({"t": "hello", "token": None})
        assert recv_until(phone, "welcome")["id"] is None
        phone.send_json({"t": "join", "name": "Mamá", "color": "#ff6b6b",
                         "avatar": {"kind": "photo", "data": JPEG}})
        joined = recv_until(phone, "joined")
        state = recv_until(phone, "state")["state"]
        assert state["me"]["name"] == "Mamá" and state["me"]["host"]
        assert client.get(state["me"]["avatar"]["url"]).content.startswith(b"\xff\xd8")

        phone.send_json({"t": "join", "name": "Otra", "color": "#ffa94d", "avatar": {"kind": "icon", "value": "gato"}})
        assert "Ya estás" in recv_until(phone, "error")["msg"]

        for mech in ("ruleta", "moneda", "rival"):
            phone.send_json({"t": "settings", "changes": {"toggleMechanic": mech}})
        phone.send_json({"t": "start"})
        for _ in range(20):
            state = recv_until(phone, "state")["state"]
            if state["phase"] == "choosing":
                break
        assert state["offered"] and state["choice"]["mechanic"] == "eleccion"
        phone.send_json({"t": "choose", "category": state["offered"][0]})
        assert "Espera" in recv_until(phone, "error")["msg"]  # still in the announcement
        for _ in range(100):  # the engine picks for Mamá once the announcement and the wait are over
            state = recv_until(phone, "state")["state"]
            if state["phase"] == "briefing":
                assert state["question"]["rules"] and "prompt" not in state["question"]
                phone.send_json({"t": "next"})
            if state["phase"] in ("reading", "answering"):
                break
        assert state["phase"] in ("reading", "answering")
        for _ in range(20):
            tv_state = recv_until(tv, "state")["state"]
            if tv_state["phase"] in ("reading", "answering"):
                break
        assert tv_state["players"][0]["name"] == "Mamá"

    # reconnect with the token
    with client.websocket_connect("/ws/phone") as phone:
        phone.send_json({"t": "hello", "token": joined["token"]})
        assert recv_until(phone, "welcome")["id"] == joined["id"]


def test_garbage_messages_do_not_crash(client: TestClient) -> None:
    with client.websocket_connect("/ws/phone") as phone:
        phone.send_text("no es json")
        assert recv_until(phone, "error")
        phone.send_json({"t": "start"})
        assert "Primero" in recv_until(phone, "error")["msg"]
        phone.send_json(["lista"])
        assert recv_until(phone, "error")


def test_config_local_overrides_config(tmp_path):
    """config.local.toml (git-ignored) overrides config.toml, e.g. for the Maps key."""
    from familygame.config import load_config

    (tmp_path / "config.toml").write_text('[mapas]\ngoogle_maps_api_key = ""\n[servidor]\npuerto = 8765\n', encoding="utf-8")
    (tmp_path / "config.local.toml").write_text('[mapas]\ngoogle_maps_api_key = "abc"\n', encoding="utf-8")
    cfg = load_config(tmp_path / "config.toml")
    assert cfg.google_maps_api_key == "abc"
    assert cfg.port == 8765


def test_saved_match_survives_a_restart(root: Path, tmp_path: Path) -> None:
    paths = Paths.from_root(root)
    paths.data = tmp_path
    config = AppConfig()
    config.timing.choose = 0.1  # the engine acts for the chooser right after the intro
    app = create_app(config, paths, check_internet=False)
    with TestClient(app) as c, c.websocket_connect("/ws/phone") as phone:
        phone.send_json({"t": "hello", "token": None})
        recv_until(phone, "welcome")
        phone.send_json({"t": "join", "name": "Mamá", "color": "#ff6b6b", "avatar": {"kind": "photo", "data": JPEG}})
        token = recv_until(phone, "joined")["token"]
        for mech in ("ruleta", "moneda", "rival"):
            phone.send_json({"t": "settings", "changes": {"toggleMechanic": mech}})
        phone.send_json({"t": "start"})
        recv_until(phone, "state")
        phone.send_json({"t": "save"})
        for _ in range(20):
            state = recv_until(phone, "state")["state"]
            if state["phase"] == "lobby" and state["saved"]:
                break
        assert state["saved"]["players"] == ["Mamá"]
    assert (tmp_path / "partida_guardada.json").is_file()

    app2 = create_app(AppConfig(), paths, check_internet=False)  # "restart"
    with TestClient(app2) as c2, c2.websocket_connect("/ws/phone") as phone:
        phone.send_json({"t": "hello", "token": token})
        assert recv_until(phone, "welcome")["id"] is not None  # the phone gets Mamá back
        phone.send_json({"t": "resume"})
        for _ in range(20):
            state = recv_until(phone, "state")["state"]
            if state["phase"] == "choosing":
                break
        assert state["phase"] == "choosing" and state["saved"] is None
        assert c2.get(state["me"]["avatar"]["url"]).content.startswith(b"\xff\xd8")  # photo restored
    assert not (tmp_path / "partida_guardada.json").exists()


def _join(c: TestClient, stack, name: str, color: str):
    phone = stack.enter_context(c.websocket_connect("/ws/phone"))
    phone.send_json({"t": "hello", "token": None})
    welcome = recv_until(phone, "welcome")
    phone.send_json({"t": "join", "name": name, "color": color, "avatar": {"kind": "icon", "value": "gato"}})
    joined = recv_until(phone, "joined")
    return phone, welcome, joined


def _state(phone, until=lambda s: True) -> dict:
    for _ in range(40):
        state = recv_until(phone, "state")["state"]
        if until(state):
            return state
    raise AssertionError("state not reached")


def test_leave_come_back_by_address_kick_pause_and_autosave(root: Path, tmp_path: Path) -> None:
    paths = Paths.from_root(root)
    paths.data = tmp_path
    config = AppConfig()
    config.timing.choose = 0.1  # the engine acts for the chooser right after the intro
    app = create_app(config, paths, check_internet=False)
    with TestClient(app) as c, contextlib.ExitStack() as stack:
        ana, _, ana_j = _join(c, stack, "Mamá", "#ff6b6b")
        luis, _, luis_j = _join(c, stack, "Papá", "#4dabf7")
        ana.send_json({"t": "start"})
        _state(ana, lambda s: s["phase"] == "choosing")
        assert (tmp_path / "autoguardado.json").is_file()  # autosave at the question boundary

        luis.send_json({"t": "leave"})  # Papá leaves mid-match
        state = _state(ana, lambda s: s["away"])
        assert [p["name"] for p in state["players"]] == ["Mamá"] and state["away"][0]["reason"] == "left"
        luis.close()

        again = stack.enter_context(c.websocket_connect("/ws/phone"))  # same address, new phone session, no token
        again.send_json({"t": "hello", "token": None})
        welcome = recv_until(again, "welcome")
        assert [x["name"] for x in welcome["claimable"]] == ["Papá"]  # recognised by address
        assert "Papá" not in _state(again)["availableNames"]
        again.send_json({"t": "join", "name": "Papá", "color": "#ffa94d",
                         "avatar": {"kind": "icon", "value": "gato"}})
        assert "reservado" in recv_until(again, "error")["msg"]
        again.send_json({"t": "claim", "player": welcome["claimable"][0]["id"]})
        assert recv_until(again, "joined")["id"] == luis_j["id"]
        assert not _state(ana, lambda s: not s["away"])["away"]

        ana.send_json({"t": "pause"})  # anyone pauses; only the host resumes an automatic pause
        assert _state(ana, lambda s: s["paused"])["pausedReason"] == "manual"
        again.send_json({"t": "unpause"})
        assert "anfitrión" in recv_until(again, "error")["msg"]
        ana.send_json({"t": "unpause"})
        assert not _state(ana, lambda s: not s["paused"])["paused"]

        ana.send_json({"t": "kick", "player": luis_j["id"]})  # the host kicks Papá: no automatic recognition
        _state(ana, lambda s: s["away"] and s["away"][0]["reason"] == "kicked")
        fresh = stack.enter_context(c.websocket_connect("/ws/phone"))
        fresh.send_json({"t": "hello", "token": None})
        assert recv_until(fresh, "welcome")["claimable"] == []
        stale = stack.enter_context(c.websocket_connect("/ws/phone"))
        stale.send_json({"t": "hello", "token": luis_j["token"]})
        assert recv_until(stale, "welcome")["kicked"] is True  # his phone is told, and keeps the token
        ana.send_json({"t": "readmit", "player": luis_j["id"]})
        stale.send_json({"t": "hello", "token": luis_j["token"]})
        assert recv_until(stale, "welcome")["id"] == luis_j["id"]  # the host brought him back


def test_same_player_in_two_tabs_gets_a_notice(client: TestClient) -> None:
    with client.websocket_connect("/ws/phone") as first:
        first.send_json({"t": "hello", "token": None})
        recv_until(first, "welcome")
        first.send_json({"t": "join", "name": "Mamá", "color": "#ff6b6b", "avatar": {"kind": "icon", "value": "gato"}})
        token = recv_until(first, "joined")["token"]
        with client.websocket_connect("/ws/phone") as second:
            second.send_json({"t": "hello", "token": token})
            assert recv_until(second, "welcome")["id"] is not None
            recv_until(first, "replaced")  # the older tab is told to step aside


def test_host_picks_pauses_and_favourites_music(client: TestClient) -> None:
    assert client.get("/music/Tema_de_prueba.mp3").content.startswith(b"ID3")
    assert client.get("/music/notas.txt").status_code == 404
    assert client.get("/music/..%2F..%2Fconfig.toml").status_code == 404
    with client.websocket_connect("/ws/phone") as host, client.websocket_connect("/ws/phone") as guest:
        for ws, name, color in ((host, "Mamá", "#ff6b6b"), (guest, "Papá", "#ffa94d")):
            ws.send_json({"t": "hello", "token": None})
            recv_until(ws, "welcome")
            ws.send_json({"t": "join", "name": name, "color": color, "avatar": {"kind": "icon", "value": "gato"}})
            recv_until(ws, "joined")
        host.send_json({"t": "music"})
        listing = recv_until(host, "music")
        assert [t["id"] for t in listing["tracks"]] == ["", "Otro_tema.mp3", "Tema_de_prueba.mp3"]
        assert listing["tracks"][2]["name"] == "Tema de prueba" and listing["favorites"] == []

        guest.send_json({"t": "music"})
        assert "anfitrión" in recv_until(guest, "error")["msg"]
        guest.send_json({"t": "settings", "changes": {"track": "Tema_de_prueba.mp3"}})
        assert recv_until(guest, "error")

        host.send_json({"t": "settings", "changes": {"track": "../config.toml"}})
        assert "canción" in recv_until(host, "error")["msg"]
        host.send_json({"t": "settings", "changes": {"track": "Tema_de_prueba.mp3", "music": True}})
        for _ in range(20):
            st = recv_until(host, "state")["state"]["settings"]
            if st["track"]:
                break
        assert st["track"] == "Tema_de_prueba.mp3" and st["music"] is True
        host.send_json({"t": "settings", "changes": {"music": False}})  # pause
        for _ in range(20):
            st = recv_until(host, "state")["state"]["settings"]
            if not st["music"]:
                break
        assert st["music"] is False and st["track"] == "Tema_de_prueba.mp3"
        host.send_json({"t": "settings", "changes": {"music": True}})

        # the song ends on two TVs: the server moves on once, to the other song
        play = st["trackPlay"]
        with client.websocket_connect("/ws/tv") as tv1, client.websocket_connect("/ws/tv") as tv2:
            recv_until(tv1, "welcome")
            recv_until(tv2, "welcome")
            tv1.send_json({"t": "ended", "track": "Tema_de_prueba.mp3", "play": play})
            tv2.send_json({"t": "ended", "track": "Tema_de_prueba.mp3", "play": play})
            tv2.send_text("basura")
            for _ in range(20):
                st = recv_until(host, "state")["state"]["settings"]
                if st["track"] != "Tema_de_prueba.mp3":
                    break
            assert st["track"] == "Otro_tema.mp3" and st["trackPlay"] == play + 1
            tv1.send_json({"t": "ended", "track": "Otro_tema.mp3", "play": play + 1})
            for _ in range(20):
                st = recv_until(host, "state")["state"]["settings"]
                if st["trackPlay"] == play + 2:
                    break
            assert st["track"] == "Tema_de_prueba.mp3"
        assert client.app.state.server.game.settings.track_play == play + 2  # tv2's report was ignored

        host.send_json({"t": "musicFav", "track": "Tema_de_prueba.mp3"})
        assert recv_until(host, "music")["favorites"] == ["Tema_de_prueba.mp3"]
    server = client.app.state.server
    assert server.music.last_track == "Tema_de_prueba.mp3"
    stored = (server.paths.data / "musica.json").read_text(encoding="utf-8")
    assert "Tema_de_prueba.mp3" in stored


def test_static_files_are_revalidated(client: TestClient) -> None:
    """A phone must not keep an old phone.js (new menu options would not show)."""
    res = client.get("/static/js/phone.js")
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-cache"


def test_family_names_are_validated_for_join_and_edit(client: TestClient) -> None:
    with contextlib.ExitStack() as stack:
        host, _, _ = _join(client, stack, "Mamá", "#ff6b6b")
        guest = stack.enter_context(client.websocket_connect("/ws/phone"))
        guest.send_json({"t": "hello", "token": None})
        recv_until(guest, "welcome")
        assert _state(guest)["availableNames"] == ["Papá", "Jose Carlos", "Alejandro", "Jesús"]
        payload = {"color": "#4dabf7", "avatar": {"kind": "icon", "value": "gato"}}
        guest.send_json({"t": "join", "name": "Visitante", **payload})
        assert "de la lista" in recv_until(guest, "error")["msg"]
        guest.send_json({"t": "join", "name": "Mamá", **payload})
        assert "Ya hay alguien" in recv_until(guest, "error")["msg"]
        guest.send_json({"t": "join", "name": "Papá", **payload})
        recv_until(guest, "joined")
        assert _state(guest, lambda s: s["me"])["availableNames"] == ["Papá", "Jose Carlos", "Alejandro", "Jesús"]
        guest.send_json({"t": "profile", "name": "Mamá", **payload})
        assert "Ya hay alguien" in recv_until(guest, "error")["msg"]
        guest.send_json({"t": "profile", "name": "Jesús", **payload})
        assert _state(host, lambda s: "Jesús" not in s["availableNames"])["availableNames"] == [
            "Mamá", "Papá", "Jose Carlos", "Alejandro",
        ]
