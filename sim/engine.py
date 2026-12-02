"""Possession-by-possession game simulation, vectorized across runs.

Raw per-run draws stay in memory only long enough to build summaries. Callers
in outputs/ reduce the arrays and discard them. Optionally record a single
run's possession log (``trace_run``) for the typical-game narrative.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from nba_sim.schema import ZONES
from projections.build import GameProjection, PlayerProjection
from projections.lineup_defense import lineup_adjustments
from projections.minutes import add_overtime_minutes, normalize_team_minute_draws
from sim.possession_log import (
    OUTCOME_BONUS_FT,
    OUTCOME_DREB,
    OUTCOME_FOUL_FT,
    OUTCOME_INT_FOUL,
    OUTCOME_MAKE_2,
    OUTCOME_MAKE_3,
    OUTCOME_NAMES,
    OUTCOME_OREB,
    OUTCOME_STEAL,
    OUTCOME_TOV,
    PERIOD_SECONDS,
    REGULATION_SECONDS,
    PossessionEvent,
    PossessionLog,
)

_ZONE_POINTS = np.array([2.0, 2.0, 2.0, 3.0, 3.0, 3.0])


@dataclass
class GameSimResult:
    game_id: str
    runs: int
    seed: int
    player_ids: np.ndarray
    player_names: list[str]
    team_abbrs: list[str]
    home_away: list[str]
    pts: np.ndarray
    reb: np.ndarray
    ast: np.ndarray
    fg3m: np.ndarray
    stl: np.ndarray
    blk: np.ndarray
    tov: np.ndarray
    minutes: np.ndarray
    home_pts: np.ndarray
    away_pts: np.ndarray
    overtime: np.ndarray
    # Mean projected/simulated possession endings per team (pace).
    home_possessions: float
    away_possessions: float
    # Seconds remaining at end of regulation (0 if regulation finished).
    clock_remaining: np.ndarray | None = None
    # Points scored in each regulation period: shape (n_runs, 4).
    home_period_pts: np.ndarray | None = None
    away_period_pts: np.ndarray | None = None
    # Player points, rebounds, and assists in Q3–Q4 only. Shape (players, runs).
    # Filled when simulate_game is called with split_half=True.
    second_pts: np.ndarray | None = None
    second_reb: np.ndarray | None = None
    second_ast: np.ndarray | None = None
    # On-court possessions in the simulated second half and in Q4.
    # Shape (players, runs) and (runs,). Filled only for a resumed game.
    second_floor_poss: np.ndarray | None = None
    second_floor_n: np.ndarray | None = None
    q4_floor_poss: np.ndarray | None = None
    q4_floor_n: np.ndarray | None = None
    # Optional single-run possession narrative (typical-game hook).
    possession_log: PossessionLog | None = None
    # Field-goal attempts and free-throw attempts. Same shape as pts.
    fga: np.ndarray | None = None
    fta: np.ndarray | None = None
    # Mean on-court shot share and the other four players' usage mass.
    # Filled only when record_oncourt_share is set. Shape (players, runs).
    oncourt_share: np.ndarray | None = None
    mate_usage: np.ndarray | None = None


def simulate_game(
    projection: GameProjection,
    *,
    runs: int | None = None,
    seed: int | None = None,
    config: dict | None = None,
    trace_run: int | None = None,
    split_half: bool = False,
    resume: object | None = None,
    usage_scale: np.ndarray | None = None,
    ft_scale: np.ndarray | None = None,
    tov_scale: np.ndarray | None = None,
    reb_scale: np.ndarray | None = None,
    ast_scale: np.ndarray | None = None,
    blk_scale: np.ndarray | None = None,
    stl_scale: np.ndarray | None = None,
) -> GameSimResult:
    """Simulate one game. Default runs/seed come from config.yaml when omitted.

    ``trace_run`` (0-based) records a compact possession log for that single run
    only. Re-run with the same seed and ``trace_run`` after picking the typical
    sim index so the log matches the Monte Carlo cloud.

    ``resume`` is a ``ResumeState``. When it is omitted the game starts at tip
    and this path is unchanged. When it is set, only the remaining regulation
    is played from that score, clock, and box.
    """
    cfg = config or {}
    sim_cfg = cfg.get("simulation", {})
    n_runs = int(runs if runs is not None else sim_cfg.get("runs", 10000))
    if n_runs <= 0:
        raise ValueError("runs must be positive")
    if trace_run is not None and not (0 <= int(trace_run) < n_runs):
        raise ValueError(f"trace_run must be in [0, {n_runs})")
    base_seed = seed if seed is not None else sim_cfg.get("seed")
    if base_seed is None:
        base_seed = int(np.random.SeedSequence().entropy) % (2**31 - 1)
    # Fit usage shares on a side stream. The main sim keeps base_seed, so a
    # scale of 1 reproduces the uncalibrated draw.
    if (
        usage_scale is None
        and bool(sim_cfg.get("calibrate_shot_shares"))
        and resume is None
    ):
        (
            usage_scale,
            ft_scale,
            tov_scale,
            reb_scale,
            ast_scale,
            blk_scale,
            stl_scale,
        ) = _calibrate_shot_shares(projection, cfg, int(base_seed))
    rng = np.random.default_rng(int(base_seed))
    trace_i = int(trace_run) if trace_run is not None else None

    players = list(projection.players)
    n_players = len(players)
    if n_players == 0:
        raise ValueError(f"no players to simulate for {projection.game_id}")

    minutes = np.zeros((n_players, n_runs), dtype=float)
    freeze_minutes = bool(sim_cfg.get("freeze_minutes_sd"))
    freeze_play = bool(sim_cfg.get("freeze_play_prob"))
    for index, player in enumerate(players):
        if freeze_minutes or freeze_play:
            minutes[index] = _minutes_draw(
                rng, player, n_runs, freeze_sd=freeze_minutes, freeze_play=freeze_play
            )
        else:
            minutes[index] = player.minutes.sample(rng, n_runs)

    home_idx = np.array([i for i, p in enumerate(players) if p.home_away == "H"], dtype=np.int32)
    away_idx = np.array([i for i, p in enumerate(players) if p.home_away == "A"], dtype=np.int32)
    if home_idx.size == 0 or away_idx.size == 0:
        raise ValueError("both home and away players are required")

    minutes_cfg = cfg.get("minutes", {})
    team_target = float(minutes_cfg.get("team_minutes_target", 240.0))
    min_minutes = float(minutes_cfg.get("min_minutes", 0.0))
    # Always enforce exactly team_target per team in regulation. Soft/gap_close
    # paths let early-season naive means drift to ~259 and mid-season to ~225;
    # OT (+25/period) is applied later via add_overtime_minutes.
    out_mask = np.array([p.minutes.out for p in players], dtype=bool)
    caps = np.array(
        [0.0 if p.minutes.out else float(p.minutes.max_minutes) for p in players],
        dtype=float,
    )
    if resume is None:
        protect_at = None
        protect_mask = None
        if bool(minutes_cfg.get("protect_star_minutes")):
            # Only high-usage scorers. Locking every 34-minute player kept
            # rim protectors on the floor and blew the starter block share.
            star_usage = float(sim_cfg.get("star_usage_min", 0.24))
            star_floor = float(minutes_cfg.get("star_minute_floor", 34.0))
            blk_max = float(minutes_cfg.get("star_protect_blk_max", 0.02))
            protect_at = star_floor - 2.0
            protect_mask = np.array(
                [
                    float(p.rates.usage) >= star_usage
                    and float(p.rates.blk_rate) < blk_max
                    and float(p.minutes.mean) >= star_floor
                    for p in players
                ],
                dtype=bool,
            )
        for pool in (home_idx, away_idx):
            pool_mask = None if protect_mask is None else protect_mask[pool]
            minutes[pool] = normalize_team_minute_draws(
                minutes[pool],
                out_mask=out_mask[pool],
                caps=caps[pool],
                target=team_target,
                min_minutes=min_minutes,
                protect_at=protect_at,
                protect_mask=pool_mask,
            )
    else:
        from sim.resume import apply_resume_minutes

        apply_resume_minutes(
            minutes,
            players,
            resume,
            home_idx,
            away_idx,
            team_target=team_target,
            min_minutes=min_minutes,
        )

    packed = _pack_rates(players)
    if usage_scale is not None:
        packed["usage_scale"] = np.asarray(usage_scale, dtype=float)
    if ft_scale is not None:
        packed["ft_rate"] = packed["ft_rate"] * np.asarray(ft_scale, dtype=float)
    if tov_scale is not None:
        packed["tov_rate"] = packed["tov_rate"] * np.asarray(tov_scale, dtype=float)
    # Counting-stat scales change who is credited. Team rebound leak, assist
    # probability, and block probability stay on the unscaled rates.
    if reb_scale is not None:
        packed["reb_scale"] = np.asarray(reb_scale, dtype=float)
    if ast_scale is not None:
        packed["ast_scale"] = np.asarray(ast_scale, dtype=float)
    if blk_scale is not None:
        packed["blk_scale"] = np.asarray(blk_scale, dtype=float)
    if stl_scale is not None:
        packed["stl_scale"] = np.asarray(stl_scale, dtype=float)
    if bool(sim_cfg.get("anchor_star_usage")):
        packed["anchor_star_usage"] = True
        packed["star_usage_min"] = float(sim_cfg.get("star_usage_min", 0.24))
    oncourt_share = None
    mate_usage = None
    if bool(sim_cfg.get("record_oncourt_share")):
        packed["share_sum"] = np.zeros((n_players, n_runs), dtype=np.float64)
        packed["share_n"] = np.zeros((n_players, n_runs), dtype=np.float64)
        packed["mate_sum"] = np.zeros((n_players, n_runs), dtype=np.float64)
    if resume is not None:
        from sim.resume import apply_resume_rates

        apply_resume_rates(packed, players, resume)
    packed["assist_matrix"] = _assist_matrix(
        players, getattr(projection, "assist_network", None) or {}
    )
    packed["def_fg_factor"] = _defender_factor_array(
        players, getattr(projection, "defender_fg_factor", None) or {}
    )
    packed["def_fg3_factor"] = _defender_factor_array(
        players, getattr(projection, "defender_fg3_factor", None) or {}
    )
    packed["position_code"] = _position_codes(players)
    guard_share = _guard_share_array(players)
    if np.any(np.isfinite(guard_share)):
        packed["guard_share"] = guard_share
    packed["defender_impact_weight"] = float(
        (cfg.get("context") or {}).get("defender_impact_weight", 0.55)
    )
    packed["fg_make_scale"] = _star_fg_make_scale(players, sim_cfg)
    if bool((cfg.get("context") or {}).get("help_defense_enabled", False)):
        packed["help_fg_mean"] = _side_factor_mean(players, packed["def_fg_factor"])
        packed["help_fg3_mean"] = _side_factor_mean(players, packed["def_fg3_factor"])
        packed["help_defense_weight"] = float(
            (cfg.get("context") or {}).get("help_defense_weight", 0.35)
        )
    _pack_lineup_defense(packed, players, projection, cfg)
    if bool((cfg.get("context") or {}).get("matchup_shares_enabled", False)):
        share_rows, off_bucket = _matchup_share_arrays(players)
        if np.any(np.isfinite(share_rows)):
            packed["matchup_share"] = share_rows
            packed["off_bucket"] = off_bucket
    # Period × margin-bucket lineup grid (stint substitution model).
    # close games shorten rotations late; blowouts put the bench on the floor.
    # Both minute models draw the five proportional to the minute line.
    # The engine path still multiplies by period and co-appearance weights.
    # Additive lineup noise was leaving rotation players off the floor, so
    # their box minutes did not produce points or rebounds.
    minutes_cfg = cfg.get("minutes", {})
    close_thr = float(minutes_cfg.get("close_margin_threshold", 6.0))
    blowout_thr = float(minutes_cfg.get("blowout_margin_threshold", 15.0))
    if bool(sim_cfg.get("freeze_blowout")):
        blowout_thr = 1.0e9
    expected_margin = float(getattr(projection, "expected_abs_margin", 8.0) or 8.0)
    rotation = getattr(projection, "rotation", None)
    minutes_model = str(
        (cfg.get("features") or {}).get("minutes_model", "engine")
    ).lower()
    flat_lineups = minutes_model in {"naive_last10", "naive"}
    lineup_model = str(sim_cfg.get("lineup_model", "gumbel")).lower()
    budget_noise = None
    substints = 1
    if lineup_model == "budget":
        budget_noise = float(sim_cfg.get("lineup_budget_noise", 0.40))
        substints = int(sim_cfg.get("lineup_substints", 4))
    home_grid = _lineups_state_grid(
        rng,
        home_idx,
        minutes,
        players,
        rotation=None if flat_lineups else rotation,
        flat=flat_lineups,
        substints=substints,
        budget_noise=budget_noise,
        temperature=float(sim_cfg.get("lineup_temperature", 1.35)),
        star_lineup_scale=float(sim_cfg.get("star_lineup_scale", 1.0)),
        star_usage_min=float(sim_cfg.get("star_usage_min", 0.24)),
        anchor_stars=bool(sim_cfg.get("anchor_star_usage")),
        seat_stars=bool(sim_cfg.get("seat_star_minutes")),
        star_blk_max=float((cfg.get("minutes") or {}).get("star_protect_blk_max", 0.02)),
        lineup_presence=bool(sim_cfg.get("lineup_presence")),
        starter_floor=float(minutes_cfg.get("starter_floor", 24.0)),
        foul_ratio=float(sim_cfg.get("lineup_presence_foul_ratio", 0.72)),
        blowout_weight=float(sim_cfg.get("lineup_presence_blowout_weight", 0.10)),
    )
    away_grid = _lineups_state_grid(
        rng,
        away_idx,
        minutes,
        players,
        rotation=None if flat_lineups else rotation,
        flat=flat_lineups,
        substints=substints,
        budget_noise=budget_noise,
        temperature=float(sim_cfg.get("lineup_temperature", 1.35)),
        star_lineup_scale=float(sim_cfg.get("star_lineup_scale", 1.0)),
        star_usage_min=float(sim_cfg.get("star_usage_min", 0.24)),
        anchor_stars=bool(sim_cfg.get("anchor_star_usage")),
        seat_stars=bool(sim_cfg.get("seat_star_minutes")),
        star_blk_max=float((cfg.get("minutes") or {}).get("star_protect_blk_max", 0.02)),
        lineup_presence=bool(sim_cfg.get("lineup_presence")),
        starter_floor=float(minutes_cfg.get("starter_floor", 24.0)),
        foul_ratio=float(sim_cfg.get("lineup_presence_foul_ratio", 0.72)),
        blowout_weight=float(sim_cfg.get("lineup_presence_blowout_weight", 0.10)),
    )
    if resume is not None:
        from sim.resume import pin_on_court

        pin_on_court(home_grid, home_idx, resume.home.on_court, players, resume.period_index, rng)
        pin_on_court(away_grid, away_idx, resume.away.on_court, players, resume.period_index, rng)

    sim_cfg = cfg.get("simulation", {})
    packed["assist_p_scale"] = float(sim_cfg.get("assist_p_scale", 1.0))
    # Live misses with no player credit (team rebound). Keeps possession flip.
    packed["team_reb_rate"] = float(np.clip(sim_cfg.get("team_reb_rate", 0.073), 0.0, 0.20))
    packed["reb_share_power"] = float(np.clip(sim_cfg.get("reb_share_power", 1.0), 0.5, 3.0))
    # Fraction of who-gets-steal weight from raw stl_rate (rest = on-court mean).
    packed["stl_credit_raw_weight"] = float(
        np.clip(sim_cfg.get("stl_credit_raw_weight", 1.0), 0.0, 1.0)
    )
    packed["blk_credit_raw_weight"] = 0.35
    pace_sd = float(sim_cfg.get("pace_sd", 5.5))
    team_hot_sd = float(sim_cfg.get("team_hot_sd", 0.05))
    home_poss = np.clip(
        rng.normal(projection.home_possessions, pace_sd, size=n_runs), 80.0, 130.0
    )
    away_poss = np.clip(
        rng.normal(projection.away_possessions, pace_sd, size=n_runs), 80.0, 130.0
    )
    # Team-level hot/cold (small) + per-player tonight effects.
    # High-usage players get a tighter draw than the bench. One pooled SD
    # made stars' left tail too fat once floor time was noisy; the bench
    # still needs the wider draw because a handful of shots is already thin.
    home_hot = np.clip(rng.normal(1.0, team_hot_sd, size=n_runs), 0.88, 1.12)
    away_hot = np.clip(rng.normal(1.0, team_hot_sd, size=n_runs), 0.88, 1.12)
    player_hot, player_usage = _group_dispersion(
        rng, packed["usage"], n_runs, sim_cfg
    )
    # Pace targets possession *endings* (NBA pace). OREB continuations must not
    # consume the budget — only dead balls, makes, FT trips, and DREBs count.
    base_target = np.clip(np.round(home_poss + away_poss).astype(int), 160, 260)
    target_endings = base_target.copy()
    late_pace_adjust = bool(sim_cfg.get("late_pace_adjust", True))
    game_state = getattr(projection, "game_state", None)
    if game_state is None:
        from projections.game_state import default_game_state_model

        game_state = default_game_state_model(cfg)
    foul_prob = float(
        sim_cfg.get("intentional_foul_prob", game_state.intentional_foul_prob)
    )
    if resume is not None:
        from sim.resume import resume_foul_prob

        foul_prob = resume_foul_prob(foul_prob, resume)
    pace_adjusted = np.zeros(n_runs, dtype=bool)

    pts = np.zeros((n_players, n_runs), dtype=float)
    reb = np.zeros((n_players, n_runs), dtype=float)
    ast = np.zeros((n_players, n_runs), dtype=float)
    half_pts = np.zeros_like(pts) if split_half else None
    half_reb = np.zeros_like(reb) if split_half else None
    half_ast = np.zeros_like(ast) if split_half else None
    half_taken = np.zeros(n_runs, dtype=bool) if split_half else None
    fg3m = np.zeros((n_players, n_runs), dtype=float)
    stl = np.zeros((n_players, n_runs), dtype=float)
    blk = np.zeros((n_players, n_runs), dtype=float)
    tov = np.zeros((n_players, n_runs), dtype=float)
    fga = np.zeros((n_players, n_runs), dtype=np.float32)
    fta_att = np.zeros((n_players, n_runs), dtype=np.float32)
    packed["fga_count"] = fga
    packed["fta_count"] = fta_att
    home_pts = np.zeros(n_runs, dtype=float)
    away_pts = np.zeros(n_runs, dtype=float)
    # Game clock (seconds remaining in regulation). Advances with possession
    # endings so period boundaries match 12-minute quarters. Deterministic from
    # pace progress — no extra RNG — so box-score distributions stay stable.
    clock_remaining = np.full(n_runs, REGULATION_SECONDS, dtype=float)
    home_period_pts = np.zeros((n_runs, 4), dtype=float)
    away_period_pts = np.zeros((n_runs, 4), dtype=float)
    last_period_idx = np.zeros(n_runs, dtype=np.int32)
    period_home_start = np.zeros(n_runs, dtype=float)
    period_away_start = np.zeros(n_runs, dtype=float)
    possession_events: list[PossessionEvent] = []
    player_id_arr = np.array([p.player_id for p in players], dtype=np.int32)
    second_floor_poss = second_floor_n = q4_floor_poss = q4_floor_n = None
    if resume is not None:
        second_floor_poss = np.zeros((n_players, n_runs), dtype=np.int16)
        second_floor_n = np.zeros(n_runs, dtype=np.int16)
        q4_floor_poss = np.zeros((n_players, n_runs), dtype=np.int16)
        q4_floor_n = np.zeros(n_runs, dtype=np.int16)

    offense_home = rng.random(n_runs) < 0.5
    endings = np.zeros(n_runs, dtype=np.int32)
    if resume is not None:
        from sim.resume import seed_resume_score

        (
            endings,
            last_period_idx,
            period_home_start,
            period_away_start,
            offense_mask,
        ) = seed_resume_score(
            pts=pts,
            reb=reb,
            ast=ast,
            home_pts=home_pts,
            away_pts=away_pts,
            players=players,
            resume=resume,
            base_target=base_target,
        )
        if offense_mask is not None:
            offense_home = offense_mask
    # Allow extra iterations for OREB retries (typical OREB rate ~25% of misses).
    max_iters = int(base_target.max() * 1.55) + 20
    run_ids = np.arange(n_runs)
    for _ in range(max_iters):
        active = endings < target_endings
        if not np.any(active):
            break
        progress = endings.astype(float) / np.maximum(1.0, base_target.astype(float))
        clock_remaining = REGULATION_SECONDS * (1.0 - np.clip(progress, 0.0, 1.0))
        period_idx, bucket_idx = _period_bucket_indexes(
            clock_remaining,
            home_pts,
            away_pts,
            progress=progress,
            expected_margin=expected_margin,
            close_thr=close_thr,
            blowout_thr=blowout_thr,
        )
        if half_taken is not None and half_pts is not None and half_reb is not None and half_ast is not None:
            cross = ~half_taken & (period_idx >= 2)
            if np.any(cross):
                half_pts[:, cross] = pts[:, cross]
                half_reb[:, cross] = reb[:, cross]
                half_ast[:, cross] = ast[:, cross]
                half_taken |= cross
        # Snapshot points when a run rolls into a new quarter.
        rolled = active & (period_idx > last_period_idx)
        if np.any(rolled):
            for p in range(4):
                just_left = rolled & (last_period_idx == p)
                if not np.any(just_left):
                    continue
                home_period_pts[just_left, p] = (
                    home_pts[just_left] - period_home_start[just_left]
                )
                away_period_pts[just_left, p] = (
                    away_pts[just_left] - period_away_start[just_left]
                )
            period_home_start = np.where(rolled, home_pts, period_home_start)
            period_away_start = np.where(rolled, away_pts, period_away_start)
            last_period_idx = np.where(rolled, period_idx, last_period_idx)
        # Once past ~70% of regulation, scale remaining endings by game state
        # (trail haste / lead slowdown / garbage time). Applied once per run.
        if late_pace_adjust:
            due = active & ~pace_adjusted & (progress >= 0.70)
            if np.any(due):
                factors = game_state.blend_factor_array(
                    period_idx,
                    np.abs(home_pts - away_pts),
                    close_thr=close_thr,
                    blowout_thr=blowout_thr,
                )
                remaining = np.maximum(0, target_endings - endings)
                target_endings = np.where(
                    due,
                    endings
                    + np.clip(np.round(remaining * factors), 8, 80).astype(np.int32),
                    target_endings,
                )
                target_endings = np.clip(target_endings, 160, 280)
                pace_adjusted |= due
        home_lineups = _take_lineups(home_grid, run_ids, period_idx, bucket_idx, clock_remaining)
        away_lineups = _take_lineups(away_grid, run_ids, period_idx, bucket_idx, clock_remaining)
        if second_floor_poss is not None:
            second = active & (period_idx >= 2)
            fourth = active & (period_idx >= 3)
            _tally_floor(second_floor_poss, second_floor_n, home_lineups, away_lineups, second)
            _tally_floor(q4_floor_poss, q4_floor_n, home_lineups, away_lineups, fourth)
        # Intentional fouls only matter in late Q4; skip the branch earlier.
        foul_p = foul_prob if float(progress.max()) >= 0.85 else 0.0
        want_trace = trace_i is not None and bool(active[trace_i])
        offense_before = offense_home.copy() if want_trace else None
        home_delta, away_delta, offense_home, ended, trace = _vector_possession(
            rng,
            packed,
            home_lineups,
            away_lineups,
            offense_home,
            active,
            pts,
            reb,
            ast,
            fg3m,
            stl,
            blk,
            tov,
            home_hot=home_hot,
            away_hot=away_hot,
            player_hot=player_hot,
            player_usage=player_usage,
            home_pts=home_pts if foul_p > 0 else None,
            away_pts=away_pts if foul_p > 0 else None,
            period_idx=period_idx if foul_p > 0 else None,
            progress=progress if foul_p > 0 else None,
            close_thr=close_thr,
            intentional_foul_prob=foul_p,
            fill_trace=want_trace,
        )
        if (
            want_trace
            and trace is not None
            and trace_i is not None
            and offense_before is not None
        ):
            event = _event_from_trace(
                trace,
                trace_i,
                period=int(period_idx[trace_i]) + 1,
                clock_remaining=float(clock_remaining[trace_i]),
                offense_home=bool(offense_before[trace_i]),
                home_abbr=projection.home_abbr,
                away_abbr=projection.away_abbr,
                player_ids=player_id_arr,
                player_names=[p.player_name for p in players],
                home_lineup=home_lineups[trace_i],
                away_lineup=away_lineups[trace_i],
                home_pts=int(round(float(home_pts[trace_i] + home_delta[trace_i]))),
                away_pts=int(round(float(away_pts[trace_i] + away_delta[trace_i]))),
            )
            if event is not None:
                possession_events.append(event)
        home_pts += home_delta
        away_pts += away_delta
        endings += ended.astype(np.int32)

    # Close out the final regulation period scores for runs that finished.
    for p in range(4):
        in_period = last_period_idx == p
        if not np.any(in_period):
            continue
        home_period_pts[in_period, p] = home_pts[in_period] - period_home_start[in_period]
        away_period_pts[in_period, p] = away_pts[in_period] - period_away_start[in_period]
    clock_remaining = np.maximum(0.0, clock_remaining)

    second_pts = second_reb = second_ast = None
    if half_taken is not None and half_pts is not None and half_reb is not None and half_ast is not None:
        missed = ~half_taken
        if np.any(missed):
            half_pts[:, missed] = pts[:, missed]
            half_reb[:, missed] = reb[:, missed]
            half_ast[:, missed] = ast[:, missed]
        second_pts = pts - half_pts
        second_reb = reb - half_reb
        second_ast = ast - half_ast

    # Overtime is decided from the possession scores. The environment shift
    # below only moves the published total, after this loop.
    overtime = np.zeros(n_runs, dtype=bool)
    ot_periods = np.zeros(n_runs, dtype=np.int32)
    tied = home_pts == away_pts
    ot_period = 0
    while np.any(tied) and ot_period < 5:
        overtime |= tied
        ot_period += 1
        ot_periods = np.where(tied, ot_period, ot_periods)
        ot_endings = np.zeros(n_runs, dtype=np.int32)
        ot_target = np.where(tied, 16, 0)
        # OT uses the opening Q4 close lineup, while stars still have minutes left.
        if home_grid.ndim == 4:
            home_lineups = home_grid[run_ids, 3, 0]
            away_lineups = away_grid[run_ids, 3, 0]
        else:
            home_lineups = home_grid[run_ids, 3, 0, 0]
            away_lineups = away_grid[run_ids, 3, 0, 0]
        for _ in range(28):
            still = ot_endings < ot_target
            if not np.any(still):
                break
            want_trace = trace_i is not None and bool(still[trace_i])
            offense_before = offense_home.copy() if want_trace else None
            home_delta, away_delta, offense_home, ended, trace = _vector_possession(
                rng,
                packed,
                home_lineups,
                away_lineups,
                offense_home,
                still,
                pts,
                reb,
                ast,
                fg3m,
                stl,
                blk,
                tov,
                home_hot=home_hot,
                away_hot=away_hot,
                player_hot=player_hot,
                player_usage=player_usage,
                fill_trace=want_trace,
            )
            if (
                want_trace
                and trace is not None
                and trace_i is not None
                and offense_before is not None
            ):
                ot_progress = ot_endings.astype(float) / np.maximum(
                    1.0, ot_target.astype(float)
                )
                event = _event_from_trace(
                    trace,
                    trace_i,
                    period=4 + ot_period,
                    clock_remaining=float(
                        300.0 * (1.0 - float(ot_progress[trace_i]))
                    ),
                    offense_home=bool(offense_before[trace_i]),
                    home_abbr=projection.home_abbr,
                    away_abbr=projection.away_abbr,
                    player_ids=player_id_arr,
                    player_names=[p.player_name for p in players],
                    home_lineup=home_lineups[trace_i],
                    away_lineup=away_lineups[trace_i],
                    home_pts=int(round(float(home_pts[trace_i] + home_delta[trace_i]))),
                    away_pts=int(round(float(away_pts[trace_i] + away_delta[trace_i]))),
                )
                if event is not None:
                    possession_events.append(event)
            home_pts += home_delta
            away_pts += away_delta
            ot_endings += ended.astype(np.int32)
            tied = home_pts == away_pts
            ot_target = np.where(tied, ot_target, ot_endings)

    # OT adds 25 team-minutes per period, split by regulation share.
    minutes = add_overtime_minutes(
        minutes,
        home_idx=home_idx,
        away_idx=away_idx,
        ot_periods=ot_periods,
        out_mask=out_mask,
        caps=caps,
    )

    if packed.get("share_n") is not None:
        denom = np.maximum(packed["share_n"], 1.0)
        oncourt_share = packed["share_sum"] / denom
        mate_usage = packed["mate_sum"] / denom
        oncourt_share = np.where(packed["share_n"] > 0, oncourt_share, np.nan)
        mate_usage = np.where(packed["share_n"] > 0, mate_usage, np.nan)

    possession_log = None
    if trace_i is not None:
        possession_log = PossessionLog(
            game_id=projection.game_id,
            run_index=trace_i,
            home_abbr=projection.home_abbr,
            away_abbr=projection.away_abbr,
            events=possession_events,
            home_period_pts=[
                int(round(float(home_period_pts[trace_i, p]))) for p in range(4)
            ],
            away_period_pts=[
                int(round(float(away_period_pts[trace_i, p]))) for p in range(4)
            ],
            final_home_pts=int(round(float(home_pts[trace_i]))),
            final_away_pts=int(round(float(away_pts[trace_i]))),
        )

    target_total = getattr(projection, "target_total", None)
    use_environment = bool((cfg.get("context") or {}).get("environment_total_enabled", True))
    if resume is None and target_total is not None and use_environment:
        from projections.environment import recenter_scores

        recenter_scores(
            home_pts,
            away_pts,
            pts,
            [p.home_away for p in players],
            float(target_total),
            home_period_pts,
            away_period_pts,
        )
    target_margin = getattr(projection, "target_margin", None)
    use_margin = bool((cfg.get("context") or {}).get("margin_net_enabled", True))
    if resume is None and target_margin is not None and use_margin:
        from projections.environment import recenter_margin

        recenter_margin(
            home_pts,
            away_pts,
            pts,
            [p.home_away for p in players],
            float(target_margin),
            home_period_pts,
            away_period_pts,
        )

    return GameSimResult(
        game_id=projection.game_id,
        runs=n_runs,
        seed=int(base_seed),
        player_ids=np.array([p.player_id for p in players], dtype=np.int32),
        player_names=[p.player_name for p in players],
        team_abbrs=[p.team_abbr for p in players],
        home_away=[p.home_away for p in players],
        pts=pts,
        reb=reb,
        ast=ast,
        fg3m=fg3m,
        stl=stl,
        blk=blk,
        tov=tov,
        minutes=minutes,
        fga=fga,
        fta=fta_att,
        home_pts=home_pts,
        away_pts=away_pts,
        overtime=overtime,
        home_possessions=float(np.mean(home_poss)),
        away_possessions=float(np.mean(away_poss)),
        clock_remaining=clock_remaining,
        home_period_pts=home_period_pts,
        away_period_pts=away_period_pts,
        second_pts=second_pts,
        second_reb=second_reb,
        second_ast=second_ast,
        oncourt_share=oncourt_share,
        mate_usage=mate_usage,
        second_floor_poss=second_floor_poss,
        second_floor_n=second_floor_n,
        q4_floor_poss=q4_floor_poss,
        q4_floor_n=q4_floor_n,
        possession_log=possession_log,
    )


def _tally_floor(count, chances, home_lineups, away_lineups, mask) -> None:
    """Add one on-court possession for each player in the two lineups."""
    if count is None or not np.any(mask):
        return
    chances[mask] += 1
    runs = np.flatnonzero(mask)
    for lineups in (home_lineups, away_lineups):
        chosen = lineups[mask]
        for slot in range(chosen.shape[1]):
            np.add.at(count, (chosen[:, slot], runs), 1)


def _usage_weights(
    packed: dict[str, np.ndarray],
    off_lineups: np.ndarray,
    player_usage: np.ndarray | None,
    n_runs: int,
) -> np.ndarray:
    """On-court usage weights, optionally scaled by per-player tonight draws."""
    usage_w = packed["usage"][off_lineups].copy()
    if player_usage is not None:
        run_ids = np.arange(n_runs)[:, None]
        usage_w *= player_usage[off_lineups, run_ids]
    scale = packed.get("usage_scale")
    if scale is not None:
        usage_w *= np.asarray(scale, dtype=float)[off_lineups]
    usage_w = np.clip(usage_w, 1e-6, None)
    if packed.get("anchor_star_usage"):
        usage_w = _anchor_star_usage(usage_w, off_lineups, packed)
    if packed.get("share_sum") is not None:
        _record_oncourt_share(packed, off_lineups, usage_w)
    return usage_w


def _anchor_star_usage(
    usage_w: np.ndarray,
    off_lineups: np.ndarray,
    packed: dict[str, np.ndarray],
) -> np.ndarray:
    """Give a high-usage player his own usage as his shot share.

    The five-man weights otherwise divide him by the sum of the group, so
    the same usage is a smaller share next to other creators than next to
    the bench. Teammates split whatever share he does not take.
    """
    star_min = float(packed.get("star_usage_min", 0.24))
    raw = packed["usage"][off_lineups]
    scale = packed.get("usage_scale")
    scaled = raw if scale is None else raw * np.asarray(scale, dtype=float)[off_lineups]
    is_star = raw >= star_min
    if not np.any(is_star):
        return usage_w
    draw = np.ones_like(usage_w)
    safe = scaled > 1e-6
    draw = np.where(safe, usage_w / np.maximum(scaled, 1e-6), 1.0)
    # The shot-share scale is how calibration moves attempts. The anchor
    # itself is the box usage, so a teammate draw cannot shrink it.
    target = np.where(is_star, np.clip(raw * draw, 0.0, 0.75), 0.0)
    star_sum = target.sum(axis=1, keepdims=True)
    target = target * np.where(star_sum > 0.90, 0.90 / np.maximum(star_sum, 1e-6), 1.0)
    rest = np.clip(1.0 - target.sum(axis=1, keepdims=True), 0.0, None)
    others = np.where(~is_star, usage_w, 0.0)
    other_sum = others.sum(axis=1, keepdims=True)
    no_other = other_sum[:, 0] <= 1e-8
    others = np.where(other_sum > 1e-8, others / np.maximum(other_sum, 1e-8) * rest, 0.0)
    anchored = np.where(is_star, np.maximum(target, 1e-6), np.maximum(others, 1e-6))
    if np.any(no_other):
        anchored[no_other] = usage_w[no_other]
    return anchored


def _record_oncourt_share(
    packed: dict[str, np.ndarray],
    off_lineups: np.ndarray,
    usage_w: np.ndarray,
) -> None:
    """Mean shot share and the other four players' usage, per run. No RNG."""
    total = usage_w.sum(axis=1, keepdims=True)
    shares = usage_w / np.maximum(total, 1e-8)
    runs = np.arange(off_lineups.shape[0])
    mate_mass = total[:, 0]
    for slot in range(usage_w.shape[1]):
        players = off_lineups[:, slot]
        np.add.at(packed["share_sum"], (players, runs), shares[:, slot])
        np.add.at(packed["share_n"], (players, runs), 1.0)
        np.add.at(packed["mate_sum"], (players, runs), mate_mass - usage_w[:, slot])


def _credit_attempts(packed: dict, key: str, users: np.ndarray, mask: np.ndarray, amount) -> None:
    """Add shot or free-throw attempts. No random draw, so the sim cloud stays put."""
    store = packed.get(key)
    if store is None or not np.any(mask):
        return
    idx = np.flatnonzero(mask)
    add = amount if np.isscalar(amount) else np.asarray(amount, dtype=float)[mask]
    np.add.at(store, (users[mask], idx), add)


def _target_attempts_per_minute(player, pace_per_min: float) -> tuple[float, float, float]:
    """Box FGA, FTA, and TOV per minute from the games behind his rate line.

    ``pace_per_min`` is unused. An older target rebuilt attempts from usage ×
    pace and subtracted free throws and an inflated turnover, which sat below
    the player's real field-goal rate and made the calibrator add shots.
    """
    del pace_per_min
    rates = player.rates
    return (
        max(float(getattr(rates, "fga_per_min", 0.0)), 0.0),
        max(float(getattr(rates, "fta_per_min", 0.0)), 0.0),
        max(float(getattr(rates, "tov_per_min", 0.0)), 0.0),
    )


def _target_counting_per_minute(player) -> tuple[float, float, float, float]:
    """Box rebounds, assists, blocks, and steals per minute. Zero when empty."""
    rates = player.rates
    return (
        max(float(getattr(rates, "reb_per_min", 0.0)), 0.0),
        max(float(getattr(rates, "ast_per_min", 0.0)), 0.0),
        max(float(getattr(rates, "blk_per_min", 0.0)), 0.0),
        max(float(getattr(rates, "stl_per_min", 0.0)), 0.0),
    )


def _nudge_scale(current: float, ratio: float, power: float) -> float:
    """Move a per-minute scale part of the way toward the box rate."""
    factor = float(np.clip(ratio**power, 0.82, 1.22))
    return float(np.clip(current * factor, 0.55, 1.80))


def _calibrate_shot_shares(
    projection, cfg: dict, seed: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Match each rotation player's per-minute line to his box rates.

    Usage moves field-goal attempts only. A separate free-throw scale moves
    FTA, and a turnover scale moves TOV. Rebound, assist, and block scales
    move who is credited inside the lineup. They do not change team pace,
    the team rebound leak, assist probability, or block probability. Shares
    still renormalize across the five. Stops when every rotation player is
    inside the tolerance.

    Block credit for a starter (mean minutes at the starter floor) is only
    scaled down. Raising it cannot create blocks — team block probability
    stays on the unscaled on-court sum — and it takes the blocks that do
    happen away from the bench, which pushed the starter block share past
    the guardrail. Bench block credit can still rise.
    """
    sim_cfg = cfg.get("simulation") or {}
    runs = max(50, int(sim_cfg.get("usage_calibrate_runs", 500)))
    rounds = max(1, int(sim_cfg.get("usage_calibrate_rounds", 3)))
    tol = float(sim_cfg.get("usage_calibrate_tol", 0.03))
    power = float(sim_cfg.get("usage_calibrate_power", 0.65))
    min_minutes = float(sim_cfg.get("usage_calibrate_min_minutes", 12.0))
    starter_floor = float((cfg.get("minutes") or {}).get("starter_floor", 24.0))
    blk_starter_max = float(sim_cfg.get("blk_starter_scale_max", 1.0))
    players = list(projection.players)
    scale = np.ones(len(players), dtype=float)
    ft_scale = np.ones(len(players), dtype=float)
    tov_scale = np.ones(len(players), dtype=float)
    reb_scale = np.ones(len(players), dtype=float)
    ast_scale = np.ones(len(players), dtype=float)
    blk_scale = np.ones(len(players), dtype=float)
    stl_scale = np.ones(len(players), dtype=float)
    for round_i in range(rounds):
        sim = simulate_game(
            projection,
            runs=runs,
            seed=int(seed) + 10007 * (round_i + 1),
            config=cfg,
            usage_scale=scale.copy(),
            ft_scale=ft_scale.copy(),
            tov_scale=tov_scale.copy(),
            reb_scale=reb_scale.copy(),
            ast_scale=ast_scale.copy(),
            blk_scale=blk_scale.copy(),
            stl_scale=stl_scale.copy(),
        )
        worst = 0.0
        for index, player in enumerate(players):
            if player.minutes.out or float(player.minutes.mean) < min_minutes:
                continue
            minutes = np.asarray(sim.minutes[index], dtype=float)
            denom = float(minutes.sum())
            if denom < runs * 2.0:
                continue
            target = _target_attempts_per_minute(player, 0.0)
            counting = _target_counting_per_minute(player)
            if target[0] >= 0.05 and sim.fga is not None:
                fga_pm = float(np.asarray(sim.fga[index]).sum()) / denom
                fga_ratio = target[0] / max(fga_pm, 1e-3)
                worst = max(worst, abs(fga_ratio - 1.0))
                if abs(fga_ratio - 1.0) > tol:
                    scale[index] = _nudge_scale(scale[index], fga_ratio, power)
            if target[1] >= 0.02 and sim.fta is not None:
                fta_pm = float(np.asarray(sim.fta[index]).sum()) / denom
                fta_ratio = target[1] / max(fta_pm, 1e-3)
                worst = max(worst, abs(fta_ratio - 1.0))
                if abs(fta_ratio - 1.0) > tol:
                    ft_scale[index] = _nudge_scale(ft_scale[index], fta_ratio, power)
            if target[2] >= 0.02:
                tov_pm = float(np.asarray(sim.tov[index]).sum()) / denom
                tov_ratio = target[2] / max(tov_pm, 1e-3)
                worst = max(worst, abs(tov_ratio - 1.0))
                if abs(tov_ratio - 1.0) > tol:
                    tov_scale[index] = _nudge_scale(tov_scale[index], tov_ratio, power)
            reb_pm = float(np.asarray(sim.reb[index]).sum()) / denom
            ast_pm = float(np.asarray(sim.ast[index]).sum()) / denom
            blk_pm = float(np.asarray(sim.blk[index]).sum()) / denom
            stl_pm = float(np.asarray(sim.stl[index]).sum()) / denom
            if counting[0] >= 0.04:
                reb_ratio = counting[0] / max(reb_pm, 1e-3)
                worst = max(worst, abs(reb_ratio - 1.0))
                if abs(reb_ratio - 1.0) > tol:
                    reb_scale[index] = _nudge_scale(reb_scale[index], reb_ratio, power)
            if counting[1] >= 0.02:
                ast_ratio = counting[1] / max(ast_pm, 1e-3)
                worst = max(worst, abs(ast_ratio - 1.0))
                if abs(ast_ratio - 1.0) > tol:
                    ast_scale[index] = _nudge_scale(ast_scale[index], ast_ratio, power)
            if counting[2] >= 0.01:
                blk_ratio = counting[2] / max(blk_pm, 1e-3)
                worst = max(worst, abs(blk_ratio - 1.0))
                if abs(blk_ratio - 1.0) > tol:
                    updated = _nudge_scale(blk_scale[index], blk_ratio, power)
                    if float(player.minutes.mean) >= starter_floor:
                        updated = min(updated, blk_starter_max)
                    blk_scale[index] = updated
            if counting[3] >= 0.01:
                stl_ratio = counting[3] / max(stl_pm, 1e-3)
                worst = max(worst, abs(stl_ratio - 1.0))
                if abs(stl_ratio - 1.0) > tol:
                    stl_scale[index] = _nudge_scale(stl_scale[index], stl_ratio, power)
        if worst <= tol:
            break
    return scale, ft_scale, tov_scale, reb_scale, ast_scale, blk_scale, stl_scale


def _pack_rates(players: list[PlayerProjection]) -> dict[str, np.ndarray]:
    return {
        "usage": np.array([p.rates.usage for p in players], dtype=float),
        "tov_rate": np.array([p.rates.tov_rate for p in players], dtype=float),
        "ft_rate": np.array([p.rates.ft_rate for p in players], dtype=float),
        "ft_pct": np.array([p.rates.ft_pct for p in players], dtype=float),
        "oreb": np.array([p.rates.oreb_rate for p in players], dtype=float),
        "dreb": np.array([p.rates.dreb_rate for p in players], dtype=float),
        "ast_rate": np.array([p.rates.ast_rate for p in players], dtype=float),
        "stl_rate": np.array([p.rates.stl_rate for p in players], dtype=float),
        "blk_rate": np.array([p.rates.blk_rate for p in players], dtype=float),
        "zone_share": np.vstack([[getattr(p.rates, f"{zone}_share") for zone in ZONES] for p in players]),
        "zone_fg": np.vstack([[getattr(p.rates, f"{zone}_fg_pct") for zone in ZONES] for p in players]),
        "n_players": len(players),
    }


def _assist_matrix(
    players: list[PlayerProjection],
    network: dict[int, dict[int, float]],
) -> np.ndarray:
    """Shape (n_players, n_players): matrix[passer_idx, shooter_idx] = assists."""
    n = len(players)
    mat = np.zeros((n, n), dtype=float)
    if not network:
        return mat
    index = {int(p.player_id): i for i, p in enumerate(players)}
    for shooter_pid, edges in network.items():
        s_idx = index.get(int(shooter_pid))
        if s_idx is None:
            continue
        for passer_pid, weight in edges.items():
            p_idx = index.get(int(passer_pid))
            if p_idx is None or p_idx == s_idx:
                continue
            mat[p_idx, s_idx] += float(weight)
    return mat


_POS_CODE = {"PG": 0, "SG": 1, "SF": 2, "PF": 3, "C": 4}


def _position_codes(players: list[PlayerProjection]) -> np.ndarray:
    codes = np.full(len(players), -1, dtype=np.int8)
    for i, player in enumerate(players):
        raw = (player.position or "").upper().strip()
        if raw in _POS_CODE:
            codes[i] = _POS_CODE[raw]
        elif raw in {"G", "GUARD"}:
            codes[i] = 1
        elif raw in {"F", "FORWARD"}:
            codes[i] = 2
        elif raw in {"C-F", "F-C"}:
            codes[i] = 3
        elif raw in {"G-F", "F-G"}:
            codes[i] = 2
    return codes


def _side_factor_mean(players: list[PlayerProjection], factors: np.ndarray) -> np.ndarray:
    """Minutes-weighted mean defender factor for each player's own team.

    Expected minutes are the conditional mean times the chance he plays.
    A team with no expected minutes stays at 1, which is no help effect.
    """
    out = np.ones(len(players), dtype=float)
    for side in ("H", "A"):
        numerator = 0.0
        denominator = 0.0
        indexes: list[int] = []
        for index, player in enumerate(players):
            if player.home_away != side:
                continue
            indexes.append(index)
            if player.minutes.out:
                continue
            weight = max(float(player.minutes.mean), 0.0) * max(float(player.minutes.play_prob), 0.0)
            numerator += weight * float(factors[index])
            denominator += weight
        mean = numerator / denominator if denominator > 0.0 else 1.0
        for index in indexes:
            out[index] = mean
    return out


def _help_make_factor(
    on_court: np.ndarray,
    primary_slot: np.ndarray,
    team_mean: np.ndarray,
    *,
    help_weight: float,
) -> np.ndarray:
    """Make multiplier from the four defenders who are not on the ball.

    ``on_court`` is the raw factor (about 1.0) for the five on the floor.
    The primary slot is left out, so he is not counted twice. The four are
    compared with the team's usual factor. A typical help line returns 1.
    """
    others = np.arange(on_court.shape[1])[None, :] != primary_slot[:, None]
    counted = np.maximum(others.sum(axis=1), 1)
    help_mean = (on_court * others).sum(axis=1) / counted
    residual = help_mean - team_mean + 1.0
    return 1.0 + float(help_weight) * (residual - 1.0)


def _defender_factor_array(
    players: list[PlayerProjection],
    factors: dict[int, float],
) -> np.ndarray:
    out = np.ones(len(players), dtype=float)
    for i, player in enumerate(players):
        out[i] = float(factors.get(int(player.player_id), 1.0))
    return out


def _guard_share_array(players: list[PlayerProjection]) -> np.ndarray:
    """Minutes spent guarding PG, SG, SF, PF, C. NaN when the player has no row."""
    out = np.full((len(players), 5), np.nan, dtype=float)
    for index, player in enumerate(players):
        share = getattr(player, "guard_share", None)
        if not share or len(share) != 5:
            continue
        out[index] = [float(value) for value in share]
    return out


def _primary_defender_slots(
    rng: np.random.Generator,
    *,
    off_lineups: np.ndarray,
    def_lineups: np.ndarray,
    user_slot: np.ndarray,
    position_code: np.ndarray,
    remaining: np.ndarray,
    guard_share: np.ndarray | None = None,
    matchup_share: np.ndarray | None = None,
    off_bucket: np.ndarray | None = None,
) -> np.ndarray:
    """Pick a primary defender slot (0-4) for each active run."""
    n_runs = off_lineups.shape[0]
    out = np.zeros(n_runs, dtype=np.int32)
    if not np.any(remaining):
        return out
    shooters = off_lineups[np.arange(n_runs), user_slot]
    off_pos = position_code[shooters]
    def_pos = position_code[def_lineups]  # (n_runs, 5)
    # Affinity: same pos=1.0, adjacent=0.55, else=0.20; unknown=0.35
    weights = np.full((n_runs, 5), 0.35, dtype=float)
    known = (off_pos >= 0)[:, None] & (def_pos >= 0)
    same = known & (def_pos == off_pos[:, None])
    adj = known & (np.abs(def_pos.astype(int) - off_pos[:, None].astype(int)) == 1)
    weights = np.where(same, 1.0, weights)
    weights = np.where(adj & ~same, 0.55, weights)
    weights = np.where(known & ~same & ~adj, 0.20, weights)
    if guard_share is not None:
        weights = _blend_guard_share(weights, off_pos, def_lineups, guard_share)
    if matchup_share is not None and off_bucket is not None:
        weights = _blend_bucket_shares(
            weights, def_lineups, matchup_share, off_bucket, shooters
        )
    # Only sample for remaining runs; others stay 0.
    picks = _weighted_choice(rng, weights)
    out = np.where(remaining, picks, out)
    return out


def _blend_guard_share(
    affinity: np.ndarray,
    off_pos: np.ndarray,
    def_lineups: np.ndarray,
    guard_share: np.ndarray,
) -> np.ndarray:
    """Blend position affinity with how often each defender actually guards that spot.

    ``guard_share`` is (n_players, 5) in PG–C order. Missing rows stay on affinity.
    """
    known_pos = off_pos >= 0
    pos = np.clip(off_pos, 0, 4)
    shares = guard_share[def_lineups, pos[:, None]]
    finite = np.isfinite(shares)
    row_has = known_pos & finite.any(axis=1)
    if not np.any(row_has):
        return affinity
    raw = np.where(finite, np.maximum(shares, 0.0), 0.0)
    row_sum = raw.sum(axis=1, keepdims=True)
    share_w = raw / np.maximum(row_sum, 1e-9)
    aff_sum = affinity.sum(axis=1, keepdims=True)
    aff_w = affinity / np.maximum(aff_sum, 1e-9)
    # The observed matchup is the main weight. Affinity covers players with no row.
    blended = 0.35 * aff_w + 0.65 * share_w
    return np.where(row_has[:, None], blended, affinity)


def _matchup_share_arrays(players: list[PlayerProjection]) -> tuple[np.ndarray, np.ndarray]:
    """(n_players, 3) shares and a bucket code per player. Missing shares are NaN."""
    shares = np.full((len(players), 3), np.nan, dtype=float)
    buckets = np.ones(len(players), dtype=np.int32)
    codes = {"scorer": 0, "wing": 1, "big": 2}
    for index, player in enumerate(players):
        share = getattr(player, "matchup_share", None)
        if share and len(share) == 3:
            shares[index] = [float(value) for value in share]
        buckets[index] = codes.get(getattr(player, "offensive_bucket", "wing"), 1)
    return shares, buckets


def _blend_bucket_shares(
    affinity: np.ndarray,
    def_lineups: np.ndarray,
    matchup_share: np.ndarray,
    off_bucket: np.ndarray,
    shooters: np.ndarray,
) -> np.ndarray:
    """Blend position affinity with each defender's share against the shooter's bucket.

    Missing shares stay on affinity. The row is renormalized. 0.65 of the
    weight is the observed share, matching ``ingest.matchups.bucket_weights``.
    """
    n_runs = affinity.shape[0]
    gathered = matchup_share[def_lineups]
    bucket = off_bucket[shooters]
    chosen = gathered[np.arange(n_runs)[:, None], np.arange(5)[None, :], bucket[:, None]]
    finite = np.isfinite(chosen)
    if not np.any(finite):
        return affinity
    aff_sum = affinity.sum(axis=1, keepdims=True)
    aff = affinity / np.maximum(aff_sum, 1e-9)
    mixed = np.where(finite, 0.65 * np.maximum(chosen, 0.0) + 0.35 * aff, aff)
    total = mixed.sum(axis=1, keepdims=True)
    return mixed / np.maximum(total, 1e-9)


def _soft_normalize_minute_draws(
    draws: np.ndarray,
    *,
    out_mask: np.ndarray,
    caps: np.ndarray,
    target: float,
    gap_close: float,
) -> np.ndarray:
    """Clip outs/caps; optionally nudge column sums toward ``target``.

    ``gap_close=0`` preserves per-player draw means (no team rescale).
    """
    result = np.array(draws, dtype=float, copy=True)
    out = np.asarray(out_mask, dtype=bool).reshape(-1)
    cap = np.asarray(caps, dtype=float).reshape(-1)
    result[out, :] = 0.0
    result = np.maximum(result, 0.0)
    for i in range(result.shape[0]):
        if out[i]:
            continue
        if cap[i] > 0:
            result[i] = np.minimum(result[i], cap[i])
        else:
            result[i] = 0.0
    if gap_close <= 0 or result.size == 0:
        return result
    available = ~out & (cap > 0)
    if not np.any(available):
        return result
    for run in range(result.shape[1]):
        col = result[:, run]
        total = float(col[available].sum())
        if total <= 1e-9:
            continue
        factor = 1.0 + float(gap_close) * (target / total - 1.0)
        col = col * factor
        for i in np.where(available)[0]:
            col[i] = min(float(col[i]), float(cap[i]))
        result[:, run] = col
    return result


_BUCKETS = ("close", "moderate", "blowout")


def _period_bucket_indexes(
    clock_remaining: np.ndarray,
    home_pts: np.ndarray,
    away_pts: np.ndarray,
    *,
    progress: np.ndarray,
    expected_margin: float,
    close_thr: float,
    blowout_thr: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Map game clock + score to period (0–3) and margin bucket (0–2).

    Period comes from seconds remaining (12-minute quarters). Margin bucket
    still blends pregame expected margin early with the live score late.
    """
    elapsed = np.clip(REGULATION_SECONDS - clock_remaining, 0.0, REGULATION_SECONDS)
    period_idx = np.clip((elapsed / PERIOD_SECONDS).astype(np.int32), 0, 3)
    live = np.abs(home_pts - away_pts)
    # Early: lean on pregame expected margin; late: trust the live score.
    prog = np.clip(progress.astype(float), 0.0, 1.0)
    eff = (1.0 - prog) * float(expected_margin) + prog * live
    bucket_idx = np.where(
        eff < close_thr,
        0,
        np.where(eff < blowout_thr, 1, 2),
    ).astype(np.int32)
    return period_idx, bucket_idx


def _lineups_matrix(rng: np.random.Generator, pool: np.ndarray, minutes: np.ndarray) -> np.ndarray:
    """Return shape (n_runs, 5) player indexes (single stint)."""
    return _lineups_stints(rng, pool, minutes, n_stints=1)[:, 0, :]


def _lineups_stints(
    rng: np.random.Generator,
    pool: np.ndarray,
    minutes: np.ndarray,
    *,
    n_stints: int = 6,
) -> np.ndarray:
    """Return shape (n_runs, n_stints, 5) player indexes.

    Each stint is a minutes-weighted top-5 draw with noise so rotation players
    rotate through the floor in proportion to projected minutes.
    """
    n_runs = minutes.shape[1]
    size = min(5, int(pool.size))
    n_pool = int(pool.size)
    out = np.zeros((n_runs, n_stints, size), dtype=np.int32)
    weights = np.clip(minutes[pool], 0.0, None)  # (pool, runs)
    # Vectorized noise across runs × stints; argsort per (run, stint).
    noise_sd = np.maximum(3.0, 0.25 * np.std(weights, axis=0) + 2.0)  # (runs,)
    # (pool, runs, stints)
    noisy = weights[:, :, None] + rng.normal(0.0, 1.0, size=(n_pool, n_runs, n_stints)) * noise_sd[
        None, :, None
    ]
    # Zero-weight runs: replace with random scores so permutation is uniform.
    zero_runs = weights.sum(axis=0) <= 0
    if np.any(zero_runs):
        noisy[:, zero_runs, :] = rng.random((n_pool, int(np.sum(zero_runs)), n_stints))
    order = np.argsort(-noisy, axis=0)  # (pool, runs, stints)
    top = order[:size]  # (size, runs, stints)
    # Map pool-local indexes → global player indexes.
    for stint in range(n_stints):
        out[:, stint, :] = pool[top[:, :, stint]].T
    return out


def _star_fg_make_scale(players: list, sim_cfg: dict) -> np.ndarray:
    """Boost a scorer's make rate and take those makes from his teammates.

    The field-goal rate on the box is what he has made. The sim was about
    8% short of that on high-usage shots while the team total was already
    right, so the points have to move inside the roster.
    """
    n_players = len(players)
    scale = np.ones(n_players, dtype=float)
    boost = float(sim_cfg.get("star_fg_scale", 1.0))
    if abs(boost - 1.0) < 1e-9 or n_players == 0:
        return scale
    cut = float(sim_cfg.get("star_usage_min", 0.24))
    weight = np.zeros(n_players, dtype=float)
    star = np.zeros(n_players, dtype=bool)
    for index, player in enumerate(players):
        minutes = float(player.minutes.mean) * max(float(player.minutes.play_prob), 0.0)
        weight[index] = max(minutes, 0.0) * max(float(player.rates.fga_per_min), 0.05)
        star[index] = (
            float(player.rates.usage) >= cut
            and float(player.minutes.mean) >= 20.0
            and not player.minutes.out
        )
    if not np.any(star) or float(weight[~star].sum()) <= 1e-6:
        return scale
    extra = float(weight[star].sum()) * (boost - 1.0)
    role = float(weight[~star].sum())
    if extra <= 0.0:
        return scale
    # A block deletes the shot before the make rate is applied, and stars
    # attack the rim, so part of the boost never becomes points. Charging
    # teammates for the whole boost was pulling the team total down.
    kept = float(np.clip(sim_cfg.get("star_fg_role_share", 0.78), 0.0, 1.0))
    scale[star] = boost
    scale[~star] = max(0.90, 1.0 - kept * extra / role)
    return scale


def _group_dispersion(
    rng: np.random.Generator,
    usage: np.ndarray,
    n_runs: int,
    sim_cfg: dict,
) -> tuple[np.ndarray, np.ndarray]:
    """Per-player shooting and usage multipliers.

    Players at or above ``star_usage_min`` use the star SDs. Everyone else
    uses ``player_shoot_sd`` / ``player_usage_sd``. The clip is symmetric
    around 1 so the draw does not move the mean. A star cap can sit inside
    the old 0.18 floor; the bench keeps that floor so the pooled tuning
    still applies to low-usage players.
    """
    usage = np.asarray(usage, dtype=float)
    n_players = int(usage.shape[0])
    cut = float(sim_cfg.get("star_usage_min", 0.24))
    bench_shoot = float(sim_cfg.get("player_shoot_sd", 0.12))
    bench_usage = float(sim_cfg.get("player_usage_sd", 0.10))
    star_shoot = float(sim_cfg.get("star_shoot_sd", bench_shoot))
    star_usage = float(sim_cfg.get("star_usage_sd", bench_usage))
    star = usage >= cut
    shoot_sd = np.where(star, star_shoot, bench_shoot).astype(float)
    usage_sd = np.where(star, star_usage, bench_usage).astype(float)

    def _draw(sd: np.ndarray, floor: float) -> np.ndarray:
        cap = np.clip(1.5 * sd, floor, 0.60)
        # Stars may use a tighter floor than the bench.
        cap = np.where(star, np.clip(1.5 * sd, 0.05, 0.60), cap)
        noise = rng.normal(0.0, 1.0, size=(n_players, n_runs))
        drawn = 1.0 + noise * sd[:, None]
        return np.clip(drawn, 1.0 - cap[:, None], 1.0 + cap[:, None])

    return _draw(shoot_sd, 0.18), _draw(usage_sd, 0.18)


def _take_lineups(
    grid: np.ndarray,
    run_ids: np.ndarray,
    period_idx: np.ndarray,
    bucket_idx: np.ndarray,
    clock_remaining: np.ndarray,
) -> np.ndarray:
    """Lineup for this possession. Budget grids have a substint axis."""
    if grid.ndim == 4:
        return grid[run_ids, period_idx, bucket_idx]
    n_sub = int(grid.shape[3])
    elapsed = np.clip(REGULATION_SECONDS - clock_remaining, 0.0, REGULATION_SECONDS)
    within = np.mod(elapsed, PERIOD_SECONDS)
    sub = np.minimum((within / PERIOD_SECONDS * n_sub).astype(np.int32), n_sub - 1)
    return grid[run_ids, period_idx, bucket_idx, sub]


def _minutes_draw(
    rng: np.random.Generator,
    player: PlayerProjection,
    n_runs: int,
    *,
    freeze_sd: bool,
    freeze_play: bool,
) -> np.ndarray:
    """Same sit/minutes draw as MinutesProjection.sample, with one piece frozen."""
    minutes = player.minutes
    if minutes.out or minutes.mean <= 0 or (minutes.play_prob <= 0 and not freeze_play):
        return np.zeros(n_runs, dtype=float)
    sd = 0.0 if freeze_sd else float(minutes.sd)
    if sd <= 0:
        draws = np.full(n_runs, float(minutes.mean))
    else:
        draws = rng.normal(float(minutes.mean), sd, size=n_runs)
        draws = np.clip(draws, float(minutes.min_minutes), float(minutes.max_minutes))
    prob = 1.0 if freeze_play else float(minutes.play_prob)
    if prob < 1.0 - 1e-12:
        draws = np.where(rng.random(n_runs) < prob, draws, 0.0)
    return draws


def _lineups_state_grid(
    rng: np.random.Generator,
    pool: np.ndarray,
    minutes: np.ndarray,
    players: list[PlayerProjection],
    *,
    rotation=None,
    flat: bool = False,
    substints: int = 1,
    budget_noise: float | None = None,
    temperature: float = 1.35,
    star_lineup_scale: float = 1.0,
    star_usage_min: float = 0.24,
    anchor_stars: bool = False,
    seat_stars: bool = False,
    star_blk_max: float = 0.02,
    lineup_presence: bool = False,
    starter_floor: float = 24.0,
    foul_ratio: float = 0.72,
    blowout_weight: float = 0.10,
) -> np.ndarray:
    """Return player indexes for each run, period, and margin bucket.

    Gumbel shape is (n_runs, 4, 3, 5). Budget shape adds a substint axis,
    (n_runs, 4, 3, substints, 5).

    Weights = projected minutes × period/margin priors, with a mild boost for
    players who historically share the floor (co-appearance).

    ``flat=True`` (naive minutes path): ignore period/margin/co-appearance so
    on-court share tracks box-score minute draws.
    """
    from projections.rotations import RotationModel

    model = rotation if rotation is not None else RotationModel()
    n_runs = minutes.shape[1]
    size = min(5, int(pool.size))
    n_pool = int(pool.size)
    use_budget = budget_noise is not None
    n_sub = max(1, int(substints)) if use_budget else 1
    if use_budget:
        out = np.zeros((n_runs, 4, 3, n_sub, size), dtype=np.int32)
    else:
        out = np.zeros((n_runs, 4, 3, size), dtype=np.int32)
    if n_pool == 0:
        return out

    base = np.clip(minutes[pool], 0.0, None)  # (pool, runs)
    if lineup_presence and not use_budget and size >= 5:
        # Substints replace the one-lineup quarter. The Gumbel draw below is
        # the path when presence is off.
        return _presence_grid(
            rng,
            base,
            pool,
            n_sub=4,
            starter_floor=float(starter_floor),
            foul_ratio=float(foul_ratio),
            blowout_weight=float(blowout_weight),
        )
    team_id = int(players[int(pool[0])].team_id) if pool.size else 0
    player_ids = [int(players[int(i)].player_id) for i in pool]
    depths = [int(getattr(players[int(i)], "depth_rank", 99)) for i in pool]

    # Co-appearance boost relative to the team's minutes leader.
    leader_local = int(np.argmax(base.mean(axis=1))) if n_pool else 0
    leader_pid = player_ids[leader_local]
    co_boost = np.ones(n_pool, dtype=float)
    if not flat:
        for j, pid in enumerate(player_ids):
            if j == leader_local:
                continue
            co_boost[j] = model.partner_boost(team_id, leader_pid, pid)

    for period in range(1, 5):
        for b_idx, bucket in enumerate(_BUCKETS):
            if flat:
                period_w = np.ones(n_pool, dtype=float)
            else:
                period_w = np.array(
                    [
                        model.period_weights(
                            depths[j], period=period, margin_bucket_name=bucket
                        )
                        for j in range(n_pool)
                    ],
                    dtype=float,
                )
            if use_budget:
                # Each quarter spends the minute budget in substint units.
                # An independent Gumbel draw every quarter put a 36-minute
                # player on the floor for about 2.6 of 4 quarters (target 3)
                # and under half his target share in about 14% of sims.
                # That was the star bust: reported minutes stayed up while
                # he missed whole quarters. Depleting a budget keeps the
                # count of stints near minutes / 48.
                scale = period_w * co_boost
                target = base * (n_sub / 48.0) * scale[:, None]
                left = target.copy()
                run_ids = np.arange(n_runs)
                for sub in range(n_sub):
                    score = left + rng.normal(0.0, float(budget_noise), size=left.shape)
                    score = score + 0.01 * base
                    score[base <= 0.2] = -1e9
                    order = np.argsort(-score, axis=0)[:size]
                    out[:, period - 1, b_idx, sub, :] = pool[order].T
                    for slot in range(size):
                        left[order[slot], run_ids] -= 1.0
                    np.maximum(left, 0.0, out=left)
                continue
            weights = base * period_w[:, None] * co_boost[:, None]
            # Gumbel-top-k ≈ sample without replacement with probs ∝ weights.
            # Additive noise on the raw weights let the top five lock every
            # period, so a 15–20 MPG player kept his minute line and recorded
            # no possessions: 0 points and 0 rebounds.
            # Temperature scales how often that bench cracks the five.
            # temp≈1 → near hard top-5; temp≈3 → heavy bench rotation.
            # 1.35 keeps starter role shares near actual; elite REB/36 is
            # restored via reb_share_power on who-gets-it (not colder lineups).
            logits = np.log(np.maximum(weights, 1e-6)) / max(float(temperature), 0.05)
            gumbel = rng.gumbel(size=weights.shape)
            if star_lineup_scale < 1.0 - 1e-9:
                scale = np.ones(n_pool, dtype=float)
                for local, player_index in enumerate(pool):
                    player = players[int(player_index)]
                    if float(player.rates.usage) >= star_usage_min and float(player.minutes.mean) >= 20.0:
                        scale[local] = float(star_lineup_scale)
                # Gumbel(0, 1) mean is euler_gamma. Scale the deviation only.
                # Multiplying the raw draw also shrinks that mean and knocks
                # stars down the lineup relative to everyone else.
                centered = gumbel - np.euler_gamma
                gumbel = np.euler_gamma + centered * scale[:, None]
            noisy = logits + gumbel
            zero_runs = weights.sum(axis=0) <= 0
            if np.any(zero_runs):
                noisy[:, zero_runs] = rng.random((n_pool, int(np.sum(zero_runs))))
            order = np.argsort(-noisy, axis=0)
            top = order[:size]
            out[:, period - 1, b_idx, :] = pool[top].T
    # Seating a scorer for his full minute share lifted starter rebounds,
    # assists, and blocks past the 3% guardrail (a 24-game slice was
    # +7.8 / +5.5 / +12.6). It stays off unless seat_star_minutes is set.
    if seat_stars and not use_budget and size >= 5:
        _stabilize_star_quarters(
            rng,
            out,
            base,
            pool,
            players,
            star_usage_min=star_usage_min,
            star_blk_max=star_blk_max,
        )
    return out


def _quotas_from_minutes(
    rng: np.random.Generator,
    minutes: np.ndarray,
    total: int,
) -> np.ndarray:
    """Integer substint counts that sum to ``total`` and follow the minute share."""
    raw = np.clip(minutes, 0.0, None).astype(float)
    n_pool, n_runs = raw.shape
    sums = raw.sum(axis=0)
    scaled = np.zeros_like(raw)
    ok = sums > 1e-6
    scaled[:, ok] = raw[:, ok] / sums[ok] * float(total)
    if np.any(~ok):
        scaled[:, ~ok] = float(total) / max(n_pool, 1)
    floors = np.floor(scaled + 1e-8)
    frac = scaled - floors
    deficit = np.rint(float(total) - floors.sum(axis=0)).astype(np.int32)
    jitter = rng.random(raw.shape) * 1e-6
    order = np.argsort(-(frac + jitter), axis=0)
    ranks = np.empty(order.shape, dtype=np.int32)
    run_idx = np.arange(n_runs)[None, :]
    ranks[order, run_idx] = np.arange(n_pool)[:, None]
    quotas = floors.astype(np.int32)
    give = (ranks < np.maximum(deficit, 0)[None, :]) & (deficit[None, :] > 0)
    quotas += give.astype(np.int32)
    cap = total  # tightened by the caller when a player cannot play every slot
    # Largest-remainder can overshoot by a count when the float sum drifts.
    for _ in range(3):
        diff = total - quotas.sum(axis=0)
        if np.all(diff == 0):
            break
        short = diff > 0
        if np.any(short):
            room = np.where(quotas < cap, -quotas.astype(float), -1.0e9)
            pick = np.argmax(room, axis=0)
            hit = np.flatnonzero(short)
            quotas[pick[hit], hit] += 1
        over = diff < 0
        if np.any(over):
            tall = np.where(quotas > 0, quotas.astype(float), -1.0)
            pick = np.argmax(tall, axis=0)
            hit = np.flatnonzero(over)
            quotas[pick[hit], hit] -= 1
    return quotas


def _schedule_substints(
    rng: np.random.Generator,
    quotas: np.ndarray,
    n_steps: int,
) -> np.ndarray:
    """Spread each player's substints across the game.

    Shape (n_steps, 5, n_runs) of local indexes. Adding the quota every step
    and subtracting ``n_steps`` when a player is picked puts him on the floor
    about ``quota`` times, with the sits spaced out instead of clumped in one
    quarter.
    """
    n_pool, n_runs = quotas.shape
    picks = np.empty((n_steps, 5, n_runs), dtype=np.int32)
    key = rng.random((n_pool, n_runs)) * 0.05
    run_idx = np.arange(n_runs)
    dead = quotas <= 0
    for step in range(n_steps):
        key = key + quotas
        score = key.copy()
        score[dead] = -1.0e18
        order = np.argsort(-score, axis=0)[:5]
        picks[step] = order
        key[order, np.broadcast_to(run_idx, order.shape)] -= float(n_steps)
    return picks


def _write_picks(
    out: np.ndarray,
    picks: np.ndarray,
    pool: np.ndarray,
    buckets: tuple[int, ...],
    n_sub: int,
) -> None:
    for step in range(picks.shape[0]):
        quarter, sub = divmod(step, n_sub)
        row = pool[picks[step]].T
        for bucket in buckets:
            out[:, quarter, bucket, sub, :] = row


def _repair_starter_quarters(
    picks: np.ndarray,
    starter_locals: list[int],
    foul: np.ndarray,
    n_sub: int,
) -> None:
    """Move a healthy starter into any close quarter the scheduler skipped.

    The move is a swap with a bench player, so his substint count stays on
    the minute quota instead of picking up an extra stint.
    """
    if not starter_locals:
        return
    n_steps, _, n_runs = picks.shape
    n_quarters = n_steps // n_sub
    starter_set = set(starter_locals)
    for local in starter_locals:
        healthy = ~foul[local]
        if not np.any(healthy):
            continue
        for quarter in range(n_quarters):
            present = np.zeros(n_runs, dtype=bool)
            block = picks[quarter * n_sub : (quarter + 1) * n_sub]
            for sub in range(n_sub):
                present |= np.any(block[sub] == local, axis=0)
            miss = healthy & ~present
            if not np.any(miss):
                continue
            for run in np.flatnonzero(miss):
                _swap_into_quarter(picks, local, int(run), quarter, starter_set, foul, n_sub)


def _swap_into_quarter(
    picks: np.ndarray,
    local: int,
    run: int,
    quarter: int,
    starter_set: set[int],
    foul: np.ndarray,
    n_sub: int,
) -> None:
    """Swap ``local`` into ``quarter`` from a quarter where he already appears twice."""
    n_quarters = picks.shape[0] // n_sub
    n_pool = picks.shape[1] and int(picks[:, :, run].max()) + 1
    extras: list[tuple[int, int]] = []
    for other_q in range(n_quarters):
        if other_q == quarter:
            continue
        hits: list[tuple[int, int]] = []
        for sub in range(n_sub):
            five = picks[other_q * n_sub + sub, :, run]
            slots = np.flatnonzero(five == local)
            if len(slots):
                hits.append((other_q * n_sub + sub, int(slots[0])))
        if len(hits) >= 2:
            extras.extend(hits)
    if not extras:
        return
    extra_step, extra_slot = extras[0]
    extra_five = {int(idx) for idx in picks[extra_step, :, run]}
    # Prefer handing that stint to the bench player we displace. Otherwise
    # the highest index not already in the five keeps the slot filled.
    displaced = None
    displaced_slot = None
    for sub in range(n_sub):
        step = quarter * n_sub + sub
        five = picks[step, :, run]
        for slot, other in enumerate(five):
            other_i = int(other)
            if other_i in starter_set and not bool(foul[other_i, run]):
                continue
            displaced = other_i
            displaced_slot = (step, slot)
            break
        if displaced is not None:
            break
    if displaced is None or displaced_slot is None:
        return
    if displaced not in extra_five:
        replacement = displaced
    else:
        replacement = -1
        for cand in range(n_pool):
            if cand == local or cand in extra_five:
                continue
            replacement = cand
            break
        if replacement < 0:
            return
    step, slot = displaced_slot
    picks[step, slot, run] = local
    picks[extra_step, extra_slot, run] = replacement


def _sit_foul_trouble(
    picks: np.ndarray,
    base: np.ndarray,
    starter_locals: list[int],
    foul: np.ndarray,
    n_sub: int,
) -> None:
    """A foul-trouble starter sits the fourth quarter. The next man takes the spot."""
    if not starter_locals:
        return
    n_pool = base.shape[0]
    n_quarters = picks.shape[0] // n_sub
    last = n_quarters - 1
    for local in starter_locals:
        runs = np.flatnonzero(foul[local])
        if len(runs) == 0:
            continue
        for run in runs:
            for sub in range(n_sub):
                step = last * n_sub + sub
                five = picks[step, :, run]
                slots = np.flatnonzero(five == local)
                if len(slots) == 0:
                    continue
                present = {int(idx) for idx in five}
                best = -1
                best_min = -1.0
                for cand in range(n_pool):
                    if cand in present:
                        continue
                    played = float(base[cand, run])
                    if played > best_min:
                        best_min = played
                        best = cand
                if best >= 0:
                    picks[step, int(slots[0]), run] = best


def _presence_grid(
    rng: np.random.Generator,
    base: np.ndarray,
    pool: np.ndarray,
    *,
    n_sub: int,
    starter_floor: float,
    foul_ratio: float,
    blowout_weight: float,
) -> np.ndarray:
    """Substints whose counts match the minute draw.

    Close and moderate games spread a starter across every quarter. A draw
    under ``foul_ratio`` of his mean sits the fourth. Blowouts keep
    ``blowout_weight`` of a starter's minutes and give the rest to the bench.
    """
    n_pool, n_runs = base.shape
    n_steps = 4 * int(n_sub)
    total = 5 * n_steps
    means = base.mean(axis=1)
    starter_locals = [
        int(idx)
        for idx in np.argsort(-means)
        if float(means[int(idx)]) >= float(starter_floor)
    ][:5]
    close_quotas = _quotas_from_minutes(rng, base, total)
    close_quotas = np.minimum(close_quotas, n_steps)
    close_picks = _schedule_substints(rng, close_quotas, n_steps)
    foul = np.zeros((n_pool, n_runs), dtype=bool)
    for local in starter_locals:
        foul[local] = base[local] < float(foul_ratio) * float(means[local])
    _repair_starter_quarters(close_picks, starter_locals, foul, n_sub)
    _sit_foul_trouble(close_picks, base, starter_locals, foul, n_sub)

    blow = np.clip(base, 0.0, None).copy()
    if starter_locals:
        blow[np.array(starter_locals, dtype=np.int32)] *= float(np.clip(blowout_weight, 0.0, 1.0))
    thin = (blow > 0.5).sum(axis=0) < 5
    if np.any(thin):
        blow[:, thin] = np.clip(base[:, thin], 0.0, None)
    blow_quotas = np.minimum(_quotas_from_minutes(rng, blow, total), n_steps)
    blow_picks = _schedule_substints(rng, blow_quotas, n_steps)

    out = np.empty((n_runs, 4, 3, n_sub, 5), dtype=np.int32)
    _write_picks(out, close_picks, pool, (0, 1), n_sub)
    _write_picks(out, blow_picks, pool, (2,), n_sub)
    return out


def _stabilize_star_quarters(
    rng: np.random.Generator,
    out: np.ndarray,
    base: np.ndarray,
    pool: np.ndarray,
    players: list[PlayerProjection],
    *,
    star_usage_min: float,
    star_blk_max: float,
) -> None:
    """Give a scorer his minute share of close and moderate quarters.

    An independent Gumbel can leave him off the floor all game while the
    minute line stays in the 30s. Each sim gets a quarter count with mean
    4 × minutes/48 in the close and moderate buckets. Blowouts stay on the
    Gumbel. The player who sits is a low-minute guard: shot-blockers and
    rebounders stay so starter blocks and boards do not jump. Draws are
    consumed only when this runs.
    """
    n_runs = out.shape[0]
    star_local: list[int] = []
    for local, player_index in enumerate(pool):
        player = players[int(player_index)]
        if float(player.rates.usage) < star_usage_min or float(player.minutes.mean) < 20.0:
            continue
        if float(player.rates.blk_rate) >= star_blk_max:
            continue
        if float(base[local].mean()) < 8.0:
            continue
        star_local.append(local)
    if not star_local:
        return
    local_of = {int(player_index): local for local, player_index in enumerate(pool)}
    protected = {int(pool[local]) for local in star_local}
    reb_cut = 0.20
    # Blowouts keep the Gumbel bench. Close and moderate get the minute share.
    buckets = [b for b in range(out.shape[2]) if b < 2]
    for local in star_local:
        pidx = int(pool[local])
        present = np.any(out == pidx, axis=-1)
        rate = np.clip(base[local] / 48.0, 0.0, 0.96)
        for bucket in buckets:
            on = present[:, :, bucket]
            quotas = np.floor(rate * 4.0).astype(np.int32)
            quotas += (rng.random(n_runs) < (rate * 4.0 - quotas)).astype(np.int32)
            counts = on.sum(axis=1).astype(np.int32)
            for run in np.flatnonzero(counts != quotas):
                need = int(quotas[run] - counts[run])
                minutes = base[:, run]
                if need > 0:
                    ranked: list[tuple[float, int, int]] = []
                    for period in np.flatnonzero(~on[run]):
                        best_slot = -1
                        best_min = 1.0e9
                        for slot, idx in enumerate(out[run, int(period), bucket]):
                            if int(idx) in protected:
                                continue
                            mate = players[int(pool[local_of[int(idx)]])]
                            if float(mate.rates.blk_rate) >= star_blk_max:
                                continue
                            if float(mate.rates.dreb_rate) >= reb_cut:
                                continue
                            played = float(minutes[local_of[int(idx)]])
                            if played < best_min:
                                best_min = played
                                best_slot = slot
                        if best_slot >= 0:
                            ranked.append((best_min, int(period), best_slot))
                    ranked.sort()
                    for _, period, slot in ranked[:need]:
                        out[run, period, bucket, slot] = pidx
                        on[run, period] = True
                else:
                    ranked_out: list[tuple[float, int, int]] = []
                    for period in np.flatnonzero(on[run]):
                        row = {int(idx) for idx in out[run, int(period), bucket]}
                        best_local = -1
                        best_min = -1.0
                        for cand, cand_idx in local_of.items():
                            if cand in protected or cand in row:
                                continue
                            played = float(minutes[cand_idx])
                            if played > best_min:
                                best_min = played
                                best_local = cand_idx
                        if best_local >= 0:
                            ranked_out.append((best_min, int(period), best_local))
                    ranked_out.sort(reverse=True)
                    for _, period, repl in ranked_out[: -need]:
                        slots = np.flatnonzero(out[run, period, bucket] == pidx)
                        if len(slots) == 0:
                            continue
                        out[run, period, bucket, int(slots[0])] = int(pool[repl])
                        on[run, period] = False


def _empty_trace(n_runs: int) -> dict[str, np.ndarray]:
    """Extra columns are filled only for the traced run. No RNG lives here."""
    return {
        "kind": np.zeros(n_runs, dtype=np.int8),
        "shooter": np.full(n_runs, -1, dtype=np.int32),
        "passer": np.full(n_runs, -1, dtype=np.int32),
        "points": np.zeros(n_runs, dtype=np.float32),
        "zone": np.full(n_runs, -1, dtype=np.int8),
        "shot_made": np.full(n_runs, -1, dtype=np.int8),
        "fta": np.zeros(n_runs, dtype=np.int8),
        "ftm": np.zeros(n_runs, dtype=np.int8),
        "rebounder": np.full(n_runs, -1, dtype=np.int32),
        "reb_side": np.zeros(n_runs, dtype=np.int8),
        "stealer": np.full(n_runs, -1, dtype=np.int32),
        "turnover": np.full(n_runs, -1, dtype=np.int32),
    }


def _game_clock(period: int, clock_remaining: float) -> str:
    """Clock left in the current period, ``M:SS``."""
    if period <= 4:
        remain = float(clock_remaining) - (4 - period) * PERIOD_SECONDS
    else:
        remain = float(clock_remaining)
    remain = max(0, int(round(remain)))
    return f"{remain // 60}:{remain % 60:02d}"


def _id_name(
    index: int,
    player_ids: np.ndarray,
    player_names: list[str],
) -> tuple[int | None, str | None]:
    if index < 0:
        return None, None
    return int(player_ids[index]), player_names[index]


def _lineup_ids(slots: np.ndarray, player_ids: np.ndarray) -> list[int]:
    return [int(player_ids[int(slot)]) for slot in slots]


def _event_from_trace(
    trace: dict[str, np.ndarray],
    run_index: int,
    *,
    period: int,
    clock_remaining: float,
    offense_home: bool,
    home_abbr: str,
    away_abbr: str,
    player_ids: np.ndarray,
    player_names: list[str],
    home_lineup: np.ndarray,
    away_lineup: np.ndarray,
    home_pts: int,
    away_pts: int,
) -> PossessionEvent | None:
    """Build one possession record from the traced row. Does not touch RNG."""
    kind = int(trace["kind"][run_index])
    if kind == 0:
        return None
    shooter_i = int(trace["shooter"][run_index])
    passer_i = int(trace["passer"][run_index])
    rebounder_i = int(trace["rebounder"][run_index])
    stealer_i = int(trace["stealer"][run_index])
    turnover_i = int(trace["turnover"][run_index])
    shooter_id, shooter_name = _id_name(shooter_i, player_ids, player_names)
    passer_id, passer_name = _id_name(passer_i, player_ids, player_names)
    rebounder_id, rebounder_name = _id_name(rebounder_i, player_ids, player_names)
    stealer_id, stealer_name = _id_name(stealer_i, player_ids, player_names)
    turnover_id, turnover_name = _id_name(turnover_i, player_ids, player_names)
    zone_i = int(trace["zone"][run_index])
    shot_zone = ZONES[zone_i] if 0 <= zone_i < len(ZONES) else None
    made_code = int(trace["shot_made"][run_index])
    shot_made = None if made_code < 0 else bool(made_code)
    shot_value = None
    if shot_zone is not None:
        shot_value = 3 if float(_ZONE_POINTS[zone_i]) >= 2.5 else 2
    reb_code = int(trace["reb_side"][run_index])
    rebound = {1: "off", 2: "def"}.get(reb_code)
    return PossessionEvent(
        period=period,
        clock_remaining=clock_remaining,
        offense_home=offense_home,
        outcome=OUTCOME_NAMES.get(kind, "unknown"),
        shooter_id=shooter_id,
        passer_id=passer_id,
        points=int(round(float(trace["points"][run_index]))),
        home_pts=home_pts,
        away_pts=away_pts,
        game_clock=_game_clock(period, clock_remaining),
        shooter_name=shooter_name,
        passer_name=passer_name,
        offense_abbr=home_abbr if offense_home else away_abbr,
        shot_zone=shot_zone,
        shot_value=shot_value,
        shot_made=shot_made,
        fta=int(trace["fta"][run_index]),
        ftm=int(trace["ftm"][run_index]),
        rebounder_id=rebounder_id,
        rebounder_name=rebounder_name,
        rebound=rebound,
        stealer_id=stealer_id,
        stealer_name=stealer_name,
        turnover_id=turnover_id,
        turnover_name=turnover_name,
        home_lineup=_lineup_ids(home_lineup, player_ids),
        away_lineup=_lineup_ids(away_lineup, player_ids),
    )


def _pack_lineup_defense(
    packed: dict[str, np.ndarray],
    players: list[PlayerProjection],
    projection: GameProjection,
    cfg: dict,
) -> None:
    """Attach shrunk on-court factors only when the flag is on.

    A missing key leaves possession math unchanged, including for a worker
    whose projection was built before this field existed.
    """
    context = cfg.get("context") or {}
    if not context.get("lineup_defense_enabled"):
        return
    rows = getattr(projection, "lineup_defense", None) or {}
    if not rows:
        return
    n_players = len(players)
    tov = np.zeros(n_players, dtype=float)
    ts = np.zeros(n_players, dtype=float)
    reb = np.zeros(n_players, dtype=float)
    for index, player in enumerate(players):
        row = rows.get(int(player.player_id))
        if row is None:
            continue
        tov[index], ts[index], reb[index] = float(row[0]), float(row[1]), float(row[2])
    base_tov = np.zeros(n_players, dtype=float)
    base_ts = np.zeros(n_players, dtype=float)
    base_reb = np.zeros(n_players, dtype=float)
    baselines = getattr(projection, "lineup_defense_baseline", None) or {}
    for index, player in enumerate(players):
        base = baselines.get(player.home_away)
        if base is None:
            continue
        base_tov[index], base_ts[index], base_reb[index] = (
            float(base[0]),
            float(base[1]),
            float(base[2]),
        )
    packed["lineup_tov"] = tov
    packed["lineup_ts"] = ts
    packed["lineup_reb"] = reb
    packed["lineup_tov_base"] = base_tov
    packed["lineup_ts_base"] = base_ts
    packed["lineup_reb_base"] = base_reb
    packed["lineup_weight"] = float(context.get("lineup_defense_weight", 1.0))


def _lineup_possession_adjustments(
    packed: dict[str, np.ndarray],
    def_lineups: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Steal delta, dead-ball turnover delta, FG multiplier, ORB multiplier."""
    n_runs = def_lineups.shape[0]
    if packed.get("lineup_tov") is None:
        return (
            np.zeros(n_runs),
            np.zeros(n_runs),
            np.ones(n_runs),
            np.ones(n_runs),
        )

    def _residual(values_key: str, base_key: str) -> np.ndarray:
        values = packed[values_key][def_lineups].sum(axis=1)
        baseline = packed[base_key][def_lineups[:, 0]]
        return values - 5.0 * baseline

    return lineup_adjustments(
        _residual("lineup_tov", "lineup_tov_base"),
        _residual("lineup_ts", "lineup_ts_base"),
        _residual("lineup_reb", "lineup_reb_base"),
        float(packed.get("lineup_weight", 1.0)),
    )


def _vector_possession(
    rng: np.random.Generator,
    packed: dict[str, np.ndarray],
    home_lineups: np.ndarray,
    away_lineups: np.ndarray,
    offense_home: np.ndarray,
    active: np.ndarray,
    pts: np.ndarray,
    reb: np.ndarray,
    ast: np.ndarray,
    fg3m: np.ndarray,
    stl: np.ndarray,
    blk: np.ndarray,
    tov: np.ndarray,
    home_hot: np.ndarray | None = None,
    away_hot: np.ndarray | None = None,
    player_hot: np.ndarray | None = None,
    player_usage: np.ndarray | None = None,
    home_pts: np.ndarray | None = None,
    away_pts: np.ndarray | None = None,
    period_idx: np.ndarray | None = None,
    progress: np.ndarray | None = None,
    close_thr: float = 6.0,
    intentional_foul_prob: float = 0.0,
    fill_trace: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, np.ndarray] | None]:
    """Return (home_delta, away_delta, next_offense_home, ended, trace).

    ``ended`` is True when the possession ending counts against pace (not OREB).
    ``trace`` is filled only when ``fill_trace`` is True (single-run logging).
    """
    n_runs = active.shape[0]
    home_delta = np.zeros(n_runs)
    away_delta = np.zeros(n_runs)
    next_offense_home = offense_home.copy()
    ended = np.zeros(n_runs, dtype=bool)
    trace = _empty_trace(n_runs) if fill_trace else None
    if not np.any(active):
        return home_delta, away_delta, next_offense_home, ended, trace

    off_lineups = np.where(offense_home[:, None], home_lineups, away_lineups)
    def_lineups = np.where(offense_home[:, None], away_lineups, home_lineups)
    steal_delta, tov_delta, fg_mult, orb_mult = _lineup_possession_adjustments(
        packed, def_lineups
    )

    # Late-game intentional foul: trailing defense fouls leading offense to
    # stop the clock (2 FT, then possession flips to the fouling team).
    is_int_foul = np.zeros(n_runs, dtype=bool)
    if (
        intentional_foul_prob > 0
        and home_pts is not None
        and away_pts is not None
        and period_idx is not None
        and progress is not None
    ):
        margin = home_pts - away_pts
        # Offense is leading (defense trailing) in a close Q4 late game.
        offense_leading = np.where(offense_home, margin > 0, margin < 0)
        abs_m = np.abs(margin)
        eligible = (
            active
            & (period_idx >= 3)
            & (progress >= 0.85)
            & offense_leading
            & (abs_m > 0)
            & (abs_m <= close_thr + 2.0)
        )
        is_int_foul = eligible & (rng.random(n_runs) < intentional_foul_prob)
        if np.any(is_int_foul):
            # Foul the best FT shooter among the five on offense.
            ft_w = np.clip(packed["ft_pct"][off_lineups], 0.4, 0.95)
            slot = _weighted_choice(rng, ft_w)
            users = off_lineups[np.arange(n_runs), slot]
            ft_pct = np.clip(packed["ft_pct"][users], 0.4, 0.95)
            made = np.zeros(n_runs)
            idx = np.flatnonzero(is_int_foul)
            made[idx] = rng.binomial(2, ft_pct[idx])
            np.add.at(pts, (users[is_int_foul], idx), made[is_int_foul])
            _credit_attempts(packed, "fta_count", users, is_int_foul, 2.0)
            home_delta = np.where(is_int_foul & offense_home, made, home_delta)
            away_delta = np.where(is_int_foul & ~offense_home, made, away_delta)
            next_offense_home[is_int_foul] = ~offense_home[is_int_foul]
            ended[is_int_foul] = True
            if trace is not None:
                trace["kind"][is_int_foul] = OUTCOME_INT_FOUL
                trace["shooter"][is_int_foul] = users[is_int_foul]
                trace["points"][is_int_foul] = made[is_int_foul]
                trace["fta"][is_int_foul] = 2
                trace["ftm"][is_int_foul] = made[is_int_foul]

    remaining_after_foul = active & ~is_int_foul
    if not np.any(remaining_after_foul):
        return home_delta, away_delta, next_offense_home, ended, trace

    # Steal. Per-player rates are stl/def_poss; summing five on-court rates
    # Scale on-court steal-rate sum toward league ~8.4 STL / 100 possessions.
    # P(steal) from raw rates; who-gets-it blends raw with on-court mean so
    # high-rate bench specialists do not soak starter STL share (team STL fixed).
    stl_w = packed["stl_rate"][def_lineups]
    # Base steal chance is unchanged when lineup defense is off (steal_delta is 0).
    # A negative residual lowers that chance. A positive residual is a second
    # event, credited below by raw steal rate, so the base 30/70 blend stays.
    stl_prob = np.clip(stl_w.sum(axis=1) * 0.88, 0.0, 0.100)
    if packed.get("lineup_tov") is not None:
        stl_prob = np.clip(stl_prob + np.minimum(steal_delta, 0.0), 0.0, 0.100)
    is_stl = remaining_after_foul & (rng.random(n_runs) < stl_prob)
    if np.any(is_stl):
        raw_w = np.maximum(stl_w[is_stl], 1e-8)
        mean_w = raw_w.mean(axis=1, keepdims=True)
        raw_frac = float(packed.get("stl_credit_raw_weight", 1.0))
        credit_w = raw_frac * raw_w + (1.0 - raw_frac) * mean_w
        stl_scale = packed.get("stl_scale")
        if stl_scale is not None:
            # Who records the steal. The steal probability above stays the
            # unscaled on-court sum, so the team total does not follow the scale.
            credit_w = credit_w * np.asarray(stl_scale, dtype=float)[def_lineups[is_stl]]
        pick = _weighted_choice(rng, credit_w)
        runners = np.flatnonzero(is_stl)
        players = def_lineups[is_stl, pick]
        np.add.at(stl, (players, runners), 1)
        # Credited as a turnover on the offense as well.
        usage_w_tmp = _usage_weights(packed, off_lineups, player_usage, n_runs)
        user_slot_tmp = _weighted_choice(rng, usage_w_tmp)
        users_tmp = off_lineups[np.arange(n_runs), user_slot_tmp]
        np.add.at(tov, (users_tmp[is_stl], runners), 1)
        next_offense_home[is_stl] = ~offense_home[is_stl]
        ended[is_stl] = True
        if trace is not None:
            trace["kind"][is_stl] = OUTCOME_STEAL
            trace["shooter"][is_stl] = users_tmp[is_stl]
            trace["turnover"][is_stl] = users_tmp[is_stl]
            trace["stealer"][is_stl] = players

    # Extra steals from a turnover-forcing lineup. Drawn only when the flag is
    # on, so the off path does not consume an extra random number.
    if packed.get("lineup_tov") is not None:
        extra_p = np.clip(np.maximum(steal_delta, 0.0), 0.0, 0.04)
        is_extra = remaining_after_foul & ~is_stl & (rng.random(n_runs) < extra_p)
        if np.any(is_extra):
            raw_w = np.maximum(stl_w[is_extra], 1e-8)
            pick = _weighted_choice(rng, raw_w)
            runners = np.flatnonzero(is_extra)
            players = def_lineups[is_extra, pick]
            np.add.at(stl, (players, runners), 1)
            usage_w_tmp = _usage_weights(packed, off_lineups, player_usage, n_runs)
            user_slot_tmp = _weighted_choice(rng, usage_w_tmp)
            users_tmp = off_lineups[np.arange(n_runs), user_slot_tmp]
            np.add.at(tov, (users_tmp[is_extra], runners), 1)
            next_offense_home[is_extra] = ~offense_home[is_extra]
            ended[is_extra] = True
            is_stl = is_stl | is_extra
            if trace is not None:
                trace["kind"][is_extra] = OUTCOME_STEAL
                trace["shooter"][is_extra] = users_tmp[is_extra]
                trace["turnover"][is_extra] = users_tmp[is_extra]
                trace["stealer"][is_extra] = players

    remaining = active & ~is_stl & ~is_int_foul
    if not np.any(remaining):
        return home_delta, away_delta, next_offense_home, ended, trace

    usage_w = _usage_weights(packed, off_lineups, player_usage, n_runs)
    user_slot = _weighted_choice(rng, usage_w)
    users = off_lineups[np.arange(n_runs), user_slot]

    # Non-steal turnover (stl path already handled)
    if packed.get("lineup_tov") is not None:
        tov_prob = np.clip(packed["tov_rate"][users] + tov_delta, 0.0, 0.35)
    else:
        tov_prob = np.clip(packed["tov_rate"][users], 0.02, 0.30)
    is_tov = remaining & (rng.random(n_runs) < tov_prob)
    if np.any(is_tov):
        runners = np.flatnonzero(is_tov)
        np.add.at(tov, (users[is_tov], runners), 1)
        next_offense_home[is_tov] = ~offense_home[is_tov]
        ended[is_tov] = True
        if trace is not None:
            trace["kind"][is_tov] = OUTCOME_TOV
            trace["shooter"][is_tov] = users[is_tov]
            trace["turnover"][is_tov] = users[is_tov]

    remaining = remaining & ~is_tov
    if not np.any(remaining):
        return home_delta, away_delta, next_offense_home, ended, trace

    # Rare non-shooting foul / bonus FT trip (no FGA). Most FTA come from
    # shooting fouls attached to an FGA below.
    bonus_ft_prob = np.clip(packed["ft_rate"][users] / 2.15 * 0.20, 0.0, 0.08)
    is_bonus_ft = remaining & (rng.random(n_runs) < bonus_ft_prob)
    if np.any(is_bonus_ft):
        fta = np.where(rng.random(n_runs) < 0.85, 2, 3)
        ft_pct = np.clip(packed["ft_pct"][users], 0.4, 0.95)
        made = np.zeros(n_runs)
        idx = np.flatnonzero(is_bonus_ft)
        made[idx] = rng.binomial(fta[idx], ft_pct[idx])
        np.add.at(pts, (users[is_bonus_ft], idx), made[is_bonus_ft])
        _credit_attempts(packed, "fta_count", users, is_bonus_ft, fta)
        home_delta = np.where(is_bonus_ft & offense_home, made, home_delta)
        away_delta = np.where(is_bonus_ft & ~offense_home, made, away_delta)
        next_offense_home[is_bonus_ft] = ~offense_home[is_bonus_ft]
        ended[is_bonus_ft] = True
        if trace is not None:
            trace["kind"][is_bonus_ft] = OUTCOME_BONUS_FT
            trace["shooter"][is_bonus_ft] = users[is_bonus_ft]
            trace["points"][is_bonus_ft] = made[is_bonus_ft]
            trace["fta"][is_bonus_ft] = fta[is_bonus_ft]
            trace["ftm"][is_bonus_ft] = made[is_bonus_ft]

    remaining = remaining & ~is_bonus_ft
    if not np.any(remaining):
        return home_delta, away_delta, next_offense_home, ended, trace

    # Shot zone
    # Everyone who reaches a shot, including blocks, has taken a field-goal attempt.
    _credit_attempts(packed, "fga_count", users, remaining, 1.0)
    zone_share = packed["zone_share"][users]  # (n_runs, 6)
    zone_i = _weighted_choice(rng, zone_share)
    fg_pct = packed["zone_fg"][users, zone_i]
    # Primary defender (position/minutes affinity) adjusts make% by zone family.
    if "def_fg_factor" in packed and "position_code" in packed:
        def_slots = _primary_defender_slots(
            rng,
            off_lineups=off_lineups,
            def_lineups=def_lineups,
            user_slot=user_slot,
            position_code=packed["position_code"],
            remaining=remaining,
            guard_share=packed.get("guard_share"),
            matchup_share=packed.get("matchup_share"),
            off_bucket=packed.get("off_bucket"),
        )
        defenders = def_lineups[np.arange(n_runs), def_slots]
        is_three = zone_i >= 3
        def_factor = np.where(
            is_three,
            packed["def_fg3_factor"][defenders],
            packed["def_fg_factor"][defenders],
        )
        weight = float(packed.get("defender_impact_weight", 0.55))
        # Blend toward 1.0 so matchup defense is a soft overlay on team defense.
        def_factor = 1.0 + weight * (def_factor - 1.0)
        fg_pct = fg_pct * def_factor
        if "help_fg_mean" in packed:
            on_court = np.where(
                is_three[:, None],
                packed["def_fg3_factor"][def_lineups],
                packed["def_fg_factor"][def_lineups],
            )
            team_mean = np.where(
                is_three,
                packed["help_fg3_mean"][def_lineups[:, 0]],
                packed["help_fg_mean"][def_lineups[:, 0]],
            )
            fg_pct = fg_pct * _help_make_factor(
                on_court,
                def_slots,
                team_mean,
                help_weight=float(packed.get("help_defense_weight", 0.35)),
            )
    fg_pct = fg_pct * fg_mult
    if home_hot is not None and away_hot is not None:
        hot = np.where(offense_home, home_hot, away_hot)
        fg_pct = fg_pct * hot
    if player_hot is not None:
        # Per-player tonight shooting draw (negative-binomial-like overdispersion).
        fg_pct = fg_pct * player_hot[users, np.arange(n_runs)]
    make_scale = packed.get("fg_make_scale")
    if make_scale is not None:
        fg_pct = fg_pct * make_scale[users]
    fg_pct = np.clip(fg_pct, 0.15, 0.85)
    # Shooting-foul rate from expected FTA/use (≈2 FTA per foul on average).
    shoot_foul_prob = np.clip(packed["ft_rate"][users] / 2.05 * 0.80, 0.02, 0.35)
    ft_pct = np.clip(packed["ft_pct"][users], 0.4, 0.95)

    blk_w = packed["blk_rate"][def_lineups]
    # RA shots are blocked more often; keep team BLK near ~4.9 / game.
    blk_scale = np.where(zone_i == 0, 1.45, 0.88)
    blk_prob = np.clip(blk_w.sum(axis=1) * blk_scale, 0.0, 0.085)
    is_blk = remaining & (rng.random(n_runs) < blk_prob)
    if np.any(is_blk):
        # Soften who-gets-block: blend rates with on-court mean so starter BLK
        # share stays near actual (±3%) while team BLK totals stay put.
        raw_w = np.maximum(blk_w[is_blk], 1e-8)
        mean_w = raw_w.mean(axis=1, keepdims=True)
        blk_raw = float(packed.get("blk_credit_raw_weight", 0.35))
        credit_w = blk_raw * raw_w + (1.0 - blk_raw) * mean_w
        blk_scale = packed.get("blk_scale")
        if blk_scale is not None:
            # Who records the block. The block probability above stays the
            # unscaled on-court sum, so the team total does not follow the scale.
            credit_w = credit_w * np.asarray(blk_scale, dtype=float)[def_lineups[is_blk]]
        pick = _weighted_choice(rng, credit_w)
        runners = np.flatnonzero(is_blk)
        players = def_lineups[is_blk, pick]
        np.add.at(blk, (players, runners), 1)

    is_make = remaining & ~is_blk & (rng.random(n_runs) < fg_pct)
    # Miss path: block or natural miss -> rebound (unless shooting foul on the miss).
    is_miss = remaining & ~is_make
    is_foul = remaining & ~is_blk & (rng.random(n_runs) < shoot_foul_prob)

    if np.any(is_make):
        points = _ZONE_POINTS[zone_i]
        runners = np.flatnonzero(is_make)
        np.add.at(pts, (users[is_make], runners), points[is_make])
        threes = is_make & (points == 3.0)
        if np.any(threes):
            np.add.at(fg3m, (users[threes], np.flatnonzero(threes)), 1)
        # And-one
        and_one = is_make & is_foul
        if np.any(and_one):
            ao_made = np.zeros(n_runs)
            ao_idx = np.flatnonzero(and_one)
            ao_made[ao_idx] = rng.binomial(1, ft_pct[ao_idx])
            np.add.at(pts, (users[and_one], ao_idx), ao_made[and_one])
            _credit_attempts(packed, "fta_count", users, and_one, 1.0)
            points = points + ao_made
        home_delta = np.where(is_make & offense_home, points, home_delta)
        away_delta = np.where(is_make & ~offense_home, points, away_delta)
        # Assists: ast_rate = historical AST / teammate FGM while on court.
        # On a make, P(assisted) ≈ sum of on-court non-shooter rates; the passer
        # is drawn weighted by those rates (not a uniform random teammate).
        passer_idx = _credit_assists(
            rng,
            is_make=is_make,
            off_lineups=off_lineups,
            user_slot=user_slot,
            packed=packed,
            ast=ast,
        )
        next_offense_home[is_make] = ~offense_home[is_make]
        ended[is_make] = True
        if trace is not None:
            # points may include and-one; zone points decide 2 vs 3 label.
            zone_pts = _ZONE_POINTS[zone_i]
            trace["kind"][is_make & (zone_pts < 2.5)] = OUTCOME_MAKE_2
            trace["kind"][is_make & (zone_pts >= 2.5)] = OUTCOME_MAKE_3
            trace["shooter"][is_make] = users[is_make]
            trace["points"][is_make] = points[is_make]
            trace["zone"][is_make] = zone_i[is_make]
            trace["shot_made"][is_make] = 1
            if np.any(and_one):
                trace["fta"][and_one] = 1
                trace["ftm"][and_one] = ao_made[and_one]
            if passer_idx is not None:
                assisted = passer_idx >= 0
                trace["passer"][assisted] = passer_idx[assisted]

    # Shooting foul on a miss: FTs, no rebound.
    foul_miss = is_miss & is_foul
    if np.any(foul_miss):
        fta = np.where(_ZONE_POINTS[zone_i] >= 3.0, 3, 2)
        made = np.zeros(n_runs)
        idx = np.flatnonzero(foul_miss)
        made[idx] = rng.binomial(fta[idx], ft_pct[idx])
        np.add.at(pts, (users[foul_miss], idx), made[foul_miss])
        _credit_attempts(packed, "fta_count", users, foul_miss, fta)
        home_delta = np.where(foul_miss & offense_home, made, home_delta)
        away_delta = np.where(foul_miss & ~offense_home, made, away_delta)
        next_offense_home[foul_miss] = ~offense_home[foul_miss]
        ended[foul_miss] = True
        if trace is not None:
            trace["kind"][foul_miss] = OUTCOME_FOUL_FT
            trace["shooter"][foul_miss] = users[foul_miss]
            trace["points"][foul_miss] = made[foul_miss]
            trace["zone"][foul_miss] = zone_i[foul_miss]
            trace["shot_made"][foul_miss] = 0
            trace["fta"][foul_miss] = fta[foul_miss]
            trace["ftm"][foul_miss] = made[foul_miss]

    live_miss = is_miss & ~is_foul
    if np.any(live_miss):
        o_raw = packed["oreb"][off_lineups]
        d_raw = packed["dreb"][def_lineups]
        # ORB% from raw rates (team total). Who-gets-it uses powered weights so
        # elite rebounders keep historical share of player boards.
        p_orb = np.clip(
            o_raw.sum(axis=1) / (o_raw.sum(axis=1) + d_raw.sum(axis=1) + 1e-9),
            0.05,
            0.40,
        )
        p_orb = np.clip(p_orb * orb_mult, 0.05, 0.40)
        power = float(packed.get("reb_share_power", 1.0))
        o_w = np.power(np.maximum(o_raw, 0.0), power)
        d_w = np.power(np.maximum(d_raw, 0.0), power)
        reb_scale = packed.get("reb_scale")
        if reb_scale is not None:
            # Credit only. Offensive-rebound probability and the team leak
            # stay on the raw rates, so team boards do not move with the scale.
            weights = np.asarray(reb_scale, dtype=float)
            o_w = o_w * weights[off_lineups]
            d_w = d_w * weights[def_lineups]
        is_orb = live_miss & (rng.random(n_runs) < p_orb)
        is_drb = live_miss & ~is_orb
        if trace is not None:
            trace["zone"][live_miss] = zone_i[live_miss]
            trace["shot_made"][live_miss] = 0
            trace["reb_side"][is_orb] = 1
            trace["reb_side"][is_drb] = 2
        # Team rebounds: possession flips/continues like a player board, but no
        # box-score credit. Matches ~7% of misses that never land on a player.
        team_reb_rate = float(packed.get("team_reb_rate", 0.073))
        is_team_reb = live_miss & (rng.random(n_runs) < team_reb_rate)
        credit_orb = is_orb & ~is_team_reb
        credit_drb = is_drb & ~is_team_reb
        if np.any(credit_orb):
            pick = _weighted_choice(rng, o_w[credit_orb])
            runners = np.flatnonzero(credit_orb)
            players = off_lineups[credit_orb, pick]
            np.add.at(reb, (players, runners), 1)
            if trace is not None:
                trace["rebounder"][credit_orb] = players
        if np.any(is_orb):
            next_offense_home[is_orb] = offense_home[is_orb]
            # OREB: possession continues — do NOT mark ended.
            if trace is not None:
                trace["kind"][is_orb] = OUTCOME_OREB
                trace["shooter"][is_orb] = users[is_orb]
        if np.any(credit_drb):
            pick = _weighted_choice(rng, d_w[credit_drb])
            runners = np.flatnonzero(credit_drb)
            players = def_lineups[credit_drb, pick]
            np.add.at(reb, (players, runners), 1)
            if trace is not None:
                trace["rebounder"][credit_drb] = players
        if np.any(is_drb):
            next_offense_home[is_drb] = ~offense_home[is_drb]
            ended[is_drb] = True
            if trace is not None:
                trace["kind"][is_drb] = OUTCOME_DREB
                trace["shooter"][is_drb] = users[is_drb]

    return home_delta, away_delta, next_offense_home, ended, trace


def _credit_assists(
    rng: np.random.Generator,
    *,
    is_make: np.ndarray,
    off_lineups: np.ndarray,
    user_slot: np.ndarray,
    packed: dict[str, np.ndarray],
    ast: np.ndarray,
) -> np.ndarray | None:
    """Credit the passer on assisted makes.

    Prefer the passer→shooter assist network when available for the shooter;
    otherwise fall back to on-court ``ast_rate`` weights. P(assisted) still
    uses the scaled sum of on-court non-shooter rates so team AST level stays
    calibrated.

    Returns per-run passer player-index (-1 if none).
    """
    n_runs = off_lineups.shape[0]
    passer_idx = np.full(n_runs, -1, dtype=np.int32)
    if not np.any(is_make):
        return passer_idx
    # Baseline: on-court ast_rate (historical AST / teammate FGM).
    rates = packed["ast_rate"][off_lineups].copy()
    rates[np.arange(n_runs), user_slot] = 0.0
    # Prefer passer→shooter network weights when the matrix has mass for the
    # on-court passer against this shooter.
    matrix = packed.get("assist_matrix")
    if matrix is not None and np.any(matrix):
        shooters = off_lineups[np.arange(n_runs), user_slot]
        # network_w[run, slot] = matrix[lineup_player, shooter]
        network_w = matrix[off_lineups, shooters[:, None]]
        network_w[np.arange(n_runs), user_slot] = 0.0
        net_sum = network_w.sum(axis=1, keepdims=True)
        has_net = net_sum[:, 0] > 0
        # Scale network to the same total mass as ast_rate, then soft-blend so
        # creators keep volume while who→whom edges reshape the passer.
        rate_sum = rates.sum(axis=1, keepdims=True)
        scaled = np.where(
            net_sum > 0,
            network_w * (rate_sum / np.maximum(net_sum, 1e-9)),
            rates,
        )
        alpha = 0.35
        blended = (1.0 - alpha) * rates + alpha * scaled
        rates = np.where(has_net[:, None], blended, rates)
    ast_scale = packed.get("ast_scale")
    if ast_scale is not None:
        # Who records the assist. P(assisted) below stays on the unscaled sum.
        rates = rates * np.asarray(ast_scale, dtype=float)[off_lineups]
    # P(assisted) from ast_rate sums so team AST volume stays calibrated.
    p_rates = packed["ast_rate"][off_lineups].copy()
    p_rates[np.arange(n_runs), user_slot] = 0.0
    p_totals = p_rates[is_make].sum(axis=1)
    scale = float(packed.get("assist_p_scale", 1.0))
    make_idx = np.flatnonzero(is_make)
    do_ast = rng.random(make_idx.shape[0]) < np.clip(p_totals * scale, 0.0, 1.0)
    if not np.any(do_ast):
        return passer_idx
    pick = _weighted_choice(rng, rates[is_make][do_ast])
    runners = make_idx[do_ast]
    players = off_lineups[runners, pick]
    np.add.at(ast, (players, runners), 1)
    passer_idx[runners] = players
    return passer_idx


def _weighted_choice(rng: np.random.Generator, weights: np.ndarray) -> np.ndarray:
    """weights shape (n, k) -> index in 0..k-1 per row."""
    clipped = np.clip(weights, 0.0, None)
    totals = clipped.sum(axis=1, keepdims=True)
    safe = np.where(totals > 0, clipped / totals, 1.0 / weights.shape[1])
    cdf = np.cumsum(safe, axis=1)
    u = rng.random(weights.shape[0])[:, None]
    return (u > cdf).sum(axis=1).astype(np.int32)
