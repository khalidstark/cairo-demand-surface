"""Population (and jobs) model on functional spatial units, spatial-block CV vs baselines, cross-conformal intervals."""
import geopandas as gpd, pandas as pd, numpy as np, scipy.sparse as sp, json, sys, time
from common import *
from popmodel import *
TARGET = sys.argv[1] if len(sys.argv) > 1 else 'pop'
t0 = time.time()
def log(*a): print(f'[{time.time()-t0:4.0f}s]', *a); sys.stdout.flush()
F = pd.read_parquet(PROC/'unit_features.parquet'); P = pd.read_parquet(PROC/'pieces.parquet'); H = load_hexes().reset_index(drop=True)
uidx = pd.Series(np.arange(len(F)), index=F.unit_id); hidx = pd.Series(np.arange(len(H)), index=H.hex_id)
Pr = P[P.hex_id != 'none'].copy()
Pr['f'] = np.where(P.groupby('unit_id').n_b.transform('sum').reindex(Pr.index) > 0, Pr.n_b / P.groupby('unit_id').n_b.transform('sum').reindex(Pr.index).replace(0, np.nan),
                   Pr.area_m2 / P.groupby('unit_id').area_m2.transform('sum').reindex(Pr.index))
# a unit's allocation fraction into each hexagon (rows sum <=1 over hexes; remainder is outside hexagon coverage)
M = sp.csr_matrix((Pr.f.values, (hidx[Pr.hex_id].values, uidx[Pr.unit_id].values)), shape=(len(H), len(F)))
y = H['pop'].values.astype(float) if TARGET == 'pop' else H['jobs'].values.astype(float)
cen = np.c_[H.geometry.centroid.x, H.geometry.centroid.y]
log('M', M.shape, 'hex mass covered by units (frac of unit mass inside hexes)', float(M.sum()/len(F)))

# census 2006 (CAPMAS) shiakha counts -> dasymetric covariate / baseline
c = pd.read_excel(RAW/'census2006.xlsx', sheet_name='Sub-District').dropna(subset=['Sub-District Code'])
c['code'] = 'EG' + c['Sub-District Code'].astype(int).astype(str).str.zfill(6); c06 = c.groupby('code')['Total Male and Female'].sum(min_count=1)
F['pop06_shiakha'] = F.shiakha_code.map(c06)
nb_sh = F.groupby('shiakha_code').n_buildings.transform('sum'); ar_sh = F.groupby('shiakha_code').area_m2.transform('sum')
F['c06_bldg'] = F.pop06_shiakha * F.n_buildings / nb_sh.replace(0, np.nan)
F['c06_areal'] = F.pop06_shiakha * F.area_m2 / ar_sh

# ---------- features
logc = ['n_buildings','bld_area_m2','area_m2','n_poi','poi_education','poi_health','poi_food','poi_finance','poi_worship','poi_retail_major','poi_retail','poi_office','poi_government','poi_transit','poi_leisure','poi_tourism','poi_auto',
        'road_len_major','road_len_tertiary','road_len_residential','road_len_service','road_len_foot','road_len_track','road_len_total','n_intersections']
shr = ['road_entropy','road_major_ratio','lu_res','lu_ind','lu_farm','lu_water','compactness','dist_centre_km']
ctx = ['nb_log_n_buildings','nb_log_bld_area_m2','nb_log_n_poi','nb_log_road_len_total','n_neighbors']
def build(extra_wp=False, extra_c06=False):
    cols = {}
    for k in logc: cols[k] = np.log1p(F[k].values)
    for k in shr + ctx: cols[k] = F[k].values
    cols['dens_b'] = np.log1p(F.n_buildings.values / (F.area_m2.values/1e4))
    cols['log_mean_fp'] = np.log1p(F.bld_area_m2.values / np.maximum(F.n_buildings.values, 1))
    if extra_wp: cols['wp_pop'] = np.log1p(F.wp_pop.values); cols['nb_log_wp_pop'] = F.nb_log_wp_pop.values
    if extra_c06: cols['c06_bldg'] = np.log1p(F.c06_bldg.fillna(0).values); cols['c06_na'] = F.c06_bldg.isna().astype(float).values
    X = pd.DataFrame(cols); return X
XA, XB = build(False, False), build(True, True)
if TARGET == 'jobs': XB = build(True, False)
def Zof(X):
    Z = (X - X.mean()) / X.std().replace(0, 1); Z = Z.fillna(0).values; return np.c_[np.ones(len(Z)), Z]
ZA, ZB = Zof(XA), Zof(XB)
p_init = (F.n_buildings.values + 1.0)

def fit_predict(tr_h, model):
    """train on hexagon subset tr_h; returns unit predictions"""
    A = M[tr_h]; mass = np.asarray(M[~np.isin(np.arange(len(H)), tr_h)].sum(0)).ravel()
    keep = mass < 1e-9                   # drop units that touch held-out hexagons (no leakage through shared units)
    A = A[:, :].multiply(keep[None, :]).tocsr(); yt = y[tr_h]
    if model == 'glmA': return GLM(lam=3.0).fit(ZA, A, yt).predict(ZA)
    if model == 'glmB': return GLM(lam=3.0).fit(ZB, A, yt).predict(ZB)
    if model == 'gbmA': return GBMDasy().fit(XA.values, A, yt, p_init).predict(XA.values)
    if model == 'gbmB': return GBMDasy().fit(XB.values, A, yt, p_init).predict(XB.values)
    raise ValueError(model)
MODELS = ['glmA','gbmA','glmB','gbmB']

def hexpred(pu): return M @ pu
def run_cv(folds, label):
    oof = {m: np.full(len(H), np.nan) for m in MODELS}
    for k in np.unique(folds):
        tr = np.where(folds != k)[0]; te = np.where(folds == k)[0]
        for m in MODELS:
            oof[m][te] = hexpred(fit_predict(tr, m))[te]
        log(label, 'fold', k, 'done')
    oof['ensA'] = (oof['glmA'] + oof['gbmA'])/2; oof['ensB'] = (oof['glmB'] + oof['gbmB'])/2; oof['ensAB'] = (oof['glmA']+oof['gbmA']+oof['glmB']+oof['gbmB'])/4
    return oof

# ---------- baselines (global scalar fitted on training hexes within each fold)
wp_h = P[P.hex_id != 'none'].groupby('hex_id').wp.sum().reindex(H.hex_id).fillna(0).values
nb_h = Pr.groupby('hex_id').n_b.sum().reindex(H.hex_id).fillna(0).values
ba_h = Pr.groupby('hex_id').bld_area.sum().reindex(H.hex_id).fillna(0).values
c06b_h = hexpred(F.c06_bldg.fillna(0).values); c06a_h = hexpred(F.c06_areal.fillna(0).values)
BASE = {'WorldPop 100 m (aggregated, 2020)': wp_h, 'Building count': nb_h, 'Building footprint area': ba_h,
        'Census 2006 shiakha, areal weighting': c06a_h, 'Census 2006 shiakha, building-weighted': c06b_h}
if TARGET == 'jobs': BASE = {'Building count': nb_h, 'Building footprint area': ba_h, 'POI count (OSM)': hexpred(F.n_poi.values.astype(float)), 'WorldPop 100 m (aggregated, 2020)': wp_h}
def base_oof(folds, x):
    out = np.full(len(H), np.nan)
    for k in np.unique(folds):
        tr = folds != k; s = y[tr].sum() / max(x[tr].sum(), 1e-9); out[folds == k] = x[folds == k] * s
    return out

res = {}
folds_sp = block_folds(cen, 5, 5000, 0)
rng = np.random.default_rng(1); folds_rnd = rng.integers(0, 5, len(H))
oof_sp = run_cv(folds_sp, 'spatial'); oof_rnd = run_cv(folds_rnd, 'random')
res['spatial_cv'] = {k: metrics(y, v) for k, v in oof_sp.items()}
res['random_cv'] = {k: metrics(y, v) for k, v in oof_rnd.items()}
res['baselines_spatial_cv'] = {k: metrics(y, base_oof(folds_sp, v)) for k, v in BASE.items()}
res['baselines_random_cv'] = {k: metrics(y, base_oof(folds_rnd, v)) for k, v in BASE.items()}
# multiple spatial seeds / block sizes for stability of best model
best_candidates = ['ensA','ensB','ensAB']
def short(r, key): return {k: round(v, 3) for k, v in r[key]['all'].items()}
for k in ['glmA','gbmA','glmB','gbmB','ensA','ensB','ensAB']: log('spatial', k, short(res['spatial_cv'], k))
for k in BASE: log('baseline', k, short(res['baselines_spatial_cv'], k))
best = min(best_candidates + ['glmA','gbmA'], key=lambda k: res['spatial_cv'][k]['all']['WAPE']); log('best (by spatial-CV WAPE):', best)
res['best_model'] = best
# stability: 3 more fold seeds, block 3 km and 8 km, for chosen model
stab = {}
for seed, blk in [(1, 5000), (3, 3000)]:
    fo = block_folds(cen, 5, blk, seed); o = run_cv(fo, f'stab{seed}')
    stab[f'seed{seed}_block{blk}'] = {k: round(metrics(y, o[k])['all']['WAPE'], 3) for k in ['glmA','gbmA','ensA','ensB','ensAB']}
    stab[f'seed{seed}_block{blk}']['WorldPop'] = round(metrics(y, base_oof(fo, wp_h))['all']['WAPE'], 3)
res['stability_WAPE'] = stab; log(stab)

# ---------- cross-conformal / split-conformal with spatial-block calibration
K = 200.0 if TARGET == 'pop' else 100.0
def conf_q(scores, level):
    n = len(scores); r = min(int(np.ceil((n + 1) * level)), n); return np.sort(scores)[r - 1]
def comb(oof, name):
    return {'ensA': oof['ensA'], 'ensB': oof['ensB'], 'ensAB': oof['ensAB']}.get(name, oof.get(name))
yhat_cv = comb(oof_sp, best)
bins = np.array([0, 0.33, 0.66, 1.0])
def sizebin(p, edges): return np.digitize(p, edges)
cov_rows = []
for alpha in (0.1, 0.2):
    cov, wid, covb = [], [], {}
    for k in range(5):
        te = np.where(folds_sp == k)[0]; ca = np.where(folds_sp == (k + 1) % 5)[0]
        # models trained on remaining three folds only -> nested spatial blocks; use the stored OOF predictions as proxy of calibration predictions (each OOF prediction was made without its own fold)
        edges = np.quantile(yhat_cv[folds_sp != k], [1/3, 2/3])
        lo = np.zeros(len(te)); hi = np.zeros(len(te))
        for b in range(3):
            cb = ca[sizebin(yhat_cv[ca], edges) == b]; tb = sizebin(yhat_cv[te], edges) == b
            s = np.abs(np.log(y[cb] + K) - np.log(yhat_cv[cb] + K)); q = conf_q(s, 1 - alpha)
            lo[tb] = np.maximum((yhat_cv[te][tb] + K) * np.exp(-q) - K, 0); hi[tb] = (yhat_cv[te][tb] + K) * np.exp(q) - K
        inside = (y[te] >= lo) & (y[te] <= hi); cov.append(inside.mean()); wid.append(np.median((hi - lo) / np.maximum(yhat_cv[te], 1)))
        for b in range(3):
            tb = sizebin(yhat_cv[te], edges) == b; covb.setdefault(b, []).append(inside[tb].mean())
    cov_rows.append(dict(alpha=alpha, nominal=1 - alpha, coverage_heldout_blocks=float(np.mean(cov)), coverage_per_fold=[round(c, 3) for c in cov], median_rel_width=float(np.mean(wid)), coverage_by_size_tercile=[float(np.mean(v)) for v in covb.values()]))
    log('conformal', cov_rows[-1])
res['conformal_split_spatial_blocks'] = cov_rows
# final conformal quantiles from all OOF residuals (cross-conformal), Mondrian by predicted-size tercile
edges = np.quantile(yhat_cv, [1/3, 2/3]); qfin = {}
for alpha in (0.1, 0.2):
    qfin[alpha] = [float(conf_q(np.abs(np.log(y[sizebin(yhat_cv, edges) == b] + K) - np.log(yhat_cv[sizebin(yhat_cv, edges) == b] + K)), 1 - alpha)) for b in range(3)]
res['final_q'] = {str(a): v for a, v in qfin.items()}; res['size_edges'] = edges.tolist(); res['K'] = K

# ---------- final fit on all hexagons
allh = np.arange(len(H))
units = {m: fit_predict(allh, m) for m in MODELS}
ens = {'ensA': (units['glmA'] + units['gbmA'])/2, 'ensB': (units['glmB'] + units['gbmB'])/2, 'ensAB': sum(units.values())/4}
pm = ens.get(best, units.get(best))
# spread among allocators as allocation-uncertainty signal
stack = np.vstack([units[m] for m in MODELS]); spread = np.log1p(stack).std(axis=0)
out = F[['unit_id']].copy(); out['model_est'] = pm; out['alloc_spread'] = spread
for m in MODELS: out['m_' + m] = units[m]
out['hex_mass_inside'] = np.asarray(M.sum(0)).ravel()
out.to_parquet(PROC / f'model_{TARGET}.parquet')
# train-fit diagnostics
res['train_fit_hex_R2'] = float(1 - ((M @ pm - y)**2).sum() / ((y - y.mean())**2).sum())
res['totals'] = {'target_total_hexagons': float(y.sum()), 'model_total_all_units': float(pm.sum()), 'model_total_inside_hex_footprint': float((M @ pm).sum())}
# save OOF for plots / viewer / downstream
H2 = H[['hex_id']].copy(); H2['y'] = y; H2['oof_best'] = yhat_cv; H2['wp'] = wp_h; H2['fold'] = folds_sp; H2['oof_glmA'] = oof_sp['glmA']; H2['oof_gbmA'] = oof_sp['gbmA']
H2.to_parquet(PROC / f'oof_{TARGET}.parquet')
json.dump(res, open(OUT / f'metrics_{TARGET}.json', 'w'), indent=1, default=float)
log('done', res['totals'])
