"""Recent game totals set the published total. The margin stays."""

from datetime import date

import numpy as np
import pytest

from projections.environment import environment_total, recenter_scores, shrunk_recent_bias, walk_environment


def _game(played, abbr, pts, opp, game_id="g"):
    return {
        "game_date": played,
        "game_id": game_id,
        "team_abbr": abbr,
        "pts": pts,
        "opp_pts": opp,
    }


def test_environment_shrinks_last_eight_toward_the_season_and_league():
    rows = []
    for i in range(10):
        rows.append(_game(date(2024, 11, 1 + i), "AAA", 100, 100, f"l{i}"))
        rows.append(_game(date(2024, 11, 1 + i), "BBB", 100, 100, f"l{i}"))
    for i in range(6):
        rows.append(_game(date(2024, 12, 1 + i), "HOME", 120, 110, f"h{i}"))
        rows.append(_game(date(2024, 12, 1 + i), "AWAY", 90, 100, f"a{i}"))
    total = environment_total(
        rows,
        as_of=date(2024, 12, 10),
        home_abbr="HOME",
        away_abbr="AWAY",
    )
    # 20 filler rows at 100, six HOME games at 120, six AWAY games at 90.
    league_total = 2.0 * (20 * 100 + 6 * 120 + 6 * 90) / 32
    home_season = (6 * 230 + 10 * league_total) / 16
    away_season = (6 * 190 + 10 * league_total) / 16
    home = (6 * 230 + 8 * home_season) / 14
    away = (6 * 190 + 8 * away_season) / 14
    assert total == pytest.approx(0.5 * (home + away))


def test_environment_ignores_the_game_day_and_short_histories():
    rows = [
        _game(date(2024, 12, 1 + i), "HOME", 110, 110, f"h{i}")
        for i in range(4)
    ]
    rows += [
        _game(date(2024, 12, 1 + i), "AWAY", 110, 110, f"a{i}")
        for i in range(6)
    ]
    assert environment_total(rows, as_of=date(2024, 12, 8), home_abbr="HOME", away_abbr="AWAY") is None
    rows.append(_game(date(2024, 12, 8), "HOME", 140, 140, "today"))
    assert environment_total(rows, as_of=date(2024, 12, 8), home_abbr="HOME", away_abbr="AWAY") is None


def test_bias_shrinks_toward_zero_and_the_walk_can_leave_the_total_alone():
    assert shrunk_recent_bias([]) == 0.0
    assert shrunk_recent_bias([8.0] * 12, window=12, prior=12.0) == pytest.approx(4.0)
    rows = []
    for i in range(12):
        home = _game(date(2024, 11, 1 + i), "HOME", 110, 100, f"h{i}")
        away = _game(date(2024, 11, 1 + i), "AWAY", 100, 110, f"h{i}")
        home["home_away"] = "H"
        away["home_away"] = "A"
        rows.extend((home, away))
    plain = walk_environment(rows, bias=False)
    moved = walk_environment(rows, bias=True)
    assert len(plain) >= 1
    assert [row["pred_total"] for row in plain] == [row["base_total"] for row in plain]
    assert len(moved) == len(plain)


def test_recenter_moves_the_total_and_keeps_the_margin():
    runs = 4
    home = np.array([100.0, 110.0, 120.0, 130.0])
    away = np.array([90.0, 100.0, 100.0, 110.0])
    margin = home - away
    pts = np.array(
        [
            [60.0, 70.0, 80.0, 90.0],
            [40.0, 40.0, 40.0, 40.0],
            [90.0, 100.0, 100.0, 110.0],
        ]
    )
    periods_h = np.array([[25, 25, 25, 25], [20, 30, 30, 30], [30, 30, 30, 30], [40, 30, 30, 30]], dtype=float)
    periods_a = np.array([[20, 20, 25, 25], [25, 25, 25, 25], [25, 25, 25, 25], [20, 30, 30, 30]], dtype=float)
    recenter_scores(home, away, pts, ["H", "H", "A"], 240.0, periods_h, periods_a)
    assert np.median(home + away) == 240.0
    assert np.allclose(home - away, margin)
    assert np.allclose(pts[:2].sum(axis=0), home)
    assert np.allclose(pts[2], away)
    assert np.allclose(periods_h.sum(axis=1) - periods_a.sum(axis=1), margin)
