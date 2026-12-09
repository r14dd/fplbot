# Model diagnostics, GW4-14 (run 2026-12-09)

Scripts, rerun with `SSL_CERT_FILE=/etc/ssl/cert.pem python3 analysis/<name>.py`.
Both read the element-summary cache like `backtest.py`, with no lookahead.
Population: ~4,850 player-gameweeks; injury news is not rebuilt, so absentees
count as zero-minute games and push the over-prediction up.

Decision: model unchanged. Rerun after GW19 with 5 more weeks of data.

## minutes.py

- Oracle minutes (actual minutes substituted for predicted): RMSE 2.603 -> 2.226.
  That is the ceiling for any minutes model.
- Last-3-games minutes in place of the season average: 2.592. 50/50 blend: 2.569.
  Best gain 0.03, 8% of the ceiling.
- Likely starters (predicted 45+ min) are over-predicted by ~8 minutes
  (+0.34 to +0.46 xP). Part of that is the absentee artefact above.
- Conclusion: the rest is rotation and injury noise. No cheap minutes fix.

## residuals.py

| Test | Result |
|---|---|
| Home vs away | bias +0.12 vs +0.11 |
| FDR 2-5 | bias 0 to +0.19, no trend |
| Team | worst MUN +0.53, no team stands out |
| Player persistence | corr 0.12 of residuals, even vs odd gameweeks (n=304): no hidden player skill |
| Calibration | xP 5+ over-predicted +0.68, xP <1 under-predicted -0.22 (predictions too spread) |
| Data depth | 6-15 nineties of data: over-predicted ~+0.4 |
| Linear recalibration, fit GW4-8, hold GW9-14 | hold RMSE 2.557 -> 2.539 global (a=0.37, b=0.80); per-position 2.545 (worse) |
| Slope by position | GKP 1.11, DEF 0.91, MID 0.66, FWD 0.96 |

- A global recalibration gains 0.018 RMSE (0.7%) and does not change rankings,
  so it moves no transfer or captain pick. Not applied.
- MID slope 0.66 hints midfielders are over-rated against forwards. The
  per-position fit did not beat the global one out of sample. Recheck after GW19.
- Captain: model 47 pts vs 46 always-top-scorer vs 71 own picks (backtest.md).
  Nothing above explains the gap; treat the model's captain as a tiebreaker.

## Chips (2026-12-09)

- No blank or double gameweeks scheduled GW15-20.
- Free Hit gain over the unchanged squad: GW15 +3.6, GW16 +1.5, GW17 +2.1,
  GW18 +1.8, GW19 +2.3 (captain included). Hall to Gabriel (+3.92) beats it.
- Bench Boost bench xP (Hall to Gabriel made): GW15 15.3, GW16 16.8,
  GW17 17.6, GW18 16.5, GW19 17.3. Plan: Bench Boost GW17, Free Hit held for a
  blank/double in GW18-19 or played GW19. Both expire after GW19.
