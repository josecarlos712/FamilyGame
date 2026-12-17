"""Cut TTS recordings into fixed fragments and slot-value clips (Whisper word timestamps).

Runs with the ComfyUI python (numpy, openai-whisper, ffmpeg on PATH); does not import the game package.

Usage:
    voz_cortar.py <manifest.json> <carpeta con es_NNN.mp3> <carpeta presentadora> [--informe informe.json] [--personalidad id]

Writes ``<presentadora>/personalidades/<id>/audio/trozos/<linea>/{meta.json,N.wav}`` and
``<presentadora>/audio/valores/<clase>/<variante>/<slug>.wav`` (mono, 16-bit, 44100 Hz).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import unicodedata
import wave
from pathlib import Path

import numpy as np

SR = 44100
KEEP = 0.12  # seconds of silence kept at the clip edges
TAIL = 0.20  # a value clip ends with at least this much quiet after the word (the user's rule)
SILENCE = 10 ** (-45 / 20)
MIN_FRAGMENT = 0.03
TV_ALIASES = ("tv", "tele", "teve", "tb")
NUMBER_WORDS = (
    "uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis "
    "diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco "
    "veintiseis veintisiete veintiocho veintinueve treinta").split()
DIGITS = {str(i): w for i, w in enumerate(NUMBER_WORDS, 1)}  # Whisper writes «siete» as «7»
DIGITS.update({"40": "cuarenta", "50": "cincuenta", "60": "sesenta", "70": "setenta", "80": "ochenta",
               "90": "noventa"})


def norm(w: str) -> str:
    """Lowercase, accent-free, alphanumeric-only form of a word."""
    w = unicodedata.normalize("NFD", w.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in w if unicodedata.category(c) != "Mn"))


def load(path: Path) -> np.ndarray:
    """Decode an audio file to mono 44100 Hz float32 in [-1, 1]."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "s16le", "-ac", "1",
                          "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def write_wav(a: np.ndarray, path: Path) -> None:
    """Write mono 16-bit PCM."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as o:
        o.setnchannels(1)
        o.setsampwidth(2)
        o.setframerate(SR)
        o.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())


def rms(a: np.ndarray) -> float:
    """RMS of a clip (tiny floor to avoid zero)."""
    return float(np.sqrt(np.mean(a ** 2))) if len(a) else 1e-9


def loud_frames(a: np.ndarray) -> np.ndarray:
    """Indices of 10 ms frames whose RMS is above SILENCE (single noise peaks do not count)."""
    hop = int(0.01 * SR)
    n = len(a) // hop
    if not n:
        return np.array([], dtype=int)
    frames = a[:n * hop].reshape(n, hop)
    return np.flatnonzero(np.sqrt(np.mean(frames ** 2, axis=1)) > SILENCE)


def lead_start(a: np.ndarray) -> int:
    """Sample index where audio starts, keeping KEEP seconds of leading silence."""
    loud = loud_frames(a)
    return max(0, int(loud[0]) * int(0.01 * SR) - int(KEEP * SR)) if len(loud) else 0


def tail_end(a: np.ndarray) -> int:
    """Sample index where audio ends, keeping KEEP seconds of trailing silence."""
    loud = loud_frames(a)
    return min(len(a), (int(loud[-1]) + 1) * int(0.01 * SR) + int(KEEP * SR)) if len(loud) else len(a)


def quiet(a: np.ndarray, t: float, win: float = 0.06) -> int:
    """Sample index of the quietest 10 ms frame within ``win`` seconds of ``t``."""
    hop = int(0.005 * SR)
    lo, hi = max(0, int((t - win) * SR)), min(len(a), int((t + win) * SR))
    best, best_e = min(len(a), int(t * SR)), 1e9
    for i in range(lo, hi - 2 * hop, hop):
        e = float(np.sqrt(np.mean(a[i:i + 2 * hop] ** 2)))
        if e < best_e:
            best, best_e = i + hop, e
    return best


PAUSE = 10 ** (-33 / 20)  # a breath between sentences sits around -40 dBFS, speech around -20


def first_pause(a: np.ndarray, lo: int, hi: int, min_len: float = 0.3) -> int | None:
    """Start of the first quiet run of ``min_len`` seconds in ``a[lo:hi]`` (10 ms frames), or None."""
    hop = int(0.01 * SR)
    need, run = int(min_len / 0.01), 0
    for k in range(lo, hi - hop, hop):
        if np.sqrt(np.mean(a[k:k + hop] ** 2)) < PAUSE:
            run += 1
            if run >= need:
                return k + hop - run * hop
        else:
            run = 0
    return None


def first_gap(a: np.ndarray, t: float, before: float = 0.06, after: float = 0.25,
              min_len: float = 0.03) -> int | None:
    """Cut point in the first silent run (below -45 dBFS, ``min_len`` s) from ``t - before`` to ``t + after``.

    Returns the run's start plus 20 ms of it, or None when there is no such gap.
    """
    hop = int(0.01 * SR)
    need, run = max(1, int(round(min_len / 0.01))), 0
    lo, hi = max(0, int((t - before) * SR)), min(len(a), int((t + after) * SR))
    for k in range(lo, hi - hop, hop):
        if np.sqrt(np.mean(a[k:k + hop] ** 2)) < SILENCE:
            run += 1
            if run >= need:
                return k + hop - run * hop + 2 * hop
        else:
            run = 0
    return None


def last_gap(a: np.ndarray, t: float, before: float = 0.25, after: float = 0.06,
             min_len: float = 0.03) -> int | None:
    """Cut point in the last silent run (below -45 dBFS, ``min_len`` s) from ``t - before`` to ``t + after``.

    Returns the run's end minus 20 ms of it, or None when there is no such gap.
    """
    hop = int(0.01 * SR)
    need, run = max(1, int(round(min_len / 0.01))), 0
    lo, hi = max(0, int((t - before) * SR)), min(len(a), int((t + after) * SR))
    for k in range(hi - hop, lo - 1, -hop):
        if np.sqrt(np.mean(a[k:k + hop] ** 2)) < SILENCE:
            run += 1
            if run >= need:
                return k + run * hop - 2 * hop
        else:
            run = 0
    return None


def transcribe(model, path: Path, text: str) -> list[dict]:
    """Word timestamps, retrying without prompt when < 60 % of the expected words match."""
    want = {norm(w) for w in text.split()} - {""}
    best: list[dict] = []
    for prompt in (text, None):
        r = model.transcribe(str(path), language="es", word_timestamps=True, initial_prompt=prompt,
                             temperature=0)
        merged: list[dict] = []
        for s in r["segments"]:
            for w in s["words"]:  # «TV» comes back as «te ve»
                if merged and norm(merged[-1]["word"]) == "te" and norm(w["word"]) == "ve":
                    merged[-1] = {"word": "TV", "start": merged[-1]["start"], "end": w["end"]}
                else:
                    merged.append(w)
        best = merged
        if len({norm(w["word"]) for w in best} & want) >= 0.6 * len(want):
            break
    return best


def overlap(words: list[dict], text: str) -> float:
    """Fraction of expected words present in the transcript."""
    want = {norm(w) for w in text.split()} - {""}
    got = {norm(w["word"]) for w in words}
    return len(got & want) / len(want) if want else 1.0


def find_span(words: list[dict], target: str, start_at: int = 0) -> tuple[int, int]:
    """Indices (first, last) of the words matching ``target`` from ``start_at``; LookupError if none."""
    tw = [norm(t) for t in target.split()]
    gw = [norm(w["word"]) for w in words]

    def same(g: str, t: str) -> bool:
        return g == t or (t == "tv" and g in TV_ALIASES) or DIGITS.get(g) == t

    for i in range(start_at, len(gw) - len(tw) + 1):
        if all(same(g, t) for g, t in zip(gw[i:i + len(tw)], tw)):
            return i, i + len(tw) - 1
    if len(tw) > 1:  # first and last tokens in order
        for i in range(start_at, len(gw)):
            if same(gw[i], tw[0]):
                for j in range(i + 1, len(gw)):
                    if same(gw[j], tw[-1]):
                        return i, j
    raise LookupError(f"no encuentro {target!r} en {[w['word'] for w in words]}")


def cut_line(a: np.ndarray, words: list[dict], item: dict, dest: Path) -> None:
    """Write the line dir (meta.json + fragments) for a ``frase`` item."""
    spans, at = [], 0
    for h in item["huecos"]:
        i, j = find_span(words, h["palabras"], at)
        s = 0 if i == 0 else quiet(a, words[i]["start"])
        e = len(a) if j == len(words) - 1 else quiet(a, words[j]["end"])
        spans.append((s, max(s, e)))
        at = j + 1
    pieces, cursor, frags = [], 0, []
    for k, (h, (s, e)) in enumerate(zip(item["huecos"], spans)):
        frags.append((cursor, s))
        cursor = e
    frags.append((cursor, len(a)))
    # Trim silence on the outer edges of the first and last fragments.
    if frags[0][1] > frags[0][0]:
        seg = a[frags[0][0]:frags[0][1]]
        frags[0] = (frags[0][0] + lead_start(seg), frags[0][1])
    if frags[-1][1] > frags[-1][0]:
        seg = a[frags[-1][0]:frags[-1][1]]
        frags[-1] = (frags[-1][0], frags[-1][0] + tail_end(seg))
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    n = 0
    for k in range(len(frags)):
        fs, fe = frags[k]
        if fe - fs >= MIN_FRAGMENT * SR:
            write_wav(a[fs:fe], dest / f"{n}.wav")
            pieces.append({"trozo": f"{n}.wav"})
            n += 1
        if k < len(item["huecos"]):
            h = item["huecos"][k]
            s, e = spans[k]
            pieces.append({"hueco": h["campo"], "clase": h["clase"], "variante": h["variante"],
                           "rms": round(rms(a[s:e]), 4)})
    (dest / "meta.json").write_text(
        json.dumps({"texto": item["texto_linea"], "piezas": pieces}, ensure_ascii=False, indent=1),
        encoding="utf-8")


def cut_value(a: np.ndarray, words: list[dict], item: dict, dest: Path) -> None:
    """Write the value clip for a ``valor`` item."""
    i, j = find_span(words, item["palabras"])
    var = item["variante"]
    if i == 0:  # the value opens the take (old carriers); new ones put «Vale.» before it
        s = lead_start(a)
    else:
        gap = last_gap(a, words[i]["start"])
        s = gap if gap is not None else quiet(a, words[i]["start"])
    if item.get("hasta_siguiente"):
        if j + 1 < len(words):  # «Luis y | también…»: end in the closure after «y» (Whisper misplaces the next word)
            gap = first_gap(a, words[j]["end"], before=0.06, after=0.5, min_len=0.04)
            e = gap if gap is not None else quiet(a, words[j + 1]["start"])
        else:
            e = len(a)
    elif var.endswith("_fin") and j + 1 < len(words):  # «… Geografía. Toca ahora.»: stop in the full stop's pause
        # Whisper may place the word end late («Geografía» ending after «Eso es»): the first long pause
        # (breath included) after the voice starts wins when it comes earlier.
        look_from = words[j]["end"]
        pause = first_pause(a, s + int((KEEP + 0.1) * SR), len(a))
        if pause is not None and pause / SR < look_from:
            look_from = pause / SR
        gap = first_gap(a, look_from, before=0.06, after=0.8, min_len=0.12)  # a real pause, not a «t» inside the word
        e = gap if gap is not None else quiet(a, look_from)
    elif var.endswith("_fin"):
        e = tail_end(a)
    else:
        # Whisper's word end is rough, and the quietest frame near it can be a consonant inside the
        # word («Cienci|a»). Prefer a real gap after it (the closure of «toca» in the carrier).
        gap = first_gap(a, words[j]["end"])
        e = gap if gap is not None else quiet(a, words[j]["end"])
    if e <= s:
        raise LookupError("empty cut")
    write_wav(with_tail(a[s:e]), dest)


def with_tail(clip: np.ndarray) -> np.ndarray:
    """``clip`` with at least TAIL seconds of quiet after the last voiced frame; LookupError if it ends in voice."""
    loud = loud_frames(clip)
    hop = int(0.01 * SR)
    if not len(loud) or rms(clip[-hop:]) > SILENCE:
        raise LookupError("el corte acaba con voz")
    quiet_after = len(clip) - (int(loud[-1]) + 1) * hop
    missing = int(TAIL * SR) - quiet_after
    return np.concatenate([clip, np.zeros(missing, np.float32)]) if missing > 0 else clip


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path)
    ap.add_argument("audios", type=Path)
    ap.add_argument("presentadora", type=Path)
    ap.add_argument("--informe", type=Path)
    ap.add_argument("--personalidad", default="tia-navidad", help="personalidad a la que van los trozos")
    args = ap.parse_args()
    try:
        items = json.loads(args.manifest.read_text(encoding="utf-8"))["items"]
    except (OSError, ValueError, KeyError) as e:
        print(f"No puedo leer el manifiesto: {e}", file=sys.stderr)
        return 1

    import whisper
    model = whisper.load_model("small")
    audio = args.presentadora / "audio"  # shared: values
    trozos = args.presentadora / "personalidades" / args.personalidad / "audio" / "trozos"
    cut, failed, flagged = [], [], []
    for item in items:
        n = item["n"]
        mp3 = args.audios / f"es_{n:03d}.mp3"
        try:
            a = load(mp3)
            words = transcribe(model, mp3, item["texto"])
            ov = overlap(words, item["texto"])
            if item["tipo"] == "frase":
                cut_line(a, words, item, trozos / item["linea"])
            else:
                cut_value(a, words, item,
                          audio / "valores" / item["clase"] / item["variante"] / f"{item['slug']}.wav")
        except (LookupError, OSError, subprocess.CalledProcessError, ValueError, RuntimeError) as e:
            failed.append({"n": n, "error": str(e)})
            continue
        cut.append(n)
        if ov < 0.8:
            flagged.append({"n": n, "solape": round(ov, 2),
                            "transcripcion": " ".join(w["word"].strip() for w in words)})
    report = {"cortados": cut, "fallidos": failed, "sospechosos": flagged}
    print(f"Cortados: {len(cut)} | fallidos: {len(failed)} | sospechosos (<80 % palabras): {len(flagged)}")
    for f in failed:
        print(f"  FALLO {f['n']}: {f['error']}")
    for f in flagged:
        print(f"  SOSPECHOSO {f['n']} ({f['solape']}): {f['transcripcion']}")
    if args.informe:
        args.informe.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
