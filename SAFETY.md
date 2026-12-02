# Safety and operating restrictions (research / paper-trading phase)

This project is for personal research and paper trading. While this phase lasts:

| Rule | How it is enforced |
|---|---|
| No real-money trading, no live order execution, no automatic broker orders | The PC trainer (`pc/`) and the app (`app/`) contain no broker code at all: they only read prices from Yahoo and simulate fills. `algo/live_kite.py` (Zerodha) refuses `--live` while `REAL_ORDERS_DISABLED = True`, with a second check inside `place()`. `pc/tests/` fails if broker code or order calls appear in `pc/` or `app/`. |
| Simulator separate from any brokerage system | The simulator (`pc/`, `app/web/engine.js`) imports nothing from `algo/live_kite.py`, and no broker credentials are read. `.kite_token.json` is gitignored. |
| No external investor funds | No accounts, payments or multi-user features exist. |
| No unverified model deployment | The research lab (`pc/lab/`) writes reports and registries only. Model versions are recorded with `deployed: false`, and the trader never loads them. |
| No uncontrolled self-modification | The learning cycle (`pc/lab/learning.py`) tests rule versions and records decisions. An accepted version is only *suggested*: a person must edit `RULES` in `pc/moli-pc.js`. No code writes source files. |
| Credentials | None are needed (Yahoo is public). Never commit API keys, tokens or the Android keystore (`app/android/keystore/` is gitignored). The repository is public. |

Turning real orders on later is a deliberate, manual decision. It needs at least:
- a strategy that has beaten simply holding out of sample;
- months of paper trading;
- a code review of `live_kite.py`;
- flipping `REAL_ORDERS_DISABLED` by hand.
