"""Weakly supervised unit-level count models trained on hexagon totals (aggregate loss), as in VTG-Pop sector supervision."""
import numpy as np, pandas as pd, scipy.sparse as sp
from scipy.optimize import minimize
from sklearn.ensemble import HistGradientBoostingRegressor
from scipy.stats import spearmanr

def block_folds(xy, k=5, block=5000, seed=0):
    b = pd.Series(list(zip((xy[:,0]//block).astype(int), (xy[:,1]//block).astype(int))))
    ids = b.astype('category').cat.codes.values
    rng = np.random.default_rng(seed); perm = rng.permutation(ids.max()+1)
    # balance by hex count greedily
    cnt = np.bincount(ids); order = np.argsort(-cnt[perm]); fold_of = {}; load = np.zeros(k)
    for blk in perm[order]:
        f = int(np.argmin(load)); fold_of[blk] = f; load[f] += cnt[blk]
    return np.array([fold_of[i] for i in ids])

def metrics(y, p, floor=500):
    y = np.asarray(y, float); p = np.asarray(p, float); m = ~np.isnan(p)
    out = {}
    for name, mk in (('all', np.ones_like(y, bool)), (f'pop>={floor}', y >= floor)):
        mm = mk & m
        e = p[mm] - y[mm]
        out[name] = dict(n=int(mm.sum()), RMSE=float(np.sqrt(np.mean(e**2))), MAE=float(np.mean(np.abs(e))), WAPE=float(np.abs(e).sum()/y[mm].sum()),
                         medAPE=float(np.median(np.abs(e)/np.maximum(y[mm], 1))), R2=float(1 - (e**2).sum()/((y[mm]-y[mm].mean())**2).sum()),
                         spearman=float(spearmanr(y[mm], p[mm])[0]), bias=float(p[mm].sum()/y[mm].sum()-1))
    return out

class GLM:
    def __init__(self, lam=1.0): self.lam = lam
    def fit(self, Z, A, y):
        d = Z.shape[1]; b0 = np.zeros(d); b0[0] = np.log(max(y.sum(), 1) / max(A.sum(), 1) ) if False else 0
        AT = A.T.tocsr()
        # start: intercept so total matches
        z0 = Z @ b0; p0 = np.exp(z0); s = (A @ p0).sum(); b0[0] = np.log(y.sum() / s)
        def f(b):
            eta = np.clip(Z @ b, -20, 14); pu = np.exp(eta); yh = A @ pu + 1e-6
            loss = (yh - y * np.log(yh)).sum() + self.lam * (b[1:]**2).sum()
            g_eta = pu * (AT @ (1 - y / yh))
            g = Z.T @ g_eta; g[1:] += 2 * self.lam * b[1:]
            return loss, g
        r = minimize(f, b0, jac=True, method='L-BFGS-B', options=dict(maxiter=400)); self.b = r.x; return self
    def predict(self, Z): return np.exp(np.clip(Z @ self.b, -20, 14))

class GBMDasy:
    def __init__(self, iters=3, **kw):
        self.iters = iters; self.kw = dict(loss='poisson', max_iter=150, learning_rate=0.06, max_leaf_nodes=15, min_samples_leaf=20, l2_regularization=1.0, random_state=0); self.kw.update(kw)
    def fit(self, X, A, y, p_init):
        p = p_init.copy(); AT = A.T.tocsr(); touched = np.asarray(A.sum(0)).ravel() > 0
        for it in range(self.iters):
            denom = A @ p + 1e-9
            tgt = p * (AT @ (y / denom))      # IPF-style: unit share of each hexagon total
            m = HistGradientBoostingRegressor(**self.kw).fit(X[touched], tgt[touched])
            p = np.where(touched, m.predict(X), p); 
        self.m = m; return self
    def predict(self, X): return np.maximum(self.m.predict(X), 0)
