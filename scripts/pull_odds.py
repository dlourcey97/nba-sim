"""Cache a DraftKings board. The sim never reads this file.

One call is the morning board (summary.json). A second call, about 30 minutes
before tip, is the close (close_summary.json) used for closing line value.
The key stays in the environment and is not printed. Stop when less than 20%
of the quota is left.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nba_sim.settings import load_settings
from outputs.approaches import load_ledger, note_lines, primary_offer, save_ledger

API = "https://api.the-odds-api.com/v4/sports/basketball_nba"
PROP_MARKETS = {
    "player_points": "pts",
    "player_rebounds": "reb",
    "player_assists": "ast",
}
ABBR = {
    "Atlanta Hawks": "ATL",
    "Boston Celtics": "BOS",
    "Brooklyn Nets": "BKN",
    "Charlotte Hornets": "CHA",
    "Chicago Bulls": "CHI",
    "Cleveland Cavaliers": "CLE",
    "Dallas Mavericks": "DAL",
    "Denver Nuggets": "DEN",
    "Detroit Pistons": "DET",
    "Golden State Warriors": "GSW",
    "Houston Rockets": "HOU",
    "Indiana Pacers": "IND",
    "Los Angeles Clippers": "LAC",
    "LA Clippers": "LAC",
    "Los Angeles Lakers": "LAL",
    "Memphis Grizzlies": "MEM",
    "Miami Heat": "MIA",
    "Milwaukee Bucks": "MIL",
    "Minnesota Timberwolves": "MIN",
    "New Orleans Pelicans": "NOP",
    "New York Knicks": "NYK",
    "Oklahoma City Thunder": "OKC",
    "Orlando Magic": "ORL",
    "Philadelphia 76ers": "PHI",
    "Phoenix Suns": "PHX",
    "Portland Trail Blazers": "POR",
    "Sacramento Kings": "SAC",
    "San Antonio Spurs": "SAS",
    "Toronto Raptors": "TOR",
    "Utah Jazz": "UTA",
    "Washington Wizards": "WAS",
}


def _key() -> str:
    settings = load_settings()
    del settings
    value = os.environ.get("ODDS_API_KEY", "").strip()
    if not value:
        raise SystemExit("ODDS_API_KEY is missing")
    return value


def _get(path: str, params: dict, key: str) -> tuple[object, dict]:
    params = dict(params)
    params["apiKey"] = key
    url = API + path + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url)
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"odds request failed status={exc.code}") from None
    with response:
        quota = {
            "remaining": int(response.headers.get("x-requests-remaining") or 0),
            "used": int(response.headers.get("x-requests-used") or 0),
            "last": int(response.headers.get("x-requests-last") or 0),
        }
        body = json.loads(response.read().decode("utf-8"))
    return body, quota


def _room(quota: dict) -> float:
    total = quota["remaining"] + quota["used"]
    if total <= 0:
        return 1.0
    return quota["remaining"] / total


def _report(label: str, quota: dict) -> None:
    print(
        f"quota {label} remaining={quota['remaining']} used={quota['used']} "
        f"last={quota['last']} left={100 * _room(quota):.1f}%",
        flush=True,
    )


def _props_for_event(event: dict, key: str) -> tuple[list[dict], dict, list[str]]:
    body, quota = _get(
        f"/events/{event['id']}/odds",
        {
            "regions": "us",
            "markets": ",".join(PROP_MARKETS),
            "oddsFormat": "american",
        },
        key,
    )
    found: dict[str, dict[str, dict]] = {}
    for book in body.get("bookmakers") or []:
        book_key = book.get("key")
        if not book_key:
            continue
        for market in book.get("markets") or []:
            stat = PROP_MARKETS.get(market.get("key"))
            if stat is None:
                continue
            by_player: dict[str, list] = {}
            for outcome in market.get("outcomes") or []:
                name = outcome.get("description") or ""
                side = str(outcome.get("name") or "").lower()
                if not name or outcome.get("point") is None or side not in {"over", "under"}:
                    continue
                by_player.setdefault(name, []).append(outcome)
            for name, outcomes in by_player.items():
                offer = primary_offer(outcomes)
                if offer is None:
                    continue
                found.setdefault(stat, {}).setdefault(name, {})[book_key] = offer
    players = []
    books_seen: set[str] = set()
    for stat, names in found.items():
        for name, books in names.items():
            for book_key in books:
                books_seen.add(book_key)
            dk = books.get("draftkings")
            if dk is None:
                continue
            players.append(
                {
                    "player": name,
                    "market": stat,
                    "point": dk["point"],
                    "over": int(dk["over"]),
                    "under": int(dk["under"]),
                    "books": {
                        book_key: {
                            "point": float(offer["point"]),
                            "over": int(offer["over"]),
                            "under": int(offer["under"]),
                        }
                        for book_key, offer in books.items()
                    },
                }
            )
    return players, quota, sorted(books_seen)


def pull(date: str, *, close: bool, event_ids: set[str] | None = None) -> dict:
    settings = load_settings()
    key = _key()
    events, quota = _get(
        "/odds",
        {"regions": "us", "markets": "h2h,spreads,totals", "oddsFormat": "american"},
        key,
    )
    _report("lines", quota)
    if _room(quota) < 0.20:
        raise SystemExit("quota below 20%, stopped before props")
    wanted = set()
    for row in __import__("nba_sim.storage", fromlist=["read_rows"]).read_rows(
        settings, "schedule", settings.current_season
    ):
        if str(row.get("game_date"))[:10] == date:
            wanted.add((row["away_abbr"], row["home_abbr"]))
    matched = []
    for event in events:
        away = ABBR.get(event.get("away_team"))
        home = ABBR.get(event.get("home_team"))
        if (away, home) not in wanted:
            continue
        if event_ids is not None and event.get("id") not in event_ids:
            continue
        books = [book.get("key") for book in event.get("bookmakers") or []]
        matched.append(
            {
                "event_id": event.get("id"),
                "away": away,
                "home": home,
                "commence_time": event.get("commence_time"),
                "draftkings": "draftkings" in books,
            }
        )
    props = []
    stopped = None
    for event in matched:
        if _room(quota) < 0.20:
            stopped = "quota"
            break
        full = next(item for item in events if item.get("id") == event["event_id"])
        players, quota, seen = _props_for_event(full, key)
        _report(f"props {event['away']}@{event['home']}", quota)
        event["books_seen"] = seen
        props.append(
            {
                "event_id": event["event_id"],
                "away": event["away"],
                "home": event["home"],
                "commence_time": event["commence_time"],
                "book": "draftkings",
                "players": players,
            }
        )
    payload = {
        "pulled_at": datetime.now(timezone.utc).isoformat(),
        "kind": "close" if close else "open",
        "draftkings": any(item["draftkings"] for item in matched),
        "book_used": "draftkings",
        "books_seen": sorted({book for item in matched for book in item.get("books_seen") or []}),
        "quota": quota,
        "matched": len(props),
        "props_stopped": stopped,
        "props": props,
    }
    folder = Path(settings.data_dir) / "odds_cache" / date
    folder.mkdir(parents=True, exist_ok=True)
    name = "close_summary.json" if close else "summary.json"
    target = folder / name
    existing = None
    if target.exists():
        try:
            existing = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = None
    if close and target.exists() and event_ids is not None:
        previous = json.loads(target.read_text(encoding="utf-8"))
        kept = [block for block in previous.get("props") or [] if block.get("event_id") not in event_ids]
        payload["props"] = kept + props
        payload["matched"] = len(payload["props"])
    target.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    ledger_path = folder / "line_ledger.json"
    ledger = load_ledger(ledger_path)
    if not ledger.get("lines") and existing and existing.get("props"):
        ledger = note_lines(ledger, existing.get("props") or [], str(existing.get("pulled_at") or payload["pulled_at"]))
    note_lines(ledger, payload.get("props") or [], payload["pulled_at"])
    save_ledger(ledger_path, ledger)
    print(
        f"wrote {target} games={payload['matched']} stopped={stopped} "
        f"books={','.join(payload.get('books_seen') or []) or 'none'}",
        flush=True,
    )
    return payload


def _dk_board_row(event: dict) -> dict | None:
    """DraftKings spread, from the home team's point, and the game total."""
    home_name = str(event.get("home_team") or "")
    book = next(
        (item for item in event.get("bookmakers") or [] if item.get("key") == "draftkings"),
        None,
    )
    if book is None or not home_name:
        return None
    row: dict = {}
    for market in book.get("markets") or []:
        key = market.get("key")
        outcomes = market.get("outcomes") or []
        if key == "spreads":
            home = next((item for item in outcomes if item.get("name") == home_name), None)
            away = next((item for item in outcomes if item.get("name") != home_name and item.get("point") is not None), None)
            if home is None or home.get("point") is None:
                continue
            row["spread_point"] = float(home["point"])
            row["spread_home_price"] = int(home.get("price") or 0)
            row["spread_away_price"] = int((away or {}).get("price") or 0)
        elif key == "totals":
            over = next((item for item in outcomes if str(item.get("name") or "").lower() == "over"), None)
            under = next((item for item in outcomes if str(item.get("name") or "").lower() == "under"), None)
            if over is None or over.get("point") is None:
                continue
            row["total_point"] = float(over["point"])
            row["over"] = int(over.get("price") or 0)
            row["under"] = int((under or {}).get("price") or 0)
    if "spread_point" not in row and "total_point" not in row:
        return None
    return row


def pull_board_markets(date: str) -> dict | None:
    """One slate-wide spreads and totals call. Two credits. Stops under 20% left.

    The previous number is kept so a later pull can see whether DraftKings moved.
    """
    settings = load_settings()
    key = _key()
    folder = Path(settings.data_dir) / "odds_cache" / date
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "markets.json"
    previous = {}
    if target.is_file():
        try:
            previous = json.loads(target.read_text(encoding="utf-8")).get("games") or {}
        except json.JSONDecodeError:
            previous = {}
    room_request = urllib.request.Request(
        "https://api.the-odds-api.com/v4/sports?" + urllib.parse.urlencode({"apiKey": key})
    )
    with urllib.request.urlopen(room_request, timeout=30) as response:
        quota = {
            "remaining": int(response.headers.get("x-requests-remaining") or 0),
            "used": int(response.headers.get("x-requests-used") or 0),
            "last": int(response.headers.get("x-requests-last") or 0),
        }
    _report("market room", quota)
    if _room(quota) < 0.20:
        print("quota below 20%, skipped spread and total", flush=True)
        return None
    events, quota = _get(
        "/odds",
        {"regions": "us", "markets": "spreads,totals", "oddsFormat": "american"},
        key,
    )
    _report("spread total", quota)
    wanted = {}
    for row in __import__("nba_sim.storage", fromlist=["read_rows"]).read_rows(
        settings, "schedule", settings.current_season
    ):
        if str(row.get("game_date"))[:10] == date:
            wanted[(row["away_abbr"], row["home_abbr"])] = str(row["game_id"])
    games = {}
    for event in events:
        away = ABBR.get(event.get("away_team"))
        home = ABBR.get(event.get("home_team"))
        if (away, home) not in wanted:
            continue
        parsed = _dk_board_row(event)
        if parsed is None:
            continue
        matchup = f"{away}@{home}"
        prior = previous.get(matchup) or {}
        parsed["game_id"] = wanted[(away, home)]
        parsed["event_id"] = event.get("id")
        if prior.get("spread_point") is not None and abs(float(prior["spread_point"]) - float(parsed.get("spread_point") or 0)) > 1e-9:
            parsed["previous_spread"] = prior.get("spread_point")
        else:
            parsed["previous_spread"] = prior.get("previous_spread", prior.get("spread_point"))
        if prior.get("total_point") is not None and abs(float(prior["total_point"]) - float(parsed.get("total_point") or 0)) > 1e-9:
            parsed["previous_total"] = prior.get("total_point")
        else:
            parsed["previous_total"] = prior.get("previous_total", prior.get("total_point"))
        games[matchup] = parsed
    payload = {
        "pulled_at": datetime.now(timezone.utc).isoformat(),
        "quota": quota,
        "games": games,
    }
    target.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    print(f"wrote {target} games={len(games)}", flush=True)
    return {"previous": previous, "games": games, "quota": quota}


def pull_cached_events(date: str, event_ids: set[str] | None = None) -> dict:
    """Refresh props for events already on the open board. Skips the lines call."""
    settings = load_settings()
    key = _key()
    folder = Path(settings.data_dir) / "odds_cache" / date
    target = folder / "summary.json"
    if not target.exists():
        return pull(date, close=False, event_ids=event_ids)
    board = json.loads(target.read_text(encoding="utf-8"))
    wanted = []
    for block in board.get("props") or []:
        if event_ids is not None and block.get("event_id") not in event_ids:
            continue
        wanted.append(block)
    if not wanted:
        return board
    quota = dict(board.get("quota") or {"remaining": 0, "used": 0, "last": 0})
    books_seen: set[str] = set(board.get("books_seen") or [])
    refreshed = []
    stopped = None
    for block in wanted:
        if quota.get("remaining") and _room(quota) < 0.20:
            stopped = "quota"
            break
        players, quota, seen = _props_for_event({"id": block["event_id"]}, key)
        _report(f"props {block.get('away')}@{block.get('home')}", quota)
        books_seen.update(seen)
        refreshed.append(
            {
                "event_id": block["event_id"],
                "away": block.get("away"),
                "home": block.get("home"),
                "commence_time": block.get("commence_time"),
                "book": "draftkings",
                "books_seen": seen,
                "players": players,
            }
        )
    by_id = {block["event_id"]: block for block in refreshed}
    props = []
    for block in board.get("props") or []:
        props.append(by_id.get(block.get("event_id"), block))
    payload = dict(board)
    payload["pulled_at"] = datetime.now(timezone.utc).isoformat()
    payload["quota"] = quota
    payload["props"] = props
    payload["matched"] = len(props)
    payload["props_stopped"] = stopped
    payload["books_seen"] = sorted(books_seen)
    ledger = load_ledger(folder / "line_ledger.json")
    if not ledger.get("lines"):
        note_lines(ledger, board.get("props") or [], str(board.get("pulled_at") or payload["pulled_at"]))
    note_lines(ledger, refreshed, payload["pulled_at"])
    save_ledger(folder / "line_ledger.json", ledger)
    target.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    print(
        f"wrote {target} games={payload['matched']} stopped={stopped} "
        f"books={','.join(payload['books_seen']) or 'none'}",
        flush=True,
    )
    return payload


def close_before_tip(date: str) -> None:
    """Pull each tip cluster 30 minutes before the first game in it."""
    settings = load_settings()
    open_path = Path(settings.data_dir) / "odds_cache" / date / "summary.json"
    if not open_path.exists():
        pull(date, close=False)
    board = json.loads(open_path.read_text(encoding="utf-8"))
    clusters: list[list[dict]] = []
    ordered = sorted(board.get("props") or [], key=lambda row: row.get("commence_time") or "")
    for block in ordered:
        stamp = block.get("commence_time")
        if not stamp:
            continue
        tip = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if clusters and tip - datetime.fromisoformat(
            clusters[-1][0]["commence_time"].replace("Z", "+00:00")
        ) <= timedelta(minutes=20):
            clusters[-1].append(block)
        else:
            clusters.append([block])
    for cluster in clusters:
        tip = datetime.fromisoformat(cluster[0]["commence_time"].replace("Z", "+00:00"))
        when = tip - timedelta(minutes=30)
        wait = (when - datetime.now(timezone.utc)).total_seconds()
        label = ",".join(f"{row['away']}@{row['home']}" for row in cluster)
        if wait > 0:
            print(f"close {label} sleeps until {when.isoformat()} ({wait/60:.0f} min)", flush=True)
            time.sleep(wait)
        else:
            print(f"close {label} window already open, pulling now", flush=True)
        pull(date, close=True, event_ids={row["event_id"] for row in cluster})


def main() -> None:
    date = "2026-11-17"
    close = False
    wait = False
    args = sys.argv[1:]
    for arg in args:
        if arg == "--close":
            close = True
        elif arg == "--close-before-tip":
            wait = True
        elif arg.startswith("--date="):
            date = arg.split("=", 1)[1]
    if wait:
        close_before_tip(date)
    else:
        pull(date, close=close)


if __name__ == "__main__":
    main()
