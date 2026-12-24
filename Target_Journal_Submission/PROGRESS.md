# Progress log

If the session ends, say "continue": resume from the first unchecked item.

## Environment
4 CPU cores, 15 GB RAM, no GPU, open network. Publisher sites refuse automated page fetches, so publisher facts are read through a search index.

## Decisions
| Date | Decision | Reason |
|---|---|---|
| 2026-12-24 | Journal: Smart Agricultural Technology (Elsevier) | Only one of 25 journals with a published submission-to-acceptance time <= 72 days (69) and a source for JCR Q1. Own sample of 62 papers gives a median of 90.5 days: risk recorded |
| 2026-12-24 | Topic: mismatch between observed weather (training) and forecast weather (deployment) in 1-7 day soil moisture forecasting | Open data, fits CPU, gap not covered for soil moisture; known for streamflow (BiasCast, AIFL), so the claim is limited |
| 2026-12-24 | Data: USCRN (72 stations after QC), USDA SCAN (131), archived GFS forecasts from dynamical.org | Public domain / CC BY 4.0. Open-Meteo rejected: daily quota already exhausted on this address |
| 2026-12-24 | GFS 18 UTC cycle of day t for a forecast issued at local midnight ending day t | Public several hours before issue time: no look-ahead |
| 2026-12-24 | Weather inputs limited to precipitation, Tmax, Tmin | The only daily variables SCAN shares with USCRN; solar and humidity tested on USCRN only |
| 2026-12-24 | SCAN is a replication, not a zero-shot transfer target | SCAN daily values are end-of-day readings, USCRN values are daily means |

## Stages
- [x] 1 Journal selection
- [ ] 2 Topic selection
- [ ] 3 Literature matrix and novelty check
- [ ] 4 Study plan (before main experiments)
- [ ] 5 Code, experiments, results
- [ ] 6 Manuscript
- [ ] 7 Ten review rounds
- [ ] 8 Final checks and package
