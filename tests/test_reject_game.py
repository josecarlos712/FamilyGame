"""Game and editor share the same local quarantine."""
import asyncio

import pytest

from familygame.config import AppConfig
from familygame.game.engine import GameError
from familygame.game.players import PALETTE_COLORS
from familygame.server import GameServer, Paths
from test_review_bank import queue


@pytest.mark.parametrize("settled", [False, True])
def test_reject_in_game_and_restore_in_editor(root, tmp_path, queue, settled):
    _, editor, _, path = queue
    paths = Paths.from_root(root)
    paths.data = tmp_path / "data"
    paths.questions = path.parent
    server = GameServer(AppConfig(remember_questions=False, check_internet=False), paths, False)
    g = server.game
    ids = [g.join(n, PALETTE_COLORS[i], {"kind": "icon", "value": "gato"}, 1).id
           for i, n in enumerate(["Mamá", "Papá"])]
    g.settings.picks = False
    g.start(ids[0], 2)
    cat = g.library.categories["ciencia"]
    q = cat.questions[0]
    g._start_question(cat, q, ids, 3, False)
    if settled:
        g.skip_wait(ids[0], 4)
        g.tick(g.deadline)
        for pid in ids:
            g.submit_answer(pid, 0, g.current.open_at + 1)
        g.tick(g.current.open_at + 2)
        assert g.phase == "reveal"
    points = [g.players[pid].points for pid in ids]
    class Phone:
        async def send_json(self, msg):
            pass
        async def send_text(self, msg):
            pass
    host, guest = Phone(), Phone()
    server.phones = {host: ids[0], guest: ids[1]}
    msg = dict(t="rejectQuestion", category=cat.id, reason="Revisar el dato",
               readingId=g.current.reading_id, settled=settled)
    with pytest.raises(GameError):
        asyncio.run(server.handle_phone(guest, msg))
    with pytest.raises(GameError):
        asyncio.run(server.handle_phone(host, dict(msg, readingId="otra")))
    assert not editor.pending()
    asyncio.run(server.handle_phone(host, dict(msg, t="reviewPause")))
    assert g.paused and g.paused_reason == "review"
    asyncio.run(server.handle_phone(host, msg))
    asyncio.run(server.handle_phone(host, dict(msg, t="reviewResume")))
    assert not g.paused
    assert q not in cat.questions
    assert [g.players[pid].points for pid in ids] == points
    assert g.phase == ("reveal" if settled else "choosing")
    assert editor.pending()[0]["key"] == q.key
    g.back_to_lobby(ids[0])
    server.reload_questions(ids[0])
    assert not any(x.key == q.key for x in g.library.categories[cat.id].questions)
    editor.resolve(q.key, "restore")
    server.reload_questions(ids[0])
    assert any(x.key == q.key for x in g.library.categories[cat.id].questions)
