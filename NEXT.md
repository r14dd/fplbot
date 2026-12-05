# Next

State carried over from the old Mac on 2026-11-12.

## Next steps
1. GW14: Gabriel → Hill and Schade → Wirtz made before the deadline (applied with `sync --made` on 2026-12-05); 0 FT, £4.0m. GW14's last fixture is TOT-ARS, Sun 6 Dec 16:30 UTC; after it, rerun `./weekly.sh` with `FPL_ENTRY=6412208` for GW15 (deadline Sat 12 Dec 13:30 UTC). Check the current GW is `finished` in bootstrap before trusting a run. Each week, bump `LAST` in `backtest.py`, refetch the element-summary cache, rerun the backtest.
2. Chips: wildcard resets at GW20 (not 19). First-set Bench Boost and Free Hit are unused and expire after GW19. `run.py squad --start 20` plans the wildcard squad.
3. Backtest GW4-13 (2026-12-05): RMSE 2.60, bias +0.11; captain 41 pts vs 40 always-top-scorer vs 65 your picks (mostly Haaland). By position (all players) DEF +0.23 vs MID +0.09. GW11-12 put DEF at about +0.55, but GW13 alone was about +0.06, so no lasting DEF skew yet.

4. Transfers made before a deadline are invisible to the public API: `sync --entry 6412208 --made OUT=IN ...` applies them (bank, selling prices, FT). The logged-in `my-team` endpoint was dropped: PingOne bearer token, short-lived, browser-only.

## Gotchas
- xG team ratings in place of FDR were tried on 2026-11-27 (fit GW4-7, hold GW8-11): hold RMSE 2.545 vs FDR 2.542, reverted. Turning the fixture term off entirely costs only 0.004, so fixture reworks won't move the model; look at minutes or the per-90 baseline instead. The backtest window is now GW4-13 (fit 4-8, hold 9-13); the element-summary cache was refetched 2026-12-05 and holds GW13.
- Backtest (`python3 backtest.py`, GW4-10, 2026-11-15): model RMSE 2.60 vs 2.94 season PPG and 2.79 last-four; captain picks 49 pts vs 29 always-top-scorer. Pooled RMSE is flat over SHRINK_90S, REGRESS_W, SHRINK_STARTS, but SHRINK_STARTS=4 under-predicted nailed starters by 0.47 xP/GW (top-20 mean actual 4.59 vs 4.98 at 0), so it is now 0. The xG correction is now shrunk with the same denominator as the baseline. Fixtures barely move `pick_squad` (FDR only), so a wildcard squad is close to a points-per-90 ranking. Needs the element-summary cache in `data/`.
- python.org Python 3.14 has no CA bundle: fetches fail with CERTIFICATE_VERIFY_FAILED. Run `SSL_CERT_FILE=/etc/ssl/cert.pem ./weekly.sh`, or run `Install Certificates.command` once.
- `transfers` lists paired moves only when a buy is unaffordable as a single; club-cap-blocked pairs and the weekly report are not covered.
- `sync` before a gameweek kicks off saves the previous gameweek's squad. During a live Free Hit it saves the squad from gameweek minus one.
- Runs while a gameweek is live undercount minutes for players yet to play (`sample_games` counts the live gameweek). Decide transfers after the last fixture.
- Bootstrap `strength_attack_*` and `strength_defence_*` are all 0; only `strength_overall_*` is filled, so the fixture term uses FDR only.
- Before a deadline the public `entry/{id}/transfers/` is empty, so the pending-transfers subtraction is dead code.
- Only "until D Mon" and "Expected back D Mon" flag texts parse a return date (`fplbot/model.py:42`).
- `--lock A --lock B` keeps only B; use `--lock A B`. Ambiguous names take `Name@CLUB`.
- `player_ids` in `my_squad.json` is informational; `players` is the truth.
- The gate protects `checks.sh`, `scenarios/`, `.githooks/` and `.claude/settings.json`: changes to them commit only with `GATE_EDIT=1`, set by hand on the command line.
- zsh expands `echo ======X`; quote separators in shell calls. No ruff or pyflakes installed.
