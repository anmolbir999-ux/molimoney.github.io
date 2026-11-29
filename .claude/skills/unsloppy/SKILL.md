---
name: unsloppy
description: Careful-work checklist for this repo (Moli Trader app, PC trainer, algo toolkit). Use before finishing ANY change here – code, backtests, numbers shown to the user, docs, releases – and whenever results look surprisingly good. Catches the mistakes that already happened in this project: look-ahead and survivorship bias, unverified claims, wrong price basis, timezone/date bugs, silent failures, untested UI, secrets in git.
---

# Unsloppy – finish work properly

Run through every section that applies before saying "done". If a check fails, fix it or say plainly that it is not done.

## 1. Numbers and claims (the most important part)
- Never state a result you did not just measure. Quote the command/test that produced it.
- A result that looks great is a bug until proven otherwise. Past examples here: +17%/yr and +12%/yr momentum edges both came from look-ahead (picking today's winners / an approximate universe); with real Nifty 50 membership it lost to the index.
- Backtests must be point-in-time: only data known on that day, only stocks that were in the index then (`inNifty50`), signal at the close → fill at the next open.
- Benchmark against the index **with dividends** (NIFTYBEES / total return), after costs and tax, not the price index.
- Choose settings on one period, test once on a locked holdout. Never re-tune after looking at the holdout; if you look, label anything later as post-hoc.
- Report bad results as clearly as good ones, in the app and in replies. Update every place that repeats a number (app text, README, handoff) when it changes – grep for the old value.

## 2. Data and dates
- Do not invent tickers, dates or index changes. Verify against the source (Yahoo request, NSE data) and say when something is approximate or missing.
- Yahoo quirks: `range=max` returns MONTHLY bars (use `period1=0&period2=now`); adjusted vs raw prices differ (predictions use adjusted `ac`, trades use raw `o/c` – convert cones with f = adjusted/raw); today's half-formed candle must be dropped while the market is open; use each exchange's own `gmtoffset`, never IST for other countries.
- Short history: indicators like the 200-day average need a fallback or they silently switch filters off (the early-2008 Nifty bug).
- Splits/dividends: test that running a period in one go equals running it in steps (`inc.js`, `rotinc.js` style checks).

## 3. Code
- Read the code you change; match the existing style (plain JS, no build step, d8-safe Java: no anonymous inner classes).
- No silent failures: errors go to the log/errors file or the UI; empty catch blocks only where losing the data is harmless, with a comment.
- No busy loops; no unbounded arrays in saved state (cap them); write state atomically.
- Name clashes: search for an existing function name before adding one.
- Remove debug leftovers and dead code you added.

## 4. Testing
- Engine/logic: run it in Node on real saved data; check edge cases (new account, missed days, market closed/open, empty lists).
- UI: drive it with Playwright headless (390×844 for the phone app), routing Yahoo to saved JSON; check there are no page errors, look at a screenshot of anything visual, test light and dark.
- Time-dependent features: fake the clock (`page.clock.install`) instead of waiting for market hours.
- Re-run the existing regression tests after the change, not just the new one.

## 5. Shipping
- Update `app/README.md`, `pc/README.txt` and `handoff/MOLI_TRADER_HANDOFF.md` when behaviour changes.
- Build the APK with the same keystore; bump VERSION_CODE.
- Never commit secrets: `app/android/keystore/`, zips containing it, `.env`, data folders (`moli-data/`). Check `git status` before committing.
- Commit with a clear message, push to the working branch, PR + merge when the user wants it merged.

## 6. Talking to the user
- Short: what changed, what it measured, what they need to do (if anything). No overselling; say what was not tested and why.
- Paper trading only – never imply real-money results or advice.
