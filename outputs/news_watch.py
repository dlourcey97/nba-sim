"""Injury-report changes and the teammate props whose lines have not moved."""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from outputs.edge_plays import norm_name

EASTERN = ZoneInfo("America/New_York")
CENTRAL = ZoneInfo("America/Chicago")
STAT_ORDER = ("pts", "reb", "ast")
SMALL_LINES = {("reb", 1.5), ("reb", 2.5), ("ast", 1.5), ("ast", 2.5)}
SITTING = {"out", "doubtful", "questionable"}


def status_index(entries: list) -> dict[str, str]:
    """Team and name to a lowercase status. A player listed twice keeps the later row."""
    found: dict[str, str] = {}
    for entry in entries:
        team = str(getattr(entry, "team_abbr", "") or "").upper()
        name = norm_name(str(getattr(entry, "player_name", "") or ""))
        status = str(getattr(entry, "status", "") or "").lower()
        if team and name and status:
            found[f"{team}|{name}"] = status
    return found


def changed_keys(before: dict[str, str], after: dict[str, str]) -> list[str]:
    keys = set(before) | set(after)
    return sorted(key for key in keys if before.get(key) != after.get(key))


def report_time_from_url(url: str, game_date: date) -> datetime | None:
    """The stamp in the official PDF name is Eastern time."""
    match = re.search(r"_(\d{1,2})_(\d{2})(AM|PM)\.pdf", url or "", re.IGNORECASE)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    ampm = match.group(3).upper()
    if ampm == "PM" and hour != 12:
        hour += 12
    if ampm == "AM" and hour == 12:
        hour = 0
    return datetime(game_date.year, game_date.month, game_date.day, hour, minute, tzinfo=EASTERN)


def minutes_since(when: datetime, now: datetime) -> int:
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return max(0, int((now - when).total_seconds() // 60))


def in_monitor_window(now: datetime, tips: list[datetime]) -> bool:
    """11:00 AM Central through the last tip."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    central = now.astimezone(CENTRAL)
    if (central.hour, central.minute) < (11, 0):
        return False
    if tips:
        return now < max(tips)
    end = central.replace(hour=22, minute=30, second=0, microsecond=0)
    return central < end


def _small(stat: str, line: float) -> bool:
    return any(stat == code and abs(line - point) < 0.01 for code, point in SMALL_LINES)


def teammate_flags(
    *,
    before: dict[str, dict],
    after: dict[str, dict],
    changed: list[str],
    offers: dict[tuple[str, str], dict],
    previous_points: dict[tuple[str, str], float],
) -> list[dict]:
    """Teammates whose minutes or usage rose while the DraftKings number stayed put.

    ``before`` and ``after`` are player id to team, name, minutes, and usage.
    ``offers`` and ``previous_points`` are keyed by normalized name and stat.
    One prop per teammate, points first.
    """
    changed_teams: dict[str, list[str]] = {}
    for key in changed:
        team, _name = key.split("|", 1)
        changed_teams.setdefault(team, []).append(key)
    flags = []
    for player_id, row in after.items():
        team = str(row.get("team") or "").upper()
        if team not in changed_teams:
            continue
        name = norm_name(str(row.get("name") or ""))
        if any(key == f"{team}|{name}" for key in changed_teams[team]):
            continue
        if str(row.get("status") or "").lower() in SITTING:
            continue
        prior = before.get(player_id)
        if prior is None:
            continue
        minutes = float(row.get("minutes") or 0.0)
        if minutes < 24.0:
            continue
        minute_delta = minutes - float(prior.get("minutes") or 0.0)
        usage_delta = float(row.get("usage") or 0.0) - float(prior.get("usage") or 0.0)
        if minute_delta < 4.0 and usage_delta < 0.03:
            continue
        chosen = None
        for stat in STAT_ORDER:
            offer = offers.get((name, stat))
            if offer is None:
                continue
            line = float(offer["point"])
            if _small(stat, line):
                continue
            previous = previous_points.get((name, stat))
            if previous is None or abs(previous - line) > 1e-9:
                continue
            chosen = (stat, offer, line)
            break
        if chosen is None:
            continue
        stat, offer, line = chosen
        flags.append(
            {
                "player_id": player_id,
                "name": row.get("name"),
                "team": team,
                "stat": stat,
                "line": line,
                "over": offer.get("over"),
                "under": offer.get("under"),
                "minute_delta": minute_delta,
                "usage_delta": usage_delta,
                "minutes": minutes,
            }
        )
    return flags
