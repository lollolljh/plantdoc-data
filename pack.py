"""받은 사진의 이름표를 만든다. 다음에는 새로 올라온 사진만 받기 위해서다.
사용: pack.py 부분폴더들의_부모 known.json.gz(있으면 이어 씀)"""
import concurrent.futures as cf, glob, gzip, json, os, sys
from pathlib import Path
sys.argv = [sys.argv[0], '/tmp/x', '0', '1', '0'] + sys.argv[1:]
from fetch import api, P
root, kn = Path(sys.argv[5]), Path(sys.argv[6]); known = set(json.load(gzip.open(kn, 'rt'))) if kn.exists() else set(); rows, miss = {}, 0
for d in sorted(root.glob('part-*')):
    for l in open(d / 'meta.jsonl'): r = json.loads(l); rows[r['f']] = r
if any('o' not in r for r in rows.values()):
    for y, p, a in (('s', 'pestapi_2_1/disease_images', 'CROP_DSS'), ('i', 'pestapi_2_2/pest_images', 'CROP_PEST')):
        n = api(p, pageNo=1, numOfRows=1)['totalCount']
        with cf.ThreadPoolExecutor(4) as ex:
            for i, b in enumerate(ex.map(lambda i: api(p, pageNo=i, numOfRows=P)['items']['item'], range(1, (n + P - 1) // P + 1)), 1):
                for j, x in enumerate(b):
                    r = rows.get(f'p/{y}{i:03d}_{j:03d}.jpg')
                    if not r: continue
                    if (r['c'], r['n'], r['d'], r['l']) == (x['CROP_NM'], x[a + '_NM'], (x.get('IMG_SHT_DT') or '')[:10], x.get('IMG_SHT_PLC_NM') or ''): r['o'] = x['SOU_IMG_FILE_NM']
                    else: miss += 1
import collections
if rows:
    K = collections.defaultdict(list); [K[r['y'], r['c'], r['n']].append(r) for r in rows.values()]; L = collections.Counter(r['l'] for r in rows.values())
    print('통계 종류', len(K), '장소', len(L), '날짜', len({r['d'] for r in rows.values()}), '장소가 하나뿐인 종류', sum(len({r['l'] for r in v}) == 1 for v in K.values()))
    n = sorted(map(len, K.values())); print('통계 종류별 장수 최소, 중앙, 최대', n[0], n[len(n) // 2], n[-1]); print('통계 많은 장소', L.most_common(12))
    z = sorted(len({(r['l'], r['d']) for r in v}) for v in K.values()); print('통계 종류별 장소와 날짜 묶음 수 최소, 중앙, 최대', z[0], z[len(z) // 2], z[-1])
known |= {r['o'] for r in rows.values() if 'o' in r}; print('사진', len(rows), '이름표', len(known), '순서가 달라진 것', miss)
json.dump(sorted(known), gzip.open(kn, 'wt'), ensure_ascii=False)
if miss > 500: sys.exit('중단: 목록 순서가 바뀌었습니다')
