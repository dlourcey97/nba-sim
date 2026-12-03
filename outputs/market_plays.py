"""Paper spread and total alerts. Separate from the prop log.

A play is a news move: our margin or total changed, and the DraftKings number
did not. Nothing leaves paper until the mean closing line value is positive
on at least 50 closes.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from outputs.approaches import flat_profit
from outputs.edge_plays import no_vig

SPREAD_MOVE = 1.0
TOTAL_MOVE = 2.0
SIGMA_MARGIN = 12.0
SIGMA_TOTAL = 14.0
PAPER_CLOSES = 50
STAKE = 5.0


def _phi(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def spread_cover_prob(our_margin: float, home_point: float, *, sigma: float = SIGMA_MARGIN) -> float:
    """Probability the home team covers. home_point is DraftKings' home spread."""
    width = sigma if sigma > 1.0 else SIGMA_MARGIN
    return _phi((float(our_margin) + float(home_point)) / width)


def total_over_prob(our_total: float, line: float, *, sigma: float = SIGMA_TOTAL) -> float:
    width = sigma if sigma > 1.0 else SIGMA_TOTAL
    return _phi((float(our_total) - float(line)) / width)


def market_log_path(repo_root: Path) -> Path:
    return repo_root / "results" / "market_log.json"


def load_market_log(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"plays": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"plays": {}}
    payload.setdefault("plays", {})
    return payload


def _unchanged(old: float | None, new: float | None) -> bool:
    if old is None or new is None:
        return False
    return abs(float(old) - float(new)) < 0.01


def news_market_plays(
    *,
    game_id: str,
    matchup: str,
    old_margin: float | None,
    new_margin: float | None,
    old_total: float | None,
    new_total: float | None,
    prior: dict | None,
    current: dict | None,
) -> list[dict]:
    """Plays whose number moved and whose DraftKings line did not."""
    if not prior or not current:
        return []
    found = []
    if (
        old_margin is not None
        and new_margin is not None
        and abs(float(new_margin) - float(old_margin)) >= SPREAD_MOVE
        and _unchanged(prior.get("spread_point"), current.get("spread_point"))
    ):
        point = float(current["spread_point"])
        home_price = int(current.get("spread_home_price") or 0)
        away_price = int(current.get("spread_away_price") or 0)
        home_p = spread_cover_prob(float(new_margin), point)
        market_home, market_away = (no_vig(home_price, away_price) if home_price and away_price else (0.5, 0.5))
        side = "home" if home_p >= 0.5 else "away"
        our_p = home_p if side == "home" else 1.0 - home_p
        market_p = market_home if side == "home" else market_away
        odds = home_price if side == "home" else away_price
        found.append(
            {
                "kind": "spread",
                "game_id": game_id,
                "matchup": matchup,
                "side": side,
                "line": point if side == "home" else -point,
                "odds": odds,
                "our_number": float(new_margin),
                "our_p": our_p,
                "market_p": market_p,
            }
        )
    if (
        old_total is not None
        and new_total is not None
        and abs(float(new_total) - float(old_total)) >= TOTAL_MOVE
        and _unchanged(prior.get("total_point"), current.get("total_point"))
    ):
        line = float(current["total_point"])
        over_price = int(current.get("over") or 0)
        under_price = int(current.get("under") or 0)
        over_p = total_over_prob(float(new_total), line)
        market_over, market_under = (no_vig(over_price, under_price) if over_price and under_price else (0.5, 0.5))
        side = "over" if over_p >= 0.5 else "under"
        our_p = over_p if side == "over" else 1.0 - over_p
        market_p = market_over if side == "over" else market_under
        odds = over_price if side == "over" else under_price
        found.append(
            {
                "kind": "total",
                "game_id": game_id,
                "matchup": matchup,
                "side": side,
                "line": line,
                "odds": odds,
                "our_number": float(new_total),
                "our_p": our_p,
                "market_p": market_p,
            }
        )
    return found


def alert_text(play: dict, *, age_min: int) -> str:
    kind = "spread" if play["kind"] == "spread" else "total"
    number = "margin" if play["kind"] == "spread" else "total"
    odds = int(play.get("odds") or 0)
    price = f" ({odds:+d})" if odds else ""
    return (
        f"{play['matchup']} {kind}: DraftKings {play['side']} {float(play['line']):g}{price}. "
        f"Our {number} {float(play['our_number']):.1f}. "
        f"Our probability {100 * float(play['our_p']):.0f}% vs DraftKings {100 * float(play['market_p']):.0f}%. "
        f"{age_min} min since the report."
    )


def commit_market_plays(repo_root: Path, plays: list[dict], *, game_date: str, report_at: str | None) -> list[dict]:
    if not plays:
        return []
    path = market_log_path(repo_root)
    payload = load_market_log(path)
    fresh = []
    now = datetime.now(timezone.utc).isoformat()
    for play in plays:
        key = f"{play['kind']}|{play['game_id']}|{play['side']}"
        if key in payload["plays"]:
            continue
        payload["plays"][key] = {
            "flagged_at": now,
            "game_date": game_date,
            "report_at": report_at,
            "approach": "news",
            **play,
        }
        fresh.append(play)
    if not fresh:
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return fresh


def _close_value(play: dict) -> float | None:
    close = play.get("close_line")
    line = play.get("line")
    if close is None or line is None:
        return None
    if play.get("kind") == "total":
        gap = float(close) - float(line)
        return gap if play.get("side") == "over" else -gap
    # Home spread point. A shorter close means the home number beat the close.
    gap = float(line) - float(close)
    return gap if play.get("side") == "home" else -gap


def market_scoreboard_lines(repo_root: Path) -> list[str]:
    payload = load_market_log(market_log_path(repo_root))
    plays = list((payload.get("plays") or {}).values())
    lines = [
        "Spread and total alerts are paper, tracked apart from props. "
        "A side leaves paper when its mean closing line value is positive on at least 50 closes.",
    ]
    if not plays:
        lines.append("No spread or total alerts logged.")
        return lines
    lines.append("")
    lines.append("| Market | Logged | Graded | Hit | Claimed | CLV (n=) | Profit | Paper |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for kind in ("spread", "total"):
        rows = [row for row in plays if row.get("kind") == kind]
        graded = [row for row in rows if row.get("hit") is not None and row.get("push") is not True]
        hits = sum(1 for row in graded if row.get("hit"))
        claimed = (
            sum(float(row.get("our_p") or 0.0) for row in graded) / len(graded) if graded else None
        )
        closes = [value for row in rows if (value := _close_value(row)) is not None]
        clv = sum(closes) / len(closes) if closes else None
        profit = 0.0
        for row in graded:
            profit += flat_profit(float(row.get("odds") or 0), bool(row.get("hit")), stake=STAKE)
        paper = "yes"
        if len(closes) >= PAPER_CLOSES and clv is not None and clv > 0:
            paper = "no"
        hit_cell = "—" if not graded else f"{hits}/{len(graded)}"
        claim_cell = "—" if claimed is None else f"{100 * claimed:.1f}%"
        clv_cell = "—" if clv is None else f"{clv:+.2f} (n={len(closes)})"
        lines.append(
            f"| {kind} | {len(rows)} | {len(graded)} | {hit_cell} | {claim_cell} | {clv_cell} | ${profit:.2f} | {paper} |"
        )
    return lines
