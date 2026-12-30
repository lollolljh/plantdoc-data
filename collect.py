#!/usr/bin/env python3
"""농촌진흥청 병해충 도감(NCPMS)과 등록 농약(PSIS) 자료를 받아 앱용 파일로 만든다.
인증키는 환경변수 NCPMS_KEY, PSIS_KEY 로만 받고 어디에도 출력·저장하지 않는다."""
import concurrent.futures as cf, datetime, hashlib, html, json, os, re, sys, time
import urllib.parse, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path
NK, PK = os.environ.get('NCPMS_KEY', '').strip(), os.environ.get('PSIS_KEY', '').strip()
NCPMS = os.environ.get('NCPMS_BASE', 'https://ncpms.rda.go.kr/npmsAPI/service')
PSIS = os.environ.get('PSIS_BASE', 'https://psis.rda.go.kr/openApi/service.do')
OUT, OLD = Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None
MIN = int(os.environ.get('MIN_ITEMS', 300))
class Stop(Exception): pass

def get(base, params):
    url = base + '?' + urllib.parse.urlencode(params); why = ''
    for i in range(7):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'plantdoc-data'}), timeout=40) as r: return r.read()
        except Exception as e: why = type(e).__name__ + '/' + type(getattr(e, 'reason', e)).__name__; time.sleep(min(2 ** i, 40))
    raise Stop('서버 연결 실패: ' + why)
def plain(s):
    if s is None or isinstance(s, (dict, list)): return ''
    s = re.sub(r'(?i)<br\s*/?>|</p>', '\n', str(s)); s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(html.unescape(s)).replace('\xa0', ' ').replace('\r', '')
    return re.sub(r'\n{3,}', '\n\n', s).strip()
def arr(x):
    if not x: return []
    if isinstance(x, list): return [v for v in x if isinstance(v, dict)]
    return arr(x['item']) if 'item' in x else [x]
def first(o, *ks): return next((plain(o.get(k)) for k in ks if plain(o.get(k))), '')
def ncpms(**p):
    raw = get(NCPMS, dict(apiKey=NK, serviceType='AA003', **p))
    try: j = json.loads(raw)
    except ValueError: raise Stop('도감 응답이 JSON이 아닙니다(인증키 승인 여부 확인)')
    s = j.get('service', j)
    if s.get('errorCode'): raise Stop('농진청 응답: ' + plain(s.get('errorMsg')) + ' ' + plain(s.get('errorCode')))
    return s

KW = {'s': '병 무늬 썩음 마름 곰팡이 바이러스 녹 탄저 역병 흰가루 노균 시들음 궤양 더뎅이 모자이크 위축 선충 가 나 다 라 마 바 사 아 자 차 카 타 파 하', 'i': '진딧물 응애 총채 나방 바구미 노린재 깍지벌레 파리 딱정벌레 매미충 멸구 하늘소 벌레 나비 잎벌레 좀 달팽이 선충 가 나 다 라 마 바 사 아 자 차 카 타 파 하'}
CROPS = '벼 보리 밀 귀리 호밀 콩 팥 녹두 강낭콩 완두 동부 땅콩 옥수수 수수 조 기장 메밀 율무 감자 고구마 고추 피망 파프리카 토마토 가지 오이 호박 참외 수박 멜론 딸기 배추 양배추 무 상추 시금치 쑥갓 갓 근대 아욱 파 쪽파 양파 마늘 부추 생강 당근 우엉 연근 토란 마 브로콜리 케일 셀러리 미나리 아스파라거스 사과 배 복숭아 포도 감 감귤 자두 매실 살구 체리 앵두 대추 밤 호두 참다래 유자 무화과 블루베리 복분자 석류 비파 모과 국화 장미 카네이션 백합 튤립 거베라 안개꽃 글라디올러스 선인장 심비디움 팔레놉시스 수국 철쭉 동백나무 포인세티아 무궁화 잔디 참깨 들깨 유채 인삼 당귀 황기 작약 도라지 더덕 지황 천궁 구기자 감초 오미자 산수유 강황 담배 차 뽕나무 느타리버섯 표고버섯 양송이버섯'.split()
ALIAS = {'논벼': '벼'}                       # 농가가 쓰는 이름으로 보인다
CODES = {}                                  # 작물명 -> 농진청 작물코드(분류에 쓴다)
def pic(u): return '' if 'noImg' in u else u
def search(y, field, w):
    out, st, total = {}, 1, 1
    while st <= total and st < 5000:
        s = ncpms(serviceCode='SVC01' if y == 's' else 'SVC03', displayCount=50, startPoint=st, **{field: w}); l = arr(s.get('list'))
        total = int(plain(s.get('totalCount')) or 0)
        for o in l:
            k = first(o, 'sickKey' if y == 's' else 'insectKey')
            nm = first(o, 'sickNameKor') if y == 's' else first(o, 'insectKorName', 'insectSpeciesKor', 'insectKorNm')
            c = first(o, 'cropName') or '기타'; c = ALIAS.get(c, c)
            if o.get('cropCode'): CODES.setdefault(c, plain(o['cropCode']))
            if k: out[y + k] = dict(y=y, k=k, n=nm, c=c, th=pic(first(o, 'thumbImg')) or pic(first(o, 'oriImg')))
        if not l: break
        st += len(l)
    return out
SEC = {'s': [('증상', 'symptoms'), ('발생 환경', 'developmentCondition'), ('전염 경로', 'infectionRoute'), ('방제 방법', 'preventionMethod'), ('친환경 방제', 'biologyPrvnbeMth'), ('화학적 방제', 'chemicalPrvnbeMth'), ('그 밖의 정보', 'etc')],
       'i': [('피해 증상', 'damageInfo'), ('생김새', 'stleInfo'), ('생태', 'ecologyInfo'), ('방제 방법', 'preventMethod'), ('친환경 방제', 'biologyPrvnbeMth'), ('화학적 방제', 'chemicalPrvnbeMth'), ('분포', 'distrbInfo'), ('검역 정보', 'qrantInfo')]}
MICRO = re.compile('포자|균사|균핵|균총|현미경|입자|자낭|세균|봉입체|배양|병원균|병원체|콜로니|유주자')
def detail(v):
    s = ncpms(serviceCode='SVC05', sickKey=v['k']) if v['y'] == 's' else ncpms(serviceCode='SVC07', insectKey=v['k'])
    pics, seen = [], set()
    for o in arr(s.get('imageList')) + arr(s.get('spcsPhotoData')) + arr(s.get('virusImgList')):
        u = plain(o.get('image'))
        if re.match(r'https?://', u) and pic(u) and u not in seen: seen.add(u); pics.append(dict(u=u, t=' · '.join(filter(None, [plain(o.get('imageTitle')) or plain(o.get('photoSj')) or plain(o.get('priyClNm'))]))))
    pics.sort(key=lambda p: bool(MICRO.search(p['t'])))   # 증상 사진을 앞에, 현미경 사진은 뒤에
    path = ', '.join(filter(None, (plain(x.get('virusName')) for x in arr(s.get('virusList'))))) if v['y'] == 's' else ' '.join(filter(None, [plain(s.get('insectGenus')), plain(s.get('insectSpecies'))]))
    return dict(v, n=v['n'] or first(s, 'sickNameKor', 'insectSpeciesKor'), en=plain(s.get('sickNameEng')), path=path, pics=pics, sec=[[t, plain(s.get(f))] for t, f in SEC[v['y']] if plain(s.get(f))])
# ── 농진청 '농작물 병해충 이미지' 사진(photos 가지) 합치기 ──
PHOTO_URL = 'https://raw.githubusercontent.com/lollolljh/plantdoc-data/photos/'
PCROP = {'단고추': '파프리카', '석류': '석류나무'}
# 이름 표기만 다르고 같은 것이 확실한 병만 잇는다(작물, 사진 자료 이름) -> 도감 이름
PNAME = {('감', '모무늬병'): '모무늬낙엽병', ('고구마', '고구마모틀바이러스'): '모틀병', ('고구마', '고구마잎말림바이러스'): '잎말림병',
 ('고추', '토마토반점위조바이러스'): '토마토반점위조바이러스(TSWV)', ('고추', '흰별무늬병'): '점무늬병, 흰별무늬병',
 ('멜론', '멜론괴저반점바이러스'): '괴저반점바이러스병', ('멜론', '박과진딧물매개황화바이러스'): '진딧물매개황화바이러스',
 ('무', '뿌리혹병'): '뿌리혹병, 무사마귀병', ('배추', '뿌리혹병'): '뿌리혹병, 무사마귀병', ('배추', '순무황화모자이크바이러스'): '순무황화모자이크바이러스병',
 ('복숭아', '세균구멍병(검은점무늬병)'): '세균구멍병', ('자두', '세균구멍병(검은점무늬병)'): '세균구멍병', ('콩', '콩황화모틀바이러스'): '콩황화모틀모자이크바이러스',
 ('토마토', '토마토반점위조바이러스'): '반점위조바이러스', ('토마토', '토마토황화잎말림바이러스'): '황화잎말림바이러스'}
# 눈으로 확인해 뺀 사진(다른 작물이거나 증상이 보이지 않음)
PSKIP = {
    'p/d7d8e5c77c4001.jpg',  # 배 검은별무늬병: 호박잎
    'p/8e3f921d57ac0b.jpg',  # 감귤 녹색곰팡이병: 곰팡이가 보이지 않음
    'p/2d26bbb38c2212.jpg',  # 감귤 녹색곰팡이병: 곰팡이가 보이지 않음
    'p/08044e717bd169.jpg',  # 보리 흰가루병: 흰가루 증상이 아님
    'p/0bb6b03a50329b.jpg',  # 사과 붉은별무늬병: 증상이 뚜렷하지 않음
}
def add_photos(det, L):
    sq = lambda t: re.sub(r'\s', '', t); bc = lambda c: re.sub(r'\(.*|\s.*', '', c)
    by, bug = {}, {}
    for d in det:
        by.setdefault((d['y'], bc(d['c']), sq(d['n'])), []).append(d)
        if d['y'] == 'i': bug.setdefault(sq(d['n']), []).append(d)
    full = {bc(d['c']): d['c'] for d in det}; same = new = 0
    for x in L:
        y, c, n = x['y'], PCROP.get(x['c'], x['c']), x['n']
        if n == '박과진딧물매개황화바이러스': y = 's'          # 원자료에서 해충 쪽에도 들어 있는 바이러스병
        n = PNAME.get((c, n), n); # 원자료의 발생 부위는 틀린 것이 있어 쓰지 않고, 해충의 발육단계만 적는다
        ph = [dict(u=PHOTO_URL + f, t=t.split(', ')[0] if y == 'i' and re.match('성충|유충|알|번데기|피해|약충', t) else '', f=1) for f, t in x['l'] if f not in PSKIP]
        if c == '전체작물': T = bug.get(sq(n), [])             # 작물 구분 없이 찍은 해충 사진
        else: T = by.get((y, c, sq(n)), [])
        for d in T:
            have = {p['u'] for p in d['pics']}; ad = [p for p in ph if p['u'] not in have]
            a = [p for p in d['pics'] if not MICRO.search(p['t'])]; b = [p for p in d['pics'] if MICRO.search(p['t'])]
            d['pics'] = a[:3] + ad + a[3:] + b; same += 1
        if T or c == '전체작물': continue
        d = dict(y=y, k='N' + hashlib.sha1(f'{y}|{c}|{n}'.encode()).hexdigest()[:10], n=n, c=full.get(c, c), th='', en='', path='', pics=ph, sec=[], new=1)
        o = [e for e in bug.get(sq(n), []) if not e.get('new')] if y == 'i' else []
        if o:      # 같은 해충이면 생김새와 생태만 빌려 온다(피해와 방제는 작물마다 달라 옮기지 않는다)
            e = max(o, key=lambda e: sum(len(v) for t, v in e['sec'] if t in ('생김새', '생태')))
            d['sec'] = [v for v in e['sec'] if v[0] in ('생김새', '생태')]; d['path'] = e['path']
            if d['sec']: d['src'] = e['c']
        if c not in full: CODES.setdefault(c, 'VC')
        det.append(d); by.setdefault((y, c, sq(n)), []).append(d); new += 1
    print('사진 자료: 이어 붙인 항목', same, '새 항목', new); return det
# 같은 균의 옛 이름과 새 이름(도열병균)
SYN = {'pyricularia oryzae': 'magnaporthe oryzae', 'pyricularia grisea': 'magnaporthe oryzae', 'magnaporthe grisea': 'magnaporthe oryzae'}
def species(p):
    """병원체 글에서 종까지 적힌 이름만 뽑는다(sp./spp. 처럼 종을 모르는 것은 뺀다)."""
    out = set()
    for x in re.split(r',|;|/', re.sub(r'\(.*?\)', '', p)):
        w = x.strip().split()
        if re.search('virus|viroid', x, re.I): out.add(re.sub(r'[^a-z ]', '', x.lower()).strip())
        elif len(w) > 1 and re.fullmatch('[A-Z][a-z]+', w[0]) and re.fullmatch('[a-z-]{4,}', w[1]): out.add(f'{w[0]} {w[1]}'.lower())
    return {SYN.get(o, o) for o in out if len(o) > 8}
def add_refs(det):
    """사진이 3장 미만인 병에 '같은 병원균 + 같은(또는 포함하는) 병 이름'인 다른 항목의 사진을 참고용으로 붙인다."""
    nm = lambda d: re.sub(r'\(.*?\)|\s', '', d['n']).split(',')[0]
    by = {}
    for d in det:
        d.pop('rp', None)
        if d['y'] == 's':
            for x in species(d['path']): by.setdefault(x, []).append(d)
    for d in det:
        if d['y'] != 's' or len(d['pics']) >= 3: continue
        g, a = CODES.get(d['c'], ''), nm(d); c = {}
        for x in species(d['path']):
            for e in by[x]:
                b = nm(e)
                if e is d or not (a == b or len(a) > 2 and a in b or len(b) > 2 and b in a): continue
                p = [q for q in e['pics'] if not MICRO.search(q['t'])]
                if p: c[e['k']] = (-len(os.path.commonprefix([g, CODES.get(e['c'], '-')])), a != b, -len(p), e['k'], e, p)
        r = [dict(u=q['u'], c=e['c'], n=e['n']) for *_, e, p in sorted(c.values(), key=lambda z: z[:4])[:3] for q in p[:3]]
        if r: d['rp'] = r
    return det
def pmap(f, l, what):
    ok, bad = [], []
    with cf.ThreadPoolExecutor(4) as ex:
        fs = {ex.submit(f, x): x for x in l}
        for i, r in enumerate(cf.as_completed(fs), 1):
            try: ok.append(r.result())
            except Stop as e:
                bad.append(str(e))
                if '농진청 응답' in str(e) and len(bad) > 20: [z.cancel() for z in fs]; raise
            if i % 200 == 0: print(f'{what} {i}/{len(l)}', flush=True)
    if bad: print(f'{what}: 실패 {len(bad)}건, 예: {bad[0]}')
    if len(bad) > max(3, len(l) * .02): raise Stop(what + ' 실패가 너무 많습니다')
    return ok
F = ['c', 'd', 'use', 'n', 'b', 'co', 'en', 'moa', 'how', 'dil', 'when', 'num']
T = ['cropName', 'diseaseWeedName', 'useName', 'pestiKorName', 'pestiBrandName', 'compName', 'engName', 'indictSymbl', 'pestiUse', 'dilutUnit', 'useSuittime', 'useNum']
def ppage(st):
    raw = get(PSIS, dict(apiKey=PK, serviceCode='SVC01', serviceType='AA001', displayCount=50, startPoint=st))
    try: r = ET.fromstring(raw)
    except ET.ParseError: raise Stop('농약 응답을 읽지 못했습니다')
    if (r.findtext('.//errorCode') or '').strip(): raise Stop('농약안전정보시스템 응답: ' + plain(r.findtext('.//errorMsg') or r.findtext('.//errorCode')))
    return [[plain(i.findtext(t)) for t in T] for i in r.iter('item')]
def write(kind, name, data):
    b = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
    f = f'{kind}/{hashlib.sha1(name.encode()).hexdigest()[:12]}.json'; (OUT / kind).mkdir(parents=True, exist_ok=True); (OUT / f).write_bytes(b)
    return dict(n=name, f=f, h=hashlib.sha1(b).hexdigest()[:10])
def main():
    if not NK: raise Stop('NCPMS_KEY 비밀값이 없습니다')
    today = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=9)).strftime('%Y-%m-%d')
    old = json.loads((OLD / 'index.json').read_text()) if OLD and (OLD / 'index.json').exists() else None
    allv = {}
    ncpms(serviceCode='SVC01', cropName='벼', displayCount=1, startPoint=1)   # 키 확인
    NM = {'s': 'sickNameKor', 'i': 'insectKorName'}
    for d in pmap(lambda a: search(a[0], NM[a[0]], a[1]), [(y, w) for y in 'si' for w in KW[y].split()], '이름 검색'): allv.update(d)
    crops = sorted(set(CROPS) - set(ALIAS.values()) | set(ALIAS) | {next((a for a, b in ALIAS.items() if b == v['c']), v['c']) for v in allv.values()})
    for d in pmap(lambda a: search(a[0], 'cropName', a[1]), [(y, c) for y in 'si' for c in crops], '작물 검색'): allv.update(d)
    n = len(allv); print('도감 항목', n)
    if n < MIN or old and n < sum(not v[1].startswith('N') for v in old['items']) * .9: raise Stop(f'항목 수({n})가 비정상적으로 적어 올리지 않습니다')
    det = pmap(detail, list(allv.values()), '상세')
    if not any(d['sec'] for d in det): raise Stop('상세 내용이 비어 있습니다')
    pf = Path(os.environ.get('PHOTOS', 'photos.json'))
    if pf.exists(): add_photos(det, json.loads(pf.read_text()))
    add_refs(det)
    by = {}
    for d in sorted(det, key=lambda d: (d['n'], d['k'])): by.setdefault(d['c'], []).append(d)
    idx = dict(v=1, t=today, crops=[write('c', c, l) | dict(s=sum(d['y'] == 's' for d in l), i=sum(d['y'] == 'i' for d in l), g=CODES.get(c, '')[:2]) for c, l in sorted(by.items())],
               items=[[d['y'], d['k'], d['n'], d['c'], d['th'] or (d['pics'][0]['u'] if d['pics'] else d['rp'][0]['u'] if d.get('rp') else ''), int(not d['pics'] and bool(d.get('rp')))] for l in by.values() for d in l], pt='', p=[])
    try:
        if not PK: raise Stop('PSIS_KEY 비밀값이 없습니다')
        rows, seen, st, new = {}, set(), 1, 1
        while new and st < 400000:
            new = 0
            for pg in pmap(ppage, range(st, st + 2000, 50), '농약'):
                for r in pg:
                    t = tuple(r)
                    if r[3] and t not in seen: seen.add(t); rows.setdefault(r[0], []).append(r[1:]); new += 1
            st += 2000
        m = len(seen); print('농약 등록', m)
        if m < int(os.environ.get('MIN_PEST', 5000)): raise Stop(f'농약 건수({m})가 비정상적으로 적습니다')
        idx['pt'] = today; idx['p'] = [write('p', c, sorted(l)) for c, l in sorted(rows.items())]
    except Stop as e:
        print('농약 자료를 새로 받지 못했습니다:', e)
        if old and old.get('p'):   # 지난 자료를 날짜와 함께 그대로 쓴다
            (OUT / 'p').mkdir(parents=True, exist_ok=True)
            for p in old['p']: (OUT / p['f']).write_bytes((OLD / p['f']).read_bytes())
            idx['p'], idx['pt'] = old['p'], old['pt']
    (OUT / 'index.json').write_text(json.dumps(idx, ensure_ascii=False, separators=(',', ':')))
    print('작물:', ' '.join(f"{c['n']}[{CODES.get(c['n'], '')}]{c['s']}/{c['i']}" for c in idx['crops']))
    print('사진 없는 항목', sum(not x[4] for x in idx['items']), '상세 빈 항목', sum(not d['sec'] for d in det))
    print('완료:', len(by), '작물,', len(det), '항목, 농약 작물', len(idx['p']))
if __name__ == '__main__':
    try: main()
    except Stop as e: print('중단:', e); sys.exit(1)
