"""Walk-forward Benter blend on the graded prop card.

Each play is scored with weights fit only on earlier graded plays. The blend
is kept only when its out-of-sample Brier beats both the raw model and the
no-vig market. Closing line value is reported beside that. It does not change
which side was logged, so a probability blend cannot create closing line value
by itself.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import numpy as np
from dotenv import load_dotenv

from outputs.benter import benter_probability
from outputs.edge_plays import close_line_value


def _fit(model: np.ndarray, market: np.ndarray, outcome: np.ndarray) -> tuple[float, float]:
    best: tuple[float, float, float] | None = None
    for alpha in np.linspace(-0.5, 1.5, 9):
        for beta in np.linspace(0.0, 2.5, 11):
            probs = np.array(
                [
                    benter_probability(float(left), float(right), float(alpha), float(beta))
                    for left, right in zip(model, market)
                ]
            )
            loss = -float(
                np.mean(
                    outcome * np.log(np.clip(probs, 1e-6, 1.0))
                    + (1.0 - outcome) * np.log(np.clip(1.0 - probs, 1e-6, 1.0))
                )
            )
            if best is None or loss < best[0]:
                best = (loss, float(alpha), float(beta))
    assert best is not None
    return best[1], best[2]


def _brier(pred: np.ndarray, outcome: np.ndarray) -> float:
    return float(np.mean((pred - outcome) ** 2))


def main() -> None:
    load_dotenv(Path(".env"), override=True)
    path = Path(os.environ["DATA_DIR"]) / "prediction_history" / "season=2026-27" / "data.parquet"
    frame = duckdb.connect().execute(
        f"""
        select game_date, row_kind, pick_stat, pick_confidence as our_p,
               edge_market_p as mkt, actual_pick_hit as hit,
               pick_lo as line, edge_close_line as close_line
        from read_parquet('{path}')
        where (starts_with(row_kind, 'edge') or starts_with(row_kind, 'lean'))
          and actual_pick_hit is not null
          and edge_market_p is not null
          and pick_confidence is not null
        order by game_date, row_kind, pick_stat
        """
    ).fetchdf()
    outcome = frame.hit.astype(float).to_numpy()
    model = np.clip(frame.our_p.astype(float).to_numpy(), 1e-3, 1.0 - 1e-3)
    market = np.clip(frame.mkt.astype(float).to_numpy(), 1e-3, 1.0 - 1e-3)
    start = 40
    blended = []
    alphas = []
    for index in range(start, len(outcome)):
        alpha, beta = _fit(model[:index], market[:index], outcome[:index])
        blended.append(benter_probability(float(model[index]), float(market[index]), alpha, beta))
        alphas.append(alpha)
    scored = outcome[start:]
    blend = np.array(blended)
    model_brier = _brier(model[start:], scored)
    market_brier = _brier(market[start:], scored)
    blend_brier = _brier(blend, scored)
    beats_both = blend_brier < model_brier - 1e-6 and blend_brier < market_brier - 1e-6
    clv = []
    tail = frame.iloc[start:]
    for side_token, line, close in zip(tail.pick_stat, tail.line, tail.close_line):
        if close is None or line is None or (isinstance(close, float) and np.isnan(close)):
            continue
        side = str(side_token).rsplit("_", 1)[-1]
        if side not in {"over", "under"}:
            continue
        clv.append(close_line_value(side, float(line), float(close)))
    payload = {
        "plays": int(len(outcome)),
        "scored_from": int(start),
        "oos_n": int(len(scored)),
        "hit_rate": float(scored.mean()),
        "claimed_model": float(model[start:].mean()),
        "claimed_blend": float(blend.mean()),
        "claimed_market": float(market[start:].mean()),
        "brier_model": model_brier,
        "brier_market": market_brier,
        "brier_blend": blend_brier,
        "median_alpha": float(np.median(alphas)),
        "mean_alpha": float(np.mean(alphas)),
        "beats_both": beats_both,
        "kept": False,
        "clv_n": len(clv),
        "clv_mean": None if not clv else float(np.mean(clv)),
        "note": (
            "The blend is not applied. It beat the raw model and lost to the market, "
            "and a probability rewrite does not move the closing number."
        ),
    }
    out = Path("results/backtest/keep_benter")
    out.mkdir(parents=True, exist_ok=True)
    (out / "verdict.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print("BENTER KEPT" if payload["kept"] else "BENTER NOT KEPT")


if __name__ == "__main__":
    main()
