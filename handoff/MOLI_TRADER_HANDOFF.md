# Moli Trader – complete handoff

Hand this file (and `moli-trader-everything.zip`) to Claude on your PC. It explains what the project is, how it is built, every important decision, the honest test results, and how to keep working on it.

- **Repository:** `github.com/anmolbir999-ux/molimoney.github.io` (branch `main`; development branch `claude/stock-trading-tutor-q5t2zt`)
- **Current app version:** v26 (`app/PaperTrader.apk`)
- **What the zip contains:** the whole repository at the latest commit, this file, the Android signing key (`app/android/keystore/release.jks`, password `android` – keep it private), and the helper test scripts used during development (`tools/`).

---

## 1. What this is

1. **Lessons** (`lessons/`) – a tutor course on the Indian stock market and algorithmic trading, Parts 1–5 plus 3B (Nifty basics, charts, quant strategies, how big firms do it, a first algorithm, books). Not financial advice.
2. **Python algo toolkit** (`algo/`) – backtester, Indian costs (`costs.py`), indicators, strategies, metrics, pairs trading, factor portfolio, portfolio risk, SEBI rules notes, a Zerodha Kite live-trading skeleton (`live_kite.py`). See `algo/README.md`.
3. **PC trainer** (`pc/`) – `node pc/moli-pc.js` runs 24/7 on a PC: paper trades 14 countries' markets (India, USA, Japan, UK, Germany, France, Switzerland, Hong Kong, China, Korea, Australia, Singapore, Canada, Brazil) while they are open, trains on the past the rest of the time, and records every trade, profit/loss, mistake, prediction cone and Buy/Sell call in `.txt` files (in `moli-data/`) for later analysis. See section 9 and `pc/README.txt`.
4. **Android app "Moli Trader"** (`app/`) – a phone app that **paper trades** NSE stocks with free Yahoo Finance daily data, learns from its mistakes, trains on the past, shows chart predictions, and compares itself honestly with an index fund. It never trades real money. See `app/README.md` for the full feature list.

The user's style preferences: short replies ("just do the work, tell me if you need me"), merge everything via PRs, honest numbers, a design matching their "Moli" finance app (cream/clay/sage/ochre palette, buddy mascot, pill bottom nav, + button sheet).

---

## 2. App architecture

```
app/
  web/                 ← the whole app (plain HTML/CSS/JS, no framework, no build step)
    index.html         ← shell: #view, bottom tabs, + sheet, composer, toast
    style.css          ← design system (light + dark), [hidden]{display:none!important}
    engine.js          ← pure trading/learning engine (UMD: works in the browser AND Node for tests)
    app.js             ← UI, data downloads, chat, training screens, charts (SVG drawn by hand)
  android/             ← tiny native wrapper: a WebView that loads web/ from assets/www
    src/com/molimoney/markets/
      MainActivity.java  ← WebView setup, file picker result, back button
      Bridge.java        ← window.Android.*: get(url) HTTP, load/save state file, download to Downloads/Moli,
                           pickFile, reminders, notify(title,text)
      HttpTask.java, JsCall.java, PickFile.java, LinkClient.java, Reminders.java, ReminderReceiver.java, BootReceiver.java
    build_apk.sh       ← builds WITHOUT Gradle: aapt2 → javac (-source 8) → d8 → zipalign → apksigner
  tests/rotation_backtest.js ← reproducible honest backtest of the Momentum account
  README.md            ← user-facing feature documentation (keep it updated)
```

**JS ↔ Android:** `window.Android` (the Bridge). Async results come back through `window.__resolve(id, ok, body)`. In a desktop browser the app falls back to `fetch` and `localStorage`, which is how it is tested.

**Build (Linux/macOS/WSL):** JDK 17+, Android SDK with `platforms;android-34` and `build-tools;34.0.0`, then
`cd app/android && VERSION_CODE=27 VERSION_NAME=27.0 ./build_apk.sh` → `app/PaperTrader.apk`.
Always sign with the same `keystore/release.jks` (password `android`) or the phone will refuse the update (the user would have to uninstall and lose their paper account – they can back it up first via Settings → Data → Full backup, and restore via Import).
**d8 gotcha:** avoid anonymous inner classes in Java – d8 crashed on them; use small top-level classes implementing `Runnable` etc.

**State:** one JSON object `st` (saved to `files/state.json` on the phone, `localStorage['pt_state']` in a browser). `E.migrate(st)` upgrades old states – always add new fields with defaults there or at load.

---

## 3. The engine (`app/web/engine.js`)

### Data & fills
- `parseYahoo(json)` → `{ bars: {d,o,h,l,c,v,ac}, divs, splits }` (raw prices are split-adjusted, `ac` also dividend-adjusted; today's half-formed candle is dropped during market hours).
- **Causal daily stepping:** signal at a session's close → fill at the next session's open. Indian costs (`cost()`: STT, stamp duty, GST, exchange/SEBI fees, DP charge) + 0.05% slippage. Dividends credited, splits applied (`applySplits`).
- `begin(st,data,nifty)` / `stepDays(ctx,n)` / `finish(ctx)` / `run(...)`. Running in one go or in pieces must give identical results (`inc.js` check).
- A brand-new account counts the latest completed session as paper day 1 (so it can buy at the next open).

### Per-stock paper account (your chosen stocks)
- Each stock has hidden **shadow accounts**, one per strategy (`STRATEGIES`: buy & hold, SMA/EMA cross, MACD trend, Donchian, RSI dip, Bollinger, OBV volume trend, 55-day breakout on volume, signal score, trend hold; quick: RSI-2 dip, pullback to EMA 20, volume breakout).
- **Styles** (`BRAIN_DEFAULTS`, presets):
  - **Beat the Nifty** (`BEAT_PRESET`, the default): stay invested in every stock, join trends already under way, no stop-loss, no strategy switching. Optional crash filter (`crashGap` 5/8/12/100 = never) – **off by default** after the honest re-test. Learned rules and mistake memory are recorded but don't block buys in this style.
  - **Normal**: every `reviewEvery` sessions pick the strategy with the best trailing-year Sharpe (if ≥ `minScore`), else cash.
  - **Quick**: quick strategies judged by average profit per trade; profit target / stop / time limit.
- **Learning:** closed shadow trades are tagged with entry conditions (`FEATURES`: market below 200-day, overextended, low volume, high volatility, below own 200-day); `updateRules` learns "avoid buying when…" rules from evidence (and unlearns them).
- **Mistake memory:** a live/sim trade losing > 1% notes a fingerprint (stock + strategy + warning signs) and blocks that exact setup; shadows track what avoiding it saved; forgiven if it would have won more often.
- **Train on the past:** `newTraining`, `evaluate`, `periodStats`; repeat-until-best search (`makeOptimizer` hill-climb, `makeEvolver` evolution, walk-forward in app.js) with a 70/30 unseen-data check; `teach`/`importBrain`/`readBrain` move evidence and mistakes between brains.
- `fillNow(st, live, today, rot, rotData)` – fills queued orders at live prices during market hours.

### Momentum rotation account (portfolio level)
- `newRot`, `rotRun` (incremental), `rotRank`, `rotTargets`, `rotExecute`. Monthly: rank stocks by 12-month return skipping the last month, hold the top 10 weighted by inverse volatility, keep holdings while in the top 20, avoid selling winners that turn long-term within 45 days, go to cash when the Nifty is 5% below its 200-day average.
- **Real Nifty 50 membership** (`NIFTY50_HIST`, Jan 2008–Aug 2025, from github.com/vishalvx/nifty-indices-datasets, MIT, reconstructed from NSE press releases, approximate) – backtests can only pick stocks that were in the index on that date. Live uses the current `NIFTY50` list.
- Tax per sale date (`taxRates`: STCG 15% → 20% from 23 Jul 2024; LTCG 0% before Apr 2018, 10% above ₹1 lakh, 12.5% above ₹1.25 lakh from 23 Jul 2024), settled each financial year; slippage by traded value (0.05–0.4%); dividends; splits.
- `monteCarlo(key)` – 5-year block bootstrap using embedded monthly returns (`MC_SERIES`) from the honest backtests.

### Predictions (display only – they never drive trades in Beat or Momentum)
- `predict(bars,{nifty})`: candlestick patterns, chart patterns, trend/momentum signals each scored on the stock's own ~5 years (5- and 20-session forward odds vs a normal day); support/resistance (`srLevels`); 2-week trend cone (`projection`); trend now + 20-session forecast (`trendForecast`, small logistic model with walk-forward honest score); indicator call Buy/Hold/Sell (5 checks incl. OBV) with its track record; volume/OBV series.
- `predictAt(bars,nifty,date)` – the same as it looked on a past date (no look-ahead); `trendCalls`/`scoreCalls` for training runs.

---

## 4. App screens (`app/web/app.js`)

Home (account card, Momentum card, orders card, scorecard vs index fund, Moli's tips, market clock, positions) · Activity (charts incl. index-fund line, trades, chart predictions on any of the last 250 days) · Train (watch one run / repeat until best: step, evolution, walk forward; comparisons with Beat the Nifty and Momentum; trend calls; chart predictions with date slider) · Guide (suggestions, 5-year outcome ranges, predictions, live prediction scorecard, mistakes, rules) · Stock page (candles + volume/OBV, indicator call, read, trend, cone, S/R, patterns) · Momentum page (holdings, ranking, orders, live scorecard, 5-year ranges, honest test, settings, CSV) · Settings (style, crash filter, money, reminders, downloads, brain export/import, backup) · Chat (natural-language commands, see `STRAT_HELP`).

Live fills: during 9:15–15:30 IST an Update fills queued orders at Yahoo's live price (`range=1d&interval=5m` → `meta.regularMarketPrice`).

---

## 5. Honest results (the most important section)

All after costs; momentum/equal-weight also after tax; benchmark = NIFTYBEES (the Nifty **with dividends**).

| Approach (real Nifty 50 membership) | 2010–19 | 2020–26 (holdout) | 2010–26 | Worst fall |
|---|---|---|---|---|
| Momentum top 10, 5% crash filter | 9.5%/yr | 7.8%/yr | 8.6%/yr | −32% |
| Hold every member equally, no crash filter | 8.1%/yr | 16.5%/yr | 11.5%/yr | −39% |
| Same with 5% crash filter | 5.3%/yr | 10.6%/yr | ~7.4%/yr | −25% |
| **Nifty with dividends** | **9.4%/yr** | **12.3%/yr** | **10.6%/yr** | |

Lessons learned (please don't repeat these mistakes):
- An earlier momentum test showed **+12.2%/yr** because it used "the 50 most-traded stocks" instead of real index membership – hindsight, not skill. Before that, a version using today's stocks showed +17%/yr.
- The old per-stock "brain" (strategy switching by Sharpe) lagged the Nifty badly in bull markets (sat in cash, whipsawed).
- Top-5 momentum looked great on 2010–19 (+14.3%/yr) and failed on 2020–26 (+6.0%) – overfitting.
- Crash filters, gradual 50% exposure and volatility targeting all cost return in honest tests.
- Trend forecasts and candlestick/pattern odds are about as good as a coin flip on big Indian stocks (the app shows their live scores).
- Nifty Midcap 50 (2020–26): holding all members (+19.8%/yr) beat momentum top 10 (+15.8%).
- Monte Carlo, ₹1 lakh over 5 years: momentum median ₹1.58 lakh (beats the index fund 43% of the time), equal-weight Nifty 50 ₹1.74 lakh (66%), index fund ₹1.68 lakh.
- Some delisted former members have no Yahoo data (HDFC Ltd, Satyam, Ranbaxy, Cairn, Reliance Capital) – a small remaining bias.

**Current advice in the app:** run both paper accounts 6–12 months without changing rules; if they are still behind the index fund, the honest answer is to buy the index fund.

---

## 6. Testing

- **Engine in Node:** `const E = require('./app/web/engine.js')` – everything is pure functions.
- **Honest backtest:** `node app/tests/rotation_backtest.js data-dir download` (downloads ~90 stocks + Nifty + NIFTYBEES from Yahoo, then prints tuning / holdout / full-period results).
- **UI:** Playwright headless Chromium at 390×844; open `app/web/index.html` via `file://`, route `https://query1.finance.yahoo.com/**` to saved JSON files (requests with `period1` → "old" folder for training, others → "now" folder; `range=1d` → a fake live quote). Mock the clock with `page.clock.install(...)` to test market hours. Examples in `tools/` (paths inside are from the old cloud machine – change them).
- Checks that must stay true: incremental vs one-shot runs equal (`tools/inc.js`, `tools/rotinc.js`); no page errors; light and dark themes.

---

## 7. Ideas not done yet / next steps

1. Let the live paper accounts run 6–12 months and judge them with the scorecard (don't tune rules meanwhile).
2. Get price data for the missing delisted members (paid data) to remove the last survivorship bias.
3. Fundamentals (earnings, debt) – needs point-in-time data; free sources don't have it.
4. If anything is ever used with real money: alerts only, the user places orders on their broker; never auto-trade until a year of live results.
5. The app's Yahoo endpoints are unofficial and may change or rate-limit.

## 8. Version history (short)

v1–v13 paper trading, brain, training, quick mode, Moli design, predictions, brain export/import, charts · v14 quick-mode fix · v15 mistake memory · v16 trend prediction · v17–19 trend calls and chart predictions in training · v20 Beat the Nifty, volume/OBV/indicator call, chart predictions for the paper account · v21 Beat comparison in training, early-2008 Nifty average fix · v22–23 Momentum account and comparison in training · v24 honest re-test (real membership), index-fund scorecard, 5-year ranges, prediction scoring, rebalance alerts, tax by date · v25 fix accounts sitting in cash · v26 live-price fills.

---

## 9. PC trainer (`pc/`) – records for analysis

- `pc/moli-pc.js` (Node 18+, no dependencies; reuses `app/web/engine.js`), `pc/markets.js` (14 markets, index + the top 25 stocks each), `pc/ui.html` + a built-in web server on http://localhost:8765 (choose countries → `moli-data/settings.json`; market overview, stock table with call/trend/cone, candlestick + cone chart, trades, lessons; JSON API `/api/overview`, `/api/market?id=`, `/api/report`, `/api/files`, `/api/text?name=&n=`, `/api/file?name=`, `/api/bundle` (every .txt in one download), `POST /api/settings`, `POST /api/control` {pause|resume|train-on|train-off|check}; the page opens in the browser at start unless MOLI_NO_BROWSER; long calculations `await breathe()` so the page stays responsive), `pc/start-windows.bat` / `pc/start-mac-linux.sh` (auto-restart loop), `pc/README.txt` (user guide).
- **Loop (every 10 min):** for each market, Yahoo's `currentTradingPeriod` says whether it is open.
  - **Open:** fetch live prices; fill queued orders of both accounts at the live price once per session; log where each price sits in yesterday's cone (`cone_live.txt`, every 30 min or when it crosses an edge).
  - **New close available:** daily cycle – brain account (`E.run`, normal style, mistake memory), predictions for every stock (`predictions.txt`), scoring of 20-session-old predictions (`prediction_results.txt`), the cone account session by session (catching up missed days with `predictAt`), `equity.txt`, a journal line.
  - **Spare time:** `trainingJob()` – a random 2-year window of one market (history cached in `moli-data/cache`, refreshed weekly; Yahoo needs `period1=0&period2=now` for daily history – `range=max` returns MONTHLY bars), brain account via `E.evaluate`, cone account via `predictAt(...,{noTrend:true})` each session, every 5th prediction scored (`training_predictions.txt`).
- **Cone account rules (cone + trend + call):** buy at the next open when the indicator call is Buy (score ≥ 4), the 2-week cone slopes up and the trend now is not down, unless the setup bucket (`score|cone_up/down|trend_x|lean`) is learned to lose; sell when the close is below the cone's lower edge (sessions 1–10), above its upper edge (take profit), the call turns Sell, the trend turns down, or after 20 sessions. Training uses `predict(...,{noTrend:true})`, which still gives the cheap trend-now state. Costs 0.10% per side + 0.05% slippage. Cones are stored in REAL prices (predictions use dividend-adjusted prices; divide by adjusted/real).
- **Learning:** every closed cone trade (training or live) updates its bucket; ≥ 20 trades averaging < −0.5% → skip (`lessons.txt`); ≥ 40 trades averaging ≥ 0 → use again. Training teaches the live account.
- **Dates:** each exchange's own calendar (`meta.gmtoffset`); today's unfinished candle is dropped while the market is open.
- First test run (India, 2019–21 window): brain +15.2%, cone +23.4%, index +41.4%; training predictions: cone held at day 10 in 85% (target ~90%), Buy calls right 60% vs a 60% base rate (no edge yet).
- **Analysing the records:** start with `report.txt`; `trades.txt`/`training_trades.txt` have the cone at entry, call score, lean, exit reason; `prediction_results.txt`/`training_predictions.txt` say whether each cone held and each call was right – compare with the base rate (how often the price simply rose).

- **Skill:** `.claude/skills/unsloppy/SKILL.md` – the careful-work checklist (honest numbers, point-in-time data, Yahoo quirks, testing, no secrets in git). Use it before finishing any change.
- **Storage (PC trainer):** state and the price cache are gzip-compressed (`*.json.gz`; prices rounded to 6 significant digits; old shadow/practice trades trimmed before saving); record numbers are written with only meaningful digits; training files use a `run` number instead of a timestamp per line and score every 10th session; a record file over 20 MB (`MOLI_ROTATE_MB`) or with an older column layout is compressed into `moli-data/archive/*.txt.gz`. Older uncompressed data is converted at start-up (a 69 MB test folder became 5.6 MB). The report shows the space used.
- **Analysis of the user's first records (2026-11-29, 223 training runs, ~560k predictions):** Buy calls right exactly as often as the price simply rose (no edge); Sell calls worse than a coin flip; cone held 85–87% (too narrow → z 1.64→1.8, now 89.7%); cone-account exits: time limit +4.8%, above cone +5.6%, call turned Sell −3.9%, below cone −4.5%; Korea/Japan barely traded because 1,000,000 local units was too little (fixed: ≈US$100k per market); two copies were running at once (fixed: lock file, a second copy opens the page and exits with code 3); lessons flip-flopped (fixed: need ≥40 trades and t < −2 to skip, ≥80 trades and t > −1 to un-skip); records 88 MB in 5 h (fixed: training_summary.txt per run + 10% line sample, ~10× smaller).
- **Rule test (`pc/experiments/cone-rules.js`):** 7 variants × 16 two-year windows: every variant far behind simply holding the same stocks (+31.6%/window); least bad = no Sell-call exit + hold up to 40 sessions (+6.7% vs +3.7%) → now the rules. A "just hold all 25" benchmark is recorded live (equity.txt), in training (training_runs.txt) and shown on the page and in the report.
- **Long-term investing lab (`pc/longterm.js`)**, run daily: SIP vs lump sum (every start month, 5/10/15 y), panic-selling after −20% (two buy-back rules), India vs 4-country mix in ₹ (FX: INR=X, JPYINR=X, EURINR=X), fees 0.1–2% over 10/20 y, missing the best 5–30 days, 70/30 stocks/gold (GC=F in ₹) rebalanced yearly. Long index histories: Sensex 1997+, S&P 500 & Nikkei 1970+, DAX 1987+. First results: lump sum won 59–71% of periods; 10-year SIPs in India never lost money; panic-selling cost 0.3–3 pts/yr everywhere; missing the best 10 days cut India from 10.6% to 7.5%/yr; 4-country mix ≈ same return with a −42% instead of −56% worst fall; 70/30 gold +13.4%/yr (gold's strong run – don't extrapolate).
- **Parallel training:** `pc/train-worker.js` threads (POOL = min(4, cpus/2 − 1), MOLI_WORKERS). Workers run `trainInWorker` with a SINK that collects records/learning/stats; the main thread applies them (`applyWorker`) so only one thread writes files and shared memory. Test: ~3× faster on 4 cores.
- **Page:** tabs Overview (verdict + bar charts) / Markets (live equity chart per country) / Long-term (charts) / Records; tiny hand-written SVG charts (`hbars`, `lines`). Bug fixed: the page looked for `<market>.json` after state moved to `.json.gz`.
- **Research lab (`pc/lab/`, optional Python, Part F – GPU):** isolated `.venv` (gitignored) made by `setup_lab.bat` / `setup_lab.sh`, which first saves `pip freeze` of the user's Python to `moli-data/lab/env-before-<date>.txt`, installs `requirements.txt` (numpy, pandas, scikit-learn, xgboost – reasons, versions, licences in `DEPENDENCIES.md`), records `env-lab.txt`, then runs `gpu_check.py` (nvidia-smi: GPU, driver, VRAM, compute capability; a tiny real XGBoost `device="cuda"` fit – XGBoost silently falls back to the CPU with only a warning, so warnings count as failure; PyTorch if installed) and `gpu_bench.py` (XGBoost hist CPU vs CUDA on the project's own prediction dataset at 3 sizes, PyTorch MLP if installed) → `compute.json`: CUDA only if ≥1.5× faster at the largest size, else CPU with the reason. `common.py`: paths (`MOLI_DATA`), cache reader, 10 causal features + 20-session label, `xgb_device()`. No CUDA toolkit needed (XGBoost wheels only need the driver); PyTorch only via `setup_lab torch` after confirmation. Test here (no GPU): 549k rows, CPU 3.7 s, decision CPU. The Node trader never depends on the lab.
- **Part C – `pc/lab/intelligence.py`** (daily, launched by `runLabJobs()` in moli-pc.js when `pc/lab/.venv` exists; low priority, 2 threads; → `intelligence_report.txt`, Records → Intelligence). C1 regimes per index: trend (vs a rising/falling 200-day average) × volatility percentile against its own past (calm < 33%, stormy > 80%), unusual flags (> 20% below the 1-year high, volatility in the top 5%, a 4σ day), and the historical next-20-session return per regime. C2 the trader's trades by regime on the entry day (t-stats, flagged only when n ≥ 30). C3 walk-forward by calendar year (train ends 35 days before the test year, fixed hyper-parameters, 300k/120k row caps): logistic, random forest, hist-GB, XGBoost (device from `compute.json`, CPU fallback) and their average. The last 3 years select; the final year is a check it never influenced; the ensemble is kept only if it wins on both. → `lab/model_registry.json` (deployed: false). Test result (India/USA/Japan cache): AUC 0.48–0.53, Brier skill ≈ 0 → **no skill**, ensemble rejected. C4 PSI per feature (last 60 days vs the year before) and Page-Hinkley on daily errors. C5 10-bin calibration + ECE; cone coverage by regime; Buy calls vs base rate. C6 anomalies: suspicious ticks (> 8σ and mostly undone the next day), > 40% days (unadjusted splits), gaps > 14 days, ≥ 10 identical closes, missing volume, stale symbols. Real crashes are not flagged. Found real Yahoo errors in old Indian data (2005-07-28 spikes, e.g. BAJFINANCE +470% then −469%).
- **Part D – `pc/lab/learning.py` + `pc/lab/rule-lab.js`** (weekly via `runLabJobs()`; → `learning_report.txt`, Records → Learning, `lab/rule_versions.json`). Mistakes by `what_went_wrong` category and recurring (stock, category) pairs. Patterns mined ONLY from cone trades that started before 2019 (by regime, exit reason, call score, lean) become hypotheses → candidate rule versions R001… (new switches: `skipRegimes`, `skipLeanDown`, `minScore`, `sellOnTrendDown`). rule-lab.js replays production (RULES parsed from moli-pc.js, id `P-<sha1>`) and every candidate on the same fixed windows: 2 development (2006–2018) + 2 unseen (2019+) per market, 10 stocks each, same costs as live. Predictions are cached in `lab/pred-cache/` and reused. Accepted only if dev gain > 0, unseen gain ≥ +1 pt/window, better in ≥ 60% of unseen windows, and drawdown not worse by > 2 pts. **Never applied automatically.** The unseen-window reuse count is tracked, with a warning after 20 cycles.
- **Capital-display bug fixed:** `dailyCycle` set `S.capital = capOf(m)` every day, so accounts kept on their old 1,000,000 (because they had live trades) were divided by the new amount (India −88%, USA +900%). Now `S.capital` = the cone account's own starting capital, and the brain account uses `S.brain.invested` (`S.summary.brainCap`).
- **Part I – `pc/review.js`** (hourly with the report; no cloud calls): `review_daily/weekly/monthly.txt` + `lab/reviews.json`. Covers: totals, profitable and unprofitable trades, net P&L per market in local currency, account change and max drawdown per market (from equity.txt), by strategy, mistake categories (`categories()`: the diagnosis for live brain losses, the warning signs for `brain-memory` ones, named via `E.FEATURES[...].lesson`; learning.py has the same mapping), recurring (stock, category) pairs ≥ 3, Buy-call accuracy vs base rate and cone coverage this period vs the previous one, the latest lab model and rule versions, rule-of-thumb suggested experiments, and training runs. MLflow / Evidently / River were evaluated and not added (no server needed; the lab has its own registry, PSI and Page-Hinkley).
- **Part J – dashboard** in `pc/ui.html` (no libraries). Overview tiles (health = errors in 24 h, mode, markets, paper status, Buy-call accuracy, trades, largest fall, best/worst). Tabs: Intelligence (regimes, model comparison as AUC − 0.5, calibration dots vs the diagonal, PSI drift bars, mistake categories, recurring, suggestions, rule-version table; redrawn at most every 5 min), Reports (daily/weekly/monthly text + monthly history lines), System. `/api/dash` (one cached answer, 60 s), `/api/hw` (measured on request only), `/api/review?p=`.
- **Part G – resource manager:** `pc/monitor.js` (CPU deltas from `os.cpus()`, own CPU from `process.cpuUsage()`, RAM, nvidia-smi cached 30 s, data-folder size cached 10 min; `makeSampler()` for the governor). Profiles `PROFILES` performance / balanced (default) / low, saved as `profile` in settings.json (`POST /api/control {action:'profile:<name>'}`). `governor()` every 15 s: other programs' CPU = system − own (smoothed), free RAM → training threads allowed (`poolStep` respects it, 0 = training waits), minus one while the lab runs (not in performance). `runLabJobs` starts the lab only when other CPU < `labIdleBelow`, with `labThreads`. Lab scripts take `moli-data/lab/.<name>.lock` (exit 4 if another copy is fresh). POST requests from any non-localhost Origin are refused (CSRF guard).
- **GPU use (`pc/lab/deep.py`):** a GRU (32 units) over the last 60 normalised daily returns + the 10 features, added to C3's walk-forward comparison (same rows, cut-off and years; joins the ensemble). It runs only when `compute.json` torch_device = cuda (or MOLI_DEEP_CPU=1): up to 1.5 M training sequences × 4 epochs, batch 2048; out of GPU memory → halve the batch → CPU fallback. `gpu_bench.py` now times this GRU (seconds per 100k sequences) for the torch decision. Setup offers the PyTorch CUDA build (cu126, fallback cu121) when nvidia-smi shows a CUDA-12 driver.
- **GPU made to work (user: "not using gpu"):** the trader itself cannot use the GPU (sequential JS), so the GPU is used by the lab:
  - `gpu_worker.py` runs every 6 h. `runLabJobs` starts it separately from the CPU jobs when `compute.json` torch_device = cuda and other-program CPU < the profile's `stopAt`. It runs GRU walk-forward tests for horizons 5/10/20/60 over the last 3 years and writes `gpu_report.txt` and `lab/gpu_results.json`.
  - `gpu_bench` now picks the GPU whenever it is ≥ 0.8× the CPU's speed, because offloading frees the CPU.
  - `gpu_check` only counts XGBoost's own fallback messages, and finds nvidia-smi in System32 or NVSMI.
  - `gpuStatus()` explains on the System and Overview tabs why the GPU is or isn't used.
  - The GRU on this test CPU took ~880 s per 100k sequences, which is why it is GPU-only.
- **Part H:** `daily()` is incremental:
  - `moli-data/daily/` holds 5 years per symbol; normally only 1 month is fetched and merged, with overlap days replaced.
  - A full refresh happens every 30 days, on a new dividend/split, or if the adjusted/real factor drifts by > 0.1%.
  - Tested against a full download (INFY, AAPL, ^NSEI): identical.
  - Yahoo requests time out after 30 s. `history()` falls back to the stale cache when Yahoo fails.
- **Part K:**
  - Daily state backups in `moli-data/backup/<date>` (7 kept). `load()` restores the newest backup when a state file is damaged and logs it in errors.txt.
  - `/api/health` (200/503).
  - Tests: `node --test pc/tests/run.js` (8 tests: no look-ahead, cone shape, toBars, backup/recovery, review, monitor, rule-tester determinism, no broker code) and `python -m unittest discover -s pc/lab/tests` (12 tests: causal features, labels, PSI, Page-Hinkley, Brier skill, causal regimes, anomalies, damaged cache, locks, learning decision rule, categories).
- **Part M:** `SAFETY.md`. `algo/live_kite.py` refuses `--live` (`REAL_ORDERS_DISABLED = True`, checked twice). `.kite_token.json`, `.env` and `*.jks` are ignored at the root.
- **Part E:** `rule-lab.js` returns, per window and version: return, max drawdown, Sharpe and Sortino (daily, ×√252, risk-free 0), win rate, profit factor, expected value per trade, recovery factor (return / max fall), cost share and trades. `learning_report.txt` adds a VALIDATION METRICS table on the unseen windows, including "just hold". Ideas already tested against the same production version are never re-tested (they keep the unseen windows unseen). First full run on the test data: three ideas (no trend-down exit, no take-profit, hold 60) were all rejected; production made +22.5% per unseen window against +69.3% for just holding.
- **Part L / VectorBT:** `pc/lab/RESEARCH.md` covers all 12 repositories: licence, what each would solve, and the decision. VectorBT is not adopted: the Commons Clause blocks commercial use, it can't replay the engine's session-by-session logic, and its metrics are now in rule-lab.js. Optuna is deliberately not added, because tuning on the test years is what Part E forbids.
- **"GPU still not used" (user, 2026-12-02):** I could not reach the user's PC (no Remote Control folders), so I added ways to diagnose and force it from their side:
  - `pc/lab/gpu_now.bat` shows nvidia-smi, the PyTorch build and whether CUDA is available. It reinstalls PyTorch with CUDA if needed, then runs the check, the benchmark and `gpu_worker.py` in the foreground.
  - System tab: a "Use the GPU now" button (`POST /api/control {action:'gpu-now'}`; 409 with the reason when the lab or CUDA PyTorch is missing).
  - Tip on the page: Task Manager's GPU % shows the 3D engine by default, so CUDA work only appears under "Cuda" or "Compute_0".
  - Likely causes on the user's PC, in order: the lab was never set up (`setup_lab.bat` / Python missing); PyTorch is the CPU build; the driver is too old; or they were watching the 3D graph.
- **Reliability upgrade (2026-12-05, `handoff/RELIABILITY_REPORT.md`):**
  - **`pc/cone.js`** holds the cone account's rules (`RULES`, now with `coneLimit`, `lessons`, `sellOnTrendDown`, `minScore`, `skipRegimes`, `skipLeanDown`) and its money handling (`step`, `coneExit`, `buy`, `sell`, `dividend`, `simulate`, `lessonUpdate`, `signal`). Live trading (`dailyCycle`, `intraday`), training (`trainingJob`) and the rule tester (`rule-lab.js`) all use it. Before, there were three copies that had drifted apart.
  - **Live = backtest:**
    - Queued orders fill at the day's open, taken from the first 5-minute bar (the brain account too, via `fillNow`).
    - The take-profit is a limit order at the top edge of that session's cone. It fills at the edge, or at the open if the stock opens above it. Live checks it against the day's high so far; backtests use the day's high.
    - Dividends are credited once per ex-date (`H.dvd`).
    - Live predictions use `trendFallback`, so the trend is never '?'.
  - **`pc/metrics.js`** (`summary`, `holdAll`, `indexReturn`) gives one basis everywhere (`METRICS_BASIS = 'v2'`):
    - Accounts and hold use total return; hold pays its buying cost.
    - The index is price-only.
    - Reported: exposure, turnover, annual return, average win and loss, profit factor, closed vs open P&L, costs and dividends.
    - `training_runs.txt` has these columns. `stats.training[m][v2]` keeps new runs apart from old ones.
  - **`E.predictSeries(raw, dates)`** (engine) gives exactly what `predictAt(..., {noTrend:true})` gives for many days in one pass: ~0.3 ms per day instead of ~60 ms. Tested on 1,995 real stock-days and in `pc/tests/run.js`.
  - **`learning.py`, validation scheme 2:**
    - One-year windows: training 2006–14, validation 2015–20, sealed final test 2021+.
    - Validation decides. It needs a resampling "not luck" test at alpha 0.05 ÷ (ideas tried).
    - The final test runs once, only for candidates that pass validation. Decision values: `confirmed`, `failed final test`, `passed validation`, `rejected`.
    - It runs on all markets with cached prices.
    - On the test data, R002 (hold 60) was re-tested and rejected.
  - **`prediction_accuracy.txt`** (`review.js` `predictionAccuracy`, daily):
    - Counts matured predictions only, against the base rate, at 5, 10 and 20 sessions; by market, stock and the index's own trend.
    - Shows how many live predictions are still waiting.
    - `prediction_results.txt` gained `cone_mid_10`, `cone_error_10_pct`, `stock_trend`, `index_trend` and `scored_on`.
  - **Tests:** 13 Node + 13 Python.
