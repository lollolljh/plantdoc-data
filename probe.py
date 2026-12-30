import os,urllib.request,urllib.parse,json,collections,time
from PIL import Image
import io
kk=urllib.parse.unquote(os.environ['DATA_KEY'].strip())
def g(api,**p):
    u=f'https://apis.data.go.kr/1390000/{api}?'+urllib.parse.urlencode(dict(serviceKey=kk,dataType='JSON',**p))
    for i in range(6):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'plantdoc-data'}),timeout=120).read())['response']['body']
        except Exception as e: err=type(e).__name__; time.sleep(3*2**i)
    raise SystemExit('T 실패 '+err)
for y,api,a in (('s','pestapi_2_1/disease_images','CROP_DSS'),('i','pestapi_2_2/pest_images','CROP_PEST')):
    C=collections.Counter();R=collections.defaultdict(collections.Counter);one={};pg=1
    while True:
        b=g(api,pageNo=pg,numOfRows=1000);l=(b.get('items') or {}).get('item') or []
        for x in l:
            k=(x['CROP_NM'],x[a+'_NM']);C[k]+=1;R[k][(x.get(a+'_OCRN_REGN_NM') or '')+('/'+x['CROP_PEST_STTS_GROUP_NM'] if x.get('CROP_PEST_STTS_GROUP_NM') else '')]+=1;one.setdefault(k,x)
        if pg*1000>=b['totalCount'] or not l: break
        pg+=1
    print('T 합계',y,sum(C.values()),len(C))
    for k,v in sorted(C.items()): print('T P',json.dumps([y,*k,v,dict(R[k].most_common(5))],ensure_ascii=False))
    for k,x in list(one.items())[::max(1,len(one)//6)]:
        try:
            r=urllib.request.urlopen(urllib.request.Request(x['IMG_FILE_URL_ADDR'],headers={'User-Agent':'plantdoc-data'}),timeout=90);d=r.read();im=Image.open(io.BytesIO(d));print('T I',k,r.status,r.headers.get('Content-Type'),len(d),im.size)
        except Exception as e: print('T I',k,type(e).__name__,str(e)[:80])
