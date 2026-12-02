"""Minutes projection with rotation priors, team totals of 240, and sim draws."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Sequence

import numpy as np

from projections.blend import SeasonBundle

# Default depth-chart minutes when a rostered player has little/no same-team history.
# Index 0 ≈ primary starter slot; deeper indexes get fewer minutes.
_DEFAULT_DEPTH_MINUTES = (
    34.0,
    32.0,
    30.0,
    28.0,
    26.0,
    22.0,
    18.0,
    14.0,
    10.0,
    6.0,
    3.0,
    0.0,
    0.0,
    0.0,
    0.0,
)


@dataclass(frozen=True)
class MinutesProjection:
    mean: float
    sd: float
    min_minutes: float
    max_minutes: float
    out: bool
    # P(plays tonight). Sampled before minutes: sit-outs are exact zeros, then
    # team normalize redistributes to players who drew "plays".
    play_prob: float = 1.0

    def sample(self, rng: np.random.Generator, size: int = 1) -> np.ndarray:
        if self.out or self.mean <= 0 or self.play_prob <= 0:
            return np.zeros(size, dtype=float)
        draws = rng.normal(self.mean, self.sd, size=size)
        draws = np.clip(draws, self.min_minutes, self.max_minutes)
        if self.play_prob < 1.0 - 1e-12:
            plays = rng.random(size) < float(self.play_prob)
            draws = np.where(plays, draws, 0.0)
        return draws


def lift_star_play_prob(
    play_prob: float,
    *,
    usage: float,
    mean: float,
    floor: float,
    usage_min: float = 0.24,
) -> float:
    """A high-usage scorer who is already likely to dress does not sit.

    On the 2026-27 walk-forward that group played 309 of 310 games, and the
    sit coin still zeroed about 6% of the sims. A probability under 0.80
    stays on the appearance rate, so a month-long absence still sits.
    """
    if floor <= 0.0 or float(mean) < 20.0 or float(usage) < float(usage_min):
        return float(play_prob)
    if float(play_prob) < 0.80:
        return float(play_prob)
    return float(max(float(play_prob), min(float(floor), 0.995)))


def estimate_play_prob(
    *,
    status: str | None,
    appear_rate: float,
    started: bool,
    depth_rank: int,
    base_mean: float,
    minutes_cap: float | None,
) -> float:
    """P(plays tonight) from injury status, recent DNP rate, and rotation role.

    ``appear_rate`` is fraction of recent team games with minutes > 0 (0–1).
    Conditional minutes (``mean``) stay as projected minutes *given* he plays.
    """
    status_norm = (status or "available").lower()
    if status_norm in {"out", "doubtful"}:
        return 0.0
    appear = float(np.clip(appear_rate, 0.0, 1.0))
    # A zero over a real team window means he missed those games. It is not
    # missing data. The old fallback replaced that zero with a starter prior,
    # then the floor below lifted it to 0.96, so a month-long absence still
    # drew a full minute line.
    base = appear
    # One or two games in the last ten is a return, not a coin flip. The
    # 2026-27 walk-forward had that group dress about halfway back to always,
    # while a true zero stayed near zero and the 80%+ group was already right.
    if 0.0 < appear < 0.80:
        base = 0.5 + 0.5 * appear
    # Floors only apply once he has actually been dressing. A 90% starter
    # stays at 0.96.
    if (started or base_mean >= 24.0) and appear >= 0.90:
        base = max(base, 0.96)
    elif base_mean >= 8.0 and appear >= 0.70:
        base = max(base, 0.70)
    if status_norm == "questionable":
        base = min(base, 0.62) * 0.90
    elif status_norm == "probable":
        base = max(base, 0.88) * 0.97
    if minutes_cap is not None and float(minutes_cap) <= 0:
        return 0.0
    return float(np.clip(base, 0.0, 0.995))


def recent_minutes(
    bundles: Sequence[SeasonBundle],
    *,
    player_id: int,
    team_id: int,
    as_of: date,
    current_season: str,
    window: int = 10,
) -> tuple[float, float, list[date]]:
    """Return mean minutes, sample sd, and prior game dates for rest calc."""
    mean, sd, dates, _n = recent_minutes_detail(
        bundles,
        player_id=player_id,
        team_id=team_id,
        as_of=as_of,
        current_season=current_season,
        window=window,
    )
    return mean, sd, dates


def recent_minutes_detail(
    bundles: Sequence[SeasonBundle],
    *,
    player_id: int,
    team_id: int,
    as_of: date,
    current_season: str,
    window: int = 10,
    recent_decay: float = 0.0,
    team_game_dates: Sequence[date] | None = None,
) -> tuple[float, float, list[date], int]:
    """Same as recent_minutes plus the number of same-team samples used.

    When ``recent_decay`` > 0, the mean weights newer games more
    (weight for age k is exp(-recent_decay * k), k=0 most recent).

    When ``team_game_dates`` is provided, minutes are aligned to the team's last
    ``window`` games before ``as_of`` (missed games count as 0). That stops
    inactive / G-League players from carrying stale mid-season minutes into
    the 240 pool as ghost DNPs.
    """
    values: list[float] = []
    dates: list[date] = []
    same_team = True

    if team_game_dates is not None:
        # Align to the team's recent slate. Full absences (inactive) → 0.
        # Active rotation players who appear most nights use appearance means
        # so a rare coach DNP does not crush their projection.
        # Never-appeared on this team (trades / opening-night signings): do NOT
        # treat a full window of zeros as a strong same-team sample — fall
        # through to any-team history so stars keep their prior minutes.
        team_dates = sorted(d for d in team_game_dates if d < as_of)[-window:]
        if team_dates:
            by_date: dict[date, float] = {}
            for bundle in bundles:
                if bundle.season != current_season and by_date:
                    continue
                for row in bundle.logs_by_player.get(player_id, []):
                    if row["game_date"] < as_of and int(row["team_id"]) == team_id:
                        by_date[row["game_date"]] = float(row["minutes"] or 0.0)
            appeared = [by_date[d] for d in team_dates if d in by_date]
            aligned = [by_date.get(d, 0.0) for d in team_dates]
            appear_rate = len(appeared) / max(len(team_dates), 1)
            if appear_rate >= 0.5 and appeared:
                mean, sd, n = _summarize_recent(appeared[-window:], recent_decay, same_team=True)
                return mean, sd, team_dates, n
            if appear_rate > 0 and aligned:
                mean, sd, n = _summarize_recent(aligned, recent_decay, same_team=True)
                return mean, sd, team_dates, n
            # appear_rate == 0 → fall through to any-team history below.

    for bundle in bundles:
        if bundle.season != current_season and values:
            continue
        rows = [
            row
            for row in bundle.logs_by_player.get(player_id, [])
            if row["game_date"] < as_of and int(row["team_id"]) == team_id
        ]
        for row in rows:
            values.append(float(row["minutes"] or 0.0))
            dates.append(row["game_date"])
    if not values:
        same_team = False
        # Fall back to any team in the window.
        for bundle in bundles:
            rows = [
                row
                for row in bundle.logs_by_player.get(player_id, [])
                if row["game_date"] < as_of
            ]
            for row in rows:
                values.append(float(row["minutes"] or 0.0))
                dates.append(row["game_date"])
    if not values:
        return 0.0, 0.0, [], 0
    # Keep chronological order, then take the last `window` games.
    paired = sorted(zip(dates, values), key=lambda item: item[0])
    paired = paired[-window:]
    recent_dates = [item[0] for item in paired]
    recent = [item[1] for item in paired]
    mean, sd, n = _summarize_recent(recent, recent_decay, same_team=same_team)
    if not same_team:
        # Cross-team history: keep nearly-full minutes only for true stars
        # (trade acquisions who were 32+ MPG). Everyone else drops to a
        # depth-chart-sized role so they cannot crowd out same-team rotation
        # players on opening night / week 1.
        if mean >= 32.0:
            mean = 0.85 * mean
        elif mean >= 24.0:
            mean = min(0.40 * mean, 14.0)
        else:
            mean = min(0.35 * mean, 10.0)
    return mean, sd, recent_dates, n


def naive_last10_minutes(
    bundles: Sequence[SeasonBundle],
    *,
    player_id: int,
    as_of: date,
    window: int = 10,
    recent_decay: float = 0.45,
    current_season: str | None = None,
    early_season_games: int = 10,
) -> tuple[float, float, int]:
    """Weighted mean of the last ``window`` games the player actually played.

    Only appearances with minutes > 0 count (DNPs / inactive nights omitted).
    No team alignment, depth priors, or cross-team discounts.
    ``current_season`` / ``early_season_games`` are accepted for call-site
    compatibility; starter-share concentration is handled by hard 240 normalize
    + play_prob-aware allocate (filtering playoffs out of the window flattened
    early-season starter shares).
    """
    del current_season, early_season_games  # API compat; see docstring.
    paired: list[tuple[date, float]] = []
    for bundle in bundles:
        for row in bundle.logs_by_player.get(player_id, []):
            if row["game_date"] >= as_of:
                break
            mins = float(row.get("minutes") or 0.0)
            if mins <= 0:
                continue
            paired.append((row["game_date"], mins))
    if not paired:
        return 0.0, 0.0, 0
    paired.sort(key=lambda item: item[0])
    recent = [mins for _d, mins in paired[-window:]]
    mean, sd, n = _summarize_recent(recent, recent_decay, same_team=True)
    return mean, sd, n


def blend_return_base(
    base: float,
    bundles: Sequence[SeasonBundle],
    *,
    player_id: int,
    team_id: int,
    as_of: date,
    team_dates: Sequence[date],
    window: int = 10,
    rotation_minutes: float = 10.0,
    scale: float = 1.0,
) -> tuple[float, float]:
    """On a return game, blend the pre-sit line with the recent zeros.

    Returns ``(base_to_keep, floor)``. ``base_to_keep`` is never below the
    incoming base, so a line naive_last10 already held is not cut. ``floor``
    is the blend itself (0 when this is not a return). The allocator uses the
    floor when a later trim would otherwise wipe him to 0. A player who was
    out of the rotation decays faster (0.45 per missed game) than one who was
    in it (0.85). One missed game does not fully restore either.
    """
    dates = sorted(when for when in team_dates if when < as_of)
    if not dates:
        return float(base), 0.0
    by_date: dict[date, float] = {}
    any_played: list[tuple[date, float]] = []
    for bundle in bundles:
        for row in bundle.logs_by_player.get(player_id, []):
            when = row["game_date"]
            if when >= as_of:
                continue
            minutes = float(row.get("minutes") or 0.0)
            if int(row["team_id"]) == int(team_id):
                by_date[when] = minutes
            if minutes > 0.0:
                any_played.append((when, minutes))
    misses = 0
    for when in reversed(dates):
        if by_date.get(when, 0.0) > 0.0:
            break
        misses += 1
    if misses < 1:
        return float(base), 0.0
    cutoff = dates[-misses]
    pre_same = [
        by_date[when]
        for when in dates
        if when < cutoff and by_date.get(when, 0.0) > 0.0
    ][-window:]
    if not pre_same:
        pre_same = [minutes for when, minutes in sorted(any_played) if when < cutoff][-window:]
    if not pre_same:
        return float(base), 0.0
    pre = _weighted_mean(pre_same)
    recent_vals = [by_date.get(when, 0.0) for when in dates[-window:]]
    recent = float(sum(recent_vals) / len(recent_vals)) if recent_vals else 0.0
    decay = (0.85 if pre >= rotation_minutes else 0.45) ** misses
    blended = float(decay * pre + (1.0 - decay) * recent)
    # scale 1 is the blend above. A smaller scale keeps a fraction of it, so
    # one miss restores only part of the pre-sit line. The naive base is still
    # never cut.
    if float(scale) != 1.0:
        blended = float(scale) * blended
    return float(max(base, blended)), blended


def _weighted_mean(values: Sequence[float], recent_decay: float = 0.45) -> float:
    if not values:
        return 0.0
    if recent_decay > 0 and len(values) > 1:
        weights = [
            float(np.exp(-recent_decay * (len(values) - 1 - index)))
            for index in range(len(values))
        ]
        return float(sum(value * weight for value, weight in zip(values, weights)) / sum(weights))
    return float(sum(values) / len(values))


def _summarize_recent(
    recent: Sequence[float],
    recent_decay: float,
    *,
    same_team: bool,
) -> tuple[float, float, int]:
    if recent_decay > 0 and len(recent) > 1:
        weights = [
            float(np.exp(-recent_decay * (len(recent) - 1 - index)))
            for index in range(len(recent))
        ]
        mean = float(sum(value * weight for value, weight in zip(recent, weights)) / sum(weights))
    else:
        mean = float(sum(recent) / len(recent))
    if len(recent) == 1:
        sd = 4.0
    else:
        sd = float(np.std(recent, ddof=1))
    n = len(recent) if same_team else max(1, len(recent) // 2)
    return mean, sd, n


def effective_minutes_gap_close(
    *,
    current_season_games_before: int,
    config: dict[str, Any],
) -> float:
    """Gap-close used for allocate + sim draws.

    Mid-season (enough current-season finals): ``normalize_gap_close`` (usually 0)
    for best MIN MAE. Early season / opening night: ``early_season_gap_close`` so
    trade-inflated rosters still land near 240.
    """
    minutes_cfg = config.get("minutes", {})
    base = float(minutes_cfg.get("normalize_gap_close", 0.0))
    early_n = int(minutes_cfg.get("early_season_games", 10))
    if early_n > 0 and current_season_games_before < early_n:
        return float(minutes_cfg.get("early_season_gap_close", 0.55))
    return base


def depth_prior_minutes(depth_rank: int, config: dict[str, Any]) -> float:
    """Minutes prior from as-of roster depth (0 = most used / highest priority)."""
    minutes_cfg = config.get("minutes", {})
    priors = minutes_cfg.get("depth_minutes") or _DEFAULT_DEPTH_MINUTES
    if depth_rank < 0:
        return 0.0
    if depth_rank >= len(priors):
        return 0.0
    return float(priors[depth_rank])


# Non-zero slots through the rotation. Rank 11 and deeper stay off the floor
# unless a later open-slot pass explicitly seats them.
_ROLE_DEPTH_MINUTES = (36.0, 34.0, 32.0, 30.0, 28.0, 22.0, 16.0, 12.0, 10.0, 8.0, 6.0)


def rotation_slot_minutes(depth_rank: int, config: dict[str, Any]) -> float:
    """Expected minutes for a rotation rank. Zero means 'not in the rotation'."""
    minutes_cfg = config.get("minutes") or {}
    priors = minutes_cfg.get("role_depth_minutes") or _ROLE_DEPTH_MINUTES
    max_rotation = int(minutes_cfg.get("max_rotation_size", len(priors)))
    if depth_rank < 0 or depth_rank >= max_rotation or depth_rank >= len(priors):
        return 0.0
    return float(priors[depth_rank])


def scale_previous_to_role(previous: float, role: float) -> float:
    """Shrink a previous-team minute load toward the new depth slot.

    Seventy percent of the result is the slot. A starter slot keeps a starter
    load. A bench slot cannot inherit a full 30-minute role.
    """
    previous = min(max(float(previous), 0.0), 36.0)
    role = max(float(role), 0.0)
    if role <= 0.0:
        return 0.0
    if previous <= 0.0:
        return role
    blended = 0.70 * role + 0.30 * previous
    if role >= 24.0:
        low = min(role, previous) * 0.85
        high = max(role, previous)
    else:
        low = 0.75 * role
        high = max(role, min(previous, role * 1.35))
    return float(min(max(blended, low), high))


def minute_history(
    bundles: Sequence[SeasonBundle],
    *,
    player_id: int,
    team_id: int,
    as_of: date,
    window: int = 10,
) -> tuple[int, float]:
    """Same-team games played, and the mean of the last ``window`` games elsewhere.

    Only appearances with minutes > 0 count. Dates on or after ``as_of`` are
    ignored, so tonight's box score never enters the prior.
    """
    same_team = 0
    previous: list[tuple[date, float]] = []
    for bundle in bundles:
        for row in bundle.logs_by_player.get(player_id, []):
            if row["game_date"] >= as_of:
                continue
            minutes = float(row.get("minutes") or 0.0)
            if minutes <= 0.0:
                continue
            if int(row["team_id"]) == team_id:
                same_team += 1
            else:
                previous.append((row["game_date"], minutes))
    if not previous:
        return same_team, 0.0
    previous.sort(key=lambda item: item[0])
    recent = [minutes for _when, minutes in previous[-window:]]
    return same_team, float(sum(recent) / len(recent))


def role_prior_bases(rows: Sequence[dict[str, Any]], config: dict[str, Any]) -> dict[int, float]:
    """Replacement minute bases for healthy players who would otherwise sit at ~0.

    Same-team games are left alone. With no same-team sample and a rotation
    slot, the order is previous-team minutes scaled to that slot, then EPM
    minutes per game, then the slot itself. Players outside the rotation are
    unchanged. An OUT or doubtful row is never given a prior. Returns only
    the ids that change.
    """
    minutes_cfg = config.get("minutes") or {}
    if not bool(minutes_cfg.get("role_prior_enabled", False)):
        return {}
    play_threshold = float(minutes_cfg.get("play_threshold", 1.0))
    updates: dict[int, float] = {}
    for row in rows:
        if row.get("out"):
            continue
        if int(row.get("same_team_n") or 0) > 0:
            continue
        role = rotation_slot_minutes(int(row.get("depth_rank") or 0), config)
        if role <= 0.0:
            continue
        previous = float(row.get("previous") or 0.0)
        epm_mpg = float(row.get("epm_mpg") or 0.0)
        base = float(row.get("base") or 0.0)
        if previous > 0.0:
            updates[int(row["player_id"])] = scale_previous_to_role(previous, role)
        elif epm_mpg >= 1.0:
            updates[int(row["player_id"])] = min(epm_mpg, 36.0)
        elif base <= play_threshold:
            updates[int(row["player_id"])] = role
    return updates


# Conditional minutes and P(plays) by rank. Rank 11 is the 12th man:
# about 8 minutes when he plays, and a 30% chance he plays.
_PLAY_CURVE = (
    (34.0, 0.98),
    (32.0, 0.97),
    (30.0, 0.97),
    (28.0, 0.96),
    (26.0, 0.95),
    (22.0, 0.90),
    (18.0, 0.85),
    (14.0, 0.72),
    (12.0, 0.58),
    (10.0, 0.45),
    (8.0, 0.36),
    (8.0, 0.30),
    (6.0, 0.22),
    (5.0, 0.16),
    (4.0, 0.12),
)


def play_curve_for_rank(rank: int) -> tuple[float, float]:
    """Minutes if he plays, and P(plays), for a pre-tip rank."""
    if rank < 0:
        rank = 0
    if rank >= len(_PLAY_CURVE):
        return _PLAY_CURVE[-1]
    return _PLAY_CURVE[rank]


def rotation_rank_score(
    *,
    same_mean: float,
    same_n: int,
    previous: float,
    epm_mpg: float,
    preseason_mean: float,
    preseason_n: int,
    rookie: bool,
    appear_rate: float,
    dnp_window: bool,
) -> float:
    """Expected minutes used only to order the roster.

    Same-team minutes lead once there is a sample. With no sample, previous-team
    minutes, EPM minutes, preseason minutes, and a small rookie prior compete.
    There is no draft-slot table, so a rookie with no preseason stays at the
    bottom of that prior. Recent DNPs shrink the score. They do not delete him.
    """
    parts: list[tuple[float, float]] = []
    if same_n >= 3 and same_mean > 0.0:
        parts.append((0.80, same_mean))
    elif same_n > 0 and same_mean > 0.0:
        parts.append((0.45, same_mean))
    if previous > 0.0:
        weight = 0.40 if same_n == 0 else 0.12
        parts.append((weight, min(previous, 36.0)))
    if epm_mpg >= 1.0:
        weight = 0.30 if same_n == 0 else 0.08
        parts.append((weight, min(epm_mpg, 36.0)))
    if preseason_n > 0 and preseason_mean > 0.0:
        weight = 0.35 if same_n == 0 else 0.05
        parts.append((weight, preseason_mean))
    if rookie and same_n == 0 and previous <= 0.0 and preseason_n <= 0 and epm_mpg < 1.0:
        parts.append((0.25, 6.0))
    if not parts:
        return 0.0
    weight = sum(item[0] for item in parts)
    score = sum(item[0] * item[1] for item in parts) / weight
    if dnp_window:
        # Rank is mostly the minute sources. A recent sit is a small penalty,
        # not enough to drop a 20-minute player behind the end of the bench.
        appear = min(max(float(appear_rate), 0.0), 1.0)
        score *= 0.85 + 0.15 * appear
    return float(score)


def rotation_inputs(
    bundles: Sequence[SeasonBundle],
    *,
    player_id: int,
    team_id: int,
    as_of: date,
    window: int = 10,
) -> tuple[int, float, float]:
    """Same-team games, same-team minute mean, and previous-team minute mean.

    Dates on or after ``as_of`` are ignored.
    """
    same: list[tuple[date, float]] = []
    previous: list[tuple[date, float]] = []
    for bundle in bundles:
        for row in bundle.logs_by_player.get(player_id, []):
            if row["game_date"] >= as_of:
                continue
            minutes = float(row.get("minutes") or 0.0)
            if minutes <= 0.0:
                continue
            if int(row["team_id"]) == team_id:
                same.append((row["game_date"], minutes))
            else:
                previous.append((row["game_date"], minutes))
    same.sort(key=lambda item: item[0])
    previous.sort(key=lambda item: item[0])
    same_recent = [minutes for _when, minutes in same[-window:]]
    prev_recent = [minutes for _when, minutes in previous[-window:]]
    same_mean = float(sum(same_recent) / len(same_recent)) if same_recent else 0.0
    prev_mean = float(sum(prev_recent) / len(prev_recent)) if prev_recent else 0.0
    return len(same), same_mean, prev_mean


def appearance_since_arrival(
    bundles: Sequence[SeasonBundle],
    *,
    player_id: int,
    team_id: int,
    as_of: date,
    team_dates: Sequence[date],
) -> tuple[float, bool]:
    """Appear rate after he actually joined, and whether that sample is real.

    Team games before his first minute are not DNPs. A player with no game yet
    has no DNP history. The boolean is true only when at least three team games
    have been played since he arrived.
    """
    played: list[date] = []
    for bundle in bundles:
        for row in bundle.logs_by_player.get(player_id, []):
            if row["game_date"] >= as_of:
                continue
            if int(row["team_id"]) != team_id:
                continue
            if float(row.get("minutes") or 0.0) <= 0.0:
                continue
            played.append(row["game_date"])
    if not played:
        return 1.0, False
    first = min(played)
    window = [when for when in team_dates if first <= when < as_of]
    if len(window) < 3:
        return 1.0, False
    played_set = set(played)
    rate = len(played_set & set(window)) / len(window)
    return float(rate), True


def _conditional_for_rank(rank: int, row: dict[str, Any]) -> tuple[float, float]:
    slot, prob = play_curve_for_rank(rank)
    previous = float(row.get("previous") or 0.0)
    epm_mpg = float(row.get("epm_mpg") or 0.0)
    preseason_mean = float(row.get("preseason_mean") or 0.0)
    preseason_n = int(row.get("preseason_n") or 0)
    if previous > 0.0:
        evidence = scale_previous_to_role(previous, slot)
    elif epm_mpg >= 1.0:
        evidence = scale_previous_to_role(min(epm_mpg, 36.0), slot)
    elif preseason_n > 0 and preseason_mean > 0.0:
        evidence = scale_previous_to_role(preseason_mean, slot)
    else:
        evidence = slot
    if rank < 5:
        cond = 0.35 * slot + 0.65 * max(evidence, slot)
    else:
        cond = 0.55 * slot + 0.45 * evidence
    cond = float(min(max(cond, 2.0), 36.0))
    if bool(row.get("dnp_window")):
        appear = min(max(float(row.get("appear_rate") or 0.0), 0.0), 1.0)
        prob *= 0.50 + 0.50 * appear
    # A healthy player at the end of the roster still has a real, small chance.
    # 0.12 * 5 minutes is under one expected minute and does not count as a zero.
    cond = max(cond, 5.0)
    prob = max(prob, 0.12)
    status = str(row.get("status") or "available").lower()
    if status == "questionable":
        prob = min(prob, 0.62) * 0.90
    elif status == "probable":
        prob = max(prob, 0.85) * 0.97
    prob = float(min(max(prob, 0.02), 0.995))
    return cond, prob


def apply_play_rotation(
    rows: Sequence[dict[str, Any]],
    config: dict[str, Any],
) -> dict[int, dict[str, Any]]:
    """Rank every rostered player and assign fringe play probabilities.

    A player with three or more same-team games keeps the minute base he already
    has. Everyone else, if healthy, gets minutes-if-he-plays and P(plays) from
    his new rank. OUT and doubtful stay empty. ``mean`` and ``play_prob`` are
    None when the existing base should be kept.
    """
    play_threshold = float((config.get("minutes") or {}).get("play_threshold", 1.0))
    scored: list[tuple[float, int, dict[str, Any]]] = []
    for row in rows:
        same_n = int(row.get("same_n") or 0)
        previous = float(row.get("previous") or 0.0)
        preseason_n = int(row.get("preseason_n") or 0)
        epm_mpg = float(row.get("epm_mpg") or 0.0)
        rookie = same_n == 0 and previous <= 0.0
        score = rotation_rank_score(
            same_mean=float(row.get("same_mean") or 0.0),
            same_n=same_n,
            previous=previous,
            epm_mpg=epm_mpg,
            preseason_mean=float(row.get("preseason_mean") or 0.0),
            preseason_n=preseason_n,
            rookie=rookie,
            appear_rate=float(row.get("appear_rate") if row.get("appear_rate") is not None else 1.0),
            dnp_window=bool(row.get("dnp_window")),
        )
        scored.append((score, int(row["player_id"]), row))
    scored.sort(key=lambda item: (-item[0], item[1]))
    assigned: dict[int, dict[str, Any]] = {}
    # OUT players do not take a rotation slot. The curve rank is among healthy
    # players, so an injured starter does not push the 12th man further out.
    healthy_rank = 0
    for score, player_id, row in scored:
        status = str(row.get("status") or "available").lower()
        is_out = bool(row.get("out")) or status in {"out", "doubtful"}
        if is_out:
            assigned[player_id] = {
                "rank": 99,
                "mean": None,
                "play_prob": None,
                "score": score,
                "trusted": False,
            }
            continue
        rank = healthy_rank
        healthy_rank += 1
        same_n = int(row.get("same_n") or 0)
        same_mean = float(row.get("same_mean") or 0.0)
        existing = float(row.get("base") or 0.0)
        # Keep a real minute line. The curve only fills a healthy player the
        # prior left at ~0, including ranks past the old 11-man cutoff.
        # The fringe floor stops trusting a sub-threshold base even when he has
        # a few games: that line was being wiped to 0 after it was "kept".
        fringe_floor = bool((config.get("minutes") or {}).get("fringe_minute_floor", False))
        if fringe_floor:
            trusted = existing > play_threshold
        else:
            trusted = (same_n >= 3 and same_mean > 0.0) or existing > play_threshold
        if trusted:
            assigned[player_id] = {
                "rank": rank,
                "mean": None,
                "play_prob": None,
                "score": score,
                "trusted": True,
            }
            continue
        cond, prob = _conditional_for_rank(rank, row)
        # A milder fringe line replaces the curve only for the sub-threshold
        # player this flag refused to trust. Absent keys leave the curve.
        minutes_cfg = config.get("minutes") or {}
        mild_minutes = float(minutes_cfg.get("fringe_floor_minutes", 5.0))
        mild_prob = float(minutes_cfg.get("fringe_floor_play_prob", 0.12))
        if (
            fringe_floor
            and existing <= play_threshold
            and (mild_minutes != 5.0 or mild_prob != 0.12)
        ):
            cond, prob = mild_minutes, mild_prob
        assigned[player_id] = {
            "rank": rank,
            "mean": cond,
            "play_prob": prob,
            "score": score,
            "trusted": False,
        }
    return assigned


def rotation_base_minutes(
    *,
    recent_mean: float,
    recent_n: int,
    depth_rank: int,
    started: bool,
    config: dict[str, Any],
) -> float:
    """Blend recent same-team minutes with roster depth prior.

    Trust recent minutes heavily. Depth priors only fill sparse samples inside
    the intended rotation — they must not invent a full 11-man rotation of
    ghosts that later steal minutes when the team is scaled to 240.
    """
    minutes_cfg = config["minutes"]
    depth = depth_prior_minutes(depth_rank, config)
    min_rotation = int(minutes_cfg.get("min_rotation_size", 8))
    # Outside the intended rotation: need real same-team history to crack in.
    if recent_n <= 0 and depth_rank >= min_rotation:
        return 0.0
    # Deep depth with no prior minutes stays at 0 even if a tiny depth prior exists.
    if recent_n <= 0 and depth <= 0:
        return 0.0
    # Playoff stretches often run 40+ MPG; do not carry that into RS projections.
    if recent_n >= 5 and recent_mean > 36.0:
        recent_mean = 36.0
    if recent_n <= 0:
        base = depth
    elif recent_n < 3:
        w = recent_n / 3.0
        base = w * recent_mean + (1.0 - w) * max(depth, recent_mean * 0.5)
    else:
        # Strong recent signal — trust it fully (depth already ranked the roster).
        base = recent_mean
    if started:
        starter_floor = float(minutes_cfg.get("starter_floor", 24.0))
        base = max(base, starter_floor)
    elif depth_rank < min_rotation and base > 0:
        bench_floor = float(minutes_cfg.get("bench_floor", 6.0))
        if depth_rank >= 5:
            base = max(base, bench_floor)
    return float(max(0.0, base))


def project_minutes(
    *,
    base_mean: float,
    base_sd: float,
    config: dict[str, Any],
    status: str | None,
    minutes_cap: float | None,
    started: bool,
    appear_rate: float = 1.0,
    depth_rank: int = 99,
) -> MinutesProjection:
    """Per-player injury/status adjustment before team allocation.

    Mean/sd are minutes *conditional on playing*. Sit-out risk is ``play_prob``.
    """
    minutes_cfg = config["minutes"]
    min_minutes = float(minutes_cfg["min_minutes"])
    max_minutes = float(minutes_cfg["max_minutes"])
    variance = float(minutes_cfg["minutes_variance"])
    foul_prior = float(minutes_cfg["foul_trouble_rate_prior"])

    status_norm = (status or "available").lower()
    if status_norm in {"out", "doubtful"}:
        return MinutesProjection(0.0, 0.0, 0.0, 0.0, True, play_prob=0.0)

    mean = base_mean
    # Do not haircut Q/Probable means — uncertainty is in play_prob draws.
    # Light starter tilt only — team allocation owns the hard redistribution.
    # Do not cap non-starters at 28: sixth men often play 30+.
    if started and mean > 0:
        mean = max(mean, float(minutes_cfg.get("starter_floor", 24.0)) * 0.9)

    # Foul trouble is already partly in recent minutes variance; keep a tiny haircut.
    mean *= 1.0 - 0.25 * foul_prior
    if minutes_cap is not None:
        mean = min(mean, float(minutes_cap))
        max_minutes = min(max_minutes, float(minutes_cap))
    mean = float(np.clip(mean, min_minutes, max_minutes))
    sd = max(variance * 0.5, (base_sd if base_sd > 0 else variance))
    if minutes_cap is not None:
        sd = min(sd, max(1.0, float(minutes_cap) * 0.15))
    play_prob = estimate_play_prob(
        status=status_norm,
        appear_rate=appear_rate,
        started=started,
        depth_rank=depth_rank,
        base_mean=mean,
        minutes_cap=minutes_cap,
    )
    return MinutesProjection(mean, sd, min_minutes, max_minutes, False, play_prob=play_prob)


def late_season_game(game_date: date, config: dict[str, Any]) -> bool:
    """True only for a March or April game when the late-season flag is on.

    The flag was a stub. This is the whole behavior: those months seat the
    players the trim would zero, instead of wiping them. Every other month
    is unchanged.
    """
    if not bool((config.get("features") or {}).get("late_season_incentives", False)):
        return False
    return int(game_date.month) in (3, 4)


def _fringe_line(
    rank: int,
    *,
    floor_minutes: float = 5.0,
    floor_prob: float = 0.12,
) -> tuple[float, float]:
    """Minutes if he plays, and P(plays), for someone outside the rotation.

    The default pair is a floor under the curve: anyone being seated in place
    of a hard zero is at least a 12th man, and deeper ranks step down to 5
    minutes at 0.12. A lower configured pair replaces that curve, so a mild
    seat can actually be 2 minutes. ``max(curve, 2)`` would still be the curve.
    """
    cond, prob = play_curve_for_rank(max(int(rank), 11))
    if float(floor_minutes) == 5.0 and float(floor_prob) == 0.12:
        return max(float(cond), 5.0), max(float(prob), 0.12)
    return float(floor_minutes), float(floor_prob)


def _seat_fringe(
    means: np.ndarray,
    play_probs: np.ndarray,
    caps: np.ndarray,
    out: np.ndarray,
    *,
    target: float,
    play_threshold: float,
    keep_threshold: float,
    min_rotation: int,
    floor_minutes: float = 5.0,
    floor_prob: float = 0.12,
    demote: bool = True,
) -> None:
    """Give a wiped player a fringe line instead of 0 minutes.

    Healthy players already at or under the play threshold get that line
    immediately. If expected minutes are still far over the team target, the
    lowest non-protected players move onto the same line. The top of the
    rotation is left alone, and the caller's scale still lands expected
    minutes on the team target. ``demote`` stays on unless a trial turns it
    off, so the default call is the full fringe seat.
    """
    healthy = [i for i in range(len(means)) if not out[i]]
    if not healthy:
        return
    order = sorted(healthy, key=lambda i: (-float(means[i]), i))
    for rank, i in enumerate(order):
        if float(means[i]) <= play_threshold:
            cond, prob = _fringe_line(
                rank, floor_minutes=floor_minutes, floor_prob=floor_prob
            )
            means[i] = cond
            play_probs[i] = prob
            if caps[i] < cond:
                caps[i] = cond

    def expected() -> float:
        total = 0.0
        for i in healthy:
            if means[i] > 0.0 and play_probs[i] > 0.0:
                total += float(means[i]) * float(play_probs[i])
        return total

    if not demote:
        return

    for _ in range(len(means)):
        if expected() <= target + 8.0:
            return
        playing = [i for i in healthy if float(means[i]) > play_threshold]
        if len(playing) <= min_rotation:
            return
        ranked = sorted(playing, key=lambda i: -float(means[i]))
        protected = set(ranked[:5])
        candidates = [i for i in playing if i not in protected]
        if not candidates:
            return
        victim = min(candidates, key=lambda i: (float(means[i]), -i))
        if float(means[victim]) >= keep_threshold and expected() < target + 25.0:
            return
        # The trim used to delete this player. Put him on the end of the curve
        # (5 minutes if he plays, 0.12) rather than his old rotation line, so
        # the 240 scale does not take those minutes back off the starters.
        cond, prob = _fringe_line(
            len(means), floor_minutes=floor_minutes, floor_prob=floor_prob
        )
        if float(means[victim]) <= cond + 0.05 and abs(float(play_probs[victim]) - prob) < 1e-9:
            return
        means[victim] = cond
        play_probs[victim] = prob
        if caps[victim] < cond:
            caps[victim] = cond


def allocate_team_minutes(
    projections: Sequence[MinutesProjection],
    *,
    config: dict[str, Any],
    depth_ranks: Sequence[int] | None = None,
    return_floors: Sequence[float] | None = None,
    protect_mask: Sequence[bool] | None = None,
) -> list[MinutesProjection]:
    """Scale available players so projected means sum to team_minutes_target.

    Over-240 totals are trimmed from the bottom first (ghost / fringe DNPs)
    before any proportional shrink, so starters and rotation keep their means.
    """
    minutes_cfg = config["minutes"]
    target = float(minutes_cfg.get("team_minutes_target", 240.0))
    max_minutes = float(minutes_cfg["max_minutes"])
    min_minutes = float(minutes_cfg["min_minutes"])
    variance = float(minutes_cfg["minutes_variance"])
    min_rotation = int(minutes_cfg.get("min_rotation_size", 8))
    max_rotation = int(minutes_cfg.get("max_rotation_size", 10))
    play_threshold = float(minutes_cfg.get("play_threshold", 1.0))
    # Players at/above this mean are never truncated by max_rotation.
    keep_threshold = float(minutes_cfg.get("rotation_keep_threshold", 14.0))
    # When over target, zero players below this before proportional scale.
    fringe_cut = float(minutes_cfg.get("fringe_cut_minutes", 8.0))
    gap_close = float(minutes_cfg.get("normalize_gap_close", 0.55))
    # Ranked play probabilities replace the hard 11-man zero. Fringe means stay,
    # and the expected-minute scale below keeps sum(mean * P(plays)) at target.
    play_prob_rotation = bool(minutes_cfg.get("play_prob_rotation", False))

    n = len(projections)
    if n == 0:
        return []

    means = np.array([0.0 if p.out else float(p.mean) for p in projections], dtype=float)
    caps = np.array(
        [0.0 if p.out else float(p.max_minutes) for p in projections],
        dtype=float,
    )
    out = np.array([p.out for p in projections], dtype=bool)
    sds = np.array([float(p.sd) for p in projections], dtype=float)
    play_probs = np.array(
        [0.0 if p.out else float(p.play_prob) for p in projections],
        dtype=float,
    )
    original_play = play_probs.copy()
    fringe_floor = bool(minutes_cfg.get("fringe_minute_floor", False))
    fringe_floor_minutes = float(minutes_cfg.get("fringe_floor_minutes", 5.0))
    fringe_floor_prob = float(minutes_cfg.get("fringe_floor_play_prob", 0.12))
    # The second pass, which pulls a real rotation player onto the fringe
    # line, is what moved starter share. It stays on unless a trial turns it off.
    fringe_demote = bool(minutes_cfg.get("fringe_demote", True))
    # March and April only. The flag is set per game in the projection build.
    # U8 had no behavior before this; the all-season fringe floor already
    # failed the guardrail, so this seat does not run in October–February.
    seat_fringe = fringe_floor or bool(minutes_cfg.get("late_season_active", False))
    floors = np.zeros(n, dtype=float)
    if return_floors is not None:
        for i, value in enumerate(return_floors):
            if i < n and not out[i]:
                floors[i] = float(value)

    active_idx = np.where(~out)[0]
    ranks = list(depth_ranks) if depth_ranks is not None else list(range(n))
    # gap_close > 0 → expand thin rotations and soft-scale toward 240
    # (early season / opening night when trade history overfills the roster).
    # gap_close == 0 → Step-2-like means for best MIN MAE: zero ghosts only;
    # extreme overfill (> target+40) fringe-trims without forcing exactly 240.
    if active_idx.size and gap_close > 0:
        playing = int(np.sum(means[active_idx] > play_threshold))
        if playing < min_rotation:
            candidates = sorted(
                (i for i in active_idx if means[i] <= play_threshold),
                key=lambda i: ranks[i] if i < len(ranks) else 99,
            )
            for i in candidates:
                if playing >= min_rotation:
                    break
                floor = depth_prior_minutes(ranks[i] if i < len(ranks) else 99, config)
                if floor <= 0:
                    continue
                means[i] = max(means[i], floor)
                playing += 1

        ranked = sorted(
            (i for i in active_idx if means[i] > play_threshold),
            key=lambda i: (-means[i], ranks[i] if i < len(ranks) else 99),
        )
        if len(ranked) > max_rotation and not play_prob_rotation:
            for i in ranked[max_rotation:]:
                if means[i] < keep_threshold:
                    means[i] = 0.0

        if seat_fringe:
            _seat_fringe(
                means,
                play_probs,
                caps,
                out,
                target=target,
                play_threshold=play_threshold,
                keep_threshold=keep_threshold,
                min_rotation=min_rotation,
                floor_minutes=fringe_floor_minutes,
                floor_prob=fringe_floor_prob,
                demote=fringe_demote,
            )
        else:
            for i in active_idx:
                if means[i] <= play_threshold:
                    caps[i] = 0.0
                    means[i] = 0.0

        total = float(means[~out].sum()) if np.any(~out) else 0.0
        if total > 1e-9:
            factor = 1.0 + float(gap_close) * (target / total - 1.0)
            star_protect = float(minutes_cfg.get("gap_close_star_floor", 34.0))
            if factor > 1.0:
                # Expanding toward 240: do not dump fringe cuts onto stars.
                scaled = means.copy()
                for i in np.where(~out)[0]:
                    if means[i] >= star_protect:
                        scaled[i] = means[i]
                    elif caps[i] > 0:
                        scaled[i] = means[i] * factor
                # If still short, give leftover to mid-rotation (8–star_protect).
                short = target - float(scaled[~out].sum())
                if short > 1.0:
                    mid = [
                        i
                        for i in np.where(~out)[0]
                        if 8.0 <= scaled[i] < star_protect and caps[i] > scaled[i]
                    ]
                    if mid:
                        room = np.array([caps[i] - scaled[i] for i in mid], dtype=float)
                        room_sum = float(room.sum())
                        if room_sum > 1e-9:
                            give = min(short, room_sum)
                            for i, r in zip(mid, room):
                                scaled[i] += give * (r / room_sum)
            else:
                scaled = means * factor
            for i in np.where(~out)[0]:
                if caps[i] > 0:
                    means[i] = min(float(scaled[i]), float(caps[i]))
                else:
                    means[i] = 0.0
    elif active_idx.size:
        if seat_fringe:
            # The mid-season trim was zeroing real bases once the book was more
            # than 40 over 240 (a 16-minute man at the bottom of 15 landed at
            # mean 0 with his old play probability still near 1). Seat him on
            # the fringe curve instead. The trim itself stays on when this flag
            # is off.
            _seat_fringe(
                means,
                play_probs,
                caps,
                out,
                target=target,
                play_threshold=play_threshold,
                keep_threshold=keep_threshold,
                min_rotation=min_rotation,
                floor_minutes=fringe_floor_minutes,
                floor_prob=fringe_floor_prob,
                demote=fringe_demote,
            )
        else:
            for i in active_idx:
                if means[i] <= play_threshold:
                    caps[i] = 0.0
                    means[i] = 0.0
            total = float(means[~out].sum()) if np.any(~out) else 0.0
            # Only cut clear ghosts when the book is absurdly over regulation.
            # This mid-season trim stays on. The play-probability path only removes
            # the early-season 11-man zero above.
            if total > target + 40.0:
                means = _trim_from_bottom(
                    means,
                    caps=caps,
                    out=out,
                    target=target + 20.0,
                    play_threshold=play_threshold,
                    fringe_cut=fringe_cut,
                    keep_threshold=keep_threshold,
                    min_rotation=min_rotation,
                )

    # A return game keeps the blended pre-sit line when the trim or the fringe
    # seat would have left him under it. Play probability comes back with the
    # line so a rotation returner is not stuck at the 12th-man sit rate.
    if return_floors is not None:
        for i in range(n):
            if out[i] or floors[i] <= 0.0 or means[i] >= floors[i]:
                continue
            means[i] = float(floors[i])
            play_probs[i] = max(float(play_probs[i]), float(original_play[i]))
            if caps[i] < means[i]:
                caps[i] = means[i]

    # Means are conditional-on-playing. The sim draws sit/play via play_prob then
    # hard-normalizes each run to ``target``. If sum(conditional)≈target but
    # E[sum]=sum(mean*play_prob)<target, normalize systematically dumps the
    # shortfall onto high-play_prob players (starters) → starter MIN share drift.
    # Scale conditionals so expected pre-normalize sum equals target.
    # Off by default. On: a player already at the star floor keeps those
    # minutes, and the 240 cut comes from the rest of the rotation. The
    # proportional scale was taking a 36-minute star down to about 31.
    protect_stars = bool(minutes_cfg.get("protect_star_minutes", False))
    star_floor = float(minutes_cfg.get("star_minute_floor", 34.0))
    protect_at = star_floor if protect_stars else None
    mask = None
    if protect_mask is not None:
        mask = np.zeros(n, dtype=bool)
        for i, flag in enumerate(protect_mask):
            if i < n:
                mask[i] = bool(flag)
    _scale_expected_minutes(
        means,
        play_probs,
        caps,
        out,
        target,
        protect_at=protect_at,
        protect_mask=mask,
    )

    # Role-share shaping after play_prob-aware scale:
    # - Mid-season (gap_close=0): mild pull toward equal (starters were +3–4%).
    # - Early season (gap_close>0): power-concentrate on top minutes (naive
    #   last-10 is thin / flat and under-concentrates starters).
    playing = [
        i
        for i in np.where(~out)[0]
        if means[i] > play_threshold
        and caps[i] > 0
        and (not seat_fringe or float(play_probs[i]) >= 0.50)
    ]
    if len(playing) >= 7:
        if gap_close <= 0:
            shrink = float(minutes_cfg.get("starter_share_shrink", 0.08))
            if shrink > 0:
                equal = target / float(len(playing))
                for i in playing:
                    if (
                        protect_at is not None
                        and float(means[i]) >= protect_at
                        and (mask is None or bool(mask[i]))
                    ):
                        continue
                    means[i] = (1.0 - shrink) * float(means[i]) + shrink * equal
                    means[i] = min(means[i], float(caps[i]))
        else:
            power = float(minutes_cfg.get("early_starter_power", 1.15))
            if power != 1.0:
                for i in playing:
                    means[i] = float(means[i]) ** power
                    means[i] = min(means[i], float(caps[i]))
        # Early-season power can push a mean past the floor. Do not lock that.
        # Mid-season only locks the pre-shrink star line.
        second_protect = protect_at if gap_close <= 0 else None
        _scale_expected_minutes(
            means,
            play_probs,
            caps,
            out,
            target,
            protect_at=second_protect,
            protect_mask=mask,
        )

    out_proj: list[MinutesProjection] = []
    for i, prev in enumerate(projections):
        if out[i]:
            out_proj.append(
                MinutesProjection(0.0, 0.0, 0.0, 0.0, True, play_prob=0.0)
            )
            continue
        mean = float(means[i])
        cap = float(caps[i])
        # Historical / recent sd when available; floor from config (not inflated).
        sd = max(variance * 0.5, sds[i] if sds[i] > 0 else variance)
        # Cap sd for every band — mid-rotation players with volatile history
        # (e.g. post-injury) previously kept sd≈12 at ~24 MIN, which put PTS
        # p10 at 0 despite a healthy projected mean.
        if mean < 12.0:
            sd = min(sd, max(1.5, mean * 0.35 + 1.0))
        else:
            sd = min(sd, max(variance, mean * 0.20))
        out_proj.append(
            MinutesProjection(
                mean=mean,
                sd=sd,
                min_minutes=min_minutes,
                max_minutes=cap if cap > 0 else max_minutes,
                out=False,
                play_prob=float(play_probs[i]),
            )
        )
    return out_proj


def _trim_from_bottom(
    means: np.ndarray,
    *,
    caps: np.ndarray,
    out: np.ndarray,
    target: float,
    play_threshold: float,
    fringe_cut: float,
    keep_threshold: float,
    min_rotation: int = 8,
) -> np.ndarray:
    """Zero lowest minutes until the team total is near ``target``.

    Protects the top-5 by mean (typical starters). Cuts fringe first, then any
    non-protected player while above ``min_rotation``, so ghost DNPs do not
    force a proportional shrink of the real rotation.
    """
    values = means.astype(float).copy()
    values[out] = 0.0
    soft_target = target + 2.0
    while float(values.sum()) > soft_target:
        playing = [
            i
            for i in range(len(values))
            if not out[i] and values[i] > play_threshold
        ]
        if len(playing) <= min_rotation:
            break
        ranked = sorted(playing, key=lambda i: -values[i])
        protected = set(ranked[:5])
        # Prefer cutting clear fringe; if still over, cut any non-protected.
        fringe = [
            i
            for i in playing
            if i not in protected and values[i] < fringe_cut
        ]
        candidates = fringe or [i for i in playing if i not in protected]
        if not candidates:
            break
        victim = min(candidates, key=lambda i: (values[i], -i))
        # Stop cutting real rotation pieces unless still far over target.
        if values[victim] >= keep_threshold and float(values.sum()) < target + 25.0:
            break
        values[victim] = 0.0
        caps[victim] = 0.0
    return values


def _scale_expected_minutes(
    means: np.ndarray,
    play_probs: np.ndarray,
    caps: np.ndarray,
    out: np.ndarray,
    target: float,
    *,
    protect_at: float | None,
    protect_mask: np.ndarray | None = None,
) -> None:
    """Scale conditional means so sum(mean * P(plays)) matches ``target``.

    With ``protect_at`` set, a roster that is over the target keeps players
    already at that minute level. The cut comes from the rest of the rotation.
    A short roster still scales everyone up. ``protect_at`` None is the
    proportional scale.
    """
    idxs = [
        i
        for i in range(len(means))
        if not out[i] and means[i] > 0 and caps[i] > 0
    ]
    expected = sum(float(means[i]) * float(play_probs[i]) for i in idxs)
    if expected <= 1e-9:
        return
    factor = target / expected
    if protect_at is None or factor >= 1.0:
        for i in idxs:
            means[i] = min(float(means[i]) * factor, float(caps[i]))
        return
    def _locked(i: int) -> bool:
        if protect_mask is not None and not bool(protect_mask[i]):
            return False
        return float(means[i]) >= float(protect_at)

    locked = [i for i in idxs if _locked(i)]
    flex = [i for i in idxs if not _locked(i)]
    locked_expected = sum(float(means[i]) * float(play_probs[i]) for i in locked)
    flex_expected = sum(float(means[i]) * float(play_probs[i]) for i in flex)
    remain = target - locked_expected
    if remain < 1.0 or flex_expected <= 1e-9:
        for i in idxs:
            means[i] = min(float(means[i]) * factor, float(caps[i]))
        return
    flex_factor = remain / flex_expected
    for i in flex:
        means[i] = min(max(float(means[i]) * flex_factor, 0.0), float(caps[i]))


def _shrink_protecting(
    values: np.ndarray,
    flexible: np.ndarray,
    target: float,
    protect_at: float,
    protect_mask: np.ndarray | None = None,
) -> None:
    """Pull a team draw down to ``target`` without cutting protected players."""
    protected = flexible & (values >= protect_at)
    if protect_mask is not None:
        protected = protected & np.asarray(protect_mask, dtype=bool)
    prot_sum = float(values[protected].sum()) if np.any(protected) else 0.0
    cuttable = flexible & ~protected
    if prot_sum >= target - 1e-6 or not np.any(cuttable):
        total = float(values[flexible].sum())
        if total > 1e-9:
            values[flexible] *= target / total
        return
    flex_sum = float(values[cuttable].sum())
    if flex_sum <= 1e-9:
        return
    values[cuttable] *= (target - prot_sum) / flex_sum


def normalize_team_minute_draws(
    draws: np.ndarray,
    *,
    out_mask: np.ndarray,
    caps: np.ndarray,
    target: float = 240.0,
    min_minutes: float = 0.0,
    protect_at: float | None = None,
    protect_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Normalize per-run minute draws so each column sums to ``target``.

    ``draws`` shape is (n_players, n_runs). Out players stay at 0. Values are
    clipped to each player's cap after scaling.
    """
    if draws.size == 0:
        return draws
    out = np.asarray(out_mask, dtype=bool).reshape(-1)
    cap = np.asarray(caps, dtype=float).reshape(-1)
    result = np.array(draws, dtype=float, copy=True)
    result[out, :] = 0.0
    # Negative noise → 0 before scaling.
    result = np.maximum(result, 0.0)
    n_players, n_runs = result.shape
    for run in range(n_runs):
        col = result[:, run]
        # A sit draw is exact 0. Cap room used to hand that minute line back
        # to the same player, so P(plays) never survived team normalization.
        available = (~out) & (col > 1e-6)
        if not np.any(available):
            continue
        col = _normalize_vector(
            col,
            available=available,
            caps=cap,
            target=target,
            min_minutes=min_minutes,
            protect_at=protect_at,
            protect_mask=protect_mask,
        )
        result[:, run] = col
    return result


def add_overtime_minutes(
    minutes: np.ndarray,
    *,
    home_idx: np.ndarray,
    away_idx: np.ndarray,
    ot_periods: np.ndarray,
    out_mask: np.ndarray,
    caps: np.ndarray,
) -> np.ndarray:
    """Add 25 team-minutes per OT period, split by regulation minute share."""
    if minutes.size == 0 or not np.any(ot_periods > 0):
        return minutes
    result = np.array(minutes, dtype=float, copy=True)
    out = np.asarray(out_mask, dtype=bool)
    cap = np.asarray(caps, dtype=float)
    for pool in (home_idx, away_idx):
        if pool.size == 0:
            continue
        team = result[pool]
        team_out = out[pool]
        team_cap = cap[pool]
        for run in range(result.shape[1]):
            periods = int(ot_periods[run])
            if periods <= 0:
                continue
            bonus = 25.0 * periods
            weights = team[:, run].copy()
            weights[team_out] = 0.0
            total = float(weights.sum())
            if total <= 0:
                active = np.where(~team_out)[0]
                if active.size == 0:
                    continue
                share = np.zeros_like(weights)
                share[active] = 1.0 / active.size
            else:
                share = weights / total
            add = share * bonus
            new_vals = team[:, run] + add
            # Soft cap: allow OT to push slightly above regulation max.
            soft_cap = np.where(team_out, 0.0, np.maximum(team_cap, team_cap + 5.0 * periods))
            team[:, run] = np.minimum(new_vals, soft_cap)
        result[pool] = team
    return result


def _normalize_to_target(
    means: np.ndarray,
    *,
    caps: np.ndarray,
    out: np.ndarray,
    target: float,
    min_minutes: float,
) -> np.ndarray:
    values = means.astype(float).copy()
    values[out] = 0.0
    return _normalize_vector(
        values,
        available=~out,
        caps=caps,
        target=target,
        min_minutes=min_minutes,
    )


def _normalize_vector(
    values: np.ndarray,
    *,
    available: np.ndarray,
    caps: np.ndarray,
    target: float,
    min_minutes: float,
    protect_at: float | None = None,
    protect_mask: np.ndarray | None = None,
) -> np.ndarray:
    """Iteratively scale and clip so available players sum to target.

    Players with ``caps[i] <= 0`` are locked at zero (out / fringe) even if
    marked available. Positive caps are hard per-player maxima.
    """
    out = values.astype(float).copy()
    out[~available] = 0.0
    flexible = available & (np.asarray(caps, dtype=float) > 0)
    out[~flexible] = 0.0
    if not np.any(flexible):
        return out
    # Seed zeros with a tiny epsilon so a blank rotation can still scale.
    if float(out[flexible].sum()) <= 1e-9:
        out[flexible] = 1.0

    for _ in range(12):
        out = np.clip(out, 0.0, None)
        out[~flexible] = 0.0
        for i in np.where(flexible)[0]:
            cap = float(caps[i])
            out[i] = min(out[i], cap)
            if out[i] > 0 and min_minutes > 0:
                out[i] = max(out[i], min_minutes)

        total = float(out[flexible].sum())
        if total <= 1e-9:
            out[flexible] = target / float(np.sum(flexible))
            total = float(out[flexible].sum())

        if abs(total - target) < 1e-4:
            break

        if total > target:
            if protect_at is None:
                out[flexible] *= target / total
            else:
                _shrink_protecting(out, flexible, target, protect_at, protect_mask)
        else:
            deficit = target - total
            room = np.zeros_like(out)
            for i in np.where(flexible)[0]:
                room[i] = max(0.0, float(caps[i]) - out[i])
            room_sum = float(room.sum())
            if room_sum <= 1e-9:
                out[flexible] *= target / max(total, 1e-9)
            else:
                out += room * (deficit / room_sum)

    total = float(out[flexible].sum())
    if total > 1e-9 and abs(total - target) > 1e-3:
        if protect_at is not None and total > target:
            _shrink_protecting(out, flexible, target, protect_at, protect_mask)
        else:
            scaled = out.copy()
            scaled[flexible] *= target / total
            ok = True
            for i in np.where(flexible)[0]:
                if scaled[i] > float(caps[i]) + 1e-6:
                    ok = False
                    break
            if ok:
                out = scaled
    out[~flexible] = 0.0
    return out
