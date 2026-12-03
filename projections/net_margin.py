"""Published margin from season net rating plus home court.

Net rating is points per 100 possessions scored minus allowed, shrunk toward
zero. Home court is added in points. The total is not an input, and applying
the margin after the total shift leaves the total where it was. Games on the
as-of date are excluded.
"""

from __future__ import annotations

from collections import defaultdict

from projections.environment import _as_date, _shrink

MIN_GAMES = 5
NET_PRIOR = 15.0
PACE_PRIOR = 8.0
HOME_COURT = 2.8


def net_margin(
    rows: list[dict],
    *,
    as_of,
    home_abbr: str,
    away_abbr: str,
    hca: float = HOME_COURT,
    net_prior: float = NET_PRIOR,
    pace_prior: float = PACE_PRIOR,
    min_games: int = MIN_GAMES,
) -> float | None:
    """Home margin in points. Positive means the home team is favored."""
    kept: list[dict] = []
    for row in rows:
        played_on = _as_date(row.get("game_date"))
        if played_on is None or played_on >= as_of:
            continue
        pace = row.get("pace")
        pace_value = float(pace) if pace not in (None, 0) else float("nan")
        kept.append(
            {
                "date": played_on,
                "game_id": str(row.get("game_id") or ""),
                "abbr": str(row.get("team_abbr") or ""),
                "pts": float(row.get("pts") or 0.0),
                "opp_pts": float(row.get("opp_pts") or 0.0),
                "pace": pace_value,
            }
        )
    by_team: dict[str, list[dict]] = defaultdict(list)
    for row in kept:
        by_team[row["abbr"]].append(row)
    for hist in by_team.values():
        hist.sort(key=lambda row: (row["date"], row["game_id"]))

    def side(abbr: str) -> tuple[float, float] | None:
        hist = by_team.get(abbr) or []
        if len(hist) < min_games:
            return None
        paced = [g for g in hist if g["pace"] == g["pace"] and g["pace"] > 50.0]
        if paced:
            poss = sum(g["pace"] for g in paced)
            net = 100.0 * (sum(g["pts"] for g in paced) - sum(g["opp_pts"] for g in paced)) / poss
            pace = poss / len(paced)
        else:
            net, pace = 0.0, 100.0
        return (
            _shrink(net, len(hist), net_prior, 0.0),
            _shrink(pace, len(hist), pace_prior, 100.0),
        )

    home = side(home_abbr)
    away = side(away_abbr)
    if home is None or away is None:
        return None
    pace = 0.5 * (home[1] + away[1])
    return pace * (home[0] - away[0]) / 100.0 + float(hca)


def published_pace(
    rows: list[dict],
    *,
    as_of,
    home_abbr: str,
    away_abbr: str,
    pace_prior: float = PACE_PRIOR,
    min_games: int = MIN_GAMES,
) -> float:
    """The pace the published margin uses, or 100 when a club is short of games."""
    kept: list[dict] = []
    for row in rows:
        played_on = _as_date(row.get("game_date"))
        if played_on is None or played_on >= as_of:
            continue
        pace = row.get("pace")
        pace_value = float(pace) if pace not in (None, 0) else float("nan")
        kept.append(
            {
                "date": played_on,
                "game_id": str(row.get("game_id") or ""),
                "abbr": str(row.get("team_abbr") or ""),
                "pace": pace_value,
            }
        )
    by_team: dict[str, list[dict]] = defaultdict(list)
    for row in kept:
        by_team[row["abbr"]].append(row)

    def side(abbr: str) -> float | None:
        hist = by_team.get(abbr) or []
        if len(hist) < min_games:
            return None
        paced = [row for row in hist if row["pace"] == row["pace"] and row["pace"] > 50.0]
        if not paced:
            return None
        return _shrink(sum(row["pace"] for row in paced) / len(paced), len(hist), pace_prior, 100.0)

    home = side(home_abbr)
    away = side(away_abbr)
    if home is None or away is None:
        return 100.0
    return 0.5 * (home + away)
