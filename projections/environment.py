"""Game-total level from each team's recent scoring environment.

A team's game total (points scored plus points allowed) persists. The forecast
is the average of the two teams' last eight games, shrunk toward that team's
season, then toward the league. It is applied after the possession sim so the
margin the sim already earned stays put. Games on the as-of date are excluded.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

import numpy as np

LAST_GAMES = 8
SEASON_PRIOR = 10.0
MIN_GAMES = 5
# Recent forecast errors, shrunk toward zero with an equal number of
# pseudo-games. Pre-specified, not fit. The keep test left this off.
BIAS_WINDOW = 12
BIAS_PRIOR = 12.0


def _as_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        return date.fromisoformat(value[:10])
    return None


def _shrink(value: float, n: float, prior: float, center: float) -> float:
    return (n * value + prior * center) / (n + prior)


def environment_total(
    rows: list[dict],
    *,
    as_of: date,
    home_abbr: str,
    away_abbr: str,
    last: int = LAST_GAMES,
    season_prior: float = SEASON_PRIOR,
    min_games: int = MIN_GAMES,
) -> float | None:
    """Points both teams are expected to score, using only games before as_of."""
    kept: list[dict] = []
    for row in rows:
        played_on = _as_date(row.get("game_date"))
        if played_on is None or played_on >= as_of:
            continue
        kept.append(
            {
                "date": played_on,
                "game_id": str(row.get("game_id") or ""),
                "abbr": str(row.get("team_abbr") or ""),
                "total": float(row.get("pts") or 0.0) + float(row.get("opp_pts") or 0.0),
                "pts": float(row.get("pts") or 0.0),
            }
        )
    if not kept:
        return None
    league_total = 2.0 * sum(row["pts"] for row in kept) / len(kept)
    by_team: dict[str, list[dict]] = defaultdict(list)
    for row in kept:
        by_team[row["abbr"]].append(row)
    for hist in by_team.values():
        hist.sort(key=lambda row: (row["date"], row["game_id"]))

    def side(abbr: str) -> float | None:
        hist = by_team.get(abbr) or []
        if len(hist) < min_games:
            return None
        totals = [row["total"] for row in hist]
        season = _shrink(float(np.mean(totals)), len(totals), season_prior, league_total)
        tail = totals[-last:]
        return _shrink(float(np.mean(tail)), len(tail), float(last), season)

    home = side(home_abbr)
    away = side(away_abbr)
    if home is None or away is None:
        return None
    return 0.5 * (home + away)


def shrunk_recent_bias(
    errors: list[float],
    *,
    window: int = BIAS_WINDOW,
    prior: float = BIAS_PRIOR,
) -> float:
    """How many points the recent environment has been high, shrunk toward zero."""
    recent = errors[-window:]
    if not recent or prior < 0.0:
        return 0.0
    return float(sum(recent) / (len(recent) + prior))


def biased_environment_total(
    rows: list[dict],
    *,
    as_of: date,
    home_abbr: str,
    away_abbr: str,
    window: int = BIAS_WINDOW,
    prior: float = BIAS_PRIOR,
) -> float | None:
    """Environment total minus the shrunk error of earlier forecasts."""
    base = environment_total(
        rows,
        as_of=as_of,
        home_abbr=home_abbr,
        away_abbr=away_abbr,
    )
    if base is None:
        return None
    errors = [
        float(row["base_total"]) - float(row["act_total"])
        for row in walk_environment(rows, bias=False)
        if row["game_date"] < as_of
    ]
    return float(base - shrunk_recent_bias(errors, window=window, prior=prior))


def walk_environment(
    rows: list[dict],
    *,
    bias: bool = False,
    window: int = BIAS_WINDOW,
    prior: float = BIAS_PRIOR,
) -> list[dict]:
    """One forecast per game, using only earlier games.

    ``bias`` subtracts the shrunk error of the unadjusted environment. The
    error series is always the unadjusted forecast minus the actual total, so
    the correction cannot chase itself.
    """
    events = []
    for row in rows:
        played_on = _as_date(row.get("game_date"))
        if played_on is None:
            continue
        events.append(
            (
                played_on,
                str(row.get("game_id") or ""),
                str(row.get("home_away") or ""),
                str(row.get("team_abbr") or ""),
                float(row.get("pts") or 0.0) + float(row.get("opp_pts") or 0.0),
                float(row.get("pts") or 0.0),
            )
        )
    games: dict[tuple[date, str], list[tuple]] = defaultdict(list)
    for event in events:
        games[(event[0], event[1])].append(event)
    hist: dict[str, list[float]] = defaultdict(list)
    league_pts = 0.0
    league_n = 0
    errors: list[float] = []
    out: list[dict] = []
    for key in sorted(games):
        parts = games[key]
        home = next((part for part in parts if part[2] == "H"), None)
        away = next((part for part in parts if part[2] == "A"), None)
        if home is None or away is None:
            continue

        def side(abbr: str) -> float | None:
            played = hist[abbr]
            if len(played) < MIN_GAMES or league_n <= 0:
                return None
            league_total = 2.0 * league_pts / league_n
            season = _shrink(float(np.mean(played)), len(played), SEASON_PRIOR, league_total)
            tail = played[-LAST_GAMES:]
            return _shrink(float(np.mean(tail)), len(tail), float(LAST_GAMES), season)

        home_side = side(home[3])
        away_side = side(away[3])
        if home_side is not None and away_side is not None:
            base = 0.5 * (home_side + away_side)
            shift = shrunk_recent_bias(errors, window=window, prior=prior) if bias else 0.0
            out.append(
                {
                    "game_id": home[1],
                    "game_date": home[0],
                    "home_abbr": home[3],
                    "away_abbr": away[3],
                    "pred_total": base - shift,
                    "base_total": base,
                    "act_total": home[4],
                }
            )
            errors.append(base - home[4])
        for part in parts:
            hist[part[3]].append(part[4])
            league_pts += part[5]
            league_n += 1
    return out


def recenter_scores(
    home_pts: np.ndarray,
    away_pts: np.ndarray,
    player_pts: np.ndarray,
    home_away: list[str],
    target: float,
    period_home: np.ndarray | None = None,
    period_away: np.ndarray | None = None,
) -> None:
    """Move the median total onto ``target`` without changing any run's margin.

    The added points are spread across the players who scored and across the
    quarters in proportion to the points already there, so the box still adds
    up to the team total.
    """
    delta = float(target) - float(np.median(home_pts + away_pts))
    if abs(delta) < 1e-6:
        return
    half = delta / 2.0
    home_pts += half
    away_pts += half
    home_idx = [i for i, side in enumerate(home_away) if side == "H"]
    away_idx = [i for i, side in enumerate(home_away) if side == "A"]
    _spread_players(player_pts, home_idx, half)
    _spread_players(player_pts, away_idx, half)
    if period_home is not None:
        _spread_periods(period_home, half)
    if period_away is not None:
        _spread_periods(period_away, half)


def recenter_margin(
    home_pts: np.ndarray,
    away_pts: np.ndarray,
    player_pts: np.ndarray,
    home_away: list[str],
    target: float,
    period_home: np.ndarray | None = None,
    period_away: np.ndarray | None = None,
) -> None:
    """Move the median margin onto ``target`` without changing any run's total."""
    delta = float(target) - float(np.median(home_pts - away_pts))
    if abs(delta) < 1e-6:
        return
    half = delta / 2.0
    home_pts += half
    away_pts -= half
    home_idx = [i for i, side in enumerate(home_away) if side == "H"]
    away_idx = [i for i, side in enumerate(home_away) if side == "A"]
    _spread_players(player_pts, home_idx, half)
    _spread_players(player_pts, away_idx, -half)
    if period_home is not None:
        _spread_periods(period_home, half)
    if period_away is not None:
        _spread_periods(period_away, -half)


def _spread_players(player_pts: np.ndarray, indexes: list[int], amount: float) -> None:
    if not indexes:
        return
    block = player_pts[indexes]
    denom = block.sum(axis=0)
    shares = np.zeros_like(block)
    live = denom > 1e-9
    shares[:, live] = block[:, live] / denom[live]
    if np.any(~live):
        shares[:, ~live] = 1.0 / len(indexes)
    player_pts[indexes] = block + shares * amount


def _spread_periods(period_pts: np.ndarray, amount: float) -> None:
    denom = period_pts.sum(axis=1)
    shares = np.zeros_like(period_pts)
    live = denom > 1e-9
    shares[live] = period_pts[live] / denom[live, None]
    shares[~live] = 1.0 / period_pts.shape[1]
    period_pts += shares * amount
