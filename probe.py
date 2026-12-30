import os,urllib.request,urllib.parse,json
kk=urllib.parse.unquote(os.environ['DATA_KEY'].strip()); hide=lambda s:str(s).replace(kk,'***').replace(urllib.parse.quote(kk,safe=''),'***')
def g(api,**p):
    u=f'https://apis.data.go.kr/1390000/{api}?'+urllib.parse.urlencode(dict(serviceKey=kk,**p))
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'plantdoc-data'}),timeout=90);return r.status,r.read().decode('utf8','replace')
    except urllib.error.HTTPError as e: return e.code,e.read().decode('utf8','replace')
    except Exception as e: return -1,type(e).__name__+' '+str(getattr(e,'reason',''))
for api,q in (('pestapi_2_1/disease_images',{}),('pestapi_2_1/disease_images',{'CROP_NM':'고추'}),('pestapi_2_2/pest_images',{}),('pestapi_2_5/disease_codes',{})):
    s,b=g(api,pageNo=1,numOfRows=2,dataType='JSON',**q);print('T',api,q,s,len(b),hide(b)[:2200].replace('\n',' '))
