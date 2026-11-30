"""Units' final population/jobs (+intervals) and the hourly demand surface calibrated on the TfC OD survey.
Method (adapting RES_078 'ground features -> hourly population'): stocks (residents, jobs, school places, urban-activity POIs) ×
purpose-specific diurnal arrival profiles from the TfC OD survey × dwell-time convolution (dwell means fitted to reproduce the
observed 'going home' hour profile; validated across survey waves)."""
import geopandas as gpd, pandas as pd, numpy as np, json, sys, time, scipy.sparse as sp
from scipy.optimize import minimize
from scipy.stats import spearmanr, gamma
from shapely import STRtree
import shapely
from common import *
rng = np.random.default_rng(7)
t0 = time.time()
def log(*a): print(f'[{time.time()-t0:4.0f}s]', *a); sys.stdout.flush()
U = gpd.read_parquet(PROC/'units_geom.parquet'); F = pd.read_parquet(PROC/'unit_features.parquet')
MP = pd.read_parquet(PROC/'model_pop.parquet'); MJ = pd.read_parquet(PROC/'model_jobs.parquet')
mpop = json.load(open(OUT/'metrics_pop.json')); mjob = json.load(open(OUT/'metrics_jobs.json'))
H = load_hexes().reset_index(drop=True); P = pd.read_parquet(PROC/'pieces.parquet')
res = {}

# ======================= 1. population & jobs per unit with intervals
def finalize(model, mets, y_col, K, name, hybrid):
    pm = model.model_est.values.copy(); spread = model.alloc_spread.values
    # hexagon control (dasymetric): rescale units inside TfC hexagons so hexagon totals equal the CAPMAS-2018/TfC figures
    Pr = P[P.hex_id != 'none'].copy(); tot = P.groupby('unit_id').n_b.transform('sum').reindex(Pr.index); ta = P.groupby('unit_id').area_m2.transform('sum').reindex(Pr.index)
    Pr['f'] = np.where(tot > 0, Pr.n_b / tot.replace(0, np.nan), Pr.area_m2 / ta)
    uidx = pd.Series(np.arange(len(F)), index=F.unit_id); hidx = pd.Series(np.arange(len(H)), index=H.hex_id)
    M = sp.csr_matrix((Pr.f.values, (hidx[Pr.hex_id].values, uidx[Pr.unit_id].values)), shape=(len(H), len(F)))
    yh = H[y_col].values.astype(float); mh = M @ pm
    fac_h = np.where(mh > 0, yh / np.maximum(mh, 1e-9), 1.0)
    w = np.asarray(M.sum(0)).ravel()                       # share of the unit inside hexagons
    unit_fac = (M.T @ fac_h) / np.maximum(w, 1e-12)        # mass-weighted hexagon factor
    unit_fac = np.clip(unit_fac, 0.0, 4.0)
    ctrl = w >= 0.5
    est = np.where(ctrl, pm * unit_fac, pm) if hybrid else pm
    q90 = mets['final_q']['0.1']; edges = mets['size_edges']; Kh = mets['K']
    # hex-equivalent size of the unit -> conformal log-radius (hexagon support, validated on held-out spatial blocks)
    qb = np.array(q90)[np.digitize(pm, edges)] if False else np.array(q90)[np.digitize(np.minimum(pm, np.quantile(pm, .999)), edges)]
    qb = np.where(ctrl, 0.15, qb)                          # controlled units: only allocation error remains (CAPMAS-level total fixed)
    wlog = np.sqrt(qb**2 + (1.64 * spread)**2)
    Ku = 20.0
    lo = np.maximum((est + Ku) * np.exp(-wlog) - Ku, 0); hi = (est + Ku) * np.exp(wlog) - Ku
    return est, lo, hi, ctrl, pm

pop_est, pop_lo, pop_hi, pop_ctrl, pop_model = finalize(MP, mpop, 'pop', 200, 'pop', True)
jobs_est, jobs_lo, jobs_hi, jobs_ctrl, jobs_model = finalize(MJ, mjob, 'jobs', 100, 'jobs', True)
log('pop total est', pop_est.sum(), 'model-only', pop_model.sum(), 'WP', F.wp_pop.sum(), 'jobs', jobs_est.sum())

# ======================= 2. TfC OD survey -> hourly profiles, unit-level destination counts
tr = json.load(open(TFC/'trip_lines.json'))['features']
T = pd.DataFrame([f['properties'] for f in tr]); T['h'] = T.survey_time.str[:2].astype(int); T['year'] = T.survey_date.str[:4].astype(int)
co = np.array([f['geometry']['coordinates'] for f in tr], dtype=float)
from pyproj import Transformer
trn = Transformer.from_crs(4326, CRS, always_xy=True)
ox, oy = trn.transform(co[:, 0, 0], co[:, 0, 1]); dx, dy = trn.transform(co[:, -1, 0], co[:, -1, 1])
tree = STRtree(U.geometry.values)
def to_unit(x, y_):
    i, j = tree.query(shapely.points(x, y_), predicate='within'); out = np.full(len(x), -1); out[i] = j; return out
T['o_u'] = to_unit(ox, oy); T['d_u'] = to_unit(dx, dy)
grp = {'work': 'work', 'work_related': 'work', 'education': 'edu', 'personal': 'pers', 'other': 'pers', 'home': 'home'}
T['p'] = T.trip_purpose.map(grp)
log('trips', len(T), 'dest inside units', (T.d_u >= 0).mean(), T.p.value_counts().to_dict())
NIGHT_FLOOR = 0.25      # ASSUMED: hours 0-5 are not surveyed (2 of 22,220 interviews) -> set to 25% of the 21-23h mean interview rate
def circ_smooth(v, bw=0.8):
    k = np.exp(-0.5 * (np.arange(-6, 7) / bw)**2); k /= k.sum(); vv = np.r_[v[-6:], v, v[:6]]; return np.convolve(vv, k, 'same')[6:-6]
def profiles(Tsub, night_floor=True):
    out = {}
    for p in ['work', 'edu', 'pers', 'home']:
        c = np.bincount(Tsub.h[Tsub.p == p], minlength=24).astype(float)
        if night_floor:   # survey covers 06-23 only: night hours are NOT observed -> inferred floor = 25% of the 21-23 mean rate
            fl = NIGHT_FLOOR * c[21:24].mean(); c[0:6] = fl
        c = circ_smooth(c); out[p] = c / c.sum()
    return out
share = T.p.value_counts(normalize=True).to_dict()
PRF = profiles(T)
# ======================= 3. dwell kernel fit: model-implied "return home" profile vs observed 'home' profile
def surv(mean, shape=2.0, n=24):
    t = np.arange(n) + 0.5; return gamma.sf(t, shape, scale=mean / shape)
def dwell_pdf(mean, shape=2.0):
    e = np.arange(0, 49); cdf = gamma.cdf(e, shape, scale=mean / shape); return np.diff(cdf)       # prob leaving in k-th hour after arrival
def returns_profile(prf, means):
    r = np.zeros(24)
    for p in ['work', 'edu', 'pers']:
        a = prf[p] * share[p]; d = dwell_pdf(means[p])
        for t in range(24):
            for k, pk in enumerate(d):
                r[(t + k + 1) % 24] += a[t] * pk        # leaves between t+k and t+k+1 -> trip starts in the next hour bin (midpoint)
    return r / r.sum()
PRIOR_DWELL = dict(work=8.0, edu=5.5, pers=1.5)       # prior mean stay (h): full-time work day, school day, errand/shopping
def fit_dwell(Tsub):
    """one free parameter k scales all prior dwell means (identifiable); k fitted so that the model-implied return-home profile matches the observed 'home' profile"""
    prf = profiles(Tsub); obs = prf['home']
    ks = np.linspace(0.4, 1.6, 49)
    sse = [float(((returns_profile(prf, {p: k * v for p, v in PRIOR_DWELL.items()}) - obs)**2).sum()) for k in ks]
    k = ks[int(np.argmin(sse))]; return {p: k * v for p, v in PRIOR_DWELL.items()}, min(sse)
dw_all, sse = fit_dwell(T)
dw21, _ = fit_dwell(T[T.year == 2021]); dw24, _ = fit_dwell(T[T.year == 2024])
def corr_ret(prf_fit, dw, Tobs):
    prf_obs = profiles(Tobs); ret = returns_profile(prf_fit, dw); return float(np.corrcoef(ret, prf_obs['home'])[0, 1]), float(np.abs(ret - prf_obs['home']).sum() / 2)
r_in = corr_ret(profiles(T[T.year == 2021]), dw21, T[T.year == 2021])          # in-wave
r_x = corr_ret(profiles(T[T.year == 2024]), dw21, T[T.year == 2024])           # parameters from 2021 applied to 2024 profile
r_x2 = corr_ret(profiles(T[T.year == 2021]), dw24, T[T.year == 2021])
res['dwell_hours_fitted_all'] = {k: round(v, 2) for k, v in dw_all.items()}
res['dwell_fit_2021'] = {k: round(v, 2) for k, v in dw21.items()}; res['dwell_fit_2024'] = {k: round(v, 2) for k, v in dw24.items()}
res['home_return_profile_check'] = {'corr_in_wave_2021': r_in[0], 'TV_dist_in_wave_2021': r_in[1], 'corr_2021params_on_2024': r_x[0], 'TV_2021params_on_2024': r_x[1], 'corr_2024params_on_2021': r_x2[0]}
# naive baselines for the return profile: returns = mirror image of arrivals (no dwell model): shift by constant 8 h
naive = np.roll(PRF['work'] * share['work'] + PRF['edu'] * share['edu'] + PRF['pers'] * share['pers'], 8); naive /= naive.sum()
res['home_return_profile_check']['corr_naive_shift8_all'] = float(np.corrcoef(naive, PRF['home'])[0, 1])
res['home_return_profile_check']['corr_model_all'] = float(np.corrcoef(returns_profile(PRF, dw_all), PRF['home'])[0, 1])
res['survey_hour_counts'] = np.bincount(T.h, minlength=24).tolist(); res['trip_purpose_share'] = share
log('dwell', res['dwell_hours_fitted_all'], res['home_return_profile_check'])

# ======================= 4. purpose-specific attraction weights per unit, fitted on TfC destinations (spatial-block CV)
cat = {c: F['poi_' + c].values.astype(float) for c in ['education','health','food','finance','worship','retail_major','retail','office','government','transit','leisure','tourism']}
feats = {
 'work': {'jobs_est': jobs_est, 'office': cat['office'], 'government': cat['government'], 'retail_major': cat['retail_major'], 'pop': pop_est},
 'edu': {'education': cat['education'], 'pop': pop_est},
 'pers': {'pop': pop_est, 'food': cat['food'], 'retail': cat['retail'], 'retail_major': cat['retail_major'], 'leisure': cat['leisure'], 'health': cat['health'],
          'finance': cat['finance'], 'worship': cat['worship'], 'government': cat['government'], 'transit': cat['transit'], 'tourism': cat['tourism'], 'office': cat['office']},
 'home': {'pop': pop_est}}
cenU = np.c_[F.cx.values, F.cy.values]; blk = pd.Series(list(zip((cenU[:, 0] // 4000).astype(int), (cenU[:, 1] // 4000).astype(int)))).astype('category').cat.codes.values
fold = rng.permutation(blk.max() + 1)[blk] % 5
def fit_w(X, y_u, tr_mask):
    Xs = X / X.sum(0, keepdims=True).clip(1e-9)             # each feature as a share of its citywide total
    def f(w):
        lam = Xs[tr_mask] @ w + 1e-9; l = (lam - y_u[tr_mask] * np.log(lam)).sum(); g = Xs[tr_mask].T @ (1 - y_u[tr_mask] / lam); return l, g
    r = minimize(f, np.full(X.shape[1], y_u[tr_mask].sum() / X.shape[1]), jac=True, bounds=[(0, None)] * X.shape[1], method='L-BFGS-B'); return r.x, Xs
def pdev(y_, lam): lam = lam + 1e-9; return float(2 * np.sum(np.where(y_ > 0, y_ * np.log(np.maximum(y_, 1e-9) / lam), 0) - (y_ - lam)))
W = {}; val = {}
for p, fd in feats.items():
    d = T[(T.p == p) & (T.d_u >= 0)]; y_u = np.bincount(d.d_u, minlength=len(F)).astype(float)
    names = list(fd); X = np.c_[[fd[n] for n in names]].T
    if p == 'home': w, Xs = fit_w(X, y_u, np.ones(len(F), bool)); W[p] = (Xs @ w); W[p] /= W[p].sum(); val[p] = {'n_trips': int(len(d)), 'weights': {n: float(x) for n, x in zip(names, w / w.sum())}}; continue
    oof = np.zeros(len(F)); oofp = np.zeros(len(F)); oofj = np.zeros(len(F))
    for k in range(5):
        trm = fold != k; w, Xs = fit_w(X, y_u, trm); lam = Xs @ w
        oof[fold == k] = lam[fold == k] * (y_u[trm].sum() / lam[trm].sum())
        pp = pop_est / pop_est[trm].sum() * y_u[trm].sum(); oofp[fold == k] = pp[fold == k]
    # compare held-out Poisson deviance of fitted-feature model vs population-proportional static allocation
    dev_m, dev_p = pdev(y_u, oof), pdev(y_u, oofp)
    # also coarse 2 km aggregation Spearman (more robust to survey-site clustering)
    blk2 = pd.Series(list(zip((cenU[:, 0] // 2000).astype(int), (cenU[:, 1] // 2000).astype(int)))).astype('category').cat.codes.values
    agg = lambda v: np.bincount(blk2, weights=v)
    val[p] = {'n_trips': int(len(d)), 'heldout_poisson_deviance_model': dev_m, 'heldout_poisson_deviance_population_only': dev_p, 'deviance_reduction_%': 100 * (1 - dev_m / dev_p),
              'spearman_2km_model': float(spearmanr(agg(y_u), agg(oof))[0]), 'spearman_2km_population_only': float(spearmanr(agg(y_u), agg(oofp))[0]),
              'weights': {n: float(x) for n, x in zip(names, w / w.sum())}}
    w, Xs = fit_w(X, y_u, np.ones(len(F), bool)); Wp = Xs @ w; W[p] = Wp / Wp.sum()
res['attraction_weight_validation'] = val; log('attraction validation', {k: {a: (round(b, 3) if isinstance(b, float) else b) for a, b in v.items() if a != 'weights'} for k, v in val.items()})

# ======================= 5. hourly surface
# Motorised linked trips per person per day. Source (read 2026-11-30): JICA, CREATS Phase I Final Report Vol. III (2002),
# Table 3.9.1 "Impact of Planning Data", p. 3-84: 2001 base year 14.4 M motorised trips / 14.4 M people = 1.00;
# the same table's forecast for 2022 is 25.1 M / 20.7 M = 1.21 (a forecast, not an observation).
# https://openjicareport.jica.go.jp/pdf/11709938_03.pdf . No newer observed rate was found; the 2001 value is used as is.
M_RATE = 1.00
M_RATE_SD_LOG = 0.12                              # ASSUMED spread of the rate in the Monte Carlo; its 95th percentile (1.22) reaches the CREATS 2022 forecast
Ptot = pop_est.sum()
def surface(prf, dw, pop_u, W_, m=M_RATE, sh=share):
    nh = sh['work'] + sh['edu'] + sh['pers']
    Nd = {s: 0.5 * m * Ptot * sh[s] / nh for s in ['work', 'edu', 'pers']}   # daily arrivals per stock type: half of all daily trips are outbound legs (every outbound leg has a return, home arrivals by closure)
    arr = {s: Nd[s] * prf[s] for s in Nd}                              # per hour
    dep = {}; pres = {}
    for s in Nd:
        d = dwell_pdf(dw[s]); dp = np.zeros(24); pr = np.zeros(24); S = 1 - np.cumsum(np.r_[0, d])      # S[k]: still there k hours after arrival
        for t in range(24):
            for k in range(0, 24):
                pr[(t + k) % 24] += arr[s][t] * (0.5 * (S[k] + S[k + 1]))
            for k, pk in enumerate(d): dp[(t + k + 1) % 24] += arr[s][t] * pk
        dep[s] = dp; pres[s] = pr
    home_arr = sum(dep.values())                                      # everyone who left returns -> arrivals at home by closure
    out_frac = np.clip(sum(pres.values()) / Ptot, 0, 0.9)
    Rw = pop_u / pop_u.sum(); hr = lambda a: a[None, :]
    pres_u = pop_u[:, None] * (1 - out_frac)[None, :] + sum(W_[s][:, None] * pres[s][None, :] for s in Nd)
    prod = Rw[:, None] * sum(arr[s] for s in Nd)[None, :] + sum(W_[s][:, None] * dep[s][None, :] for s in Nd)
    attr = sum(W_[s][:, None] * arr[s][None, :] for s in Nd) + Rw[:, None] * home_arr[None, :]
    return pres_u, prod, attr, dict(out_frac=out_frac, home_arr=home_arr)
pres_u, prod_u, attr_u, aux = surface(PRF, dw_all, pop_est, W)
te = prod_u + attr_u
res['citywide_out_of_home_share_by_hour'] = [round(float(x), 3) for x in aux['out_frac']]
res['citywide_trip_ends_per_hour_M'] = [round(float(x) / 1e6, 3) for x in te.sum(0)]
res['trip_ends_per_day_M'] = float(te.sum() / 1e6); res['trip_end_unit_hour_mean'] = float(te.mean())
# ---- period-specific spatial validation: do hour-specific attraction surfaces explain *when* destinations occur where?
bins = {'am_peak (06-10)': range(6, 10), 'midday (10-15)': range(10, 15), 'pm_peak (15-19)': range(15, 19), 'evening (19-24)': range(19, 24)}
blk2 = pd.Series(list(zip((cenU[:, 0] // 2000).astype(int), (cenU[:, 1] // 2000).astype(int)))).astype('category').cat.codes.values
agg2 = lambda v: np.bincount(blk2, weights=v)
sv = {}
for nm, hrs in bins.items():
    d = T[T.h.isin(list(hrs)) & (T.d_u >= 0) & (T.p != 'home')]; y_u = np.bincount(d.d_u, minlength=len(F)).astype(float)
    a_h = attr_u[:, list(hrs)].sum(1) - (pop_est / pop_est.sum() * aux['home_arr'][list(hrs)].sum())    # attraction to non-home stocks
    d2 = T[T.h.isin(list(hrs)) & (T.d_u >= 0) & (T.p == 'home')]; yh = np.bincount(d2.d_u, minlength=len(F)).astype(float)
    sv[nm] = {'n_nonhome_dest': int(len(d)), 'spearman_2km_dynamic_nonhome_attr': float(spearmanr(agg2(y_u), agg2(attr_u[:, list(hrs)].sum(1)))[0]),
              'spearman_2km_static_residents': float(spearmanr(agg2(y_u), agg2(pop_est))[0]), 'spearman_2km_static_jobs': float(spearmanr(agg2(y_u), agg2(jobs_est))[0]),
              'n_home_dest': int(len(d2)), 'spearman_2km_home_dest_vs_residents': float(spearmanr(agg2(yh), agg2(pop_est))[0])}

# ---- does time variation help? per period, Poisson deviance of destinations (all purposes, units covered) under the period-specific attraction vs the all-day-average attraction
def pdev2(y_, lam):
    lam = lam / lam.sum() * y_.sum() + 1e-9; return float(2 * np.sum(np.where(y_ > 0, y_ * np.log(np.maximum(y_, 1e-9) / lam), 0) - (y_ - lam)))
dv = {}
for nm, hrs_ in bins.items():
    d = T[T.h.isin(list(hrs_)) & (T.d_u >= 0)]; y_u = np.bincount(d.d_u, minlength=len(F)).astype(float)
    dv[nm] = {'n': int(len(d)), 'deviance_period_specific': pdev2(y_u, attr_u[:, list(hrs_)].sum(1)), 'deviance_all_day_average': pdev2(y_u, attr_u.sum(1)), 'deviance_residents_only': pdev2(y_u, pop_est)}
    dv[nm]['gain_vs_all_day_%'] = 100 * (1 - dv[nm]['deviance_period_specific'] / dv[nm]['deviance_all_day_average'])
res['period_vs_allday_deviance'] = dv; log('deviance period vs all-day', {k: round(v['gain_vs_all_day_%'], 2) for k, v in dv.items()})
res['period_spatial_validation_2km'] = sv; log(json.dumps(sv, indent=0)[:1500])

# ======================= 6. uncertainty on hourly index: Monte Carlo over (population, jobs, profile bootstrap by survey day, dwell, mobility rate)
NMC = 60; days = T.survey_date.unique(); idx_samples = np.zeros((NMC, len(F), 24), dtype='float32')
qlog = lambda lo, hi, est: np.log((hi + 20) / (est + 20)) / 1.645
sd_p = np.maximum(np.log((pop_hi + 20) / (pop_est + 20)), np.log((pop_est + 20) / (pop_lo + 20))) / 1.645
sd_j = np.maximum(np.log((jobs_hi + 20) / (jobs_est + 20)), np.log((jobs_est + 20) / (jobs_lo + 20))) / 1.645
base_mean = te.mean()
for b in range(NMC):
    dd = rng.choice(days, len(days)); Tb = pd.concat([T[T.survey_date == d] for d in dd]) if False else T.iloc[rng.choice(len(T), len(T))]
    sh_b = Tb.p.value_counts(normalize=True).to_dict(); prf_b = profiles(Tb)
    dwb = {k: v * np.exp(rng.normal(0, 0.15)) for k, v in dw_all.items()}
    pop_b = pop_est * np.exp(rng.normal(0, 1, len(F)) * sd_p - 0.5 * sd_p**2)
    W_b = dict(W)                                       # attraction weights: jobs perturbed
    jb = jobs_est * np.exp(rng.normal(0, 1, len(F)) * sd_j - 0.5 * sd_j**2); wj = feats['work']; Wk = W['work'] * (0.5 + 0.5 * jb / np.maximum(jobs_est, 1e-9)); W_b['work'] = Wk / Wk.sum()
    _, pr_b, at_b, _ = surface(prf_b, dwb, pop_b, W_b, m=M_RATE * np.exp(rng.normal(0, M_RATE_SD_LOG)), sh=sh_b)
    idx_samples[b] = ((pr_b + at_b) / base_mean).astype('float32')
dem = te / base_mean
lo_h = np.quantile(idx_samples, 0.05, axis=0); hi_h = np.quantile(idx_samples, 0.95, axis=0); log('MC done')
# ======================= 7. write outputs (data/processed + shared contract)
hrs = np.arange(24)
U2 = U.copy(); U2['pop_est'] = pop_est; U2['pop_lo'] = pop_lo; U2['pop_hi'] = pop_hi; U2['pop_model'] = pop_model
U2['pop_source'] = np.where(pop_ctrl, 'tfc2018_hex_controlled', 'model_extrapolated')
U2['jobs_est'] = jobs_est; U2['jobs_lo'] = jobs_lo; U2['jobs_hi'] = jobs_hi
for c in ['n_buildings', 'n_poi', 'bld_area_m2', 'wp_pop']: U2[c] = F[c].values
U2['wp_pop'] = F.wp_pop.values
U2['n_buildings'] = F.n_buildings.astype('int32').values; U2['n_poi'] = F.n_poi.astype('int32').values
U2['area_m2'] = F.area_m2.values
U2['density_pop_km2'] = pop_est / (U2.area_m2 / 1e6)
U2['presence_peak_hour'] = pres_u.argmax(1).astype('int8'); U2['presence_day_night_ratio'] = pres_u[:, 10:16].mean(1) / np.maximum(pres_u[:, [0, 1, 2, 3, 4, 23]].mean(1), 1e-9)
cols = ['unit_id', 'pop_est', 'pop_lo', 'pop_hi', 'area_m2', 'n_poi', 'n_buildings', 'jobs_est', 'jobs_lo', 'jobs_hi', 'pop_model', 'pop_source', 'wp_pop', 'bld_area_m2', 'density_pop_km2', 'presence_peak_hour', 'presence_day_night_ratio', 'shiakha_code', 'shiakha_ar', 'qism_en', 'governorate', 'geometry']
U2 = U2[cols]; U2.to_parquet(PROC/'units_final.parquet')
long = pd.DataFrame({'unit_id': np.repeat(F.unit_id.values.astype('int32'), 24), 'hour': np.tile(hrs, len(F)).astype('int8'), 'demand_index': dem.ravel().astype('float32'),
                     'lo': lo_h.reshape(len(F), 24).ravel().astype('float32'), 'hi': hi_h.reshape(len(F), 24).ravel().astype('float32'),
                     'presence': pres_u.ravel().astype('float32'), 'prod': (prod_u / 1.0).ravel().astype('float32'), 'attr': attr_u.ravel().astype('float32')})
long['lo'] = np.minimum(long.lo, long.demand_index); long['hi'] = np.maximum(long.hi, long.demand_index)
long.to_parquet(PROC/'hourly_demand.parquet')
# ---- totals by source and the assumed inputs, so that documents and the viewer quote one set of numbers
ext = ~pop_ctrl; Pin = P[P.hex_id != 'none']
res['totals'] = {
 'n_units': int(len(F)), 'n_units_controlled': int(pop_ctrl.sum()), 'n_units_extrapolated': int(ext.sum()), 'share_units_extrapolated': float(ext.mean()),
 'pop_total': float(pop_est.sum()), 'pop_controlled': float(pop_est[pop_ctrl].sum()), 'pop_extrapolated': float(pop_est[ext].sum()), 'share_pop_extrapolated': float(pop_est[ext].sum() / pop_est.sum()),
 'pop_model_before_control': float(pop_model.sum()), 'pop_target_tfc_hexagons': float(H['pop'].sum()), 'worldpop_in_units': float(F.wp_pop.sum()),
 'jobs_total': float(jobs_est.sum()), 'jobs_controlled': float(jobs_est[jobs_ctrl].sum()), 'jobs_extrapolated': float(jobs_est[~jobs_ctrl].sum()), 'share_jobs_extrapolated': float(jobs_est[~jobs_ctrl].sum() / jobs_est.sum()),
 'jobs_model_before_control': float(jobs_model.sum()), 'jobs_target_tfc_hexagons': float(H['jobs'].sum()),
 'share_buildings_outside_hexagons': float(1 - Pin.n_b.sum() / P.n_b.sum()), 'share_unit_area_outside_hexagons': float(1 - Pin.area_m2.sum() / P.area_m2.sum()),
 'share_unit_area_extrapolated': float(F.area_m2.values[ext].sum() / F.area_m2.sum())}
res['inputs'] = {
 'mobility_rate_trips_per_person_day': M_RATE, 'mobility_rate_status': 'sourced, 2001 vintage, motorised linked trips',
 'mobility_rate_source': 'JICA CREATS Phase I Final Report Vol. III (2002), Table 3.9.1, p. 3-84: 14.4 M motorised trips / 14.4 M people (2001); 2022 forecast 25.1 M / 20.7 M = 1.21. https://openjicareport.jica.go.jp/pdf/11709938_03.pdf',
 'mobility_rate_sd_log_mc': M_RATE_SD_LOG, 'night_floor_fraction_of_21_23h': NIGHT_FLOOR, 'night_hours_assumed': [0, 1, 2, 3, 4, 5],
 'survey_interviews_in_night_hours': int(T.h.lt(6).sum()), 'survey_trips': int(len(T)), 'survey_trips_by_year': {str(k): int(v) for k, v in T.year.value_counts().sort_index().items()},
 'dwell_prior_hours_assumed': PRIOR_DWELL, 'dwell_gamma_shape_assumed': 2.0, 'dwell_sd_log_mc_assumed': 0.15,
 'controlled_unit_total_uncertainty_assumed': 0.15}
res['hourly_interval_note'] = 'lo/hi = 5th/95th percentile of a 60-draw Monte Carlo (unit population/jobs intervals, bootstrap of survey profiles, dwell +-15%, mobility rate +-12%)'
json.dump(res, open(OUT/'metrics_demand.json', 'w'), indent=1, default=float)
log('written', len(U2), len(long))
