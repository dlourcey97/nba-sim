# Research cycle — 2026-12-03

Branch `unvalidated-nov`. The role-weight keep test had already finished, and the injury watch was left on its launchd schedule. Neither job was stopped, restarted, or run again.

The graded card is 2026-27 through 2026-12-02: 294 games in `prediction_history`, plus the 1,000-sim walk-forwards cited in `PROGRESS.md`. A positive difference below is the variant minus the baseline, so positive is worse.

## Phase 1 — Weak spots, ranked by what they cost

### 1. Prop picks lose to the market

158 graded edge and lean rows hit 74/158 (46.8%) against a claimed 64.9%. The no-vig market on those same sides has Brier 0.247. Ours is 0.278. The Brier-minimizing weight on our probability, in `w * model + (1 - w) * market`, is 0.00. A negative weight does not beat zero on this sample. The market is sharper, and our number is not an incremental forecast.

By the scorecard: assists 47/87 against a claimed 64%, points 11/30 against 62%, rebounds 14/38 against 67%. When we claim 57% the hit rate is 42% (n=57). When we claim 64% it is 49% (n=70). When we claim 77% it is 47% (n=15). Closing line value on the scorecard is +0.05 points, and 3 of 19 closes moved toward the play.

Mechanism: the card bets the side where the sim disagrees with DraftKings, then publishes the sim's probability. That probability is overconfident, and the disagreement is not information the market lacks. This is the largest betting-value leak. It does not move spread or total MAE. It decides whether a published edge is real.

### 2. The total, and the winner, lagged a scoring drop

Season to date the total bias is +0.92 and winners are 64.6% (Brier 0.219, spread MAE 11.51). From 2026-11-18, 104 games: predicted total 227.2 against an actual 220.5, bias +6.70, MAE 16.02, winners 54.8%, Brier 0.250. The previous 190 games were bias −1.74, winners 70.0%, Brier 0.203. The last 14 days (92 games) are bias +7.00 and winners 55.4%. Spread MAE improved over that stretch, 11.86 to 10.86, so the winner drop is not a larger margin error.

Home bias from November 18 is +3.76 and away bias is +2.94. Both sides are high. Weekly actual totals fell from the mid-220s to about 220 while the forecast stayed near 227.

| Week of | Games | Actual total | Predicted | Bias | Winners | Brier |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-10-19 | 40 | 230.5 | 227.2 | −3.33 | 65.0% | 0.210 |
| 2026-10-26 | 46 | 225.3 | 224.3 | −1.04 | 73.9% | 0.187 |
| 2026-11-02 | 54 | 225.4 | 224.2 | −1.21 | 70.4% | 0.213 |
| 2026-11-09 | 37 | 228.3 | 226.9 | −1.45 | 78.4% | 0.172 |
| 2026-11-16 | 46 | 222.8 | 227.0 | +4.11 | 47.8% | 0.271 |
| 2026-11-23 | 48 | 220.1 | 227.2 | +7.05 | 58.3% | 0.235 |
| 2026-11-30 | 23 | 219.6 | 225.6 | +5.99 | 56.5% | 0.257 |

Mechanism: the published total is each team's last eight game-totals, half-shrunk toward that team's season and the league. A league-wide drop stays half-attached to the hotter season average. Recomputing that environment on team results, the November 18 window is bias +4.84 (n=112), not the full +6.70 stored on the card, so the card is the environment lag plus whatever else was added that night (the injury total shift is on). A correction that chases the recent error fails the full-season test. See Phase 5.

### 3. Fringe minutes, mostly false zeros

439 player-games with a minute median under 2: predicted mean 1.09, actual mean 9.41, actual median 6.88, 94.1% played at least a minute. Mean absolute error is 8.44 on the mean and 9.11 on the median. That bin is 6.8% of graded players and 11.4% of all minute absolute error. The next bin, median 2 to 8 (n=423), is predicted 5.02 against an actual 9.58.

The extreme cell, predicted mean under 2 and played 15 or more, is 99 players and 6.0% of minute absolute error (2,114 of 35,134). Seventy-four of the 99 are on or before October 28. The scorecard's Dunks comparison says those early sims did not yet have the minutes file: on 2,080 matched players the engine's minute MAE is 6.52, Dunks is 4.53, and the blend is 5.04. The later 25 are returns and call-ups, not opening-week rookies:

| Date | Player | Predicted minutes | Actual |
| --- | --- | ---: | ---: |
| 2026-11-23 | Brandon Ingram | 0.0 | 27.5 |
| 2026-11-29 | Ja Morant | 0.0 | 28.0 |
| 2026-12-01 | Ja Morant | 0.0 | 28.5 |
| 2026-11-20 | Nikola Vučević | 1.2 | 23.1 |
| 2026-11-30 | Bryce McGowens | 0.9 | 34.1 |
| 2026-12-02 | Kobe Sanders | 1.4 | 30.2 |

The other direction is small. Projected median at least 8 and a true zero is 25 player-games. The 2025-26 walk-forward in `PROGRESS.md` still shows the old pattern at scale (about 6,500 "projected 8+, did not play" and about 4,000 "projected under 0.5, played 8+"). The live card's damage is the false zero.

Mechanism: `naive_last10` ignores nights with zero minutes, so a base is the last nights he played. The Dunks fallback that would replace a zero only fires when the mean is already 0, and the 0.7-minute rookies miss it. `_hold_side_total` then scales the side back to the pre-blend minute total, which gives a raised player back. Players with no regular-season minute, and veterans the report still has at zero, stay near zero and then play a full game.

For the 746 low-minute player-games that have a prior appearance in the card, the last five actual minutes have MAE 4.98 against the sim mean's 6.91. Last game alone is 5.52. On everyone with five prior card games (n=4,188), last-five MAE is 4.66 against the sim's 5.16.

### 4. Star bust tail is mostly closed; the next tier is still light

On the graded 2026-27 card a star is a predicted points mean of at least 20 and a minute median of at least 28 (n=308). Predicted mean 23.95, actual 24.33, bias −0.38. Points MAE 7.42. Share under half the median: 5.8%. Share under the published 10th percentile: 4.5%, against a nominal 10%. Share inside the 10th–90th band: 90.6%, against an 80% target. The live mean is no longer short. The published left tail is still about twice as fat as the games, which makes a star under look safer than it is.

The 1,000-sim 2025-26 shot-share run, before lineup presence and the later rate changes, was a different model: star mean 18.48 against 22.19, bust rate 0.320 against an actual 0.084. That run is why the bust tail is still on the list. It is not what the current card's star means show.

Starters below that star cut (minute median at least 24, n=2,209): points mean 13.04 against 14.84, bias −1.79, and 61.9% finish above the points median. The 24–32 minute bin is 36.8% of all points absolute error, and those minutes are 1.44 light (27.87 against 29.32). About a minute of the points gap is minutes. The rest is rate. Rotation players (minute median 12 to 24) finish above the assist median only 40.4% of the time.

### 5. Role changes move halfway

On 2,998 player-games with eight prior appearances, when the last five minutes are 4 to 8 above the season average (n=206) the projection is 2.32 minutes under that recent rate and 2.96 above the season base. An 8-minute-or-more jump (n=17) is 5.74 under the new rate. After a shift of at least 6 minutes, the projection stays about 2 minutes under the new level for the next several games on the way up, and 1.5 to 2.5 above it on the way down.

The role-weight rule (70% on the last five when the gap is at least 4 minutes, and a shorter usage prior when usage has moved by 0.03) already has a keep-rule result. 2025-26, 1,314 games: Brier −0.0005 (−0.0012 to +0.0002), spread +0.001 (−0.048 to +0.051), total +0.013 (−0.032 to +0.057). The 2024-25 holdout is the same shape, all three intervals covering zero. It does not move the game. It was aimed at this minute lag. The working tree has the flag on. This cycle did not turn it, and did not rerun it.

### 6. Same-player stats move together

For players with a minute median of at least 16 (n=4,659), the correlation of (actual − predicted mean) is 0.31 for points and rebounds, 0.19 for points and assists, 0.22 for rebounds and assists, and 0.53 for minutes and points. For a minute median of at least 20 (n=3,615), both the points median and the assist median are cleared together 29.7% of the time. Independence of the two marginals says 26.5%. Points and rebounds: 35.4% against 30.2%. Given an assist over, the points-over rate is 65.7%; given an assist under, it is 52.6%.

One parlay is on the card, 2 of 3 legs, a miss. Pricing the legs as independent is a few points of probability off. That is smaller than the 18-point single-leg miss in item 1. It starts to matter after the single leg is calibrated.

### What is not on this list

Season spread MAE is 11.51 and did not get worse in the cold scoring stretch. Double-doubles hit 44.0% against a claimed 40.9%. Confident range picks hit 64.2% against a claimed 61.7% (249/388). Those ranges are calibrated. The edge card is the one that is not.

## Phase 2 — Research questions

**Props against the market**

- On a walk-forward of graded props, what weight on the sim, in probability and in log-odds, minimizes Brier against the no-vig close, and does any positive weight beat the market alone?
- After the sim probability is recalibrated, does it still add likelihood once the market log-odds are in the same regression?
- Which stat, tier, and timing (first number versus a moved number) is the only place the sim's rank order beats the market's?

**Totals lag**

- How fast should a league scoring level update when every team's last eight games have moved the same direction, and what shrinkage keeps a quiet season from being dragged around?
- Is the November winner drop the total lag, or a separate failure to pick the right side when the margin error got smaller?
- Do home and away scoring fall together often enough, in 2022-23 through 2025-26, that a league residual would have helped those seasons too?

**Fringe minutes**

- How do published models separate "plays at all" from "minutes if he plays," and what do they use for a player with no regular-season minute?
- When an external minutes number exists and ours is under two, how should the team minute total be rebuilt so the new player is not scaled back to zero?
- For a veteran whose recent log is empty because he was out, which pre-absence games should set the return line, and how many missed games should count as zeros?

**Star tail and the next tier**

- Why is the published 10th percentile of star points still a 5% event, and which draw (lineup, shooting, minutes) puts that mass there on the current engine?
- Why do starters below the star cut finish 1.8 points above their mean, and how much of that is the 1.4 missing minutes?
- What coverage, by role, would a conformal shift of the stored percentiles have produced without touching the game total?

**Role lag**

- How many games does a minutes model need before a four-minute role change is mostly in the forecast, and does including missed team games as zeros shorten that?
- Does the role-weight rule that was noise on Brier, spread, and total still cut player minute MAE on the players it is allowed to move?

**Linked stats**

- For a same-player points-and-assists parlay, how far is the sim's joint from the product of the marginals, and from the realized joint?
- Does a copula fit on residual ranks change a parlay price by enough to matter once the marginals are calibrated to the market?

## Phase 3 — Sources

Only pieces that were opened are listed. Each one says what we have and which weakness it speaks to.

**William Benter (1994). Computer Based Horse Race Handicapping and Wagering Systems: A Report.**
https://ryansbrill.com/pdf/statistics_in_sports_papers/Horse_Race_Betting_Benter1994.pdf

The fundamental model's probabilities are biased toward being too sure, and the actual win rate sits between the model and the public. A second logit uses the log of the out-of-sample model probability and the log of the public probability. The two coefficients are the relative correctness of each. The model is judged by how much the combined likelihood beats the public alone, on races that were not used to fit the fundamental model.

Needs out-of-sample model probabilities, the price that was available, and the result. We have that on 158 graded props (model probability, no-vig DraftKings, hit, and a close on a minority). This is the direct fix for weakness 1. The test in Phase 5 is this regression.

**Xiaoqian Wang, Rob J. Hyndman, Feng Li, and Yanfei Kang (2022). Forecast combinations: an over 50-year review.** arXiv:2205.04216.
https://arxiv.org/html/2205.04216

Combining forecasts beats picking one model when the pieces carry different information. The Bates-Granger weight is inverse to each forecast's error variance. Estimated weights are noisy, and a simple average often wins ("the combination puzzle"). Weights should be checked out of sample.

Needs a history of forecast errors for each source. We have model and market errors on the graded card, and environment-total errors on every past game. This is the reason a blend is allowed to put zero weight on us, and the reason not to fit a clever weight on the same games we score.

**J. M. Bates and C. W. J. Granger (1969). The Combination of Forecasts.** Operational Research Quarterly.
https://doi.org/10.1057/jors.1969.103

Two forecasts of the same series, weighted by their past errors, can have a smaller squared error than either one. The abstract is what was read; the review above restates the weight formula that was used as the template.

**Tilmann Gneiting, Fadoua Balabdaoui, and Adrian E. Raftery (2007). Probabilistic Forecasts, Calibration and Sharpness.** Journal of the Royal Statistical Society B, 69(2).
https://doi.org/10.1111/j.1467-9868.2007.00587.x

A probabilistic forecast should be calibrated and, given that, as sharp as possible. They separate probabilistic calibration (the probability integral transform should be uniform) from sharpness (how tight the distribution is). Wind-speed ensembles are the worked example.

Needs the full predictive distribution and the outcome. We store percentiles, not the draws, which is enough to see that star points land below p10 only 4.5% of the time and that 10–90 coverage is 86% instead of 80%. This is weakness 4: the distributions are too wide, not biased at the mean.

**Yaniv Romano, Evan Patterson, and Emmanuel J. Candès (2019). Conformalized Quantile Regression.** NeurIPS. arXiv:1905.03222.
https://arxiv.org/abs/1905.03222

Fit a lower and upper quantile, then add a calibration-set correction so the interval covers at the claimed rate in finite samples, without a distributional assumption. Intervals can be shorter than a single global conformal band because the quantile model already tracks heteroscedasticity.

Needs exchangeable pairs of features and outcomes, split into fit and calibration. We have walk-forward player percentiles and actuals for 2026-27, and older calibration files from the November 17 engine. A conformal shift would pull star p10 up and fringe p90 down. It would not create betting edge by itself. The November 17 files are the pre-presence engine, so a map fit there should not be applied to today's card.

**Gabriel Calvo, Francisco Palmí-Perales, Carmen Armero, and Virgilio Gómez-Rubio (2026). Longitudinal Bayesian networks for assessing team performance in the National Basketball Association.** arXiv:2608.09824.
https://arxiv.org/html/2608.09824

Minutes are a zero-inflated Poisson: if the player is unavailable the minutes are zero, and if he is available they are Poisson with a player random effect. Availability, minutes, fouls, and shot makes are nodes in one longitudinal network, fit on the 2005-06 76ers.

Needs a participation indicator and minutes per player-game. We have minutes, and missed team games can be built from the roster and the schedule (the logs themselves almost never store a zero: 2 zero-minute rows in 28,596 for 2025-26). This is the model class for weakness 3. Our engine already splits play probability from conditional minutes. The live failures are a conditional mean near 1 minute, not a coin flip on top of a real minute line.

**L1 minute-share persistence (public note, Evan Zamir).**
https://evanz.github.io/nba-lineup-model/rotation-models/l1-minute-share-persistence/

The baseline forecast of a player's share of team minutes is last game's share, including a zero when he did not play. Copying the previous allocation misses about 20% of the minute mass (total variation about 0.20) in both 2024-25 and 2025-26, and a player who plays after a zero share makes the cross-entropy infinite. That is the cold-start failure, on purpose.

Needs consecutive team-games and who played. We have that. On our card, last game already beats the sim for players we project under 8 minutes (MAE 5.52 against 6.91), and the last five do better (4.98). The note is the argument for treating a zero as information instead of dropping it.

**HockeyViz, Model Description: Magnus 2.**
https://hockeyviz.com/txt/magnus2

A player's probability of being in the lineup is proportional to his ice time over the past two seasons. Prospects with no history stay out unless a short list puts them in. Injured players are removed. Goalie shares are set by hand, about 70% for a starter.

Needs a multi-season minutes history and an injury list. We have both, plus a preseason log and an EPM minutes file for 2026-27 only. The opening-week rookies at 0.7 minutes are the case this handles with an external prior, which our fallback only applies when the mean is already exactly zero.

**Mark E. Glickman (1999). Parameter Estimation in Large Dynamic Paired Comparison Experiments.** Journal of the Royal Statistical Society C, 48(3).
https://doi.org/10.1111/1467-9876.00159

Abilities in a Bradley-Terry model move over time. The update is a non-iterative filter in the Kalman family: uncertainty grows between events and shrinks when a result arrives. Built for chess and tennis ratings, and the introduction points at team sports.

Needs a sequence of paired results. We already shrink team nets and have a Kalman blend for strength. The same state-space idea is the natural model for a league scoring level. Phase 5 is the small version of it (a shrunk residual), and it did not earn a turn-on.

**Georgi Boshnakov, Tarak Kharrat, and Ian McHale (2017). A Bivariate Weibull Count Model for Forecasting Association Football Scores.** International Journal of Forecasting, 33(2).
https://doi.org/10.1016/j.ijforecast.2016.11.006

Goals are a Weibull count, and a copula ties the two teams so the joint is not the product of the marginals. Frank's copula fit their matches. They score calibration and a Kelly bet on the result and the total.

Needs the two margins and a dependence parameter. We have residual ranks for points, rebounds, and assists, and the sim already draws them in one possession loop, so the sim joint is available on a fresh run. The stored history only has percentiles, which is why the dependence above is measured on outcomes rather than on saved draws. This is weakness 6.

**Soundouss Messoudi, Sébastien Destercke, and Sylvain Rousseau (2021). Copula-based conformal prediction for Multi-Target Regression.** arXiv:2101.12002.
https://arxiv.org/abs/2101.12002

A copula on conformity scores gives a joint prediction region for several outcomes at once, with a finite-sample coverage claim. The marginal intervals stay valid and the joint stops assuming independence.

Needs paired multivariate outcomes. We have points, rebounds, and assists on the same player-game. This is the calibration version of the football copula, aimed at parlays rather than at a new simulator.

## Phase 4 — Fixes, ranked

| Weakness | Method | Source | Data we have | Effort | Expected impact | Risk |
| --- | --- | --- | --- | --- | --- | --- |
| Props lose to the market | Benter second-stage logit; keep only if the blend beats both | Benter 1994; Wang et al. 2022 | 158 graded props | Small. Built this cycle | Stops publishing 65% when the truth is the market. Does not create edge | Low. The test can say the weight is zero, which it did |
| Totals lag a league drop | Subtract a shrunk recent environment error (local-level residual) | Glickman 1999, as a state update; the environment code we already run | Team results, every season since 2015-16 | Small. Built this cycle | Would have cut the November bias. Full-season MAE did not move enough, and the quiet seasons got worse | Medium. Chasing a two-week regime. Tested, not kept |
| Fringe false zeros | Zero-inflated minutes: availability, then minutes given availability, and a prior when there is no log | Calvo et al. 2026; Magnus lineup note | Logs, rosters, injury report. EPM and preseason exist for 2026-27 only | Large. Earlier fringe floors failed the starter-share guardrail | The under-2 bin is 9 minutes off. Opening week is a big piece of it and partly a file-timing issue | High. Giving those minutes back has taken them from starters before |
| Fringe, narrower | Treat a mean under 3 like a zero for the Dunks fallback, and do not scale that player back | Dunks blend already in the tree; L1 persistence | Same-day minutes file, when it exists before tip | Medium | Catches the 0.7-minute players the exact-zero rule misses | The 2024-25 and 2025-26 walk-forwards have no Dunks file, so the keep rule cannot see it |
| Star tail too wide | Conformal shift of the stored percentiles, by role | Romano et al. 2019; Gneiting et al. 2007 | 2026-27 percentiles. Older calibration files are the previous engine | Medium, no new sims if we only move published percentiles | Pulls 90% coverage toward 80% and a star p10 toward a real 10% event | A map fit on the old engine would re-open a mean gap the live card has closed |
| Next-tier points −1.8 | Give the minute back (1.4 of it) before touching shot share | The minute bins in Phase 1 | Live card | Medium, and it is a sim change | About 2 points on 2,209 player-games | Shot-share and make-rate tries already moved the holdout spread the wrong way |
| Role lag | Last five at 70% when the gap is at least 4 minutes | Already built. L1 persistence is the stronger version | Done. Keep test finished | None left for the game metrics | Game metrics were noise. Player minutes may still move | Turning it on does not fix the false zeros, which have no five-game sample |
| Parlays | Copula on residual ranks, or read the joint off a fresh sim | Boshnakov et al. 2017; Messoudi et al. 2021 | One graded parlay. Sim can redraw joints | Medium | About 3 points of probability on a two-leg same-player parlay | Useless until single legs are calibrated. One parlay cannot confirm it |
| Winner drop separate from the total | Check side-picking in the low-scoring weeks against the margin model | Gneiting calibration, applied to win probability | Game rows | Small diagnostic | Spread got better while winners went to 55%. Worth a look before another margin feature | May just be the same two weeks |

The two that were built are the first two rows. They are the ones with a finished test that does not need a new 1,000-sim possession run, and the literature says how to score them. The fringe zero-inflated model is the larger accuracy gap and the worse engineering risk. It is first in the queue.

## Phase 5 — What was built, and the verdicts

Both flags default off. Nothing in the possession sim changed.

### League total bias — not kept

`projections/environment.py` can subtract the shrunk error of the last 12 unadjusted environment forecasts, with 12 pseudo-games of zero so a short streak cannot move the total by the full error. `context.league_total_bias` turns it on. It is off. The test is `scripts/league_bias_keep.py`. It does not redraw possessions. Margin and win probability are identical on the two sides, so Brier and spread differences are exactly zero. Total MAE is the comparison. Difference is variant minus baseline. Seed 1, 10,000 bootstrap draws.

| Season | Games | Baseline MAE | Variant MAE | Difference (95% interval) | Bias, base to variant |
| --- | ---: | ---: | ---: | --- | --- |
| 2022-23 | 1,241 | 14.84 | 14.95 | +0.12 (−0.03 to +0.26) | −0.46 to −0.18 |
| 2023-24 | 1,237 | 15.00 | 14.86 | −0.14 (−0.32 to +0.04) | +1.21 to +0.65 |
| 2025-26 | 1,237 | 15.26 | 15.21 | −0.05 (−0.23 to +0.13) | +1.28 to +0.68 |
| 2024-25 holdout | 1,236 | 14.95 | 15.05 | +0.10 (−0.04 to +0.25) | −0.02 to +0.02 |
| 2026-27 | 244 | 15.19 | 15.28 | +0.09 (−0.29 to +0.45) | +2.27 to +1.02 |

No interval lies entirely on the worse side, and none lies entirely on the better side. The season we would project (2025-26) is 0.05 better and the holdout is 0.10 worse, both inside the noise. The live season, which is the one with the +7 recent bias, gets slightly worse over the full sample because the early weeks were already unbiased and the correction adds noise there. The November window alone does improve (environment MAE 15.96 to about 15.6 in the screen), and that is not enough to pay for the rest of the year. The flag stays off.

### Benter blend — not kept

`outputs/benter.py` combines the log of our probability with the log of the market. `select_plays` uses it only when `features.benter_blend` is set. It is not set. `scripts/benter_eval.py` refits the two weights on every earlier graded play and scores the next one, starting at the 41st play so the fit has a sample.

Out of sample, 118 plays from 2026-11-18 through 2026-12-02:

| Forecast | Hit rate | Claimed probability | Brier |
| --- | ---: | ---: | ---: |
| Raw model | 45.8% | 63.4% | 0.267 |
| Blend | 45.8% | 50.1% | 0.249 |
| Market | 45.8% | 48.1% | 0.244 |

The hit rate is the same row of bets. Only the claimed probability changes. Median weight on the model is 0. Mean weight is 0.03. The blend is better calibrated than the raw 63% and still worse than the market. Closing line value on the 11 out-of-sample closes in that script is −0.18. The scorecard's full-card closing line value is +0.05 on 19 closes, with 3 moving toward the play. Either way it is not a positive edge on 50 closes, and a probability rewrite does not move the number. The flag stays off. The card stays paper.

### Queue, for approval

1. Zero-inflated minutes for a healthy player whose mean is under 3, with an external or preseason prior when he has fewer than three team games, and without scaling him back to the old team total. Test the starter-share guardrail before any full-season sim. Dunks and preseason files do not cover 2024-25 or 2025-26, so that part cannot be the keep-rule proof.
2. Count missed team games as zeros in the recent minute window, so a player leaving the rotation is not forecast from the last night he played. This one does exist in the historical seasons and can take a real keep-rule run.
3. A conformal shift of published percentiles, fit on the current engine, so a star's 10th percentile is a 10% event. Do not fit it on the November 17 calibration files.
4. The −1.8 point bias on starters who are not the usage stars, after the minute piece of it is separated from the rate piece.
5. A copula, or the sim's own joint, for same-player parlays. One graded parlay is not a test. Do this after single-leg probabilities are honest.
6. A separate look at why winners fell to 55% while spread MAE improved. Do not add another margin feature until that split is clear.

Role weight is not in this queue. Its keep test already finished, and the game metrics were noise.
