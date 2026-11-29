"""pop_api: use the Greater Cairo demand surface (functional spatial units + hourly demand).

    import sys; sys.path.insert(0, '/Users/khalid/projects/_shared_data/population')
    import pop_api as pa
    units = pa.load_units()                         # GeoDataFrame, EPSG:32636
    s = pa.aggregate_points(pts_gdf, value_col='n')  # sum a point layer into units (Series indexed by unit_id)
    pa.population_within(polygon_gdf)               # people inside polygon(s): est + 90% interval
    pa.hourly('prod'|'attr'|'demand_index'|'presence', hour=8)   # Series by unit_id
    pa.production_attraction(hour_range=range(7, 10))            # DataFrame prod/attr (relative trip ends) for a gravity model
Everything is read lazily from the folder this file lives in. CRS is always EPSG:32636 (UTM 36N).
"""
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
_D = Path(__file__).resolve().parent
_cache = {}

def load_units(columns=None):
    if 'u' not in _cache:
        _cache['u'] = gpd.read_parquet(_D / 'units.parquet')
    u = _cache['u']
    return u if columns is None else u[list(columns) + ['geometry']]

def load_hourly():
    if 'h' not in _cache:
        _cache['h'] = pd.read_parquet(_D / 'hourly_demand.parquet')
    return _cache['h']

def _to_crs(g):
    return g if g.crs is not None and g.crs.to_epsg() == 32636 else g.to_crs(32636)

def assign_units(points, nearest_within_m=300.0):
    """unit_id for each point (GeoDataFrame, any CRS). -1 if no unit within `nearest_within_m` (units cover the built-up area only)."""
    u = load_units(); p = _to_crs(points)
    j = gpd.sjoin(p[['geometry']], u[['unit_id', 'geometry']], how='left', predicate='within')
    j = j[~j.index.duplicated()]
    out = j['unit_id']
    miss = out.isna()
    if miss.any() and nearest_within_m:
        n = gpd.sjoin_nearest(p.loc[miss, ['geometry']], u[['unit_id', 'geometry']], how='left', max_distance=nearest_within_m, distance_col='_d')
        n = n[~n.index.duplicated()]
        out = out.copy(); out.loc[n.index] = n['unit_id']
    return out.fillna(-1).astype('int32')

def aggregate_points(points, value_col=None, how='sum', nearest_within_m=300.0):
    """Aggregate a point GeoDataFrame to units. value_col=None counts points."""
    uid = assign_units(points, nearest_within_m)
    s = (pd.Series(1.0, index=points.index) if value_col is None else points[value_col].astype(float))
    s = s[uid >= 0]; g = s.groupby(uid[uid >= 0].values)
    r = getattr(g, how)()
    return r.reindex(load_units().unit_id).fillna(0.0)

def aggregate_polygons(polys, value_col, weight='area'):
    """Distribute a polygon layer's extensive `value_col` to units by overlap area (conserves totals inside the unit coverage)."""
    u = load_units(); p = _to_crs(polys)[[value_col, 'geometry']].copy(); p['_pa'] = p.area
    ov = gpd.overlay(p, u[['unit_id', 'geometry']], how='intersection', keep_geom_type=True)
    ov['_v'] = ov[value_col] * ov.area / ov['_pa']
    return ov.groupby('unit_id')['_v'].sum().reindex(u.unit_id).fillna(0.0)

def population_within(polys, col='pop_est'):
    """People inside each polygon (area-weighted share of each overlapped unit; assumes uniform density inside a unit).
    Returns DataFrame: pop, lo, hi (90% interval; unit errors combined in quadrature = independence assumed -> optimistic)."""
    u = load_units(); p = _to_crs(polys).reset_index(drop=True)[['geometry']]; p['pid'] = p.index
    ov = gpd.overlay(p, u[['unit_id', 'area_m2', 'pop_est', 'pop_lo', 'pop_hi', 'geometry']], how='intersection', keep_geom_type=True)
    f = ov.area / ov['area_m2']
    ov['pop'] = ov['pop_est'] * f
    ov['dlo'] = (ov['pop_est'] - ov['pop_lo']) * f; ov['dhi'] = (ov['pop_hi'] - ov['pop_est']) * f
    g = ov.groupby('pid')
    out = pd.DataFrame({'pop': g['pop'].sum(), 'lo': g['pop'].sum() - np.sqrt((g['dlo'].apply(lambda x: (x**2).sum()))),
                        'hi': g['pop'].sum() + np.sqrt((g['dhi'].apply(lambda x: (x**2).sum())))}).reindex(p.pid).fillna(0.0)
    out['lo'] = out['lo'].clip(lower=0)
    return out

def hourly(col='demand_index', hour=None, hours=None, agg='mean'):
    """Series indexed by unit_id (single hour), or if `hours` is a list/range the mean (or sum) over those hours."""
    h = load_hourly()
    if hour is not None: hours = [hour]
    h = h[h.hour.isin(list(hours))] if hours is not None else h
    return getattr(h.groupby('unit_id')[col], agg)()

def production_attraction(hour_range=range(24)):
    """Relative trip-end intensity by unit for the given hours: columns prod, attr (units: persons per hour, summed over the hours; scale
    follows a mobility rate of 1.05 trips/person/day applied to pop_est, see METHOD.md). Use as P_i and A_j in a gravity model."""
    h = load_hourly(); h = h[h.hour.isin(list(hour_range))]
    return h.groupby('unit_id')[['prod', 'attr']].sum()

PERIODS = {'night': [0, 1, 2, 3, 4, 5, 21, 22, 23], 'am_peak': [6, 7, 8, 9], 'midday': [10, 11, 12, 13, 14], 'pm_peak': [15, 16, 17, 18], 'evening': [19, 20]}
