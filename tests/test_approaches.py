"""Consensus, news flags, the line ledger, and the paper gate."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from outputs.approaches import (
    consensus_view,
    flag_timing,
    flat_profit,
    leaves_paper,
    note_lines,
    primary_offer,
)
from outputs.news_watch import (
    changed_keys,
    in_monitor_window,
    report_time_from_url,
    teammate_flags,
)
from projections.role_shift import maybe_shift_minutes


class _Bundle:
    def __init__(self, season, rows):
        self.season = season
        self.logs_by_player = rows


def _config(on: bool) -> dict:
    return {
        "features": {
            "role_responsive": on,
            "role_recent_games": 5,
            "role_recent_weight": 0.70,
            "role_minute_gap": 4.0,
        }
    }


def _minutes(values):
    return [
        {"game_date": date(2026, 1, index + 1), "minutes": value}
        for index, value in enumerate(values)
    ]


def test_primary_offer_picks_the_even_line():
    outcomes = [
        {"name": "Over", "point": 20.5, "price": -300},
        {"name": "Under", "point": 20.5, "price": 240},
        {"name": "Over", "point": 15.5, "price": -110},
        {"name": "Under", "point": 15.5, "price": -110},
    ]
    offer = primary_offer(outcomes)
    assert offer is not None
    assert offer["point"] == 15.5


def test_consensus_takes_the_under_when_draftkings_is_high():
    books = {
        "draftkings": {"point": 16.0, "over": -110, "under": -110},
        "fanduel": {"point": 15.5, "over": 110, "under": -130},
        "betmgm": {"point": 15.5, "over": 105, "under": -125},
    }
    view = consensus_view(books)
    assert view is not None
    assert view["side"] == "under"
    assert view["consensus_point"] == 15.5
    assert view["consensus_p"] >= 0.50


def test_consensus_skips_a_side_the_other_books_do_not_favor():
    books = {
        "draftkings": {"point": 16.0, "over": -110, "under": -110},
        "fanduel": {"point": 15.5, "over": -130, "under": 110},
        "betmgm": {"point": 15.5, "over": -125, "under": 105},
    }
    assert consensus_view(books) is None


def test_consensus_needs_two_other_books():
    books = {
        "draftkings": {"point": 16.0, "over": -110, "under": -110},
        "fanduel": {"point": 15.5, "over": -110, "under": -110},
    }
    assert consensus_view(books) is None


def test_same_line_price_gap_takes_the_consensus_side():
    books = {
        "draftkings": {"point": 15.5, "over": -105, "under": -115},
        "fanduel": {"point": 15.5, "over": -140, "under": 115},
        "betmgm": {"point": 15.5, "over": -140, "under": 115},
    }
    view = consensus_view(books)
    assert view is not None
    assert view["side"] == "over"


def test_ledger_keeps_the_first_time_a_number_was_seen():
    ledger = note_lines({"lines": {}}, [{"event_id": "e", "players": [{"player": "Jalen Smith", "market": "pts", "point": 15.5}]}], "2026-12-03T12:00:00+00:00")
    note_lines(ledger, [{"event_id": "e", "players": [{"player": "Jalen Smith", "market": "pts", "point": 16.5}]}], "2026-12-03T18:00:00+00:00")
    entry = next(iter(ledger["lines"].values()))
    assert entry["first_seen"].startswith("2026-12-03T12:00:00")
    assert entry["first_point"] == 15.5
    assert entry["point"] == 16.5
    assert len(entry["moves"]) == 1
    still_open = {"first_point": 15.5, "point": 15.5, "moves": []}
    assert flag_timing(still_open) == "early"
    assert flag_timing(entry) == "later"


def test_flat_profit_and_the_paper_gate():
    assert abs(flat_profit(-110, True) - 5 * 100 / 110) < 1e-9
    assert flat_profit(-110, False) == -5
    assert leaves_paper([0.1] * 49) is False
    assert leaves_paper([0.1] * 50) is True
    assert leaves_paper([-0.1] * 50) is False


def test_news_flag_requires_a_stale_line_and_a_real_minute_jump():
    before = {1: {"team": "CHI", "name": "Jalen Smith", "minutes": 20.0, "usage": 0.16}}
    after = {1: {"team": "CHI", "name": "Jalen Smith", "minutes": 26.0, "usage": 0.18, "status": "available"}}
    offers = {("jalen smith", "pts"): {"point": 15.5, "over": -110, "under": -110}}
    flags = teammate_flags(
        before=before,
        after=after,
        changed=["CHI|nikola vucevic"],
        offers=offers,
        previous_points={("jalen smith", "pts"): 15.5},
    )
    assert len(flags) == 1
    assert flags[0]["stat"] == "pts"
    moved = teammate_flags(
        before=before,
        after=after,
        changed=["CHI|nikola vucevic"],
        offers=offers,
        previous_points={("jalen smith", "pts"): 16.5},
    )
    assert moved == []
    assert changed_keys({"CHI|nikola vucevic": "questionable"}, {"CHI|nikola vucevic": "out"}) == ["CHI|nikola vucevic"]


def test_monitor_window_starts_at_eleven_central():
    morning = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)  # 9:00 AM Central
    afternoon = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)  # 12:00 PM Central
    tip = datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc)
    assert in_monitor_window(morning, [tip]) is False
    assert in_monitor_window(afternoon, [tip]) is True
    assert in_monitor_window(tip, [tip]) is False
    stamp = report_time_from_url(
        "https://example.com/Injury-Report_2026-12-03_11_00AM.pdf",
        date(2026, 12, 3),
    )
    assert stamp is not None
    assert stamp.astimezone(ZoneInfo("America/Chicago")).hour == 10


def test_role_weight_moves_only_a_clear_minute_change():
    played = [20.0] * 8 + [32.0] * 5
    bundle = _Bundle("2025-26", {7: _minutes(played)})
    shifted = maybe_shift_minutes(
        [bundle],
        player_id=7,
        as_of=date(2026, 3, 1),
        season="2025-26",
        current=24.0,
        config=_config(True),
    )
    recent = sum(played[-5:]) / 5
    assert abs(shifted - (0.70 * recent + 0.30 * 24.0)) < 1e-9
    flat = maybe_shift_minutes(
        [bundle],
        player_id=7,
        as_of=date(2026, 3, 1),
        season="2025-26",
        current=24.0,
        config=_config(False),
    )
    assert flat == 24.0
    steady = _Bundle("2025-26", {7: _minutes([28.0] * 12)})
    unchanged = maybe_shift_minutes(
        [steady],
        player_id=7,
        as_of=date(2026, 3, 1),
        season="2025-26",
        current=28.0,
        config=_config(True),
    )
    assert unchanged == 28.0
