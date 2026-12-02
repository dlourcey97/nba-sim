"""Run one game, then force minutes and box rates onto the dunks averages.

The normal projection path already blends same-day EPM, that night's box,
and team ratings (see projections/dunks.py). This script is a separate
experiment: it averages every stored box file and calibrates the sim until
the counting stats match. It does not read EPM or sportsbook lines.
"""

from __future__ import annotations

import subprocess
import sys
from collections import defaultdict
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nba_sim.settings import load_settings
from outputs.pipeline import injuries_for_date
from outputs.summarize import summarize_game
from outputs.typical_game import build_typical_game, format_typical_fit, write_typical_game_artifacts
from projections.build import GameProjection, build_game_projections
from sim.engine import simulate_game

_COUNT_KEYS = ("minutes", "pts", "reb", "ast", "stl", "blk", "tov", "fg3m")
_THREE_SHARES = ("left_corner_3_share", "right_corner_3_share", "above_break_3_share")


def load_dunks_box(data_dir: Path) -> dict[int, dict]:
    """Average every pregame box line stored under external/dunks."""
    files = sorted((data_dir / "external" / "dunks").glob("box_*.parquet"))
    if not files:
        raise SystemExit("no dunks box files found")
    grouped: dict[int, list[dict]] = defaultdict(list)
    for path in files:
        for row in pq.read_table(path).to_pylist():
            grouped[int(row["player_id"])].append(row)
    averaged: dict[int, dict] = {}
    for player_id, rows in grouped.items():
        item = {
            "player_name": str(rows[-1]["player_name"]),
            "team_abbr": str(rows[-1]["team_abbr"]),
            "games": len(rows),
            "dates": sorted({str(row["game_date"]) for row in rows}),
        }
        for key in _COUNT_KEYS:
            vals = [float(row[key]) for row in rows if row.get(key) is not None]
            item[key] = float(np.mean(vals)) if vals else 0.0
        averaged[player_id] = item
    print(
        f"dunks box files={len(files)} players={len(averaged)}",
        flush=True,
    )
    return averaged


def _apply_minutes(projection: GameProjection, targets: dict[int, dict]) -> int:
    applied = 0
    for player in projection.players:
        if player.minutes.out or player.status.lower() in {"out", "doubtful"}:
            continue
        target = targets.get(player.player_id)
        if target is None or target["minutes"] <= 0:
            continue
        player.minutes = replace(
            player.minutes,
            mean=float(target["minutes"]),
            sd=2.0,
            play_prob=0.98 if target["minutes"] >= 10 else 0.8,
        )
        applied += 1
    return applied


def _scale(current: float, target: float) -> float:
    if target <= 0.15:
        return 0.45 if current > 0.4 else 1.0
    if current < 0.2:
        return 1.35
    return float(np.clip(target / current, 0.35, 1.75))


def _calibrate(projection: GameProjection, targets: dict[int, dict], sim) -> None:
    by_id = {int(pid): index for index, pid in enumerate(sim.player_ids)}
    for player in projection.players:
        target = targets.get(player.player_id)
        if target is None or player.minutes.out or target["minutes"] <= 0:
            continue
        index = by_id.get(player.player_id)
        if index is None:
            continue
        minutes = float(np.mean(sim.minutes[index]))
        if minutes < 1.0:
            continue
        per = target["minutes"] if target["minutes"] > 0 else minutes
        rates = player.rates
        updates = {}
        updates["usage"] = float(
            np.clip(rates.usage * _scale(float(np.mean(sim.pts[index])), target["pts"] * minutes / per), 0.02, 0.42)
        )
        reb_scale = _scale(float(np.mean(sim.reb[index])), target["reb"] * minutes / per)
        updates["oreb_rate"] = float(np.clip(rates.oreb_rate * reb_scale, 0.01, 0.22))
        updates["dreb_rate"] = float(np.clip(rates.dreb_rate * reb_scale, 0.02, 0.40))
        updates["ast_rate"] = float(
            np.clip(rates.ast_rate * _scale(float(np.mean(sim.ast[index])), target["ast"] * minutes / per), 0.02, 0.55)
        )
        updates["stl_rate"] = float(
            np.clip(rates.stl_rate * _scale(float(np.mean(sim.stl[index])), target["stl"] * minutes / per), 0.002, 0.06)
        )
        updates["blk_rate"] = float(
            np.clip(rates.blk_rate * _scale(float(np.mean(sim.blk[index])), target["blk"] * minutes / per), 0.001, 0.08)
        )
        updates["tov_rate"] = float(
            np.clip(rates.tov_rate * _scale(float(np.mean(sim.tov[index])), target["tov"] * minutes / per), 0.02, 0.18)
        )
        three_scale = _scale(float(np.mean(sim.fg3m[index])), target["fg3m"] * minutes / per)
        for name in _THREE_SHARES:
            updates[name] = float(getattr(rates, name)) * three_scale
        player.rates = replace(rates, **updates).normalize_shares()


def _print_table(summary, targets: dict[int, dict]) -> None:
    print("PLAYER LINES  dunks input -> sim median MIN/PTS/REB/AST", flush=True)
    players = sorted(
        summary.players,
        key=lambda player: (player.team_abbr, -player.stats["min"].p50),
    )
    for player in players:
        if player.stats["min"].p50 < 8 and player.player_id not in targets:
            continue
        target = targets.get(player.player_id)
        dunks = "no dunks line"
        if target is not None:
            dunks = (
                f"{target['minutes']:.0f}/{target['pts']:.0f}/"
                f"{target['reb']:.0f}/{target['ast']:.0f} ({target['games']}g {','.join(target['dates'])})"
            )
        print(
            f"  {player.team_abbr} {player.player_name:28} {dunks:42} -> "
            f"{player.stats['min'].p50:.1f}/{player.stats['pts'].p50:.1f}/"
            f"{player.stats['reb'].p50:.1f}/{player.stats['ast'].p50:.1f}",
            flush=True,
        )


def main() -> int:
    settings = load_settings()
    targets = load_dunks_box(settings.data_dir)
    slate = date(2026, 10, 31)
    game_id = "0022600153"
    injuries = injuries_for_date(settings, slate, fetch_pdf=True)
    projection = build_game_projections(
        settings,
        season=settings.current_season,
        game_id=game_id,
        injuries=injuries,
        as_of=slate,
    )
    applied = _apply_minutes(projection, targets)
    print(f"minutes set from dunks for {applied} players", flush=True)
    for name in ("Isaiah Hartenstein", "Aday Mara"):
        row = next((item for item in targets.values() if item["player_name"] == name), None)
        print(f"input {name}: {row}", flush=True)

    for round_index in (1, 2):
        probe = simulate_game(projection, runs=2000, seed=42, config=settings.config)
        _calibrate(projection, targets, probe)
        print(f"calibrated pass {round_index}", flush=True)
        del probe

    sim = simulate_game(projection, runs=10000, seed=42, config=settings.config)
    summary = summarize_game(projection, sim)
    home = 100.0 * summary.home_win_prob
    print(
        f"OKC {100 - home:.1f}%  HOU {home:.1f}%  "
        f"median OKC {summary.away_pts.p50:.1f} HOU {summary.home_pts.p50:.1f}  "
        f"spread {summary.margin.p50:+.1f}  total {summary.total.p50:.1f}",
        flush=True,
    )
    _print_table(summary, targets)
    _idx, log = build_typical_game(projection, sim, config=settings.config)
    paths = write_typical_game_artifacts(
        projection=projection,
        result=sim,
        log=log,
        out_dir=settings.repo_root / "results" / "typical",
    )
    print(format_typical_fit(log), flush=True)
    print(f"replay {paths['html']}", flush=True)
    subprocess.run(["open", str(paths["html"])], check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
