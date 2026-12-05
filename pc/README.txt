MOLI PC TRAINER – runs 24/7 on your computer
=============================================

WHAT IT DOES
- Paper trades the TOP 25 stocks of any of 14 countries you choose: India (NSE), USA (New York – NYSE/Nasdaq),
  Japan (Tokyo), UK, Germany, France, Switzerland, Hong Kong, China (Shanghai), South Korea, Australia, Singapore,
  Canada, Brazil. Pick the countries on the web page (below). Stock lists are in pc/markets.js.
- WEB PAGE (how you use it): it opens by itself in your browser when Moli starts – or go to http://localhost:8765.
    Buttons: Pause / Resume (stops trading and training), Training on/off, Check markets now,
             Download all records (every .txt in ONE file – send that to Claude).
    Tabs:    Overview  – the verdict in one sentence + graphs: what each approach made per country, and whether the
                         Buy calls beat guessing
             Markets   – choose countries; each country's accounts; live chart of cone / brain / just-hold / index;
                         every stock's call, trend and 2-week cone; candlestick chart with the cone; trades
             Long-term – the long-term investing lab with graphs (see below)
             Records   – Journal, Mistakes, Lessons, Training runs, Report, Files (download any record file)
- While a market is OPEN (it trades LIVE): every 10 minutes it gets live prices, fills waiting orders at TODAY'S OPEN
  price (the price the backtests use), takes the profit when a held stock reaches the top edge of its cone (a resting
  limit order: sold at that edge, or at the open if it opened above), and records where each price sits in the cone
  (inside / ABOVE / BELOW). The cone account's rules live in pc/cone.js – the SAME code runs live, in training and in
  the research lab's rule tester, so the backtests measure exactly the strategy that is paper-trading. Started in the middle of a session? It first
  does the setup for the last close, then trades live right away. Markets that are closed show when they open next.
  Nothing trades on weekends and exchange holidays – that's when it trains on the past.
- After a market CLOSES: it runs two paper accounts for that market (1,000,000 of paper money each, in local currency):
    1. BRAIN account – the app's learning engine: picks a strategy per stock, learns "don't buy when…" rules,
       never repeats a noted mistake.
    Paper money: about US$100,000 in each country's own currency (₹85 lakh, ¥1.5 crore, ₩14 crore, …), so every stock
    can be bought – the earlier 1,000,000 for every currency was too little in Korea and Japan.
    2. CONE account – trades the graph prediction cone + the Buy/Sell call:
         BUY  at the next open when the call is Buy (4–5 of 5 checks), the 2-week cone points up and the stock is
              NOT in a downtrend – unless that kind of setup has been learned to lose.
         SELL when the price reaches the cone's upper edge (take the profit), when the trend turns down, or
              after 40 sessions. Dividends of held stocks are paid into the account. (No stop-loss at the cone's lower edge any more: in your live records 12 of 16 trades
              were sold after one day because the day-1 cone is narrow; without that stop it did slightly better in tests.)
         (Changed after checking your records: selling on a Sell call lost −3.9% on average and holding up to 40
          sessions did best in tests – but NO version beat simply holding the same stocks, see below.)
    3. JUST HOLD ALL 25 – the benchmark: every stock bought equally on day one and never touched. If the two trading
       accounts can't beat this, the honest answer is that the trading isn't worth it.
    HOW IT IS MEASURED (pc/metrics.js, the same everywhere since 2026-12-05): all three are TOTAL return (dividends
    count), all pay 0.10% cost + 0.05% slippage per side (hold pays once, when buying), open positions count at the
    last close. The index is a PRICE index (Yahoo has none with dividends), so it understates an index fund. Reports
    also show how much of the time each account held stocks ("in stocks"), turnover, max fall, Sharpe, average win and
    loss, profit factor, and closed vs still-open profit.
  It also makes a prediction for every stock (cone, call, lean, trend, plus the market's own trend at that moment) and
  scores each one only after 20 sessions have passed – prediction_accuracy.txt (daily) compares them with the base rate
  by horizon (5/10/20 sessions), market, stock and market condition, and says how many are still waiting.
- LONG-TERM INVESTING LAB (once a day, longterm_summary.txt + longterm_results.txt + the Long-term tab): what real
  history says about (1) SIP / spreading in vs a lump sum, (2) panic-selling after a 20% fall, (3) India alone vs
  spreading across India + USA + Japan + Germany in rupees, (4) what 0.1–2% yearly fees cost over 10–20 years,
  (5) missing the best days, (6) 70% stocks / 30% gold rebalanced yearly. Index prices without dividends.
- SPEED: training uses several CPU threads at once (an i5 10th gen with 8 threads gets 3 training threads; the main
  thread keeps live trading and the page responsive). MOLI_WORKERS=n to change. The trader itself stays on the CPU –
  its calculations are small and sequential. The graphics card is used by the OPTIONAL research lab (pc/lab/, Python):
  a GRU sequence network and XGBoost, and only if a benchmark on your PC shows it is really faster. See pc/lab/README.txt.
- YOUR WORK COMES FIRST (System tab -> resource profile): Balanced (default) runs 2 training threads, drops to 1 when
  other programs use over 50% of the CPU and waits above 80%; Low resource runs 1 thread and waits when you use the PC;
  Performance uses every training thread. The research lab only starts when the PC is idle enough. The page and live
  market checks are never slowed down.
- PAGE TABS: Overview (health, mode, accuracy, trades, largest fall, best/worst market) · Markets · Intelligence (regimes,
  model comparison, calibration, drift alerts, mistakes, suggested improvements, tested rule versions) · Reports (daily,
  weekly, monthly review + month-by-month comparison) · Long-term · System (CPU, RAM, GPU, disk, background work,
  profile) · Records. Reviews are also written as review_daily.txt / review_weekly.txt / review_monthly.txt.
- ALL OTHER TIME (nights, weekends, holidays): it trains on the past – a random 2-year window of a market's history,
  both accounts, no look-ahead – and everything it learns about cone setups is used by the live cone account.

START
- Windows: install Node.js 18+ from https://nodejs.org, then double-click pc\start-windows.bat (the web page opens by itself)
- Mac/Linux: bash pc/start-mac-linux.sh
- Leave the window open. Set the PC to never sleep (Windows: Settings → System → Power → Sleep: Never).
  If it is closed or the PC restarts, just start it again – it continues where it stopped and catches up.
- Only ONE copy can run on a data folder (two copies would damage each other's records). Starting it again just
  opens the page of the copy that is already running.
- To start automatically with Windows: press Win+R, type shell:startup, and put a shortcut to start-windows.bat there.

WHERE THE RECORDS GO – the folder  moli-data  (next to the pc folder). Every file is plain .txt (tab-separated,
opens in Notepad or Excel):
  report.txt                 summary, rewritten every hour – read this first
  journal.txt                everything that happened, in words
  trades.txt                 every closed paper trade (live): account, stock, entry/exit date and price, return %, profit/loss,
                             why it sold, the call, the cone at entry
  mistakes.txt               every losing trade (> 1% loss) with what went wrong, plus mistakes the brain noted
  predictions.txt            every prediction made at a close: cone (low / end / high after 10 sessions), call, lean, trend
  prediction_results.txt     each prediction scored 20 sessions later: did the price stay in the cone, was the call right,
                             how far from the cone's middle it ended, the stock's and the market's trend when predicted
  prediction_accuracy.txt    daily: accuracy of matured predictions only, vs the base rate, by horizon / market / stock
  cone_live.txt              live prices vs the cone while markets are open
  equity.txt                 each account's value vs the index after every close
  lessons.txt                setups the cone account learned to skip (or started using again)
  training_runs.txt          one line per training run: brain / cone / hold / index return, time in stocks, max fall,
                             Sharpe, turnover, average win/loss, open profit, costs, dividends (basis v2)
  training_summary.txt       per run: EVERY training trade and prediction summed up – by exit reason, by setup
                             (call score + cone + trend + lean), by prediction type, and how often the cone held
  training_trades.txt        a 10% sample of training trades (MOLI_TRAIN_SAMPLE=1 to keep all)
  training_mistakes.txt      a 10% sample of losing training trades with what went wrong
  training_predictions.txt   a 10% sample of scored training predictions
  errors.txt                 problems (missing data, network) – usually harmless
  archive/*.txt.gz           older records: when a .txt file passes 20 MB it is compressed here (~5× smaller, still
                             plain text inside – open with 7-Zip) and a fresh file starts
  (state/ and cache/ are the program's memory, gzip-compressed – don't edit them; you don't need to send them)
SPACE: expect roughly 1 MB of memory per country, ~130 KB of price history per stock (≈45 MB for all 350), and records
growing a few MB per day of training; set MOLI_ROTATE_MB to change the 20 MB archive size.

SEND TO CLAUDE: on the web page press "Download all records (.txt)" and send that one file. (Or zip the moli-data folder
without state/ and cache/.)

COMMANDS
  node pc/moli-pc.js           run forever
  node pc/moli-pc.js report    print the summary now
  node pc/moli-pc.js once      one pass + one training run, then exit
  Settings (optional environment variables): MOLI_DATA = data folder, MOLI_MARKETS = e.g. india,usa,japan
  (overrides the web page), MOLI_LOOP_MIN = minutes between market checks (default 10), MOLI_PORT = web page port (8765), MOLI_NO_BROWSER=1 = don't open the browser

NOTES – please read
- Paper trading only. No real money, no broker. Prices come from Yahoo Finance's free, unofficial service
  (about 1–15 minutes delayed for some exchanges; it may change or limit requests).
- The cone account uses a generic 0.10% cost per side + 0.05% slippage everywhere; the brain account uses India's
  cost model as an approximation. Taxes are not included here.
- Results are not advice. In the app's honest tests, most prediction signals were close to a coin flip – this program
  exists to collect enough evidence, across many markets, to find out which ones (if any) really work.
