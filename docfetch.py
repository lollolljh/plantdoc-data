"""도감(NCPMS)에 연결된 사진을 학습용 크기로 줄여 받는다. 사용: docfetch.py data폴더 출력폴더"""
import io, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageFile, ImageOps
from collect import MICRO
ImageFile.LOAD_TRUNCATED_IMAGES = True; Image.MAX_IMAGE_PIXELS = None; D, OUT = Path(sys.argv[1]), Path(sys.argv[2]); (OUT / 'p').mkdir(parents=True, exist_ok=True); rows = {}
for c in json.load(open(D / 'index.json'))['crops']:
    for v in json.load(open(D / c['f'])):
        for p in v['pics']:
            if not p.get('f') and not MICRO.search(p['t']): rows.setdefault(p['u'], []).append([v['c'], v['y'], v['k'], v['n']])
rows = list(rows.items()); print('사진', len(rows), flush=True)
def grab(a):
    i, (u, it) = a; r = u.split('://', 1)[1].replace(' ', '%20')
    for k in range(6):
        try:
            m = Image.open(io.BytesIO(urllib.request.urlopen(('https://' if k < 4 else 'http://') + r, timeout=40).read())); m.draft('RGB', (640, 640)); m = ImageOps.exif_transpose(m).convert('RGB'); break
        except Exception: time.sleep(1.5 * (k + 1))
    else: return None
    if min(m.size) < 60: return None
    t = np.asarray(m.convert('L').resize((9, 8), Image.BICUBIC)).astype(int); hs = ''.join('01'[int(b)] for b in (t[:, 1:] > t[:, :-1]).ravel())
    s = 256 / min(m.size); m = m.resize((max(256, round(m.width * s)), max(256, round(m.height * s))), Image.BICUBIC); m.save(OUT / f'p/{i}.jpg', quality=90)
    return dict(f=f'p/{i}.jpg', it=it, h=f'{int(hs, 2):016x}')
n = 0; t0 = time.time()
with ThreadPoolExecutor(8) as ex, open(OUT / 'meta.jsonl', 'w') as f:
    for q, r in enumerate(ex.map(grab, enumerate(rows)), 1):
        if r: f.write(json.dumps(r, ensure_ascii=False) + '\n'); n += 1
        if q % 1000 == 0: print('쪽 도감', q, n, round(time.time() - t0), '초', flush=True)
print('완료', n)
if n < 9000: sys.exit('중단: 도감 사진이 너무 적습니다')
