"""Keep-rule test for the injury margin and total.

The published margin and total are the closed form. This shift is applied
after that form, so the test does not redraw possessions. Baseline is the
current published number. Variant adds the pre-tip RAPM shift. Win probability
is a normal around the margin; the width is read from the latest 2025-26
1,000-sim file and then frozen for the holdout. Difference is variant minus
baseline. A metric rejects only when its 95% interval lies entirely on the
worse side.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from backtest.bootstrap import paired_bootstrap
from ingest.injury_archive import load_injury_index
from nba_sim.settings import load_settings
from nba_sim.storage import read_rows
from outputs.edge_plays import norm_name
from projections.environment import environment_total
from projections.injury_margin import (
    build_rotation_table,
    game_shift,
    is_regular_starter,
    is_sitting,
    load_impact_ratings,
    rotation_record,
    team_gap,
)
from projections.net_margin import net_margin, published_pace

def _day(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


SIGMA_FLOOR = 8.0
SIGMA_CAP = 16.0
SIGMA_DEFAULT = 12.0


def _phi(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def _sigma(repo: Path) -> float:
    """Sim margin width from the newest 2025-26 games file. Frozen after that."""
    files = sorted(repo.glob("results/backtest/**/games.parquet"), key=lambda path: path.stat().st_mtime)
    chosen = None
    for path in reversed(files):
        if "2024" in str(path):
            continue
        try:
            table = pq.read_table(path, columns=["pred_margin", "home_win_prob"])
        except Exception:
            continue
        if table.num_rows < 500:
            continue
        chosen = table
        break
    if chosen is None:
        return SIGMA_DEFAULT
    margins = chosen.column("pred_margin").to_pylist()
    probs = chosen.column("home_win_prob").to_pylist()
    widths = []
    for margin, prob in zip(margins, probs):
        if margin is None or prob is None:
            continue
        margin = float(margin)
        prob = min(0.97, max(0.03, float(prob)))
        if abs(margin) < 1.5:
            continue
        # Inverse of the unit normal via a short search. Sign must agree.
        if (margin > 0) != (prob > 0.5):
            continue
        lo, hi = 4.0, 30.0
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            if _phi(margin / mid) > prob:
                lo = mid
            else:
                hi = mid
        widths.append(0.5 * (lo + hi))
    if len(widths) < 100:
        return SIGMA_DEFAULT
    width = float(np.median(widths))
    if width < SIGMA_FLOOR or width > SIGMA_CAP:
        return SIGMA_DEFAULT
    return width


def _rows(settings, season: str, sigma: float) -> tuple[list[dict], list[dict], dict]:
    results = read_rows(settings, "team_game_results", season)
    logs = read_rows(settings, "player_game_logs", season)
    injuries = load_injury_index(settings)
    ratings = load_impact_ratings(settings, season)
    table = build_rotation_table(logs)
    names: dict[tuple[str, str], int] = {}
    for row in logs:
        team = str(row.get("team_abbr") or "")
        name = norm_name(str(row.get("player_name") or ""))
        if team and name:
            names[(team, name)] = int(row["player_id"])
    by_game: dict[str, list[dict]] = defaultdict(list)
    for row in results:
        by_game[str(row["game_id"])].append(row)
    roster: dict[str, dict[date, set[int]]] = defaultdict(lambda: defaultdict(set))
    for row in logs:
        roster[str(row.get("team_abbr") or "")][_day(row.get("game_date"))].add(int(row["player_id"]))

    def ids_on(team: str, game_date: date) -> list[int]:
        found: set[int] = set()
        for played, players in roster[team].items():
            if played < game_date:
                found.update(players)
        return list(found)

    baseline_rows = []
    variant_rows = []
    starter_games = 0
    matched_outs = 0
    missed_outs = 0
    for game_id, sides in by_game.items():
        home = next((row for row in sides if str(row.get("home_away")) == "H"), None)
        away = next((row for row in sides if str(row.get("home_away")) == "A"), None)
        if home is None or away is None:
            continue
        game_date = _day(home.get("game_date"))
        home_abbr = str(home["team_abbr"])
        away_abbr = str(away["team_abbr"])
        margin = net_margin(results, as_of=game_date, home_abbr=home_abbr, away_abbr=away_abbr)
        total = environment_total(results, as_of=game_date, home_abbr=home_abbr, away_abbr=away_abbr)
        if margin is None or total is None:
            continue
        listed = injuries.get((game_date.isoformat(), f"{away_abbr}@{home_abbr}"), [])
        sitting: dict[str, set[int]] = {home_abbr: set(), away_abbr: set()}
        starter_out = False
        for entry in listed:
            if not is_sitting(str(entry.status or "")):
                continue
            team = str(entry.team_abbr or "")
            player_id = names.get((team, norm_name(str(entry.player_name or ""))))
            if player_id is None:
                missed_outs += 1
                continue
            matched_outs += 1
            sitting.setdefault(team, set()).add(player_id)
            record = rotation_record(table, team, player_id, game_date)
            if record is not None and is_regular_starter(*record):
                starter_out = True
        pace = published_pace(
            results,
            as_of=game_date,
            home_abbr=home_abbr,
            away_abbr=away_abbr,
            pace_prior=float((settings.config.get("context") or {}).get("team_pace_half_life_games", 8.0)),
        )
        home_gap = team_gap(
            table,
            ratings,
            team=home_abbr,
            roster_ids=ids_on(home_abbr, game_date),
            sitting=sitting.get(home_abbr, set()),
            as_of=game_date,
        )
        away_gap = team_gap(
            table,
            ratings,
            team=away_abbr,
            roster_ids=ids_on(away_abbr, game_date),
            sitting=sitting.get(away_abbr, set()),
            as_of=game_date,
        )
        margin_delta, total_delta = game_shift(home_gap, away_gap, pace=pace)
        actual_margin = float(home["pts"]) - float(home["opp_pts"])
        actual_total = float(home["pts"]) + float(home["opp_pts"])
        home_win = 1.0 if float(home["pts"]) > float(home["opp_pts"]) else 0.0
        base = {
            "game_id": game_id,
            "home_win_prob": _phi(margin / sigma),
            "home_win": home_win,
            "pred_margin": margin,
            "act_margin": actual_margin,
            "pred_total": total,
            "act_total": actual_total,
            "starter_out": starter_out,
        }
        variant = dict(base)
        variant["pred_margin"] = margin + margin_delta
        variant["pred_total"] = total + total_delta
        variant["home_win_prob"] = _phi(variant["pred_margin"] / sigma)
        baseline_rows.append(base)
        variant_rows.append(variant)
        if starter_out:
            starter_games += 1
    info = {
        "games": len(baseline_rows),
        "starter_out": starter_games,
        "matched_outs": matched_outs,
        "missed_outs": missed_outs,
        "ratings": len(ratings),
    }
    return baseline_rows, variant_rows, info


def _summarize(label: str, left: list[dict], right: list[dict]) -> dict:
    result = paired_bootstrap(left, right, n_boot=10000, seed=1)
    reject = [name for name, row in result.items() if row["low"] > 0]
    improve = [name for name, row in result.items() if row["high"] < 0]
    return {"slice": label, "verdict_reject": reject, "improve": improve, "metrics": result}


def main() -> None:
    settings = load_settings()
    sigma = _sigma(settings.repo_root)
    print(f"sigma {sigma:.2f}", flush=True)
    out = settings.repo_root / "results" / "backtest" / "keep_injury_margin"
    out.mkdir(parents=True, exist_ok=True)
    payload = {"sigma": sigma, "seasons": {}}
    for season in ("2025-26", "2024-25"):
        left, right, info = _rows(settings, season, sigma)
        print(f"{season} {json.dumps(info)}", flush=True)
        overall = _summarize("overall", left, right)
        starter_left = [row for row in left if row["starter_out"]]
        starter_right = [row for row in right if row["starter_out"]]
        starter = _summarize("starter_out", starter_left, starter_right)
        means = {}
        for name, key in (("brier", "home_win_prob"), ("margin", "pred_margin"), ("total", "pred_total")):
            if name == "brier":
                base = np.mean([(row["home_win_prob"] - row["home_win"]) ** 2 for row in left])
                var = np.mean([(row["home_win_prob"] - row["home_win"]) ** 2 for row in right])
            elif name == "margin":
                base = np.mean([abs(row["pred_margin"] - row["act_margin"]) for row in left])
                var = np.mean([abs(row["pred_margin"] - row["act_margin"]) for row in right])
            else:
                base = np.mean([abs(row["pred_total"] - row["act_total"]) for row in left])
                var = np.mean([abs(row["pred_total"] - row["act_total"]) for row in right])
            means[name] = {"baseline": float(base), "variant": float(var)}
        payload["seasons"][season] = {"info": info, "means": means, "overall": overall, "starter_out": starter}
        print(json.dumps({"season": season, "means": means, "overall": overall, "starter_out": starter}, indent=2), flush=True)
    (out / "verdict.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("INJURY MARGIN CHAIN DONE", flush=True)


if __name__ == "__main__":
    main()
