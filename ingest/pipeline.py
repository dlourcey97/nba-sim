"""Incremental backfill into the compact Parquet tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from ingest.assists import assist_edges_from_possessions
from ingest.parse import (
    ScheduleGame,
    player_rows_from_box,
    player_season_aggregates,
    rates_from_possessions,
    schedule_row,
    team_position_defense,
    team_rows,
    team_season_aggregates,
    team_zone_defense,
)
from ingest.rosters import rebuild_team_rosters
from projections.rates import align_rate_row
from ingest.source import NbaSource, PossessionsMissing, SourceUnavailable
from nba_sim.errors import SeasonFrozenError
from nba_sim.settings import Settings
from nba_sim.storage import (
    finish_run,
    is_isolated_season_type,
    mark_season_complete,
    normalize_season_type,
    read_rows,
    rewrite_unfrozen_rows,
    season_is_complete,
    store_rows,
    stored_game_ids,
)

_FREEZE_TABLES = ("player_game_logs", "team_game_results", "schedule")


@dataclass
class BackfillResult:
    stored_games: int = 0
    skipped_games: int = 0
    failed_games: list[str] = field(default_factory=list)
    possessions_missing: list[str] = field(default_factory=list)
    seasons: list[str] = field(default_factory=list)


def run_backfill(
    settings: Settings,
    seasons: list[str],
    *,
    season_types: list[str],
    start_date: date | None = None,
    end_date: date | None = None,
    max_games: int | None = None,
    team_abbrs: set[str] | None = None,
    source: NbaSource | None = None,
    log=print,
) -> BackfillResult:
    http = settings.config["http"]
    active = source or NbaSource(
        delay_seconds=float(http["delay_seconds"]),
        max_retries=int(http["max_retries"]),
        backoff_seconds=float(http["backoff_seconds"]),
        timeout_seconds=float(http["timeout_seconds"]),
        log=log,
        current_season=settings.current_season,
    )
    result = BackfillResult(seasons=list(seasons))
    partial = start_date is not None or end_date is not None or max_games is not None
    for season in seasons:
        failed_before = len(result.failed_games)
        missing_before = len(result.possessions_missing)
        touched_regular = False
        for season_type in season_types:
            internal = normalize_season_type(season_type)
            _run_season_type(
                settings,
                active,
                season,
                internal,
                start_date,
                end_date,
                max_games,
                result,
                log,
                team_abbrs=team_abbrs,
            )
            if not is_isolated_season_type(internal):
                touched_regular = True
        # Preseason partitions must never rewrite Regular Season derived tables.
        if touched_regular:
            _rewrite_derived(settings, season, log, source=active)
        failed_here = len(result.failed_games) - failed_before
        missing_here = len(result.possessions_missing) - missing_before
        if (
            not partial
            and failed_here == 0
            and missing_here == 0
            and _season_is_older(season, settings.current_season)
            and any(not is_isolated_season_type(st) for st in season_types)
        ):
            for table in _FREEZE_TABLES:
                if stored_game_ids(settings, table, season) or table == "schedule":
                    if read_rows(settings, table, season):
                        mark_season_complete(settings, table, season)
                        log(f"Froze {table} {season}.")
        active.clear_schedule_cache()
    finish_run(settings)
    log(
        f"Backfill finished. Stored {result.stored_games} games, "
        f"skipped {result.skipped_games}, failed {len(result.failed_games)}, "
        f"possessions missing {len(result.possessions_missing)}."
    )
    if result.failed_games:
        log("Failed game ids: " + ", ".join(result.failed_games))
    if result.possessions_missing:
        log("Possessions missing: " + ", ".join(result.possessions_missing))
    return result


def _run_season_type(
    settings: Settings,
    source: NbaSource,
    season: str,
    season_type: str,
    start_date: date | None,
    end_date: date | None,
    max_games: int | None,
    result: BackfillResult,
    log,
    *,
    team_abbrs: set[str] | None = None,
) -> None:
    isolated = is_isolated_season_type(season_type)
    # Preseason is never frozen with Regular Season markers.
    if not isolated and all(
        season_is_complete(settings, table, season) for table in _FREEZE_TABLES
    ):
        log(f"{season} {season_type}: frozen, skipping.")
        return
    try:
        games = source.schedule(season, season_type)
    except Exception as exc:
        log(f"{season} {season_type}: schedule failed: {exc}")
        result.failed_games.append(f"{season}:{season_type}")
        return
    if team_abbrs:
        wanted = {abbr.upper() for abbr in team_abbrs}
        games = [
            game
            for game in games
            if game.home_abbr.upper() in wanted or game.away_abbr.upper() in wanted
        ]
    selected = [
        game
        for game in games
        if (start_date is None or game.game_date >= start_date)
        and (end_date is None or game.game_date <= end_date)
    ]
    selected.sort(key=lambda game: (game.game_date, game.game_id))
    finals = [game for game in selected if game.is_final]
    if max_games is not None:
        finals = finals[:max_games]
        keep = {game.game_id for game in finals}
        selected = [game for game in selected if game.game_id in keep or not game.is_final]
    st = season_type if isolated else None
    logged = stored_game_ids(settings, "player_game_logs", season, season_type=st)
    rated = stored_game_ids(settings, "player_game_rates", season, season_type=st)
    log(
        f"{season} {season_type}: {len(finals)} final games in range, "
        f"{sum(game.game_id in logged and game.game_id in rated for game in finals)} already stored."
    )
    rate_memory = read_rows(settings, "player_game_rates", season, season_type=st)
    done = 0
    failures = 0
    total = len(finals)
    for game in selected:
        if not game.is_final:
            _store_open(
                settings,
                "schedule",
                season,
                [schedule_row(season, game)],
                log,
                season_type=st,
            )
            continue
        if game.game_id in logged and game.game_id in rated:
            _store_open(
                settings,
                "schedule",
                season,
                [schedule_row(season, game)],
                log,
                season_type=st,
            )
            result.skipped_games += 1
            done += 1
            _log_progress(log, season, season_type, done, total, failures)
            continue
        try:
            status = _store_game(
                settings,
                source,
                season,
                game,
                logged,
                rated,
                rate_memory,
                log,
                season_type=st,
            )
        except SeasonFrozenError:
            result.skipped_games += 1
            done += 1
            _log_progress(log, season, season_type, done, total, failures)
            continue
        except Exception as exc:
            log(f"Failed {game.game_id} {game.game_date}: {exc}")
            result.failed_games.append(game.game_id)
            failures += 1
            done += 1
            _log_progress(log, season, season_type, done, total, failures)
            continue
        logged.add(game.game_id)
        if status == "complete":
            rated.add(game.game_id)
            result.stored_games += 1
        else:
            result.possessions_missing.append(game.game_id)
            failures += 1
            if status == "logged":
                result.stored_games += 1
        done += 1
        _log_progress(log, season, season_type, done, total, failures)


def _store_game(
    settings: Settings,
    source: NbaSource,
    season: str,
    game: ScheduleGame,
    logged: set[str],
    rated: set[str],
    rate_memory: list[dict],
    log,
    *,
    season_type: str | None = None,
) -> str:
    """Store one game. Returns complete, logged, or missing."""
    need_logs = game.game_id not in logged
    need_rates = game.game_id not in rated
    players: list[dict] = []
    team_points: dict[int, int] = {}
    if need_logs:
        players, team_points = _load_box(source, season, game)
    elif need_rates:
        players = _players_from_logs(settings, season, game.game_id, season_type=season_type)
        team_points = {
            game.home_team_id: game.home_pts or 0,
            game.away_team_id: game.away_pts or 0,
        }
    pace: dict[int, float] = {}
    overtime = 0
    rate_rows: list[dict] = []
    missing = False
    if need_rates:
        try:
            views = source.possession_views(
                game.game_id,
                players,
                historical=_historical(source, season),
            )
        except PossessionsMissing:
            missing = True
        else:
            rate_rows, pace, overtime = rates_from_possessions(season, game, players, views)
            align = bool(settings.config.get("blending", {}).get("align_box_usage", False))
            if align and players:
                logs_by_player = {
                    int(row["player_id"]): row
                    for row in player_rows_from_box(season, game, players, {
                        game.home_team_id: game.home_pts or 0,
                        game.away_team_id: game.away_pts or 0,
                    })
                }
                for rate in rate_rows:
                    box_log = logs_by_player.get(int(rate["player_id"]))
                    team_pace = pace.get(int(rate["team_id"]))
                    if box_log is not None and team_pace:
                        align_rate_row(rate, box_log, float(team_pace))
    if not team_points and players:
        team_points = {
            game.home_team_id: game.home_pts or 0,
            game.away_team_id: game.away_pts or 0,
        }
    if need_logs and players:
        _store_open(
            settings,
            "player_game_logs",
            season,
            player_rows_from_box(season, game, players, team_points),
            log,
            season_type=season_type,
        )
        _store_open(
            settings,
            "team_game_results",
            season,
            team_rows(season, game, team_points, pace, overtime),
            log,
            season_type=season_type,
        )
    elif players and not missing:
        _fill_team_pace(
            settings, season, game, team_points, pace, overtime, log, season_type=season_type
        )
    if need_rates and not missing:
        rate_memory[:] = [row for row in rate_memory if str(row["game_id"]) != game.game_id]
        rate_memory.extend(rate_rows)
        store_rows(
            settings,
            "player_game_rates",
            season,
            rate_memory,
            season_type=season_type,
            allow_historical=True,
        )
        # Compact assist network for this game (replace-merge into season file).
        try:
            edge_rows = assist_edges_from_possessions(
                season=season,
                game_id=game.game_id,
                game_date=game.game_date,
                possessions=views,
            )
            existing_edges = [
                row
                for row in read_rows(settings, "assist_edges", season)
                if str(row["game_id"]) != game.game_id
            ]
            store_rows(
                settings,
                "assist_edges",
                season,
                existing_edges + edge_rows,
                allow_historical=True,
            )
        except Exception as exc:
            log(f"assist_edges skipped for {game.game_id}: {exc}")
    _store_open(
        settings,
        "schedule",
        season,
        [schedule_row(season, game)],
        log,
        season_type=season_type,
    )
    if missing:
        log(
            f"Stored {game.game_id} {game.game_date} {game.away_abbr} at {game.home_abbr}. "
            "Possessions missing; box score and game logs were stored."
        )
        return "logged" if need_logs else "missing"
    log(f"Stored {game.game_id} {game.game_date} {game.away_abbr} at {game.home_abbr}.")
    return "complete"


def _log_progress(log, season: str, season_type: str, done: int, total: int, failures: int) -> None:
    if total and (done % 25 == 0 or done == total):
        log(f"{season} {season_type}: {done}/{total} games, failures {failures}")


def _fill_team_pace(
    settings,
    season: str,
    game: ScheduleGame,
    team_points,
    pace,
    overtime,
    log,
    *,
    season_type: str | None = None,
) -> None:
    """Write team rows, or fill pace when an earlier run stored the score without play-by-play."""
    if game.game_id not in stored_game_ids(
        settings, "team_game_results", season, season_type=season_type
    ):
        _store_open(
            settings,
            "team_game_results",
            season,
            team_rows(season, game, team_points, pace, overtime),
            log,
            season_type=season_type,
        )
        return
    if not pace:
        return
    existing = read_rows(settings, "team_game_results", season, season_type=season_type)
    if not any(str(row["game_id"]) == game.game_id and row.get("pace") is None for row in existing):
        return
    fresh = {int(row["team_id"]): row for row in team_rows(season, game, team_points, pace, overtime)}
    updated = []
    for row in existing:
        if str(row["game_id"]) == game.game_id and row.get("pace") is None:
            replacement = fresh.get(int(row["team_id"]))
            updated.append(replacement if replacement is not None else row)
        else:
            updated.append(row)
    rewrite_unfrozen_rows(
        settings,
        "team_game_results",
        season,
        updated,
        allow_historical=True,
        season_type=season_type,
    )


def _store_open(
    settings: Settings,
    table: str,
    season: str,
    rows: list[dict],
    log,
    *,
    season_type: str | None = None,
) -> None:
    try:
        store_rows(
            settings,
            table,
            season,
            rows,
            allow_historical=True,
            season_type=season_type,
        )
    except SeasonFrozenError as exc:
        log(str(exc))


def _players_from_logs(
    settings: Settings,
    season: str,
    game_id: str,
    *,
    season_type: str | None = None,
) -> list[dict]:
    return [
        {
            "player_id": row["player_id"],
            "team_id": row["team_id"],
            "minutes": row["minutes"],
            "name": row["player_name"],
            "starter": "1" if row.get("started") else "0",
            "played": "1",
        }
        for row in read_rows(settings, "player_game_logs", season, season_type=season_type)
        if str(row["game_id"]) == game_id
    ]


def _load_box(source: NbaSource, season: str, game: ScheduleGame) -> tuple[list[dict], dict[int, int]]:
    """Historical seasons read stats.nba.com first. The live box score is the fallback."""
    if _historical(source, season):
        loaded = _stats_box(source, game)
        if loaded is not None:
            return loaded
        records = _api_records(source, season, game)
        if records:
            return _api_records_as_box(game, records)
    try:
        return source.live_boxscore(game.game_id)
    except SourceUnavailable:
        if _historical(source, season):
            raise SourceUnavailable(f"no box score for {game.game_id}") from None
        records = _api_records(source, season, game)
        if not records:
            raise SourceUnavailable(f"no box score for {game.game_id}") from None
        return _api_records_as_box(game, records)


def _historical(source: NbaSource, season: str) -> bool:
    current = getattr(source, "current_season", None)
    return current is not None and season != current


def _stats_box(source: NbaSource, game: ScheduleGame) -> tuple[list[dict], dict[int, int]] | None:
    method = getattr(source, "stats_boxscore", None)
    if method is None:
        return None
    try:
        return method(game.game_id)
    except SourceUnavailable:
        return None
    except Exception as exc:
        source_log = getattr(source, "log", None)
        if source_log is not None:
            source_log(f"stats.nba.com box score failed for {game.game_id}: {exc}")
        return None


def _api_records(source: NbaSource, season: str, game: ScheduleGame) -> list[dict] | None:
    try:
        return source.api_player_rows(season, game.season_type, game.game_id)
    except Exception as exc:
        source_log = getattr(source, "log", None)
        if source_log is not None:
            source_log(f"stats.nba.com player log failed for {game.game_id}: {exc}")
        return None


def _api_records_as_box(game: ScheduleGame, records: list[dict]) -> tuple[list[dict], dict[int, int]]:
    players = []
    for record in records:
        players.append(
            {
                "player_id": record["PLAYER_ID"],
                "name": record.get("PLAYER_NAME"),
                "team_id": int(record["TEAM_ID"]),
                "team_abbreviation": record.get("TEAM_ABBREVIATION"),
                "played": "1",
                "starter": "0",
                "position": None,
                "minutes": record.get("MIN"),
                "points": record.get("PTS"),
                "reboundsTotal": record.get("REB"),
                "assists": record.get("AST"),
                "threePointersMade": record.get("FG3M"),
                "steals": record.get("STL"),
                "blocks": record.get("BLK"),
                "turnovers": record.get("TOV"),
                "fieldGoalsMade": record.get("FGM"),
                "fieldGoalsAttempted": record.get("FGA"),
                "threePointersAttempted": record.get("FG3A"),
                "freeThrowsMade": record.get("FTM"),
                "freeThrowsAttempted": record.get("FTA"),
                "reboundsOffensive": record.get("OREB"),
                "reboundsDefensive": record.get("DREB"),
                "plusMinusPoints": record.get("PLUS_MINUS"),
            }
        )
    points = {
        game.home_team_id: int(game.home_pts or 0),
        game.away_team_id: int(game.away_pts or 0),
    }
    return players, points


def _rewrite_derived(
    settings: Settings,
    season: str,
    log,
    *,
    source: NbaSource | None = None,
) -> None:
    logs = read_rows(settings, "player_game_logs", season)
    rates = read_rows(settings, "player_game_rates", season)
    teams = read_rows(settings, "team_game_results", season)
    if not logs and not rates and not teams:
        return
    store_rows(settings, "player_season_aggregates", season, player_season_aggregates(logs, rates))
    store_rows(settings, "team_season_aggregates", season, team_season_aggregates(teams))
    store_rows(settings, "team_zone_defense", season, team_zone_defense(season, logs, rates, teams))
    store_rows(settings, "team_position_defense", season, team_position_defense(season, logs))
    rebuild_team_rosters(
        settings,
        season,
        source=source,
        refresh_common=season == settings.current_season and source is not None,
        log=log,
    )
    log(f"Rewrote derived tables for {season}.")


def _season_is_older(season: str, current: str) -> bool:
    return season < current
