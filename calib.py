"""학습 결과를 앱에 내보낼 모양으로 만든다: '맞을 확률'을 처음 보는 사진 기준으로 맞추고, 지난 모델보다 나빠지면 내보내지 않는다.
사용: calib.py 결과폴더(eval/ final/) 지난_model폴더 새_model폴더 병장수 해충장수"""
import collections, datetime, hashlib, json, shutil, sys
from pathlib import Path
import numpy as np
R, OLD, OUT, NS, NI = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
Z = np.load(R / 'eval/Z.npy').astype('f4'); J = json.load(open(R / 'eval/test.json')); crop = np.array(J['crop']); T = J['T']; bare = np.array(J['n1']) == 0; TRIAL = not (R / 'final/cls.json').exists()
FI = ['net.bin', 'net.json', 'cls.bin', 'cls.json']; rng = np.random.RandomState(0)
def groups(kind, n):
    """같은 병해충을 같은 곳, 같은 날 찍은 사진 n장 묶음(한 사람이 여러 장 찍은 경우에 가깝게)"""
    g = collections.defaultdict(list)
    for i, s in enumerate(T):
        if s[4] == kind: g[s[1][0], s[3]].append(i)
    out = []
    for (y, _), l in g.items():
        l = list(rng.permutation(l))
        for q in range(0, len(l) - n + 1, n): out.append((y, l[q:q + n]))
    return out
def prep(G):
    P = []
    for y, l in G: k = np.where(crop == crop[y])[0]; z = Z[l][:, k].mean(0); ys = {t for t in T[l[0]][1]}; P.append((z, np.array([a in ys for a in k])))
    return P
def pr(z, t): e = np.exp((z - z.max()) / t); return e / e.sum()
def rk(P): return np.array([1 + int((z > z[y].max()).sum()) for z, y in P])
# 현장 사진이 없는 병해충은 점수가 낮게 나오기 쉽다. 두 쪽이 고르게 맞도록 더할 값을 정한다
def both(d):
    a = [np.array([(r == 1).mean(), (r <= 3).mean()]) for G, P in PP for r in [rk([(z + d * bare[np.where(crop == crop[y])[0]], q) for (y, _), (z, q) in zip(G, P)])]]; return float(np.average([x.mean() for x in a], weights=list(PW.values())[:len(a)])), [round(100 * float(x[0]), 1) for x in a]
PW = dict(place=.8, new=.2)      # 실제로 찍히는 것은 현장 사진이 많은 주요 병해충이 훨씬 많다고 본다. 1순위와 3순위를 함께 본다
PP = [(g, prep(g)) for g in (groups('place', 1), groups('new', 1)) if len(g) > 30]; D = np.arange(-4, 6.1, .25); V = [both(d) for d in D]; dl = float(D[int(np.argmax([v[0] for v in V]))]) if len(PP) == 2 else 0.
print('더할 값', dl, '더하기 전후(처음 보는 장소, 현장 사진 없던 병해충)', V[int(np.argmin(abs(D)))][1] if PP else '', both(dl)[1] if PP else ''); Z = Z + (dl * bare).astype('f4')
m, Ts, tab = {}, [], {}
for n in (1, 2, 3, 4):
    G = {k: prep(groups(k, n)) for k in ('place', 'new')}; G = {k: v for k, v in G.items() if len(v) > 30}
    for k, P in G.items(): r = rk(P); m[f'{k}{n}'] = [len(r)] + [round(100 * float((r <= a).mean()), 1) for a in (1, 3, 5)]
    g = np.geomspace(.2, 6, 90); nll = [np.average([np.mean([-np.log(max(pr(z, t)[y].sum(), 1e-9)) for z, y in P]) for P in G.values()], weights=[PW[k] for k in G]) for t in g] if G else [0]
    Ts.append(round(float(g[int(np.argmin(nll))]), 3) if G else Ts[-1])
    a = [(float(pr(z, Ts[-1]).max()), bool(y[int(z.argmax())]), PW[k] / len(P)) for k, P in G.items() for z, y in P]; tab[n] = np.array(a, float).reshape(-1, 3)
P = prep(groups('doc', 1)); r = rk(P); m['doc1'] = [len(r)] + [round(100 * float((r <= a).mean()), 1) for a in (1, 3, 5)]
def prec(a, h): k = a[:, 0] >= h; return (a[k, 1] * a[k, 2]).sum() / max(a[k, 2].sum(), 1e-9), a[k, 2].sum() / a[:, 2].sum()
al = np.concatenate([tab[1], tab[2]]); hi = next((h for h in np.arange(.7, .96, .05) if prec(al, h)[0] >= .8), .95)      # '확실'은 표시 확률 70% 이상일 때만
hi = round(float(hi), 2)
print('정확도', json.dumps(m)); print('온도', Ts, '기준', hi)
for n in (n for n in tab if len(tab[n])):
    a = tab[n]; print(n, '장 표시확률별 실제', [(f'{int(b*100)}~', int(k.sum()), round(100 * float((a[k, 1] * a[k, 2]).sum() / a[k, 2].sum()))) for b in np.arange(.1, 1, .1) for k in [(a[:, 0] >= b) & (a[:, 0] < b + .1 + 1e-9 * (b > .85))] if k.sum() > 9], '기준 이상', [round(100 * float(x)) for x in prec(a, hi)])
if TRIAL: print('시험 학습이라 내보내지 않음'); sys.exit()
c = json.load(open(R / 'final/cls.json')); b = bytearray((R / 'final/cls.bin').read_bytes()); S = np.frombuffer(b, 'f4', offset=c['so']).reshape(-1, 2).copy(); S[np.array(json.load(open(R / 'final/n1.json'))) == 0, 1] += dl; b[c['so']:] = S.tobytes(); (R / 'final/cls.bin').write_bytes(b)
c.update(T=Ts, hi=hi, lo=.4); json.dump(c, open(R / 'final/cls.json', 'w'), ensure_ascii=False, separators=(',', ':'))
old = json.load(open(OLD / 'ver.json')) if (OLD / 'ver.json').exists() else None
if old and old.get('seed'): old['m'] = {k: v for k, v in json.load(open(R / 'eval/old.json')).items() if k == 'place1'} if (R / 'eval/old.json').exists() else {}
if old and not old['m']: old = None
key = lambda x: np.mean([(x['m'][k][1] + x['m'][k][2]) / 2 for k in ('place1', 'new1', 'doc1') if k in x['m'] and (not old or k in old['m'])])
new = dict(v=int(datetime.datetime.utcnow().strftime('%Y%m%d%H')), day=(datetime.datetime.utcnow() + datetime.timedelta(hours=9)).strftime('%Y-%m-%d'), m=m, n=[NS, NI], crops=len(c['crops']), items=sum(len(x['i']) for x in c['crops'].values()), files={f: [hashlib.sha256((R / 'final' / f).read_bytes()).hexdigest(), (R / 'final' / f).stat().st_size] for f in FI})
OUT.mkdir(exist_ok=True)
if old and key(new) < key(old) - 1: 
    print('새 모델이 지난 모델보다 나빠 내보내지 않음', key(new), key(old)); [shutil.copy(OLD / f, OUT / f) for f in FI]; old['n'] = [NS, NI]; new = old
else: print('내보냄', key(new), '지난 것', key(old) if old else None); [shutil.copy(R / 'final' / f, OUT / f) for f in FI]
json.dump(new, open(OUT / 'ver.json', 'w'), ensure_ascii=False)
