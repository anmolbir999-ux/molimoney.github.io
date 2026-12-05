# Moli Trader – critical fixes and reliability upgrade (2026-12-05)

**Scope:** correctness, trustworthy backtesting, prediction accountability, then speed. No new trading features, no broker code, nothing changes production rules automatically. Restore point before the work: commit `f506228` (main).

**Data used for every number below:** this cloud session's test cache:
- **Markets:** India, USA and Japan.
- **Stocks:** 10 each (today's largest).
- **Prices:** Yahoo daily up to 2026-11-27.

**Not checked:** the user's own records (`moli-records-2026-12-04`, with 1,103 / 1,300 runs, Brain −0.60% over 8,861 trades, 153 flagged symbols, the error log, GPU 7.7×) never reached this session. Every number from those records is **unverified** here.

Labels: **verified** = measured here. **estimate** = calculated from measured numbers with a stated assumption. **unverified** = not checked.

---

## 1. Problems discovered

| # | Problem | Severity | Evidence (verified unless marked) |
|---|---|---|---|
| 1 | **Live and backtests ran different strategies.** There were three copies of the cone rules. | High | Live: took profit at whatever live price it first saw, filled queued orders at the first live price rather than the open, skipped "learned" bad setups, used the full trend model (trend '?' when it could not be fitted). Training: none of that (`applyLessons=false`). `rule-lab.js`: a third, hand-copied version. |
| 2 | **Benchmarks were not on the same basis.** | Critical | Brain got dividends; cone and "hold all" did not. Hold paid 0.3% costs in training, nothing in rule-lab or live. Index return was price-only but never labelled as such. Exposure, turnover, annual return, average win/loss and open-vs-closed profit were not reported. |
| 3 | **The cone account is out of the market ~40% of the time, and its timing also loses.** | Critical | Holds stocks 54–62% of the time. 72% of exits are the forced 40-session sale, and re-entry needs a fresh Buy call. Validation years: cone +10.7%/yr vs hold +27.8%/yr. Per market, the cone is below "hold × its exposure" (**estimate**): India 6.2 vs 9.1, USA 18.5 vs 30.2, Japan 7.3 vs 13.5. So the gap is more than the time out of the market: the entries and exits themselves cost money. |
| 4 | **Validation could pass ideas by luck.** R002 was such a case. | High | 2 fixed "unseen" windows per market, reused by every idea in every cycle. No sealed final test. No correction for the number of ideas tried. Under the new test, R002 (hold 60) is **rejected**: +0.44 pts/yr, better in only 50% of validation years, luck test 31%. |
| 5 | **Predictions have no measurable skill.** | High | 4,227 matured training predictions (10% sample): Buy calls rose 57.6% of the time vs a 57.8% base rate at 20 sessions. Sell calls were right 39.3%, worse than the inverse of the base rate. "Lean down" was right 46.1% at 5 sessions. Per market the Buy edge is −1.0 to +0.1 pts. The cone holds 88.7% (target ~90%), so the *range* is calibrated but the *direction* is not. Lab ML: AUC 0.48–0.53. |
| 6 | **Mistake memory is narrow, and its log wording overstated it.** | Medium | The brain remembers a mistake only for the same stock + strategy + warning signs. Market-wide "avoid when…" rules exist (`updateRules`) but need 12+ trades. `mistakes.txt` said "will not repeat this setup" for every entry. The cone "skip setup" lessons need 40 trades in one setup, so they never trigger inside a test window: they **cannot be validated by backtest** (R011 "no lessons" = identical results). |
| 7 | **`predictAt` slowness.** | Medium | ~60 ms per stock-day (11,500-bar history), because every indicator was recomputed for each day. A full 14-market learning cycle would take 6+ h. |
| 8 | **Survivorship bias.** | High (unfixable with Yahoo) | Training uses today's top 25 stocks, which inflates hold and every long strategy. Delisted companies are missing. Not fixed: needs historical index membership. India has partial Nifty-50 history in the engine (`inNifty50`), not yet used by the PC trainer. |
| 9 | **A failed or interrupted training run could leave half results.** | Low | A paused or stopped run was still recorded with the trades up to that point. |

## 2. Problems fixed

- **(1) One strategy everywhere.** `pc/cone.js` now holds the rules and the account, and live, training and the rule tester all call it.
  - Live fills queued orders at **today's open** (from the first 5-minute bar), the price the backtests use. The brain account fills at the open too.
  - The take-profit is a **limit order at the cone's top edge**: it fills at the edge, or at the open if the stock opens above it. Live checks the day's high so far; backtests check the day's high.
  - Dividends are paid to held stocks, once per ex-date.
  - Live predictions fall back to the trend-now state instead of '?'.
  - Backtests apply "lessons" learned only from earlier trades in the same test (no look-ahead).
  - Test: a live-style day-by-day run, with the state saved and reloaded each day and the intraday check before the close, produces **exactly** the same trades as the backtest replay.
- **(2) One measurement basis** (`pc/metrics.js`, basis `v2`):
  - Accounts and hold use total return with the same costs; open positions are valued at the last close; the index is labelled "price index".
  - New measures: annual return, exposure ("in stocks"), turnover, average win and loss, profit factor, closed vs open P&L, costs, dividends.
  - Old and new training runs are kept apart in the report and on the page.
- **(3) Measured and made visible:** "in stocks %" and "hold at the same exposure (estimate)" appear in the report, `training_runs.txt`, the Overview page and the learning report, per market. The fixes themselves are research candidates (below), not production changes.
- **(4) Validation scheme 2** (`learning.py`):
  - Three separate periods of one-year, non-overlapping windows: training 2006–14, validation 2015–20, final test 2021–now (sealed).
  - Ideas are mined only from trades that started before 2015.
  - Validation needs all of: +0.5 pt/yr, better in ≥ 60% of years, max fall not worse by > 2 pts, and a resampling test with p < 0.05 ÷ (ideas ever tried).
  - The final test runs once per candidate that passed validation.
  - Scheme-1 decisions are labelled "(old test)" on the page.
- **(5) Prediction accountability:**
  - `prediction_results.txt` now records the cone's middle, the error vs the middle, the stock's trend, the index's trend at prediction time, and the scoring date.
  - The new `prediction_accuracy.txt` (daily, Records → Prediction accuracy) shows matured predictions only, against the base rate, at 5/10/20 sessions, by market, by stock and by market condition, plus the count still waiting.
- **(6) Honest wording:** brain-memory lines now say "this stock + strategy is skipped when the same warning signs return (other stocks are not affected)".
- **(7) Speed:** `E.predictSeries` gives exactly what `predictAt` gives, about 200× faster (identical on 1,995 real stock-days, plus a test). It is used by training, the rule tester and live catch-up.
- **(9)** An interrupted training run is now discarded, not recorded.

## 3. Files changed

| File | Why |
|---|---|
| `pc/cone.js` (new) | The single cone strategy: rules, fills, cone limit order, dividends, lessons, replay |
| `pc/metrics.js` (new) | One measurement basis for accounts and benchmarks |
| `pc/moli-pc.js` | Uses the above live, in training and in reports. Fills at the open; intraday cone limit and dividends. Training via `predictSeries` + `Cone.simulate`, no half-recorded runs. New `training_runs.txt` and `prediction_results.txt` columns. Basis-v2 stats kept apart. Report tables with exposure and falls. Daily `prediction_accuracy.txt`. Honest memory wording. |
| `app/web/engine.js` | `predictSeries` (fast, identical). `trendFallback` option for the PC trader (the phone app is unchanged) |
| `pc/lab/rule-lab.js` | Now a thin wrapper around `cone.js` + `metrics.js`. Hold and index on the same dates. Exposure, turnover, exit reasons |
| `pc/lab/learning.py` | Validation scheme 2, audit candidates, per-market table, full metrics tables, sealed final test |
| `pc/review.js` | `predictionAccuracy()`. Rule versions counted as confirmed / not confirmed |
| `pc/ui.html` | Exposure sentence on the Overview, "Index (price only)", Prediction accuracy tab, rule-version table for scheme 2 |
| `pc/tests/run.js`, `pc/lab/tests/test_lab.py` | New tests (below) |
| `pc/README.txt`, `pc/lab/README.txt`, `handoff/MOLI_TRADER_HANDOFF.md` | Docs |

## 4–5. Tests executed

| Suite | Result |
|---|---|
| `node --test pc/tests/run.js` | **13 / 13 pass.** New: `predictSeries` = `predictAt`; live day-by-day = backtest replay; rule switches, cone limit fills, lesson rule; metrics basis and open + closed = total; accuracy counts only matured predictions |
| `python -m unittest discover -s pc/lab/tests` | **13 / 13 pass.** New: the scheme-2 decision (training, gain, share, falls, luck test, stricter after many ideas); final test; one-year windows, never overlapping |
| End-to-end `node pc/moli-pc.js once` on a copy of old-format saved data (India) | Pass. Old states loaded; old record files with different columns were archived; report, accuracy file and a training run written |
| `learning.py` on the test cache | Pass. Whole cycle in **62 s** from an empty prediction cache |
| Not tested | The intraday path against a real open market (it was the weekend). Its logic is covered by the parity test. The user's PC and GPU. |

## 6. Before / after performance (verified, this VM)

| Measure | Before | After |
|---|---|---|
| One prediction for one stock-day (AAPL, 11,500 bars) | ~62 ms | ~0.3 ms |
| One training job, India (a random 2-year window each) | 78.7 s | 1.6 s |
| One training job, USA | 108.5 s | 1.6 s |
| Learning cycle, 3 markets, empty cache | ~2 h (**estimate**: 113k predictions × 62 ms) | 62 s |
| Peak memory of a training job (India / USA) | 141 / 235 MB | 140 / 158 MB |

## 7. Comparison with buy-and-hold and the index (verified, test cache, one-year windows)

| Period | Cone (production) | In stocks | Max fall | Hold all | Hold max fall | Price index |
|---|---|---|---|---|---|---|
| Training 2006–14 | +6.5%/yr | 50% | −11.4% | +16.2% | −19.0% | +6.5% |
| Validation 2015–20 | +10.7%/yr | 62% | −9.5% | +27.8% | −17.3% | +10.0% |
| Final 2021–26 | +8.3%/yr | 59% | −10.2% | +22.0% | −15.7% | +12.7% |

Holding beat the production rules in **84%** of training and validation years. The cone's falls are smaller, but only because it is out of the market about 40% of the time. Survivorship bias inflates "hold all" (today's winners), so the true gap is smaller than shown, but it is not known by how much.

Candidates under scheme 2 (validation gain per year vs production):

| Candidate | Validation | Decision |
|---|---|---|
| R002 again: hold 60 | +0.44 | **Rejected** (not enough gain; better in 50% of years) |
| No take-profit at the cone's top | +1.25 | **Passed**, and the final test +0.30. Small; needs confirming on all 14 markets |
| No take-profit + hold up to a year | +5.40 | Rejected: falls 2.4 pts deeper, though the closest to holding |
| Old close-based take-profit | +0.27 | Rejected |
| No lessons | 0.00 | Rejected; lessons never trigger inside a test |

Nothing was applied. Production rules are unchanged.

## 8. Results per market (verified, validation years, 3 of 14 markets)

| Market | Cone | Hold all | Price index | In stocks | Hold won |
|---|---|---|---|---|---|
| India | +6.2% | +15.2% | +10.0% | 60% | 83% of years |
| USA | +18.5% | +45.4% | +11.0% | 67% | 100% |
| Japan | +7.3% | +22.7% | +8.9% | 59% | 83% |

The other 11 markets: **not tested here** (no cached prices in this session). `learning.py` now covers every market with cached prices on the user's PC, with this table for each.

Brain on the test cache (12 two-year windows, 582 trades): +1.49% per trade, 39% wins.
- Exits on signal: +3.72% average (471 trades). Stop-loss exits: −7.99% (111).
- Holds stocks about 21% of the time (one training run).
- This does **not** reproduce the −0.60% over 8,861 trades in the user's records, which is **unverified** here.

## 9. Remaining risks

- **Survivorship bias:** unsolved, and it flatters every long strategy and hold.
- **Small samples:** 3 markets × 10 stocks here. Live: 6 closed cone trades, 0 brain trades (**unverified**, from the user's records). Neither is conclusive.
- **Untested here:** "No take-profit" passed on 3 markets only, with a +0.3 pt final-test gain, which is within noise for a 3-market test. Run `learning.py` on the PC (all 14 markets) before considering it.
- **Lessons:** the cone's skip-setup lessons cannot be validated by backtest. They are learned from mixed periods and markets. Consider switching them off if the 14-market run also shows no effect.
- **Live open price:** live fills use the first 5-minute bar's open. Yahoo's 5-minute data can be delayed or missing, and then the latest price is used.
- **Changed numbers:** the hold benchmark now includes dividends and buying costs, so old and new numbers differ. They are shown separately.
- **GPU:** still not verified on the user's laptop.
- **Data quality** (153 flagged symbols in the user's report): not investigated here; it needs the user's cache.

## 10. Recommendations for the next phase

1. Run `learning.py` on the PC (all 14 markets, now minutes instead of hours) and send `learning_report.txt` and `prediction_accuracy.txt`.
2. If "no take-profit" or a longer hold is confirmed on 14 markets, decide whether to apply it. Expect it to narrow the gap to holding, not close it.
3. Use the Nifty-50 membership history for India training to measure how big the survivorship bias is.
4. Look at the data-quality flags (C6) per symbol, and exclude broken histories from training.
5. The honest bottom line so far: a passive, diversified hold beats every tested short-term rule. The long-term lab (SIP, fees, diversification) is the more useful part of the project.
