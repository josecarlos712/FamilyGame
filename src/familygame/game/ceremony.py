"""Match statistics collected from settled questions and serialised with the game."""

from collections import Counter, defaultdict
from itertools import combinations
from math import isclose, isfinite
from statistics import mean

AWARD_TITLES = (
    "El enciclopédico",
    "El rayo",
    "En racha",
    "La remontada",
    "El embaucador",
    "Almas gemelas",
    "El francotirador",
    "El explorador",
    "Memoria de elefante",
    "Sin prisas",
)  # in the order the awards are created


class Ceremony:
    def __init__(self):
        self.rounds = []

    @classmethod
    def restore(cls, raw):
        ceremony = cls()
        if isinstance(raw, list):
            ceremony.rounds = raw[:]
        return ceremony

    def snapshot(self):
        return self.rounds.copy()

    def discard(self, number):
        self.rounds = [row for row in self.rounds if row["number"] != number]

    def record(self, cur, ranks, question_for, points):
        if cur.void or cur.tiebreak or any(row["number"] == cur.number for row in self.rounds):
            return
        q = cur.question
        results = {}
        votes = Counter()
        best_lie = None
        if q.type_id == "mentiroso":
            votes = Counter(answer.value for answer in cur.answers.values())
            best_lie = max(
                ((votes[i], label) for i, (label, owners) in enumerate(cur.state["entries"]) if owners and votes[i]),
                default=None,
            )
        for pid, result in cur.results.items():
            if result.exempt or pid == cur.subject_id:
                continue
            own, state = question_for(cur, pid)
            kind = own.type_id
            answer = cur.answers.get(pid)
            row = {"kind": kind, "correct": result.correct}
            if result.correct and answer and not own.collective and not own.about_chooser:
                elapsed = max(0, answer.elapsed - own.answer_delay)
                row["elapsed"] = elapsed
                row["late"] = not getattr(cur, "unlimited", False) and elapsed >= max(0, cur.duration - own.answer_delay - 3)
            if kind in {"slider", "rango"} and answer and isfinite(answer.evaluation.closeness):
                row["precision"] = answer.evaluation.closeness
                if hasattr(own, "answer_text"):
                    row["answer"] = own.answer_text(answer.value, state)
                    row["solution"] = own.solution_data(state)["text"]
            if kind == "mentiroso":
                row["fooled"] = sum(votes[i] for i, (_, owners) in enumerate(cur.state["entries"]) if pid in owners)
            comparable = kind != "conexion" or pid in state.get("pair", ())
            if comparable and (own.collective or own.about_chooser) and not own.multistage and answer:
                row["choice"] = answer.value
            results[pid] = row
        self.rounds.append({
            "number": cur.number, "prompt": q.prompt if not cur.parts else "Ronda de especialistas",
            "before": {pid: previous[0] for pid, previous in cur.before.items()},
            "ranks": dict(ranks), "points": dict(points), "results": results, "lie": best_lie,
        })

    def public(self, players):
        ids = list(players)
        streak = Counter()
        best_streak = Counter()
        comeback = Counter()
        fooled = Counter()
        late = Counter()
        attempts = defaultdict(list)
        timed = defaultdict(list)
        precision = defaultdict(list)
        maps = defaultdict(list)
        observation = defaultdict(list)
        pairs = defaultdict(list)
        moments = {}
        distance = -1.0
        lie_votes = 0
        chart = []

        for row in self.rounds:
            # Older saves contain positions only. They still count towards awards.
            points = {p: score for p, score in row.get("points", {}).items() if p in ids}
            if points:
                chart.append({"number": row["number"], "points": points})
            results = {pid: r for pid, r in row["results"].items() if pid in ids}
            if not results:
                continue

            moment = {"number": row["number"], "prompt": row["prompt"]}
            correct = [pid for pid, result in results.items() if result["correct"]]
            if len(results) >= 2 and not correct:
                moments.setdefault("Sin aciertos", moment)
            if len(results) >= 2 and len(correct) == 1:
                moments.setdefault("Un solo acierto", {**moment, "players": correct})
            leaders_before = {p for p, pos in row["before"].items() if p in ids and pos == 1}
            leaders = [p for p, pos in row["ranks"].items() if p in ids and pos == 1]
            if len(leaders) == 1 and len(leaders_before) == 1 and leaders[0] not in leaders_before:
                moments["Cambio de líder"] = {**moment, "players": leaders}
            if row["lie"] and row["lie"][0] > lie_votes:
                lie_votes, label = row["lie"]
                moments["La mentira más convincente"] = {**moment, "detail": f"«{label}» · {lie_votes} votos"}
            for pid, result in results.items():
                hit = result["correct"]
                attempts[pid].append(hit)
                streak[pid] = streak[pid] + 1 if hit else 0
                best_streak[pid] = max(best_streak[pid], streak[pid])
                comeback[pid] = max(comeback[pid], row["before"].get(pid, 0) - row["ranks"].get(pid, 0))
                fooled[pid] += result.get("fooled", 0)
                late[pid] += int(result.get("late", False))
                if "elapsed" in result:
                    timed[pid].append(result["elapsed"])
                if "precision" in result:
                    score = result["precision"]
                    precision[pid].append(score)
                    if 1 - score > distance and score < 1:
                        distance = 1 - score
                        detail = (f"Respuesta · {result['answer']} · Solución · {result['solution']}"
                                  if "answer" in result else "")
                        moments["La respuesta más alejada"] = {**moment, "players": [pid], "detail": detail}
                if result["kind"] == "mapa":
                    maps[pid].append(hit)
                if result["kind"] in {"memoria", "oculta", "senala", "audio"}:
                    observation[pid].append(hit)
            choices = {p: r["choice"] for p, r in results.items() if "choice" in r}
            for p1, p2 in combinations(sorted(choices), 2):
                pairs[p1, p2].append(choices[p1] == choices[p2])

        awards = []
        (enciclopedico, rayo, racha, remontada, embaucador, gemelas, francotirador, explorador, memoria,
         prisas) = AWARD_TITLES

        def award(title, unit, values, highest=True):
            if not values:
                return
            score = (max if highest else min)(values.values())
            winners = [list(p) if isinstance(p, tuple) else [p] for p, value in values.items()
                       if isclose(value, score)]
            awards.append({"title": title, "unit": unit, "value": round(score, 2), "winners": winners})

        def percent(values, minimum=1):
            return {p: 100 * mean(scores) for p, scores in values.items()
                    if len(scores) >= minimum and any(scores)}

        award(enciclopedico, "% de aciertos", percent(attempts))
        award(rayo, "s por acierto", {p: mean(samples) for p, samples in timed.items()}, False)
        award(racha, "aciertos seguidos", {p: n for p, n in best_streak.items() if n})
        award(remontada, "puestos recuperados", {p: n for p, n in comeback.items() if n})
        award(embaucador, "votos conseguidos", {p: n for p, n in fooled.items() if n})
        award(gemelas, "% de coincidencias", percent(pairs, 2))
        award(francotirador, "% de precisión", percent(precision))
        award(explorador, "% de aciertos en mapas", percent(maps))
        award(memoria, "% de aciertos de observación", percent(observation))
        award(prisas, "aciertos en los últimos 3 s", {p: n for p, n in late.items() if n})
        return {"pages": max(1, (len(awards) + 3) // 4 + bool(chart) + (len(moments) + 2) // 3),
                "awards": awards, "chart": chart, "moments": [
            {"title": title, **detail} for title, detail in moments.items()
        ]}
