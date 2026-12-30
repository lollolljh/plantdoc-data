"""사진 대조 학습용: 도감에 연결된 사진마다 특징값(MobileNetV2, 1280개)만 계산한다. 사진 자체는 저장하지 않는다."""
import os; os.environ['KERAS_BACKEND'] = 'torch'
import hashlib, io, json, random, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageOps, ImageEnhance, ImageFile
from collect import MICRO, PSKIP
ImageFile.LOAD_TRUNCATED_IMAGES = True
DATA, PH, OUT = sys.argv[1:4]
W = 'mobilenet_v2_weights_tf_dim_ordering_tf_kernels_1.0_224_no_top.h5'
URL = 'https://github.com/JonathanCMitchell/mobilenet_v2_keras/releases/download/v1.1/' + W
if not os.path.exists(W): urllib.request.urlretrieve(URL, W)
assert hashlib.sha256(open(W, 'rb').read()).hexdigest() == 'f8aff69536bd77a692c594f559c798c19bf7f3f36668fc9fa00b21c6aab4797c', '가중치 파일이 다름'
rows = {}
for c in json.load(open(DATA + '/index.json'))['crops']:
    for v in json.load(open(f"{DATA}/{c['f']}")):
        for p in v['pics']:
            if not p.get('f') and MICRO.search(p['t']): continue
            rows.setdefault(p['u'], dict(u=p['u'], f=p.get('f', 0), t=p['t'], it=[]))['it'].append([v['c'], v['y'], v['k'], v['n']])
rows = list(rows.values()); print('사진', len(rows), flush=True)
def get(r):
    u = r['u']
    if r['f']: return Image.open(PH + '/' + u.split('/photos/')[1]).convert('RGB')
    rest = u.split('://', 1)[1].replace(' ', '%20')
    for i in range(6):
        try:
            b = urllib.request.urlopen(('https://' if i < 4 else 'http://') + rest, timeout=30).read()
            m = Image.open(io.BytesIO(b)); m.draft('RGB', (700, 700)); m = m.convert('RGB'); m.thumbnail((700, 700), Image.BICUBIC); return m
        except Exception: time.sleep(1.5 * (i + 1))
    return None
S = 224; fit = lambda m, k=Image.BICUBIC: np.asarray(ImageOps.fit(m, (S, S), k))
def views(r):
    m = get(r)
    if m is None or min(m.size) < 60: return None
    g = random.Random(r['u']); o = [fit(m), fit(ImageOps.mirror(m))]
    for _ in range(2):                    # 휴대폰 사진처럼 거리, 밝기, 방향이 다른 경우
        w, h = m.size; s = int(min(w, h) * g.uniform(.6, 1)); x, y = g.randint(0, w - s), g.randint(0, h - s)
        q = m.crop((x, y, x + s, y + s)).resize((S, S), Image.BILINEAR)
        if g.random() < .5: q = ImageOps.mirror(q)
        for F, a in ((ImageEnhance.Brightness, .25), (ImageEnhance.Contrast, .2), (ImageEnhance.Color, .2)): q = F(q).enhance(g.uniform(1 - a, 1 + a))
        o.append(np.asarray(q))
    t = np.asarray(m.convert('L').resize((9, 8), Image.BICUBIC)).astype(int)
    return np.stack(o), ''.join('01'[int(b)] for b in (t[:, 1:] > t[:, :-1]).ravel())
import keras
net = keras.applications.MobileNetV2(include_top=False, pooling='avg', input_shape=(S, S, 3), weights=W)
E, M, bad = [], [], 0; t0 = time.time()
with ThreadPoolExecutor(6) as ex:
    for i in range(0, len(rows), 48):
        R = rows[i:i + 48]; V = [(r, v) for r, v in zip(R, ex.map(views, R)) if v]; bad += len(R) - len(V)
        if not V: continue
        x = np.concatenate([v[0] for _, v in V]).astype('float32') / 127.5 - 1
        E.append(net.predict(x, batch_size=64, verbose=0).reshape(len(V), 4, -1).astype('float16'))
        for r, v in V: r['h'] = f'{int(v[1], 2):016x}'; M.append(r)
        if i % 960 == 0: print('진행', i, '실패', bad, round(time.time() - t0), '초', flush=True)
E = np.concatenate(E); os.makedirs(OUT, exist_ok=True)
for k in range(4): np.save(f'{OUT}/v{k}.npy', E[:, k])
json.dump(M, open(OUT + '/meta.json', 'w'), ensure_ascii=False); print('완료', E.shape, '받지 못함', bad)
