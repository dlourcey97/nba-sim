"""Grade stored DraftKings props against the box score.

Reads odds_cache/<date>/close_summary.json when that file has the game,
otherwise summary.json. Writes <data_dir>/prop_ledger.json. Does not call
the odds API.

Usage:
  PYTHONPATH=. python scripts/grade_prop_ledger.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nba_sim.settings import load_settings
from nba_sim.storage import read_rows
from outputs.edge_plays import norm_name

STAT_COLUMN = {"pts": "pts", "reb": "reb", "ast": "ast"}


def _boards(cache: Path) -> list[tuple[str, str, dict]]:
    """(date, source, payload) for every slate that has a prop file."""
    found = []
    if not cache.is_dir():
        return found
    for folder in sorted(path for path in cache.iterdir() if path.is_dir()):
        close_path = folder / "close_summary.json"
        open_path = folder / "summary.json"
        path = close_path if close_path.is_file() else open_path
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not payload.get("props"):
            continue
        source = "close" if path.name == "close_summary.json" else str(payload.get("kind") or "board")
        found.append((folder.name, source, payload))
    return found


def _logs(settings) -> dict[tuple[str, str], dict]:
    index: dict[tuple[str, str], dict] = {}
    collisions: set[tuple[str, str]] = set()
    for row in read_rows(settings, "player_game_logs", settings.current_season):
        name = norm_name(str(row.get("player_name") or ""))
        if not name:
            continue
        key = (str(row["game_date"])[:10], name)
        if key in index and int(index[key]["player_id"]) != int(row["player_id"]):
            collisions.add(key)
            continue
        index[key] = row
    for key in collisions:
        index.pop(key, None)
    return index


def _offers(settings) -> tuple[list[dict], list[dict]]:
    logs = _logs(settings)
    graded: list[dict] = []
    pending: list[dict] = []
    cache = Path(settings.data_dir) / "odds_cache"
    for slate, source, payload in _boards(cache):
        for game in payload.get("props") or []:
            for offer in game.get("players") or []:
                market = offer.get("market")
                if market not in STAT_COLUMN:
                    continue
                label = str(offer.get("player") or "")
                log = logs.get((slate, norm_name(label)))
                base = {
                    "date": slate,
                    "source": source,
                    "away": game.get("away"),
                    "home": game.get("home"),
                    "player": label,
                    "market": market,
                    "line": float(offer["point"]),
                    "over_price": offer.get("over"),
                    "under_price": offer.get("under"),
                }
                minutes = float(log.get("minutes") or 0) if log else 0.0
                if log is None or minutes <= 0:
                    pending.append(base)
                    continue
                actual = float(log.get(STAT_COLUMN[market]) or 0)
                line = base["line"]
                if actual > line:
                    side = "over"
                elif actual < line:
                    side = "under"
                else:
                    side = "push"
                graded.append(
                    {
                        **base,
                        "player_id": int(log["player_id"]),
                        "team": log.get("team_abbr"),
                        "minutes": round(minutes, 1),
                        "actual": actual,
                        "side": side,
                        "margin": round(actual - line, 2),
                    }
                )
    return graded, pending


def _players(offers: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for offer in offers:
        groups[(offer["player"], offer["market"])].append(offer)
    rows = []
    for (player, market), games in groups.items():
        games.sort(key=lambda item: item["date"])
        overs = sum(1 for item in games if item["side"] == "over")
        unders = sum(1 for item in games if item["side"] == "under")
        pushes = sum(1 for item in games if item["side"] == "push")
        margins = [item["margin"] for item in games]
        rows.append(
            {
                "player": player,
                "player_id": games[-1]["player_id"],
                "team": games[-1]["team"],
                "market": market,
                "n": len(games),
                "overs": overs,
                "unders": unders,
                "pushes": pushes,
                "mean_margin": round(sum(margins) / len(margins), 2),
                "games": [
                    {
                        "date": item["date"],
                        "line": item["line"],
                        "actual": item["actual"],
                        "minutes": item["minutes"],
                        "side": item["side"],
                    }
                    for item in games
                ],
            }
        )
    rows.sort(key=lambda item: (-item["n"], -abs(item["mean_margin"]), item["player"]))
    return rows


def main() -> int:
    settings = load_settings()
    graded, pending = _offers(settings)
    payload = {
        "graded_at": datetime.now(timezone.utc).isoformat(),
        "season": settings.current_season,
        "book": "draftkings",
        "graded_offers": len(graded),
        "pending_offers": len(pending),
        "offers": graded,
        "pending": pending,
        "players": _players(graded),
    }
    target = Path(settings.data_dir) / "prop_ledger.json"
    target.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    dates = sorted({row["date"] for row in graded})
    pending_dates = sorted({row["date"] for row in pending})
    same = [
        row
        for row in payload["players"]
        if row["n"] >= 3 and (row["overs"] == row["n"] or row["unders"] == row["n"])
    ]
    print(
        f"wrote {target} graded={len(graded)} pending={len(pending)} "
        f"dates={','.join(dates) or '-'} pending_dates={','.join(pending_dates) or '-'} "
        f"same_side={len(same)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
