"""Build per-game player projections from stored rates and injuries."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Sequence

from ingest.injuries import InjuryEntry, active_absences, minutes_caps
from ingest.rosters import (
    active_roster_player_ids,
    current_roster_player_ids,
    prior_season_label,
)
from nba_sim.schema import SEASON_TYPE_PRESEASON
from nba_sim.settings import Settings
from nba_sim.storage import is_isolated_season_type, read_rows

from projections.blend import (
    available_season_window,
    build_position_priors,
    load_player_meta,
    load_season_bundle,
    player_baseline_and_form,
)
from projections.context import (
    apply_league_efficiency_scale,
    apply_opponent_defense,
    apply_opponent_position_defense,
    apply_team_strength_and_hca,
    apply_tov_stl_league_scale,
    blended_team_pace_map,
    expected_possessions,
    kalman_blend_weight,
    league_env_as_of,
    league_environment_scales,
    league_strength,
    league_tov_stl_scales,
    league_zone_fg_pct,
    match_injury_player_ids,
    opponent_zone_fg_pct,
    position_defense_from_bundles,
    prior_strength_after_absences,
    redistribute_for_absences,
    rest_days_before,
    roster_team_strength,
    team_pace_map,
    team_strength_as_of,
    team_strength_map,
    zone_defense_from_bundles,
)
from projections.minutes import (
    MinutesProjection,
    allocate_team_minutes,
    apply_play_rotation,
    blend_return_base,
    late_season_game,
    depth_prior_minutes,
    effective_minutes_gap_close,
    minute_history,
    naive_last10_minutes,
    project_minutes,
    recent_minutes_detail,
    role_prior_bases,
    rotation_base_minutes,
    appearance_since_arrival,
    rotation_inputs,
)
from projections.rates import RateVector
from projections.game_state import GameStateModel, load_game_state_model
from projections.kalman import (
    KalmanTracker,
    make_kalman_tracker,
    prior_nets_from_strength,
    rest_hca_points,
)
from projections.rapm import RapmModel, load_rapm_model
from projections.referees import apply_referee_crew
from projections.tracking import apply_tracking_rates
from projections.travel import travel_pace_delta, travel_state
from projections.rotations import (
    RotationModel,
    expected_abs_margin_from_strength,
    load_rotation_model,
    redistribute_minutes_for_absences,
)


@dataclass
class PlayerProjection:
    player_id: int
    player_name: str
    team_id: int
    team_abbr: str
    opponent_team_id: int
    opponent_abbr: str
    home_away: str
    position: str | None
    started: bool
    rates: RateVector
    minutes: MinutesProjection
    expected_team_possessions: float
    rest_days: int
    status: str
    depth_rank: int = 99
    # Prior-season share of minutes guarding PG, SG, SF, PF, C. None = use position.
    guard_share: tuple[float, float, float, float, float] | None = None
    # Prior-season share of matchup seconds on (scorers, wings, bigs).
    matchup_share: tuple[float, float, float] | None = None
    # Who he is on offense tonight: scorer, wing, or big.
    offensive_bucket: str = "wing"


@dataclass
class GameProjection:
    season: str
    game_id: str
    game_date: date
    home_team_id: int
    away_team_id: int
    home_abbr: str
    away_abbr: str
    home_possessions: float
    away_possessions: float
    players: list[PlayerProjection]
    expected_abs_margin: float = 8.0
    rotation: RotationModel | None = None
    game_state: GameStateModel | None = None
    rapm: RapmModel | None = None
    # Effective minutes normalize_gap_close for this slate (early vs mid season).
    minutes_gap_close: float = 0.0
    # Passer→shooter assist counts: shooter_id → {passer_id: assists}.
    # Empty when assist_edges are missing; sim falls back to ast_rate.
    assist_network: dict[int, dict[int, float]] = field(default_factory=dict)
    # Defender id → FG% multiplier vs league (regressed; 1.0 = average).
    defender_fg_factor: dict[int, float] = field(default_factory=dict)
    defender_fg3_factor: dict[int, float] = field(default_factory=dict)
    # player_id → (dTOV, dTS, dREB), already shrunk. Empty unless the flag is on.
    lineup_defense: dict[int, tuple[float, float, float]] = field(default_factory=dict)
    # "H" / "A" → minutes-weighted mean of those three components.
    lineup_defense_baseline: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    # Recent game-total level. None leaves the possession sim's total as-is.
    target_total: float | None = None
    # Season net rating plus home court. None leaves the sim margin as-is.
    target_margin: float | None = None
    # Injury shift already added into the targets. Zero when the flag is off.
    injury_margin_delta: float = 0.0
    injury_total_delta: float = 0.0


@dataclass
class ProjectionCache:
    """Reuse priors / league defense across games that share the same as_of date."""

    as_of: date | None = None
    priors: dict | None = None
    meta: dict | None = None
    league_zones: dict[str, float] | None = None
    league_pos: dict[str, dict[str, float]] | None = None
    zone_by_team: dict[int, dict[str, float]] = field(default_factory=dict)
    pos_by_team: dict[int, dict[str, dict[str, float]]] = field(default_factory=dict)
    # Season roster stints — reused across the whole slate (not cleared on as_of).
    roster_rows_by_season: dict[str, list] = field(default_factory=dict)
    current_roster_rows: list | None = None
    # as_of-scoped indexes built once per date for all teams
    appearances_by_team: dict[int, dict[int, int]] | None = None
    last_team_by_player: dict[int, int] | None = None
    rotation: RotationModel | None = None
    game_state: GameStateModel | None = None
    rapm: RapmModel | None = None
    rapm_season: str | None = None
    kalman_tracker: KalmanTracker | None = None
    # Shared stint rows by season (loaded once; date-filtered by consumers).
    stint_rows_by_season: dict[str, list] = field(default_factory=dict)
    assist_edge_rows_by_season: dict[str, list] = field(default_factory=dict)
    defender_impact_by_season: dict[str, list] = field(default_factory=dict)
    matchup_shares_by_season: dict[str, dict[int, tuple[float, float, float]]] = field(
        default_factory=dict
    )
    prior_scorer_ids: dict[str, set[int]] = field(default_factory=dict)
    lineup_defense_by_season: dict[str, dict] = field(default_factory=dict)
    play_type_rows_by_season: dict[str, list] = field(default_factory=dict)
    play_type_context: object | None = None
    play_type_context_season: str | None = None
    bball_ctx: object | None = None
    bball_season: str | None = None
    referee_index: object | None = None
    referee_index_ready: bool = False
    schedule_by_season: dict[str, list] = field(default_factory=dict)
    team_result_rows: dict[str, list] = field(default_factory=dict)
    injury_ratings: dict | None = None
    injury_ratings_season: str | None = None
    injury_rotation: dict | None = None
    injury_rotation_season: str | None = None
    injury_log_rows: list | None = None
    usage_residual: dict[int, tuple[float, float]] | None = None
    usage_residual_as_of: date | None = None
    tracking_rows: list | None = None
    # Preseason box scores, by season then player. Regular-season logs never include them.
    preseason_by_season: dict[str, dict[int, list]] = field(default_factory=dict)
    season_appeared_as_of: date | None = None
    season_appeared_by_team: dict[int, set[int]] | None = None
    # Earliest positive-minute date per player. Not cleared on as_of: the
    # loaded bundles do not change during a slate.
    first_minute_by_player: dict[int, date] | None = None

    def players_with_prior_minutes(self, bundles: list, as_of: date) -> set[int]:
        """Players with a positive minute strictly before ``as_of``."""
        if self.first_minute_by_player is None:
            first: dict[int, date] = {}
            for bundle in bundles:
                for pid, rows in bundle.logs_by_player.items():
                    for row in rows:
                        if float(row.get("minutes") or 0.0) <= 0.0:
                            continue
                        when = row["game_date"]
                        if not isinstance(when, date):
                            when = date.fromisoformat(str(when)[:10])
                        prev = first.get(int(pid))
                        if prev is None or when < prev:
                            first[int(pid)] = when
            self.first_minute_by_player = first
        return {
            pid for pid, when in self.first_minute_by_player.items() if when < as_of
        }

    def reset_if_needed(self, as_of: date) -> None:
        if self.as_of != as_of:
            self.as_of = as_of
            self.priors = None
            self.meta = None
            self.league_zones = None
            self.league_pos = None
            self.zone_by_team.clear()
            self.pos_by_team.clear()
            self.appearances_by_team = None
            self.last_team_by_player = None
            self.usage_residual = None
            self.usage_residual_as_of = None
            self.season_appeared_as_of = None
            self.season_appeared_by_team = None
            # Keep rotation / game_state across as_of dates: priors are fit from
            # prior-season stints and re-fitting every slate date is too slow.

    def roster_rows(self, settings: Settings, season: str) -> list:
        if season not in self.roster_rows_by_season:
            self.roster_rows_by_season[season] = read_rows(settings, "team_rosters", season)
        return self.roster_rows_by_season[season]

    def current_rosters(self, settings: Settings, season: str) -> list:
        if self.current_roster_rows is None:
            self.current_roster_rows = read_rows(settings, "current_rosters", season)
        return self.current_roster_rows

    def preseason_index(self, settings: Settings, season: str) -> dict[int, list]:
        if season not in self.preseason_by_season:
            by_player: dict[int, list] = {}
            for row in read_rows(settings, "player_game_logs", season, season_type="Preseason"):
                by_player.setdefault(int(row["player_id"]), []).append(row)
            self.preseason_by_season[season] = by_player
        return self.preseason_by_season[season]

    def assist_edges(self, settings: Settings, season: str) -> list:
        if season not in self.assist_edge_rows_by_season:
            self.assist_edge_rows_by_season[season] = read_rows(
                settings, "assist_edges", season
            )
        return self.assist_edge_rows_by_season[season]

    def defender_impact(self, settings: Settings, season: str) -> list:
        if season not in self.defender_impact_by_season:
            self.defender_impact_by_season[season] = read_rows(
                settings, "defender_impact", season
            )
        return self.defender_impact_by_season[season]

    def play_types(self, settings: Settings, season: str) -> list:
        if season not in self.play_type_rows_by_season:
            try:
                self.play_type_rows_by_season[season] = read_rows(
                    settings, "play_types", season
                )
            except Exception:
                self.play_type_rows_by_season[season] = []
        return self.play_type_rows_by_season[season]

    def ensure_roster_indexes(self, bundles: list, as_of: date) -> None:
        if self.appearances_by_team is not None and self.last_team_by_player is not None:
            return
        appearances: dict[int, dict[int, int]] = {}
        last: dict[int, tuple[date, int]] = {}
        for bundle in bundles:
            for player_id, rows in bundle.logs_by_player.items():
                for row in rows:
                    game_date = row["game_date"]
                    if game_date >= as_of:
                        break  # logs are date-sorted
                    team_id = int(row["team_id"])
                    team_counts = appearances.setdefault(team_id, {})
                    team_counts[player_id] = team_counts.get(player_id, 0) + 1
                    prev = last.get(player_id)
                    if prev is None or game_date >= prev[0]:
                        last[player_id] = (game_date, team_id)
        self.appearances_by_team = appearances
        self.last_team_by_player = {pid: tid for pid, (_when, tid) in last.items()}

    def players_appeared_for_team(
        self,
        bundles: list,
        season: str,
        team_id: int,
        as_of: date,
    ) -> set[int]:
        """Players with a positive-minute game for this team this season, before tip."""
        if self.season_appeared_as_of != as_of or self.season_appeared_by_team is None:
            by_team: dict[int, set[int]] = {}
            for bundle in bundles:
                if getattr(bundle, "season", None) != season:
                    continue
                for player_id, rows in bundle.logs_by_player.items():
                    for row in rows:
                        if row["game_date"] >= as_of:
                            continue
                        if float(row.get("minutes") or 0.0) <= 0.0:
                            continue
                        by_team.setdefault(int(row["team_id"]), set()).add(int(player_id))
            self.season_appeared_as_of = as_of
            self.season_appeared_by_team = by_team
        return set((self.season_appeared_by_team or {}).get(team_id, ()))


def build_game_projections(
    settings: Settings,
    *,
    season: str,
    game_id: str,
    injuries: Sequence[InjuryEntry] | None = None,
    as_of: date | None = None,
    bundles: list | None = None,
    minutes_bundles: list | None = None,
    cache: ProjectionCache | None = None,
    season_type: str | None = None,
    minutes_recent_decay: float | None = None,
) -> GameProjection:
    """Project both teams for one schedule game using only data before as_of.

    ``season_type`` selects the schedule partition (e.g. Preseason). Rate
    blending always uses Regular Season history unless ``bundles`` overrides.
    When ``minutes_bundles`` is set (typically Preseason logs), minutes and
    rotation use those games instead of the rate bundles.
    """
    schedule = next(
        (
            row
            for row in read_rows(settings, "schedule", season, season_type=season_type)
            if row["game_id"] == game_id
        ),
        None,
    )
    if schedule is None:
        raise ValueError(f"game {game_id} not in schedule for {season}")
    game_date = schedule["game_date"]
    cutoff = as_of or game_date
    return _build(
        settings,
        season=season,
        game_id=str(schedule["game_id"]),
        game_date=game_date,
        home_team_id=int(schedule["home_team_id"]),
        away_team_id=int(schedule["away_team_id"]),
        home_abbr=str(schedule["home_abbr"]),
        away_abbr=str(schedule["away_abbr"]),
        injuries=list(injuries or []),
        as_of=cutoff,
        bundles=bundles,
        minutes_bundles=minutes_bundles,
        cache=cache,
        minutes_recent_decay=minutes_recent_decay,
        season_type=season_type,
    )


def build_slate_projections(
    settings: Settings,
    *,
    season: str,
    game_date: date,
    injuries: Sequence[InjuryEntry] | None = None,
) -> list[GameProjection]:
    games = [
        row
        for row in read_rows(settings, "schedule", season)
        if row["game_date"] == game_date
    ]
    return [
        build_game_projections(
            settings,
            season=season,
            game_id=str(row["game_id"]),
            injuries=injuries,
            as_of=game_date,
        )
        for row in sorted(games, key=lambda item: item["game_id"])
    ]


def _preseason_mpg(
    index: dict[int, list],
    *,
    player_id: int,
    team_id: int,
    as_of: date,
) -> tuple[float, int]:
    """Mean of the last preseason games before tip. Same team wins; any team is the fallback."""
    same: list[tuple[date, float]] = []
    other: list[tuple[date, float]] = []
    for row in index.get(player_id) or []:
        if row["game_date"] >= as_of:
            continue
        minutes = float(row.get("minutes") or 0.0)
        if minutes <= 0.0:
            continue
        bucket = same if int(row["team_id"]) == team_id else other
        bucket.append((row["game_date"], minutes))
    chosen = same or other
    if not chosen:
        return 0.0, 0
    chosen.sort(key=lambda item: item[0])
    recent = [minutes for _when, minutes in chosen[-8:]]
    return float(sum(recent) / len(recent)), len(recent)


def _matchup_share_map(cache: ProjectionCache, settings: Settings, season: str) -> dict[int, tuple[float, float, float]]:
    """Prior-season defender shares. Empty when that partition was not built."""
    from projections.tracking import prior_season

    label = prior_season(season)
    cached = cache.matchup_shares_by_season.get(label)
    if cached is not None:
        return cached
    mapping: dict[int, tuple[float, float, float]] = {}
    for row in read_rows(settings, "matchup_shares", label):
        mapping[int(row["defender_id"])] = (
            float(row["share_scorer"]),
            float(row["share_wing"]),
            float(row["share_big"]),
        )
    cache.matchup_shares_by_season[label] = mapping
    return mapping


def _prior_scorer_ids(cache: ProjectionCache, bundles: list, season: str) -> set[int]:
    """Who scored 18+ a game last year. Current-season form does not reclassify him."""
    from ingest.matchups import scorer_ids_from_logs
    from projections.tracking import prior_season

    label = prior_season(season)
    cached = cache.prior_scorer_ids.get(label)
    if cached is not None:
        return cached
    rows: list = []
    for bundle in bundles:
        if bundle.season != label:
            continue
        for logs in bundle.logs_by_player.values():
            rows.extend(logs)
    found = scorer_ids_from_logs(rows)
    cache.prior_scorer_ids[label] = found
    return found


def _build(
    settings: Settings,
    *,
    season: str,
    game_id: str,
    game_date: date,
    home_team_id: int,
    away_team_id: int,
    home_abbr: str,
    away_abbr: str,
    injuries: list[InjuryEntry],
    as_of: date,
    bundles: list | None = None,
    minutes_bundles: list | None = None,
    cache: ProjectionCache | None = None,
    minutes_recent_decay: float | None = None,
    season_type: str | None = None,
) -> GameProjection:
    config = settings.config
    finals_before = sum(
        1
        for row in read_rows(settings, "schedule", season)
        if row.get("status") == "final" and row["game_date"] < as_of
    )
    minutes_gap = effective_minutes_gap_close(
        current_season_games_before=finals_before,
        config=config,
    )
    if minutes_gap != float(config["minutes"].get("normalize_gap_close", 0.0)):
        minutes_cfg = dict(config["minutes"])
        minutes_cfg["normalize_gap_close"] = minutes_gap
        config = {**config, "minutes": minutes_cfg}
    # Copied so a March game cannot leave the bit on for the next tip.
    late_now = late_season_game(game_date, config)
    if bool(config["minutes"].get("late_season_active", False)) != late_now:
        minutes_cfg = dict(config["minutes"])
        minutes_cfg["late_season_active"] = late_now
        config = {**config, "minutes": minutes_cfg}
    seasons_back = list(config["blending"]["season_weights"]["seasons_back"])
    window = available_season_window(settings, season, seasons_back)
    if season not in window:
        window = [season] + window
    if bundles is None:
        bundles = [load_season_bundle(settings, label) for label in window]
    else:
        # Keep only the seasons in the blend window, preserving caller order.
        wanted = set(window)
        bundles = [bundle for bundle in bundles if bundle.season in wanted]
        if not bundles:
            bundles = [load_season_bundle(settings, label) for label in window]
    minute_source = minutes_bundles if minutes_bundles is not None else bundles
    min_decay = (
        float(minutes_recent_decay)
        if minutes_recent_decay is not None
        else float(config["minutes"].get("recent_decay", 0.0))
    )
    if cache is None:
        cache = ProjectionCache()
    cache.reset_if_needed(as_of)
    if cache.priors is None:
        cache.priors = build_position_priors(
            bundles,
            as_of=as_of,
            align_box_usage=bool(config["blending"].get("align_box_usage", False)),
            config=config,
        )
    if cache.meta is None:
        cache.meta = load_player_meta(bundles, as_of=as_of)
    priors = cache.priors
    meta = cache.meta
    # Ensure current-roster names/teams/positions exist for rookies and trades.
    # Live CommonTeamRoster wins over last-season log team for injury matching.
    if season == settings.current_season:
        for row in cache.current_rosters(settings, season):
            pid = int(row["player_id"])
            info = meta.setdefault(pid, {})
            info["player_name"] = str(row["player_name"])
            info["team_abbr"] = str(row.get("team_abbr") or info.get("team_abbr") or "")
            if row.get("position"):
                info["position"] = str(row["position"])
    injuries = match_injury_player_ids(injuries, meta)
    # Preseason: official PDF is empty — also mark roster players who sat out
    # every team preseason game unless overrides.yaml says available.
    if is_isolated_season_type(season_type) or season_type == SEASON_TYPE_PRESEASON:
        injuries = _merge_preseason_sitouts(
            settings,
            season=season,
            game_date=game_date,
            home_team_id=home_team_id,
            away_team_id=away_team_id,
            injuries=injuries,
            cache=cache,
            meta=meta,
        )
    injury_by_id = {
        int(entry.player_id): entry
        for entry in injuries
        if entry.player_id is not None and entry.game_date == game_date
    }
    caps = minutes_caps(injuries)
    out_ids = {
        int(entry.player_id)
        for entry in active_absences(injuries)
        if entry.player_id is not None and entry.game_date == game_date
    }

    prior_label_for_pace = prior_season_label(season)
    prior_pace = team_pace_map(settings, prior_label_for_pace) if prior_label_for_pace else {}
    if not prior_pace:
        for bundle in bundles:
            prior_pace.update(team_pace_map(settings, bundle.season))
    ctx_cfg = config.get("context") or {}
    early_games = float(ctx_cfg.get("league_env_early_season_games", 25.0))
    n_curr_finals = 0.0
    if bool(ctx_cfg.get("league_env_enabled", True)):
        _cp, _cg, _cpp, n_tg = league_env_as_of(settings, season, before=as_of)
        n_curr_finals = n_tg / 2.0

    if bool(ctx_cfg.get("league_env_enabled", True)) and n_curr_finals < early_games:
        # Early season only: blend as-of team pace with an anchor.
        # Live current season: anchor = season-to-date aggregates (already current).
        # Walk-forward: anchor = previous season (no leakage of same-season future).
        if season == settings.current_season:
            anchor_pace = team_pace_map(settings, season) or prior_pace
        else:
            anchor_pace = prior_pace
        pace = blended_team_pace_map(
            settings,
            season=season,
            as_of=as_of,
            prior_season=prior_label_for_pace,
            prior_pace=anchor_pace,
            half_life_games=float(ctx_cfg.get("team_pace_half_life_games", 8.0)),
        )
        if len(pace) < 2:
            pace = dict(anchor_pace or prior_pace)
        pace_scale, _ = league_environment_scales(
            settings,
            season=season,
            as_of=as_of,
            prior_season=prior_label_for_pace,
            half_life_games=float(ctx_cfg.get("league_env_half_life_games", 12.0)),
            early_season_games=early_games,
        )
        pace_scale = max(0.985, min(1.015, float(pace_scale)))
        if abs(pace_scale - 1.0) > 1e-6:
            pace = {tid: float(p) * pace_scale for tid, p in pace.items()}
    else:
        pace = team_pace_map(settings, season)
        # Fall back across window if current season aggregates are thin.
        if len(pace) < 2:
            for bundle in bundles:
                pace.update(team_pace_map(settings, bundle.season))
            if prior_pace and len(pace) < 2:
                pace = dict(prior_pace)
    # Zone + position defense from game logs before as_of (no future leakage).
    if cache.league_zones is None:
        cache.league_zones = zone_defense_from_bundles(bundles, as_of=as_of)
        if not any(cache.league_zones.values()):
            fallback = league_zone_fg_pct(settings, season)
            if not fallback:
                for bundle in bundles:
                    fallback = league_zone_fg_pct(settings, bundle.season)
                    if fallback:
                        break
            cache.league_zones = fallback or cache.league_zones
    league_zones = cache.league_zones

    def _opp_zones(team_id: int) -> dict[str, float]:
        if team_id not in cache.zone_by_team:
            cache.zone_by_team[team_id] = (
                zone_defense_from_bundles(bundles, as_of=as_of, defender_team_id=team_id)
                or opponent_zone_fg_pct(settings, season, team_id)
                or league_zones
            )
        return cache.zone_by_team[team_id]

    home_opp_zones = _opp_zones(away_team_id)
    away_opp_zones = _opp_zones(home_team_id)
    role_positions: dict[int, str] | None = None
    bball_ctx = None
    want_bball_roles = bool(ctx_cfg.get("bball_roles_enabled", False))
    want_bball_defense = bool(ctx_cfg.get("bball_defense_enabled", False))
    want_bball_ppp = bool(ctx_cfg.get("bball_play_types_enabled", False))
    want_bball_matchups = bool(ctx_cfg.get("bball_matchups_enabled", False))
    want_matchup_shares = bool(ctx_cfg.get("matchup_shares_enabled", False))
    matchup_share_map: dict[int, tuple[float, float, float]] = {}
    prior_scorers: set[int] = set()
    if want_matchup_shares:
        matchup_share_map = _matchup_share_map(cache, settings, season)
        prior_scorers = _prior_scorer_ids(cache, bundles, season)
    if want_bball_roles or want_bball_defense or want_bball_ppp or want_bball_matchups:
        if cache.bball_ctx is None or cache.bball_season != season:
            from ingest.bball_index import load_bball_context

            cache.bball_ctx = load_bball_context(settings, season)
            cache.bball_season = season
        bball_ctx = cache.bball_ctx
        if want_bball_roles and bball_ctx is not None:
            role_positions = bball_ctx.offense_position or None
    if cache.league_pos is None:
        cache.league_pos = position_defense_from_bundles(
            bundles, as_of=as_of, role_positions=role_positions
        )
    league_pos = cache.league_pos

    def _opp_pos(team_id: int) -> dict[str, dict[str, float]]:
        if team_id not in cache.pos_by_team:
            cache.pos_by_team[team_id] = position_defense_from_bundles(
                bundles,
                as_of=as_of,
                defender_team_id=team_id,
                role_positions=role_positions,
            )
        return cache.pos_by_team[team_id]

    home_opp_pos = _opp_pos(away_team_id)
    away_opp_pos = _opp_pos(home_team_id)
    defense_weight = float(config["context"]["opponent_defense_weight"])
    position_weight = float(
        config["context"].get("opponent_position_defense_weight", 0.5)
    )
    usage_share = float(config["context"]["teammate_absence_usage_share"])
    play_threshold = float(config["minutes"].get("play_threshold", 1.0))
    recent_window = int(config["minutes"].get("recent_window", 10))

    home_ids = _roster_for_team(
        settings, season, bundles, home_team_id, as_of, cache=cache, minute_source=minute_source
    )
    away_ids = _roster_for_team(
        settings, season, bundles, away_team_id, as_of, cache=cache, minute_source=minute_source
    )

    # Prior-season team map is a fallback / DRtg anchor; primary strength is
    # roster-weighted (after minutes) blended with as-of current-season results.
    prior_strength: dict = {}
    prior_label = prior_season_label(season)
    if prior_label:
        prior_strength.update(team_strength_map(settings, prior_label))
    for bundle in bundles:
        if bundle.season == season or bundle.season == prior_label:
            continue
        for tid, value in team_strength_map(settings, bundle.season).items():
            prior_strength.setdefault(tid, value)
    league_str = league_strength(prior_strength) if prior_strength else league_strength({})
    if cache.rotation is None:
        cache.rotation = load_rotation_model(
            settings,
            bundles,
            as_of=as_of,
            config=config,
            stint_cache=cache.stint_rows_by_season,
        )
    rotation = cache.rotation
    if cache.game_state is None:
        cache.game_state = load_game_state_model(
            settings,
            bundles,
            as_of=as_of,
            config=config,
            stint_cache=cache.stint_rows_by_season,
        )
    game_state = cache.game_state
    if cache.rapm is None or cache.rapm_season != season:
        cache.rapm = load_rapm_model(
            settings,
            bundles,
            as_of=as_of,
            config=config,
            stint_cache=cache.stint_rows_by_season,
            season=season,
        )
        cache.rapm_season = season
    rapm = cache.rapm
    if cache.kalman_tracker is None or cache.kalman_tracker.season != season:
        cache.kalman_tracker = make_kalman_tracker(
            settings,
            season=season,
            config=config,
            prior_nets=prior_nets_from_strength(prior_strength, league_str),
        )
    kalman = cache.kalman_tracker.advance_to(as_of)
    home_prior = prior_strength.get(home_team_id)
    away_prior = prior_strength.get(away_team_id)
    if home_prior is not None and away_prior is not None:
        expected_abs_margin = expected_abs_margin_from_strength(
            home_prior.ortg,
            home_prior.drtg,
            away_prior.ortg,
            away_prior.drtg,
        )
    else:
        expected_abs_margin = 8.0

    epm_by_id: dict = {}
    if bool(config["minutes"].get("role_prior_enabled", False)) or bool(
        config["minutes"].get("play_prob_rotation", False)
    ):
        from pathlib import Path

        from projections.dunks import _epm_map

        dunks_dir = Path(settings.data_dir) / "external" / "dunks"
        if dunks_dir.is_dir():
            # Latest EPM file dated on or before the tip. Not tonight's box.
            epm_by_id = _epm_map(dunks_dir, as_of)

    def project_side(
        team_id: int,
        team_abbr: str,
        opp_id: int,
        opp_abbr: str,
        home_away: str,
        roster: list[int],
        opp_zones: dict[str, float],
        opp_pos: dict[str, dict[str, float]],
    ) -> tuple[float, dict[int, PlayerProjection], object]:
        raw_rates: dict[int, RateVector] = {}
        # depth_rank follows as-of roster order until the play-probability ranker
        # replaces it. That ranker uses every pre-tip minute source, not this order.
        minute_bases: dict[int, tuple[float, float, bool, str | None, int, float]] = {}
        role_rows: list[dict[str, Any]] = []
        signal_rows: list[dict[str, Any]] = []
        play_overrides: dict[int, tuple[float, float]] = {}
        return_floors: dict[int, float] = {}
        role_prior = bool(config["minutes"].get("role_prior_enabled", False))
        return_blend = bool(config["minutes"].get("return_minute_blend", False))
        play_rotation = bool(config["minutes"].get("play_prob_rotation", False))
        team_dates_for_minutes = _team_game_dates(minute_source, team_id, as_of)
        preseason_index: dict[int, list] = {}
        if play_rotation:
            if cache is not None:
                preseason_index = cache.preseason_index(settings, season)
            else:
                grouped: dict[int, list] = {}
                for row in read_rows(
                    settings, "player_game_logs", season, season_type="Preseason"
                ):
                    grouped.setdefault(int(row["player_id"]), []).append(row)
                preseason_index = grouped
        for depth_rank, player_id in enumerate(roster):
            info = meta.get(player_id, {})
            position = info.get("position")
            rates = player_baseline_and_form(
                bundles,
                player_id=player_id,
                as_of=as_of,
                current_season=season,
                config=config,
                priors=priors,
                position=position,
            )
            rates = apply_tracking_rates(
                rates,
                player_id=player_id,
                season=season,
                config=config,
                cache=cache,
                settings=settings,
            )
            rates = apply_opponent_defense(
                rates,
                opp_zone_pct=opp_zones,
                league_zone_pct=league_zones,
                weight=defense_weight,
            )
            rates = apply_opponent_position_defense(
                rates,
                position=position,
                opp_allowed=opp_pos,
                league_allowed=league_pos,
                weight=position_weight,
                position_override=(role_positions or {}).get(player_id),
            )
            # Team strength / HCA applied after minutes allocation (roster-based).
            raw_rates[player_id] = rates
            mean_min, sd_min, _dates, recent_n = recent_minutes_detail(
                minute_source,
                player_id=player_id,
                team_id=team_id,
                as_of=as_of,
                current_season=season,
                window=recent_window,
                recent_decay=min_decay,
                team_game_dates=team_dates_for_minutes,
            )
            started = _usually_starts(minute_source, player_id, team_id, as_of)
            base = rotation_base_minutes(
                recent_mean=mean_min,
                recent_n=recent_n,
                depth_rank=depth_rank,
                started=started,
                config=config,
            )
            # Override "available" with no same-team sample (e.g. preseason sitout
            # cleared for tonight) still gets a mid-rotation minutes prior.
            entry_preview = injury_by_id.get(player_id)
            if (
                entry_preview is not None
                and entry_preview.source == "override"
                and entry_preview.status.lower() == "available"
                and recent_n <= 0
                and base <= 0
            ):
                debut_rank = min(
                    depth_rank,
                    int(config["minutes"].get("min_rotation_size", 8)) - 2,
                )
                base = max(depth_prior_minutes(max(debut_rank, 6), config), 14.0)
                sd_min = max(sd_min, 4.0)
            # Optional naive / blend minutes (bakeoff + production switch).
            minutes_model = str(
                (config.get("features") or {}).get("minutes_model", "engine")
            ).lower()
            if minutes_model in {"naive_last10", "naive", "blend"}:
                naive_mean, naive_sd, naive_n = naive_last10_minutes(
                    minute_source,
                    player_id=player_id,
                    as_of=as_of,
                    window=recent_window,
                    recent_decay=min_decay,
                    current_season=season,
                    early_season_games=int(
                        config["minutes"].get("early_season_games", 10)
                    ),
                )
                if minutes_model == "blend":
                    blend = float((config.get("features") or {}).get("naive_blend", 0.5))
                    blend = max(0.0, min(1.0, blend))
                    base = (1.0 - blend) * float(base) + blend * float(naive_mean)
                    sd_min = max(float(sd_min), float(naive_sd))
                    recent_n = max(recent_n, naive_n)
                else:
                    base = float(naive_mean)
                    sd_min = float(naive_sd) if naive_n > 0 else float(sd_min)
                    recent_n = naive_n
            from projections.role_shift import maybe_shift_minutes

            base = maybe_shift_minutes(
                minute_source,
                player_id=player_id,
                as_of=as_of,
                season=season,
                current=float(base),
                config=config,
            )
            if return_blend:
                base, floor = blend_return_base(
                    float(base),
                    minute_source,
                    player_id=player_id,
                    team_id=team_id,
                    as_of=as_of,
                    team_dates=team_dates_for_minutes,
                    window=recent_window,
                    scale=float(config["minutes"].get("return_blend_scale", 1.0)),
                )
                if floor > 0.0:
                    return_floors[player_id] = float(floor)
            # Appear rate over the aligned team window (DNPs count as misses).
            appear_rate = 1.0
            if team_dates_for_minutes:
                window_dates = sorted(
                    d for d in team_dates_for_minutes if d < as_of
                )[-recent_window:]
                if window_dates:
                    date_set = set(window_dates)
                    played_dates: set = set()
                    for bundle in minute_source:
                        for row in bundle.logs_by_player.get(player_id, []):
                            if (
                                row["game_date"] in date_set
                                and int(row["team_id"]) == team_id
                                and float(row.get("minutes") or 0.0) > 0
                            ):
                                played_dates.add(row["game_date"])
                    appear_rate = len(played_dates) / max(len(window_dates), 1)
            minute_bases[player_id] = (
                base,
                sd_min,
                started,
                position,
                depth_rank,
                float(appear_rate),
            )
            if play_rotation or role_prior:
                entry = injury_by_id.get(player_id)
                status_name = (entry.status if entry is not None else "Available").lower()
                epm_row = epm_by_id.get(player_id)
                epm_mpg = 0.0
                if epm_row is not None and epm_row.team == team_abbr:
                    epm_mpg = float(epm_row.mpg)
                if play_rotation:
                    same_n, same_mean, previous = rotation_inputs(
                        minute_source,
                        player_id=player_id,
                        team_id=team_id,
                        as_of=as_of,
                        window=recent_window,
                    )
                    preseason_mean, preseason_n = _preseason_mpg(
                        preseason_index,
                        player_id=player_id,
                        team_id=team_id,
                        as_of=as_of,
                    )
                    joined_rate, joined_window = appearance_since_arrival(
                        minute_source,
                        player_id=player_id,
                        team_id=team_id,
                        as_of=as_of,
                        team_dates=team_dates_for_minutes,
                    )
                    signal_rows.append(
                        {
                            "player_id": player_id,
                            "base": float(base),
                            "same_n": same_n,
                            "same_mean": same_mean,
                            "previous": previous,
                            "epm_mpg": epm_mpg,
                            "preseason_mean": preseason_mean,
                            "preseason_n": preseason_n,
                            "appear_rate": float(joined_rate),
                            "dnp_window": joined_window,
                            "out": status_name in {"out", "doubtful"},
                            "status": status_name,
                        }
                    )
                    if role_prior:
                        role_rows.append(
                            {
                                "player_id": player_id,
                                "base": float(base),
                                "depth_rank": depth_rank,
                                "previous": previous,
                                "epm_mpg": epm_mpg,
                                "out": status_name in {"out", "doubtful"},
                                "same_team_n": same_n,
                            }
                        )
                else:
                    same_n, previous = minute_history(
                        minute_source,
                        player_id=player_id,
                        team_id=team_id,
                        as_of=as_of,
                        window=recent_window,
                    )
                    role_rows.append(
                        {
                            "player_id": player_id,
                            "base": float(base),
                            "depth_rank": depth_rank,
                            "previous": previous,
                            "epm_mpg": epm_mpg,
                            "out": status_name in {"out", "doubtful"},
                            "same_team_n": same_n,
                        }
                    )
        if role_rows:
            for pid, new_base in role_prior_bases(role_rows, config).items():
                old_base, sd_min, started, position, depth_rank, appear_rate = minute_bases[pid]
                del old_base
                minute_bases[pid] = (
                    float(new_base),
                    max(float(sd_min), 4.0),
                    started,
                    position,
                    depth_rank,
                    float(appear_rate),
                )
            for row in signal_rows:
                row["base"] = float(minute_bases[int(row["player_id"])][0])
        if play_rotation and signal_rows:
            # Role prior already scaled newcomers inside the old 11. This pass
            # only fills players still at ~0, at their new rank, with a play
            # probability. It does not replace a minute line that already exists.
            for pid, info in apply_play_rotation(signal_rows, config).items():
                old_base, sd_min, started, position, _old_rank, appear_rate = minute_bases[pid]
                new_base = old_base if info["mean"] is None else float(info["mean"])
                new_sd = sd_min if info["mean"] is None else max(float(sd_min), 4.0)
                minute_bases[pid] = (
                    float(new_base),
                    float(new_sd),
                    started,
                    position,
                    int(info["rank"]),
                    float(appear_rate),
                )
                if info["mean"] is not None and info["play_prob"] is not None:
                    play_overrides[pid] = (float(info["mean"]), float(info["play_prob"]))

        adjusted = redistribute_for_absences(
            raw_rates,
            out_player_ids={pid for pid in out_ids if pid in raw_rates},
            usage_share=usage_share,
        )

        team_pace = pace.get(team_id, 100.0)
        opp_pace = pace.get(opp_id, 100.0)
        # Rest from team game dates (already collected for minutes alignment).
        team_dates = team_dates_for_minutes
        rest = rest_days_before(team_dates, game_date)
        travel_delta = 0.0
        if bool((config.get("context") or {}).get("travel_enabled", False)):
            slate = cache.schedule_by_season.get(season)
            if slate is None:
                slate = read_rows(settings, "schedule", season)
                cache.schedule_by_season[season] = slate
            travel_delta = travel_pace_delta(
                travel_state(
                    slate,
                    team_id=team_id,
                    team_abbr=team_abbr,
                    game_date=game_date,
                    home_away=home_away,
                    opponent_abbr=opp_abbr,
                ),
                enabled=True,
            )
        team_poss = expected_possessions(
            team_pace=team_pace,
            opp_pace=opp_pace,
            home_away=home_away,
            rest_days=rest,
            config=config,
        ) * (1.0 + travel_delta)

        # Project minutes, redistribute OUT minutes to historical replacements
        # (Step F), then force the healthy roster to sum to 240.
        ordered_ids = list(roster)
        raw_minutes: list[MinutesProjection] = []
        depth_ranks: list[int] = []
        for player_id in ordered_ids:
            base_mean, sd_min, started, _position, depth_rank, appear_rate = minute_bases[
                player_id
            ]
            entry = injury_by_id.get(player_id)
            status = entry.status if entry is not None else "Available"
            projected_minutes = project_minutes(
                base_mean=base_mean,
                base_sd=sd_min,
                config=config,
                status=status,
                minutes_cap=caps.get(player_id),
                started=started,
                appear_rate=appear_rate,
                depth_rank=depth_rank,
            )
            override = play_overrides.get(player_id)
            if override is not None and not projected_minutes.out:
                cond, prob = override
                projected_minutes = MinutesProjection(
                    mean=float(cond),
                    sd=max(float(projected_minutes.sd), 3.0),
                    min_minutes=projected_minutes.min_minutes,
                    max_minutes=max(float(projected_minutes.max_minutes), float(cond)),
                    out=False,
                    play_prob=float(prob),
                )
            raw_minutes.append(projected_minutes)
            depth_ranks.append(depth_rank)
        # Step F: give OUT minutes to who historically replaces them, not evenly.
        # Pure naive_last10 skips replacement graph + margin adjust (injuries/caps only).
        minutes_model = str(
            (config.get("features") or {}).get("minutes_model", "engine")
        ).lower()
        pure_naive = minutes_model in {"naive_last10", "naive"}
        team_out = {pid for pid in out_ids if pid in set(ordered_ids)}
        if pure_naive:
            # Even redistrib of OUT minutes among active naive means (no Step F graph).
            means0 = [p.mean for p in raw_minutes]
            freed = sum(means0[i] for i, pid in enumerate(ordered_ids) if pid in team_out)
            active_sum = sum(
                means0[i] for i, pid in enumerate(ordered_ids) if pid not in team_out
            ) or 1.0
            redistributed = []
            for i, pid in enumerate(ordered_ids):
                if pid in team_out or raw_minutes[i].out:
                    redistributed.append(0.0)
                else:
                    redistributed.append(means0[i] + freed * (means0[i] / active_sum))
        else:
            redistributed = redistribute_minutes_for_absences(
                ordered_ids,
                [p.mean for p in raw_minutes],
                team_id=team_id,
                out_ids=team_out,
                caps={pid: caps[pid] for pid in caps if pid in set(ordered_ids)},
                model=rotation,
                config=config,
            )
        raw_minutes = [
            (
                MinutesProjection(0.0, 0.0, 0.0, 0.0, True, play_prob=0.0)
                if raw_minutes[i].out or ordered_ids[i] in team_out
                else MinutesProjection(
                    mean=float(redistributed[i]),
                    sd=raw_minutes[i].sd,
                    min_minutes=raw_minutes[i].min_minutes,
                    max_minutes=(
                        min(raw_minutes[i].max_minutes, float(caps[ordered_ids[i]]))
                        if ordered_ids[i] in caps
                        else raw_minutes[i].max_minutes
                    ),
                    out=False,
                    play_prob=float(raw_minutes[i].play_prob),
                )
            )
            for i in range(len(ordered_ids))
        ]
        star_usage_min = float((config.get("simulation") or {}).get("star_usage_min", 0.24))
        star_floor = float((config.get("minutes") or {}).get("star_minute_floor", 34.0))
        # High-usage shot blockers stay on the normal minute scale. Keeping
        # every 34-minute scorer pushed starter block share past the guardrail.
        blk_max = float((config.get("minutes") or {}).get("star_protect_blk_max", 0.02))
        protect_players = []
        for pid, minutes in zip(ordered_ids, raw_minutes):
            rates = adjusted.get(pid)
            usage = float(rates.usage) if rates is not None else 0.0
            blk = float(rates.blk_rate) if rates is not None else 0.0
            protect_players.append(
                usage >= star_usage_min
                and blk < blk_max
                and float(minutes.mean) >= star_floor
                and not minutes.out
            )
        allocated = allocate_team_minutes(
            raw_minutes,
            config=config,
            depth_ranks=depth_ranks,
            return_floors=(
                [return_floors.get(pid, 0.0) for pid in ordered_ids]
                if return_blend
                else None
            ),
            protect_mask=protect_players,
        )
        # Margin-conditioned rotation: close games shorten the rotation;
        # blowouts push minutes to the bench. Preserve team minute total.
        means = [p.mean for p in allocated]
        if pure_naive:
            adjusted_means = list(means)
        else:
            adjusted_means = rotation.adjust_means(
                means,
                depth_ranks,
                expected_abs_margin=expected_abs_margin,
                config=config,
                player_ids=ordered_ids,
                team_id=team_id,
            )
        prev_total = sum(means)
        new_total = sum(adjusted_means)
        if prev_total > 1e-9 and new_total > 1e-9:
            scale = prev_total / new_total
            adjusted_means = [m * scale for m in adjusted_means]
        # Re-apply caps after rotation adjust. Margin adjust can otherwise push
        # stars past both allocate output and max_minutes (Cade 35 → 41).
        max_min = float(config["minutes"]["max_minutes"])
        star_cap = float(config["minutes"].get("post_rotation_star_cap", 36.0))
        clipped = []
        for i, prev in enumerate(allocated):
            if prev.out:
                clipped.append(0.0)
                continue
            m = float(adjusted_means[i])
            m = min(m, max_min, max(float(prev.mean), star_cap))
            clipped.append(m)
        allocated = [
            (
                MinutesProjection(0.0, 0.0, 0.0, 0.0, True, play_prob=0.0)
                if prev.out
                else MinutesProjection(
                    mean=float(clipped[i]),
                    sd=prev.sd,
                    min_minutes=prev.min_minutes,
                    max_minutes=prev.max_minutes,
                    out=False,
                    play_prob=float(prev.play_prob),
                )
            )
            for i, prev in enumerate(allocated)
        ]
        minutes_by_id = dict(zip(ordered_ids, allocated))

        # Usage among players expected to play (post-allocation minutes).
        # The recent-usage pull is applied after this scale and after the
        # EPM blend, so the team scale does not wipe the individual move.
        adjusted = _normalize_usage_for_minutes(
            adjusted,
            minutes_by_id=minutes_by_id,
            out_ids=out_ids,
            play_threshold=play_threshold,
        )
        star_play_floor = float((config.get("minutes") or {}).get("star_play_prob_floor", 0.0))
        if star_play_floor > 0.0:
            from projections.minutes import lift_star_play_prob

            usage_min = float((config.get("simulation") or {}).get("star_usage_min", 0.24))
            for pid, minutes in list(minutes_by_id.items()):
                rates = adjusted.get(pid)
                if rates is None or minutes.out:
                    continue
                lifted = lift_star_play_prob(
                    float(minutes.play_prob),
                    usage=float(rates.usage),
                    mean=float(minutes.mean),
                    floor=star_play_floor,
                    usage_min=usage_min,
                )
                if lifted != float(minutes.play_prob):
                    minutes_by_id[pid] = replace(minutes, play_prob=lifted)

        # Roster-weighted strength: prefer ridge RAPM when available.
        roster_parts = [
            (adjusted[pid], minutes_by_id[pid].mean)
            for pid in ordered_ids
            if pid in adjusted
            and not minutes_by_id[pid].out
            and minutes_by_id[pid].mean > play_threshold
        ]
        rapm_parts = [
            (pid, minutes_by_id[pid].mean)
            for pid in ordered_ids
            if not minutes_by_id[pid].out and minutes_by_id[pid].mean > play_threshold
        ]
        current_str, current_games = team_strength_as_of(
            settings,
            season,
            team_id,
            as_of,
            opponent_strength=prior_strength,
            league=league_str,
            sos_weight=float(
                config.get("context", {}).get("current_sos_weight", 1.0)
            ),
        )
        prior = prior_strength.get(team_id)
        # Season prior assumes a healthy club. Pull it down when players are OUT
        # (RAPM gap when positive + minutes-based starter hit — ridge RAPM often
        # rates stars near zero/negative so gap alone is not enough).
        if team_out:
            healthy_parts = [
                (pid, float(minute_bases[pid][0]))
                for pid in ordered_ids
                if float(minute_bases[pid][0]) > play_threshold
            ]
            out_base = sum(
                float(minute_bases[pid][0])
                for pid in team_out
                if pid in minute_bases and float(minute_bases[pid][0]) > 0
            )
            healthy_net = (
                rapm.roster_net(healthy_parts) if rapm.ratings and healthy_parts else 0.0
            )
            available_net = (
                rapm.roster_net(rapm_parts) if rapm.ratings and rapm_parts else 0.0
            )
            prior = prior_strength_after_absences(
                prior,
                healthy_net=healthy_net,
                available_net=available_net,
                weight=float(
                    config.get("context", {}).get("absence_prior_weight", 1.0)
                ),
                out_base_minutes=out_base,
                minutes_net_per_36=float(
                    config.get("context", {}).get("absence_minutes_net_per_36", 3.5)
                ),
            )
        if rapm.ratings:
            team_str = rapm.team_strength(
                rapm_parts,
                league=league_str,
                prior=prior,
                current=current_str,
                current_games=current_games,
                config=config,
            )
        else:
            team_str = roster_team_strength(
                roster_parts,
                prior=prior,
                current=current_str,
                current_games=current_games,
                league=league_str,
                config=config,
            )
        # Blend dynamic Kalman net rating into ORtg/DRtg — sample-size scaled so
        # opening-week results cannot erase prior-season gaps.
        kalman_w = kalman_blend_weight(
            float(config.get("context", {}).get("kalman_strength_weight", 0.45)),
            current_games,
            half_life=float(
                config.get("context", {}).get("kalman_blend_half_life", 15.0)
            ),
        )
        if kalman_w > 0 and team_id in kalman.ratings:
            k_str = kalman.team_strength(team_id, league_str)
            team_str = type(team_str)(
                ortg=(1.0 - kalman_w) * team_str.ortg + kalman_w * k_str.ortg,
                drtg=(1.0 - kalman_w) * team_str.drtg + kalman_w * k_str.drtg,
            )

        players: dict[int, PlayerProjection] = {}
        for player_id, rates in adjusted.items():
            _base, _sd, started, position, _depth, _appear = minute_bases[player_id]
            entry = injury_by_id.get(player_id)
            status = entry.status if entry is not None else "Available"
            minutes = minutes_by_id[player_id]
            info = meta.get(player_id, {})
            guard_share = None
            if want_bball_matchups and bball_ctx is not None:
                guard_share = bball_ctx.guard_share.get(int(player_id))
            matchup_share = None
            bucket_name = "wing"
            if want_matchup_shares:
                from ingest.matchups import offensive_bucket

                matchup_share = matchup_share_map.get(int(player_id))
                bucket_name = offensive_bucket(
                    position, is_scorer=int(player_id) in prior_scorers
                )
            players[player_id] = PlayerProjection(
                player_id=player_id,
                player_name=str(info.get("player_name") or f"player:{player_id}"),
                team_id=team_id,
                team_abbr=team_abbr,
                opponent_team_id=opp_id,
                opponent_abbr=opp_abbr,
                home_away=home_away,
                position=position,
                started=started,
                rates=rates,
                minutes=minutes,
                expected_team_possessions=team_poss,
                rest_days=rest,
                status=status,
                depth_rank=int(_depth),
                guard_share=guard_share,
                matchup_share=matchup_share,
                offensive_bucket=bucket_name,
            )
        return team_poss, players, team_str, rest

    home_poss, home_players, home_str, rest_home = project_side(
        home_team_id,
        home_abbr,
        away_team_id,
        away_abbr,
        "H",
        home_ids,
        home_opp_zones,
        home_opp_pos,
    )
    away_poss, away_players, away_str, rest_away = project_side(
        away_team_id,
        away_abbr,
        home_team_id,
        home_abbr,
        "A",
        away_ids,
        away_opp_zones,
        away_opp_pos,
    )

    def _apply_strength(
        players: dict[int, PlayerProjection],
        team_str,
        opp_str,
        home_away: str,
    ) -> None:
        for pid, player in list(players.items()):
            players[pid] = replace(
                player,
                rates=apply_team_strength_and_hca(
                    player.rates,
                    team=team_str,
                    opponent=opp_str,
                    league=league_str,
                    home_away=home_away,
                    config=config,
                    rest_home=rest_home,
                    rest_away=rest_away,
                ),
            )

    _apply_strength(home_players, home_str, away_str, "H")
    _apply_strength(away_players, away_str, home_str, "A")
    if bball_ctx is not None and (want_bball_defense or want_bball_ppp):
        from projections.bball_features import (
            apply_opponent_defense_grades,
            apply_play_type_ppp,
        )

        if want_bball_defense:
            defense_w = float(ctx_cfg.get("bball_defense_weight", 0.015))
            apply_opponent_defense_grades(
                home_players,
                away_players,
                perimeter=bball_ctx.perimeter,
                interior=bball_ctx.interior,
                weight=defense_w,
            )
            apply_opponent_defense_grades(
                away_players,
                home_players,
                perimeter=bball_ctx.perimeter,
                interior=bball_ctx.interior,
                weight=defense_w,
            )
        if want_bball_ppp:
            apply_play_type_ppp(
                home_players,
                play_ppp=bball_ctx.play_ppp,
                league_ppp=bball_ctx.league_ppp,
                weight=float(ctx_cfg.get("bball_play_type_weight", 0.10)),
            )
            apply_play_type_ppp(
                away_players,
                play_ppp=bball_ctx.play_ppp,
                league_ppp=bball_ctx.league_ppp,
                weight=float(ctx_cfg.get("bball_play_type_weight", 0.10)),
            )
    # Play-type offense mix × opponent play-type defense (leakage-safe season).
    _apply_play_type_matchups(
        settings,
        season=season,
        home_players=home_players,
        away_players=away_players,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        cache=cache,
        config=config,
    )
    # Early-season TOV/STL: lift rates toward current-season league level when
    # enough finals exist (2026-27 opened ~19% above 2025-26 TOV).
    tov_scale, stl_scale = league_tov_stl_scales(
        settings,
        season=season,
        as_of=as_of,
        prior_season=prior_label,
        min_team_games=int(
            config.get("context", {}).get("tov_stl_scale_min_team_games", 20)
        ),
    )
    if abs(tov_scale - 1.0) > 1e-6 or abs(stl_scale - 1.0) > 1e-6:
        for side in (home_players, away_players):
            for pid, player in list(side.items()):
                side[pid] = replace(
                    player,
                    rates=apply_tov_stl_league_scale(
                        player.rates, tov_scale=tov_scale, stl_scale=stl_scale
                    ),
                )
    # Early-season league efficiency (PPP) vs prior — leakage-safe as_of.
    ctx_late = config.get("context") or {}
    if bool(ctx_late.get("league_env_enabled", True)):
        _pace_s, eff_scale = league_environment_scales(
            settings,
            season=season,
            as_of=as_of,
            prior_season=prior_label,
            half_life_games=float(ctx_late.get("league_env_half_life_games", 12.0)),
            early_season_games=float(ctx_late.get("league_env_early_season_games", 25.0)),
        )
        if abs(eff_scale - 1.0) > 1e-6:
            for side in (home_players, away_players):
                for pid, player in list(side.items()):
                    side[pid] = replace(
                        player,
                        rates=apply_league_efficiency_scale(
                            player.rates, efficiency_scale=eff_scale
                        ),
                    )
    home_poss, away_poss = apply_referee_crew(
        settings,
        config=config,
        cache=cache,
        game_id=game_id,
        game_date=game_date,
        home_abbr=home_abbr,
        away_abbr=away_abbr,
        home_poss=home_poss,
        away_poss=away_poss,
        home_players=home_players,
        away_players=away_players,
    )
    # Expected closeness uses Kalman nets + rest HCA when available.
    if home_team_id in kalman.ratings and away_team_id in kalman.ratings:
        expected_abs_margin = abs(
            kalman.ratings[home_team_id]
            - kalman.ratings[away_team_id]
            + rest_hca_points(rest_home, rest_away, config=config)
        )
    # Refine expected margin with roster-weighted nets once both sides exist.
    refined_margin = expected_abs_margin_from_strength(
        home_str.ortg,
        home_str.drtg,
        away_str.ortg,
        away_str.drtg,
        possessions=0.5 * (home_poss + away_poss),
    )
    assist_network = _assist_network_as_of(
        settings,
        season=season,
        as_of=as_of,
        team_ids=(home_team_id, away_team_id),
        bundles=bundles,
        cache=cache,
    )
    def_fg, def_fg3 = _defender_factors_prior_seasons(
        settings,
        season=season,
        bundles=bundles,
        cache=cache,
        config=config,
    )
    from projections.dunks import append_fallback_log, apply_dunks_blend

    fallbacks = apply_dunks_blend(
        home_players,
        away_players,
        settings=settings,
        as_of=game_date,
        home_poss=home_poss,
        away_poss=away_poss,
        home_strength=home_str,
        away_strength=away_str,
        league=league_str,
        config=config,
        defender_fg_factor=def_fg,
        defender_fg3_factor=def_fg3,
    )
    residual = _usage_residual_index(cache, bundles, season, as_of, config)
    from projections.role_shift import role_usage_samples

    role_ids, role_recent = role_usage_samples(bundles, season, as_of, config)
    if residual or role_ids:
        _apply_usage_residual(
            home_players,
            recent=residual,
            config=config,
            role_ids=role_ids,
            role_recent=role_recent,
        )
        _apply_usage_residual(
            away_players,
            recent=residual,
            config=config,
            role_ids=role_ids,
            role_recent=role_recent,
        )
    log_flag = (config.get("context") or {}).get("dunks_fallback_log", True)
    if fallbacks and log_flag:
        for event in fallbacks:
            event["season"] = season
            event["game_id"] = game_id
            event["game_date"] = game_date.isoformat()
        append_fallback_log(settings.repo_root, fallbacks)
    players = sorted(
        list(home_players.values()) + list(away_players.values()),
        key=lambda row: (row.home_away != "H", -row.minutes.mean, row.player_name),
    )
    if cache.injury_log_rows is None:
        season_logs: list = []
        for bundle in bundles:
            if bundle.season != season:
                continue
            for rows in bundle.logs_by_player.values():
                season_logs.extend(rows)
        cache.injury_log_rows = season_logs
    lineup_defense, lineup_baseline = _lineup_defense_for_game(
        settings,
        season=season,
        home_players=home_players,
        away_players=away_players,
        cache=cache,
        config=config,
    )
    projection = GameProjection(
        season=season,
        game_id=game_id,
        game_date=game_date,
        home_team_id=home_team_id,
        away_team_id=away_team_id,
        home_abbr=home_abbr,
        away_abbr=away_abbr,
        home_possessions=home_poss,
        away_possessions=away_poss,
        players=players,
        expected_abs_margin=float(refined_margin),
        rotation=rotation,
        game_state=game_state,
        rapm=rapm,
        minutes_gap_close=minutes_gap,
        assist_network=assist_network,
        defender_fg_factor=def_fg,
        defender_fg3_factor=def_fg3,
        lineup_defense=lineup_defense,
        lineup_defense_baseline=lineup_baseline,
        target_total=_environment_total(
            cache, settings, season, as_of, home_abbr, away_abbr, config
        ),
        target_margin=_net_margin(
            cache, settings, season, as_of, home_abbr, away_abbr, config
        ),
    )
    margin_delta, total_delta = _injury_targets(
        cache,
        settings,
        season,
        as_of,
        home_players,
        away_players,
        home_abbr,
        away_abbr,
        config,
    )
    if margin_delta or total_delta:
        projection = replace(
            projection,
            target_margin=None
            if projection.target_margin is None
            else projection.target_margin + margin_delta,
            target_total=None
            if projection.target_total is None
            else projection.target_total + total_delta,
            injury_margin_delta=margin_delta,
            injury_total_delta=total_delta,
        )
    return projection


def _lineup_defense_for_game(
    settings: Settings,
    *,
    season: str,
    home_players: dict[int, PlayerProjection],
    away_players: dict[int, PlayerProjection],
    cache: ProjectionCache | None,
    config: dict,
) -> tuple[dict[int, tuple[float, float, float]], dict[str, tuple[float, float, float]]]:
    """Shrunk six-factor defense and each side's minutes-weighted baseline.

    Returns empty dicts when the flag is off, so the possession engine never
    sees the effect.
    """
    context = config.get("context") or {}
    if not context.get("lineup_defense_enabled"):
        return {}, {}
    from projections.lineup_defense import load_defensive_factors, minutes_weighted_mean

    prior = float(context.get("lineup_defense_prior_poss", 4000.0))
    cached = None if cache is None else cache.lineup_defense_by_season.get(season)
    if cached is None:
        cached = load_defensive_factors(settings, season, prior_poss=prior)
        if cache is not None:
            cache.lineup_defense_by_season[season] = cached
    packed = {
        pid: (row.tov, row.ts, row.reb) for pid, row in cached.items()
    }

    def _side(players: dict[int, PlayerProjection]) -> tuple[float, float, float]:
        members = list(players.values())
        weights = [
            max(0.0, float(row.minutes.mean)) * max(0.0, float(row.minutes.play_prob))
            for row in members
        ]

        def _value(attr: str) -> list[float]:
            out = []
            for row in members:
                factor = cached.get(int(row.player_id))
                out.append(0.0 if factor is None else float(getattr(factor, attr)))
            return out

        return (
            minutes_weighted_mean(weights, _value("tov")),
            minutes_weighted_mean(weights, _value("ts")),
            minutes_weighted_mean(weights, _value("reb")),
        )

    return packed, {"H": _side(home_players), "A": _side(away_players)}


def _apply_play_type_matchups(
    settings: Settings,
    *,
    season: str,
    home_players: dict[int, PlayerProjection],
    away_players: dict[int, PlayerProjection],
    home_team_id: int,
    away_team_id: int,
    cache: ProjectionCache | None,
    config: dict,
) -> None:
    """Adjust FG%/TOV/FT rates from player play-type mix vs opponent defense."""
    ctx = config.get("context") or {}
    if not bool(ctx.get("play_types_enabled", True)):
        return
    weight = float(ctx.get("play_type_defense_weight", 0.35))
    if weight <= 0:
        return
    from ingest.play_types import (
        DEFAULT_REGRESSION_POSS,
        DEFAULT_SEASON_HALF_LIFE_POSS,
        apply_play_type_factors,
        blend_rates,
        league_baselines,
        load_entity_rates,
        matchup_factors,
        play_type_season_for_projection,
    )

    primary, prior, blend_current = play_type_season_for_projection(
        settings, season=season
    )
    if primary is None:
        return
    local_cache = cache or ProjectionCache()
    if (
        local_cache.play_type_context is not None
        and local_cache.play_type_context_season == season
    ):
        pt_ctx = local_cache.play_type_context
    else:
        primary_rows = local_cache.play_types(settings, primary)
        prior_rows = (
            local_cache.play_types(settings, prior) if prior and blend_current else []
        )
        if not primary_rows and not prior_rows:
            return
        reg = float(ctx.get("play_types_regression_possessions", DEFAULT_REGRESSION_POSS))
        half = float(
            ctx.get("play_types_season_half_life_possessions", DEFAULT_SEASON_HALF_LIFE_POSS)
        )
        lg_def_primary = league_baselines(primary_rows, entity_kind="team", side="defense")
        lg_off_primary = league_baselines(primary_rows, entity_kind="player", side="offense")
        lg_def_prior = (
            league_baselines(prior_rows, entity_kind="team", side="defense")
            if prior_rows
            else {}
        )
        lg_off_prior = (
            league_baselines(prior_rows, entity_kind="player", side="offense")
            if prior_rows
            else {}
        )
        # Prefer prior league baselines when blending early current season.
        lg_def = lg_def_prior or lg_def_primary
        lg_off = lg_off_prior or lg_off_primary
        pt_ctx = {
            "primary_rows": primary_rows,
            "prior_rows": prior_rows,
            "blend_current": blend_current,
            "reg": reg,
            "half": half,
            "lg_def": lg_def,
            "lg_off": lg_off,
        }
        local_cache.play_type_context = pt_ctx
        local_cache.play_type_context_season = season

    def _player_off(pid: int):
        cur = load_entity_rates(
            pt_ctx["primary_rows"],
            entity_kind="player",
            entity_id=pid,
            side="offense",
            league=pt_ctx["lg_off"],
            regression_possessions=pt_ctx["reg"],
        )
        if not pt_ctx["blend_current"]:
            return cur
        pri = load_entity_rates(
            pt_ctx["prior_rows"],
            entity_kind="player",
            entity_id=pid,
            side="offense",
            league=pt_ctx["lg_off"],
            regression_possessions=pt_ctx["reg"],
        )
        cur_poss = sum((cur.possessions if cur else {}).values())
        return blend_rates(
            cur, pri, current_poss_total=cur_poss, half_life_possessions=pt_ctx["half"]
        )

    def _team_def(tid: int):
        cur = load_entity_rates(
            pt_ctx["primary_rows"],
            entity_kind="team",
            entity_id=tid,
            side="defense",
            league=pt_ctx["lg_def"],
            regression_possessions=pt_ctx["reg"],
        )
        if not pt_ctx["blend_current"]:
            return cur
        pri = load_entity_rates(
            pt_ctx["prior_rows"],
            entity_kind="team",
            entity_id=tid,
            side="defense",
            league=pt_ctx["lg_def"],
            regression_possessions=pt_ctx["reg"],
        )
        cur_poss = sum((cur.possessions if cur else {}).values())
        return blend_rates(
            cur, pri, current_poss_total=cur_poss, half_life_possessions=pt_ctx["half"]
        )

    def _apply_side(players: dict[int, PlayerProjection], opp_team_id: int) -> None:
        team_def = _team_def(opp_team_id)
        if team_def is None:
            return
        for pid, player in list(players.items()):
            off = _player_off(pid)
            if off is None:
                continue
            fg_f, tov_f, ft_f = matchup_factors(
                off, team_def, pt_ctx["lg_def"], weight=weight
            )
            players[pid] = replace(
                player,
                rates=apply_play_type_factors(
                    player.rates, fg_factor=fg_f, tov_factor=tov_f, ft_factor=ft_f
                ),
            )

    _apply_side(home_players, away_team_id)
    _apply_side(away_players, home_team_id)


def _assist_network_as_of(
    settings: Settings,
    *,
    season: str,
    as_of: date,
    team_ids: tuple[int, int],
    bundles: Sequence,
    cache: ProjectionCache | None,
) -> dict[int, dict[int, float]]:
    """Build shooter → {passer: assists} from assist_edges with as_of cutoff."""
    seasons = []
    for bundle in bundles:
        label = getattr(bundle, "season", None)
        if label and label not in seasons:
            seasons.append(label)
    if season not in seasons:
        seasons.append(season)
    network: dict[int, dict[int, float]] = {}
    team_set = {int(t) for t in team_ids}
    for label in seasons:
        if cache is not None:
            rows = cache.assist_edges(settings, label)
        else:
            rows = read_rows(settings, "assist_edges", label)
        for row in rows:
            if int(row["team_id"]) not in team_set:
                continue
            if row.get("game_date") is not None and row["game_date"] >= as_of:
                continue
            shooter = int(row["shooter_id"])
            passer = int(row["passer_id"])
            if shooter == passer:
                continue
            bucket = network.setdefault(shooter, {})
            bucket[passer] = bucket.get(passer, 0.0) + float(row["assists"])
    return network


def _defender_factors_prior_seasons(
    settings: Settings,
    *,
    season: str,
    bundles: Sequence,
    cache: ProjectionCache | None,
    config: dict,
) -> tuple[dict[int, float], dict[int, float]]:
    """Prior-season only defender FG multipliers (no same-season leakage)."""
    ctx = config.get("context", {})
    prior_n = float(ctx.get("defender_regression_fga", 80.0))
    # Collect prior seasons only (exclude the season being projected).
    prior_labels = []
    for bundle in bundles:
        label = getattr(bundle, "season", None)
        if label and label != season and label not in prior_labels:
            prior_labels.append(label)
    # Aggregate defender stats across prior seasons (recent seasons last → overwrite
    # with a simple sum).
    totals: dict[int, dict[str, float]] = {}
    for label in prior_labels:
        rows = (
            cache.defender_impact(settings, label)
            if cache is not None
            else read_rows(settings, "defender_impact", label)
        )
        for row in rows:
            did = int(row["defender_id"])
            bucket = totals.setdefault(
                did, {"fga": 0.0, "fgm": 0.0, "fg3a": 0.0, "fg3m": 0.0}
            )
            # Weight most recent prior season more via simple accumulation;
            # walk-forward already excludes current season.
            w = 1.0
            bucket["fga"] += w * float(row.get("fga") or 0.0)
            bucket["fgm"] += w * float(row.get("fgm") or 0.0)
            bucket["fg3a"] += w * float(row.get("fg3a") or 0.0)
            bucket["fg3m"] += w * float(row.get("fg3m") or 0.0)
    if not totals:
        return {}, {}
    league_fga = sum(b["fga"] for b in totals.values())
    league_fgm = sum(b["fgm"] for b in totals.values())
    league_fg3a = sum(b["fg3a"] for b in totals.values())
    league_fg3m = sum(b["fg3m"] for b in totals.values())
    league_fg = (league_fgm / league_fga) if league_fga > 0 else 0.46
    league_fg3 = (league_fg3m / league_fg3a) if league_fg3a > 0 else 0.36
    fg_factors: dict[int, float] = {}
    fg3_factors: dict[int, float] = {}
    for did, bucket in totals.items():
        fga = bucket["fga"]
        fg3a = bucket["fg3a"]
        # Bayesian shrink toward league; factor = allowed/league so >1 means
        # weaker defense (offense shoots better).
        fg = (bucket["fgm"] + prior_n * league_fg) / (fga + prior_n) if (fga + prior_n) else league_fg
        fg3 = (
            (bucket["fg3m"] + prior_n * league_fg3) / (fg3a + prior_n)
            if (fg3a + prior_n)
            else league_fg3
        )
        raw_fg = fg / league_fg if league_fg > 0 else 1.0
        raw_fg3 = fg3 / league_fg3 if league_fg3 > 0 else 1.0
        fg_factors[did] = float(max(0.90, min(1.10, raw_fg)))
        fg3_factors[did] = float(max(0.90, min(1.10, raw_fg3)))
    return fg_factors, fg3_factors


def merge_live_roster(
    live_ids: list[int],
    prior_open: list[int],
    claimed_elsewhere: set[int],
    appeared_here: set[int],
) -> list[int]:
    """Keep the live roster when it overlaps last year poorly.

    A low overlap is a turnover. It is not a reason to delete the live list.
    Live players listed on another club are dropped. Prior-year players who
    already played here before tip stay, even if the current snapshot moved on.
    """
    kept_live = [pid for pid in live_ids if pid not in claimed_elsewhere]
    have = set(kept_live)
    kept_prior = [
        pid
        for pid in prior_open
        if pid not in claimed_elsewhere and pid in appeared_here and pid not in have
    ]
    return kept_live + kept_prior


def _players_with_prior_minutes(bundles: list, as_of: date) -> set[int]:
    """Players with a positive minute strictly before ``as_of``."""
    found: set[int] = set()
    for bundle in bundles:
        for pid, rows in bundle.logs_by_player.items():
            for row in rows:
                if row["game_date"] >= as_of:
                    continue
                if float(row.get("minutes") or 0.0) <= 0.0:
                    continue
                found.add(int(pid))
                break
    return found


def _roster_for_team(
    settings: Settings,
    season: str,
    bundles: list,
    team_id: int,
    as_of: date,
    *,
    cache: ProjectionCache | None = None,
    minute_source: list | None = None,
) -> list[int]:
    """Team roster as of ``as_of`` with no future leakage.

    For ``season.current``, ``current_rosters`` (CommonTeamRoster) is the only
    membership set — prior-season last-known never re-adds waived players.
    Historical seasons use ``team_rosters`` stints. Appearance counts prefer
    ``minute_source`` (preseason logs) when provided.
    """
    count_bundles = minute_source if minute_source is not None else bundles
    # Role ranking prefers regular-season minute totals from ``bundles`` so
    # preseason appearance noise (or sitouts) does not bury established players.
    if cache is not None:
        cache.ensure_roster_indexes(count_bundles, as_of)
        counts = (cache.appearances_by_team or {}).get(team_id, {})
        season_rows = cache.roster_rows(settings, season)
    else:
        counts = _appearance_counts(count_bundles, team_id, as_of)
        season_rows = read_rows(settings, "team_rosters", season)
    role_minutes = _recent_minute_totals(bundles, team_id, as_of)

    def _depth_key(pid: int) -> tuple:
        return (-role_minutes.get(pid, 0.0), -counts.get(pid, 0), pid)

    if season == settings.current_season:
        live = (
            cache.current_rosters(settings, season)
            if cache is not None
            else read_rows(settings, "current_rosters", season)
        )
        live_ids = current_roster_player_ids(live, team_id=team_id)
        # Guard: CommonTeamRoster sometimes returns nonsense for the new season
        # (stars on the wrong clubs). If overlap with prior-season open stints is
        # tiny, prefer prior open roster plus anyone who already appeared this year.
        prior = prior_season_label(season)
        prior_open: list[int] = []
        if prior:
            prior_rows = (
                cache.roster_rows(settings, prior)
                if cache is not None
                else read_rows(settings, "team_rosters", prior)
            )
            prior_open = [
                int(row["player_id"])
                for row in prior_rows
                if int(row["team_id"]) == team_id and row.get("to_date") is None
            ]
        if live_ids and prior_open:
            overlap = len(set(live_ids) & set(prior_open))
            if overlap < max(5, int(0.4 * len(prior_open))):
                # Low overlap with last year's roster. Keep this year's list.
                # Replacing it with last year deleted the players who had
                # already played (PHI, October 2026: overlap 7 vs a cutoff of 8).
                claimed_elsewhere = {
                    int(row["player_id"])
                    for row in live
                    if int(row["team_id"]) != team_id
                }
                if cache is not None:
                    appeared_here = cache.players_appeared_for_team(
                        bundles, season, team_id, as_of
                    )
                else:
                    appeared_here = set()
                    for bundle in bundles:
                        if getattr(bundle, "season", None) != season:
                            continue
                        for player_id, rows in bundle.logs_by_player.items():
                            for row in rows:
                                if row["game_date"] >= as_of:
                                    continue
                                if int(row["team_id"]) != team_id:
                                    continue
                                if float(row.get("minutes") or 0.0) <= 0.0:
                                    continue
                                appeared_here.add(int(player_id))
                                break
                live_ids = merge_live_roster(
                    list(live_ids),
                    prior_open,
                    claimed_elsewhere,
                    appeared_here,
                )
        if live_ids:
            # Keep the full live roster; minutes allocation / outs shrink the rotation.
            cap = max(18, len(live_ids))
            return sorted(live_ids, key=_depth_key)[:cap]

    roster_ids = active_roster_player_ids(
        season_rows,
        team_id=team_id,
        as_of=as_of,
    )
    # Opening night: stints often start on game day (from_date < as_of fails).
    # Fall back to prior season's open stints — never prior-season last_known logs.
    if not roster_ids:
        prior = prior_season_label(season)
        if prior:
            prior_rows = (
                cache.roster_rows(settings, prior)
                if cache is not None
                else read_rows(settings, "team_rosters", prior)
            )
            roster_ids = [
                int(row["player_id"])
                for row in prior_rows
                if int(row["team_id"]) == team_id
                and row.get("to_date") is None
                and (
                    row["from_date"] < as_of
                    if isinstance(row["from_date"], date)
                    else date.fromisoformat(str(row["from_date"])) < as_of
                )
            ]
    if bool(settings.config.get("minutes", {}).get("pre_debut_stint", False)):
        # A stint that starts on game day is the first played game. Include him
        # tonight only when he already has minutes before tip (this team last
        # season, or another team). A true debut stays off.
        already = set(roster_ids)
        prior_ids = (
            cache.players_with_prior_minutes(bundles, as_of)
            if cache is not None
            else _players_with_prior_minutes(bundles, as_of)
        )
        for row in season_rows:
            if int(row["team_id"]) != team_id:
                continue
            from_date = row["from_date"]
            if not isinstance(from_date, date):
                from_date = date.fromisoformat(str(from_date)[:10])
            if from_date != as_of:
                continue
            to_date = row.get("to_date")
            if to_date is not None:
                if not isinstance(to_date, date):
                    to_date = date.fromisoformat(str(to_date)[:10])
                if not as_of < to_date:
                    continue
            pid = int(row["player_id"])
            if pid in already or pid not in prior_ids:
                continue
            roster_ids.append(pid)
            already.add(pid)
    if not roster_ids:
        return []
    ranked = sorted(roster_ids, key=_depth_key)
    cap = int(settings.config.get("minutes", {}).get("historical_roster_cap", 15) or 0)
    if cap <= 0:
        return ranked
    return ranked[:cap]


def _merge_preseason_sitouts(
    settings: Settings,
    *,
    season: str,
    game_date: date,
    home_team_id: int,
    away_team_id: int,
    injuries: list[InjuryEntry],
    cache: ProjectionCache,
    meta: dict,
) -> list[InjuryEntry]:
    """Mark current-roster players who never appeared in team preseason as Out."""
    live = cache.current_rosters(settings, season)
    by_team: dict[int, list[dict]] = {}
    for row in live:
        by_team.setdefault(int(row["team_id"]), []).append(row)
    override_by_id = {
        int(entry.player_id): entry
        for entry in injuries
        if entry.player_id is not None and entry.source == "override"
    }
    merged = list(injuries)
    seen = {
        int(entry.player_id)
        for entry in injuries
        if entry.player_id is not None and entry.game_date == game_date
    }
    for team_id in (home_team_id, away_team_id):
        for row in by_team.get(team_id, []):
            pid = int(row["player_id"])
            if bool(row.get("preseason_appeared")):
                continue
            if pid in override_by_id or pid in seen:
                continue
            name = str(
                row.get("player_name")
                or meta.get(pid, {}).get("player_name")
                or f"player:{pid}"
            )
            merged.append(
                InjuryEntry(
                    game_date=game_date,
                    matchup=None,
                    team_name=None,
                    team_abbr=str(row.get("team_abbr") or "") or None,
                    player_name=name,
                    player_id=pid,
                    status="Out",
                    reason="sat out all preseason games",
                    minutes_cap=None,
                    source="preseason_sitout",
                )
            )
            seen.add(pid)
    return merged


def _appearance_counts(bundles: list, team_id: int, as_of: date) -> dict[int, int]:
    counts: dict[int, int] = {}
    for bundle in bundles:
        for player_id, rows in bundle.logs_by_player.items():
            for row in rows:
                if int(row["team_id"]) == team_id and row["game_date"] < as_of:
                    counts[player_id] = counts.get(player_id, 0) + 1
    return counts


def _recent_minute_totals(bundles: list, team_id: int, as_of: date) -> dict[int, float]:
    """Sum of recent minutes for depth ranking (any team, prefer later seasons)."""
    totals: dict[int, float] = {}
    for bundle in bundles:
        for player_id, rows in bundle.logs_by_player.items():
            recent = [
                float(row["minutes"] or 0.0)
                for row in rows
                if row["game_date"] < as_of
            ]
            if not recent:
                continue
            # Last up to 15 appearances; weight same-team slightly higher via
            # including all and letting current-team appearances dominate when present.
            same = [
                float(row["minutes"] or 0.0)
                for row in rows
                if row["game_date"] < as_of and int(row["team_id"]) == team_id
            ]
            sample = (same[-15:] if same else recent[-15:])
            totals[player_id] = max(totals.get(player_id, 0.0), float(sum(sample)))
    return totals


def _last_known_team_roster(bundles: list, team_id: int, as_of: date) -> list[int]:
    """Players whose most recent appearance before as_of was for ``team_id``."""
    last: dict[int, tuple[date, int]] = {}
    for bundle in bundles:
        for player_id, rows in bundle.logs_by_player.items():
            for row in rows:
                game_date = row["game_date"]
                if game_date >= as_of:
                    continue
                prev = last.get(player_id)
                if prev is None or game_date >= prev[0]:
                    last[player_id] = (game_date, int(row["team_id"]))
    return [pid for pid, (_when, tid) in last.items() if tid == team_id]


def _usually_starts(bundles: list, player_id: int, team_id: int, as_of: date) -> bool:
    flags = []
    for bundle in bundles:
        for row in bundle.logs_by_player.get(player_id, []):
            if int(row["team_id"]) == team_id and row["game_date"] < as_of:
                flags.append(bool(row["started"]))
    if not flags:
        return False
    return sum(1 for flag in flags[-5:] if flag) >= 3


def _apply_usage_residual(
    players: dict,
    *,
    recent: dict,
    config: dict,
    role_ids: set[int] | None = None,
    role_recent: dict | None = None,
) -> None:
    from dataclasses import replace

    from projections.usage_residual import shift_usage

    ctx = config.get("context") or {}
    features = config.get("features") or {}
    rates = {pid: player.rates for pid, player in players.items()}
    minutes = {pid: player.minutes for pid, player in players.items()}
    out_ids = {
        pid
        for pid, player in players.items()
        if player.minutes.out or str(player.status).lower() in {"out", "doubtful"}
    }
    merged = dict(recent)
    moved = set(role_ids or ())
    if role_recent:
        for player_id in moved:
            sample = role_recent.get(player_id)
            if sample is not None:
                merged[player_id] = sample
    shifted = shift_usage(
        rates,
        minutes_by_id=minutes,
        recent=merged,
        out_ids=out_ids,
        prior_poss=float(ctx.get("usage_residual_prior_poss", 200)),
        max_delta=float(ctx.get("usage_residual_max_delta", 0.06)),
        play_threshold=float(config["minutes"].get("play_threshold", 1.0)),
        role_ids=moved,
        role_prior_poss=float(features.get("role_usage_prior_poss", 40)),
        role_max_delta=float(features.get("role_usage_max_delta", 0.10)),
    )
    for pid, rates in shifted.items():
        if rates is not players[pid].rates:
            players[pid] = replace(players[pid], rates=rates)


def _injury_targets(
    cache: ProjectionCache,
    settings: Settings,
    season: str,
    as_of: date,
    home_players: dict[int, PlayerProjection],
    away_players: dict[int, PlayerProjection],
    home_abbr: str,
    away_abbr: str,
    config: dict,
) -> tuple[float, float]:
    """Points added to the published margin and total. Zero when the flag is off."""
    ctx = config.get("context") or {}
    if not bool(ctx.get("injury_margin_enabled", False)):
        return 0.0, 0.0
    from projections.injury_margin import Impact, game_shift, team_gap

    if cache.injury_ratings is None or cache.injury_ratings_season != season:
        from projections.injury_margin import load_impact_ratings

        cache.injury_ratings = load_impact_ratings(settings, season)
        cache.injury_ratings_season = season
    if cache.injury_rotation is None or cache.injury_rotation_season != season:
        from projections.injury_margin import build_rotation_table

        if not cache.injury_log_rows:
            return 0.0, 0.0
        cache.injury_rotation = build_rotation_table(cache.injury_log_rows)
        cache.injury_rotation_season = season
    ratings = cache.injury_ratings or {}
    table = cache.injury_rotation or {}
    if not ratings or not table:
        return 0.0, 0.0
    from projections.net_margin import published_pace

    pace = published_pace(
        cache.team_result_rows.get(season) or [],
        as_of=as_of,
        home_abbr=home_abbr,
        away_abbr=away_abbr,
        pace_prior=float(ctx.get("team_pace_half_life_games", 8.0)),
    )

    def sitting(players: dict[int, PlayerProjection]) -> set[int]:
        return {
            int(player_id)
            for player_id, player in players.items()
            if str(player.status or "").strip().lower() in {"out", "doubtful"}
        }

    home = team_gap(
        table,
        ratings,
        team=home_abbr,
        roster_ids=list(home_players),
        sitting=sitting(home_players),
        as_of=as_of,
    )
    away = team_gap(
        table,
        ratings,
        team=away_abbr,
        roster_ids=list(away_players),
        sitting=sitting(away_players),
        as_of=as_of,
    )
    return game_shift(home if isinstance(home, Impact) else home, away, pace=pace)


def _net_margin(
    cache: ProjectionCache,
    settings: Settings,
    season: str,
    as_of: date,
    home_abbr: str,
    away_abbr: str,
    config: dict,
) -> float | None:
    ctx = config.get("context") or {}
    if not bool(ctx.get("margin_net_enabled", True)):
        return None
    from projections.net_margin import net_margin

    if season not in cache.team_result_rows:
        cache.team_result_rows[season] = read_rows(settings, "team_game_results", season)
    return net_margin(
        cache.team_result_rows[season],
        as_of=as_of,
        home_abbr=home_abbr,
        away_abbr=away_abbr,
        hca=float(ctx.get("kalman_hca_points", 2.8)),
        net_prior=float(ctx.get("kalman_blend_half_life", 15.0)),
        pace_prior=float(ctx.get("team_pace_half_life_games", 8.0)),
    )


def _environment_total(
    cache: ProjectionCache,
    settings: Settings,
    season: str,
    as_of: date,
    home_abbr: str,
    away_abbr: str,
    config: dict,
) -> float | None:
    ctx = config.get("context") or {}
    if not bool(ctx.get("environment_total_enabled", True)):
        return None
    from projections.environment import environment_total

    if season not in cache.team_result_rows:
        cache.team_result_rows[season] = read_rows(settings, "team_game_results", season)
    rows = cache.team_result_rows[season]
    if not bool(ctx.get("league_total_bias", False)):
        return environment_total(
            rows,
            as_of=as_of,
            home_abbr=home_abbr,
            away_abbr=away_abbr,
        )
    from projections.environment import biased_environment_total

    return biased_environment_total(
        rows,
        as_of=as_of,
        home_abbr=home_abbr,
        away_abbr=away_abbr,
    )


def _usage_residual_index(cache: ProjectionCache, bundles: list, season: str, as_of: date, config: dict):
    ctx = config.get("context") or {}
    if not bool(ctx.get("usage_residual_enabled", False)):
        return {}
    if cache.usage_residual is not None and cache.usage_residual_as_of == as_of:
        return cache.usage_residual
    from projections.usage_residual import recent_usage_index

    rows: dict[int, list] = {}
    for bundle in bundles:
        if bundle.season != season:
            continue
        for player_id, player_rows in bundle.rates_by_player.items():
            rows.setdefault(int(player_id), []).extend(player_rows)
    index = recent_usage_index(
        rows,
        as_of=as_of,
        window=int(ctx.get("usage_residual_window", 10)),
        min_minutes=float(ctx.get("usage_residual_min_minutes", 12)),
        min_games=int(ctx.get("usage_residual_min_games", 4)),
    )
    cache.usage_residual = index
    cache.usage_residual_as_of = as_of
    return index


def _normalize_usage_for_minutes(
    rates_by_id: dict[int, RateVector],
    *,
    minutes_by_id: dict[int, MinutesProjection],
    out_ids: set[int],
    play_threshold: float,
) -> dict[int, RateVector]:
    """Calibrate on-court usage; zero players who will not play.

    Preserve relative usage shares, but scale so the minutes-weighted mean
    usage is 0.20 (five on-court players sum to ~1). Roster-wide sum-to-1
    diluted stars to ~0.15 and inflated shot share with low-usage bench;
    raw unscaled rates often sum to >1 on the floor.
    """
    playing = {
        pid: rates
        for pid, rates in rates_by_id.items()
        if pid not in out_ids
        and not minutes_by_id[pid].out
        and minutes_by_id[pid].mean > play_threshold
    }
    if not playing:
        return rates_by_id
    updated = dict(rates_by_id)
    floored: dict[int, float] = {}
    for pid, rates in playing.items():
        mean_min = minutes_by_id[pid].mean
        usage = float(rates.usage)
        if usage <= 1e-6:
            usage = max(0.02, 0.06 * (mean_min / 36.0))
        floored[pid] = usage
    min_total = sum(minutes_by_id[pid].mean for pid in floored)
    weighted = (
        sum(floored[pid] * minutes_by_id[pid].mean for pid in floored) / min_total
        if min_total > 1e-9
        else 0.0
    )
    scale = (0.20 / weighted) if weighted > 1e-9 else 1.0
    # Keep stars from being crushed or exploded by thin rotations.
    scale = max(0.70, min(1.15, float(scale)))
    for pid, usage in floored.items():
        rates = updated[pid]
        updated[pid] = replace(rates, usage=usage * scale)
    for pid, rates in list(updated.items()):
        if pid not in playing:
            updated[pid] = replace(rates, usage=0.0)
    return updated


def _team_game_dates(bundles: list, team_id: int, as_of: date) -> list[date]:
    dates: set[date] = set()
    for bundle in bundles:
        for rows in bundle.logs_by_player.values():
            for row in rows:
                if int(row["team_id"]) == team_id and row["game_date"] < as_of:
                    dates.add(row["game_date"])
    return sorted(dates)
