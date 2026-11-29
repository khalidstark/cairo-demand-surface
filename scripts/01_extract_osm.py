"""Extract POIs, roads, railways, water and landuse for Greater Cairo from the Geofabrik Egypt PBF
(shared copy, read-only). Output GeoParquet in EPSG:4326 under data/processed/osm_*.parquet."""
import pyogrio, geopandas as gpd, pandas as pd, numpy as np, re, sys, time
from pathlib import Path
PBF = '/Users/khalid/projects/cairo-lastmile-micromobility/data/raw/egypt-latest.osm.pbf'
BBOX = (30.8, 29.7, 31.9, 30.4)
OUT = Path(__file__).resolve().parents[1] / 'data/processed'
t0 = time.time()

def tags(s):
    if s is None or s != s: return {}
    return dict(re.findall(r'"([^"]+)"=>"((?:[^"\\]|\\.)*)"', s))

def cat_of(t):
    a, s, o, l, tr, to = (t.get(k) for k in ('amenity','shop','office','leisure','public_transport','tourism'))
    if a in ('school','kindergarten','college','university','language_school','driving_school','training'): return 'education'
    if a in ('hospital','clinic','doctors','pharmacy','dentist'): return 'health'
    if a in ('restaurant','cafe','fast_food','food_court','bar','ice_cream'): return 'food'
    if a in ('bank','atm','bureau_de_change'): return 'finance'
    if a in ('place_of_worship',): return 'worship'
    if a in ('marketplace',) or s in ('mall','supermarket','department_store','market'): return 'retail_major'
    if s: return 'retail'
    if o: return 'office'
    if a in ('townhall','police','courthouse','public_building','post_office','fire_station','government'): return 'government'
    if a in ('bus_station','taxi','ferry_terminal') or tr in ('station','stop_position','platform') or t.get('railway') in ('station','halt','subway_entrance'): return 'transit'
    if l in ('park','playground','sports_centre','stadium','fitness_centre','pitch','garden') or a in ('cinema','theatre','community_centre','arts_centre','library'): return 'leisure'
    if to in ('hotel','hostel','guest_house','museum','attraction','apartment'): return 'tourism'
    if a in ('fuel','car_wash','car_rental','parking'): return 'auto'
    return None

def poi_frame(df, kind):
    df = df.copy()
    T = df['other_tags'].map(tags)
    for c in ('amenity','shop','office','leisure','tourism'):
        if c in df.columns:
            T = [dict(t, **({c: v} if (isinstance(v:=df[c].iloc[i], str)) else {})) for i, t in enumerate(T)]
    df['cat'] = [cat_of(t) for t in T]
    df['name'] = df['name']
    df = df[df['cat'].notna()]
    df['src'] = kind
    return df[['osm_id','name','cat','src','geometry']]

# ---- points
pts = pyogrio.read_dataframe(PBF, layer='points', bbox=BBOX, read_geometry=True)
print('points', len(pts), time.time()-t0); sys.stdout.flush()
P1 = poi_frame(pts, 'node')
# ---- polygons (buildings with amenity etc., landuse)
mp = pyogrio.read_dataframe(PBF, layer='multipolygons', bbox=BBOX)
print('multipolygons', len(mp), time.time()-t0); sys.stdout.flush()
P2 = poi_frame(mp, 'poly'); P2['geometry'] = P2.geometry.representative_point()
P = pd.concat([P1, P2], ignore_index=True)
gpd.GeoDataFrame(P, geometry='geometry', crs=4326).to_parquet(OUT/'osm_pois.parquet')
print('POIs by cat', P.cat.value_counts().to_dict())
# landuse polygons
mp['T'] = mp['other_tags'].map(tags)
lu = mp[['landuse','natural','leisure','geometry']].copy()
lu['waterish'] = mp['natural'].eq('water') | mp['T'].map(lambda t: t.get('water') is not None)
lu = lu[lu.landuse.notna() | lu.natural.notna() | lu.leisure.notna()]
lu.to_parquet(OUT/'osm_landuse.parquet')
print('landuse', len(lu), lu.landuse.value_counts().head(8).to_dict())
# ---- lines
ln = pyogrio.read_dataframe(PBF, layer='lines', bbox=BBOX)
print('lines', len(ln), time.time()-t0); sys.stdout.flush()
ln['T'] = ln['other_tags'].map(tags)
ln['railway'] = ln['T'].map(lambda t: t.get('railway'))
ln['waterway_t'] = ln['waterway']
roads = ln[ln.highway.notna() | ln.railway.notna() | ln.waterway.notna()][['highway','railway','waterway','geometry']]
roads.to_parquet(OUT/'osm_lines.parquet')
print('lines kept', len(roads), roads.highway.value_counts().head(12).to_dict(), 'done', time.time()-t0)
