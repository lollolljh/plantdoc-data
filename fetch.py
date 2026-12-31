"""농촌진흥청 '농작물 병해충 이미지 및 AI 학습데이터' 전체를 나눠 받아 학습용 크기(짧은 변 256)로 줄인다.
사용: fetch.py 출력폴더 몫번호 몫개수 [쪽수 제한]   환경변수 KNOWN=known.json.gz 를 주면 그 안에 없는 새 사진만 받는다.
   원본 주소는 3시간 뒤 만료되므로 한 쪽(500장)씩 목록을 받고 바로 사진을 받는다."""
import concurrent.futures as cf, gzip, io, json, os, sys, time, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image, ImageFile, ImageOps
Image.MAX_IMAGE_PIXELS = None; ImageFile.LOAD_TRUNCATED_IMAGES = True
K = urllib.parse.unquote(os.environ.get('DATA_KEY', '').strip()); OUT = Path(sys.argv[1]); ME, OF = int(sys.argv[2]), int(sys.argv[3]); LIM = int(sys.argv[4]) if len(sys.argv) > 4 else 0
if not K: sys.exit('중단: DATA_KEY 비밀값이 없습니다')
P, TH = 500, 16
def fetch(u, tries, wait):
    for i in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'plantdoc-data'}), timeout=150).read()
        except Exception as e: err = type(e).__name__ + str(getattr(e, 'code', '')); time.sleep(min(wait * 2 ** i, 60))
    raise RuntimeError(err)
def api(p, **q):
    """목록을 묻는다. 정상 답이 아니면 까닭을 적고 기다렸다가 다시 묻는다."""
    for k in range(9):
        b = fetch(f'https://apis.data.go.kr/1390000/{p}?' + urllib.parse.urlencode(dict(serviceKey=K, dataType='JSON', **q)), 16, 3)
        try: return json.loads(b)['response']['body']
        except Exception:
            m = b.decode('utf-8', 'replace').replace(K, '(키)')[:300]; print('목록 오류', p, q, m, flush=True)
            if 'LIMITED' in m: break
            time.sleep(min(10 * 2 ** k, 120))
    raise RuntimeError('목록을 받지 못함: ' + m[:160])
def grab(r):
    try:
        t = time.time(); b = fetch(r['IMG_FILE_URL_ADDR'], 6, 2); t1 = time.time() - t; m = Image.open(io.BytesIO(b)); m.draft('RGB', (640, 640)); m = ImageOps.exif_transpose(m).convert('RGB')
        s = 256 / min(m.size); m = m.resize((max(256, round(m.width * s)), max(256, round(m.height * s))), Image.BICUBIC, reducing_gap=3); o = io.BytesIO(); m.save(o, 'JPEG', quality=88)
        return o.getvalue(), len(b), t1
    except Exception as e: return str(e)[:60]
KN = set(json.load(gzip.open(os.environ['KNOWN'], 'rt'))) if os.environ.get('KNOWN') else None; TAG = os.environ.get('TAG', '')
def main():
    (OUT / 'p').mkdir(parents=True, exist_ok=True); jobs = []
    for y, p, a in (('s', 'pestapi_2_1/disease_images', 'CROP_DSS'), ('i', 'pestapi_2_2/pest_images', 'CROP_PEST')):
        n = api(p, pageNo=1, numOfRows=1)['totalCount']; jobs += [(y, p, a, i) for i in range(1, (n + P - 1) // P + 1)]
    jobs = jobs[ME::OF][:LIM or None]; t0 = time.time(); tot = bad = size = 0; print('맡은 쪽', len(jobs), flush=True)
    with cf.ThreadPoolExecutor(TH) as ex, open(OUT / 'meta.jsonl', 'w') as mf:
        for q, (y, p, a, i) in enumerate(jobs, 1):
            if KN is not None and time.time() - t0 > 300 * 60: print('시간이 다 되어 나머지는 다음에', flush=True); break
            try: rows = api(p, pageNo=i, numOfRows=P)['items']['item']
            except Exception as e: print('빠진 쪽', y, i, e, flush=True); continue
            if KN is not None: rows = [r for r in rows if r['SOU_IMG_FILE_NM'] not in KN]
            err = {}; dl = 0
            for j, (r, g) in enumerate(zip(rows, ex.map(grab, rows))):
                if isinstance(g, str): bad += 1; err[g] = err.get(g, 0) + 1; continue
                f = f'p/{TAG}{y}{i:03d}_{j:03d}.jpg'; (OUT / f).write_bytes(g[0]); tot += 1; size += g[1]; dl += g[2]
                mf.write(json.dumps(dict(f=f, o=r['SOU_IMG_FILE_NM'], y=y, c=r['CROP_NM'], n=r[a + '_NM'], s=r.get('CROP_PEST_STTS_GROUP_NM') or '', r=r.get(a + '_OCRN_REGN_NM') or '', d=(r.get('IMG_SHT_DT') or '')[:10], l=r.get('IMG_SHT_PLC_NM') or ''), ensure_ascii=False) + '\n')
            print(f'쪽 {q}/{len(jobs)} 사진 {tot} 실패 {bad} {size/1e9:.1f}GB {time.time()-t0:.0f}초 (한 장 평균 {dl/max(1,len(rows)):.1f}초)', err or '', flush=True)
    print('완료', tot, '실패', bad)
    if tot < 100 and KN is None: sys.exit('중단: 사진이 거의 없습니다')
if __name__ == '__main__': main()
