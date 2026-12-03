"""Shrink a player's usage toward his own recent box rate.

The blended rate is the prior. Recent games before tip pull it, and the
minutes-weighted team usage is put back where it started so the extra shots
come from a teammate. A game on the as-of date is not used.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Mapping, Sequence

from projections.minutes import MinutesProjection
from projections.rates import RateVector


def _on_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        return date.fromisoformat(value[:10])
    return None


def recent_usage_index(
    rows_by_player: Mapping[int, Sequence[dict]],
    *,
    as_of: date,
    window: int,
    min_minutes: float,
    min_games: int,
) -> dict[int, tuple[float, float]]:
    """Possession-weighted usage and the offensive-possession sample, before as_of.

    ``player_game_rates.possessions`` counts offense and defense. The sample
    returned here is the offensive half, which is the denominator of usage.
    """
    found: dict[int, tuple[float, float]] = {}
    for player_id, rows in rows_by_player.items():
        chosen: list[tuple[date, float, float]] = []
        for row in rows:
            played_on = _on_date(row.get("game_date"))
            if played_on is None or played_on >= as_of:
                continue
            minutes = float(row.get("minutes") or 0.0)
            possessions = float(row.get("possessions") or 0.0)
            if minutes < min_minutes or possessions <= 0.0:
                continue
            chosen.append((played_on, float(row.get("usage") or 0.0), possessions))
        if len(chosen) < min_games:
            continue
        chosen.sort(key=lambda item: item[0], reverse=True)
        chosen = chosen[:window]
        total = sum(item[2] for item in chosen)
        if total <= 0.0:
            continue
        usage = sum(item[1] * item[2] for item in chosen) / total
        found[int(player_id)] = (usage, total / 2.0)
    return found


def shift_usage(
    rates_by_id: dict[int, RateVector],
    *,
    minutes_by_id: dict[int, MinutesProjection],
    recent: Mapping[int, tuple[float, float]],
    out_ids: set[int],
    prior_poss: float,
    max_delta: float,
    play_threshold: float,
    role_ids: set[int] | None = None,
    role_prior_poss: float | None = None,
    role_max_delta: float | None = None,
) -> dict[int, RateVector]:
    """Move each rate toward its recent usage, then restore the team shot volume."""
    from dataclasses import replace

    playing = [
        pid
        for pid, rates in rates_by_id.items()
        if pid not in out_ids
        and pid in minutes_by_id
        and not minutes_by_id[pid].out
        and float(minutes_by_id[pid].play_prob) > 0.0
        and minutes_by_id[pid].mean > play_threshold
        and rates.usage > 0.0
    ]
    if not playing or prior_poss <= 0.0:
        return rates_by_id
    weight = {
        pid: float(minutes_by_id[pid].mean) * float(minutes_by_id[pid].play_prob)
        for pid in playing
    }
    old_volume = sum(weight[pid] * float(rates_by_id[pid].usage) for pid in playing)
    if old_volume <= 1e-9:
        return rates_by_id
    roles = role_ids or set()
    proposed: dict[int, float] = {}
    moved = False
    for pid in playing:
        current = float(rates_by_id[pid].usage)
        sample = recent.get(pid)
        if sample is None:
            proposed[pid] = current
            continue
        recent_usage, possessions = sample
        use_prior = prior_poss
        use_cap = max_delta
        if pid in roles and role_prior_poss is not None:
            use_prior = role_prior_poss
            if role_max_delta is not None:
                use_cap = role_max_delta
        shrink = possessions / (possessions + use_prior)
        delta = shrink * (recent_usage - current)
        delta = max(-use_cap, min(use_cap, delta))
        if abs(delta) < 0.005:
            proposed[pid] = current
            continue
        proposed[pid] = min(0.50, max(0.02, current + delta))
        moved = True
    if not moved:
        return rates_by_id
    new_volume = sum(weight[pid] * proposed[pid] for pid in playing)
    if new_volume <= 1e-9:
        return rates_by_id
    scale = old_volume / new_volume
    updated = dict(rates_by_id)
    for pid in playing:
        updated[pid] = replace(
            rates_by_id[pid],
            usage=min(0.50, max(0.02, proposed[pid] * scale)),
        )
    return updated
