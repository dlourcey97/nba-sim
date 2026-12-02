"""Text report for a remaining-game re-sim. Does not write prediction history."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from sim.engine import GameSimResult
from sim.resume import ResumeState


def render_live_report(
    projection,
    result: GameSimResult,
    resume: ResumeState,
    *,
    elapsed_seconds: float,
    starters: set[int] | None = None,
) -> str:
    home = projection.home_abbr
    away = projection.away_abbr
    start_home = float(resume.home.score)
    start_away = float(resume.away.score)
    home_final = result.home_pts
    away_final = result.away_pts
    home_left = home_final - start_home
    away_left = away_final - start_away
    home_win = float(np.mean(home_final > away_final))
    lines = [
        (
            f"{away} {start_away:.0f} @ {home} {start_home:.0f}  "
            f"Q{resume.period} { _clock(resume.clock_seconds)}  "
            f"{result.runs} runs  {elapsed_seconds:.0f}s"
        ),
        (
            f"Win % from here: {home} {100 * home_win:.1f}%, "
            f"{away} {100 * (1.0 - home_win):.1f}%"
        ),
        (
            f"Final: {away} {_band(away_final)}   {home} {_band(home_final)}   "
            f"total {_band(home_final + away_final)}"
        ),
        (
            f"Rest of game: {away} {_band(away_left)}   {home} {_band(home_left)}   "
            f"total {_band(home_left + away_left)}"
        ),
        "",
        "Remaining by quarter (median, points still to score in that quarter)",
    ]
    labels = ("Q1", "Q2", "Q3", "Q4")
    start = int(resume.period_index)
    for period in range(4):
        if period < start:
            lines.append(f"  {labels[period]}: already played")
            continue
        label = f"rest of {labels[period]}" if period == start and resume.clock_seconds > 1 else labels[period]
        h = result.home_period_pts[:, period]
        a = result.away_period_pts[:, period]
        lines.append(f"  {label}: {away} {np.median(a):.0f}  {home} {np.median(h):.0f}")
    played = {int(pid): line for pid, line in resume.players.items()}
    starter_ids = starters or set()
    on_court = _on_court_minutes(result, resume)
    lines.append("")
    lines.append("REMAINING  (10th–90th, median)")
    lines.extend(
        _player_tables(
            projection, result, played, remaining=True, on_court=on_court, starters=starter_ids
        )
    )
    lines.append("")
    lines.append("FINAL  (already scored plus remaining; 10th–90th, median)")
    lines.extend(
        _player_tables(
            projection, result, played, remaining=False, on_court=on_court, starters=starter_ids
        )
    )
    lines.append("")
    lines.extend(_blowout_lines(projection, result, resume, starter_ids, on_court))
    return "\n".join(lines)


def _player_tables(
    projection,
    result: GameSimResult,
    played: dict,
    *,
    remaining: bool,
    on_court: np.ndarray | None,
    starters: set[int],
) -> list[str]:
    lines: list[str] = []
    index = {int(player.player_id): i for i, player in enumerate(projection.players)}
    for abbr in (projection.away_abbr, projection.home_abbr):
        rows = []
        for player in projection.players:
            if player.team_abbr != abbr:
                continue
            slot = index[int(player.player_id)]
            prior = played.get(int(player.player_id))
            already = (
                (float(prior.pts), float(prior.reb), float(prior.ast), float(prior.minutes))
                if prior is not None
                else (0.0, 0.0, 0.0, 0.0)
            )
            pts = result.pts[slot] - (already[0] if remaining else 0.0)
            reb = result.reb[slot] - (already[1] if remaining else 0.0)
            ast = result.ast[slot] - (already[2] if remaining else 0.0)
            minutes = on_court[slot] if on_court is not None else result.minutes[slot]
            if not remaining:
                minutes = minutes + already[3]
            is_starter = int(player.player_id) in starters
            if (
                not is_starter
                and float(np.mean(minutes if remaining else minutes - already[3])) < 1.0
                and max(float(np.mean(pts)), float(np.mean(reb)), float(np.mean(ast))) < 0.5
            ):
                continue
            rows.append((float(np.median(pts)), player.player_name, minutes, pts, reb, ast))
        rows.sort(key=lambda item: item[0], reverse=True)
        lines.append(f"  {abbr}")
        lines.append(f"  {'Player':<24} {'MIN':<16} {'PTS':<16} {'REB':<16} {'AST':<16}")
        for _med, name, minutes, pts, reb, ast in rows:
            lines.append(
                f"  {name:<24} {_band(minutes):<16} {_band(pts):<16} {_band(reb):<16} {_band(ast):<16}"
            )
    return lines


def _blowout_lines(projection, result, resume, starters: set[int], on_court) -> list[str]:
    margin = int(resume.home.score) - int(resume.away.score)
    leader = projection.home_abbr if margin > 0 else projection.away_abbr
    lines = [
        (
            f"BLOWOUT CHECK  {leader} by {abs(margin)}. "
            "Normal 2H is half the pregame minute projection. "
            "Projected 2H is on-court time in this re-sim (10th–90th, median)."
        ),
        "Sit most of the 4th: on the floor for under half of that run's fourth-quarter possessions.",
        f"  {'Player':<24} {'Team':<5} {'Normal':>7}  {'Projected 2H':<16} {'Sit most of Q4':>16}",
    ]
    index = {int(player.player_id): i for i, player in enumerate(projection.players)}
    q4_share = _q4_share(result)
    rows = []
    for player in projection.players:
        if int(player.player_id) not in starters:
            continue
        slot = index[int(player.player_id)]
        normal = float(player.minutes.mean) * 0.5
        projected = on_court[slot] if on_court is not None else result.minutes[slot]
        sit = float(np.mean(q4_share[slot] < 0.5)) if q4_share is not None else float("nan")
        rows.append((player.team_abbr, -float(np.median(projected)), player.player_name, normal, projected, sit))
    rows.sort()
    for team, _neg, name, normal, projected, sit in rows:
        sit_text = "—" if np.isnan(sit) else f"{100 * sit:.0f}%"
        lines.append(
            f"  {name:<24} {team:<5} {normal:7.1f}  {_band(projected):<16} {sit_text:>16}"
        )
    return lines


def _on_court_minutes(result: GameSimResult, resume: ResumeState) -> np.ndarray | None:
    """Regulation minutes still to play, from the share of second-half possessions on the floor."""
    poss = result.second_floor_poss
    chances = result.second_floor_n
    if poss is None or chances is None:
        return None
    share = poss / np.maximum(chances, 1)[None, :]
    team_minutes_left = 48.0 * (1.0 - float(resume.elapsed_fraction))
    return share * team_minutes_left


def _q4_share(result: GameSimResult) -> np.ndarray | None:
    poss = result.q4_floor_poss
    chances = result.q4_floor_n
    if poss is None or chances is None:
        return None
    return poss / np.maximum(chances, 1)[None, :]


def save_live_grade(directory: Path, projection, result: GameSimResult, resume: ResumeState, starters: set[int]) -> Path:
    """Write the checkpoint and the remaining-game draws for a later box-score grade."""
    directory.mkdir(parents=True, exist_ok=True)
    stem = (
        f"{projection.away_abbr}-{projection.home_abbr}_{projection.game_id}"
        f"_p{int(resume.period)}c{int(round(resume.clock_seconds))}"
    )
    on_court = _on_court_minutes(result, resume)
    q4_share = _q4_share(result)
    played = {int(pid): line for pid, line in resume.players.items()}
    index = {int(player.player_id): i for i, player in enumerate(projection.players)}
    players = []
    rem_min = []
    rem_pts = []
    rem_reb = []
    rem_ast = []
    for player in projection.players:
        slot = index[int(player.player_id)]
        prior = played.get(int(player.player_id))
        already = {
            "min": 0.0 if prior is None else float(prior.minutes),
            "pts": 0.0 if prior is None else float(prior.pts),
            "reb": 0.0 if prior is None else float(prior.reb),
            "ast": 0.0 if prior is None else float(prior.ast),
            "fouls": 0 if prior is None else int(prior.fouls),
        }
        minutes = on_court[slot] if on_court is not None else result.minutes[slot]
        pts = result.pts[slot] - already["pts"]
        reb = result.reb[slot] - already["reb"]
        ast = result.ast[slot] - already["ast"]
        if float(np.mean(minutes)) < 1.0 and max(float(np.mean(pts)), float(np.mean(reb)), float(np.mean(ast))) < 0.5:
            if int(player.player_id) not in starters:
                continue
        sit = None if q4_share is None else float(np.mean(q4_share[slot] < 0.5))
        players.append(
            {
                "player_id": int(player.player_id),
                "player_name": player.player_name,
                "team": player.team_abbr,
                "starter": int(player.player_id) in starters,
                "normal_second_half_min": float(player.minutes.mean) * 0.5,
                "already": already,
                "remaining": {
                    "min": _stats(minutes),
                    "pts": _stats(pts),
                    "reb": _stats(reb),
                    "ast": _stats(ast),
                },
                "final": {
                    "min": _stats(minutes + already["min"]),
                    "pts": _stats(result.pts[slot]),
                    "reb": _stats(result.reb[slot]),
                    "ast": _stats(result.ast[slot]),
                },
                "sit_most_of_q4": sit,
            }
        )
        rem_min.append(minutes)
        rem_pts.append(pts)
        rem_reb.append(reb)
        rem_ast.append(ast)
    home_left = result.home_pts - float(resume.home.score)
    away_left = result.away_pts - float(resume.away.score)
    payload = {
        "game_id": projection.game_id,
        "game_date": projection.game_date.isoformat(),
        "away": projection.away_abbr,
        "home": projection.home_abbr,
        "runs": int(result.runs),
        "seed": int(result.seed),
        "checkpoint": {
            "period": int(resume.period),
            "clock_seconds": float(resume.clock_seconds),
            "away_score": int(resume.away.score),
            "home_score": int(resume.home.score),
            "away_fouls": int(resume.away.fouls_this_period),
            "home_fouls": int(resume.home.fouls_this_period),
            "away_bonus": bool(resume.away.in_bonus),
            "home_bonus": bool(resume.home.in_bonus),
            "away_timeouts": int(resume.away.timeouts_remaining),
            "home_timeouts": int(resume.home.timeouts_remaining),
            "possession_team_id": resume.possession_team_id,
        },
        "win_prob_home": float(np.mean(result.home_pts > result.away_pts)),
        "final_score": {
            "away": _stats(result.away_pts),
            "home": _stats(result.home_pts),
            "total": _stats(result.home_pts + result.away_pts),
        },
        "second_half": {
            "away": _stats(away_left),
            "home": _stats(home_left),
            "total": _stats(home_left + away_left),
        },
        "players": players,
        "minutes_note": "Projected minutes are regulation on-court time from the lineup, not the pregame minute draw.",
    }
    path = directory / f"{stem}.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    np.savez_compressed(
        directory / f"{stem}.npz",
        player_id=np.array([row["player_id"] for row in players], dtype=np.int32),
        rem_min=np.vstack(rem_min).astype(np.float32),
        rem_pts=np.vstack(rem_pts).astype(np.float32),
        rem_reb=np.vstack(rem_reb).astype(np.float32),
        rem_ast=np.vstack(rem_ast).astype(np.float32),
        home_pts=result.home_pts.astype(np.float32),
        away_pts=result.away_pts.astype(np.float32),
    )
    return path


def _stats(values: np.ndarray) -> dict[str, float]:
    low, mid, high = np.percentile(values, [10, 50, 90])
    return {
        "p10": float(low),
        "p50": float(mid),
        "p90": float(high),
        "mean": float(np.mean(values)),
    }


def _band(values: np.ndarray) -> str:
    low, mid, high = np.percentile(values, [10, 50, 90])
    return f"{low:.0f}–{high:.0f} ({mid:.0f})"


def _clock(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"
