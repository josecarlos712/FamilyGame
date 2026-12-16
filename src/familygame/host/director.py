"""Which cue fits each moment of the match.

Pure functions over plain data, so the engine only has to describe what happened.
Each function returns the cues to try, most fitting first, and the placeholder values.
A bit of randomness picks among the strongest candidates so she does not always
comment on the same thing.
"""

from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Any

STREAK = 3  # hits (or misses) in a row worth a comment
CLIMB = 2  # places gained or lost worth a comment


@dataclass
class Outcome:
    """How one player did in the question just revealed."""

    pid: str
    correct: bool
    answered: bool
    elapsed: float | None = None


@dataclass
class Standing:
    """One player on the scoreboard after the question."""

    pid: str
    name: str
    points: int
    rank: int
    before: int  # rank before the question
    streak: int


def _choose(candidates: list[tuple[str, dict[str, Any]]], rng: Random, fallback: str,
            values: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Pick one of the two strongest candidates, then the rest, then the fallback."""
    if len(candidates) > 1 and rng.random() < 0.35:
        candidates[0], candidates[1] = candidates[1], candidates[0]
    cues: list[str] = []
    merged: dict[str, Any] = dict(values)
    if candidates:
        cue, extra = candidates[0]
        cues.append(cue)
        merged.update(extra)
    cues.append(fallback)
    return cues, merged


def reveal_cues(
    outcomes: list[Outcome],
    names: dict[str, str],
    before: dict[str, int],
    chooser: str | None,
    category: str,
    rng: Random,
) -> tuple[list[str], dict[str, Any]]:
    """Cues after a normal question is revealed.

    Args:
        outcomes: Players who had to answer (exempt ones left out).
        names: Player names by id.
        before: Place before the question by id (1 = leader; ties share the place).
        chooser: Who picked the category, if anyone.
        category: Category name.
        rng: Random source.
    """
    base = {"categoria": category, "nombre": names.get(chooser or "")}
    if not outcomes:
        return ["revelar.mixto"], base
    right = [o for o in outcomes if o.correct]
    wrong = [o for o in outcomes if not o.correct]
    if len(outcomes) == 1:
        o = outcomes[0]
        return [f"revelar.solitario.{'bien' if o.correct else 'mal'}", "revelar.mixto"], {
            **base, "nombre": names[o.pid]}
    if not right:
        return ["revelar.nadie", "revelar.mixto"], base
    if not wrong:
        return ["revelar.todos", "revelar.mixto"], base
    candidates: list[tuple[str, dict[str, Any]]] = []
    # only a clear leader / last (shared places at the start of a match say nothing)
    tops = [pid for pid, rank in before.items() if rank == 1]
    worst = max(before.values(), default=1)
    bottoms = [pid for pid, rank in before.items() if rank == worst]
    leader = tops[0] if len(tops) == 1 else None
    last = bottoms[0] if len(bottoms) == 1 and worst > 1 else None
    if leader in {o.pid for o in wrong}:
        candidates.append(("revelar.lider_falla", {"nombre": names[leader]}))
    if len(right) == 1 and len(outcomes) >= 3:
        candidates.append(("revelar.solo", {"nombre": names[right[0].pid]}))
    if last in {o.pid for o in right} and last != leader and len(outcomes) >= 3:
        candidates.append(("revelar.ultimo_acierta", {"nombre": names[last]}))
    if len(wrong) == 1 and len(outcomes) >= 3:
        candidates.append(("revelar.solo_falla", {"nombre": names[wrong[0].pid]}))
    if chooser in {o.pid for o in wrong}:
        candidates.append(("revelar.elige_y_falla", {"nombre": names[chooser]}))
    timed = [o for o in right if o.elapsed is not None]
    if timed:
        fastest = min(timed, key=lambda o: o.elapsed or 0)
        candidates.append(("revelar.rapido", {"nombre": names[fastest.pid]}))
    return _choose(candidates, rng, "revelar.mixto", base)


def interlude_cues(
    standings: list[Standing],
    round_no: int,
    round_end: bool,
    closed: list[tuple[str, str]],
    rng: Random,
) -> tuple[list[str], dict[str, Any]]:
    """Cues for the scoreboard between questions.

    Args:
        standings: Everyone, ordered by rank.
        round_no: Current round.
        round_end: True if this question ended the round.
        closed: ``(name, category)`` pairs closed in this question.
        rng: Random source.
    """
    values: dict[str, Any] = {"ronda": round_no}
    if not standings:
        return ["intermedio.cotilleo"], values
    by_rank = sorted(standings, key=lambda s: s.rank)
    top, bottom = by_rank[0], by_rank[-1]
    candidates: list[tuple[str, dict[str, Any]]] = []
    if round_end:
        candidates.append(("intermedio.fin_ronda", {"nombre": top.name}))
    old_tops = [s for s in standings if s.before == 1]
    new_tops = [s for s in standings if s.rank == 1]
    if len(old_tops) == 1 and len(new_tops) == 1 and old_tops[0].pid != top.pid:
        old_top = old_tops[0]
        candidates.append(("intermedio.lider_nuevo", {"nombre": top.name, "otro": old_top.name}))
    for name, category in closed:
        candidates.append(("intermedio.cierra", {"nombre": name, "categoria": category}))
    hot = max(standings, key=lambda s: s.streak)
    if hot.streak >= STREAK:
        candidates.append(("intermedio.racha", {"nombre": hot.name, "racha": hot.streak}))
    cold = min(standings, key=lambda s: s.streak)
    if cold.streak <= -STREAK:
        candidates.append(("intermedio.mala_racha", {"nombre": cold.name, "racha": -cold.streak}))
    if len(standings) >= 3:
        climb = max(standings, key=lambda s: s.before - s.rank)
        if climb.before - climb.rank >= CLIMB:
            candidates.append(("intermedio.remontada", {"nombre": climb.name}))
        fall = max(standings, key=lambda s: s.rank - s.before)
        if fall.rank - fall.before >= CLIMB:
            candidates.append(("intermedio.caida", {"nombre": fall.name}))
    if len(by_rank) >= 2 and by_rank[1].points == top.points and top.points > 0:
        candidates.append(("intermedio.empate", {"nombre": top.name, "otro": by_rank[1].name}))
    gossip = []
    if len(new_tops) == 1:
        gossip.append(("intermedio.lider", {"nombre": top.name}))
    if len(by_rank) >= 2 and sum(s.rank == bottom.rank for s in standings) == 1 and bottom.rank > 1:
        gossip.append(("intermedio.ultimo", {"nombre": bottom.name}))
    rng.shuffle(gossip)
    candidates.extend(gossip)
    someone = rng.choice(standings)
    return _choose(candidates, rng, "intermedio.cotilleo", {**values, "nombre": someone.name})
