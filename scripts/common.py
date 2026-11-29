from pathlib import Path
import geopandas as gpd, numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[1]
RAW, PROC, OUT = ROOT/'data/raw', ROOT/'data/processed', ROOT/'outputs'
SHARED = Path('/Users/khalid/projects/_shared_data')
CRS = 32636
BBOX = (30.8, 29.7, 31.9, 30.4)
TFC = Path('/Users/khalid/projects/cairo-microbus-feeder/data/raw/tfc')
WP_TIF = '/Users/khalid/projects/cairo-lastmile-micromobility/data/raw/worldpop/egy_ppp_2020_constrained.tif'
def load_hexes():
    import json
    d = json.load(open(TFC/'cairo_population__employment_access___hexagons.json'))
    g = gpd.GeoDataFrame.from_features(d['features'], crs=4326).to_crs(CRS)
    return g[['id','pop_18','pop_male','pop_female','jobs_count','jobs_count_access_60mins','geometry']].rename(columns={'id':'hex_id','pop_18':'pop','jobs_count':'jobs'})
