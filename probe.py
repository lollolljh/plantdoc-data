import os,urllib.request,urllib.parse,json
raw=os.environ.get('DATA_KEY','');k=raw.strip();print('T 키 있음',bool(k),'길이',len(k),'퍼센트기호',('%' in k),'앞뒤빈칸',raw!=k)
if k:
    kk=urllib.parse.unquote(k); hide=lambda s:str(s).replace(kk,'***').replace(k,'***').replace(urllib.parse.quote(kk,safe=''),'***')
    def g(api,**p):
        u=f'https://apis.data.go.kr/1390000/{api}?'+urllib.parse.urlencode(dict(serviceKey=kk,**p))
        try:
            r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'plantdoc-data'}),timeout=60);return r.status,r.read().decode('utf8','replace')
        except urllib.error.HTTPError as e: return e.code,e.read().decode('utf8','replace')
        except Exception as e: return -1,type(e).__name__+' '+str(getattr(e,'reason',''))
    for api,q in(('pestapi_2_1',{}),('pestapi_2_1',{'CROP_NM':'고추'}),('pestapi_2_2',{}),('pestapi_2_5',{})):
        s,b=g(api,pageNo=1,numOfRows=2,dataType='JSON',**q);print('T',api,q,s,len(b),hide(b)[:1800].replace('\n',' '))
