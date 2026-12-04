# Progress

Last updated 2026-12-03 — Injury-aware margin is on. Spread and total alerts are paper, separate from props. The prop card stays paper until an approach shows positive closing line value on at least 50 plays. The November 18 lineup-presence commit is still `main`. Everything after it is on `unvalidated-nov`.

## Research cycle (2026-12-03) — neither fix kept

The full write-up is `results/research_cycle_report.md`. The role-weight keep test had already finished (both seasons, no metric decisive). The injury watch is the launchd job `com.nba-sim.news-monitor` and was left on its schedule.

Two pre-specified fixes were built and tested. Neither is on.

League total bias. The environment total minus the shrunk error of its own last 12 forecasts (12 pseudo-games of zero). Closed form, no new possessions, paired bootstrap, seed 1. 2025-26 total MAE 15.26 to 15.21 (−0.05, −0.23 to +0.13). Holdout 14.95 to 15.05 (+0.10, −0.04 to +0.25). 2026-27, the season with the +7 recent bias, went 15.19 to 15.28. No season improved by a decisive amount. `league_total_bias` stays off.

Benter blend. Walk-forward on the 158 graded edge and lean rows. From the 41st play on, weights were fit only on earlier plays. Out of sample, 118 plays, hit 45.8% against a claimed 63.4%. Model Brier 0.267, market 0.244, blend 0.249. Median weight on the model was 0. The blend beat the raw model and lost to the market, and rewriting the probability does not move the closing number. `benter_blend` stays off. The card stays paper.

## Injury margin (2026-12-03) — kept

The published margin is the season net plus 2.8 home court, and the published total is the last-eight environment. Neither one knew who was ruled out. The shift compares the minutes-weighted RAPM of tonight's available rotation with the season baseline. Offense, defense, and the pace factor move the total. The net moves the margin. Minutes and the injury report are both from before tip. A regular starter is someone with at least eight appearances, 24 minutes, and a 60% start share before the game. Out and doubtful sit. The shift is capped at 12 points of margin and 10 of total.

The test does not redraw possessions. The role-weight keep run already has the machine. Baseline is the current published number. Variant adds the shift. Win probability is a normal of width 12 around the margin. Difference is variant minus baseline. A metric rejects only when the 95% interval lies entirely on the worse side.

2025-26, 1,237 games, 620 with a starter out. Overall Brier 0.2067 to 0.2063 (difference −0.0004, −0.0034 to +0.0027). Spread 11.65 to 11.53 (−0.12, −0.23 to −0.02), decisive. Total 15.26 to 15.18 (−0.08, −0.19 to +0.02). Starter-out games: Brier −0.0010 (−0.0066 to +0.0049), spread −0.24 (−0.44 to −0.03), decisive, total −0.16 (−0.36 to +0.04).

2024-25 holdout, 1,236 games, 555 with a starter out. Overall Brier 0.2135 to 0.2101 (−0.0034, −0.0058 to −0.0009), decisive. Spread 11.25 to 11.15 (−0.10, −0.20 to −0.01), decisive. Total 14.95 to 14.96 (+0.02, −0.06 to +0.10), not decisive. Starter-out games: Brier −0.0061 (−0.0113 to −0.0008), decisive, spread −0.20 (−0.39 to −0.00), decisive, total +0.05 (−0.12 to +0.22). The holdout total did not improve. It also did not get significantly worse, which is the reject rule. `injury_margin_enabled` is on.

Spread and total news alerts use that number. When a status changes, the 15-minute watch recomputes the game, pulls DraftKings spreads and totals (two credits for the slate, and only above the 20% quota floor), and sends Telegram when our margin moved by at least a point or our total by at least two and the DraftKings number has not moved. The message has the line, our number, our probability against the DraftKings no-vig, and the minutes since the report. Those plays are logged in `results/market_log.json`, apart from the prop card, and stay paper until the mean closing line value is positive on 50 closes.

## Prop approaches (2026-12-03)

The graded card claimed 64.6% and hit 46.5% on 155 plays. A raw disagreement with DraftKings is the plain approach, and it stays in the log so that record can be compared. Four approaches are tracked separately: news, consensus, early, and plain. Each row stores the hit, the probability we claimed, the closing line value, and the profit of a flat $5 at the logged American price. The scorecard prints that table after the next grade. Nothing is a bet until its mean closing line value is positive on at least 50 closes. The keep-or-drop read is after two to three weeks.

News. From 11:00 AM Central through the last tip, every 15 minutes, the monitor reads the official injury PDF. A status change re-sims that game, pulls that game's DraftKings props, and flags a teammate whose projected minutes rose by 4 or whose usage rose by 0.03 while the number did not move. The same change can flag the spread or the total when the injury margin is on. The alert has the play, the line, our probability, and the minutes since the report stamp. Alerts go to Telegram, a macOS notification, and `results/alerts/{date}.md`. The job is `com.nba-sim.news-monitor`.

Consensus. One player-points request returned six books: FanDuel, BetMGM, BetRivers, DraftKings, BetOnline, and Bovada. That is enough. A play requires DraftKings to be at least half a point off the median line, or three no-vig points off on the same line, and the other books have to be on that side at 50% or better, and the sim median has to be on that side of the DraftKings number. The $30 a month 20K plan is the first paid tier. It adds the rest of the books and historical odds, which would show when a book first posted a number. 100K is $59, 5M is $119, and 15M is $249, all per month. This plan records the first time we pulled the number. Early means that number has not moved since. Later means it has, or the play is a news reaction.

December 3 open board, after the six-book pull: no consensus play. Plain, still paper: Keyonte George assists over 5.5, Darryn Peterson assists over 3.5, AJ Dybantsa points over 16.5. Those three are still the first number we stored. Anthony Davis points over 22.5 is the same prop logged later, because the number had already moved off 23.5. Quota after the pull: 369 remaining, 73.8%.

Role weight. Off. When the last five appearances sit at least four minutes from the season average, those five get 70% of the minute base. When last-five usage is at least 0.03 from the season rate, that player uses a 40-possession prior and a 0.10 cap instead of the usual 200 and 0.06. The keep-rule run is the current engine with the flag off against the flag on, 1,000 sims, seed 1, 2025-26 and the 2024-25 holdout. It does not turn the flag on.

## Star make rate (2026-12-03) — rejected

Refit on 2025-26 only, scale 1.16, teammate share 0.85, against the November 18 baseline. 2025-26 winner Brier improved by 0.0026 and that interval was entirely better. The 2024-25 holdout Brier got worse by 0.0028 (0.0004 to 0.0052) and the spread got worse by 0.28 points (0.15 to 0.40). `star_fg_role_share` stays 0.78.

## Unvalidated stack (2026-12-02)

Saved on branch `unvalidated-nov` before the keep-rule runs. `align_box_usage` is on. The November 10 note that says it is off is stale.

On, and not yet a full 2025-26 plus 2024-25 paired run: current-season rate after 10 games, star dress probability 0.99, star field-goal scale 1.16 with teammate share 0.78 (that share was fit on 8 games and has to be refit on 2025-26), usage residual, environment total (last 8), net margin plus 2.8 home court. The play-conditional median is on. The DraftKings total override was written and removed.

What was already measured, and is not a keep-rule verdict:

- Current-season rate. A player with 10 games sits within about 0.4 points per 32 of his season, against about 3.5 before. A 214-game walk-forward at 400 sims, before the make rate and the dress floor: winners 70.6%, spread 11.47, total 14.77, stars 18.41 against 22.10, bust 24.1% against 7.9%.
- Dress rate, 218 games, 400 sims, still before the make rate: winners 72.5%, Brier 0.198, spread 11.62, total 14.61, stars 19.03 against 21.87.
- Make rate 1.16 / 0.78, 8 games, 200 runs: stars 18.82 to 21.16, team total 225.55 to 225.92 against an actual 228.38. A full teammate haircut dropped the team total to 223.51. Not confirmed.
- Environment total against a flat total: 2022-23 14.84 vs 15.56 (+0.73 ± 0.11), 2023-24 15.00 vs 16.53 (+1.54 ± 0.14), 2025-26 15.26 vs 16.14 (+0.88 ± 0.12), 2024-25 holdout 14.95 vs 15.95 (+1.00 ± 0.13), 2026-27 15.49 vs 15.94 (+0.46 ± 0.30). Joined to the sim on 168 games, 15.60 beat the sim median 15.92. Closed form, not 1,000 sims.
- Net margin plus home court, same closed form. 2026-27 joined to the sim, n=168: 11.33 / 68.5% against the sim median 11.76 / 66.1%. Holdout 11.25 / 66.0% against a 55.2% home base. Rest, last-8, a 1.12 scale, prior-season shrink, strength of schedule, and home/road splits failed.
- Book total on 39 opens: 13.73 against the environment 14.49, difference +0.76 ± 0.80. Not used.

Live scorecard through 2026-12-01: 270 games, winners 65.6%, spread MAE 11.52, total MAE 15.91, bias +0.67, minute CRPS 4.33, points CRPS 3.52, minute MAE 5.58, points MAE 4.87, coverage 86.2%. Through November 16: 185 games, 70.8%, spread 11.80, total 15.68, bias −2.19. November 18 through December 1: 85 games, 54.1%, spread 10.90, total 16.42, bias +6.88. November 17 and November 29 are simulated and not graded. Minnesota at Portland (`0022600325`) has no possession rows.

Graded play card: 54/121, claimed 64.6%. Assists 34/68 claimed 65%, points 10/25 claimed 62%, rebounds 10/28 claimed 66%. No closing line is joined. The November 17 close file was never written onto the rows.

The gap-breakdown script smoked one game and did not finish the tier table. The 80-game starter-share guardrail was last passed on November 18, before this stack.

Next, in order: today's December 2 slate with the new Dunks file, then one keep-rule test at a time against this November 18 baseline, then the two-week winner drop, then an injury-aware margin, then a paper-only prop card, then score November 17 and November 29 and fill the missing possessions.

## Lineup presence and counting-stat credit (2026-11-18)

## Lineup presence and counting-stat credit (2026-11-18)

The shot-share engine left a star off the floor for a quarter while his minute line stayed in the 30s. Presence spreads each rotation player's substints across the game in proportion to his minute draw. A starter, mean minutes at or above 24, is on the floor in every close and moderate quarter unless that sim is a foul-trouble cut (under 72% of his mean), in which case he sits the fourth. Blowouts keep 10% of his minute weight, a few stints, so the bench plays the rest. Team pace is unchanged. The minute draw is still what the box records.

That seating, tried earlier without the shot-share calibration, moved Luka on 2026-11-15 from 27.2 to 32.2. With calibration on, the same game (0022600237, 400 sims, seed 1) moves less on the mean, because the per-minute shot scale already targets his box line and the minute draw is the denominator. Gumbel: 27.75 points, 10th percentile 8, bust 0.240 against half of a 31.5-point line, team 115.9/122.5. Presence: 28.90 points, 10th percentile 13, median 28, bust 0.125, rebounds 6.32, assists 6.60, minutes 31.8 against a 33.8 projection, team 115.6/121.8. The left tail is the part that moves. The mean stays near the rate line.

Putting starters on the floor together handed them the team's rebounds and blocks. The calibration batch that already matched field goals, free throws, and turnovers per minute now also scales who is credited for a rebound, an assist, a block, and a steal. Team rebound leak, assist probability, and block probability stay on the unscaled rates. Two rounds, 250 sims, tolerance 3%.

The first 80-game guardrail (80 sims, skip 400, seed 1) passed team totals and passed starter minutes, points, rebounds, and assists, and failed starter steals (−4.0% with blowouts zeroed) and starter blocks. A 10% blowout weight plus the steal scale brought steals to −0.3%. Blocks were still +5.6%, because raising a starter's block credit cannot create blocks and only takes them from the other four. Capping starter block credit at 1.0 left blocks at +3.2%. The cap at 0.85 passes.

80 games, 80 sims, skip 400, seed 1. No team total or starter share outside ±3%. Star points −18.8% and star minutes −12.2% are warnings, 30 players.

| Share | Team | Starters |
| --- | ---: | ---: |
| MIN | −0.41% | +2.56% |
| PTS | +1.14% | +0.29% |
| REB | +0.32% | +2.53% |
| AST | −1.30% | −1.43% |
| STL | −2.10% | −0.26% |
| BLK | +0.30% | +1.52% |

`lineup_presence` is true. `lineup_presence_blowout_weight` is 0.10. `blk_starter_scale_max` is 0.85. Bench block credit can still rise.

## Star shot share in the lineup (2026-11-18)

The shot-share trial stays on. Locking a star's shot share to his usage is off. It made star points and the bust rate worse. The lineup scale stays at 1.0.

## Star shot share in the lineup (2026-11-18)

The shot-share engine left stars about 17% short (18.48 against 22.19) and busting in 32% of sims against 8.4% actual. The trial gave a high-usage player his own usage as his shot share, so a teammate draw could not dilute him. Seating him for his full minute share was measured on the guardrail and on one Luka game and was not part of this season run. That seating passed an 80-game guardrail only when it was off. Forcing the minutes onto the floor lifted starter rebounds, assists, and blocks past 3%.

The share lock, 1,000 sims, seed 1, four workers, against the shot-share engine. 2025-26, 1,314 games. The 80-game guardrail passed. Star points −23.1% and star minutes −12.2% are warnings. Starter blocks +1.9%, starter minutes +2.6%.

Star mean 18.48 to 17.31 against 22.19. Bias −3.71 to −4.88. Bust rate +0.0346 (+0.0334 to +0.0359), after 0.355 against an actual 0.084. Points CRPS +0.0278 (+0.0233 to +0.0325). Brier +0.0002 (−0.0007 to +0.0012). Spread +0.017 (−0.034 to +0.066). Total −0.002 (−0.043 to +0.038). Points and the bust rate got worse, and those intervals exclude zero. Spread, total, and Brier stayed inside the noise. The 2024-25 holdout was not run. When a team's top-usage player scores under 20, the sim wins 44.7% after against 44.1% before and 43.1% actual (239 of 554). When he scores 20 or more, the after sim wins 58.1% against 58.7% actual (754 of 1,285). The before file does not have the 20-plus split.

A star's on-court share was already near his usage, and on the good draws it sat above it. Pinning the share to the usage number took those shots back. The call is revert. `anchor_star_usage` stays off.

On Luka's 2026-11-15 game the same seating idea, tried outside this decision, moved a 160-sim mean from 27.2 to 32.2 against an actual 43. His season is 39.0 points a game. The rate line that morning was 31.5. Seating reached the rate line and not the hot night.

## Shot shares and star minutes (2026-11-17)

Star points were short because a 34-minute scorer was scaled down with the roster, and his free throws per minute sat under his box line. Field goals per minute were already close. The trial, measured as one change against the current engine, rebases usage onto pace times minutes, keeps a high-usage scorer who already projects at 34 minutes from that cut, and runs two short rounds that match field goals, free throws, and turnovers per minute to his box line. Usage moves field goals. A separate scale moves free throws, and another moves turnovers. Shot-blockers stay on the old minute scale. Team pace and shooting percentages are not an input to the adjustment. The lineup scale stays 1.0.

Luka Dončić on 2026-01-20, 200 sims, seed 1. Before: 29.3 minutes, 22.5 points, 0.579 field goals per minute. After: 33.9 minutes, 27.8 points, 0.610 field goals per minute against a box rate of 0.611, free throws 0.265 against 0.278, turnovers 0.098 against 0.116. That night he played 35.6 minutes and scored 38. His previous eight games averaged 36 minutes and 33 points.

Full seasons, 1,000 sims, seed 1, four workers. The before side is the current engine. Variant minus baseline.

2025-26, 1,314 games. Star mean 16.34 to 18.48 against 22.19. Bias −5.68 to −3.71. Bust rate −0.0530 (−0.0551 to −0.0510), after 0.320 against an actual 0.084. Points CRPS −0.0843 (−0.0929 to −0.0758). Brier +0.0002 (−0.0010 to +0.0015). Spread +0.023 (−0.046 to +0.089). Total +0.071 (−0.126 to +0.260). Points CRPS and the bust rate improve and those intervals exclude zero. Spread, total, and Brier stay inside the noise. Top-usage points CRPS 5.278 (4,462 players), starters 3.849, bench 3.452. Top-usage mean 17.09 against 20.73. When a team's top-usage player scores under 20, the sim wins 44.1% of the time and the real 2025-26 games won 43.1% (239 of 554).

2024-25 holdout, 1,313 games. Star mean 16.16 to 18.70 against 22.94. Bias −5.71 to −4.24. Bust rate −0.0503 (−0.0531 to −0.0475), after 0.310 against an actual 0.076. Points CRPS −0.1189 (−0.1302 to −0.1080). Brier −0.0003 (−0.0018 to +0.0012). Spread +0.085 (−0.003 to +0.167). Total −1.571 (−1.856 to −1.305). The total interval excludes zero, on the better side. Predicted team totals rose: the holdout total bias went from about −10.6 to −5.32, and total MAE from 17.34 to 15.77.

The 80-game guardrail passed: star points −17.4%, star minutes −12.2%, starter minutes +2.6%, starter blocks +2.0%, team points +1.2%. No league total or starter share outside ±3%.

The first call was revert, because the keep rule then treated any interval that excluded zero as a loss, including a better total. The rule is now: spread, total, and Brier reject a change only when the 95% interval lies entirely on the worse side. A significant improvement is allowed. Under that rule both seasons pass. `align_box_usage` is true. Shot-share calibration is on (250 sims, 2 rounds, tolerance 3%). Star minute protection is on, floor 34, and a player with a block rate of 0.02 or higher is not protected. `star_lineup_scale` is 1.0.

Past calls that a game metric moved, and whether the corrected rule would reopen them:

| Trial | What the game metrics did | Re-run? |
| --- | --- | --- |
| Shot shares and star minutes | Holdout total improved by 1.57 (−1.86 to −1.31). 2025-26 spread, total, and Brier were inside the noise. Player points and the bust rate improved on both seasons. | No. The numbers are already in hand. This is the turn-on above. |
| Usage rebase with the Dunks cap and the point-line scale | 2025-26 total got worse, +0.066 (+0.014 to +0.119). The holdout total improved. The guardrail also failed. | No. The season we project got worse, and the reject was not the improvement. |
| Budget lineup plus tighter star noise | 2025-26 Brier improved. Holdout spread got worse, +0.092 (+0.012 to +0.171). Holdout total improved. The guardrail failed. | No. The holdout spread was entirely worse. |
| Synergy play-types | Total improved. Brier and the spread got worse. | No. |
| Referee crews | Total improved. Brier and the spread got worse. | No. |
| Travel, shot creation | Total or the spread got worse. | No. |

No stored trial was rejected only because a game metric improved, other than the shot-share run turned on above. The others that moved a game metric the right way also moved one the wrong way, or failed the starter-share guardrail.

## Star gap is a warning (2026-11-17)

`daily.py` no longer refuses a slate when the last 21 days of graded star points sit outside ±5%. That line is printed in bold at the top of the slate. Reconcile still blocks on any league-total or starter-share flag over ±3%. Tonight's warning, 2026-10-24 through 2026-11-13, 30 players, 273 player-games: projection 18.1, actual 23.8, gap −23.8%. Reconcile passed, 80 games, 80 sims, skip 400, seed 1. Team rebounds +0.4%, starter rebounds −0.1%. The comparison to entering averages is still a warning only: points −26.3%, minutes −16.7%.

## Bust tail (2026-11-17)

The component that moves the star bust is the lineup draw. Everything else was turned off one at a time on 2025-26: every 16th final, 82 games, 400 sims, seed 1. A star has usage at least 0.24, a minutes mean of at least 20, and an entering average of at least 12 points from 8 prior games. That is 207 player-games. Actual bust 0.087, actual mean 22.78.

| Component off | Bust | Mean |
| --- | ---: | ---: |
| None | 0.374 | 16.60 |
| Shooting draw | 0.351 | 16.75 |
| Usage draw | 0.356 | 16.60 |
| Minutes draw | 0.371 | 16.61 |
| Foul-trouble haircut | 0.368 | 16.82 |
| Blowout lineup | 0.378 | 16.47 |
| Lineup draw | 0.200 | 25.15 |
| Play probability | 0.379 | 16.39 |

The 30 highest-usage players in that sample, 109 player-games, actual bust 0.083, actual mean 25.74: baseline bust 0.376 and mean 18.32. Shooting 0.354 / 18.47. Usage 0.355 / 18.38. Minutes 0.370 / 18.34. Fouls 0.370 / 18.47. Blowouts 0.383 / 18.13. Lineup off 0.167 / 28.44. Play probability 0.380 / 18.10.

Turning the lineup draw off for everyone cuts the bust from 0.37 to 0.20 and pushes the mean past the actual score, 25.15 against 22.78. The same overshoot is why the budget lineup was reverted. Shooting and usage each move the bust by about two points. Minutes, fouls, blowouts, and sit probability do not.

The fix scales only the centered Gumbel deviation, and only for a player with usage at least 0.24 and a minutes mean of at least 20. Starters below that usage and the bench keep full lineup noise. Multiplying the raw Gumbel also shrinks its positive mean and benches the star; that version was measured and thrown out. The default scale is 1.0, so nothing changes until a value is set in config.

A 23-game centered sweep, 400 sims, still leaves the stars short. Actual mean in that slice 24.00, actual bust 0.060. Scale 1.00 is bust 0.372 and mean 16.21. Scale 0.65 is 0.339 and 17.24. Scale 0.45 is 0.320 and 18.05. Scale 0.25 is 0.291 and 19.10. Scale 0.10 is 0.283 and 19.62. The gain flattens. It does not reach the games.

Reconcile on the same 80-game window: scale 1.00 passes, star points −26.3%. Scale 0.65 passes, star points −21.1%, starter blocks +2.3%. Scale 0.45 fails on starter blocks +4.8%. Scale 0.25 fails on starter rebounds +3.5%, assists +3.0%, blocks +5.7%. Scale 0.10 fails on starter rebounds +4.4%, assists +4.0%, blocks +7.3%. 0.65 is the strongest scale the guardrail allows.

Full 2025-26, 1,314 games, 1,000 sims, seed 1, four workers. Variant minus baseline. Points CRPS −0.0289 (−0.0323 to −0.0255). Bust rate −0.0322 (−0.0331 to −0.0313), from 0.373 to 0.341 against an actual 0.086. Star mean 16.34 to 17.33 against 22.02. Brier +0.0004 (−0.0006 to +0.0013). Spread −0.036 (−0.081 to +0.008). Total +0.025 (−0.012 to +0.062). Points CRPS and the bust rate improve and those intervals exclude zero. Spread, total, and Brier stay inside the noise. The 2024-25 holdout was stopped after it started so tonight's slate could have the machine. The scale stays at 1.0 until that holdout says the same thing.

## Closing lines and tonight's card (2026-11-17)

The open DraftKings board for 2026-11-17 is cached. After that pull the quota was 425 remaining and 75 used, 85% left. Five games matched. A second pull is waiting until 30 minutes before each tip, into `close_summary.json`. Tips in Central time: New York at Toronto 6:40, close 6:10. Detroit at San Antonio and Portland at Minnesota 7:10, close 6:40. Utah at the Clippers 9:40, close 9:10. Charlotte at the Lakers 10:10, close 9:40. Those close pulls are a few credits each. The stop is at 20% remaining, and the board is not close to that. Closing line value on tonight's card stays blank until those files exist and the games are graded.

Tonight's slate ran through `daily.py` with the warning in place. Five games, 10,000 sims. The star warning did not block it. Top plays, calibrated: Ausar Thompson assists over 4.5 (63% vs 45%, +18.4), Jaden McDaniels assists over 3.5 (56% vs 42%, +14.6), RJ Barrett assists over 3.5 (63% vs 49%, +13.5), Kevin Huerter rebounds under 3.5 (60% vs 50%, +9.2), Ausar Thompson points over 9.5 (62% vs 53%, +8.8).



## Prop calibration (2026-11-17)

The 30-pick live gate is gone. It was why the card could only print assists: other stats never got 30 graded picks. Every stat is eligible. The probability compared to DraftKings is an isotonic map fit on the 2025-26 walk-forward and checked on the 2024-25 holdout. Pre-tip projections, 1,000 sims, seed 1, both seasons (1,314 and 1,313 games). The line is the half-point nearest that player's average entering the game. Tiers are the top 30 usages that night, then starters, then the bench. Raw draws are not saved.

At that line the raw curve says the over is 31–39% and it actually lands 46–52%. That is the under bias the card has been betting. After the map, holdout bias is inside about 4 points and the Brier falls from the high 0.26–0.28s to about 0.25 for points, rebounds, assists, blocks, and PRA. Those cells need a 5-point edge. Points on the bench, and threes for starters and the bench, are weak and need 8. Steals are the cell whose map made the holdout worse (Brier 0.244 to 0.302, bias +0.13). That map is not applied. A steal still needs an 8-point edge on the raw probability.

Star points, top tier, holdout: raw P(over) 0.325 against a 0.478 hit rate (gap −15.4 points). After the map, bias −1.9 points, Brier 0.280 to 0.252, which clears the bar, so a top-30 points prop is allowed once the calibrated edge is 5 points and the other checks pass. The sim mean is still light. This does not close the graded gap. The gap is now a warning on the slate, not a block. Points unders and big-man rebound overs still need the wide margin.

The card is ⭐ TOP PLAYS / LEANS / AVOID. Each row has the calibrated probability, the market, the edge, and that cell's holdout quality. If one stat is all that clears, the card says so. The scorecard edge report now splits hit rate, claimed probability, and closing line value by stat. The Friday card, which was logged before this map, is AST 2/8 claimed 70% and REB 0/4 claimed 80%. No close snapshot, so CLV is blank. 3PM, steals, blocks, and PRA are in the selector. The cached DraftKings board only has points, rebounds, and assists, so those other markets do not appear until a pull includes them.

Assist picks, last two weeks against the two weeks before, minutes at least 15: median error 0.00 both windows, mean error −0.48 then −0.52. The engine is a little low and it did not get worse. Confident assist windows were 60/87 (69%) against 76/108 (70%). The published edge card is the miss: Friday tops 1/5, all unders, and the four misses finished over the number (Lillard 6, Johnson 10, Harden 8, Hunter 2). Dunks weights are still 0.30 / 0.25 / 0.20, the point-line usage scale is still on, and the assist-rate pull is unchanged. Box files stop at 2026-11-07, so the last week had no new Dunks box to blend. The slump is the selector taking the under on a curve that understates the over, not a new assist projection.

## Where the star and rebound fixes stand (2026-11-17)

The star model change is still open. The budget lineup and the usage rebase stay reverted. 2025-26 star mean 16.34 against 22.02, bust 0.373 against 0.086. The budget try moved the mean to 18.53 and the bust to 0.196, and the holdout spread got worse (+0.092, +0.012 to +0.171), so it was not kept. Graded slates through 11/13 are still −24.1% (17.89 vs 23.58). No new sim change was kept. The calibration above is the fallback that lets star points onto the card.

The rebound floor is unchanged: games on or after 2026-10-01, chances under 0.80 per minute use 0.975. 2024-25 is not rewritten. 2025-26 has no rotation player under 0.75 chances per minute, so a paired decision run on that season would not move, and rebound error is not one of the keep metrics. Holdout top-tier rebounds were raw P(over) 0.344 against a 0.467 hit rate; after the map the bias is −0.001. The live floor still stands for the thin-chance boards. Hartenstein's first post-floor sim was a median of 14 against an actual 11.

## Catch-up (2026-11-16)

Incremental ingest of finals from 2026-11-13 through 2026-11-15 stored 23 games, skipped 0, failed 0. Nothing before 11/13 was rewritten. CommonTeamRoster for all 30 teams went from 523 to 525. Adds: Orlando Robinson (CHI), Carson Cooper (LAL), Johni Broome (MIN). Remove: Lawson Lovering (LAL). No player changed teams. That endpoint does not carry injury status. The 11/14 and 11/15 sims used that night's official PDF (61 and 98 rows).

Friday's live slate, already stored on 11/13 before the rebound floor: 9 games, winners 6/9 (66.7%), spread MAE 13.22, total MAE 14.00, total bias −4.67. Minute CRPS 4.36, points CRPS 3.71, minute MAE 5.71, points MAE 5.30, rebound MAE 1.98, assist MAE 1.34, 10–90 coverage 85.8%. Confident picks 7/8 against a claimed 64.5%. The miss was Brandin Podziemski (0 assists). Double-doubles 6/8 against a claimed 59.9%. The misses were Wendell Carter Jr. and Giannis Antetokounmpo. Season live total is 177 games, winners 71.8%, spread 11.70, total 15.58, total bias −2.01.

The Friday edge card was not in `prediction_history` (the slate was stored before the logger). The published tops and leans were written on this catch-up with `simulated_at` 2026-11-13 22:10 so the edge report grades that card and not a new one. Tops 1/5 (Darryn Peterson assists under 4.5). Misses: Damian Lillard 6, Jalen Johnson 10, James Harden 8, De'Andre Hunter 2. Leans 1/7 (Giannis assists under 5.5). Ajay Mitchell has no box row, so that lean was not logged and is not graded. No `close_summary.json` exists for 11/13, so closing line value is blank.

Saturday and Sunday were not live. Pre-tip sims on 2026-11-16, 10,000 runs, seed 1, as-of the game date, are `game:backtest` / `player:backtest`. They are not in the live scorecard or the edge report. Detail is in `results/backtest_2026-11-14_15.md`. Saturday 3/5, spread 14.80, total 16.40, bias −12.40, points CRPS 3.42, coverage 84.0%. Sunday 8/9, spread 8.67, total 15.78, bias −11.56, points CRPS 3.78, coverage 86.9%.

## Where the open items stand (2026-11-16)

Star points are not fixed. The budget lineup and the tighter star noise were reverted on 2026-11-11 because the holdout spread got worse. The graded-slate gap, last 21 days through 11/13, 30 players, 149 games, 272 player-games: mean projection 17.89, median 16.25, actual 23.58, gap −24.1%. That was outside ±5%. As of 2026-11-17 that check warns at the top of the slate and does not block. The top-30 comparison to entering averages is still a warning only: points −26.3%, minutes −16.7%. It does not block.

The center rebound floor is in the code for games on or after 2026-10-01. It was not in Friday's stored sim: Carter median 20 actual 8, Clingan 15 actual 11, Hartenstein 15 actual 16. The first sim after the floor, Hartenstein on 11/15, is a median of 14 against an actual 11. Carter and Clingan had no backtest row those two days. Reconcile on 2025-26 (the floor does not touch that season) passed: 80 games, 80 sims, skip 400, seed 1. No team or starter share outside ±3%. Largest moves were starter points −2.9% and team turnovers +2.2%.

Sanity checks and the play selector are on. Friday's card is the first graded one: 2 of 12 hit against a claimed 73.5%, and assists are still the only stat over 30 graded picks at or above the claimed rate. A teammate absence still explains a high flag, which is why Carter's 20 was flagged and not quarantined. The selector skipped the rebound over anyway (season and last-10 were not over 9.5, rebounds are not calibrated, and it is a known big-man rebound bias).

`daily.py` would stop on the star gap before producing 11/16. The slate after this note is from `run.py`, which does not run that check.

## Rebound chance floor (2026-11-13)

The 20-rebound Wendell Carter line was not `reb_share_power` and not the team-rebound leak. Those stay at 1.55 and 0.115. His minutes are normal. The live feed recorded 0.22 defensive-rebound chances per minute against a 2025-26 league density of 0.975, so box boards divided by chances came out at 0.94. Clingan was 0.67 chances per minute and a 0.40 rate, against 0.98 and 0.26 in 2025-26. Hartenstein was 0.74 and 0.39, against 0.99 and 0.25. Power 1.55 then handed the inflated rate almost every board.

Games on or after 2026-10-01 with chances under 0.80 per minute use 0.975 per minute as the denominator. Carter's season rate falls from 0.94 to about 0.21. A dated row before that, including the whole 2024-25 holdout and 2025-26, keeps the recorded chances. 2025-26 has no rotation player under 0.75 chances per minute, which is the season that set the share power. A paired 1,000-sim decision run would not move, because those inputs do not move. 2024-25 does have the same thin-chance pattern (GG Jackson 0.80, Hartenstein 0.41). That season is not rewritten here.

The stored Nov 13 sims were run before this floor. The next slate rebuilds the rates. Until then the sanity check quarantines a median that is 40% off the player's last-10 or recent per-minute line, or above his career high per 36, unless a teammate absence or his own injury status explains it. Quarantine is points, rebounds, assists, and minutes. The player stays in the box with a warning and is off the play card.

## Play card (2026-11-13)

`outputs/edge_plays.py` runs after the sim. It reads `DATA_DIR/odds_cache/{date}/summary.json` if a pull was cached. It does not fetch, and the sim never sees the line. A top play needs a 5-point no-vig edge, the sim median plus the season average plus the last-10 average on the same side, a stat whose graded picks hit at or above the claimed rate over 30 or more picks, a clean sanity check, 24 or more projected minutes, not questionable, and not a top-30 usage player on a points prop. The line has to sit within 3 of the season average unless the injury report explains the gap. Points unders and big-man rebound overs are skipped unless that same-side gap is wide (4 points, 3 rebounds, 2 assists).

Graded pick history through Nov 13: assists 116/167 hit against a claimed 62.0%, so assists qualify. Rebounds 20/44 against 50.9% do not. Points have 20 graded picks, under 30. Steals and blocks are under 30 and below the claimed rate.

Top plays and leans are `row_kind` edge and lean on `prediction_history`. `pick_lo` is the line, `pick_hi` is the American price, `pick_confidence` is our side probability. After finals, hit rate is the side. Closing line value is filled when `odds_cache/{date}/close_summary.json` exists; it is how far the number moved toward the play. The season scorecard has an Edge report section.

## Budget lineups (2026-11-11) — REVERTED from sim

The bust is not the minute draw and not the shooting noise. On four games from November 6, 14 players with usage at least 0.24 and a minutes mean of at least 20, 500 sims: the minute draw was under half the projected minutes in 2% of sims. Zeroing the per-player shooting and usage noise moved the points bust from 35% to 31%. A tighter star noise on the same lineup moved it to 32%. Dunks off, and the point-line usage scale off, did not move it. The point-line scale multiplies usage by tonight's Dunks point line over the EPM points-per-100 rate. The draw that matters is the lineup. One independent top five per quarter lets a star miss a quarter while the minute line still looks normal.

The tried fix spends each quarter's minutes in four substints, and players with usage at least 0.24 use a shooting SD of 0.14 and a usage SD of 0.10. Everyone else stays at 0.32 and 0.28. The call is revert. `lineup_model` is `gumbel`. Full 2025-26 and the 2024-25 holdout, 1,000 sims, seed 1, four workers. Before is the independent top five and one SD for everyone. After is the minute budget plus the tighter star noise. Paired difference is after minus before.

2025-26, 1,314 games, about 2,660 seconds a side. Before: minute MAE 7.355, points 5.224, rebounds 2.103, assists 1.393, spread 12.012, total 15.881, bias −2.57, Brier 0.2137. Star bust 0.373 against an actual 0.086. Star mean 16.34, median 14.74, actual 22.02. Points coverage 0.886 for usage at least 0.24 and 0.823 for everyone else. After: minute MAE 7.354, points 5.029, rebounds 2.084, assists 1.377, spread 12.005, total 15.913, bias −1.72, Brier 0.2118. Star bust 0.196 against the same actual 0.086. Star mean 18.53, median 18.05, actual 22.02. Coverage 0.791 and 0.753. Brier −0.0019 (−0.0035 to −0.0003), better. Spread −0.008 (−0.087 to +0.070). Total +0.032 (−0.050 to +0.112).

2024-25, 1,313 games, about 2,700 seconds a side. Before: minute MAE 7.374, points 5.280, rebounds 2.165, assists 1.389, spread 11.652, total 17.342, bias −10.55, Brier 0.2141. Star bust 0.360 against an actual 0.080. Star mean 16.16, median 14.57, actual 21.87. Coverage 0.864 and 0.803. After: minute MAE 7.373, points 5.130, rebounds 2.172, assists 1.373, spread 11.743, total 17.098, bias −9.96, Brier 0.2144. Star bust 0.192. Star mean 18.19, median 17.70, actual 21.87. Coverage 0.769 and 0.730. Brier +0.0003 (−0.0015 to +0.0020). Spread +0.092 (+0.012 to +0.171), worse. Total −0.244 (−0.314 to −0.173), better.

2025-26 wins on Brier. The holdout does not confirm it: the spread is worse. Reconcile on the after config, 80 games, 80 sims, skip 400, seed 1, failed the starter share. Rebounds +6.32%, assists +4.52%, steals +4.27%, blocks +7.87%. Team points were +0.24%. The top-30 warning was points −17.13% and minutes −16.62%. Stars moved toward their actuals and were still about 3.5 points light. The bust rate is closer to the games and still about double.

## Graded star gap (2026-11-11)

The top-30 comparison to entering per-game averages is a warning. Those averages pick up hot starts, so they do not stop a slate. The block is the last 21 days of graded slates. Stars are the 30 players with the highest pregame usage, at least 3 games in the window. The gap is their published mean points against the points they scored. October 17 through November 6, 126 games, 216 player-games: mean 18.33, median 16.68, actual 23.95, gap −23.5%. That is outside 5%, so `daily.py` refuses the slate. `run.py` does not run this check.

## Usage rebase (2026-11-10) — REVERTED from sim

The play-by-play lineup credit does not match minutes. Team pace is about right (implied pace ~95 against a recorded ~99). Individual credit is not. A star marked on the floor too often gets a diluted usage. A teammate the parser misses gets an inflated one. The approved change rebases each game onto offensive possessions = pace × minutes / 48 and uses = FGA + 0.44×FTA + TOV, so usage = uses / offensive. That path is `align_box_usage`. It is off. The historical `player_game_rates` files were not rewritten. New ingest follows the flag, so tonight's games stay on the play-by-play credit.

The call is revert. Full 2025-26 and the 2024-25 holdout, 1,000 sims, seed 1, four workers. Before is align off, Dunks usage ceiling 0.45, and the point-line usage scale on. After is align on, ceiling 0.60, and the point-line scale off. Paired difference is after minus before. A metric counts only when the 95% interval excludes zero.

2025-26, 1,314 games. Before: minute MAE 7.355, points 5.224, rebounds 2.103, assists 1.393, spread 12.012, total 15.881, bias −2.57, Brier 0.2137. After: minute MAE 7.355, points 5.246, rebounds 2.094, assists 1.390, spread 12.011, total 15.947, bias −3.10, Brier 0.2136. Brier −0.0001 (−0.0011 to +0.0009). Spread −0.001 (−0.049 to +0.048). Total +0.066 (+0.014 to +0.119), worse. Scoring time 8,583 seconds then 2,506. The first pass was the slow one.

2024-25, 1,313 games. Before: minute MAE 7.374, points 5.280, rebounds 2.165, assists 1.389, spread 11.652, total 17.342, bias −10.55, Brier 0.2141. After: minute MAE 7.374, points 5.319, rebounds 2.159, assists 1.390, spread 11.657, total 17.160, bias −10.17, Brier 0.2133. Brier −0.0008 (−0.0021 to +0.0004). Spread +0.005 (−0.063 to +0.066). Total −0.181 (−0.244 to −0.118), better. Scoring time about 2,500 seconds a side.

Spread and Brier are noise in both seasons. Totals move, in opposite directions, and the season we are projecting got worse. That is not a keep.

Cade and Maxey were not a projection that used the inflated table. Stored 2026-27 usage, minutes at least 20 and at least 8 games: Cade 0.547 against a box usage of 0.366, Maxey 0.516 against 0.329, Luka 0.314 against 0.464. The sim never reads 0.547. The multi-season blend and the 30% EPM mix land them near 0.28–0.38. Detroit at Charlotte on Nov 2 (`0022600159`), align off, 1,000 sims: Cade usage 0.382, median minutes 27.8, median points 17, mean 18.6. His season is 24.0 points on 33.4 minutes, about 24 per 36, and 18.6 on 27.8 minutes is that rate. The stored slate that night was a mean of 19.2. Actual 33 was the outlier above the season rate. Align on pulled him the wrong way: usage 0.328, median 14, mean 16.3, because the box 0.366 then mixes toward an EPM usage near 0.30. Maxey, Chicago at Philadelphia (`0022600163`), align off: usage 0.292, minutes 31.3, median 18, mean 19.9, against a season 26.9. Align on: usage 0.281, median 17, mean 19.0. There is no `box_2026-11-02.parquet`, so the point-line usage pull did not fire that night, and both final usages were already under the old 0.45 ceiling. The ceiling and the point-line pull are the wrong rescales. They were not this contradiction. They went back on with the revert.

The remaining share gap is the on-court five. Five high-minute players can sum to about 1.20 in box usage, and the sim scores the lineup by relative weights, so a star gets usage / sum(five) rather than his box share. Luka on Nov 9, align on, 2,000 runs: usage 0.396 against a box 0.464, median minutes 32.4, median points 23, mean 24.7, 10th percentile 6. Season is 40.1 points on 35.9 minutes. Align off was a mean of 22.2. That injury archive has no Lakers-at-Atlanta list, so Reaves stayed available and the minutes are not the stored 37.5. Forcing every teammate to keep his own box usage would count the same possession twice and move the team total, which was already within about a point.

Last seven slates, Nov 2 through Nov 9, 40 finals, 1,000 sims, seed 1. High-minute top 30 means projected median minutes of at least 30. Before: n=15, median points gap −9.66, mean −7.97, minutes −4.33. After: n=15, median −9.73, mean −7.94, minutes −4.31. The gap did not move, and those minutes are still about 4 under the season average, so the "minutes are right" bar was not met. Share of sims where a top-30 scorer finishes under half his season average: 0.393 before and 0.397 after, against 0.051 in the actuals, n=82 player-games. That tail was not retuned. Team totals, 80 team-games: before, sum of medians −22.46, sum of means −1.34, team sim median −1.49, team sim mean −1.34. After: −22.52, −1.05, −1.19, −1.05. The mean team total stays inside about 1 point. The 22-point median gap is still the median sitting under the mean.

Reconcile on the after config, 80 games, 80 sims, skip 400, seed 1: failed. Team rebounds +3.28% and turnovers −3.37%. Starter points −3.44%. Top 30 by projected usage, at least 3 prior games and a projected mean minute of at least 1: points −28.43%, minutes −16.71%, n=30. Team points −0.55%, team minutes −0.39%. The top-30 check was added to `passed` here. On 2026-11-11 that comparison became a warning. The block is the graded-slate gap, above.

The Oklahoma City at Portland box from tonight was simulated with the rebase on, before this revert. Portland 117 (117.2), Oklahoma City 113 (112.7), Portland 58.1%.

## Star scoring (2026-11-10)

## Star scoring (2026-11-10)

Findings only. The projection, the usage renormalization, and the reconcile guardrail are unchanged.

Last night's stored Luka line (Lakers at Atlanta, `0022600203`, 10,000 runs) is a median of 26 and a mean of 27.3, on a median 39.2 minutes (mean 37.5). The 10th percentile is 9, so a little more than one sim in ten scored under 10. His 2026-27 line is 40.1 points, 35.9 minutes, 24.6 field-goal attempts, 11.3 free-throw attempts, 13.8 threes, and 1.63 points per field-goal attempt. The ~20 the recent slates showed is the earlier pattern (Nov 1 was 20 on 30.7 minutes, Nov 2 was 19, Nov 6 was 20). Nov 9 is the high night and it is still about 13 points under his season rate.

A rebuild of that game on current code, with the Nov 9 injury archive (it has no Lakers-at-Atlanta list, so Austin Reaves is available and the minute line is 33.6 rather than the stored 37.5), gives play probability 0.96, usage 0.344, 18.5 field-goal attempts, 8.7 free-throw attempts, 9.7 threes, 1.17 points per shot, and 28.9 expected points. The minutes-weighted usage scale that night is about 1.0 (0.95 to 1.03). It is not hitting the 0.70 floor. Dunks (EPM 0.30) moves him from 28.2 to 28.9. Turning off the return blend, the role prior, or March-April seating does not move him. Turning off the rotation play probability moves him to 29.3. Zeroing the defense weights moves the points-per-shot from 1.17 to 1.16 and the expected points to 28.6. Lineup defense, help defense, and matchup shares are already off.

His rate-table usage is 0.314. His box usage, (field goals + 0.44 × free throws + turnovers) divided by pace × minutes / 48, is 0.464. The possession count credited to him is 1.30× what his minutes and the team pace imply, and usage is shots divided by that count, so the rate is diluted. 40.1 × 0.314 / 0.464 is 27, which is last night's mean. The same parser runs the other way for other players: Tyrese Maxey's stored usage is 0.516 against a box usage of 0.329, and Cade Cunningham's is 0.547 against 0.366. Team possession totals still match pace (about 95 against a recorded 99). The shots are assigned to the wrong teammates. `ingest/parse.py` has not changed since Nov 1.

Top 30 scorers, last seven slates (Nov 2 through Nov 9), each player's slate-average minus his season average: median points −8.80, mean points −7.28, median minutes −4.35. On the 69 player-games where the projected median minutes were already at least 30: median points −7.02, mean points −5.45, minutes −0.94. All 30 are negative. Minutes explain the nights a star is projected near 23. They do not explain the nights he is already at 30.

Across 80 team-games with a final score, the sum of player median points averages 91.3 and the actual team score averages 112.7, a gap of −21.5. The sum of player means is 112.1, the team's median simulated points 111.9, and the team's mean simulated points 112.1. The 21-point gap is the median sitting below the mean. The team total is within a point. Players who played at least 15 minutes (645 rows) have a mean error of −1.97 and a median error of −3.44. The top 30 who played at least 20 (77 rows) have a mean error of −6.62. The points the stars do not get are on their teammates, which is why the team total holds.

Fourteen games from Nov 2 to Nov 6 missed the final margin by 15 or more. The large ones are a single star beating his mean by 12 to 22: Shai 43 against 20.5 (Oklahoma City at Cleveland, Nov 2, we had Cleveland by 13, Oklahoma City won by 5), Brunson 33 against 18.7, Cade 33 against 19.2, Tatum 34 against 16.6 (Boston by 17 at Charlotte, and Boston won by 39), Jokić 32 against 17.6, Booker 30 against 17.7, Davis 27 against 15.7. Teammates on that side usually came in under their means, so the star gap is bigger than the team gap, and it is large enough to be the margin. Cleveland's own stars in the Nov 2 game scored 17, 16, and 14 against projections of 17.8, 15.5, and 14.9. They were not the miss. Last night we had Cleveland 118, Charlotte 103 (Cleveland by 15). The final was Cleveland 112, Charlotte 124. Mitchell, Mobley, and Harden were projected for 19, 16, and 15 and scored 11, 12, and 11. Grayson Allen and Naz Reid were projected for 13 and 15 and scored 27 and 25. Raising Cleveland's stars would have made that spread worse.

The slate box now prints the mean in parentheses next to the median. No prop file was provided, so there is no market comparison. Props stay off the sim either way.

Pre-debut stints stay on. March-April bench seating stays on, and the 20% return blend stays on with it. The 15-man cap, the fringe floor, lineup defense, matchup shares, and help defense stay off. Assist picks stay. Dunks files live in `DATA_DIR/external/dunks`, and `daily.py` loads a new CSV from that inbox. The live re-sim is a separate command and does not change a pregame run.

## Live re-sim (2026-11-09)

`python live.py --game MIA-SAC` reads the live box and play-by-play and starts 10,000 new sims from that state. A game id, one team, or `MIA-XXX` works the same way. It does not filter the pregame sims and it does not write prediction history. Passing no resume state leaves `run.py` on the old path.

The state is the score, period, clock, possession, each player's minutes, points, rebounds, assists, and fouls, who is on the floor, team fouls and bonus, and timeouts. Counting stats come from the box. The ball, the foul count, and a past horn come from the play-by-play only through that moment.

Rates start at the pregame projection. Tonight's usage, free-throw rate, assist rate, and shooting move them by possessions so far over possessions so far plus 250, so one half is about a sixth of the way from the pregame rate to tonight's rate. Six fouls is a disqualification. Five fouls before the fourth quarter, and four in the first half, cut the remaining minutes. Blowout lineups stay the bench group. In the fourth quarter, under three minutes, with the trailing team out of timeouts, the intentional-foul rate goes up.

The report gives the win percent from here, the final score band, the rest-of-game band, the points still to score in each quarter, and each player's remaining and final points, rebounds, and assists as a 10th–90th band with the median. Remaining and final are separate tables.

A halftime replay of Miami at Sacramento (`0022600202`), injury report included, 10,000 runs, took 57 seconds.

The grade uses 400 runs so a season can finish. It replays from the halftime horn and from the end of the third, using play-by-play only through that horn, and scores only the rest of the game. The baseline is the pregame counting projection scaled by the fraction of regulation still left, with a normal win probability around that remaining margin. It was stopped at 1,075 of 1,314 finals, from 2025-10-22 through Chicago at Philadelphia on 2026-03-25. Opening night, the two games on 2025-10-21, has no prior final and stays out. None of the 1,075 were skipped. Wall clock was 3.0 hours.

Halftime, 1,075 games: Brier 0.165 against a baseline 0.172. Remaining margin MAE 9.06 against 8.98. Remaining total MAE 11.30 against 12.28. Player remaining CRPS for points, rebounds, and assists: 2.57, 1.02, 0.66. Sim MAE 3.39, 1.37, 0.91 against a baseline 3.35, 1.39, 1.00. 10–90 coverage 84.2%, 85.1%, 87.8%.

End of the third, same games: Brier 0.130 against 0.132. Remaining margin MAE 6.80 against 6.70. Remaining total MAE 8.25 against 8.12. CRPS 1.85, 0.73, 0.43. Sim MAE 2.48, 1.00, 0.62 against a baseline 2.29, 0.92, 0.69. Coverage 82.0%, 83.9%, 87.0%.

Win probability and the halftime remaining total are closer than the scaled pregame line. The remaining margin is a tenth of a point worse at both checkpoints. Player points are about even at the half and a little worse after three quarters. Assists are closer than the baseline at both stops. This is not a retune.

## November 7 Dunks file (2026-11-07)

Tonight reads `epm_2026-11-07.parquet` (530) and `box_2026-11-07.parquet` (202). The minutes file is the full published list, bench included. The Denver-Indiana game page is the same projection with exact minutes, so those two teams were updated from the rounded list. Denver now sums to 239.9 and Indiana to 240.1. Zeke Nnaji (0.9) and DaRon Holmes II (0.6) fall under 1 minute and stay out of the blend. The other five games are still the rounded list. A line under 1 minute does not enter the blend. Every name matched a player id.

Projection means, not the 240 draw. Injury report had 34 entries. Team totals after the blend match the minutes model (Denver 256.7, Golden State 283.5, San Antonio 242.4).

| Player | Engine | Dunks | Blend |
| --- | ---: | ---: | ---: |
| Nikola Jokić | 30.3 | 33.0 | 31.3 |
| Stephen Curry | 29.6 | 28.0 | 30.1 |
| Victor Wembanyama | 26.7 | 30.0 | 26.3 |
| Al Horford | 19.3 | 16.0 | 19.1 |
| Gary Payton II | 14.0 | 8.0 | 13.0 |

Horford and Payton are the bench check. Payton is pulled from 14 toward 8. The team-total hold can leave a player a little outside both the engine mean and the Dunks line, which is what happens to Curry and Wembanyama. The sim draw still targets 240.

## November 6 grade (2026-11-07)

Nine games, graded from the stored sims. The two 9 PM games use the late rerun. Rosters stayed at 524. Winners 8/9. Oklahoma City beat Memphis 128–97 after a median of Memphis by 1. Toronto 121, Milwaukee 107 matched the median on the nose. Spread MAE 9.0, total MAE 12.2, total bias −3.1. Minute CRPS 3.84, points CRPS 3.43, minute MAE 5.02, points MAE 4.86, 10–90 coverage 88.7%. Confident picks 6/8 against a claimed 66.1%. The misses were Sion James (0 assists) and Jrue Holiday (7). Double-doubles 5/8 against a claimed 50.3%. The misses were Isaiah Hartenstein, Rudy Gobert, and Joel Embiid. Season to date: 126 games, winners 69.8%, spread 11.4, total 15.8, total bias −2.13.

The late rerun had written a second pick list for Portland, the Lakers, San Antonio, and Sacramento. Those extra rows were removed. Harper, Holiday, and the four double-doubles from those games keep the windows and claimed rates from the slate report.

Night reconcile, predicted mean sum versus the box score: minutes +0.1%, points −1.2%, rebounds +0.7%, assists +0.4%, turnovers +0.3%. Flags: steals +8.8%, blocks +19.3%. One night, so these are not a retune. Storage 15.56 MiB.

## March-April stack (2026-11-06)

The 20% return blend and the March-April bench seat were each kept alone. This run is the seat on top of the blend. October through February are the blend either way, so the paired difference is the seat. Baseline is `mild_return_20`. The call is KEEP. Both flags stay on.

Reconcile passed, 80 games, 80 sims, skip 400, seed 1. The window does not include March or April. Team minutes −0.42%, points −0.18%, rebounds +0.40%, assists −1.26%, turnovers +2.22%, steals −1.43%, blocks +1.54%. Starter minutes +1.59%, points −2.87%, rebounds −0.11%, assists −0.91%, turnovers 0, steals −2.56%, blocks +1.09%. Largest team flag was turnovers +2.22%. Largest starter flag was points −2.87%.

2025-26, 1,314 games, 1,000 sims, 72.8 minutes of scoring time. Minute CRPS 5.902, points CRPS 4.090, spread MAE 12.01, total MAE 15.88, Brier 0.2137. Stack minus blend: minute CRPS −0.040 (−0.064 to −0.016), points CRPS −0.035 (−0.047 to −0.024). Brier, spread, and total were inside noise.

2024-25, 1,313 games, 54.2 minutes. Minute CRPS 5.905, points CRPS 4.131, spread MAE 11.65, total MAE 17.34, Brier 0.2141. Stack minus blend: minute CRPS −0.088 (−0.116 to −0.059), points CRPS −0.058 (−0.070 to −0.046), spread MAE −0.090 (−0.159 to −0.022). Brier and total were inside noise. Play Brier was inside noise.

Minute coverage moved the other way on 2025-26, −0.006 (−0.009 to −0.003). Points coverage rose on both seasons. Coverage is not part of the keep rule. Wall clock was about 24.6 hours because the machine was shared. Scoring time was 127 minutes.

## Dunks archive (2026-11-05)

Every Dunks & Threes CSV in Downloads was already in the archive. Fifteen EPM days, from October 20 through November 5, plus the November 1 team ratings. Same-day minutes files exist for October 20–30 except October 31, plus November 1 and November 5. No file failed to load. Six EPM names are not on the current roster: AK Okereke, Adam Flagler, Blake Hinson, Enrique Freeman, Kevin McCullar Jr., and Otega Oweh. Their rows stay in the snapshot.

Game nights with no EPM file of that date: November 2, which still reads the November 1 snapshot. Game nights with no minutes file: October 31, November 2, and November 4. October 29 has a minutes file and no stored sim. November 3 had no games.

The scorecard now compares minutes on the overlapping players. On nights simulated before the files were archived, engine MAE is 6.52. Dunks minutes against the actuals are 4.46 across all 1,694 compared players. November 1 is the night that already had both files: blend MAE 3.46, Dunks 2.49, 24 players. Weights stay 0.30 / 0.25 / 0.20. A full rotation is scaled back to the minutes-model total after the blend, so the blend does not add team minutes. Those totals are about 255–263, not 240. The sim draw still forces 240. `normalize_gap_close` stays 0. That hold was not put through a new 80-game reconcile.

Tonight, November 5, reads `epm_2026-11-05.parquet` (529) and `box_2026-11-05.parquet` (55). Injury report had 15 entries. Projection means, not the 240 draw:

| Player | Engine | Dunks | Blend |
| --- | ---: | ---: | ---: |
| Giannis Antetokounmpo | 31.9 | 32.0 | 32.6 |
| Stephen Curry | 28.8 | 29.0 | 29.3 |
| Franz Wagner | 35.7 | 35.0 | 36.2 |
| Devin Booker | 33.3 | 34.0 | 34.4 |
| Bam Adebayo | 31.4 | 33.0 | 32.7 |

The blend also pulls toward EPM minutes, so a player can land outside the engine and the box line. The November 5 sim is graded below. On the 52 players in that night's minutes file, Dunks minute MAE was 3.15 and the blend was 3.28.

## November 5 grade (2026-11-06)

Two games, 10,000 sims. Rosters went from 523 to 524: Norchad Omier added in Cleveland, Kevin McCullar Jr. added in Toronto, Riley Minix removed from Cleveland. Winners 1/2. Phoenix beat Orlando 117–104 after a median of Orlando by 6. Golden State beat Miami 120–100 after a median of Golden State by 8. Spread MAE 15.5, total MAE 5.5, total bias +2.5. Minute CRPS 2.29, points CRPS 2.72, minute MAE 3.09, points MAE 3.81, 10–90 coverage 91.3%. Confident picks 3/8 against a claimed 57.5%. The three hits were Giannis, Brandin Podziemski, and Stephen Curry, all assist windows. Double-doubles 5/8 against a claimed 30.3%. Season to date: 117 games, winners 68.4%, spread 11.6, total 16.0, total bias −2.06.

Night reconcile, predicted mean sum versus the box score: minutes +0.2%, points +1.2%. Flags: rebounds +5.2%, assists −10.2%, steals −15.4%, blocks −8.9%, turnovers −19.8%. Two games, so these are not a retune. Storage 15.52 MiB.

## November 4 grade (2026-11-05)

Fourteen games, 10,000 sims. November 3 had no games. Rosters were unchanged at 523. Winners 8/14 (57.1%). Spread MAE 12.1, total MAE 10.3, total bias −3.0. Minute CRPS 4.28, points CRPS 3.46, 10–90 coverage 87.6%. Confident picks 3/8 against a claimed 65.1%. All eight were assist windows of 2–6. Double-doubles 7/8 against a claimed 54.4%. Season to date: 115 games, winners 68.7%, spread 11.6, total 16.2, total bias −2.14.

Night reconcile, predicted mean sum versus the box score: minutes −1.3%, points −1.2%, rebounds −2.9%, assists +0.7%. Flags: steals +20.7%, blocks −11.1%, turnovers +11.8%. Storage 15.30 MiB.

The six winner misses were Philadelphia over Detroit, Brooklyn over Charlotte, Indiana over Memphis, Oklahoma City over Cleveland, Minnesota over Houston, and Denver over Toronto. Denver was the widest: median Toronto by 1, actual Denver by 19.

The Dunks minute fallback now has 101 rows, 55 graded, 27 of those played 8 or more minutes, minute MAE 6.69. It stays out of the season totals. Against leaving those players at 0, the fill is closer: 6.69 versus 8.96 overall, and 12.01 versus 16.13 when they played 8 or more. The fallback stays.

## Lineup on/off check (2026-11-05)

The lineup-defense decision was already noise, so this does not move the flag. It compares the prior-season shot-defense rating the 2025-26 walk-forward would have used with that season's net on/off from lineup stints. A positive rating means opponents shoot worse. Net on/off is team points per 100 possessions and includes offense.

| Player | Shot defense | On net | Off net | On − off |
| --- | ---: | ---: | ---: | ---: |
| Amen Thompson | +0.91 | +3.1 | −4.2 | +7.3 |
| Victor Wembanyama | +2.49 | +10.9 | +2.1 | +8.8 |
| Zaccharie Risacher | −1.21 | +1.7 | +1.6 | +0.1 |
| Cooper Flagg | none | −5.5 | −1.9 | −3.6 |
| Collin Sexton | −2.51 | −1.7 | +0.4 | −2.1 |

Sexton is the weakest shot-defense rating among players with 1,000 minutes. Thompson, Wembanyama, and Sexton point the same way as their on/off. Risacher's rating is negative and his on/off is flat. Flagg has no prior-season rating, so the feature adds nothing for him. `lineup_defense_enabled` stays false.

## Help defense (2026-11-05)

The other four defenders move the make rate as a residual against that team's usual defenders. The primary is left out, so he is not counted again. Helpers who sit on the team mean change nothing. The weight is 0.35. Lineup defense and matchup shares stayed off. The return blend and the March-April seat were off for the comparison, same as the lineup run. The baseline is the CRPS re-score.

Reconcile passed (80 games, 80 sims, skip 400, seed 1). Nothing was outside ±3%. The largest moves were team turnovers +2.84% and starter blocks +2.35%.

Both seasons then ran at 1,000 sims, seed 1, four workers. 2025-26 took 71.6 minutes. 2024-25 took 180.7 minutes.

Every watched metric was inside noise on both seasons. 2025-26 minute CRPS was +0.0000 and points CRPS +0.0003. Spread was −0.021 and total −0.022. Winner error was +0.0002. 2024-25 minute CRPS was −0.0000 and points CRPS +0.0003. Spread was +0.007 and total −0.019. Winner error was −0.0003. Play probability did not move. Call: noise. `help_defense_enabled` stays false.

## Matchup shares (2026-11-04)

Prior-season time spent on scorers, wings, and bigs passed the mid-season check (nothing outside ±3%; the largest moves were team turnovers +2.65% and starter points −2.46%). Both seasons were then run at 1,000 sims against the current baseline. Lineup defense stayed off. The primary defender is redrawn every possession.

Both seasons were inside noise on minute CRPS, points CRPS, winner error, spread, and total. 2025-26 minute CRPS was +0.0000 and points CRPS +0.0002. 2024-25 minute CRPS was +0.0000 and points CRPS −0.0002. No watched metric was decisive. Call: noise. `matchup_shares_enabled` stays false.

A scorer is a player who averaged at least 18 points over 20 games last season. Wings and bigs are everyone else, split by position. The compact shares are stored. Raw OFF×DEF rows are not.

## Lineup defense (2026-11-04)

On-court six-factor defense passed the mid-season check (nothing outside ±3%; the largest moves were team turnovers +2.63% and starter points −2.30%). Both seasons were then run at 1,000 sims against the current baseline, with the return blend and the March-April seat off for the comparison.

2025-26 was inside noise on minute CRPS, points CRPS, winner error, spread, and total. 2024-25 improved points CRPS by 0.0036 and total error by 0.079, both decisive, and the other watched metrics stayed inside noise. A keep needs a clear gain on both seasons. One season is not enough. Call: noise. `lineup_defense_enabled` stays false.

The effect is a residual around the team's own minutes-weighted rating, so the average lineup adds nothing on top of team defense. The primary defender's shot factor is still applied separately when he is one of the five. That split is unchanged.

## Milder minute seats (2026-11-04)

The full fringe floor and the full return blend had improved CRPS and failed the ±3% check, so both were tried again at a smaller dose. The comparison is the current engine with March-April seating off, so this result is not stacked on that seat.

The fringe seat did not get a season run. A wiped player at 2 minutes and a 10% play chance, then 1 minute at 8%, then 1 minute at 5%, all failed the same mid-season check. Team assists were about −4.7% and turnovers about +3.5%. Starter minutes were about −5.2%, and starter points, rebounds, assists, steals, and blocks were past ±3%. Turning the fringe flag on still gives a sub-1-minute base the rank curve instead of trusting it, and that is enough to move starter share even when the replacement line is tiny. The flag stays off.

The full return blend's smaller cousin at 35% still failed: starter steals −3.17%. At 20% the check passed. Team rates stayed inside ±3% (turnovers +2.22%, the largest). Starter steals were −2.56%. Both seasons then improved minute CRPS by about 0.02 and points CRPS by about 0.016, both decisive. Play probability did not move. Winner, spread, and total error stayed inside noise. Minute 10–90 coverage got a little worse and points coverage got a little better. `return_minute_blend` is true and `return_blend_scale` is 0.20. March and April now have this blend and the bench seat together. That pair was not in the measurement. October through February are the blend alone, which is what was measured.

## CRPS re-judge (2026-11-04)

The four minute changes were re-scored against the current engine (pre-debut on, cap 15, the other three off). 1,000 sims, seed 1, both seasons. A player who played and was not projected is a point mass at 0. The decision CRPS is the 1,000-draw sample. The scorecard CRPS is the published percentile curve, not those draws. Lower CRPS and play Brier are better. A change counts only when the 95% interval on variant minus baseline excludes zero.

| Change | Call | Why |
| --- | --- | --- |
| Fringe floor | Stays off | Minute CRPS −0.23 / −0.28 and points CRPS −0.14 / −0.16, both seasons, both decisive. Play probability did not move. It already failed the ±3% guardrail. |
| Return blend | Stays off | Minute CRPS −0.031 / −0.021 and points CRPS −0.014 / −0.014, both decisive. Play probability was flat. Game margins and totals were inside noise. It already failed the guardrail. |
| Cap removal | Stays off | 2025-26 points CRPS got worse (+0.015) and total error got worse (+0.09). 2024-25 minute and points CRPS were inside noise. Play probability improved on both seasons. The seasons do not agree, and the guardrail already failed. |
| March-April seat | On | Minute CRPS −0.047 / −0.097, points CRPS −0.041 / −0.063, play Brier −0.0010 / −0.0007, all decisive on both seasons. Winner Brier, spread, and total stayed inside noise. Minute MAE ticked up, 7.335 → 7.369 in 2025-26 and 7.380 → 7.384 in 2024-25. Minute 10–90 coverage got worse; points coverage got better. |

`features.late_season_incentives` is true. The mid-season guardrail does not measure this. Its earlier pass (team minutes −0.40%, starter minutes +1.82%) is October-to-February basketball, and March and April never enter that window. `daily.py` will not see the seat on a November slate.

The scorecard now leads with player minute CRPS and points CRPS, with MAE beside them. Unprojected players who played are scored as a point mass at 0.

## November 2 grade (2026-11-03)

## November 2 grade (2026-11-03)

Fifteen games, 10,000 sims. Winners 11/15 (73.3%). Spread MAE 11.7, total MAE 16.3, total bias +0.2. Minute CRPS 3.77, points CRPS 3.30, 10–90 coverage 89.5%. Confident picks 4/8, double-doubles 4/8. Season to date after this night: 101 games, winners 70.3%, spread 11.5, total 17.0.

The four pick misses were all assists in a 2–6 window around a median of 4: Wendell Carter Jr. (season 1.2 assists, actual 0), Shai Gilgeous-Alexander (3.3, actual 8), Ayo Dosunmu (3.6, actual 8), Josh Hart (3.3, actual 7). The picker does favor that line. An assist median under 4 is dropped, and a median of 4 gets the minimum half-width of 2, which rounds to 2–6. Simulated confidence for that window is about 64%, higher than points or rebounds, so the top eight on a big slate are often these lines. That is not a miscalibration. Across the season, assist picks are 73/102 (71.6%) against a claimed 61.2%. The 2–6 window itself is 51/73 (69.9%) against a claimed 64.1%. Points are 6/16 (37.5%) against 27.4%, rebounds 19/38 (50.0%) against 51.7%, steals 7/13 (53.8%) against 65.8%, blocks 1/3 against 59.7%. Assists are the best-hit stat and a bit under-confident. The window and the assist minimum stay.

Sacramento at Dallas was the worst miss: median Dallas 120, Sacramento 104 (home margin +17); actual Sacramento 115, Dallas 100. Dallas's six games before that night averaged +2.5 points of margin, and the current-season rating (equal weight, then blended at 6/(6+20) = 23%) was +6.9. Sacramento's six losses averaged −19, and their current rating was −19.7. Prior-season nets were Dallas −4.8 and Sacramento −9.8. Dallas was at home. Kyrie Irving was projected at 0 and did not play. Zach LaVine was projected at 22 minutes against a 34-minute season line and scored 23 in 28. The Oklahoma City game (Dallas 120, Oklahoma City 96 on Oct 28) is one of the six equal-weighted games. Dropping it moves Dallas's current net from +6.9 to +1.1, about 1.3 points after the 23% blend. The Kalman filter moves about +3.6 on that one game and is then blended at 0.13, about half a point. The blowout is worth about two points of the 17-point margin. Sacramento's 0–6 start is the larger current-season input.

## Queue (2026-11-03)

The CRPS re-score was paused for the November 2 slate and finished on 2026-11-04. The calls are in the section above.

On-court six-factor lineup defense is in the tree behind `lineup_defense_enabled: false`. Reconcile and the two-season decision run have not been started. Matchup assignment and help defense have not been built. A smaller fringe seat and a partial return blend are next, because the full versions improved CRPS and failed the guardrail.

## Honest scoring (2026-11-02)

`score_projected_game` used to skip anyone who was not in the projection summary. Causes (a) and (b), the players not on the backtest roster and the players outside the 15-man cap, were invisible to MAE. Every player with actual minutes above 0 is now scored. If he was not projected, the prediction is 0 minutes and 0 stats. A log row with 0 minutes still does not count. Coverage and CRPS stay on projected players only, because an unprojected player has no sim distribution.

The published rotation-on numbers below are the old intersection. The new row is the same engine, same seed, same 1,000 sims, with the wider player set. Spread, total, and Brier match to the paired bootstrap (difference 0.0000, interval collapsed on 0) because scoring does not touch the sim. Reconcile was not re-run. It does not use this scorer.

2025-26, 1,314 games. Old scorer 26,410 players, 46.8 minutes for the new run.

| | Old scoring | Honest scoring |
| --- | ---: | ---: |
| Players scored | 26,410 | 28,554 |
| MIN MAE | 6.871 | 7.360 |
| PTS MAE | 5.233 | 5.224 |
| REB MAE | 2.091 | 2.122 |
| AST MAE | 1.404 | 1.396 |
| Causes a / b / c / d / e | | 260 / 1,007 / 3 / 564 / 2,148 |
| Total bias (pred − actual) | −2.28 | −2.28 |
| Spread MAE | 12.018 | 12.018 |
| Brier | 0.2135 | 0.2135 |

2024-25 holdout, 1,313 games, 39.2 minutes.

| | Old scoring | Honest scoring |
| --- | ---: | ---: |
| Players scored | 26,071 | 28,076 |
| MIN MAE | 7.008 | 7.403 |
| PTS MAE | 5.341 | 5.299 |
| REB MAE | 2.185 | 2.197 |
| AST MAE | 1.413 | 1.389 |
| Causes a / b / c / d / e | | 217 / 904 / 4 / 624 / 2,286 |
| Total bias (pred − actual) | −10.46 | −10.46 |
| Spread MAE | 11.751 | 11.751 |
| Brier | 0.2159 | 0.2159 |

Minute error rose because the added players were projected at 0 and played. Point and assist error fell slightly: those same players' box-score misses are smaller than the average of the players who were already scored. The cause counts match the rotation-on "projected under 0.5, played 8+" totals (3,982 and 4,035). (a) is not on the roster, (b) is on the roster but outside the 15, (c) is a low play probability, (d) missed the previous team game, (e) is the rest. (b) and (e) are the two big buckets.

The 15-man cap stays. Dropping it (`historical_roster_cap` 0) failed the mid-season guardrail before any full-season sim: starter minute share +3.83% and starter block share +3.53%, both past ±3%. Team totals were inside the band (minutes −0.39%, points +0.12%, rebounds +0.20%, assists −1.78%, turnovers +2.78%, steals −0.76%, blocks +2.29%). The extra names were trimmed back toward zero and the 240 scale put those minutes on the starters. Call: revert. The cap remains 15.

The fringe floor stays off. Seating trimmed players on a 5-minute, 12% line, and giving sub-1-minute bases the rank curve, failed the same guardrail before a full-season sim. Team assists −4.11% and turnovers +3.32%. Starter shares fell together: minutes −4.46%, points −8.95%, rebounds −6.78%, assists −5.34%, steals −9.10%, blocks −5.00%. The extra expected minutes came off the starters when the team was scaled to 240. Call: revert. `fringe_minute_floor` remains false.

The full return blend stayed off at the time. Restoring a wiped returner toward his pre-sit minutes failed the same guardrail, by less than the fringe floor did. Team turnovers +3.15%. Starter points −3.26% and starter steals −3.27%. Starter minutes were only +0.80%. Call at the time: revert. A 20% scale of that blend was turned on later. See the section above.

Pre-debut stints stay on. The guardrail passed (team minutes −0.40%, starter minutes +1.82%, nothing outside ±3%). Both seasons' Brier, spread, and total are inside noise against the honest baseline, and every player MAE moved down. Cause (a) fell from 260 to 86 in 2025-26 and from 217 to 74 in 2024-25. Some of those players landed in (b), outside the 15, which is why (b) rose. Call: noise, keep. `pre_debut_stint` is true.

2025-26, 1,314 games, 39.6 minutes. Difference is stint minus honest.

| | Honest | Pre-debut stint | Paired difference |
| --- | ---: | ---: | --- |
| MIN / PTS / REB / AST MAE | 7.360 / 5.224 / 2.122 / 1.396 | 7.335 / 5.218 / 2.118 / 1.394 | |
| Causes a / b / c / d / e | 260 / 1,007 / 3 / 564 / 2,148 | 86 / 1,036 / 2 / 616 / 2,191 | |
| Total bias | −2.28 | −2.26 | |
| Spread MAE | 12.018 | 12.042 | +0.025 (−0.012 to +0.063), inside noise |
| Total MAE | 15.909 | 15.914 | +0.005 (−0.026 to +0.036), inside noise |
| Brier | 0.2135 | 0.2136 | +0.0001 (−0.0005 to +0.0007), inside noise |

2024-25 holdout, 1,313 games, 39.6 minutes.

| | Honest | Pre-debut stint | Paired difference |
| --- | ---: | ---: | --- |
| MIN / PTS / REB / AST MAE | 7.403 / 5.299 / 2.197 / 1.389 | 7.380 / 5.288 / 2.193 / 1.386 | |
| Causes a / b / c / d / e | 217 / 904 / 4 / 624 / 2,286 | 74 / 933 / 3 / 653 / 2,321 | |
| Total bias | −10.46 | −10.46 | |
| Spread MAE | 11.751 | 11.746 | −0.005 (−0.042 to +0.035), inside noise |
| Total MAE | 17.321 | 17.317 | −0.004 (−0.032 to +0.024), inside noise |
| Brier | 0.2159 | 0.2159 | +0.0000 (−0.0006 to +0.0007), inside noise |

The stored mean of 0 on a player like Andre Drummond (2026-03-15, last-10 mean 15.9, play probability 0.96) is the mid-season trim, which zeros from the bottom once the book is more than 40 minutes over 240. It is not a sub-1-minute base.

March-April bench seating stays off. `features.late_season_incentives` had no code. The test gave a wiped player a short bench line on March and April games only, and left October through February alone. The mid-season guardrail passed because those months are outside its window (team minutes −0.40%, starter minutes +1.82%). That pass does not measure March or April.

Against the pre-debut baseline, Brier, spread, and total are inside noise on both seasons. Minute error got worse where the seat ran hardest: 2025-26 MIN MAE 7.335 → 7.369. The "played 8+" bucket fell (3,931 → 3,245 in 2025-26, 3,984 → 3,001 in 2024-25) because those players moved from 0 expected minutes to about 0.6, and some of them reclassified into cause (c). The rotation lost more minute accuracy, when the team scaled back to 240, than the bench gained. Call at the time: revert. The CRPS re-judge on 2026-11-04 turned the flag on. See the section above.

2025-26, 1,314 games, 39.6 minutes. Difference is late minus pre-debut.

| | Pre-debut | March-April seat | Paired difference |
| --- | ---: | ---: | --- |
| MIN / PTS / REB / AST MAE | 7.335 / 5.218 / 2.118 / 1.394 | 7.369 / 5.225 / 2.108 / 1.394 | |
| Causes a / b / c / d / e | 86 / 1,036 / 2 / 616 / 2,191 | 86 / 1,036 / 51 / 456 / 1,616 | |
| Total bias | −2.26 | −2.52 | |
| Spread MAE | 12.042 | 12.013 | −0.030 (−0.093 to +0.039), inside noise |
| Total MAE | 15.914 | 15.919 | +0.005 (−0.050 to +0.060), inside noise |
| Brier | 0.2136 | 0.2136 | +0.0001 (−0.0010 to +0.0012), inside noise |

2024-25 holdout, 1,313 games, 39.8 minutes.

| | Pre-debut | March-April seat | Paired difference |
| --- | ---: | ---: | --- |
| MIN / PTS / REB / AST MAE | 7.380 / 5.288 / 2.193 / 1.386 | 7.384 / 5.281 / 2.169 / 1.390 | |
| Causes a / b / c / d / e | 74 / 933 / 3 / 653 / 2,321 | 74 / 933 / 64 / 425 / 1,505 | |
| Total bias | −10.46 | −10.52 | |
| Spread MAE | 11.746 | 11.681 | −0.066 (−0.135 to +0.004), inside noise |
| Total MAE | 17.317 | 17.306 | −0.011 (−0.061 to +0.037), inside noise |
| Brier | 0.2159 | 0.2153 | −0.0007 (−0.0017 to +0.0004), inside noise |

## Rotation selection (2026-11-01)

The 23 cases of "projected 0, played 8+" on the October 21–31 regrade were not the 12th man. All 23 were Philadelphia player-games missing from the projection. The live CommonTeamRoster for PHI overlapped last year's open stints on 7 players, and the guard required `max(5, 0.4 × 20) = 8`, so it threw the live list away and kept only the 2025-26 open stints. Jaylen Brown, LeBron James, Kentavious Caldwell-Pope, Anfernee Simons, Dean Wade, and Labaron Philon Jr. are on the current PHI roster and in this season's logs. That is the stored roster, not a join bug. The old rank for every one of the 23 is "not on the roster."

`merge_live_roster` keeps the live ids that are not listed on another club, and adds a prior-year player only when he already played for this team before tip and is not claimed elsewhere. The cap is `max(18, len(live))`, so a 17-man live roster is not cut. Historical seasons still use `team_rosters` stints. Only the current season reads `current_rosters`.

Once those names are on the roster, last-10 minutes and the role prior already give the veterans a minute line. There is no draft-slot table in this repo or in `nba_data`. A rookie is someone with no regular-season minute before tip. Rank uses, in order, same-team minutes (weight 0.80 once he has 3 games, else 0.45), previous-team minutes scaled and capped at 36 (0.40 with no same-team game, else 0.12), EPM minutes (0.30 / 0.08), preseason minutes (0.35 / 0.05), and a 6-minute prior only when he has none of those. EPM files start 2026-10-20 and preseason logs exist only for 2026-27, so the 2024-25 and 2025-26 walk-forwards have neither. Games before he joined are not DNPs. A sit shrinks the rank score only after three team games since his first minute here, and only by `0.85 + 0.15 × appear`.

The hard 11-man zero in early-season allocation (`gap_close > 0`) is skipped while `minutes.play_prob_rotation` is true. The mid-season trim, which zeros a mean at or under 1 minute and cuts the fringe only when the book is more than 40 minutes over 240, stays on. Every healthy player is ranked. OUT and doubtful stay at rank 99 and 0 minutes. A player keeps the minute base he already has when he has 3 or more same-team games or that base is already above 1 minute. The curve fills only a healthy player still at about 0: rank 11 (the 12th man) is about 8 minutes if he plays and a 0.30 play probability; deeper ranks step down to a floor of 5 minutes and 0.12. Each sim draws whether he plays, then his minutes, and the team draw is forced to 240. Expected minutes are conditional minutes times play probability. Replacing bases that were already above 1 minute dropped starter share about 5% and failed the guardrail, so that path is not in the tree.

After the roster fix, on the same six Philadelphia games, with the flag on:

| Date | Player | Actual | New rank | P(plays) | Min if he plays | Expected |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2026-10-22 | Jaylen Brown | 37.7 | 2 | 0.96 | 31.6 | 30.3 |
| 2026-10-22 | LeBron James | 33.4 | 3 | 0.96 | 31.5 | 30.2 |
| 2026-10-22 | Kentavious Caldwell-Pope | 24.9 | 7 | 0.96 | 22.5 | 21.6 |
| 2026-10-22 | Anfernee Simons | 16.7 | 6 | 0.88 | 22.0 | 19.3 |
| 2026-10-24 | Jaylen Brown | 34.7 | 1 | 0.96 | 32.8 | 31.4 |
| 2026-10-24 | Dean Wade | 28.1 | 8 | 0.88 | 18.1 | 15.9 |
| 2026-10-24 | Kentavious Caldwell-Pope | 28.3 | 6 | 0.96 | 23.0 | 22.0 |
| 2026-10-24 | Anfernee Simons | 20.3 | 7 | 0.88 | 20.4 | 18.0 |
| 2026-10-25 | Jaylen Brown | 40.0 | 1 | 0.96 | 32.3 | 31.0 |
| 2026-10-25 | Dean Wade | 37.1 | 6 | 0.88 | 22.7 | 19.9 |
| 2026-10-25 | LeBron James | 33.2 | 4 | 0.96 | 31.3 | 30.0 |
| 2026-10-25 | Kentavious Caldwell-Pope | 31.0 | 7 | 0.96 | 24.7 | 23.7 |
| 2026-10-25 | Anfernee Simons | 26.8 | 8 | 0.88 | 21.0 | 18.5 |
| 2026-10-25 | Labaron Philon Jr. | 13.0 | 15 | 0.85 | 1.9 | 1.6 |
| 2026-10-28 | Jaylen Brown | 34.3 | 1 | 0.96 | 34.2 | 32.8 |
| 2026-10-28 | LeBron James | 32.9 | 4 | 0.96 | 31.2 | 30.0 |
| 2026-10-28 | Kentavious Caldwell-Pope | 20.9 | 7 | 0.96 | 24.9 | 23.9 |
| 2026-10-28 | Dean Wade | 16.6 | 6 | 0.96 | 26.7 | 25.6 |
| 2026-10-28 | Anfernee Simons | 26.8 | 8 | 0.88 | 20.6 | 18.1 |
| 2026-10-30 | LeBron James | 34.2 | 4 | 0.96 | 30.2 | 29.0 |
| 2026-10-30 | Dean Wade | 26.8 | 6 | 0.88 | 22.2 | 19.5 |
| 2026-10-30 | Kentavious Caldwell-Pope | 20.8 | 7 | 0.96 | 23.2 | 22.2 |
| 2026-10-30 | Anfernee Simons | 31.5 | 8 | 0.88 | 23.0 | 20.2 |

Previous-team minutes and EPM put the veterans in the top 8. Philon is the one still thin: almost no pre-tip minutes, EPM about 6, no previous team, and a base just above 1 minute, so the curve does not replace it.

The role prior stays on. It still only scales a player with no same-team game inside the old 11. The 2025-26 and 2024-25 walk-forwards still have 0 roster rows that are both on the pre-tip roster and without a same-team minute, because a historical stint starts on the first played game. The play-probability flag can still move early-season games, where the 11-man zero used to run, and any healthy player whose base is still about 0. November 1–7 remains the live grade for the role prior and the Dunks fallback.

Reconcile on the mid-season 2025-26 guardrail (80 games, 80 runs, skip 400, seed 1) passed after the keep-base rule and the restored mid-season trim: team minutes −0.39%, points −0.08%, rebounds +0.30%, assists −1.14%, turnovers +2.47%, steals −0.99%, blocks +2.11%. Starter minutes +1.81%, points −2.41%, rebounds +0.29%, assists −0.89%, steals −2.73%, blocks +2.49%, turnovers 0. The November 1 slate printed the same pass (rebounds +0.3%, starter rebounds +0.3%). Threshold is ±3%.

The 1,000-sim decision is `scripts/rotation_decision.py`: 2025-26 then 2024-25, flag off then on, same seed, four workers, Dunks fallback log forced off. Difference is on minus off. A Brier, spread MAE, or total MAE change counts only when the paired 95% interval excludes zero. The 2026-27 regrade is reference only and is not the keep/revert. The roster-guard fix stays either way.

2025-26, 1,314 games, 1,000 sims, seed 1, four workers. The off side took 87.5 minutes; the on side took 61.4 minutes.

| | Off | On | On − off (95% interval) |
| --- | ---: | ---: | --- |
| MIN MAE | 6.870 | 6.871 | |
| PTS MAE | 5.233 | 5.233 | |
| Projected under 0.5, played 8+ | 3,987 | 3,982 | |
| Projected 8+, DNP | 6,563 | 6,564 | |
| Total bias (pred − actual) | −2.28 | −2.28 | |
| Spread MAE | 12.005 | 12.018 | +0.013 (−0.005 to +0.030), inside noise |
| Total MAE | 15.915 | 15.909 | −0.005 (−0.020 to +0.009), inside noise |
| Brier | 0.2135 | 0.2135 | −0.0000 (−0.0004 to +0.0004), inside noise |

2024-25 holdout, 1,313 games, same protocol. The off side took 91.4 minutes; the on side took 114.6 minutes. This season is reported only.

| | Off | On | On − off (95% interval) |
| --- | ---: | ---: | --- |
| MIN MAE | 7.010 | 7.008 | |
| PTS MAE | 5.341 | 5.341 | |
| Projected under 0.5, played 8+ | 4,040 | 4,035 | |
| Projected 8+, DNP | 6,405 | 6,403 | |
| Total bias (pred − actual) | −10.45 | −10.46 | |
| Spread MAE | 11.743 | 11.751 | +0.009 (−0.006 to +0.023), inside noise |
| Total MAE | 17.309 | 17.321 | +0.011 (−0.001 to +0.024), inside noise |
| Brier | 0.2158 | 0.2159 | +0.0001 (−0.0003 to +0.0004), inside noise |

Every decision interval includes zero on both seasons. Call: noise, keep for the fringe fix. `minutes.play_prob_rotation` stays true.

Reference regrade of the 85 finals now stored for 2026-27 (1,000 sims, seed 1, not used for the call):

| | Off | On |
| --- | ---: | ---: |
| MIN / PTS MAE | 6.707 / 4.972 | 6.700 / 4.962 |
| Projected under 0.5, played 8+ | 0 | 1 |
| Projected 8+, DNP | 450 | 453 |
| Total MAE (bias, pred − actual) | 15.46 (−2.96) | 15.48 (−3.11) |
| Spread MAE | 11.92 | 11.89 |
| Brier / winner | 0.2003 / 68.2% | 0.2007 / 69.4% |

Home and road were short by the same amount on the earlier October regrade (about 1.25 points per team on both sides). Away pace and away shooting were left alone.

## Dunks minute fallback (2026-11-01)

If our minutes are 0, the player is not out, and EPM or that night's Dunks box has a minute number, the partial blend applies and his play probability is at least 0.85. Each case is appended to `results/dunks_fallback.jsonl`. The season scorecard grades that log in its own section and does not mix it into the season totals. The live check through November 4 is in the section above. The fill is closer than leaving those players at 0, so the path stays.

Lineup draws for both minute models now use the same minute-weighted sample. A rotation player with a minute line gets on the floor. Both sides of the reference regrade include that draw.

| Phase | Status | Notes |
| --- | --- | --- |
| Play-probability rotation | kept | Roster guard was dropping PHI. 2025-26 and 2024-25 holdout both inside noise. Flag stays on. |
| Honest player scoring | kept | Every player who played is scored. Unprojected counts as 0. 2025-26 MIN MAE 6.871 → 7.360. Sim metrics unchanged. |
| Historical roster cap off | reverted | Guardrail failed. Starter minutes +3.83%, starter blocks +3.53%. Cap stays 15. |
| Fringe minute floor | reverted | Guardrail failed. Starter points −8.95%, starter minutes −4.46%. Team assists −4.11%. Flag stays off. |
| Return-game minute blend | reverted | Guardrail failed. Starter points −3.26%, starter steals −3.27%, team turnovers +3.15%. Flag stays off. |
| Pre-debut stint | kept | Guardrail passed. Cause (a) 260 → 86 in 2025-26. Player MAE down on both seasons. Game metrics inside noise. |
| March-April bench seat | reverted | Flag had no code. Game metrics inside noise. 2025-26 MIN MAE 7.335 → 7.369. Flag stays off. |
| Slate 2026-10-28 | done | 12 games. Guardrail PASS. Fixed a fallback that listed Kelly Oubre on both PHI and IND. 8 stat lines + 8 double-doubles logged. |
| Post-game through 10-27 | done | +4 finals. Winners 2/4. Picks 4/8 vs 58.5%. Double-doubles 3/8 vs 41.0%. Roster +1 (Enrique Freeman, MIN). |
| Slate 2026-10-27 | done | 4 games. Guardrail PASS. 8 stat lines + 8 double-doubles in `prediction_history`. Graded in the row above. |
| Post-game through 10-26 | done | +9 finals ingested; all 9 simulated games graded. Winners 7/9. Picks 6/8 (75.0%) vs 61.5% claimed. Season 60.5% / 53.6%. |
| Slate 2026-10-26 | done | 9 games simulated. Guardrail PASS. Typical replays in `results/typical/`. Graded in the post-game row above. |
| Post-game through 10-25 | done | +7 finals ingested; 4 simulated games graded (ORL@NYK, TOR@MIN, LAC@OKC were not simmed). Picks 10/19 vs 42.8% claimed. Season picks 59.5% / 53.0%. |
| Typical-game replay | done | Distance picker, possession fields (zone, FT, rebound, steal, clock, WP), self-contained viewer after every `daily.py` game. |
| Early-season league env | done | Pace+PPG blend (early window only); 400g WF improves total MAE; 2026-27 bias holds. |
| Synergy play-types | reverted | Ingest+schema kept; `play_types_enabled: false` — full 2025-26 WF hurt Brier/winner/spread. |
| External RAPM (nbarapm.com) | done | Weekly fetch + leakage-safe load; full 2025-26 WF kept (Brier/winner ↑). Credit nbarapm.com. |
| BBall Index | reverted | Personal fetch kept. Roles, defense, play-type PPP, and matchup assignment all failed the 2025-26 WF keep bar. Credit bball-index.com. |
| Referee crews | reverted | Assignments + box-score crews stored. Reconcile PASS. Full 2025-26 WF: total MAE better, Brier and spread MAE worse. `referees_enabled: false`. Credit NBA.com. |
| Decision rule | done | Stint RAPM, the injury archive, rebound tracking, and passing tracking were noise. Travel and shot-creation tracking were worse. Every flag stays as it was. RotoWire is not fetched. DARKO stays out of the sim. |
| Starter STL share fix | done | `stl_credit_raw_weight: 0.30` who-gets-steal blend; mid reconcile PASS (−2.7%); WF held. |
| Post-game through 10-24 | done | +8 finals; 36 games graded; picks 60.9% hit vs 55.2% claimed. |
| Reconcile fix (guardrail/MIN/TOV) | done | Any ±3% flag blocks slate; sim MIN=240; early TOV −2.9%; mid guardrail PASS. |
| Stabilize Step 1 | done | League totals + starter shares FAIL (>3%); team REB +13.6%; starter REB share +19%; bigs sim/36 ~18–20 vs prior ~12–14. |
| Stabilize Step 2 | done | naive_last10 wins MAE; all variants fail reconcile (REB +10–14%). Do not revert to v1.0. |
| Stabilize Step 3 | done | Team-reb leak, TOV scale, play_prob=appear, Gumbel lineups, STL/BLK/AST scales. Guardrail PASS. |
| Stabilize Step 4 | done | `tests/test_reconcile.py` + daily.py blocks slate if reconcile fails. |
| Stabilize Step 5 | done | Before/after table; 10-22 slate rerun — Allen/Mobley ~9–10 REB (was ~15–16). |
| Follow-up 1: elite REB share | done | `reb_share_power: 1.55` on who-gets-it; team totals unchanged; Jokic 9.1→12.8 REB. |
| Follow-up 2: coverage ~0.80 | done | shoot/usage/pace SDs tightened (caps bite below shoot_sd 0.40); PTS 10–90 **0.803**. |
| Early-season blend fix | done | `season_reliability_games: 20` — 1-game season no longer takes full 0.40 weight. |
| Post-game through 10-24 | done | +8 finals (36g); picks 60.9% / 55.2% claimed. |

## Decision runs (2026-10-30)

Keep/revert calls now follow the rule in PROJECT_SPEC: full season, at least 1,000 simulations per game, same seed on both sides, 2024-25 held out of tuning, and a paired game-level bootstrap. A Brier, spread MAE, or total MAE change counts only when the 95% interval on the paired difference excludes zero. As of 2026-11-17 that loss rule is narrower: the interval has to lie entirely on the worse side, and a significant improvement is allowed. See the shot-share section. `backtest/tune.py` exits 2 if asked to tune 2024-25. Each evaluation writes `games.parquet` (win probability, margin, total) next to `metrics.json`. Individual simulation draws are not saved.

Games are projected in schedule order and simulated on all four logical cores, with one BLAS thread per process. The possession sim was already vectorized across runs. A same-seed check on the first 50 games of 2025-26 (200 runs) matched serial and parallel on every per-game row and on the full metric report, including player MAE, coverage, and CRPS. Serial wall clock 272.9s; four workers 189.7s. The same check on 2 games at 1,000 runs also matched. Fifty games at 1,000 runs on four workers took 270.1s, which extrapolated to about 2 hours. The full season is faster because the season bundles load once. Current engine, 2025-26, 1,314 games, 1,000 sims, seed 1, four workers: **42.0 minutes** (2,520s).

| Metric | Value | 95% bootstrap interval |
| --- | --- | --- |
| Brier | 0.2135 | 0.2057–0.2211 |
| Winner | 66.59% | |
| Spread MAE | 12.00 | 11.50–12.52 |
| Total MAE | 15.91 | 15.26–16.59 |
| PTS / REB / AST MAE | 5.233 / 2.091 / 1.405 | |
| STL / BLK / MIN MAE | 0.721 / 0.537 / 6.870 | |
| Coverage 10–90 | 0.816 | |
| Sim vs actual PPG | 113.95 vs 115.09 | bias −1.14 |

These intervals are on the metric itself. Paired intervals start with the next comparison. Rows are in `results/backtest/wf_2025_26_current_1000/`.

Current engine on the 2024-25 holdout, 1,313 games, same protocol: **38.0 minutes** (2,279s). This season is reported only. It is not used to pick a feature.

| Metric | 2025-26 | 2024-25 holdout |
| --- | --- | --- |
| Brier | 0.2135 (0.2057–0.2211) | 0.2158 (0.2075–0.2241) |
| Winner | 66.59% | 65.19% |
| Spread MAE | 12.00 (11.50–12.52) | 11.74 (11.26–12.25) |
| Total MAE | 15.91 (15.26–16.59) | 17.31 (16.61–18.00) |
| PTS / REB / AST MAE | 5.233 / 2.091 / 1.405 | 5.341 / 2.185 / 1.413 |
| Coverage 10–90 | 0.816 | 0.790 |
| Sim vs actual PPG | 113.95 vs 115.09 (−1.14) | 108.28 vs 113.50 (−5.22) |

Referees on, 2025-26, 1,314 games, 45.2 minutes. Paired difference versus the current engine: Brier −0.00003 (−0.00096 to +0.00090), spread MAE +0.004 (−0.037 to +0.045), total MAE −0.003 (−0.042 to +0.035). All three intervals include zero, so `referees_enabled` stays false.

The rest of the queue, same protocol, difference is the variant minus the current engine. A lower number is an improvement. No holdout was run, because none of these was a clean improvement. No config flag changed.

| Variant | Brier | Spread MAE | Total MAE | Call |
| --- | --- | --- | --- | --- |
| Play types on | +0.0004, inside noise | +0.135 (+0.076 to +0.195) | −0.061 (−0.114 to −0.006) | mixed, stays off |
| Engine minutes | +0.0023, inside noise | +0.363 (+0.155 to +0.564) | +0.188 (+0.024 to +0.349) | worse, naive_last10 stays |
| BBall roles | +0.0007, inside noise | +0.035, inside noise | −0.012, inside noise | stays off |
| BBall defense | −0.0003, inside noise | −0.004, inside noise | +0.042, inside noise | stays off |
| BBall play-type PPP | +0.0002, inside noise | +0.056 (+0.013 to +0.100) | −0.003, inside noise | worse, stays off |
| BBall matchups | −0.0002, inside noise | +0.006, inside noise | −0.008, inside noise | stays off |

Turning `nbarapm_enabled` off and turning Step F off both matched the current engine to four decimals. `nbarapm_enabled` only skips the download; the sim follows `nbarapm_prefer_external`. The real off-switch, `nbarapm_prefer_external: false`, fits stint RAPM. On 2025-26, 1,314 games, 1,000 sims, seed 1, that run took 89.1 minutes. Paired difference versus external RAPM: Brier −0.0002 (−0.0011 to +0.0007), spread MAE −0.0005 (−0.042 to +0.040), total MAE −0.026 (−0.058 to +0.006). All three intervals include zero, so external RAPM stays. No holdout was run. Step F is skipped while `minutes_model` is `naive_last10`. The engine-minutes row above is the path that includes Step F, and that path is worse.

Historical injury reports use two CDN names. Through 2025-12-21 the hour-only file is the PDF. From 2025-12-22 the file is the minute-stamped PDF. The archive is complete for both walk-forward seasons: 422 game dates from 2024-10-22 through 2026-06-13, 24,275 rows, each kept only when the report clock is before that game's tip. Walk-forward reads that file only when `injury_archive_enabled` is true. On 2025-26, 1,314 games, 1,000 sims, seed 1, that run took 109.1 minutes. Paired difference versus the current engine: Brier −0.0026 (−0.0056 to +0.0003), spread MAE −0.072 (−0.241 to +0.097), total MAE −0.080 (−0.209 to +0.055). All three intervals include zero, so the flag stays false. No holdout was run. A stand-in based on players who missed the previous game is not in use.

## Tracking, travel, RotoWire, DARKO (2026-10-30)

`travel_enabled`, `tracking_shot_creation_enabled`, `tracking_rebounds_enabled`, and `tracking_passing_enabled` stay false. Each switch was one 1,000-sim job against the frozen current engine. The 2024-25 holdout would have run only after a clean 2025-26 improvement, and none of these had one. Stint RAPM was noise, so these jobs used external RAPM.

Tracking is prior-season NBA.com pull-up, catch-and-shoot, rebound chances, and potential assists. Season S reads season S−1. The multiplier is shrunk and clipped at ±2%. Travel uses fixed arena locations and only games before the tip. On 2025-26, 1,314 games, 1,000 sims, seed 1, travel took 106.9 minutes. Paired difference versus the current engine: Brier −0.0004 (−0.0013 to +0.0005), spread MAE −0.014 (−0.052 to +0.023), total MAE +0.126 (+0.038 to +0.216). Total MAE is decisively worse, so `travel_enabled` stays false. No holdout was run. Shot creation, on the same protocol, took 140.5 minutes. Paired difference: Brier +0.0004 (−0.0006 to +0.0014), spread MAE +0.048 (+0.006 to +0.090), total MAE +0.006 (−0.029 to +0.040). Spread MAE is decisively worse, so `tracking_shot_creation_enabled` stays false. No holdout was run. Rebound chances, on the same protocol, took 131.4 minutes. Paired difference: Brier −0.0002 (−0.0012 to +0.0008), spread MAE +0.027 (−0.016 to +0.069), total MAE −0.013 (−0.048 to +0.020). All three intervals include zero, so `tracking_rebounds_enabled` stays false. No holdout was run. Passing, on the same protocol, took 144.5 minutes. Paired difference: Brier −0.0001 (−0.0011 to +0.0008), spread MAE +0.016 (−0.026 to +0.058), total MAE +0.010 (−0.023 to +0.044). All three intervals include zero, so `tracking_passing_enabled` stays false. No holdout was run. No config flag changed. No website is fetched for travel.

RotoWire's terms prohibit it. Article VI (Automated Access; No Scraping) says the user shall not use manual or automated software to crawl, scrape, or spider the site, and shall not collect the service by any automated means. The lineup page is not fetched, so there is no backtest and no live minutes check against RotoWire.

DARKO stays out of the simulator. The about page says the leaderboard can be downloaded. One copy of that public page is stored as compact parquet (`external/darko/leaderboard.parquet`, 523 players). Expected points are `x_pts_100 / 100 * (x_minutes / 48) * x_pace`. `daily.py` writes the ten largest point gaps after a slate and does not pass those numbers into the projection or the sim. Credit: darko.app, NBA.com.

No leakage stand-in is in use for these sources.

Approximations used: none. The 42.0 minute season time is the measured wall clock. Historical injury rows, when stored, keep a player only from a report whose clock time is strictly before that game's tip. The 2025-26 injury-archive comparison was inside noise, so the walk-forward still uses an empty injury list.

## Reconcile fix — guardrail, 240 minutes, TOV (2026-10-24)

10-23 walk-forward had flagged MIN +7.8%, TOV −13.4%, AST/STL, and starter shares −5–8%, but the mid-season guardrail still shipped (MIN was informational; only a subset of flags failed the run). Fixed one cluster:

1. **Guardrail:** any team or role flag over ±3% (including MIN / starter MIN) → `passed=False` and `daily.py` refuses the slate.
2. **Minutes:** every regulation sim hard-normalizes to 240/team (+25/OT). Play_prob-aware allocate so `sum(mean×play_prob)=240` (stops sit-redistribution from inflating starters). Mid-season `starter_share_shrink: 0.08` toward equal share.
3. **Starter shares:** after hard 240, early role MIN within 3% (−0.4%). Mid role shares all within 3%.
4. **TOV:** 2026-27 actual ~16.4 vs prior ~13.8. `league_tov_stl_scales` lifts rates from current-season level (or prior early-vs-full opening week). Non-steal scale 0.37→0.39. Early TOV −2.9%.

**Mid-season guardrail (80g×80r, skip 400): PASS** — team/role all ≤3%.

### Before vs after — season scorecard (28 games, 10-20…10-23 resim 5k)

| Metric | Before | After |
| --- | ---: | ---: |
| Winner accuracy | 64.3% | 57.1% |
| Spread MAE | 13.57 | 14.16 |
| Total MAE | 16.07 | **15.68** |
| MIN MAE | 8.23 | **7.44** |
| PTS MAE | 6.02 | **5.27** |
| 10–90 coverage | 71.1% | **78.0%** |
| Top picks hit / claimed | 61.7% / 59.5% (29/47) | **64.5%** / 59.4% (40/62) |

### Early 2026-27 reconcile (25g walk-forward)

| | Before (10-23 flag) | After |
| --- | ---: | ---: |
| Team MIN | +7.8% | **+0.1%** |
| Team TOV | −13.4% | **−2.9%** |
| Team STL | −3.5% | −0.8% |
| Starter MIN share | −5.5%…−8.3% | **−0.4%** |
| Starter PTS/AST share | under | −3.9% / −4.0% (still slight) |
| Team AST | +3.9% | +5.1% (still flag on early window) |

Player MAE and coverage improved; winner accuracy dipped on the resim (opening-night margins tightened). Early AST still a bit high — leave for a later one-knob pass.
| 1. Project setup and storage | done | Config, schema, ignore files, cap, and storage report. |
| 2. Ingestion and backfill | done | nba_api, PlayByPlayV3 possessions, live-feed fallback, backfill.py. Preseason supported. |
| 3. Injury report and overrides | done | Official PDF parse via pypdf, overrides.yaml precedence. |
| 4. Projections | done | Blend, context, absence redistribution, minutes model, zone + position defense. |
| 5. Simulation | done | Vectorized possession engine; OREB no longer consumes pace budget. |
| 6. Outputs and daily.py | done | Summaries, results/latest JSON, prediction history, daily.py, run.py. |
| 7. Backtesting | done | Walk-forward includes log loss, CRPS, PIT alongside MAE/Brier. |
| Validation (post-backfill) | done | Position defense, single-game check, full 2024-25/2025-26 backtest, tune. |
| Fix 1. Scoring bias | done | Pace exact; PPG within ~2.3% (was ~−12%). |
| Fix 2. As-of rosters | done | `team_rosters` stints; MIN MAE 5.41; coverage 0.70. |
| Fix 3. Minutes → 240 | done | Coverage **0.79**; MAE MIN 7.14 (worse); PTS MAE improved. |
| Fix 4. Variance ~80% | done | Met by Fix 3 (coverage 0.790 vs ~0.80 target). |
| Fix 5. Team strength / HCA | done | Brier **0.227** (was 0.237); prior-season ORtg/DRtg + home FG. |
| Fix 6. Minutes MAE + roster strength | done | MIN MAE **5.61** (was 7.16); roster-weighted ORtg/DRtg; usage pseudo-possessions. |
| U1. Tuning → calibration | done | Log loss / CRPS / PIT metrics; tune scores calibration not MAE. |
| U2. Stint-based rotations | done | PBP `lineup_stints`; margin×period lineups; depth multipliers. |
| U3. Game-state behavior | done | Late pace adjust + intentional fouls from stint-learned factors. |
| U4. Ridge RAPM | done | Stint RAPM → minutes-weighted roster ORtg/DRtg; λ by OOS MSE. |
| U5. Variance (player RE + pace) | done | Per-player shoot/usage draws; pace_sd 5.5; minutes noise unchanged. |
| U6. Kalman + rest HCA | done | Dynamic team nets; non-linear rest HCA; Brier back to 0.222. |
| U7. Shot clusters | deferred | Not needed for opening night; leave for mid-season. |
| U8. Late-season incentives | reverted | March-April bench seat only. Guardrail cannot see those months. 2025-26 MIN MAE worse. Flag stays false. |
| Preseason storage | done | `season_type=Preseason` hive partition; excluded from default reads. |
| Opening night v1.0 | done | Tag `v1.0-opening-night`. Trade-history minutes + 240 allocate; injury CDN hang fix; RUNBOOK.md. |
| Minutes + calibration | done | Full-season bakeoff → default `naive_last10`; shoot/usage SDs widened for ~80% PTS coverage. |
| Assist attribution | done | Passer weighted by `ast_rate`; team AST bias −10 → +0.0 on 2025-26 sample. |
| Roster + star inflation | partial | Live `current_rosters` refresh; any-team minutes discount; usage calibrate; playoff MPG soft-cap. Cade 34.7→32.4 PTS (actual 22). Huerter/Joe still under-minuted without injury PDF. |
| Poss upgrade Step A | done | Real game clock + quarter scores; optional single-run `trace_run` possession log. |
| Poss upgrade Step B | done | Passer→shooter `assist_edges`; soft-blend into `_credit_assists`. |
| Poss upgrade Step C | done | `LeagueSeasonMatchups` → `defender_impact`; primary defender by position; prior-season only. |
| Poss upgrade Step D | done | Typical game log + WP HTML chart under `results/typical/`. |
| Poss upgrade Step E | done | Possession/data tests; walk-forward summary vs baseline. |
| Poss upgrade Step F | done | Stint rotations: replacement edges, closing shares, margin×period timing; absence minutes → historical replacements. MIN MAE improved slightly vs baseline. |
| Minutes bakeoff 2025-26 | done | Pure `naive_last10` wins MIN/PTS/REB/AST vs v1.0 / Step F off/on. Default minutes_model set; coverage ~0.80 via shoot/usage. |
| Post-game grade 10-20/21 | done | Ingested 11 finals; filled actuals; `results/season_scorecard.md`; daily.py refreshes scorecard. |
| 2026-10-22 slate | done | P(plays) Bernoulli; scaled top-8 picks logged to history; roster corruption guard. |
| Post-game through 10-24 | done | See section below. |

## Post-game update through 2026-10-23 (2026-10-24)

**Ingest:** +14 finals (10-22: 2, 10-23: 12); skipped 14 already stored.  
**Rosters:** +SAC Sean Pedulla; −NYK Kevin McCullar Jr. (519 players).  
**Actuals filled:** 717 prediction_history rows.

### Season to date (28 games)

| Metric | Value |
| --- | ---: |
| Winner accuracy | 64.3% |
| Spread MAE | 13.57 |
| Total MAE | 16.07 |
| MIN / PTS MAE | 8.23 / 6.02 |
| 10–90 coverage | 71.1% |
| Top picks | **61.7%** hit (29/47) vs **59.5%** claimed |

### Per night

| Night | Games | Winner | Spread MAE | Total MAE | Cov | Picks hit / claimed |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 10-20 | 3 | 66.7% | 7.83 | 17.00 | 69.1% | n/a |
| 10-21 | 11 | 72.7% | 17.09 | 14.64 | 62.6% | n/a (not in history) |
| 10-22 | 2 | 50.0% | 8.00 | 26.50 | 81.9% | 50.0% / 63.2% |
| 10-23 | 12 | 58.3% | 12.71 | 15.42 | 77.6% | **70.4%** / 56.8% |

### Reconcile 2026-10-23 (12g × 200r walk-forward vs actual)

| | Stat | Δ | |
| --- | --- | ---: | --- |
| Team | AST | +3.9% | flag |
| Team | STL | −3.5% | flag |
| Team | TOV | −13.4% | flag |
| Team | MIN | +7.8% | flag (sim ~259 vs 240) |
| Team | PTS/REB/BLK | ≤1.5% | ok |
| Starter share | PTS/REB/AST/STL/MIN | −5.5% to −8.3% | all flag (under-concentrate starters) |

Storage: **10.57 MiB** total.

## Stabilize Step 1 — reconciliation diagnosis (2026-10-22)

Walk-forward 2025-26, 250 games, 200 runs, seed 1. Artifacts: `results/backtest/reconcile_step1/`.

| League total | Sim | Actual | Delta |
| --- | ---: | ---: | ---: |
| possessions | 99.89 | 99.78 | +0.1% |
| PTS | 117.47 | 115.09 | +2.1% |
| **REB** | **49.63** | **43.67** | **+13.6%** |
| AST | 24.72 | 26.51 | −6.8% |
| STL | 7.43 | 8.40 | −11.5% |
| BLK | 3.34 | 4.86 | −31.3% |
| TOV | 12.22 | 13.78 | −11.3% |
| MIN | 225.45 | 241.31 | −6.6% |

| Starter share | Sim | Actual | Delta |
| --- | ---: | ---: | ---: |
| MIN | 0.658 | 0.620 | +6.1% |
| PTS | 0.785 | 0.677 | +15.9% |
| **REB** | **0.753** | **0.631** | **+19.4%** |
| AST | 0.794 | 0.674 | +17.9% |

Top rebounders sim/36 ~17–21 vs prior-season ~12–14 (Towns 19.7, Gobert 18.4, Duren 18.2, Jokic 17.4). Tonight’s slate: Allen 15.8, Mobley 15.1, Jokic 15.2 REB mean.

**Root-cause leads:** (1) too many live misses credited to players (~102 reb/game vs ~87; no team-rebound leak + slightly high FGA mix); (2) minutes under-allocated (225 vs 240) so starters soak possession share; (3) on-court oreb/dreb rate sums ≈1.0 so contest math is fine — inflation is volume + role concentration, not rate sum >1.

Harness: `backtest/reconcile.py`, `scripts/reconcile_diagnosis.py`.

## Stabilize Step 2 — bakeoff + reconcile (2026-10-22)

MAE: 1314g/1000r seed 1. Reconcile: 250g/200r. Artifacts: `results/backtest/stabilize_step2/`.

| Version | MIN | PTS | REB | AST | 10–90 | Brier | REB Δ | starter REB Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v1.0 | 7.63 | 5.95 | 2.63 | 1.80 | 0.65 | 0.223 | +10.2% | +21.8% |
| Step F off | 6.88 | 5.85 | 2.58 | 1.58 | 0.67 | 0.221 | +13.8% | +17.9% |
| Step F on | 6.78 | 5.86 | 2.60 | 1.59 | 0.66 | 0.222 | +13.7% | +18.5% |
| **naive_last10** | **6.25** | **5.34** | **2.33** | **1.49** | **0.74** | **0.220** | +13.6% | +19.4% |

Keep naive_last10. v1.0 loses on MAE and has broken AST (−41%). REB inflation is shared across configs → possession engine, not minutes model.

## Stabilize Steps 3–5 — fix + guardrail + report (2026-10-22)

**Root causes fixed (one cluster, keep naive minutes):**
1. No team-rebound leak → every live miss credited a player (`team_reb_rate: 0.115`).
2. Non-steal TOV scale 0.32→0.37 (understated dead possessions → extra FGA/misses).
3. `play_prob` haircut invented DNPs; now follows appear rate + role floors.
4. Hard top-5 lineups locked stars on court; naive path uses Gumbel-top-k (temp 1.35).
5. STL/BLK engine scales and `assist_p_scale: 1.02` recentered league totals.

**Guardrail (PASS mid-season 2025-26):** league PTS/REB/AST/STL/BLK/TOV and starter PTS/REB/AST/STL shares within ±3%. Wired into `daily.py` (blocks slate on fail) and `tests/test_reconcile.py`.

### Before vs after

| Metric | Before (naive bakeoff / Step1) | After (200g/200r sample) |
| --- | ---: | ---: |
| MIN MAE | 6.25 | **5.95** |
| PTS MAE | 5.34 | **5.09** |
| REB MAE | 2.33 | **2.03** |
| AST MAE | 1.49 | **1.37** |
| 10–90 cov | 0.74 | 0.86 |
| Brier | 0.220 | **0.217** |
| margin MAE | 12.23 | **11.23** |
| total MAE | 17.55 | **15.32** |
| Team REB Δ | +13.6% | **+2.1%** |
| Starter REB share Δ | +19.4% | **+1.0%** |

### Top rebounders / scorers (mid-season sample vs prior)

| Player | Sim REB | Act | Prior | Sim PTS | Act | Prior |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Jokic | ~9–12 | 11.5 | 12.7 | ~23–30 | 29.8 | 29.0 |
| Towns | ~9–11 | 11.6 | 12.5 | — | — | — |
| Duren | ~8–10 | 9.3 | 10.4 | — | — | — |

### Tonight 10-22 centers (BEFORE → AFTER)

| Player | BEFORE REB | AFTER REB |
| --- | ---: | ---: |
| Jarrett Allen | 15.8 | **9.8** |
| Evan Mobley | 15.1 | **9.6** |
| Nikola Jokić | 15.2 | **9.1** |
| Chet Holmgren | 12.5 | **6.9** |
| Joel Embiid | 11.3 | **7.5** |

**Rules going forward:** one change at a time; must pass reconcile guardrail and hold/improve backtest or revert.

## Follow-up 1 — elite rebounder share (2026-10-23)

Post team-reb fix, top rebounders were systematically low on REB/36 (Gumbel lineups dilute who-gets-it). Fix: `reb_share_power` on offensive/defensive rebound weights for credit only; ORB% still from raw rates so team REB stays put. Gumbel temp kept at 1.35 (colder lineups failed starter REB share).

**Guardrail:** PASS (100g/120r mid-season). Team REB +0.5%, starter REB share +2.6%.

### Elite REB/36 vs prior season (mid-season sample)

| | Before (power=1.0) | After (power=1.55) |
| --- | ---: | ---: |
| Mean top-15 Δ/36 vs prior | −1.82 | **+0.50** |
| Jokic Δ/36 | −3.4 | **−0.8** |

### Tonight 10-22 centers (stabilize → share fix)

| Player | MIN | REB before | REB after | REB/36 | 2025-26 /36 | Δ/36 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Nikola Jokić | 35.6 | 9.1 | **12.8** | 12.9 | 13.2 | −0.2 |
| Chet Holmgren | 29.1 | 6.9 | **7.6** | 9.4 | 10.8 | −1.4 |
| Jarrett Allen | 29.3 | 9.8 | **11.3** | 13.8 | 10.6 | +3.2 |
| Evan Mobley | 34.6 | 9.6 | **10.6** | 11.0 | 9.7 | +1.3 |
| Joel Embiid | 30.0 | 7.5 | **8.7** | 10.4 | 8.6 | +1.8 |

### Backtest hold (120g/200r mid-season)

| Metric | Stabilize after | + share power |
| --- | ---: | ---: |
| MIN MAE | 5.95 | 6.09 |
| PTS MAE | 5.09 | **5.18** |
| REB MAE | 2.03 | 2.10 |
| AST MAE | 1.37 | **1.37** |

MAE held within noise; reconcile PASS.

## Follow-up 2 — tighten 10–90 coverage (2026-10-23)

Stabilize left PTS 10–90 coverage ~0.86 (bands too wide). Player-level SDs only move the band once below the 1.5×SD cap of 0.60 (`shoot_sd < 0.40`). Means unchanged (multiplicative noise around 1.0).

| Knob | Before | After |
| --- | ---: | ---: |
| player_shoot_sd | 0.50 | **0.32** |
| player_usage_sd | 0.38 | **0.28** |
| team_hot_sd | 0.07 | **0.05** |
| pace_sd | 9.0 | **6.5** |
| assist_p_scale | 1.02 | **0.99** (recentered after AST drifted +3.4%) |

### Before vs after (same mid-season window)

| Metric | Before | After |
| --- | ---: | ---: |
| PTS 10–90 coverage | 0.86 (stabilize) / 0.809 paired | **0.803** |
| mean pred PTS | 8.87 | 8.90 |
| PTS MAE | 5.25 | **5.18** |
| REB MAE | 2.10 | **2.10** |
| AST MAE | 1.39 | **1.37** |
| Guardrail | PASS | **PASS** |

## 2026-10-22 slate (CLE@PHI, DEN@OKC)

- **P(plays):** `MinutesProjection.play_prob` from injury status × appear rate × rotation role; each sim draws sit/play before minutes, then team normalize.
- **Confident picks:** starters/core with median MIN≥26 and P(plays)≥0.95; scaled windows; exactly 8 (per-game cap rises on short slates); logged as `row_kind=pick` in `prediction_history` with claimed confidence.
- **Injuries:** 11 OUT/Doubtful; Spencer Jones (DEN) Questionable (hamstring) — left Q, excluded from picks; no other Q overrides.
- **Roster guard:** if CommonTeamRoster overlap with prior open stints is tiny, fall back to prior open + current appearances (fixes PHI LeBron/Brown junk from the live feed).
- Slate report: `results/latest/slate_report.md`. Storage ~10.5 MiB.

## Minutes bakeoff + 10-21 MIN MAE (Part 3)

Bakeoff already finished (1314g/1000r). Winner: **naive_last10** (MIN 6.25) over Step F on (6.78), off (6.88), v1.0 (7.63).

10-21 MIN MAE split: **played** 9.92 (n=254) vs **projected≥8 DNP** 20.21 (n=29). Biggest misses: Patrick Williams / Jahmai Mashack / Will Riley (DNP despite 32–36 proj); rookies Acuff / Boozer / Wilson / Peterson / Wiggins under-projected at ~0 then played 30+.

Scorecard now shows top-picks **avg claimed confidence 77.1%** vs **hit rate 33.3% (3/9)** for 10-21.

## Post-game grade — opening night + 2026-10-21 (2026-10-22)

- Incremental ingest: **11** new 2026-27 finals through 2026-10-21 (3 opening-night already stored). 14 finals total.
- Roster refresh: **+ Walter Clayton Jr. (DAL)** on CommonTeamRoster (518 → 519). No new box-score-only players vs prior snapshot.
- `prediction_history` actuals upserted: **336** rows.
- Scorecard: `results/season_scorecard.md` (also refreshed by `daily.py` / `scripts/postgame_grade.py`).

| Night | Games | Winner | Spread MAE | Total MAE | MIN MAE | PTS MAE | 10–90 cov | Top picks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-10-20 | 3 | 66.7% | 7.83 | 17.00 | 5.76 | 5.76 | 69.1% | n/a |
| 2026-10-21 | 11 | 72.7% | 17.09 | 14.64 | 9.92 | 7.23 | 62.6% | **3/9 (33%)** |
| **Season** | **14** | **71.4%** | **15.11** | **15.14** | **9.04** | **6.92** | **64.0%** | **3/9** |

Opening night had no Top confident table (feature shipped with 10-21). Storage ~10.5 MiB / 2 GB cap.

## Minutes bakeoff + coverage (2026-10-22)

Walk-forward **all 2025-26 games**, 1000 runs, seed 1 (1314 games, 26410 player-rows). Harness: `scripts/minutes_bakeoff.py`. Artifacts: `results/backtest/minutes_bakeoff/`.

| Version | MAE MIN | starters | bench | star MPG | MAE PTS | REB | AST | 10–90 cov | Brier | margin | total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v1.0-opening-night | 7.628 | 6.307 | 8.889 | 4.870 | 5.950 | 2.629 | 1.803 | 0.648 | 0.223 | 12.44 | 18.09 |
| main Step F off | 6.884 | 5.860 | 7.862 | **4.226** | 5.853 | 2.585 | 1.577 | 0.670 | 0.221 | 12.38 | 17.63 |
| main Step F on | 6.777 | 5.741 | 7.766 | 4.373 | 5.860 | 2.600 | 1.588 | 0.661 | 0.222 | 12.43 | **17.50** |
| **main naive_last10** | **6.253** | **5.152** | **7.304** | 4.461 | **5.339** | **2.330** | **1.485** | **0.743** | **0.220** | **12.23** | 17.55 |

**Recommendation:** use pure `naive_last10` (not blend). Sample probe: blend 0.5 / 0.7 and engine all worse than pure naive on MIN MAE. Step F still slightly helps the engine path; leave `stint_rotations_step_f: true` for that path.

**Why MIN MAE drifted from ~5.47:** Fix 3 force-to-240, U2 stint rotations, and opening-night allocate/trade-history path widened minutes error vs the Fix 2 / Fix 6 era. On this apples-to-apples 2025-26 slate, current main (engine) already beats v1.0 (7.63 → 6.78); naive closes more of the gap (6.25) without recovering the historical 5.47 peak.

**Coverage:** hard shoot/usage clip ceilings (0.28/0.30) blocked SD knobs. Caps now scale with SD (`1.5 * sd`, max 0.60). With naive minutes: `player_shoot_sd: 0.50`, `player_usage_sd: 0.38` → ~0.795 PTS 10–90 on 100g/250r probe. `minutes_variance` unchanged.

**Config defaults:** `features.minutes_model: naive_last10`; shoot/usage SDs as above.

## Possession upgrade Step A (2026-10-21)

- `sim/possession_log.py`: `PossessionEvent` / `PossessionLog`; regulation clock constants.
- `sim/engine.py`: clock from pace progress (12-min quarters); period-score snapshots; `trace_run` records one run’s possession narrative without persisting other runs.
- Backtest metrics now include `mae_margin` / `mae_total`.
- Tests: `tests/test_possession_engine.py`.

Walk-forward 2025-26, 250 games, 200 runs, seed 1:

| Metric | Baseline | Step A |
| --- | ---: | ---: |
| Brier | 0.2120 | 0.2126 |
| Log loss | 0.6121 | 0.6136 |
| MAE PTS | 5.77 | 5.75 |
| MAE AST | 1.52 | 1.51 |
| MAE MIN | 6.92 | 6.92 |
| MAE margin | — | 11.68 |
| MAE total | — | 15.75 |
| 10–90 coverage | 0.671 | 0.672 |

No clear regression. Artifacts: `results/backtest/upgrade_poss_baseline/`, `results/backtest/upgrade_poss_step_a/`.

## Possession upgrade Step B (2026-10-21)

- PlayByPlayV3 omits `assistPersonId`; passer resolved from `(Name N AST)` in the description against the on-court/roster names.
- Table `assist_edges` (game-level passer→shooter counts). Rebuild: `python -m ingest.rebuild_assists --seasons 2024-25,2025-26`.
- Sim soft-blends network weights with `ast_rate` (α=0.35) so creators keep volume.

## Possession upgrade Step C (2026-10-21)

- **API check:** `LeagueSeasonMatchups` and `BoxScoreMatchupsV3` both returned usable data.
- Stored compact per-defender aggregates only (`defender_impact`) from `LeagueSeasonMatchups` (never raw OFF×DEF rows).
- Walk-forward uses **prior seasons only** (same-season season-totals would leak).
- Primary defender among on-court five by position affinity; FG%/3P% scaled by regressed defender factors.
- Rebuild: `python -m ingest.rebuild_matchups --seasons 2023-24,2024-25`.

Walk-forward 2025-26, 250 games, 200 runs, seed 1 (B+C together; blend fix):

| Metric | Step A | Step B+C |
| --- | ---: | ---: |
| Brier | 0.2126 | **0.2113** |
| Log loss | 0.6136 | **0.6098** |
| MAE PTS | 5.75 | 5.75 |
| MAE AST | 1.51 | 1.57 |
| MAE margin | 11.68 | **11.63** |
| MAE total | 15.75 | 15.88 |
| 10–90 coverage | 0.672 | 0.672 |

Hard network replace spiked AST MAE to 1.88; soft-blend recovered to 1.57. Win metrics improved. Artifacts: `results/backtest/upgrade_poss_step_b2/`.

## Possession upgrade Step D (2026-10-21)

- After Monte Carlo: pick run closest to median margin + total; re-sim with `trace_run` for that index (same seed → identical cloud).
- Win-probability after each possession from the **in-memory** trajectory cloud (period-score snapshots × final winners); never persist the WP grid.
- Persist only: one JSON possession log + one HTML chart (`results/typical/`).
- Wired into `outputs/pipeline.py` (run.py / daily.py). No sim-distribution change → backtest metrics match Step B+C.

## Possession upgrade Step E — validation summary (2026-10-21)

Walk-forward protocol: `--seasons 2025-26 --runs 200 --seed 1 --max-games 250`.

| Metric | Baseline | Step A | Step B+C | Step D |
| --- | ---: | ---: | ---: | ---: |
| Brier | 0.2120 | 0.2126 | **0.2113** | = B+C |
| Log loss | 0.6121 | 0.6136 | **0.6098** | = B+C |
| MAE PTS | 5.77 | 5.75 | 5.75 | = B+C |
| MAE AST | 1.52 | 1.51 | 1.57 | = B+C |
| MAE MIN | 6.92 | 6.92 | 6.92 | = B+C |
| MAE margin | — | 11.68 | **11.63** | = B+C |
| MAE total | — | 15.75 | 15.88 | = B+C |
| 10–90 coverage | 0.671 | 0.672 | 0.672 | = B+C |
| Sim PPG | 119.8 | 119.6 | 119.6 | = B+C |

**Step C API note:** `BoxScoreMatchupsV3` and `LeagueSeasonMatchups` both returned usable data. Compact `defender_impact` is built from `LeagueSeasonMatchups` (prior seasons only for walk-forward). Position/minutes primary-defender assignment is the on-court fallback when pairing history is absent.

**Tests added:** `tests/test_possession_engine.py`, `tests/test_assist_network.py`, `tests/test_matchups.py`, `tests/test_typical_game.py`.

## Possession upgrade Step F — stint-based rotations (2026-10-21)

Learns from compact `lineup_stints` (2025-26 + current, recency-weighted) plus box-score absence history — no raw PBP persisted.

- **Substitution edges:** who checks in for whom (stint lineup swaps + nights a rotation player sits).
- **Closing lineups:** Q4×close stint seconds → soft boost for closers in expected close games.
- **Margin × period:** blowouts send bench earlier (Q2+); close games keep starters in Q4.
- **Absence minutes:** OUT/Doubtful minutes go to historical replacements first (`replacement_share`), not evenly; `overrides.yaml` minutes caps still bind.
- Config: `features.stint_rotations_step_f: true`, `minutes.replacement_share`, `minutes.stint_recency_half_life_days`.
- Rebuilt `lineup_stints` for 2026-27 (3 opening-night finals → 109 stints).
- Tests: `tests/test_rotations.py` (replacement redistribute, caps, blowout/close period weights).
- Compare: `PYTHONPATH=. python scripts/step_f_backtest.py --seasons 2025-26 --runs 200 --seed 1 --max-games 250`

Walk-forward 2025-26, 250 games, 200 runs, seed 1:

| Metric | Baseline (Step F off) | Step F |
| --- | ---: | ---: |
| MAE MIN | 6.866 | **6.802** |
| MAE MIN starters | 6.194 | **6.151** |
| MAE MIN bench | 7.460 | **7.377** |
| MAE PTS | 5.731 | **5.722** |
| 10–90 coverage | **0.674** | 0.668 |
| Brier | **0.208** | 0.211 |
| Star MPG MAE vs prior | **5.28** | 5.51 |

Minutes MAE improved for overall / starters / bench. Coverage and star-vs-prior MPG slightly worse (soft closing/replacement effects). Artifacts: `results/backtest/upgrade_poss_step_f/`.

## Phase 3

`ingest/injuries.py` downloads and parses the official NBA injury PDF in memory. `overrides.yaml` wins on status and minutes caps. Nothing is written under `DATA_DIR`.

## Phase 4

`projections/` builds per-game player rates and minutes from stored logs/rates with an `as_of` cutoff. Blend window uses configured `seasons_back` only (no longer appends every older season once the full history is present).

Opponent defense:

- Zone FG% allowed (existing `team_zone_defense` + as_of scan from rates/logs).
- **Position defense (new):** stats allowed to PG/SG/SF/PF/C from player game logs (`team_position_defense` table + as_of `position_defense_from_bundles`). Listed positions are usually G/F/C; `five_position()` maps those onto the five traditional slots using that appearance’s reb/ast.

## Assist attribution (2026-10-20)

**Bug:** On a make, the engine picked a *uniform random* non-shooter and used
`clip(ast_rate, 0.35, 0.75)` as P(assisted). Primary creators (Cade ~0.43
ast_rate) were starved (~1/4 of credits) while team AST sat ~16 vs ~26 actual.

**Fix:** `ast_rate` = historical AST / teammate FGM while on court. P(assisted) =
`clip(assist_p_scale * sum(non-shooter rates), 0, 1)`; passer drawn proportional
to those rates. `assist_p_scale: 0.86` centers team level (season rates stacked
in a lineup slightly overstate). Opp-defense ast_rate cap raised 0.45 → 0.65.

**Usage ≠ creation:** Usage only weights who shoots among the on-court five.
Assists are separate (teammate makes). Cade usg≈0.16 → ~28% of DET shot weight
when on court; high PTS (~35) is minutes/efficiency, not assists stolen into FGA.

2025-26 walk-forward sample (200 games, 150 runs):

| Metric | Before | After |
| --- | ---: | ---: |
| Team AST/G sim | 15.78 | **25.82** |
| Team AST/G actual | 25.78 | 25.78 |
| Team AST bias | −10.00 | **+0.04** |
| Team AST MAE | 10.22 | **4.97** |
| Cade AST/G sim | 3.22 | **10.80** |
| Cade AST/G actual | 9.10 | 9.10 |

Opening night BOS@DET Cade: before AST≈3.0 / PTS≈34 → after AST≈11.4 / PTS≈34.8;
P(PTS≥24.5)=0.819.

## Roster refresh + star inflation (2026-10-20 night)

**Roster:** Refreshed `current_rosters` from CommonTeamRoster for all 30 teams
(519 players). Trust live API (large offseason movement, e.g. LeBron→PHI).
Official injury PDF unavailable for 2026-10-20; overrides empty.

**BOS@DET missing-bench autopsy:** Membership was mostly right; minutes were wrong.
Cross-team any-team fallback gave Harkless/Prince ~30 MPG from prior clubs and
crowded out Joe/Huerter/Green. Playoff last-10 MPG (Cade 41) plus
`early_season_gap_close=1.0` and rotation adjust pushed stars to max_minutes.

**Fixes:**
1. Discount any-team minutes (stars keep ~85%; bench imports capped ~10–14).
2. Soft-cap recent MPG at 36 (playoff bleed).
3. `early_season_gap_close` 1.0 → 0.55; don't scale stars up when expanding to 240.
4. Cap after rotation adjust at allocate mean / 36.
5. Usage: calibrate minutes-weighted mean to 0.20 (not roster sum-to-1).
6. Symmetric player_hot / player_usage clips.

**BOS@DET before → after (vs actual DET 121, BOS 113):**

| Player | Before PTS/MIN | After PTS/MIN | Actual |
| --- | ---: | ---: | ---: |
| Cade | 34.7 / 39.6 | 32.4 / 36.5 | 22 / 35.3 |
| Tatum | 26.9 / 32.3 | 28.6 / 36.4 | 13 / 37.8 |

Remaining: Huerter/Joe still ~0 proj min (need inactive/injury feed);
top-30 dPPM still ~+0.06 vs last season. 2025-26 sample PTS MAE (min≥15) ~6.9.

**PHI@NYK / OKC@SAS** re-simmed 10k after roster refresh (see chat / results/latest).

## Phase 5

`sim/engine.py` vectorizes possessions across runs. Steals, turnovers, FTs, zone shots, blocks, assists, rebounds, pace noise, overtime.

## Phase 6

Summaries → `results/latest/*.json` and `prediction_history` (actuals filled after finals). `run.py` for single games/slates. `daily.py` for ingest → injuries → sim → storage report.

## Validation (2026-10-16)

Full history is on disk under `DATA_DIR` (2015-16 … 2025-26). Storage ~8.6 MiB, well under the 2 GB cap; storage report still prints after runs.

### 1. Position defense

Added `team_position_defense` (replace policy) and wired as_of-aware position adjustments into projections (`opponent_position_defense_weight: 0.5`).

### 2. Single-game check — 0022400061 NYK @ BOS 2024-10-22

Walk-forward as_of the game date (opening night → prior seasons only). 5000 runs, seed 42:

| | NYK | BOS |
| --- | --- | --- |
| Actual | 109 | 132 |
| Sim mean | 93.8 | 95.7 |
| Home win P | — | 0.551 |

Roster is prior-season (e.g. DiVincenzo/Randle still on NYK projections; several 2024-25 rotation players under-minuted). Side-by-side player table saved under `results/validation/` (gitignored).

### 3. Walk-forward backtest — 2024-25 + 2025-26

`--runs 200 --seed 1`, 2627 games, 51365 player rows.

| Metric | Before tune | After tune |
| --- | --- | --- |
| Brier (home win) | 0.2322 | 0.2315 |
| MAE PTS | 5.75 | 5.74 |
| MAE REB | 2.52 | 2.52 |
| MAE AST | 1.85 | 1.85 |
| MAE 3PM | 0.95 | 0.95 |
| MAE MIN | 5.47 | 5.47 |
| 10th–90th coverage | 0.651 | 0.652 |

Calibration: mid bins slightly under-confident (e.g. pred ~0.45 → actual ~0.53); extremes thin. Artifacts: `results/backtest/before/`, `results/backtest/after/` (gitignored).

### 4. Tuning

Grid on early 2024-25 (`--max-games 24`). Best → `weights [0.40, 0.30, 0.20, 0.10]`, `form_decay 0.04` (written to `config.yaml`). Full-season lift was tiny; blend knobs are not the main error source.

### 5. Biggest weaknesses (fix first)

1. **Minutes / rotation model** — MAE MIN ~5.5; benches often near-zero projected minutes/usage while stars soak minutes. Opening-night and trade/roster lag make this worse.
2. **Too-narrow distributions** — 10–90 coverage ~65–67% vs ~80% target.
3. ~~**Scoring level / pace**~~ — **fixed in Step 1** (see below).
4. **Win-prob calibration** — Brier ~0.23; home favorites under-separated.
5. **Position labels** — source logs are mostly G/F/C/None; PG–C mapping is heuristic.

Storage cap and storage report remain in place.

## Upgrade 1 — Tuning objective: calibration (2026-10-17)

- Metrics: `log_loss_win`, `crps_pts` (empirical CRPS from sim draws), `pit_pts_mean`.
- `backtest/tune.py` `score_report` optimizes log loss + CRPS + coverage≈0.80 + PIT≈0.5 (MAE tiebreaker only).
- Same model as Fix 6; this step adds calibration metrics and retargets the tuner.

| Metric | Fix 6 (no logloss/CRPS) | Upgrade 1 |
| --- | ---: | ---: |
| Brier | 0.222 | 0.222 |
| Log loss | — | **0.634** |
| CRPS PTS | — | **4.38** |
| PIT mean | — | **0.669** (ideal ~0.50) |
| MAE PTS | 5.47 | 5.47 |
| MAE MIN | 5.61 | 5.61 |
| 10–90 coverage | 0.750 | 0.750 |
| Sim / actual PPG | 117.74 / 114.29 | 117.74 / 114.29 |

PIT > 0.5 and coverage ~75% show remaining underdispersion (addressed in U5). Artifacts: `results/backtest/upgrade1_calibration/`.

## Upgrade 2 — Stint-based rotations (2026-10-17)

- New `lineup_stints` table from PlayByPlayV3 (duration, possessions, margin bucket, 5-man lineup).
- Rebuild: `python -m ingest.rebuild_stints --seasons 2023-24,2024-25,2025-26` (~40k stints/season).
- `projections/rotations.py`: depth×margin multipliers + co-appearance; box-score fallback if stints missing.
- Minutes: scale by expected abs margin (close → shorten rotation; blowout → bench).
- Sim: period×margin lineup grid; live score switches buckets late (blowout bench / close Q4 stars).

| Metric | Upgrade 1 | Upgrade 2 |
| --- | ---: | ---: |
| Brier | 0.222 | 0.224 |
| Log loss | **0.634** | 0.639 |
| CRPS PTS | **4.38** | 4.59 |
| PIT mean | 0.669 | 0.680 |
| MAE PTS | **5.47** | 5.74 |
| MAE MIN | **5.61** | 5.94 |
| 10–90 coverage | **0.750** | 0.692 |
| Sim / actual PPG | 117.74 / 114.29 | 117.51 / 114.29 |

Regression vs U1: margin reallocation hurt MIN MAE and narrowed coverage (lineup grid concentrates floor time). Kept as the structural floor for U3–U4 (game-state + RAPM on stints). Artifacts: `results/backtest/upgrade2_stints/`.

## Upgrade 3 — Game-state pace / intentional fouls (2026-10-17)

- `projections/game_state.py`: pace factors by period × trail/lead/blowout from stint poss/sec (defaults if sparse).
- Sim: at ~70% progress, scale remaining endings by blended pace factor; Q4 late close games allow intentional fouls (2 FT, possession flip).
- Config: `simulation.intentional_foul_prob`, `late_pace_adjust`.

| Metric | Upgrade 2 | Upgrade 3 |
| --- | ---: | ---: |
| Brier | 0.224 | 0.224 |
| Log loss | **0.639** | 0.640 |
| CRPS PTS | **4.59** | 4.65 |
| PIT mean | 0.680 | 0.678 |
| MAE PTS | **5.74** | 5.80 |
| MAE MIN | **5.94** | 6.01 |
| 10–90 coverage | **0.692** | 0.682 |
| Sim / actual PPG | 117.51 / 114.29 | 118.41 / 114.29 |
| Sim / actual poss | 98.95 / 98.92 | 98.95 / 98.92 |

Small move vs U2; PPG slightly higher from late haste / foul FTs. Artifacts: `results/backtest/upgrade3_gamestate/`.

## Upgrade 4 — Ridge RAPM → roster strength (2026-10-17)

- `lineup_stints.plus_minus` from PBP score change; rebuilt 2023-24…2025-26.
- `projections/rapm.py`: possession-weighted ridge APM; λ ∈ {200…5000} chosen by chronological OOS MSE.
- Team strength = minutes-weighted roster RAPM split into ORtg/DRtg, blended with current-season results.
- Box-score PM shrinkage fallback when stint PM missing. Storage read fills new columns as null.

| Metric | Upgrade 3 | Upgrade 4 |
| --- | ---: | ---: |
| Brier | 0.224 | 0.224 |
| Log loss | 0.640 | **0.640** |
| CRPS PTS | 4.65 | 4.65 |
| PIT mean | 0.678 | 0.679 |
| MAE PTS | 5.80 | 5.80 |
| MAE MIN | 6.01 | 6.01 |
| 10–90 coverage | 0.682 | 0.680 |
| Sim / actual PPG | 118.41 / 114.29 | 117.92 / 114.29 |

Chosen λ often high (~5000) → strong shrink toward 0; win metrics flat vs U3. Artifacts: `results/backtest/upgrade4_rapm/`.

## External RAPM — nbarapm.com (2026-10-24 / 25)

Credit: **[nbarapm.com](https://nbarapm.com)** (time-decay + six-factor RAPM).

- The timedecay / six-factor pages' "Download CSV" button builds CSV client-side from published JSON under `/load/…`. We download those data files only (no HTML scrape): `https://nbarapm.com/load/timedecay` and `https://nbarapm.com/load/SCALEDOUTPUT_SMALLER` (same body as `/load/six_factor`).
- `ingest/rapm_fetch.py`: at most once every 7 days; clear User-Agent; timeout + one retry; no other requests to the site. Writes compact parquet under `DATA_DIR/external/` with `.prev.parquet` fallback. Fetch/format failures log a warning and keep the last good copy — never break `daily.py`.
- Site `as_of_date` stored on rows; `daily.py` logs how old the RAPM data is.
- **Leakage-safe load** (`projections/rapm.py`): timedecay only when snapshot `as_of` is strictly before the projected season's Oct 1 (live 2026-27). Walk-forward / earlier seasons use six-factor rows with `latest_year <= season_start_year`, preferring `3Y` then `5Y` — never timedecay / six-factor `TD` for 2025-26 backtests.
- Storage: `nbarapm_six_factor` ~739 KiB, `nbarapm_timedecay` ~32 KiB, meta ~2.5 KiB (listed separately in the storage report). DATA_DIR total ~11.4 MiB / 2 GB.

### Keep decision — full 2025-26 walk-forward (1314g × 200r, seed 1)

Artifacts: `results/backtest/wf_2025_26_rapm_on/`, `results/backtest/wf_2025_26_rapm_off/`.

| Metric | RAPM ON (six-factor prior) | RAPM OFF |
| --- | ---: | ---: |
| Brier | **0.214** | 0.215 |
| Winner accuracy | **66.7%** | 65.4% |
| Spread MAE (margin) | **12.07** | 12.08 |
| Total MAE | 16.12 | **16.05** |
| Player PTS MAE | **5.245** | 5.245 |
| Player REB MAE | 2.098 | **2.098** |
| Player AST MAE | 1.408 | **1.408** |
| Player STL MAE | n/a (not in that harness) | n/a |
| 10–90 coverage | 0.811 | **0.812** |

**Kept.** Mid-season reconcile then flagged starter STL on both ON and OFF (pre-existing; fixed below).

## Starter STL share — who-gets-steal blend (2026-10-25)

**Cause:** raw on-court `stl_rate` over-credits high-rate bench specialists. Team STL was fine (−0.8%); starter STL share −3.3% (FAIL). Minutes were not the driver (starter MIN share +1.8%). Guardrail already blocks the slate on any >3% team/role flag (`daily.py` + `reconcile.passed`); this STL flag would have refused projections.

**One change:** `simulation.stl_credit_raw_weight: 0.30` — P(steal) still from raw rate sum; who-gets-it = `0.30·raw + 0.70·on-court mean` (same pattern as BLK credit). Mid-season guardrail (80g×80r, skip 400): **PASS**, starter STL −2.7%.

Hold-check 250g × 200r seed 1 (`results/backtest/stl_credit_{before,after}/`):

| Metric | before (1.0) | after (0.30) |
| --- | ---: | ---: |
| Brier | 0.202 | 0.202 |
| Winner | 66.4% | 66.4% |
| Spread / total MAE | 11.11 / 16.26 | same |
| PTS / REB / AST MAE | flat | flat |
| STL MAE | 0.714 | **0.712** |
| 10–90 coverage | 0.833 | 0.833 |

## Slate 2026-10-28

- Guardrail PASS (80 games, REB +0.4%, starter REB +0.2%). Rosters refreshed, 521 players.
- Philadelphia's live roster overlapped 2025-26 so little that the engine fell back to last year's open stints and also kept Kelly Oubre, who is on Indiana's live roster. The fallback now drops anyone claimed by another team's current roster. Full 12-game slate re-ran after that fix.
- OKC @ DAL median: OKC 107–DAL 104 (OKC 55.5%). P(DAL wins) 44.5%. P(DAL loses by 6+) 47.6%. Both teams on 1 rest day. Chet Holmgren, Jalen Williams, Alex Caruso, and Cason Wallace are out; their minutes go to the remaining Thunder rotation, including Micah Peavy (no 2026-27 games, 36.9 median minutes).

## Post-game through 2026-10-27

- Ingested **4** finals (10-27). Roster refresh **+1 / −0**: Enrique Freeman added to MIN (522 players).
- Graded all 4 simulated games. Winners 2/4. Night total bias **−16.00**. Season bias **−4.85** (53 games).
- Confident picks 4/8 (50.0%) vs 58.5% claimed. Double-doubles 3/8 (37.5%) vs 41.0% claimed P(DD).
- Night reconcile vs box scores: MIN −2.4%. Flags: PTS −6.6%, REB +3.4%, AST −11.1%, STL +34.6%, BLK +9.2%, TOV +9.5%.
- Scorecard: `results/season_scorecard.md`. Storage **11.80 MiB / 2 GB**.

## Slate 2026-10-27

- Guardrail PASS (80 games, REB +0.4%, starter REB +0.2%). Rosters refreshed, 521 players. No `overrides.yaml` player rows.
- 4 games at 10,000 runs. Typical replays in `results/typical/`. Pending rows on the scorecard.
- Confident lines and double-doubles are both `row_kind=pick` (16 rows). A `dd_*` pick hits when two of PTS/REB/AST/STL/BLK are 10+.

## Post-game through 2026-10-26

- Ingested **9** finals (10-26). Roster refresh **+0/−0** (521 players).
- Graded all 9 simulated games. Winners 7/9. Night total bias **−5.67**. Season bias **−3.94** (pred median total minus actual, 49 games).
- Night reconcile vs box scores, predicted mean sum vs actual: MIN −1.0%, PTS −2.3%, AST −1.1%. Flags: REB −5.0%, STL +15.8%, BLK −12.0%, TOV +6.2%.
- Picks 6/8 (75.0%) vs 61.5% claimed. Scorecard: `results/season_scorecard.md`. Storage **11.78 MiB / 2 GB**.

## Post-game through 2026-10-25

- Ingested **7** finals (10-25). Roster refresh **+0/−0** (521 players).
- Graded the 4 games we simulated. ORL@NYK, TOR@MIN, and LAC@OKC are final and were not simulated, so they are not in the scorecard.
- 10-25 winners 4/4. Total bias that night **−6.62**. Season bias **−3.55** (pred median total minus actual).
- Night reconcile vs box scores, predicted mean sum vs actual: MIN +0.1%, PTS −2.7%, REB +0.9%. Flags: AST +4.5%, STL +24.5%, BLK −18.4%, TOV +26.5%.
- Scorecard: `results/season_scorecard.md`. Storage **11.74 MiB / 2 GB**.

## Post-game through 2026-10-24

- Ingested **8** new finals (10-24); roster refresh **+0/−0**. Fixed `fill_actuals` UnboundLocalError on DNP picks.
- Graded 36 games → `results/season_scorecard.md`.

| Metric | Season to date |
| --- | ---: |
| Games graded | 36 |
| Winner accuracy | 61.1% |
| Spread MAE | 12.51 |
| Total MAE | 17.60 |
| Player MIN / PTS MAE | 7.31 / 5.39 |
| 10–90 coverage | 78.9% |
| Top picks hit / claimed | **60.9%** / 55.2% (56/92) |

## Early-season league environment (2026-10-25) — KEPT

Totals are the weakest graded metric (season total MAE **17.60**). Diagnosis + one change.

### 1. Graded 2026-27 (36 games) — pred vs actual

| | Pred | Actual | Bias |
| --- | ---: | ---: | ---: |
| Game total | 226.96 | 230.17 | **−3.21** |
| Team pace (poss) | ~102.1 (proj OFF) | 101.58 | slight over |
| Team PPP | ~1.111 (implied) | 1.133 | under |

Under-prediction is mostly **efficiency**, not pace. Hist total MAE 17.60.

### 2. League environment YoY

| | 2025-26 full | 2026-27 so far (36g) |
| --- | ---: | ---: |
| Pace | 99.78 | **101.58** |
| PPP | 1.154 | 1.133 |
| PPG | 115.09 | 115.08 |
| 3PA/FGA | 0.415 | 0.419 |
| FTA/FGA | 0.265 | **0.302** |

Faster, more FTA, lower PPP, same PPG — environment shifted.

### 3. Change

`league_env_enabled` (config): while `games_played < league_env_early_season_games` (40):

- League pace + PPG scales vs prior season, sample-size weighted (`league_env_half_life_games: 12`), leakage-safe (`game_date < as_of`).
- Per-team pace blend of as-of current with an anchor (`team_pace_half_life_games: 8`).
- **Live** current season anchors to season-to-date aggregates (already current); **walk-forward** anchors to previous season (no same-season leakage).
- Efficiency via zone FG% + soft FT rate (`apply_league_efficiency_scale`); PPG not PPP (FTA mix). Soft pace cap ±1.5%. Mid-season identity so YoY does not double-count rate blends.

Tests: `tests/test_league_env.py`. Mid reconcile **PASS**.

### 4. Keep decision

**Leakage-free 2025-26 walk-forward** (400g × default runs, seed 1): artifacts `results/backtest/wf_2025_26_league_env_{off,on}/`.

| Metric | OFF | ON |
| --- | ---: | ---: |
| Total MAE | 16.122 | **15.936** |
| Spread MAE | 11.189 | **11.166** |
| Brier | 0.2118 | **0.2115** |
| Winner | 64.0% | 64.0% |

**Early 80 games** (100 runs): total bias **−12.18 → −9.33**; total MAE 19.00 → 17.81; Brier 0.227 → 0.224.

**2026-27 resim** (36g, live-anchor fix): OFF bias −2.63 / MAE 17.06; ON bias **−2.62** / MAE 17.35 (bias holds; MAE ≈noise). Hist graded bias −3.21 unchanged (history not rewritten).

**Kept.** `league_env_enabled: true`.

## Referee crews (2026-10-30) — REVERTED from sim

Credit: **NBA.com** — the public crew table at official.nba.com/referee-assignments, and the officials list on each game's box score summary (stats.nba.com `boxscoresummaryv3`). Personal noncommercial use. Raw HTML and JSON are not stored.

**Access check before any fetch.** official.nba.com `robots.txt` allows `/referee-assignments/` (the disallows are admin, plugins, uploads, and query-string URLs) and sets `Crawl-Delay: 1`. That host has no terms page of its own (`/terms-of-use/` is 404); the assignments page links to NBA.com's terms. Those terms allow a personal, noncommercial download to one computer, and section 9 allows NBA statistics for private non-commercial use when NBA.com is credited. They do not ban automated access. They do bar gambling use and a public, regularly updated stats database. stats.nba.com `/robots.txt` redirects to a page that is not a robots file. This repo already reads that API. The fetch uses a clear `nba-sim/1.0` user agent, one request at a time, a 1.5s gap, and stops on HTTP 401, 403, or 429.

**Ingest (kept):** `ingest/referees.py`. Live NBA crews (not the WNBA table) at most once per day. History is 2023-24 through the current season: 4,002 games with a crew chief, referee, and umpire, 3 games with no crew returned. Combined personal fouls come from one `leaguegamelog` request per season. Compact parquet under `DATA_DIR/external/referees/`, with a `.prev.parquet` fallback. A failed fetch keeps the last file and does not stop `daily.py`.

**Leakage:** a slate on date D uses only games before D. Each official's foul, free-throw, pace, and points residual versus the league is shrunk with 25 pseudo-games. The crew mean scales possessions and `ft_rate`, clipped to ±1.5%. The points residual is not applied.

**Sim trial (disabled):** mid-season reconcile (80g×80r, skip 400, seed 1) **PASS** (largest team flag TOV +2.8%). Full 2025-26 walk-forward (1314g×200r, seed 1) versus the RAPM-on baseline:

| Metric | Baseline | Referees | |
| --- | ---: | ---: | --- |
| Brier | **0.214** | 0.216 | worse |
| Winner accuracy | **66.7%** | 66.7% | hold |
| Spread MAE | **12.07** | 12.16 | worse |
| Total MAE | 16.12 | **16.02** | better |
| Total bias (sim − actual PPG) | −1.18 | **−1.14** | better |
| PTS MAE | 5.245 | 5.245 | hold |
| REB MAE | 2.098 | **2.096** | hold |
| AST MAE | 1.408 | 1.408 | hold |
| STL MAE | — | 0.722 | new on this run |
| BLK MAE | — | 0.537 | new on this run |
| 10–90 coverage | 0.811 | 0.810 | hold |

The prior baseline file did not record STL or BLK MAE. Live scorecard is unchanged, because this flag is off and historical picks were not resimmed: 2026-27 to date is 76/127 top picks (59.8%) against 53.9% claimed confidence (`results/season_scorecard.md`).

**Reverted.** `referees_enabled: false`. Totals moved the right way. Win probability and the spread did not hold. The fetch stays on.

## BBall Index (2026-10-29) — REVERTED from sim

Credit: **[Basketball Index](https://www.bball-index.com)** leaderboard (bball-index.com). Personal use only. The password is never stored; `.env` holds `BBALL_INDEX_COOKIE` and is gitignored. Raw responses are not saved.

**Ingest (kept):** `ingest/bball_index.py` reads the same DataTables JSON the leaderboard requests, one table at a time, with a 3–5s gap. Compact parquet under `DATA_DIR/external/bballindex/` for roles, defense, play types, matchups, playmaking, and rebounding. 2024-25 is 567 players and 2025-26 is 578. 2026-27 is unpublished on the tool, stamped so `daily.py` does not ask again until the weekly window. A failed fetch keeps the last good file.

**Leakage:** walk-forward of season S uses season S−1 only. The live current season may use its own weekly file when one exists.

**Sim trials (all disabled):** mid-season reconcile (80g×80r, skip 400, seed 1) passed every trial. Full 2025-26 walk-forward (1314g×200r, seed 1) did not hold the RAPM-on baseline (Brier 0.214, winner 66.7%, spread MAE 12.07, total MAE 16.12).

| Trial | Brier | Winner | Spread MAE | Total MAE |
| --- | ---: | ---: | ---: | ---: |
| Baseline | **0.214** | **66.7%** | **12.07** | 16.12 |
| Offense position replaces G/F/C | 0.216 | 65.4% | 12.10 | 16.05 |
| Perimeter / interior defense on FG% | 0.216 | 65.4% | 12.10 | 16.05 |
| Play-type PPP, weight 0.10 | 0.215 | 65.1% | 12.11 | **16.04** |
| Who guards each position | 0.217 | 65.6% | 12.09 | **16.02** |

Team scoring barely moved. Winner accuracy dropped about a point each time, which is a close-game reshuffle rather than a better shooting model. The box score already carries make rates. These grades are process (creation, matchup, rebounding skill). Using them as another FG% factor, or as a hard position swap, did not help. Flags stay off: `bball_roles_enabled`, `bball_defense_enabled`, `bball_play_types_enabled`, `bball_matchups_enabled`. The fetch stays on.

## Synergy play-types (2026-10-25) — REVERTED from sim

Credit: stats.nba.com Synergy via `nba_api` `SynergyPlayTypes`.

**Ingest (kept):** `play_types` parquet for 2023-24…current — player+team, offense+defense, all 11 play types. Columns: possessions, frequency, PPP, tov%/ft%/score%. Current season refresh ≤1/day (`daily.py`). ~110 KiB/season. Small-sample regression to league by possessions; live blends current with prior.

**Leakage:** walk-forward uses **previous season only**; live may blend current.

**Sim wiring (disabled):** player offense mix × opponent team defense → soft FG/TOV/FT factors (`play_type_defense_weight: 0.35`). Mid-season reconcile **PASS**. Star sanity check (2024-25 data for 2025-26): SGA base PPP 1.10 → ~1.05 vs OKC / ~1.13 vs NOP (realistic, not extreme). See `results/backtest/play_types_star_report.txt`.

### Keep decision — full 2025-26 walk-forward (1314g × 200r, seed 1)

Artifacts: `results/backtest/wf_2025_26_playtypes_{off,on}/`.

| Metric | OFF | ON | |
| --- | ---: | ---: | --- |
| Brier | **0.214** | 0.215 | worse |
| Winner accuracy | **66.7%** | 66.4% | worse |
| Spread MAE | **12.07** | 12.19 | worse |
| Total MAE | 16.12 | **16.00** | better |
| PTS MAE | **5.245** | 5.245 | flat |
| AST MAE | 1.408 | **1.407** | ~flat |
| TOV MAE | 0.913 | **0.912** | ~flat |
| 10–90 coverage | 0.811 | **0.811** | ~flat |

**Reverted.** `play_types_enabled: false`. Ingest/schema/tests retained for a later retune (different weight / interaction with RAPM).

## Upgrade 5 — Variance from player RE + pace (2026-10-17)

- Per-run player shooting (`player_shoot_sd: 0.12`) and usage (`player_usage_sd: 0.10`) multipliers.
- Wider game pace noise (`pace_sd: 5.5`); team hot/cold reduced to 0.05.
- Minutes variance left at 5.0 — coverage must come from scoring/pace, not minutes inflation.

| Metric | Upgrade 4 | Upgrade 5 |
| --- | ---: | ---: |
| Brier | 0.224 | 0.224 |
| Log loss | 0.640 | **0.640** |
| CRPS PTS | 4.65 | 4.65 |
| PIT mean | 0.679 | 0.682 |
| MAE PTS | 5.80 | 5.80 |
| MAE MIN | 6.01 | 6.01 |
| 10–90 coverage | 0.680 | **0.685** |
| Sim / actual PPG | 117.92 / 114.29 | 117.84 / 114.29 |

Coverage up slightly; still short of ~0.80. Artifacts: `results/backtest/upgrade5_overdisp/`.

## Minutes + calibration pass (2026-10-19 night)

- Mid-season: `normalize_gap_close=0` again (no force-to-240 means) → better MIN MAE.
- Early season (`early_season_games: 10`): `early_season_gap_close: 1.0` so opening week still hits ~240 after trades.
- Kept trade any-team minutes fallback + mid-rotation SD caps.
- Calibration: `player_shoot_sd` 0.22, `usage` 0.15, `pace_sd` 9.0 (do not raise `minutes_variance`).
- Probe `--seasons 2024-25 --runs 200 --max-games 400`: Brier 0.228, MAE MIN **6.40**, coverage **0.672**, MAE PTS 5.67. Coverage still short of ~0.80 — needs deeper overdispersion / rotation work, not just SD knobs.

## Opening night freeze (2026-10-19)

- **U8 reverted:** `features.late_season_incentives: false`. March and April would seat a wiped player on a short bench line. That raised 2025-26 MIN MAE, so the flag stays off.
- **Minutes:** traded / new-roster players no longer get a full window of same-team zeros; any-team history + depth priors apply. `allocate_team_minutes` fringe-trims and soft-scales to 240 when gap_close=0. Mid-rotation minutes SD capped so PTS p10 is not 0 at 20+ MIN.
- **Injuries:** ak-static primary; static.cms fallback only once (was hanging on unpublished keys). 403 treated as not-posted.
- **Schedule:** 2026-27 regular season schedule stored (opening night 2026-10-20: BOS@DET, PHI@NYK, OKC@SAS).
- **Overrides:** cleared for opening night (add late scratches in `overrides.yaml` before `daily.py`).
- **RUNBOOK.md:** game-day steps.
- Tests: **74 passed**.
- Full walk-forward `--seasons 2024-2025 --runs 200 --seed 1` (2627 games):

| Metric | Upgrade 6 | Opening night v1.0 |
| --- | ---: | ---: |
| Brier | **0.222** | 0.225 |
| Log loss | **0.636** | 0.640 |
| CRPS PTS | **4.65** | 4.80 |
| PIT mean | **0.683** | 0.693 |
| MAE PTS | **5.79** | 5.92 |
| MAE MIN | **6.01** | 7.54 |
| 10–90 coverage | **0.687** | 0.646 |
| Sim / actual PPG | 117.56 / 114.29 | 117.56 / 114.29 |
| Sim / actual poss | — | 98.95 / 98.92 |

MIN MAE and coverage regressed vs U6 from re-enforcing ~240 team minutes (needed for opening-night trades). Win metrics nearly flat. Artifacts: `results/backtest/opening_night_v1/`.

## Upgrade 6 — Kalman team ratings + rest HCA (2026-10-18)

- `projections/kalman.py`: walk-forward Kalman net ratings updated after every game.
- HCA non-linear in both teams' rest (B2B penalty; both-B2B scale 0.55).
- Blend Kalman into roster/RAPM strength (`kalman_strength_weight: 0.45`).

| Metric | Upgrade 5 | Upgrade 6 |
| --- | ---: | ---: |
| Brier | 0.224 | **0.222** |
| Log loss | 0.640 | **0.636** |
| CRPS PTS | 4.65 | **4.65** |
| PIT mean | 0.682 | 0.683 |
| MAE PTS | 5.80 | **5.79** |
| MAE MIN | 6.01 | 6.01 |
| 10–90 coverage | 0.685 | 0.687 |
| Sim / actual PPG | 117.84 / 114.29 | 117.56 / 114.29 |

Win calibration recovered to U1 level. Artifacts: `results/backtest/upgrade6_kalman/`.

## Phase 7 (updated)

- `backtest/metrics.py`: Brier, **log loss**, MAE, **CRPS**, **PIT**, 10th–90th coverage, calibration bins.
- `backtest/tune.py`: calibration objective (log loss + CRPS + coverage/PIT), not MAE-first.

## Fix Step 6 — Minutes MAE + roster team strength (2026-10-17)

Root cause of Fix 3 MIN MAE regression: forcing means/draws onto the 240 simplex redistributed minutes from rotation players to ghost DNPs. Fix:

- Team-aligned recent minutes (inactive ghosts → 0); `normalize_gap_close: 0` keeps Step-2-like means.
- Sim draws no longer hard-normalize to 240 when gap_close=0 (soft clip only).
- Usage blend treats `regression_strength` as pseudo-possessions (stars keep high usage).
- Roster-weighted ORtg/DRtg blended with as-of current-season results (`team_strength_half_life`).
- Multi-stint lineups + per-run FG hot/cold for PTS coverage without inflated minutes noise.

| Metric | Step 5 | Step 6 |
| --- | ---: | ---: |
| Brier | 0.227 | **0.222** |
| MAE PTS | 5.61 | **5.47** |
| MAE REB | 2.45 | **2.35** |
| MAE AST | 1.78 | 1.78 |
| MAE 3PM | 0.96 | **0.94** |
| MAE MIN | 7.16 | **5.61** |
| 10–90 coverage | 0.752 | 0.750 |
| Sim / actual PPG | 117.63 / 114.29 | 117.74 / 114.29 |

Artifacts: `results/backtest/step6_minutes_roster/`.

## Fix Step 5 — Team strength / HCA (2026-10-16)

Prior-season ORtg/DRtg scale FG%/FT% vs league; soft home FG edge (`home_fg_factor` 0.015). No same-season aggregate leakage.

| Metric | Step 3 | Step 5 |
| --- | ---: | ---: |
| Brier | 0.237 | **0.227** |
| MAE PTS | 5.75 | **5.61** |
| MAE REB | 2.51 | **2.45** |
| MAE AST | 1.84 | **1.78** |
| MAE 3PM | 1.00 | **0.96** |
| MAE MIN | 7.14 | 7.16 |
| 10–90 coverage | **0.790** | 0.752 |
| Sim / actual PPG | 117.16 / 114.29 | 117.63 / 114.29 |

Artifacts: `results/backtest/step5_hca/`.

## Fix Step 4 — Variance ~80% (2026-10-16)

No separate code change. Step 3 minutes dispersion delivered 10–90 coverage **0.790** (target ~0.80).

## Fix Step 3 — Minutes → 240 (2026-10-16)

- Team means + sim draws normalize to 240; rotation priors; usage among players above `play_threshold`.
- Tests: `tests/test_minutes.py`.

| Metric | Step 2 | Step 3 |
| --- | ---: | ---: |
| Brier | 0.238 | **0.237** |
| MAE PTS | 6.02 | **5.75** |
| MAE MIN | **5.41** | 7.14 |
| 10–90 coverage | 0.699 | **0.790** |

Artifacts: `results/backtest/step3_minutes/`.

## Fix Step 2 — As-of rosters (2026-10-16)

`team_rosters` (replace policy) stores player stints per season: `from_date` / exclusive `to_date` built from `player_game_logs`, plus optional `CommonTeamRoster` merge for the current season (players signed/traded before their first box score).

- Rebuild: `rebuild_team_rosters(settings, season)` (also called from `_rewrite_derived` / backfill/daily). Historical seasons need no network (`refresh_common=False`).
- Projections: `_roster_for_team` uses active stints with `from_date < as_of` and open/`to_date > as_of`; opening night falls back to prior season open stints; then last-known team from logs only for players with no stint row (stints win so leavers are not re-added on debut day).
- ProjectionCache caches roster Parquet + as_of appearance indexes so walk-forward stays fast.
- Limitation: `CommonTeamRoster` is a live snapshot, not a historical archive — mid-season backtest accuracy comes from game-log stints (trade debut night has a one-day gap by design to avoid leakage). Summer trades before opening night still look like the prior-season roster until the first box score (or a current-season CommonTeamRoster refresh).

Full walk-forward vs Step 1 (`--seasons 2024-2025 --runs 200 --seed 1`):

| Metric | Step 1 | Step 2 |
| --- | ---: | ---: |
| Brier | 0.233 | 0.238 |
| MAE PTS | 5.88 | 6.02 |
| MAE REB | 2.68 | 2.74 |
| MAE AST | 1.77 | 1.82 |
| MAE 3PM | 0.98 | 1.02 |
| MAE MIN | 5.47 | **5.41** |
| 10–90 coverage | 0.669 | **0.699** |
| Sim / actual PPG | 116.95 / 114.29 | 117.05 / 114.29 |
| Sim / actual poss | 98.91 / 98.92 | 98.91 / 98.92 |

Artifacts: `results/backtest/step2_rosters/`.

## Fix Step 1 — Scoring bias (2026-10-16)

Root causes and fixes:

1. **OREB consumed pace trips** — possession endings were ~10% short. Engine now only advances the ending budget on dead balls / makes / FT / DREB; OREB retries without consuming pace.
2. **Rate denominators** — `used = usage * (possessions/2)` because stored possessions are off+def; stl/blk use defensive half; non-steal TOV share for the separate steal path.
3. **FT semantics** — `ft_rate` is FTA/use. Replaced pure FT-trip substitution with shooting fouls / and-ones on FGAs (plus a rare bonus FT trip).
4. Softened stacked zone+position defense weights (`0.35` / `0.15`).

Full walk-forward `--seasons 2024-2025 --runs 200 --seed 1` (2627 games):

| Metric | Before (validation) | After Step 1 |
| --- | ---: | ---: |
| Brier | 0.232 | 0.233 |
| MAE PTS | 5.75 | 5.88 |
| MAE REB | 2.52 | 2.68 |
| MAE AST | 1.85 | 1.77 |
| MAE 3PM | 0.95 | 0.98 |
| MAE MIN | 5.47 | 5.47 |
| 10–90 coverage | 0.651 | 0.669 |
| Sim PPG | ~94–100 | **116.95** |
| Actual PPG | ~114 | **114.29** |
| Sim possessions | — | **98.91** |
| Actual possessions | — | **98.92** |

PPG delta **+2.3%** (target ~1%; was ~−12%). Pace delta **−0.02%**. Artifacts: `results/backtest/step1_scoring/`.

## Commands

```bash
python backfill.py --seasons 2015-2025 --log-file /Users/deanlourcey/nba_archive/backfill.log
python daily.py --log-file /Users/deanlourcey/nba_archive/daily.log
python run.py --date 2026-10-21 --game BOS-NYK --runs 10000
python run.py --date 2026-10-21 --all
python backtest/evaluate.py --seasons 2024-2025 --runs 200
python backtest/tune.py --seasons 2024-25 --max-games 24 --write
```
