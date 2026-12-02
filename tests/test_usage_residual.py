"""Recent usage pulls a rate, and the team's shots stay put."""

from datetime import date

import numpy as np

from outputs.summarize import summarize_game
from projections.build import GameProjection, PlayerProjection
from projections.minutes import MinutesProjection
from projections.rates import RateVector
from projections.usage_residual import recent_usage_index, shift_usage
from sim.engine import GameSimResult


def _row(played_on: date, usage: float, minutes: float = 30.0, possessions: float = 120.0) -> dict:
    return {
        "game_date": played_on,
        "usage": usage,
        "minutes": minutes,
        "possessions": possessions,
    }


def test_recent_usage_ignores_the_game_day_and_short_stints():
    rows = {
        1: [
            _row(date(2026, 11, 20), 0.30),
            _row(date(2026, 11, 21), 0.30),
            _row(date(2026, 11, 22), 0.30),
            _row(date(2026, 11, 23), 0.10, minutes=4.0),
            _row(date(2026, 11, 24), 0.30),
        ]
    }
    found = recent_usage_index(
        rows,
        as_of=date(2026, 11, 24),
        window=10,
        min_minutes=12,
        min_games=4,
    )
    assert 1 not in found
    found = recent_usage_index(
        rows,
        as_of=date(2026, 11, 25),
        window=10,
        min_minutes=12,
        min_games=4,
    )
    usage, offensive = found[1]
    assert usage == 0.30
    assert offensive == 240.0


def test_shift_takes_the_shots_from_a_teammate():
    rates = {
        1: RateVector(usage=0.18),
        2: RateVector(usage=0.22),
    }
    minutes = {
        1: MinutesProjection(32, 3, 0, 42, False, play_prob=1.0),
        2: MinutesProjection(32, 3, 0, 42, False, play_prob=1.0),
    }
    updated = shift_usage(
        rates,
        minutes_by_id=minutes,
        recent={1: (0.32, 400.0)},
        out_ids=set(),
        prior_poss=200,
        max_delta=0.06,
        play_threshold=1.0,
    )
    assert updated[1].usage > rates[1].usage
    assert updated[2].usage < rates[2].usage
    before = 32 * 0.18 + 32 * 0.22
    after = 32 * updated[1].usage + 32 * updated[2].usage
    assert after == pytest_approx(before)


def test_played_median_sits_beside_the_sit_mixture():
    runs = 400
    minutes = np.array([0.0] * 200 + [32.0] * 200)
    pts = np.array([0.0] * 200 + [24.0] * 200)
    zeros = np.zeros(runs)
    result = GameSimResult(
        game_id="g",
        runs=runs,
        seed=1,
        player_ids=np.array([7]),
        player_names=["Questionable"],
        team_abbrs=["NYK"],
        home_away=["H"],
        pts=pts.reshape(1, runs),
        reb=zeros.reshape(1, runs),
        ast=zeros.reshape(1, runs),
        fg3m=zeros.reshape(1, runs),
        stl=zeros.reshape(1, runs),
        blk=zeros.reshape(1, runs),
        tov=zeros.reshape(1, runs),
        minutes=minutes.reshape(1, runs),
        home_pts=np.full(runs, 110.0),
        away_pts=np.full(runs, 105.0),
        overtime=np.zeros(runs, dtype=bool),
        home_possessions=100.0,
        away_possessions=100.0,
    )
    projection = GameProjection(
        season="2026-27",
        game_id="g",
        game_date=date(2026, 11, 25),
        home_team_id=1,
        away_team_id=2,
        home_abbr="NYK",
        away_abbr="CLE",
        home_possessions=100.0,
        away_possessions=100.0,
        players=[
            PlayerProjection(
                player_id=7,
                player_name="Questionable",
                team_id=1,
                team_abbr="NYK",
                opponent_team_id=2,
                opponent_abbr="CLE",
                home_away="H",
                position="PG",
                started=True,
                rates=RateVector(),
                minutes=MinutesProjection(32, 3, 0, 42, False, play_prob=0.5),
                expected_team_possessions=100.0,
                rest_days=1,
                status="Questionable",
            )
        ],
    )
    summary = summarize_game(projection, result)
    player = summary.players[0]
    assert player.stats["pts"].p50 == 12.0
    assert player.played is not None
    assert player.played["pts"].p50 == 24.0
    assert player.played_runs == 200


def pytest_approx(value: float, abs_tol: float = 1e-6):
    class _Check:
        def __eq__(self, other: object) -> bool:
            return abs(float(other) - value) <= abs_tol

    return _Check()
