"""Box usage replaces play-by-play possession credit."""

from datetime import date

import pytest

from projections.blend import SeasonBundle, player_baseline_and_form
from projections.rates import RateVector, add_game_to_accumulator, empty_accumulator, vector_from_accumulator


def test_box_usage_matches_pace_and_minutes():
    acc = empty_accumulator()
    add_game_to_accumulator(
        acc,
        rate_row={
            "possessions": 190.0,
            "usage": 0.31,
            "pace": 100.0,
            "fta": 11.0,
            "ftm": 9.0,
        },
        log_row={"minutes": 36.0, "fga": 25.0, "fta": 11.0, "tov": 4.0, "stl": 1.0, "blk": 0.0},
        weight=1.0,
        align=True,
    )
    vector = vector_from_accumulator(acc)
    offensive = 100.0 * 36.0 / 48.0
    uses = 25.0 + 0.44 * 11.0 + 4.0
    assert vector.usage == uses / offensive
    # Free-throw rate stays FTA per box use, so the extra shots are field goals.
    assert vector.ft_rate == 11.0 / uses


def test_missing_pace_keeps_the_stored_usage():
    acc = empty_accumulator()
    add_game_to_accumulator(
        acc,
        rate_row={"possessions": 100.0, "usage": 0.31, "fta": 4.0, "ftm": 3.0},
        log_row={"minutes": 36.0, "fga": 25.0, "fta": 4.0, "tov": 2.0},
        weight=1.0,
    )
    vector = vector_from_accumulator(acc)
    assert vector.usage == 0.31


def _season_games(season_start: date, usage: float, fga: float, n: int) -> tuple[list[dict], list[dict]]:
    rates = []
    logs = []
    for index in range(n):
        game_id = f"{season_start.isoformat()}-{index}"
        played = season_start.replace(day=min(28, index + 1))
        rates.append(
            {
                "game_id": game_id,
                "player_id": 1,
                "game_date": played,
                "possessions": 100.0,
                "usage": usage,
                "fta": 6.0,
                "ftm": 5.0,
                "pace": 100.0,
            }
        )
        logs.append(
            {
                "game_id": game_id,
                "player_id": 1,
                "game_date": played,
                "minutes": 32.0,
                "fga": fga,
                "fta": 6.0,
                "tov": 3.0,
                "pts": 0.0,
                "oreb": 1.0,
                "dreb": 4.0,
                "ast": 5.0,
                "stl": 1.0,
                "blk": 0.0,
            }
        )
    return rates, logs


def test_current_season_rate_replaces_older_seasons_after_ten_games():
    current_rates, current_logs = _season_games(date(2026, 10, 1), usage=0.35, fga=22.0, n=10)
    old_rates, old_logs = _season_games(date(2025, 10, 1), usage=0.18, fga=12.0, n=10)
    bundles = [
        SeasonBundle("2026-27", {1: current_rates}, {1: current_logs}),
        SeasonBundle("2025-26", {1: old_rates}, {1: old_logs}),
    ]
    config = {
        "blending": {
            "season_weights": {"seasons_back": [0, 1], "weights": [0.40, 0.30]},
            "form_decay": 0.0,
            "regression_strength": 0.0,
            "align_box_usage": False,
            "min_games_for_form": 5,
            "season_reliability_games": 20,
            "current_season_rate_games": 10,
        }
    }
    trusted = player_baseline_and_form(
        bundles,
        player_id=1,
        as_of=date(2026, 11, 18),
        current_season="2026-27",
        config=config,
        priors={"G": RateVector()},
        position="G",
    )
    config["blending"]["current_season_rate_games"] = 99
    blended = player_baseline_and_form(
        bundles,
        player_id=1,
        as_of=date(2026, 11, 18),
        current_season="2026-27",
        config=config,
        priors={"G": RateVector()},
        position="G",
    )
    assert trusted.usage == pytest.approx(0.35)
    assert trusted.fga_per_min == pytest.approx(22.0 / 32.0)
    assert blended.usage < trusted.usage - 0.02
    assert blended.fga_per_min < trusted.fga_per_min - 0.05
