"""Tests for tools/voz_noche.py with fakes (no subprocess, sleeping or GPU)."""

from __future__ import annotations

import importlib.util
import os
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from familygame.host.readings import Reading

_spec = importlib.util.spec_from_file_location("voz_noche", Path(__file__).parents[1] / "tools" / "voz_noche.py")
vn = importlib.util.module_from_spec(_spec)
sys.modules["voz_noche"] = vn
_spec.loader.exec_module(vn)

PAUSE = [((5, 30), (6, 15))]


def D(h: int, m: int = 0, day: int = 1) -> datetime:
    return datetime(2026, 1, day, h, m)


def reading(cat: str, n: int, tmp: Path, text: str | None = None, real: bool = False) -> Reading:
    return Reading(f"{cat}:{n}", text or f"Pregunta {chr(97 + n)} de prueba", f"{n}.mp3", tmp / cat / f"{n}.mp3", real)


@pytest.mark.parametrize("text,ok", [
    ("¿Qué canción pegó en 1996?", False), ("Rocky III", False), ("LIC", False),
    ("¿Cuánto es 2+2?", False), ("¿Quién pintó Las Meninas?", True), ("", False), ("a\nb", False),
    ("Áreas y Ñoños", True),
])
def test_is_clean(text: str, ok: bool) -> None:
    assert vn.is_clean(text) is ok


def test_round_robin(tmp_path: Path) -> None:
    rs = [reading("a", 1, tmp_path), reading("a", 2, tmp_path), reading("a", 3, tmp_path),
          reading("b", 1, tmp_path), reading("c", 1, tmp_path), reading("c", 2, tmp_path)]
    assert [r.key for r in vn.round_robin(rs)] == ["a:1", "b:1", "c:1", "a:2", "c:2", "a:3"]


def test_schedule() -> None:
    hasta = vn.next_occurrence(D(22), (9, 0))
    assert hasta == D(9, day=2)  # crosses midnight
    assert vn.next_occurrence(D(7), (9, 0)) == D(9)
    assert vn.pause_end(D(5, 45, 2), PAUSE) == D(6, 15, 2)
    assert vn.pause_end(D(6, 15, 2), PAUSE) is None  # resume after the pause
    assert vn.next_stop(D(23), hasta, PAUSE) == D(5, 30, 2)
    assert vn.next_stop(D(6, 15, 2), hasta, PAUSE) == hasta
    assert vn.pause_end(D(0, 30, 2), [((23, 0), (1, 0))]) == D(1, 0, 2)  # pause crossing midnight


class Proc:
    """Fake process that writes files as the clock advances."""

    def __init__(self, clock: list[datetime], out_dir: Path, steps: list[int], finish: bool) -> None:
        self.pid, self.clock, self.out_dir, self.steps, self.finish = 7, clock, out_dir, steps, finish
        self.polls = 0

    def poll(self) -> int | None:
        if self.polls < len(self.steps):
            f = self.out_dir / f"es_{self.steps[self.polls]:03d}.mp3"
            f.write_bytes(b"x" * 2000)
            os.utime(f, (1000 + self.polls, 1000 + self.polls))
        self.polls += 1
        return 0 if self.finish and self.polls > len(self.steps) else None


def make_night(tmp_path: Path, readings: dict[str, Reading], clock: list[datetime], procs: list, **kw) -> tuple:
    killed: list[int] = []

    def popen(cmd, stdout=None, stderr=None):  # noqa: ANN001
        out_dir = Path(cmd[cmd.index("-o") + 1])
        assert cmd[1:3] == ["--voice", "familygame_narradora"]
        return Proc(clock, out_dir, *procs.pop(0))

    def sleep(s: float) -> None:
        clock[0] += timedelta(seconds=s)

    night = vn.Night(
        hasta=kw.get("hasta", D(9, day=2)), pauses=kw.get("pauses", []), tanda=kw.get("tanda", 150), tts="tts",
        data=tmp_path / "data", get_readings=lambda: readings,
        now=lambda: clock[0], sleep=sleep, gpu_used=kw.get("gpu", lambda: 100), popen=popen,
        kill=killed.append, trim=lambda s, d: (d.write_bytes(s.read_bytes()) or True),
    )
    return night, killed


def test_place_mapping_and_failures(tmp_path: Path) -> None:
    rs = {r.key: r for r in (reading("a", i, tmp_path) for i in range(3))}
    clock = [D(23)]
    # line 2 is never produced; process finishes normally
    night, killed = make_night(tmp_path, rs, clock, [([1, 3], True)] * 5, tanda=3)
    assert night.batch(list(rs.values()), D(23, 59)) == 2
    assert (tmp_path / "a" / "0.mp3").is_file() and (tmp_path / "a" / "2.mp3").is_file()
    assert not (tmp_path / "a" / "1.mp3").exists()
    assert night.fails() == {"pregunta:a:1": 1}
    assert night.placed["a"] == 2 and not killed


def test_skip_after_two_failures(tmp_path: Path) -> None:
    rs = {"a:1": reading("a", 1, tmp_path), "a:2": reading("a", 2, tmp_path)}
    pending, _ = vn.load_pending(rs, {"pregunta:a:1": 2})
    assert [r.key for r in pending] == ["a:2"]
    night, _ = make_night(tmp_path, rs, [D(23)], [([], True)] * 5)
    for _ in range(2):
        night.batch([rs["a:1"]], D(23, 59))
    assert night.fails()["pregunta:a:1"] == 2


def test_kill_at_deadline_ignores_newest(tmp_path: Path) -> None:
    rs = {r.key: r for r in (reading("a", i, tmp_path) for i in range(3))}
    clock = [D(5, 29, 2)]
    night, killed = make_night(tmp_path, rs, clock, [([1, 2], False)], pauses=PAUSE)
    n = night.batch(list(rs.values()), D(5, 30, 2))
    assert killed == [7] and clock[0] >= D(5, 30, 2)
    assert n == 1 and (tmp_path / "a" / "0.mp3").is_file() and not (tmp_path / "a" / "1.mp3").exists()
    assert night.fails() == {}  # killed batches never count failures


def test_run_pause_and_resume_and_stop(tmp_path: Path) -> None:
    rs = {r.key: r for r in (reading("a", i, tmp_path) for i in range(2))}
    clock = [D(5, 0, 2)]
    # first batch killed at 5:30 with nothing newer than one file, then resume at 6:15 and finish
    night, killed = make_night(tmp_path, rs, clock, [([1, 2], False), ([1, 2], True)], pauses=PAUSE)
    night.get_readings = lambda: {k: replace(r, real=r.path.exists()) for k, r in rs.items()}
    night.run()
    assert killed == [7]
    assert clock[0] >= D(6, 15, 2)
    assert (tmp_path / "a" / "0.mp3").is_file() and (tmp_path / "a" / "1.mp3").is_file()


def test_run_stops_after_three_empty_batches_and_waits_for_gpu(tmp_path: Path) -> None:
    rs = {"a:1": reading("a", 1, tmp_path)}
    clock = [D(23)]
    readings = iter([5000, None, 100, 100, 100, 100])
    night, _ = make_night(tmp_path, rs, clock, [([], False)] * 10, gpu=lambda: next(readings))
    # the process "exits" never; stop_at hasta is far, so shorten via hasta
    night.hasta = D(23, 30)
    night.run()
    assert clock[0] >= D(23, 2)  # waited 2 x 60 s for the GPU


def test_only_read_aloud_drops_specialist_and_orphan_readings(tmp_path: Path) -> None:
    rs = {r.key: r for r in (reading("a", 1, tmp_path), reading("a", 2, tmp_path), reading("esp", 1, tmp_path))}
    kept = vn.only_read_aloud(rs, {"a:1"})
    assert list(kept) == ["a:1"]


def test_read_aloud_keys_skip_specialist_categories() -> None:
    keys = vn.read_aloud_keys()
    cats = {k.split(":", 1)[0] for k in keys}
    assert "historia" in cats
    assert "tecnologia" not in cats and "la-que-se-avecina" not in cats


def test_without_limit_the_next_stop_is_the_pause() -> None:
    from datetime import datetime
    now = datetime(2026, 12, 18, 1, 0)
    stop = vn.next_stop(now, vn.NO_LIMIT, [vn.parse_pause("05:30-06:15")])
    assert stop == datetime(2026, 12, 18, 5, 30)
    assert vn.pause_end(datetime(2026, 12, 18, 6, 0), [vn.parse_pause("05:30-06:15")]) == datetime(2026, 12, 18, 6, 15)
