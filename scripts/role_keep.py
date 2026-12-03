"""Keep-rule test for the role-responsive minute and usage weight.

Both sides are the current engine. The variant turns the flag on. 1,000 sims,
seed 1, four workers. Difference is variant minus baseline. A metric rejects
only when its 95% interval lies entirely on the worse side.
"""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path

from backtest.bootstrap import paired_bootstrap
from backtest.evaluate import _write_game_rows, evaluate_seasons
from nba_sim.settings import load_settings


def _run(side: str, season: str) -> None:
    settings = load_settings()
    config = deepcopy(settings.config)
    config.setdefault("features", {})["role_responsive"] = side == "variant"
    out = settings.repo_root / "results" / "backtest" / "keep_role" / f"{side}_{season}"
    out.mkdir(parents=True, exist_ok=True)
    report = evaluate_seasons(
        settings,
        [season],
        runs=1000,
        seed=1,
        workers=4,
        config_override=config,
        progress_every=50,
    )
    (out / "metrics.json").write_text(json.dumps(report.as_dict(), indent=2) + "\n", encoding="utf-8")
    _write_game_rows(out / "games.parquet", report.game_rows or [])
    print(
        f"DONE {side} {season} games={report.games} "
        f"brier={report.brier_win:.4f} margin={report.mae_margin:.3f} "
        f"total={report.mae_total:.3f} winners={report.winner_accuracy:.3f} "
        f"stars={report.star_pred_mean:.2f}/{report.star_act_mean:.2f} n={report.star_players}",
        flush=True,
    )


def _bootstrap(season: str) -> None:
    import pyarrow.parquet as pq

    settings = load_settings()
    root = settings.repo_root / "results" / "backtest" / "keep_role"
    left = pq.read_table(root / f"baseline_{season}" / "games.parquet").to_pylist()
    right = pq.read_table(root / f"variant_{season}" / "games.parquet").to_pylist()
    result = paired_bootstrap(left, right, n_boot=10000, seed=1)
    reject = [name for name, row in result.items() if row["low"] > 0]
    improve = [name for name, row in result.items() if row["high"] < 0]
    verdict = "reject" if reject else "keep"
    payload = {
        "season": season,
        "verdict": verdict,
        "reject": reject,
        "improve": improve,
        "metrics": result,
    }
    path = root / f"bootstrap_{season}.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2), flush=True)


def main() -> None:
    command = sys.argv[1]
    if command == "bootstrap":
        _bootstrap(sys.argv[2])
        return
    _run(command, sys.argv[2])


if __name__ == "__main__":
    main()
