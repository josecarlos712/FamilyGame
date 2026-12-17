"""Live generation of player-name clips: debounce, filtering, GPU check, files instead of argv, failures."""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from random import Random
from types import SimpleNamespace
from typing import Any

import pytest

from familygame.config import VoiceConfig
from familygame.host.namevoice import MAX_VRAM_MIB, NameVoice
from familygame.host.presenter import Presenter, parse_lines
from familygame.host.splice import SpliceIndex

LINE = "Empieza {nombre}, que alguien tiene que romper el hielo."  # nombre in variant med_coma


class FakeTimer:
    def __init__(self, seconds: float, fn: Any) -> None:
        self.seconds, self.fn, self.started, self.cancelled = seconds, fn, False, False

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.cancelled = True


class Env:
    """A NameVoice with a fake runner, fake timers and every path in place."""

    def __init__(self, tmp_path: Path, used_mib: int | str = 100, returncodes: dict[str, int] | None = None,
                 enabled: bool = True, tools: bool = True) -> None:
        self.root = tmp_path
        (tmp_path / "tools").mkdir()
        if tools:
            (tmp_path / "tools" / "voz_cortar.py").write_text("", encoding="utf-8")
        (tmp_path / "tts.bat").write_text("", encoding="utf-8")
        (tmp_path / "py.exe").write_text("", encoding="utf-8")
        cues, _ = parse_lines({"turno": {"ruleta": {"a1": LINE}}})
        self.presenter = Presenter(cues, rng=Random(1))
        self.presenter.splice = SpliceIndex(tmp_path / "presentadora")
        self.rescans = 0
        original = self.presenter.splice.rescan

        def rescan() -> None:
            self.rescans += 1
            original()

        self.presenter.splice.rescan = rescan  # type: ignore[method-assign]
        self.calls: list[list[str]] = []
        self.used, self.returncodes = used_mib, returncodes or {}
        self.timers: list[FakeTimer] = []
        config = VoiceConfig(enabled, str(tmp_path / "tts.bat"), str(tmp_path / "py.exe"))
        self.voice = NameVoice(config, tmp_path, self.presenter, runner=self.run, timer_factory=self.timer)

    def timer(self, seconds: float, fn: Any) -> FakeTimer:
        self.timers.append(FakeTimer(seconds, fn))
        return self.timers[-1]

    def run(self, cmd: list[str], **_kw: Any) -> Any:
        self.calls.append(cmd)
        if cmd[0] == "nvidia-smi":
            if self.used == "fail":
                raise OSError("no nvidia-smi")
            return SimpleNamespace(returncode=0, stdout=f"{self.used}\n")
        if Path(cmd[0]).name in self.returncodes:
            return SimpleNamespace(returncode=self.returncodes[Path(cmd[0]).name], stdout="")
        if Path(cmd[0]).name == "tts.bat":
            return SimpleNamespace(returncode=0, stdout="")
        if self.returncodes.get("boom"):
            raise subprocess.TimeoutExpired(cmd, 1)
        return SimpleNamespace(returncode=0, stdout="")

    def flush(self) -> None:
        self.timers[-1].fn()

    @property
    def jobs(self) -> list[list[str]]:
        return [c for c in self.calls if c[0] != "nvidia-smi"]

    def manifest(self) -> dict[str, Any]:
        return json.loads(next((self.root / "data" / "voz_nombres").glob("*/manifest.json")).read_text("utf-8"))


def test_debounce_collects_names_in_one_job(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.voice.request(["Ana"])
    env.voice.request(["Ana", "Luis"])
    assert len(env.timers) == 2 and env.timers[0].cancelled and env.timers[1].seconds == 8.0
    env.flush()
    assert len(env.jobs) == 2  # tts + cut, once
    slugs = {i["slug"] for i in env.manifest()["items"]}
    assert slugs == {"ana", "luis"}
    assert env.rescans == 1


def test_existing_clips_not_requested(tmp_path: Path) -> None:
    env = Env(tmp_path)
    for variant in ("med_coma", "lista_y", "lista_coma"):
        clip = tmp_path / "presentadora" / "audio" / "valores" / "nombre" / variant / "ana.wav"
        clip.parent.mkdir(parents=True, exist_ok=True)
        clip.write_bytes(b"x")
    env.voice.presenter.splice.rescan()
    env.rescans = 0
    env.voice.request(["Ana"])
    assert env.timers == []
    env.voice.request(["Ana", "Luis"])
    env.flush()
    assert {i["slug"] for i in env.manifest()["items"]} == {"luis"}


def test_y_is_split_and_empty_slug_skipped(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.voice.request(["Ana y Luis", "!!!"])
    env.flush()
    assert {i["slug"] for i in env.manifest()["items"]} == {"ana", "luis"}


@pytest.mark.parametrize("kwargs", [{"enabled": False}, {"tools": False}])
def test_disabled_or_missing_paths_no_job(tmp_path: Path, kwargs: dict[str, Any]) -> None:
    env = Env(tmp_path, **kwargs)
    env.voice.request(["Ana"])
    if env.timers:
        env.flush()
    assert env.calls == []


def test_missing_tts_path_no_job(tmp_path: Path) -> None:
    env = Env(tmp_path)
    (tmp_path / "tts.bat").unlink()
    env.voice.request(["Ana"])
    env.flush()
    assert env.calls == []


@pytest.mark.parametrize("used", [MAX_VRAM_MIB + 1, "fail"])
def test_busy_gpu_no_subprocess(tmp_path: Path, used: int | str, caplog: pytest.LogCaptureFixture) -> None:
    env = Env(tmp_path, used_mib=used)
    with caplog.at_level(logging.WARNING):
        env.voice.request(["Ana"])
        env.flush()
    assert env.jobs == [] and env.rescans == 0
    assert "GPU ocupada" in caplog.text
    assert not (tmp_path / "data").exists()


def test_failure_is_logged_not_raised(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    env = Env(tmp_path, returncodes={"tts.bat": 1})
    with caplog.at_level(logging.WARNING):
        env.voice.request(["Ana"])
        env.flush()
    assert env.rescans == 0 and "código 1" in caplog.text
    env = Env(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path, returncodes={"boom": 1})
    env.voice.request(["Ana"])
    env.flush()  # TimeoutExpired from the cut step is swallowed
    assert env.rescans == 0


def test_names_only_in_files(tmp_path: Path) -> None:
    env = Env(tmp_path)
    env.voice.request(["Ana Ñandú"])
    env.flush()
    items = env.manifest()["items"]
    assert items and all(i["tipo"] == "valor" and i["clase"] == "nombre" for i in items)
    assert not any("Ñandú" in arg or "Ana" in arg for cmd in env.calls for arg in cmd)
    script = next((tmp_path / "data" / "voz_nombres").glob("*/guion.txt")).read_text("utf-8")
    assert "Ñandú" in script
