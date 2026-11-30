"""Export compact GeoJSON + meta for the web viewer (EPSG:4326, simplified)."""
import geopandas as gpd, pandas as pd, numpy as np, json
from common import *
U = gpd.read_parquet(PROC/'units_final.parquet'); Hh = pd.read_parquet(PROC/'hourly_demand.parquet'); D = json.load(open(OUT/'metrics_demand.json'))
n = len(U); order = U.unit_id.values
def arr(col, scale=1.0, dtype=float):
    a = Hh.pivot(index='unit_id', columns='hour', values=col).reindex(order).values * scale; return a
B = D['trip_end_unit_hour_mean']
dem = arr('demand_index') * B; dl = arr('lo') * B; dh = arr('hi') * B; pres = arr('presence')
G = U.copy(); G['geometry'] = G.geometry.simplify(6, preserve_topology=True); G = G.to_crs(4326)
feats = []
for k, (r, g) in enumerate(zip(U.itertuples(), G.geometry)):
    if g.is_empty: continue
    import shapely
    g = shapely.set_precision(g, 1e-5)
    feats.append({'type': 'Feature', 'geometry': shapely.geometry.mapping(g), 'properties': {
        'i': int(r.unit_id), 'p': round(float(r.pop_est)), 'pl': round(float(r.pop_lo)), 'ph': round(float(r.pop_hi)), 'w': round(float(r.wp_pop)), 'j': round(float(r.jobs_est)),
        'a': round(float(r.area_m2) / 1e6, 4), 'nb': int(r.n_buildings), 'np': int(r.n_poi), 's': int(r.pop_source != 'model_extrapolated'), 'g': r.governorate, 'q_': r.qism_en,
        'n': r.shiakha_ar, 'dn': round(float(r.presence_day_night_ratio), 3),
        'd': [round(float(x), 1) for x in dem[k]], 'dl': [round(float(x), 1) for x in dl[k]], 'dh': [round(float(x), 1) for x in dh[k]], 'q': [round(float(x)) for x in pres[k]]}})
out = WEB = ROOT/'web/data'; out.mkdir(exist_ok=True)
json.dump({'type': 'FeatureCollection', 'features': feats}, open(out/'units.geojson', 'w'), separators=(',', ':'))
te = D['citywide_trip_ends_per_hour_M']; sv = D['survey_hour_counts']
json.dump({'city_te': te, 'survey': sv, 'totals': D['totals'], 'inputs': D['inputs'], 'trip_ends_per_day_M': D['trip_ends_per_day_M']}, open(out/'meta.json', 'w'))
import os; print(len(feats), 'features', os.path.getsize(out/'units.geojson')/1e6, 'MB')
