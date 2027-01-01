"""사진 진단 모델 학습: MobileNetV2(ImageNet)를 병해충 사진 전체로 다시 가르친다.
사용: finetune.py 자료폴더 결과폴더 eval|final 시간(분) 총장수
  eval  = 일부 장소·일부 병해충 사진을 떼어 두고 학습해 정확도를 잰다.  final = 모든 사진으로 학습한다(앱에 넣는 것).
자료폴더: data/(data 가지) photos.json  part-*/(meta.jsonl, p/)  doc/(meta.jsonl, p/)"""
import collections, hashlib, io, json, math, os, random, sys, time
from pathlib import Path
import numpy as np, torch, torch.nn as nn, torch.nn.functional as F
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
CFG = [(1, 16, 1, 1), (6, 24, 2, 2), (6, 32, 3, 2), (6, 64, 4, 2), (6, 96, 3, 1), (6, 160, 3, 2), (6, 320, 1, 1)]
MINP, MINI, SC = 4, 5, 20.
# 학습 방법(환경변수 OPT, 쉼표로): mask 그 출처에 사진이 있는 항목끼리만 겨루게 한다 / bn 출처마다 정규화 통계를 따로 둔다 / cut 두 사진을 잘라 붙여 외우지 못하게 한다 / w14 폭 1.4배 모델 / site 같은 곳·같은 날 사진이 많아도 덜 되풀이한다 / kd 먼저 배운 모델들(root/teach/*)의 합친 답을 함께 배운다(앱은 그대로 모델 하나) / low 이미 배운 것을 덜 흔들게 머리부터 가르치고 천천히 고친다
# 견준 결과(5만4천 장, 40만 장 학습, 처음 보는 장소 1순위): base 66.9, mask 62.7, mask+bn+cut 56.0 → 기본은 base
# 전체 사진(9만8천 장), 90만 장 학습, 처음 보는 장소 1/3순위: base 69.6/83.8, site+low 71.4/85.2, w14 71.7/86.8, kd+site+low 71.8/88.3 → 매주 갱신은 kd,site,low
OPT = set(os.environ.get('OPT', 'site,low').split(',')); WID = 1.4 if 'w14' in OPT else 1.
def ch(c): v = max(8, int(c * WID + 4) // 8 * 8); return v + 8 if v < .9 * c * WID else v
FD = 1792 if WID > 1 else 1280
h = lambda s: int(hashlib.md5(s.encode()).hexdigest()[:8], 16) / 2 ** 32

class CB(nn.Module):
    def __init__(s, i, o, k, st, g=1, act=True):
        super().__init__(); s.st, s.act = st, act; s.c = nn.Conv2d(i, o, k, st, 0 if st == 2 else k // 2, groups=g, bias=False); s.b = nn.BatchNorm2d(o, eps=1e-3, momentum=.01); s.doc = False
        if 'bn' in OPT: s.register_buffer('m0', torch.zeros(o)); s.register_buffer('v0', torch.ones(o))      # 도감 사진용 통계(앱에는 현장 사진용만 쓴다)
    def forward(s, x):
        if s.st == 2: x = F.pad(x, (0, 1, 0, 1))          # Keras와 같은 여백
        x = s.c(x); x = F.batch_norm(x, s.m0, s.v0, s.b.weight, s.b.bias, True, .01, 1e-3) if s.doc and s.training and 'bn' in OPT else s.b(x); return F.relu6(x) if s.act else x
class Net(nn.Module):
    def __init__(s, n):
        super().__init__(); L = [('c', CB(3, ch(32), 3, 2), 0)]; i = ch(32)
        for t, c, r, st in CFG:
            c = ch(c)
            for k in range(r):
                q = st if k == 0 else 1
                if t != 1: L.append(('e', CB(i, i * t, 1, 1), 0))
                L += [('d', CB(i * t, i * t, 3, q, i * t), 0), ('p', CB(i * t, c, 1, 1, act=False), int(q == 1 and i == c))]; i = c
        L.append(('e', CB(i, FD, 1, 1), 0)); s.t = [a for a, _, _ in L]; s.r = [a for _, _, a in L]; s.m = nn.ModuleList(a for _, a, _ in L)
        s.W = nn.Parameter(torch.randn(n, FD) * .01); s.B = nn.Parameter(torch.zeros(n)); s.drop = nn.Dropout(.2)
    def feat(s, x):
        keep = None
        for t, r, m in zip(s.t, s.r, s.m):
            if t == 'e': keep = x
            x = m(x)
            if r: x = x + keep
        return x.mean((2, 3))
    def forward(s, x): return SC * F.normalize(s.drop(s.feat(x)), dim=1) @ s.W.T + s.B

def from_keras(net, path):
    os.environ['KERAS_BACKEND'] = 'torch'; import keras
    m = keras.applications.MobileNetV2(alpha=WID, include_top=False, pooling='avg', input_shape=(224, 224, 3), weights=path); L = {l.name: l for l in m.layers}
    nm = [('Conv1', 'bn_Conv1'), ('expanded_conv_depthwise',) * 2, ('expanded_conv_project',) * 2]; nm = [nm[0]] + [(a, a + '_BN') for a, _ in nm[1:]]
    for b in range(1, 17): nm += [(f'block_{b}_{x}', f'block_{b}_{x}_BN') for x in ('expand', 'depthwise', 'project')]
    nm.append(('Conv_1', 'Conv_1_bn'))
    for (a, b), t, c in zip(nm, net.t, net.m):
        k = np.asarray(L[a].get_weights()[0]); g, be, mu, va = L[b].get_weights(); k = k.transpose(2, 3, 0, 1) if t == 'd' else k.transpose(3, 2, 0, 1)
        with torch.no_grad():
            for p, v in ((c.c.weight, k), (c.b.weight, g), (c.b.bias, be), (c.b.running_mean, mu), (c.b.running_var, va)): p.copy_(torch.from_numpy(np.array(v)))
            if 'bn' in OPT: c.m0.copy_(c.b.running_mean); c.v0.copy_(c.b.running_var)
    return m

def samples(root, mode):
    """[경로, [(작물, 항목번호)...], 출처(1 현장, 0 도감), 묶음, 쓰임(tr/place/doc/new)]"""
    root = Path(root); pj = json.load(open(root / 'photos.json')); of = collections.defaultdict(set); items = collections.defaultdict(lambda: collections.Counter())
    for c in json.load(open(root / 'data/index.json'))['crops']:
        for v in json.load(open(root / 'data' / c['f'])):
            for p in v['pics']:
                if p.get('f'): of[p['u'].split('/photos/')[1]].add((v['c'], v['y'], v['k'], v['n']))
    cls = {(x['y'], x['c'], x['n']): sorted(set().union(*(of.get(f, set()) for f, _ in x['l']))) for x in pj}; S = []
    seen = set()
    for l in open(root / 'doc/meta.jsonl'):
        r = json.loads(l)
        if r['h'] in seen: continue
        seen.add(r['h']); S.append([f"doc/{r['f']}", [tuple(t) for t in r['it']], 0, r['h']])
    lost = collections.Counter()
    for d in sorted(root.glob('part-*')):
        for l in open(d / 'meta.jsonl'):
            r = json.loads(l); t = cls.get((r['y'], r['c'], r['n']))
            if not t: lost[r['c'], r['n']] += 1; continue
            S.append([f"{d.name}/{r['f']}", t, 1, f"{r['l']}|{r['d']}"])
    print('도감 항목에 이어지지 않은 사진', sum(lost.values()), dict(lost), flush=True)
    for s in S:
        for t in s[1]: items[t[0]][t] += 1
    crops = {c: sorted(t for t, n in d.items() if n >= MINP) for c, d in items.items()}; crops = {c: l for c, l in sorted(crops.items()) if len(l) >= MINI}
    ix = {t: i for i, t in enumerate(t for l in crops.values() for t in l)}; docn = collections.Counter(t for s in S if not s[2] for t in s[1]); out = []
    for f, ts, src, g in S:
        y = [ix[t] for t in ts if t in ix]
        if not y: continue
        u = 'tr'
        if mode == 'eval':
            if src and all(h('new' + str(t)) < .2 and docn[t] >= MINP for t in ts): u = 'new'       # 현장 사진을 한 장도 안 보여 준 병해충
            elif src and h('place' + g.split('|')[0]) < .15: u = 'place'                              # 처음 보는 장소
            elif not src and h('doc' + g) < .1: u = 'doc'
        out.append((f, y, src, g, u))
    return out, crops, ix

class DS(torch.utils.data.Dataset):
    def __init__(s, root, S, size, train): s.root, s.S, s.size, s.train = root, S, size, train
    def __len__(s): return len(s.S)
    def __getitem__(s, i):
        f, y = s.S[i][:2]; m = Image.open(f'{s.root}/{f}').convert('RGB'); z = s.size; y = random.choice(y)
        if not s.train: m = ImageOps.fit(m, (z, z), Image.BICUBIC)
        else:
            w, H = m.size; a = w * H
            for _ in range(8):
                q = a * math.exp(random.uniform(math.log(.2), 0)); r = math.exp(random.uniform(-.29, .29)); cw, ch = round(math.sqrt(q * r)), round(math.sqrt(q / r))
                if cw <= w and ch <= H: x0, y0 = random.randint(0, w - cw), random.randint(0, H - ch); break
            else: cw = ch = min(w, H); x0, y0 = (w - cw) // 2, (H - ch) // 2
            m = m.resize((z, z), random.choice((Image.BILINEAR, Image.BICUBIC)), (x0, y0, x0 + cw, y0 + ch))
            if random.random() < .5: m = ImageOps.mirror(m)
            if random.random() < .35: m = m.transpose(random.choice((Image.ROTATE_90, Image.ROTATE_180, Image.ROTATE_270)))
            for E, k in ((ImageEnhance.Brightness, .35), (ImageEnhance.Contrast, .35), (ImageEnhance.Color, .35)):
                if random.random() < .7: m = E(m).enhance(random.uniform(1 - k, 1 + k))
            if random.random() < .3:                                                                   # 조명 색이 다른 휴대폰
                k = np.array([random.uniform(.88, 1.12) for _ in range(3)], 'f4'); m = Image.fromarray(np.clip(np.asarray(m) * k, 0, 255).astype('u1'))
            if random.random() < .15: m = m.filter(ImageFilter.GaussianBlur(random.uniform(.4, 1.6)))
            if random.random() < .25: b = io.BytesIO(); m.save(b, 'JPEG', quality=random.randint(35, 80)); m = Image.open(b).convert('RGB')
        return torch.from_numpy(np.array(m, 'u1')).permute(2, 0, 1), y, s.S[i][2]
def seedw(i): random.seed(torch.initial_seed() % 2 ** 32)
def loader(root, S, size, train, bs, sampler=None): return torch.utils.data.DataLoader(DS(root, S, size, train), bs, sampler=sampler, num_workers=3 if train else 4, persistent_workers=False, prefetch_factor=6, worker_init_fn=seedw, multiprocessing_context='fork')

def appnet(d):
    """앱에 들어간 모델 파일(net.bin, cls.bin)을 그대로 돌린다. 새 모델과 같은 사진으로 견주기 위해서다."""
    b = (d / 'net.bin').read_bytes(); L = []
    for l in json.load(open(d / 'net.json')):
        k, n = l['k'], int(np.prod(l['k'])); w = np.frombuffer(b, 'i2', n, l['w']).reshape(k).astype('f4') * np.frombuffer(b, 'f4', k[-1], l['c']); w = w[..., None].transpose(2, 3, 0, 1) if l['t'] == 'd' else w.transpose(3, 2, 0, 1)
        L.append((l['t'], l['s'], l['r'], torch.from_numpy(w.copy()), torch.from_numpy(np.frombuffer(b, 'f4', k[-1], l['b']).copy())))
    def feat(x):
        keep = None
        for t, s, r, w, b in L:
            if t == 'e': keep = x
            x = F.conv2d(F.pad(x, (0, 1, 0, 1)) if s == 2 else x, w, b, s, 0 if s == 2 else w.shape[2] // 2, groups=w.shape[0] if t == 'd' else 1)
            if t != 'p': x = F.relu6(x)
            if r: x = x + keep
        return F.normalize(x.mean((2, 3)), dim=1).numpy()
    j = json.load(open(d / 'cls.json')); c = (d / 'cls.bin').read_bytes(); S = np.frombuffer(c, 'f4', offset=j['so']).reshape(-1, 2); W = np.frombuffer(c, 'i1', j['len']).reshape(-1, j.get('dim', 1280)) * S[:, :1]
    return feat, W, S[:, 1], {a: (v['o'], [(x[0], x[1]) for x in v['i']]) for a, v in j['crops'].items()}

def main():
    root, out, mode, mins, total = sys.argv[1], Path(sys.argv[2]), sys.argv[3], float(sys.argv[4]), int(sys.argv[5]); out.mkdir(exist_ok=True, parents=True); t0 = time.time()
    if (out / 'done').exists(): print('이미 끝남'); return
    S, crops, ix = samples(root, mode); N = len(ix); crop = np.zeros(N, int); names = list(crops)
    for t, i in ix.items(): crop[i] = names.index(t[0])
    use = collections.Counter(s[4] for s in S); tr = [s for s in S if s[4] == 'tr']; print('사진', len(S), dict(use), '작물', len(crops), '항목', N, flush=True)
    n0, n1 = collections.Counter(y for s in tr if not s[2] for y in s[1]), collections.Counter(y for s in tr if s[2] for y in s[1])
    gc = collections.Counter((y, s[3]) for s in tr if s[2] for y in s[1]); gs = collections.Counter()
    for (y, _), n in gc.items(): gs[y] += n ** .5
    def wt(s):                                                      # 항목끼리, 두 출처끼리 고르게(사진이 적은 쪽을 더 자주 보여 준다)
        w = 0
        for y in s[1]: a, b = n0[y], n1[y]; share = (b if s[2] else a) ** .5 / (a ** .5 + b ** .5); w += (a + b) ** .45 * share * (gc[y, s[3]] ** -.5 / gs[y] if s[2] and 'site' in OPT else 1 / (b if s[2] else a))
        return w
    W = torch.tensor([wt(s) for s in tr], dtype=torch.double); mask = torch.from_numpy(crop[:, None] == crop[None])
    has = torch.tensor([[n[i] > 0 or 'mask' not in OPT for i in range(N)] for n in (n0, n1)]); print('방법', sorted(OPT), flush=True)
    torch.manual_seed(0); net = Net(N); from_keras(net, 'mbv2.h5'); net = net.to(memory_format=torch.channels_last)
    ema = {k: v.clone() for k, v in net.state_dict().items()}; bs = 64; teach = []; kn = torch.ones(N, dtype=torch.bool)      # kn 가르칠 모델이 아는 항목(나중에 새로 생긴 병해충은 정답만으로 배운다)
    for p in sorted(Path(root).glob('teach/*')) if 'kd' in OPT else []:
        f, w, b, c = appnet(p); at = {(a, *k): o + i for a, (o, l) in c.items() for i, k in enumerate(l)}; j = [at.get(t[:3], 0) for t in ix]; kn &= torch.tensor([t[:3] in at for t in ix]); teach.append((f, torch.from_numpy(w[j].astype('f4')), torch.from_numpy(b[j].copy()))); print('가르칠 모델', p.name, w.shape, '모르는 항목', int((~kn).sum()), flush=True)
    assert teach or 'kd' not in OPT, '가르칠 모델이 없음'
    nd = [p for n, p in net.named_parameters() if p.ndim == 1]; bk = [p for n, p in net.named_parameters() if p.ndim > 1 and n != 'W']
    opt = torch.optim.AdamW([dict(params=bk, lr=6e-4, weight_decay=.03), dict(params=nd, lr=6e-4, weight_decay=0), dict(params=[net.W], lr=3e-3, weight_decay=.01)]); base = [g['lr'] for g in opt.param_groups]; done = 0
    if (out / 'ck.pt').exists():
        c = torch.load(out / 'ck.pt', weights_only=True); assert c['N'] == N and c['total'] == total; net.load_state_dict(c['net']); ema = c['ema']; opt.load_state_dict(c['opt']); done = c['done']; print('이어서', done, flush=True)
    mean = lambda x: x.float().div_(127.5).sub_(1).to(memory_format=torch.channels_last); al = [0., 0., 0]; last = time.time()
    while done < total and time.time() - t0 < mins * 60:
        q = done / total; size = 160 if q < .45 else 192 if q < .75 else 224; end = total * (.45 if q < .45 else .75 if q < .75 else 1); n = int(min(end - done, 20000)); n = max(bs, n - n % bs)
        torch.manual_seed(1000 + done); net.train(); sm = torch.utils.data.WeightedRandomSampler(W, n, True)
        for x, y, src in loader(root, tr, size, True, bs, sm):
            q = min(1, done / total); f = min(1, (done + bs) / 8000) * (.5 + .5 * math.cos(math.pi * q)) + .002
            for j, (g, b) in enumerate(zip(opt.param_groups, base)): g['lr'] = b * f if 'low' not in OPT or j == 2 else b * f * .3 * min(1, max(0, done / total - .04) / .04)
            x = mean(x); loss = ok = 0.
            for d in (0, 1) if 'bn' in OPT else (2,):               # 0 도감, 1 현장
                k = torch.nonzero(src == d)[:, 0] if d < 2 else torch.arange(len(y))
                if len(k) < 4: continue
                xx, ys = x[k], [(y[k], 1.)]
                if 'cut' in OPT and random.random() < .5:
                    lam = random.betavariate(1, 1); H = xx.shape[2]; c = int(H * math.sqrt(1 - lam)); a, b = random.randint(0, H - c), random.randint(0, H - c); q2 = torch.randperm(len(k)); o = torch.argsort(src[k][q2], stable=True); q2 = q2[o][torch.argsort(torch.argsort(src[k], stable=True))]; xx = xx.clone(); xx[:, :, a:a + c, b:b + c] = x[k][q2, :, a:a + c, b:b + c]; lam = 1 - c * c / H / H; ys = [(y[k], lam), (y[k][q2], 1 - lam)]
                for m in net.m: m.doc = d == 0
                z = net(xx); hs = has[src[k]]; g = z.masked_fill(~hs, -1e4)
                for t, w in ys:
                    m = mask[t] & hs; lp = F.log_softmax(z.masked_fill(~m, -1e4), 1); m = m.float()
                    loss = loss - w * (.95 * lp.gather(1, t[:, None])[:, 0] + .05 * (lp * m).sum(1) / m.sum(1)).sum() + w * .4 * (-.95 * F.log_softmax(g, 1).gather(1, t[:, None])[:, 0] - .05 * (F.log_softmax(g, 1) * hs).sum(1) / hs.sum(1)).sum()
                    ok += w * (lp.argmax(1) == t).float().sum().item()
            if teach:                                                # 정답 30%, 먼저 배운 모델들의 답 70%
                s = kn[y].float(); hard = (F.cross_entropy(z.masked_fill(~mask[y], -1e4), y, reduction='none') * s).sum(); m = ~mask[y] | ~kn
                with torch.no_grad(): t = sum(F.log_softmax((torch.from_numpy(f(x if size == 224 else F.interpolate(x, 224, mode='bilinear', align_corners=False))) @ w.T + b).masked_fill(m, -1e4), 1) for f, w, b in teach) / len(teach); t = F.softmax(t.masked_fill(m, -1e4) / 2, 1)
                loss = loss - .7 * hard - .7 * 4 * ((t * F.log_softmax(z.masked_fill(m, -1e4) / 2, 1)).sum(1) * s).sum()
            loss = loss / len(y)
            opt.zero_grad(set_to_none=True); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), 5.); opt.step(); done += len(y); d = min(.9995, (1 + done / bs) / (10 + done / bs))
            with torch.no_grad():
                for k, v in net.state_dict().items(): ema[k].lerp_(v, 1 - d) if v.dtype.is_floating_point else ema[k].copy_(v)
            al[0] += loss.item(); al[1] += ok / len(y); al[2] += 1
            if al[2] == 100: print(f'학습 {done}/{total} 크기 {size} 손실 {al[0]/100:.3f} 맞음 {al[1]:.1f}% 초당 {6400/(time.time()-last):.0f}장 {(time.time()-t0)/60:.0f}분', flush=True); al = [0., 0., 0]; last = time.time()
            if time.time() - t0 > mins * 60: break
        torch.save(dict(N=N, total=total, net=net.state_dict(), ema=ema, opt=opt.state_dict(), done=done), out / 'ck.pt')
    if done < total: print('다음 작업에서 이어 감', done, flush=True); return
    net.load_state_dict(ema); net.eval(); [setattr(m, 'doc', False) for m in net.m]; export(net, crops, ix, out)
    if mode == 'eval':
        te = [s for s in S if s[4] != 'tr']; random.Random(1).shuffle(te); cap = collections.Counter(); T = []
        for s in te:
            k = (s[4], s[1][0]); cap[k] += 1
            if cap[k] <= 60: T.append(s)
        Z = []
        with torch.inference_mode():
            seed = Path(root) / 'model/ver.json'; old = appnet(seed.parent) if seed.exists() and json.load(open(seed)).get('seed') else None; O = []
            for x, _, _ in loader(root, T, 224, False, 64):
                Z.append(net(mean(x)).numpy().astype('f2'))
                if old: O.append(old[0](x.float() / 127.5 - 1))
        if old:                                                      # 지금 앱에 있는 모델을 같은 사진으로 시험(목록에 없는 병해충은 틀린 것으로 친다)
            O, key, m = np.concatenate(O), list(ix), collections.defaultdict(list)
            for f, s in zip(O, T):
                c = key[s[1][0]][0]; o, l = old[3].get(c, (0, [])); y = [i for i, a in enumerate(l) if (c, *a) in {key[q][:3] for q in s[1]}]; z = old[1][o:o + len(l)] @ f + old[2][o:o + len(l)] if l else []
                m[s[4]].append(1 + int((z > z[y].max()).sum()) if y else 999)
            m = {k + '1': [len(v)] + [round(100 * float((np.array(v) <= a).mean()), 1) for a in (1, 3, 5)] for k, v in m.items() if k != 'doc'}; json.dump(m, open(out / 'old.json', 'w')); print('결과 지금 앱 모델', m, flush=True)
        import shutil; (out / 'sample').mkdir(exist_ok=True); smp = [i for i, s in enumerate(T) if s[4] in ('place', 'new')][:300]
        for i in smp: shutil.copy(f'{root}/{T[i][0]}', out / f'sample/{i}.jpg')          # 앱 화면 점검용(농진청 제1유형 사진)
        Z = np.concatenate(Z); np.save(out / 'Z.npy', Z); json.dump(dict(T=[[s[0], s[1], s[2], s[3], s[4]] for s in T], crop=crop.tolist(), names=names, n0=[n0[i] for i in range(N)], n1=[n1[i] for i in range(N)]), open(out / 'test.json', 'w'), ensure_ascii=False)
        for u in ('place', 'new', 'doc'):
            R = [1 + int((z[crop == crop[s[1][0]]] > z[s[1]].max()).sum()) for z, s in zip(Z, T) if s[4] == u]
            if R: R = np.array(R); print('결과', u, len(R), '1순위', round(100 * (R == 1).mean(), 1), '3순위', round(100 * (R <= 3).mean(), 1), '5순위', round(100 * (R <= 5).mean(), 1), flush=True)
    json.dump([n1[i] for i in range(N)], open(out / 'n1.json', 'w')); (out / 'done').write_text('1'); os.remove(out / 'ck.pt'); print('끝', flush=True)

def export(net, crops, ix, out):
    """앱용: BN을 합치고 16비트로 줄인다"""
    meta, buf = [], bytearray()
    def add(a):
        while len(buf) % 4: buf.append(0)
        o = len(buf); buf.extend(a.tobytes()); return o
    for t, r, m in zip(net.t, net.r, net.m):
        s = (m.b.weight / torch.sqrt(m.b.running_var + m.b.eps)).detach().numpy(); k = m.c.weight.detach().numpy() * s[:, None, None, None]; b = m.b.bias.detach().numpy() - m.b.running_mean.numpy() * s
        k = k.transpose(2, 3, 0, 1)[..., 0] if t == 'd' else k.transpose(2, 3, 1, 0); q = np.abs(k).reshape(-1, k.shape[-1]).max(0) / 32767; q[q == 0] = 1e-9
        meta.append(dict(t=t, s=m.st, r=r, n=16, k=list(k.shape), w=add(np.round(k / q).astype('i2')), c=add(q.astype('f4')), b=add(b.astype('f4'))))
    (out / 'net.bin').write_bytes(buf); json.dump(meta, open(out / 'net.json', 'w'))
    W, B = SC * net.W.detach().numpy(), net.B.detach().numpy(); s = np.abs(W).max(1) / 127; b = np.round(W / s[:, None]).astype('i1').tobytes(); n = len(b); b += b'\0' * (-n % 4); o = 0; C = {}
    for c, l in crops.items(): C[c] = dict(o=o, i=[list(t[1:]) for t in l]); o += len(l)
    (out / 'cls.bin').write_bytes(b + np.stack([s, B], 1).astype('f4').tobytes()); json.dump(dict(v=2, dim=FD, len=n, so=len(b), T=[1, 1, 1, 1], hi=.7, lo=.4, crops=C), open(out / 'cls.json', 'w'), ensure_ascii=False, separators=(',', ':'))
if __name__ == '__main__': main()
