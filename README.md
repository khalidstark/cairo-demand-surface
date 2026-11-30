# cairo-demand-surface

Shared demand surface for the GIW26 Greater Cairo work: **7,276 functional spatial units** (VTG-Pop recipe, RES_113) with population, jobs and 90% intervals, plus an **hourly demand surface** (RES_078 adapted) calibrated on 22,220 real Transport for Cairo trips.

* Outputs for other modules: `/Users/khalid/projects/_shared_data/population/` (`units.parquet`, `hourly_demand.parquet`, `pop_api.py`, `README.md`, `READY`).
* Viewer: `cd web && python3 -m http.server 18723`, open http://localhost:18723 (MapLibre + deck.gl; works on phones).
* Docs: `docs/METHOD.md` (what is validated vs inferred), `docs/DATA_SOURCES.md`, `docs/BUSINESS_MODEL.md`, `docs/PITCH.md`.
* Pipeline: `scripts/01_extract_osm.py` to `07_publish.py`; metrics in `outputs/metrics_*.json`.

Headline (hexagon support, spatial block CV): units model WAPE 41.6%, R2 0.74 vs aggregated WorldPop 45.3%, 0.70; 90% conformal intervals cover 88.8% of held-out blocks. Unit-level accuracy and absolute hourly levels are not independently validated.

![viewer](docs/img/viewer_trip_ends_0800.png)
