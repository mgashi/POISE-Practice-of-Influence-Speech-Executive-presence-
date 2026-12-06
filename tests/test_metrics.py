from __future__ import annotations

import pytest

from poise.core.metrics import (
    count_fillers,
    filler_stats,
    on_timeline,
    pause_stats,
    pauses,
    pushback_speedup,
    rolling_wpm,
    speaking_span,
    speech_report,
    words_per_minute,
)
from poise.core.models import Turn, Word


def steady(n: int, start: float = 0.0, every: float = 0.5, length: float = 0.3) -> list[Word]:
    """n words, one every ``every`` seconds (120 WPM at 0.5 s)."""
    return [
        Word(text=f"w{i}", start=start + i * every, end=start + i * every + length)
        for i in range(n)
    ]


def sentence(text: str, start: float = 0.0, every: float = 0.4) -> list[Word]:
    return [
        Word(text=t, start=start + i * every, end=start + i * every + 0.3)
        for i, t in enumerate(text.split())
    ]


# --- pace ----------------------------------------------------------------------------------


def test_wpm_steady_speech() -> None:
    words = steady(21)  # 21 words over 10.3 s
    assert words_per_minute(words) == pytest.approx(21 / 10.3 * 60)


@pytest.mark.parametrize("words", [[], steady(1)])
def test_wpm_needs_two_words(words: list[Word]) -> None:
    assert words_per_minute(words) == 0.0


def test_wpm_ignores_input_order() -> None:
    words = steady(10)
    assert words_per_minute(list(reversed(words))) == words_per_minute(words)


def test_speaking_span() -> None:
    assert speaking_span(steady(3)) == pytest.approx(1.3)
    assert speaking_span([]) == 0.0


def test_rolling_wpm_detects_speed_up() -> None:
    slow = steady(10, start=0, every=1.0)  # 60 WPM for 10 s
    fast = steady(30, start=10, every=1 / 3)  # 180 WPM for 10 s
    points = rolling_wpm(slow + fast, window_s=10, step_s=10)
    assert [round(wpm) for _, wpm in points] == [60, 180]


def test_rolling_wpm_short_clip_returns_single_point() -> None:
    points = rolling_wpm(steady(5), window_s=10)
    assert len(points) == 1


def test_rolling_wpm_rejects_bad_window() -> None:
    with pytest.raises(ValueError):
        rolling_wpm(steady(5), window_s=0)


# --- pauses --------------------------------------------------------------------------------


def test_pauses_threshold() -> None:
    words = [
        Word(text="a", start=0.0, end=0.3),
        Word(text="b", start=0.4, end=0.6),  # gap 0.1 -> not a pause
        Word(text="c", start=1.0, end=1.2),  # gap 0.4 -> pause
        Word(text="d", start=3.0, end=3.2),  # gap 1.8 -> long pause
    ]
    assert pauses(words) == [0.4, 1.8]
    stats = pause_stats(words)
    assert stats.count == 2
    assert stats.long_count == 1
    assert stats.mean_s == pytest.approx(1.1)
    assert stats.total_s == pytest.approx(2.2)
    assert stats.ratio == pytest.approx(2.2 / 3.2, abs=1e-3)


def test_long_pause_is_strictly_greater_than_threshold() -> None:
    words = [Word(text="a", start=0, end=1), Word(text="b", start=2.5, end=3)]
    assert pause_stats(words).long_count == 0  # exactly 1.5 s


def test_pause_stats_empty() -> None:
    stats = pause_stats([])
    assert (stats.count, stats.mean_s, stats.ratio) == (0, 0.0, 0.0)


# --- fillers -------------------------------------------------------------------------------


def test_fillers_english_with_punctuation_and_case() -> None:
    words = sentence("Um, so I think, like, we should, uh, you know, move fast")
    assert count_fillers(words, ["um", "uh", "like", "you know"]) == {
        "um": 1,
        "like": 1,
        "uh": 1,
        "you know": 1,
    }


def test_fillers_german() -> None:
    words = sentence("Ähm also das ist äh quasi fertig")
    stats = filler_stats(words, language="de")
    assert stats.by_filler == {"also": 1, "quasi": 1, "äh": 1, "ähm": 1}
    assert stats.count == 4


def test_multiword_filler_beats_single_word() -> None:
    words = sentence("you know what I mean")
    assert count_fillers(words, ["you", "you know"]) == {"you know": 1}


def test_filler_rate_per_minute() -> None:
    words = sentence("um " * 10, every=6.0)  # 10 fillers over ~54.3 s
    stats = filler_stats(words, fillers=["um"])
    assert stats.per_minute == pytest.approx(10 / 54.3 * 60, abs=0.01)


def test_custom_filler_list_overrides_language() -> None:
    words = sentence("like basically like")
    assert filler_stats(words, fillers=["basically"]).count == 1


def test_unknown_language_counts_nothing() -> None:
    assert filler_stats(sentence("um uh"), language="fr").count == 0


# --- pushback ------------------------------------------------------------------------------


def test_pushback_speedup_positive_when_user_rushes() -> None:
    calm = steady(20, start=0, every=0.5)  # 120 WPM, 0-10 s
    rushed = steady(30, start=30, every=1 / 3)  # 180 WPM after pushback at 25 s
    stats = pushback_speedup([calm, rushed], pushback_times=[25.0])
    assert stats is not None
    assert stats.episodes == 1
    assert stats.after_wpm > stats.baseline_wpm
    assert stats.delta_wpm == pytest.approx(stats.after_wpm - stats.baseline_wpm, abs=0.11)
    assert stats.delta_pct > 30


def test_pushback_window_is_limited() -> None:
    calm = steady(20, start=0, every=0.5)
    reply = steady(30, start=30, every=1 / 3) + steady(40, start=45, every=0.5)
    stats = pushback_speedup([calm, reply], pushback_times=[25.0], window_s=10)
    assert stats is not None
    assert stats.after_wpm == pytest.approx(30 / (30 + 29 / 3 + 0.3 - 30) * 60, abs=0.2)


def test_pushback_without_reply_returns_none() -> None:
    assert pushback_speedup([steady(10)], pushback_times=[100.0]) is None


def test_pushback_too_few_words_is_skipped() -> None:
    turns = [steady(10), steady(2, start=50)]
    assert pushback_speedup(turns, pushback_times=[40.0]) is None


def test_no_change_gives_zero_delta() -> None:
    turns = [steady(20, start=0), steady(20, start=30)]
    stats = pushback_speedup(turns, pushback_times=[20.0])
    assert stats is not None
    assert stats.delta_wpm == pytest.approx(0, abs=0.5)


# --- timeline and report ---------------------------------------------------------------------


def test_on_timeline_shifts_by_offset() -> None:
    turn = Turn(speaker="user", text="a b", offset=12.0, words=steady(2))
    shifted = on_timeline(turn)
    assert shifted[0].start == 12.0
    assert shifted[1].end == pytest.approx(12.8)


def test_speech_report_combines_metrics() -> None:
    words = sentence("um we need the budget approved today", every=0.5)
    report = speech_report(words, pushback_times=[])
    assert report.words == 7
    assert report.fillers.count == 1
    assert report.pushback is None
    assert report.wpm > 0


def test_word_rejects_end_before_start() -> None:
    with pytest.raises(ValueError):
        Word(text="x", start=2, end=1)


def test_gaps_between_turns_are_not_pauses_or_slow_pace() -> None:
    from poise.core.metrics import report_for_turns

    turns = [
        Turn(speaker="user", text="a", offset=0, words=steady(20)),  # 120 WPM
        Turn(speaker="agent", text="No.", offset=12, pushback=False),
        Turn(speaker="user", text="b", offset=40, words=steady(20)),  # 28 s later
    ]
    report = report_for_turns(turns)
    assert report.pauses.count == 0
    assert report.wpm == pytest.approx(40 / (2 * 9.8) * 60, rel=0.02)


def test_baseline_ignores_time_between_turns() -> None:
    turns = [steady(20, start=0), steady(20, start=100), steady(20, start=200)]
    stats = pushback_speedup(turns, pushback_times=[150.0])
    assert stats is not None
    assert stats.delta_wpm == pytest.approx(0, abs=0.5)
