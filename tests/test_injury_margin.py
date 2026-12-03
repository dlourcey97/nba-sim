"""Available rotation versus the season baseline, in points."""

from datetime import date

from projections.injury_margin import (
    Impact,
    build_rotation_table,
    game_shift,
    is_regular_starter,
    rotation_record,
    team_gap,
)


def _log(played, team, player_id, minutes, started=True):
    return {
        "game_date": played,
        "team_abbr": team,
        "player_id": player_id,
        "minutes": minutes,
        "started": started,
    }


def test_sitting_a_star_moves_the_margin_and_the_total():
    logs = []
    for day in range(1, 11):
        logs.append(_log(date(2025, 11, day), "HOME", 1, 36.0))
        logs.append(_log(date(2025, 11, day), "HOME", 2, 32.0))
        logs.append(_log(date(2025, 11, day), "HOME", 3, 30.0))
        logs.append(_log(date(2025, 11, day), "HOME", 4, 28.0))
        logs.append(_log(date(2025, 11, day), "HOME", 5, 24.0))
    table = build_rotation_table(logs)
    ratings = {
        1: Impact(net=8.0, off=6.0, defense=2.0, pace=0.0),
        2: Impact(),
        3: Impact(),
        4: Impact(),
        5: Impact(),
    }
    healthy = team_gap(
        table, ratings, team="HOME", roster_ids=[1, 2, 3, 4, 5], sitting=set(), as_of=date(2025, 11, 12)
    )
    assert healthy.net == 0.0
    short = team_gap(
        table, ratings, team="HOME", roster_ids=[1, 2, 3, 4, 5], sitting={1}, as_of=date(2025, 11, 12)
    )
    # 36 of 150 baseline minutes, scaled to 240, times 8 per 48 minutes.
    assert short.net == -8.0 * (36.0 / 150.0) * 240.0 / 48.0
    margin, total = game_shift(short, Impact(), pace=100.0)
    assert margin == short.net
    assert total == short.off - short.defense
    record = rotation_record(table, "HOME", 1, date(2025, 11, 12))
    assert record is not None
    assert is_regular_starter(*record)


def test_a_return_matches_the_baseline():
    logs = [_log(date(2025, 11, day), "HOME", 1, 36.0) for day in range(1, 9)]
    logs += [_log(date(2025, 11, day), "HOME", 2, 30.0) for day in range(1, 9)]
    table = build_rotation_table(logs)
    ratings = {1: Impact(net=5.0, off=5.0), 2: Impact()}
    back = team_gap(
        table, ratings, team="HOME", roster_ids=[1, 2], sitting=set(), as_of=date(2025, 11, 12)
    )
    assert back.net == 0.0


def test_shift_is_capped():
    huge = Impact(net=-40.0, off=-30.0, defense=-20.0, pace=-10.0)
    margin, total = game_shift(huge, Impact(), pace=100.0)
    assert margin == -12.0
    assert total == -10.0


def test_stale_spread_is_a_paper_play_and_a_moved_line_is_not():
    from outputs.market_plays import news_market_plays

    prior = {"spread_point": -2.5, "spread_home_price": -110, "spread_away_price": -110, "total_point": 224.5, "over": -110, "under": -110}
    current = dict(prior)
    plays = news_market_plays(
        game_id="1",
        matchup="WAS@MIA",
        old_margin=1.0,
        new_margin=3.5,
        old_total=220.0,
        new_total=221.0,
        prior=prior,
        current=current,
    )
    kinds = {play["kind"] for play in plays}
    assert kinds == {"spread"}
    moved = dict(current)
    moved["spread_point"] = -4.5
    assert news_market_plays(
        game_id="1",
        matchup="WAS@MIA",
        old_margin=1.0,
        new_margin=3.5,
        old_total=220.0,
        new_total=221.0,
        prior=prior,
        current=moved,
    ) == []


def test_game_day_minutes_are_excluded():
    logs = [_log(date(2025, 11, day), "HOME", 1, 30.0) for day in range(1, 6)]
    logs.append(_log(date(2025, 11, 6), "HOME", 1, 48.0))
    table = build_rotation_table(logs)
    record = rotation_record(table, "HOME", 1, date(2025, 11, 6))
    assert record is not None
    assert record[0] == 30.0
    assert record[2] == 5
