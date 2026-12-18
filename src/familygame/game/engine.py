"""Game state machine.

Pure logic: no sockets, no clock. Every method that depends on time receives
``now`` (seconds, wall clock) so the whole flow can be tested quickly.

Phases::

    lobby -> [picking] -> choosing -> [briefing] -> reading -> answering -> reveal -> interlude -> choosing ...
                                                     \\-> finished
    tie at the end -> tiebreak (intro) -> reading -> answering -> reveal -> ...
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from pathlib import Path
from random import Random
from typing import Any, Callable, Iterable

from familygame.categories import Category, CategoryLibrary
from familygame.config import TimingConfig
from familygame.game.director import ShowDirector
from familygame.game.ceremony import Ceremony
from familygame.game.picker import QuestionHistory, pick_question
from familygame.game.players import PALETTE, PALETTE_COLORS, Player, clean_name, name_key
from familygame.host.director import Outcome, Standing, interlude_cues, reveal_cues
from familygame.host.memory import MatchMemory, Performance
from familygame.host.presenter import Presenter, speech_seconds
from familygame.questions.base import AnswerError, Evaluation, QuestionType

LOBBY, CHOOSING, READING, ANSWERING = "lobby", "choosing", "reading", "answering"
REVEAL, INTERLUDE, TIEBREAK, FINISHED = "reveal", "interlude", "tiebreak", "finished"
BRIEFING, PICKING = "briefing", "picking"
PLAYING_PHASES = (PICKING, BRIEFING, CHOOSING, READING, ANSWERING, REVEAL, INTERLUDE, TIEBREAK)

MODES = ("points", "rounds", "categories")
MECHANICS = ("ruleta", "moneda", "rival", "eleccion")  # how the category is picked, see docs/mecanicas-categoria.md
CHOICE_INTRO = 2.5     # announcement of the mechanic; actions are refused meanwhile
WHEEL_TIME = 4.5       # from the spin to the question
COIN_TIME = 4.0        # toss + zoom to the face
PICK_REVEAL = 1.5      # after a pick (rival / eleccion) the chosen category is shown
CHOICE_OFFER = 3       # categories offered by "eleccion"

SPEED_BONUS = 0.5      # up to +50 % of base points for answering instantly
CLOSE_BONUS = 100      # points for closing a category
PICK_TIME = 60.0       # seconds to pick star / worst / specialist categories at the start
PICK_DONE = 1.5        # once everyone is ready, pause this long before the first turn
STAR_HIT, STAR_MISS = 1.5, 0.5     # star category: points x1.5 on a hit, lose 50 % of the base on a miss
WORST_HIT, WORST_MISS = 0.5, 0.25  # worst category: points x0.5 on a hit, 25 % of the base for a wrong answer
SPECIALIST_ID = "_especialista"    # pseudo-category: each player answers a question of their speciality
LEAD_PAUSE_MS = 700    # silence after a lead-in ending in "…" before the prompt is read
SPECIALIST_INTRO = 4.0  # seconds announcing the specialist round before the phones open
SPECIALIST_CHATTER_AFTER = 6.0  # the presenter fills the specialist round's silence this long after it opens…
SPECIALIST_CHATTER_ROOM = 8.0   # …if at least this many seconds are still left to answer
# questions about a player (QuestionType.about_chooser): the subject answers, the rest guess
GUESS_POINTS = 100     # a friend who guesses the subject's answer
SUBJECT_HIT = 100      # the subject, for each friend who guessed right
SUBJECT_MISS = 50      # the subject loses this for each friend who guessed wrong
SUBJECT_TIMEOUT = 50   # the subject did not answer in time: the question is void
MAX_TIEBREAKS = 3
ANSWER_GRACE = 0.6     # seconds of network latency accepted after the deadline
AFK_GRACE = 4.0        # seconds a phone may be away before the match pauses by itself
HEARTBEAT_TIMEOUT = 15.0  # a phone that sent pings and went silent this long is away
INTRO_READ_MAX = 4.0   # extra reading seconds at most while the presenter says her intro


class GameError(Exception):
    """An action that is not allowed; the message is shown to the player."""


ACCESS = {
    "answerTime": ("default", "normal", "long", "double", "unlimited"),
    "speedBonus": ("normal", "half", "off"),
    "rulesMode": ("default", "always", "first", "never"),
    "advance": ("default", "manual", "auto"),
    "textSize": ("normal", "large", "xl"),
    "narration": ("prompt", "options", "none"),
    "motion": ("normal", "reduced"),
}


@dataclass
class Settings:
    """Options the host picks in the lobby."""

    mode: str = "points"
    target_points: int = 1500
    rounds: int = 3
    categories_to_close: int = 3
    hits_to_close: int = 3
    mechanics: list[str] = field(default_factory=lambda: list(MECHANICS))
    disabled: set[str] = field(default_factory=set)
    access: dict[str, str] = field(default_factory=lambda: {k: v[0] for k, v in ACCESS.items()})
    director: bool = True
    family: bool = True
    picks: bool = True  # players pick star, worst and specialist categories at the start
    disabled_types: set[str] = field(default_factory=set)
    music: bool = True  # False = the background music is paused
    track: str = ""  # background music: a file in musica/ ("" = the built-in tune)
    track_play: int = 0  # goes up each time a song starts, so the TV restarts it even if it is the same
    sfx: bool = True
    presenter: bool = True  # her lines on the TV
    presenter_voice: bool = True  # and read aloud (False = text only)
    personality: str = "tia-navidad"  # her personality (folder in presentadora/personalidades), lobby only
    volume: int = 70
    music_volume: int = 100  # background music level, on top of the master volume
    late_join: str = "zero"  # points of someone joining a running match: zero | average | fixed
    late_points: int = 0

    def public(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "targetPoints": self.target_points,
            "rounds": self.rounds,
            "categoriesToClose": self.categories_to_close,
            "hitsToClose": self.hits_to_close,
            "mechanics": list(self.mechanics),
            "disabled": sorted(self.disabled),
            "family": self.family,
            **self.access,
            "director": self.director,
            "picks": self.picks,
            "disabledTypes": sorted(self.disabled_types),
            "music": self.music,
            "track": self.track,
            "trackPlay": self.track_play,
            "sfx": self.sfx,
            "presenter": self.presenter,
            "presenterVoice": self.presenter_voice,
            "personality": self.personality,
            "volume": self.volume,
            "musicVolume": self.music_volume,
            "lateJoin": self.late_join,
            "latePoints": self.late_points,
        }


@dataclass
class Away:
    """A player who left or was removed during a match; their seat and state are kept."""

    player: Player
    reason: str  # "left" (by themselves) or "kicked" (by the host)
    slot: int  # position in the join order, to come back to the same place


LATE_JOIN_MODES = ("zero", "average", "fixed")
MAX_TRACK_LENGTH = 400


@dataclass
class Answer:
    """One player's submitted answer."""

    value: Any
    display: Any
    elapsed: float
    evaluation: Evaluation


@dataclass
class Result:
    """What one player got from one question."""

    answered: bool = False
    exempt: bool = False
    correct: bool = False
    points: int = 0
    bonus: int = 0
    fastest: bool = False
    closed: str = ""
    detail: str = ""
    taste: str = ""  # "estrella" / "peor": the player's star or worst category changed the points
    elapsed: float | None = None

    def public(self) -> dict[str, Any]:
        return {
            "answered": self.answered,
            "exempt": self.exempt,
            "correct": self.correct,
            "points": self.points,
            "bonus": self.bonus,
            "fastest": self.fastest,
            "closed": self.closed,
            "detail": self.detail,
            "taste": self.taste,
            "elapsed": None if self.elapsed is None else round(self.elapsed, 2),
        }


@dataclass
class AskedQuestion:
    """A question currently being played."""

    number: int
    category: Category
    question: QuestionType
    state: dict[str, Any]
    chooser_id: str | None
    open_at: float
    deadline: float
    participants: list[str]
    family: bool = False
    read: float = 0
    duration: float = 0
    before: dict[str, tuple[int, int]] = field(default_factory=dict)
    tiebreak: bool = False
    answers: dict[str, Answer] = field(default_factory=dict)
    exempt: set[str] = field(default_factory=set)
    results: dict[str, Result] = field(default_factory=dict)
    subject_id: str | None = None  # question about this player (about_chooser types)
    stage: str = ""  # about_chooser: "subject" (they pick) then "guess" (the others)
    void: str = ""  # why the question was cancelled ("" = it was not)
    lead: dict[str, Any] | None = None  # presenter's lead-in said just before reading the prompt
    unlimited: bool = False
    speed_factor: float = 1
    advance: str = "default"
    reading_id: str = field(default_factory=lambda: secrets.token_hex(8))
    speaking: bool = False
    repeat: int = 0
    rejected: set[str] = field(default_factory=set)
    parts: dict[str, SpecialPart] = field(default_factory=dict)  # specialist round: by category id
    part_of: dict[str, str] = field(default_factory=dict)  # specialist round: player -> category id
    chatted: bool = False  # specialist round: the presenter already filled the wait


@dataclass
class SpecialPart:
    """In a specialist round, the question of one speciality (shared by whoever picked it)."""

    category: Category
    question: QuestionType
    state: dict[str, Any]
    players: list[str]


class Game:
    """One room: players, settings and the running match."""

    def __init__(
        self,
        library: CategoryLibrary,
        *,
        timing: TimingConfig | None = None,
        history: QuestionHistory | None = None,
        rng: Random | None = None,
        icons: Iterable[str] = (),
        max_players: int = 6,
        presenter: Presenter | None = None,
        names: tuple[str, ...] | None = None,
    ) -> None:
        self.library = library
        self.presenter = presenter or Presenter()
        self.personalities: dict[str, str] = {}  # id -> name, set by the server
        self.host_seq = 0
        self._index_types()
        self.timing = timing or TimingConfig()
        self.history = history or QuestionHistory()
        self.rng = rng or Random()
        self.icons = set(icons)
        self.max_players = max_players
        self.names = names
        self.players: dict[str, Player] = {}
        self.order: list[str] = []
        self.away: dict[str, Away] = {}  # players who left mid-match; they can come back
        self.host_override: str | None = None  # host handed the control to someone
        self._host_seen: str | None = None
        self.checkpoint: str | None = None  # "save" | "clear": the server (un)writes the autosave
        self.settings = Settings()
        self.saved: dict[str, Any] | None = None  # stored match (see save_and_exit)
        self.version = 0
        self.log: list[dict[str, Any]] = []
        self._log_id = 0
        self._last_tick: float | None = None
        self._reset_match()

    # ------------------------------------------------------------------ helpers

    def _reset_match(self) -> None:
        self.phase = LOBBY
        self.host_line: dict[str, Any] | None = None  # what the presenter is saying now
        self.ceremony = Ceremony()
        self.ceremony_page = -1
        self.memory = MatchMemory()
        self.director = ShowDirector()
        self.shown_rules: set[str] = set()
        self.used: set[str] = set()
        self.round_no = 1
        self.question_no = 0
        self.chosen_this_round: set[str] = set()
        self.last_chooser: str | None = None
        self.chooser_id: str | None = None
        self.offered: list[str] = []
        self.choice: dict[str, Any] | None = None
        self.deadline: float | None = None
        self.current: AskedQuestion | None = None
        self.interlude: dict[str, Any] | None = None  # scoreboard between questions
        self.round_stats: dict[str, dict[str, float]] = {}  # per player, this round (awards)
        self.waiting_next = False  # interlude shown: waiting for the host or the next chooser
        self.tiebreak_players: list[str] = []
        self.tiebreak_attempt = 0
        self.winners: list[str] = []
        self.paused = False
        self.paused_by: str | None = None
        self.pause_started: float | None = None
        self.paused_reason: str | None = None  # manual, afk, review or noQuestions
        self.seen: dict[str, float] = {}  # last ping of the phones that send them
        self.afk_since: dict[str, tuple[float, str]] = {}  # pid -> (since, "hidden"|"dropped"|"silent")
        self.afk_ignored: set[str] = set()  # the host resumed anyway: do not pause again for them
        self.away = {}  # a new match: the seats reserved in the old one are free again
        for player in self.players.values():
            player.reset_scores()

    def _touch(self) -> None:
        self.version += 1

    def _line(self, cues: str | list[str], **values: Any) -> dict[str, Any] | None:
        return self.presenter.pick(cues, **values)

    def _host(self, *lines: dict[str, Any] | None, prepend: bool = False) -> None:
        """Give the presenter something new to say (the TV speaks when ``seq`` changes)."""
        said = [line for line in lines if line]
        if not said:
            return
        if prepend and self.host_line:
            said += self.host_line["lines"]
        self.host_seq += 1
        self.host_line = {"seq": self.host_seq, "lines": said}

    def _say(self, text: str, player: str | None = None, kind: str = "info") -> None:
        self._log_id += 1
        self.log.append({"id": self._log_id, "text": text, "player": player, "kind": kind})
        del self.log[:-20]
        self._touch()

    def _player(self, pid: str) -> Player:
        try:
            return self.players[pid]
        except KeyError as exc:
            raise GameError("No estás en la partida") from exc

    def _connected(self) -> list[Player]:
        return [self.players[pid] for pid in self.order if self.players[pid].connected]

    @property
    def host_id(self) -> str | None:
        """The player the host handed control to, else the first connected one (join order)."""
        override = self.players.get(self.host_override) if self.host_override else None
        if override and override.connected:
            return override.id
        connected = self._connected()
        return connected[0].id if connected else None

    def _announce_host(self) -> None:
        """Say it out loud when the control passes to someone else."""
        host = self.host_id
        if host is None or host == self._host_seen:
            return
        if self._host_seen is not None and self.phase != LOBBY:
            self._say(f"👑 {self.players[host].name} es ahora el anfitrión", host, "host")
        self._host_seen = host

    def set_host(self, pid: str, target: str) -> None:
        """The host passes the control to another connected player."""
        self._require_host(pid)
        new = self._player(target)
        if not new.connected:
            raise GameError("Esa persona no está conectada")
        self.host_override = target
        self._announce_host()
        self._touch()

    def _require_host(self, pid: str) -> None:
        if pid != self.host_id:
            raise GameError("Solo el anfitrión puede hacer esto")

    def specialist_categories(self) -> list[Category]:
        """Niche categories a player may pick as speciality (never in the normal pool)."""
        return [c for c in self.library.categories.values()
                if c.specialist and c.id not in self.settings.disabled
                and any(q.standalone and q.type_id not in self.settings.disabled_types for q in c.questions)]

    def enabled_categories(self) -> list[Category]:
        """Playable categories the host has not switched off."""
        return [c for c in self.library.playable() if c.id not in self.settings.disabled and not c.specialist]

    def _taste_category_ids(self) -> set[str]:
        """Categories with a currently playable question that uses taste scoring."""
        allowed = self._allowed(None)
        return {c.id for c in self.enabled_categories()
                if any(not q.collective and not q.about_chooser and allowed(q) for q in c.questions)}

    # ------------------------------------------------------------------ players

    def taken_colors(self, except_pid: str | None = None) -> set[str]:
        return {p.color for p in self.players.values() if p.id != except_pid}

    def available_names(self, pid: str | None = None) -> list[str] | None:
        if self.names is None:
            return None
        current = self.players.get(pid)
        taken = {name_key(p.name) for p in self.players.values() if p.id != pid}
        taken.update(name_key(slot.player.name) for slot in self.away.values())
        names = [name for name in self.names if name_key(name) not in taken]
        if current and current.name not in names:
            names.append(current.name)
        return names

    def _validate_profile(
        self, name: Any, color: Any, avatar: Any, except_pid: str | None = None
    ) -> tuple[str, str, dict[str, Any]]:
        clean = clean_name(name)
        if not clean:
            raise GameError("Escribe un nombre")
        key = name_key(clean)
        if self.names is not None:
            current = self.players.get(except_pid)
            keeping_name = current is not None and current.name == clean
            if clean not in self.names and not keeping_name:
                raise GameError("Elige un nombre de la lista")
            if not keeping_name and any(name_key(slot.player.name) == key for slot in self.away.values()):
                raise GameError("Ese nombre está reservado. Recupera la plaza o pide al anfitrión que la libere.")
        for other in self.players.values():
            if other.id != except_pid and name_key(other.name) == key:
                raise GameError(f"Ya hay alguien llamado «{other.name}». Elige otro nombre.")
        if color not in PALETTE_COLORS:
            raise GameError("Elige un color de la paleta")
        if color in self.taken_colors(except_pid):
            raise GameError("Ese color ya lo tiene otro jugador")
        if not isinstance(avatar, dict) or avatar.get("kind") not in ("icon", "photo"):
            raise GameError("Elige un icono o una foto")
        if avatar["kind"] == "icon":
            icon = avatar.get("value")
            if not isinstance(icon, str) or (self.icons and icon not in self.icons):
                raise GameError("Icono no válido")
            avatar = {"kind": "icon", "value": icon}
        else:
            avatar = {"kind": "photo", "url": ""}
        return clean, color, avatar

    def join(self, name: Any, color: Any, avatar: Any, now: float) -> Player:
        """Add a new player (also allowed mid-game while there is room).

        Raises:
            GameError: Full room, repeated name, taken colour or bad avatar.
        """
        if len(self.players) >= self.max_players:
            raise GameError(f"La partida está llena (máximo {self.max_players})")
        if len(self.players) + len(self.away) >= self.max_players:
            raise GameError("Todas las plazas están ocupadas o reservadas por quien se fue; "
                            "el anfitrión puede liberar una")
        clean, color, avatar = self._validate_profile(name, color, avatar)
        pid = secrets.token_hex(4)
        while pid in self.players or pid in self.away:
            pid = secrets.token_hex(4)
        player = Player(pid, secrets.token_urlsafe(18), clean, color, avatar)
        if self.phase not in (LOBBY, FINISHED):
            player.points = self._late_points()
        self.players[pid] = player
        self.order.append(pid)
        self._say(f"{clean} se ha unido" + (f" con {player.points} puntos" if player.points else ""), pid, "join")
        self._announce_host()
        return player

    def _late_points(self, exclude: Iterable[str] = ()) -> int:
        """Points for someone joining a running match, as the host chose."""
        s = self.settings
        if s.late_join == "fixed":
            return s.late_points
        if s.late_join == "average":
            others = [p.points for p in self.players.values() if p.id not in set(exclude)]
            return round(sum(others) / len(others)) if others else 0
        return 0

    def set_photo(self, pid: str, version: int) -> None:
        """Point the avatar to the uploaded photo (stored by the server)."""
        player = self._player(pid)
        player.photo_version = version
        player.avatar = {"kind": "photo", "url": f"/avatar/{pid}?v={version}"}
        self._touch()

    def update_profile(self, pid: str, name: Any, color: Any, avatar: Any) -> Player:
        """Change name/colour/avatar; only between games."""
        if self.phase not in (LOBBY, FINISHED):
            raise GameError("El perfil solo se puede cambiar fuera de la partida")
        player = self._player(pid)
        clean, color, new_avatar = self._validate_profile(name, color, avatar, pid)
        player.name, player.color = clean, color
        if new_avatar["kind"] == "icon":
            player.avatar = new_avatar
        self._touch()
        return player

    def reconnect(self, token: str) -> Player | None:
        """Find the player owning ``token`` and mark them connected."""
        for player in self.players.values():
            if secrets.compare_digest(player.token, token):
                if not player.connected:
                    player.connected = True
                    self._back(player.id)
                    self._say(f"{player.name} ha vuelto", player.id, "join")
                    self._announce_host()
                return player
        return None

    def away_reason(self, token: str) -> str | None:
        """Why the phone owning ``token`` is out of the match ("left"/"kicked"), if it is."""
        for away in self.away.values():
            if secrets.compare_digest(away.player.token, token):
                return away.reason
        return None

    def disconnect(self, pid: str, now: float) -> None:
        """A phone closed its connection; the player stays in the game."""
        player = self.players.get(pid)
        if player is None or not player.connected:
            return
        player.connected = False
        if self.phase not in (LOBBY, FINISHED):
            self.afk_since[pid] = (now, "dropped")
        self._say(f"{player.name} se ha desconectado", pid, "leave")
        if self.phase == CHOOSING and self.chooser_id == pid:
            self._actor_gone(pid, now)
        elif self.phase == CHOOSING and self.choice and self.choice["actorId"] == pid:
            self._actor_gone(pid, now)
        self._announce_host()

    def remove(self, pid: str, by: str | None, now: float) -> None:
        """Kick (by the host) or leave voluntarily (``by == pid``).

        During a match the player is not forgotten: their seat and state are kept in
        ``self.away`` so they can come back (see :meth:`reclaim` and :meth:`readmit`).
        """
        if by != pid:
            self._require_host(by or "")
        player = self._player(pid)
        in_match = self.phase not in (LOBBY, FINISHED)
        if in_match:
            self.away[pid] = Away(player, "left" if by == pid else "kicked", self.order.index(pid))
        if self.host_override == pid:
            self.host_override = None
        for table in (self.seen, self.afk_since):
            table.pop(pid, None)
        self.afk_ignored.discard(pid)
        del self.players[pid]
        self.order.remove(pid)
        self.chosen_this_round.discard(pid)
        self.round_stats.pop(pid, None)
        self.tiebreak_players = [p for p in self.tiebreak_players if p != pid]
        if self.current:
            if pid in self.current.participants:
                self.current.participants.remove(pid)
            self.current.answers.pop(pid, None)
        self.winners = [w for w in self.winners if w != pid]
        if self.last_chooser == pid:
            self.last_chooser = None
        self._say(f"{player.name} " + ("ha salido de la partida" if by == pid else "ha sido sacado de la partida"),
                  None, "leave")
        if self.phase == CHOOSING and self.chooser_id == pid:
            self.chooser_id = None
            self._actor_gone(pid, now, removed=True)
        elif self.phase == CHOOSING and self.choice and self.choice["actorId"] == pid:
            self._actor_gone(pid, now, removed=True)
        self._announce_host()

    def _restore_away(self, pid: str, connected: bool) -> Player:
        """Put a player who was away back in their old place, fixing name/colour clashes."""
        away = self.away.pop(pid)
        player = away.player
        while any(name_key(o.name) == name_key(player.name) for o in self.players.values()):
            player.name += "*"
        if player.color in self.taken_colors(None):
            player.color = next((c for c in PALETTE_COLORS if c not in self.taken_colors(None)), player.color)
        player.connected = connected
        self.players[pid] = player
        self.order.insert(min(away.slot, len(self.order)), pid)
        return player

    def reclaim(self, pid: str) -> Player:
        """Someone who left comes back (recognised by their phone) and gets their state back."""
        away = self.away.get(pid)
        if away is None or away.reason != "left":
            raise GameError("Esa plaza ya no está disponible")
        player = self._restore_away(pid, True)
        self._say(f"{player.name} ha vuelto a la partida", pid, "join")
        self._announce_host()
        return player

    def readmit(self, by: str, pid: str) -> None:
        """The host brings back someone who left or was removed (their phone reconnects by itself)."""
        self._require_host(by)
        if pid not in self.away:
            raise GameError("Esa persona ya no está en la lista de ausentes")
        player = self._restore_away(pid, False)
        self._say(f"{player.name} vuelve a la partida", pid, "join")
        self._touch()

    def forget_away(self, by: str, pid: str) -> None:
        """The host frees the seat reserved for someone who left."""
        self._require_host(by)
        if self.away.pop(pid, None) is None:
            raise GameError("Esa persona ya no está en la lista de ausentes")
        self._touch()

    def assign_away(self, by: str, new_pid: str, away_pid: str) -> None:
        """The host says a player who just joined is really someone who left (new phone, new name)."""
        self._require_host(by)
        new = self._player(new_pid)
        away = self.away.get(away_pid)
        if away is None:
            raise GameError("Esa persona ya no está en la lista de ausentes")
        old = away.player
        for attr in ("points", "closed", "progress", "streak", "correct_count", "asked_count",
                     "star", "worst", "specialist"):
            setattr(new, attr, getattr(old, attr))
        new.asked, new.right = dict(old.asked), dict(old.right)
        del self.away[away_pid]
        self._say(f"{new.name} retoma la partida de {old.name}", new_pid, "join")
        self._touch()

    # ------------------------------------------------------------------ lobby

    def next_track(self, ended: str, play: int, track: str) -> bool:
        """A TV says song ``ended`` (start number ``play``) finished: move on to ``track``.

        Several TVs report the same ending; only the first one, still matching the song that is
        playing, counts. Returns whether the song changed.
        """
        s = self.settings
        if not ended or ended != s.track or play != s.track_play or not s.music:
            return False
        s.track = track
        s.track_play += 1
        self._touch()
        return True

    def _index_types(self) -> None:
        self.types = {q.type_id: q for c in self.library.playable() for q in c.questions}

    def _check_filters(self, pid: str) -> None:
        allowed = self._allowed(pid)
        active = [c for c in self.enabled_categories() if any(allowed(q) for q in c.questions)]
        if not active:
            raise GameError("Deja alguna pregunta disponible para los jugadores conectados")
        if self.settings.mode == "categories" and len(active) < self.settings.categories_to_close:
            raise GameError("Faltarían categorías para poder ganar la partida")

    def set_settings(self, pid: str, changes: dict[str, Any], now: float | None = None) -> None:
        """Host changes lobby options. Unknown keys are ignored."""
        self._require_host(pid)
        s = self.settings
        live = self.phase in PLAYING_PHASES
        if live and set(changes) - ACCESS.keys() - {"music", "track", "sfx", "presenter", "presenterVoice", "volume",
                                    "musicVolume", "lateJoin",
                                    "latePoints", "toggleCategory", "toggleMechanic", "toggleType", "family", "director"}:
            raise GameError("Las opciones se cambian antes de empezar")
        for name in changes.keys() & ACCESS.keys():
            if changes[name] not in ACCESS[name]:
                raise GameError("Opción de accesibilidad no válida")
        if "personality" in changes:
            if not isinstance(changes["personality"], str) or changes["personality"] not in self.personalities:
                raise GameError("Personalidad no válida")
            s.personality = changes["personality"]
        s.access.update({k: changes[k] for k in changes.keys() & ACCESS.keys()})
        if "director" in changes:
            if not isinstance(changes["director"], bool):
                raise GameError("Ajuste de director no válido")
            s.director = changes["director"]
        if "family" in changes:
            if not isinstance(changes["family"], bool):
                raise GameError("Ritmo no válido")
            s.family = changes["family"]
        if "picks" in changes:
            if not isinstance(changes["picks"], bool):
                raise GameError("Valor no válido para picks")
            s.picks = changes["picks"]
        for key in ("presenter", "presenterVoice"):
            if key in changes:
                if not isinstance(changes[key], bool):
                    raise GameError(f"Valor no válido para {key}")
                setattr(s, "presenter_voice" if key == "presenterVoice" else key, changes[key])
        for key in ("music", "sfx"):
            if key in changes:
                if not isinstance(changes[key], bool):
                    raise GameError(f"Valor no válido para {key}")
                setattr(s, key, changes[key])
        if "volume" in changes:
            vol = changes["volume"]
            if isinstance(vol, bool) or not isinstance(vol, (int, float)):
                raise GameError("Valor no válido para volume")
            s.volume = max(0, min(100, int(vol)))
        if "musicVolume" in changes:
            level = changes["musicVolume"]
            if isinstance(level, bool) or not isinstance(level, (int, float)):
                raise GameError("Valor no válido para musicVolume")
            s.music_volume = max(0, min(100, int(level)))
        if "track" in changes:  # the server checks that the file exists
            track = changes["track"]
            if not isinstance(track, str) or len(track) > MAX_TRACK_LENGTH:
                raise GameError("Canción no válida")
            s.track = track
            s.track_play += 1
        if "lateJoin" in changes:
            if changes["lateJoin"] not in LATE_JOIN_MODES:
                raise GameError("Valor no válido para lateJoin")
            s.late_join = changes["lateJoin"]
        if "latePoints" in changes:
            value = changes["latePoints"]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise GameError("Valor no válido para latePoints")
            s.late_points = max(0, min(100_000, int(value)))

        def number(key: str, low: int, high: int) -> int | None:
            if key not in changes:
                return None
            value = changes[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise GameError(f"Valor no válido para {key}")
            return max(low, min(high, int(value)))

        if "mode" in changes:
            if changes["mode"] not in MODES:
                raise GameError("Modo de juego desconocido")
            s.mode = changes["mode"]
        if (v := number("targetPoints", 100, 100_000)) is not None:
            s.target_points = v
        if (v := number("rounds", 1, 30)) is not None:
            s.rounds = v
        if (v := number("categoriesToClose", 1, 50)) is not None:
            s.categories_to_close = v
        if (v := number("hitsToClose", 1, 10)) is not None:
            s.hits_to_close = v
        if "toggleType" in changes or "toggleCategory" in changes:
            cats, types = s.disabled.copy(), s.disabled_types.copy()
            if "toggleCategory" in changes:
                cid = changes["toggleCategory"]
                if not isinstance(cid, str) or cid not in self.library.categories:
                    raise GameError("Categoría desconocida")
                cats.symmetric_difference_update({cid})
            if "toggleType" in changes:
                tid = changes["toggleType"]
                if not isinstance(tid, str) or tid not in self.types:
                    raise GameError("Tipo de pregunta desconocido")
                types.symmetric_difference_update({tid})
            old = s.disabled, s.disabled_types
            s.disabled, s.disabled_types = cats, types
            # During recovery the host may need several toggles to restore a playable set.
            if live and self.paused_reason != "noQuestions":
                try:
                    self._check_filters(pid)
                except GameError:
                    s.disabled, s.disabled_types = old
                    raise
        if "toggleMechanic" in changes:
            mid = changes["toggleMechanic"]
            if mid not in MECHANICS:
                raise GameError("Mecánica desconocida")
            if mid in s.mechanics:
                if len(s.mechanics) == 1:
                    raise GameError("Debe quedar al menos una mecánica activa")
                s.mechanics.remove(mid)
            else:
                s.mechanics = [m for m in MECHANICS if m in s.mechanics or m == mid]
        if (self.phase == CHOOSING and self.paused_reason != "noQuestions"
                and {"toggleCategory", "toggleType", "toggleMechanic"} & changes.keys()):
            self._begin_choosing(self.chooser_id, self.pause_started if self.paused else (now or self._last_tick or 0))
        if "disabled" in changes:
            ids = changes["disabled"]
            if not isinstance(ids, list):
                raise GameError("Lista de categorías no válida")
            s.disabled = {c for c in ids if c in self.library.categories}
        self._touch()

    def set_library(self, library: CategoryLibrary) -> None:
        """Swap the questions (after reloading files). Only in the lobby."""
        if self.phase not in (LOBBY, FINISHED):
            raise GameError("Las preguntas se recargan fuera de la partida")
        self.library = library
        self._index_types()
        self.settings.disabled &= set(library.categories)
        self._touch()

    def start(self, pid: str, now: float) -> None:
        """Host starts the match.

        Raises:
            GameError: Not host, no categories, or impossible target.
        """
        self._require_host(pid)
        if self.phase not in (LOBBY, FINISHED):
            raise GameError("La partida ya ha empezado")
        enabled = self.enabled_categories()
        if not enabled:
            raise GameError("No hay ninguna categoría activa con preguntas")
        if self.settings.mode == "categories" and self.settings.categories_to_close > len(enabled):
            raise GameError(
                f"Hay que cerrar {self.settings.categories_to_close} categorías pero solo "
                f"hay {len(enabled)} activas"
            )
        self._check_filters(pid)
        self._reset_match()
        self._say("¡Empieza la partida!", None, "start")
        if self.settings.picks and len(enabled) >= 2 and (
            len(self._taste_category_ids()) >= 2 or self.specialist_categories()
        ):
            self._begin_picking(now)
            return
        self._begin_choosing(self._next_chooser(), now)
        self._host(self._line("partida.inicio", nombre=self._name_of(self.chooser_id)), prepend=True)

    # ------------------------------------------------------------------ personal categories

    def _begin_picking(self, now: float) -> None:
        """Everyone picks a star, a worst and (if there are any) a specialist category."""
        self.phase = PICKING
        self.deadline = now + PICK_TIME
        self._host(self._line("partida.inicio"), self._line("elegir.inicio"))
        self._touch()

    def _shorten_picking_if_ready(self, now: float) -> None:
        normal = self._taste_category_ids()
        special = {c.id for c in self.specialist_categories()}
        if all((len(normal) < 2 or (p.star in normal and p.worst in normal))
               and (not special or p.specialist in special) for p in self._connected()):
            if self.deadline is not None and self.deadline > now + PICK_DONE:
                self.deadline = now + PICK_DONE
                self._touch()

    def set_picks(self, pid: str, changes: dict[str, Any], now: float) -> None:
        """A player picks (or changes) their star, worst or specialist category.

        Raises:
            GameError: Not the picking phase, or an invalid category.
        """
        player = self._player(pid)
        if self.phase != PICKING or self.paused:
            raise GameError("Ahora no se eligen categorías")
        normal = self._taste_category_ids()
        if len(normal) < 2:
            normal.clear()
        special = {c.id for c in self.specialist_categories()}
        star = changes.get("star", player.star if player.star in normal else None)
        worst = changes.get("worst", player.worst if player.worst in normal else None)
        specialist = changes.get("specialist", player.specialist)
        for value, allowed, what in ((star, normal, "estrella"), (worst, normal, "peor"),
                                     (specialist, special, "especialista")):
            if value is not None and value not in allowed:
                raise GameError(f"Categoría {what} no válida")
        if star is not None and star == worst:
            raise GameError("La estrella y la peor tienen que ser distintas")
        player.star, player.worst, player.specialist = star, worst, specialist
        self._shorten_picking_if_ready(now)
        self._touch()

    def _end_picking(self, now: float) -> None:
        normal = self._taste_category_ids()
        if len(normal) < 2:
            normal.clear()
        for player in self.players.values():
            if player.star not in normal:
                player.star = None
            if player.worst not in normal:
                player.worst = None
        self._begin_choosing(self._next_chooser(), now)
        ready = [p for p in self._connected() if p.star in normal]
        if ready:
            someone = self.presenter.rng.choice(ready)
            star = self.library.categories.get(someone.star or "")
            self._host(self._line("elegir.fin", nombre=someone.name, categoria=star.name if star else None),
                       prepend=True)

    def _apply_taste(self, player: Player, cur: AskedQuestion, res: Result, base: int) -> None:
        """Star category: more on a hit, a loss on a miss. Worst: less on a hit, a bit for trying."""
        cat = cur.category.id
        if cat == player.star:
            res.taste = "estrella"
            if res.correct:
                res.points = round(res.points * STAR_HIT)
            else:  # a miss or no answer; the total never drops below zero
                res.points = -min(round(base * STAR_MISS), max(0, player.points))
        elif cat == player.worst:
            res.taste = "peor"
            if res.correct:
                res.points = round(res.points * WORST_HIT)
            elif res.answered:
                res.points = round(base * WORST_MISS)

    # ------------------------------------------------------------------ specialist round

    SPECIAL_CATEGORY = Category(
        id=SPECIALIST_ID, name="Especialista", icon="🎓", color="#e0b13a",
        description="Cada uno responde en su móvil una pregunta de su especialidad", source=Path("."),
        specialist=True,
    )

    def _specialist_available(self) -> bool:
        """True if the specialist round can be offered: someone here has a speciality with questions."""
        if not self.settings.picks:
            return False
        special = {c.id for c in self.specialist_categories()}
        return any(p.specialist in special for p in self._connected())

    def _ask_specialist(self, now: float) -> bool:
        """Each player answers a question of their speciality; ``False`` if none can be built."""
        special = {c.id: c for c in self.specialist_categories()}
        groups: dict[str, list[str]] = {}
        for p in self._connected():
            if p.specialist in special:
                groups.setdefault(p.specialist, []).append(p.id)

        def allowed(q: QuestionType) -> bool:
            return q.standalone and q.type_id not in self.settings.disabled_types

        parts: dict[str, SpecialPart] = {}
        for cid, pids in groups.items():
            cat = special[cid]
            question = pick_question(cat, self.used, self.history, self.rng, allowed)
            if question is None:
                self.used -= {q.key for q in cat.questions}
                question = pick_question(cat, self.used, self.history, self.rng, allowed)
            if question is not None:
                parts[cid] = SpecialPart(cat, question, question.prepare(self.rng), pids)
        if not parts:
            return False
        family = self.settings.family
        for part in parts.values():
            self.used.add(part.question.key)
            self.history.mark(part.question.key, now)
        self.question_no += 1
        duration = max(
            p.question.read_time + self._duration(p.question)
            for p in parts.values()
        )
        open_at = now + SPECIALIST_INTRO
        first = next(iter(parts.values()))
        participants = [p.id for p in self._connected()]
        asked = AskedQuestion(
            number=self.question_no, category=self.SPECIAL_CATEGORY, question=first.question, state=first.state,
            chooser_id=self.chooser_id, open_at=open_at, deadline=open_at + duration, family=family,
            read=SPECIALIST_INTRO, duration=duration,
            before={pid: (rank, self.players[pid].points) for pid, rank in self._ranks().items()},
            participants=participants,
        )
        asked.parts = parts
        asked.part_of = {pid: cid for cid, part in parts.items() for pid in part.players}
        asked.exempt = {pid for pid in participants if pid not in asked.part_of}
        self._apply_access(asked)
        self.current = asked
        resting = [self.players[pid].name for pid in sorted(asked.exempt)]
        self._host(self._line("especialista", nombre=resting[0] if resting else None))
        self.phase = READING
        self.deadline = open_at
        self._touch()
        return True

    def _fill_specialist_wait(self, cur: AskedQuestion, now: float) -> None:
        """While the specialists answer, the presenter says one line (``especialista.espera``).

        Only once per round, a few seconds after the phones open, and only if there is still
        time left and someone is still answering.
        """
        if now < cur.open_at + SPECIALIST_CHATTER_AFTER:
            return
        cur.chatted = True
        if (not cur.unlimited and cur.deadline - now < SPECIALIST_CHATTER_ROOM) or self._everyone_answered():
            return
        self._host(self._line("especialista.espera"))
        self._touch()

    def _qs(self, cur: AskedQuestion, pid: str) -> tuple[QuestionType, dict[str, Any]]:
        """The question (and its state) this player answers: their speciality's in a specialist round."""
        part = cur.parts.get(cur.part_of.get(pid, ""))
        return (part.question, part.state) if part else (cur.question, cur.state)

    def back_to_lobby(self, pid: str) -> None:
        """Host ends the match (or leaves the podium) and returns to the lobby."""
        self._require_host(pid)
        self._reset_match()
        self.checkpoint = "clear"
        self._say("De vuelta al lobby", None, "info")

    # ------------------------------------------------------------------ save / resume

    def save_and_exit(self, pid: str, now: float) -> dict[str, Any]:
        """Host stores the match in ``self.saved`` and returns everyone to the lobby.

        The match is saved at a question boundary: a question still being played is
        dropped (its chooser picks again when the match is resumed); a pending reveal
        or interlude is finished first.

        Args:
            pid: Player asking (must be the host).
            now: Current time.

        Returns:
            The snapshot (JSON-serialisable); the server writes it to disk.

        Raises:
            GameError: Not host, no match running, or a tie-break in progress.
        """
        self._require_host(pid)
        if self.phase in (LOBBY, FINISHED):
            raise GameError("No hay ninguna partida en curso que guardar")
        for _ in range(4):  # let the reveal and the interlude finish
            if self.phase == INTERLUDE and self.waiting_next:
                self._after_interlude(now)
            elif self.phase in (REVEAL, INTERLUDE):
                self.deadline = now
                self.tick(now)
        cur = self.current
        if self.phase in (TIEBREAK,) or (cur and cur.tiebreak) or self.phase == FINISHED:
            raise GameError("No se puede guardar durante un desempate; termina antes la pregunta")
        chooser = self.chooser_id
        if self.phase in (BRIEFING, READING, ANSWERING) and cur:
            chooser = cur.chooser_id
            if chooser:
                self.chosen_this_round.discard(chooser)
        snapshot = self.snapshot(now, chooser)
        self.saved = snapshot
        self._reset_match()
        self._say("Partida guardada. Se puede continuar desde el menú", None, "info")
        self.checkpoint = "clear"  # the manual save replaces the autosave
        return snapshot

    def snapshot(self, now: float, chooser: str | None) -> dict[str, Any]:
        """The match as plain data (what is written to disk), taken at a question boundary."""
        s = self.settings
        return {
            "version": 1,
            "savedAt": now,
            "settings": {
                "mode": s.mode, "targetPoints": s.target_points, "rounds": s.rounds,
                "categoriesToClose": s.categories_to_close, "hitsToClose": s.hits_to_close,
                "mechanics": list(s.mechanics), "disabled": sorted(s.disabled),
                "access": dict(s.access),
                "director": s.director,
                "family": s.family, "picks": s.picks, "disabledTypes": sorted(s.disabled_types),
                "lateJoin": s.late_join, "latePoints": s.late_points,
            },
            "ceremony": self.ceremony.snapshot(),
            "shownRules": sorted(self.shown_rules),
            "used": sorted(self.used),
            "director": self.director.snapshot(),
            "roundNo": self.round_no,
            "questionNo": self.question_no,
            "presenterMemory": self.memory.snapshot(),
            "chosen": sorted(self.chosen_this_round),
            "lastChooser": self.last_chooser,
            "chooser": chooser,
            "order": list(self.order),
            "players": [
                {
                    "id": p.id, "token": p.token, "name": p.name, "color": p.color, "avatar": p.avatar,
                    "photoVersion": p.photo_version, "points": p.points, "streak": p.streak,
                    "picks": [p.star, p.worst, p.specialist],
                    "closed": list(p.closed), "progress": dict(p.progress),
                    "correct": p.correct_count, "asked": p.asked_count,
                    "catAsked": dict(p.asked), "catRight": dict(p.right),
                }
                for p in (self.players[i] for i in self.order)
            ]
            + [
                {
                    "id": a.player.id, "token": a.player.token, "name": a.player.name, "color": a.player.color,
                    "avatar": a.player.avatar, "photoVersion": a.player.photo_version,
                    "points": a.player.points, "streak": a.player.streak,
                    "picks": [a.player.star, a.player.worst, a.player.specialist],
                    "closed": list(a.player.closed), "progress": dict(a.player.progress),
                    "correct": a.player.correct_count,
                    "asked": a.player.asked_count, "catAsked": dict(a.player.asked),
                    "catRight": dict(a.player.right), "away": a.reason, "slot": a.slot,
                }
                for a in self.away.values()
            ],
        }

    def saved_summary(self) -> dict[str, Any] | None:
        """What the menu shows about the stored match."""
        data = self.saved
        if not data:
            return None
        return {
            "players": [p["name"] for p in data["players"] if not p.get("away")],
            "auto": bool(data.get("auto")),
            "round": data["roundNo"],
            "questions": data["questionNo"],
            "mode": data["settings"]["mode"],
            "savedAt": data["savedAt"],
        }

    def load_saved(self, data: dict[str, Any]) -> None:
        """Adopt a match stored on disk (server start-up).

        Its players are added as disconnected so their phones, which keep the token,
        get their identity back by themselves; the host can then resume.
        """
        self.saved = data
        for saved in data["players"][: self.max_players]:
            if saved["id"] in self.players:
                continue
            player = Player(saved["id"], saved["token"], saved["name"], saved["color"], saved["avatar"], connected=False)
            player.photo_version = saved.get("photoVersion", 0)
            if saved.get("away"):  # kept apart: a kicked phone still has to be recognised
                self.away[player.id] = Away(player, saved["away"], saved.get("slot", 0))
                continue
            self.players[player.id] = player
            self.order.append(player.id)
        self._touch()

    def discard_saved(self, pid: str) -> None:
        """Host forgets the stored match (and the players that only exist because of it)."""
        self._require_host(pid)
        data, self.saved = self.saved, None
        for saved in (data or {}).get("players", []):
            player = self.players.get(saved["id"])
            if player and not player.connected and self.phase in (LOBBY, FINISHED):
                del self.players[saved["id"]]
                self.order.remove(saved["id"])
        self._touch()

    def resume(self, pid: str, now: float) -> None:
        """Host continues the stored match with whoever is here.

        Players of the save that are not connected stay in the match as disconnected
        (their phones rejoin by themselves); players who joined since start from 0.

        Raises:
            GameError: Not host, a match is running, or nothing is saved.
        """
        self._require_host(pid)
        if self.phase not in (LOBBY, FINISHED):
            raise GameError("Ya hay una partida en marcha")
        data = self.saved
        if not data:
            raise GameError("No hay ninguna partida guardada")
        s = self.settings
        cfg = data["settings"]
        s.mode, s.target_points, s.rounds = cfg["mode"], cfg["targetPoints"], cfg["rounds"]
        s.categories_to_close, s.hits_to_close = cfg["categoriesToClose"], cfg["hitsToClose"]
        s.mechanics = [m for m in MECHANICS if m in cfg.get("mechanics", MECHANICS)] or list(MECHANICS)
        s.access = {k: cfg.get("access", {}).get(k, v[0]) for k, v in ACCESS.items()}
        s.director = cfg.get("director", True)
        s.family = cfg.get("family", True)
        s.picks = cfg.get("picks", True)
        s.disabled_types = set(cfg.get("disabledTypes", [])) & self.types.keys()
        s.disabled = {c for c in cfg["disabled"] if c in self.library.categories}
        s.late_join, s.late_points = cfg.get("lateJoin", s.late_join), cfg.get("latePoints", s.late_points)
        self._reset_match()
        self.ceremony = Ceremony.restore(data.get("ceremony"))
        self.shown_rules = set(data.get("shownRules", []))
        self.used = set(data["used"])
        self.director = ShowDirector(**(data.get("director") or {}))
        self.memory = MatchMemory(**(data.get("presenterMemory") or {}))
        self.round_no, self.question_no = data["roundNo"], data["questionNo"]
        self.chosen_this_round = set(data["chosen"])
        self.last_chooser = data["lastChooser"]
        for saved in data["players"]:
            player = self.players.get(saved["id"])
            if saved.get("away"):  # they were out of the match when it was saved
                if player is not None:  # a ghost created at load time or a present phone
                    del self.players[saved["id"]]
                    if saved["id"] in self.order:
                        self.order.remove(saved["id"])
                ghost = Player(saved["id"], saved["token"], saved["name"], saved["color"], saved["avatar"], connected=False)
                ghost.photo_version = saved.get("photoVersion", 0)
                for attr, key in (("points", "points"), ("correct_count", "correct"), ("asked_count", "asked")):
                    setattr(ghost, attr, saved[key])
                ghost.streak = saved.get("streak", 0)
                ghost.star, ghost.worst, ghost.specialist = (list(saved.get("picks") or []) + [None] * 3)[:3]
                ghost.closed, ghost.progress = list(saved["closed"]), dict(saved["progress"])
                ghost.asked, ghost.right = dict(saved.get("catAsked", {})), dict(saved.get("catRight", {}))
                self.away[ghost.id] = Away(ghost, saved["away"], saved.get("slot", 0))
                continue
            if player is None:
                if len(self.players) >= self.max_players:
                    continue
                name = saved["name"]
                while any(name_key(o.name) == name_key(name) for o in self.players.values()):
                    name += "*"
                color = saved["color"]
                if color in self.taken_colors(None):
                    color = next((c for c in PALETTE_COLORS if c not in self.taken_colors(None)), color)
                player = Player(saved["id"], saved["token"], name, color, saved["avatar"], connected=False)
                player.photo_version = saved.get("photoVersion", 0)
                self.players[player.id] = player
            player.points, player.streak = saved["points"], saved.get("streak", 0)
            player.star, player.worst, player.specialist = (list(saved.get("picks") or []) + [None] * 3)[:3]
            player.closed, player.progress = list(saved["closed"]), dict(saved["progress"])
            player.correct_count, player.asked_count = saved["correct"], saved["asked"]
            player.asked, player.right = dict(saved.get("catAsked", {})), dict(saved.get("catRight", {}))
        self.order = [i for i in data["order"] if i in self.players] + [
            i for i in self.players if i not in data["order"]
        ]
        self.chosen_this_round &= set(self.players)
        saved_ids = {p["id"] for p in data["players"]}
        newcomers = [pid for pid in self.players if pid not in saved_ids]
        late = self._late_points(exclude=newcomers)  # people who joined since: the host's late-join rule
        for pid in newcomers:
            self.players[pid].points = late
        self.saved = None
        self._say("Se reanuda la partida guardada", None, "start")
        chooser = data["chooser"]
        if chooser not in self.players or not self.players[chooser].connected:
            chooser = self._next_chooser()
        self._begin_choosing(chooser, now)

    # ------------------------------------------------------------------ choosing

    def _next_chooser(self) -> str | None:
        """Next connected player, in join order, who has not chosen this round."""
        if not self.order:
            return None
        start = self.order.index(self.last_chooser) + 1 if self.last_chooser in self.order else 0
        for i in range(len(self.order)):
            pid = self.order[(start + i) % len(self.order)]
            if self.players[pid].connected and pid not in self.chosen_this_round:
                return pid
        return None

    def _allowed(self, chooser: str | None) -> Callable[[QuestionType], bool]:
        """Filter of askable questions: those about a player need one who chose, and someone to guess."""
        can_be_subject = bool(
            chooser and chooser in self.players and self.players[chooser].connected
            and len(self._connected()) >= 2
        )
        count = len(self._connected())
        return lambda q: (q.type_id not in self.settings.disabled_types and count >= q.min_players
                          and (can_be_subject or not q.about_chooser))

    def _offer_categories(self, chooser: str | None) -> list[str]:
        allowed = self._allowed(chooser)
        enabled = [c for c in self.enabled_categories() if any(allowed(q) for q in c.questions)]
        available = [c for c in enabled if any(q.unused(self.used) and allowed(q) for q in c.questions)]
        if not available and enabled:
            self.used.clear()
            self._say("Se han agotado las preguntas: a partir de ahora se pueden repetir", None, "warn")
            available = enabled
        return [c.id for c in available]

    def _hit_rate(self, pid: str, cat: str) -> float:
        """Laplace-smoothed hit rate of a player in a category, this match."""
        player = self.players[pid]
        return (player.right.get(cat, 0) + 1) / (player.asked.get(cat, 0) + 2)

    def _best_worst(self, pid: str, cats: list[str]) -> tuple[str, str]:
        """Best and worst category of a player (ties at random, always two distinct ones)."""
        order = cats[:]
        self.rng.shuffle(order)  # random tie-break: the sort below is stable
        order.sort(key=lambda c: self._hit_rate(pid, c))
        return order[-1], order[0]

    def _wait_for_questions(self, chooser: str | None, now: float) -> None:
        """A missing player can temporarily make every enabled question unplayable."""
        self.phase = CHOOSING
        self.chooser_id = chooser
        self.choice = self.current = self.interlude = self.deadline = None
        self.offered = []
        self._freeze(None, "noQuestions", now)
        self._say("No hay preguntas compatibles. Esperad a que vuelva alguien o cambiad los filtros.",
                  None, "pause")

    def _begin_choosing(self, chooser: str | None, now: float) -> None:
        normal = self._offer_categories(chooser)
        if not normal:
            self._wait_for_questions(chooser, now)
            return
        available = normal + ([SPECIALIST_ID] if self._specialist_available() else [])
        others = [p.id for p in self._connected() if p.id != chooser]
        enabled = [m for m in MECHANICS if m in self.settings.mechanics]
        usable = [
            m for m in enabled
            if (m != "rival" or others) and (m != "ruleta" or len(available) >= 2)
            and (m != "moneda" or len(normal) >= 2)
            and (m == "eleccion" or chooser)
        ]
        if self.settings.director and len(usable) > 1:
            usable = [m for m in usable if m != self.director.last_mechanic]
        mechanic = self.rng.choice(usable) if usable else "eleccion"
        actor = chooser
        stats = None
        if mechanic == "eleccion":
            offered = (self.director.offer(available, CHOICE_OFFER, self.rng) if self.settings.director
                       else self.rng.sample(available, min(CHOICE_OFFER, len(available))))
        elif mechanic == "moneda":
            assert chooser
            offered = list(self._best_worst(chooser, normal))
            player = self.players[chooser]
            stats = {
                face: (player.right.get(cat, 0) / player.asked[cat] if player.asked.get(cat) else None)
                for face, cat in zip(("cara", "cruz"), offered)
            }
        else:
            offered = list(available)
            if mechanic == "rival":
                actor = self.rng.choice(others)
        self.phase = CHOOSING
        self.checkpoint = "save"  # a clean boundary: the server autosaves here
        self.chooser_id = chooser
        self.offered = offered
        self.current = None
        self.interlude = None
        intro = now + CHOICE_INTRO
        self.choice = {
            "mechanic": mechanic, "chooserId": chooser, "actorId": actor, "offered": offered,
            "introUntil": intro, "spinAt": None, "revealUntil": None, "result": None,
            "outcome": None, "stats": stats,
        }
        self.deadline = intro + self._act_delay(actor)
        self._host(self._line([f"turno.{mechanic}", "turno"], nombre=self.players[chooser].name if chooser in self.players else None,
                              otro=self.players[actor].name if actor in self.players else None))
        self._touch()

    def _act_delay(self, actor: str | None) -> float:
        player = self.players.get(actor) if actor else None
        return self.timing.choose if player and player.connected else 1.5

    def _actor_gone(self, pid: str, now: float, removed: bool = False) -> None:
        """The chooser or the actor left or dropped during choosing: the engine acts soon."""
        ch = self.choice
        if removed and ch:
            if ch["chooserId"] == pid:
                ch["chooserId"] = None
            if ch["actorId"] == pid:
                ch["actorId"] = None
        if ch and ch["result"] is None and ch["actorId"] in (pid, None):
            self.deadline = min(self.deadline or now, max(now + 1.5, ch["introUntil"]))

    def _check_choice(self, pid: str, mechanics: tuple[str, ...], now: float) -> dict[str, Any]:
        """Validate that ``pid`` may act now in the current choice.

        Returns:
            The current choice.

        Raises:
            GameError: Paused, wrong phase, wrong actor or mechanic, intro, or already done.
        """
        if self.paused:
            raise GameError("La partida está en pausa")
        ch = self.choice
        if self.phase != CHOOSING or ch is None:
            raise GameError("Ahora no toca elegir categoría")
        if pid != ch["actorId"]:
            raise GameError("No es tu turno de elegir")
        if ch["mechanic"] not in mechanics:
            raise GameError("Esa acción no corresponde a esta mecánica")
        if now < ch["introUntil"]:
            raise GameError("Espera un momento")
        if ch["result"] is not None:
            raise GameError("Ya se ha elegido")
        return ch

    def spin(self, pid: str, now: float) -> None:
        """The actor spins the wheel or tosses the coin (ruleta / moneda)."""
        self._check_choice(pid, ("ruleta", "moneda"), now)
        self._do_spin(now)

    def choose(self, pid: str, category_id: str, now: float) -> None:
        """The actor picks a category (rival / eleccion)."""
        ch = self._check_choice(pid, ("rival", "eleccion"), now)
        if category_id not in ch["offered"]:
            raise GameError("Esa categoría no está disponible")
        self._do_pick(category_id, now)

    def _name_of(self, pid: str | None) -> str:
        player = self.players.get(pid) if pid else None
        return player.name if player else "Alguien"

    def _cat_text(self, cid: str) -> str:
        cat = self.SPECIAL_CATEGORY if cid == SPECIALIST_ID else self.library.categories[cid]
        return f"{cat.icon} {cat.name}"

    def _do_spin(self, now: float) -> None:
        ch = self.choice
        assert ch is not None
        ch["spinAt"] = now
        if ch["mechanic"] == "ruleta":
            ch["result"] = self.rng.choice(ch["offered"])
            ch["revealUntil"] = now + WHEEL_TIME
            self._say(f"Ruleta: sale {self._cat_text(ch['result'])}", ch["chooserId"], "choose")
        else:
            ch["outcome"] = self.rng.choice(("cara", "cruz"))
            ch["result"] = ch["offered"][0 if ch["outcome"] == "cara" else 1]
            ch["revealUntil"] = now + COIN_TIME
            self._say(f"Cara o cruz ({ch['outcome']}): {self._cat_text(ch['result'])}", ch["chooserId"], "choose")
        self.deadline = ch["revealUntil"]
        self._touch()

    def _do_pick(self, category_id: str, now: float) -> None:
        ch = self.choice
        assert ch is not None
        ch["spinAt"], ch["result"], ch["revealUntil"] = now, category_id, now + PICK_REVEAL
        self.deadline = ch["revealUntil"]
        text = self._cat_text(category_id)
        if ch["mechanic"] == "rival":
            self._say(f"{self._name_of(ch['actorId'])} elige por {self._name_of(ch['chooserId'])}: {text}",
                      ch["actorId"], "choose")
        elif ch["chooserId"]:
            self._say(f"{self._name_of(ch['chooserId'])} elige {text}", ch["chooserId"], "choose")
        else:
            self._say(f"Categoría al azar: {text}", None, "choose")
        self._touch()

    def _auto_choice(self, now: float) -> None:
        """Nobody acted in time: the engine spins, tosses or picks at random."""
        ch = self.choice
        assert ch is not None
        if ch["mechanic"] in ("ruleta", "moneda"):
            self._do_spin(now)
        else:
            self._do_pick(self.rng.choice(ch["offered"]), now)
        if ch["chooserId"] or ch["mechanic"] == "rival":
            self.log[-1]["text"] += " (al azar: se acabó el tiempo)"

    def _ask(self, category_id: str, now: float) -> None:
        if category_id == SPECIALIST_ID:
            if self._ask_specialist(now):
                if self.chooser_id:
                    self.chosen_this_round.add(self.chooser_id)
                    self.last_chooser = self.chooser_id
                return
            available = self._offer_categories(self.chooser_id)
            if not available:
                self._wait_for_questions(self.chooser_id, now)
                return
            category_id = self.rng.choice(available)
        category = self.library.categories[category_id]
        allowed = self._allowed(self.chooser_id)
        director = self.director if self.settings.director else None
        question = pick_question(category, self.used, self.history, self.rng, allowed, director)
        if question is None and any(allowed(q) for q in category.questions):
            self.used -= {q.key for q in category.questions}
            question = pick_question(category, self.used, self.history, self.rng, allowed, director)
        if question is None:  # participation changed after the offer
            others = self._offer_categories(self.chooser_id)
            if not others:
                self._wait_for_questions(self.chooser_id, now)
                return
            category = self.library.categories[self.rng.choice(others)]
            question = pick_question(category, self.used, self.history, self.rng, allowed, director)
            assert question is not None
        participants = [p.id for p in self._connected()]
        self._start_question(category, question, participants, now, tiebreak=False)
        if self.chooser_id:
            self.chosen_this_round.add(self.chooser_id)
            self.last_chooser = self.chooser_id

    def _duration(self, question: QuestionType) -> float:
        mode = self.settings.access["answerTime"]
        if mode == "default" and self.settings.family:
            return max(20, round(question.time_limit * 1.5))
        return question.time_limit * {"long": 1.5, "double": 2}.get(mode, 1)

    def _apply_access(self, cur: AskedQuestion) -> None:
        options = self.settings.access
        cur.unlimited = options["answerTime"] == "unlimited"
        cur.speed_factor = 0 if cur.unlimited else {"normal": 1, "half": .5, "off": 0}[options["speedBonus"]]
        cur.advance = options["advance"]

    def reading_signal(self, key: str, started: bool, now: float) -> None:
        """A speaking TV owns the reading clock until its queue drains or the watchdog expires."""
        cur = self.current
        if self.phase != READING or not cur or cur.parts or key != cur.reading_id:
            return
        if started and not cur.speaking:
            cur.speaking = True
            cur.open_at = self.deadline = now + min(180, max(45, 3 * cur.read + 30))
        elif not started and cur.speaking:
            cur.speaking = False
            cur.open_at = self.deadline = now
        else:
            return
        cur.deadline = cur.open_at + cur.duration
        self._touch()
        if not self.paused:
            self._step(now)

    def host_question_action(self, pid: str, action: str, key: str, now: float) -> None:
        self._require_host(pid)
        cur = self.current
        if not cur or key != cur.reading_id or self.paused or self.phase not in (READING, ANSWERING):
            raise GameError("La pregunta ya ha cambiado o está en pausa")
        if action == "repeat" and not cur.parts:
            cur.repeat += 1
            if self.phase == READING:
                cur.speaking = False
                cur.reading_id = secrets.token_hex(8)
                cur.open_at = self.deadline = now + max(3, cur.read)
                cur.deadline = cur.open_at + cur.duration
        elif action == "closeAnswers" and cur.unlimited and self.phase == ANSWERING:
            if cur.stage == "subject":
                self._void(now, penalty=False)
            else:
                self._reveal(now)
        elif action == "skipReading" and self.phase == READING:
            cur.open_at = self.deadline = now
            cur.deadline = now + cur.duration
            self._step(now)
        else:
            raise GameError("Acción no disponible")
        self._touch()

    def _start_question(
        self,
        category: Category,
        question: QuestionType,
        participants: list[str],
        now: float,
        tiebreak: bool,
    ) -> None:
        self.used.add(question.key)
        self.used.update(question.source_keys)
        self.history.mark(question.key, now, question.source_keys)
        self.question_no += 0 if tiebreak else 1
        family = self.settings.family
        read = max(question.read_time, 5 + len(question.prompt) / 18) if family else question.read_time
        intro = self._intro_line(category, question, tiebreak)
        if intro and self.settings.presenter and not family:
            read += min(INTRO_READ_MAX, speech_seconds(intro["text"]))  # she says it before the prompt
        lead = self._line("pregunta.muletilla")  # "Vamos a ver…", then a pause, then the prompt
        if lead:
            lead["gap"] = LEAD_PAUSE_MS if lead["text"].rstrip().endswith(("…", "...")) else 250
            if self.settings.presenter:
                read += speech_seconds(lead["text"]) + lead["gap"] / 1000
        duration = self._duration(question)
        open_at = now + read
        subject = None
        if question.about_chooser and not tiebreak and self.chooser_id in participants:
            subject = self.chooser_id
        asked = AskedQuestion(
            number=self.question_no,
            category=category,
            question=question,
            state=question.prepare(self.rng),
            chooser_id=None if tiebreak else self.chooser_id,
            open_at=open_at,
            deadline=open_at + duration, family=family, read=read, duration=duration,
            before={pid: (rank, self.players[pid].points) for pid, rank in self._ranks().items()},
            participants=participants,
            tiebreak=tiebreak,
            subject_id=subject,
            stage="subject" if subject else "",
            lead=lead,
        )
        if question.collective:
            question.begin(asked.state, {p: self.players[p].name for p in participants}, self.rng)
            asked.stage = asked.state["stage"]
        self._apply_access(asked)
        self.current = asked
        self._host(intro)
        rules = self.settings.access["rulesMode"]
        brief = (rules == "always" or (rules == "default" and family)
                 or (rules == "first" and question.type_id not in self.shown_rules))
        if brief:
            self.shown_rules.add(question.type_id)
        self.phase = BRIEFING if brief else READING
        self.deadline = (now + max(8, sum(map(len, question.rules)) / 12)
                         if asked.advance == "auto" else None) if brief else open_at
        self._touch()

    def _intro_line(self, category: Category, question: QuestionType, tiebreak: bool) -> dict[str, Any] | None:
        """Her words before the prompt: about the kind of question, the category or anything."""
        if tiebreak:
            cues = ["desempate.pregunta", "pregunta"]
        else:
            roll = self.presenter.rng.random()
            fans = [p for p in self._connected() if p.star == category.id]
            haters = [p for p in self._connected() if p.worst == category.id]
            if (fans or haters) and roll < 0.6:
                who = self.presenter.rng.choice(fans or haters)
                line = self._line("pregunta.estrella" if fans else "pregunta.peor", nombre=who.name,
                                  categoria=category.name)
                if line:
                    return line
            cues = [f"pregunta.tipo.{question.type_id}"] if roll < 0.5 else []
            cues += [f"pregunta.categoria.{category.id}"] if roll < 0.8 else []
            cues.append("pregunta")
        return self._line(cues, categoria=category.name, tipo=question.display_name,
                          nombre=self._name_of(self.chooser_id) if self.chooser_id in self.players else None)

    # ------------------------------------------------------------------ answering

    def submit_answer(self, pid: str, raw: Any, now: float) -> None:
        """Store a player's answer (one per question, cannot be changed)."""
        cur = self.current
        if self.paused:
            raise GameError("La partida está en pausa")
        if self.phase != ANSWERING or cur is None:
            raise GameError("Ahora no se puede responder")
        if pid not in cur.participants:
            raise GameError("No participas en esta pregunta")
        if pid in cur.answers or pid in cur.exempt:
            raise GameError("Ya has respondido")
        question, state = self._qs(cur, pid)
        if now < cur.open_at + question.answer_delay:
            raise GameError("Espera a que termine la presentación")
        choosing_self = cur.stage == "subject"
        if choosing_self and pid != cur.subject_id:
            subject = self.players.get(cur.subject_id or "")
            raise GameError(f"Espera: primero elige {subject.name if subject else 'el otro jugador'}")
        if not cur.unlimited and now > cur.deadline + ANSWER_GRACE:
            raise GameError("¡Se acabó el tiempo!")
        try:
            value = (question.normalize_player(raw, state, pid) if question.collective
                     else question.normalize_answer(raw, state))
        except AnswerError as exc:
            raise GameError(str(exc)) from exc
        if choosing_self:
            cur.question.set_reference(value, cur.state)
        elapsed = max(0.0, now - cur.open_at if cur.unlimited else min(now - cur.open_at, cur.duration))
        cur.answers[pid] = Answer(
            value,
            question.answer_for_display(value, state),
            elapsed,
            Evaluation(False) if question.collective else question.evaluate(value, state),
        )
        if choosing_self:
            self._begin_guessing(now)
        self._touch()

    def _begin_guessing(self, now: float) -> None:
        """The subject has answered: the clock starts again for the others to guess."""
        cur = self.current
        assert cur is not None
        cur.stage = "guess"
        cur.open_at = now
        cur.deadline = now + cur.duration
        self.deadline = cur.deadline
        subject = self.players[cur.subject_id or ""]
        self._say(f"{subject.name} ya ha elegido: ¿lo conocéis?", subject.id, "info")

    def _void(self, now: float, penalty: bool) -> None:
        """The subject did not answer (time ran out, left or cannot see it): nobody scores."""
        cur = self.current
        assert cur is not None
        subject = self.players.get(cur.subject_id or "")
        cur.void = "timeout" if penalty else "gone"
        cur.stage = ""
        for pid in cur.participants:
            if pid in self.players:
                cur.results[pid] = Result(exempt=True)
        if subject and penalty:
            lost = max(0, min(SUBJECT_TIMEOUT, subject.points))
            subject.points -= lost
            cur.results[subject.id] = Result(points=-lost, detail="No elegiste a tiempo")
            self._say(f"{subject.name} no eligió a tiempo: pregunta anulada (−{lost})", subject.id, "warn")
        else:
            name = subject.name if subject else "el jugador"
            self._say(f"Pregunta anulada: {name} no puede responder", cur.subject_id, "warn")
        self._host(self._line("revelar.anulada", nombre=subject.name if subject else None))
        self.phase = REVEAL
        self.deadline = None if cur.advance == "manual" or (cur.advance == "default" and cur.family) else now + self.timing.reveal
        self._touch()

    def report_unavailable(self, pid: str, now: float) -> None:
        """A phone could not show this question (e.g. map failed to load).

        The player is exempt: no points, no penalty, and the question does not
        count against them.
        """
        cur = self.current
        if self.phase not in (READING, ANSWERING) or cur is None or pid not in cur.participants:
            return
        if pid not in cur.answers and pid not in cur.exempt:
            cur.exempt.add(pid)
            self._say(f"{self.players[pid].name} no puede ver esta pregunta: no le cuenta", pid, "warn")

    def _everyone_answered(self) -> bool:
        cur = self.current
        assert cur is not None
        waiting = [
            pid for pid in cur.participants
            if pid not in cur.answers and pid not in cur.exempt
            and pid in self.players and self.players[pid].connected
        ]
        return not waiting

    # ------------------------------------------------------------------ scoring

    def _reveal(self, now: float) -> None:
        cur = self.current
        assert cur is not None
        q = cur.question
        subject = cur.subject_id
        custom = {}
        if q.collective:
            answers = {pid: a.value for pid, a in cur.answers.items()}
            if q.advance(cur.state, answers, self.rng):
                cur.answers.clear()
                cur.stage = cur.state["stage"]
                cur.open_at = now
                cur.deadline = self.deadline = now + cur.duration
                self._touch()
                return
            results = q.resolve(cur.state, answers)
            custom = cur.state.get("points", {})
            for pid, answer in cur.answers.items():
                answer.evaluation = results.get(pid, Evaluation(False))
        correct_times = [a.elapsed for pid, a in cur.answers.items() if a.evaluation.correct and pid != subject]
        fastest = min(correct_times) if correct_times and not q.collective else None
        previous_streaks = {pid: self.players[pid].streak for pid in cur.participants if pid in self.players}
        hits = misses = 0
        for pid in cur.participants:
            player = self.players.get(pid)
            if player is None or pid == subject:
                continue
            res = Result()
            cur.results[pid] = res
            if pid in cur.exempt:
                res.exempt = True
                continue
            answer = cur.answers.get(pid)
            own, _ = self._qs(cur, pid)
            if not cur.tiebreak:
                player.asked_count += 1
                if not cur.parts:
                    player.asked[cur.category.id] = player.asked.get(cur.category.id, 0) + 1
            if answer is not None:
                res.answered = True
                res.correct = answer.evaluation.correct
                res.detail = answer.evaluation.detail
                res.elapsed = answer.elapsed
            if cur.tiebreak:
                continue
            if res.correct:
                assert answer is not None
                if subject:
                    hits += 1
                    res.points = GUESS_POINTS
                elif q.collective:
                    res.points = custom.get(pid, q.base_points)
                else:
                    speed = max(0.0, 1 - answer.elapsed / cur.duration)
                    res.points = own.base_points + round(own.base_points * SPEED_BONUS * speed * cur.speed_factor)
                self._credit_hit(cur, player, res, fastest=answer.elapsed == fastest)
            else:
                res.points = custom.get(pid, 0)
                misses += int(res.answered)
            if not (subject or q.collective or cur.parts):
                self._apply_taste(player, cur, res, own.base_points)
            player.points += res.points + res.bonus
            self._track(player, res)
        if subject:
            self._score_subject(cur, hits, misses)
        if not cur.tiebreak:
            if self.choice:
                self.director.record_turn(self.choice["mechanic"], cur.category.id)
            if not cur.parts:
                self.director.record(q, [r.correct for r in cur.results.values() if not r.exempt])
            self.ceremony.record(cur, self._ranks(), self._qs, {pid: p.points for pid, p in self.players.items()})
            self._comment_reveal(cur, previous_streaks)
        self.phase = REVEAL
        self.deadline = None if cur.advance == "manual" or (cur.advance == "default" and cur.family) else now + self.timing.reveal
        self._touch()

    def _comment_reveal(self, cur: AskedQuestion, previous_streaks: dict[str, int]) -> None:
        names = {pid: p.name for pid, p in self.players.items()}
        if cur.subject_id in self.players:
            res = cur.results.get(cur.subject_id or "")
            good = bool(res and res.correct)
            self._host(self._line([f"revelar.conoces.{'bien' if good else 'mal'}", "revelar.mixto"],
                                  nombre=names[cur.subject_id or ""], categoria=cur.category.name))
            return
        outcomes = [
            Outcome(pid, r.correct, r.answered, r.elapsed)
            for pid, r in cur.results.items() if not r.exempt and pid in self.players
        ]
        before = {pid: rank for pid, (rank, _) in cur.before.items() if pid in self.players}
        performances = {
            outcome.pid: Performance(outcome.correct, outcome.answered, cur.results[outcome.pid].taste == "estrella",
                                     previous_streaks[outcome.pid])
            for outcome in outcomes
        }
        memories = self.memory.observe(
            cur.number, cur.category.id, cur.category.name, performances,
            {pid: rank for pid, (rank, _) in cur.before.items()}, self._ranks(),
        )
        if self.settings.presenter and not self.paused:
            for memory in memories:
                values = {"nombre": names[memory.players[0]], **memory.values}
                if len(memory.players) > 1:
                    values["otro"] = names[memory.players[1]]
                if line := self._line(memory.cue, **values):
                    self._host(line)
                    self.memory.mark_spoken(cur.number, memory)
                    return
        cues, values = reveal_cues(outcomes, names, before, cur.chooser_id, cur.category.name, self.presenter.rng)
        self._host(self._line(cues, **values))

    def _track(self, player: Player, res: Result) -> None:
        """Streak and round figures the interlude and the presenter talk about."""
        if res.correct:
            player.streak = max(0, player.streak) + 1
        else:
            player.streak = min(0, player.streak) - 1
        stats = self.round_stats.setdefault(player.id, {"hits": 0, "misses": 0, "points": 0, "fastest": 0})
        stats["hits" if res.correct else "misses"] += 1
        stats["points"] += res.points + res.bonus
        stats["fastest"] += int(res.fastest)

    def _credit_hit(self, cur: AskedQuestion, player: Player, res: Result, fastest: bool) -> None:
        """A good answer: category progress and closing (``res.points`` already set)."""
        res.fastest = fastest
        player.correct_count += 1
        if cur.parts:  # a speciality is not a category of the match: no progress to close
            return
        cat = cur.category.id
        player.right[cat] = player.right.get(cat, 0) + 1
        player.progress[cat] = player.progress.get(cat, 0) + 1
        if cat not in player.closed and player.progress[cat] >= self.settings.hits_to_close:
            player.closed.append(cat)
            res.closed = cur.category.name
            res.bonus += CLOSE_BONUS
            self._say(f"{player.name} cierra {cur.category.icon} {cur.category.name} "
                      f"con {player.progress[cat]} aciertos", player.id, "close")

    def _score_subject(self, cur: AskedQuestion, hits: int, misses: int) -> None:
        """The subject wins for each friend who knew them and loses for each who did not.

        It counts as a hit (category progress) when at least half of
        those who answered guessed right. Points never drop below zero.
        """
        player = self.players.get(cur.subject_id or "")
        if player is None:
            return
        answer = cur.answers.get(player.id)
        res = Result(answered=True, elapsed=answer.elapsed if answer else None)
        cur.results[player.id] = res
        player.asked_count += 1
        voters = hits + misses
        res.detail = f"Te han acertado {hits} de {voters}" if voters else "Nadie ha respondido"
        points = hits * SUBJECT_HIT - misses * SUBJECT_MISS
        res.points = points  # may be negative, also the player's total
        res.correct = hits > 0 and 2 * hits >= voters
        if res.correct:
            self._credit_hit(cur, player, res, fastest=False)
        player.points += res.points + res.bonus
        self._track(player, res)

    def _tiebreak_key(self, cur: AskedQuestion, pid: str) -> tuple[bool, float, float]:
        answer = cur.answers.get(pid)
        if answer is None:
            return (False, -1.0, 0.0)
        return (answer.evaluation.correct, answer.evaluation.closeness, -answer.elapsed if cur.speed_factor else 0.0)

    # ------------------------------------------------------------------ interlude

    def _begin_interlude(self, now: float) -> None:
        """Scoreboard between questions; at the end of a round it also gives out awards."""
        cur = self.current
        assert cur is not None
        ranks = self._ranks()
        round_end = self._next_chooser() is None
        self.interlude = {
            "round": self.round_no,
            "roundEnd": round_end,
            "changes": {
                pid: {"from": cur.before[pid][0], "to": ranks[pid],
                      "gained": self.players[pid].points - cur.before[pid][1]}
                for pid in ranks if pid in cur.before
            },
            "awards": self._round_awards() if round_end else [],
        }
        self.phase = INTERLUDE
        self.deadline = now + self.timing.interlude
        standings = [
            Standing(pid, self.players[pid].name, self.players[pid].points, rank,
                     cur.before.get(pid, (rank, 0))[0], self.players[pid].streak)
            for pid, rank in ranks.items()
        ]
        closed = [(self.players[pid].name, cur.category.name) for pid, r in cur.results.items()
                  if r.closed and pid in self.players]
        cues, values = interlude_cues(standings, self.round_no, round_end, closed, self.presenter.rng)
        self._host(self._line(cues, **values))
        self._touch()

    def _round_awards(self) -> list[dict[str, Any]]:
        """Funny prizes for the round that ends; only given when someone clearly wins one."""
        stats = {pid: s for pid, s in self.round_stats.items() if pid in self.players}
        awards = []
        for kind, key in (("puntos", "points"), ("aciertos", "hits"), ("rapido", "fastest"), ("gafe", "misses")):
            top = max((s[key] for s in stats.values()), default=0)
            winners = [pid for pid, s in stats.items() if s[key] == top]
            if top > 0 and len(winners) == 1:
                awards.append({"kind": kind, "player": winners[0], "value": int(top)})
        return awards

    def _after_interlude(self, now: float) -> None:
        self.waiting_next = False
        self.interlude = None
        if self._check_end(end_of_round=False, now=now):
            return
        chooser = self._next_chooser()
        if chooser is None:
            if self.settings.mode == "rounds" and self.round_no >= self.settings.rounds:
                if self._check_end(end_of_round=True, now=now):
                    return
            self.round_no += 1
            self.chosen_this_round.clear()
            self.round_stats.clear()
            chooser = self._next_chooser()
            if self._connected():
                self._say(f"Empieza la ronda {self.round_no}", None, "round")
        self._begin_choosing(chooser, now)

    # ------------------------------------------------------------------ victory

    def _rank_key(self, player: Player) -> tuple[int, ...]:
        if self.settings.mode == "categories":
            return (len(player.closed), player.points)
        return (player.points,)

    def ranking_ids(self) -> list[str]:
        return self._ranking_ids()

    def _ranks(self) -> dict[str, int]:
        """Place of each player, in ranking order; ties share it (1, 1, 3...)."""
        keys = {pid: self._podium_key(pid) for pid in self.order}
        return {pid: 1 + sum(k > keys[pid] for k in keys.values()) for pid in self._ranking_ids()}

    def _podium_key(self, pid: str) -> tuple:
        return (self.phase == FINISHED and pid in self.winners, self._rank_key(self.players[pid]))

    def _ranking_ids(self) -> list[str]:
        return sorted(self.order, key=self._podium_key, reverse=True)

    def _check_end(self, end_of_round: bool, now: float) -> bool:
        """Finish or start a tie-break if someone met the victory condition."""
        everyone = [self.players[pid] for pid in self.order]
        if not everyone:
            return False
        s = self.settings
        if s.mode == "points":
            reached = [p for p in everyone if p.points >= s.target_points]
        elif s.mode == "categories":
            reached = [p for p in everyone if len(p.closed) >= s.categories_to_close]
        else:
            reached = everyone if end_of_round else []
        if not reached:
            return False
        best = max(self._rank_key(p) for p in reached)
        top = [p.id for p in reached if self._rank_key(p) == best]
        if len(top) == 1:
            self._finish(top, now)
        else:
            self._start_tiebreak(top, now)
        return True

    def _start_tiebreak(self, pids: list[str], now: float) -> None:
        self.tiebreak_players = list(pids)
        self.tiebreak_attempt += 1
        self.phase = TIEBREAK
        self.current = None
        self.interlude = None
        self.deadline = now + self.timing.tiebreak_intro
        names = ", ".join(self.players[p].name for p in pids)
        self._say(f"¡Empate entre {names}! Pregunta de desempate", None, "tiebreak")
        joined = " y ".join(self.players[p].name for p in pids)
        self._host(self._line("desempate", nombres=joined))

    def _ask_tiebreak(self, now: float) -> None:
        pool = [(c, q) for c in self.enabled_categories() for q in c.questions
                if not q.about_chooser and not q.collective and q.type_id not in self.settings.disabled_types]
        fresh = [(c, q) for c, q in pool if q.unused(self.used)] or pool
        players = [p for p in self.tiebreak_players if p in self.players]
        if not fresh or len(players) < 2:
            self._finish(players, now)
            return
        best = max(q.tiebreak_priority for _, q in fresh)
        category, question = self.rng.choice([(c, q) for c, q in fresh if q.tiebreak_priority == best])
        self._start_question(category, question, players, now, tiebreak=True)

    def _resolve_tiebreak(self, now: float) -> None:
        cur = self.current
        assert cur is not None
        players = [p for p in cur.participants if p in self.players]
        keys = {pid: self._tiebreak_key(cur, pid) for pid in players}
        best = max(keys.values(), default=(False, -1.0, 0.0))
        contenders = [pid for pid, k in keys.items() if k == best]
        if (best[0] or best[1] > 0) and len(contenders) == 1:
            self._finish(contenders, now)
        elif self.tiebreak_attempt >= MAX_TIEBREAKS:
            self._finish(contenders if best[0] or best[1] > 0 else players, now)
        else:
            self._start_tiebreak(contenders if len(contenders) > 1 else players, now)

    def show_ceremony(self, pid: str, page: int) -> None:
        self._require_host(pid)
        if self.phase != FINISHED:
            raise GameError("La partida aún no ha terminado")
        summary = self.ceremony.public(self.players)
        if type(page) is not int or not -1 <= page < summary["pages"]:
            raise GameError("Esa página del resumen no existe")
        if page == self.ceremony_page:
            return
        opening = self.ceremony_page < 0
        self.ceremony_page = page
        if page >= 0:
            awards = summary["awards"][page * 4:page * 4 + 4]
            line = self._line("final.ceremonia") if opening else None
            award = next((a for a in awards if len(a["winners"]) == 1), None)
            names = " y ".join(self.players[p].name for p in award["winners"][0]) if award else ""
            self._host(line, self._line("final.premio", nombre=names, premio=award["title"]) if award else None)
        self._touch()

    def _finish(self, winners: list[str], now: float) -> None:
        self.phase = FINISHED
        self.checkpoint = "clear"  # nothing left to recover
        self.winners = list(winners)
        self.deadline = None
        names = " y ".join(self.players[w].name for w in winners if w in self.players)
        alive = [w for w in winners if w in self.players]
        if len(alive) == 1:
            self._host(self._line("final.ganador", nombre=self.players[alive[0]].name))
        elif alive:
            self._host(self._line("final.empate", nombres=names))
        self._say(f"🏆 ¡{'Ganan' if len(winners) > 1 else 'Gana'} {names}!" if names else "Fin de la partida", None, "win")

    # ------------------------------------------------------------------ clock

    def tick(self, now: float) -> None:
        """Advance timers. Call often (the server does it 5 times a second)."""
        last = self._last_tick if self._last_tick is not None else now
        self._last_tick = now
        if self.phase in PLAYING_PHASES and not self.paused:
            self._check_afk(now)
        if self.phase in PLAYING_PHASES and (self.paused or not self._connected()):
            # nobody is connected: freeze the clock instead of playing alone
            delta = now - last
            if self.deadline is not None:
                self.deadline += delta
            if self.current is not None:
                self.current.open_at += delta
                self.current.deadline += delta
            return
        for _ in range(6):  # several transitions may be due after a long pause
            if not self._step(now):
                break

    def _step(self, now: float) -> bool:
        cur = self.current
        if self.phase == PICKING:
            self._shorten_picking_if_ready(now)
            if self.deadline is not None and now >= self.deadline:
                self._end_picking(now)
                return True
        if self.phase == CHOOSING and self.deadline is not None and now >= self.deadline:
            if self.choice and self.choice["result"] is None:
                self._auto_choice(now)
            elif self.choice:
                self._ask(self.choice["result"], now)
            else:
                self._ask(self.rng.choice(self.offered), now)
            return True
        if self.phase == BRIEFING and cur and self.deadline is not None and now >= self.deadline:
            self.skip_wait(self.host_id, now)
            return True
        if self.phase == READING and cur and now >= cur.open_at:
            self.phase = ANSWERING
            self.deadline = cur.deadline
            self._touch()
            return True
        if self.phase == ANSWERING and cur and cur.stage == "subject":
            if cur.subject_id not in self.players or cur.subject_id in cur.exempt:
                self._void(now, penalty=False)
                return True
            if not cur.unlimited and now >= cur.deadline + ANSWER_GRACE:
                self._void(now, penalty=True)
                return True
            return False
        if self.phase == ANSWERING and cur and cur.parts and not cur.chatted:
            self._fill_specialist_wait(cur, now)
        if self.phase == ANSWERING and cur and ((not cur.unlimited and now >= cur.deadline + ANSWER_GRACE) or self._everyone_answered()):
            self._reveal(now)
            return True
        if self.phase == REVEAL and self.deadline is not None and now >= self.deadline:
            if cur and cur.tiebreak:
                self._resolve_tiebreak(now)
            else:
                self._begin_interlude(now)
            return True
        if self.phase == INTERLUDE and not self.waiting_next and self.deadline is not None and now >= self.deadline:
            if cur and cur.advance == "auto":
                self._after_interlude(now)
                return True
            if (cur and (cur.family or cur.advance == "manual")) or not self._check_end(end_of_round=False, now=now):
                self.waiting_next = True
                self.deadline = None
                self._touch()
            return True
        if self.phase == TIEBREAK and self.deadline is not None and now >= self.deadline:
            self._ask_tiebreak(now)
            return True
        return False

    def _upcoming_chooser(self) -> str | None:
        """Who will choose the next category (without starting a new round)."""
        chooser = self._next_chooser()
        if chooser is not None or not self.order:
            return chooser
        start = self.order.index(self.last_chooser) + 1 if self.last_chooser in self.order else 0
        for i in range(len(self.order)):
            pid = self.order[(start + i) % len(self.order)]
            if self.players[pid].connected:
                return pid
        return None

    def _can_continue(self, pid: str) -> bool:
        """The host always; after a normal question, also whoever chooses next."""
        if pid == self.host_id:
            return True
        cur = self.current
        return (
            self.phase in (REVEAL, INTERLUDE) and not (cur and cur.tiebreak)
            and pid == self._upcoming_chooser()
        )

    def skip_wait(self, pid: str, now: float) -> None:
        """«Continuar»: end the reveal / interlude / tie-break intro and move the match on.

        After the interlude the match waits for this; the host or the player who
        chooses next can send it.

        Raises:
            GameError: If ``pid`` may not continue now.
        """
        self._player(pid)
        if not self._can_continue(pid):
            raise GameError("Solo el anfitrión o quien elige ahora puede continuar")
        if self.paused or self.phase not in (PICKING, BRIEFING, REVEAL, INTERLUDE, TIEBREAK):
            return
        cur = self.current
        if self.phase == PICKING:
            if pid != self.host_id:
                raise GameError("Solo el anfitrión puede empezar sin esperar")
            self._end_picking(now)
            return
        if self.phase == BRIEFING and cur:
            self.phase = READING
            cur.open_at = self.deadline = now + cur.read
            cur.deadline = cur.open_at + cur.duration
            self._touch()
            return
        if self.phase == INTERLUDE and cur and cur.family and not self.waiting_next:
            return
        if self.phase == INTERLUDE:
            self._after_interlude(now)  # starts the next turn
            return
        self.deadline = now
        self.tick(now)

    def review_target(self, pid: str, reading_id: str, category_id: str) -> tuple[Category, QuestionType]:
        self._require_host(pid)
        cur = self.current
        if not cur or cur.reading_id != reading_id or self.phase not in (BRIEFING, READING, ANSWERING, REVEAL, INTERLUDE):
            raise GameError("La pregunta ya ha cambiado")
        part = cur.parts.get(category_id) if isinstance(category_id, str) else None
        if (cur.parts and not part) or (not cur.parts and category_id != cur.category.id):
            raise GameError("Selecciona la pregunta que hay que revisar")
        if category_id in cur.rejected:
            raise GameError("La pregunta ya está apartada")
        return (part.category, part.question) if part else (cur.category, cur.question)

    def rejected_question(self, pid: str, category_id: str, now: float) -> None:
        """Only called after the server has committed the report to the local bank."""
        self._require_host(pid)
        self.current.rejected.add(category_id)
        self._index_types()
        self._say("Pregunta apartada para revisión", pid, "warn")
        if self.phase in (BRIEFING, READING, ANSWERING):
            self.cancel_question(pid, now)
        else:
            self._touch()

    def cancel_question(self, pid: str, now: float) -> None:
        """Replay the turn with no score change, even if a plugin failed."""
        self._require_host(pid)
        cur = self.current
        if self.phase not in (BRIEFING, READING, ANSWERING) or not cur:
            raise GameError("Esta pregunta ya no se puede anular")
        if self.paused:
            self.unpause(pid, now)
        self._say("Pregunta anulada sin puntuar. Volvemos a elegir.", pid, "warn")
        if cur.tiebreak:
            self._ask_tiebreak(now)
            return
        self.question_no -= 1
        self.chosen_this_round.discard(cur.chooser_id)
        self._begin_choosing(cur.chooser_id if cur.chooser_id in self.players else self._next_chooser(), now)

    def pause(self, pid: str, now: float) -> None:
        """Any player freezes the match (a phone died, someone has to leave for a minute...)."""
        self._player(pid)
        if self.phase in (LOBBY, FINISHED):
            raise GameError("No hay partida en curso")
        if self.paused:
            return
        self._freeze(pid, "manual", now)
        self._say(f"⏸ {self.players[pid].name} ha pausado la partida", pid, "pause")

    def _freeze(self, by: str | None, reason: str, now: float) -> None:
        self.paused, self.paused_by, self.paused_reason, self.pause_started = True, by, reason, now
        self._last_tick = now

    def unpause(self, pid: str, now: float) -> None:
        """Resume a paused match; the clocks continue where they stopped.

        An automatic pause (someone went away) is only lifted by the host; a manual one by the
        host or by whoever paused it.

        Raises:
            GameError: Not allowed to resume this pause.
        """
        player = self._player(pid)
        if not self.paused:
            return
        if pid != self.host_id and (self.paused_reason == "afk" or pid != self.paused_by):
            raise GameError("Solo el anfitrión puede reanudar la partida")
        retry = self.paused_reason == "noQuestions"
        if retry:
            self._check_filters(pid)
        self.tick(now)  # the last bit of the freeze
        self.paused, self.paused_by, self.paused_reason, self.pause_started = False, None, None, None
        self._last_tick = now
        self.afk_ignored |= set(self.afk_since)  # the host chose to go on without them
        self._say(f"▶ {player.name} reanuda la partida", pid, "pause")
        if retry:
            chooser = self.chooser_id
            if chooser not in self.players or not self.players[chooser].connected:
                chooser = self._next_chooser() or pid
            self._begin_choosing(chooser, now)

    # ------------------------------------------------------------------ presence

    def presence(self, pid: str, now: float, visible: bool | None = None) -> None:
        """A phone's heartbeat; ``visible`` is False while its page is hidden (locked, minimised)."""
        if pid not in self.players:
            return
        self.seen[pid] = now
        entry = self.afk_since.get(pid)
        if visible is False:
            if entry is None or entry[1] != "hidden":
                self.afk_since[pid] = (now, "hidden")
                self._touch()
        elif entry is not None and (visible is True or entry[1] == "silent"):
            if entry[1] != "hidden" or visible is True:
                self._back(pid)

    def _back(self, pid: str) -> None:
        if self.afk_since.pop(pid, None) is not None:
            self._touch()
        self.afk_ignored.discard(pid)

    def _check_afk(self, now: float) -> None:
        """Pause by itself when a connected phone has been away for too long."""
        for pid, last in self.seen.items():
            if pid in self.players and self.players[pid].connected and pid not in self.afk_since \
                    and now - last > HEARTBEAT_TIMEOUT:
                self.afk_since[pid] = (last + HEARTBEAT_TIMEOUT, "silent")  # frozen phone, dead wifi...
        due = [
            pid for pid, (since, _) in self.afk_since.items()
            if pid in self.players and pid not in self.afk_ignored and now - since >= AFK_GRACE
        ]
        if due:
            names = ", ".join(self.players[pid].name for pid in due)
            self._freeze(None, "afk", now)
            self._say(f"⏸ Pausa automática: {names} no responde. El anfitrión puede reanudar", None, "pause")

    # ------------------------------------------------------------------ views

    def _category_list(self) -> list[dict[str, Any]]:
        items = []
        taste = self._taste_category_ids() if self.phase == PICKING else set()
        for cat in self.library.categories.values():
            info = cat.summary()
            info["enabled"] = cat.playable and cat.id not in self.settings.disabled
            if self.phase == PICKING:
                info["tasteEligible"] = cat.id in taste
            if cat.specialist:
                info["available"] = any(q.standalone and q.type_id not in self.settings.disabled_types
                                        for q in cat.questions)
            items.append(info)
        if self.phase != LOBBY and self.settings.picks and self.specialist_categories():  # one more slice
            info = self.SPECIAL_CATEGORY.summary()
            info.update(enabled=True, special=True)
            items.append(info)
        return items

    def _players_public(self) -> list[dict[str, Any]]:
        cur = self.current
        host = self.host_id
        out = []
        for pid in self.order:
            info = self.players[pid].public()
            info["host"] = pid == host
            info["answered"] = bool(cur and pid in cur.answers)
            info["exempt"] = bool(cur and pid in cur.exempt)
            info["participant"] = bool(cur and pid in cur.participants)
            out.append(info)
        return out

    def _question_public(self, pid: str | None = None) -> dict[str, Any] | None:
        cur = self.current
        if cur is None or self.phase not in (BRIEFING, READING, ANSWERING, REVEAL, INTERLUDE):
            return None
        common = {"unlimited": cur.unlimited, "readingId": cur.reading_id, "speaking": cur.speaking,
                  "repeat": cur.repeat, "advance": cur.advance}
        if cur.parts:
            return {**self._specialist_public(cur, pid), **common}
        q = cur.question
        info = q.to_public(cur.state)
        info.update(read=cur.read, time=cur.duration, flash=q.flash and not cur.family and not cur.unlimited)
        if self.phase == BRIEFING:
            info = {k: info[k] for k in ("key", "type", "points", "time")}
        elif self.phase == READING:
            info = {k: info[k] for k in ("key", "type", "prompt", "time", "read", "flash", "image", "points")}
        elif pid is None:
            info["data"] = {**info["data"], **q.tv_data(cur.state)}
        elif pid in cur.participants:
            info["data"] = {**info["data"], **q.private_data(cur.state, pid)}
        if pid is None and self.phase in (BRIEFING, READING):  # what the TV says aloud (lecturas.toml)
            info["reading"] = self.presenter.reading(q.reading_key)
            info["lead"] = cur.lead
        if pid is None and self.phase in (READING, ANSWERING) and self.settings.access["narration"] == "options":
            options = q.public_data(cur.state).get("options")
            if not q.answer_delay and not q.collective and isinstance(options, list) and all(isinstance(x, str) for x in options):
                info["spokenOptions"] = options
        info.update(common)
        info.update(
            {
                "title": q.display_name, "rules": q.rules, "family": cur.family,
                "quietMusic": q.quiet_music, "collective": q.collective,
                "number": cur.number,
                "openAt": cur.open_at,
                "deadline": cur.deadline,
                "tiebreak": cur.tiebreak,
                "category": {k: cur.category.summary()[k] for k in ("id", "name", "icon", "color")},
                "chooser": cur.chooser_id,
                "subject": cur.subject_id,
                "stage": cur.stage,
            }
        )
        return info

    def _specialist_public(self, cur: AskedQuestion, pid: str | None) -> dict[str, Any]:
        """Specialist round: the TV gets who answers what; each phone gets its own question."""
        common = {
            "specialist": True, "number": cur.number, "openAt": cur.open_at, "deadline": cur.deadline,
            "time": cur.duration, "read": cur.read, "family": cur.family, "tiebreak": False,
            "collective": False, "quietMusic": False, "chooser": cur.chooser_id, "subject": None, "stage": "",
            "title": "Especialistas", "rules": ("Cada uno responde en su móvil la pregunta de su especialidad.",),
            "category": {k: cur.category.summary()[k] for k in ("id", "name", "icon", "color")},
            "parts": [
                {"category": {k: part.category.summary()[k] for k in ("id", "name", "icon", "color")},
                 "players": list(part.players), "title": part.question.display_name}
                for part in cur.parts.values()
            ],
            "resting": sorted(cur.exempt - set(cur.part_of)),
        }
        part = cur.parts.get(cur.part_of.get(pid or "", ""))
        if pid is None or part is None:
            return {**common, "key": f"especialista-{cur.number}", "type": None, "prompt": "", "points": 0,
                    "image": None, "data": {}, "difficulty": None, "flash": False}
        q = part.question
        info = q.to_public(part.state)
        if self.phase in (READING, BRIEFING):
            info["data"] = {}  # the plugin loads once answering opens, as for any question
        else:
            info["data"] = {**info["data"], **q.private_data(part.state, pid)}
        info.update(common)
        info.update(time=cur.duration, flash=False, title=q.display_name, rules=q.rules,
                    myCategory={k: part.category.summary()[k] for k in ("id", "name", "icon", "color")})
        return info

    def _reveal_public(self, pid: str | None = None) -> dict[str, Any] | None:
        cur = self.current
        if cur is None or self.phase not in (REVEAL, INTERLUDE):
            return None
        if cur.parts:
            reveal: dict[str, Any] = {"specialist": True, "parts": [
                {"category": {k: part.category.summary()[k] for k in ("id", "name", "icon", "color")},
                 "players": list(part.players), "prompt": part.question.prompt,
                 "type": part.question.type_id, "title": part.question.display_name,
                 "answerTexts": {p: part.question.answer_text(cur.answers[p].value, part.state)
                                 for p in part.players if p in cur.answers},
                 **part.question.to_reveal(part.state)}
                for part in cur.parts.values()
            ]}
            own = cur.parts.get(cur.part_of.get(pid or "", ""))
            if own is not None:  # the phone's plugin reveals its own question
                reveal.update(own.question.to_reveal(own.state))
            reveal["answers"] = {p: a.display for p, a in cur.answers.items()}
            reveal["results"] = {p: r.public() for p, r in cur.results.items()}
            reveal["subject"] = None
            reveal["void"] = cur.void
            return reveal
        reveal = cur.question.to_reveal(cur.state)
        reveal["answers"] = {pid: a.display for pid, a in cur.answers.items()}
        reveal["results"] = {pid: r.public() for pid, r in cur.results.items()}
        reveal["subject"] = cur.subject_id
        reveal["void"] = cur.void
        return reveal

    def _round_info(self) -> dict[str, Any]:
        return {
            "round": self.round_no,
            "rounds": self.settings.rounds if self.settings.mode == "rounds" else None,
            "question": self.question_no,
            "chosenThisRound": sorted(self.chosen_this_round),
        }

    def _common_view(self, pid: str | None = None) -> dict[str, Any]:
        cur = self.current
        in_tiebreak = self.phase == TIEBREAK or bool(
            cur and cur.tiebreak and self.phase in (BRIEFING, READING, ANSWERING, REVEAL)
        )
        return {
            "phase": self.phase,
            "version": self.version,
            "deadline": self.deadline,
            "players": self._players_public(),
            "hostId": self.host_id,
            "settings": self.settings.public(),
            "personalities": [{"id": k, "name": v} for k, v in self.personalities.items()],
            "round": self._round_info(),
            "chooserId": self.chooser_id if self.phase == CHOOSING else None,
            "choice": dict(self.choice) if self.phase == CHOOSING and self.choice else None,
            "question": self._question_public(pid),
            "reveal": self._reveal_public(pid),
            "winners": self.winners,
            **({"ceremony": self.ceremony.public(self.players), "ceremonyPage": self.ceremony_page}
               if self.phase == FINISHED else {}),
            "ranking": self._ranking_ids(),
            "ranks": self._ranks(),
            "tiebreakPlayers": self.tiebreak_players if in_tiebreak else [],
            "maxPlayers": self.max_players,
            "chooseTime": self.timing.choose,
            "waitingNext": self.phase == INTERLUDE and self.waiting_next,
            "nextChooser": self._upcoming_chooser() if self.phase in (REVEAL, INTERLUDE) else None,
            "interlude": self.interlude if self.phase == INTERLUDE else None,
            "host": self.host_line if self.phase != LOBBY else None,
            "saved": self.saved_summary() if self.phase in (LOBBY, FINISHED) else None,
            "paused": self.paused,
            "pausedBy": self.paused_by,
            "pausedReason": self.paused_reason,
            "afk": sorted(p for p in self.afk_since if p in self.players),
            "pausedAt": self.pause_started,
            "away": [
                {"id": a.player.id, "name": a.player.name, "color": a.player.color, "avatar": a.player.avatar,
                 "points": a.player.points, "reason": a.reason}
                for a in self.away.values()
            ],
        }

    def tv_view(self) -> dict[str, Any]:
        """Everything the shared TV screen needs."""
        view = self._common_view()
        view.update(
            {
                "before": self.current.before if self.current else {},
                "categories": self._category_list(),
                "offered": self.offered if self.phase == CHOOSING else [],
                "log": self.log[-12:],
            }
        )
        return view

    def phone_view(self, pid: str) -> dict[str, Any]:
        """What one phone needs (other players' answers are never included early)."""
        view = self._common_view(pid)
        if pid == self.host_id:
            if self.current and view["question"]:
                view["reviewedCategories"] = sorted(self.current.rejected)
            view["questionTypes"] = [
                {"id": key, "name": type(q).display_name, "minimum": max(q.min_players, 2 if q.about_chooser else 1)}
                for key, q in sorted(self.types.items())
            ]
        player = self.players.get(pid)
        cur = self.current
        me = player.public() if player else None
        if me:
            me["host"] = pid == self.host_id
        my_answer = None
        if cur and pid in cur.answers:
            my_answer = {"display": cur.answers[pid].display}
        actor = self.phase == CHOOSING and bool(self.choice) and self.choice["actorId"] == pid
        view.update(
            {
                "me": me,
                "canContinue": self._can_continue(pid),
                "myAnswer": my_answer,
                "exempt": bool(cur and pid in cur.exempt),
                "participant": bool(cur and pid in cur.participants),
                "offered": self.offered if actor else [],
                "categories": self._category_list() if pid == self.host_id or self.phase in (LOBBY, FINISHED, CHOOSING, PICKING) else [],
                "palette": [{"color": c, "name": n} for c, n in PALETTE],
                "takenColors": sorted(self.taken_colors(pid)),
                "availableNames": self.available_names(pid),
            }
        )
        return view
