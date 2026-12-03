"""Check the official injury report through the afternoon and flag stale DraftKings lines.

Runs from 11:00 AM Central until the last tip. A status change re-sims that
game and pulls its props. Teammates whose minutes or usage rose while the
number stayed put are paper news plays. The first pass of the day also logs
consensus and plain plays off the open board.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for _path in (str(SCRIPTS), str(ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=True)

from ingest.injuries import (  # noqa: E402
    download_injury_report,
    load_overrides,
    merge_injuries,
    parse_injury_pdf_bytes,
)
from nba_sim.settings import load_settings  # noqa: E402
from nba_sim.storage import read_rows  # noqa: E402
from outputs.approaches import (  # noqa: E402
    approach_log_path,
    books_on_props,
    commit_approaches,
    consensus_plays,
    flag_timing,
    is_small_prop,
    line_entry,
    load_approach_log,
    load_ledger,
    paid_tier_note,
    with_early_copies,
)
from outputs.calibration import load_calibration  # noqa: E402
from outputs.edge_plays import EdgePlay, norm_name, p_over, select_plays  # noqa: E402
from outputs.news_watch import (  # noqa: E402
    changed_keys,
    in_monitor_window,
    minutes_since,
    report_time_from_url,
    status_index,
    teammate_flags,
)
from outputs.pipeline import _slate_logs  # noqa: E402
from outputs.sanity import benchmarks_from_logs, check_slate  # noqa: E402
from outputs.summarize import GameSummary, PlayerSummary, StatSummary  # noqa: E402
from projections.build import build_game_projections  # noqa: E402
from pull_odds import pull_cached_events  # noqa: E402


def _telegram(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("telegram not configured", flush=True)
        return
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text[:4000]}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=body,
    )
    try:
        with urllib.request.urlopen(request, timeout=30):
            return
    except Exception as exc:
        print(f"telegram failed: {exc}", flush=True)


def _notify(text: str) -> None:
    safe = text.replace("\\", " ").replace('"', "'")[:180]
    subprocess.run(
        ["osascript", "-e", f'display notification "{safe}" with title "NBA props"'],
        check=False,
    )
    _telegram(text)


def _change_line(changes: list[str], before: dict, after: dict, injuries: list) -> str:
    names = {
        f"{str(entry.team_abbr or '').upper()}|{norm_name(entry.player_name)}": entry.player_name
        for entry in injuries
    }
    bits = []
    for key in changes:
        who = names.get(key, key.split("|", 1)[-1])
        old = before.get(key, "unlisted")
        new = after.get(key, "off the report")
        bits.append(f"{who} {old} -> {new}")
    return "; ".join(bits[:12])


def _summary_from_json(path: Path) -> GameSummary:
    payload = json.loads(path.read_text(encoding="utf-8"))

    def stat(raw: dict) -> StatSummary:
        return StatSummary(
            mean=float(raw["mean"]),
            p10=float(raw["p10"]),
            p25=float(raw["p25"]),
            p50=float(raw["p50"]),
            p75=float(raw["p75"]),
            p90=float(raw["p90"]),
        )

    players = []
    for row in payload.get("players") or []:
        players.append(
            PlayerSummary(
                player_id=int(row["player_id"]),
                player_name=row["player_name"],
                team_abbr=row["team_abbr"],
                opponent_abbr=row["opponent_abbr"],
                home_away=row.get("home_away") or "H",
                stats={name: stat(value) for name, value in (row.get("stats") or {}).items()},
                thresholds=row.get("thresholds") or {},
                started=bool(row.get("started")),
            )
        )
    stamp = str(payload.get("simulated_at") or "").replace("Z", "+00:00")
    simulated = datetime.fromisoformat(stamp) if stamp else datetime.now(timezone.utc)
    return GameSummary(
        season=str(payload.get("season") or ""),
        game_id=str(payload["game_id"]),
        game_date=date.fromisoformat(str(payload["game_date"])[:10]),
        home_abbr=payload["home_abbr"],
        away_abbr=payload["away_abbr"],
        runs=int(payload.get("runs") or 0),
        seed=int(payload.get("seed") or 0),
        simulated_at=simulated,
        home_win_prob=float(payload.get("home_win_prob") or 0.0),
        overtime_prob=float(payload.get("overtime_prob") or 0.0),
        home_pts=stat(payload["home_pts"]),
        away_pts=stat(payload["away_pts"]),
        margin=stat(payload["margin"]),
        total=stat(payload["total"]),
        players=players,
    )


def _baseline_row(player) -> dict:
    return {
        "team": player.team_abbr,
        "name": player.player_name,
        "minutes": float(player.minutes.mean),
        "usage": float(player.rates.usage),
        "status": str(player.status or ""),
    }


def _append_alert(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(text)
        if not text.endswith("\n"):
            handle.write("\n")


def _offers(props: list[dict]) -> dict[tuple[str, str], dict]:
    found = {}
    for block in props:
        for row in block.get("players") or []:
            found[(norm_name(str(row.get("player") or "")), str(row.get("market") or ""))] = row
    return found


def _points(props: list[dict]) -> dict[tuple[str, str], float]:
    return {key: float(row["point"]) for key, row in _offers(props).items() if row.get("point") is not None}


def _needs_books(props: list[dict]) -> bool:
    for block in props:
        for row in block.get("players") or []:
            if row.get("books"):
                return False
            return True
    return False


def _market_news(
    settings,
    *,
    slate: date,
    changes: list[str],
    projections: list,
    previous_games: dict,
    report_at: datetime | None,
    now: datetime,
    alert_path: Path,
) -> None:
    """Spread and total paper alerts when the injury shift moved and DraftKings did not."""
    enabled = bool((settings.config.get("context") or {}).get("injury_margin_enabled", False))
    if not enabled or not changes or not projections:
        return
    from outputs.market_plays import alert_text, commit_market_plays, news_market_plays
    from outputs.news_watch import minutes_since
    from pull_odds import pull_board_markets

    board = pull_board_markets(slate.isoformat())
    if not board:
        return
    changed_teams = {key.split("|", 1)[0] for key in changes}
    age = minutes_since(report_at, now) if report_at is not None else 0
    plays = []
    for projection in projections:
        if projection.away_abbr not in changed_teams and projection.home_abbr not in changed_teams:
            continue
        matchup = f"{projection.away_abbr}@{projection.home_abbr}"
        old = previous_games.get(str(projection.game_id)) or {}
        current = (board.get("games") or {}).get(matchup)
        prior = (board.get("previous") or {}).get(matchup)
        plays.extend(
            news_market_plays(
                game_id=str(projection.game_id),
                matchup=matchup,
                old_margin=old.get("margin"),
                new_margin=projection.target_margin,
                old_total=old.get("total"),
                new_total=projection.target_total,
                prior=prior,
                current=current,
            )
        )
    fresh = commit_market_plays(
        settings.repo_root,
        plays,
        game_date=slate.isoformat(),
        report_at=None if report_at is None else report_at.isoformat(),
    )
    for play in fresh:
        text = alert_text(play, age_min=age)
        print("MARKET " + text, flush=True)
        _append_alert(alert_path, f"- {text}\n")
        _notify(text)


def main() -> None:
    once = "--once" in sys.argv
    settings = load_settings()
    slate = date.today()
    season = settings.current_season
    games = [
        row
        for row in read_rows(settings, "schedule", season)
        if str(row.get("game_date"))[:10] == slate.isoformat()
    ]
    cache = Path(settings.data_dir) / "odds_cache" / slate.isoformat() / "summary.json"
    tips = []
    if cache.is_file():
        board = json.loads(cache.read_text(encoding="utf-8"))
        for block in board.get("props") or []:
            stamp = block.get("commence_time")
            if stamp:
                tips.append(datetime.fromisoformat(str(stamp).replace("Z", "+00:00")))
    now = datetime.now(timezone.utc)
    if not once and not in_monitor_window(now, tips):
        print("outside the 11:00 AM Central to tip window", flush=True)
        return

    try:
        payload, url = download_injury_report(slate)
        report = parse_injury_pdf_bytes(payload, report_date=slate)
        del payload
    except Exception as exc:
        print(f"injury report unavailable: {exc}", flush=True)
        return
    injuries = merge_injuries(report, load_overrides(settings.repo_root / "overrides.yaml"), game_date=slate)
    statuses = status_index(injuries)
    if not statuses:
        print("injury report had no rows, left the previous snapshot in place", flush=True)
        return
    report_at = report_time_from_url(url, slate)

    state_path = Path(settings.data_dir) / "news_monitor" / f"{slate.isoformat()}.json"
    previous = {}
    if state_path.is_file():
        try:
            previous = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}
    before_status = previous.get("statuses") or {}
    changes = changed_keys(before_status, statuses) if before_status else []

    if cache.is_file():
        board = json.loads(cache.read_text(encoding="utf-8"))
        props = list(board.get("props") or [])
        if _needs_books(props):
            board = pull_cached_events(slate.isoformat())
            props = list(board.get("props") or [])
            print(paid_tier_note(books_on_props(props)), flush=True)
    else:
        props = []
        board = {}

    snapshot_players = previous.get("players") or {}
    projections = []
    need_lines = bool((settings.config.get("context") or {}).get("injury_margin_enabled", False)) and not previous.get("games")
    if not snapshot_players or changes or need_lines:
        for game in games:
            projections.append(
                build_game_projections(
                    settings,
                    season=season,
                    game_id=str(game["game_id"]),
                    injuries=injuries,
                    as_of=slate,
                )
            )
        snapshot_players = {
            str(player.player_id): _baseline_row(player)
            for projection in projections
            for player in projection.players
        }

    game_lines = dict(previous.get("games") or {})
    for projection in projections:
        game_lines[str(projection.game_id)] = {
            "matchup": f"{projection.away_abbr}@{projection.home_abbr}",
            "margin": projection.target_margin,
            "total": projection.target_total,
        }
    alert_path = settings.repo_root / "results" / "alerts" / f"{slate.isoformat()}.md"
    _market_news(
        settings,
        slate=slate,
        changes=changes,
        projections=projections,
        previous_games=previous.get("games") or {},
        report_at=report_at,
        now=now,
        alert_path=alert_path,
    )
    logged_news: list[EdgePlay] = []
    if changes and previous.get("players"):
        teams = {key.split("|", 1)[0] for key in changes}
        game_ids = {
            str(game["game_id"])
            for game in games
            if game.get("away_abbr") in teams or game.get("home_abbr") in teams
        }
        event_ids = {
            str(block.get("event_id"))
            for block in props
            if block.get("away") in teams or block.get("home") in teams
        }
        before_points = _points(props)
        if event_ids:
            board = pull_cached_events(slate.isoformat(), event_ids)
            props = list(board.get("props") or [])
        flags = teammate_flags(
            before={int(pid): row for pid, row in previous.get("players", {}).items()},
            after={int(pid): row for pid, row in snapshot_players.items()},
            changed=changes,
            offers=_offers(props),
            previous_points=before_points,
        )
        if flags and game_ids:
            from outputs.pipeline import run_game

            for game_id in sorted(game_ids):
                run_game(
                    settings,
                    season=season,
                    game_id=game_id,
                    runs=10000,
                    seed=1,
                    injuries=injuries,
                    write_json=True,
                    write_history=False,
                    write_typical=False,
                    write_report=False,
                )
            summaries = []
            for game in games:
                path = (
                    settings.repo_root
                    / "results"
                    / "latest"
                    / f"{game['away_abbr']}-{game['home_abbr']}_{game['game_id']}.json"
                )
                if path.is_file() and str(game["game_id"]) in game_ids:
                    summaries.append(_summary_from_json(path))
            by_id = {player.player_id: player for summary in summaries for player in summary.players}
            table = load_calibration()
            age = minutes_since(report_at, now) if report_at is not None else 0
            for flag in flags:
                player = by_id.get(int(flag["player_id"]))
                if player is None or flag["stat"] not in player.stats:
                    continue
                proj = next(
                    (
                        row
                        for projection in projections
                        for row in projection.players
                        if row.player_id == player.player_id
                    ),
                    None,
                )
                tier = "bench"
                if proj is not None and float(proj.rates.usage) >= 0.24:
                    tier = "top"
                elif player.started:
                    tier = "starter"
                raw = p_over(float(flag["line"]), player.stats[flag["stat"]])
                our_p = table.adjust(flag["stat"], tier, raw)
                over_price = int(flag["over"] or 0)
                under_price = int(flag["under"] or 0)
                from outputs.edge_plays import no_vig

                market_p = no_vig(over_price, under_price)[0] if over_price and under_price else 0.5
                play = EdgePlay(
                    tier="top",
                    player_id=player.player_id,
                    player_name=player.player_name,
                    team_abbr=player.team_abbr,
                    opponent_abbr=player.opponent_abbr,
                    game_id=next(summary.game_id for summary in summaries if any(
                        row.player_id == player.player_id for row in summary.players
                    )),
                    matchup="",
                    stat=flag["stat"],
                    side="over",
                    line=float(flag["line"]),
                    odds=over_price,
                    our_p=our_p,
                    market_p=market_p,
                    edge=our_p - market_p,
                    sim_p50=float(player.stats[flag["stat"]].p50),
                    sim_mean=float(player.stats[flag["stat"]].mean),
                    season_avg=None,
                    last10=None,
                    minutes=float(player.stats["min"].p50),
                    failed="",
                    calibration=f"{tier} news",
                    approach="news",
                    timing="later",
                )
                logged_news.append(play)
                text = (
                    f"{play.player_name} {play.stat.upper()} over {play.line:g} ({play.odds:+d}). "
                    f"Our probability {100 * play.our_p:.0f}%. "
                    f"Line unchanged. Minutes {flag['minute_delta']:+.1f}, usage {flag['usage_delta']:+.3f}. "
                    f"{age} min since the report."
                )
                print("NEWS " + text, flush=True)
                _append_alert(alert_path, f"- {text}\n")
            if logged_news:
                commit_approaches(
                    settings,
                    logged_news,
                    season=season,
                    game_date=slate,
                    runs=10000,
                    seed=1,
                )
                _notify(f"{len(logged_news)} news play(s). {logged_news[0].player_name} {logged_news[0].stat.upper()} over {logged_news[0].line:g}, {age} min after the report.")
        elif changes:
            text = (
                "Injury update. No teammate line is still sitting. "
                + _change_line(changes, before_status, statuses, injuries)
            )
            print(text, flush=True)
            _append_alert(alert_path, f"- {text}\n")
            _notify(text)
    elif not before_status:
        summaries = []
        for game in games:
            path = (
                settings.repo_root
                / "results"
                / "latest"
                / f"{game['away_abbr']}-{game['home_abbr']}_{game['game_id']}.json"
            )
            if path.is_file():
                summaries.append(_summary_from_json(path))
        already = load_approach_log(approach_log_path(settings.repo_root)).get("plays") or {}
        game_ids = {summary.game_id for summary in summaries}
        if summaries and props and not any(str(key).split("|")[1] in game_ids for key in already):
            questionable = {
                int(entry.player_id)
                for entry in injuries
                if entry.player_id is not None and "QUESTION" in (entry.status or "").upper()
            }
            pulled_at = board.get("pulled_at")
            ledger = load_ledger(cache.parent / "line_ledger.json")
            logs = _slate_logs(settings, season)
            benchmarks = benchmarks_from_logs(logs)
            sanity = check_slate(summaries, benchmarks=benchmarks, injuries=injuries, game_date=slate)
            history = read_rows(settings, "prediction_history", season)
            card = select_plays(
                summaries,
                projections,
                props=props,
                benchmarks=benchmarks,
                logs=logs,
                season=season,
                history_rows=history,
                sanity=sanity,
                questionable_ids=questionable,
            )
            tops = [row for row in card.tops if not is_small_prop(row.stat, row.line)]
            for row in tops:
                row.approach = "plain"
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
            consensus = consensus_plays(
                summaries,
                props,
                questionable_ids=questionable,
                ledger=ledger,
                pulled_at=pulled_at,
            )
            fresh = commit_approaches(
                settings,
                with_early_copies(consensus + tops),
                season=season,
                game_date=slate,
                runs=int(summaries[0].runs or 10000),
                seed=1,
            )
            print(
                f"open board logged {len(fresh)} paper plays "
                f"({sum(1 for play in fresh if play.approach == 'consensus')} consensus, "
                f"{sum(1 for play in fresh if play.approach == 'plain')} plain, "
                f"{sum(1 for play in fresh if play.approach == 'early')} early)",
                flush=True,
            )
            for play in fresh:
                if play.approach == "early":
                    continue
                text = (
                    f"{play.approach}: {play.player_name} {play.stat.upper()} {play.side} "
                    f"{play.line:g} ({play.odds:+d}), claim {100 * play.our_p:.0f}%, "
                    f"DraftKings {100 * play.market_p:.0f}%."
                )
                print(text, flush=True)
                _append_alert(alert_path, f"- {text}\n")
            if fresh:
                _notify(f"{len(fresh)} open-board paper plays. {fresh[0].player_name} {fresh[0].stat.upper()} {fresh[0].side} {fresh[0].line:g}.")
        else:
            print("open board already logged", flush=True)
    else:
        print("no injury status change", flush=True)

    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(
        json.dumps(
            {
                "report_url": url,
                "report_at": None if report_at is None else report_at.isoformat(),
                "fetched_at": now.isoformat(),
                "statuses": statuses,
                "players": snapshot_players,
                "games": game_lines,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"snapshot {len(statuses)} statuses, {len(snapshot_players)} players", flush=True)


if __name__ == "__main__":
    main()
