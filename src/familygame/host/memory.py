"""Small, serialisable record of public events that Alicia can refer back to."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from familygame.host.director import STREAK

COMMENT_GAP = 3


@dataclass(frozen=True)
class Performance:
    correct: bool
    answered: bool
    star: bool
    previous_streak: int


@dataclass(frozen=True)
class MemoryCue:
    cue: str
    players: tuple[str, ...]
    values: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> tuple[str, ...]:
        return (self.cue, *sorted(self.players))


def _unique_at(ranks: dict[str, int], rank: int) -> str | None:
    ids = [pid for pid, place in ranks.items() if place == rank]
    return ids[0] if len(ids) == 1 else None


@dataclass
class MatchMemory:
    star_misses: dict[str, str] = field(default_factory=dict)
    roster: list[str] = field(default_factory=list)
    former_bottoms: list[str] = field(default_factory=list)
    last_overtakes: dict[str, str] = field(default_factory=dict)
    spoken: list[list[str]] = field(default_factory=list)
    last_comment: int = -COMMENT_GAP

    def snapshot(self) -> dict[str, Any]:
        return asdict(self)

    def observe(
        self, number: int, category: str, label: str, performances: dict[str, Performance],
        before: dict[str, int], after: dict[str, int],
    ) -> list[MemoryCue]:
        """Record one settled question and offer fresh callbacks in priority order."""
        candidates: list[MemoryCue] = []
        for pid, result in performances.items():
            if result.star and result.correct and self.star_misses.get(pid) == category:
                del self.star_misses[pid]
                candidates.append(MemoryCue("recuerdo.estrella_recuperada", (pid,), {"categoria": label}))
            elif result.star and result.answered and not result.correct:
                self.star_misses[pid] = category
            streak = result.previous_streak
            if result.answered and not result.correct and streak >= STREAK:
                candidates.append(MemoryCue("recuerdo.racha_rota", (pid,), {"racha": streak}))
            elif result.correct and streak <= -STREAK:
                candidates.append(MemoryCue("recuerdo.bache_superado", (pid,), {"racha": -streak}))
        candidates.extend(self._scoreboard(before, after))
        if number - self.last_comment < COMMENT_GAP:
            return []
        return [candidate for candidate in candidates if list(candidate.key) not in self.spoken]

    def _scoreboard(self, before: dict[str, int], after: dict[str, int]) -> list[MemoryCue]:
        roster = sorted(before)
        if before.keys() != after.keys() or roster != self.roster:
            self.roster = roster
            self.former_bottoms.clear()
            self.last_overtakes.clear()
        if before.keys() != after.keys():
            return []

        candidates: list[MemoryCue] = []
        old_leader, leader = _unique_at(before, 1), _unique_at(after, 1)
        if leader and old_leader and leader != old_leader:
            if self.last_overtakes.get(old_leader) == leader:
                candidates.append(MemoryCue("recuerdo.rivalidad", (leader, old_leader)))
            self.last_overtakes[leader] = old_leader

        if len(roster) >= 3:
            bottom = _unique_at(before, max(before.values()))
            if bottom and bottom not in self.former_bottoms:
                self.former_bottoms.append(bottom)
            if leader in self.former_bottoms:
                self.former_bottoms.remove(leader)
                candidates.insert(0, MemoryCue("recuerdo.remontada", (leader,)))
        return candidates

    def mark_spoken(self, number: int, candidate: MemoryCue) -> None:
        self.last_comment = number
        self.spoken.append(list(candidate.key))
