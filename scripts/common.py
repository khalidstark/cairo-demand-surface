from pathlib import Path
import geopandas as gpd, numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
RAW, PROC, OUT = ROOT/'data/raw', ROOT/'data/processed', ROOT/'outputs'
# External inputs live in sibling folders of this repo. Defaults are relative to the repo's parent folder;
# override any of them with an environment variable (see README, "How to run").
import os
PROJECTS = ROOT.parent
def _p(env, default): return Path(os.environ[env]).expanduser() if os.environ.get(env) else default
SHARED = _p('CAIRO_SHARED_DATA', PROJECTS/'_shared_data')
CRS = 32636
BBOX = (30.8, 29.7, 31.9, 30.4)
TFC = _p('CAIRO_TFC_DIR', PROJECTS/'cairo-microbus-feeder/data/raw/tfc')
WP_TIF = str(_p('CAIRO_WORLDPOP_TIF', PROJECTS/'cairo-lastmile-micromobility/data/raw/worldpop/egy_ppp_2020_constrained.tif'))
OSM_PBF = str(_p('CAIRO_OSM_PBF', PROJECTS/'cairo-lastmile-micromobility/data/raw/egypt-latest.osm.pbf'))
def load_hexes():
    import json
    d = json.load(open(TFC/'cairo_population__employment_access___hexagons.json'))
    g = gpd.GeoDataFrame.from_features(d['features'], crs=4326).to_crs(CRS)
    return g[['id','pop_18','pop_male','pop_female','jobs_count','jobs_count_access_60mins','geometry']].rename(columns={'id':'hex_id','pop_18':'pop','jobs_count':'jobs'})
