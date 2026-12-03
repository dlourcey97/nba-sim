"""Shift the published margin and total for who is available tonight.

The season net and the environment total describe the club that played those
games. Ruling a rotation player out, or putting him back, changes the club.
The shift is the minutes-weighted RAPM of tonight's available players minus
the season baseline, in points, at the game's pace. Offense, defense, and the
pace factor move the total. The net moves the margin. Minutes and the injury
list are both from before tip.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from projections.environment import _as_date

MIN_APPEARANCES = 5
MIN_ROTATION_MINUTES = 80.0
FULL_GAME_MINUTES = 240.0
MARGIN_CAP = 12.0
TOTAL_CAP = 10.0
SITTING = {"out", "doubtful"}
STARTER_MINUTES = 24.0
STARTER_START_SHARE = 0.60
STARTER_APPEARANCES = 8


@dataclass(frozen=True)
class Impact:
    net: float = 0.0
    off: float = 0.0
    defense: float = 0.0
    pace: float = 0.0

    def __sub__(self, other: Impact) -> Impact:
        return Impact(
            net=self.net - other.net,
            off=self.off - other.off,
            defense=self.defense - other.defense,
            pace=self.pace - other.pace,
        )


def is_sitting(status: str) -> bool:
    return str(status or "").strip().lower() in SITTING


def build_rotation_table(logs: list[dict]) -> dict[tuple[str, int], tuple[list[date], list[float], list[float]]]:
    """Per team and player, appearances before any as-of date, sorted by date.

    Each value is dates, prefix sums of minutes, and prefix sums of starts.
    Games the player did not play are left out, so a returnee keeps the
    minutes he played when he was in the rotation.
    """
    buckets: dict[tuple[str, int], list[tuple[date, float, float]]] = defaultdict(list)
    for row in logs:
        played = _as_date(row.get("game_date"))
        minutes = float(row.get("minutes") or 0.0)
        if played is None or minutes <= 0.0:
            continue
        try:
            player_id = int(row["player_id"])
        except (KeyError, TypeError, ValueError):
            continue
        team = str(row.get("team_abbr") or "")
        if not team:
            continue
        started = 1.0 if row.get("started") else 0.0
        buckets[(team, player_id)].append((played, minutes, started))
    table: dict[tuple[str, int], tuple[list[date], list[float], list[float]]] = {}
    for key, rows in buckets.items():
        rows.sort(key=lambda item: item[0])
        dates: list[date] = []
        minutes: list[float] = []
        starts: list[float] = []
        minute_sum = 0.0
        start_sum = 0.0
        for played, minute, start in rows:
            minute_sum += minute
            start_sum += start
            dates.append(played)
            minutes.append(minute_sum)
            starts.append(start_sum)
        table[key] = (dates, minutes, starts)
    return table


def rotation_record(
    table: dict[tuple[str, int], tuple[list[date], list[float], list[float]]],
    team: str,
    player_id: int,
    as_of: date,
) -> tuple[float, float, int] | None:
    """Mean minutes, start share, and appearances strictly before as_of."""
    packed = table.get((team, int(player_id)))
    if not packed:
        return None
    dates, minutes, starts = packed
    lo = 0
    hi = len(dates)
    while lo < hi:
        mid = (lo + hi) // 2
        if dates[mid] < as_of:
            lo = mid + 1
        else:
            hi = mid
    if lo < MIN_APPEARANCES:
        return None
    return minutes[lo - 1] / lo, starts[lo - 1] / lo, lo


def is_regular_starter(mean_minutes: float, start_share: float, appearances: int) -> bool:
    return (
        appearances >= STARTER_APPEARANCES
        and mean_minutes >= STARTER_MINUTES
        and start_share >= STARTER_START_SHARE
    )


def _scale(weights: dict[int, float]) -> dict[int, float]:
    total = sum(weights.values())
    if total <= 0.0:
        return {}
    return {pid: FULL_GAME_MINUTES * minutes / total for pid, minutes in weights.items()}


def _impact(weights: dict[int, float], ratings: dict[int, Impact]) -> Impact:
    net = off = defense = pace = 0.0
    for player_id, minutes in weights.items():
        rating = ratings.get(int(player_id))
        if rating is None or minutes <= 0.0:
            continue
        share = minutes / 48.0
        net += share * rating.net
        off += share * rating.off
        defense += share * rating.defense
        pace += share * rating.pace
    return Impact(net=net, off=off, defense=defense, pace=pace)


def team_gap(
    table: dict[tuple[str, int], tuple[list[date], list[float], list[float]]],
    ratings: dict[int, Impact],
    *,
    team: str,
    roster_ids: list[int],
    sitting: set[int],
    as_of: date,
) -> Impact:
    """Available rotation minus the season baseline, in points per game at pace 100."""
    weights: dict[int, float] = {}
    for player_id in roster_ids:
        record = rotation_record(table, team, player_id, as_of)
        if record is None:
            continue
        weights[int(player_id)] = record[0]
    if sum(weights.values()) < MIN_ROTATION_MINUTES:
        return Impact()
    baseline = _scale(weights)
    available = _scale(
        {player_id: minutes for player_id, minutes in weights.items() if player_id not in sitting}
    )
    if not available:
        return Impact()
    return _impact(available, ratings) - _impact(baseline, ratings)


def game_shift(
    home: Impact,
    away: Impact,
    *,
    pace: float,
) -> tuple[float, float]:
    """Home-margin points and total points. Positive margin favors home."""
    scale = float(pace) / 100.0 if pace and pace > 50.0 else 1.0
    margin = scale * (home.net - away.net)
    total = scale * (
        home.off + away.off - home.defense - away.defense + 0.5 * (home.pace + away.pace)
    )
    margin = max(-MARGIN_CAP, min(MARGIN_CAP, margin))
    total = max(-TOTAL_CAP, min(TOTAL_CAP, total))
    return margin, total


def load_impact_ratings(settings, season: str) -> dict[int, Impact]:
    """Leakage-safe six-factor offense, defense, net, and pace. Prior season only."""
    from ingest.rapm_fetch import prior_season_end_year
    from ingest.rapm_fetch import _read_dataset_table

    try:
        cap = prior_season_end_year(season)
    except (TypeError, ValueError):
        return {}
    table = _read_dataset_table(
        settings,
        "nbarapm_six_factor",
        columns=["player_id", "latest_year", "year_interval", "rapm", "orapm", "drapm", "sc_poss"],
    )
    if table is None:
        return {}
    intervals = ("3Y", "5Y")
    rank = {name: index for index, name in enumerate(intervals)}
    best: dict[int, tuple[int, int, Impact]] = {}
    columns = [table.column(name).to_pylist() for name in (
        "player_id", "latest_year", "year_interval", "rapm", "orapm", "drapm", "sc_poss"
    )]
    for pid, year, interval, rapm, off, defense, pace in zip(*columns):
        if pid is None or year is None or rapm is None:
            continue
        try:
            player_id = int(pid)
            latest_year = int(year)
        except (TypeError, ValueError):
            continue
        if latest_year > cap:
            continue
        iv = str(interval or "")
        if iv not in rank:
            continue
        key = (rank[iv], -latest_year)
        previous = best.get(player_id)
        if previous is not None and key >= (previous[0], previous[1]):
            continue
        best[player_id] = (
            rank[iv],
            -latest_year,
            Impact(
                net=float(rapm),
                off=float(off or 0.0),
                defense=float(defense or 0.0),
                pace=float(pace or 0.0),
            ),
        )
    return {player_id: item[2] for player_id, item in best.items()}
