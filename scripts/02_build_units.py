"""Functional spatial units (FSU), after VTG-Pop (RES_113): U = S_k ∩ T_h ∩ D.
 S = CAPMAS shiakha polygons (COD-AB admin3, 750 in bbox); T = Voronoi of functional-anchor POIs;
 D = faces of the major-road/rail/waterway network. Then a constrained merge (units below a minimum size are
 merged into the neighbour sharing the longest border *inside the same shiakha*) so every unit stays census-compatible."""
import geopandas as gpd, pandas as pd, numpy as np, shapely, time, sys
from shapely.geometry import box, Polygon
from shapely.ops import unary_union, polygonize, voronoi_diagram
from shapely import STRtree
import pyarrow.parquet as pq
from scipy import ndimage
import rasterio.features
from rasterio.transform import from_origin
from common import *
t0 = time.time()
def log(*a): print(f'[{time.time()-t0:5.0f}s]', *a); sys.stdout.flush()

# ---------- built-up mask from building footprints (200 m cells, closing, buffer)
b = []
for f in sorted(SHARED.glob('processed/gba_cairo_layer*_utm36n.parquet')):
    g = gpd.read_parquet(f, columns=['area_m2','geometry']); g['geometry'] = g.geometry.centroid; b.append(g)
bld = pd.concat(b, ignore_index=True); log('buildings', len(bld))
bld = gpd.GeoDataFrame(bld, crs=CRS)
bld.to_parquet(PROC/'building_centroids.parquet')
x0, y0, x1, y1 = bld.total_bounds; cs = 200
x0, y0 = np.floor(x0/cs)*cs, np.floor(y0/cs)*cs
W, H = int((x1-x0)//cs)+2, int((y1-y0)//cs)+2
cnt, _, _ = np.histogram2d(bld.geometry.x, bld.geometry.y, bins=[W, H], range=[[x0, x0+W*cs], [y0, y0+H*cs]])
m = (cnt.T >= 3)  # rows=y asc
m = ndimage.binary_closing(m, iterations=2); m = ndimage.binary_dilation(m, iterations=1)
m = ndimage.binary_fill_holes(m)
m = m[::-1]  # raster rows top-down
shapes = rasterio.features.shapes(m.astype('uint8'), mask=m, transform=from_origin(x0, y0+H*cs, cs, cs))
mask = unary_union([shapely.geometry.shape(s) for s, v in shapes if v == 1]).buffer(0)
log('mask area km2', mask.area/1e6)

# ---------- shiakha (S)
ab = gpd.read_file(RAW/'ab/egy_admin3.shp').to_crs(CRS)
ab = ab[ab.intersects(box(*gpd.GeoSeries([box(*BBOX)], crs=4326).to_crs(CRS).total_bounds))]
ab = ab[['adm3_pcode','adm3_name1','adm2_name','adm2_name1','adm1_name','geometry']].reset_index(drop=True)
ab['geometry'] = ab.geometry.make_valid()
# fallback: parts of the built-up mask not covered by any shiakha (new cities) use the qism/markaz (admin2) polygon
a2 = gpd.read_file(RAW/'ab/egy_admin2.shp').to_crs(CRS)
a2 = a2[a2.intersects(mask)][['adm2_pcode','adm2_name','adm2_name1','adm1_name','geometry']].copy()
a2['geometry'] = a2.geometry.make_valid()
rest = a2.copy(); rest['geometry'] = rest.geometry.difference(ab.geometry.union_all())
rest = rest[~rest.geometry.is_empty]
rest['adm3_pcode'] = rest['adm2_pcode'] + '_Q'; rest['adm3_name1'] = rest['adm2_name1']
ab = pd.concat([ab, rest[['adm3_pcode','adm3_name1','adm2_name','adm2_name1','adm1_name','geometry']]], ignore_index=True)
S = gpd.overlay(ab, gpd.GeoDataFrame(geometry=[mask], crs=CRS), how='intersection', keep_geom_type=True)
S = S.explode(index_parts=False).reset_index(drop=True)
log('shiakha pieces within built-up mask', len(S))

# ---------- road/rail/water barriers (D)
L = gpd.read_parquet(PROC/'osm_lines.parquet').to_crs(CRS)
major = {'motorway','trunk','primary','secondary','motorway_link','trunk_link','primary_link','secondary_link','tertiary'}
bar = L[L.highway.isin(major) | L.railway.isin(['rail','subway','light_rail']) | L.waterway.isin(['river','canal'])]
log('barrier lines', len(bar), bar.highway.value_counts().to_dict())
bl = unary_union(bar.geometry.values)
bnd = unary_union([S.geometry.boundary.union_all(), mask.boundary])
faces = list(polygonize(unary_union([bl, bnd])))
F = gpd.GeoDataFrame(geometry=faces, crs=CRS)
F = F[F.representative_point().within(mask)] if False else F
log('road faces', len(F))

# ---------- Voronoi of anchor POIs (T)
P = gpd.read_parquet(PROC/'osm_pois.parquet').to_crs(CRS)
anch = P[P.cat.isin(['education','health'])].drop_duplicates('geometry')
anch = anch[anch.within(mask.buffer(500))]
log('anchor POIs', len(anch), anch.cat.value_counts().to_dict())
vor = voronoi_diagram(shapely.MultiPoint(anch.geometry.values), envelope=mask.buffer(2000))
T = gpd.GeoDataFrame(geometry=list(vor.geoms), crs=CRS)

# ---------- intersect: S∩D by face assignment, then ∩T
F['geometry'] = F.geometry.make_valid()
SD = gpd.overlay(F, S[['adm3_pcode','adm3_name1','adm2_name','adm2_name1','adm1_name','geometry']], how='intersection', keep_geom_type=True)
SD = SD[SD.area > 1].explode(index_parts=False).reset_index(drop=True)
log('S∩D', len(SD), 'area km2', SD.area.sum()/1e6)
U = gpd.overlay(SD, T, how='intersection', keep_geom_type=True)
U = U[U.area > 1].explode(index_parts=False).reset_index(drop=True)
log('S∩D∩T raw fragments', len(U))

# ---------- building counts per fragment (for the merge rule)
def count_in(poly_gdf, pts):
    j = gpd.sjoin(pts[['geometry']], poly_gdf[['geometry']], predicate='within')
    return j.groupby('index_right').size().reindex(poly_gdf.index, fill_value=0).values
U['n_b'] = count_in(U, bld)

# ---------- constrained merge (greedy region merging, same shiakha, longest shared border)
A_MIN, B_MIN = 25_000.0, 40     # a fragment is "small" if area < 2.5 ha OR (fewer than 40 buildings and area < 10 ha)
U['grp'] = U['adm3_pcode']
geoms = list(U.geometry); nb = U.n_b.values.copy(); area = U.area.values.copy(); grp = U.grp.values
parent = np.arange(len(U))
def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]; i = parent[i]
    return i
tree = STRtree(geoms)
li, ri = tree.query(geoms, predicate='intersects')
adj = {}
for a, c in zip(li, ri):
    if a >= c or grp[a] != grp[c]: continue
    inter = geoms[a].boundary.intersection(geoms[c].boundary)
    ln = inter.length if not inter.is_empty else 0
    if ln > 5: adj.setdefault(a, {})[c] = ln; adj.setdefault(c, {})[a] = ln
log('adjacency pairs', sum(len(v) for v in adj.values())//2)
def small(i): return area[i] < A_MIN or (nb[i] < B_MIN and area[i] < 100_000)
order = np.argsort(area)
nb_adj = {i: dict(v) for i, v in adj.items()}
for i in order:
    r = find(i)
    if r != i or not small(r): continue
    nbrs = {}
    for k, ln in nb_adj.get(r, {}).items():
        kr = find(k)
        if kr != r: nbrs[kr] = nbrs.get(kr, 0) + ln
    if not nbrs: continue
    tgt = max(nbrs, key=nbrs.get)
    parent[r] = tgt; area[tgt] += area[r]; nb[tgt] += nb[r]
    d = nb_adj.setdefault(tgt, {})
    for k, ln in nb_adj.get(r, {}).items():
        if find(k) != tgt: d[k] = d.get(k, 0) + ln
U['root'] = [find(i) for i in range(len(U))]
M = U.dissolve(by='root', aggfunc={'adm3_pcode': 'first', 'adm3_name1': 'first', 'adm2_name': 'first', 'adm2_name1': 'first', 'adm1_name': 'first'}).reset_index(drop=True)
M['geometry'] = M.geometry.make_valid().buffer(0)
M = M[~M.geometry.is_empty].explode(index_parts=False).reset_index(drop=True)
M['area_m2'] = M.area
M = M[M.area_m2 > 500].reset_index(drop=True)
M.insert(0, 'unit_id', np.arange(len(M), dtype='int32'))
M = M.rename(columns={'adm3_pcode': 'shiakha_code', 'adm3_name1': 'shiakha_ar', 'adm2_name': 'qism_en', 'adm2_name1': 'qism_ar', 'adm1_name': 'governorate'})
M.to_parquet(PROC/'units_geom.parquet')
log('FINAL units', len(M), 'area km2', M.area_m2.sum()/1e6, 'median area ha', M.area_m2.median()/1e4, 'p10/p90 ha', (M.area_m2.quantile([.1,.9])/1e4).round(1).tolist())
