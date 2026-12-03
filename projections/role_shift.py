"""More weight on the last five games when the role has already changed.

The live minute model is a decayed last-10. This only moves a player whose
last five appearances sit at least four minutes from his season average, or
whose last-five usage sits at least three points from the season rate. The
weights are fixed. They are not fit on a holdout.
"""

from __future__ import annotations

from datetime import date
from typing import Sequence

from projections.usage_residual import recent_usage_index


def _features(config: dict) -> dict:
    return config.get("features") or {}


def _appearances(bundles: Sequence, player_id: int, as_of: date, season: str) -> list[float]:
    paired: list[tuple[date, float]] = []
    for bundle in bundles:
        if getattr(bundle, "season", None) != season:
            continue
        for row in bundle.logs_by_player.get(player_id, []):
            played = row.get("game_date")
            if played is None or played >= as_of:
                continue
            minutes = float(row.get("minutes") or 0.0)
            if minutes <= 0.0:
                continue
            paired.append((played, minutes))
    paired.sort(key=lambda item: item[0])
    return [minutes for _played, minutes in paired]


def maybe_shift_minutes(
    bundles: Sequence,
    *,
    player_id: int,
    as_of: date,
    season: str,
    current: float,
    config: dict,
) -> float:
    """Blend the current minute base toward the last five when the role moved."""
    features = _features(config)
    if not features.get("role_responsive") or current <= 0.0:
        return float(current)
    played = _appearances(bundles, player_id, as_of, season)
    recent_n = int(features.get("role_recent_games", 5))
    if len(played) < max(8, recent_n):
        return float(current)
    recent = played[-recent_n:]
    recent_mean = sum(recent) / len(recent)
    season_mean = sum(played) / len(played)
    gap = float(features.get("role_minute_gap", 4.0))
    if abs(recent_mean - season_mean) < gap:
        return float(current)
    weight = float(features.get("role_recent_weight", 0.70))
    weight = min(1.0, max(0.0, weight))
    return weight * recent_mean + (1.0 - weight) * float(current)


def role_usage_samples(
    bundles: Sequence,
    season: str,
    as_of: date,
    config: dict,
) -> tuple[set[int], dict[int, tuple[float, float]]]:
    """Players whose last five usages left the season rate, and that last-five sample."""
    features = _features(config)
    if not features.get("role_responsive"):
        return set(), {}
    ctx = config.get("context") or {}
    rows: dict[int, list] = {}
    for bundle in bundles:
        if getattr(bundle, "season", None) != season:
            continue
        for player_id, player_rows in bundle.rates_by_player.items():
            rows.setdefault(int(player_id), []).extend(player_rows)
    if not rows:
        return set(), {}
    min_minutes = float(ctx.get("usage_residual_min_minutes", 12))
    recent_n = int(features.get("role_recent_games", 5))
    recent = recent_usage_index(
        rows,
        as_of=as_of,
        window=recent_n,
        min_minutes=min_minutes,
        min_games=recent_n,
    )
    season_index = recent_usage_index(
        rows,
        as_of=as_of,
        window=82,
        min_minutes=min_minutes,
        min_games=8,
    )
    gap = float(features.get("role_usage_gap", 0.03))
    moved = set()
    for player_id, (usage, _possessions) in recent.items():
        base = season_index.get(player_id)
        if base is not None and abs(usage - base[0]) >= gap:
            moved.add(player_id)
    return moved, recent
