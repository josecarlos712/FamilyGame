"""Choose a format within the selected category. Never change the category or points."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from random import Random

from familygame.questions.base import QuestionType


@dataclass
class ShowDirector:
    recent: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    since_social: int = 0
    was_long: bool = False
    difficulty: int = 0
    struggled: bool = False
    last_mechanic: str = ""
    recent_categories: list[str] = field(default_factory=list)

    def record_turn(self, mechanic: str, category: str) -> None:
        self.last_mechanic = mechanic
        self.recent_categories = [*self.recent_categories[-1:], category]

    def offer(self, available: list[str], size: int, rng: Random) -> list[str]:
        """Prefer new topics in a random offer, then reuse the least recent if necessary."""
        pool = rng.sample(available, len(available))
        recent = {cid: i for i, cid in enumerate(self.recent_categories)}
        pool.sort(key=lambda cid: recent.get(cid, -1))
        return pool[:size]

    def snapshot(self) -> dict:
        return asdict(self)

    def record(self, q: QuestionType, outcomes: list[bool]) -> None:
        """Only completed questions, once even if they had several stages."""
        self.recent = [*self.recent[-2:], q.type_id]
        self.counts[q.type_id] = self.counts.get(q.type_id, 0) + 1
        self.since_social = 0 if q.collective or q.about_chooser else self.since_social + 1
        self.was_long = q.time_limit >= 30 or q.multistage
        self.difficulty = q.difficulty
        self.struggled = bool(outcomes) and not any(outcomes) and not (q.collective or q.about_chooser)

    def shortlist(self, candidates: list[QuestionType], rng: Random) -> list[QuestionType]:
        """Select a format before selecting content, so bank size doesn't decide the show."""
        groups = defaultdict(list)
        for q in candidates:
            groups[q.type_id].append(q)
        if len(groups) > 1 and self.recent:
            groups.pop(self.recent[-1], None)
        social = {k for k, qs in groups.items() if qs[0].collective or qs[0].about_chooser}
        if self.since_social >= 4 and social:
            groups = {k: v for k, v in groups.items() if k in social}
        elif self.since_social < 2 and social != groups.keys():
            groups = {k: v for k, v in groups.items() if k not in social}
        if self.was_long:
            short = {k: [q for q in v if q.time_limit < 30 and not q.multistage]
                     for k, v in groups.items()}
            groups = {k: v for k, v in short.items() if v} or groups
        if self.struggled:
            easiest = min(q.difficulty for v in groups.values() for q in v)
            groups = {k: [q for q in v if q.difficulty == easiest] for k, v in groups.items()
                      if any(q.difficulty == easiest for q in v)}
        fresh = [k for k in groups if k not in self.recent] or list(groups)
        least = min(self.counts.get(k, 0) for k in fresh)
        formats = [k for k in fresh if self.counts.get(k, 0) == least]
        pool = groups[rng.choice(formats) if len(formats) > 1 else formats[0]]
        if self.difficulty and not self.struggled:
            pool = [q for q in pool if q.difficulty != self.difficulty] or pool
        return pool
