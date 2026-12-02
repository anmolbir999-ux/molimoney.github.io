# Graph Report - gproj  (2026-12-02)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 664 nodes · 1677 edges · 23 communities (18 shown, 5 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 110 edges (avg confidence: 0.85)
- Token cost: 39,501 input · 311 output

## Community Hubs (Navigation)
- App UI Rendering
- PC Training Worker
- Strategy Backtest CLI
- Backtest Costs Model
- Technical Indicators Charting
- Kite Live Trading
- Android Reminder Receivers
- Rotation Backtest Script
- Android WebView Bridge
- Trading Engine Core
- Signal Prediction Model
- Long-Term Investing Studies
- Trade Memory and Review
- JavaScript Bridge Interface
- Android Main Activity
- Parameter Optimizer Evolver
- Brain Import and Teaching
- Training Run Lifecycle
- Nifty Rotation Strategy
- Order Execution Logic
- APK Build Script
- Startup Shell Script

## God Nodes (most connected - your core abstractions)
1. `render()` - 33 edges
2. `respond()` - 24 edges
3. `dailyCycle()` - 24 edges
4. `plot_price()` - 20 edges
5. `download()` - 19 edges
6. `trainingJob()` - 19 edges
7. `bind()` - 18 edges
8. `update()` - 18 edges
9. `main()` - 17 edges
10. `Bridge` - 16 edges

## Surprising Connections (you probably didn't know these)
- `main()` --calls--> `describe()`  [EXTRACTED]
  algo/backtest.py → algo/strategies.py
- `run_ticker()` --calls--> `CostModel`  [EXTRACTED]
  algo/backtest.py → algo/costs.py
- `buy_and_hold()` --uses--> `CostModel`  [INFERRED]
  algo/engine.py → algo/costs.py
- `Trader` --uses--> `CostModel`  [INFERRED]
  algo/engine.py → algo/costs.py
- `main()` --calls--> `CostModel`  [EXTRACTED]
  algo/factor_portfolio.py → algo/costs.py

## Import Cycles
- None detected.

## Communities (23 total, 5 thin omitted)

### Community 0 - "App UI Rendering"
Cohesion: 0.05
Nodes (119): accountLine(), addCustom(), addStock(), advice(), alignIdx(), allLiveTrades(), applyRepeat(), autosize() (+111 more)

### Community 1 - "PC Training Worker"
Cohesion: 0.06
Nodes (83): aggAdd(), applyWorker(), breathe(), bucketOf(), CACHE, capOf(), checkedHead, chosenIds() (+75 more)

### Community 2 - "Strategy Backtest CLI"
Cohesion: 0.06
Nodes (32): main(), optimize(), parse_grid(), run_ticker(), main(), _draw_ohlc(), plot_backtest(), plot_equity() (+24 more)

### Community 3 - "Backtest Costs Model"
Cohesion: 0.07
Nodes (18): bt(), market_filter(), CostModel, adjust(), drop_incomplete_today(), BacktestResult, buy_and_hold(), run_backtest() (+10 more)

### Community 4 - "Technical Indicators Charting"
Cohesion: 0.08
Nodes (26): scan(), plot_price(), atr(), bollinger(), donchian(), ema(), heikin_ashi(), macd() (+18 more)

### Community 5 - "Kite Live Trading"
Cohesion: 0.10
Nodes (13): cmd_login(), cmd_run(), cmd_status(), connect(), held_qty(), log_order(), main(), PaperKite (+5 more)

### Community 6 - "Android Reminder Receivers"
Cohesion: 0.13
Nodes (3): BootReceiver, ReminderReceiver, Reminders

### Community 8 - "Rotation Backtest Script"
Cohesion: 0.12
Nodes (10): download(), fs, path, yurl(), fs, hist(), path, sleep() (+2 more)

### Community 9 - "Android WebView Bridge"
Cohesion: 0.16
Nodes (3): HttpTask, JsCall, LinkClient

### Community 10 - "Trading Engine Core"
Cohesion: 0.15
Nodes (7): addTicker(), barsUpTo(), cleanTrades(), ensureTicker(), newTrader(), predictAt(), readBrain()

### Community 11 - "Signal Prediction Model"
Cohesion: 0.21
Nodes (17): ewm(), fwdStats(), logitFit(), macd(), obv(), predict(), projection(), rollPrev() (+9 more)

### Community 12 - "Long-Term Investing Studies"
Cohesion: 0.24
Nodes (16): bestDaysStudy(), cagr(), diversifyStudy(), f1(), feeStudy(), FX, inr(), MARKETS (+8 more)

### Community 13 - "Trade Memory and Review"
Cohesion: 0.17
Nodes (16): adjustCapital(), blocked(), finishRemove(), logEvent(), memBlock(), memoryOutcome(), noteMistake(), pauseOn() (+8 more)

### Community 16 - "Parameter Optimizer Evolver"
Cohesion: 0.18
Nodes (7): crossover(), makeEvolver(), o, makeOptimizer(), o, neighbours(), randomParams()

### Community 17 - "Brain Import and Teaching"
Cohesion: 0.27
Nodes (10): addEvidence(), applyParams(), describeParams(), importBrain(), mergeMistakes(), migrate(), previewImport(), previewTeach() (+2 more)

### Community 18 - "Training Run Lifecycle"
Cohesion: 0.24
Nodes (10): applySplits(), atr(), begin(), evaluate(), finish(), liveTradeCount(), newState(), newTraining() (+2 more)

### Community 19 - "Nifty Rotation Strategy"
Cohesion: 0.31
Nodes (9): inNifty50(), niftyLookup(), rotPrep(), rotRank(), rotRun(), rotTargets(), rotTaxYearEnd(), rotValue() (+1 more)

### Community 20 - "Order Execution Logic"
Cohesion: 0.39
Nodes (8): cost(), fillNow(), onBar(), rotBuy(), rotExecute(), rotSell(), tBuy(), tSell()

## Knowledge Gaps
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `download()` connect `Strategy Backtest CLI` to `Backtest Costs Model`, `Kite Live Trading`?**
  _High betweenness centrality (0.008) - this node is a cross-community bridge._
- **Are the 8 inferred relationships involving `render()` (e.g. with `viewActivity()` and `viewChat()`) actually correct?**
  _`render()` has 8 INFERRED edges - model-reasoned connections that need verification._
- **Should `App UI Rendering` be split into smaller, more focused modules?**
  _Cohesion score 0.05238709677419355 - nodes in this community are weakly interconnected._
- **Should `PC Training Worker` be split into smaller, more focused modules?**
  _Cohesion score 0.06230847803881512 - nodes in this community are weakly interconnected._
- **Should `Strategy Backtest CLI` be split into smaller, more focused modules?**
  _Cohesion score 0.05956112852664577 - nodes in this community are weakly interconnected._
- **Should `Backtest Costs Model` be split into smaller, more focused modules?**
  _Cohesion score 0.07239819004524888 - nodes in this community are weakly interconnected._
- **Should `Technical Indicators Charting` be split into smaller, more focused modules?**
  _Cohesion score 0.08470588235294117 - nodes in this community are weakly interconnected._