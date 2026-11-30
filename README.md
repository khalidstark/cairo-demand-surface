# cairo-demand-surface

Greater Cairo has no open map of where people are by hour of day below district level: the census is released rarely and at shiakha level, and WorldPop is a static 100 m grid. This repo builds a shared demand surface for the GIW26 Greater Cairo work: **7,276 functional spatial units** (VTG-Pop recipe, RES_113) with population, jobs and 90% intervals, plus an **hourly demand surface** (RES_078 adapted) calibrated on 22,220 real Transport for Cairo trips. Other modules of the project (micromobility hubs, microbus coverage, EV charging, heat exposure) read it through one small API. Unit-level accuracy and absolute hourly levels are not independently validated, and the measured gain over simple baselines is modest; both points are spelled out below.

![Viewer: trip ends per hour per km2 at 08:00, by functional unit](docs/img/pulse_trip_ends_0800.jpg)

| | |
|---|---|
| ![Residents per km2 by unit](docs/img/pulse_residents.jpg) Residents per km2, 7,276 units | ![3D relief of resident density](docs/img/pulse_3d_relief.jpg) 3D relief (`?ext=1`): height and colour = resident density |
| ![Day / night presence ratio](docs/img/pulse_day_night.jpg) Day / night: midday presence divided by night presence | ![Relative half-width of the 90% interval](docs/img/pulse_uncertainty.jpg) Uncertainty: relative half-width of the 90% interval |

<img src="docs/img/pulse_mobile.jpg" alt="Viewer on a phone" width="260">

Screenshots were retaken from `web/index.html` in this repo on 2026-11-30 after the mobility-rate correction and the assumption labels (desktop 1440x900, phone 390x844). The repo has no separate analysis figures; the numbers below come from `outputs/metrics_*.json` and `docs/METHOD.md`.

## Key results

Headline (hexagon support, spatial block CV): units model WAPE 41.6%, R2 0.74 vs aggregated WorldPop 45.3%, 0.70; 90% conformal intervals cover 88.8% of held-out blocks. Unit-level accuracy and absolute hourly levels are not independently validated.

**Population, spatial block CV (5 km blocks, 5 folds, all 1,525 TfC hexagons)**

| Estimator | WAPE | R2 | Spearman |
|---|---:|---:|---:|
| Units, ensemble B (OSM + buildings + WorldPop + 2006 census as features) | 41.6% | 0.74 | 0.80 |
| Units, ensemble A (OSM + buildings only) | 51.4% | 0.66 | 0.75 |
| WorldPop 100 m aggregated (2020), one scale factor | 45.3% | 0.70 | 0.81 |
| CAPMAS 2006 shiakha, areal weighting | 41.0% | 0.65 | 0.84 |
| Building count (scaled) | 80.4% | 0.37 | 0.63 |

* The unit model beats WorldPop aggregation by about 4 points of WAPE and 0.04 of R2. It does **not** beat the 2006-census areal-weighting baseline on WAPE. Without WorldPop (the licence-clean variant A) it is worse than WorldPop. Machine learning adds little over baselines here.
* Stable over other fold seeds and block sizes: ensemble B 42.1 to 42.6% WAPE against WorldPop 45.2 to 46.0%.
* Units: 7,276, median 19 ha (p10 4.7 ha, p90 138 ha). Totals: 18.79 M people in units (TfC hexagons 16.6 M; WorldPop 21.5 M over the same units). 4,617 units holding 16.54 M people are controlled to the TfC hexagon totals; 2,659 units (36.5% of units) holding 2.25 M people (12.0% of people) are model extrapolation (mainly new cities and fringe).
* Jobs model (TfC jobs hexagons, 5.59 M jobs): ensemble B WAPE 52.5%, R2 0.62; WorldPop-as-jobs baseline 68.1%, R2 0.32. Unit jobs (`jobs_est`, shown in the viewer) sum to 6.26 M = 5.61 M in TfC-controlled units + 0.65 M model extrapolation outside the hexagon footprint; the model before control summed to 6.15 M.
* Intervals: nominal 90% covers 88.8% of held-out blocks (84 to 93% per fold); nominal 80% covers 79.5%. Jobs: 89.3% and 79.0%. They are wide: a 90% interval spans roughly a factor of 13 around the prediction for small hexagons, 6.7 for medium, 2.6 for the largest third. Unit-level median relative half-width is +-106%.
* Hourly layer: 37.6 M trip ends per day; citywide trip ends peak at 09:00 (2.8 M per hour) and 17:00 (3.1 M), trough at 04:00 (0.2 M, inside the assumed night hours). These levels follow from 1.00 motorised trips/person/day (CREATS 2001 base year), not from counts.
* Destination weights, validated on real trips out of sample: held-out Poisson deviance falls by 39.7% (work), 27.8% (education), 26.7% (personal) against a population-only model.
* Time-specific attraction against an all-day average is mixed: 8.6% better in the AM peak, 0.2% in the PM peak, and **worse** by 2.0% midday and 5.7% in the evening.

## Data sources

Fetched 2026-11-30 unless noted. Full table with URLs and local paths: [`docs/DATA_SOURCES.md`](docs/DATA_SOURCES.md).

| Source | What it is | Licence / date |
|---|---|---|
| Transport for Cairo population and employment hexagons | 1,525 H3-8 hexagons, 16.6 M people (CAPMAS 2018), 5.59 M jobs (TfC 2019); supervision and validation target | CC BY-NC 4.0 |
| Transport for Cairo origin-destination survey | 22,220 trips with interview hour and purpose, 2021-2024 | CC BY-NC 4.0 |
| CAPMAS 2006 census via HDX | 5,718 sub-districts (shiakha); covariate and baseline | HDX "other"; cite CAPMAS |
| COD-AB administrative boundaries via HDX | admin1-3, shiakha polygons | CC BY-IGO |
| OpenStreetMap, Geofabrik Egypt extract | 21,689 POIs in 13 categories, roads, rail, water, landuse | ODbL, 2026-11-29 |
| GlobalBuildingAtlas footprints | 3,195,053 buildings; count and area only, heights unused | CC BY-NC 4.0 for the open product (see GBA licence) |
| WorldPop Egypt constrained 100 m | Baseline and feature; 21.5 M people inside the units | CC BY 4.0, 2020 |
| JICA CREATS Phase I Final Report Vol. III (2002), Table 3.9.1 | 14.4 M motorised trips / 14.4 M people in 2001 = 1.00 trips per person per day | JICA open report; PDF read 2026-11-30 |

**What is not real, or is assumed**

* **No unit-level truth.** Accuracy is measured at hexagon support (about 87 ha) only. The TfC target is itself largely a shiakha-level surface (shiakha means explain 80% of the variance of log hexagon density), so it cannot reward allocation skill below that.
* **No phone, GPS or counter data.** RES_078 is supervised by phone GPS; here the hourly layer is a calibrated structural model, not a learned regression. Hourly presence is inferred.
* **Absolute hourly level is sourced but old and unvalidated**: 1.00 motorised trips/person/day from the CREATS 2001 base year, applied to the 2018 population; walking is excluded and there are no counts to check it. (Until 2026-11-30 the repo used 1.05 from a secondary summary that had not been checked against the report.)
* **Hour-of-day shape** comes from survey interview hours, which proxy trip time; fieldwork schedules are not uniform. The survey covers 06:00-23:59 only (2 of 22,220 interviews fall in hours 0-5); hours 0-5 are **assumed**: set to 25% of the 21-23h rate.
* **Dwell times** are assumed priors (work 8 h, school 5.5 h, errands 1.5 h) scaled by one fitted factor (k = 0.70: work 5.6 h, school 3.9 h, errands 1.05 h). Weakly identified; indicative only.
* **Unit-level intervals** add a 15% total-uncertainty term (assumed) and an allocation term that is a heuristic; their coverage was not tested.
* Units outside the TfC hexagon footprint are extrapolated by the model (`pop_source = model_extrapolated`): 12.0% of people, 10.3% of jobs.
* School places are proxied by the number of OSM education POIs. The full list of assumed inputs is in `docs/METHOD.md` section 7; the viewer repeats the relevant ones under each layer.
* Pricing in the business model is assumption only; no price discovery was done.
* Not found: a shiakha-level census more recent than 2006. A CAPMAS 2017 shiakha table would be the best extra supervision.

## Method in brief

Depth, including what was deliberately not done: [`docs/METHOD.md`](docs/METHOD.md).

1. **Functional spatial units** (`02_build_units.py`): U = S ∩ T ∩ D, where S = CAPMAS shiakha polygons (qism/markaz where there is no shiakha), T = Voronoi cells of 697 education and 932 health POIs, D = faces of the major road network plus railways, rivers and canals, restricted to a built-up mask.
2. **Constrained merge (the operations-research step)**: S∩T∩D gives 35,112 fragments. Minimise the number of fragments subject to a minimum size and to units never crossing a shiakha boundary, solved greedily (smallest first, merged into the neighbour with the longest shared border inside the same shiakha). Result: 7,276 units, each inside one shiakha or qism, so every unit can be reconciled to an official count.
3. **Population and jobs models** (`03`, `04`, `popmodel.py`): about 45 features per unit (buildings, POIs, road structure, landuse, 1-hop neighbour means; optionally WorldPop and the 2006 census). Weak supervision as in VTG-Pop: unit predictions are summed to hexagons and trained against hexagon totals only. Two learners: a log-linear Poisson model and gradient boosting with an iterative proportional-fitting loop. No Transformer or trained GNN was used.
4. **Validation**: spatial block cross-validation with 5 km blocks; units touching a held-out hexagon are removed from training (no leakage). A random-fold CV is in `outputs/metrics_pop.json` but is not comparable with the spatial numbers.
5. **Final estimates** (`05_demand_surface.py`): model prediction rescaled so that units inside the TfC hexagon footprint reproduce the hexagon totals; extrapolated elsewhere.
6. **Hourly demand surface**: stocks per unit (residents, jobs, school places, activity POIs), arrival profiles per purpose from the 22,220 OD trips, attraction weights fitted on real trip destinations by non-negative Poisson regression, dwell times, and conservation (presence sums to the same total every hour). Uncertainty from 60 Monte Carlo draws.
7. **Uncertainty**: split conformal intervals with spatial-block calibration, Mondrian by predicted-size tercile, validated on held-out blocks at hexagon level.

Validated versus inferred, from METHOD.md:

| Claim | Status |
|---|---|
| Purpose-specific destination weights predict where trips go | Validated (spatial-block CV, real trips) |
| Dwell model reproduces the going-home hour profile | Partly validated (correlation 0.68 against 0.60 for a naive 8-hour shift) |
| Time-specific attraction beats a static surface | Mixed |
| Hour-of-day shape | Inferred from interview hours |
| Absolute level (trip ends per hour) | Sourced (CREATS 2001 rate) but old; not validated |
| Night hours 00-05 | Assumed |
| Hourly presence (people present) | Inferred |

Use the hourly layer for relative patterns by daypart, not as measured counts.

## Business model and verdict

Detail: [`docs/BUSINESS_MODEL.md`](docs/BUSINESS_MODEL.md). Pitch text: [`docs/PITCH.md`](docs/PITCH.md).

The demand surface is an enabling layer for the other hackathon modules. **It is not a stand-alone venture today.**

* What could be sold: the unit layer with `pop_api`, the hourly layer, and a refresh pipeline. The open-data core is free to reproduce, so revenue would have to come from service: calibration to a client's own data, custom units, keeping the layer fresh.
* Likely buyers: EV-charging developers and micromobility/microbus operators first; governorates through donor projects; retail site selection.
* Indicative prices (city-wide licence 3k-10k USD/yr, project fees 20k-60k USD) are assumptions, not market evidence.

Against it:

1. WorldPop is free and hard to beat at hexagon level; buyers may not pay for a modest gain.
2. The hourly layer has no mobile-phone validation; a serious buyer will ask for a pilot against their own data.
3. The CC BY-NC licence on the TfC data used for calibration **prohibits commercial use** of the calibrated product. A commercial version needs a licence from Transport for Cairo or re-calibration on other data.
4. OSM POI coverage in Egypt is incomplete, which biases POI-driven features toward better-mapped districts.

Most credible path: bundle with one concrete client (an EV-charging or micromobility launch), recalibrate the hourly curves on their logs, then offer the refreshed layer as a subscription.

## How to run

**Viewer** (one static HTML file; needs internet for MapLibre, deck.gl and the basemap):

    cd web && python3 -m http.server 18723

Open http://localhost:18723 (MapLibre + deck.gl; works on phones). URL parameters: `?m=pop|demand|presence|dn|wp|unc` (layer), `&h=0..23` (hour), `&ext=1` (3D relief). The 3D relief extrudes the units themselves; it needs no building tiles and no extra files.

**Pipeline** (about 30 min under load, 5 min unloaded):

    python scripts/01_extract_osm.py
    python scripts/02_build_units.py
    python scripts/03_features.py
    python scripts/04_population_model.py          # population
    python scripts/04_population_model.py jobs     # jobs
    python scripts/05_demand_surface.py
    python scripts/06_export_web.py                # writes web/data/
    python scripts/07_publish.py --ready           # writes the shared outputs; READY only if all checks pass

* Raw inputs are **not** downloaded by these scripts. They are read from `data/raw/` and from sibling folders next to this repo (`scripts/common.py`, paths relative to the repo's parent folder): the TfC files in `../cairo-microbus-feeder/data/raw/tfc/`, the OSM extract and WorldPop raster in `../cairo-lastmile-micromobility/data/raw/`, and the GlobalBuildingAtlas parquet in `../_shared_data/processed/`. To use other locations set `CAIRO_TFC_DIR`, `CAIRO_OSM_PBF`, `CAIRO_WORLDPOP_TIF` or `CAIRO_SHARED_DATA`.
* `data/raw/` and `data/processed/` are git-ignored. `outputs/metrics_*.json` and `web/data/` are committed, so the viewer and the documents work without re-running anything.
* There is no requirements file. The scripts import: geopandas, pandas, numpy, scipy, shapely, pyproj, pyogrio, pyarrow, rasterio, scikit-learn.

**Outputs for other modules**: `../_shared_data/population/` (`units.parquet`, `hourly_demand.parquet`, `pop_api.py`, `README.md`, `READY`). `pop_api.py` provides `load_units`, `assign_units`, `aggregate_points`, `aggregate_polygons`, `population_within`, `hourly`, `production_attraction`.

## Repo layout

    scripts/01..07           pipeline steps; common.py (paths), popmodel.py (weakly supervised models)
    shared/pop_api.py        API copied to the shared folder by 07_publish.py
    outputs/metrics_*.json   population, jobs and demand metrics
    outputs/shot_*.png       earlier viewer screenshots
    web/index.html           the viewer ("Cairo Pulse")
    web/data/                units.geojson (7.8 MB), meta.json
    docs/                    METHOD, DATA_SOURCES, BUSINESS_MODEL, PITCH
    docs/img/                README screenshots (pulse_*.jpg are current; viewer_*.png are older)
    data/raw, data/processed git-ignored

## Limitations

* Unit-level accuracy is not established; only hexagon-level accuracy is measured. Treat `pop_est` of a single small unit as an order of magnitude; sums over many units are much better determined.
* The accuracy gain over WorldPop is modest, and the 2006-census areal-weighting baseline is slightly better than the model on WAPE (41.0% against 41.6%).
* Absolute hourly levels rest on a 2001 trip rate and hourly presence is inferred, with no counters or phone data in the region; hours 00-05 are an assumed floor.
* The target is a shiakha-driven surface at 87 ha support.
* OSM POIs in Egypt are incomplete (about 1,650 education plus health anchors and 21,689 POIs for 18.8 M people); features concentrate in well-mapped districts.
* GlobalBuildingAtlas heights are biased low, so only building count and area are used.
* WorldPop, TfC and the 2006 census have three different vintages (2020, 2018, 2006). New-city growth is the main extrapolation risk.
* No ablation of unit designs was run; with truth only at hexagon support it could not discriminate between them.
* The pipeline reads raw inputs from sibling folders (relative paths, overridable by environment variables); it does not download them.

## Data credits and licences

* Population, employment and OD survey data: CAPMAS via Transport for Cairo, CC BY-NC 4.0. Non-commercial: this applies to the calibrated outputs in this repo.
* CAPMAS 2006 census via HDX ("other" licence; cite CAPMAS).
* Administrative boundaries: COD-AB via HDX, CC BY-IGO.
* Map data (c) OpenStreetMap contributors, ODbL (Geofabrik extract).
* GlobalBuildingAtlas building footprints (CC BY-NC 4.0 for the open product; see the GBA licence).
* WorldPop (www.worldpop.org), Egypt constrained 100 m 2020, CC BY 4.0.
* Basemap: (c) OpenStreetMap contributors, (c) CARTO.
* Methods: VTG-Pop (Nasralli et al., SIGSPATIAL 2026) and Dynamic Population Estimates from Ground Features (Tan and Krumm, SIGSPATIAL 2026). VTG-Pop's code was read and cloned, not executed.
