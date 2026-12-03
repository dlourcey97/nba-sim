"""Paper prop approaches, tracked separately from a raw disagreement with DraftKings.

News, consensus, and open-board plays are logged beside the old plain card.
Nothing leaves paper until its mean closing line value is positive on at least
50 plays. The sim never reads these lines.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from outputs.edge_plays import EdgePlay, no_vig, norm_name
from outputs.history import write_edge_history

APPROACHES = ("news", "consensus", "early", "plain")
PAPER_CLOSES = 50
STAKE = 5.0
SMALL_LINES = {("reb", 1.5), ("reb", 2.5), ("ast", 1.5), ("ast", 2.5)}
POINT_GAP = 0.5
PRICE_GAP = 0.03


def primary_offer(outcomes: Sequence[dict]) -> dict[str, float] | None:
    """The two-sided line closest to a coin flip. Alternate lines are farther from even."""
    by_point: dict[float, dict[str, float]] = {}
    for outcome in outcomes:
        point = outcome.get("point")
        side = str(outcome.get("name") or "").lower()
        if point is None or side not in {"over", "under"}:
            continue
        row = by_point.setdefault(float(point), {"point": float(point)})
        row[side] = int(outcome.get("price") or 0)
    best: dict[str, float] | None = None
    best_gap = 9.0
    for row in by_point.values():
        over = int(row.get("over") or 0)
        under = int(row.get("under") or 0)
        if not over or not under:
            continue
        over_p, _under_p = no_vig(over, under)
        gap = abs(over_p - 0.5)
        if best is None or gap < best_gap - 1e-12:
            best = {"point": float(row["point"]), "over": over, "under": under}
            best_gap = gap
    return best


def consensus_view(books: dict[str, dict]) -> dict[str, Any] | None:
    """DraftKings against the other books. None when the number is not off, or the board is thin.

    The consensus probability is the mean no-vig of the other books at the
    median line. DraftKings is off when its line is at least half a point from
    that median, or, on the same line, its no-vig is at least three points away.
    """
    dk = books.get("draftkings")
    if not dk or dk.get("over") is None or dk.get("under") is None or dk.get("point") is None:
        return None
    usable = []
    for key, row in books.items():
        if key == "draftkings":
            continue
        if row.get("over") is None or row.get("under") is None or row.get("point") is None:
            continue
        usable.append(row)
    if len(usable) < 2:
        return None
    points = [float(row["point"]) for row in usable] + [float(dk["point"])]
    points.sort()
    mid = len(points) // 2
    median = points[mid] if len(points) % 2 else (points[mid - 1] + points[mid]) / 2.0
    others = [row for row in usable if abs(float(row["point"]) - median) <= 0.01]
    if len(others) < 2:
        others = [row for row in usable if abs(float(row["point"]) - median) <= POINT_GAP]
    if len(others) < 2:
        return None
    cons_over = sum(no_vig(int(row["over"]), int(row["under"]))[0] for row in others) / len(others)
    dk_over, dk_under_p = no_vig(int(dk["over"]), int(dk["under"]))
    off_line = abs(float(dk["point"]) - median) >= POINT_GAP - 1e-9
    off_price = abs(float(dk["point"]) - median) <= 0.01 and abs(dk_over - cons_over) >= PRICE_GAP
    if not off_line and not off_price:
        return None
    if float(dk["point"]) > median + 1e-9:
        side = "under"
    elif float(dk["point"]) < median - 1e-9:
        side = "over"
    else:
        side = "over" if cons_over > dk_over else "under"
    cons_p = cons_over if side == "over" else 1.0 - cons_over
    # A higher DraftKings number is only an under when the other books already
    # lean under at their own, lower number. The reverse is an over.
    if cons_p < 0.50:
        return None
    market_p = dk_over if side == "over" else dk_under_p
    odds = int(dk["over"] if side == "over" else dk["under"])
    return {
        "side": side,
        "consensus_point": median,
        "consensus_p": cons_p,
        "market_p": market_p,
        "odds": odds,
        "dk_point": float(dk["point"]),
        "n_books": 1 + len(usable),
        "gap": abs(float(dk["point"]) - median) + abs(cons_p - market_p),
    }


def is_small_prop(stat: str, line: float) -> bool:
    """1.5 and 2.5 assist and rebound lines stay off the card."""
    return any(stat == code and abs(line - point) < 0.01 for code, point in SMALL_LINES)


def _small_line(stat: str, line: float) -> bool:
    return is_small_prop(stat, line)


def load_ledger(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"lines": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"lines": {}}
    payload.setdefault("lines", {})
    return payload


def save_ledger(path: Path, ledger: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")


def note_lines(ledger: dict[str, Any], props: Sequence[dict], pulled_at: str) -> dict[str, Any]:
    """Remember the first time each DraftKings number was seen, and later moves."""
    lines = ledger.setdefault("lines", {})
    for block in props:
        event_id = str(block.get("event_id") or "")
        for row in block.get("players") or []:
            point = row.get("point")
            if point is None:
                continue
            key = f"{event_id}|{norm_name(str(row.get('player') or ''))}|{row.get('market')}"
            entry = lines.get(key)
            seen = float(point)
            if entry is None:
                lines[key] = {
                    "first_seen": pulled_at,
                    "first_point": seen,
                    "point": seen,
                    "last_seen": pulled_at,
                    "moves": [],
                }
                continue
            if abs(float(entry["point"]) - seen) > 1e-9:
                entry.setdefault("moves", []).append({"at": pulled_at, "point": seen})
                entry["point"] = seen
            entry["last_seen"] = pulled_at
    return ledger


def line_entry(ledger: dict[str, Any], event_id: str, player: str, stat: str) -> dict[str, Any] | None:
    key = f"{event_id}|{norm_name(player)}|{stat}"
    return (ledger.get("lines") or {}).get(key)


def flag_timing(entry: dict[str, Any] | None) -> str:
    """Early means the DraftKings number is still the first one we stored.

    A later flag is a number that has already moved, or a news reaction.
    The clock on the first pull is not the test: an unchanged open can be
    flagged at 11 AM and it is still the open.
    """
    if entry is None:
        return "early"
    if entry.get("moves"):
        return "later"
    first = entry.get("first_point")
    current = entry.get("point")
    if first is None or current is None:
        return "early"
    if abs(float(current) - float(first)) > 1e-9:
        return "later"
    return "early"


def _engine_agrees(side: str, median: float, line: float) -> bool:
    if side == "over":
        return median > line
    return median < line


def consensus_plays(
    summaries: Sequence[Any],
    props: Sequence[dict],
    *,
    questionable_ids: set[int],
    ledger: dict[str, Any],
    pulled_at: str | None,
) -> list[EdgePlay]:
    """DraftKings numbers off the other books, on the side the sim median also takes."""
    by_game = {(summary.away_abbr, summary.home_abbr): summary for summary in summaries}
    found: list[tuple[float, EdgePlay]] = []
    for block in props:
        summary = by_game.get((block.get("away"), block.get("home")))
        if summary is None:
            continue
        players = {norm_name(player.player_name): player for player in summary.players}
        for row in block.get("players") or []:
            stat = str(row.get("market") or "")
            if stat not in {"pts", "reb", "ast"}:
                continue
            match = players.get(norm_name(str(row.get("player") or "")))
            if match is None or stat not in match.stats or "min" not in match.stats:
                continue
            if match.player_id in questionable_ids:
                continue
            if float(match.stats["min"].p50) < 24.0:
                continue
            line = float(row.get("point") or 0.0)
            if _small_line(stat, line):
                continue
            books = dict(row.get("books") or {})
            if "draftkings" not in books and row.get("over") is not None and row.get("under") is not None:
                books["draftkings"] = {
                    "point": line,
                    "over": int(row["over"]),
                    "under": int(row["under"]),
                }
            view = consensus_view(books)
            if view is None or view["side"] is None:
                continue
            median = float(match.stats[stat].p50)
            if not _engine_agrees(view["side"], median, float(view["dk_point"])):
                continue
            entry = line_entry(ledger, str(block.get("event_id") or ""), match.player_name, stat)
            play = EdgePlay(
                tier="top",
                player_id=match.player_id,
                player_name=match.player_name,
                team_abbr=match.team_abbr,
                opponent_abbr=match.opponent_abbr,
                game_id=summary.game_id,
                matchup=f"{summary.away_abbr}@{summary.home_abbr}",
                stat=stat,
                side=view["side"],
                line=float(view["dk_point"]),
                odds=int(view["odds"]),
                our_p=float(view["consensus_p"]),
                market_p=float(view["market_p"]),
                edge=float(view["consensus_p"]) - float(view["market_p"]),
                sim_p50=median,
                sim_mean=float(match.stats[stat].mean),
                season_avg=None,
                last10=None,
                minutes=float(match.stats["min"].p50),
                failed="",
                calibration=f"consensus {int(view['n_books'])} books",
                approach="consensus",
                timing=flag_timing(entry),
            )
            found.append((float(view["gap"]), play))
    found.sort(key=lambda item: -item[0])
    kept: list[EdgePlay] = []
    per_player: dict[int, int] = {}
    for _gap, play in found:
        if per_player.get(play.player_id, 0) >= 2:
            continue
        per_player[play.player_id] = per_player.get(play.player_id, 0) + 1
        kept.append(play)
    return kept


def with_early_copies(plays: Sequence[EdgePlay]) -> list[EdgePlay]:
    """An open-board play is also logged as early, once per prop."""
    out = list(plays)
    seen: set[tuple[int, str, str]] = set()
    for play in plays:
        key = (play.player_id, play.stat, play.side)
        if play.timing != "early" or key in seen:
            continue
        seen.add(key)
        out.append(replace(play, approach="early"))
    return out


def approach_log_path(repo_root: Path) -> Path:
    return repo_root / "results" / "approach_log.json"


def _log_key(play: EdgePlay) -> str:
    return f"{play.approach}|{play.game_id}|{play.player_id}|{play.stat}|{play.side}"


def load_approach_log(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"plays": {}}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"plays": {}}
    payload.setdefault("plays", {})
    return payload


def commit_approaches(
    settings: Any,
    plays: Sequence[EdgePlay],
    *,
    season: str,
    game_date,
    runs: int,
    seed: int | None,
    first_seen: dict[tuple[str, int, str, str], str] | None = None,
) -> list[EdgePlay]:
    """Log each approach once. A later pull does not refresh the flag time."""
    if not plays:
        return []
    path = approach_log_path(settings.repo_root)
    payload = load_approach_log(path)
    fresh: list[EdgePlay] = []
    now = datetime.now(timezone.utc).isoformat()
    seen_times = first_seen or {}
    for play in plays:
        if not play.approach:
            continue
        key = _log_key(play)
        if key in payload["plays"]:
            continue
        payload["plays"][key] = {
            "flagged_at": now,
            "first_seen": seen_times.get((play.game_id, play.player_id, play.stat, play.side)),
            "timing": play.timing or "later",
            "approach": play.approach,
        }
        fresh.append(play)
    if not fresh:
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    write_edge_history(
        settings,
        fresh,
        season=season,
        game_date=game_date,
        runs=runs,
        seed=seed,
    )
    return fresh


def flat_profit(odds: float, hit: bool, *, stake: float = STAKE) -> float:
    price = int(round(float(odds)))
    if price == 0:
        return 0.0
    if not hit:
        return -stake
    if price < 0:
        return stake * (100.0 / -price)
    return stake * (price / 100.0)


def _settle(item: dict) -> tuple[str | None, float | None]:
    actual = item.get("actual")
    line = item.get("line")
    if actual is not None and line is not None and float(actual) == float(line):
        return "push", 0.0
    if item.get("hit") is None:
        return None, None
    odds = item.get("odds")
    if odds is None:
        return ("hit" if item["hit"] else "miss"), None
    return ("hit" if item["hit"] else "miss"), flat_profit(float(odds), bool(item["hit"]))


def _bucket(item: dict) -> str | None:
    token = str(item.get("token") or "")
    if token == "parlay":
        return None
    if token in {"news", "consensus", "early"}:
        return token
    if token in {"", "plain"}:
        return "plain"
    return None


def leaves_paper(closes: Sequence[float]) -> bool:
    if len(closes) < PAPER_CLOSES:
        return False
    return sum(closes) / len(closes) > 0.0


def approach_scoreboard_lines(grades: Sequence[dict]) -> list[str]:
    """Hit rate, claim, closing line value, and a flat $5 profit for each approach."""
    lines = [
        "## Approach scoreboard",
        "",
        "News, consensus, open-board, and plain (model versus DraftKings) are paper. "
        "An approach leaves paper only after its mean closing line value is positive "
        "on at least 50 plays. The keep-or-drop read is after two to three weeks. "
        "Profit is a flat $5 at the logged American price. A push is a scratch and "
        "is left out of the hit rate.",
        "",
    ]
    grouped: dict[str, list[dict]] = {name: [] for name in APPROACHES}
    for item in grades:
        name = _bucket(item)
        if name is not None:
            grouped[name].append(item)
    lines.append("| Approach | Hit | Claimed | CLV | Beat close | Profit | Paper |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | --- |")
    ready: list[str] = []
    for name in APPROACHES:
        rows = grouped[name]
        settled = []
        closes = []
        claimed_vals = []
        profits = []
        for item in rows:
            state, profit = _settle(item)
            if state in {"hit", "miss"}:
                settled.append(state)
                claimed_vals.append(float(item.get("confidence") or 0.0))
            if item.get("clv") is not None and state in {"hit", "miss", "push"}:
                closes.append(float(item["clv"]))
            if profit is not None and state in {"hit", "miss", "push"}:
                profits.append(profit)
        if not rows:
            lines.append(f"| {name} | — | — | — | — | — | paper |")
            continue
        hits = sum(1 for state in settled if state == "hit")
        hit_cell = f"{hits}/{len(settled)}" if settled else "—"
        claimed_cell = "—" if not claimed_vals else f"{100 * sum(claimed_vals) / len(claimed_vals):.0f}%"
        clv_cell = "—" if not closes else f"{sum(closes) / len(closes):+.2f} (n={len(closes)})"
        beat = "—" if not closes else f"{sum(1 for value in closes if value > 0)}/{len(closes)}"
        profit_cell = "—" if not profits else f"${sum(profits):+.2f}"
        paper = "cleared" if leaves_paper(closes) else "paper"
        if paper == "cleared":
            ready.append(name)
        lines.append(
            f"| {name} | {hit_cell} | {claimed_cell} | {clv_cell} | {beat} | {profit_cell} | {paper} |"
        )
    lines.append("")
    if ready:
        lines.append(
            "Cleared the paper gate: " + ", ".join(ready) + ". Still wait out the two-to-three-week read."
        )
    else:
        lines.append("No approach has cleared the paper gate. The card stays paper.")
    timed = [
        item
        for item in grades
        if str(item.get("token") or "") in {"news", "consensus", "plain", ""}
        and item.get("timing") in {"early", "later"}
        and item.get("clv") is not None
    ]
    lines.append("")
    lines.append("Open-board flags against flags made on a later pull. Beat-the-close is a positive closing line value.")
    lines.append("")
    lines.append("| When flagged | Plays with a close | Beat close | Mean CLV |")
    lines.append("| --- | ---: | ---: | ---: |")
    for label in ("early", "later"):
        group = [item for item in timed if item.get("timing") == label]
        if not group:
            lines.append(f"| {label} | 0 | — | — |")
            continue
        values = [float(item["clv"]) for item in group]
        beat = sum(1 for value in values if value > 0)
        lines.append(
            f"| {label} | {len(group)} | {beat}/{len(group)} | {sum(values) / len(values):+.2f} |"
        )
    return lines


def stamp_approach_timing(repo_root: Path, grades: list[dict]) -> None:
    payload = load_approach_log(approach_log_path(repo_root))
    plays = payload.get("plays") or {}
    for item in grades:
        token = str(item.get("token") or "")
        if not token:
            continue
        stat = str(item.get("stat") or "").lower()
        key = f"{token}|{item.get('game_id')}|{item.get('player_id')}|{stat}|{item.get('side')}"
        row = plays.get(key)
        if row and row.get("timing"):
            item["timing"] = row["timing"]


def books_on_props(props: Sequence[dict]) -> list[str]:
    found: set[str] = set()
    for block in props:
        for row in block.get("players") or []:
            for key in (row.get("books") or {}):
                found.add(str(key))
    return sorted(found)


def paid_tier_note(books: Sequence[str]) -> str:
    """The live US board is enough for a consensus. Historical post times are the paid gap."""
    listed = ", ".join(books) if books else "none"
    return (
        f"This key returned {listed} on player props. "
        "A consensus needs DraftKings plus two other books, which this plan already has. "
        "The $30 a month 20K plan is the first paid tier. It adds the rest of the books "
        "and historical odds, which is what would show when a number was first posted "
        "rather than when we first pulled it. "
        "100K is $59, 5M is $119, and 15M is $249, all per month."
    )
