"""Unit features + unit x hexagon overlap pieces (used for weak supervision at TfC hexagon level)."""
import geopandas as gpd, pandas as pd, numpy as np, shapely, time, sys, rasterio
from rasterio.windows import from_bounds
from shapely import STRtree
from common import *
t0 = time.time()
def log(*a): print(f'[{time.time()-t0:5.0f}s]', *a); sys.stdout.flush()
U = gpd.read_parquet(PROC/'units_geom.parquet').reset_index(drop=True)
Hx = load_hexes()
bld = gpd.read_parquet(PROC/'building_centroids.parquet')

# ---- pieces = units ∩ hexagons (+ remainder outside any hexagon, hex_id = 'none')
P = gpd.overlay(U[['unit_id','geometry']], Hx[['hex_id','geometry']], how='intersection', keep_geom_type=True)
P = P[P.area > 1].explode(index_parts=False)
rem = gpd.overlay(U[['unit_id','geometry']], gpd.GeoDataFrame(geometry=[Hx.geometry.union_all()], crs=CRS), how='difference', keep_geom_type=True)
rem = rem[rem.area > 1].explode(index_parts=False); rem['hex_id'] = 'none'
P = pd.concat([P, rem], ignore_index=True).reset_index(drop=True)
P['area_m2'] = P.area; log('pieces', len(P))
tree = STRtree(P.geometry.values)
def assign(xy_pts):
    i_pt, i_pc = tree.query(xy_pts, predicate='within'); return i_pt, i_pc
# buildings
bp = shapely.points(bld.geometry.x.values, bld.geometry.y.values)
ip, ic = assign(bp)
P['n_b'] = np.bincount(ic, minlength=len(P)); P['bld_area'] = np.bincount(ic, weights=bld.area_m2.values[ip], minlength=len(P))
log('buildings assigned', len(ip))
# WorldPop: 3x3 subpoints per 100 m pixel (pixel mass split evenly)
from pyproj import Transformer
tr = Transformer.from_crs(4326, CRS, always_xy=True)
with rasterio.open(WP_TIF) as r:
    win = from_bounds(BBOX[0], BBOX[1], BBOX[2], BBOX[3], r.transform); a = r.read(1, window=win, masked=True).filled(0).astype('float64')
    wt = r.window_transform(win); res = r.res
a[a < 0] = 0
rows, cols = np.nonzero(a > 0); vals = a[rows, cols]
print('WorldPop total in bbox', vals.sum())
off = (np.arange(3) + 0.5) / 3
lon = np.concatenate([wt.c + (cols + ox) * wt.a for ox in off for oy in off]); lat = np.concatenate([wt.f + (rows + oy) * wt.e for ox in off for oy in off])
X, Y = tr.transform(lon, lat); w = np.tile(vals / 9, 9)
ip, ic = assign(shapely.points(X, Y))
P['wp'] = np.bincount(ic, weights=w[ip], minlength=len(P))
log('WorldPop assigned, kept fraction', P.wp.sum() / vals.sum())
P.drop(columns='geometry').to_parquet(PROC/'pieces.parquet')

# ---- unit-level aggregate
F = P.groupby('unit_id').agg(n_buildings=('n_b','sum'), bld_area_m2=('bld_area','sum'), wp_pop=('wp','sum')).reindex(U.unit_id).fillna(0)
F = F.reset_index()
F = U.drop(columns='geometry').merge(F, on='unit_id')
F['bld_footprint_med'] = np.nan
# POIs
POI = gpd.read_parquet(PROC/'osm_pois.parquet').to_crs(CRS)
j = gpd.sjoin(POI[['cat','geometry']], U[['unit_id','geometry']], predicate='within')
cn = j.groupby(['unit_id','cat']).size().unstack(fill_value=0).reindex(U.unit_id, fill_value=0)
cn.columns = ['poi_'+c for c in cn.columns]; F = F.merge(cn.reset_index(), on='unit_id')
for c in ['education','health','food','finance','worship','retail_major','retail','office','government','transit','leisure','tourism','auto']:
    F['poi_'+c] = F['poi_'+c] if 'poi_'+c in F else 0
F['n_poi'] = F[[c for c in F.columns if c.startswith('poi_')]].sum(axis=1)
log('POIs joined', len(j))
# roads: clipped length by class
L = gpd.read_parquet(PROC/'osm_lines.parquet').to_crs(CRS)
L = L[L.highway.notna()].copy()
cls = {'motorway':'major','trunk':'major','primary':'major','secondary':'major','motorway_link':'major','trunk_link':'major','primary_link':'major','secondary_link':'major',
       'tertiary':'tertiary','tertiary_link':'tertiary','residential':'residential','unclassified':'residential','living_street':'residential','service':'service',
       'footway':'foot','path':'foot','pedestrian':'foot','steps':'foot','track':'track'}
L['rc'] = L.highway.map(cls); L = L[L.rc.notna()][['rc','geometry']]
ov = gpd.overlay(L, U[['unit_id','geometry']], how='intersection', keep_geom_type=True)
ov['len'] = ov.length
rl = ov.pivot_table(index='unit_id', columns='rc', values='len', aggfunc='sum', fill_value=0).reindex(U.unit_id, fill_value=0)
rl.columns = ['road_len_'+c for c in rl.columns]; F = F.merge(rl.reset_index(), on='unit_id')
for c in ['major','tertiary','residential','service','foot','track']: F['road_len_'+c] = F['road_len_'+c] if 'road_len_'+c in F else 0.0
tot = F[[c for c in F.columns if c.startswith('road_len_')]].sum(axis=1)
F['road_len_total'] = tot
p = F[[c for c in F.columns if c.startswith('road_len_') and c != 'road_len_total']].div(tot.replace(0, np.nan), axis=0)
F['road_entropy'] = -(p * np.log(p.replace(0, np.nan))).sum(axis=1).fillna(0)
F['road_major_ratio'] = p['road_len_major'].fillna(0)
# intersection density proxy: road segment endpoints shared by >=3 segments in the whole network (residential+)
ends = pd.concat([pd.Series(shapely.get_point(L.geometry.values, 0)), pd.Series(shapely.get_point(L.geometry.values, -1))])
xy = pd.DataFrame({'x': shapely.get_x(ends.values).round(0), 'y': shapely.get_y(ends.values).round(0)})
deg = xy.groupby(['x','y']).size(); nodes = deg[deg >= 3].reset_index()
npts = gpd.GeoDataFrame(geometry=shapely.points(nodes.x.values, nodes.y.values), crs=CRS)
jn = gpd.sjoin(npts, U[['unit_id','geometry']], predicate='within').groupby('unit_id').size()
F['n_intersections'] = jn.reindex(F.unit_id).fillna(0).values
log('roads joined', len(ov))
# landuse shares
LU = gpd.read_parquet(PROC/'osm_landuse.parquet').to_crs(CRS)
LU['k'] = np.select([LU.landuse.isin(['residential']), LU.landuse.isin(['industrial','commercial','retail']), LU.landuse.isin(['farmland','orchard','grass','meadow','farmyard']), LU.waterish], ['res','ind','farm','water'], default=None)
LU = LU[LU.k.notna()][['k','geometry']]; LU['geometry'] = LU.geometry.make_valid(); LU = LU[LU.geom_type.isin(['Polygon','MultiPolygon'])]
ol = gpd.overlay(LU, U[['unit_id','geometry']], how='intersection', keep_geom_type=True); ol['a'] = ol.area
la = ol.pivot_table(index='unit_id', columns='k', values='a', aggfunc='sum', fill_value=0).reindex(U.unit_id, fill_value=0)
la.columns = ['lu_'+c for c in la.columns]; F = F.merge(la.reset_index(), on='unit_id')
for c in ['res','ind','farm','water']:
    F['lu_'+c] = F['lu_'+c] if 'lu_'+c in F else 0.0; F['lu_'+c] = (F['lu_'+c] / F.area_m2).clip(0, 1)
# geometry context
cen = U.geometry.centroid; tahrir = gpd.GeoSeries(shapely.points(*tr.transform(31.2357, 30.0444)), crs=CRS).iloc[0]
F['dist_centre_km'] = cen.distance(tahrir).values / 1000
F['compactness'] = (4*np.pi*U.area/(U.geometry.length**2)).values
F['cx'] = cen.x.values; F['cy'] = cen.y.values
# neighbour context (1-hop mean over queen adjacency) = GNN-lite message passing
t2 = STRtree(U.geometry.values); a, b = t2.query(U.geometry.values, predicate='intersects'); m = a != b; a, b = a[m], b[m]
import scipy.sparse as sp
A = sp.csr_matrix((np.ones(len(a)), (a, b)), shape=(len(U), len(U))); A.data[:] = 1
deg = np.asarray(A.sum(1)).ravel(); An = sp.diags(1/np.maximum(deg, 1)) @ A
for c in ['n_buildings','bld_area_m2','n_poi','road_len_total','wp_pop']:
    F['nb_log_'+c] = An @ np.log1p(F[c].values)
F['n_neighbors'] = deg
F.to_parquet(PROC/'unit_features.parquet')
sp.save_npz(PROC/'adjacency.npz', A)
log('features', F.shape, 'totals: bldgs', F.n_buildings.sum(), 'WP', F.wp_pop.sum(), 'POI', F.n_poi.sum())
