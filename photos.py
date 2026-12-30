#!/usr/bin/env python3
"""농촌진흥청 '농작물 병해충 이미지 및 AI 학습데이터'(공공누리 제1유형)에서 작물·병해충마다 사진을 골라 받는다.
원본 주소는 3시간 뒤 만료되므로 줄여서 photos 가지에 담는다. 다시 저장하면서 촬영 위치 정보는 빠진다."""
import collections, concurrent.futures as cf, hashlib, io, json, os, re, sys, time, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image, ImageFilter, ImageOps, ImageStat
K = urllib.parse.unquote(os.environ.get('DATA_KEY', '').strip()); OUT = Path(sys.argv[1]); N, CAND = 6, 10
if not K: sys.exit('중단: DATA_KEY 비밀값이 없습니다')
def fetch(u, tries=6):
    for i in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'plantdoc-data'}), timeout=120).read()
        except Exception as e: err = type(e).__name__; time.sleep(min(2 * 2 ** i, 40))
    raise RuntimeError(err)
def api(p, **q): return json.loads(fetch(f'https://apis.data.go.kr/1390000/{p}?' + urllib.parse.urlencode(dict(serviceKey=K, dataType='JSON', **q)), 12))['response']['body']
def choose(rows):
    """부위·발육단계별로 돌아가며, 촬영일과 장소가 겹치지 않게 후보를 고른다."""
    g = collections.defaultdict(list)
    for r in rows:
        w, h = int(r['IMG_WDTH_PX_CNT'] or 0), int(r['IMG_VRTC_PX_CNT'] or 0)
        if min(w, h) >= 500 and max(w, h) <= 2.4 * min(w, h): g[r['cap']].append(r)
    g = sorted(g.values(), key=len, reverse=True)
    for l in g: l.sort(key=lambda r: hashlib.md5(r['SOU_IMG_FILE_NM'].encode()).hexdigest())
    out, seen = [], collections.Counter()
    for lim in (1, 2, 99):
        more = True
        while more and len(out) < CAND:
            more = False
            for l in g:
                i = next((i for i, r in enumerate(l) if seen[r['IMG_SHT_DT'][:10], r['IMG_SHT_PLC_NM']] < lim), None)
                if i is not None and len(out) < CAND: r = l.pop(i); seen[r['IMG_SHT_DT'][:10], r['IMG_SHT_PLC_NM']] += 1; out.append(r); more = True
    return out
def grab(r):
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(fetch(r['IMG_FILE_URL_ADDR'], 3)))).convert('RGB')
        t = im.convert('L'); t.thumbnail((640, 640)); e = ImageStat.Stat(t.filter(ImageFilter.FIND_EDGES)).stddev[0]; m = ImageStat.Stat(t).mean[0]
        im.thumbnail((1000, 1000)); b = io.BytesIO(); im.save(b, 'JPEG', quality=80, progressive=True, optimize=True)
        return dict(cap=r['cap'], s=e * (1 if 45 < m < 215 else .5), b=b.getvalue())
    except Exception: return None
def main():
    G = collections.defaultdict(list)
    with cf.ThreadPoolExecutor(6) as ex:
        for y, p, a in (('s', 'pestapi_2_1/disease_images', 'CROP_DSS'), ('i', 'pestapi_2_2/pest_images', 'CROP_PEST')):
            n = api(p, pageNo=1, numOfRows=1)['totalCount']
            def page(i):
                try: return api(p, pageNo=i, numOfRows=500)
                except Exception as e: print('빠진 쪽', y, i, e, flush=True); return dict(items=dict(item=[]))
            for i, b in enumerate(ex.map(page, range(1, (n + 499) // 500 + 1)), 1):
                if i % 20 == 0: print('목록', y, i, flush=True)
                for r in b['items']['item']:
                    r['cap'] = ', '.join(x for x in (r.get('CROP_PEST_STTS_GROUP_NM'), r.get(a + '_OCRN_REGN_NM')) if x and x != '-')
                    G[y, r['CROP_NM'], r[a + '_NM']].append(r)
            print(y, n, len(G), flush=True)
    C = {k: choose(v) for k, v in G.items()}; idx, tot, bad = [], 0, 0; (OUT / 'p').mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(10) as ex:
        F = {k: [ex.submit(grab, r) for r in v] for k, v in C.items()}
        for i, (k, fs) in enumerate(F.items(), 1):
            l = [f.result() for f in fs]; bad += l.count(None); l = [x for x in l if x]; best = {}
            for x in l:
                if x['cap'] not in best or x['s'] > best[x['cap']]['s']: best[x['cap']] = x
            pick = sorted(best.values(), key=lambda x: -x['s'])[:N]; rest = sorted((x for x in l if x not in pick), key=lambda x: -x['s'])
            pick += rest[:N - len(pick)]; o = []
            for x in pick:
                f = 'p/' + hashlib.sha1(x['b']).hexdigest()[:14] + '.jpg'; (OUT / f).write_bytes(x['b']); o.append([f, x['cap']]); tot += len(x['b'])
            if o: idx.append(dict(y=k[0], c=k[1], n=k[2], l=o))
            if i % 50 == 0: print(i, len(F), f'{tot/1e6:.0f}MB', '실패', bad, flush=True)
    if len(idx) < 250: sys.exit(f'중단: 항목이 너무 적습니다({len(idx)})')
    (OUT / 'photos.json').write_text(json.dumps(idx, ensure_ascii=False, separators=(',', ':')))
    print('완료', len(idx), sum(len(x['l']) for x in idx), f'{tot/1e6:.0f}MB', '실패', bad)
main()
