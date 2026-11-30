# Data sources (fetched 2026-11-30 unless noted)

| # | Dataset | Source | Licence | Size / rows | Use |
|---|---|---|---|---|---|
| 1 | TfC Population & Employment H3-8 hexagons (CAPMAS 2018 population, TfC 2019 jobs) | https://data.transportforcairo.com/geoserver/ows (`geonode:cairo_population__employment_access___hexagons`), read from `/Users/khalid/projects/cairo-microbus-feeder/data/raw/tfc/` (read only) | CC BY-NC 4.0 | 1,525 hexagons, 16.6 M people, 5.59 M jobs | population and jobs supervision, validation |
| 2 | TfC Origin-Destination survey lines 2021-2024 (`geonode:trip_lines`), fields include survey_time, trip_purpose | same WFS, same folder | CC BY-NC 4.0 | 22,220 trips | hourly profiles, destination weights, validation |
| 3 | CAPMAS 2006 census, 5,718 sub-districts (shiakha), 360 districts, 29 governorates | HDX "Egypt - Population Statistics" https://data.humdata.org/dataset/cf79440a-b612-47e3-9ddd-891ba42e88e3 (`egypt_population_cesnus_2006_v1.3.xlsx`) | HDX "other"; cite CAPMAS | 0.5 MB | official check, covariate, baseline |
| 4 | Egypt subnational administrative boundaries COD-AB (admin1-3; admin3 = shiakha, 5,716 polygons) | https://data.humdata.org/dataset/b90d81ba-7c7a-4283-9899-827480d80a79 | CC BY-IGO | 15.6 MB zip | spatial unit S |
| 5 | CAPMAS 2012 estimate by governorate | https://data.humdata.org/dataset/df55b265-878e-4209-beac-1743cdf5445c | CC BY-IGO | 1.7 kB | context only (not used) |
| 6 | OSM Egypt extract (Geofabrik 2026-11-29): POIs, roads, rail, water, landuse | `/Users/khalid/projects/cairo-lastmile-micromobility/data/raw/egypt-latest.osm.pbf` (https://download.geofabrik.de/africa/egypt-latest.osm.pbf, 179 MB) | ODbL | 21,689 POIs in 13 categories; 438,706 lines kept; 23,935 landuse polygons | anchors, features, barriers |
| 7 | GlobalBuildingAtlas footprints, two tiles | `/Users/khalid/projects/_shared_data/processed/gba_cairo_layer*_utm36n.parquet` | see GBA licence (CC BY-NC 4.0 for the open product) | 3,195,053 buildings, 503 km2 footprint | building count/area (heights unused) |
| 8 | WorldPop Egypt constrained 100 m 2020 | `/Users/khalid/projects/cairo-lastmile-micromobility/data/raw/worldpop/egy_ppp_2020_constrained.tif` (https://data.worldpop.org/GIS/Population/Global_2000_2020_Constrained/2020/BSGM/EGY/egy_ppp_2020_constrained.tif) | CC BY 4.0 | 23.5 M people in the study box, 21.5 M inside units | baseline and feature |
| 9 | Trips per person per day 0.95-1.16 (JICA CREATS) | secondary summary in `/Users/khalid/projects/cairo-microbus-feeder/docs/research/lit_cairo_od_trips.md` (https://openjicareport.jica.go.jp/pdf/12364055.pdf) | n/a | n/a | mobility rate assumption |

Not found: shiakha-level census more recent than 2006 (HDX COD-PS has no Egypt admin3 table; checked 2026-11-30). A CAPMAS 2017 shiakha table would be the best extra supervision.
All raw files live under `data/raw/` (git-ignored); processed intermediates under `data/processed/` (git-ignored); outputs for other modules in `/Users/khalid/projects/_shared_data/population/`.
User-Agent for HDX downloads: a descriptive student-research string (no personal data).
