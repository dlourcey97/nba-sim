"""Run projections + simulations + outputs for one or more games."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Sequence

from ingest.injuries import InjuryEntry, fetch_injuries_for_date, load_overrides, merge_injuries
from nba_sim.settings import Settings
from nba_sim.storage import finish_run, read_rows
from outputs.confidence import (
    ConfidentPick,
    confident_picks_for_game,
    double_double_candidates,
    excluded_player_ids,
    select_slate_picks,
)
from outputs.history import (
    fill_actuals_for_season,
    write_pick_history,
    write_prediction_history,
)
from outputs.json_writer import clear_latest, write_game_json
from outputs.slate_report import write_slate_report
from outputs.summarize import GameSummary, summarize_game
from projections.build import build_game_projections
from sim.engine import simulate_game


@dataclass
class SlateResult:
    summaries: list[GameSummary] = field(default_factory=list)
    json_paths: list[Path] = field(default_factory=list)
    history_rows: int = 0
    actuals_rows: int = 0
    confident_picks: list[ConfidentPick] = field(default_factory=list)
    double_doubles: list[ConfidentPick] = field(default_factory=list)
    report_path: Path | None = None


def run_game(
    settings: Settings,
    *,
    season: str,
    game_id: str,
    runs: int | None = None,
    seed: int | None = None,
    injuries: Sequence[InjuryEntry] | None = None,
    thresholds: Sequence[tuple[str, float]] | None = None,
    write_json: bool = True,
    write_history: bool = True,
    allow_historical: bool = False,
    clear_json_first: bool = False,
    history_model: str | None = None,
    write_typical: bool = True,
    write_report: bool = True,
) -> SlateResult:
    return run_slate(
        settings,
        season=season,
        game_ids=[game_id],
        runs=runs,
        seed=seed,
        injuries=injuries,
        thresholds=thresholds,
        write_json=write_json,
        write_history=write_history,
        allow_historical=allow_historical,
        clear_json_first=clear_json_first,
        history_model=history_model,
        write_typical=write_typical,
        write_report=write_report,
    )


def run_slate(
    settings: Settings,
    *,
    season: str,
    game_ids: Sequence[str] | None = None,
    game_date: date | None = None,
    runs: int | None = None,
    seed: int | None = None,
    injuries: Sequence[InjuryEntry] | None = None,
    thresholds: Sequence[tuple[str, float]] | None = None,
    write_json: bool = True,
    write_history: bool = True,
    allow_historical: bool = False,
    clear_json_first: bool = False,
    finish: bool = False,
    season_type: str | None = None,
    minutes_bundles: list | None = None,
    minutes_recent_decay: float | None = None,
    write_report: bool = True,
    report_banner: Sequence[str] | None = None,
    report_notes: Sequence[str] | None = None,
    report_assumptions: Sequence[str] | None = None,
    history_model: str | None = None,
    write_typical: bool = True,
) -> SlateResult:
    schedule = read_rows(settings, "schedule", season, season_type=season_type)
    selected = []
    for row in schedule:
        if game_ids is not None and str(row["game_id"]) not in set(game_ids):
            continue
        if game_date is not None and row["game_date"] != game_date:
            continue
        selected.append(row)
    if not selected:
        raise ValueError("no schedule games matched the request")

    injury_rows = list(injuries) if injuries is not None else []
    result = SlateResult()
    if clear_json_first and write_json:
        clear_latest(settings.repo_root)

    slate_date = game_date or selected[0]["game_date"]
    exclude_ids = excluded_player_ids(injury_rows, slate_date)
    raw_picks: list[ConfidentPick] = []
    raw_dds: list[ConfidentPick] = []
    started_flags: dict[int, bool] = {}
    projections = []

    for row in sorted(selected, key=lambda item: item["game_id"]):
        projection = build_game_projections(
            settings,
            season=season,
            game_id=str(row["game_id"]),
            injuries=injury_rows,
            as_of=row["game_date"],
            season_type=season_type,
            minutes_bundles=minutes_bundles,
            minutes_recent_decay=minutes_recent_decay,
        )
        projections.append(projection)
        for player in projection.players:
            started_flags[player.player_id] = bool(player.started)
        sim = simulate_game(
            projection,
            runs=runs,
            seed=seed,
            config=settings.config,
        )
        summary = summarize_game(projection, sim, thresholds=thresholds)
        # Confidence from raw arrays in memory only — never persist runs.
        raw_picks.extend(
            confident_picks_for_game(
                projection,
                sim,
                excluded_ids=exclude_ids,
            )
        )
        raw_dds.extend(double_double_candidates(projection, sim))
        # Typical-game narrative: persist one possession log + WP chart only.
        # WP grid is computed from the full sim cloud in memory, then discarded.
        if write_typical:
            try:
                from outputs.typical_game import (
                    build_typical_game,
                    format_typical_fit,
                    write_typical_game_artifacts,
                )

                _idx, typical_log = build_typical_game(
                    projection, sim, config=settings.config
                )
                chart_dir = settings.repo_root / "results" / "typical"
                paths = write_typical_game_artifacts(
                    projection=projection,
                    result=sim,
                    log=typical_log,
                    out_dir=chart_dir,
                )
                print(f"typical-game log {paths['log']}")
                print(f"typical-game viewer {paths['html']}")
                print(format_typical_fit(typical_log))
                result.json_paths.append(paths["html"])
            except Exception as exc:
                print(f"typical-game skipped for {projection.game_id}: {exc}")
        # Drop raw runs immediately (typical log already extracted).
        del sim
        result.summaries.append(summary)
        if write_json:
            result.json_paths.append(write_game_json(settings.repo_root, summary))
        if write_history:
            result.history_rows += write_prediction_history(
                settings,
                summary,
                allow_historical=allow_historical,
                model=history_model,
            )

    result.confident_picks = select_slate_picks(raw_picks, n_picks=8)
    result.double_doubles = sorted(
        raw_dds,
        key=lambda pick: (pick.confidence, pick.proj_minutes),
        reverse=True,
    )[:8]
    for pick in result.double_doubles:
        print(
            f"double-double {pick.player_name} {pick.team_abbr} vs {pick.opponent_abbr} "
            f"P={pick.confidence:.3f} pair={pick.range_label} min={pick.proj_minutes:.1f}"
        )
    sanity_lines: list[str] = []
    play_lines: list[str] = []
    warn_ids: set[int] = set()
    card = None
    if result.summaries:
        from outputs.edge_plays import load_prop_cache, select_plays
        from outputs.sanity import benchmarks_from_logs, check_slate

        logs = _slate_logs(settings, season)
        benchmarks = benchmarks_from_logs(logs)
        sanity = check_slate(
            result.summaries,
            benchmarks=benchmarks,
            injuries=injury_rows,
            game_date=slate_date,
        )
        sanity_lines = sanity.lines()
        warn_ids = {flag.player_id for flag in sanity.flags}
        for row in sanity_lines:
            print(f"sanity {row}")
        props = load_prop_cache(
            Path(settings.data_dir) / "odds_cache" / slate_date.isoformat() / "summary.json"
        )
        questionable = {
            int(entry.player_id)
            for entry in injury_rows
            if entry.player_id is not None
            and entry.game_date == slate_date
            and "QUESTION" in (entry.status or "").upper()
        }
        history = read_rows(settings, "prediction_history", season) if props else []
        features = settings.config.get("features") or {}
        market_blend = None
        if features.get("benter_blend"):
            market_blend = (
                float(features.get("benter_alpha", 0.0)),
                float(features.get("benter_beta", 1.0)),
            )
        card = select_plays(
            result.summaries,
            projections,
            props=props,
            benchmarks=benchmarks,
            logs=logs,
            season=season,
            history_rows=history,
            sanity=sanity,
            questionable_ids=questionable,
            market_blend=market_blend,
        )
        play_lines = card.lines()
        if not props:
            play_lines = ["No cached board for this date, so there is no play card."]
        for row in card.tops:
            row.approach = "plain"
            print(
                f"top-play {row.player_name} {row.stat} {row.side} {row.line:g} "
                f"edge={row.edge:.3f}"
            )

    if write_report and result.summaries:
        notes = list(report_notes or [])
        assumptions = list(report_assumptions or [])
        result.report_path = write_slate_report(
            settings.repo_root,
            game_date=slate_date.isoformat(),
            summaries=result.summaries,
            picks=result.confident_picks,
            double_doubles=result.double_doubles,
            injuries=injury_rows,
            banner=list(report_banner or []),
            notes=notes,
            assumptions=assumptions,
            projections_started=started_flags,
            sanity_lines=sanity_lines,
            play_lines=play_lines,
            warn_ids=warn_ids,
        )

    if write_history:
        logged_picks = list(result.confident_picks) + list(result.double_doubles)
        runs_used = int(result.summaries[0].runs) if result.summaries else 0
        seed_used = result.summaries[0].seed if result.summaries else None
        if logged_picks and result.summaries:
            result.history_rows += write_pick_history(
                settings,
                logged_picks,
                season=season,
                game_date=slate_date,
                runs=runs_used,
                seed=seed_used,
                allow_historical=allow_historical,
                model=history_model,
            )
        if card is not None:
            from outputs.approaches import (
                commit_approaches,
                consensus_plays,
                flag_timing,
                is_small_prop,
                line_entry,
                load_ledger,
                with_early_copies,
            )

            cache_path = (
                Path(settings.data_dir) / "odds_cache" / slate_date.isoformat() / "summary.json"
            )
            pulled_at = None
            if cache_path.is_file():
                pulled_at = json.loads(cache_path.read_text(encoding="utf-8")).get("pulled_at")
            ledger = load_ledger(cache_path.parent / "line_ledger.json")
            consensus = consensus_plays(
                result.summaries,
                props,
                questionable_ids=questionable,
                ledger=ledger,
                pulled_at=pulled_at,
            )
            tops = [row for row in card.tops if not is_small_prop(row.stat, row.line)]
            for row in tops:
                block = next(
                    (
                        item
                        for item in props
                        if item.get("away") == row.matchup.split("@")[0]
                        and item.get("home") == row.matchup.split("@")[1]
                    ),
                    None,
                )
                entry = None
                if block is not None:
                    entry = line_entry(
                        ledger, str(block.get("event_id") or ""), row.player_name, row.stat
                    )
                row.timing = flag_timing(entry)
            logged = commit_approaches(
                settings,
                with_early_copies(consensus + tops),
                season=season,
                game_date=slate_date,
                runs=runs_used,
                seed=seed_used,
            )
            result.history_rows += len(logged)
        result.actuals_rows = fill_actuals_for_season(
            settings,
            season,
            allow_historical=allow_historical,
        )
    if finish:
        finish_run(settings)
    return result


def _slate_logs(settings: Settings, season: str) -> list[dict]:
    year = int(str(season).split("-")[0])
    labels = [f"{year - back}-{str(year - back + 1)[-2:]}" for back in range(4)]
    rows: list[dict] = []
    for label in labels:
        rows.extend(read_rows(settings, "player_game_logs", label))
    return rows


def injuries_for_date(settings: Settings, game_date: date, *, fetch_pdf: bool = True) -> list[InjuryEntry]:
    overrides_path = settings.repo_root / "overrides.yaml"
    http = settings.config["http"]
    if fetch_pdf:
        return fetch_injuries_for_date(
            game_date,
            overrides_path=overrides_path,
            delay_seconds=float(http["delay_seconds"]),
            max_retries=int(http["max_retries"]),
            backoff_seconds=float(http["backoff_seconds"]),
            timeout_seconds=float(http["timeout_seconds"]),
        )
    overrides = load_overrides(overrides_path)
    return merge_injuries([], overrides, game_date=game_date)
