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
import concurrent.futures as cf,sys
def page(a):
    t=time.time();b=g(a[0],pageNo=a[1],numOfRows=500);print('T p',a[0][-14:],a[1],round(time.time()-t),flush=True);return b
keep=[]
for y,api,a in (('s','pestapi_2_1/disease_images','CROP_DSS'),('i','pestapi_2_2/pest_images','CROP_PEST')):
    n=g(api,pageNo=1,numOfRows=1)['totalCount']
    C=collections.Counter();R=collections.defaultdict(collections.Counter);one={}
    with cf.ThreadPoolExecutor(8) as ex:
        for b in ex.map(page,[(api,p) for p in range(1,(n+499)//500+1)]):
            for x in b['items']['item']:
                k=(x['CROP_NM'],x[a+'_NM']);C[k]+=1;r=(x.get(a+'_OCRN_REGN_NM') or '')+('/'+x['CROP_PEST_STTS_GROUP_NM'] if x.get('CROP_PEST_STTS_GROUP_NM') else '');R[k][r]+=1;one[k]=x
                keep.append([y,*k,r,x['IMG_SHT_DT'],x['IMG_WDTH_PX_CNT'],x['IMG_VRTC_PX_CNT'],x['SOU_IMG_FILE_NM'],(x.get('IMG_SHT_PLC_NM') or '')[:8]])
    print('T 합계',y,sum(C.values()),len(C),flush=True)
    for k,v in sorted(C.items()): print('T P',json.dumps([y,*k,v,dict(R[k].most_common(6))],ensure_ascii=False))
    for k,x in list(one.items())[::max(1,len(one)//5)]:
        try:
            t=time.time();r=urllib.request.urlopen(urllib.request.Request(x['IMG_FILE_URL_ADDR'],headers={'User-Agent':'plantdoc-data'}),timeout=90);d=r.read();im=Image.open(io.BytesIO(d));print('T I',k,r.status,r.headers.get('Content-Type'),len(d),im.size,round(time.time()-t,1))
        except Exception as e: print('T I',k,type(e).__name__,str(e)[:80])
