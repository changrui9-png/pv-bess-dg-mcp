# Roadmap & Known Limitations

`pv-bess-dg-mcp` is a **screening** tool for early-stage off-grid hybrid feasibility. This page lists what it
deliberately does not model yet, with links to the issues that track each gap.

## Feedback from field practitioners (Dec 2026)

After the project was shared on r/energy, an off-grid project developer (45+ projects across 150+ sites) gave four
points from field experience. They are the basis for the next round of modelling work:

1. **Discrete genset banks instead of one unit.** Remote camps usually run an N+1 bank of smaller gensets with
   spinning reserve, so individual units sit below the 30% minimum-load floor assumed by the single-generator
   dispatch. Tracked in [#13](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/13).
2. **Field conditions push minimum load up.** Wet stacking, oil contamination and shorter service intervals can
   force operators to hold a higher minimum load (~40%), charge the battery at low load, or absorb the difference
   as O&M cost; hot/high-altitude sites and poor fuel quality also raise specific fuel consumption above datasheet
   values. Partly documented; see notes in [#13](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/13).
3. **BESS container HVAC and mid-life augmentation.** In hot climates the battery-container HVAC is a material
   parasitic load that should sit in the plant energy balance, and operators tend to add capacity mid-life rather
   than wait for a single replacement year. Tracked in
   [#17](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/17) (HVAC plus ambient/altitude derating,
   superseding [#14](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/14)) and
   [#15](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/15).

### Feedback from modelling reviewers (Dec 2026)

- **Year-by-year degradation re-dispatch.** A lifetime-average retention factor smooths over step-like increases
  in genset hours and starts as usable battery capacity falls. Reviewers asked for annual dispatch with per-year
  genset hours/starts, a sensitivity band, and a clear split between fade-driven O&M/fuel cost and mid-life
  augmentation CAPEX. Tracked in [#18](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/18).
4. **Delivered fuel cost is the biggest economic risk.** Rainy-season access, storage losses and delivered price
   risk often move payback more than a small change in the Willans slope. Flat-price limitation is tracked in
   [#10](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/10).

## Open modelling gaps

| Area | Current behaviour | Issue |
| --- | --- | --- |
| Multi-genset dispatch | Single generator with a 30% minimum-load floor; staging is only compared offline via `evaluate_parallel_genset_staging` | [#13](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/13) |
| BESS auxiliary load / derating | Round-trip efficiency and optional fade only; no HVAC / thermal parasitic term or ambient/altitude derating | [#17](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/17) (supersedes [#14](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/14)) |
| Mid-life capacity | One replacement schedule plus a lifetime average retention penalty; no staged augmentation | [#15](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/15) |
| Year-by-year degradation | Single average retention factor; no annual re-dispatch, genset hours/starts trend or sensitivity band | [#18](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/18) |
| Fuel price | Flat $/L over the project lifetime | [#10](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/10) |
| Solar resource | PVGIS hourly yield only | [#9](https://github.com/changrui9-png/pv-bess-dg-mcp/issues/9) |

## Other known limitations (no issue yet)

- **Synthetic resource shapes.** Load and PV profiles are archetypes scaled by average load and peak-sun-hours.
  For bankable numbers, feed measured 8,760-row hourly load data and PVGIS hourly yield.
- **Linear Willans line.** Fuel is affine in output; real part-load curves bend at very low load. The 30% floor
  keeps the model out of the worst region but is not a substitute for measured curves.
- **Lifetime-average degradation.** Fade is priced as a single average retention factor, not as a year-by-year
  re-dispatch. It also ignores depth-of-discharge and temperature dependence.
- **Undiscounted payback.** Simple payback is not discounted, while NPV and LCOE are.
- **No unit-commitment constraints beyond min load.** Start-up cost, minimum up/down time and spinning reserve
  are not modelled yet (the reserve part is part of #13).

## How to contribute

Comments on any of the issues above are welcome, especially measured datasets (LFP fade curves, container HVAC
duty cycles, part-load fuel curves) that could replace the current screening assumptions. PRs should keep default
behaviour unchanged and add tests covering the new option.
