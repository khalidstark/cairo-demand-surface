# Method: functional spatial units and an hourly demand surface for Greater Cairo

Papers followed: **RES_113 VTG-Pop** (Nasralli et al., SIGSPATIAL 2026; functional spatial units, weak supervision from aggregated counts, code https://github.com/IssaNasralli/VTG-Pop, read and cloned shallow, not executed) and **RES_078 Dynamic Population Estimates from Ground Features** (Tan and Krumm, SIGSPATIAL 2026; hourly population from static POI and road features, code https://github.com/FumeiYoruu/dynamic-population-estimates).
Both papers' own evidence is stated up front because it frames what we can claim: VTG-Pop validates only at sector level (R2 0.91 in Tunisia) and says FSU-level accuracy is not established; RES_078 validates against phone GPS, which we do not have for Cairo.

## 1. Functional spatial units (script `02_build_units.py`)
Following the paper's U = S ∩ T ∩ D:
* **S**: CAPMAS shiakha polygons (COD-AB admin3, 750 in the study box); where the built-up area has no shiakha (new cities) the qism/markaz polygon is used (code suffix `_Q`, 1,124 units).
* **T**: Voronoi cells of functional anchors (697 OSM education and 932 OSM health POIs; the paper uses schools, and reports health centres as a viable alternative).
* **D**: faces of the motorway/trunk/primary/secondary/tertiary network plus railways, rivers and canals (24,754 faces).
* Restricted to a built-up mask (200 m cells with at least 3 GlobalBuildingAtlas footprints, closed and dilated), which covers 99.5% of the 3.18 M building footprints.
* **Constrained merge (the operations-research step)**: S∩D∩T gives 35,112 fragments. This is a constrained partition problem: minimise the number of fragments subject to a minimum size and to units never crossing a shiakha boundary (so every unit stays census-compatible). We solve it greedily (smallest first, merge into the neighbour sharing the longest border inside the same shiakha). Small = under 2.5 ha, or under 40 buildings and under 10 ha. Result: **7,276 units**, median 19 ha (p10 4.7 ha, p90 138 ha), versus 175,725 non-zero WorldPop cells.
Not done: an ablation of unit designs (shiakha only, Voronoi only, road only, FSU) as in the paper's Table 2. With truth only at hexagon support (about 87 ha) it cannot discriminate between designs finer than that, so we did not claim it.

## 2. Population model (scripts `03_features.py`, `04_population_model.py`, `popmodel.py`)
**Target (real, cited)**: Transport for Cairo population hexagons (H3 level 8, 1,525 hexagons, 16.6 M people, CAPMAS 2018 population). **Second official check**: CAPMAS 2006 census at shiakha level (HDX, 5,718 sub-districts; 99.7% of our shiakhas match; 17.5 M people), used as a covariate and as a baseline, not as truth for 2018.
We found by inspection that shiakha means explain 80% of the variance of log hexagon density, i.e. the TfC target is itself largely a shiakha-level surface; the target cannot reward sub-shiakha allocation skill beyond what it contains.

**Features per unit (about 45)**: building count, footprint area, mean footprint; OSM POIs in 13 categories; road length by class, intersections, road-type entropy and major-road ratio (the RES_078 road features); landuse shares; distance to centre; compactness; 1-hop neighbour means over the unit adjacency graph (a fixed message-passing step standing in for VTG-Pop's GNN); optionally WorldPop 2020 summed over the unit and the 2006 shiakha count spread by buildings.

**Weak supervision (the VTG-Pop idea)**: unit predictions are summed to hexagons with building-share weights `f(u,h)` and trained against hexagon totals only. Two learners: (a) log-linear Poisson model minimising the aggregated Poisson loss with L-BFGS; (b) gradient boosting with an iterative proportional-fitting loop (pseudo-targets = hexagon total × current unit share, three rounds). Units touching a held-out hexagon are removed from training in every fold (no leakage). Not used: the Transformer on 96x96 raster patches or a trained GNN. We have no satellite stack here and no sub-hexagon truth to justify a 20-million-parameter model; the honest finding below is that learned structure adds little over simple baselines.

### Result: spatial block cross-validation (5 km blocks, 5 folds, hexagon support, all 1,525 hexagons)
| Estimator | WAPE | R2 | RMSE (people/hex) | Spearman |
|---|---|---|---|---|
| **Units, ensemble B (OSM + buildings + WorldPop + 2006 census as features)** | **41.6%** | **0.74** | 8,784 | 0.80 |
| Units, GBM B | 40.6% | 0.72 | 9,018 | 0.80 |
| Units, ensemble A (OSM + buildings only, no WorldPop, no census) | 51.4% | 0.66 | 9,999 | 0.75 |
| Units, Poisson log-linear A | 57.9% | 0.55 | 11,464 | 0.74 |
| WorldPop 100 m aggregated (2020), one scale factor | 45.3% | 0.70 | 9,395 | 0.81 |
| CAPMAS 2006 shiakha, areal weighting | 41.0% | 0.65 | 10,079 | 0.84 |
| CAPMAS 2006 shiakha, building-weighted | 43.9% | 0.64 | 10,260 | 0.83 |
| Building count (scaled) | 80.4% | 0.37 | 13,588 | 0.63 |
| Building footprint area (scaled) | 85.2% | 0.35 | 13,730 | 0.57 |
WAPE = sum of absolute errors over sum of truth. Stability over other fold seeds and block sizes (3 km, 5 km): ensemble B 42.1 to 42.6% vs WorldPop 45.2 to 46.0%.
**Honest reading**: with WorldPop and the old census as inputs the unit model beats WorldPop aggregation by about 4 points of WAPE and 0.04 of R2, which is real but modest, and it does **not** beat the 2006-census areal-weighting baseline on WAPE. Without WorldPop (OSM + buildings only, which is the licence-clean variant) it is worse than WorldPop. Building count and footprint area alone are poor (Cairo's heights are biased low in GBA and informal dense housing breaks the count-to-people relationship). The Poisson model is the weakest learner; boosting does most of the work. So **machine learning adds little over baselines here**: the value of the product is the unit geometry (census-compatible, road- and POI-aware), the jobs and hourly layers, and the uncertainty, more than a large accuracy leap.
A random-fold CV is reported in `outputs/metrics_pop.json` but is pessimistic here, not optimistic: removing every unit that touches a held-out hexagon deletes many training units when held-out hexagons are scattered. Do not compare it with the spatial numbers.
On hexagons with at least 500 people (n=1,258): ensemble B WAPE 40.3%, median absolute percentage error 45%, R2 0.71.

### Final unit estimates (`05_demand_surface.py`)
`pop_est` = model prediction, then rescaled so that units inside the TfC hexagon footprint reproduce the TfC hexagon totals approximately (dasymetric control per unit, factor clipped to 0-4; see section 3 for why the match is not exact); elsewhere the model is extrapolated (`pop_source = model_extrapolated`, mainly new cities and fringe). The extrapolated part is 2,659 of 7,276 units (36.5% of units, 69% of unit area) but only 12.0% of people: 2.25 M of 18.79 M. (An earlier version of this file said "37% of unit mass"; that figure was the share of units, not of people.) Totals: 18.79 M people in 7,276 units = 16.54 M in TfC-controlled units + 2.25 M extrapolated (TfC hexagons 16.60 M; the model before control summed to 18.53 M; WorldPop 21.5 M over the same units; the gap to WorldPop is mostly the extrapolated fringe and WorldPop's 2020 vintage). All of these are in `outputs/metrics_demand.json` under `totals`.

## 3. Jobs model
Same machinery on TfC jobs hexagons (5.59 M jobs, 2019). Spatial-CV: best ensemble B WAPE 52.5%, R2 0.62; GBM B 50.3%, R2 0.62; WorldPop-as-jobs baseline 68.1%, R2 0.32; building footprint area 83.2%; OSM POI count R2 negative. So POI/road/building features carry real information about jobs (unlike population, where WorldPop already encodes it).
Three jobs totals appear in this project and mean different things: **5.59 M** is the TfC hexagon target (the supervision); **6.15 M** is the sum of the unit model before control; **6.26 M** is the published `jobs_est` total = 5.61 M in units controlled to the TfC hexagons + 0.65 M model extrapolation outside the hexagon footprint (10.3% of jobs). The viewer and the shared `units.parquet` carry the 6.26 M figure. The controlled part is 5.61 M and not exactly 5.59 M (population: 16.54 M against 16.60 M) because control is applied per unit, not per hexagon: a unit counts as controlled when at least half of its buildings lie inside the hexagons, and its whole estimate is multiplied by the building-weighted mean of the factors of the hexagons it touches, clipped to 0-4 (`finalize` in `05_demand_surface.py`). Hexagon totals are therefore reproduced approximately, not exactly.

## 4. Hourly demand surface (RES_078 adapted; script `05_demand_surface.py`)
RES_078 predicts hourly counts per hexagon from static POI and road features, supervised by phone GPS. We have no such counts for Cairo, so the hourly layer is a **calibrated structural model**, not a learned regression:
1. **Stocks per unit**: residents (`pop_est`), jobs (`jobs_est`), school places (education POIs), activity POIs (food, retail, malls, leisure, health, finance, worship, government, transit, tourism).
2. **Arrival profiles per purpose** (work, education, personal, home) from the 22,220 TfC OD trips by interview hour, circularly smoothed. The survey covers 06:00-23:59 only; night hours 0-5 are set to 25% of the 21-23h rate (assumption).
3. **Attraction weights per purpose** fitted on the real trip destinations by non-negative Poisson regression with spatial-block CV (below).
4. **Dwell times**: prior stays (work 8 h, school 5.5 h, errands 1.5 h, gamma shape 2) scaled by one factor k fitted so the model's implied "returns home" profile matches the observed 'going home' profile (k = 0.70: work 5.6 h, school 3.9 h, errands 1.05 h).
5. **Conservation**: everyone is somewhere; people not at work/school/activity are at home, so presence sums to the same total in every hour. Trips: **1.00 motorised linked trips/person/day**, the CREATS 2001 base year (14.4 M motorised trips / 14.4 M people; JICA, CREATS Phase I Final Report Vol. III, 2002, Table 3.9.1, p. 3-84, https://openjicareport.jica.go.jp/pdf/11709938_03.pdf, PDF read 2026-11-30; the same table forecasts 25.1 M / 20.7 M = 1.21 for 2022, and the report's home interview survey gives 1.64 linked trips per person over six years of age when walking is included). It is a 2001 rate applied to the 2018 population; no newer observed rate was found. Half of daily trips are outbound legs, returns by closure (assumed); 37.6 M trip ends per day. Before 2026-11-30 this file used 1.05 from an unverified secondary summary (39.5 M trip ends).
6. **Uncertainty**: 60 Monte Carlo draws over unit population and jobs (their intervals), bootstrap of the survey, dwell +-15%, mobility +-12%; lo/hi are the 5th/95th percentiles.
Outputs: `presence` (people present), `prod`/`attr` (trip ends per hour), `demand_index` = (prod+attr) relative to the mean unit-hour.
Citywide shape: trip ends per hour peak at 09:00 (2.8 M) and 17:00 (3.1 M), trough 04:00 (0.2 M; the trough lies in the assumed night hours).

### What is validated and what is inferred
| Claim | Status | Evidence |
|---|---|---|
| Purpose-specific destination weights (POI/jobs) predict where trips go | **Validated** (spatial-block CV, real trips) | held-out Poisson deviance reduction vs population-only: work 39.7%, education 27.8%, personal 26.7%; 2 km Spearman 0.71 / 0.45 / 0.70 vs 0.59 / 0.41 / 0.64 |
| Dwell model reproduces the 'going home' hour profile | **Partly validated** | profile correlation 0.68 vs 0.60 for a naive 8-hour shift; the model fitted on the 2021 wave predicts the 2024 wave with correlation 0.84 (but 2024 params on 2021: 0.56). Weakly identified; treat the fitted dwell hours as indicative |
| Time-specific attraction beats a static surface | **Mixed** | against all-day-average attraction, period-specific deviance improves 8.6% in the AM peak, 0.2% in the PM peak, and is **worse** by 2.0% midday and 5.7% in the evening. Against static residents it is better in every period (deviance 38% lower AM, 26% midday, 25% PM, 12% evening). For non-home destinations its 2 km Spearman is about equal to static jobs (AM 0.70 vs 0.68, midday 0.64 vs 0.64, PM 0.69 vs 0.70, evening 0.48 vs 0.50); these period comparisons use weights fitted on all destinations (in-sample), only the per-purpose deviance table above is out-of-sample |
| Hour-of-day shape | **Inferred from interview hours** | interview time proxies trip time; fieldwork schedules are not uniform; night is a floor |
| Absolute level (trip ends per hour) | **Sourced but old, not validated** | 1.00 motorised trips/person/day from CREATS 2001 (Table 3.9.1); no counters, no newer rate |
| Night hours 00-05 of every profile | **Assumed** | 2 of 22,220 interviews fall in these hours; set to 25% of the 21-23h rate |
| Hourly presence (people present) | **Inferred** | no phone or counter data in the region |
So the hourly layer should be used for relative patterns by daypart (commuting peaks, day/night role of districts), not as measured counts, and a client with its own data (ride logs, charger sessions) can convert the key curves to validated ones.

## 5. Uncertainty (split conformal with spatial-block calibration; RES_182 not needed)
Score = |log(y+200) - log(ŷ+200)| on hexagon totals, Mondrian by predicted-size tercile, calibrated on one spatial fold and tested on another (five rotations), final quantiles from all out-of-fold residuals. Coverage on **held-out blocks**: nominal 90% gives 88.8% (per fold 84 to 93%); nominal 80% gives 79.5% (71 to 85%). By size tercile 90% intervals cover 89.6 / 88.1 / 90.0%. Jobs: 89.3% and 79.0%. The intervals are wide (log radius 2.6 / 1.9 / 1.0 for small/medium/large hexagons): a 90% interval spans roughly a factor of 13 around the prediction for small hexagons, 6.7 for medium and 2.6 for the largest third: hexagon-level population is genuinely uncertain, and the intervals say so.
**Unit-level intervals** (`pop_lo/hi`): the conformal term is validated at hexagon support only. For units inside the TfC hexagons the total is controlled, so the interval keeps a 15% total-uncertainty term (assumed) plus an allocation term equal to 1.64 times the standard deviation of log predictions across the four models; elsewhere the full conformal radius is used. The allocation term is a heuristic and its coverage was not tested (no unit-level truth). Resulting unit intervals are wide: median relative half-width +-106% (25th to 75th percentile +-51% to +-717%; TfC-controlled units 4,617 holding 16.5 M people, extrapolated units 2,659 holding 2.2 M). Treat `pop_est` of a single small unit as an order of magnitude, and sums over many units as much better determined.

## 6. Sources of error to keep in mind
* TfC target is a shiakha-driven surface at 87 ha support.
* OSM POIs in Egypt are incomplete (about 1,650 education plus health anchors, 21,689 POIs for 18.8 M people); features concentrate in well-mapped districts.
* GlobalBuildingAtlas heights are biased low; only count and area are used.
* WorldPop, TfC and the 2006 census have three different vintages (2020, 2018, 2006). New-city growth is the main extrapolation risk.

## 7. Inventory of assumed, proxied and skipped inputs
Everything below is an assumption or a stand-in, not a measurement. None of it has a real source that could be fetched without new credentials (checked 2026-11-30), so each stays and is labelled here, in the README and in the viewer notes.
| Input | Value | Why it stays assumed |
|---|---|---|
| Night hours 00-05 of the arrival profiles | 25% of the 21-23h interview rate | the TfC survey has 2 interviews in these hours; no other hourly source for Cairo |
| Interview hour used as trip hour | as recorded | the survey has no trip start time field |
| Prior dwell times | work 8 h, school 5.5 h, errands 1.5 h, gamma shape 2, scaled by one fitted factor (0.70) | no time-use survey for Cairo was found |
| Outbound share of trips | half of daily trips are outbound legs, returns by closure | accounting convention |
| School places | number of OSM education POIs per unit | no open enrolment table by school |
| Mobility rate vintage | 1.00 motorised trips/person/day (CREATS 2001), applied to 2018 people | sourced, but 17 years older than the population; walking excluded |
| Monte Carlo spreads | dwell 15%, mobility rate 12% (log sd) | no evidence on these spreads |
| Unit interval terms | 15% total term for controlled units; allocation term 1.64 x sd of log predictions across four models | no unit-level truth to calibrate on |
| Control factor clip | 0 to 4 | numerical guard |
| Unit construction thresholds | 2.5 ha / 40 buildings / 10 ha merge rule; 200 m mask with at least 3 buildings | design choices |
| Population outside the TfC hexagons | model extrapolation, 2.25 M people (12.0%) and 0.65 M jobs (10.3%) | no hexagon or census target after 2006 there |
| Population year | CAPMAS 2018 (via TfC); no growth to 2026 | no newer sub-district count is published |
Skipped: the VTG-Pop Transformer and trained GNN (no satellite stack, no sub-hexagon truth); an ablation of unit designs; phone-GPS supervision as in RES_078 (no such data for Cairo); a CAPMAS 2017 shiakha table (not found on HDX).
Real inputs, for contrast: TfC/CAPMAS hexagon population and jobs, 22,220 TfC survey trips (origins, destinations, purposes, interview times), the CAPMAS 2006 census, COD-AB boundaries, OSM, GlobalBuildingAtlas footprints, WorldPop 2020.

## 8. Reproduce
`python scripts/01_extract_osm.py` ... `07_publish.py` (about 30 min under load, 5 min unloaded). Raw inputs are read from the sibling folders listed in DATA_SOURCES.md; the paths are relative to this repo's parent folder and can be overridden with environment variables (`scripts/common.py`).
