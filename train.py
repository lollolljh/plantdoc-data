"""사진 대조 학습: 작물마다 따로 분류기를 만들고, 학습에 안 쓴 사진으로 맞을 확률을 잰다. (특징값은 embed.py)"""
import json, warnings
from collections import defaultdict
import numpy as np
from sklearn.linear_model import LogisticRegression
warnings.filterwarnings('ignore')
MINP, MINI = 4, 5      # 사진 4장 이상인 항목만, 그런 항목이 5개 이상인 작물만

def build(meta, V):
    """작물 -> dict(items, X[사진, 보기, 1280], y, g(같은 사진 묶음), f(현장 사진), own(그 작물 사진인가))"""
    V = np.stack(V, 1).astype('f4'); V /= np.linalg.norm(V, axis=2, keepdims=True)
    by = defaultdict(dict)
    for i, r in enumerate(meta):
        for c, y, k, n in r['it']:
            by[c].setdefault((y, k, n), []).append(i)
    out = {}
    for c, d in by.items():
        its = [t for t in sorted(d) if len({meta[i]['h'] for i in d[t]}) >= MINP]
        if len(its) < MINI: continue
        ix, y, own = [], [], []; seen = set()
        for j, t in enumerate(its):
            L = [(i, 1) for i in d[t]]
            for i, o in L:                       # 다른 작물의 같은 해충 사진은 섞지 않는다(시험해 보니 더 나빠졌다)
                if meta[i]['h'] in seen: continue
                seen.add(meta[i]['h']); ix.append(i); y.append(j); own.append(o)
        out[c] = dict(items=its, X=V[ix], y=np.array(y), g=np.array([meta[i]['h'] for i in ix]), f=np.array([meta[i]['f'] for i in ix]), own=np.array(own, bool), ix=np.array(ix))
    return out

C0, VIEWS = .5, (0, 1, 2, 3)
def fit(X, y, C=C0, views=VIEWS):
    A = np.concatenate([X[:, v] for v in views]); b = np.tile(y, len(views)); s = np.sqrt(A.shape[1]) / 10
    n = np.bincount(b); w = 1 / n[b] ** .75                                     # 사진이 많은 항목에 쏠리지 않게
    m = LogisticRegression(C=C, max_iter=300, tol=1e-3).fit(A * s, b, sample_weight=w / w.mean())
    W, B = m.coef_ * s, m.intercept_
    if len(m.classes_) == 2: W, B = np.r_[-W / 2, W / 2], np.r_[-B / 2, B / 2]
    return m.classes_, W, B

def folds(d, k=5, seed=42):
    r = np.random.RandomState(seed); f = np.zeros(len(d['y']), int)
    for j in range(len(d['items'])):
        i = np.where(d['y'] == j)[0]; r.shuffle(i); f[i] = (np.arange(len(i)) + r.randint(k)) % k
    return f

def oof(d, C=C0, views=VIEWS):
    """학습에 안 쓴 사진의 점수"""
    n = len(d['items']); Z = np.full((len(d['y']), n), np.nan); F = folds(d)
    for k in range(5):
        tr, te = F != k, (F == k) & d['own']
        if not te.any(): continue
        cl, W, B = fit(d['X'][tr], d['y'][tr], C, views); z = np.full((te.sum(), n), -30.); z[:, cl] = d['X'][te][:, 0] @ W.T + B; Z[te] = z
    return Z

def prob(Z, T):
    z = Z / T; z = z - z.max(1, keepdims=True); p = np.exp(z); return p / p.sum(1, keepdims=True)

def temp(Z, y):
    T = np.geomspace(.2, 8, 80); return float(T[np.argmin([-np.log(np.maximum(prob(Z, t)[np.arange(len(y)), y], 1e-9)).mean() for t in T])])

def cross(D):
    """도감 사진(f=0)만으로 배우고 새로 개방된 현장 사진(f=1)으로 시험한다. 실제 밭 사진에 가까운 값이라 '맞을 확률'은 이것에 맞춘다."""
    for c, d in D.items():
        tr, te = d['f'] == 0, d['f'] == 1; ok = [j for j in range(len(d['items'])) if (tr & (d['y'] == j)).sum() >= MINP]; te = te & np.isin(d['y'], ok)
        if len(ok) < MINI or not te.any(): continue
        k = tr & np.isin(d['y'], ok); cl, W, B = fit(d['X'][k], d['y'][k]); yield c, cl, W, B, d['ix'][te], d['y'][te]

def export(D, path, T, hi, lo):
    W8, S, crops, o = [], [], {}, 0
    for c in sorted(D):
        d = D[c]; cl, W, B = fit(d['X'], d['y']); assert len(cl) == len(d['items'])
        s = np.abs(W).max(1) / 127; W8.append(np.clip(np.round(W / s[:, None]), -127, 127).astype('i1')); S.append(np.stack([s, B], 1).astype('f4'))
        crops[c] = dict(o=o, i=[list(t) for t in d['items']]); o += len(cl)
    b = np.concatenate(W8).tobytes(); n = len(b); b += b'\0' * (-n % 4)
    open(path + '/cls.bin', 'wb').write(b + np.concatenate(S).tobytes())
    json.dump(dict(v=1, len=n, so=len(b), T=T, hi=hi, lo=lo, crops=crops), open(path + '/cls.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('작물', len(crops), '항목', o, '크기', round(len(b) / 1e6, 2), 'MB')
