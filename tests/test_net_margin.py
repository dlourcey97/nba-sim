"""Season net rating sets the margin. The total stays."""

from datetime import date

import numpy as np
import pytest

from projections.environment import recenter_margin, recenter_scores
from projections.net_margin import net_margin


def _game(played, abbr, pts, opp, pace, game_id):
    return {
        "game_date": played,
        "game_id": game_id,
        "team_abbr": abbr,
        "pts": pts,
        "opp_pts": opp,
        "pace": pace,
    }


def test_net_margin_shrinks_toward_zero_and_adds_home_court():
    rows = []
    for i in range(5):
        rows.append(_game(date(2024, 12, 1 + i), "HOME", 120, 100, 100, f"h{i}"))
        rows.append(_game(date(2024, 12, 1 + i), "AWAY", 100, 110, 100, f"a{i}"))
    got = net_margin(rows, as_of=date(2024, 12, 10), home_abbr="HOME", away_abbr="AWAY", hca=2.8)
    home_net = (5 * 20.0) / 20.0
    away_net = (5 * -10.0) / 20.0
    assert got == pytest.approx(100.0 * (home_net - away_net) / 100.0 + 2.8)


def test_net_margin_ignores_the_game_day():
    rows = [_game(date(2024, 12, 1 + i), "HOME", 120, 100, 100, f"h{i}") for i in range(5)]
    rows += [_game(date(2024, 12, 1 + i), "AWAY", 100, 110, 100, f"a{i}") for i in range(5)]
    rows.append(_game(date(2024, 12, 10), "HOME", 140, 80, 100, "today"))
    before = net_margin(rows, as_of=date(2024, 12, 10), home_abbr="HOME", away_abbr="AWAY")
    assert before == net_margin(rows[:-1], as_of=date(2024, 12, 10), home_abbr="HOME", away_abbr="AWAY")


def test_margin_shift_keeps_the_total():
    home = np.array([100.0, 110.0, 120.0, 130.0])
    away = np.array([90.0, 100.0, 100.0, 110.0])
    total = home + away
    pts = np.array(
        [
            [60.0, 70.0, 80.0, 90.0],
            [40.0, 40.0, 40.0, 40.0],
            [90.0, 100.0, 100.0, 110.0],
        ],
        dtype=float,
    )
    periods_h = np.array([[25, 25, 25, 25], [20, 30, 30, 30], [30, 30, 30, 30], [40, 30, 30, 30]], dtype=float)
    periods_a = np.array([[20, 20, 25, 25], [25, 25, 25, 25], [25, 25, 25, 25], [20, 30, 30, 30]], dtype=float)
    recenter_scores(home, away, pts, ["H", "H", "A"], 240.0, periods_h, periods_a)
    recenter_margin(home, away, pts, ["H", "H", "A"], 8.0, periods_h, periods_a)
    assert np.median(home + away) == pytest.approx(240.0)
    assert np.median(home - away) == pytest.approx(8.0)
    assert np.allclose(home + away, total + (240.0 - np.median(total)))
    assert np.allclose(pts[:2].sum(axis=0), home)
    assert np.allclose(pts[2], away)
