# Next

State carried over from the old Mac on 2026-11-12.

## Next steps
1. GW16 (deadline Sat 19 Dec 11:00 UTC): Van Hecke to Muharemović@LEE made 2026-12-15 and synced (0 FT, £0.9m ITB). Bench Boost is being played in GW16 (decided 2026-12-15; `chips` gave GW16 18.5 vs GW17 17.7 bench xP). `chips` reads used chips from the entry history, so it shows "already used" only after the deadline. Check Friday team news for all 15. The 2026-12-15 run was made with all GW15 fixtures played but bootstrap still showing GW15 `finished: false` (bonus unconfirmed): after it flips, refetch the element-summary cache and rerun `python3 backtest.py`. Each week: refetch the cache (no command for it; loop `api.element_summary(pid, force=True)` over bootstrap elements, 683 requests), bump `LAST` (now 15) in `backtest.py`, rerun the backtest, then `./weekly.sh` with `FPL_ENTRY=6412208`. No doubles, blanks or unscheduled fixtures in GW16-24 (checked 2026-12-15).
2. Chips: wildcard resets at GW20 (not 19). First-set Bench Boost and Free Hit are unused and expire after GW19. `run.py squad --start 20` plans the wildcard squad.
3. Backtest GW4-15 (2026-12-15, GW15 bonus unconfirmed): RMSE 2.61, bias +0.12; captain 58 pts vs 52 always-top-scorer vs 77 your picks (all Haaland). By position (all players) DEF +0.24, MID +0.09, FWD -0.11.

3b. Diagnostics 2026-12-09 (`analysis/`, results in `analysis/FINDINGS.md`): no fixable bias found, model unchanged. Rerun both scripts after GW19; check whether MID is over-rated vs FWD. `run.py chips` plans them (rerun each week); `week` now ends with a model track record, skipped when the element-summary cache is incomplete. Chip plan: Bench Boost GW16 (see 1), Free Hit for a blank/double in GW17-19 else GW19.

4. Transfers made before a deadline are invisible to the public API: `sync --entry 6412208 --made OUT=IN ...` applies them (bank, selling prices, FT). The logged-in `my-team` endpoint was dropped: PingOne bearer token, short-lived, browser-only.

## Gotchas
- `weekly.sh` copies bootstrap and fixtures to `data/snapshots/YYYY-MM-DD/` on every run (first one 2026-12-15); earlier weeks' prices and injury flags are gone. `data/` is gitignored and lives only on this Mac.
- xG team ratings in place of FDR were tried on 2026-11-27 (fit GW4-7, hold GW8-11): hold RMSE 2.545 vs FDR 2.542, reverted. Turning the fixture term off entirely costs only 0.004, so fixture reworks won't move the model; look at minutes or the per-90 baseline instead. The backtest window is now GW4-14 (fit 4-8, hold 9-14); the element-summary cache was refetched 2026-12-07 and holds GW14.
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
