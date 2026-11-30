"""Publish the shared output contract to /Users/khalid/projects/_shared_data/population/ and (only if all checks pass and --ready) write READY."""
import geopandas as gpd, pandas as pd, numpy as np, json, shutil, sys
from common import *
dst = SHARED/'population'; dst.mkdir(parents=True, exist_ok=True)
U = gpd.read_parquet(PROC/'units_final.parquet'); Hh = pd.read_parquet(PROC/'hourly_demand.parquet')
mp = json.load(open(OUT/'metrics_pop.json')); mj = json.load(open(OUT/'metrics_jobs.json')); md = json.load(open(OUT/'metrics_demand.json'))
# ---- checks
chk = {
 'crs_32636': U.crs.to_epsg() == 32636, 'unique_ids': U.unit_id.is_unique, 'valid_geoms': bool(U.geometry.is_valid.all()),
 'no_nan_pop': bool(U[['pop_est','pop_lo','pop_hi','area_m2','n_poi','n_buildings']].notna().all().all()), 'interval_order': bool(((U.pop_lo <= U.pop_est + 1e-6) & (U.pop_est <= U.pop_hi + 1e-6)).all()),
 'hourly_complete': len(Hh) == 24 * len(U) and set(Hh.unit_id) == set(U.unit_id), 'hourly_no_nan': bool(Hh[['demand_index','lo','hi']].notna().all().all()),
 'hourly_interval_order': bool(((Hh.lo <= Hh.demand_index + 1e-4) & (Hh.demand_index <= Hh.hi + 1e-4)).all()),
 'pop_total_sane': 12e6 < U.pop_est.sum() < 25e6, 'mean_demand_index_1': abs(Hh.demand_index.mean() - 1) < 1e-3}
print(chk); ok = all(chk.values())
U.to_parquet(dst/'units.parquet'); Hh.to_parquet(dst/'hourly_demand.parquet')
shutil.copy(ROOT/'shared/pop_api.py', dst/'pop_api.py')
b = mp['spatial_cv']; best = mp['best_model']; bl = mp['baselines_spatial_cv']; f = lambda d: f"WAPE {d['all']['WAPE']*100:.0f}%, R2 {d['all']['R2']:.2f}, RMSE {d['all']['RMSE']:,.0f}"
cv = mp['conformal_split_spatial_blocks']
readme = f"""# Greater Cairo demand surface (shared)  -  repo: /Users/khalid/projects/cairo-demand-surface

Status: {'READY marker present when validated (see READY file)' if ok else 'PRELIMINARY'}.  Built {pd.Timestamp.today().date()}.

## Files
| file | content |
|---|---|
| `units.parquet` | {len(U):,} functional spatial units, GeoParquet, **EPSG:32636**. Columns: `unit_id` (int, join key), `pop_est`, `pop_lo`, `pop_hi` (people, 90% interval), `area_m2`, `n_poi` (OSM POIs), `n_buildings` (GlobalBuildingAtlas footprints); extras: `jobs_est/lo/hi`, `pop_model` (pure model prediction), `pop_source`, `wp_pop` (WorldPop 2020 summed over the same unit), `bld_area_m2`, `density_pop_km2`, `presence_peak_hour`, `presence_day_night_ratio`, `shiakha_code/shiakha_ar/qism_en/governorate` |
| `hourly_demand.parquet` | `unit_id, hour (0-23), demand_index, lo, hi` plus `presence` (people present, persons), `prod`, `attr` (trip-end intensities, persons per hour). `demand_index` = (prod+attr) relative to the average unit-hour (mean over all rows = 1). lo/hi = 5th/95th percentile of a 60-draw Monte Carlo |
| `pop_api.py` | `load_units`, `assign_units`, `aggregate_points`, `aggregate_polygons`, `population_within`, `hourly`, `production_attraction`, `PERIODS` |
| `READY` | written only when all checks pass |

Quick use for a gravity model: `P = pa.production_attraction(range(7,10))['prod']`, `A = pa.production_attraction(range(7,10))['attr']` (AM peak); `pa.aggregate_points(gdf)` for any point layer; `pa.population_within(polygons)` for catchments (e.g. isochrones).

## What the units are
VTG-Pop (SIGSPATIAL 2026 RES_113) functional spatial units: U = shiakha (CAPMAS, COD-AB admin3; qism where no shiakha exists, e.g. new cities) ∩ Voronoi cells of 1,629 OSM school/health anchors ∩ faces of the motorway-to-tertiary road, rail, river and canal network, then small fragments (<2.5 ha, or <40 buildings and <10 ha) merged into the neighbour with the longest shared border **inside the same shiakha**. Units cover the built-up area only (200 m building-density mask), so there are gaps in the desert; `assign_units` snaps points to a unit within 300 m, else -1. Median unit 19 ha (p10 4.7 ha, p90 138 ha).

## Population: how good is it (hexagon support, spatial block CV, 5 km blocks)
Ground truth = TfC/CAPMAS-2018 population in 1,525 H3-8 hexagons (16.6 M). Best model `{best}` (units; WorldPop+2006-census as features): {f(b[best])}. WorldPop 100 m aggregated: {f(bl['WorldPop 100 m (aggregated, 2020)'])}. 2006 census areal weighting: {f(bl['Census 2006 shiakha, areal weighting'])}. Building-count baseline: {f(bl['Building count'])}. OSM+buildings-only model (no WorldPop): {f(b['ensA'])}.
Intervals (split conformal, calibrated on one spatial fold and tested on another): 90% nominal -> {cv[0]['coverage_heldout_blocks']*100:.1f}% covered on held-out blocks; 80% nominal -> {cv[1]['coverage_heldout_blocks']*100:.1f}%.

## Caveats (read these)
1. **Unit-level accuracy is not measured**: no truth exists below hexagon (about 0.87 km2) support, as in the VTG-Pop paper (sector-level supervision only). Inside the TfC hexagon footprint (`pop_source == tfc2018_hex_controlled`) unit totals are rescaled to the TfC hexagon totals (allocation inside hexagons is the model's); elsewhere (`model_extrapolated`, mostly new cities and the fringe) the model is extrapolated and the uncertainty is larger.
2. Population year: CAPMAS 2018 (via TfC). WorldPop is 2020. Growth since then is not modelled.
3. TfC data (hexagons, jobs, OD trips) are **CC BY-NC**: commercial use of derived products needs a licence.
4. Hourly demand: the *shape* by purpose is estimated from the TfC OD survey interview time (a proxy for trip time; the survey covers 06:00-23:59 only, so night hours 0-5 are an assumed floor). Absolute levels assume 1.05 trips/person/day (JICA CREATS 0.95-1.16, secondary source). No mobile-phone or counter validation exists. Measured: time-specific attraction beats static residents for AM-peak destinations, and does about as well as static jobs; time variation improves fit over the all-day average only in the AM peak (see METHOD.md).
5. `pop_lo/hi` at unit level add an allocation term from model disagreement (heuristic); only the hexagon-level part is validated.
6. Jobs: TfC hexagon jobs (5.59 M, 2019) are the supervision; jobs model spatial-CV WAPE {mj['spatial_cv'][mj['best_model']]['all']['WAPE']*100:.0f}%, R2 {mj['spatial_cv'][mj['best_model']]['all']['R2']:.2f} (WorldPop-as-jobs baseline: R2 {mj['baselines_spatial_cv']['WorldPop 100 m (aggregated, 2020)']['all']['R2']:.2f}).
"""
(dst/'README.md').write_text(readme)
if ok and '--ready' in sys.argv:
    (dst/'READY').write_text(f"validated {pd.Timestamp.now().isoformat()} checks={json.dumps({k: bool(v) for k, v in chk.items()})}\n"); print('READY written')
print([p.name for p in dst.iterdir()], sum(p.stat().st_size for p in dst.iterdir())/1e6, 'MB')
