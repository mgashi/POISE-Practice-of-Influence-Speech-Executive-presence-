"""Speech metrics. Pure functions over word timestamps; no I/O, no models.

All functions take words on one timeline (seconds). Use ``on_timeline`` to shift a turn's
clip-relative words onto the session timeline before combining turns.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from itertools import pairwise

from pydantic import BaseModel

from poise.core.models import Turn, Word

MIN_PAUSE_S = 0.3
LONG_PAUSE_S = 1.5
ROLLING_WINDOW_S = 10.0
PUSHBACK_WINDOW_S = 20.0
TURN_JOIN_GAP_S = 0.1  # below MIN_PAUSE_S, so joining turns never creates a pause

# Lower-case, punctuation-free. Multi-word fillers are matched as sequences.
# "like", "also", "halt" are also ordinary words, so they inflate counts slightly; callers
# can pass their own list. Note: Whisper sometimes omits hesitations such as "um" entirely.
FILLERS: Mapping[str, tuple[str, ...]] = {
    "en": (
        "um",
        "umm",
        "uh",
        "uhm",
        "erm",
        "er",
        "hmm",
        "like",
        "you know",
        "i mean",
        "sort of",
        "kind of",
        "basically",
    ),
    "de": (
        "äh",
        "ähm",
        "öh",
        "öhm",
        "hm",
        "hmm",
        "also",
        "halt",
        "quasi",
        "sozusagen",
        "irgendwie",
        "eigentlich",
    ),
}

_PUNCT = re.compile(r"[^\w\s']", flags=re.UNICODE)


class PauseStats(BaseModel):
    count: int
    mean_s: float
    long_count: int
    total_s: float
    ratio: float  # share of the speaking span spent in pauses


class FillerStats(BaseModel):
    count: int
    per_minute: float
    by_filler: dict[str, int]


class PushbackStats(BaseModel):
    episodes: int
    baseline_wpm: float
    after_wpm: float
    delta_wpm: float
    delta_pct: float


class SpeechReport(BaseModel):
    words: int
    duration_s: float
    wpm: float
    rolling_wpm: list[tuple[float, float]]
    pauses: PauseStats
    fillers: FillerStats
    pushback: PushbackStats | None = None


# --- helpers -------------------------------------------------------------------------------


def on_timeline(turn: Turn) -> list[Word]:
    """Shift a turn's clip-relative words by the turn's offset on the session timeline."""
    return [
        Word(text=w.text, start=w.start + turn.offset, end=w.end + turn.offset) for w in turn.words
    ]


def _sorted(words: Iterable[Word]) -> list[Word]:
    return sorted(words, key=lambda w: (w.start, w.end))


def speaking_span(words: Sequence[Word]) -> float:
    """Seconds from the first word's start to the last word's end."""
    if not words:
        return 0.0
    ordered = _sorted(words)
    return max(0.0, max(w.end for w in ordered) - ordered[0].start)


def _normalise(text: str) -> str:
    return _PUNCT.sub("", text.lower()).strip()


# --- pace ----------------------------------------------------------------------------------


def words_per_minute(words: Sequence[Word]) -> float:
    span = speaking_span(words)
    if len(words) < 2 or span <= 0:
        return 0.0
    return len(words) / span * 60.0


def rolling_wpm(
    words: Sequence[Word], window_s: float = ROLLING_WINDOW_S, step_s: float = 1.0
) -> list[tuple[float, float]]:
    """WPM in sliding windows ``[t, t + window_s)``, counted by word start. Returns (t, wpm).

    The last window always ends at the last word, so the end of a turn is never dropped.
    """
    if window_s <= 0 or step_s <= 0:
        raise ValueError("window_s and step_s must be positive")
    ordered = _sorted(words)
    if len(ordered) < 2:
        return []
    first, last = ordered[0].start, max(w.end for w in ordered)
    if last - first <= window_s:
        return [(round(first, 3), words_per_minute(ordered))]
    starts: list[float] = []
    t = first
    while t + window_s < last - 1e-9:
        starts.append(t)
        t += step_s
    starts.append(last - window_s)  # always cover the end of the speech
    return [
        (round(t, 3), sum(1 for w in ordered if t <= w.start < t + window_s) / window_s * 60.0)
        for t in starts
    ]


# --- pauses --------------------------------------------------------------------------------


def pauses(words: Sequence[Word], min_pause_s: float = MIN_PAUSE_S) -> list[float]:
    """Gaps between consecutive words that are at least ``min_pause_s`` long."""
    ordered = _sorted(words)
    gaps = (nxt.start - cur.end for cur, nxt in pairwise(ordered))
    return [round(g, 3) for g in gaps if g >= min_pause_s]


def pause_stats(
    words: Sequence[Word],
    min_pause_s: float = MIN_PAUSE_S,
    long_pause_s: float = LONG_PAUSE_S,
) -> PauseStats:
    gaps = pauses(words, min_pause_s)
    total = sum(gaps)
    span = speaking_span(words)
    return PauseStats(
        count=len(gaps),
        mean_s=round(total / len(gaps), 3) if gaps else 0.0,
        long_count=sum(1 for g in gaps if g > long_pause_s),
        total_s=round(total, 3),
        ratio=round(total / span, 3) if span > 0 else 0.0,
    )


# --- fillers -------------------------------------------------------------------------------


def count_fillers(words: Sequence[Word], fillers: Iterable[str]) -> dict[str, int]:
    """Count filler words and phrases. Longer phrases win over shorter overlapping ones."""
    tokens = [_normalise(w.text) for w in _sorted(words)]
    phrases = sorted({tuple(f.split()) for f in fillers if f.strip()}, key=len, reverse=True)
    counts: dict[str, int] = {}
    i = 0
    while i < len(tokens):
        for phrase in phrases:
            if tuple(tokens[i : i + len(phrase)]) == phrase:
                key = " ".join(phrase)
                counts[key] = counts.get(key, 0) + 1
                i += len(phrase)
                break
        else:
            i += 1
    return counts


def filler_stats(
    words: Sequence[Word], language: str = "en", fillers: Iterable[str] | None = None
) -> FillerStats:
    chosen = list(fillers) if fillers is not None else list(FILLERS.get(language, ()))
    by_filler = count_fillers(words, chosen)
    total = sum(by_filler.values())
    span = speaking_span(words)
    return FillerStats(
        count=total,
        per_minute=round(total / span * 60.0, 2) if span > 0 else 0.0,
        by_filler=dict(sorted(by_filler.items())),
    )


# --- pushback ------------------------------------------------------------------------------


def segmented_wpm(segments: Sequence[Sequence[Word]]) -> float:
    """WPM over several separate stretches of speech (gaps between them do not count)."""
    words = sum(len(seg) for seg in segments)
    span = sum(speaking_span(seg) for seg in segments if len(seg) > 1)
    return words / span * 60.0 if words >= 2 and span > 0 else 0.0


def pushback_speedup(
    turns: Sequence[Sequence[Word]],
    pushback_times: Sequence[float],
    window_s: float = PUSHBACK_WINDOW_S,
    min_words: int = 3,
) -> PushbackStats | None:
    """Compare the user's pace right after pushback with their baseline pace.

    ``turns`` are the user's answers, each a list of words on the session timeline. For each
    pushback (time of the agent's pushback turn), the window covers the first ``window_s``
    seconds of the user's next answer. The baseline is the WPM of all user speech outside those
    windows (all speech, if nothing is left). Time between answers never counts. Positive
    ``delta_wpm`` means the user sped up under pressure. ``None`` if no usable episode.
    """
    segments = [_sorted(t) for t in turns if t]
    segments.sort(key=lambda seg: seg[0].start)
    in_window: set[tuple[int, int]] = set()
    episodes: list[list[Word]] = []
    for p in sorted(pushback_times):
        reply = next((i for i, seg in enumerate(segments) if seg[0].start >= p), None)
        if reply is None:
            continue
        seg = segments[reply]
        idx = [j for j, w in enumerate(seg) if w.start < seg[0].start + window_s]
        if len(idx) >= min_words and (reply, idx[0]) not in in_window:
            in_window.update((reply, j) for j in idx)
            episodes.append([seg[j] for j in idx])
    if not episodes:
        return None

    outside = [
        [w for j, w in enumerate(seg) if (i, j) not in in_window] for i, seg in enumerate(segments)
    ]
    outside = [seg for seg in outside if seg]
    enough = sum(len(seg) for seg in outside) >= min_words
    baseline = segmented_wpm(outside) if enough else segmented_wpm(segments)
    after = segmented_wpm(episodes)
    delta = after - baseline
    return PushbackStats(
        episodes=len(episodes),
        baseline_wpm=round(baseline, 1),
        after_wpm=round(after, 1),
        delta_wpm=round(delta, 1),
        delta_pct=round(delta / baseline * 100.0, 1) if baseline > 0 else 0.0,
    )


# --- summary -------------------------------------------------------------------------------


def speech_report(
    words: Sequence[Word],
    *,
    language: str = "en",
    pushback_times: Sequence[float] = (),
    fillers: Iterable[str] | None = None,
) -> SpeechReport:
    return SpeechReport(
        words=len(words),
        duration_s=round(speaking_span(words), 2),
        wpm=round(words_per_minute(words), 1),
        rolling_wpm=rolling_wpm(words),
        pauses=pause_stats(words),
        fillers=filler_stats(words, language, fillers),
        pushback=pushback_speedup([words], pushback_times) if pushback_times else None,
    )


def report_for_turns(
    turns: Sequence[Turn], *, language: str = "en", fillers: Iterable[str] | None = None
) -> SpeechReport:
    """Speech report for the user's turns of a session.

    Pace, pauses and fillers are measured over the user's speaking time only: user turns are
    placed back to back, so the time the counterpart was talking never counts as a pause.
    Pushback speed-up uses the real session timeline (agent turns flagged ``pushback``).
    """
    answers = [t for t in turns if t.speaker == "user" and t.words]
    compact: list[Word] = []
    cursor = 0.0
    for turn in answers:
        ordered = _sorted(turn.words)
        base = ordered[0].start
        compact += [
            Word(text=w.text, start=w.start - base + cursor, end=w.end - base + cursor)
            for w in ordered
        ]
        cursor = max(w.end for w in compact) + TURN_JOIN_GAP_S
    report = speech_report(compact, language=language, fillers=fillers)
    pushback_times = [t.offset for t in turns if t.speaker == "agent" and t.pushback]
    pushback = (
        pushback_speedup([on_timeline(t) for t in answers], pushback_times)
        if pushback_times
        else None
    )
    return report.model_copy(update={"pushback": pushback})
