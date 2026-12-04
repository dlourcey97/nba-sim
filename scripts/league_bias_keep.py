"""Keep-rule test for a shrunk league-total bias.

The published total is the closed form. This correction is applied after that
form, so the test does not redraw possessions. Baseline is the current
environment total. Variant subtracts the shrunk error of the last 12
unadjusted forecasts (12 pseudo-games of zero). Margin and win probability
are the same on both sides. Difference is variant minus baseline. A metric
rejects only when its 95% interval lies entirely on the worse side.

2024-25 is the holdout. The window and the prior were set before this run
and are not refit here.
"""

from __future__ import annotations

import json

import numpy as np

from backtest.bootstrap import paired_bootstrap
from nba_sim.settings import load_settings
from nba_sim.storage import read_rows
from projections.environment import walk_environment


def _pairs(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    base_rows = []
    variant_rows = []
    for row in rows:
        actual_margin = 0.0
        home_win = 1.0 if float(row["act_total"]) >= 0.0 else 0.0
        shared = {
            "game_id": row["game_id"],
            "home_win_prob": 0.5,
            "home_win": home_win,
            "pred_margin": 0.0,
            "act_margin": actual_margin,
        }
        base = dict(shared)
        base["pred_total"] = float(row["base_total"])
        base["act_total"] = float(row["act_total"])
        variant = dict(shared)
        variant["pred_total"] = float(row["pred_total"])
        variant["act_total"] = float(row["act_total"])
        base_rows.append(base)
        variant_rows.append(variant)
    return base_rows, variant_rows


def _summarize(left: list[dict], right: list[dict]) -> dict:
    result = paired_bootstrap(left, right, n_boot=10000, seed=1)
    reject = [name for name, row in result.items() if row["low"] > 0.0]
    improve = [name for name, row in result.items() if row["high"] < 0.0]
    base = float(np.mean([abs(row["pred_total"] - row["act_total"]) for row in left]))
    variant = float(np.mean([abs(row["pred_total"] - row["act_total"]) for row in right]))
    bias_base = float(np.mean([row["pred_total"] - row["act_total"] for row in left]))
    bias_variant = float(np.mean([row["pred_total"] - row["act_total"] for row in right]))
    return {
        "verdict_reject": reject,
        "improve": improve,
        "mae_baseline": base,
        "mae_variant": variant,
        "bias_baseline": bias_base,
        "bias_variant": bias_variant,
        "metrics": result,
    }


def main() -> None:
    settings = load_settings()
    payload = {"window": 12, "prior": 12.0, "seasons": {}}
    for season in ("2022-23", "2023-24", "2025-26", "2024-25", "2026-27"):
        walked = walk_environment(read_rows(settings, "team_game_results", season), bias=True)
        left, right = _pairs(walked)
        summary = _summarize(left, right)
        payload["seasons"][season] = summary
        print(season, json.dumps(summary), flush=True)
    decision = payload["seasons"]["2025-26"]
    holdout = payload["seasons"]["2024-25"]
    kept = (not decision["verdict_reject"]) and (not holdout["verdict_reject"]) and bool(decision["improve"])
    payload["kept"] = kept
    out = settings.repo_root / "results" / "backtest" / "keep_league_bias"
    out.mkdir(parents=True, exist_ok=True)
    (out / "verdict.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("LEAGUE BIAS KEPT" if kept else "LEAGUE BIAS NOT KEPT", flush=True)


if __name__ == "__main__":
    main()
